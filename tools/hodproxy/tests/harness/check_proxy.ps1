# Builds the dev proxy (build_proxy.cmd) and runs the §8.4 checks: TLS 8 bytes, only the 5 allowed added imports,
# no console-control or vectored handlers. Prints the DLL's md5.
$d = $PSScriptRoot
$R = (Resolve-Path "$d\..\..\..\..").Path
$o = cmd /c "`"$d\build_proxy.cmd`"" 2>&1 | Select-String -NotMatch "vswhere|operable program"
if ($LASTEXITCODE -ne 0) { "BUILD FAILED"; $o | Select-Object -Last 20; exit 1 }
$ro = "$R\toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin\llvm-readobj.exe"
$dll = "$d\out\proxy\dxgi.dll"
$tls = & $ro --coff-tls-directory $dll
$s = [Convert]::ToInt64((($tls | Select-String "StartAddressOfRawData").Line -split "0x")[1], 16)
$e = [Convert]::ToInt64((($tls | Select-String "EndAddressOfRawData").Line -split "0x")[1], 16)
"TLS bytes: $($e - $s)"
& $ro --coff-imports $dll | Select-String "Name:|Symbol" | ForEach-Object { $_.Line.Trim() } | Out-File -Encoding utf8 "$d\out\imp_bh.txt"
& $ro --coff-imports "$R\tools\bin\hodproxy\dxgi.dll" | Select-String "Name:|Symbol" | ForEach-Object { $_.Line.Trim() } | Out-File -Encoding utf8 "$d\out\imp_rel.txt"
$allowed = "CompareStringW|GetCurrentThread |GetCurrentThreadStackLimits|QueryPerformanceFrequency|QueryThreadCycleTime|SwitchToThread"
# (mod save data, bh_store.h: its files, the boot lock worker, the times; 2026-11-30)
$allowed += "|CompareStringOrdinal|CreateDirectoryW|CreateEventW|CreateThread|DeleteFileW|FindFirstFileW|GetFullPathNameW|GetLocalTime|GetSystemTime|LocalFree|ReplaceFileW|SetEvent|Sleep |WaitForSingleObject"
$diff = Compare-Object (Get-Content "$d\out\imp_rel.txt") (Get-Content "$d\out\imp_bh.txt")
$extra = $diff | Where-Object { $_.SideIndicator -eq "=>" -and $_.InputObject -notmatch "Symbol: ($allowed)" }
$gone = $diff | Where-Object { $_.SideIndicator -eq "<=" }
"added imports: $(($diff | Where-Object { $_.SideIndicator -eq '=>' }).Count) (unexpected: $(@($extra).Count), missing vs release: $(@($gone).Count))"
$extra | ForEach-Object { "  UNEXPECTED $($_.InputObject)" }
$bad = Select-String -Path "$d\out\imp_bh.txt" -Pattern "SetConsoleCtrlHandler|AddVectored"
if ($bad) { "FORBIDDEN: $bad" }
"md5: $((Get-FileHash $dll -Algorithm MD5).Hash.ToLower())"
