# The object heap: where a stage's 24 MiB of object memory comes from, and whether a mod can raise it

Static RE of the guest code (`work/re/default_image.bin`, `tools/ppc.py`), of Wrexxial's v0.6.0 host exe (source and
setup builds) and of the rexglue runtime source (`recomps/wrexxial/rexglue-sdk`). Tags: **[static]** read from code,
**[offline]** checked by a script, **[game]** seen in the game.

**Status (2026-11-29):** object memory (32, 48 or 64 MiB) is the second setting of the Bigger sound and object memory
game mod (`sound-heap.hodmod`, section 8). It passed its in-game tests on both v0.6.0 builds (sections 8 and 9). The level
editor works out a busy level's need, and the Mod Loader holds chapters to it (section 11). Boss fights and online play were not tried; the user decided those tests are not needed (2026-11-29).

## 1. Summary

- Stage objects (enemies, gimmicks, breakable-block grids, projectiles, drops) come from the game's **24 MiB
  general heap**, a `kt_dlheap` (dlmalloc mspace) object at `0x8291A0B0`. Its pointer is slot `+0x2C` of the
  game's allocator table at `0x828F5778`, the most-used slot (767 load sites in 623 functions). It is the only
  24 MiB heap, so it is the one `static/enemy_costs.json` measured (18.4 MB free after an empty stage). **[static]**
- The boot function `sub_82220BD8` (called first thing by the boot setup `sub_82221030`, before the sound heap) makes
  it with `sub_825C30F0(heap, 0x1800000)`. The size is **one number**, `lis r4, 0x180` at `0x82220E20`. Everything
  else (the memory request, the dlmalloc setup, the size the heap records) is read from that one register.
  **[static]**
- The memory does **not** come from the 512 MiB physical pool that the sound heap shares. It is `_aligned_malloc`ed
  from the game's CRT heap, which lives in the guest's 64 KB-page virtual range (0x40000000–0x7F000000, 1008 MiB of
  address space in rexglue). Under the runtime that range is separate from physical memory. So growing it costs
  the PC some RAM and takes nothing from textures or from the sound heap mod. **[static]**
- **Recommendation: yes.** A `.hodmod` like Bigger sound memory can raise it by changing one 4-byte immediate in the
  host code (section 5). 48 or 64 MiB covers every realistic stage. The next limit is the **201 enemy slots**: 201
  of the biggest common enemies (118 KB each) need about 23.7 MB, and the stock heap leaves 18.4 MB. Past 64 MiB,
  only bone pillars and breakable blocks can still use the extra memory (section 6).

## 2. Guest code

### 2.1 The three boot heaps (`sub_82220BD8`)

```
82220E00  lis   r11, -0x7d6e
82220E04  lis   r4, 0x40                ; 4 MiB
82220E08  addi  r3, r11, -0x5eb8        ; heap A = 0x8291A148
82220E0C  bl    0x825c30f0              ; heap ctor (heap, size)
82220E10  lis   r11, -0x7d71
82220E14  lis   r30, -0x7d6e
82220E18  addi  r31, r11, 0x5778        ; r31 = allocator table 0x828F5778
82220E1C  addi  r29, r30, -0x5f50       ; heap B = 0x8291A0B0
82220E20  lis   r4, 0x180               ; 0x1800000 = 24 MiB      <- the one number
82220E24  stw   r3, 0x20(r31)           ; table+0x20 = heap A
82220E28  mr    r3, r29
82220E2C  bl    0x825c30f0              ; heap B ctor
...
82220E3C  stw   r11, 0x2c(r31)          ; table+0x2C = heap B  (the object heap)
82220E48  lis   r4, 0x40                ; 4 MiB
82220E4C  addi  r27, r28, -0x5fa0       ; heap C = 0x8291A060
82220E58  bl    0x825c30f0
82220E60  stw   r27, 0x30(r31)          ; table+0x30 = heap C
82220E78  bl    0x825c2e20              ; 0x8291A100, a CRT-backed allocator, table+0x24
```

How often each table slot is loaded (a scan of every `0x828F5778` reference; scratch script, not kept):
`+0x2C` 767 sites (the general heap), `+0x30` 344, `+0x4` 246 (the CRT-backed parent below), `+0x20` 30 (mostly
render/resource code `0x825B…–0x825C…`), `+0x24` 2. **[static]**

