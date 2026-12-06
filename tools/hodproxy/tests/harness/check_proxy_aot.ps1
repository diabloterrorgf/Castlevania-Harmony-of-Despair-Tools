# C2: builds the plain dev proxy (build_proxy.cmd) and the AOT one (build_proxy_aot.cmd) and checks what the AOT tier
# adds: TLS still 8 bytes, the same exports, its new imports (kernel32 only, listed), no SetConsoleCtrlHandler or
# AddVectored*, and no static constructors (.CRT$XC*) in the WAMR objects. Prints both md5s.
$d = $PSScriptRoot
$R = (Resolve-Path "$d\..\..\..\..").Path
foreach ($b in @("build_proxy.cmd", "build_proxy_aot.cmd")) {
  $o = cmd /c "`"$d\$b`"" 2>&1 | Select-String -NotMatch "vswhere|operable program"
  if ($LASTEXITCODE -ne 0) { "BUILD FAILED: $b"; $o | Select-Object -Last 20; exit 1 }
}
$bin = "$R\toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin"
$plain = "$d\out\proxy\dxgi.dll"
$aot = "$d\out\proxy_aot\dxgi.dll"
foreach ($dll in @($plain, $aot)) {
  $tls = & "$bin\llvm-readobj.exe" --coff-tls-directory $dll
  $s = [Convert]::ToInt64((($tls | Select-String "StartAddressOfRawData").Line -split "0x")[1], 16)
  $e = [Convert]::ToInt64((($tls | Select-String "EndAddressOfRawData").Line -split "0x")[1], 16)
  "TLS bytes $(Split-Path (Split-Path $dll) -Leaf): $($e - $s)"
}
$ip = & "$bin\llvm-readobj.exe" --coff-imports $plain | Select-String "Name:|Symbol" | ForEach-Object { $_.Line.Trim() }
$ia = & "$bin\llvm-readobj.exe" --coff-imports $aot | Select-String "Name:|Symbol" | ForEach-Object { $_.Line.Trim() }
$add = Compare-Object $ip $ia | Where-Object { $_.SideIndicator -eq "=>" } | ForEach-Object { $_.InputObject }
$gone = Compare-Object $ip $ia | Where-Object { $_.SideIndicator -eq "<=" } | ForEach-Object { $_.InputObject }
"imports the AOT tier adds: $(@($add).Count)"
$add | ForEach-Object { "  + $_" }
$gone | ForEach-Object { "  - $_" }
$dlls = $ia | Select-String "^Name:" | ForEach-Object { $_.Line }
"import DLLs: $($dlls -join ', ')"
$bad = $ia | Select-String "SetConsoleCtrlHandler|AddVectored"
if ($bad) { "FORBIDDEN: $bad" }
$ep = & "$bin\llvm-readobj.exe" --coff-exports $plain | Select-String "Name:" | ForEach-Object { $_.Line.Trim() }
$ea = & "$bin\llvm-readobj.exe" --coff-exports $aot | Select-String "Name:" | ForEach-Object { $_.Line.Trim() }
"exports: plain $(@($ep).Count), aot $(@($ea).Count), differing $(@(Compare-Object $ep $ea).Count)"
$crt = Get-ChildItem "$d\out\proxy_aot\wamr\*" -Include *.o, *.obj | ForEach-Object { & "$bin\llvm-objdump.exe" -h $_.FullName } | Select-String -SimpleMatch '.CRT$XC'
"static constructors (.CRT`$XC) in WAMR objects: $(@($crt).Count)"
"md5 plain: $((Get-FileHash $plain -Algorithm MD5).Hash.ToLower())"
"md5 aot:   $((Get-FileHash $aot -Algorithm MD5).Hash.ToLower())  size $((Get-Item $aot).Length) vs $((Get-Item $plain).Length)"
