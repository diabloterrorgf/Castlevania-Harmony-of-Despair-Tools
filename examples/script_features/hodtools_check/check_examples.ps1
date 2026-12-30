# Runs every example here through the Mod Loader's own checks, in the release package or in a checkout of the tools.
#   powershell -File examples/script_features/hodtools_check/check_examples.ps1
# For each folder with a hodmod.json: `hodtools pack` it (the manifest, item_slots, behaviour
# block and the engine's Lua 5.4 syntax check), then `hodtools check` (reads it as the Mod Loader does, and for a
# mod with overlays checks it on the game the Mod Loader is set to, listing every overlay hash that differs).
# `hodtools build-hashes <file> --out <new>` does the same and writes the real result hashes into a copy.
$root = Resolve-Path (Join-Path $PSScriptRoot "..\..\..")
$exe = Join-Path $root "HoD Editor Files\tools\hodtools.exe"
function Invoke-HodTools { if (Test-Path $exe) { & $exe @args } else { python (Join-Path $root "tools\hodtools.py") @args } }
$tmp = Join-Path $env:TEMP "script_features_check"
New-Item -ItemType Directory -Force $tmp | Out-Null
Get-ChildItem (Join-Path $PSScriptRoot "..") -Directory | ForEach-Object {
  $m = Join-Path $_.FullName "hodmod.json"
  if (-not (Test-Path $m)) { return }
  $out = Join-Path $tmp ($_.Name + ".hodmod")
  Write-Host "== $($_.Name)"
  Invoke-HodTools pack $_.FullName -o $out
  if ($LASTEXITCODE -eq 0) { Invoke-HodTools check $out }
}
