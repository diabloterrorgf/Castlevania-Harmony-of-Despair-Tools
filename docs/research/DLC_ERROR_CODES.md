# DLC error codes (Mod Loader)

When the Mod Loader shows an official DLC as **not installed**, a short code sits next to it (for example `DLC-3`).
Hover over the code for the reason and what to do. When you ask for help, quote the code: it tells exactly which step
went wrong. The codes never change meaning; new ones get new numbers.

The check (`tools/hodlib/dlcdiag.py`) only reads files. It follows the way a DLC package reaches the game on
The older PC build (v0.6.0 read: `installer/`, `scripts/build.py`, `src/dlc.cpp`) and names the first step that
is broken:

1. **The setup's DLC folder.** HarmonyRecomp-Setup.exe asks for a DLC folder and remembers it (registry
   `HKCU\Software\HarmonyRecomp`, value `DlcDir`; also the line `DLC folder: ...` in `<game>\setup.log`). Every setup
   run ("Update / Repair") builds `dlc_packages.txt` from **that folder only** and copies the packages it lists into
   `<game>\dlc`. A package copied into `<game>\dlc` by hand is not listed again by the next setup run.
2. **The setup's build.** It leaves a package out when its code can't be recompiled (`DLC: <name> - LEFT OUT` in
   `setup.log`), and leaves all DLC out when the title update (the `000B0000` package) is missing.
3. **The game's start.** Every start, the game deletes installed packages that `dlc_packages.txt` doesn't list, and
   unpacks listed ones from `<game>\dlc` into the content folder it was started with (`--user_data_root`: the Mod
   Loader gives its own content folder, a launch script such as `Play Harmony of Despair.cmd` may give `<game>\user`,
   nothing at all, as with the setup's shortcuts, means `Documents\harmonyrecomp`).
4. **The file name.** A package file named over 42 characters is unpacked again at every start (see the warning at
   the top of the Mod Loader and its **Fix names** button).

| Code | Meaning | What to do |
|---|---|---|
| DLC-0 | Not in the Mod Loader's content folder, and this game build has no DLC list to check further (Dojutsu's build, or the older PC build before v0.3.2). | Install the DLC with that game's own DLC setup. |
| DLC-1 | No package file for it was found: not in the game's `dlc` folder, not in the setup's DLC folder. | Copy the package from your console (`58410A7A\00000002`) into the setup's DLC folder and run the setup again. |
| DLC-2 | The setup's DLC folder has it, but the game wasn't built with it. | Run the HarmonyRecomp setup again (Update / Repair). |
| DLC-3 | It is in the game's `dlc` folder but not in `dlc_packages.txt`, and the setup's DLC folder doesn't have it. Each setup run builds the list from that folder only, so it drops the package again (the "the setup doesn't pick up my DLC" case). | Copy the file into the setup's DLC folder, then run the setup again. Keep that a folder of its own: with the game's `dlc` folder as the setup's DLC folder, the setup fails (it would copy each package onto itself). A game built by hand (no setup): build it again with the package in the folder given to `build.py --dlc-dir`. |
| DLC-4 | It is in `<game>\dlc` and in `dlc_packages.txt`: the game unpacks it at its next start. | Start the game once (from the Mod Loader), close it, and look again. |
| DLC-5 | The game tried and could not install it at its last start (its log says so), or the listed file is there but can't be read as a package. | The file may be damaged: copy it again from your console. |
| DLC-6 | Its file name is over 42 characters, so the game unpacks it again at every start. | Use **Fix names** in the warning at the top of the Mod Loader. |
| DLC-7 | A note, not a problem: the game's last start used another content folder than the Mod Loader's (its log says which, on its `User data:` line). | Nothing, if you start the game from the Mod Loader: that start uses the Mod Loader's folder and installs the DLC there. |
| DLC-8 | The last setup run left it out: its code could not be recompiled, or it skipped the file (the tooltip quotes the setup's reason, for example a package it can't read). | See `<game>\setup.log`; for a skipped file use the original package from your console; for code that can't be recompiled a newer HarmonyRecomp release may help. |
| DLC-9 | The last setup run found DLC but left all of it out: the title update was missing. | Put the title update (`000B0000` package from your console) into the setup's DLC folder and run the setup again. |
| DLC-10 | `dlc_packages.txt` lists it, but its file is gone from the game's `dlc` folder. | Put the file back, or run the setup again with it in the setup's DLC folder. |

Order of the checks for a package the Mod Loader doesn't see, from the game's end back to the setup's (the first that
applies wins): a build without a DLC list gives DLC-7 when the game's last start used another folder that has it, else
DLC-0. Otherwise: long name (DLC-6); listed and there (DLC-5 when the game's log shows an install error, DLC-7 when
its last start used another folder, else DLC-4); listed but there and unreadable (DLC-5); listed but gone (DLC-10, also when a copy
under another name is there: the list goes by file name); left out by the setup, including packages it skipped as
unusable (DLC-8); title update missing, package in the setup's DLC folder (DLC-9); in the setup's DLC folder (DLC-2);
only in the game's `dlc` folder (DLC-3); nothing found (DLC-1).

DLC-7 comes only from the game's own log (the newest one next to the game, its `User data:` line): another folder
merely existing (`Documents\harmonyrecomp`, a launch script naming one) proves nothing, since a start from the Mod
Loader always uses the Mod Loader's folder.

**How codes look.** DLC-0, DLC-1, DLC-4 and DLC-7 describe a normal state (a DLC you don't have, one not unpacked yet,
a note about the last start) and show in grey. The others mean something is in the way that you can fix, and show in
amber.

The chapter list after a start from the Mod Loader is checked only once the game shows its main menu (before that,
the game may still be adding the DLC chapters), or 3 minutes after the base chapters appear if the game stays at
its title screen. The setup's DLC folder is looked through again when the folder itself changes, else every 5 minutes (a file added in
a subfolder of it can take that long to show).
