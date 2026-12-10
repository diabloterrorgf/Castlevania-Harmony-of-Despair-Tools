# 99 DLC packages and 99 chapters: the limits, run-time memory patches and `.hodpatch`

**Date:** 2026-11-08. **Builds:** Dojutsu's Harmony-of-Despair release v2026.10.18 and Wrexxial's HarmonyRecomp
v0.3.1. Both run the same TU2 guest code.

Tags used below:

- **[code]**: read from the instructions.
- **[game]**: seen in the running game, on Dojutsu's release build, in a scratch user-data root: never the player's
  content, save or game files.
- **[inferred]**: reasoned, not proven.

## 0. Short answers

**Packages: 99 already works in single player.**

- Neither the game code nor either runtime caps how many packages load. Content enumeration pages through all of
  them, and every package stays mounted as `DLCnn:`.
- Package numbers come from the two digits of `000info/packageNN.dat`, so they run 1–99.
- **[game]** Packages 45, 77 and 99 loaded and were listed (§3.1).
- Two limits remain:
  - **Text:** text ids give the bank 6 bits, so packages 64–99 cannot name their own text (blank or another
    package's titles).
  - **Online:** the DLC masks sent online only hold packages up to 30/32.
- The Mod Loader's 31 is a tool choice. Raising it needs no memory patch, only tool changes (§7.1).

**The chapter list: 32 entries, raised to 99 with a 39/33-site host-code patch.**

- The chapter-select screen has 32 thumbnail slots inside a 924-byte object, and fills one for every listed stage.
  Stage 33 overwrites the fields after the slots, which corrupts the heap.
- The `stage-list-99` patch changes only instruction immediates. It moves those fields 1,608 bytes further and makes
  the object 2,532 bytes.
- **[game]** On Dojutsu's build with 46 stages:
  - the screen allocated 99 slots, opened, scrolled to the last stage and was released;
  - with the first version of the patch, which missed one site, the game crashed (§7.2).
- Not yet tested on Wrexxial's build, nor by starting a stage from a position above 32.

**Chapter numbers: 32, set by the save.**

- Per-chapter records are fixed `[32]` arrays in the 15,104-byte save.
- The stage-result code writes best time and high score without a bounds check, so a chapter above 32 overwrites
  other save data.
- The unlock check, the lobby flag table, the BGM lookup and the score panel are all sized for 32.
- No memory patch can add the missing bounds checks or grow the save. Chapters 33–99 need upstream code (§9).

**So 99/99 is not reachable by memory patching. The furthest safe step is:**

| Limit | Value | How |
|---|---|---|
| Packages | 1–99 | no patch; text for 64–99 comes from a bank below 64 |
| List entries | up to 99 | `stage-list-99` |
| Chapter numbers | 1–32 | stages share them; shared records and default music (§7.2) |

**The `.hodpatch` format** (§5) describes how the Mod Loader patches a running game without changing any exe:

- a build check against known builds;
- targets found by RVA, by an AOB inside a recompiled function, or by RVA inside a guest module;
- guard bytes on every target;
- timing triggers, conflict rules and a status per patch.

**Charlotte's jump kick** (§8) fits the format:

- guarded word writes into `dllCharlotte` each time it loads, plus a fix to the copied action table;
- injecting the new frames into the loaded `p_tpf.opd`.

**[game]** What was confirmed:

- player DLLs load at stage start, at their fixed image base;
- a TU2 delta is applied right after the load;
- vtable words take effect at once;
- `p_tpf.opd` sits in guest memory as a byte copy of the file.

---

## 1. Builds, method and evidence

### 1.1 The exes

| | Dojutsu release | Wrexxial |
|---|---|---|
| exe | `runtime/release/HarmonyRecomp-windows-amd64/harmonyrecomp.exe` | `recomps/wrexxial/game/harmonyrecomp.exe` |
| version | v2026.10.18 | v0.3.1 (9255d5a) |
| size | 47,524,352 | 47,782,912 |
| SHA-256 | `893f48735316ab97e9baa812819a83f67604029da9ca4050c0bf0b73b1afdaca` | `e76bcc931161b1a2c751bb3dbb414f2a06ca1294498ef8f1f025ac4afb6ffd4e` |
| PE time stamp | `0x6AD44E61` | `0x6AE33D81` |
| SDK | ReXGlue 0.10 | ReXGlue 0.8 |
| marker strings | `Harmony chapter unlock: DLC chapters follow Chapter 6` | `[dlc] dlc_packages.txt missing next to the exe` |
| next to the exe | `Harmony of Despair.exe`, `harmonyrecomp-dlc-import.exe` | `rexruntime.dll`, `dlc_packages.txt`, `harmonyrecomp.map` |

Other facts about the exes:

- **Neither exe has a version resource.** Our own build `build/runtime/harmonyrecomp.exe` (SHA-256 `83ee9118…`, with
  the string `HoD editor crash report`) is a third build. No patch below matches it.
- **Mitigations.** REA `inspect_pe_load_config` on both exes (evidence `ev_01fee9fb…` and `ev_11d83f89…`):
  - only `IMAGE_GUARD_CF_INSTRUMENTED` is set, with no CF function table;
  - one TLS callback;
  - DllCharacteristics `0x8160` (pefile): DYNAMIC_BASE, HIGH_ENTROPY_VA, NX. The image is relocated by ASLR, so
    host targets are RVAs.
  - Neither exe imports `SetProcessMitigationPolicy`.
  - Code pages can be rewritten with `VirtualProtectEx` + `WriteProcessMemory` (§7.2: done in the game).

### 1.2 Method

- **Guest code.** The TU2 `default.xex` was read through the per-instruction comments in each build's generated
  sources:
  - Dojutsu: `external/Harmony-of-Despair/generated/default`;
  - Wrexxial: `recomps/wrexxial/HarmonyRecomp/generated/default`;
  - plus the player modules in `generated/dll*`.

  34,305 guest functions are in both builds. The 98 whose bodies differ are CRT and library code in
  0x826–0x827xxxxx. The game code is identical, so **every guest address below holds for both builds**. Exact
  instruction addresses come from `tools/ppc.py dis` over `work/re/default_image.bin`.
- **Guest → host.** Each exe carries `PPCFuncMappings`: 16-byte entries `{u32 guest, u32 0, u64 host}`, 34,757 of
  them, ending in `{0, null}`.
  - Parsed statically, it gives the host function of every guest function.
  - It agrees with Wrexxial's `harmonyrecomp.map` for every sample checked.
  - Function bounds come from `.pdata`.
  - x64 was read with capstone 5.0.7.
- **REA:**
  - load-config inspection of both exes, as above;
  - the guest PowerPC code cannot be opened by REA's Windows lanes (see `WATER_ARMC02_LEDGES.md` §2.0);
  - the 47 MB host images did not need Ghidra, since the function map and capstone answered every question.
- **In-game checks.** All on Dojutsu's release exe, on scratch user-data roots under the scratchpad (`testroot`,
  `testroot2`) holding a copy of the dev profile's save. Each test closed the game when it finished. Scripts are
  listed in §10.

### 1.3 Prior work

This document builds on `external/Harmony-of-Despair-more-dlc/docs/MORE_DLC_PACKAGES.md` (L1–L8, R1–R8). Every limit
there was re-checked.

Corrections:

- **L1 and the free loops.** L1 also needs the free loops, and the parent pointer +920 is read from 9 functions.
- **The 32-entry list reservation** (`sub_82415AF8`) is only a capacity, not a limit.
- **The stage manager's +0x6C** is a chapter mask (bit chapter−1), not a package mask, and only online code reads it.
- **New limits found here:**
  - the package masks;
  - Dojutsu's 64-entry cap in its unlock hooks;
  - the map-preview memory;
  - the tool-side text-id overflow.

---

## 2. Static recompilation: what can be patched at all

1. **Guest instructions are dead bytes.** The PowerPC code was compiled to x64 ahead of time, and the host functions
   run, never the guest code in guest memory. Writing guest code bytes changes nothing (except for code that reads
   its own bytes as data, which nothing here does).
2. **Guest data is read at run time.** Vtables, tables, constants in data sections, heap objects and loaded files
   all live in guest memory at `0x1_0000_0000 + guest address` in both builds. Changing them changes behaviour the
   next time the code reads them.

   Shown for the cases that matter:
   - `TryJumpKick` loads `vt+0x258` with `REX_LOAD_U32` at each call;
   - `sub_831C1290` copies the action table with guest loads when the player is made.

   **[code]** **[game]** (§8.1)
3. **Indirect calls go through a registry.** A guest function pointer only works if the runtime knows that guest
   address as a function. So a data patch can point a slot at any **existing** function, but cannot add a new one.
   - **Dojutsu (SDK 0.10):** `REX_CALL_INDIRECT_FUNC` → `rex::runtime::ResolveIndirectFunction(target)`. The host
     registry is the only source of callable pointers, and unknown targets trap.
   - **Wrexxial (SDK 0.8):** for targets inside the module's code range it first reads the module's guest-space
     table at `REX_FUNC_TABLE_BASE` (image base + image size, for example `0x83230000` for `dllCharlotte`). That
     table holds **host pointers in guest memory**, 8 bytes per guest instruction slot. It falls back to the
     registry.
   - So in Wrexxial's build a guest write into a function table would redirect calls to arbitrary host code. A
     `.hodpatch` must never target the function-table ranges: main 0x8C000000+, modules at image base + image size.
4. **Host code can be patched, as instruction bytes in the loaded exe.** This is needed when the guest *code* holds
   the limit, as a compare immediate, a loop count or a field offset. The constraints:
   - **Each guest instruction becomes several host ones.** `cmplwi cr6,r11,32` becomes `cmp eax,0x21` (gt) and
     `cmp eax,0x20` (lt/eq). Both must change together.
   - **Encoding sizes.** An imm8 or disp8 only holds −128…127. 0x20→0x63 fits; an offset 120→936 does not, so a
     patch must keep every value within its encoding (§7.2 moves the *other* fields, which use imm32).
   - **The compiler folds and reshapes code:**
     - `this+888−4` becomes one `lea …+0x374`;
     - `this+920+4` becomes `add rax,0x39c`, the site version 1 missed;
     - counted loops are unrolled and keep "count−1" (`mov r9d,0x1f` for 32);
     - guest return addresses stored into `ctx.lr` look like small constants (`lea rax,[rbx+0x374]` + `mov [rdi+0x100],rax`).
   - **Adding a bounds check needs new instructions.** That means a code cave plus a jump: real code injection, and
     this design does not allow it (§5.9).
   - **Locating sites:** by RVA for known builds; for others, by the guest function (through `PPCFuncMappings`) plus
     a short AOB inside that function (§5.3).
5. **Guest modules come and go.** A player DLL is mapped when a stage starts and released when it ends (§8.1). Each
   load maps a fresh image and then applies the TU2 delta.
   - **The delta.** **[game]** dllSoma's `vt+0x258` read `0x830ACC10` (base) for an instant, then `0x830ACD10` (TU2).
   - **Page protection.** The SDK marks CODE and READONLY_DATA pages read-only in its guest heap (`xex_module.cpp`
     "Setup memory protection"). **[game]** The host page of dllSoma's vtable was still PAGE_READWRITE (0x04) when
     written. The patcher wraps every guest write in `VirtualProtectEx` anyway, and restores the old protection, so
     it works either way.

---

## 3. Every limit

Host addresses are RVAs (preferred base 0x140000000), given as Dojutsu / Wrexxial. "fn" is the host function of that
guest function.

### 3.1 Packages

| # | Limit | Kind | Guest location | Host fn (D / W) | Raising it breaks |
|---|---|---|---|---|---|
| P1 | Package number = 2 digits of `000info/packageNN.dat`. The new-content scan computes `(c7−'0')·10+(c8−'0')`; the reader accepts 1..99 | two-digit name, guest constant | `sub_8259B5E8` 0x8259B680/0x8259B688; `sub_8259AF90` 0x8259B0F8 (`cmpwi r3,99`), stored at entry+32 (0x8259B100) | 1EB4FF0 / 185FD40; 22A5CA0 / 185DE80 | Cannot exceed 99. 00 is ignored. |
| P2 | Enumeration: `XamContentCreateEnumerator` with 32 items per call, repeated until no more files | not a limit | `sub_8259B278` 0x8259B53C, `sub_8259A170` 0x8259A6A4 | 1A2B450 / 185ECF0; 1224A20 / 1859D80 | — In both SDKs `ListContent` and `XStaticEnumerator` grow vectors. |
| P3 | Each package is mounted with `XamContentCreateEx` as `sprintf("%s%02d","DLC",n)`, where n is the load counter, and stays mounted | not a limit | `sub_8259A170` 0x8259A4F8/0x8259A62C, strings 0x821F3E48/0x821F3E58 | as P2 | — The SDK keeps open packages in a map: one host device and one symbolic link each, no slot table. `DLC100` is fine. |
| P4 | Package table: vector of 36-byte entries (+8 directory flags, +12 handle, +32 number) plus a map number→index; manager object `[0x8291D9D4]` (224 bytes, made in `sub_82221030`) | dynamic | `sub_8259A170` | — | — Stage defs, BGM defs, EnemyParam, text and icons all iterate it (`sub_82594168`, `sub_82599A20`, `sub_8224D090`, `sub_825B36A8`, `sub_82595678`). |
| P5 | **Text bank = 6 bits.** Id = bank[31:26] \| group[25:22] \| category[21:16] \| index[15:0]. Banks are stored by package number (text manager `[0x8291D9DC]`, vector index `pkg & 0xFF`, 0x8259A350), but ids can only name 0–63. `(pkg·4)<<24` overflows 32 bits from 64 on | data format, guest code | split `rlwinm r6,id,10,22,31` in callers (`sub_823DC188`); bank `(r6>>4)&63` at `sub_825B3890` 0x825B38A0, bounds-checked at 0x825B38BC | 1BC7030 / 18F6ED0 | Packages 64–99 show bank pkg−64 or nothing. A missing bank returns an error, not a crash: **[game]** the chapter list opened and scrolled with packages 77 and 99. |
| P6 | EnemyParam id `56+(pkg−1)·10+i` into kill counts u32[256] at save+14080 | save layout | `sub_8224D090` 0x8224D45C/0x8224D464 | 26AEBA0 / 21F5E0 | Only for packages with a `data/enemy` folder (flag 0x4). Our level packages have none. For others, packages above 20 index past 255 (prior L7). |
| P7 | **Online DLC masks:** (a) session property `0x2000000F` = OR of `extsw(1<<pkg)` with a 32-bit `slw`; (b) the same into package manager +48; (c) a 32-bit required-DLC mask, bit pkg−1 for 1–32, in a 0x10001-versioned record that `sub_824766A0` tests as a subset | online data width | (a) `sub_82442168` 0x824422E0/0x824423E4; (b) `sub_8259A170` 0x8259A304–0x8259A318, no reader found; (c) `sub_82477BD0` 0x82477CAC, made in `sub_82477D00`, checked in `sub_824766A0` | B67A60 / EE4120; 27C5520 / 103E860; 652520 / 1036AB0 | Single player: nothing. Online: 31 sets bits 31–63, 32–63 add nothing, 64–95 alias 0–31. Sessions are matched and checked on wrong masks. |
| P8 | Host lists: Wrexxial installs only packages named in `dlc_packages.txt`; v0.3.2+ deletes others, v0.5.0+ lobbies send up to 24 names. Dojutsu: none | host runtime | `src/dlc.cpp`, `netplay/lobby.cpp` (Wrexxial) | — | No count cap. Handled by `gamepaths.keep_listed` (see `WREXXIAL_DLC_CLEANUP.md`). |
| P9 | Memory per package at boot: package entry, text bank, stage-def objects | heap | — | — | Small (kilobytes) **[inferred]**. The real cost is per listed stage (S4). |

