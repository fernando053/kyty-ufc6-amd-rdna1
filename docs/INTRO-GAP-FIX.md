# Intro gap: narrow PR #2615-style FlipQueue command pump

Status: implemented in the source clone as an **uncommitted, opt-in** patch on top of `e6f7b41`;
no build, game launch, payload change or commit was made for this document. Target:
`<source-clone>`. Analysis basis: `docs/INTRO-GAP-ANALYSIS.md` §3.3/§5.1/§6.

**Historical snapshot (2026-12-23):** this experiment was evaluated on the `e6f7b41` tree; the
current `source/README.md` patched tree is `afe6e52` (52 files), and the intro-gap pump was not
promoted (later T1/T2 probes were also negative; see `docs/INTRO-GAP-NEXT.md` and
`docs/LABEL-FLUSH-ENV.md`).

## What changed

When `Thread_Gpu` waits in `FlipQueue::Wait` (PM4 `WAIT_FLIP_DONE` / `CpOpWaitFlipDone`) or
`FlipQueue::WaitForSubmitSlot` (16-deep flip queue), it can now process commands other threads
queued on the GPU thread (unmap, async readback, texture-page `SendCommandSync`) before the next
flip completes. This is the intent of upstream PR #2615, adapted to this tree's API.

- `src/graphics/guest_gpu/graphicsRun.h/.cpp`
  - Public `GuestGpu::HasPendingCommands()` (atomic acquire load of `m_pending_commands`) and
    public `GuestGpu::ProcessCommands()` (moved from private; returns the processed count; existing
    callers ignore it).
  - Public `GuestGpu::IsCommandProcessorThread()` (`g_cp_thread`), so pumping is restricted to
    `Thread_Gpu`; in `KYTY_CMD_SPLIT=1` mode `Thread_Render` also has `g_gpu_thread=true` but
    `g_cp_thread=false` (`ProcessCommands` requires `g_cp_thread`).
  - In `GuestGpu::SendCommand`, after releasing `m_queue_mutex`, notifies video-out
    (`GetVideoOutIfPresent()` → `NotifyGpuCommandQueued()`) if present and non-null.
- `src/graphics/host_gpu/renderer/renderContext.h/.cpp`
  - Added `GetGpuIfPresent()` and `GetVideoOutIfPresent()` null-safe accessors; existing
    `GetGpu()`/`GetVideoOut()` reference APIs and call sites are unchanged.
- `src/graphics/presentation/videoOut.h/.cpp`
  - `VideoOutDriver::NotifyGpuCommandQueued()` forwards to `FlipQueue`.
  - `FlipQueue::NotifyGpuCommandQueued()` takes `m_mutex`, signals `m_done_cond_var` and
    `m_submit_slot_cond_var` (not `m_submit_cond_var`), and returns immediately if pumping is off.
  - `FlipQueue::PumpGpuCommands()` (called with `m_mutex` held): requires `KYTY_FLIP_WAIT_PUMP`,
    `GuestGpu::IsGpuThread()`, `GuestGpu::IsCommandProcessorThread()`, non-null
    `RenderContext::GetGpuIfPresent()` and `HasPendingCommands()`. It unlocks `m_mutex`, calls
    `ProcessCommands()`, relocks, and lets the wait loop re-check its predicate.
  - `FlipQueue::Wait` and `WaitForSubmitSlot` call `PumpGpuCommands()` before blocking; both use
    manual `m_mutex.Lock()/Unlock()` so the lock can be dropped around the pump. No other
    `FlipQueue` API or request ordering is changed.
  - Diagnostic `KYTY_DEBUG_FLIP_WAIT`: atomically counts wait entries, actual condition-variable
    wait time, submit-slot wait entries/time, pump runs and processed commands; prints one
    `flip-wait: wait=N (X ms total, Y ms avg) slot=... pumps=... commands=...` line per ~5 s from
    the waiting thread and flushes stdout.

## Runtime switches

