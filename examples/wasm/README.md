# WebAssembly behaviour mods: two examples

A behaviour mod is a `.hodmod` that carries scripts. The HoD proxy's behaviour engine runs them inside the game.
A script can be Lua or WebAssembly (WASM). These two examples are WASM, written in C:

| Folder | What it is | Built mod |
| --- | --- | --- |
| `refectio/` | A Shanoa glyph, Refectio. Casting it heals over 20 seconds and gives mastery points. | `refectio/refectio-wasm.hodmod` |
| `bench/` | A speed test. It does the same fixed work every frame in five timed windows and logs when each starts and ends. | `bench/bench-wasm.hodmod` |

You can use a built `.hodmod` as it is, or change the C and build it again with one command.

**In the release package:** add a built `.hodmod` in the Mod Loader as it is. To build one again after changing the C
you need the tools' source code from GitHub (the packer uses its Python `tools/hodlib` folder, which the package
doesn't have as source): put this `examples/wasm` folder in that checkout and follow "Build a .hodmod" below.

## What a WASM behaviour mod is

- A `.hodmod` is a zip. It holds `hodmod.json` (the manifest) and a `files/` folder.
- The manifest has a `behaviour` block. It lists the scripts (`"wasm": "files/behaviour/main.wasm"`), the data files the
  scripts read (JSON), and what the mod needs.
- The module exports `hod_init`. The engine calls it once at the start of the game. In `hod_init` the script
  registers its handlers with `hod.on` (a cast, a frame, an update, the end of a stage).
- Everything the script does to the game goes through functions imported from the module `"hod"`. Nothing else is
  allowed, so a script cannot reach the game's files or memory.
- Each handler has a budget of work per call. A script that runs too long is stopped. This is why the bench example
  is useful: it shows how much work a frame can hold.

The full rules are in `docs/HODMOD_REFERENCE_FOR_AI.md` section 10.3 and in
`docs/research/behaviour_api/BEHAVIOUR_API_SPEC.md`.

## What you need

- **clang with the wasm32 target.** LLVM for Windows (any recent version; the checkout's `toolchain` folder has
  LLVM 20) or wasi-sdk both work. We do not ship a compiler. You do not need a C library: the examples are built
  with `-nostdlib`.
- **Python 3** (the launcher `py -3`). The packer uses the checkout's `tools/hodlib` folder, so keep `examples/`
  next to `tools/`.

## The compile flags

```
clang --target=wasm32 -mcpu=mvp -O2 -nostdlib -fno-builtin -Wl,--no-entry -Wl,--allow-undefined ^
  -Wl,--initial-memory=131072 -Wl,--max-memory=16777216 main.c -o main.wasm
```

| Flag | Why |
| --- | --- |
| `--target=wasm32 -mcpu=mvp` | WebAssembly 1.0 (MVP) only. No SIMD, no bulk memory, no sign extension, no multi-value. The engine and the Mod Loader refuse anything newer. |
| `-nostdlib -fno-builtin` | No C library, no start file. The examples have their own tiny helpers. |
| `-Wl,--no-entry` | There is no `main`. The module exports `hod_init` instead. |
| `-Wl,--allow-undefined` | The `hod` functions are not defined in C. They are imports. |
| `-Wl,--initial-memory=131072` | 2 pages (128 KB) of memory to start with. |
| `-Wl,--max-memory=16777216` | 256 pages (16 MB). The memory must declare a maximum, and it may not be above 256 pages. |

In the C source, an import and the export look like this:

```c
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))
IMP("log") void hod_log(int level, const char* p, int len);
EXP("hod_init") void hod_init(void) { /* ... */ }
```

The limits: a module is at most 4 MB. Every import comes from `"hod"`, with the name and signature the API has.
`hod_init` takes nothing and returns nothing. If a module breaks a rule, `tools/hodlib/wasmcheck.py` says why, and the
packer shows that message.

## Build a .hodmod

From a command prompt, in an example folder:

```
refectio\build.cmd
bench\build.cmd
```