**[game]** (Dojutsu, scratch root holding only HoDMod_45/77/99):

- at the title, the package manager was empty;
- after Start, the main menu showed packages (45, 77, 99) mounted as DLC00–DLC02, flags 0x182;
- the text-bank vector had 100 entries, with banks 0, 45, 77 and 99 loaded;
- the stage list had the six base stages plus `stage45_00`, `stage77_00` and `stage99_00`, with text ids
  `B40C0000`, `340C0000` and `8C0C0000` (banks 45, 13 and 35: 77 and 99 aliased, as P5 predicts).

### 3.2 The chapter list (entries, whatever their chapter number)

| # | Limit | Kind | Guest location | Host fn (D / W) | Raising it breaks |
|---|---|---|---|---|---|
| S1 | **32 thumbnail slots** × 24 bytes at +120..+887 of the 924-byte chapter-select object | fixed array in a heap object (guest code constants) | allocated in `sub_82417E48` (`li r4,924`); ctor `sub_824142B0` 0x82414308 (`li r10,32`); setup fills one slot per listed stage, unbounded (`sub_82414380` 0x82414594–0x82414604); release by stage count and over all 32 (`sub_82414780` 0x824147E8, 0x824148D4); draw `(pos+5)·24` (`sub_82415010` 0x82415164) | 1079480 / DF2B70; 11C08A0 / DDC790; 22E2240 / DDCF30; 1B61940 / DDE540; 97FAB0 / DE1330 | Stage 33 overwrites the difficulty lists at +888, stage 34 the parent pointer at +920: heap corruption. Today all stages together (base 6 + DLC + mods + Play) must be ≤ 32. |
| S2 | Dojutsu's chapter-unlock hooks: `ChapterInstalled()` returns false once the list exceeds 64 entries (`end−begin > 4·64`) | host runtime constant | `chapter_unlock_hooks.h`; 7 compares `cmp …,0x100` | 2B1FDD0, 2B2002A, 2B200E7, 2B201B9, 2B202E5, 2B20375, 2B2041F / — | Above 64 stages every DLC chapter counts as not installed, and the chained unlock falls back to "Chapter 6 cleared". No crash. |
| S3 | List vectors per difficulty: capacity reserved for 32, grown on demand; sorted with `std::sort` (32 = insertion-sort threshold) | not a limit | `sub_82415AF8` 0x82415B78; `sub_82415D88` | 169DDC0 / DE56E0 | — |
| S4 | **Map previews.** The setup loads every listed stage's `map*.dds` (about 0.4 MB in our packages) into its slot when the screen opens, through the resource manager (2,048 entries, `sub_82221030`) | memory | `sub_824760C0` | — | 99 stages ≈ 40 MB at once, against about 13 MB for 32. **[game]** 46 stages were fine; 99 untested. |
| S5 | Selected list position: u8 at game state +0xFC3 | data type | — | — | 255 |
| S6 | **Shared chapter numbers.** The list is sorted by chapter. `sub_825926B0(ch)` returns the first entry. The BGM lookup searches by chapter (`sub_82593438` 0x825934D0–0x825934E8) | behaviour | — | 22A57D0 / 182C2F0; 17EF760 / 1830660 | Stages sharing a chapter share records, Dojutsu's unlock and the custom BGM picks. The default music comes from the first of them. Lobbies, boot resume and replays pick the first. |

### 3.3 Chapter numbers

| # | Limit | Kind | Guest location | Host fn or site (D / W) | Raising it breaks |
|---|---|---|---|---|---|
| C1 | `(ch−1) ≥ 32` → locked, so the chapter is never listed | guest constant | `sub_82225238` 0x8222523C, `sub_822251E0` 0x822251E4 | Each compare is 2 host compares. D `__imp__sub_82225238` 0x72F6AC/0x72F6B6 (the mapping entry points at the hook 0x2B1FD30), `sub_822251E0` 0x7D3E9F/0x7D3EA9. W 0x11826C/0x118276 and 0x11813F/0x118149. All `83 f8 21`/`83 f8 20` | Patchable (imm8 0x20→0x63) but unsafe unless C3–C6 are fixed too. Dojutsu's hook handles 7–32 (`lea r8d,[rax−7]; cmp r8d,0x19` at 0x2B1FD35) and leaves above 32 to the original. |
| C2 | Packed unlock mask u64: normal in the low word, hard in the high word, bit ch−1 | data type | `sub_822252D0` loops `cmplwi r7,32` 0x82225330–0x82225394 | 2B1FF80 (hook) / 118440 | 32 per difficulty by design. Advertised to the team. |
| C3 | Lobby flag table: 32 pointers at lobby object (+19228 of game state) +72..+199; +200 holds the selected position | fixed array | read by `sub_82225238` with a table; lobby stepping loops `sub_824073A0` 0x824075DC–0x8240760C and `sub_8240B700` are unbounded upward | 1484700 / D8F3A0; 133FB60 / DA84A0 | Chapter 33 reads +200 as a pointer, then a bad pointer: crash online. |
| C4 | **Save arrays** (save block = game state 0x82933588 + 4120 = 0x829345A0, 15,104 bytes): high score s32[32][2] +13020, best time s32[32][2] +13276, BGM keys u32[32][3] +13532, BGM flags u8[32][3] +13916, clear flags u8[32][2] +14012, last chapter u8 +14076, kill counts u32[256] +14080..+15103 | save layout | reset loops `sub_82224608` 0x822247F8/0x82224810/0x82224868 | 44EAE0 / 113D70 | Full to the last byte. Cannot grow. |
| C5 | **Stage-result writes:** clear flags are bounded (0x8247B01C), but best time (0x8247B6C0) and high score (0x8247B714) are not | missing bounds check | `sub_82479998` | 1BB2D0 / 1049A10 | Chapters 33+ overwrite the BGM, flag, clear and kill-count data in the save. **Needs code.** |
| C6 | Out-of-bounds reads for 33+: score/time panel, stage-start BGM keys | missing bounds check | `sub_82415780` 0x824158A0/0x8241593C; `sub_82593438` 0x825934A0–0x825934C8 | 1B6D50 / DE4480; 17EF760 / 1830660 | Garbage scores, and garbage BGM cue ids passed to the music code. |
| C7 | Online: 7-bit chapter field; chapter-presence mask u32 at stage manager +0x6C (bit ch−1); the profile message copies 32 chapters of BGM keys | online data | `sub_8247CB18` 0x8247D190, `sub_8247CA48` 0x8247CAE8; mask built in `sub_82594168` 0x82594724–0x82594734; `sub_823EF8F0` 0x823EFD8C/0x823EFF50 (its clear-flag reads are bounded at 0x823EFAA8/0x823EFADC) | 1EFCE40 / 105A9A0; BBE090 / 105A520; 36A680 / 1835180; 2B2100 / D05330 | 99 fits 7 bits, but the [32] arrays and masks do not. |

### 3.4 Our tools

Bounded by numbers the game no longer imposes, or by the real limits above:

- `modloader.py`: `MAX_STAGES = 32` (S1), `RESERVED = 11`, `MAX_PACKAGES = 31`.
- `chapterpack.py`:
  - `read_manifest`/`install` refuse packages outside 1..31;
  - `_text_id` computes `(pkg*4)<<24 | …` with no 32-bit mask. **From 64 on it raises `struct.error`** when packed.
- `dev_unlock_lib.py`:
  - `stage_list()` reads at most 64 entries;
  - `CLEAR_FLAGS`/`clear_flags` stop at 32 (C4).
- `gamepaths.OUR_PACKAGE_RE` (`\d{2}`) and `stage%02d_00` are fine up to 99.

---

## 4. What memory patching can do for each limit

| Limit | Patch kind | Can a run-time patch do it? | When |
|---|---|---|---|
| P1 two digits | — | No, and not needed: 99 is the goal | — |
| P2, P3, P4 | — | not limits | — |
| P5 text banks | guest code (decoder) | No: an 8-bit bank needs a new decode, which is code. **Data alternative:** give packages 64–99 text ids in a bank below 64 (a loader-owned text package) | when packages are built |
| P6 kill counts | save layout | No. Not needed for level packages | — |
| P7 online masks | guest code + protocol | No. Gate online play instead (§6.4) | — |
| S1 thumbnail slots | host code immediates | **Yes, `stage-list-99`:** 31 sites + 2 counts (Dojutsu), 32 + 3 (Wrexxial), plus the object size | before the screen is first built: at a suspended start, or any time before Single Player → Select a Chapter |
| S2 Dojutsu 64 cap | host code immediates (C++ hook) | Yes: 7 × `cmp r,0x100` → 0x18C | before the first unlock check (suspended start) |
| S4 map-preview memory | — | No. The loader must cap the stage count at what was tested | — |
| S6 shared chapter numbers | guest code | No: the BGM by list position needs code (R6/R7) | — |
| C1 unlock | host code immediates | Technically yes (4 compares, plus the Dojutsu hook), **but unsafe** without C3–C6 | — |
| C2, C3, C7 | data width / fixed arrays / protocol | No | — |
| C4 save arrays | save layout | No: the save is full, and arrays outside it would not be saved | — |
| C5 unchecked writes | needs a new branch | No (code cave = code injection) | — |
| C6 unchecked reads | needs a new branch | No | — |

**Can't be done by patching** (upstream requirements in §9):

- growing the save (C4) and bounding the result writes (C5, C6);
- 8-bit text banks (P5);
- BGM and lookups by list position (S6);
- online arrays, masks and lobby loops (C3, C7, P7).

---

## 5. The `.hodpatch` format

### 5.1 File

- UTF-8 JSON, extension `.hodpatch`, schema `format: "hodpatch"`, `format_version: 1`. One file is one patch with
  per-build variants.
- Fields:
  - `id`, `version`, `title`, `summary`, `author`;
  - `status` (`tested` / `untested-in-game`);
  - `default_enabled: false`;
  - `options`, `touches`, `requires`, `conflicts`;
  - `loader` (limits the loader may use while the patch is active);
  - `online` (§6.4);
  - `builds` (identification, §5.2);
  - `targets` (one block per build family).
- Every write entry has:
  - `id`;
  - a `target` (§5.3);
  - `expect` (guard bytes, hex);
  - `write` (hex, same length, 1–64 bytes);
  - `when` (§5.4);
  - `what` (a description).

  Guest data entries can also take `value_kind: "u32be"` with `expect`/`write` as numbers.

### 5.2 Build identification (before anything is written)

**Inputs:**

- **The running process's image path.** From `QueryFullProcessImageNameW`, or for a suspended child the path the loader
  launched. Plus the files next to it.
- **The exe file:** size, PE time stamp, SHA-256 (cached by size+mtime).
- **Marker strings in the exe**, like `gamepaths.prunes_unlisted_dlc`:
  - Dojutsu family: `Harmony chapter unlock: DLC chapters follow Chapter 6`;
  - Wrexxial family: `[dlc] dlc_packages.txt missing next to the exe`;
  - Wrexxial v0.3.2+: `was not part of the build; removed its installed copy`;
  - our dev build: `HoD editor crash report`.
- **Structure:**
  - `PPCFuncMappings` found by AOB (`00 00 22 82 00 00 00 00 ?? ?? ?? ?? ?? ?? ?? ?? 20 00 22 82 00 00 00 00`);
  - its entry count;
  - the guest-memory base, the same 0x1_0000_0000 in both.

**Result (one of):**

| Result | When |
|---|---|
| **known and verified** | SHA-256 equals a `builds[].sha256` |
| **unknown or newer** | a family marker matches and `PPCFuncMappings` parses, but the hash is unknown. Patches may still apply if every signature and guard checks (§5.6) |
| **incompatible** | no family marker, no function map, or the image path is not the configured game |

