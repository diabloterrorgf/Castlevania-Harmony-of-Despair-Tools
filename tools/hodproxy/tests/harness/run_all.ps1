# Builds and runs every behaviour engine test suite (from tools\hodproxy\tests\harness); prints each suite's last line.
# usage: powershell -File run_all.ps1 [-NoBuild]
param([switch]$NoBuild)
$d = $PSScriptRoot
Set-Location $d
$suites = @("core", "lua", "wasm", "loader", "api", "data", "timers", "state", "debug", "events", "deferred", "rules", "budget", "game", "store", "char", "fields_golden", "timing", "art", "castfire", "hubguest", "pure")
if (-not $NoBuild) {
  foreach ($s in $suites) {
    $o = cmd /c "`"$d\build_$s.cmd`"" 2>&1 | Select-String -NotMatch "vswhere|operable program"
    if ($LASTEXITCODE -ne 0) { "BUILD FAILED: $s"; $o | Select-Object -Last 20; exit 1 }
  }
}
$bad = 0
# the generated enemy templates (spec v0.30) must match their JSON
$g = py -3 -I "$d\..\..\..\..\tools\hodproxy\gen_enemy_templates.py" --check 2>&1
$gok = $LASTEXITCODE -eq 0
"enemy templates : $($g | Select-Object -Last 1)"
if (-not $gok) { $bad++ }
foreach ($s in $suites) {
  $p = Start-Process -FilePath "$d\out\test_bh_$s.exe" -NoNewWindow -PassThru -RedirectStandardOutput "$d\out\run_$s.txt"
  if (-not $p.WaitForExit(300000)) { Stop-Process -Id $p.Id -Force; "$s : KILLED (timeout)"; $bad++; continue }
  $fails = Select-String -Path "$d\out\run_$s.txt" -Pattern "^FAIL" | ForEach-Object { $_.Line }
  $last = Get-Content "$d\out\run_$s.txt" -Tail 1
  Select-String -Path "$d\out\run_$s.txt" -Pattern "^SKIPPED" | ForEach-Object { "   $($_.Line)" }   # (a skipped check must stay visible)
  "$s : $last"
  $fails | ForEach-Object { "   $_" }
  if ($last -notmatch " 0 failed$") { $bad++ }   # (Start-Process with a redirect doesn't keep the exit code)
}
exit $bad
