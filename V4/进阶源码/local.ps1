# Optional setup for a local PowerShell session. Keep machine overrides untracked.
Set-Location -LiteralPath $PSScriptRoot
$env:PYTHONUTF8 = '1'
$privateConfig = Join-Path $PSScriptRoot 'local.private.ps1'
if (Test-Path -LiteralPath $privateConfig -PathType Leaf) { . $privateConfig }
$venv = Join-Path $PSScriptRoot '.venv/Scripts'
if (Test-Path -LiteralPath (Join-Path $venv 'python.exe')) { $env:Path = "$venv;$env:Path" }