The two builds known today (§1.1):

```json
{"builds": [
 {"name": "dojutsu-release-v2026.10.18", "family": "dojutsu", "sha256": "893f48735316ab97e9baa812819a83f67604029da9ca4050c0bf0b73b1afdaca",
  "size": 47524352, "pe_timestamp": "0x6AD44E61", "markers": ["Harmony chapter unlock: DLC chapters follow Chapter 6"]},
 {"name": "wrexxial-v0.3.1-9255d5a", "family": "wrexxial", "sha256": "e76bcc931161b1a2c751bb3dbb414f2a06ca1294498ef8f1f025ac4afb6ffd4e",
  "size": 47782912, "pe_timestamp": "0x6AE33D81", "markers": ["[dlc] dlc_packages.txt missing next to the exe"]}
]}
```

### 5.3 Targets: how an address is found

| `target.kind` | Fields | Resolves to | Use for |
|---|---|---|---|
| `host-rva` | `rva` | exe base (from the PEB) + rva | known builds only |
| `host-func` | `guest_func`, `aob`, `occurrence`, `of`, optional `rva_hint` | host function of `guest_func` via `PPCFuncMappings` (for a Dojutsu hook: follow the hook's tail `jmp` to `__imp__`), then the n-th match of `aob` (hex, `??` wildcards) inside that function's `.pdata` range | recompiled-code sites. Survives relinking, other function order and other SDK layouts, as long as that function's code stays similar |
| `host-aob` | `aob`, `section` (`.text`), `offset` | the unique match in the section | host C++ (Dojutsu's hooks) |
| `guest-module` | `module` (`dllCharlotte.dll`), `rva`, optional `aob` + `range` | the module's guest image base + rva. The base is known (`REX_IMAGE_BASE`) and is checked against the loaded image header | data inside player and enemy DLLs |
| `guest-abs` | `address` | 0x1_0000_0000 + address | data in the main image (fixed in both builds) |
| `guest-ptr` | `base` (`guest-abs`), `path` [offsets…] | follow big-endian pointers | heap objects (players, the opd sprite record) |

**Rules:**

- A signature that matches 0 or more than `of` times, or not at `occurrence`, fails.
- A guard (`expect`) that differs fails. A failed target means **that patch is not applied**, and the loader says
  which entry and why.
- A known build checks its `rva_hint` first. If the bytes there match `expect`, the signature is not needed.
- **Refused targets:**
  - host targets outside an executable section, or overlapping a `.reloc` fixup;
  - guest targets inside a function table (main 0x8C000000–0x8CFFFFFF, module tables at image base + image size)
    or inside guest code sections.

  This keeps patches away from places where they would redirect host code.

### 5.4 Timing (`when`)

| Trigger | Meaning | Mechanism |
|---|---|---|
| `suspended` | before any game code runs | `CreateProcessW(…, CREATE_SUSPENDED)`. Image base = PEB→ImageBaseAddress (`NtQueryInformationProcess`). Write, then `FlushInstructionCache`, then `ResumeThread` |
| `before:<guard>` | any time before a guest state is reached | for a game started by a launcher. Poll for the process, write, then check that the guard state was not reached before the write. If it was, the patch is "late", so ask for a restart. Example guard for `stage-list-99`: lobby screen (`0x82933588+0x1013`) < 3 and no 99-slot or 32-slot array exists |
| `guest:ready` | the guest image is mapped | poll a known main-image word |
| `guest:main-menu` | the stage list is built | lobby screen = 2 and stage list non-empty (`_watch_launch`) |
| `module:<name>:loaded` | each time a guest module appears | poll the guard words every 1–2 ms. Write as soon as **all** guards of the module group match, which also waits for the TU2 delta (§2.5). Re-armed when the words go away (unload) |
| `object:<path>` | each time a heap object appears | resolve a `guest-ptr` path; apply once per object address |

### 5.5 Data injection, guest allocation, file overlay

- **`inject` entries** write a blob into guest memory and retarget pointers to it. The blob is built from data the
  loader computes (for example an extended opd image, §8.3).
- **Guest memory for a blob.**
  - A run-time patch cannot call the guest allocator, and taking unused guest pages behind the runtime's back
    can collide with later allocations.
  - The format therefore allows only blobs that fit into memory the patch itself owns, in this order of preference:
    1. **in place**: the same size, in records that nothing else uses;
    2. **in slack**: inside an existing allocation, after its live data, proven unused by a guard of zero bytes;
    3. **in a donor allocation**: a guest heap block the patch takes over completely, with its owner pointer
       retargeted (the old owner never frees it).

  Option 3 needs a per-target argument that the owner never reads or frees the block again, so it stays per patch.
- **`overlay` entries** (file overlays) are listed for completeness but are *not* a run-time patch. They replace a
  game-data file (backup, then restore on disable). The loader shows them as "changes game files". §8.3 explains why
  the Charlotte data avoids one.

### 5.5a Mod order: stacked file changes (implemented 2026-11-08)

Several mods may change the same game file. The loader makes it in its mod order, top first (`hodlib/hodmod.py`
`Stack`): each overlay starts from what the mods above it left. The game's own copy is kept once in
`loader_data/hodmod_backups/original/` with `files.json` ({target: original sha256, written sha256, mods}), and the file
is made again from it whenever the mods, their options or their order change (`Files`). A file found as neither the
original nor what the loader wrote (a game update or repair) is taken as the game's own from then on.

- **Recipes are relative.** A recipe names its own new frames `"new:0"`, `"new:1"`, ... and its new animations by
  order, so it works on any version of the file. A write may take `{"overlay": id, "new_anim": n}` as its value: the
  number that animation gets in the file as finally made. The Charlotte kick gets 53/54 on the game's own file, 55/56
  on top of a mod that added two animations (tested with a made-up art mod: 246 frames, 57 animations).
- **Order rule.** A mod that carries a whole file must come above any mod that changes that file: below one, it would
  throw their change away (and their memory writes could point at animations that are gone). The loader refuses it
  with "put it above ...".
- **Statuses.** Made from the game's own file, a recipe's result must equal its `sha256` byte for byte: compatible.
  Made on another version, or on another mod's version, it is checked for structure only (it reads back as made,
  every frame it names exists): potential, "may not work". The page asks the loader how each mod would fit with the
  planned order before Install (`/api/hodmods/check`).
- **A mod that only changes files** has no groups and does not depend on the exe build.

### 5.6 Statuses in the loader

| Status | Meaning |
|---|---|
| **Compatible** | known build, and every guard of every entry checks (statically against the exe file for host entries; at the trigger for guest entries) |
| **Potentially Incompatible** | unknown or newer build of a known family; every signature found exactly as declared and every host guard matches. Shown with the detected build; applied only if the user enabled it, and only when every guest guard also checks at its trigger |
| **Incompatible** | any signature missing, duplicated or failing a guard, or the build incompatible. Not applied, with the reason (entry id, expected bytes, found bytes) |

### 5.7 Conflicts

- Two entries whose byte ranges overlap (same address space, same build) conflict, unless their `write` bytes are
  identical; identical entries are applied once.
- `touches` names logical resources (for example `chapter-select-layout`, `dllCharlotte.vt+0x258`). Two enabled
  patches touching the same name conflict.
- `requires` and `conflicts` list patch ids.
- The loader checks all enabled patches together before it writes anything.

### 5.8 Verification

1. **Read-back.** Every written range is read back; any difference marks the patch failed.
2. **Integrity.** While the game runs, the written ranges are re-read every few seconds. A changed host range is
   reported; a changed guest-module range means a reload and re-arms the trigger.
3. **Probes** in the patch (`verify` list), for example:
   - `stage-list-99`: a run of 99 slots with vtable 0x821E9E2C after Select a Chapter (§7.2);
   - Charlotte: ctrl+572 = 22 after a kick input.
4. **Exit watch.** If the game exits abnormally while patches are active, the loader names them and offers to turn
   them off.

### 5.9 What the format deliberately cannot do

It cannot:

- add host code (code caves, trampolines, detours);
- write function tables;
- change the exe or runtime files on disk.

Anything that needs those becomes an upstream requirement (§9).

---

## 6. Mod Loader design

### 6.1 ▶ Start the game with patches

1. **Choose the patches.** Collect the enabled patches (`loader_data/patches/*.hodpatch` plus built-in ones; each off
   by default).
2. **Identify the build** (§5.2) from the configured exe.
3. **Check them** (§5.6, §5.7). Failures are listed and nothing starts if the user only wanted patched play.
4. **Launch.**
   - **If any entry is `suspended`:**
     - Wrexxial, or a Dojutsu dev layout: start `harmonyrecomp.exe` itself, suspended, with the same arguments as
       today (`gamepaths.launch_command`).
     - Dojutsu release: the launcher `Harmony of Despair.exe` → PowerShell `Setup-Harmony.ps1` → `& $game @arguments`
       cannot be suspended. Either rebuild those arguments (game root, GPU, user name/xuid, language and the online
       settings from the launcher's settings), or use `before:` timing, which `stage-list-99` supports.
   - Otherwise start as today.
5. **Arm the guest triggers.** One watcher thread polls the guard words (cheap reads) and applies the module and object
   entries.
6. **Watch the start.** `_watch_launch` continues as today. Add patch read-back, integrity and probes. Report per
   patch: applied, verified, re-applied after a reload, failed.

### 6.2 UI

- **Game patches** panel: one row per patch with its title, summary and per-build status badge (Compatible / Potentially
  Incompatible / Incompatible, §5.6), the detected build shown above the list, a switch (off by default), and
  "untested" when `status` says so.
- **Limits follow the active patches.** With `stage-list-99` on and Compatible, `MAX_STAGES` becomes 99 (or the tested
  count, §7.2) and chapters may be shared, with a warning per shared chapter. Without it, installs above 32 stages are
  refused.
- **A persistent warning** while any limit-raising patch is on: "Start the game only from the Mod Loader: a start
  without the patch crashes at Select a Chapter".

### 6.3 Changes on the loader side

New code goes into a separate module (for example `tools/modloader/hodpatch.py`):

- the parser and schema check;
- build identification;
- the resolver (RVA, function map + AOB, guest module, pointer path);
- guarded writes with `VirtualProtectEx`, read-back, the trigger engine and status.

Changes to existing code:

- `launch_game`:
  - the suspended launch path (ctypes `CreateProcessW`; `subprocess.Popen` cannot suspend);
  - refuse to attach to a game already running when a `suspended` patch is enabled.
- `state()`: patches with their statuses, and the effective limits.
- `install`/`apply_plan`: effective `MAX_STAGES` and `MAX_PACKAGES`, shared chapters.
- The editor's Play: must start the game through the same path when patches are active.

### 6.4 Online play and the save

**Online.** A memory patch cannot change the lobby protocol. What the loader can do:

- **Refuse online.** For patches marked `online: "local-only"`: before the start, set the launch to offline (Dojutsu
  `--lan_online=false`, empty `--session_directory_url`; Wrexxial `netplay_enabled=false` in its toml copy), or
  refuse to start when the configured launch is online.
- **Warn.** For `online: "same-set"`, warn that every player needs the same patches and the same package set.
- **Compare patch lists, outside the game.** A short "patch set" string (ids + versions + package list hash) that the
  players compare in the loader. A patched game cannot add it to the game's own lobby without code.

`stage-list-99` is `same-set` (local UI only, but mod sets must match). The Charlotte kick is `same-set` (§8.6).

**Save.** No patch here changes the save format or writes the save. Shared chapter numbers share records.

### 6.5 Risks

- **Starting without the patch** while more than 32 stages are installed → heap corruption at Select a Chapter. The
  save is a static block, not on that heap, so it is probably safe, but a crash during a save cannot be excluded.

  Mitigations:
  - refuse to start unpatched while more than 32 stages are installed, and offer to take the extra ones out;
  - or keep the extra packages in a second user-data root that only patched starts use, with a junction to the same
    save folder.
- **Build updates** change the hash. Patches fall back to "Potentially Incompatible" or "Incompatible", and the same
  rule applies to installs above 32.
- **Online with unpatched players:** see 6.4. Anti-cheat: none in either runtime.
- **Antivirus:** process patching (`WriteProcessMemory` into code) can trigger heuristics.
- **Compiler drift:** a new build with the same family marker can reshape a function. Signatures and guards catch
  this; they must never be loosened to make a patch apply.

---

## 7. Concrete patch sets

### 7.1 Set 0: packages 1–99 (no memory patch; tool changes)

The game and both runtimes take packages 1–99 (§3.1, confirmed in game).

Changes:

- `MAX_PACKAGES = 99`; the free-number order stays "above the official ones first".
- `chapterpack.install`/`read_manifest`: accept 1..99.
- **`_text_id`:** for a package of 64 or more, write the title and music-name ids into a bank below 64. Options:
  - a loader-owned text package (for example `HoDText_63`) that holds the category-12 strings of every package
    64–99, indexed by package number;
  - refuse 64–99 for packages that need their own text.
- `dev_unlock_lib.stage_list`: read up to 128 entries.
- Online: show that packages above 30 are invisible to the game's DLC masks (P7), so online matching cannot see
  them.

### 7.2 `stage-list-99`: room for 99 stages in the chapter list (both builds)

**What it changes.** The chapter-select object grows from 924 to 2,532 bytes:

- the 99 slots sit at +120..+2495;
- the difficulty lists and the parent pointer move from +884..+923 to +2492..+2531 (+1,608 = 67 × 24).

Every change is one instruction immediate, imm32 or disp32, so no instruction changes length:

- the object size: `mov qword [rdi+0x20], 0x39c` → `0x9e4`;
- the ctor slot count: ctr 32 → 99 and the unrolled "remaining" 31 → 98, once in Dojutsu and twice in Wrexxial;
- the fixed release loop 31 → 98;
- every reference to +884..+924 in the nine chapter-select functions: 28 sites, of which version 1 missed the
  folded +924;
- Dojutsu only: the 7 caps in the unlock hooks (S2), 0x100 → 0x18C.

The slots keep their base +120, so the disp8 accesses (ctor `lea +0x78`, setup `+0x88`, release `+0x78`, draw `(pos+5)·24`)
stay as they are.

**Timing.** `suspended`, or `before:` Select a Chapter. Status `untested-in-game` for Wrexxial.
`loader.max_stages`: 46 is tested; 99 is the target (S4: map-preview memory).

**[game] on Dojutsu, scratch root:**

| Run | Setup | Result |
|---|---|---|
| version 1 (missing the +924 site) | 46 stages, packages 40–79 | crashed at Select a Chapter: "Unhandled guest access violation: read of guest 0x000000B7". Probably the release loop freeing two words of slot 32 as list pointers **[inferred]** |
| version 1 | packages 20–59 | opened and scrolled with no crash: the bad words were probably zero there **[inferred]** |
| control, no patch | 9 stages including packages 77 and 99 | opened and scrolled; one 32-slot array at 0x43EFF5E8. So missing text banks do not crash the screen |
| **version 2** | 46 stages | read-back clean (39 entries); a **99-slot array** at 0x44010468 (object at 0x440103F0) when the screen opened; scrolled to the last stage; the screen released (array gone); game alive to the end |

Not tested: Wrexxial; starting a stage from position 33+ (positions are only list indices); the 99-stage memory
total.

**Shared chapter numbers.** With more than 32 stages, mods must share chapter numbers 12–31 (S6):

- stages with the same number share high score, time, clear flags, unlock and custom BGM picks;
- their default music comes from the first of them;
- lobbies, boot resume and replays pick the first.

This makes the set useful for collections of levels that can share these, and a stopgap until R1–R7.

The entries (generated from both exes by the scratch script `mkpatch.py`; AOB = the patched instruction plus the next one, n-th of m
matches inside the function). 26 of the 32 shared sites have the same function and signature in both builds; the
rest differ only in register choice.

**dojutsu-release-v2026.10.18**: `harmonyrecomp.exe` SHA-256 `893f48735316ab97e9baa812819a83f67604029da9ca4050c0bf0b73b1afdaca`, 47524352 bytes, PE time stamp 0x6AD44E61; 39 entries.

| # | in | AOB (n of m in the function) | RVA | expect → write | site |
|---|---|---|---|---|---|
| 1 | sub_82414180 | `b8980300000386f8000000` (1/1) | `0x223E3E1` | `b898030000` → `b8e0090000` | parent pointer (+920): +920 → +2528 |
| 2 | sub_824142B0 | `4c8d80740300004c894158` (1/1) | `0x11C0BA6` | `4c8d8074030000` → `4c8d80bc090000` | +884 → +2492 |
| 3 | sub_824142B0 | `448d80980300004d8d0c30` (1/1) | `0x11C0C9A` | `448d8098030000` → `448d80e0090000` | +920 → +2528 |
| 4 | sub_82414380 | `48057803000048894750` (1/1) | `0x22E2512` | `480578030000` → `4805c0090000` | +888 → +2496 |
| 5 | sub_82414380 | `81c280030000488d0432` (1/1) | `0x22E251C` | `81c280030000` → `81c2c8090000` | +896 → +2504 |
| 6 | sub_82414380 | `b87c030000034758` (1/1) | `0x22E253D` | `b87c030000` → `b8c4090000` | +892 → +2500 |
| 7 | sub_82414380 | `81c17c030000488d0431` (1/1) | `0x22E2742` | `81c17c030000` → `81c1c4090000` | +892 → +2500 |
| 8 | sub_82414380 | `057c030000488d0c30` (1/1) | `0x22E288B` | `057c030000` → `05c4090000` | +892 → +2500 |
| 9 | sub_82414780 | `b98003000048038fe0000000` (1/1) | `0x1B61E0C` | `b980030000` → `b9c8090000` | +896 → +2504 |
| 10 | sub_82414780 | `488d889803000048894f58` (1/1) | `0x1B61F45` | `488d8898030000` → `488d88e0090000` | +920 → +2528 |
| 11 | sub_82414780 | `48059c030000488987f8000000` (1/1) | `0x1B61F5B` | `48059c030000` → `4805e4090000` | +924 → +2532 |
| 12 | sub_82414780 | `b878030000480387e0000000` (1/1) | `0x1B620A0` | `b878030000` → `b8c0090000` | +888 → +2496 |
| 13 | sub_82414908 | `0598030000488d0c06` (1/1) | `0x936B7A` | `0598030000` → `05e0090000` | +920 → +2528 |
| 14 | sub_82414908 | `b8980300000387f8000000` (1/5) | `0x936C23` | `b898030000` → `b8e0090000` | +920 → +2528 |
| 15 | sub_82414908 | `b8980300000387f8000000` (2/5) | `0x936D00` | `b898030000` → `b8e0090000` | +920 → +2528 |
| 16 | sub_82414908 | `b8980300000387f8000000` (3/5) | `0x936EB4` | `b898030000` → `b8e0090000` | +920 → +2528 |
| 17 | sub_82414908 | `81c17c030000488d0431` (1/1) | `0x93708D` | `81c17c030000` → `81c1c4090000` | +892 → +2500 |
| 18 | sub_82414908 | `b8980300000387f8000000` (4/5) | `0x9372FE` | `b898030000` → `b8e0090000` | +920 → +2528 |
| 19 | sub_82414908 | `41be980300008b87f8000000` (1/1) | `0x937500` | `41be98030000` → `41bee0090000` | +920 → +2528 |
| 20 | sub_82414908 | `b8980300000387f8000000` (5/5) | `0x937726` | `b898030000` → `b8e0090000` | +920 → +2528 |
| 21 | sub_82415010 | `81c17c030000488d0431` (1/1) | `0x98025F` | `81c17c030000` → `81c1c4090000` | +892 → +2500 |
| 22 | sub_82415780 | `48057803000048894750` (1/1) | `0x1B6DF5` | `480578030000` → `4805c0090000` | +888 → +2496 |
| 23 | sub_82415780 | `81c280030000488d0432` (1/1) | `0x1B6DFF` | `81c280030000` → `81c2c8090000` | +896 → +2504 |
| 24 | sub_82415780 | `b87c030000034758` (1/1) | `0x1B6E20` | `b87c030000` → `b8c4090000` | +892 → +2500 |
| 25 | sub_82415780 | `81c17c030000488d0431` (1/1) | `0x1B719C` | `81c17c030000` → `81c1c4090000` | +892 → +2500 |
| 26 | sub_824159E0 | `b87c030000034640` (1/1) | `0x209C112` | `b87c030000` → `b8c4090000` | +892 → +2500 |
| 27 | sub_82415AF8 | `488d887c03000048898fb8000000` (1/1) | `0x169DE23` | `488d887c030000` → `488d88c4090000` | +892 → +2500 |
| 28 | sub_82415AF8 | `b9800300004801c8` (1/1) | `0x169E5F2` | `b980030000` → `b9c8090000` | +896 → +2504 |
| 29 | sub_82417E48 | `48c747209c0300004801f0` (1/1) | `0x107D513` | `48c747209c030000` → `48c74720e4090000` | sub_82417E48 chapter-select allocation 924 → 2532 bytes |
| 30 | sub_824142B0 | `48c787080100002000000048c747502c9e1e82` (1/1) | `0x11C0ACE` | `48c7870801000020000000` → `48c7870801000063000000` | sub_824142B0 slot loop count (ctr) 32 → 99 |
| 31 | sub_824142B0 | `41b91f000000666666662e0f1f840000000000` (1/1) | `0x11C0AED` | `41b91f000000` → `41b962000000` | sub_824142B0 slot loop remaining 31 → 98 |
| 32 | sub_82414780 | `48c787f00000001f00000048c787e80000002c9e1e82` (1/1) | `0x1B620B3` | `48c787f00000001f000000` → `48c787f000000062000000` | sub_82414780 slot release loop 31 → 98 (r30) |
| 33 | hook | `81ff00010000` in .text | `0x2B1FDD0` | `81ff00010000` → `81ff8c010000` | list cap 64 → 99 entries |
| 34 | hook | `4181fa00010000` in .text | `0x2B2002A` | `4181fa00010000` → `4181fa8c010000` | list cap 64 → 99 entries |
| 35 | hook | `4181fa00010000` in .text | `0x2B200E7` | `4181fa00010000` → `4181fa8c010000` | list cap 64 → 99 entries |
| 36 | hook | `4181fa00010000` in .text | `0x2B201B9` | `4181fa00010000` → `4181fa8c010000` | list cap 64 → 99 entries |
| 37 | hook | `81ff00010000` in .text | `0x2B202E5` | `81ff00010000` → `81ff8c010000` | list cap 64 → 99 entries |
| 38 | hook | `4181ff00010000` in .text | `0x2B20375` | `4181ff00010000` → `4181ff8c010000` | list cap 64 → 99 entries |
| 39 | hook | `81fd00010000` in .text | `0x2B2041F` | `81fd00010000` → `81fd8c010000` | list cap 64 → 99 entries |

**wrexxial-v0.3.1-9255d5a**: `harmonyrecomp.exe` SHA-256 `e76bcc931161b1a2c751bb3dbb414f2a06ca1294498ef8f1f025ac4afb6ffd4e`, 47782912 bytes, PE time stamp 0x6AE33D81; 33 entries.

| # | in | AOB (n of m in the function) | RVA | expect → write | site |
|---|---|---|---|---|---|
| 1 | sub_82414180 | `b8980300000386f8000000` (1/1) | `0xDDC072` | `b898030000` → `b8e0090000` | parent pointer (+920): +920 → +2528 |
| 2 | sub_824142B0 | `4c8d80740300004c894158` (1/1) | `0xDDCA8E` | `4c8d8074030000` → `4c8d80bc090000` | +884 → +2492 |
| 3 | sub_824142B0 | `448d80980300004d8d0c30` (1/1) | `0xDDCB82` | `448d8098030000` → `448d80e0090000` | +920 → +2528 |
| 4 | sub_82414380 | `48057803000048894750` (1/1) | `0xDDD208` | `480578030000` → `4805c0090000` | +888 → +2496 |
| 5 | sub_82414380 | `81c280030000488d0432` (1/1) | `0xDDD212` | `81c280030000` → `81c2c8090000` | +896 → +2504 |
| 6 | sub_82414380 | `b87c030000034758` (1/1) | `0xDDD233` | `b87c030000` → `b8c4090000` | +892 → +2500 |
| 7 | sub_82414380 | `81c17c030000488d0431` (1/1) | `0xDDD43D` | `81c17c030000` → `81c1c4090000` | +892 → +2500 |
| 8 | sub_82414380 | `057c030000488d0c30` (1/1) | `0xDDD57B` | `057c030000` → `05c4090000` | +892 → +2500 |
| 9 | sub_82414780 | `b98003000048038fe0000000` (1/1) | `0xDDEA1C` | `b980030000` → `b9c8090000` | +896 → +2504 |
| 10 | sub_82414780 | `488d889803000048894f58` (1/1) | `0xDDEB55` | `488d8898030000` → `488d88e0090000` | +920 → +2528 |
| 11 | sub_82414780 | `48059c030000488987f8000000` (1/1) | `0xDDEB6B` | `48059c030000` → `4805e4090000` | +924 → +2532 |
| 12 | sub_82414780 | `b878030000480387e0000000` (1/1) | `0xDDECB2` | `b878030000` → `b8c0090000` | +888 → +2496 |
| 13 | sub_82414908 | `0598030000488d0c06` (1/1) | `0xDDEEB1` | `0598030000` → `05e0090000` | +920 → +2528 |
| 14 | sub_82414908 | `b8980300000387f8000000` (1/5) | `0xDDEF58` | `b898030000` → `b8e0090000` | +920 → +2528 |
| 15 | sub_82414908 | `b8980300000387f8000000` (2/5) | `0xDDF033` | `b898030000` → `b8e0090000` | +920 → +2528 |
| 16 | sub_82414908 | `b8980300000387f8000000` (3/5) | `0xDDF1E7` | `b898030000` → `b8e0090000` | +920 → +2528 |
| 17 | sub_82414908 | `81c17c030000488d0431` (1/1) | `0xDDF3BE` | `81c17c030000` → `81c1c4090000` | +892 → +2500 |
| 18 | sub_82414908 | `b8980300000387f8000000` (4/5) | `0xDDF625` | `b898030000` → `b8e0090000` | +920 → +2528 |
| 19 | sub_82414908 | `bb980300008b87f8000000` (1/1) | `0xDDF81C` | `bb98030000` → `bbe0090000` | +920 → +2528 |
| 20 | sub_82414908 | `b8980300000387f8000000` (5/5) | `0xDDFA36` | `b898030000` → `b8e0090000` | +920 → +2528 |
| 21 | sub_82415010 | `81c17c030000488d0431` (1/1) | `0xDE1ACF` | `81c17c030000` → `81c1c4090000` | +892 → +2500 |
| 22 | sub_82415780 | `48057803000048894750` (1/1) | `0xDE4525` | `480578030000` → `4805c0090000` | +888 → +2496 |
| 23 | sub_82415780 | `81c280030000488d0432` (1/1) | `0xDE452F` | `81c280030000` → `81c2c8090000` | +896 → +2504 |
| 24 | sub_82415780 | `b87c030000034758` (1/1) | `0xDE4550` | `b87c030000` → `b8c4090000` | +892 → +2500 |
| 25 | sub_82415780 | `81c17c030000488d0431` (1/1) | `0xDE47A7` | `81c17c030000` → `81c1c4090000` | +892 → +2500 |
| 26 | sub_824159E0 | `b87c030000034640` (1/1) | `0xDE50B2` | `b87c030000` → `b8c4090000` | +892 → +2500 |
| 27 | sub_82415AF8 | `488d887c03000048898fb8000000` (1/1) | `0xDE5743` | `488d887c030000` → `488d88c4090000` | +892 → +2500 |
| 28 | sub_82415AF8 | `b9800300004801c8` (1/1) | `0xDE5F32` | `b980030000` → `b9c8090000` | +896 → +2504 |
| 29 | sub_82417E48 | `48c747209c0300004801f0` (1/1) | `0xDF6D8F` | `48c747209c030000` → `48c74720e4090000` | sub_82417E48 chapter-select allocation 924 → 2532 bytes |
| 30 | sub_824142B0 | `48c787080100002000000048c747502c9e1e82` (1/1) | `0xDDC9BE` | `48c7870801000020000000` → `48c7870801000063000000` | sub_824142B0 slot loop count (ctr) 32 → 99 |
| 31 | sub_824142B0 | `41b91f00000041ba1f000000` (1/1) | `0xDDC9DD` | `41b91f000000` → `41b962000000` | sub_824142B0 slot loop remaining 31 → 98 |
| 32 | sub_824142B0 | `41ba1f0000000f1f8000000000` (1/1) | `0xDDC9E3` | `41ba1f000000` → `41ba62000000` | sub_824142B0 slot loop remaining 31 → 98 |
| 33 | sub_82414780 | `48c787f00000001f00000048c787e80000002c9e1e82` (1/1) | `0xDDECC5` | `48c787f00000001f000000` → `48c787f000000062000000` | sub_82414780 slot release loop 31 → 98 (r30) |

### 7.3 Not provided: `chapters-99`

**The patch that would be needed:**

- C1: raise the 4 compares and the Dojutsu hook's `0x19`.
- C5 and C6: add bounds checks or skip the writes for chapters above 32. These are new branches; constants cannot do
  them.
- C3, C4 and C7 would still corrupt the save, crash online lobbies and lose records.

**What it would take:** code (§9).

---

## 8. Charlotte's jump kick as a `.hodpatch`

Background: `docs/research/CHARLOTTE_DIVE_KICK.md` (§2–§5) and `charlotte_dive_kick_frames.png`. That report proposed
upstream code. The user chose Mod Loader memory patching, with no exe change. This section writes the patch to the
rules above.

### 8.1 Established facts

- **When the module loads.**
  - Player DLLs are not loaded at boot. At the main menu, `dllCharlotte`'s image is unreadable and the character
    table `[0x8291D968]` lists six records (ids 1 Soma, 2 Alucard, 3 Jonathan, 6 Shanoa, 7 Charlotte, 16 Axe Armor)
    with an empty party list (+28/+32). **[game]**
  - At stage start, `sub_8245BD98` loads the DLL of each party member through `XexLoadImage` (`sub_826565F0`).
  - At stage end, `sub_8245C808` unloads them all (called from `sub_82479998`). **[code]**
  - **[game]** dllSoma appeared about 1 s after the stage screen came up (image 0x83090000, code 0x830A0000, table
    0x8CF70000 in the log). It did not exist at the main menu. `dllCharlotte` was not loaded in a Soma game.
- **Its base.** A recompiled module cannot move: its host code was compiled for its guest addresses.
  `dllCharlotte` is always at 0x831B0000 (generated `REX_IMAGE_BASE`, both builds). Code is at 0x831C0000, size
  0x1CFD4; the function table is at 0x8CE50000 (Dojutsu) or 0x83230000 (Wrexxial, image + size).
- **Load order inside one load.** The base image is mapped first, then the TU2 delta applied. **[game]** dllSoma's
  `vt+0x258` read 0x830ACC10, then 0x830ACD10. A guard on the TU2 value therefore waits for the delta.
- **Writability.** The ctrl vtable and the action table are in the module's image. **[game]** Writing dllSoma's
  `vt+0x258` through `VirtualProtectEx` + `WriteProcessMemory` succeeded, and the page was already read-write (0x04).
  The patcher still wraps each write, in case a section is read-only in another build (§2.5).
- **Read at call time.** `TryJumpKick` (`sub_831CB1C0`, both builds): `lwz r3,4(r3)`; `lwz r11,0(r3)`;
  `lwz r11,600(r11)` (0x258); `REX_CALL_INDIRECT_FUNC(ctr)`. So the slot is loaded from guest memory at each call.
  - `sub_831C5118` (`li r3,1; blr`) and `sub_831C5560` are in the module's `PPCFuncMappings` in both builds, so the
    indirect call resolves:
    - Dojutsu: through the registry;
    - Wrexxial: through its guest-space table entry at 0x83230000 + 0x5118·2, filled at load, with the registry as
      fallback. **[code]**
  - **[game]** With dllSoma's `vt+0x258` pointed at its `li r3,0` (`sub_830AB590`), Down+Jump after the double jump
    did nothing more: the states ran 12 → 13 → 15 → 18 (land).
  - With the word written back, the same input gave a further jump (state 11, action 28): the kick's bounce chain,
    which clears the double-jump flag.
  - State 22 itself was never caught by 3 ms sampling. So: the slot change takes effect at once; that the stock path
    entered state 22 is **[inferred]** from the bounce.
- **The action table copy.** `sub_831C1290` (ctrl `vt+0x264`) copies 268 × 8 bytes from 0x831B2390 to player+116 with
  guest loads at player creation (`sub_82445D78`), in both builds. **[code]**
  - **[game]** In the Soma game the copy sat at 0x411FC524 (act45 = 40, act46 = 39, as the report says).
  - The table template can be patched after the module loads. A player made before that keeps stock values, so the
    patch also fixes the copy (§8.2). The copy is plain data in the player object.
- **The players.** Six slots at `[[0x8291D968]+20]` (`sub_8245CCE8`). player+2352 = 1 for local control. player+116
  is the action table copy. The ctrl object starts with Charlotte's ctrl vtable 0x831B2EA0.
- **`p_tpf.opd` in memory.** **[game]**
  - At the main menu, a **byte-identical copy of the 35,822-byte file** sat at guest 0x43F2F800 (all base characters'
    opd files load at the title for the menus: the log shows `p_tpf_idx.dds` probes then).
  - One word pointed at the image: 0x40103EE0, a resource table.
  - Two words pointed at its sections: 0x40B38488 → frames section (image+0x4DE), 0x40B3848C → animations section
    (image+0x583C).
  - No pointer to the image's other records was looked for; a per-record index is still possible.

### 8.2 The patch

```json
{
 "format": "hodpatch", "format_version": 1, "id": "charlotte-jump-kick", "version": 1,
 "title": "Charlotte: Soma's jump kick",
 "summary": "Lets Charlotte use the shared jump kick (state 22): after a double jump, hold Down and press Jump.",
 "status": "untested-in-game", "default_enabled": false,
 "options": [
  {"id": "frames", "label": "Kick frames", "choices": ["slide (test)", "new 238-240"], "default": "new 238-240"},
  {"id": "voice", "label": "Kick voice", "choices": ["none"], "default": "none"}],
 "touches": ["dllCharlotte.vt+0x258", "dllCharlotte.actions[45]", "dllCharlotte.actions[46]", "data:p_tpf.opd"],
 "online": "same-set",
 "builds": ["dojutsu-release-v2026.10.18", "wrexxial-v0.3.1-9255d5a"],
 "targets": [{
  "family": ["dojutsu", "wrexxial"],
  "groups": [
   {"id": "module", "when": "module:dllCharlotte.dll:loaded", "all_or_nothing": true,
    "module_check": {"target": {"kind": "guest-module", "module": "dllCharlotte.dll", "rva": "0x0"},
                     "expect": "4d5a", "note": "image header at the base; the three guards below identify the TU2 data"},
    "writes": [
     {"id": "can-kick", "target": {"kind": "guest-module", "module": "dllCharlotte.dll", "rva": "0x30F8"},
      "value_kind": "u32be", "expect": "0x831C5560", "write": "0x831C5118",
      "what": "ctrl vt+0x258: shared return-0 -> her shared return-1 (sub_831C5118). Never patch sub_831C5560 (43 slots)."},
     {"id": "act45", "target": {"kind": "guest-module", "module": "dllCharlotte.dll", "rva": "0x24F8"},
      "value_kind": "u32be", "expect": 30, "write": {"frames=slide (test)": 16, "frames=new 238-240": 53},
      "what": "action 45 (straight kick) -> anim"},
     {"id": "act46", "target": {"kind": "guest-module", "module": "dllCharlotte.dll", "rva": "0x2500"},
      "value_kind": "u32be", "expect": 29, "write": {"frames=slide (test)": 16, "frames=new 238-240": 54},
      "what": "action 46 (diagonal kick) -> anim"}]},
   {"id": "player-copy", "when": "object:charlotte-player", "requires_group": "module",
    "object": {"kind": "guest-ptr", "base": "0x8291D968", "path": ["+0x14", "[slot 0..5]"],
               "match": {"ctrl_vtable": "0x831B2EA0"}},
    "writes": [
     {"id": "copy45", "target": {"kind": "object", "offset": "116 + 45*8"}, "value_kind": "u32be",
      "expect_any": [30, "<act45 write>"], "write": "<act45 write>"},
     {"id": "copy46", "target": {"kind": "object", "offset": "116 + 46*8"}, "value_kind": "u32be",
      "expect_any": [29, "<act46 write>"], "write": "<act46 write>"}]},
   {"id": "opd", "when": "guest:main-menu", "enabled_if": "frames=new 238-240",
    "inject": {"kind": "opd-append", "file": "data/opd/player/tpf/p_tpf.opd", "file_sha256": "<stock p_tpf.opd>",
               "find": {"kind": "guest-aob", "aob": "<first 0x50 bytes of the stock file>", "range": "heap", "expect_count": 1},
               "frames": [{"copy": 139, "boxes": [[-10,-42,16,20], [-7,-18,14,26]]},
                          {"copy": 140, "boxes": [[-12,-38,16,18], [-5,-16,18,22]]},
                          {"copy": 141, "boxes": [[-12,-38,16,18], [-5,-16,18,22]]}],
               "anims": [[[238, 12]], [[239, 4], [240, 4]]],
               "retarget": ["0x40B38488 (frames section)", "0x40B3848C (anims section)", "0x40103EE0 (image)"],
               "memory": "donor or slack, see 8.3"}}],
  "verify": [{"probe": "ctrl+572 == 22 after Down+Jump in the air"}, {"probe": "ctrl+584 in (45, 46)"}]}]
}
```

**Notes on the entries:**

- **Addressing.** Every target is module-relative (`guest-module`) or a pointer path; no host target is involved, so
  one variant serves both builds.
  - The table entry for action n is at rva `0x2390 + 8n`: action 45 at `0x24F8`, action 46 at `0x2500`.
  - The new vtable value 0x831C5118 is "module base + 0x15118". If a future build ever moved the module, the
    resolver would rebase it.
- **The group is all-or-nothing.** The can-kick word is written only together with the two table words. Otherwise
  she would dive with the book/landing pose, with no hitbox.
- **`module_check`** reads the image header at the module base: an `MZ` there means the image is mapped (the decrypted
  base image starts with `MZ`, as the main image does). The can-kick guard then proves the TU2 delta was applied:
  - the base image holds 0x831C54D8 there (the base address of the same return-0 function), and TU2 holds
    0x831C5560;
  - the table words are 30/29 in both.

  §8.8 step 1 also records the vtable's first TU2 words (base: 831C00D8 831C00F8 831C2CD8 831C11C0). Those can be
  added as a stricter check.
- **The re-arm cycle.** The watcher polls the three words.
  - When all three hold their guards (0x831C5560, 30, 29), the TU2 delta has been applied: write. Before the delta,
    can-kick reads 0x831C54D8. At 1–2 ms polling
    this lands well before the player is made, which takes longer in the stage load.
  - When the words read zero or unreadable (unload), the group re-arms for the next stage.
  - If the copy already holds 30/29 (a lost race), the `player-copy` group fixes it. That is safe, because the
    player is not in actions 45/46 at spawn.
- **Voice** (`vt+0x47C`, word rva 0x331C) stays out: Charlotte's voice ids are unknown, and the slot can only point
  at an existing function that returns a constant. If such a function returning a valid voice id exists in her DLL,
  it can be added as a fourth word with its guard.

### 8.3 The frame data (p_tpf.opd)

The kick needs 3 new frame records (238–240) and 2 new animations (53, 54). Packages cannot carry base player data.

| Way | Works without changing the exe? | Assessment |
|---|---|---|
| **(a) Inject into the loaded opd** | Yes | The opd sits in guest memory as the raw file image, and the sprite record points at its frames and animations sections (§8.1). Append the 3 frames and 2 animations to a copy of those two sections, with counts 241 and 55, then point 0x40B38488/0x40B3848C (and the resource entry 0x40103EE0) at it. **Open:** (1) whether the game also keeps an index of record pointers (a probe for pointers to the second frame record settles it); (2) **where the copy lives**: about 34 KB contiguous for both sections, or 21 KB + 13 KB in two places. The format allows only owned memory (§5.5). |
| **(a′) In place** | Yes | Overwrite three frame records and two animation records that Charlotte never uses, with records of exactly the same size. That needs an offline usage check (frames referenced by her animations; animations referenced by her action table) and same-size slots. No allocation and no retargeting. It changes those unused records only, so it is the safest if suitable records exist. To check first. |
| **(b) File overlay** (replace `game-data/data/opd/player/tpf/p_tpf.opd`, backup and restore) | Yes, but changes game files | Simple and robust: the game loads the file at the title. It changes the installed game, also for starts without the loader. The loader must restore on disable and before any unpatched start. With option (a′) available it is not needed. |
| **(c) Redirect the path** | Yes | The opd path is built from `data/opd/player/%s.opd` (0x821E9354) and the character record's name (`sub_8245D4A8`). A guest write before the title loads could point Charlotte at a new file such as `tpf/p_tpfk.opd`. But the new file still has to go into the game's data folder, which is a change of game files, only additive. |

**Implemented (2026-11-08): (b), built on the player's machine.** The mod's overlay carries a recipe, not the file:
`"build": {"kind": "opd-append", ...}` (copy frames 139–141 with the two boxes; animation 53 = [(238, 12)]; animation
54 = 239/240 alternating on Soma's animation 40 timing, read from the player's `p_soma.opd`). The loader runs it on
the player's own `p_tpf.opd` (only when that is the game's own file, `expect_sha256`), and the result must have the
overlay's `sha256`, byte for byte the file tested in the game. The recipe kind is a loader function the mod names in
`needs` (`sprite-edit`). The mod is 1.4 KB and holds only `hodmod.json`. Costumes and DLC: CHARLOTTE_DIVE_KICK.md
section 6.

**Recommended order:**

1. the code-only test (`frames = slide (test)`: actions → anim 16, no data);
2. check (a′);
3. (a) with a donor allocation;
4. (b) as the fallback the user must allow.

### 8.4 Patcher capabilities this patch needs

- **Module triggers.** Guarded word writes into a guest module when it loads, with re-arm on unload. Group
  all-or-nothing. `VirtualProtectEx` around writes to read-only image pages.
- **Object triggers.** Find player objects by pointer path and vtable match, and fix the copied table.
- **Data injection** with a guest-memory strategy (§5.5). Or, for (a′), plain guarded byte writes inside the opd
  image found by AOB.
- **Options** (frames: test or new) mapped to write values.
- **Online gate** (§8.6) and **probes** (§8.8).
- **Build check:** both families; the guest targets are build-independent and the guards decide.

Not needed: no host-code patches, no file overlay with (a)/(a′).

### 8.5 What memory patching cannot do here, and the closest alternative

- **A kick voice:** needs a function returning her voice id. Use one that already exists, if any. Otherwise no voice
  (as today) or upstream.
- **Boots bonus (E).** Spiked/Combo Boots have the character mask 0x63F in `guardset.dat`; Charlotte is bit 0x40.
  - That file is player data loaded by the game (`game:\data\player\guardset.dat`). If its parsed table stays in
    guest memory, the mask words can be patched like the action table: find the loaded guardset records by AOB,
    guard 0x063F, write 0x067F.
  - Otherwise: a file overlay or upstream. Optional; to check in game.
- **New code paths** (for example a different kick physics) stay upstream.

### 8.6 Online co-op

- The game syncs state 22, actions 45/46 and the bounce flag (`PAMA`, `sub_824626F0`).
- Frame and animation indices must match. A console without the patch draws actions 45/46 with anims 30/29, which
  have no attack box; damage may disagree.
- A memory patch cannot add a lobby feature bit. So `online: "same-set"`: the loader warns and offers the patch-set
  string (§6.4). The user may choose to refuse online while it is on (`local-only`).

### 8.7 Guardset masks (optional E)

As in 8.5: find the loaded `guardset.dat` entries 9 (Spiked Boots) and 29 (Combo Boots) in guest memory, guard mask
0x63F, write 0x67F. Same `guest:main-menu` trigger, `touches: ["data:guardset#9", "data:guardset#29"]`. Not verified.

### 8.8 Test plan

1. **Load and words** (Dojutsu, then Wrexxial):
   - start a stage as Charlotte: `play_chapter.py --character 6` works since the 2026-11-08 fix (§10: the lobby's first
     character byte is a position in the game's character list, not the character's number);
   - log `[0x831B30F8]`, `[0x831B24F8]` and `[0x831B2500]` every 1 ms from the stage start. Expect the base values,
     then 0x831C5560 / 30 / 29;
   - record the vtable's first words for `module_check`.
2. **Code-only test** (`frames = slide`): the watcher writes the three words at the first TU2 sight. Then:
   - after spawn: the player's copy at player+116 shows 16/16;
   - jump, double jump, hold Down, Jump. Read ctrl+572 = 22 and ctrl+584 = 45/46 every 1 ms;
   - read body velocity (±260 or 0, 450);
   - on hitting an enemy: vy = −300, state 11, then another double jump possible.
3. **Frames:** rapid frame captures (`tools/capture_game.py` style, many frames per second), not single screenshots,
   showing frames 238–240 once the data is in. Also read the current frame index from the player object.
4. **Reload:** finish the stage, start another. Expect the words to go and come back with stock values, and the
   watcher to re-apply.
5. **Off:** with the patch off, everything stays stock.

---

## 9. Requirement text for an upstream copy

This extends `external/Harmony-of-Despair-more-dlc/docs/MORE_DLC_PACKAGES.md`. R1–R8 there stand; below are
corrections and additions.

> **R9: Chapter-select slots for every listed stage (replaces R5).**
> The chapter-select object (`sub_82417E48` allocates 924 bytes; ctor `sub_824142B0`) holds 32 thumbnail slots at
> +120..+887. `sub_82414380` fills one per listed stage without a bound, and `sub_82414780` releases them by stage
> count and over 32.
> Allocate the slots separately (count = stage list size, at least 32), or grow the object and move the fields at
> +888..+923, as the `stage-list-99` memory patch does: object 2,532 bytes, fields +1,608, counts 99.
> Also cap the stage list at the slot count with a log line.
> Acceptance: 99 stages open, scroll, close and reopen with no heap damage. Positions ≥ 32 start their own stage.

> **R10: Shared chapter numbers by list position (extends R6/R7).**
> - The stage-start BGM default (`sub_82593438`) and `sub_825926B0` callers should use the selected list position
>   (+0xFC3) where they mean "this stage".
> - Records keyed by chapter stay shared unless R1 is implemented.

> **R11: Dojutsu chapter-unlock hooks.**
> `chapter_unlock_hooks.h`: `ChapterInstalled` gives up above 64 list entries. Raise it to the list's real size, or
> 255 (the u8 position limit). With R1, also raise `kChapterSlots` to 99.

> **R12: Map-preview memory.**
> The chapter select loads one map preview (`map*.dds`, about 0.4 MB) per listed stage when it opens. Load only the
> visible ones, or measure and cap.

> **R13: Text banks for packages 64–99 (makes R8 concrete).**
> Decode the bank as `(id>>26) | ((id>>24 & 3) << 6)` in `sub_825B3890` and its id splitters (`sub_823DC188`, …).
> Official ids keep bits 24–25 at 0, so the change is compatible. Write package ids ≥ 64 as
> `((pkg & 63) << 26) | ((pkg >> 6) << 24) | …`.

> **R14: Online with more than 32 packages or stages.**
> - Widen the DLC masks (`sub_82442168`, `sub_82477BD0`/`sub_824766A0`) to cover 1–99.
> - Bound the lobby stepping loops (`sub_824073A0`, `sub_8240B700`).
> - Keep chapter fields ≤ 127.
> - Until then, refuse online sessions when a console has packages > 30 or chapters > 32.

> **R15: Optional Charlotte jump kick.**
> As in `CHARLOTTE_DIVE_KICK.md` §5. A lobby feature bit is the one piece a memory patch cannot provide.

---

## 10. Open points, and the scratch files

**Open:**

- `stage-list-99` on Wrexxial's build;
- 99 stages' preview memory;
- starting from list position ≥ 32;
- whether the opd keeps a per-record index;
- unused opd records for (a′);
- `module_check` values;
- the stock kick's state 22 caught directly;
- choosing Charlotte through the menu in a scripted test.

**Side finding for the parent session:** `play_chapter.py --character 6` (memory only) started a stage with no player
DLL loaded and crashed (null player, "write of guest 0x00000930" = player+2352).

**Cause, found and fixed 2026-11-08 (parent session):**
- The lobby's first character byte (`GAME_STATE+0xFC0`) is the character's **position** in the game's character list
  (`[0x8291D968]` +4/+8, 808-byte records starting with the id). It is not the character's number.
- With every character pack installed, positions equal the numbers.
- This test root has no character packs, so the list is 1 Soma, 2 Alucard, 3 Jonathan, 6 Shanoa, 7 Charlotte,
  16 Axe Armor. Charlotte's number 6 points past its end, so no player module loads and the game crashes. Shanoa's
  number 5 points at Axe Armor: the game loaded dllAxeArmor, and Axe Armor was seen on screen.
- Writing Charlotte's position 4 (bytes 04 07, +0x42E0 = 07) loaded dllCharlotte and played normally.
- It was never her save data or spells: the saves were byte-identical, and Charlotte worked on a copy with every pack
  installed.
- The fix: `dev_unlock_lib.set_character` looks the position up in that list.

**Scratch** (`(research scratch folder, not in the repository)\dlc99`):

| File | What it is |
|---|---|
| `gen.py` | guest asm from either build's generated sources |
| `hostmap.py` | `PPCFuncMappings` → host addresses |
| `x64.py` | host disassembly by guest function |
| `mkpatch.py`, `aob.py` | build `stage-list-99.hodpatch` with RVAs, AOBs and guards for both builds |
| `stage-list-99.hodpatch` | the patch file |
| `pkgtest.py`, `l1test.py`, `kicktest.py`, `somatest.py`, `chartable.py` | the in-game checks |
| `*.txt` | their output |
| `testroot*` | scratch user-data roots: copies only |

---

## 11. Chapters 33-99 through the HoD proxy: feasibility (T-proxy-chapters-over-32, 2026-12-08)

**Verdict: feasible with limits, in single player.** The proxy keeps the records of chapters 33-99 in its own store
and answers or shields every 32-sized place in single player with whole-function hooks (the hub's entry jumps). It
writes nothing into the install or the exe. Limits:

- online stays at 1-32: the Mod Loader refuses online starts while a chapter above 32 is installed (R14);
- chapters 33+ get no custom music picks, only each stage's default music (picks: design in 11.7);
- a rare score-panel clash (11.3, I) can show "no record" for one row;
- above 32 list entries, `stage-list-99` is still needed and still untested.

Nothing found needs an exe change or a mid-function patch.

Method: code reading only, no game run. Wrexxial's generated sources were scanned
(`recomps/wrexxial/HarmonyRecomp/generated/default`) for:

- the save arrays' displacements and word indices (3255, 3319, 1127, 1470, 6011, 7006, 13020-14076 and the
  game-state forms +4120);
- compares with 31/32/33;
- `slw` masks;
- every caller of the chapter helpers.

The scripts are `ch32scan.py`, `idx2.py`, `fasm.py`, `callers.py` and `mask108.py` in the session scratchpad (not
kept). Guest addresses hold for both builds (§1.2). Host addresses aren't needed: the hub finds each host function
through the runtime's dispatcher.

Tags in this section:

- **[read]**: seen in the code;
- **[guess]**: reasoned and not checked;
- **[doc]**: taken from another research doc.

### 11.1 Facts the plan stands on

- **Stage manager:** `[0x8291D9C8]` (`lwz -9784(0x82920000)`); its +16 is the running stage's chapter, set at stage
  start by `sub_82593438` from `sub_82592710` **[read]**.
- **Save block:** game state 0x82933588 + 4120 = 0x829345A0 **[read]**. Per-chapter fields, by chapter c and
  difficulty d (0 normal, 1 hard, from game state +0xFC4 / 4036):

  | Field | Address in the save block | Reset value |
  |---|---|---|
  | high score | +13020 + 8(c−1) + 4d | −1 |
  | best time | +13276 + 8(c−1) + 4d | 600000 |
  | BGM keys | +13520 + 12c + 4slot | — |
  | BGM flags | +13913 + 3c + slot | — |
  | clear flags | +14012 + 2(c−1) + d | — |

  - The reset values are written by `sub_82224608` **[read]**.
  - For c ≥ 33, high score aliases best time of c−32 **[read]** (arithmetic).
  - Best time lands on BGM keys, then on BGM flags from about c = 81 and on clear flags from about c = 93. It never
    reaches +14080 (c = 99 hard ends at +14068) **[read]** (arithmetic).
  - The BGM keys of c land on BGM flags and clear flags, and from c = 47 on kill counts (+14080) **[read]**
    (arithmetic).
- **The save is never committed inside a stage.** The save helper refuses while +0xFC7 is set (set at 0x8247A3E8,
  cleared in `sub_8247C4E0`) **[doc]** (`behaviour_api/MOD_SAVE_DATA_DESIGN.md` §2.2). So a short in-stage
  overwrite that is put back in the same call can't reach `savedata.dat`.
- **What the proxy can hook:** whole functions only. The hub (`hub.h`) puts a 14-byte jump at the host entry, so
  direct calls are caught too, and calls the original through a trampoline, chained per feature. A hook is refused
  when the host prologue isn't on the hub's movable list. `SetFunction` alone misses direct calls (`hodproxy.cpp`,
  extended collision) **[read]**.
- **Save timing hooks already exist:** `bh_store.h` (with `roster`) hooks the game's save request `8259E7B8`, its
  write `8259CC08`, its load `8259CF98` and the title `8247FE00` **[read]**. The chapter store can follow the same
  points.

### 11.2 Every 32-sized place

Each entry gives the function, what breaks at 33+, and how the proxy handles it. "SP" means single player.

**A. `sub_822251E0(save, ch, hard, table)`: "chapter cleared".**

- `(ch−1) ≥ 32` returns 0. Otherwise it reads `table[ch−1][hard]` (the lobby flags) or save +14012 **[read]**.
- Callers: `sub_82225238`, `sub_824033C8`, `sub_82404698`, `sub_8240FDA8`, `sub_82410388`, `sub_82414380`,
  `sub_8247CB18` **[read]**. Most pass ch 6.
- **33+:** always "not cleared". No crash.
- **Proxy:** hook it. For ch > 32 answer from the store; otherwise pass through.
- **Risk:** a leaf of about 20 instructions whose host code may start with a compare and a jump. The hub may refuse
  to move that prologue **[guess]**. Fallback: a consume-only hook kind needs no trampoline, since the handler
  re-implements the leaf exactly (a reviewed hub change), or hook the callers.

**B. `sub_82225238(save, ch, hard, table)`: "chapter unlocked". This is C1, and the reason 33+ is never listed.**

- `(ch−1) ≥ 32` gives "locked" **[read]**.
- Chapters 1-6 follow the chain: ch 1 normal is open, ch n needs n−1 cleared, and ch 1 hard needs chapter 6
  cleared on normal. For ch > 6:
  - with a table, it reads `table[ch−1]`;
  - without one, normal is unlocked and hard needs chapter 6 cleared on normal **[read]**.
- Callers: the list builder `sub_82415AF8` and `sub_824033C8`, `sub_824043D8`, `sub_824055B8`, `sub_82410388`
  **[read]**.
- **Proxy:** hook it. For ch > 32, apply the same ch > 6 rule without the table. The hard test calls A for chapter 6.
  Same prologue risk as A.

**C. `sub_822252D0(save)`: the packed unlock mask u64, 32 bits per difficulty (C2).**

- Its loop stops at chapter 32 **[read]**.
- Callers: `sub_8240FA38`, `sub_8240FDA8`, `sub_82410AF8` (lobby messages), and `sub_82479998` at 0x8247B23C. That
  last call stores the mask into a lobby player record (`std r29,16`) **[read]**.
- **33+:** missing from the mask. Online only **[guess]**: every reader found is lobby code.
- **Proxy:** none. Online gate.

**D. Lobby flag table: 32 pointers at lobby object (`[game state +19228]`) +72..+199 (C3).**

- Filled by `sub_8240A058` and `sub_8240B550`, both bounded at 32 **[read]**.
- Read through A and B when a table is passed.
- The lobby stepping in `sub_824073A0` (0x824075DC-0x8240760C) and `sub_8240B700` walks from the lobby's chapter
  byte (+2356) with no bound **[read]**.
- The clear write in `sub_82479998` also writes the table, bounded (E) **[read]**.
- **33+ online:** a read past +199, then a bad pointer: crash **[doc]**.
- **SP:** these pages are believed not to run **[guess]**. The first live check must show it.
- **Proxy:** no fix (inline loops). Online gate. In dev builds, a log-only counter on `sub_824073A0` and
  `sub_8240B700`.

**E. `sub_82479998`, the stage task's state machine (C5).**

A switch on task +32, states 0-22 (jump table) **[read]**. Three writes matter:

- **State 12, clear flag** (0x8247B01C): bounded, so it is skipped for 33+ **[read]**. 33+ is never marked cleared.
- **State 18, records:**
  - best time at 0x8247B6C0, `stwx` with no bound, only when the result +148 = 1;
  - high score at 0x8247B714, no bound, for results 1, −1, −2 or −4.
  - Both run only when game state +4040 = 0 and +4024 ≠ 2. The time is capped at 599999.
  - The task then goes to state 20 **[read]**.
- **33+:** these writes corrupt best times of c−32, BGM keys, BGM flags, clear flags and kill counts in the save.

**Proxy:** hook it (or its only caller, `sub_82479620`) **[read]**. When the stage manager's chapter c > 32 and task
+32 = 18 at entry:

1. Save the 16 bytes of c's two high-score and two best-time slots.
2. Write c's stored records into them: high score from the store or −1; best time from the store or 600000.
3. Call the original. The game's own compares and gates then decide.
4. Read the slots: a changed slot is a new record for the store.
5. Put the 16 bytes back.

The same frame records "cleared(c, d)" when result +148 = 1 and the gates above hold. State 12's own write never
fires for 33+.

- **Risk:**
  - in that one frame, other code reading the borrowed slots sees the record values. Nothing found reads them in
    state 18 **[guess]**;
  - the slots of c ≥ 81 lie on BGM flags and clear flags of chapters 1-32. The restore would undo a write to those
    bytes made in the same call. State 18 writes neither: clear flags are written in state 12 **[read]**.
- The 1-call window never meets a save commit (11.1).

**F. `sub_82593438`, stage start (C6, music part).**

- It reads the 3 BGM keys at save +13520 + 12c with no bound. A key of 0 means the stage definition's default cue
  **[read]**.
- Its only caller is `sub_82479998` **[read]**.
- **33+:** other save bytes are taken as cue ids, giving garbage music.
- It works only while stage manager +12 = −1. It then sets +12 to its argument (a list position; 0 when game state
  +4024 = 2) and +16 = `sub_82592710(position)` **[read]**.
- **Proxy:** hook it. Before the call, find c the same way through the hub's `call()` of `sub_82592710`. For
  c > 32, save the 12 bytes, write zeros, call, then put them back. The stage gets its default music.
- **Risk:** small. Besides that lookup it calls only the BGM lookup `sub_825992C0`, the music start `sub_82599E00`
  and a memset **[read]**.

**G. BGM picks menu (`sub_823EF8F0`, `sub_823F0158`, `sub_823F27A8`, `sub_823F1AE0`, `sub_823F2C08`).**

- `sub_823EF8F0` runs from the chapter-select allocation `sub_82417E48`. It lists (chapter, slot) pairs only for
  cleared chapters, with bounded inline clear reads, so 33+ is never listed. It then copies 32 × 3 keys to the menu
  (+336) **[read]**.
- `sub_823F27A8` writes keys and flags with no bound, but only for listed pairs. `sub_823F2C08` compares 32 × 3
  **[read]**.
- **33+:** hidden, so safe. No custom music for 33+.
- **Proxy:** none in v1, and A must not be relied on here: these reads are inline. Custom picks for 33+ would need
  the whole menu redone: out of scope.

**H. `sub_82594168`: chapter-presence mask u32 at stage manager +0x6C (C7).**

- Built with `slw 1,(c−1)` **[read]**. For c 33-64 the bit is lost. For c ≥ 65 it aliases chapter c−64, on the
  usual `slw` semantics **[guess]**.
- The only reader found is `sub_8247CB18`, the online chapter message (its 7-bit chapter field is C7) **[read]**.
- **Proxy:** none. Online gate.

**I. `sub_82415780`: the score panel on Select a Chapter (C6, panel part).**

- It shows high score and best time for up to 2 rows of the current tab's list (+888 + 16·tab: vector at +892;
  first row at +104), indexing with no bound **[read]**.
