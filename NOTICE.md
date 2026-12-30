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

- **OpenHoD's own parts** (HarmonyRecomp, the ReXGlue SDK and what they use) are listed under "OpenHoD, the game" below.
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
- **OpenHoD made on the player's PC**: the drop-in package's folder `HoD Editor Files\openhod_kit`, which makes OpenHoD's
  program from the player's own Xbox 360 files, holds the compiler **Clang** and the linker **LLD** (LLVM 22.1.8, Apache License v2.0 with LLVM Exceptions), the
  translator and libraries of the **ReXGlue SDK** (BSD 3-Clause; its translator holds GNU binutils' PowerPC disassembler,
  GPL 2 or later) and our finished program. The text of every licence is in
  `HoD Editor Files\openhod_kit\licenses`. It holds neither the game's program nor any of its files, and none of Microsoft's headers or
  libraries; some functions of our program replace the game's own and follow them, with our changes. None of the kit is part of this repository.
- **SoundFonts** offered by the editor are downloaded from their authors on request, under their own licenses
  (listed in the editor and in `toolchain/soundfonts/README.md`). None are included here.
- **The drop-in package** built by `tools/make_package.py` holds the tools compiled with Nuitka (Apache License
  2.0), with the Python runtime (Python Software Foundation License), NumPy (BSD license), Pillow (MIT-CMU license)
  and pefile (MIT license) built in; their license files are copied into the package, in
  `HoD Editor Files\licenses` (Python's also covers the libraries it ships, such as OpenSSL and libffi). `HoD Tools.exe`
  links Microsoft's WebView2 loader from the WebView2 SDK (BSD-style license, copied into the package as
  `licenses\WebView2-SDK-LICENSE.txt`) and shows the tools with the WebView2 runtime that comes with Windows. None of
  them are part of this repository.
- **Microsoft's C++ runtime files** `vcruntime140.dll`, `vcruntime140_1.dll` (they come with Python) and `msvcp140-<number>.dll` (it comes
  with NumPy) are in the drop-in package because `hodtools.exe` needs them. They are copyrighted by Microsoft Corporation, unchanged, and not
  covered by this project's licenses. They are Microsoft's "Distributable Code": you may pass them on only as part of the package, on the
  conditions at "Additional Conditions for this Windows binary build" in `HoD Editor Files\licenses\Python-LICENSE.txt`. In short: don't
  change Microsoft's notices, don't suggest that Microsoft made or endorses the program, don't use them on anything but Microsoft's
  platforms, and don't put them into harmful programs.

## OpenHoD, the game

OpenHoD is a fork of HarmonyRecomp on a changed copy of the ReXGlue SDK. Their sources are in this repository, under the tag of each release
(`OPENHOD_SOURCE.md`); each keeps its own license, and its full text is in the folder named here. In the Android app, **About and licences** shows every text.