| Switch | Default | Effect |
|---|---|---|
| `KYTY_FLIP_WAIT_PUMP` | off (unset or `0`) | `1` (any value other than `0`) enables the FlipQueue pump and the `SendCommand` wakeup. Off keeps existing wait/present/submit behavior; only a static check and no-op call are added. |
| `KYTY_DEBUG_FLIP_WAIT` | off | `1` (any value other than `0`) prints the `flip-wait:` 5 s summary. Works with the pump off (`pumps=0`), showing whether the wait path is exercised; with `KYTY_FLIP_WAIT_PUMP=1` it also shows pumped commands. Diagnostic prefix `KYTY_DEBUG_` is stripped in `KYTY_SHARE_BUILD` builds per `src/common/switches.h`. |

Example A/B invocation (keep shipped env, add only these): baseline run
`KYTY_DEBUG_FLIP_WAIT=1`; patched run `KYTY_DEBUG_FLIP_WAIT=1 KYTY_FLIP_WAIT_PUMP=1`.

## Risks and safety properties

- **Locking:** `FlipQueue::m_mutex` is not held while `ProcessCommands()` runs or while callbacks run;
  `SendCommand` calls `NotifyGpuCommandQueued()` after releasing `GuestGpu::m_queue_mutex`; the
  pump only checks the atomic pending counter while holding `m_mutex`. No FlipQueue→GuestGpu queue
  lock order is introduced (the pump unlocks before taking the queue lock inside `ProcessCommands`).
- **Wakeups:** `SendCommand` increments `m_pending_commands` (release) inside the queue lock, then
  signals under `FlipQueue::m_mutex`; a waiter holds `m_mutex` until `CondVar::Wait` releases it,
  so the signal cannot be missed between the predicate check and the wait. The loops re-check
  `has_request()` / queue-full after every wakeup and every pump.
- **Reentrancy:** callbacks pumped on the GPU thread (`RenderContext::UnmapMemory`,
  `BufferCache::ReadMemoryAsync`, `TextureCache` page sync) may call scheduler drains/priority
  waits and `FlipQueue::Complete`/`Cancel`, which now acquire `m_mutex` safely because it is
  released around the pump. `ProcessCommands` was already called between PM4 packets on the same
  thread; pumping inside `FlipQueue` occurs at the same submission boundary. In
  `WaitForSubmitSlot`/`Flip`, a pumped drain can submit/flush the open scheduler buffer and open
  the next one; `CommandScheduler::Current()` returns the same stable `m_command` object, and the
  flip preparation retry/recording uses that reference. This is the main residual behavior risk if
  a future scheduler change makes buffer switching invalid inside a flip handler; validate draws
  and flip timing in A/B.
- **Split recording / threads:** restricted to `g_gpu_thread && g_cp_thread` (Thread_Gpu
  frontend), so it cannot run on Thread_Render (`Thread_Render` has `g_gpu_thread=true` but
  `g_cp_thread=false`) or guest CPU threads. Single-pump-thread assumption matches
  `GuestGpu::ProcessCommands`'s existing callers.
- **Shutdown/lifetime:** pump and send path use null-safe `GetGpuIfPresent()` /
  `GetVideoOutIfPresent()`. Residual low risk: `SendCommand` reads `m_video_out` after releasing
  `m_queue_mutex`; under concurrent `RenderContext::ShutdownGpu` that pointer could be cleared, a
  window similar to existing `RenderContext::UnmapMemory`/`m_gpu` shutdown assumptions. Shutdown
  joins `Thread_Gpu` and drains queued commands before clearing; no new observed path, but keep it
  on the review list if a teardown crash ever appears.
- **Cost:** pump off adds only static env checks/no-op calls. Pump on adds one `FlipQueue::m_mutex`
  lock plus two condition-variable signals per worker `SendCommand` (unmaps/readbacks/pages),
  and otherwise only runs while Thread_Gpu is already in a flip wait. No payload, shader cache,
  visual JSON or default-switch change.
- **Behavior:** output and submission order of rendered work are unchanged; the pump only drains
  commands that already wait on Thread_Gpu. Fights are expected to be unchanged unless they also
  block in these waits, in which case it removes the same head-of-line stall.