- High score < 0 shows a fixed string; best time ≥ 600000 takes another branch **[read]**, probably "no record"
  **[guess]**.
- Callers: `sub_82414380` and `sub_82414908` **[read]**.
- **33+:** other save data shown as scores.
- **Proxy:** hook it. Before the call, for each visible row with c > 32, save its 16 bytes and write the stored
  records (or −1 / 600000). Call, then put them back.
- **Clash:** high score of c+32 is best time of c. If a visible row needs a slot that another visible row reads as
  its own, the lower chapter wins and the other row shows "no record" **[read]** (arithmetic). This only happens
  when chapters c and c+32 are adjacent in the list.

**J. Fields that are fine to 99** **[read]**:

- last chapter u8 at save +14076 (boot resume `sub_822244B0`, stored by `sub_82414908` and `sub_82414380`);
- selected list position u8 at +0xFC3 (S5);
- the 32-capacity reservation in `sub_82415AF8` (S3).

**K. List entries (S1) and map previews (S4).**

- The chapter number doesn't count against S1: 33+ needs `stage-list-99` only when the whole list (base 6 + official
  DLC + mods) passes 32.
- `stage-list-99` has not been built yet (C-loader-stage-list-99 is research only).
- Its Wrexxial sites in §7.2 are for v0.3.1 and must be found again on v0.6.0.
- It changes only host-code immediates, so the proxy could apply it at boot as the hub applies its jumps.

