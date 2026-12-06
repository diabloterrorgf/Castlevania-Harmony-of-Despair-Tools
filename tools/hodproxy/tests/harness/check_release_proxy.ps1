# The release proxy with the compiled WASM tier (tools\hodproxy\build.cmd, 2026-12-01) built into out\release_proxy
# (objects kept in out\release_proxy_obj), checked against the plain dev proxy (build_proxy.cmd, the engine without the
# AOT tier) the way check_proxy.ps1 / check_proxy_aot.ps1 check theirs: TLS 8 bytes, the same exports, only allowed
# imports (check_proxy.ps1's list plus the AOT tier's GetSystemInfo), no SetConsoleCtrlHandler or AddVectored*, no
# static constructors (.CRT$XC) in the WAMR objects, and nothing naming this PC's user folder (leakcheck.py).
# Never writes tools\bin. Prints the md5.
$d = $PSScriptRoot
$R = (Resolve-Path "$d\..\..\..\..").Path
$rel = "$d\out\release_proxy"
$obj = "$d\out\release_proxy_obj"
$o = cmd /c "`"$d\build_proxy.cmd`"" 2>&1 | Select-String -NotMatch "vswhere|operable program"
if ($LASTEXITCODE -ne 0) { "BUILD FAILED: build_proxy.cmd"; $o | Select-Object -Last 20; exit 1 }
$o = cmd /c "`"$R\tools\hodproxy\build.cmd`" `"$rel`" `"$obj`"" 2>&1 | Select-String -NotMatch "vswhere|operable program"
if ($LASTEXITCODE -ne 0) { "BUILD FAILED: tools\hodproxy\build.cmd"; $o | Select-Object -Last 20; exit 1 }
$bin = "$R\toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin"
$plain = "$d\out\proxy\dxgi.dll"
$dll = "$rel\dxgi.dll"
$fail = 0
$tls = & "$bin\llvm-readobj.exe" --coff-tls-directory $dll
$s = [Convert]::ToInt64((($tls | Select-String "StartAddressOfRawData").Line -split "0x")[1], 16)
$e = [Convert]::ToInt64((($tls | Select-String "EndAddressOfRawData").Line -split "0x")[1], 16)
"TLS bytes: $($e - $s)"
if (($e - $s) -ne 8) { "FAIL: TLS is not 8 bytes"; $fail = 1 }
$ip = & "$bin\llvm-readobj.exe" --coff-imports $plain | Select-String "Name:|Symbol" | ForEach-Object { $_.Line.Trim() }
$ir = & "$bin\llvm-readobj.exe" --coff-imports $dll | Select-String "Name:|Symbol" | ForEach-Object { $_.Line.Trim() }
$diff = Compare-Object $ip $ir
$add = $diff | Where-Object { $_.SideIndicator -eq "=>" } | ForEach-Object { $_.InputObject }
$gone = $diff | Where-Object { $_.SideIndicator -eq "<=" } | ForEach-Object { $_.InputObject }
"imports beyond the plain engine build: $(@($add).Count); missing: $(@($gone).Count)"
$add | ForEach-Object { "  + $_" }
$gone | ForEach-Object { "  - $_" }
$unexpected = $add | Where-Object { $_ -notmatch "^Symbol: GetSystemInfo " }
if ($unexpected -or $gone) { "FAIL: imports differ beyond GetSystemInfo"; $fail = 1 }
"import DLLs: $((($ir | Select-String '^Name:') | ForEach-Object { $_.Line }) -join ', ')"
$bad = $ir | Select-String "SetConsoleCtrlHandler|AddVectored"
if ($bad) { "FORBIDDEN: $bad"; $fail = 1 }
$ep = & "$bin\llvm-readobj.exe" --coff-exports $plain | Select-String "Name:" | ForEach-Object { $_.Line.Trim() }
$er = & "$bin\llvm-readobj.exe" --coff-exports $dll | Select-String "Name:" | ForEach-Object { $_.Line.Trim() }
$ed = @(Compare-Object $ep $er).Count
"exports: plain $(@($ep).Count), release $(@($er).Count), differing $ed"
if ($ed -ne 0) { "FAIL: exports differ"; $fail = 1 }
$wo = @(Get-ChildItem "$obj\wamr\*" -Include *.o, *.obj)
$crt = $wo | ForEach-Object { & "$bin\llvm-objdump.exe" -h $_.FullName } | Select-String -SimpleMatch '.CRT$XC'
"WAMR objects: $($wo.Count); static constructors (.CRT`$XC) in them: $(@($crt).Count)"
if ($wo.Count -lt 28 -or @($crt).Count -ne 0) { "FAIL: WAMR objects missing or with static constructors"; $fail = 1 }
$lk = & py -3 "$R\tools\leakcheck.py" $dll
"leakcheck: $lk"
if ($LASTEXITCODE -ne 0) { "FAIL: the dll names the user folder"; $fail = 1 }
$pr = & py -3 -I "$R\tools\hodlib\proxyrelease.py" $dll   # (no retired port built in: HOD_RETIRED_NATHAN, 2026-12-01)
"proxyrelease: $pr"
if ($LASTEXITCODE -ne 0) { "FAIL: mod-specific code built in"; $fail = 1 }
"md5 release: $((Get-FileHash $dll -Algorithm MD5).Hash.ToLower())  size $((Get-Item $dll).Length) (plain $((Get-Item $plain).Length))"
if ($fail) { "RESULT: FAIL"; exit 1 } else { "RESULT: PASS" }
