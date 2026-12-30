@echo off
rem Fix online on a new PC (HoD Tools 1.0.0)
rem A new Windows fetches some of the certificates of secure web pages only when one of Windows' own programs asks for such a page.
rem HoD Tools can't ask for that itself. This file opens two pages with Windows PowerShell, so that Windows fetches what it lacks from
rem Microsoft. It installs nothing itself, changes no setting and needs no administrator.
title Fix online on a new PC
echo.
echo  HoD Tools: Fix online on a new PC
echo.
echo  If the Mod Loader says "Room codes don't work right now" on a new PC,
echo  Windows may still lack a certificate. This lets Windows fetch it.
echo  Nothing else on your PC is changed. It takes a few seconds.
echo.
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -Command "$ProgressPreference='SilentlyContinue'; [Net.ServicePointManager]::SecurityProtocol=[Net.ServicePointManager]::SecurityProtocol -bor 3072; $bad=0; foreach($p in @(@('Room codes','https://openhod-rooms.openhod.workers.dev/v1/status'),@('Updates (GitHub)','https://api.github.com'))){ $why=''; try { $null=Invoke-WebRequest -UseBasicParsing -TimeoutSec 30 -UserAgent 'OpenHoD-tools' -Uri $p[1] } catch { if(-not $_.Exception.Response){ $why=$_.Exception.Message } }; if($why){ $bad=1; Write-Host ('  NOT reached: '+$p[0]+'. '+$why) } else { Write-Host ('  OK: '+$p[0]) } }; exit $bad"
if errorlevel 1 goto failed
echo.
echo  Done. Close HoD Tools if it is open, and start it again.
goto end
:failed
echo.
echo  Not everything could be reached. Check that this PC is online and that its
echo  date and time are right, then run this file again. If it stays like this,
echo  a firewall or a virus scanner may block it, or the service is down.
:end
echo.
pause