**L. Our tools: hard 32s that mix up "chapter number" and "stage count".**

| Tool | Limit |
|---|---|
| `tools/modloader/modloader.py` | `MAX_STAGES = 32` is used both as the slot count and as the top chapter number (`RESERVED < ch <= MAX_STAGES`, lines ~1965 and ~2117) |
| `tools/hodlib/build_package.py` | `MAX_STAGES = 32` |
| `tools/hodlib/savemusic.py` | `MAX_CHAPTER = 32`: correct, picks stay at 1-32 (G) |
| `tools/dev_unlock_lib.py`, `tools/play_chapter.py` | `1 <= chapter <= 32` |
| `chapterpack` | packages 1..31 (§3.4) |

Any tool that shows records must also read the proxy's store for 33+ **[read]** (grep).

**M. Outside the save** **[doc]**:

- online DLC masks (P7);
- text banks for packages 64-99 (P5).

These are unchanged by this plan.

### 11.3 Step plan (single player first)

1. **Static (no game):**
   - fingerprint the hook targets on Wrexxial v0.6.0, as the hub's kSpecs need: A, B, E (`sub_82479998` or
     `sub_82479620`), F and I;
   - check that the hub accepts each prologue. If A or B is refused, add a reviewed consume-only hook kind to the
     hub (Opus design item: shared helper).
