# Notices

## The game

*Castlevania: Harmony of Despair* and *Castlevania* are trademarks of Konami Digital Entertainment. This project is
an unofficial fan tool, not affiliated with or endorsed by Konami.

This repository contains **no game files**: no game data, art, music or text from the game or its DLC. The editor
builds its library of tiles, enemies and music from the player's own copy of the game on their own computer, and
levels made with it reference that content by number. You need your own copy of the game (and of any DLC you use).

The screenshots under `docs/` and in the user guide show the game's artwork in the editor and in the game; they are
included only to document how the tools work. That artwork remains the property of its owners and is not covered
by this project's license.

## Other projects

- **HarmonyRecomp** (the PC recompilation the tools work with) is a separate project with its own license. It is
  not included here; `build-runtime.cmd` and `tools/fetch_runtime_submodules.py` fetch and build it separately.
- **Lua 5.4** (`tools/hodproxy/behaviour/lua`, © Lua.org, PUC-Rio, MIT license; the notice is at the end of `lua.h`)
  and **wasm3** (`tools/hodproxy/behaviour/wasm3`, MIT license in its `LICENSE`) are included as source for the
  proxy's behaviour engine, with our changes listed in each folder's `PATCHES.md`. They keep their own licenses. Both
  are compiled into the HoD proxy the drop-in package ships; their license texts are copied into the package as
  `HoD Editor Files\licenses\Lua-LICENSE.txt` and `wasm3-LICENSE.txt`.
- **WAMR 2.4.6** (WebAssembly Micro Runtime, `tools/hodproxy/behaviour/wamr/src`: its AOT runtime files, unchanged,
  Apache License v2.0 with LLVM Exceptions in its `LICENSE`) is included as source for the proxy's compiled WebAssembly
  tier. The drop-in package also ships `wamrc.exe`, WAMR's AOT compiler built with **LLVM 20.1.8** (same license; with
  parts of zydis and zycore, MIT), in `HoD Editor Files\tools\bin\wamr` with their license files.
- **python-fsb5's Vorbis header table** (Simon Pinfold, HearthSim, MIT license,
  https://github.com/HearthSim/python-fsb5 at commit 5acfaed9b44167eeebbd5f0414745cc23a2104a7) is included as data in
  `tools/hodlib/fsb5/vorbis_headers.bin`: the Vorbis setup headers FMOD leaves out of FSB5 banks, which
  `tools/hodlib/fsb5vorbis.py` puts back so ffmpeg can decode a game's sounds (Gestalt's). Its license and source are in
  `tools/hodlib/fsb5/LICENSE.txt`; the drop-in package ships it and copies it as
  `HoD Editor Files\licenses\python-fsb5-LICENSE.txt`.
- **SoundFonts** offered by the editor are downloaded from their authors on request, under their own licenses
  (listed in the editor and in `toolchain/soundfonts/README.md`). None are included here.
- **The drop-in package** built by `tools/make_package.py` holds the tools compiled with Nuitka (Apache License
  2.0), with the Python runtime (Python Software Foundation License), NumPy (BSD license), Pillow (MIT-CMU license)
  and pefile (MIT license) built in; their license files are copied into the package, in
  `HoD Editor Files\licenses` (Python's also covers the libraries it ships, such as OpenSSL and libffi). `HoD Tools.exe`
  links Microsoft's WebView2 loader from the WebView2 SDK (BSD-style license, copied into the package as
  `licenses\WebView2-SDK-LICENSE.txt`) and shows the tools with the WebView2 runtime that comes with Windows. None of
  them are part of this repository.

## This project

Everything else here (the tools, the editor, the mod loader, the example level
`examples/Example Castle.json` and its music, which was made from the original tune `toolchain/soundfonts/demo_castle.mid`)
is released under the **GNU General Public License, version 3 or (at your option) any later version** (GPLv3, the
full text is in `LICENSE`). You may use, change and share it. If you share a program that contains or is built from
this code, you must share that whole program's source under the GPLv3 too, and keep these notices.

Versions up to and including 0.5.5-SUPERALPHA were released under the BSD Zero Clause License (0BSD). Those copies
stay under 0BSD; the GPLv3 covers the versions after them.

**Documentation and research data are under CC BY-SA 4.0.** This covers everything under `docs/` (the user guide,
the `.hodmod` guides, the research notes and their data files) and the enemy behaviour summaries in
`tools/hodlib/ai_originals/`. They are released under the Creative Commons Attribution-ShareAlike 4.0 International
License (`LICENSE-docs`) instead of the GPLv3. You may copy, change and share them if you credit "the HoD Tools
authors" and share what you make from them under CC BY-SA 4.0 too. CC BY-SA 4.0 material may be used in GPLv3
projects. The game artwork in the screenshots isn't ours and isn't covered (see "The game" above). The code examples
in `docs/HODMOD_REFERENCE_FOR_AI.md` and `docs/MARKUP_AND_BUILD.md` are free to copy into your own mods without any
conditions.

**What you make with the tools is yours.** Levels, chapters, music packs, enemies, `.hodmod` files and other content
that you make with the tools are not covered by the GPLv3 just because the tools made or installed them. Share them
under any terms you like. The GPLv3 covers only what copies or builds on this project's own code.

## Dana's CVHDmods

The parts ported from Dana's (danacrysalis) CVHDmods (<https://github.com/DanaCrysalis/CVHDmods>) are **not** covered
by this project's GPLv3 license. These are Nathan Graves, the CotM enemies, Glyphs, Shield Rod and Familiars: their
mod recipes and the code ported from Dana's mods. Dana released CVHDmods under the MIT License on 2026-11-25, so the
ported parts are under that license, copied below; keep it with any copy of them. Since 2026-12-02 no release of the
tools carries those five mods: Dana releases them herself, and the tools only load the copies players add.

Dana's own `docs/LEGAL.md` adds a note. Some of the Shield Rod and Familiars sources follow the public sotn-decomp
project's C as a behaviour reference. Review those sources before you publish them, if that matters where you
publish. No game assets are included; the mods are built on the player's PC from the player's own files.

```
MIT License

Copyright (c) 2026 DanaCrysalis

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
