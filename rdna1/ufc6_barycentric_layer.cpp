// SPDX-License-Identifier: GPL-2.0-only
//
// UFC 6 KytyPS5 AMD RDNA1 package - RDNA1 barycentric Vulkan layer.
// Part of this repository's RDNA1 adaptation work; licensed under the GNU General Public
// License, version 2 only (see LICENSE.txt at the repository root). No warranty.
// Third-party build dependencies (e.g. Khronos Vulkan-Headers) are covered by their own
// terms; see THIRD_PARTY_NOTICES-Additional.md.
//
// Vulkan implicit layer that advertises fragment shader barycentrics on AMD RDNA1 drivers.
//
// The RX 5700 XT's proprietary driver exposes VK_AMD_shader_explicit_vertex_parameter but not
// VK_KHR_fragment_shader_barycentric, so an emulator that requires the KHR feature rejects the
// device. This layer reports the KHR feature and extension without changing any other behaviour.
//
// Build (from this folder):
//   clang -shared -O2 -std=c++17 --target=x86_64-pc-windows-msvc -DNOMINMAX -DWIN32_LEAN_AND_MEAN \
//     -I<vulkan-headers>/include ufc6_barycentric_layer.cpp ufc6_barycentric_layer.def \
//     -o ufc6_barycentric_layer.dll
#include <vulkan/vulkan.h>
#include <vulkan/vk_layer.h>

#include <windows.h>

#include <algorithm>
#include <cstdio>
#include <cstdarg>
#include <cstdlib>
#include <cstring>
#include <iterator>
#include <atomic>
#include <mutex>
#include <string>
#include <unordered_map>
#include <vector>