`build.cmd` finds clang (the `CLANG` variable, then `clang` on the PATH, then the checkout's `toolchain` folder),
compiles `main.c` to `main.wasm`, and runs the packer. To pack without compiling (for example after you edit only
`hodmod.json` or the data JSON):

```
py -3 examples\wasm\pack_hodmod.py examples\wasm\refectio
```

`pack_hodmod.py <folder>` writes `<id>.hodmod` into the folder. It runs the checks the Mod Loader runs when it reads a
`.hodmod`: the manifest's rules (format 2 for `refectio`, format 1 for `bench`), the script limits, `wasmcheck` on every `.wasm`, and the rule that
a mod holds no native code (`.dll`, `.exe`, `.o`, `.aot`). If a check fails, it prints the reason, writes nothing and
exits with 1.

A folder holds `hodmod.json`, `main.c`, `main.wasm`, the data JSON (`settings.json`) and `build.cmd`. In the manifest
a path like `files/behaviour/main.wasm` means the file `main.wasm` in the folder.

## Test it offline

```
py -3 examples\wasm\test_examples.py
```

It checks that each `main.wasm` passes `wasmcheck`, that `main.c` builds that same `main.wasm` (skipped, with a note, when
no clang is found), that each committed `.hodmod` equals a fresh pack and parses, and that the packer refuses a bad
module. It does not start the game.

## Install it in the Mod Loader

1. Start the Mod Loader.
2. Drop the `.hodmod` file on its window (or the folder of mods).
3. Select the mod in the game mods list, turn it on with the arrow button, and press **Install**.
4. Press **Start the game**.

`refectio` is a format 2 mod (no slot numbers): it runs on OpenHoD only. `bench` is format 1 and needs a HoD proxy build
with the behaviour engine (the Mod Loader says "update the HoD proxy" if yours is too old).

At each Start the Mod Loader compiles every WASM script to native code, when its compile tools (`hodwasmprep` and
`wamrc`) are there. Then the proxy runs the compiled code. When the tools are not there, or a compile fails, the script
runs on wasm3, the interpreter, and nothing else changes. The compiled copy is made on your PC and is kept in the
Mod Loader's own `loader_data/aotcache` folder. It is never put into a `.hodmod`. In the benchmark, compiled code was 8 to 15 times faster on pure compute and no faster on host calls.

## Example 1: `refectio/`

Refectio on the behaviour API, in C (`main.c`, about 260 lines). A cast of the glyph by the local player heals HP in
20 ticks, one a second, through the game's own recovery. Each tick that paid HP gives one mastery point.

**The glyph.** `hodmod.json` is format 2 (docs/HODMOD_REFERENCE_FOR_AI.md section 2A): one item, `refectio`, kind
`glyph`, `"copy_of": "game:glyph/luminatio"`, with its heal power, MP cost and name. The Mod Loader gives it a glyph
number at each Start, so it never clashes with other mods' glyphs, and makes its row on your PC from your own Legend of
Fuma DLC table (package 07). The mod carries no game file. It needs that DLC installed. The script never sees that
number: it gets the glyph as a value from the import `item("refectio")` and passes it where `api 1` passed
`(kind, index)`, as `(item, 0)`. Saves keep the glyph by its UUID, the same one the format 1 version had.
This is a separate glyph from Dana's Refectio in the built-in `glyphs` mod. The two can be on together.

**No game art.** The real glyphs mod draws a ring and flecks from art that a recipe builds from the player's own
Order of Ecclesia ROM. This example carries no art and no game data. Its art code is still in `main.c`, but it is off:
`settings.json` has `"art": 0`. With no art the glyph still heals and gives mastery, with no picture. If you make a
sprite file `data/opd/skill/rfx/p_rfx00.opd` that has the ring frames (0 to 11) and the fleck frames (20 to 25) on your
own PC, set `"art": 1`.

**No chest drops.** The example does not add the glyph to any chest (that needs files of the player's game). To try
it, give yourself the glyph with a save editor, or add chest rules to your own copy.

**The imports it uses:**

| Import | What the example does with it |
| --- | --- |
| `hod.on(name, fn, order)` | Registers `cast`, `after_update` and `stage_end` handlers. |
| `hod.item(name, len)` | The glyph as an item value (0: nothing installed has the name). |
| `hod.data_num(file, path)` | Reads a number from the data file `settings` (`/ticks`, `/tick_seconds`, `/art`). |
| `hod.claim_skill(item, 0, result, mp, player, order)` | Tells the engine this script handles casts of the glyph. Without it the glyph's row is refused. |
| `hod.skill_power(p, item, 0, level)` | The game's own heal power of the glyph at the cast's level. A heal is negative. |
| `hod.get_num(p, name)` | Reads the player: `alive`, `is_local`, `hp`, `hp_max`, `x`, `y`, `scale_x`, `scale_y`. |
| `hod.heal(p, hp)` | Queues a heal through the game's recovery. |
| `hod.add_mastery(p, item, 0, points)` | Gives mastery points to the glyph. |
| `hod.rand()` | Random numbers for the flecks' spread. |
| `hod.sprite`, `hod.sprite_ready`, `hod.draw` | Load the art sprite and draw its frames (only with `"art": 1`). |
| `hod.log(level, text, len)` | Writes a line to the proxy's log. |

## Example 2: `bench/`

The benchmark runs five windows of 300 frames, with 120 idle frames between them: **math** (integer and float loops),
**array** (fill, sort, sum), **calls** (2,000 `hod.get_num` reads), **div** (integer and float divides) and **all**. Each
window logs `bench-wasm: BEGIN <name> frame=N` and `bench-wasm: END <name> frame=N sum=<checksum>`. A script has no
clock, so you read the time from the log's time stamps. `settings.json` sets the sizes (`only` runs one window; `reps`
adds handlers to raise the load). It adds real load, so turn it off for normal play.

**The imports it uses:**

| Import | What the example does with it |
| --- | --- |
| `hod.on(name, fn, order)` | Registers one to four frame handlers (`reps` of them). |
| `hod.data_num(file, path)` | Reads the sizes from `settings`. |
| `hod.players(dst, max)` | Finds a player to read. |
| `hod.get_num(p, name)` | The `calls` window reads `hp`, `x`, `y` and `mp` 2,000 times a frame. |
| `hod.log(level, text, len)` | Logs where each window begins and ends. |

## What was and was not put in these examples

- Nothing here is made from game files. No art, no table, no text from Order of Ecclesia, Symphony of the Night,
  Circle of the Moon or Harmony of Despair. The Refectio example refers to the game only by name (the DLC table it
  clones at your Start, and the sprite path of the optional art).
- A `.hodmod` never carries native code. Compiled copies are made on your PC.
- The Refectio glyph's idea and numbers come from the glyph Refectio of the CVHDmods collection by Dana
  (danacrysalis), which the built-in `glyphs` mod ports with her permission.