### 2.2 The heap ctor (`sub_825C30F0(heap, size)`)

- It zeroes the object (vtable `0x821E0470`). A size of 0 means 16 MiB. Then:
  `base = sub_825FC4B0(table[+4], size, 0x10)`, `mspace = sub_825F3FA0(base, size)`, then `+0x0C = size`,
  `+0x24 = base`, `+0x28 = mspace`. **[static]**
- `sub_825FC4B0` is the generic "allocate from an allocator" call (it uses the allocator's vtable +8 and keeps
  a 16-byte header). `table[+4]` is `0x8291A198`, vtable `0x821E0454`, whose +8 is `sub_825C2FD8`. That one counts the
  call and tail-calls `0x827565E8`, the CRT's `_aligned_malloc` (it rejects a non-power-of-two alignment with
  EINVAL, then calls `malloc` at `0x82758E60`). **[static]**
- `sub_825F3FA0` (`kt_dlheap.cpp`) is dlmalloc's `create_mspace_with_base`. It refuses only sizes at or below
  `0x1F8 + 0x34` and at or above about 4 GiB minus a page. Any size a mod would pick is fine. **[static]**
- After the ctor, the heap's size is read only by the stats method `sub_825C3248`, which copies `+0x0C…+0x24`
  out. dlmalloc itself works from the segment it was given. Nothing found compares a fixed 24 MiB. **[static]**
  Not checked: whether some caller of the stats decides anything from "size − used" (the scan found no such
  pattern, but calls go through vtables).
- When the heap runs out, dlmalloc returns 0, and callers on the stage-load path don't check for it. 145 bone
  pillars crash the load. **[game]** (`docs/OVERNIGHT_TEST_REPORT.md`)

### 2.3 What sits next to it

A guest dump has heap A at `0x40100050` (4 MiB, to `0x40500050`), the object heap at `0x40510050` (to `0x41D10050`)
and heap C at `0x41D20050`. Each one is a separate `malloc`, and nothing holds a fixed address. A bigger object heap
just makes the CRT put heap C, and everything after it, higher. No neighbour needs to move or shrink. The dump may be
from the other runtime, but the addresses match rexglue's rules below. **[static]**

## 3. Room on the PC build (Wrexxial v0.6.0, rexglue)

- `NtAllocateVirtualMemory` with no base address takes 4 KB pages from `v00000000` (0x00000000–0x40000000) or, for
  large pages, 64 KB pages from `v40000000` (0x40000000–0x7F000000). See `xboxkrnl_memory.cpp` 155–172 and
  `Memory::LookupHeapByType`. Both are `kGuestVirtual` heaps in their own part of the 4.5 GB mapping file
  (`xmemory.cpp` 130–181). The physical pool (`heaps_.physical`, 512 MiB, used by the `vA/vC/vE` views and by
  `XPhysicalAlloc`) is separate. **[static]**
- So on the PC the object heap competes only with the game's other CRT and virtual allocations, which start near
  `0x40100000` in the dump. Committed guest pages are host pages of the mapping file, so each extra MiB costs about
  a MiB of the PC's RAM or page file once touched. The address space would allow several hundred MiB. **[static]**
- On the console the same memory came out of the 512 MB total, which is why the game kept it at 24 MiB. A bigger
  heap is a PC-only change, and the stage needs it on every player's PC (section 6).
- Guest `GlobalMemoryStatus` is read once by the allocator object (`0x8291A100` records `0x1EBB7000` available).
  Nothing found sizes a heap from it. **[static]**

## 4. Host code (v0.6.0)

`Exe.host_func(0x82220BD8)` is rva `0x14DFA0`; its `.pdata` range is `0x14DFA0–0x14F3FD`. The recompiler keeps the
guest register writes as stores into the PPC context (`rdi` = ctx, `ctx.r29` at +0xE8, `ctx.r4` at +0x20):

```
14F1D0  48 c7 87 f8 00 00 00 78 57 8f 82   mov qword [rdi+0xf8], 0x828F5778   ; r31 = table
14F1DB  48 c7 87 e8 00 00 00 b0 a0 91 82   mov qword [rdi+0xe8], 0x8291A0B0   ; r29 = heap B
14F1E6  48 c7 47 20 00 00 80 01            mov qword [rdi+0x20], 0x1800000    ; r4 = 24 MiB   <- imm at 14F1EA
...
14F1FA  48 c7 07 b0 a0 91 82               mov qword [rdi], 0x8291A0B0        ; r3 = heap B
14F201  b8 30 0e 22 82                     mov eax, 0x82220E30                ; return address of the ctor call
```

