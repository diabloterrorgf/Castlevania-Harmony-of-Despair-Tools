# Launch HarmonyRecomp with every path kept inside this project folder.
#   .\run-game.ps1              release runtime from runtime\release
#   .\run-game.ps1 -Exe <path>  a locally built harmonyrecomp.exe
param(
    [string]$Exe = "$PSScriptRoot\runtime\release\HarmonyRecomp-windows-amd64\harmonyrecomp.exe",
    [switch]$Fullscreen,
    [switch]$Pad,   # scripted controller driven by tools\pad.py (unattended testing)
    [string[]]$Extra = @()
)
$root = $PSScriptRoot
# This script points the game at the checkout's own game\game-data and game\content. A build that keeps a
# dlc_packages.txt next to its exe (the older PC build) deletes every installed package that list doesn't name,
# so started this way it wipes game\content's DLC installs and misses its own user folder. Such a build is started by
# the editor's Play (play_chapter --launch, gamepaths.launch_command) or the Mod Loader instead.
if (Test-Path -LiteralPath (Join-Path (Split-Path $Exe) "dlc_packages.txt")) {
    Write-Error ("run-game.ps1 only starts builds that use this checkout's game\content. $Exe keeps a dlc_packages.txt " +
                 "(the older PC build's layout): start it with the editor's Play or the Mod Loader, which pass its own folders.")
    exit 2
}
New-Item -ItemType Directory -Force "$root\game\cache", "$root\game\online", "$root\game\logs" | Out-Null
$log = "$root\game\logs\harmony-$(Get-Date -Format yyyyMMdd-HHmmss).log"
$args = @(
    "--game_data_root=$root\game\game-data",
    "--update_data_root=$root\game\game-data",
    "--user_data_root=$root\game\content",
    "--gpu_plugin=xenos",
    "--user_name=Editor",
    "--cache_root=$root\game\cache",
    "--online_status_directory=$root\game\online",
    "--session_directory_url=",
    "--lan_online=false",
    "--mnk_mode=true",
    "--license_mask=1",
    "--fullscreen=$(if ($Fullscreen) {'true'} else {'false'})",
    "--log_file=$log"
) + $Extra
if ($Pad) {
    # The controller needs an initial schedule that ends neutral; tools\pad.py appends to it.
    $script = "$root\game\pad_script.txt"
    [IO.File]::WriteAllText($script, "0 0 0 0 0 0 0 0`n")
    $args += @("--input_script=$script", "--input_script_append=true")
}
# Start-Process joins arguments with spaces, so quote each one (the project path has spaces).
$quoted = $args | ForEach-Object { if ($_ -match '=(.*\s.*)$') { $_ -replace '=(.*)$', '="$1"' } else { $_ } }
Write-Host "Log: $log"
Start-Process -FilePath $Exe -ArgumentList $quoted -WorkingDirectory (Split-Path $Exe)
