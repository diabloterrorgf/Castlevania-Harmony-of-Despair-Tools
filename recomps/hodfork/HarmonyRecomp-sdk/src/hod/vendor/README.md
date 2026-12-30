# Vendored from the HoD Map Editor's proxy

`modlines.h` is copied unchanged from `tools/hodproxy/` (HoD Map Editor commit ff85e76c): the `hodmods\modules.txt`
line rules (`src/hod/modules.cpp`). It is a generic helper, not one mod's logic.
**The fork's copy has its own rules since 2026-12-16** (T-recomp-fork-enemy-slots): the fourth field may say `any`, and the
64 limit on shot modules is gone. The proxy's copy stays as it is.

| File | What the fork uses it for |
|---|---|
| `modlines.h` | The `hodmods\modules.txt` line rules (`src/hod/modules.cpp`) |
| `roomscope.h`, `srwwait.h`, `lastband.h`, `lastrects.h`, `drapick.h`, `dra3walk.h` | Boss copies' room values (`src/hod/bosscopy.cpp`): the room-word lock and write stack, its bounded wait, Menace's edge bands and online rects, Dracula's 2nd-form pick / 3rd-form brain and walk (copied from HoD Map Editor commit fc011a90, unchanged since 30d71063; `lastrects.h`'s `ctx_*` / `hook` use the proxy's context layout and are not called: `bosscopy_game.cpp` passes `PPCContext` fields) |

**`drapick.h` has a rule of its own since 2026-12-25** (B-fork-dra3-slides-forever): Dracula's 3rd form slides toward the middle
of his room that he can reach, not toward the roomier side. The proxy's copy keeps the game's rule.

**Removed 2026-12-13 (T-recomp-fork-sdk-copy-options):** `padmap.h`, `padbox.h`, `audiodev.h` and `copyopts.h`. On
ReXGlue v0.14 the SDK fork does their work natively: the pad per copy is `hid.only_pad` (phase P5), pad B on a message
box is the SDK's prompt dialog (rexglue-sdk `p6-padbox`, SDK change 16), and the output device per copy is
`apu.output_device` (SDK fork commit 715181da; `src/hod/options.cpp` reads `HOD_AUDIO_DEVICE` / `audio_device` and
`host.cpp` sets it). The per-copy options are read by `src/hod/options.cpp`.