2. **Tools:** split "top chapter number" (99) from "stage count" (32) in the Mod Loader, `build_package`,
   `play_chapter` and `dev_unlock_lib`. Keep `savemusic` at 32. While no `stage-list-99` exists, the Mod Loader
   refuses to start online when any installed chapter is above 32, and refuses more than 32 list entries (as
   today).
3. **Proxy feature** (a hub feature, for example `chapters`, named in `HOD_FEATURES` by the Mod Loader only when a
   chapter above 32 is installed; generic, nothing mod-specific):
   - hooks A, B, E, F and I as in 11.2;
   - the store follows the game's save request, write, load and title points (as `bh_store`), with a save-identity
     guard (as `MOD_SAVE_DATA_DESIGN` §1.4);
   - one log line per hook and per record taken;
   - offline unit tests of the save-write-call-restore logic on scratch memory (harness), as collision's
     self-check does.
4. **First live check** (below) through a Game-sense autoplay kit on a custom test level installed as chapter 33,
   with at most 32 list entries.
5. Then `stage-list-99` (proxy boot patch or Mod Loader `.hodpatch`, sites found again on v0.6.0) and
   C-loader-stage-list-99, then more than 32 list entries.
6. Online (R14) stays out: it needs code in the lobby loops and the message formats.

### 11.4 What the first live check must show