## Validation plan (A/B)

No diagnostics were captured by this change itself. Follow `docs/INTRO-GAP-ANALYSIS.md` §6/Phase 1:

1. **Path check (no pump):** baseline payload, existing `jogar.ps1` env plus
   `KYTY_DEBUG_FLIP_WAIT=1` (pump off). In the intro window, inspect `flip-wait:` lines. If
   `wait=0`/`slot=0` and `pumps=0` in every window, the intro never parks there and the pump
   cannot help the intro; do not enable the pump by default on speculation.
2. **Interleaved A/B/A/B** with at least two runs per arm on the same host-load window, same warm
   `_PipelineCache` snapshot copy, fresh working directory outside the release repo, existing
   240 s replay route, `KYTY_DEBUG_AB` off, no other env changes:
   - A (baseline): `KYTY_DEBUG_FLIP_WAIT=1`
   - B (patched): `KYTY_DEBUG_FLIP_WAIT=1 KYTY_FLIP_WAIT_PUMP=1`
3. **Metrics per window:** intro 7-17/8-18 and pre-fight/tutorial/fight 21-24/23-24: median/mean
   fps, p50/p95/p99, `>=25 ms` share, `gpu-busy` ms, `gpu-gap` ms, `submit`, `queue-lock-wait`,
   `tick/priority/blocked` waits, `fl` Thread_Gpu cycles/idle, `command-stream` drains/s, and
   `flip-wait:` `wait`/`slot`/`pumps`/`commands` counts. Keep `FSR inputs:` / `unmap-wait` scans
   and check `KYTY_THREAD_CPU_LOG` if available.
4. **Pass criteria:** intro mean/median improvement outside existing run-to-run drift (~3-5 fps;
   same direction in both pairs) and lower p95/gap or slow-frame share; no tutorial/fight
   regression beyond ~1 fps / ~0.5 ms or no consistent regression; zero `Error`/`Fatal`/device-loss
   lines, no hang/exit (all runs complete cleanly), and `commands > 0` with `wait`/`slot` > 0
   proving the pump path ran. Sample intro/tutorial frames with `tools/visual_guard.py` per
   `docs/LIVE-VALIDATION.md`; compare flip cadence/game-time (no pacing change expected because
   present path is untouched).
5. **Decision/rollback:** default remains off in this patch. If criteria pass on repeat, flipping
   the default in a follow-up is a one-line change in `FlipWaitPumpEnabled`; otherwise unset the
   switch or revert the small source-clone diff. No cache or payload migration is needed.

## Exact diff

Source clone `<source-clone>`, uncommitted
against `e6f7b41` (includes pre-existing untracked `ufc6/launcher/*.obj/.res` which are not part
of this change):

