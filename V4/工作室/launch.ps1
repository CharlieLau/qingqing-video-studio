$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
$overrides=Join-Path $PSScriptRoot 'studio.private.ps1'
if(Test-Path -LiteralPath $overrides){. $overrides}
$env:PYTHONUTF8='1'
$config=Join-Path $HOME '.finecut/avatar.json'
if($env:FINECUT_AVATAR_CONFIG){$config=$env:FINECUT_AVATAR_CONFIG}
if(Test-Path -LiteralPath $config){
  $cfg=Get-Content -LiteralPath $config -Raw -Encoding UTF8 | ConvertFrom-Json
  if(-not $env:H3TM_TOKEN -and $cfg.manager){
    $login=Join-Path $cfg.manager 'data/token.dpapi.xml'
    if(Test-Path -LiteralPath $login){
      $secret=Import-Clixml -LiteralPath $login
      $env:H3TM_TOKEN=[System.Management.Automation.PSCredential]::new('H3TaskManager',$secret).GetNetworkCredential().Password
    }
  }
}
$python='python'
if($env:STUDIO_PYTHON){$python=$env:STUDIO_PYTHON}
& $python -B -u app.py @args