- `hodproxy.log`: the feature on and every hook in place. A "game code" line saying Wrexxial v0.6.0 TU2.
- Select a Chapter lists chapter 33 on normal at once. On hard it shows only once chapter 6 normal is cleared (B).
- Playing and clearing 33:
  - the store gets cleared(33, d), a best time and a high score;
  - dumps of the save block (0x829345A0, 15,104 bytes) taken before the stage and after the results are equal in
    +13020..+15103, apart from changes the game makes for chapters 1-32 (none in this test);
  - the counter for D's lobby functions stays 0.
- The stage plays its default music, with no garbage cue in the log.
- Reopening Select a Chapter shows 33's record in the score panel. A row with no record shows the same empty
  display as a fresh chapter 1-32.
- After a menu save, a quit and a restart, the record is still there. A save that was never committed leaves the
  store unchanged.
- With the feature off (no chapter above 32 installed), the save block and log are as on a stock start.

### 11.5 The user's decisions (decided 2026-12-08: §11.6)

1. **Where the store lives.**
   - The task's proposal: "beside the tools".
   - The user's 2026-11-30 decision for mod stores: next to the game save (`MOD_SAVE_DATA_DESIGN` §1.2). Records
     then follow the save across several HoD Tools installs.
   - Recommended: the same place, `<content root>\hodmods\_chapters\<XUID>\chapters.json`. That is outside the
     install, but not beside the tools.