| Part | Copyright | License | Text |
| --- | --- | --- | --- |
| What OpenHoD adds to HarmonyRecomp | the HoD Tools authors | GPL 3 or later, with the additional permission below | `LICENSE` here |
| [HarmonyRecomp](https://github.com/Wrexxial/HarmonyRecomp) | 2026 the HarmonyRecomp contributors | BSD 3-Clause | `LICENSE` of OpenHoD's sources |
| [NocturneRecomp](https://github.com/birabittoh/NocturneRecomp): the reader for Xbox packages | 2026 Marco Andronaco | MIT | `scripts/LICENSE-NocturneRecomp.txt` there |
| [ReXGlue SDK](https://github.com/rexglue/rexglue-sdk) | 2026 Tom Clay | BSD 3-Clause | the SDK's `LICENSE` |
| [Xenia](https://github.com/xenia-project/xenia), in the SDK | 2022 Ben Vanik and Xenia project contributors | BSD 3-Clause | the same |
| [Harmony-of-Despair](https://github.com/Dojutsu/Harmony-of-Despair) by Dojutsu: two fixes in the SDK, one by Full-Send-Comp | as ReXGlue | BSD 3-Clause | the SDK's `CREDITS.md` |
| AMD FidelityFX Super Resolution 1 | 2021 Advanced Micro Devices, Inc. | MIT | the SDK's `CREDITS.md` |
| [FFmpeg](https://ffmpeg.org) (sound) | the FFmpeg developers | LGPL 2.1 or later | the SDK's `thirdparty/FFmpeg` |
| [libmspack](https://github.com/kyz/libmspack) (unpacks the game's program) | Stuart Caie | LGPL 2.1 | the SDK's `thirdparty/libmspack` |
| [GNU binutils](https://www.gnu.org/software/binutils), PowerPC disassembler, in the translator only | Free Software Foundation, Inc. | GPL 2 or later | the SDK's `thirdparty/disasm` |
| [SDL 3](https://libsdl.org) | 1997-2026 Sam Lantinga | zlib | the SDK's `thirdparty` |
| Vulkan Headers; Vulkan Memory Allocator | 2015-2023 The Khronos Group Inc.; 2017-2026 Advanced Micro Devices, Inc. | Apache 2.0 or MIT; MIT | the same |
| glslang; DirectX Shader Compiler; DXBC checksum | their authors; 2003-2015 University of Illinois at Urbana-Champaign; 2016-2018 Advanced Micro Devices, Inc. | each its own | the same |
| ExCrypt; TLSF; SIMD Everywhere; stb; xxHash | 2020 emoose; Matthew Conte; 2017 Evan Nemerson; 2017 Sean Barrett; 2012-2021 Yann Collet | BSD 3-Clause; BSD 3-Clause; MIT; MIT or public domain; BSD 2-Clause | the same |
| spdlog; toml++; Tracy; RenderDoc's API header | 2016 Gabi Melman and contributors; Mark Gillard; 2017-2025 Bartosz Taudul; 2015-2016 Baldur Karlsson | MIT; MIT; BSD 3-Clause; MIT | the same |
| CLI11; inja; JSON for Modern C++ (in the translator) | the CLI11 authors; 2018-2025 Lars Berscheid; 2013-2021 Niels Lohmann | BSD 3-Clause; MIT; MIT | the same |
| Proggy Fonts; Roboto | 2004, 2005 Tristan Grimmer; Google | MIT; Apache 2.0 | the same |
| [GameNetworkingSockets](https://github.com/ValveSoftware/GameNetworkingSockets) (online play) | 2018 Valve Corporation | BSD 3-Clause | its `LICENSE` |
| [Protocol Buffers](https://github.com/protocolbuffers/protobuf); [OpenSSL](https://www.openssl.org) (online play) | 2008 Google Inc.; the OpenSSL authors | BSD 3-Clause; Apache 2.0 | their `LICENSE` files |
| `steam_api64.dll` (Steam rooms), only beside a game where the Mod Loader has a copy | Valve Corporation | Valve's own: the Steamworks SDK Access Agreement, not open source | <https://partner.steamgames.com/documentation/sdk_access_agreement> |
| [Monocypher](https://monocypher.org) 4.0.2 (rooms by code) | 2017-2023 Loup Vaillant, Michael Savage, Fabio Scotoni | BSD 2-Clause or CC0 | `src/online/room/monocypher/LICENCE.md` of OpenHoD's sources |
| Lua, wasm3, WAMR (mods) | see above | see above | see above |
| Clang and LLD; the Android NDK's C++ library; Python, NumPy, Pillow, Expat, libffi, liblzma (Android app only) | their authors | each its own | the app's **About and licences** |

### Additional permission under section 7 of the GPL

This goes with every part of the HoD Tools and of OpenHoD's additions that the HoD Tools authors put under the GNU GPL, version 3 or later:

> Additional permission under GNU GPL version 3 section 7: if you modify this Program, or any covered work, by linking or combining it with
> (a) code or data of *Castlevania: Harmony of Despair*, its title updates or its downloadable content, also as translated from your own copy
> by the ReXGlue SDK, or (b) libraries, headers or runtime files of Microsoft Windows, Visual C++, DirectX or the Windows SDK, or modified
> versions of these, the licensors of this Program grant you additional permission to convey the resulting work. Corresponding Source for a
> non-source form of such a combination need not include the parts named in (a) and (b).

It is a permission from us, for our own parts. It gives nobody any right to the game: its code and data belong to Konami, a finished OpenHoD holds
them, and we ask you not to pass one on (`TERMS.md`). Parts of other people keep their own licenses. You may leave this permission out of your
own version.

What these licenses ask for: whoever passes on a built OpenHoD keeps these notices with it, and offers the source of exactly that version of
the GPL and LGPL parts, with our changes. The names of HarmonyRecomp, ReXGlue, Xenia, Valve, Google and their contributors may not be
used to advertise it. A built game also holds Konami's own program in another form. It is not ours to license, so don't share it.

The BSD 3-Clause License, as HarmonyRecomp and the ReXGlue SDK use it:

```
Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

1. Redistributions of source code must retain the above copyright notice, this
   list of conditions and the following disclaimer.

2. Redistributions in binary form must reproduce the above copyright notice,
   this list of conditions and the following disclaimer in the documentation
   and/or other materials provided with the distribution.

3. Neither the name of the copyright holder nor the names of its
   contributors may be used to endorse or promote products derived from
   this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE
FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY,
OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```

## This project

Everything else in this repository (the tools, the editor, the mod loader, the example level
`examples/Example Castle.json` and its music, which was made from the original tune `toolchain/soundfonts/demo_castle.mid`)
is released under the **GNU General Public License, version 3 or (at your option) any later version** (GPLv3, the
full text is in `LICENSE`). You may use, change and share it. If you share a program that contains or is built from
this code, you must share that whole program's source under the GPLv3 too, and keep these notices.

Versions up to and including 0.5.5 were released under the BSD Zero Clause License (0BSD). Those copies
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
by this project's GPLv3 license. These are Nathan Graves, Rusty, the CotM enemies, Shanoa's Glyphs, and Alucard's Shield Rod and Familiars: the five mods, and the
recipes and code in the tools that were ported from Dana's mods. Dana released CVHDmods under the MIT License on
2026-11-25, so these parts are under that license, copied below; keep it with any copy of them. HoD Tools 1.0.0 comes
with the five mods, changed by us for OpenHoD (`tools/modloader/mods`, their sources in `tools/modloader/dana`).

Dana's own `docs/LEGAL.md` adds a note. Some of the Shield Rod and Familiars sources follow the public sotn-decomp
project's C as a behaviour reference. Review those sources before you publish them, if that matters where you
publish. No game's files are in the mods: art and sound are made on the player's PC from the player's own games. The
two pictures they carry (Nathan's portrait and a card's frame) were made for the mods.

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
