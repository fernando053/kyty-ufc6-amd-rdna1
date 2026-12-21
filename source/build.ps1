param(
    [Parameter(Mandatory=$true)][string]$Source,
    [string]$QtRoot = '',
    [string]$Build = '',
    [string]$Target = 'kyty_emulator',
    [string]$LlvmBin = '',
    [switch]$WithLauncher,
    [switch]$DryRun
)
$ErrorActionPreference = 'Stop'
$Source = (Resolve-Path -LiteralPath $Source).Path
if (-not $Build) { $Build = Join-Path $Source 'build' }
if (-not (Get-Command ninja -ErrorAction SilentlyContinue)) {
    throw 'Ninja is required (pip install ninja, or add it to PATH). Release builds are tested with -G Ninja.'
}
if ($WithLauncher) {
    if (-not $QtRoot) { throw '-WithLauncher requires -QtRoot <Qt 6.8.3 msvc2022_64>' }
    $QtRoot = (Resolve-Path -LiteralPath $QtRoot).Path
    if (-not (Test-Path (Join-Path $QtRoot 'lib\cmake'))) { throw "Qt cmake dir not found under $QtRoot\lib\cmake" }
} else { $QtRoot = '' }
if (-not $LlvmBin) { $LlvmBin = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\2022\BuildTools\VC\Tools\Llvm\x64\bin' }
if (-not (Test-Path (Join-Path $LlvmBin 'clang-cl.exe'))) { throw "clang-cl.exe not found in $LlvmBin (pass -LlvmBin <dir>)" }
$vcvars = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat'
if (-not (Test-Path $vcvars)) { throw "vcvars64.bat not found at $vcvars; install VS 2022 Build Tools (C++ workload)." }
# Import the MSVC/Windows SDK environment into this PowerShell process (needed for clang-cl headers/libs).
$envLines = & cmd.exe /d /s /c "`"$vcvars`" >nul && set"
if ($LASTEXITCODE -ne 0) { throw 'vcvars64.bat failed' }
foreach ($line in $envLines) {
    $i = $line.IndexOf('=')
    if ($i -gt 0) { Set-Item -Path ("Env:" + $line.Substring(0, $i)) -Value $line.Substring($i + 1) -ErrorAction SilentlyContinue }
}
$env:PATH = "$LlvmBin;$env:PATH"
$cmakeArgs = @('-S', $Source, '-B', $Build, '-G', 'Ninja', '-DCMAKE_BUILD_TYPE=Release',
    '-DCMAKE_C_COMPILER=clang-cl', '-DCMAKE_CXX_COMPILER=clang-cl',
    '-DKYTY_BUILD_ORIGIN=Fork', '-DKYTY_BUILD_REPOSITORY=Womack1127/KytyPS5-UFC6',
    ('-DKYTY_BUILD_LAUNCHER=' + $(if ($WithLauncher) { 'ON' } else { 'OFF' })))
if ($QtRoot) { $cmakeArgs += "-DCMAKE_PREFIX_PATH=$QtRoot\lib\cmake" }
if ($DryRun) {
    Write-Host ('cmake ' + ($cmakeArgs -join ' '))
    Write-Host "cmake --build `"$Build`" --target $Target --parallel"
    exit 0
}
& cmake @cmakeArgs
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& cmake --build $Build --target $Target --parallel
exit $LASTEXITCODE