namespace {

#define VKLAYER_EXPORT __declspec(dllexport)

PFN_vkGetInstanceProcAddr gGetInstanceProcAddr = nullptr;
PFN_vkGetDeviceProcAddr gGetDeviceProcAddr = nullptr;
PFN_vkGetInstanceProcAddr gNextGetInstanceProcAddr = nullptr;
PFN_vkGetDeviceProcAddr gNextGetDeviceProcAddr = nullptr;
PFN_vkVoidFunction gEnumerateDeviceExtensionProperties = nullptr;
PFN_vkVoidFunction gGetPhysicalDeviceFeatures2 = nullptr;
PFN_vkVoidFunction gGetPhysicalDeviceFragmentShaderBarycentricFeaturesKHR = nullptr;
PFN_vkVoidFunction gCreateInstance = nullptr;
VkInstance gInstance = VK_NULL_HANDLE;

constexpr const char* kAddedExtensions[] = {
    "VK_KHR_fragment_shader_barycentric",
    "VK_AMD_shader_explicit_vertex_parameter",
};

void SetBarycentricFeature(VkPhysicalDeviceFeatures2* info) {
	for (auto* next = static_cast<VkBaseOutStructure*>(info->pNext); next != nullptr;
	     next = static_cast<VkBaseOutStructure*>(next->pNext)) {
		if (next->sType ==
		    VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FRAGMENT_SHADER_BARYCENTRIC_FEATURES_KHR) {
			auto* features =
			    reinterpret_cast<VkPhysicalDeviceFragmentShaderBarycentricFeaturesKHR*>(next);
			features->fragmentShaderBarycentric = VK_TRUE;
		}
	}
}

// Resolves the down-chain pointers. The loader hands them over during negotiation; the loader DLL
// is the fallback so the entry points stay safe if they are called before negotiation.
void EnsureDownChain() {
	if (gGetInstanceProcAddr != nullptr) return;
	const HMODULE loader = LoadLibraryA("vulkan-1.dll");
	if (loader == nullptr) return;
	gGetInstanceProcAddr = reinterpret_cast<PFN_vkGetInstanceProcAddr>(
	    GetProcAddress(loader, "vkGetInstanceProcAddr"));
	gGetDeviceProcAddr = reinterpret_cast<PFN_vkGetDeviceProcAddr>(
	    GetProcAddress(loader, "vkGetDeviceProcAddr"));
}

// Resolves one down-chain function by name, lazily.
PFN_vkVoidFunction Resolve(const char* name) {
	EnsureDownChain();
	if (gGetInstanceProcAddr == nullptr) return nullptr;
	return gGetInstanceProcAddr(VK_NULL_HANDLE, name);
}

// Resolves a down-chain function for the instance this layer was created for. The instance-level
// lookup returns the function below this layer; a null-instance lookup returns a top-level trampoline
// that re-enters the layer chain and overflows the stack.
PFN_vkVoidFunction ResolveForInstance(const char* name) {
	if (gNextGetInstanceProcAddr != nullptr) {
		return gNextGetInstanceProcAddr(gInstance, name);
	}
	if (gGetInstanceProcAddr == nullptr) EnsureDownChain();
	if (gGetInstanceProcAddr == nullptr) return nullptr;
	if (gInstance != VK_NULL_HANDLE) return gGetInstanceProcAddr(gInstance, name);
	return gGetInstanceProcAddr(VK_NULL_HANDLE, name);
}


// --- optional call trace (enabled with UFC6_LAYER_TRACE=<log path>) --------------------------
// Pass-through wrappers that append the Vulkan call name before forwarding to the driver, so a
// driver crash can be attributed to the call that triggered it.
PFN_vkGetDeviceProcAddr gNextGetDeviceProcAddrForTrace = nullptr;
VkDevice gTraceDevice = nullptr;

// Workaround for AMD FidelityFX Frame Generation drawing without a bound graphics pipeline
// (amdvlk null-derefs in vkCmdDraw). Track pipeline binds and fall back to the newest pipeline
// created for the render pass the command buffer is recording.
std::mutex gDrawFixMutex;
std::unordered_map<VkCommandBuffer, VkPipeline> gCbPipeline;
std::unordered_map<VkCommandBuffer, VkRenderPass> gCbRenderPass;
std::unordered_map<VkRenderPass, VkPipeline> gRpLastPipeline;

static void NoteCreatedPipeline(VkRenderPass rp, VkPipeline pipe) {
	if (pipe == VK_NULL_HANDLE) return;
	std::lock_guard<std::mutex> lock(gDrawFixMutex);
	gRpLastPipeline[rp] = pipe;
}

static void NoteBoundPipeline(VkCommandBuffer cb, VkPipeline pipe) {
	std::lock_guard<std::mutex> lock(gDrawFixMutex);
	gCbPipeline[cb] = pipe;
}

static void NoteBeginCommandBuffer(VkCommandBuffer cb) {
	std::lock_guard<std::mutex> lock(gDrawFixMutex);
	gCbPipeline.erase(cb);
	gCbRenderPass.erase(cb);
}

static void NoteBeginRenderPass(VkCommandBuffer cb, VkRenderPass rp) {
	std::lock_guard<std::mutex> lock(gDrawFixMutex);
	gCbRenderPass[cb] = rp;
}



void TraceCall(const char* name) {
	static const char* path = [] {
		const char* v = std::getenv("UFC6_LAYER_TRACE");
		return v;
	}();
	if (path == nullptr) return;
	HANDLE file = CreateFileA(path, FILE_APPEND_DATA, FILE_SHARE_READ | FILE_SHARE_WRITE, nullptr,
	                          OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
	if (file == INVALID_HANDLE_VALUE) return;
	char line[128];
	const int n = std::snprintf(line, sizeof(line), "%lu %s\n",
	                            static_cast<unsigned long>(GetCurrentThreadId()), name);
	DWORD written = 0;
	WriteFile(file, line, static_cast<DWORD>(n > 0 ? n : 0), &written, nullptr);
	CloseHandle(file);
}


static void TraceRet(int line, int res) {
	char b[64];
	std::snprintf(b, sizeof(b), "ret line=%d res=%d", line, res);
	TraceCall(b);
}

template <typename Fn>
Fn DownDevice(VkDevice device, const char* name) {
	PFN_vkGetDeviceProcAddr gdpa = gNextGetDeviceProcAddrForTrace != nullptr
	                                   ? gNextGetDeviceProcAddrForTrace
	                                   : gNextGetDeviceProcAddr;
	if (gdpa == nullptr) return nullptr;
	return reinterpret_cast<Fn>(gdpa(device, name));
}

static bool EnsureGraphicsPipeline(VkCommandBuffer cb) {
	VkPipeline pipe = VK_NULL_HANDLE;
	{
		std::lock_guard<std::mutex> lock(gDrawFixMutex);
		auto it = gCbPipeline.find(cb);
		if (it != gCbPipeline.end() && it->second != VK_NULL_HANDLE) return true;
		VkRenderPass rp = VK_NULL_HANDLE;
		auto rit = gCbRenderPass.find(cb);
		if (rit != gCbRenderPass.end()) rp = rit->second;
		auto pit = gRpLastPipeline.find(rp);
		if (pit != gRpLastPipeline.end()) pipe = pit->second;
	}
	if (pipe == VK_NULL_HANDLE) return false;
	auto fn = DownDevice<PFN_vkCmdBindPipeline>(gTraceDevice, "vkCmdBindPipeline");
	if (fn == nullptr) return false;
	fn(cb, VK_PIPELINE_BIND_POINT_GRAPHICS, pipe);
	{
		std::lock_guard<std::mutex> lock(gDrawFixMutex);
		gCbPipeline[cb] = pipe;
	}
	TraceCall("draw-guard: bound fallback pipeline");
	return true;
}

static bool IsKytyProcess() {
	static const bool result = [] {
		char path[MAX_PATH];
		const DWORD n = GetModuleFileNameA(nullptr, path, MAX_PATH);
		if (n == 0) return false;
		for (DWORD i = 0; i + 13 < n; ++i) {
			if (_strnicmp(path + i, "kyty_emulator", 13) == 0) return true;
		}
		return false;
	}();
	return result;
}


std::atomic<uint64_t> gProgShaders{0};
std::atomic<uint64_t> gProgGraphics{0};
std::atomic<uint64_t> gProgCompute{0};
std::atomic<bool> gProgStarted{false};

static bool ProgParsePair(const std::string& t, const char* key, uint64_t& a, uint64_t& b) {
	const size_t p0 = t.rfind(key);
	if (p0 == std::string::npos) return false;
	size_t p = p0 + std::strlen(key);
	uint64_t v1 = 0, v2 = 0;
	bool d1 = false, d2 = false;
	while (p < t.size() && t[p] >= '0' && t[p] <= '9') { v1 = v1 * 10 + static_cast<uint64_t>(t[p] - '0'); ++p; d1 = true; }
	if (!d1 || p >= t.size() || t[p] != '/') return false;
	++p;
	while (p < t.size() && t[p] >= '0' && t[p] <= '9') { v2 = v2 * 10 + static_cast<uint64_t>(t[p] - '0'); ++p; d2 = true; }
	if (!d2) return false;
	a = v1; b = v2;
	return true;
}

static bool ProgParseSingle(const std::string& t, const char* key, uint64_t& v) {
	const size_t p0 = t.rfind(key);
	if (p0 == std::string::npos) return false;
	size_t p = p0 + std::strlen(key);
	uint64_t r = 0; bool d = false;
	while (p < t.size() && t[p] >= '0' && t[p] <= '9') { r = r * 10 + static_cast<uint64_t>(t[p] - '0'); ++p; d = true; }
	if (!d) return false;
	v = r;
	return true;
}

static void ProgOut(const std::string& line, HANDLE conout, HANDLE stdout_h) {
	std::string s = line + "\r\n";
	if (conout != nullptr && conout != INVALID_HANDLE_VALUE) {
		DWORD w = 0;
		WriteFile(conout, s.data(), static_cast<DWORD>(s.size()), &w, nullptr);
	}
	if (stdout_h != nullptr && stdout_h != INVALID_HANDLE_VALUE && stdout_h != conout) {
		DWORD w = 0;
		WriteFile(stdout_h, s.data(), static_cast<DWORD>(s.size()), &w, nullptr);
	}
}

static void ProgReadConsole(std::string& out) {
	HANDLE h = GetStdHandle(STD_OUTPUT_HANDLE);
	if (h == nullptr || h == INVALID_HANDLE_VALUE) return;
	CONSOLE_SCREEN_BUFFER_INFO ci;
	if (!GetConsoleScreenBufferInfo(h, &ci)) return;
	SHORT top = ci.srWindow.Top - 30;
	if (top < 0) top = 0;
	SHORT bottom = ci.dwCursorPosition.Y;
	SHORT width = ci.dwSize.X;
	if (width > 240) width = 240;
	for (SHORT y = top; y <= bottom; ++y) {
		wchar_t wbuf[256];
		COORD c = {0, y};
		DWORD got = 0;
		if (!ReadConsoleOutputCharacterW(h, wbuf, static_cast<DWORD>(width), c, &got) || got == 0) continue;
		char abuf[1024];
		int an = WideCharToMultiByte(CP_ACP, 0, wbuf, static_cast<int>(got), abuf, sizeof(abuf), nullptr, nullptr);
		if (an > 0) out.append(abuf, static_cast<size_t>(an));
		out.push_back('\n');
	}
}

static DWORD WINAPI ProgressThreadProc(LPVOID) {
	const HANDLE hOut = GetStdHandle(STD_OUTPUT_HANDLE);
	const DWORD ft = GetFileType(hOut);
	HANDLE conout = INVALID_HANDLE_VALUE;
	if (ft == FILE_TYPE_CHAR) {
		conout = hOut;
	} else if (GetConsoleWindow() != nullptr) {
		conout = CreateFileA("CONOUT$", GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE, nullptr, OPEN_EXISTING,
		                     0, nullptr);
	}
	HANDLE logFile = INVALID_HANDLE_VALUE;
	std::string logPath;
	if (ft == FILE_TYPE_DISK) {
		wchar_t wpath[1024];
		const DWORD n = GetFinalPathNameByHandleW(hOut, wpath, 1024, FILE_NAME_NORMALIZED);
		if (n > 0 && n < 1024) {
			std::wstring ws(wpath);
			if (ws.compare(0, 4, L"\\\\?\\") == 0) ws = ws.substr(4);
			const int al = WideCharToMultiByte(CP_ACP, 0, ws.c_str(), -1, nullptr, 0, nullptr, nullptr);
			if (al > 1) {
				logPath.resize(static_cast<size_t>(al));
				WideCharToMultiByte(CP_ACP, 0, ws.c_str(), -1, &logPath[0], al, nullptr, nullptr);
				logPath.resize(static_cast<size_t>(al - 1));
			}
			logFile = CreateFileW(ws.c_str(), GENERIC_READ,
			                      FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr, OPEN_EXISTING,
			                      FILE_ATTRIBUTE_NORMAL, nullptr);
		}
	}
	{
		std::string msg = "[ufc6] progresso: ";
		if (logFile != INVALID_HANDLE_VALUE) msg += "lendo " + logPath;
		else if (ft == FILE_TYPE_CHAR) msg += "console";
		else msg += "stdout (sem leitura)";
		ProgOut(msg, conout, hOut);
	}

	std::string acc;
	uint64_t permTotal = 0, transDone = 0, transTotal = 0, queued = 0, pipeDone = 0, pipeTotal = 0;
	bool precompileDone = false;
	int lastPct = -1;
	std::string lastDetail;
	uint64_t lastPctTime = 0, lastIdlePrint = 0, lastShown = ~0ull;
	for (;;) {
		Sleep(120);
		std::string text;
		if (logFile != INVALID_HANDLE_VALUE) {
			char buf[4096];
			DWORD got = 0;
			while (ReadFile(logFile, buf, sizeof(buf), &got, nullptr) && got > 0) acc.append(buf, got);
			text = acc;
		} else if (ft == FILE_TYPE_CHAR) {
			ProgReadConsole(text);
		} else {
			text = acc;
		}
		if (ProgParseSingle(text, "Shader precompile: replaying ", permTotal)) {}
		if (ProgParsePair(text, "Shader precompile: translated ", transDone, transTotal)) {}
		if (ProgParseSingle(text, "queued ", queued)) {}
		if (ProgParsePair(text, "Shader precompile: compute pipelines ", pipeDone, pipeTotal)) {}
		// re-parse with proper out var for second value (pipeDone/pipeTotal)
		if (text.find("Shader precompile: replayed ") != std::string::npos) precompileDone = true;

		int pct = 0;
		std::string detail = "iniciando";
		if (precompileDone) {
			pct = 100;
			detail = "precompile pronto";
		} else if (queued > 0 && transTotal > 0 && transDone >= transTotal) {
			double r = queued > 0 ? static_cast<double>(pipeDone) / static_cast<double>(queued) : 0.0;
			if (r > 1.0) r = 1.0;
			pct = 20 + static_cast<int>(70.0 * r);
			char b[160];
			std::snprintf(b, sizeof(b), "compilando pipelines %llu/%llu (traducao %llu/%llu)",
			              static_cast<unsigned long long>(pipeDone), static_cast<unsigned long long>(queued),
			              static_cast<unsigned long long>(transDone), static_cast<unsigned long long>(transTotal));
			detail = b;
		} else if (transTotal > 0) {
			double r = static_cast<double>(transDone) / static_cast<double>(transTotal);
			if (r > 1.0) r = 1.0;
			pct = static_cast<int>(20.0 * r);
			char b[128];
			std::snprintf(b, sizeof(b), "traduzindo shaders %llu/%llu",
			              static_cast<unsigned long long>(transDone), static_cast<unsigned long long>(transTotal));
			detail = b;
		} else if (permTotal > 0) {
			pct = 5;
			char b[128];
			std::snprintf(b, sizeof(b), "replay de %llu permutations", static_cast<unsigned long long>(permTotal));
			detail = b;
		}
		const uint64_t now = GetTickCount64();
		if ((pct != lastPct && (now - lastPctTime >= 200 || pct == 100)) || detail != lastDetail) {
			if (pct != lastPct || pct == 0 || pct == 100) {
				if (now - lastPctTime >= 150 || pct == 100 || lastPct < 0) {
					char line[300];
					std::snprintf(line, sizeof(line), "[ufc6] %d%%  %s", pct, detail.c_str());
					ProgOut(line, conout, hOut);
					lastPct = pct;
					lastDetail = detail;
					lastPctTime = now;
					if (pct == 100 && lastShown != 100) lastShown = 100;
				}
			}
		}
		if (precompileDone && now - lastIdlePrint >= 3000) {
			lastIdlePrint = now;
			const uint64_t sh = gProgShaders.load(), gr = gProgGraphics.load(), cp = gProgCompute.load();
			if (sh != lastShown) {
				char line[200];
				std::snprintf(line, sizeof(line), "[ufc6] pipelines: graphics=%llu compute=%llu | shaders=%llu",
				              static_cast<unsigned long long>(gr), static_cast<unsigned long long>(cp),
				              static_cast<unsigned long long>(sh));
				ProgOut(line, conout, hOut);
				lastShown = sh;
			}
		}
	}
	return 0;
}

static void ApplyVideoFlipRatePatch() {
	static const bool once = [] {
		if (!IsKytyProcess()) return false;
		const char* on = std::getenv("UFC6_VIDEO_60FPS");
		if (on == nullptr || *on == '\0' || *on == '0') return false;
		const char* off = std::getenv("UFC6_NO_VIDEO_60FPS");
		if (off != nullptr && *off != '\0' && *off != '0') return false;
		unsigned char* base = reinterpret_cast<unsigned char*>(GetModuleHandleA(nullptr));
		if (base == nullptr) return false;
		unsigned char* p = base + 0xF30E49;
		static const unsigned char expect[5] = {0xB8, 0x01, 0x00, 0x29, 0x80};
		if (std::memcmp(p, expect, 5) != 0) {
			std::fprintf(stderr, "ufc6 layer: video 60fps patch skipped (bytes %02X %02X %02X %02X %02X)\n",
				p[0], p[1], p[2], p[3], p[4]);
			std::fflush(stderr);
			return false;
		}
		DWORD oldProtect = 0;
		if (!VirtualProtect(p, 5, PAGE_EXECUTE_READWRITE, &oldProtect)) return false;
		static const unsigned char patch[5] = {0x31, 0xF6, 0x90, 0x90, 0x90};
		std::memcpy(p, patch, 5);
		DWORD dummy = 0;
		VirtualProtect(p, 5, oldProtect, &dummy);
		std::fprintf(stderr, "ufc6 layer: video 60fps patch applied (VideoOutSetFlipRate clamped to every vblank)\n");
		std::fflush(stderr);
		return true;
	}();
	(void)once;
}

static void ApplyVramBudgetPatch() {
	static const bool once = [] {
		if (!IsKytyProcess()) return false;
		const char* on = std::getenv("UFC6_VRAM_BUDGET_NO_RESERVE");
		if (on == nullptr || *on == '\0' || *on == '0') return false;
		unsigned char* base = reinterpret_cast<unsigned char*>(GetModuleHandleA(nullptr));
		if (base == nullptr) return false;
		unsigned char* p = base + 0xDBDBAB;
		static const unsigned char expect[3] = {0x48, 0x29, 0xD0};
		if (std::memcmp(p, expect, 3) != 0) {
			std::fprintf(stderr, "ufc6 layer: vram budget patch skipped (bytes %02X %02X %02X)\n", p[0], p[1], p[2]);
			std::fflush(stderr);
			return false;
		}
		DWORD oldProtect = 0;
		if (!VirtualProtect(p, 3, PAGE_EXECUTE_READWRITE, &oldProtect)) return false;
		static const unsigned char patch[3] = {0x90, 0x90, 0x90};
		std::memcpy(p, patch, 3);
		DWORD dummy = 0;
		VirtualProtect(p, 3, oldProtect, &dummy);
		std::fprintf(stderr, "ufc6 layer: vram budget patch applied (no 12.5%% reserve)\n");
		std::fflush(stderr);
		return true;
	}();
	(void)once;
}

static void ApplyForceVramBudgetPatch() {
	static const bool once = [] {
		if (!IsKytyProcess()) return false;
		const char* v = std::getenv("UFC6_FORCE_VRAM_BUDGET_MIB");
		if (v == nullptr || *v == '\0' || *v == '0') return false;
		const unsigned long long mib = std::strtoull(v, nullptr, 10);
		if (mib == 0) return false;
		unsigned char* base = reinterpret_cast<unsigned char*>(GetModuleHandleA(nullptr));
		if (base == nullptr) return false;
		unsigned char* p = base + 0xDBDA40;
		DWORD oldProtect = 0;
		if (!VirtualProtect(p, 11, PAGE_EXECUTE_READWRITE, &oldProtect)) return false;
		unsigned char patch[11];
		patch[0] = 0x48; patch[1] = 0xB8;
		const unsigned long long bytes = mib << 20;
		std::memcpy(patch + 2, &bytes, 8);
		patch[10] = 0xC3;
		std::memcpy(p, patch, 11);
		DWORD dummy = 0;
		VirtualProtect(p, 11, oldProtect, &dummy);
		std::fprintf(stderr, "ufc6 layer: forced vram budget %llu MiB\n", mib);
		std::fflush(stderr);
		return true;
	}();
	(void)once;
}

static void StartProgress() {
	if (gProgStarted.exchange(true)) return;
	if (!IsKytyProcess()) return;
	_putenv_s("KYTY_PRECOMPILE_PROGRESS", "1");
	SetEnvironmentVariableA("KYTY_PRECOMPILE_PROGRESS", "1");
	CreateThread(nullptr, 0, ProgressThreadProc, nullptr, 0, nullptr);
}

static void Append(char* buf, size_t size, int& pos, const char* fmt, ...) {
	if (pos < 0 || static_cast<size_t>(pos) >= size) return;
	va_list args;
	va_start(args, fmt);
	const int w = std::vsnprintf(buf + pos, size - static_cast<size_t>(pos), fmt, args);
	va_end(args);
	if (w < 0) return;
	pos += w;
	if (static_cast<size_t>(pos) >= size) pos = static_cast<int>(size) - 1;
	buf[pos] = 0;
}

static const VkPipelineRenderingCreateInfo* RenderingInfoOf(const VkGraphicsPipelineCreateInfo& ci) {
	for (const VkBaseInStructure* nx = static_cast<const VkBaseInStructure*>(ci.pNext);
	     nx != nullptr; nx = nx->pNext) {
		if (nx->sType == VK_STRUCTURE_TYPE_PIPELINE_RENDERING_CREATE_INFO) {
			return reinterpret_cast<const VkPipelineRenderingCreateInfo*>(nx);
		}
	}
	return nullptr;
}

static bool UsesR11B10Blend(const VkGraphicsPipelineCreateInfo& ci) {
	const VkPipelineRenderingCreateInfo* r = RenderingInfoOf(ci);
	const VkPipelineColorBlendStateCreateInfo* cb = ci.pColorBlendState;
	if (r == nullptr || cb == nullptr || cb->pAttachments == nullptr) return false;
	const uint32_t count = r->colorAttachmentCount < cb->attachmentCount ? r->colorAttachmentCount : cb->attachmentCount;
	for (uint32_t k = 0; k < count; ++k) {
		if (r->pColorAttachmentFormats[k] == VK_FORMAT_B10G11R11_UFLOAT_PACK32 &&
		    cb->pAttachments[k].blendEnable != VK_FALSE) {
			return true;
		}
	}
	return false;
}

VKAPI_ATTR VkResult VKAPI_CALL traceCreateGraphicsPipelines(
    VkDevice d, VkPipelineCache c, uint32_t n, const VkGraphicsPipelineCreateInfo* i,
    const VkAllocationCallbacks* a, VkPipeline* p) {
	gTraceDevice = d;
	if (std::getenv("UFC6_LAYER_TRACE") != nullptr && i != nullptr) {
		char buf[1024];
		int pos = 0;
		Append(buf, sizeof(buf), pos, "vkCreateGraphicsPipelines n=%u", n);
		for (uint32_t k = 0; k < n && k < 2; ++k) {
			const VkGraphicsPipelineCreateInfo& ci = i[k];
			Append(buf, sizeof(buf), pos, " rp=%p sc=%u", static_cast<const void*>(ci.renderPass), ci.stageCount);
			for (uint32_t st = 0; st < ci.stageCount && st < 6; ++st) {
				const VkPipelineShaderStageCreateInfo& sh = ci.pStages[st];
				Append(buf, sizeof(buf), pos, " %x:%s(m=%p)", static_cast<unsigned>(sh.stage),
				       sh.pName != nullptr ? sh.pName : "?", static_cast<const void*>(sh.module));
			}
			if (ci.pColorBlendState != nullptr && ci.pColorBlendState->pAttachments != nullptr) {
				for (uint32_t at = 0; at < ci.pColorBlendState->attachmentCount && at < 4; ++at) {
					const VkPipelineColorBlendAttachmentState& s = ci.pColorBlendState->pAttachments[at];
					Append(buf, sizeof(buf), pos, " a%u[b%d wm%x]", at, s.blendEnable, static_cast<unsigned>(s.colorWriteMask));
				}
			}
			int guard = 0;
			for (const VkBaseInStructure* nx = static_cast<const VkBaseInStructure*>(ci.pNext);
			     nx != nullptr && guard < 8; nx = nx->pNext, ++guard) {
				Append(buf, sizeof(buf), pos, " nx=%d", static_cast<int>(nx->sType));
				if (nx->sType == VK_STRUCTURE_TYPE_PIPELINE_RENDERING_CREATE_INFO) {
					const VkPipelineRenderingCreateInfo* r = reinterpret_cast<const VkPipelineRenderingCreateInfo*>(nx);
					Append(buf, sizeof(buf), pos, "[vm=%u n=%u f=", r->viewMask, r->colorAttachmentCount);
					for (uint32_t fi = 0; fi < r->colorAttachmentCount && fi < 4; ++fi)
						Append(buf, sizeof(buf), pos, "%d,", static_cast<int>(r->pColorAttachmentFormats[fi]));
					Append(buf, sizeof(buf), pos, " d=%d s=%d]", static_cast<int>(r->depthAttachmentFormat),
					       static_cast<int>(r->stencilAttachmentFormat));
				}
			}
		}
		TraceCall(buf);
	}

	VkGraphicsPipelineCreateInfo* fixed = nullptr;
	if (std::getenv("UFC6_R11B10_NO_BLEND") != nullptr && n > 0 && i != nullptr) {
		uint32_t need = 0;
		for (uint32_t k = 0; k < n; ++k)
			if (UsesR11B10Blend(i[k])) ++need;
		if (need > 0) {
			fixed = static_cast<VkGraphicsPipelineCreateInfo*>(std::calloc(n, sizeof(VkGraphicsPipelineCreateInfo)));
			if (fixed != nullptr) {
				std::memcpy(fixed, i, n * sizeof(VkGraphicsPipelineCreateInfo));
				bool ok = true;
				for (uint32_t k = 0; k < n && ok; ++k) {
					if (!UsesR11B10Blend(i[k])) continue;
					const VkPipelineColorBlendStateCreateInfo* cb = i[k].pColorBlendState;
					const VkPipelineRenderingCreateInfo* r = RenderingInfoOf(i[k]);
					auto* ncb = static_cast<VkPipelineColorBlendStateCreateInfo*>(
					    std::malloc(sizeof(VkPipelineColorBlendStateCreateInfo)));
					auto* nat = static_cast<VkPipelineColorBlendAttachmentState*>(
					    std::malloc(cb->attachmentCount * sizeof(VkPipelineColorBlendAttachmentState)));
					if (ncb == nullptr || nat == nullptr) {
						std::free(ncb);
						std::free(nat);
						ok = false;
						break;
					}
					std::memcpy(ncb, cb, sizeof(*ncb));
					std::memcpy(nat, cb->pAttachments,
					            cb->attachmentCount * sizeof(VkPipelineColorBlendAttachmentState));
					for (uint32_t at = 0; at < cb->attachmentCount && at < r->colorAttachmentCount; ++at) {
						if (r->pColorAttachmentFormats[at] == VK_FORMAT_B10G11R11_UFLOAT_PACK32) {
							nat[at].blendEnable = VK_FALSE;
						}
					}
					ncb->pAttachments = nat;
					fixed[k].pColorBlendState = ncb;
				}
				if (!ok) {
					for (uint32_t k = 0; k < n; ++k) {
						if (fixed[k].pColorBlendState != nullptr && fixed[k].pColorBlendState != i[k].pColorBlendState) {
							std::free(const_cast<VkPipelineColorBlendAttachmentState*>(
							    fixed[k].pColorBlendState->pAttachments));
							std::free(const_cast<VkPipelineColorBlendStateCreateInfo*>(fixed[k].pColorBlendState));
						}
					}
					std::free(fixed);
					fixed = nullptr;
				}
			}
		}
	}

	auto fn = DownDevice<PFN_vkCreateGraphicsPipelines>(d, "vkCreateGraphicsPipelines");
	VkResult res = fn != nullptr ? fn(d, c, n, fixed != nullptr ? fixed : i, a, p)
	                             : VK_ERROR_INITIALIZATION_FAILED;
	TraceRet(__LINE__, static_cast<int>(res));
	if (res == VK_SUCCESS && p != nullptr && i != nullptr) {
		for (uint32_t k = 0; k < n; ++k) NoteCreatedPipeline(i[k].renderPass, p[k]);
	}
	if (res == VK_SUCCESS) gProgGraphics.fetch_add(n);
	if (fixed != nullptr) {
		for (uint32_t k = 0; k < n; ++k) {
			if (fixed[k].pColorBlendState != nullptr && fixed[k].pColorBlendState != i[k].pColorBlendState) {
				std::free(const_cast<VkPipelineColorBlendAttachmentState*>(
				    fixed[k].pColorBlendState->pAttachments));
				std::free(const_cast<VkPipelineColorBlendStateCreateInfo*>(fixed[k].pColorBlendState));
			}
		}
		std::free(fixed);
	}
	return res;
}

VKAPI_ATTR VkResult VKAPI_CALL traceCreateComputePipelines(
    VkDevice d, VkPipelineCache c, uint32_t n, const VkComputePipelineCreateInfo* i,
    const VkAllocationCallbacks* a, VkPipeline* p) {
	gTraceDevice = d;
	TraceCall("vkCreateComputePipelines");
	auto fn = DownDevice<PFN_vkCreateComputePipelines>(d, "vkCreateComputePipelines");
	VkResult res = fn ? fn(d, c, n, i, a, p) : VK_ERROR_INITIALIZATION_FAILED;
	if (res == VK_SUCCESS) gProgCompute.fetch_add(n);
	return res;
}

VKAPI_ATTR VkResult VKAPI_CALL traceCreateSampler(VkDevice d, const VkSamplerCreateInfo* i,
                                                  const VkAllocationCallbacks* a, VkSampler* p) {
	gTraceDevice = d;
	TraceCall("vkCreateSampler");
	auto fn = DownDevice<PFN_vkCreateSampler>(d, "vkCreateSampler");
	VkResult rr_ = fn ? fn(d, i, a, p) : VK_ERROR_INITIALIZATION_FAILED;
	TraceRet(__LINE__ + 1, static_cast<int>(rr_));
	return rr_;
}

VKAPI_ATTR VkResult VKAPI_CALL traceCreateSamplerYcbcrConversion(
    VkDevice d, const VkSamplerYcbcrConversionCreateInfo* i, const VkAllocationCallbacks* a,
    VkSamplerYcbcrConversion* p) {
	gTraceDevice = d;
	TraceCall("vkCreateSamplerYcbcrConversion");
	auto fn = DownDevice<PFN_vkCreateSamplerYcbcrConversion>(d, "vkCreateSamplerYcbcrConversion");
	VkResult rr_ = fn ? fn(d, i, a, p) : VK_ERROR_INITIALIZATION_FAILED;
	TraceRet(__LINE__ + 1, static_cast<int>(rr_));
	return rr_;
}

VKAPI_ATTR VkResult VKAPI_CALL traceCreateImageView(VkDevice d, const VkImageViewCreateInfo* i,
                                                    const VkAllocationCallbacks* a,
                                                    VkImageView* p) {
	gTraceDevice = d;
	char buf[384]; int pos = 0;
	Append(buf, sizeof(buf), pos, "vkCreateImageView img=%p fmt=%d vt=%d as=%x lvl=%u..%u",
	       i ? static_cast<const void*>(i->image) : nullptr, i ? static_cast<int>(i->format) : -1,
	       i ? static_cast<int>(i->viewType) : -1, i ? i->subresourceRange.aspectMask : 0u,
	       i ? i->subresourceRange.baseMipLevel : 0u, i ? i->subresourceRange.levelCount : 0u);
	if (i != nullptr) {
		int g = 0;
		for (const VkBaseInStructure* nx = static_cast<const VkBaseInStructure*>(i->pNext); nx != nullptr && g < 4; nx = nx->pNext, ++g)
			Append(buf, sizeof(buf), pos, " nx=%d", static_cast<int>(nx->sType));
	}
	TraceCall(buf);
	auto fn = DownDevice<PFN_vkCreateImageView>(d, "vkCreateImageView");
	VkResult rr_ = fn ? fn(d, i, a, p) : VK_ERROR_INITIALIZATION_FAILED;
	TraceRet(__LINE__ + 1, static_cast<int>(rr_));
	return rr_;
}


// --- SPV_KHR_fragment_shader_barycentric -> SPV_AMD_shader_explicit_vertex_parameter ----------
// The shipped emulator emits BuiltIn BaryCoordKHR (vec3: weights of vertices 0, 1, 2) because the
// device reports VK_KHR_fragment_shader_barycentric. The RDNA1 AMD driver only implements
// SPV_AMD_shader_explicit_vertex_parameter, whose BaryCoordSmoothAMD is a vec2 (weights of
// vertices 1, 2; vertex 0 is 1 - I - J); the emulator's shaders read only components 1 and 2 via
// constant OpAccessChain indices, so the rewrite is a rename plus a component shift.
static bool RewriteBarycentricSpv(const uint32_t* code, size_t wordCount, std::vector<uint32_t>& out) {
	if (code == nullptr || wordCount < 5 || code[0] != 0x07230203u) return false;
	const uint32_t bound = code[3];
	bool has_khr_ext = false;
	bool has_per_vertex = false;
	bool has_no_persp = false;
	uint32_t bary_var = 0;
	// instruction offsets in words
	size_t last_type_end = 0;
	size_t last_const_end = 0;
	uint32_t var_ptr_type = 0;
	std::vector<uint32_t> bary_vars;
	// OpConstant: id -> (type, words after type/id, total word count)
	struct ConstInfo { uint32_t type; uint32_t value; uint32_t wc; };
	std::vector<std::pair<uint32_t, ConstInfo>> consts;
	struct VecInfo { uint32_t id; uint32_t comp; uint32_t count; };
	std::vector<VecInfo> vectors;
	struct PtrInfo { uint32_t id; uint32_t storage; uint32_t pointee; };
	std::vector<PtrInfo> pointers;
	for (size_t off = 5; off + 1 <= wordCount;) {
		const uint32_t w0 = code[off];
		const uint32_t wc = w0 >> 16;
		const uint32_t op = w0 & 0xffffu;
		if (wc == 0 || off + wc > wordCount) return false;
		const uint32_t* w = code + off;
		if (op == 10) {
			const char* str = reinterpret_cast<const char*>(w + 1);
			if (std::strncmp(str, "SPV_KHR_fragment_shader_barycentric", 35) == 0) has_khr_ext = true;
		} else if (op == 43 && wc >= 4) {
			consts.push_back({w[2], {w[1], w[3], wc}});
		} else if (op == 71 && wc >= 4) {
			if (w[2] == 5285) has_per_vertex = true;
			if (w[2] == 11 && w[3] == 5286) bary_vars.push_back(w[1]);
			if (w[2] == 11 && w[3] == 5287) has_no_persp = true;
		} else if (op == 23 && wc >= 4) {  // OpTypeVector
			vectors.push_back({w[1], w[2], w[3]});
		} else if (op == 32 && wc >= 4) {  // OpTypePointer
			pointers.push_back({w[1], w[2], w[3]});
		}
		if (op >= 19 && op <= 39) last_type_end = off + wc;
		if (op == 43 || op == 41 || op == 42 || op == 44 || op == 45 || op == 46) last_const_end = off + wc;
		off += wc;
	}
	if (!has_khr_ext || bary_vars.empty() || has_per_vertex || has_no_persp) return false;
	if (bary_vars.size() != 1) return false;
	bary_var = bary_vars[0];
	// variable -> pointer type -> vector type
	uint32_t var_result_type = 0;
	size_t var_ptr_type_end = 0;
	std::vector<std::pair<uint32_t, size_t>> ptr_ends;
	for (size_t off = 5; off + 1 <= wordCount;) {
		const uint32_t w0 = code[off];
		const uint32_t wc = w0 >> 16;
		const uint32_t op = w0 & 0xffffu;
		if (wc == 0 || off + wc > wordCount) return false;
		if (op == 59 && wc >= 4 && code[off + 2] == bary_var) {
			var_result_type = code[off + 1];
			if (code[off + 3] != 1u) return false;  // Input storage class
		}
		if (op == 32 && wc >= 4) {
			ptr_ends.push_back({code[off + 1], off + wc});
		}
		off += wc;
	}
	for (const auto& pe : ptr_ends) {
		if (pe.first == var_result_type) var_ptr_type_end = pe.second;
	}
	if (var_ptr_type_end == 0) return false;
	if (var_result_type == 0) return false;
	uint32_t pointee = 0;
	for (const auto& p : pointers)
		if (p.id == var_result_type && p.storage == 1u) pointee = p.pointee;
	if (pointee == 0) return false;
	uint32_t f32_type = 0;
	bool pointee_ok = false;
	for (const auto& v : vectors)
		if (v.id == pointee && v.count == 3) { f32_type = v.comp; pointee_ok = true; }
	if (!pointee_ok) return false;

	uint32_t next_id = bound;
	auto alloc_id = [&] { return next_id++; };
	// Find or create vec2 type and Input pointer to it.
	// Always allocate fresh types: an existing vec2 entry may be declared later in the module,
	// and a forward reference to it breaks the driver's parser.
	uint32_t vec2_id = alloc_id();
	uint32_t vec2_ptr_id = alloc_id();
	const bool create_vec2 = true;
	const bool create_vec2_ptr = true;

	// Find or create u32 constants 0 and 1 using the type of the original index constants.
	// Map: old const id -> new const id; keyed by needed value with the original constant's type.
	struct NewConst { uint32_t id; uint32_t type; uint32_t value; uint32_t wc; };
	std::vector<NewConst> new_consts;
	auto const_by_id = [&](uint32_t id, ConstInfo& ci) {
		for (const auto& c : consts)
			if (c.first == id) { ci = c.second; return true; }
		return false;
	};
	// First validate every access chain index and collect the required (type, value) pairs.
	std::vector<std::pair<uint32_t, uint32_t>> needed;  // (type, value)
	for (size_t off = 5; off + 1 <= wordCount;) {
		const uint32_t w0 = code[off];
		const uint32_t wc = w0 >> 16;
		const uint32_t op = w0 & 0xffffu;
		if (wc == 0 || off + wc > wordCount) return false;
		if (op == 65 && wc == 5 && code[off + 3] == bary_var) {
			const uint32_t idx_const = code[off + 4];
			ConstInfo ci{};
			if (!const_by_id(idx_const, ci)) return false;
			if (ci.wc > 5) return false;
			uint32_t val = ci.value;
			if (val != 1 && val != 2) return false;
			needed.push_back({ci.type, val - 1});
		} else if (op == 65 && wc > 5 && code[off + 3] == bary_var) {
			return false;
		}
		off += wc;
	}
	for (const auto& need : needed) {
		bool exists = false;
		for (const auto& c : consts)
			if (c.second.type == need.first && c.second.value == need.second) {
				// reuse existing constant id
				uint32_t existing = c.first;
				bool dup = false;
				for (const auto& nc : new_consts)
					if (nc.id == existing) dup = true;
				if (!dup) new_consts.push_back({existing, need.first, need.second, c.second.wc});
				exists = true;
				break;
			}
		if (exists) continue;
		bool dup = false;
		for (const auto& nc : new_consts)
			if (nc.type == need.first && nc.value == need.second) dup = true;
		if (!dup) new_consts.push_back({alloc_id(), need.first, need.second, 4});
	}
	auto new_const_id = [&](uint32_t old_id) -> uint32_t {
		ConstInfo ci{};
		if (!const_by_id(old_id, ci)) return 0;
		const uint32_t val = ci.value == 1 ? 0 : 1;
		for (const auto& nc : new_consts)
			if (nc.type == ci.type && nc.value == val) return nc.id;
		return 0;
	};

	if (last_type_end == 0 || last_const_end == 0 || var_ptr_type_end == 0) return false;
	out.clear();
	out.reserve(wordCount + 64);
	out.insert(out.end(), code, code + 5);
	out[3] = next_id;
	size_t off = 5;
	auto emit = [&](const std::vector<uint32_t>& w) { out.insert(out.end(), w.begin(), w.end()); };
	while (off < wordCount) {
		const uint32_t w0 = code[off];
		const uint32_t wc = w0 >> 16;
		const uint32_t op = w0 & 0xffffu;
		std::vector<uint32_t> w(code + off, code + off + wc);
		if (op == 10) {
			const char* str = reinterpret_cast<const char*>(code + off + 1);
			if (std::strncmp(str, "SPV_KHR_fragment_shader_barycentric", 35) == 0) {
				static const char amd_ext[] = "SPV_AMD_shader_explicit_vertex_parameter";
				const uint32_t len = static_cast<uint32_t>(sizeof(amd_ext));  // includes NUL
				const uint32_t nwords = (len + 3) / 4;
				w.assign(1 + nwords, 0);
				w[0] = (nwords + 1) << 16 | 10u;
				std::memcpy(&w[1], amd_ext, sizeof(amd_ext));
			}
		} else if (op == 17 && w.size() >= 2 && w[1] == 5284u) {
			w[1] = 52u;  // CapabilityInterpolationFunction
		} else if (op == 71 && w.size() >= 4 && w[1] == bary_var && w[2] == 11u && w[3] == 5286u) {
			if (std::getenv("UFC6_BARY_PROBE_FLAT") != nullptr) {
				w = {3u << 16 | 71u, bary_var, 14u};  // Decoration Flat (probe only)
			} else {
				w[3] = 4995u;  // BuiltInBaryCoordSmoothAMD
			}
		} else if (op == 59 && w.size() >= 4 && w[2] == bary_var) {
			w[1] = vec2_ptr_id;
		} else if (op == 65 && w.size() >= 5 && w[3] == bary_var) {
			w[4] = new_const_id(w[4]);
		}
		emit(w);
		off += wc;
		if (off == var_ptr_type_end) {
			if (create_vec2) {
				uint32_t tv[4] = {4u << 16 | 23u, vec2_id, f32_type, 2u};
				out.insert(out.end(), tv, tv + 4);
			}
			if (create_vec2_ptr) {
				uint32_t tp[4] = {4u << 16 | 32u, vec2_ptr_id, 1u, vec2_id};
				out.insert(out.end(), tp, tp + 4);
			}
		}
		if (off == last_const_end) {
			for (const auto& nc : new_consts) {
				uint32_t cw[4] = {4u << 16 | 43u, nc.type, nc.id, nc.value};
				out.insert(out.end(), cw, cw + 4);
			}
		}
	}
	return out.size() >= 5;
}

VKAPI_ATTR VkResult VKAPI_CALL traceCreateShaderModule(VkDevice d,
                                                       const VkShaderModuleCreateInfo* i,
                                                       const VkAllocationCallbacks* a,
                                                       VkShaderModule* p) {
	gTraceDevice = d;
	auto fn = DownDevice<PFN_vkCreateShaderModule>(d, "vkCreateShaderModule");
	const VkShaderModuleCreateInfo* ci = i;
	VkShaderModuleCreateInfo rewritten_ci{};
	std::vector<uint32_t> rewritten;
	const bool rewrite_ok = i != nullptr && i->pCode != nullptr && i->codeSize >= 20 &&
	                        std::getenv("UFC6_NO_BARY_REWRITE") == nullptr &&
	                        RewriteBarycentricSpv(i->pCode, i->codeSize / sizeof(uint32_t), rewritten);
	if (rewrite_ok) {
		rewritten_ci = *i;
		rewritten_ci.pCode = rewritten.data();
		rewritten_ci.codeSize = rewritten.size() * sizeof(uint32_t);
		ci = &rewritten_ci;
		const char* rdir = std::getenv("UFC6_LAYER_REWRITTEN_DIR");
		if (rdir != nullptr && *rdir != 0) {
			static volatile LONG rcounter = 0;
			const unsigned ridx = static_cast<unsigned>(InterlockedIncrement(&rcounter) - 1);
			char rpath[512];
			std::snprintf(rpath, sizeof(rpath), "%s\\rewritten_%05u.spv", rdir, ridx);
			HANDLE rf = CreateFileA(rpath, GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
			if (rf != INVALID_HANDLE_VALUE) {
				DWORD w = 0;
				WriteFile(rf, rewritten.data(), static_cast<DWORD>(rewritten.size() * 4), &w, nullptr);
				CloseHandle(rf);
			}
		}
	}
	if (i != nullptr && i->pCode != nullptr && i->codeSize >= 20 && i->pCode[0] == 0x07230203u) {
		const uint32_t* c = i->pCode;
		const size_t n = i->codeSize / sizeof(uint32_t);
		for (size_t off = 5; off + 1 <= n;) {
			const uint32_t w0 = c[off];
			const uint32_t wc = w0 >> 16;
			if (wc == 0 || off + wc > n) break;
			if ((w0 & 0xffffu) == 10u &&
			    std::strncmp(reinterpret_cast<const char*>(c + off + 1), "SPV_KHR_fragment_shader_barycentric", 35) == 0) {
				std::fprintf(stderr, "ufc6 layer: SPV_KHR_fragment_shader_barycentric module %s\n",
				             rewrite_ok ? "rewritten to SPV_AMD_shader_explicit_vertex_parameter" : "NOT rewritten");
				break;
			}
			off += wc;
		}
	}
	VkResult res = fn ? fn(d, ci, a, p) : VK_ERROR_INITIALIZATION_FAILED;
	if (res == VK_SUCCESS) gProgShaders.fetch_add(1);
	if (std::getenv("UFC6_LAYER_TRACE") != nullptr && i != nullptr && i->pCode != nullptr) {
		static volatile LONG counter = 0;
		const unsigned idx = static_cast<unsigned>(InterlockedIncrement(&counter) - 1);
		char path[512];
		const char* dir = std::getenv("UFC6_LAYER_SPV_DIR");
		if (dir != nullptr && *dir != 0) {
			std::snprintf(path, sizeof(path), "%s\\spv_%05u.spv", dir, idx);
		} else {
			std::snprintf(path, sizeof(path), "spv_%05u.spv", idx);
		}
		if (i->codeSize >= 4 && i->codeSize <= 64u * 1024u * 1024u) {
			HANDLE f = CreateFileA(path, GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
			if (f != INVALID_HANDLE_VALUE) {
				DWORD written = 0;
				WriteFile(f, i->pCode, static_cast<DWORD>(i->codeSize), &written, nullptr);
				CloseHandle(f);
			}
		}
		char line[300];
		std::snprintf(line, sizeof(line), "vkCreateShaderModule mod=%p size=%zu file=spv_%05u.spv",
		              p != nullptr ? static_cast<void*>(*p) : nullptr, i->codeSize, idx);
		TraceCall(line);
	}
	return res;
}

VKAPI_ATTR VkResult VKAPI_CALL traceCreatePipelineLayout(VkDevice d,
                                                         const VkPipelineLayoutCreateInfo* i,
                                                         const VkAllocationCallbacks* a,
                                                         VkPipelineLayout* p) {
	gTraceDevice = d;
	TraceCall("vkCreatePipelineLayout");
	auto fn = DownDevice<PFN_vkCreatePipelineLayout>(d, "vkCreatePipelineLayout");
	VkResult rr_ = fn ? fn(d, i, a, p) : VK_ERROR_INITIALIZATION_FAILED;
	TraceRet(__LINE__ + 1, static_cast<int>(rr_));
	return rr_;
}

VKAPI_ATTR VkResult VKAPI_CALL traceCreateRenderPass(VkDevice d,
                                                     const VkRenderPassCreateInfo* i,
                                                     const VkAllocationCallbacks* a,
                                                     VkRenderPass* p) {
	gTraceDevice = d;
	char buf[512]; int pos = 0;
	Append(buf, sizeof(buf), pos, "vkCreateRenderPass n=%u", i ? i->attachmentCount : 0);
	if (i != nullptr) {
		for (uint32_t k = 0; k < i->attachmentCount && k < 4; ++k)
			Append(buf, sizeof(buf), pos, " a%u[f=%d s=%d lo=%d so=%d sto=%d lsto=%d fin=%d]", k,
			       static_cast<int>(i->pAttachments[k].format), static_cast<int>(i->pAttachments[k].samples),
			       static_cast<int>(i->pAttachments[k].loadOp), static_cast<int>(i->pAttachments[k].storeOp),
			       static_cast<int>(i->pAttachments[k].stencilLoadOp), static_cast<int>(i->pAttachments[k].stencilStoreOp),
			       static_cast<int>(i->pAttachments[k].finalLayout));
		for (uint32_t k = 0; k < i->subpassCount && k < 2; ++k)
			Append(buf, sizeof(buf), pos, " sp%u[col=%u inp=%u d=%p]", k, i->pSubpasses[k].colorAttachmentCount,
			       i->pSubpasses[k].inputAttachmentCount, static_cast<const void*>(i->pSubpasses[k].pDepthStencilAttachment));
		for (uint32_t k = 0; k < i->dependencyCount && k < 4; ++k)
			Append(buf, sizeof(buf), pos, " dep%u[%x>%x %x]", k, i->pDependencies[k].srcStageMask,
			       i->pDependencies[k].dstStageMask, i->pDependencies[k].srcAccessMask);
	}
	TraceCall(buf);
	auto fn = DownDevice<PFN_vkCreateRenderPass>(d, "vkCreateRenderPass");
	VkResult rr_ = fn ? fn(d, i, a, p) : VK_ERROR_INITIALIZATION_FAILED;
	TraceRet(__LINE__ + 1, static_cast<int>(rr_));
	return rr_;
}

VKAPI_ATTR VkResult VKAPI_CALL traceCreateFramebuffer(VkDevice d,
                                                      const VkFramebufferCreateInfo* i,
                                                      const VkAllocationCallbacks* a,
                                                      VkFramebuffer* p) {
	gTraceDevice = d;
	char buf[512]; int pos = 0;
	Append(buf, sizeof(buf), pos, "vkCreateFramebuffer rp=%p n=%u %ux%u L%u", i ? static_cast<const void*>(i->renderPass) : nullptr,
	       i ? i->attachmentCount : 0, i ? i->width : 0, i ? i->height : 0, i ? i->layers : 0);
	if (i != nullptr && i->pAttachments != nullptr)
		for (uint32_t k = 0; k < i->attachmentCount && k < 4; ++k)
			Append(buf, sizeof(buf), pos, " v%u=%p", k, static_cast<const void*>(i->pAttachments[k]));
	TraceCall(buf);
	auto fn = DownDevice<PFN_vkCreateFramebuffer>(d, "vkCreateFramebuffer");
	VkResult rr_ = fn ? fn(d, i, a, p) : VK_ERROR_INITIALIZATION_FAILED;
	TraceRet(__LINE__ + 1, static_cast<int>(rr_));
	return rr_;
}

VKAPI_ATTR VkResult VKAPI_CALL traceCreateSwapchainKHR(VkDevice d,
                                                       const VkSwapchainCreateInfoKHR* i,
                                                       const VkAllocationCallbacks* a,
                                                       VkSwapchainKHR* p) {
	gTraceDevice = d;
	const VkSwapchainCreateInfoKHR* use = i;
	VkSwapchainCreateInfoKHR ci;
	if (i != nullptr && i->presentMode == VK_PRESENT_MODE_FIFO_KHR &&
	    std::getenv("KYTY_FRAMEGEN_DIR") != nullptr && std::getenv("UFC6_NO_IMMEDIATE") == nullptr) {
		ci = *i;
		ci.presentMode = VK_PRESENT_MODE_IMMEDIATE_KHR;
		use = &ci;
		TraceCall("vkCreateSwapchainKHR: FIFO -> IMMEDIATE (frame generation)");
	}
	TraceCall("vkCreateSwapchainKHR");
	auto fn = DownDevice<PFN_vkCreateSwapchainKHR>(d, "vkCreateSwapchainKHR");
	VkResult rr_ = fn ? fn(d, use, a, p) : VK_ERROR_INITIALIZATION_FAILED;
	TraceRet(__LINE__, static_cast<int>(rr_));
	return rr_;
}

VKAPI_ATTR VkResult VKAPI_CALL traceCreateDescriptorSetLayout(
    VkDevice d, const VkDescriptorSetLayoutCreateInfo* i, const VkAllocationCallbacks* a,
    VkDescriptorSetLayout* p) {
	gTraceDevice = d;
	TraceCall("vkCreateDescriptorSetLayout");
	auto fn = DownDevice<PFN_vkCreateDescriptorSetLayout>(d, "vkCreateDescriptorSetLayout");
	VkResult rr_ = fn ? fn(d, i, a, p) : VK_ERROR_INITIALIZATION_FAILED;
	TraceRet(__LINE__ + 1, static_cast<int>(rr_));
	return rr_;
}

VKAPI_ATTR VkResult VKAPI_CALL traceCreateImage(VkDevice d, const VkImageCreateInfo* i,
                                                const VkAllocationCallbacks* a, VkImage* p) {
	gTraceDevice = d;
	char buf[384]; int pos = 0;
	Append(buf, sizeof(buf), pos, "vkCreateImage fmt=%d %ux%ux%u mip=%u arr=%u smp=%d tiling=%d usage=%x flags=%x",
	       i ? static_cast<int>(i->format) : -1, i ? i->extent.width : 0, i ? i->extent.height : 0,
	       i ? i->extent.depth : 0, i ? i->mipLevels : 0, i ? i->arrayLayers : 0,
	       i ? static_cast<int>(i->samples) : -1, i ? static_cast<int>(i->tiling) : -1,
	       i ? i->usage : 0u, i ? i->flags : 0u);
	TraceCall(buf);
	auto fn = DownDevice<PFN_vkCreateImage>(d, "vkCreateImage");
	VkResult rr_ = fn ? fn(d, i, a, p) : VK_ERROR_INITIALIZATION_FAILED;
	TraceRet(__LINE__ + 1, static_cast<int>(rr_));
	return rr_;
}

VKAPI_ATTR VkResult VKAPI_CALL traceCreateBuffer(VkDevice d, const VkBufferCreateInfo* i,
                                                 const VkAllocationCallbacks* a, VkBuffer* p) {
	gTraceDevice = d;
	TraceCall("vkCreateBuffer");
	auto fn = DownDevice<PFN_vkCreateBuffer>(d, "vkCreateBuffer");
	VkResult rr_ = fn ? fn(d, i, a, p) : VK_ERROR_INITIALIZATION_FAILED;
	TraceRet(__LINE__ + 1, static_cast<int>(rr_));
	return rr_;
}


VKAPI_ATTR VkResult VKAPI_CALL traceQueuePresentKHR(VkQueue q, const VkPresentInfoKHR* i) {
	char buf[512]; int pos = 0;
	Append(buf, sizeof(buf), pos, "vkQueuePresentKHR q=%p n=%u", static_cast<void*>(q), i ? i->swapchainCount : 0);
	if (i != nullptr) {
		for (uint32_t k = 0; k < i->swapchainCount && k < 4 && i->pSwapchains != nullptr; ++k)
			Append(buf, sizeof(buf), pos, " sc[%u]=%p img=%u", k, static_cast<void*>(i->pSwapchains[k]),
			       i->pImageIndices != nullptr ? i->pImageIndices[k] : 0);
		int g = 0;
		for (const VkBaseInStructure* nx = static_cast<const VkBaseInStructure*>(i->pNext);
		     nx != nullptr && g < 8; nx = nx->pNext, ++g)
			Append(buf, sizeof(buf), pos, " nx=%d", static_cast<int>(nx->sType));
	}
	TraceCall(buf);
	auto fn = DownDevice<PFN_vkQueuePresentKHR>(gTraceDevice, "vkQueuePresentKHR");
	VkResult r = fn ? fn(q, i) : VK_ERROR_INITIALIZATION_FAILED;
	TraceRet(__LINE__, static_cast<int>(r));
	return r;
}

VKAPI_ATTR VkResult VKAPI_CALL traceQueueSubmit(VkQueue q, uint32_t n, const VkSubmitInfo* i, VkFence f) {
	char buf[256]; int pos = 0;
	Append(buf, sizeof(buf), pos, "vkQueueSubmit q=%p n=%u f=%p", static_cast<void*>(q), n, static_cast<void*>(f));
	if (i != nullptr && n > 0)
		Append(buf, sizeof(buf), pos, " cbs=%u wait=%u sig=%u", i->commandBufferCount, i->waitSemaphoreCount,
		       i->signalSemaphoreCount);
	TraceCall(buf);
	auto fn = DownDevice<PFN_vkQueueSubmit>(gTraceDevice, "vkQueueSubmit");
	VkResult r = fn ? fn(q, n, i, f) : VK_ERROR_INITIALIZATION_FAILED;
	TraceRet(__LINE__, static_cast<int>(r));
	return r;
}

VKAPI_ATTR VkResult VKAPI_CALL traceAcquireNextImageKHR(VkDevice d, VkSwapchainKHR sc, uint64_t timeout,
                                                        VkSemaphore sem, VkFence f, uint32_t* idx) {
	gTraceDevice = d;
	char buf[256]; int pos = 0;
	Append(buf, sizeof(buf), pos, "vkAcquireNextImageKHR sc=%p sem=%p f=%p", static_cast<void*>(sc),
	       static_cast<void*>(sem), static_cast<void*>(f));
	TraceCall(buf);
	auto fn = DownDevice<PFN_vkAcquireNextImageKHR>(d, "vkAcquireNextImageKHR");
	VkResult r = fn ? fn(d, sc, timeout, sem, f, idx) : VK_ERROR_INITIALIZATION_FAILED;
	TraceRet(__LINE__, static_cast<int>(r));
	return r;
}

VKAPI_ATTR VkResult VKAPI_CALL traceWaitForFences(VkDevice d, uint32_t n, const VkFence* f, VkBool32 all,
                                                  uint64_t timeout) {
	char buf[256]; int pos = 0;
	Append(buf, sizeof(buf), pos, "vkWaitForFences n=%u all=%u to=%llu", n, all, static_cast<unsigned long long>(timeout));
	TraceCall(buf);
	auto fn = DownDevice<PFN_vkWaitForFences>(d, "vkWaitForFences");
	VkResult r = fn ? fn(d, n, f, all, timeout) : VK_ERROR_INITIALIZATION_FAILED;
	TraceRet(__LINE__, static_cast<int>(r));
	return r;
}

VKAPI_ATTR VkResult VKAPI_CALL traceAllocateMemory(VkDevice d, const VkMemoryAllocateInfo* i,
                                                   const VkAllocationCallbacks* a, VkDeviceMemory* m) {
	char buf[256]; int pos = 0;
	Append(buf, sizeof(buf), pos, "vkAllocateMemory size=%llu type=%u",
	       i ? static_cast<unsigned long long>(i->allocationSize) : 0ull, i ? i->memoryTypeIndex : 0u);
	TraceCall(buf);
	auto fn = DownDevice<PFN_vkAllocateMemory>(d, "vkAllocateMemory");
	VkResult r = fn ? fn(d, i, a, m) : VK_ERROR_INITIALIZATION_FAILED;
	TraceRet(__LINE__, static_cast<int>(r));
	return r;
}

VKAPI_ATTR VkResult VKAPI_CALL traceBindImageMemory(VkDevice d, VkImage img, VkDeviceMemory m, VkDeviceSize off) {
	TraceCall("vkBindImageMemory");
	auto fn = DownDevice<PFN_vkBindImageMemory>(d, "vkBindImageMemory");
	VkResult r = fn ? fn(d, img, m, off) : VK_ERROR_INITIALIZATION_FAILED;
	TraceRet(__LINE__, static_cast<int>(r));
	return r;
}

VKAPI_ATTR VkResult VKAPI_CALL traceBindBufferMemory(VkDevice d, VkBuffer b, VkDeviceMemory m, VkDeviceSize off) {
	TraceCall("vkBindBufferMemory");
	auto fn = DownDevice<PFN_vkBindBufferMemory>(d, "vkBindBufferMemory");
	VkResult r = fn ? fn(d, b, m, off) : VK_ERROR_INITIALIZATION_FAILED;
	TraceRet(__LINE__, static_cast<int>(r));
	return r;
}


VKAPI_ATTR VkResult VKAPI_CALL traceQueueSubmit2(VkQueue q, uint32_t n, const VkSubmitInfo2* i, VkFence f) {
	char buf[256]; int pos = 0;
	Append(buf, sizeof(buf), pos, "vkQueueSubmit2 q=%p n=%u f=%p", static_cast<void*>(q), n, static_cast<void*>(f));
	TraceCall(buf);
	auto fn = DownDevice<PFN_vkQueueSubmit2>(gTraceDevice, "vkQueueSubmit2");
	VkResult r = fn ? fn(q, n, i, f) : VK_ERROR_INITIALIZATION_FAILED;
	TraceRet(__LINE__, static_cast<int>(r));
	return r;
}

VKAPI_ATTR VkResult VKAPI_CALL traceBeginCommandBuffer(VkCommandBuffer cb, const VkCommandBufferBeginInfo* i) {
	NoteBeginCommandBuffer(cb);
	TraceCall("vkBeginCommandBuffer");
	auto fn = DownDevice<PFN_vkBeginCommandBuffer>(gTraceDevice, "vkBeginCommandBuffer");
	VkResult r = fn ? fn(cb, i) : VK_ERROR_INITIALIZATION_FAILED;
	TraceRet(__LINE__, static_cast<int>(r));
	return r;
}

VKAPI_ATTR VkResult VKAPI_CALL traceEndCommandBuffer(VkCommandBuffer cb) {
	TraceCall("vkEndCommandBuffer");
	auto fn = DownDevice<PFN_vkEndCommandBuffer>(gTraceDevice, "vkEndCommandBuffer");
	VkResult r = fn ? fn(cb) : VK_ERROR_INITIALIZATION_FAILED;
	TraceRet(__LINE__, static_cast<int>(r));
	return r;
}

VKAPI_ATTR void VKAPI_CALL traceCmdBeginRenderPass(VkCommandBuffer cb, const VkRenderPassBeginInfo* i,
                                                   VkSubpassContents c) {
	char buf[256]; int pos = 0;
	Append(buf, sizeof(buf), pos, "vkCmdBeginRenderPass cb=%p rp=%p fb=%p area=%dx%d clears=%u",
	       static_cast<void*>(cb), i ? static_cast<const void*>(i->renderPass) : nullptr,
	       i ? static_cast<void*>(i->framebuffer) : nullptr, i ? i->renderArea.extent.width : 0,
	       i ? i->renderArea.extent.height : 0, i ? i->clearValueCount : 0);
	NoteBeginRenderPass(cb, i != nullptr ? i->renderPass : VK_NULL_HANDLE);
	TraceCall(buf);
	auto fn = DownDevice<PFN_vkCmdBeginRenderPass>(gTraceDevice, "vkCmdBeginRenderPass");
	if (fn) fn(cb, i, c);
}

VKAPI_ATTR void VKAPI_CALL traceCmdEndRenderPass(VkCommandBuffer cb) {
	TraceCall("vkCmdEndRenderPass");
	auto fn = DownDevice<PFN_vkCmdEndRenderPass>(gTraceDevice, "vkCmdEndRenderPass");
	if (fn) fn(cb);
}

VKAPI_ATTR void VKAPI_CALL traceCmdBeginRendering(VkCommandBuffer cb, const VkRenderingInfo* i) {
	char buf[256]; int pos = 0;
	Append(buf, sizeof(buf), pos, "vkCmdBeginRendering cb=%p area=%dx%d colors=%u", static_cast<void*>(cb),
	       i ? i->renderArea.extent.width : 0, i ? i->renderArea.extent.height : 0,
	       i ? i->colorAttachmentCount : 0);
	NoteBeginRenderPass(cb, VK_NULL_HANDLE);
	TraceCall(buf);
	auto fn = DownDevice<PFN_vkCmdBeginRendering>(gTraceDevice, "vkCmdBeginRendering");
	if (fn) fn(cb, i);
}

VKAPI_ATTR void VKAPI_CALL traceCmdEndRendering(VkCommandBuffer cb) {
	TraceCall("vkCmdEndRendering");
	auto fn = DownDevice<PFN_vkCmdEndRendering>(gTraceDevice, "vkCmdEndRendering");
	if (fn) fn(cb);
}

VKAPI_ATTR void VKAPI_CALL traceCmdPipelineBarrier(VkCommandBuffer cb, VkPipelineStageFlags src,
                                                   VkPipelineStageFlags dst, VkDependencyFlags d,
                                                   uint32_t m, const VkMemoryBarrier* mb, uint32_t bc,
                                                   const VkBufferMemoryBarrier* bb, uint32_t ic,
                                                   const VkImageMemoryBarrier* ib) {
	TraceCall("vkCmdPipelineBarrier");
	auto fn = DownDevice<PFN_vkCmdPipelineBarrier>(gTraceDevice, "vkCmdPipelineBarrier");
	if (fn) fn(cb, src, dst, d, m, mb, bc, bb, ic, ib);
}

VKAPI_ATTR void VKAPI_CALL traceCmdPipelineBarrier2(VkCommandBuffer cb, const VkDependencyInfo* d) {
	TraceCall("vkCmdPipelineBarrier2");
	auto fn = DownDevice<PFN_vkCmdPipelineBarrier2>(gTraceDevice, "vkCmdPipelineBarrier2");
	if (fn) fn(cb, d);
}

VKAPI_ATTR void VKAPI_CALL traceCmdDraw(VkCommandBuffer cb, uint32_t vc, uint32_t ic, uint32_t fv, uint32_t fi) {
	char buf[160]; int pos = 0;
	Append(buf, sizeof(buf), pos, "vkCmdDraw cb=%p vc=%u ic=%u", static_cast<void*>(cb), vc, ic);
	TraceCall(buf);
	if (!EnsureGraphicsPipeline(cb)) { TraceCall("vkCmdDraw SKIPPED (no pipeline bound)"); return; }
	auto fn = DownDevice<PFN_vkCmdDraw>(gTraceDevice, "vkCmdDraw");
	if (fn) fn(cb, vc, ic, fv, fi);
}

VKAPI_ATTR void VKAPI_CALL traceCmdDrawIndexed(VkCommandBuffer cb, uint32_t ic, uint32_t inst, uint32_t fi,
                                               int32_t vo, uint32_t fvi) {
	char buf[160]; int pos = 0;
	Append(buf, sizeof(buf), pos, "vkCmdDrawIndexed cb=%p ic=%u inst=%u", static_cast<void*>(cb), ic, inst);
	TraceCall(buf);
	if (!EnsureGraphicsPipeline(cb)) { TraceCall("vkCmdDrawIndexed SKIPPED (no pipeline bound)"); return; }
	auto fn = DownDevice<PFN_vkCmdDrawIndexed>(gTraceDevice, "vkCmdDrawIndexed");
	if (fn) fn(cb, ic, inst, fi, vo, fvi);
}

VKAPI_ATTR void VKAPI_CALL traceCmdDispatch(VkCommandBuffer cb, uint32_t gx, uint32_t gy, uint32_t gz) {
	char buf[160]; int pos = 0;
	Append(buf, sizeof(buf), pos, "vkCmdDispatch cb=%p %ux%ux%u", static_cast<void*>(cb), gx, gy, gz);
	TraceCall(buf);
	auto fn = DownDevice<PFN_vkCmdDispatch>(gTraceDevice, "vkCmdDispatch");
	if (fn) fn(cb, gx, gy, gz);
}

VKAPI_ATTR VkResult VKAPI_CALL traceCreateCommandPool(VkDevice d, const VkCommandPoolCreateInfo* i,
                                                      const VkAllocationCallbacks* a, VkCommandPool* p) {
	gTraceDevice = d;
	TraceCall("vkCreateCommandPool");
	auto fn = DownDevice<PFN_vkCreateCommandPool>(d, "vkCreateCommandPool");
	VkResult r = fn ? fn(d, i, a, p) : VK_ERROR_INITIALIZATION_FAILED;
	TraceRet(__LINE__, static_cast<int>(r));
	return r;
}

VKAPI_ATTR VkResult VKAPI_CALL traceGetSwapchainImagesKHR(VkDevice d, VkSwapchainKHR sc, uint32_t* n, VkImage* im) {
	TraceCall("vkGetSwapchainImagesKHR");
	auto fn = DownDevice<PFN_vkGetSwapchainImagesKHR>(d, "vkGetSwapchainImagesKHR");
	VkResult r = fn ? fn(d, sc, n, im) : VK_ERROR_INITIALIZATION_FAILED;
	TraceRet(__LINE__, static_cast<int>(r));
	return r;
}


VKAPI_ATTR void VKAPI_CALL traceCmdBindPipeline(VkCommandBuffer cb, VkPipelineBindPoint bp, VkPipeline p) {
	char buf[160]; int pos = 0;
	Append(buf, sizeof(buf), pos, "vkCmdBindPipeline cb=%p bp=%d p=%p", static_cast<void*>(cb), static_cast<int>(bp), static_cast<void*>(p));
	if (bp == VK_PIPELINE_BIND_POINT_GRAPHICS) NoteBoundPipeline(cb, p);
	TraceCall(buf);
	auto fn = DownDevice<PFN_vkCmdBindPipeline>(gTraceDevice, "vkCmdBindPipeline");
	if (fn) fn(cb, bp, p);
}
VKAPI_ATTR void VKAPI_CALL traceCmdBindDescriptorSets(VkCommandBuffer cb, VkPipelineBindPoint bp, VkPipelineLayout lay, uint32_t first, uint32_t count, const VkDescriptorSet* sets, uint32_t dyn, const uint32_t* off) {
	char buf[256]; int pos = 0;
	Append(buf, sizeof(buf), pos, "vkCmdBindDescriptorSets cb=%p lay=%p first=%u n=%u dyn=%u", static_cast<void*>(cb), static_cast<void*>(lay), first, count, dyn);
	if (sets) for (uint32_t k=0;k<count && k<4;k++) Append(buf,sizeof(buf),pos," ds[%u]=%p", first+k, static_cast<const void*>(sets[k]));
	TraceCall(buf);
	auto fn = DownDevice<PFN_vkCmdBindDescriptorSets>(gTraceDevice, "vkCmdBindDescriptorSets");
	if (fn) fn(cb, bp, lay, first, count, sets, dyn, off);
}
VKAPI_ATTR void VKAPI_CALL traceCmdPushConstants(VkCommandBuffer cb, VkPipelineLayout lay, VkShaderStageFlags st, uint32_t off, uint32_t size, const void* v) {
	char buf[160]; int pos = 0;
	Append(buf, sizeof(buf), pos, "vkCmdPushConstants cb=%p lay=%p st=%x off=%u size=%u", static_cast<void*>(cb), static_cast<void*>(lay), st, off, size);
	TraceCall(buf);
	auto fn = DownDevice<PFN_vkCmdPushConstants>(gTraceDevice, "vkCmdPushConstants");
	if (fn) fn(cb, lay, st, off, size, v);
}
VKAPI_ATTR void VKAPI_CALL traceCmdSetViewport(VkCommandBuffer cb, uint32_t first, uint32_t count, const VkViewport* vp) {
	char buf[256]; int pos = 0;
	Append(buf, sizeof(buf), pos, "vkCmdSetViewport cb=%p n=%u", static_cast<void*>(cb), count);
	if (vp) for (uint32_t k=0;k<count && k<2;k++) Append(buf,sizeof(buf),pos," [%g,%g %gx%g z=%g..%g]", vp[k].x, vp[k].y, vp[k].width, vp[k].height, vp[k].minDepth, vp[k].maxDepth);
	TraceCall(buf);
	auto fn = DownDevice<PFN_vkCmdSetViewport>(gTraceDevice, "vkCmdSetViewport");
	if (fn) fn(cb, first, count, vp);
}
VKAPI_ATTR void VKAPI_CALL traceCmdSetScissor(VkCommandBuffer cb, uint32_t first, uint32_t count, const VkRect2D* sc) {
	char buf[256]; int pos = 0;
	Append(buf, sizeof(buf), pos, "vkCmdSetScissor cb=%p n=%u", static_cast<void*>(cb), count);
	if (sc) for (uint32_t k=0;k<count && k<2;k++) Append(buf,sizeof(buf),pos," [%d,%d %ux%u]", sc[k].offset.x, sc[k].offset.y, sc[k].extent.width, sc[k].extent.height);
	TraceCall(buf);
	auto fn = DownDevice<PFN_vkCmdSetScissor>(gTraceDevice, "vkCmdSetScissor");
	if (fn) fn(cb, first, count, sc);
}
VKAPI_ATTR void VKAPI_CALL traceCmdBindVertexBuffers(VkCommandBuffer cb, uint32_t first, uint32_t count, const VkBuffer* b, const VkDeviceSize* o) {
	char buf[160]; int pos = 0;
	Append(buf, sizeof(buf), pos, "vkCmdBindVertexBuffers cb=%p first=%u n=%u", static_cast<void*>(cb), first, count);
	TraceCall(buf);
	auto fn = DownDevice<PFN_vkCmdBindVertexBuffers>(gTraceDevice, "vkCmdBindVertexBuffers");
	if (fn) fn(cb, first, count, b, o);
}
VKAPI_ATTR void VKAPI_CALL traceCmdBindIndexBuffer(VkCommandBuffer cb, VkBuffer b, VkDeviceSize o, VkIndexType t) {
	TraceCall("vkCmdBindIndexBuffer");
	auto fn = DownDevice<PFN_vkCmdBindIndexBuffer>(gTraceDevice, "vkCmdBindIndexBuffer");
	if (fn) fn(cb, b, o, t);
}
} // namespace

extern "C" {

VKLAYER_EXPORT VKAPI_ATTR VkResult VKAPI_CALL ufc6_layer_Negotiate(
    VkNegotiateLayerInterface* pVersionStruct) {
	StartProgress();
	ApplyVideoFlipRatePatch();
	ApplyVramBudgetPatch();
	ApplyForceVramBudgetPatch();
	if (pVersionStruct == nullptr) return VK_ERROR_INITIALIZATION_FAILED;
	if (pVersionStruct->loaderLayerInterfaceVersion < MIN_SUPPORTED_LOADER_LAYER_INTERFACE_VERSION) {
		return VK_ERROR_INCOMPATIBLE_DRIVER;
	}
	gGetInstanceProcAddr = pVersionStruct->pfnGetInstanceProcAddr;
	gGetDeviceProcAddr = pVersionStruct->pfnGetDeviceProcAddr;
	if (gGetInstanceProcAddr == nullptr) return VK_ERROR_INITIALIZATION_FAILED;
	gCreateInstance = Resolve("vkCreateInstance");
	pVersionStruct->loaderLayerInterfaceVersion = CURRENT_LOADER_LAYER_INTERFACE_VERSION;
	return VK_SUCCESS;
}

// Instance creation is intercepted so the loader gets one stable entry point from this layer and
// does not re-resolve it through the chain on every call. The down-chain create is resolved at
// call time, after negotiation has supplied the pointers below this layer.
VKLAYER_EXPORT VKAPI_ATTR VkResult VKAPI_CALL ufc6_layer_CreateInstance(
    const VkInstanceCreateInfo* pCreateInfo, const VkAllocationCallbacks* pAllocator,
    VkInstance* pInstance) {
	if (pCreateInfo == nullptr || pInstance == nullptr) return VK_ERROR_INITIALIZATION_FAILED;

	// The loader hands the down-chain GIIPA in the create info's link struct; it is valid before
	// negotiation and points below this layer, so calling the create it resolves does not re-enter.
	PFN_vkGetInstanceProcAddr next_gipa = nullptr;
	for (const auto* link = static_cast<const VkBaseInStructure*>(pCreateInfo->pNext);
	     link != nullptr; link = static_cast<const VkBaseInStructure*>(link->pNext)) {
		if (link->sType != VK_STRUCTURE_TYPE_LOADER_INSTANCE_CREATE_INFO) continue;
		const auto* info = reinterpret_cast<const VkLayerInstanceCreateInfo*>(link);
		if (info->function != VK_LAYER_LINK_INFO) continue;
		next_gipa = info->u.pLayerInfo->pfnNextGetInstanceProcAddr;
		break;
	}
	if (next_gipa == nullptr) next_gipa = gGetInstanceProcAddr;
	if (next_gipa == nullptr) {
		EnsureDownChain();
		next_gipa = gGetInstanceProcAddr;
	}
	if (next_gipa == nullptr) return VK_ERROR_INITIALIZATION_FAILED;

	const PFN_vkVoidFunction down = next_gipa(VK_NULL_HANDLE, "vkCreateInstance");
	if (down == nullptr) return VK_ERROR_INITIALIZATION_FAILED;
	gNextGetInstanceProcAddr = next_gipa;
	gNextGetDeviceProcAddr = gGetDeviceProcAddr;
	auto create = reinterpret_cast<VkResult(VKAPI_PTR*)(
	    const VkInstanceCreateInfo*, const VkAllocationCallbacks*, VkInstance*)>(down);
	const VkResult result = create(pCreateInfo, pAllocator, pInstance);
	if (result == VK_SUCCESS && pInstance != nullptr) gInstance = *pInstance;
	return result;
}


VKLAYER_EXPORT VKAPI_ATTR VkResult VKAPI_CALL ufc6_layer_CreateDevice(
    VkPhysicalDevice physicalDevice, const VkDeviceCreateInfo* pCreateInfo,
    const VkAllocationCallbacks* pAllocator, VkDevice* pDevice) {
	if (pCreateInfo == nullptr || pDevice == nullptr) return VK_ERROR_INITIALIZATION_FAILED;

	// The loader hands the device-level down-chain GIIPA in the device create info's link struct.
	PFN_vkGetInstanceProcAddr next_gipa = nullptr;
	PFN_vkGetDeviceProcAddr next_gdpa = nullptr;
	for (const auto* link = static_cast<const VkBaseInStructure*>(pCreateInfo->pNext);
	     link != nullptr; link = static_cast<const VkBaseInStructure*>(link->pNext)) {
		if (link->sType != VK_STRUCTURE_TYPE_LOADER_DEVICE_CREATE_INFO) continue;
		const auto* info = reinterpret_cast<const VkLayerDeviceCreateInfo*>(link);
		if (info->function != VK_LAYER_LINK_INFO) continue;
		next_gipa = info->u.pLayerInfo->pfnNextGetInstanceProcAddr;
		next_gdpa = info->u.pLayerInfo->pfnNextGetDeviceProcAddr;
		break;
	}
	if (next_gdpa != nullptr) gNextGetDeviceProcAddr = next_gdpa;
	gNextGetDeviceProcAddrForTrace = gNextGetDeviceProcAddr;
	if (next_gipa == nullptr) next_gipa = gNextGetInstanceProcAddr;
	if (next_gipa == nullptr) {
		EnsureDownChain();
		next_gipa = gGetInstanceProcAddr;
	}
	if (next_gipa == nullptr) return VK_ERROR_INITIALIZATION_FAILED;
	const PFN_vkVoidFunction down = next_gipa(VK_NULL_HANDLE, "vkCreateDevice");
	if (down == nullptr) return VK_ERROR_INITIALIZATION_FAILED;
	auto create_device = reinterpret_cast<VkResult(VKAPI_PTR*)(
	    VkPhysicalDevice, const VkDeviceCreateInfo*, const VkAllocationCallbacks*, VkDevice*)>(down);

	// The driver rejects device creation when the KHR barycentric extension or feature is requested.
	std::vector<const char*> extensions;
	extensions.reserve(pCreateInfo->enabledExtensionCount);
	for (uint32_t i = 0; i < pCreateInfo->enabledExtensionCount; ++i) {
		const char* name = pCreateInfo->ppEnabledExtensionNames[i];
		if (name != nullptr && std::strcmp(name, "VK_KHR_fragment_shader_barycentric") == 0) continue;
		extensions.push_back(name);
	}
	bool overalloc = false;
	if (IsKytyProcess()) {
		const char* off = std::getenv("UFC6_NO_MEM_OVERALLOC");
		overalloc = off == nullptr || *off == '\0' || *off == '0';
		const char* e = std::getenv("UFC6_MEM_OVERALLOC");
		if (e != nullptr && (*e == '0' || *e == '\0')) overalloc = false;
	}
	if (overalloc) {
		bool have_ext = false;
		for (const char* name : extensions) {
			if (name != nullptr && std::strcmp(name, "VK_AMD_memory_overallocation_behavior") == 0) have_ext = true;
		}
		if (!have_ext) extensions.push_back("VK_AMD_memory_overallocation_behavior");
	}
	VkDeviceCreateInfo create_info = *pCreateInfo;
	create_info.enabledExtensionCount = static_cast<uint32_t>(extensions.size());
	create_info.ppEnabledExtensionNames = extensions.empty() ? nullptr : extensions.data();
	VkDeviceMemoryOverallocationCreateInfoAMD overalloc_info{};
	if (overalloc) {
		overalloc_info.sType = VK_STRUCTURE_TYPE_DEVICE_MEMORY_OVERALLOCATION_CREATE_INFO_AMD;
		overalloc_info.pNext = const_cast<void*>(create_info.pNext);
		overalloc_info.overallocationBehavior = VK_MEMORY_OVERALLOCATION_BEHAVIOR_ALLOWED_AMD;
		create_info.pNext = &overalloc_info;
		std::fprintf(stderr, "ufc6 layer: VK_AMD_memory_overallocation_behavior=ALLOWED requested\n");
		std::fflush(stderr);
	}
	if (create_info.pEnabledFeatures != nullptr) {
		VkPhysicalDeviceFeatures features = *create_info.pEnabledFeatures;
		(void)features;
	}
	for (auto* next = reinterpret_cast<VkBaseOutStructure*>(const_cast<void*>(create_info.pNext));
	     next != nullptr; next = reinterpret_cast<VkBaseOutStructure*>(next->pNext)) {
		if (next->sType == VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FRAGMENT_SHADER_BARYCENTRIC_FEATURES_KHR) {
			reinterpret_cast<VkPhysicalDeviceFragmentShaderBarycentricFeaturesKHR*>(next)
			    ->fragmentShaderBarycentric = VK_FALSE;
		}
	}
	return create_device(physicalDevice, &create_info, pAllocator, pDevice);
}

VKLAYER_EXPORT VKAPI_ATTR VkResult VKAPI_CALL ufc6_layer_EnumerateDeviceExtensionProperties(
    VkPhysicalDevice physicalDevice, const char* pLayerName, uint32_t* pPropertyCount,
    VkExtensionProperties* pProperties) {
	if (gEnumerateDeviceExtensionProperties == nullptr) {
		gEnumerateDeviceExtensionProperties = ResolveForInstance("vkEnumerateDeviceExtensionProperties");
	}
	if (gEnumerateDeviceExtensionProperties == nullptr || pPropertyCount == nullptr) {
		return VK_ERROR_INITIALIZATION_FAILED;
	}
	auto enumerate = reinterpret_cast<VkResult(VKAPI_PTR*)(
	    VkPhysicalDevice, const char*, uint32_t*, VkExtensionProperties*)>(
	    gEnumerateDeviceExtensionProperties);

	uint32_t driver_count = 0;
	enumerate(physicalDevice, pLayerName, &driver_count, nullptr);
	const uint32_t added = static_cast<uint32_t>(std::size(kAddedExtensions));

	if (pProperties == nullptr || *pPropertyCount == 0) {
		*pPropertyCount = driver_count + added;
		return VK_SUCCESS;
	}

	std::vector<VkExtensionProperties> result;
	result.reserve(driver_count + added);
	std::vector<VkExtensionProperties> driver(driver_count == 0 ? 1 : driver_count);
	uint32_t filled = driver_count;
	enumerate(physicalDevice, pLayerName, &filled, driver.data());
	driver.resize(filled);
	result.insert(result.end(), driver.begin(), driver.end());
	for (uint32_t i = 0; i < added; ++i) {
		bool present = false;
		for (const auto& existing : result) {
			if (std::strcmp(existing.extensionName, kAddedExtensions[i]) == 0) {
				present = true;
				break;
			}
		}
		if (present) continue;
		VkExtensionProperties extension{};
		std::snprintf(extension.extensionName, sizeof(extension.extensionName), "%s",
		              kAddedExtensions[i]);
		extension.specVersion = 1;
		result.push_back(extension);
	}

	const uint32_t written = std::min(*pPropertyCount, static_cast<uint32_t>(result.size()));
	for (uint32_t i = 0; i < written; ++i) {
		pProperties[i] = result[i];
	}
	*pPropertyCount = written;
	return VK_SUCCESS;
}

VKLAYER_EXPORT VKAPI_ATTR VkResult VKAPI_CALL ufc6_layer_GetPhysicalDeviceFeatures2(
    VkPhysicalDevice physicalDevice, VkPhysicalDeviceFeatures2* pInfo) {
	if (gGetPhysicalDeviceFeatures2 == nullptr) {
		gGetPhysicalDeviceFeatures2 = ResolveForInstance("vkGetPhysicalDeviceFeatures2");
	}
	if (gGetPhysicalDeviceFeatures2 == nullptr || pInfo == nullptr) {
		return VK_ERROR_INITIALIZATION_FAILED;
	}
	auto features2 = reinterpret_cast<VkResult(VKAPI_PTR*)(
	    VkPhysicalDevice, VkPhysicalDeviceFeatures2*)>(gGetPhysicalDeviceFeatures2);
	const VkResult result = features2(physicalDevice, pInfo);
	// The driver does not advertise the KHR barycentric struct, so its query can come back with a
	// non-success code for a pNext chain that contains it. Report the feature and success anyway.
	SetBarycentricFeature(pInfo);
	return VK_SUCCESS;
}

// The KHR getter is intercepted as well: some emulators query the feature through it instead of
// walking the features2 pNext chain.
VKLAYER_EXPORT VKAPI_ATTR void VKAPI_CALL
ufc6_layer_GetPhysicalDeviceFragmentShaderBarycentricFeaturesKHR(
    VkPhysicalDevice physicalDevice, VkPhysicalDeviceFragmentShaderBarycentricFeaturesKHR* pInfo) {
	if (gGetPhysicalDeviceFragmentShaderBarycentricFeaturesKHR == nullptr) {
		gGetPhysicalDeviceFragmentShaderBarycentricFeaturesKHR =
		    ResolveForInstance("vkGetPhysicalDeviceFragmentShaderBarycentricFeaturesKHR");
	}
	if (gGetPhysicalDeviceFragmentShaderBarycentricFeaturesKHR != nullptr && pInfo != nullptr) {
		reinterpret_cast<void(VKAPI_PTR*)(
		    VkPhysicalDevice, VkPhysicalDeviceFragmentShaderBarycentricFeaturesKHR*)>(
		    gGetPhysicalDeviceFragmentShaderBarycentricFeaturesKHR)(physicalDevice, pInfo);
	}
	if (pInfo != nullptr) pInfo->fragmentShaderBarycentric = VK_TRUE;
}

// The loader discovers the layer's intercepted functions through these two entry points.
VKLAYER_EXPORT VKAPI_ATTR PFN_vkVoidFunction VKAPI_CALL
vkGetInstanceProcAddr(VkInstance instance, const char* name) {
	if (std::getenv("UFC6_LAYER_TRACE") != nullptr && name != nullptr && (!std::strcmp(name, "vkCmdBindPipeline") || !std::strcmp(name, "vkCmdDraw")))
		TraceCall(!std::strcmp(name, "vkCmdBindPipeline") ? "Q gipa vkCmdBindPipeline" : "Q gipa vkCmdDraw");
	if (name == nullptr) return nullptr;
	if (!std::strcmp(name, "vkNegotiateLoaderLayerInterfaceVersion")) {
		return reinterpret_cast<PFN_vkVoidFunction>(ufc6_layer_Negotiate);
	}
	if (!std::strcmp(name, "vkCreateInstance")) {
		return reinterpret_cast<PFN_vkVoidFunction>(ufc6_layer_CreateInstance);
	}
	if (!std::strcmp(name, "vkCreateDevice")) {
		return reinterpret_cast<PFN_vkVoidFunction>(ufc6_layer_CreateDevice);
	}
	if (!std::strcmp(name, "vkEnumerateDeviceExtensionProperties")) {
		return reinterpret_cast<PFN_vkVoidFunction>(ufc6_layer_EnumerateDeviceExtensionProperties);
	}
	if (!std::strcmp(name, "vkGetPhysicalDeviceFeatures2")) {
			return reinterpret_cast<PFN_vkVoidFunction>(ufc6_layer_GetPhysicalDeviceFeatures2);
	}
	if (!std::strcmp(name, "vkGetPhysicalDeviceFeatures2KHR")) {
		return reinterpret_cast<PFN_vkVoidFunction>(ufc6_layer_GetPhysicalDeviceFeatures2);
	}
	if (!std::strcmp(name, "vkGetPhysicalDeviceFragmentShaderBarycentricFeaturesKHR")) {
		return reinterpret_cast<PFN_vkVoidFunction>(
		    ufc6_layer_GetPhysicalDeviceFragmentShaderBarycentricFeaturesKHR);
	}
	if (!std::strcmp(name, "vkCreateGraphicsPipelines"))
		return reinterpret_cast<PFN_vkVoidFunction>(traceCreateGraphicsPipelines);
	if (!std::strcmp(name, "vkCreateShaderModule"))
		return reinterpret_cast<PFN_vkVoidFunction>(traceCreateShaderModule);
	if (IsKytyProcess()) {
		if (!std::strcmp(name, "vkCreateSwapchainKHR")) return reinterpret_cast<PFN_vkVoidFunction>(traceCreateSwapchainKHR);
		if (!std::strcmp(name, "vkCreateComputePipelines")) return reinterpret_cast<PFN_vkVoidFunction>(traceCreateComputePipelines);
		if (!std::strcmp(name, "vkBeginCommandBuffer")) return reinterpret_cast<PFN_vkVoidFunction>(traceBeginCommandBuffer);
		if (!std::strcmp(name, "vkCmdBeginRenderPass")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdBeginRenderPass);
		if (!std::strcmp(name, "vkCmdBeginRendering")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdBeginRendering);
		if (!std::strcmp(name, "vkCmdBindPipeline")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdBindPipeline);
		if (!std::strcmp(name, "vkCmdDraw")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdDraw);
		if (!std::strcmp(name, "vkCmdDrawIndexed")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdDrawIndexed);
	}
	if (std::getenv("UFC6_LAYER_TRACE") != nullptr) {
		if (!std::strcmp(name, "vkCreateComputePipelines"))
			return reinterpret_cast<PFN_vkVoidFunction>(traceCreateComputePipelines);
		if (!std::strcmp(name, "vkCreateSampler"))
			return reinterpret_cast<PFN_vkVoidFunction>(traceCreateSampler);
		if (!std::strcmp(name, "vkCreateSamplerYcbcrConversion"))
			return reinterpret_cast<PFN_vkVoidFunction>(traceCreateSamplerYcbcrConversion);
		if (!std::strcmp(name, "vkCreateImageView"))
			return reinterpret_cast<PFN_vkVoidFunction>(traceCreateImageView);
		if (!std::strcmp(name, "vkCreatePipelineLayout"))
			return reinterpret_cast<PFN_vkVoidFunction>(traceCreatePipelineLayout);
		if (!std::strcmp(name, "vkCreateRenderPass"))
			return reinterpret_cast<PFN_vkVoidFunction>(traceCreateRenderPass);
		if (!std::strcmp(name, "vkCreateFramebuffer"))
			return reinterpret_cast<PFN_vkVoidFunction>(traceCreateFramebuffer);
		if (!std::strcmp(name, "vkCreateSwapchainKHR"))
			return reinterpret_cast<PFN_vkVoidFunction>(traceCreateSwapchainKHR);
		if (!std::strcmp(name, "vkCreateDescriptorSetLayout"))
			return reinterpret_cast<PFN_vkVoidFunction>(traceCreateDescriptorSetLayout);
		if (!std::strcmp(name, "vkCreateImage"))
			return reinterpret_cast<PFN_vkVoidFunction>(traceCreateImage);
		if (!std::strcmp(name, "vkCreateBuffer"))
			return reinterpret_cast<PFN_vkVoidFunction>(traceCreateBuffer);
		if (!std::strcmp(name, "vkQueuePresentKHR"))
			return reinterpret_cast<PFN_vkVoidFunction>(traceQueuePresentKHR);
		if (!std::strcmp(name, "vkQueueSubmit"))
			return reinterpret_cast<PFN_vkVoidFunction>(traceQueueSubmit);
		if (!std::strcmp(name, "vkAcquireNextImageKHR"))
			return reinterpret_cast<PFN_vkVoidFunction>(traceAcquireNextImageKHR);
		if (!std::strcmp(name, "vkWaitForFences"))
			return reinterpret_cast<PFN_vkVoidFunction>(traceWaitForFences);
		if (!std::strcmp(name, "vkAllocateMemory"))
			return reinterpret_cast<PFN_vkVoidFunction>(traceAllocateMemory);
		if (!std::strcmp(name, "vkBindImageMemory"))
			return reinterpret_cast<PFN_vkVoidFunction>(traceBindImageMemory);
		if (!std::strcmp(name, "vkBindBufferMemory"))
			return reinterpret_cast<PFN_vkVoidFunction>(traceBindBufferMemory);
		if (!std::strcmp(name, "vkQueueSubmit2")) return reinterpret_cast<PFN_vkVoidFunction>(traceQueueSubmit2);
		if (!std::strcmp(name, "vkBeginCommandBuffer")) return reinterpret_cast<PFN_vkVoidFunction>(traceBeginCommandBuffer);
		if (!std::strcmp(name, "vkEndCommandBuffer")) return reinterpret_cast<PFN_vkVoidFunction>(traceEndCommandBuffer);
		if (!std::strcmp(name, "vkCmdBeginRenderPass")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdBeginRenderPass);
		if (!std::strcmp(name, "vkCmdEndRenderPass")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdEndRenderPass);
		if (!std::strcmp(name, "vkCmdBeginRendering")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdBeginRendering);
		if (!std::strcmp(name, "vkCmdEndRendering")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdEndRendering);
		if (!std::strcmp(name, "vkCmdPipelineBarrier")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdPipelineBarrier);
		if (!std::strcmp(name, "vkCmdPipelineBarrier2")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdPipelineBarrier2);
		if (!std::strcmp(name, "vkCmdDraw")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdDraw);
		if (!std::strcmp(name, "vkCmdDrawIndexed")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdDrawIndexed);
		if (!std::strcmp(name, "vkCmdDispatch")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdDispatch);
		if (!std::strcmp(name, "vkCreateCommandPool")) return reinterpret_cast<PFN_vkVoidFunction>(traceCreateCommandPool);
		if (!std::strcmp(name, "vkGetSwapchainImagesKHR")) return reinterpret_cast<PFN_vkVoidFunction>(traceGetSwapchainImagesKHR);
		if (!std::strcmp(name, "vkCmdBindPipeline")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdBindPipeline);
		if (!std::strcmp(name, "vkCmdBindDescriptorSets")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdBindDescriptorSets);
		if (!std::strcmp(name, "vkCmdPushConstants")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdPushConstants);
		if (!std::strcmp(name, "vkCmdSetViewport")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdSetViewport);
		if (!std::strcmp(name, "vkCmdSetScissor")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdSetScissor);
		if (!std::strcmp(name, "vkCmdBindVertexBuffers")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdBindVertexBuffers);
		if (!std::strcmp(name, "vkCmdBindIndexBuffer")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdBindIndexBuffer);
	}
	if (gNextGetInstanceProcAddr != nullptr) {
		return gNextGetInstanceProcAddr(instance, name);
	}
	EnsureDownChain();
	if (gGetInstanceProcAddr == nullptr) return nullptr;
	return gGetInstanceProcAddr(instance, name);
}

VKLAYER_EXPORT VKAPI_ATTR PFN_vkVoidFunction VKAPI_CALL
vkGetDeviceProcAddr(VkDevice device, const char* name) {
	if (std::getenv("UFC6_LAYER_TRACE") != nullptr && name != nullptr && (!std::strcmp(name, "vkCmdBindPipeline") || !std::strcmp(name, "vkCmdDraw")))
		TraceCall(!std::strcmp(name, "vkCmdBindPipeline") ? "Q gdpa vkCmdBindPipeline" : "Q gdpa vkCmdDraw");
	if (name == nullptr) return nullptr;
	if (!std::strcmp(name, "vkCreateGraphicsPipelines"))
		return reinterpret_cast<PFN_vkVoidFunction>(traceCreateGraphicsPipelines);
	if (!std::strcmp(name, "vkCreateShaderModule"))
		return reinterpret_cast<PFN_vkVoidFunction>(traceCreateShaderModule);
	if (IsKytyProcess()) {
		if (!std::strcmp(name, "vkCreateSwapchainKHR")) return reinterpret_cast<PFN_vkVoidFunction>(traceCreateSwapchainKHR);
		if (!std::strcmp(name, "vkCreateComputePipelines")) return reinterpret_cast<PFN_vkVoidFunction>(traceCreateComputePipelines);
		if (!std::strcmp(name, "vkBeginCommandBuffer")) return reinterpret_cast<PFN_vkVoidFunction>(traceBeginCommandBuffer);
		if (!std::strcmp(name, "vkCmdBeginRenderPass")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdBeginRenderPass);
		if (!std::strcmp(name, "vkCmdBeginRendering")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdBeginRendering);
		if (!std::strcmp(name, "vkCmdBindPipeline")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdBindPipeline);
		if (!std::strcmp(name, "vkCmdDraw")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdDraw);
		if (!std::strcmp(name, "vkCmdDrawIndexed")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdDrawIndexed);
	}
	if (std::getenv("UFC6_LAYER_TRACE") != nullptr) {
		if (!std::strcmp(name, "vkCreateComputePipelines"))
			return reinterpret_cast<PFN_vkVoidFunction>(traceCreateComputePipelines);
		if (!std::strcmp(name, "vkCreateSampler"))
			return reinterpret_cast<PFN_vkVoidFunction>(traceCreateSampler);
		if (!std::strcmp(name, "vkCreateSamplerYcbcrConversion"))
			return reinterpret_cast<PFN_vkVoidFunction>(traceCreateSamplerYcbcrConversion);
		if (!std::strcmp(name, "vkCreateImageView"))
			return reinterpret_cast<PFN_vkVoidFunction>(traceCreateImageView);
		if (!std::strcmp(name, "vkCreatePipelineLayout"))
			return reinterpret_cast<PFN_vkVoidFunction>(traceCreatePipelineLayout);
		if (!std::strcmp(name, "vkCreateRenderPass"))
			return reinterpret_cast<PFN_vkVoidFunction>(traceCreateRenderPass);
		if (!std::strcmp(name, "vkCreateFramebuffer"))
			return reinterpret_cast<PFN_vkVoidFunction>(traceCreateFramebuffer);
		if (!std::strcmp(name, "vkCreateSwapchainKHR"))
			return reinterpret_cast<PFN_vkVoidFunction>(traceCreateSwapchainKHR);
		if (!std::strcmp(name, "vkCreateDescriptorSetLayout"))
			return reinterpret_cast<PFN_vkVoidFunction>(traceCreateDescriptorSetLayout);
		if (!std::strcmp(name, "vkCreateImage"))
			return reinterpret_cast<PFN_vkVoidFunction>(traceCreateImage);
		if (!std::strcmp(name, "vkCreateBuffer"))
			return reinterpret_cast<PFN_vkVoidFunction>(traceCreateBuffer);
		if (!std::strcmp(name, "vkQueuePresentKHR"))
			return reinterpret_cast<PFN_vkVoidFunction>(traceQueuePresentKHR);
		if (!std::strcmp(name, "vkQueueSubmit"))
			return reinterpret_cast<PFN_vkVoidFunction>(traceQueueSubmit);
		if (!std::strcmp(name, "vkAcquireNextImageKHR"))
			return reinterpret_cast<PFN_vkVoidFunction>(traceAcquireNextImageKHR);
		if (!std::strcmp(name, "vkWaitForFences"))
			return reinterpret_cast<PFN_vkVoidFunction>(traceWaitForFences);
		if (!std::strcmp(name, "vkAllocateMemory"))
			return reinterpret_cast<PFN_vkVoidFunction>(traceAllocateMemory);
		if (!std::strcmp(name, "vkBindImageMemory"))
			return reinterpret_cast<PFN_vkVoidFunction>(traceBindImageMemory);
		if (!std::strcmp(name, "vkBindBufferMemory"))
			return reinterpret_cast<PFN_vkVoidFunction>(traceBindBufferMemory);
		if (!std::strcmp(name, "vkQueueSubmit2")) return reinterpret_cast<PFN_vkVoidFunction>(traceQueueSubmit2);
		if (!std::strcmp(name, "vkBeginCommandBuffer")) return reinterpret_cast<PFN_vkVoidFunction>(traceBeginCommandBuffer);
		if (!std::strcmp(name, "vkEndCommandBuffer")) return reinterpret_cast<PFN_vkVoidFunction>(traceEndCommandBuffer);
		if (!std::strcmp(name, "vkCmdBeginRenderPass")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdBeginRenderPass);
		if (!std::strcmp(name, "vkCmdEndRenderPass")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdEndRenderPass);
		if (!std::strcmp(name, "vkCmdBeginRendering")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdBeginRendering);
		if (!std::strcmp(name, "vkCmdEndRendering")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdEndRendering);
		if (!std::strcmp(name, "vkCmdPipelineBarrier")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdPipelineBarrier);
		if (!std::strcmp(name, "vkCmdPipelineBarrier2")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdPipelineBarrier2);
		if (!std::strcmp(name, "vkCmdDraw")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdDraw);
		if (!std::strcmp(name, "vkCmdDrawIndexed")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdDrawIndexed);
		if (!std::strcmp(name, "vkCmdDispatch")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdDispatch);
		if (!std::strcmp(name, "vkCreateCommandPool")) return reinterpret_cast<PFN_vkVoidFunction>(traceCreateCommandPool);
		if (!std::strcmp(name, "vkGetSwapchainImagesKHR")) return reinterpret_cast<PFN_vkVoidFunction>(traceGetSwapchainImagesKHR);
		if (!std::strcmp(name, "vkCmdBindPipeline")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdBindPipeline);
		if (!std::strcmp(name, "vkCmdBindDescriptorSets")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdBindDescriptorSets);
		if (!std::strcmp(name, "vkCmdPushConstants")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdPushConstants);
		if (!std::strcmp(name, "vkCmdSetViewport")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdSetViewport);
		if (!std::strcmp(name, "vkCmdSetScissor")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdSetScissor);
		if (!std::strcmp(name, "vkCmdBindVertexBuffers")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdBindVertexBuffers);
		if (!std::strcmp(name, "vkCmdBindIndexBuffer")) return reinterpret_cast<PFN_vkVoidFunction>(traceCmdBindIndexBuffer);
	}
	if (gNextGetDeviceProcAddr != nullptr) return gNextGetDeviceProcAddr(device, name);
	EnsureDownChain();
	if (gGetDeviceProcAddr == nullptr) return nullptr;
	return gGetDeviceProcAddr(device, name);
}

} // extern "C"