2. **Music for 33+:** default music only (v1), or a later task for custom picks.
3. **Online:** the Mod Loader refuses online starts while a chapter above 32 is installed (recommended), or online
   simply hides 33+ (it can't: D crashes).

### 11.6 Decided, and steps 1-3 (2026-12-08, Reserve 188)

**Decisions** (Main coordinator 25, by the user's "use Opus medium to make decisions"):

1. The store lives beside the game save, as mod stores do (user decision 2026-11-30):
   `<content root>\hodmods\_chapters\<XUID>\chapters.json`. Outside the install, never beside the tools.
2. Chapters 33+ play each stage's default music for now. Custom picks for 33+ are `T-proxy-chapters-33-music` (idea).
3. The Mod Loader refuses online while any chapter above 32 is installed (the lobby code crashes on them).

**Step 1, fingerprints (Wrexxial v0.6.0, offline).** Every hook target's host prologue is on the hub's movable list,
so no new hook kind was needed **[read]**:

| Function | Host size | FNV-1a 64 | Prologue |
|---|---|---|---|
| A `sub_822251E0` | 0x130 | 0x1579985AB6252163 | push x3, mov, lea, mov (15 bytes) |
| B `sub_82225238` | 0x1E0 | 0x0B024291DDEFD235 | mov, lea, mov, cmp eax,imm8 (15 bytes) |
| E `sub_82479998` | 0xB210 | 0x57DEC369C96F9A07 | push x8 (already hooked by boss-rules) |
| F `sub_82593438` | 0x8A0 | 0x522F591CE75E277D | push x3, sub, mov x2, mov ebx,imm32 |
| I `sub_82415780` | 0xB00 | 0x8BFDDC7664563AA3 | push x8 |
| D `sub_824073A0` | 0x1500 | 0x0DE40BEA93ACB15D | push x8 |
| D `sub_8240B700` | 0x26F0 | 0xE28DC1633F940735 | push x3, sub, mov x3 |

`hubmasks.h` was made again (`gen_hubmasks.py`: 117 functions). Facts read while writing the hooks **[read]**:

- A returns r3 = (flag byte != 0); `hard` counts as 1 for any nonzero low byte.
- B above 6 with no table: normal 1; hard calls A(save, 6, 0, 0).
- E state 18 runs in one call (`loc_8247B45C` to state 20). Its chapter is r28 = stage manager +16.
- F's list position is r3, or 0 when game state +4024 = 2. Its chapter is `sub_82592710(position)`, the manager's vector
  at +204/+208. The keys are read at save +13520 + 12c (slots 0-2).
- I takes r3 = the screen and r4 = the first row. Its tab is +96 and its rows are 8-byte entries of the vector at
  +892/+896 + 16·tab (the chapter is the first word). Its difficulty is the tab (0/1), else game state +4036.
- Game state is fixed at 0x82933588 (`sub_82223348`).

**Step 2, tools.**

- `modloader.py` keeps `MAX_STAGES = 32` as the stage count and adds `TOP_CHAPTER = 99`. `top_chapter()` is 99 only
  when the placed proxy carries `hodchapters 1` (`hodmods.Mods.chapters_ready`).
- Install and the plan take chapters 12-99 (32 stays the editor's).
- Start, when a chapter above 32 is installed:
  - it writes `hodmods\chapters.keep` (the proxy stays placed);
  - it refuses without the feature;
  - it names `chapters` in `HOD_FEATURES`.
- The Online panel's host, join, launch and guest are refused while one is installed (`online_chapters_check`).
- The page lists 33-99 only when used.
- `play_chapter.py` writes no clear flags for 33+. Hard opens chapter 6 on normal, and that is put back after.
- Unchanged:
  - `savemusic.py` (32, and it already skips 33+);
  - `dev_unlock_lib.py` (its checks are the save arrays' 1-32);
  - `build_package.py` (its 32 is the stage count).
- Test: `tools/modloader/test_chapters_over_32.py`.

**Step 3, the proxy feature** `chapters` (`tools/hodproxy/chapters.h`, rows in `features.h` with the behaviour
engine):

- A, B, E, F and I as in 11.2, and the lobby pair as a watched part (`lobby-watch`: one warning line if it runs).
- The store follows the save's request, write, load and title points (orders 56).
- A new game save sets the old folder aside (`.old-<date>`). An unreadable file is set aside (`.bad-<date>`), never
  overwritten.
- Test: `tools/hodlib/test_chapters_proxy.py`. It builds `tools/hodproxy/test_chapters.cpp` (stand-ins of the game's
  record code on fake guest memory, 41 checks) and checks the rows against `hubmasks.h`. A full proxy build with the
  feature compiled (scratch output, not `tools/bin`).

**Limits found while writing it** **[guess]**:

- The results screen may compare against the save's own slots before state 18, so a "new record" banner for 33+ can
  be wrong (display only).
- A run where the stage manager is gone at state 18 is passed to the game as it is (r28 is then a stale value: rare).

**Step 4** is `C-proxy-chapters-33-first` (the expects of 11.4), sent to the Game test coordinator. **Step 5**
(`stage-list-99`) waits for it.

### 11.7 Music for chapters 33-99 (design, T-proxy-chapters-33-music, 2026-12-08, Reserve 224)

**Status:** built offline 2026-12-08 (Reserve 224). The work was the static read below, hook F with `music.json`
(harness: `test_chapters_proxy.py`), the Mod Loader's Music box and the live check `C-proxy-chapters-33-music`. The
in-game music menu stays 1-32.

**Step 1 result (static read, Wrexxial v0.6.0, `harmonyrecomp_recomp.33.cpp`)** **[read]**. This settles facts 1-2
below.

- **Bytes F reads.** F reads only the 3 keys, at +13520 / +13524 / +13528 + 12c, and no flag byte. It does so only
  while stage manager +12 = −1.
  - It finds the stage definition whose +0 is the chapter. Each key of 0 becomes `sub_825992C0` of the definition's
    name at +36 (stage), +64 (boss) or +92 (extra).
  - With a music manager `[0x8291D9D0]`, it calls `sub_82599E00(stage, boss, extra, def+28, def+32)`. That call
    stores BGM-table indices at manager +40 / +44 / +48.
- **No later read of the save.** The boss and extra switches (`sub_82599F08`, `sub_825994D0`) read those indices,
  never the save. So restoring the 12 bytes after the call loses nothing.
- **Only one other reader.** The keys and flags are also read by `sub_823F27A8`, the music menu (G), not stage code.
- **A key not in the BGM table plays nothing.** `sub_82599228` answers −1, so there is no stage-default fallback;
  only a key of 0 gets one. If the extra slot is missing it takes the boss index.
- **The lookup is safe to call from the hook.** `sub_82599228(r3 = key)` is a pure lookup in the manager's map
  (+24), which is filled at boot (`sub_82592A28` → `sub_82599A20`). It answers −1 when the key is absent or there is
  no manager.
- **Missing-cue rule.** Because of the above, the proxy looks up each picked key just before calling the original and
  writes 0 (the level's own music) for a cue the game lacks, with one log line. The Mod Loader warns and saves.

**How a chapter 1-32 gets its music.** There are two layers **[read]** (`savemusic.py`, 11.2 F, G):

1. **The level's own music.** Each stage definition names 3 cues: `bgm` (slot 0, stage), `bgm_boss` (slot 1) and
   `bgm_extra` (slot 2). Each one is a track name: a shipped `BGM_x_y`, a music pack's cue (`bgmNN_def.dat`,
   MUSIC_PACKS §1) or the level's own `BGM_U_` bank.
2. **Picks.** The save keeps 3 cue keys per chapter at +13520 + 12c + 4·slot. A key is the FNV-1 32-bit hash of a
   cue name, and 0 means none. `sub_82593438` (F) reads them at stage start. A key of 0 takes layer 1. A non-zero key
   plays that cue as long as a track of that name is in the game. The keys are written by the BGM picks menu
   (G: `sub_823F27A8`), or first filled with the stage's own cues.

**Chapters 33+ today.** Layer 1 already works: hook F gives F zeros for 33-99, so the level's own cues play. That
should cover stage, boss and extra (boss and extra depend on fact 1 below), and includes music-pack cues (`build_package` records them; the Mod Loader warns when a
pack is missing). So a 33+ chapter already has "its own music" whenever its level names it. Only layer 2, the picks,
is missing. This section is about picks. *Live check:* C-proxy-chapters-33-first shows layer 1 for slot 0; the boss
and extra slots on 33+ still need checking.

**Picks: options weighed.**

- **(a) The in-game menu for 33+:** rejected. G's reads are inline: it lists pairs through bounded clear-flag reads
  and copies 32 × 3 keys to menu +336. `sub_823F2C08` compares 32 × 3. Listing 33+ would need the menu redone, or
  mid-function patches, which the hub can't do (11.1).
- **(b) Picks set in the Mod Loader, kept in a file the proxy reads, and fed to F instead of zeros:** chosen. This is
  one line of behaviour change in `chapters.h` `stage_start` (today it writes 0, then puts the bytes back). It is
  generic: the proxy hashes whatever cue names the file holds and knows no mod.

**The design (b).**

- **File.** `<content root>\hodmods\_chapters\music.json`, beside the records store (outside the install, 11.6 item
  1). Only the Mod Loader writes it, and only while the game is not running. The proxy only reads it, so there is
  never a second writer of `chapters.json`.

  ```json
  { "format": 1, "chapters": { "33": { "stage": "BGM_3_1", "boss": "", "extra": "" } } }
  ```

  - Values are cue names; an empty or missing value means the level's own music (key 0).
  - Names are kept, not keys, so the file stays readable and the Mod Loader can check them against installed tracks.
  - The proxy reads it at each title (8247FE00) and at the first stage start of 33+ if no title came first. Picks
    change only while the game is off, so this is enough.
- **Proxy (hook F).** For c in 33-99:
  1. Look up each non-zero pick with `sub_82599228`; one that answers −1 becomes 0.
  2. Write `fnv1(stage), fnv1(boss), fnv1(extra)` into the 12 bytes, call F, and put them back.

  The existing borrow lock and restore stay. Log one line: chapter and three cue names, or "the level's own music".
  - A name the Mod Loader could not have written (1-31 of `A-Z a-z 0-9 _ - .`) is dropped. Cue names are `char[32]`
    in `bgmNN_def.dat`.
  - A file that can't be read gives no picks, with one log line.
  - Flags (+13913) are not touched: F reads only the keys **[read]** (Step 1 result).
- **Mod Loader.** In the chapter row's details, show a "Music" box for an installed chapter above 32. It has 3
  drop-downs (stage, boss, extra). Each lists "Level's own music" first, then the installed tracks:
  - shipped `BGM_*` cues;
  - every installed pack's cues (`musicpack.installed_tracks`, as the editor lists them);
  - the player's own `BGM_U_` tracks.

  On save it writes `music.json` (atomic replace, as the store). On every install or uninstall it drops picks for
  chapters no longer installed. It warns (does not refuse) when a pick names a cue no installed package has.
  `savemusic.py` stays at 32. This file is the 33+ counterpart of `refresh()`: the loader owns the 33+ picks, so a
  level's changed music can't be shadowed by an old saved key.
- **Music packs.** No change. A pack names tracks by cue, and a pick names a cue. Uninstalling the pack only makes
  that pick fall back (next point).

**Limits.**

- Picks for 33+ are set only in the Mod Loader, never in the game's menu (option a).
- Picks are shared by every profile under that content root; 1-32 picks are per save. A per-XUID file
  (`_chapters\<XUID>\music.json`, chosen as the store chooses its profile) is a later option if two players share
  one install.
- Single player only: online stays refused while a chapter above 32 is installed (11.6 item 3).
- A picked cue that is not in the game would play nothing (step 1). The proxy turns it into the level's own music
  (Step 1 result, above); *live check:* C-proxy-chapters-33-music case M.
- The row's done-when, "keeps a picked track across a save and restart", is expected to hold, because the pick is in
  a loader file, not the save. Step 4 checks it.

**Facts.**

1. **[read] F's result sits in the music manager; nothing re-reads the save** (Step 1 result).
2. **[read] A missing cue plays nothing; the proxy turns it into key 0** (Step 1 result). *Live:* case M.
3. **[guess] The pick hashes the same as the game's key:** FNV-1 over the ASCII name, exact case (`savemusic.cue_key`,
   checked on 1-32 picks). *Live:* a pick of a shipped cue plays it.

**Build plan** (steps 1-3 done offline 2026-12-08; step 4 queued).

1. **Static:** done (Step 1 result).
2. **Proxy (`chapters.h`):** done. Harness checks in `test_chapters.cpp`:
   - picks written for the call and put back after;
   - a missing cue gives 0, and r3 survives the lookups;
   - no music manager means no lookup;
   - a bad name is dropped;
   - an unreadable file or no file gives no picks.
3. **Mod Loader:** done. The Music box, `hodlib/chaptermusic.py` (write, prune, set aside a bad file), the
   missing-cue warning, and tests.
4. **Live check** `C-proxy-chapters-33-music`: a Game-sense autoplay kit on a chapter 33 custom test level whose own
   stage music is cue A. Expects:
   - **case A** (boot): the proxy log has the feature on and a `music.json read` line;
   - **case P** (picks): a pick of shipped cue B for stage and C for boss. The log line names B and C. The music
     manager's stage index (`[0x8291D9D0]` +40) equals B's table index (and +44 C's); the save block +13520.. is
     unchanged after the stage;
   - **case M** (missing cue): a stage pick of a cue no package has. The log says "is not in the game: the level's own
     music", and +40 is A's index, not −1.
5. **Missing-cue rule:** set from the static read (the proxy falls back, the Mod Loader warns). Case M confirms it.

### 11.8 Online forms ask A and B with no table (2026-12-09, Reserve 242; GTC 3 batch 3 sl99 LN)

The F2 fix (49cea61f) gave the game's own answer to A/B calls *with* the lobby table (r6 != 0). The live check showed
the host's Create Team Chapter field still stepping onto chapter 33: its loop calls B with r6 = 0, which the proxy took
for single player. Every B call site, read from the generated code (page numbers from the page factory sub_82417E48):

| Caller | Return address | Calls | Class |
|---|---|---|---|
| sub_82415AF8 (Select a Chapter list builder) | 0x82415CCC | B, r6 = table or 0 | single player (no table) and lobby list (table) |
| sub_824033C8 (Create Team, page 7 set-up; writes lobby +2353) | 0x824034CC | B, r6 = 0 | online, confirmed |
| sub_824043D8 (Create Team Chapter stepping, from sub_82403560) | 0x82404438 | B, r6 = 0 | online, confirmed |
| sub_824055B8 (page 6 input sub_824047A0; writes the session's chapter) | 0x8240561C | B, r6 = 0 | online, confirmed; which screen suspected (a search/filter form) |
| sub_82410388 (lobby/session search, under sub_8240FDA8) | 0x8241060C, 0x824107F4 | B, r6 = 0 | online, confirmed; which screen suspected |

Every A call outside B passes chapter 6 (`li r4,6`), so A meets 33+ only through the list builder.
**Proxy (chapters.h `kOnlineLr`):** A and B called from the five online return addresses run the game's own code (0
above 32), with one log line per address the first time it asks about 33+ ("chapters: an online form asked for
chapter N (return address X)"). Single player (0x82415CCC, no table) is unchanged. The suspected screens are told apart
live by those log lines (kit sl99 LN logs every address that asked).
