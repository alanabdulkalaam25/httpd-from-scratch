$ErrorActionPreference = "Stop"
$python = Join-Path $PSScriptRoot "..\.venv\Scripts\python.exe"
$driver = Join-Path $PSScriptRoot "benchmark_runner.py"
& $python $driver
if ($LASTEXITCODE -ne 0) { throw "Benchmark runner exited with code $LASTEXITCODE" }
