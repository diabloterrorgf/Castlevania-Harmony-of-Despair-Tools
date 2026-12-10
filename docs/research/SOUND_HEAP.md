# The sound heap: where its 16 MiB comes from, and the sound-heap mod

Static RE of the guest code (`work/re/default_image.bin`, `tools/ppc.py`) and of Wrexxial's host exes
(v0.5.1 and v0.6.0, source and setup builds). Tags: **[static]** read from code, **[offline]** checked by a script,
**[game]** seen in the game (section 6, 2026-11-22).

## 1. Summary

- All game sound (the global settings, sound effects, voices, and music banks) shares **one heap**. The boot function
  `sub_82221030` allocates it with `XPhysicalAlloc(0x1000000, -1, 0x800, PAGE_READWRITE)` and passes it to
  the heap setup `sub_82590ED0` as `{name, base, size}`. **[static]**
- Nothing else in the code knows the size. The heap allocator works from the `base` and `end` that the setup
  stores, with 32-bit lengths. The only other reader of the descriptor is the shutdown code `sub_82221D60`
  (0x8222214C), which frees the heap by its base. No code checks a per-bank, per-cue, or per-group size limit. **[static]**
- Music banks (`.xsb` and `.xwb`, kinds 1 and 2) are **read whole into the heap**. Streaming (kind 3) bypasses it,
  but the game loads music as kinds 1 and 2. **[static]**
- So raising the heap means changing **two numbers**: the size passed to XPhysicalAlloc and the size stored for the
  setup. In the host exe, each one is the 4-byte immediate of a separate instruction. The `sound-heap` mod
  (`tools/modloader/mods/sound-heap.hodmod`, built by `tools/make_hodmods.py`) changes both, to one of 32, 48,
  64, 96, 128, 160 or 192 MiB. **[offline]** **[game]** (section 6)

## 2. Guest code

### 2.1 The allocation (`sub_82221030`, the game's boot setup)

```
822217B8  lis   r9, -0x7d6e
822217BC  addi  r10, r28, 0x58b0          ; the heap's name / path string
822217C0  addi  r31, r9, -0x1cac          ; r31 = 0x8291E354, the descriptor {+0 name, +4 base, +8 size}
822217C4  lis   r11, 0x100                ; 0x1000000
822217C8  li    r6, 4                     ; PAGE_READWRITE
822217CC  stw   r10, -0x1cac(r9)          ; desc+0 = name
822217D0  li    r5, 0x800                 ; alignment
822217D4  li    r4, -1                    ; highest address: any
822217D8  stw   r11, 8(r31)               ; desc+8 = 0x1000000      <- size #1 (what the heap is told)
822217DC  lis   r3, 0x100                 ; 0x1000000               <- size #2 (what is allocated)
822217E0  bl    0x826559d0                ; XPhysicalAlloc
822217E4  stw   r3, 4(r31)                ; desc+4 = base
822217E8  mr    r3, r31
822217EC  bl    0x82590ed0                ; sound heap setup (desc)
```

`sub_826559D0` is XPhysicalAlloc. It calls `MmAllocatePhysicalMemoryEx`; on failure it calls `sub_826580E8(8)`
(SetLastError(ERROR_NOT_ENOUGH_MEMORY)) and returns 0. It has one other caller, `sub_82657AF0` (XMemAlloc's
physical path). r11 is volatile, and XPhysicalAlloc overwrites it (`826559E0 lis r11`), so the first
`0x1000000` is used only by the store to desc+8.

### 2.2 The heap (`sub_82590ED0` and the allocator)

- `sub_82590ED0(desc)` returns 0 (no sound) if any of name, base or size is 0. Otherwise it fills the heap globals
  at `0x8291CB24`: `+0 base`, `+4 end = base + size`, `+8 region count`, then 4 regions of 20 bytes from
  `0x8291CB30`. It then calls `sub_82590990(end − base)` to make region 0 cover the whole heap. **[static]**
- `sub_82590990` is the only code that carves regions, and `sub_82590ED0` is its only caller, so the heap has
  one region with one free list (blocks have a 0x18-byte header). **[static]**
- `sub_82590AC8(size, from_top, align)` is the allocation. It finds the largest free block and fails if it is
  smaller than `size`. Then it calls `sub_82590C98` (from the bottom) or `sub_82590D98` (from the top).
  `sub_82590B58` frees. None of them compare against a fixed size. **[static]**
