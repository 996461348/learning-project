# 本机团队一键安装：venv、.env、Docker、建表、自检、演示
param(
    [switch]$SkipDocker,
    [switch]$SkipDemo
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$Args = @()
if ($SkipDocker) { $Args += "--skip-docker" }
if ($SkipDemo) { $Args += "--skip-demo" }

$Py = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Py)) {
    python -m venv (Join-Path $Root ".venv")
}

& $Py (Join-Path $Root "scripts\setup.py") @Args
exit $LASTEXITCODE