```diff
diff --git a/src/graphics/guest_gpu/graphicsRun.cpp b/src/graphics/guest_gpu/graphicsRun.cpp
index 6d997d2..740d4e0 100644
--- a/src/graphics/guest_gpu/graphicsRun.cpp
+++ b/src/graphics/guest_gpu/graphicsRun.cpp
@@ -726,15 +726,26 @@ void GuestGpu::SendCommand(Common::UniqueFunction<void>&& command) {
 		command();
 		return;
 	}
-	Common::LockGuard lock(m_queue_mutex);
-	EXIT_IF(!m_accepting);
-	m_commands.push_back(std::move(command));
-	m_pending_commands.fetch_add(1, std::memory_order_release);
-	m_work_available.Signal();
+	{
+		Common::LockGuard lock(m_queue_mutex);
+		EXIT_IF(!m_accepting);
+		m_commands.push_back(std::move(command));
+		m_pending_commands.fetch_add(1, std::memory_order_release);
+		m_work_available.Signal();
+	}
+	// A GPU thread waiting in a flip queue can process this before the next flip (PR #2615).
+	if (auto* video_out = m_renderer.GetVideoOutIfPresent(); video_out != nullptr) {
+		video_out->NotifyGpuCommandQueued();
+	}
+}
+
+bool GuestGpu::HasPendingCommands() const noexcept {
+	return m_pending_commands.load(std::memory_order_acquire) != 0;
 }
 
-void GuestGpu::ProcessCommands() {
+uint32_t GuestGpu::ProcessCommands() {
 	EXIT_IF(!g_cp_thread);
+	uint32_t processed = 0;
 	while (m_pending_commands.load(std::memory_order_acquire) != 0) {
 		DrainSplitBackend();
 		Common::UniqueFunction<void> command;
@@ -748,7 +759,9 @@ void GuestGpu::ProcessCommands() {
 		// Commands run between packets on behalf of other threads.
 		DrainStats::Pm4OpScope op(DrainStats::NoPm4Op);
 		command();
+		processed++;
 	}
+	return processed;
 }
 
 void GuestGpu::SendCommandSync(Common::UniqueFunction<void>&& command) {
@@ -4400,4 +4413,8 @@ bool GuestGpu::IsGpuThread() noexcept {
 	return g_gpu_thread;
 }
 
+bool GuestGpu::IsCommandProcessorThread() noexcept {
+	return g_cp_thread;
+}
+
 } // namespace Libs::Graphics
diff --git a/src/graphics/guest_gpu/graphicsRun.h b/src/graphics/guest_gpu/graphicsRun.h
index b0cfbf8..f64651a 100644
--- a/src/graphics/guest_gpu/graphicsRun.h
+++ b/src/graphics/guest_gpu/graphicsRun.h
@@ -35,6 +35,9 @@ public:
 	[[nodiscard]] bool IsStopping();
 	void               SendCommand(Common::UniqueFunction<void>&& command);
 	void               SendCommandSync(Common::UniqueFunction<void>&& command);
+	[[nodiscard]] bool HasPendingCommands() const noexcept;
+	// Runs commands other threads queued for this GPU thread (Thread_Gpu only, between packets).
+	uint32_t           ProcessCommands();
 
 	// Submitted command memory is borrowed and must remain valid until GPU execution completes.
 	void Submit(std::span<const uint32_t> draw_commands,
@@ -68,6 +71,7 @@ public:
 	[[nodiscard]] int GetFrameNum() const;
 
 	[[nodiscard]] static bool IsGpuThread() noexcept;
+	[[nodiscard]] static bool IsCommandProcessorThread() noexcept;
 	static void               DrainSplitBackendIfCpThread();
 
 private:
@@ -101,7 +105,6 @@ private:
 	void              Enqueue(Submission submission);
 	// Waits until every submission enqueued before `sequence` has completed.
 	void              WaitForSubmissionsBefore(uint64_t sequence);
-	void              ProcessCommands();
 	bool              Process(Submission& submission);
 	// Submits a slice's commands, or leaves them for later (KYTY_SLICE_FLUSH_DEFER).
 	void              FlushSlice(CommandProcessor& cp, bool complete);
diff --git a/src/graphics/host_gpu/renderer/renderContext.cpp b/src/graphics/host_gpu/renderer/renderContext.cpp
index dc8433a..885ff4c 100644
--- a/src/graphics/host_gpu/renderer/renderContext.cpp
+++ b/src/graphics/host_gpu/renderer/renderContext.cpp
@@ -84,6 +84,14 @@ VideoOut::VideoOutDriver& RenderContext::GetVideoOut() const {
 	return *m_video_out;
 }
 
+GuestGpu* RenderContext::GetGpuIfPresent() const noexcept {
+	return m_gpu.get();
+}
+
+VideoOut::VideoOutDriver* RenderContext::GetVideoOutIfPresent() const noexcept {
+	return m_video_out;
+}
+
 bool RenderContext::HandleFault(PageFaultAccess access, uint64_t fault_vaddr) noexcept {
 	// The host reports the faulting byte, not the instruction's access width. Both caches
 	// resolve its page; guessing a width can cross the end of a valid guest mapping.
diff --git a/src/graphics/host_gpu/renderer/renderContext.h b/src/graphics/host_gpu/renderer/renderContext.h
index e4052af..1818f14 100644
--- a/src/graphics/host_gpu/renderer/renderContext.h
+++ b/src/graphics/host_gpu/renderer/renderContext.h
@@ -45,6 +45,8 @@ public:
 	void                                    ShutdownGpu();
 	[[nodiscard]] GuestGpu&                 GetGpu() const;
 	[[nodiscard]] VideoOut::VideoOutDriver& GetVideoOut() const;
+	[[nodiscard]] GuestGpu*                 GetGpuIfPresent() const noexcept;
+	[[nodiscard]] VideoOut::VideoOutDriver* GetVideoOutIfPresent() const noexcept;
 
 	Common::Mutex&      GetMutex() { return m_mutex; }
 	CommandScheduler&   GetCommandScheduler() { return m_command_scheduler; }
diff --git a/src/graphics/presentation/videoOut.cpp b/src/graphics/presentation/videoOut.cpp
index e3c5100..a067899 100644
--- a/src/graphics/presentation/videoOut.cpp
+++ b/src/graphics/presentation/videoOut.cpp
@@ -233,6 +233,7 @@ public:
 	void Cancel(VideoOutConfig& cfg);
 	void Prepare(uint64_t request_id, Graphics::CommandBuffer& buffer);
 	void Complete(uint64_t request_id);
+	void NotifyGpuCommandQueued();
 	void WaitForSubmitSlot(VideoOutConfig& cfg);
 	void WaitForFramesAhead(VideoOutConfig& cfg, uint32_t max_frames_ahead);
 	void NoteGuestGpuFlipSubmit(void* sl_token);
@@ -243,6 +244,7 @@ public:
 	void Wait(VideoOutConfig& cfg, int index);
 
 private:
+	bool PumpGpuCommands();
 	enum class RequestState { Reserved, Recording, Ready, Presenting };
 
 	struct Request {
@@ -1363,8 +1365,105 @@ void FlipQueue::Complete(uint64_t request_id) {
 	}
 }
 
-void FlipQueue::WaitForSubmitSlot(VideoOutConfig& cfg) {
+// KYTY_FLIP_WAIT_PUMP=1: while Thread_Gpu waits in FlipQueue::Wait (WAIT_FLIP_DONE) or
+// WaitForSubmitSlot (16-deep flip queue), process commands other threads queued on it (unmaps,
+// readbacks, texture pages) instead of leaving them until the next flip completes (PR #2615).
+// Off by default; output-neutral when enabled.
+static bool FlipWaitPumpEnabled() noexcept {
+	static const bool enabled = [] {
+		const char* value = KYTY_GETENV("KYTY_FLIP_WAIT_PUMP");
+		return value != nullptr && std::string_view(value) != "0";
+	}();
+	return enabled;
+}
+
+// KYTY_DEBUG_FLIP_WAIT=1: every 5 s, the wait calls, time waited and pumped commands.
+static bool FlipWaitDebugEnabled() noexcept {
+	static const bool enabled = [] {
+		const char* value = KYTY_GETENV("KYTY_DEBUG_FLIP_WAIT");
+		return value != nullptr && std::string_view(value) != "0";
+	}();
+	return enabled;
+}
+
+static std::atomic<uint64_t> g_flip_wait_calls {0};
+static std::atomic<uint64_t> g_flip_wait_ns {0};
+static std::atomic<uint64_t> g_submit_slot_wait_calls {0};
+static std::atomic<uint64_t> g_submit_slot_wait_ns {0};
+static std::atomic<uint64_t> g_flip_wait_pumps {0};
+static std::atomic<uint64_t> g_flip_wait_commands {0};
+static std::atomic<int64_t>  g_flip_wait_next_report_ns {0};
+
+static uint64_t FlipWaitNowNs() noexcept {
+	return static_cast<uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(
+	    std::chrono::steady_clock::now().time_since_epoch()).count());
+}
+
+static void FlipWaitReport() {
+	const int64_t now = static_cast<int64_t>(FlipWaitNowNs());
+	int64_t       next = g_flip_wait_next_report_ns.load(std::memory_order_relaxed);
+	if (next != 0 && now < next) {
+		return;
+	}
+	if (!g_flip_wait_next_report_ns.compare_exchange_strong(next, now + 5'000'000'000LL,
+	                                                        std::memory_order_relaxed)) {
+		return;
+	}
+	const uint64_t wait_calls = g_flip_wait_calls.exchange(0, std::memory_order_relaxed);
+	const uint64_t wait_ns    = g_flip_wait_ns.exchange(0, std::memory_order_relaxed);
+	const uint64_t slot_calls = g_submit_slot_wait_calls.exchange(0, std::memory_order_relaxed);
+	const uint64_t slot_ns    = g_submit_slot_wait_ns.exchange(0, std::memory_order_relaxed);
+	const uint64_t pumps      = g_flip_wait_pumps.exchange(0, std::memory_order_relaxed);
+	const uint64_t commands   = g_flip_wait_commands.exchange(0, std::memory_order_relaxed);
+	const auto     avg_ms     = [](uint64_t ns, uint64_t calls) {
+		return calls != 0 ? static_cast<double>(ns) / 1e6 / static_cast<double>(calls) : 0.0;
+	};
+	std::printf("flip-wait: wait=%" PRIu64 " (%.2f ms total, %.2f ms avg) slot=%" PRIu64
+	            " (%.2f ms total, %.2f ms avg) pumps=%" PRIu64 " commands=%" PRIu64 "\n",
+	            wait_calls, static_cast<double>(wait_ns) / 1e6, avg_ms(wait_ns, wait_calls),
+	            slot_calls, static_cast<double>(slot_ns) / 1e6, avg_ms(slot_ns, slot_calls),
+	            pumps, commands);
+	std::fflush(stdout);
+}
+
+void FlipQueue::NotifyGpuCommandQueued() {
+	if (!FlipWaitPumpEnabled()) {
+		return;
+	}
 	Common::LockGuard lock(m_mutex);
+	m_done_cond_var.SignalAll();
+	m_submit_slot_cond_var.SignalAll();
+}
+
+// With m_mutex held: runs commands other threads left for the GPU thread. The flip-queue lock is
+// dropped around them: their callbacks complete flips (FlipQueue::Complete) and wait for GPU
+// ticks, and the waiting loops re-read their condition after this returns.
+bool FlipQueue::PumpGpuCommands() {
+	if (!FlipWaitPumpEnabled() || !Graphics::GuestGpu::IsGpuThread() ||
+	    !Graphics::GuestGpu::IsCommandProcessorThread()) {
+		return false;
+	}
+	auto* gpu = m_presenter.Renderer().GetGpuIfPresent();
+	if (gpu == nullptr || !gpu->HasPendingCommands()) {
+		return false;
+	}
+	const bool debug = FlipWaitDebugEnabled();
+	m_mutex.Unlock();
+	const uint32_t pumped = gpu->ProcessCommands();
+	m_mutex.Lock();
+	if (debug) {
+		g_flip_wait_pumps.fetch_add(1, std::memory_order_relaxed);
+		g_flip_wait_commands.fetch_add(pumped, std::memory_order_relaxed);
+	}
+	return true;
+}
+
+void FlipQueue::WaitForSubmitSlot(VideoOutConfig& cfg) {
+	const bool debug_wait = FlipWaitDebugEnabled();
+	if (debug_wait) [[unlikely]] {
+		g_submit_slot_wait_calls.fetch_add(1, std::memory_order_relaxed);
+	}
+	m_mutex.Lock();
 	auto belongs_to_port = [&cfg](const auto& request) { return request.cfg == &cfg; };
 	while (std::count_if(m_requests.begin(), m_requests.end(), belongs_to_port) +
 	           std::count_if(m_cpu_requests.begin(), m_cpu_requests.end(), belongs_to_port) >=
@@ -1372,7 +1471,20 @@ void FlipQueue::WaitForSubmitSlot(VideoOutConfig& cfg) {
 		if (m_requests.empty()) {
 			EXIT("video-out queue is saturated by CPU flips queued behind the current EOP\n");
 		}
-		m_submit_slot_cond_var.Wait(&m_mutex);
+		if (PumpGpuCommands()) {
+			continue;
+		}
+		if (debug_wait) [[unlikely]] {
+			const auto start = FlipWaitNowNs();
+			m_submit_slot_cond_var.Wait(&m_mutex);
+			g_submit_slot_wait_ns.fetch_add(FlipWaitNowNs() - start, std::memory_order_relaxed);
+		} else {
+			m_submit_slot_cond_var.Wait(&m_mutex);
+		}
+	}
+	m_mutex.Unlock();
+	if (debug_wait) [[unlikely]] {
+		FlipWaitReport();
 	}
 }
 
@@ -1459,7 +1571,11 @@ void FlipQueue::WaitForGpuFramesAhead(uint32_t max_frames_ahead) {
 }
 
 void FlipQueue::Wait(VideoOutConfig& cfg, int index) {
-	Common::LockGuard lock(m_mutex);
+	const bool debug_wait = FlipWaitDebugEnabled();
+	if (debug_wait) [[unlikely]] {
+		g_flip_wait_calls.fetch_add(1, std::memory_order_relaxed);
+	}
+	m_mutex.Lock();
 
 	auto has_request = [this, &cfg, index] {
 		auto matches = [&cfg, index](const auto& r) { return r.cfg == &cfg && r.index == index; };
@@ -1467,7 +1583,20 @@ void FlipQueue::Wait(VideoOutConfig& cfg, int index) {
 		       std::any_of(m_cpu_requests.begin(), m_cpu_requests.end(), matches);
 	};
 	while (has_request()) {
-		m_done_cond_var.Wait(&m_mutex);
+		if (PumpGpuCommands()) {
+			continue;
+		}
+		if (debug_wait) [[unlikely]] {
+			const auto start = FlipWaitNowNs();
+			m_done_cond_var.Wait(&m_mutex);
+			g_flip_wait_ns.fetch_add(FlipWaitNowNs() - start, std::memory_order_relaxed);
+		} else {
+			m_done_cond_var.Wait(&m_mutex);
+		}
+	}
+	m_mutex.Unlock();
+	if (debug_wait) [[unlikely]] {
+		FlipWaitReport();
 	}
 }
 
@@ -2118,6 +2247,10 @@ void VideoOutDriver::WaitFlipDone(int handle, int index) {
 	m_impl->GetFlipQueue().Wait(*ctx, index);
 }
 
+void VideoOutDriver::NotifyGpuCommandQueued() {
+	m_impl->GetFlipQueue().NotifyGpuCommandQueued();
+}
+
 KYTY_SYSV_ABI int VideoOutGetFlipStatus(int handle, VideoOutFlipStatus* status) {
 	PRINT_NAME();
 
diff --git a/src/graphics/presentation/videoOut.h b/src/graphics/presentation/videoOut.h
index 2839602..98ba89f 100644
--- a/src/graphics/presentation/videoOut.h
+++ b/src/graphics/presentation/videoOut.h
@@ -39,6 +39,7 @@ public:
 	void SubmitFlipPreparation(uint64_t request_id);
 	void WaitForSubmitSlot(int handle);
 	void WaitFlipDone(int handle, int index);
+	void NotifyGpuCommandQueued();
 
 	[[nodiscard]] Impl& State() noexcept;
 
```


## Tested result (2026-12-23)
- Built candidate and ran 260s smoke with `KYTY_FLIP_WAIT_PUMP=1 KYTY_DEBUG_FLIP_WAIT=1`: GAME SMOKE PASS, 0 errors, tutorial ~58.6 fps, median 55.6; instrumentation showed `flip-wait: wait=~290 (0.00 ms total) slot=0 (0.00 ms total) pumps=0 commands=0` throughout. FlipQueue waits are not the intro gap bottleneck; the pump is not enabled and the source experiment was reverted after the test (root binary restored to verified build).