The ctor reads the size from `ctx.r4` and nothing reads that store before the call, so this one immediate is the
whole change. The pattern `48 c7 87 e8 00 00 00 b0 a0 91 82 48 c7 47 20 00 00 80 01` is anchored on the guest
address `0x8291A0B0`. It is found **exactly once in the whole exe** in both v0.6.0 builds (source build
`2d977c2` and the setup build), at file offset `0x14E5DB`, rva `0x14F1DB`, so the immediate is at rva `0x14F1EA`.
**[offline]** The v0.5.1 exes are not in this checkout, so v0.5.1 is unchecked (the pattern should still find the
place there).

## 5. The patch a `.hodmod` would make

One `early` group, Wrexxial only, `needs: ["code-patch"]` (built-in, like `sound-heap`), its own `touches` key
(for example `object-heap-size`):

| Write | Target | Pattern | Offset | Expect | Write for N MiB | rva v0.6.0 |
|---|---|---|---|---|---|---|
| `size` | `host-func` guest `0x82220BD8` | `48c787e8000000b0a0918248c7472000008001` | 15 | `00008001` | `(N << 20)` as 4 bytes little-endian: 32 → `00000002`, 48 → `00000003`, 64 → `00000004`, 96 → `00000006`, 128 → `00000008` | 0x14F1EA |

- The immediate is sign-extended from 32 bits, so every size below 2 GiB stays positive. Use whole MiB: dlmalloc
  and the 16-byte alignment don't care, but whole MiB keep the write to one byte.
- `late_if_set`: `guest 0x8291A0BC` (the heap's `+0x0C` size, zeroed by the ctor before the allocation and set
  after it), `size 4`, `then_nonzero 0x8291A0D4` (`+0x24`, the base: it stays 0 when `malloc` fails). Message:
  "the game could not get that much object memory: choose a smaller size and start the game again".
  **Do not set `equals`.** The loader compares raw bytes, and this write is a little-endian immediate, while the
  guest stores the size big-endian (`01800000` stock). `equals` would report every good start as "holds …, not
  the … this mod wrote". Without `equals`, the "already set at start → too late" check and `then_nonzero` still
  work. A later format change could add a byte-order flag. Also to check when building: that `0x8291A0B0–0xF8` is
  zero in the xex file (bss), as the sound mod's descriptor is.
- Timing: the boot setup `sub_82221030` calls `sub_82220BD8` first (at `0x82221040`), before its own sound heap code, and the sound heap mod's
  early writes are known to land in time **[game]**, so this one should too. The `late_if_set` check reports it
  if not.
- If `malloc` fails, the ctor stores a null base and a null mspace (`sub_825F3FA0` returns 0 for a null base), and the game would crash at its first object
  allocation. That is why `then_nonzero` matters. Within the sizes below, it is not expected on a PC.

Suggested choices: **32, 48, 64 MiB** (stock 24), with 96 and 128 MiB as experimental. Mark everything
experimental until a stage has been tried in the game, as the sound mod did.

## 6. The limits that hit next

| Limit | Where | Effect with a bigger heap |
|---|---|---|
| **201 enemy slots** per stage load (placed + spawner pools + mimic chests; extras dropped silently) | a fixed count, not located in this pass (no `0xC9` compare on the load path) | Hits first for ordinary enemies: 201 × 85 KB ≈ 17 MB already fits in 18.4 MB. 201 boss-sized ones (118 KB) need ≈ 23.7 MB, so 48 MiB covers the worst slot-limited stage with room for projectiles and drops |
| **4,095 live object handles** (all kinds) | README limits | Bounds projectiles, drops and gimmicks however big the heap is |
| Bone pillars | 63.6 KB + 63.5 KB per column segment (up to 15 segments, about 1 MB each) | Still the main heap user: each extra 8 MiB holds about 66 more 1-segment pillars |
| Breakable-block grids | 10 KB per block | about 800 more blocks per extra 8 MiB |
| Heaps A and C (4 MiB each) | `table+0x20` / `+0x30` | Measured in section 10: heap A about 0.53 MB used, heap C under 25 KB, in a stage. Not the next limit. A later mod could grow them the same way: `lis r4, 0x40` at `0x82220E04` / `0x82220E48`, host imm `00004000` |
| Physical memory (512 MiB) | textures and models per enemy *type* | Unchanged by this mod. Shared with the sound heap mod (chapter 6 ran with a 192 MiB sound heap and crashed with 256) |
| Enemy-type DLL load addresses | Beelzebub / Legion / Ryukotsu share one | Unchanged |