- The setup then loads `<name>DHD_Sound.xgs` (the global settings) into the heap (`0x36F80` bytes for the engine,
  then the file). **[static]**

### 2.3 Loading banks (music, voices)

- `sub_825912B8(path)` picks the bank type from the name: `BGM` = 1 (music), `VX` / `VXJ` = 2 (voices, chosen by
  the voice-language flag), `SEL` = 4. It queues `<path>.xsb` (kind 1) and `<path>.xwb` (kind 2) through
  `sub_82590680`, a job table of 64 entries of 0x1C bytes at `0x8291C420`. **[static]**
- The worker `sub_8258FED8` opens the file. For kinds 1 and 2 it takes the size from `GetFileSize`
  (`sub_82657030`), allocates exactly that much in the heap (`sub_82590AC8(size, group == 1, 0x800)`: music
  comes from the top, everything else from the bottom), and reads the whole file. Kind 3 opens the file with
  `FILE_FLAG_NO_BUFFERING | FILE_FLAG_OVERLAPPED` and allocates nothing (a streaming wave bank). **[static]**
- So a music bank needs one free block as big as its `.xwb` file, and another for its `.xsb`. Each block also
  costs a 0x18-byte header and up to about 0x800 bytes of alignment: `sub_82590AC8` checks the largest block
  against the bare size, and the alignment is applied afterwards. Effects and voices fill the heap from the
  bottom, and music fills it from the top. Every byte of extra heap is a byte more for music. **[static]**
- If the allocation fails, the worker closes the file and marks the job failed. The track does not play, and
  the game does not crash. **[static]** (Not yet seen in the game.)

### 2.4 Physical memory headroom

- Wrexxial's runtime (rexglue, Xenia's memory model) has 512 MiB of guest physical memory
  (`MmQueryStatistics`: `total_physical_pages = 0x20000`). It is shared by the 4 KB, 64 KB and 16 MB page
  views. `MmAllocatePhysicalMemoryEx` allocates top-down in the 4 KB heap and returns 0 when no range is free
  (`rexglue-sdk/src/kernel/xboxkrnl/xboxkrnl_memory.cpp`). **[static]**
- The game's fixed boot allocations, made in `sub_82220BD8` just before the sound heap, are three heaps from
  `sub_825C30F0` of 4, 24 and 4 MiB. There is also an allocator object (`sub_825C2E20`) that records
  `GlobalMemoryStatus`'s available physical memory. That record is taken before the sound heap is made, and no
  heap is sized from it, so a bigger sound heap shrinks nothing else at boot. A second caller of
  `GlobalMemoryStatus`, `sub_825C2F50` (in two function tables, 0x821F4CB4 and 0x82208018), runs later. What it
  does with the value is not checked yet. Textures, models and stage data are allocated as stages load. They are
  what a bigger heap could crowd. **[static]**
