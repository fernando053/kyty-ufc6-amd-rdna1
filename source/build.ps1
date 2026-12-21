param(
    [Parameter(Mandatory=$true)][string]$Source,
    [Parameter(Mandatory=$true)][string]$QtRoot,
    [string]$Build = '',
    [string]$Target = 'kyty_emulator'
)
$ErrorActionPreference = 'Stop'
$Source = (Resolve-Path -LiteralPath $Source).Path
if (-not $Build) { $Build = Join-Path $Source 'build' }
$llvm = 'C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Tools\Llvm\x64\bin'
if (Test-Path $llvm) { $env:PATH = "$llvm;$env:PATH" }
$vcvars = 'C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat'
if (-not (Get-Command clang-cl -ErrorAction SilentlyContinue) -and (Test-Path $vcvars)) {
    throw 'clang-cl not on PATH. Run build-env.cmd/vcvars64.bat or add LLVM x64 bin to PATH.'
}
$gen = if (Get-Command Ninja -ErrorAction SilentlyContinue) { 'Ninja' } else { 'Visual Studio 17 2022' }
cmake -S $Source -B $Build -G $gen -DCMAKE_BUILD_TYPE=Release `
  -DCMAKE_C_COMPILER=clang-cl -DCMAKE_CXX_COMPILER=clang-cl `
  -DCMAKE_PREFIX_PATH="$QtRoot\lib\cmake" -DKYTY_BUILD_ORIGIN=Fork `
  -DKYTY_BUILD_REPOSITORY=Womack1127/KytyPS5-UFC6
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
cmake --build $Build --target $Target --parallel