The editor's checks (`static/enemy_costs.json`, `free_after_empty_stage`) would need the chosen size. With the mod
on, the free memory is `18394432 + (N − 24) MiB`, because the empty-stage use doesn't change.

**Online and co-op:** every player loads the whole stage on their own PC. A stage that needs the bigger heap crashes
for any player without the mod, so the mod would need the same "players without it…" note as the sound mod. Mods
don't need to match for the netcode.

## 7. Next steps

1. Done: the mod (section 8). The bss check passed: `0x8291A0B0–0xE0` is zero in the unpacked `default.xex`
   (`tools/bin/hodxex.exe`). v0.5.1 offsets are still to add if those exes turn up.
2. Done (section 9). Still open: a test on the release-tagged build, and a stage
   with 201 boss-sized enemies at 48 MiB.
3. Done: the editor's object memory check knows the mod's sizes (section 11).

## 8. The mod: part of `sound-heap.hodmod` ("Bigger sound and object memory")

- Since 2026-11-29 the object memory is a second setting of the sound heap mod (version 3; the user asked for one
  mod). Option `objects` ("Object memory"): 24 (the game's own, default), 32, 48 or 64 MiB, the bigger ones marked
  experimental. Its group `object-heap` has the one write `object-heap/size` from section 5, with values for 32,
  48 and 64 only: at 24 the loader writes nothing for it. The sound option `size` and its group are unchanged.
  `touches` lists both keys. The mod was built and tested on its own first as `object-heap.hodmod` (sections 9
  and 10); that file is gone.
- Build: `.venv/Scripts/python.exe -I tools/make_hodmods.py --only sound-heap` (`OBJECT_HEAP_*`,
  `object_heap_label`, `object_heap_parts` beside `sound_heap`). Builds tried in the game: `OBJECT_HEAP_TESTED`.
- Offline checks (in `docs/start_here/object_heap/`): `check_oh.py` (a loader check per build and object size,
  pattern-only resolve, refused without `code-patch`, no conflicts, the listing), `confirm_oh.py` (a fake process:
  the write lands in time, too late is refused, the post-boot check, a failed allocation) and `need_test.py`
  (section 11). The sound heap's own checks (`docs/start_here/sound_memory/`) pass with the merged mod too.
- **Merged mod in the game (2026-11-29, v0.6.0 source build copy, same test levels as section 9)** **[game]**:
  sound 32 + objects 24: 2 writes, sound heap 0x2000000, object heap stock, 160 pillars crash (as the stock game);
  sound 32 + objects 32: 3 writes, both heaps set, 160 pillars load and run 40 s; sound 192 + objects 64: sound heap
  0xC000000 and object heap 0x4000000 together, 50 fifteen-segment pillars load and run 40 s. Each start reported
  "applied and in effect".
- **Release-tagged build (2026-11-29, a copy of `game_v060_tag`, build `wrexxial-v0.6.0`)** **[game]**: the same three
  runs gave the same results (2 writes and a crash at objects 24; 3 writes and a load at objects 32; sound 192 +
  objects 64 load the tall pillars). Both v0.6.0 builds are marked tested (mod version 4).

## 9. In-game test (2026-11-29)

On a fresh copy of `recomps/wrexxial/game` (v0.6.0 source build `2d977c2`), with the mod applied by a loader
`Session` the way the Mod Loader's Start does, and the game started through Play's fast start into a one-room test
level (`make_test_level.py`, package 20). **[game]**

| Level | Heap | `+0x0C` read back | Result |
|---|---|---|---|
| 160 one-segment bone pillars (about 20.3 MB) | stock 24 MiB | `0x1800000` | crash about 2 s into the stage |
| same | 32 MiB | `0x2000000` | loads; alive 40 s in the stage, pillars on screen |
| 50 fifteen-segment pillars (about 50.8 MB) | 48 MiB | `0x3000000` | crash about 2 s into the stage |
| same | 64 MiB | `0x4000000` | loads; alive 40 s in the stage, pillars on screen |

- Every modded start reported "applied and in effect (checked as the game started)". The base stayed at
  `0x40510050`, so the heap grew in place in the CRT heap, and nothing else moved into its way.
- Each crash and load matches the arithmetic in section 6: free memory = 18.4 MB + (N − 24) MiB, against the
  measured cost per pillar. That also confirms the measured costs.
- Not tried: the release-tagged build (same patch site, rva `0x14F1EA`), boss fights, online play, and a long play
  session (shots and drops in a full heap).

## 10. What else uses the object heap: animations, projectiles, sound effects (2026-11-29)

Static tracing (every allocation site with the table slot it loads), checked with a heap walk in the game. The
walk follows the three boot heaps' dlmalloc chunks in a running game, on a copy of v0.6.0 at the stock size. It
reads 18.40 MB free in the object heap after an empty stage (18,399,208 bytes), within 5 KB of the editor's measured 18,394,432.

| What | Where its memory comes from | Evidence |
|---|---|---|
| Enemy and gimmick instances | object heap | the editor's per-type costs; 20 Axe Knights add 1.29 MB (≈ 64.5 KB each, `enemy_costs.json` says 67.5) **[game]** |
| **Projectiles** (axes, bones, built-in and DLC shots) | **object heap**, made while the stage runs and freed when they end | the Axe Knight's axe `sub_825FC4B0(table+0x2C, 0x1B4)` at 0x822F6E10; the built-in shot factory `sub_82487EF8` → 0x184–0x1CC-byte objects from `+0x2C` **[static]**; with 20 Axe Knights attacking, the object heap swings by about 15 KB **[game]** |
| **Animations** (an enemy's `.opd` sprite and animation data, parsed) | **object heap**, once per enemy type (cached by path hash in `sub_82486F58`); each instance's sprite object (0xBC) too | `sub_823CC0B0` (the opd parse) allocates its tables from `+0x2C`; `sub_82486F58` allocates its cache entry and sprite from `+0x2C` **[static]**. That is part of why the first enemy of a type costs more than the next |
| Textures (`_idx.dds`, pages) | the 512 MiB physical pool, through D3D (`XMemAlloc` → `XPhysicalAlloc`); not the object heap | `XMemAlloc` (`sub_82657AF0`, about 100 callers, the graphics code at 0x825CF898+ among them) goes either to `XPhysicalAlloc` or, without the physical flag, to the system heap (`sub_82659E40`); it never uses the allocator table, so nothing it allocates is in the object heap **[static]** |
| Resource bookkeeping (file records, load queues) | heap A (4 MiB, `+0x20`): about 0.53 MB used in a stage | `sub_825B5568` / `sub_825C0558` allocate from `+0x20` **[static]** **[game]** |
| Hit effects (inferred) | heap C (4 MiB, `+0x30`): about 5 KB in an empty stage, up to about 24 KB (some 200 chunks) during attack bursts | its main user `sub_82228D38` builds position-placed objects and is called from the damage code `sub_82246DF0` **[static]** **[game]** |
| **Sound effects** (and voices, music) | the sound heap (`SOUND_HEAP.md`): banks are loaded there once; **playing** a sound allocates nothing there | the sound heap's allocator `sub_82590AC8` has only two callers, the bank loader `sub_8258FED8` and the setup `sub_82590ED0` **[static]**; no object-heap growth that tracks sounds was seen **[game]** |
| Whole-file loads (`sub_8259C750`: saves, settings) | the CRT parent allocator (`+4`), not the object heap | **[static]** |

What this means for the mod and the editor:
- Projectiles are the only runtime user of the object heap seen in these runs. That is what the editor's 3.5 MB warning margin
  covers. 20 attacking Axe Knights used about 15 KB at a time, so even busy stages need far less than the margin.
  Bosses with many shots or summons (fly swarms, Legion's bodies) were not measured.
- Animation data belongs to the per-type and per-instance costs the editor already sums. Sound effects and
  textures don't count against the object heap at all. So the mod's extra memory goes to instances and shots,
  and heaps A and C are far from full (13% and under 1% in these runs). They are not the next limit.
- Not measured: a boss fight, many shot-heavy DLC enemies at once, and online play (other players' shots).

## 11. A busy level's need: editor, chapter, Mod Loader (2026-11-29)

- **Level check** (`stageLimits` in `tools/editor/static/editor.js`): the per-difficulty, per-session object estimate
  (`objectBytes`, from `static/enemy_costs.json`) is compared with the game's own 18.4 MB and with each size of the
  mod (free = 18.4 MB + (N − 24) MiB; the sizes and the mod's title come from the editor's `/api/index`,
  `object_memory`, read from the mod by `hodlib/objheap.py`). The cases:
  - fits, with 3.5 MB to spare: nothing;
  - fits, with less to spare: a warning, and the mod size that would give the room as a suggestion; **not** a need;
  - doesn't fit the game's own: the level needs the mod at the smallest size with 3.5 MB to spare (or the smallest
    that holds it, then the largest);
  - doesn't fit even 64 MiB: the game crashes while loading.
- **Saving** (`serializeProject`): `object_memory_mib` is worked out anew at each save, and only a need writes it.
- **Build** (`build_package`): `object_memory_mib` that is one of the mod's sizes adds `sound-heap` to
  `needs_hodmods` and returns `needs_object_heap_mib`. The chapter manifest carries it (editor export, the loader's
  repack), and `chapterpack.read_manifest` reads it back (always with the `sound-heap` need; format 9).
- **Mod Loader Start** (`start_setup`): the mod off is the usual needs_hodmods refusal. With it on, a chapter whose
  `needs_object_heap_mib` is above the chosen Object memory refuses the start, naming the size to set
  (`objheap.shortfall`). The editor's **Play** applies the same two rules to its own level (`game_mod_need_problem`).
- Checked: `need_test.py` (helpers, build → .hodchapter → manifest, the Start rule), the editor's level check and
  save in the browser (100 to 200 bone pillars, 50 to 70 tall ones), `test_catacombs_editor.py`, `test_collshapes.py`.
  Not checked in the game: a start the loader refuses for a size set too low (that refusal happens before the game starts).

## 12. Script art that goes missing: Dana's request 8 (2026-12-02)

Dana's tester: in Chapter 6, Refectio and Arma Custos sometimes cast with no art; the heal and the buff still work.
The question was whether a full object heap (or a fixed-size pool) makes the art load fail. Static RE of the
guest code and of the proxy's art path (`tools/hodproxy/behaviour/bh_art.h` at 8bffaa9). **[static]** Nothing was
tried in the game.

### 12.1 How a script sprite gets loaded

- The proxy (`art_keep`, once per player update, for every `hod.sprite` a behaviour mod declares) sees a new
  resource manager (`0x8291D920`, one per stage) and calls the skill-resource preload `sub_82486F58(path, 0)`. Then
  it looks for the sprite once a second with the sprite lookup `823D2520` (a hash lookup in the manager's map at
  +0x18). A sprite not found is requested again, at most 4 requests a stage.
- `sub_82486F58` (registry `*(0x8291D9C4)`): FNV-1 hash of the file name; under the registry's lock, look the hash up
  in its map (+0x74). **Already there: nothing happens.** Not there: an 8-byte entry from the object heap (+0x2C),
  then (flag 0) a 0xBC sprite object from the object heap, built by `823D2280`. That one takes a temporary copy of the
  path from the object heap and a file record from the file manager (`825B5568`). The entry goes into the map and
  into the pending list (+0x80), and +0x70 is set. Reading and parsing the file happen later. The parse
  (`823CC0B0`, from `823CD9E0`) allocates the parsed tables from the object heap and puts the resource in the
  manager's map, where the lookup finds it.

### 12.2 Every way it can fail

| Where | Kind | What happens |
|---|---|---|
| 8-byte entry or 0xBC sprite in `82486F58` | object heap full | checked: nothing is registered, no message. A later request tries again |
| path copy in `823D2280` | object heap full | not checked: it writes through a null pointer. Not a quiet failure |
| `823CC0B0` parse | object heap full | each piece is checked and skipped: the resource is incomplete or missing. The hash is already in the registry, so **every later request is a no-op**: the art is gone for the stage |
| file records (`825B5568`) | **fixed: 2048** (`825B45E0(mgr, 0x800)` in the boot setup at 0x822210EC; 0x34-byte records, a free list at mgr+0x78) | **seen but not handled**: with the free list empty it carries on with record −1 and writes in front of the record array (heap A). That corrupts memory; it is not a quiet "no art". 2048 records are shared by every file the game has open (the stage, every enemy's `.opd` and pages, the players) |
| registry map, pending list, manager map | none: `std::map` / `std::vector`, grown from the heaps | no count limit |
| **the proxy** (`art_keep`) | **gives up after about 4 s** | requests at 0, 1, 2 and 3 s, a last look at 4 s, then `gave_up`: no more looks for the rest of the stage and **no log line**. Requests 2-4 are no-ops if request 1 got into the registry (row above) |

### 12.3 Which one explains a busy Chapter 6

- **Not the heap, most likely.** The two sprites are small: Refectio's `p_rfx00` (one animation of a few dozen
  frames) and Arma Custos' `p_acx00`. Their entry, sprite object and parsed tables come to a few KB to some tens of
  KB. The stock 24 MiB holds a stock chapter with megabytes to spare, and section 9 showed that a heap that really
  runs out crashes the game while the stage loads. For the glyph art alone to be what doesn't fit, a stock chapter
  would have to stop within a few KB of the end of the heap. Shots and drops (section 10) swing the heap by about
  15 KB, so it is possible, but unlikely.
- **Not a fixed cap.** No count limit in this path makes a quiet "no art". The one fixed table (2048 file records)
  corrupts memory when full instead of failing.
- **The proxy's give-up is the best fit.** In a stage whose loader is busy (many enemy types, its file queue
  long) the art's file can still be waiting when the proxy takes its last look at about 4 s. The proxy then stops
  looking for the whole stage, so the cast runs without art until the next stage, which is the "sometimes" in the
  report. Nothing is logged, so the tester's log can't show it. Dana's KeepLoaded in the compiled feature had the same
  4 tries, so the compiled feature's "pool full" was likely the same thing.
- What tells them apart (one log, section 12.4): registry entry missing or sprite object 0 → object heap; entry
  there and found later than 4 s → timing; entry there and never found → the parse failed (heap) or the file is
  missing.

### 12.4 The proxy change (generic; coordinator's OK 2026-12-02; built, offline-tested, not tried in the game)

Built as described below, in `bh_art.h` (`art_keep`, `art_registry`, `kArtLateLookMs`). Point 3 was left out. The log
lines are `behaviour-art: art <path> not loaded <n> s into the stage (registry entry: yes/no, sprite object: yes/no,
file state: <n>/none): still looking every 5 s` and `behaviour-art: art <path> found <n> s into the stage`. File
state 1 means the file is still queued; 823D2520 treats 0, 5 and 7 as settled. Test: `tools/hodproxy/tests/harness/test_bh_art.cpp`.

In `bh_art.h` `art_keep`, for every script sprite:
1. **Don't stop looking.** After the 4th request, keep looking (once every 5 s, say) for the rest of the stage. A
   lookup is one hash find. Requesting again stays limited to 4, since requests after one that got into the registry
   do nothing anyway.
2. **One log line when the art is late**, once per sprite per stage, at the 4th request (about 4 s): `behaviour-art:
   <path> not loaded <n> s into the stage (registry entry: yes/no, sprite object: yes/no)`. Then
   `behaviour-art: <path> found <n> s into the stage` if it turns up later. The registry entry is a find in the
   map at registry+0x74: the head at +0x78, nodes `{+0 left, +8 right, +0xC hash, +0x10 entry, +0x15 is-nil}`,
   entry `{+0 sprite object, +4 file id}`. This is read-only and needs no game call.
3. Optional: the object heap's free bytes in the same line, if the proxy has a cheap reader of the dlmalloc
   counters (the heap walk of section 10 was a script, not the proxy).

The Mod Loader's object memory estimate (section 11) doesn't change: a mod's script art is far below its 3.5 MB
margin, and Chapter 6 is a stock chapter, which the estimate doesn't cover anyway.

### 12.5 For Dana's tester

Turning on **Bigger sound and object memory** with **Object memory 32 MiB** costs nothing and rules the heap out: if
the art still goes missing with it, the heap isn't the cause. The fix that probably helps is the proxy change in
12.4. Logs
(`hodproxy.log`) from a stage where the art went missing, sent once 12.4 is in, will tell which cause it is.

Owed (no game launches today): Chapter 6 with the glyphs and 4 players, before and after 12.4, with `hodproxy.log`;
the same at 32 MiB.