- The game was made for a 512 MB console, where the system kept part of that memory for itself (about 32 MB, from
  memory, not checked; it may overlap the runtime's own 16 MiB GPU block). Under the runtime the game gets all
  512 MiB, so the 32 MiB heap (+16 MiB) should stay inside the memory the game had on the console.
  The mod marks the larger choices **experimental**: 128 and 192 MiB ran a large stage in single player
  (section 6), but a stage's real use was never measured, and boss fights and online play were not tried. A later allocation that fails (a texture at stage load) is unlikely to be handled as
  gracefully as the sound setup handles one, so too big a heap could crash a stage.
- **Already used when the heap is made.** All views share one 512 MiB physical pool (`heaps_.physical`,
  `rexglue-sdk/src/system/xmemory.cpp`), and the 4 KB view ends at 0xFFD00000. A guest dump
  (`work/re/default_image.bin`, taken from a running game on 2026-10-26, possibly the other runtime) has the stock
  heap at 0xF89FC000–0xF99FC000, which is physical 0x189FD000–0x199FD000 (the 4 KB view adds 0x1000).
  Allocations are made top-down, so about 99 MiB above it (up to the view's end, physical 0x1FD01000) was already
  taken when it was made. The bottom 16 MiB (physical 0, the GPU writeback block at 0xC0000000) is reserved too.
  That leaves about 394 MiB free at that moment, and everything a stage loads later comes out of what the heap
  leaves. **[static]**
- **Theoretical ceiling.** Each write changes one byte for every size up to 2 GiB, but the heap must be one
  contiguous range of what is free at boot: about 394 MiB, and every MiB it takes is gone for stages. **[game]**
  256 MiB (an earlier choice, leaving about 138 MiB) crashed chapter 6 about 10 s into the stage, twice: a null
  pointer read in render/resource code (`sub_82619A18`, from `sub_825B7DE8`), a stage allocation that failed.
  192 MiB ran it, so 192 MiB is the largest choice offered (experimental: boss fights and online play with it
  were not tried). 384 MiB (an earlier choice) would just fit but leave about 10 MiB.
- If the sound heap itself does not fit, XPhysicalAlloc returns 0. `sub_82590ED0` then refuses to start sound,
  and memory is not corrupted. **[static]** The game may not just run silent, though. The boot then waits in a
  loop (0x822217F8) while `sub_82591728` reports pending sound jobs (`[0x82902838+4]`). Whether anything still
  clears them when sound never started is not traced, so the game may hang while starting. The post-boot check
  (section 4) reports this case either way.

## 3. Host code (Wrexxial)

The guest function's host code comes from the exe's function map (`Exe.host_func(0x82221030)`). In v0.6.0 it is at
rva `0x14FD90`–`0x1538EB`. The recompiler folded the desc+8 store into a constant store, so size #1 appears as the
byte-swapped `0x00000001`:

```
151EF5  b8 5c e3 91 82          mov eax, 0x8291E35C           ; desc+8
151EFA  c7 04 06 01 00 00 00    mov dword [rsi+rax], 1        ; = big-endian 0x01000000   <- size #1, imm at 151EFD
151F01  48 c7 07 00 00 00 01    mov qword [ctx.r3], 0x1000000                             <- size #2, imm at 151F04
151F08  b8 e4 17 22 82          mov eax, 0x822217E4           ; return address of the XPhysicalAlloc call
...                             call XPhysicalAlloc
```

(`151ECB mov qword [ctx.r11], 0x1000000` is the dead r11 value from 2.1, and nothing reads it. The mod leaves it
alone.)

| Write | Pattern (unique in the function) | Offset | Expect | Write for N MiB | rva v0.6.0 | rva v0.5.1 |
|---|---|---|---|---|---|---|
| alloc | `48 c7 07 00 00 00 01 b8 e4 17 22 82` | 3 | `00000001` | `000000xx`, xx = N/16 | 0x151F04 | 0x13EC04 |
| size | `b8 5c e3 91 82 c7 04 06 01 00 00 00` | 8 | `01000000` | `xx000000`, xx = N/16 | 0x151EFD | 0x13EBFD |

For example, 64 MiB writes `00000004` and `04000000`, and 192 MiB writes `0000000c` and `0c000000`. The alloc
immediate is sign-extended from 32 bits, so every offered size stays positive.

Both patterns are anchored on guest addresses that the recompiler writes into the code (`0x8291E35C` and
`0x822217E4`). These stay the same in every build of the same game, so the patterns should find the places in
newer Wrexxial builds too. If a newer build compiles the store another way, the pattern is not found, and the
loader leaves the mod out ("its byte pattern is found 0 time(s)"). A build's known offset (`rva`) is used only
where the whole pattern is found too, not just the 4 guard bytes. Wrexxial's setup compiles the game on each
player's PC, so the same release tag can have its code at other places. **[offline]**: both patterns are found exactly
once in all four builds (v0.6.0 source and setup builds, v0.5.1 source and setup builds) at the offsets above.

## 4. The mod (`sound-heap.hodmod`)

- Built-in (it changes program code: the `code-patch` capability, which only the tools' own mods get). Wrexxial
  only. Option `size`: 32 (default), 48, 64, 96, 128, 160 or 192 MiB (above 32 marked experimental). It is
  set in the Mod Loader with the gear next to the mod. The group is `early`, so the loader writes it as soon as the
  game's exe is in memory, before the menus.
- **Write order is a safety rule.** The game's code stores size #1 before it allocates with size #2. The mod
  writes `alloc` (size #2) first and `size` (size #1) second. If the game reaches this code while the writes
  are going in, the only possible mixed state is a heap allocated big and described small (the extra is unused).
  The heap is never described bigger than its memory. When a write fails, the loader undoes the writes already
  made, last first, and stops at the first undo that fails, so the writes left in are always a first part of the
  list. That keeps the same rule except in one case that is practically impossible: the game runs the size store
  between the second write and its undo, then runs the next instruction (the alloc) only after both undos.
- **Too late is detected** (`late_if_set`, a group field added to the format for this mod). Just before writing,
  the loader reads guest `0x8291E35C` (the descriptor's size, in zero-filled data: the guest PE's `.data`
  section starts at 0x828D0000 with 0x34000 bytes of file data, so everything from 0x82904000 on starts at zero).
  The game itself stores it only at 0x822217D8. The boot code stores it right
  before it allocates the heap. If it is already set, the writes could change nothing, so the loader writes none
  and reports "too late … start it from the Mod Loader" instead of "applied". If the game sets it between that
  read and the writes, the write order above keeps the heap whole (16 MiB, or allocated big and described small).
  A second loader start on a game that already has the writes in still shows "applied".
- **The post-boot check** (`late_if_set` parts `equals` and `then_nonzero`). After writing, the loader keeps
  watching `0x8291E35C`. Once the game sets it, it must hold exactly the `size` write's bytes. The game's own
  `01000000` means the writes came too late after all, and the status changes to "too late". Then the heap's base
  (`0x8291E358`, stored right after XPhysicalAlloc) must become non-zero within 30 seconds. If it doesn't, the
  game could not get that much memory, and the status says so and asks for a smaller size.
- **[offline]**: tested against a fake game process. Covered: in time, too late before writing, too late after
  writing, the allocation failing, a game that never boots, a write that fails and is undone, an undo that fails
  (the earlier write stays in), and a wrong known offset whose guard bytes match (the pattern search finds the real
  place).
- **Timing (to check in the game):** the loader polls for the game's process every 50 ms, then for its exe every
  10 ms, and writes as soon as the exe is mapped. `sub_82221030` runs after the runtime has set up its window,
  graphics and file system, so the writes should be in first. **[game]** They were: every run with the mod on
  showed "applied and in effect" (section 6).
- `online: safe`: the heap size changes nothing in what players send each other. A player without the mod who
  joins a stage whose custom music needs the bigger heap hears no music there.

## 5. Music import limit with the mod on

The music tools started out capping a track at the largest shipped stage music bank (5,138,432 bytes), which
stock heaps are known to hold; they now follow the mod's size (`music.music_room(mib)`, below). With the mod, music
gets the whole extra heap (section 2.3), so a matching budget is `SHIPPED_BGM_MAX + (heap − 16 MiB)`, less a
few KB for the block headers and alignment (section 2.3):

| Heap | Music budget | 48 kHz stereo | 44.1 kHz stereo | 22.05 kHz mono |
|---|---|---|---|---|
| 16 MiB (stock) | 5.1 MB | 26 s | 29 s | 1 min 56 s |
| 32 MiB | 21.9 MB | 1 min 54 s | 2 min 04 s | 8 min 16 s |
| 48 MiB | 38.7 MB | 3 min 21 s | 3 min 39 s | 14 min 37 s |
| 64 MiB | 55.5 MB | 4 min 48 s | 5 min 14 s | 20 min 57 s |
| 96 MiB | 89.0 MB | 7 min 43 s | 8 min 24 s | 33 min 38 s |
| 128 MiB | 122.6 MB | 10 min 38 s | 11 min 34 s | 46 min 19 s |
| 160 MiB | 156.1 MB | 13 min 33 s | 14 min 45 s | 59 min 00 s |
| 192 MiB | 189.7 MB | 16 min 27 s | 17 min 55 s | 71 min 41 s |

Open question: are a stage's music and boss music in the heap at the same time? If both are custom tracks, they
may have to share the extra space. Not tried in the game yet (section 6).

**XMA tracks.** These budgets are for PCM. XMA is about 10–20 times smaller, so the stock heap already holds
long XMA tracks. The runtime's XMA decoder takes at most 4,095 packets of 2 KB (about 8 MiB) per input buffer
(`rexglue-sdk/include/rex/audio/xma/context.h`, a 12-bit count). Whether the game's audio splits a bigger
in-memory XMA wave into smaller buffers is not checked, so an XMA track over about 8 MB may not play even with
room in the heap.

**Higher-quality PCM.** The wave bank's PCM format (`tools/hodlib/xact.py`, miniformat) is 8-bit or 16-bit only
(a 1-bit field), so 24-bit can't be stored. The sample rate field is 18 bits (up to 262,143 Hz), but the game's
sound mixes at 48 kHz, so 48 kHz 16-bit stereo is the highest rate that adds anything you can hear. Higher rates
cost memory and get resampled away. A 48 kHz preset is proposed to the music tools along with the budget.

That change belongs to the music tools (owned by the music pack session). It is proposed there and not made here.

## 6. In-game tests (2026-11-22)

Wrexxial v0.6.0 (our source build, `recomps\wrexxial\game`), single player, started from the Mod Loader (port 8797,
its real start path) and driven into the stage with `play_chapter --no-launch`; the heap and the bank table read from
guest memory (`0x8291E354`, `0x8291CB24`, `0x8291C420`). Test level: a chapter whose stage music is a 48 kHz stereo
PCM track, `.xwb` 10,563,584 bytes (the music pack session's "HoD heap test" and "heap_test"). The game was closed
after each run. **[game]**

| Run | Heap | Result |
|---|---|---|
| mod off, Soma | 16 MiB (`0x01000000` at 0xF89FC000) | the track **loads**: boot banks 4.94 MB + Soma's voices 1.25 MB + the track 10.57 MB leave 28 KB; only the player's own voice bank, no boss bank |
| mod off, Charlotte | 16 MiB | the track loads first (from the top); **Charlotte's voice bank fails** (address 0): no voices, no crash |
| mod on 32 MiB, Charlotte | 32 MiB (`0x02000000` at 0xF79FC000) | both load; loader status "applied and in effect (checked as the game started)": the boot writes were in time |
| mod on 256 MiB, Charlotte | 256 MiB at 0xE99FC000 | the test stage runs; **chapter 6 crashes** about 10 s into the stage, twice (see 2.4) |
| mod on 128 / 192 MiB, chapter 6 | 128 / 192 MiB | runs for 40 s and more |
| mod off again | 16 MiB | stock again |

What this shows:
- The heap size, the write order and the loader's checks work as designed, at every size tried.
- In single player the stock heap holds far more music than `MUSIC_KNOWN` (5.1 MB): about 10.5 MB with the
  lightest character, less with Charlotte. The reference stays as it is because it must also hold with more
  players' voices and boss voices (online: not tried).
- What doesn't fit is whatever loads last: the music when it comes after the voices, or a player's voices when
  the music is already in. Nothing crashed when a bank didn't fit.
- Too big a heap starves the stage: 256 MiB crashed a large stage, so it was dropped; 192 MiB is the largest
  choice and is experimental (boss fights, other large stages and online play with it were not tried).

Not tried: online play (several players' voices at once), stage and boss music together, a track that needs more
than 32 MiB, the setup build of v0.6.0, v0.5.1.

## 7. The sound memory estimate (Mod Loader)

`tools/hodlib/soundbudget.py`; shown in the Mod Loader's install summary (`state()["sound"]` in `modloader.py`,
`renderRest` in `loader.js`), updated as the plan changes.

- **What a stage holds**, from the bank table in the guest dump (job table `0x8291C420`, 64 entries of 0x1C bytes:
  name index, kind, group, address, size). Each bank costs `round_up(size + 0x18, 0x800)`, which matches the dump's
  addresses exactly:
  - **Boot** (kept): the engine (0x36F80) and `DHD_Sound.xgs`, `SE_Presets.xsb`, and the SE Player/Enemy/System/
    Gimmick and `VX_Enemy_Preset` wave banks: 0x4B5000 bytes with the game's own files.
  - **Players**: each player's character object loads its own `VX_<NAME>` (or `VXJ_`) pair (`sub_824537B8`, the
    name from the character's code, prefixed with its package's path). DLC character packs carry theirs.
  - **Stage**: boss voices: the game's own (`VX_DRA`, `VX_DEATH`, ...) or a DLC level pack's `VX_ENEMY_*`.
  - **Music**: one track, from the top. Any installed track can be chosen for a stage.
- **Relative, not absolute.** Counted naively (4 players' voices, the heaviest stage, the game's largest track,
  `BGM_007`), the game's own files already need more than the stock heap (about 16.6 MiB with 4 different
  characters, about 17.9 MiB with 4 players on the heaviest one). Some of that is not loaded
  together, and which part needs an in-game reading of the bank table during an online stage (section 6). So the
  estimate counts only how far the content in use goes beyond what is known to work, the game and Konami's DLC:
  - music: any other track against the largest known to fit with a stage, `BGM_DLC01_05` (`MUSIC_KNOWN` =
    `block(5,138,432) + block(304)`), the same reference as the music tools (`music_room(mib) = 5,138,432 +
    (mib − 16) MiB`); the two agree (a track at that size fits, one page more does not), up to the rounding of a
    bank to whole 0x800 pages (the estimate can let a track through that is up to 2 KB larger);
  - a music pack's banks all count as music, whatever their names; a level that plays one of the game's own tracks
    that is larger than the reference (`BGM_007`, 6.6 MB, which may play only where no stage is loaded) counts it
    as its own music;
  - voices: 6 players (online) on the heaviest character, with and without the other content (each player object loads its
    own bank, and nothing was found that skips a bank already loaded);
  - boss voices: the heaviest boss bank of the game's own kind plus the heaviest level pack's `VX_ENEMY_*` banks
    (a custom stage can hold both), with and without it. A pack's `VX_ENEMY_*` banks are added together, though
    a stage loads its own boss bank once (`sub_822510C8`): a pack with several stages is over-counted, which can
    only warn too early.
  "Known to work" is the game's own files and Konami's DLC, owned or not. Its heaviest pieces are fixed
  references: a level's boss voices 43,008 bytes (package 3's Anfauglir and Beelzebub banks), a character's voices
  997,376 (Maria Renard; the game's own Charlotte bank, 1,521,664, is heavier, so in practice Charlotte is the voice
  reference), and the music reference above. Every installed package, Konami's included, is held against them:
  Konami's own as shipped come out as nothing extra, and a modified or fan pack is caught. Voice and boss-voice
  extras under 64 KB a bank count as none (a chapter with
  clones of the three DLC bosses carries exact copies of Konami's banks, 18 KB over the reference); music has no
  margin. Any package that lists music (a `bgmNN_def.dat`) counts its banks that are not voices or effects (`SE_`) as
  music, whatever their names; a music pack's banks are all music. An installed chapter
  counts unless this computer's list installed it and the plan takes it out (Install keeps the others).
  The sum is held against the room the Bigger sound memory mod adds (`heap − 16 MiB`), and the summary names the
  smallest size that fits.
- **[offline]**: with the content installed in Wrexxial's user folder (all official DLC), the extra is 0. A made-up
  20 MB track needs 14.9 MB beyond the reference (fits at 32 MiB). A made-up hero voice of 2 MB adds 2.9 MB (6
  players), and 3 MB of level boss voices adds 3.0 MB. Checked in a Mod Loader page with that content added in its
  memory, also for a chapter installed from another computer (counted) and one the plan takes out (not counted).

### 7.1 Can players pick `BGM_007` as stage music? (`T-soundmem-bgm007-stage-music`, decided 2026-12-07)

- **Answer: yes.** The editor lists every installed `BGM_*` track for a stage (`server.py` `index["music"]`), and the
  ones larger than the stock music room go into `index["music_big"]` with a note from `music.heap_note`. `BGM_007` is
  6,641,664 bytes (3,243 pages of 0x800), above `STOCK_MUSIC` (5,138,432), so a level on it is told it needs the
  Bigger sound memory game mod (`static/tests/musicpacks.js` checks that warning).
- **Estimate:** the bank costs `round_up(6,641,664 + 0x18, 0x800)` = 6,643,712. The reference `MUSIC_KNOWN` costs
  5,140,480, so a level on `BGM_007` counts **1,503,232 bytes (about 1.43 MiB)** of extra sound memory, as its own
  music. With the stock 16 MiB heap it does not fit with a stage; `music.heap_needed` gives the smallest size the
  game mod offers whose music room reaches 6,641,664 (a 16 + 1.43 MiB need, so the first offered size above 17).
- **Decision: the music reference stays at `BGM_DLC01_05` (5,138,432); it is not raised to 6.6 MB.** Nothing shows
  `BGM_007` ever plays with a stage loaded in the stock game (it may play only where no stage is loaded), so it is not
  proof that 6.6 MB fits next to a stage. Raising the reference would stop warning about tracks that are not known to
  work. Counting it as its own music (the current behaviour) is the safe reading. Idea closed; whether it really loads
  with a stage on the bigger heap belongs to `C-soundmem-not-tried` (stage + boss music together), not to a new row.
