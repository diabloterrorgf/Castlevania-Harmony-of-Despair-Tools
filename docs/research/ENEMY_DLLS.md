# How DLC enemies are made (enemy DLLs)

Static reading of the TU2 `default.xex` and of the DLC enemy DLLs, through the per-instruction comments in
`external/Harmony-of-Despair/generated/*` and the decrypted DLL images (xexdump). Main example: Origins' bat
(`DLL_FCbat`). Nothing here was run in the game. Addresses are guest addresses.

## 1. What one DLC enemy is

| Piece | Where (Lord of Flies / Origins) | What it holds |
| --- | --- | --- |
| Stats record | `data\enemy\EnemyParamNN.dat`, record named `DLL_<name>` | HP, attack, defence, drops, bestiary number |
| Code | `dll\enemy\DLL_<name>.dll` | an XEX2 DLL, image base fixed per DLL |
| Projectiles / soul attacks | `dll\shot\dllshot*.dll` | more XEX2 DLLs, made the same way |
| Sprites | `data\enemy\DLL_<name>\` (`p_*.opd`, `f_*.csr`, `c_*.col`, `.dds`) | named inside the DLL, e.g. `data/enemy/DLL_FCbat/p_FCbat.opd`; Origins also shares `DLL_FCcommon/p_FCcommon.opd` |
| Bestiary portrait | `data\enemy\dictionary\enemy_NNN.dds` | |
| Voice | `data\sound\VXJ_ENEMY_*.xsb/.xwb` | |

The developers' PDB path left in the DLL shows their layout: `...\dcHD\Alucard\dllEnemy\dllFCbat\xenon\Master\DLL_FCbat.pdb`.

## 2. How the game creates one

1. `sub_8224CA78` takes the enemy's name. If it does not start with `DLL_`, the name is looked up in the exe's own
   class table (every base-game enemy).
2. For a `DLL_` name it finds the package that owns that EnemyParam record (`sub_8259B9C0` gives the package's
   drive) and builds `<drive>:\dll\enemy\<name>.dll`.
3. `sub_82250B78` is the constructor of a stand-in enemy object in the exe:
   - it loads the DLL (`XexLoadImage`, `sub_826565F0`);
   - it takes export ordinal 1 (`sub_82656568`), the DLL's only export;
   - it calls it with two exe functions, `0x82441500` (allocate) and `0x8245BE70` (free). The export returns the
     enemy object.
4. The stand-in then hands the object the game services it needs, through about 12 setter calls:

   | Setter | Exe function passed in |
   | --- | --- |
   | vt+108, +112, +116 | `0x825C0818`, `0x825C08C8`, `0x825C0958` |
   | vt+432, +436 | `0x823C2148`, `0x823C2178` |
   | vt+440, +444, +448, +452 | `0x8225B080`, `0x8225B0C8`, `0x8225B110`, `0x8225B150` |
   | vt+1164, +1168 | `0x8225ABA0`, `0x8225AE50` |

   It also reads vt+48 into stand-in+236 (the boss flag) and calls vt+44, +120, +164 to set the object up. From
   then on the stand-in passes the game's calls through to the DLL's object.

   What each passed-in function does is not traced yet.

## 3. Inside an enemy DLL

- **Imports:** only `xboxkrnl.exe`. Everything from the game arrives as function pointers (above).
- **Export 1** (`DLL_FCbat`: `sub_883113F0`):
  - stores the allocate/free pointers in globals (`0x883314A4`, `0x883314A8`);
  - allocates a 17,644-byte object;
  - runs the shared base-class constructor (`sub_883123F8`);
  - sets the bat's vtables (`0x88331D90`, and `0x88331D84` at +56) and clears the bat's own fields (+17600 to
    +17640);
  - returns the object.
- **Code size:** the bat has 753 functions. 631 of its 644 recompiled function bodies are identical in the zombie
  DLL. Each DLL carries its own copy of a shared enemy base library (movement, collision, sprites, damage, CRT),
  and the enemy itself is about a dozen functions: its vtable overrides, i.e. its AI and attacks.
- **Load address:** each DLL is built for a fixed image base.
  - Regular DLC enemies have their own 512 KB slots, 0x88080000 to 0x89300000.
  - The four DLC bosses (`DLL_FcDracula`, `DLL_PsBeel`, `DLL_Region`, `DLL_Ryukotsu`) all use 0x8BF00000, so only
    one of them can be in a stage.

So "the same way they do it" means: write a class deriving from the base enemy library, override its virtual
methods, link it together with that library into an XEX2 DLL at a free image base, export one factory, and ship it
with an EnemyParam record and sprites in a DLC package.

## 4. What HarmonyRecomp does with an enemy DLL

- Every game DLL is recompiled ahead of time.
  - The manifest (`harmonyrecomp_manifest.toml`) lists each one by guest path, e.g. `dll/enemy/DLL_FCbat.dll`.
  - The build turns each one into a host library next to the exe, e.g. `harmonyrecomp_DLL_FCbat.dll`.
- The exe has a built-in table, `RegisterRecompiledModules` (`generated/default/module_registry.cpp`), that maps a
  guest path to its host library.
- When the game loads a DLL, the runtime looks it up by guest path only. The package drive is dropped.
  - A path in the table gets that host library's code, whatever bytes the guest file holds.
  - A path not in the table loads as data with no code. The first call into it reaches `InvalidFunctionTrap`: there
    is no interpreter (`rexglue-sdk/src/system/function_dispatcher.cpp`).

Consequences:
- A new enemy DLL (new name, new code) cannot run on our HarmonyRecomp build without rebuilding the runtime with it:
  a manifest entry, a new host library, and a new entry in the exe's table.
- Shipping a changed DLL under an existing name does not work either: the runtime keeps running the original code
  recompiled for that name.
- The DLL itself, as the developers made it, would work on hardware or an emulator that runs PPC code directly.

## 5. New enemy types without new code (the editor's custom enemies)

What a content package can do with data alone, found statically and then checked in the game (Dojutsu's build,
2026-11-11). The editor's custom enemies (`tools/hodlib/customenemies.py`) are built on it.

### 5.1 How the game finds a type, its stats and its files

- **Name hash.** Every table is keyed by `sub_825BFF28`, FNV-1 over the name's bytes (offset `0x811C9DC5`, prime
  `0x01000193`; `h = h * p ^ byte`). Case matters.
- **The tables**, on the enemy manager (`sub_8224D090` fills the record maps; see §7.3 for `+36`):
  - `+36` hash → class factory. Filled once at boot by `sub_8224BA98`, for the base game's 56 classes only.
  - `+44` record index → record.
  - `+56` hash → record index.
  - `+92` hash → package number. This is the package a `DLL_` name's DLL and sprites come from.
  - `+104` record index → portrait path, for records whose `+0x4C` is set.
  - All of them are `std::map`-style inserts, so the first package to bring a name keeps it.
- **Record indices.** The base game's file gives 0-52. Package N's `EnemyParamNN.dat` gives
  `56 + (N − 1) × 10 + position`. Portraits are `<drive>:data/enemy/dictionary/enemy_<index>.dds`.
  - The record's own `+0` is a different number: a dense enemy id. It equals the index for One Who is Many, Lord of
    Flies and Origins (66-108), but Legend of Fuma's records hold 109-119 while their index (and portrait files) is
    116-126, and the Pyramid pack's base-game classes hold 49 and 24.
  - Custom enemies keep the base's `+0`: nothing found reads it, and a value past the official ones could overrun a
    table sized for them. Their portraits are named by their index, as the loader asks for them.
- **Monster Compendium** (`sub_823F7178` builds the list, `sub_823F82A0` draws a page):
  - The list holds every record index from 0 to the highest one loaded (manager+656) whose record has `+0x4C` set,
    in index order, so a custom enemy is listed after the official ones.
  - An entry shows its name when `kills[index]` is not 0 (save 0x82933588 + 4120 + 14080 + 4 × index).
  - The name and text come from group 9/10 entry `+0x2A` of the text bank of the package that owns the index.
  - `+0x4E` is only the printed "No. %d"; no other code reads it. Custom enemies get 93 and up.
- **Kill counts** are incremented on death (`sub_82247990`, `sub_82285218`) at the index found from the record's
  name (`sub_8224B910`), so a custom enemy counts for itself.
- **Kill counts.** They are kept per index in `u32[256]` at save+14080 (indices 0-255: packages up to 20). Both
  increments check the index first (`cmplwi r3,0x100; bge` at 0x82247BBC and 0x822852FC), so a death above 255 counts
  nothing and writes nothing. The Compendium list (0x823F7228) and page (0x823F8404) check it too and read 0 kills,
  so an entry above 255 always shows as never defeated (placeholders for the name, stats and kill count). The list
  keeps the index as a byte (`stb r28,4`), but the wrapped value only picks the name's text bank, which that
  never-defeated page does not use. Record lookup (`sub_8224D008`) is a `std::map` by index with no cap, so stats,
  drops and the "No." work at any index (package 99's last is 1045).
- **Indices the official DLC use:** 56-57, 66-69, 76-79, 86-108 (Origins has 23 records, so it reaches into
  packages 5 and 6) and 116-126 (Legend of Fuma has 11, so it takes package 8's first index). That leaves packages
  9, 10 and 17-99 for new records (17-20 and 9-10 first: they keep kill counts); 11-16 are the character packs'
  numbers.
- **The class.**
  - A name that *contains* `DLL_` (a search, not a prefix test) loads `<drive of +92>:\dll\enemy\<name>.dll` (§2).
  - Any other name must be in the exe's `+36` table.
  - So a new name gets a class only through a DLL.
- **The runtime.** HarmonyRecomp looks a DLL up by `NormalizeGuestPath`: device dropped, `.`/`..` resolved,
  lower-cased (`rexglue-sdk/src/system/guest_path.cpp`; the Wrexxial SDK is the same). `DLL_FcZombi.dll` from any
  package therefore runs the recompiled code of `dll/enemy/dll_fczombi.dll`, while the game hashes `DLL_FcZombi` as a
  name of its own. Its stats come from its own record.
- **Sprites.** They come from the drive the shared module was first loaded from in that stage:
  - With Origins' zombie loaded first, the variant drew from `DLC13` (Origins).
  - With only variants in the stage, it drew from our package's drive (`DLC01`), recoloured.
  - So one stage has one look per DLL.
  - **Wrexxial v0.6.0 (2026-12-13, GTC 12 run dlcspr_20261213-182052, work/gtc12/dlcspr_review.md): an original
    beside a plain variant CRASHES.** The variant's module path is on another drive (`\Device\Content\17` vs
    Origins' `\Content\11`), so the runtime does not reuse the loaded module: `LoadUserModule` decompresses the
    copy over the live one at its fixed address (0x88500000, resetting its globals to 0) before refusing the
    duplicate, and the original's init writes through a NULL parts array. The lines above (and §5.2's first item)
    are Dojutsu's, which reused the module. The HoD proxy's `dlc-module-reuse` (2026-12-13, game check owed
    C-proxy-dlc-module-reuse) points the second drive's load at the loaded module; the tools refuse such a level
    only when their proxy lacks it (B-em-dlc-stock-beside-variant). A clone works beside the original either way. Since the sprite cache is by bare name, the look is decided by the first loader of the
    file name, not of the module (see §5.4).
- **Projectiles.** The shot DLLs are registered at boot from their own package and need nothing from ours (the
  variant axe armours threw axes).
- **Bestiary text.** A DLC package's text file holds the bestiary names in group 9 and descriptions in group 10,
  indexed by the record's `+0x2A`. Origins' names start "R. The Count", "R. Zombie", …, and its zombie's `+0x2A` is 1.

### 5.2 Checked in the game

- `DLL_FCZOMBI`, with HP 74565 in our package 19's record and placed next to an original `DLL_FCzombi` (Dojutsu;
  on Wrexxial v0.6.0 this crashes, §5.1 "Sprites"):
  - The log shows the variant's DLL requested from our drive and the zombie module reused.
  - Guest memory has our record at 0x43F2736C.
  - The variant's objects carry HP 74565.0 and a pointer to that record.
- `DLL_FCZOMBI` alone, with a recoloured palette in our package: the zombies came up pink, walked and hit the player
  (15 damage).
- `DLL_FCAXE` alone: pink axe armours that throw axes.
- Kills and the compendium, with a 1-HP custom R. Skeleton ("Weak Skeleton", drop 100% High Potion):
  - It died in one hit and dropped the potion; `kills[226]` (its own index) went from 0 to 1.
  - After the player died and the game went back to the lobby (Exit Game drops unsaved progress), the Monster
    Compendium listed "Weak Skeleton" at the end: its picture, the resistance icons, score 300, 1 kill, the High
    Potion and the description "Made of chalk.".
- With the skeleton recoloured (hue +120°): the compendium showed the recoloured picture with its transparency,
  numbered "No. 123" (package 18), next to "No. 124".
- A custom Origins Dracula: its DLL asked for `<our drive>:\data\sound\VX_ENEMY_FC_DRACULA.xsb/.xwb`. Only three DLLs
  load voice banks from their own package (Dracula `VX(J)_ENEMY_FC_DRACULA`, Beelzebub `VX(J)_ENEMY_BEELZEBUB`, the
  Warg `VX(J)_ENEMY_ANFAUGLIR`); finalize copies them from the player's DLC, after which the log shows no failed opens.
  With that level installed, Origins' own stage still loaded its Dracula (code, sprites, voice) from Origins, with
  no errors.
- A level made in the editor:
  - It had a custom enemy from R. Zombie with hue +120°.
  - Play installed it in package 19 as `DLL_FcZombi`.
  - The zombies came up orange next to the level's own green zombies, and hit the player.

### 5.3 Record fields (0x60 bytes)

| Offset | Field | Notes |
| --- | --- | --- |
| +0x00 | u32 enemy id | dense: base game up to 54, DLC 66-119; not the index for Fuma (kept from the base) |
| +0x04 | u32 HP | 9999 on Dracula's pet |
| +0x08 | u32 | always 0 |
| +0x0C | u32 attack | bosses 42-64 |
| +0x10 | u32 defence | 0-30 (255 once) |
| +0x14 | u32 second defence | equal to +0x10 on every DLC boss: probably magic defence (not checked) |
| +0x18 | u32 points | |
| +0x1C / +0x20 | u32 common / rare item | `type << 16 \| index` |
| +0x24 | u32 soul | |
| +0x28 | u16 | always 0 |
| +0x2A | u16 bestiary text entry | |
| +0x2C | u16 soul chance | ‰ |
| +0x2E | u16 | 0xFFFF except one record |
| +0x30 | 11 × s16 resistances | slash, strike, pierce, fire, ice, lightning, holy, dark, **curse, stone, poison** (the game tests status bits 0x2000 / 0x8000 / 0x4000 against +0x40 / +0x42 / +0x44; corrected 2026-12-13, B-em-resist-status-labels) |
| +0x46 / +0x48 | u16 common / rare chance | ‰ |
| +0x4A | u16 | 0xFFFF, 0-3: unknown |
| +0x4C | u16 | 1 = in the bestiary (has a portrait) |
| +0x4E | u16 compendium number | the printed "No.": 52-92 on the DLC, 0 when not in it; custom enemies 93 and up |
| +0x50 | char[16] name | 16 characters fill it (`DLL_FcGuillotine`) |

How the resistances read:
- The element order and sign come from the data, not from code. Origins' zombie is −50 fire and −100 holy (weak),
  +50 ice and dark. The skeleton is weak to strike and holy and resists pierce and dark. The axe armour is −100
  lightning. Dracula's pet is 100 everywhere.
- So positive means resists and 100 means immune.
- For poison, curse and stone the sign is not checked.

### 5.4 Limits and open points

- Only the 40 DLC enemy types can be a base (`DLL_FcDraPet`, `DLL_FcGuillotine` excluded). The base game's
  classes are found by the same hash as their records, so a new name cannot reach them.
- Names: case flips of the base name after `DLL_`, numbered from (package slot, n), so every installed package has
  its own. That allows 5 per base per level: `DLL_FCbat` has 5 letters, 31 patterns, 6 packages. Paths with `./` would
  allow more but were not tried.
- Kill counts and bestiary state go with the record index, so they belong to whatever level uses that package
  number: a level installed later in the same package (or Play's copy there) inherits them, and so does a new
  version of one level whose placed custom enemies changed (slots follow the order they are listed in).
- Sprites seem to be kept per path inside a package (`data/enemy/DLL_FCskl/...`) for the stage: whichever package's
  copy loads first is used for every enemy drawing from that path. In every test the custom skeleton was drawn
  from Origins' files (the log shows `DLC13:\data\enemy\DLL_FCskl\...` before ours), while custom zombies, ghosts and
  Dracula drew from ours; the save used had picked up Soma's "R. Skeleton" soul in the first test, which is the
  likely early loader. So a recolour shows only when nothing else in the stage loads those files first.
  **Confirmed and worked around 2026-12-13 (B-em-dlc-variant-colours):** the variant does build its own path: the
  stand-in's first update (0x822510C8, vtable 0x821E1960 slot +8) prefixes the package's mount (kept by the stand-in
  constructor 0x82250B78 at stand-in +0xF3B4 from the spawn 0x8224C478's +92 lookup of the placed name) to each
  sprite part whose flag (+42 of the 132-byte part entry at obj+696) is set, then the module's relative path (its
  vt+0x170), and loads it through the sprite's vt+0x34 (0x8225BF80). But the cache keys files by bare name (see
  "Per-copy sprite sets"), and the enemy's OWN shot preload wins: DLL_FCskl's init (vt+4) queues a shot request (type
  8 id 24) that the stand-in constructor drains (0x82250F78, sub_8248A690 -> registry preload sub_8248D998 ->
  sub_82486F58) before the first update, loading dllshotFCbone's `p_FCskl` / `p_FCcommon` from the official package
  (GTC 7's log: `DLC09:` = Origins in that install; then `skill\UY0a` = dllshotFCaxe's, from an FCaxe clone). So
  the "Soma's soul" reading above was wrong: variants of FCskl, PSberrigan, PSfishh, PSgaibon, PSukobach, Region and
  Ryukotsu drew stock even alone; a stock copy or a soul shot would win the same race. Fix: `customenemies.dlc_sprite_set` writes the recoloured main set under own names too,
  and the HoD proxy's `dlcopd` lines (`hodproxy/dlcspr.h`) swap the main .opd's name in the variant's own loads.
- Wrexxial's HarmonyRecomp v0.5.1 (2026-11-11): the same level installed there loaded all four variants from our
  package, and a custom skeleton's kill counted at its own index (226). Its keys differ (attack is R).
- Not checked in the game:
  - a fight with a custom DLC boss (a custom Legion loaded with its own HP, 4321, next to custom zombies and a
    spawner of custom ghosts, without a crash; it was not fought).

## 6. Enemy modules of their own: cloned DLLs and the HoD proxy (2026-11-12)

§4's limit (a new DLL name gets no code) is lifted without rebuilding the exe, with a drop-in `dxgi.dll` and a
clone of a DLC enemy DLL recompiled on its own. Checked in the game on Dojutsu's release runtime and on Wrexxial's
v0.6.0 build: a clone of R. Zombie (`DLL_K0001Zb`, image at 0x86000000) loaded as its own module next to an
original R. Zombie in one stage, drew from its own (recoloured) sprite folder, walked and hit the player.

### 6.1 How the runtime finds a module's code

- Both recomps keep the runtime in `rexruntime.dll` (Dojutsu: `rexruntimerd.dll`), which exports its C++ API by name.
- The exe fills the guest-path table by calling `rex::system::KernelState::RegisterRecompiledModule(pe, guest_path,
  host_lib)` once per module, imported by name
  (`?RegisterRecompiledModule@KernelState@system@rex@@QEAAXPEBD00@Z`) in both exes.
- `LoadUserModule` looks the guest path up (`NormalizeGuestPath`: lower case, no device), loads the XEX image, then
  `LoadLibrary`s the host library, checks `ReXModule_GetImageInfo` (image base and size must match the XEX) and
  registers its functions with `ReXModule_Register`.
- The host library name goes without its extension: Wrexxial's SDK appends `.dll`, Windows does for a name without one.
- `rexruntime.dll` imports `dxgi.dll` (only `CreateDXGIFactory1`) and `WINMM.dll`; neither exe nor runtime imports
  `dinput8.dll`.

### 6.2 The proxy (`tools/hodproxy`, built to `tools/bin/hodproxy/dxgi.dll`)

- Forwards all 20 `dxgi.dll` exports (same ordinals) to `dxgi.chain.dll` next to the exe when present (another dxgi mod
  renamed), else to the system's.
- In `DllMain` it patches the exe's import slot for `RegisterRecompiledModule`; after the exe's first registration it
  registers the modules in `<exe folder>\hodmods\modules.txt`. The list names the rexruntime build it was checked
  against (`runtime <file> <TimeDateStamp> <SizeOfImage>`); on a mismatch nothing is added. Log:
  `hodmods\hodproxy.log`.
- The tools write that list (`hodlib/enemyproxy.py` `sync`) only with modules the person let in: installing a level
  through the editor or the Mod Loader (which ask about native code first) records each module DLL's SHA-256 in
  `projects/enemymods/approved.json` (`approve_package`). A module that reached a package folder another way is
  reported and left out. A module must import from the game's own rexruntime, and its JSON records the AI engine it
  was built from (`engine`, a hash of `tools/enemyai/hodai_engine.cpp` and `hodai_vm.h`).

### 6.3 Cloning a DLC enemy DLL (`tools/hodlib/enemyclone.py`, `tools/hodxex`)

- `hodxex.exe` unpacks the retail XEX (AES-128-CBC, LZX) into the flat image. Both installs give the same image.
- The DLLs keep a `.reloc` section header, but its pages are not in the XEX. Rebasing therefore goes by what the
  image says:
  - every `lis`/`addis` whose immediate is a high half of an address inside the image;
  - every aligned word in .rdata/.pdata/.data that is an address inside the image (zombie: 386 and 1579);
  - the XEX header and the image's export table: image base, entry point, load address, export table address and
    its base field (+0x20, base >> 16), resource address, and the import thunk addresses.
- The resource blob (XDBF) overlays where the PE header still lists .edata/.idata/.XBLD/.reloc; it is left alone.
- Strings are renamed in place (same length or shorter):
  - the DLL's own name (`DLL_FCzombi`, kept at object +56). The record does not come from it: the stage placer
    and the spawner apply the record of the placed name (`sub_822C69F0` → `sub_82240538`), and kills count by
    the record's own name. The own name is read only by partner searches between enemies, so it is renamed to
    keep them apart. Each package then places the clone under its own case flip of the name
    (`customenemies.clone_game_name`), with its own record (not yet checked in the game);
  - its sprite folder (`data/enemy/DLL_FCzombi/p_FCzombi.opd`), so the clone draws from its own folder. Shared
    folders such as `DLL_FCcommon` stay.
- The clone is written as a plain XEX2 (no encryption, no compression); both loaders accept it, and no signature is
  checked.
- Recompiled with each recomp's own codegen, the clone's 640 functions are identical to the original's once
  addresses are shifted. The clone's codegen finds 30 more entry points, from resource bytes that happen to look like
  pointers into the new code range: never called, and they split no function.
- Functions reached only through data tables are not found by Dojutsu's codegen. Its project lists them per module
  (`external/Harmony-of-Despair/<module>_overrides.toml`, zombie: 0x884118C0, 0x8841E8D8). Without them, shifted to
  the clone's range, Dojutsu stopped with "Call to invalid or unregistered function at guest address 0x8601E8D8" when
  the clone attacked. Wrexxial's codegen found them itself. The builder now adds the shifted list for both.

### 6.4 Where clones live in guest memory

- Image slots of 1 MB from 0x86000000 (free in both recomps: the last shot DLL ends at 0x85700000, the first DLC
  enemy starts at 0x88080000). Each slot holds the image (up to 0x80000), the AI area (+0x80000, 64 KB; layout 2)
  and then its indirect-call table at +0xA0000, of size (code size + 0x10000) × 2.
- **64 slots since 2026-12-08** (user: "make 64 but keep the original slot addresses for the first 32";
  T-em-clone-slots-64). Slots 0-31 stay at 0x86000000-0x87F00000, so every clone, library entry and mod that names
  one keeps working. Slots 32-63 are **0x89F00000-0x8BE00000**, same 1 MB layout. Single source:
  `hodlib/enemyclone.py` `SLOTS` / `is_slot()` / `slot_index()`; the proxy's `modlines.h clone_slot_ok` and
  `bh_enemies.h enemy_slot_ok`, and the engine's `hodai_engine.cpp clone_slot`, repeat the same two runs.
  - **Why there** (checked, not guessed). The Wrexxial v0.6.0 build (all 117 `generated/*/harmonyrecomp_init.h`,
    `REX_FUNC_TABLE_BASE` from `build.ninja`) leaves these gaps in the 0x80000000 heap:
    - 0x85700000-0x86000000 is the player-module pool (seats 13-15) plus 3 MB;
    - 0x89380000-0x8BF00000 holds no image, code range or table: 43.5 MB, the only run of 32 MB or more;
    - every table is at 0x8C000000-0x8F4C0000 plus its size.
  - **Nothing else allocates there.** In rexglue (`xmemory.cpp`), the 0x80000000 heap is `kGuestXex`. Only fixed
    images and function tables (`AllocFixed`) go in it, plus a 0x40000 block at its very start. Allocations without
    a base go to the 0x00000000 / 0x40000000 heaps (`LookupHeapByType`), never to this one.
  - **Why the top of the gap.** Dana's CVHDmods count their own enemy modules up from 0x89380000 in 512 KB steps
    (0x89380000, 0x89400000, next 0x89480000: `docs/LOADER_INTEGRATION.md` of his repo). Slots 32-63 end exactly at
    the DLC bosses' 0x8BF00000, which leaves him 0x89380000-0x89F00000 (11.5 MB).
  - Slot 63's image is 0x8BE00000-0x8BE80000 and its table at most 0x8BEA0000-0x8BF00000. Its code range (image +
    0x10000) ends before 0x8BF00000, so the runtime's three overlap checks pass against the bosses' module.
  - **Older proxies.** A proxy before this change knows only slots 0-31 (pool mark `hodshotpool 32`; now
    `hodshotpool 64`). The tools write a modules.txt slot field for slots 32-63 only when the proxy's mark says 64
    (`enemyproxy.slot_field_ok`). Without the field the module still registers; only the proxy's own clash check is
    skipped. `enemylib.free_slot` picks among slots 0-31 while one is free, then among 32-63.
- Official tables: Dojutsu packs them from 0x8C000000 (to 0x8F29xxxx); Wrexxial packs them from 0x8D000000. Both
  must stay below 0x90000000, the end of the guest heap.
- Dojutsu's codegen places tables itself from `function_table_region_base`, so the builder rewrites
  `REX_FUNCTION_TABLE_BASE` in the module's `_pch.h` afterwards. Wrexxial's header has `#ifndef REX_FUNC_TABLE_BASE`,
  so a compile definition sets it.

### 6.5 Building a module (`tools/hodlib/enemymodule.py`)

- Each SDK has its own module interface (`PPCImageInfo` differs between them), so a clone is built once per recomp.
- Codegen needs an `[entrypoint]` (the game's default.xex, output thrown away). Dojutsu's codegen also refuses
  `--target`, so the manifest holds only the entrypoint and the clone. About 16 s.
- Compiling and linking replay the commands of the recomp's own R. Zombie module from its `build.ninja` (same
  compiler, flags, defines, libraries), with the clone's sources and no PCH. About 20 s per recomp.
- Every symbol the modules import is exported by Dojutsu's release and self-built `rexruntimerd.dll` and by both
  Wrexxial v0.6.0 builds. pefile lists only 8192 exports; the check reads the export table itself.

#### 6.5.1 In a player's Wrexxial install: the clone kit (`tools/hodlib/clonekit.py`, 2026-11-14)

The development checkout has the recomp's build tree. A player's install made by Wrexxial's setup has none: the setup
(`HarmonyRecomp/installer/Installer.cs`) builds the game in `<install>\.setup` and deletes the build afterwards, keeping
only `.setup\downloads` and `.setup\msvc`. The Enemy Maker's "Set up clone building…" gets the same tools again:

- **Version:** the release tag from the exe (`hodmod.RELEASE_TAG_RE`). A source build has none; one the tools know by
  its hash (`KNOWN_BUILDS`, e.g. `wrexxial-v0.6.0-2d977c2`) takes that release's tag, any other is refused. Only the
  releases the tools know get a kit (`clonekit.KNOWN_ASSETS`, now v0.6.0); another tag is refused with advice that
  works (`version_advice`): an older game "this version of the tools needs Wrexxial v0.6.0 to build clones: update the
  game with Wrexxial's setup", a newer one "update the tools". The Enemy Maker shows that in its status line and keeps
  its "Set up clone building…" button for such a game. The rexglue SDK version for the clone's manifest comes from the
  kit's `harmonyrecomp_manifest.toml` (`0.8.0.0` for v0.6.0; `SDK_VERSIONS` as the fallback).
- **Release assets** of that tag (github.com/Wrexxial/HarmonyRecomp): `harmonyrecomp-package.zip` (25 338 203 bytes for
  v0.6.0: python, `src` with `scripts/build.py`, `sdk`: a prebuilt SDK with `rexglue.exe`, `rexruntime.dll`, the
  headers and the libraries) and `harmonyrecomp-toolchain.zip` (147 199 338 bytes: llvm 20 with clang and lld-link,
  cmake, ninja). Their URL, size and SHA-256 are built into the tools (`KNOWN_ASSETS`); GitHub's API is not asked
  (opening the dialog goes online for nothing), and a file that doesn't match the built-in values is never used. A copy
  already on this PC (the setup's `.setup\downloads`, then ours) is used only when its size and SHA-256 are the
  release's (a damaged kept zip is skipped and the page asks to download instead); otherwise each is downloaded after
  the page asks and checked against the built-in values. A partial download is named per release
  (`<asset>.<tag>.part`, never resumed for another release); one that is complete already is hashed: when it matches,
  it is used without a question (`complete_part`; it is finished by `_finish_download` directly, so that path never
  reaches the network; if it changed or went between the check and the rename, the download question is asked again,
  saying why, even after an earlier yes), otherwise the page asks to download it again. When the rename itself fails
  (the old copy there, or the download itself, is held by another program), the run stops with `NotPlaced`: the held
  file named (the `.part` when that is the one held, asked without changing anything: `_held` opens it for delete
  access), "close the program that holds it, then press Resume", the checked download kept; no question is asked, so a
  Yes can't loop (also in `download`'s own complete-`.part` path, which never downloads it again for that). Our finished downloads are named
  per release (`kept_path`: `harmonyrecomp-package.v0.6.0.zip` and `.v0.6.0.zip.ok`), so a second known release never
  overwrites the first one's kept zip; the setup's own `.setup\downloads` keeps its plain names and is read as before.
  A zip older tools kept under the plain name (`downloads\harmonyrecomp-package.zip`) is renamed to its release's name
  with its `.ok` when its size and SHA-256 are a known release's (`migrate_downloads`; a copy of a whole zip already
  kept goes, a damaged kept one is replaced; a rename that fails leaves it where it is, still read there). It renames,
  deletes and hashes about 170 MB, so it runs only when a setup starts (`kit_start`'s run) and when something is
  removed (`kit_remove`): `GET kit_plan` changes no file, and until then the old-named zip is read where it is
  (`find_asset`, `download_release`). This PC's kit (`work\clonekit\wrexxial-v0.6.0`) kept working with its
  renamed zips and no new download. A finished download in our folder without its `.ok` (the tools stopped between
  the rename and the tag, or it was put there by hand) belongs to
  the release whose built-in size and SHA-256 it has (`download_release`): it counts for that release only, and
  removing another release's kit never deletes it; one that matches no release is listed as "Downloads of no known
  release" with its own Remove (`unknown_downloads`, `kit_remove {unknown}`), as is a partial download of older tools
  named without its release (`<asset>.part`). A copy that fails the check is called damaged only when it is that
  release's file (its size, `.ok` or the package's `release.txt` say so), else "another release's". A download cut off mid-way (`http.client.IncompleteRead`, which is
  no `OSError`, or fewer bytes than the release's) stops with "Resume tries again". A server that sends more bytes than
  the release's file has is cut off at once: nothing past the release's size is written or read, the partial download
  is deleted and the run stops saying so (Resume downloads it again from the start). Remove (or "Clear downloads" when
  there is no kit folder) is offered whenever kit files or downloads of the release exist.
- **The page's questions:** the yeses live in the editor's server, for one chain of runs: a run that needs a yes
  stops with a question tagged with its run number, and only that question of the latest run can be answered
  (`kit_start {answer: {run, step}}`); the next run gets the yeses given since the chain began. Start, Resume and
  Repair begin a new chain with no yes; a No (`kit_clear`) drops the question and every yes before it, and so does
  opening the dialog again while a question is open. The dialog renders from the server's live status: while a run
  is going, only Cancel shows (no Start/Resume/Repair, no Remove); the Yes/No box shows only while that status has a
  question open (a No, a Remove or a new run hides it), and the "Clone kits on this PC" Remove buttons are disabled
  while a question is open (removing a kit drops the question on the server). When a run ends, its poll lets go before
  the library reloads, so a Yes, Start, Resume or Repair pressed meanwhile starts a run that gets its own poll
  (progress, Cancel, its next question). A server message that says "Resume" reads as the
  button the dialog shows (Start or Repair) when that is another, and with nothing running the progress line says
  "Not set up yet" or "Set up partly" with the free space the setup needs (never empty). The setup can't start while a
  module is being built, nor a build while the setup runs (both checked under the same lock).
- **Every kit on this PC:** the dialog lists the kits and downloads of other releases ("Clone kits on this PC",
  `pc_kits`; a finished kit that lost files says "needs a repair"), also with Dojutsu or another Wrexxial version as
  the game, each with Remove (`kit_remove {tag}`). `kit_remove` needs exactly one of a tag, `msvc` or `unknown`: `{}`
  is refused (never the game's kit by default; the dialog's "Remove the kit" names the game's tag), and so is a tag
  with nothing on this PC; `kit_cancel {run}` stops only that run (the browser test passes a run that never was).
  Microsoft's components we downloaded go with the last kit that uses them (`msvc_users`): a finished kit (kit.json,
  also one that lost files), an unfinished one that is unpacked or marked (`.uses-msvc`, written before the unpack
  when the setup uses them without Visual Studio: Microsoft's step comes right after, and its Resume would otherwise
  ask the license and download 300-500 MB again), or a setup running now. Only when none is left does the list offer
  them on their own (`remove_msvc`, refused otherwise), and its question says a later kit asks the license and
  downloads them again. A folder Remove left behind (kit.json and the markers go first) keeps nothing. Remove's error
  names each item that stayed once.
- **Microsoft's C++ components:** Visual Studio 2022 or newer with C++ tools 14.44 or newer (what the prebuilt SDK
  links with, `portable_msvc.py MIN_MSVC`; `enemymodule.find_vs` asks vswhere for `-products * -latest`, the install
  with the C++ tools component first, and `clonekit.vs_ok` checks only the default toolset's version, not the year)
  and a Windows 10/11 SDK with its headers (as `portable_msvc.py --detect` asks: the registry's `InstallationFolder` with `Include\10.*\um\Windows.h`), else the setup's kept `.setup\msvc\env.json`,
  else ours (`work\clonekit\msvc\env.json`), else a question in the page with Microsoft's license link, and only after
  "I accept", `portable_msvc.py --accept-license` into `work\clonekit\msvc`: a 300-500 MB download (its docstring)
  that takes about 1.3 GB on disk once unpacked (measured once: the C++ headers, runtime and import libraries, the x64
  host tools of that package and the Windows SDK's headers and x64 libraries; env.json names only the include and lib
  folders, but the script keeps everything it unpacked, as Wrexxial's setup does, and deletes its downloads only at the
  end); its step shows both ("300-500 MB download, 1.3 GB on disk"). Free space is checked once, before the first
  question (`setup_need`): a full setup (or a Repair that makes the kit again) needs 3.0 GB (`NEED_FREE`: the release
  zips, the unpacked tools, codegen and configure), 5.3 GB when Microsoft's components are to be downloaded (both of
  theirs plus 0.5 GB, `MSVC_NEED`, 2.3 GB, more); a Repair of Microsoft's components alone needs `MSVC_NEED` and the
  package zip's 24 MB when it is not on this PC, checked before the license question. The link is built in
  (`clonekit.LICENSE_URL`: `https://go.microsoft.com/fwlink/?LinkId=2179911`, what Visual Studio 2022's release channel
  manifest names for the Build Tools in en-us, which is what `portable_msvc.py --license` prints): `--license` itself
  reads that manifest from Microsoft, so it is not run before the player's yes, and nothing contacts Microsoft before
  it. The script takes the license from the live channel when it downloads, so after the yes `_portable_msvc` runs
  `--license` first and compares its link with the accepted one: another link is a new question with that link
  (`license_step`: the built-in link keeps `msvc-license`, any other is `msvc-license@<16 hex of its SHA-256>`, so a yes
  is to one link only), and `--accept-license` runs only once the live link has a yes. `--accept-license` reads the
  live channel again itself, so a window of a few seconds remains between the two runs that this link check can't
  close. A `--license` that fails stops
  with "Resume tries again", nothing downloaded. (Tested with a stand-in script: the same link goes on, another asks
  again, a third asks again after a yes to the second; also through a Repair.) An
  env.json is used only when its folders exist and hold `vcruntime.h` and `kernel32.lib`; it names them by absolute
  paths, so after a move (of the install's `.setup` or of the tools) each is read from where env.json is now: the part
  from `VC\Tools\MSVC` or `Windows Kits` on, under env.json's folder (`clonekit.read_msvc_json`).
  `enemymodule.msvc_env` takes INCLUDE and LIB from there. Checked with a real build: an env.json written for
  `D:\OldPlace\...` and moved since, with no Visual Studio, built a bat clone whose imports and privacy scan pass.
  With Visual Studio, vcvars64.bat's environment is kept between builds only while Visual Studio's folder and default
  toolset stay the same and its folders still hold `vcruntime.h` and `kernel32.lib` (`enemymodule._vs_key`).
- **Build:** the package's `scripts/build.py --sdk-dir <sdk> --dlc-dir <empty> --codegen-only`, with the package's
  python and the toolchain on PATH as the setup runs it, then the CMake configure step build.py runs next
  (`cmake --preset win-amd64-release -DCMAKE_PREFIX_PATH=<sdk> -DCMAKE_BUILD_TYPE=Release
  -DHARMONYRECOMP_VERSION=<tag>`). The game is not compiled: only `build.ninja` is needed. The game data comes from the
  install (`assets\default.xex` and `data\player_dll\*.dll`, not the title update's patches), so neither the game
  package, the DLC nor the title update is needed. On this PC: 23 s, 617 MB at most.
- **Reference module:** every DLL module of a build gets the same compile and link variables (checked in the dev
  tree: `harmonyrecomp_DLL_FCzombi` and `harmonyrecomp_dllAlucard` differ only in names and the call table), so a kit
  made without DLC replays `harmonyrecomp_dllAlucard`. `reference_commands_in` takes R. Zombie when it is there.
- **Pruning** keeps the SDK's `bin`, `include` and the five libraries the link names, `clang++.exe`, `lld-link.exe`
  and clang's own headers, the game's top-level configs (`harmonyrecomp_config_tu2.toml` is the codegen entry config),
  `build.ninja`, `rules.ninja`, `CMakeCache.txt`: 227 MB (kit.json lists every kept and removed item with its size;
  the page says "about 230 MB", `KIT_MB`, and the kit's own size once it is made). The two release zips it was made
  from stay in `work\clonekit\downloads` for a Repair (172 537 541 bytes for v0.6.0: about 170 MB in decimal MB, as
  the guide and the CHANGELOG say, and the dialog's `ZIPS_MB` too, rounded to 10 MB): the page counts both.
- **Check:** the kit's `rexruntime.dll` against the game's. The setup copies it from the same SDK, so a player's
  install should have the same time stamp ("same"; that path is untested with a real setup-made install: this PC has
  none, only the kit's own runtime passed as the game's). A build of the same release's sources with another SDK build
  (this PC's installs) has the same 11 184 exports but another stamp ("same-api": accepted). Anything else is refused with the
  count of differing functions, and each module built with the kit has its imports checked against the game's
  runtime before it is kept.
- **Paths:** `build.ninja` names the kit's files by absolute paths; a kit moved since (with the game folder) is read
  with its old folder swapped for the new one (`enemymodule._remap`, from kit.json's `made_in`); a path CMake wrote
  unquoted (made in a folder without spaces) gets quotes when the new folder has a space (`-I"..."`, `-isystem "..."`,
  `"....lib"`, which `clonekit._lib_paths` reads; checked with a bat clone built through the sim kit, its build.ninja
  rewritten as CMake writes it for `C:\NoSpaceKit`, in a folder named "HoD Editor Files"). env.json is remapped
  the same way (above). The prefix maps add the kit folder and its `toolchain\llvm` (both slash forms and 8.3) after
  the user folder and the tools' folder. The compile commands rename the reference module's own export define
  (`-Dharmonyrecomp_dllAlucard_EXPORTS` in the kit) to the clone's.
- **No 8.3 names:** CMake names the compiler in `rules.ninja` by its 8.3 path when the volume has 8.3 names (the system
  drive: `...\HODMAP~1\...\CLANG_~1.EXE`), else as a quoted full path (`"E:\...\HoD Editor Files\...\clang++.exe"`:
  every non-system NTFS volume by default, and exFAT). `enemymodule.rule_compiler` reads both; a kit build doesn't
  read it at all (kit.json names the compiler), and the setup's prune step takes it from `CMakeCache.txt`. Paths CMake
  writes without quotes (a folder without spaces: `-IE:/Kit/...`) are handled too: the generated include swap
  (`replace_gen_include`), `_remap`, `_strip_pch`; `_lib_paths` skips `-l` system libraries. Checked with the kit's
  build files copied to a folder with a space and its rule rewritten the way CMake writes it there, and with a bat
  clone built through a kit whose `rules.ninja` names the compiler quoted and whose `made_in` has no 8.3 form. Only
  rewritten build files were tested: CMake itself was not run on a drive without 8.3 names.
- **Health and Repair:** a finished kit is checked whenever it is used (`clonekit.health`: `match`, the kit's own files
  and Microsoft's components). The kit's files (`kit_missing`): codegen, the runtime, the compiler, `lld-link.exe`, the
  five SDK libraries the link names, the SDK headers every module's generated code includes (`SDK_HEADERS`:
  `rex/ppc.h`, `rex/perf/counter.h`, `rex/thread/mutex.h`, `rex/system/mmio_handler.h`,
  `rex/system/function_dispatcher.h`, `rex/logging.h`, `rex/image_info.h`, `rex/chrono/clock.h` and Tracy's
  `Tracy.hpp`, which is `sdk/include/tracy/tracy/Tracy.hpp` behind `-isystem sdk/include/tracy`), `build.ninja`,
  `rules.ninja`, the entry config and clang's own headers (`lib/clang/*/include/immintrin.h`). `load_kit` reads
  kit.json only, so a kit that lost any of them (codegen, clang++, the runtime, build.ninja or the entry config too)
  is a kit that needs a Repair everywhere (the status line, the dialog, `pc_kits`, and it keeps Microsoft's
  components), never one that is "not set up". The kit's own `rexruntime.dll` is checked against kit.json
  (`kit_runtime_fault`): missing, unreadable, cut off (its sections end past the file) or another file than
  `runtime_stamp` (and `runtime_bytes`, recorded from now on) names is a kit fault, given as Repair with the file
  named; only a game runtime that can't be read or doesn't fit the kit's sends the player to reinstall the game (the
  message names the game's file). That wins over the kit's other lost files: Repair can't fix the game, so no Repair is
  offered and nothing says "set up"; the player is told to reinstall the game with Wrexxial's setup (with a damaged
  runtime of the kit's own the two can't be compared, so that stays a Repair). A setup whose new kit doesn't fit the
  game says so instead of "set up". When one is gone or damaged, modules are refused with the repair advice and Repair
  runs the kit's own steps again from the release zips kept on this PC (asking to download them when they are not):
  kit.json goes first (so a cut-off repair is a "Resume", never a finished kit), the zips are unpacked again (an
  `.unpacked` marker counts only while the files the next steps run are there; a file another program holds in the
  old folder stops it with the file named: "close the program that holds it, then press Resume"), then codegen,
  configure (also when `rules.ninja` alone is gone) and pruning. When `build.py` or the configure step fails, both
  `.unpacked` markers go, so the next Resume unpacks the kept zips again rather than reusing what that run left (the
  zips stay: no Remove needed). When Microsoft's components are gone (Visual Studio
  uninstalled, `.setup\msvc` deleted, moved where env.json can't be read), modules are refused with "open Set up clone
  building… in the Enemy Maker and press Repair", and Repair redoes only Microsoft's step (the free space first, then
  the license question), with the package zip's python and `scripts/portable_msvc.py` unpacked into a folder that is
  removed afterwards (the kit itself keeps neither); the rest of the kit stays. Components that vanish during a full
  setup say "press Resume". Remove's question says when Microsoft's components we downloaded go too (no other kit
  uses them).
- **Overrides:** Dojutsu's `<module>_overrides.toml` are not shipped (its repository has no license file). The
  Wrexxial profile doesn't need them: all 66 entries of the 47 lists are found by Wrexxial's codegen by itself (each
  is a `DEFINE_REX_FUNC` in its generated DLC modules), and a bat clone built through the kit has its listed function.
- **Dojutsu's install** has no kit: its release ships a prebuilt runtime and no build files or SDK, so its clones
  are built from a checkout of its sources only.
- Built through the kit with the tools in a package-like folder (no recomp checkout): a bat clone for
  `recomps\wrexxial\game`, 39 imports all exported by the game's runtime, privacy scan clean.

### 6.6 The AI engine calls the clone's own library functions (2026-11-15)

A clone is our own copy of a DLC module, so its library code is ours to call. The engine (`tools/enemyai/hodai_engine.cpp`,
"The DLC enemy library's own functions") calls it on the clone object for every write the library has a function for,
and stores a field itself only where none exists, or as the fail-closed fallback. [seen in code: the 42 modules'
generated code in Dojutsu's checkout and the flat images; nothing of this checked in the game yet]

| AI action | What the engine calls | How the DLC enemies' own code does it |
|---|---|---|
| move, hold, jump, fall, death stop | s123 vt+492 `SetVelocity(this, float* vx, float* vy)` (+172/+176): the two floats in the checked room below r1 | stores +172/+176 itself (every base; s123 is the exe's push setter, called by nobody in the modules) |
| box check's 8 px lift | s122 vt+488 `SetPosition(this, float* x, float* y)` (+164/+168) | stores itself, or the exe's push |
| gravity | s163 vt+652 `stb r4,553(r3)` | through s163 (`li r4,1; lwz r11,652(r11); bctrl`, the zombie's Init 88411570) |
| walls off / an "off" taken back | s75 vt+300 `stb r4,689(r3)` | s75 in the Fish Man, Dracula, the Hbsr and the Fish Head; no other base's own code writes +689 (only the shared constructor clears it) |
| turn | the base's own turn function (below); else s186 vt+744 `part r4 +48 = r5` per part; nothing on the 6 bases whose own code never turns their body | 16 bases call their own function; the PS modules and Ryukotsu also call s186 |
| anim / attack's anim | s199 vt+796 `SetAnim(this, part, anim, mode r6 -> +43, f1 -> +84)` (+40 = 0, +28 = 1), with the part's own +43 / +84 | s199 in the Warg, Slogra, the Fish Head, Gaibon, the Killer Fish, Ryukotsu |
| "only my AI" start: show part 0 | s187 vt+748 (+41), s192 vt+768 (+56/+60) | s187 in the PS modules and Ryukotsu; the zombie stores +41 |
| the box check's cell question taken back | s44 vt+176 `stb r4,628(r3)` for the answer byte +628 (the offsets +620/+624 and the enable +629 have no setter) | the exe answers it; Dracula and the Fish Man read it |
| shoot | the request filled by the engine (no library function makes one), pushed by the base's own PushEffect (below); else the engine's own push | 22 bases' own code calls PushEffect |

- **Library slots** are called through the object's vtable (+0), as the modules' own code calls them. The same 309
  slots and the same leaf bodies in all 40 bases (each body's words read from every base's image; none has an
  image-relative word). Before its first call each slot is checked: the vtable inside the module's image, the target
  inside the module's code (`REX_IMAGE_*`, `REX_CODE_*` of the generated header), every word as listed. A slot that
  differs is never called.
- **The base's own turn function** (`enemyclone.TURN`, built in as `HODAI_TURN`, `_KIND`, `_N`, `_SIG`, `_SIDE`). From a
  read of each base's own code for part flip (+48) stores and s186 calls. 16 bases have a function that does only the
  turn, called from their states, side in f1 compared with 0.0:
  - zombie `88411F78`, lance armour (FClance) `88211E78`, Mummy `88B92BF0`, Panther `88291F90`, Red Skeleton `88591D68`,
    Dokugan `891932B0`, Fugubara `88E91CE8`, Higuruma `89111FC8`, Simon `88F12040`, Kyokotsu `89213608`, Ryukibi `89293940`,
    Warg `88E11890`, Gaibon `88D91A08`, Ukobach `88791B28`, Ryukotsu `8BF12550`;
  - Dracula `8BF14FA8` takes r4 = 1 facing right and r5 = which parts (3: his form +17624, as his think calls it).
  - Each sets its own side float to -1.0 / 1.0 (+17608, +17612, +17616, Ryukotsu +17640, Dracula +17704) and part flips.
    Nine also place their floor probe: +568 = side × x, +572 = y, +616 = 1 (`enemyclone.TURN_PROBE`, built in as
    `HODAI_TURN_PROBE` / `_X` / `_Y`; each function simulated for both sides, scratchpad r45 `tsim.py`): the zombie
    (4, 6; `88411FC0..88411FDC`), lance armour (4, 12), Mummy (4, 15), Panther (18, 6), Red Skeleton (4, 12),
    Fugubara (4, 6), Higuruma (18, 6), Simon (10, 4) and Kyokotsu (4, 6; `89213678..89213694`); Dokugan, Ryukibi,
    Dracula and the s186 callers place none. The Warg's and Ryukotsu's call s186 and then s178 on part 0 (s178 vt+712:
    the part's u16 +104 = -1; `enemyclone.TURN_S178`, `HODAI_TURN_S178`). Ryukotsu's keeps flip 0 while part 0 plays
    its animations 4..10 (s228 vt+912 reads part 0's animation; `enemyclone.TURN_FLIP0`, `HODAI_TURN_FLIP0_LO` /
    `_HI`; round 46: the engine's fallback turn asks s228 too, `Lib::anim_of`, its 4 words checked as the other
    slots (`lwz r11,0x2B8(r3)` / `mulli r10,r4,0x84` / `lwzx r3,r11,r10` / `blr`), the same load without room or
    with the slot not as known). Ryukibi's adds its vertical flip (1 / 3) and copies part 0's flip to the second list.
  - The engine calls it only when the base faces the other way. It reads the facing from that side float once the
    float holds one (else, before the first turn, from part 0's flip).
  - **Parts (2026-11-15, review 42D):** each function writes its parts unchecked, as the library's part setters do, so
    the engine calls it only when the object has them. `enemyclone.TURN` lists them per base, one letter a part from
    part 0 (`S` that side's flip, `O` the other side's, `V` that side's plus the vertical bit), built in as
    `HODAI_TURN_PARTS` / `_OPP` / `_VBIT` / `_PARTS2`:
    - one part: the zombie, lance armour, Mummy, Panther, Fugubara, Higuruma, Simon, the Warg, Gaibon, Ryukotsu (the
      Warg's and Ryukotsu's s178 / s228 calls are on part 0 too);
    - Red Skeleton `SS`; Dokugan and Ukobach `SSS`; Kyokotsu `SOS` (part 1 the other way); Ryukibi `VSO` and part 0 of
      its second list (+712 / +716) a copy of part 0's flip; its vertical bit 1 is set while its float +17620 is <= 0.0;
    - Dracula by his form +17624 (his r5 = 3): forms 0 and 1 parts 1 and 2, form 2 part 0, form 4 all three, others none.
  - **The fallback turn**, when the function's words checked out but it can't be called (no stack room, a part
    missing), makes its stores instead: the side float ±1.0 (so the facing stays right), Dracula's facing byte, only
    the parts the function writes, each by its letter (Ryukotsu's flip 0 in its animations 4..10), through s186 (no
    room: stored directly), its floor probe (+568 / +572 / +616, which have no setter: stored directly) and s178 on
    part 0 for the Warg and Ryukotsu (the library's s178, its words checked like the other slots; no room: stored
    directly). Round 47: the second list's part 0 (Ryukibi) through the library's **s212** (vt+848: `lwz r10,0x2C8(r3)`
    / `mulli r11,r4,0x84` / `add` / `stw r5,48(r11)` / `blr`, the same five words in all 40 DLC bases, checked like the
    other slots; no room: stored directly). (Without room the engine also places its own probe mailbox after the
    turn, so the probe matters where a part is missing: Kyokotsu.) Round 45: **when the function's words differ**,
    none of this is trusted (the offsets and rules are the base's as read, not the clone's): the plain s186 turn of a
    base without a function on every part, no side float, no facing byte, no probe, no s178; the facing is then read
    from part 0's flip.
  - **Dracula's facing byte +17640** (1 = right) is what his own states store before they call his turn function, with
    r4 the same value (`8BF14C38`, `8BF14EB0`). His think turns him by it every frame (`8BF1308C`, `8BF13BC4`,
    `8BF14160`, `8BF14738` with r5 2 or 3). The engine stores it with each turn (and in the fallback), so beside his
    own AI (mode 1) his think keeps the AI's side instead of turning him back.
  - The other 24 turn inline inside their state functions (with dt in f1: bat, axe, Bone Pillar, Merman, Medusa
    Head...) or never; the engine turns those with s186 on each part whose flip differs, except the six below.
- **Bases whose own code never turns their body** (`enemyclone.NO_FLIP`, `HODAI_NO_FLIP`): the Phantom Bat (Big Bat),
  Queen Medusa, the Fire Pillar (Hbsr), Peepilliary (Ketsugan), Beelzebub and Legion. Their own code has no part flip
  store (through +696 or +712) and no s186 call anywhere outside the shared library code (scratchpad r42dfix
  `noflip.py`; the one +712 flip store each has is the library's). Legion has no parts in its first list at all, so
  face, turn and anim had nothing to act on. The engine flips nothing on these six (a flip their own code never makes
  could show the art mirrored), and keeps the side the AI chose itself (`Enemy::side`). Patrol, forward, the shots and
  the wall and ledge probes go by that side. Before, patrol read the facing back from part 0 (Legion: none, always
  left) and turned back and forth at a wall it could not turn at. The Enemy Maker's AI check says so when an AI on one
  of them uses face or turn (and, on Legion, anim or attack: `enemyai.turn_warnings`).
- **PushEffect** (`enemyclone.PUSH_EFFECT`, `HODAI_PUSH_FX`): the axe's `88093C60(this, &request)`, the library's
  push_back for the 60-byte vector +456 with its grow `880945E8`. The grow takes max(1.5 x capacity, size + 1) through
  the factory's allocator pointers. 22 bases link it (`map_library.py`); the zombie, the Warg and 16 others (18 in
  all) don't, and the engine pushes into their vector itself (the same push_back, through the exe's allocator; only
  with room on the guest stack for the allocator's calls when the vector must grow, else that shot is dropped).
- **Signatures:** the turn function and PushEffect are checked once by a signature of their words (FNV-1a, each
  lis/addis immediate masked). A clone's image is the base's moved by whole 64 KB steps, so only those halves differ.
  A signature that differs leaves the turn to s186 and the shot to the engine's own push. Checked in the clones of the
  zombie, the Warg, Ryukotsu and Death (scratchpad r43 `clonesig.py`: slots, turn and push all match). The build
  passes the defines only when the clone's generated code has the function (`enemymodule.own_function_defines`).
- **Stack room:** every call goes through the guest-stack room check (8 KB below r1 committed and readable, as before
  the exe's queries). Without room, the engine makes the library function's stores itself.
- **Pointer arguments** (s122 / s123's two floats, PushEffect's 60-byte record) are put in a frame of the engine's own:
  r1 is lowered by 0x100 for the call (the back chain at its +0), the arguments 0x80 above the new r1. The callee's
  own frame and anything it calls (PushEffect's grow calls the exe's allocator before it copies the record) grow
  below that r1, so they never reach the arguments. r1 is put back after the call.
- **What stays the engine's own:**
  - The box request (+668..+680, +688: s73 is a getter that clears it; bases store the byte).
  - The probe offsets and enables (+568..+629: only getters, and the exe's answer setters).
  - The touch box +17480 (a field of the descriptor the exe reads through s80; the base constructor and each base
    store it).
  - Part 0's +16 at the "only my AI" start (no setter; the zombie stores it).
  - The shot request's contents.
  - The jump and the fall while walls are off: neither the library nor a base has a jump or gravity function (each
    base's jump is inline, with its own constants, and the game's gravity runs only with collision). The speeds
    still go in through s123.
- **Reads stay direct:** the engine reads fields itself (speed, position, target, HP, airborne, probe answers, part
  +0 / +40 / +43 / +48 / +84, its side floats). The library's getters for them are plain loads (s128/s129/s131
  `lfs`/`stfs` pairs, s165, s228..s236 `lwz`/`lbz`), so a read gives the same value without a guest call.
- **Flip convention per base** (`enemyclone.FLIP`, built in as `HODAI_FLIP_LEFT` / `HODAI_FLIP_RIGHT`). The flip a
  base's own code stores for each side, from a scan of every base's own code (scratchpad r43 `flipconv.py`). In each
  basic block it pairs the flip stored to a part +48, or passed to s186 in r5, with the side float (-1.0 / 1.0)
  stored beside it. It also takes the flip stored after the base's exe facing +188 is compared with 0.0.
  - Six bases have art that faces right and store flip **2 facing left** and 0 facing right: the Bone Pillar, Death,
    the Ghost (`88191B28`, `88191DE8`), the Medusa Head (`88811FB0`), the Fleaman (`88893A00`; 13 of its 14 pairs, one
    odd store) and Hisyouka.
  - 28 bases store 0 left / 2 right, the usual convention. Of these, 27 are proven by the scan (the 16 turn functions
    read by hand among them) and the Bone Dragon by hand (`886117E0`: +188 < 0 → 0).
  - The Big Bat, Medusa, Hbsr, Ketsugan, Beelzebub and Legion store no flip in their own code (they never turn their
    body): they get the default 0 / 2, not proven.
  - The engine reads facing by this convention (where no side float of a turn function is used) and its s186 turns
    store it. Before this, the six were read and turned backwards (face player, patrol, forward).

## 7. Base-game classes as bases (2026-11-13, data only; 2026-11-14: AI and own sprites, §7.5)

The level editor's custom enemies can also be made from 43 base-game (exe) enemies: own name, stats, resistances,
drops, soul, points, bestiary entry, portrait and kill count, but the look and behaviour of the base. Since
2026-11-14 the Enemy Maker makes them too, with an AI of their own and their own colours (§7.5). Research notes:
the side session's `base-game-enemies-research.md` and `base-game-clones-feasibility.md` (static reading of the TU2
image and both generated trees). Nothing here was checked in the game yet.

### 7.1 How it works

- A placed name without `DLL_` is looked up in the exe's class map (`std::map<u32 hash, u32 factory>` at manager
  `+0x20`: head `+0x24`, size `+0x28`; node `+0xC` key, `+0x10` factory, `+0x15` isnil). Single enemies go through
  `sub_8224C478`, spawners through `sub_8224C8B8` → group vt+0x48 (`sub_822498E8`, `sub_822C69F0`) →
  `sub_8224CA78`. The factory gets no arguments and never sees the name; the object keeps its class's constant name
  (`obj+0x30`), so it draws and acts as its base.
- The record (stats, drops, resistances), the kill count and the bestiary entry are found by the placed name, exactly
  as for DLC-based custom enemies (§5.1).
- So a new name only needs a class-map entry `hash(new name) → the base's factory`. Only the HoD proxy can add it:
  at the stage task's enter (H5, `sub_82479490`, now hooked on every start, not only for fast play) it walks the
  record map (`+0x2C`, head `+0x30`) for records past index 55 named `<class>.<pp><k>`, checks the index is
  `56 + (pp − 1)·10 + k`, and calls the game's own insert `sub_82378958` on a borrowed frame below the caller's `r1`
  (registers 0x000-0x24F of the `PPCContext` saved and put back). An existing key is kept; the insert allocates and
  rebalances itself. `hodmods\hodproxy.log`: `baseclones: <name> -> <class> (<factory>) added|present` or
  `... skipped: <why>`.
- Before acting it checks live memory: the class table at 0x821DDC40 (entry 9 = `zombi` / 0x8236E708), the map
  size (56, then 56 + what it added), each class's factory in the table and in the live map, and its vtable slots
  +8 and +112 (read only). On any mismatch it logs `baseclones: off (...)` or `class ... left alone` and does
  nothing more.
- Not checked in the game: a second stage in the same game session. At the next stage's H5 the map size must be
  56 + what it added; if the game rebuilt the class map between stages (size 56 again), `base_clones_sync` would turn
  itself off and the base-game enemies would appear in the session's first stage only [inferred, release review
  2026-11-14].
- Without the proxy the name finds no class, and both create paths skip it (null checks): the enemy is missing, the
  stage runs.

### 7.2 Tools

- `hodlib/customenemies.py`: `BASE_GAME` (class → base record index), `basegame_name` (`zombi.190` = zombi, package
  19, slot 0: at most 10 characters, never `DLL_`), `basegame_record` / `basegame_portrait` from the game data.
  `finalize` writes only the record (copied from the game's `EnemyParam.dat`, id kept), the text entry and the
  portrait (`data/opd/enemy/dictionary/enemy_<base index>.dds` as the package's `enemy_<index>.dds`); no DLL, no
  sprites. A name's hash may not equal any of the 56 classes' or any installed record's.
- Left out: the 9 bosses, `LastBomb` and `mum` (no base record), and `honeb`, `medusa` and `x1dr00`, which the
  create paths treat by their own name's hash (a copy would lose that).
- `hodlib/enemyproxy.py`: an installed package with such enemies (its recipe's `installed` entries carry
  `"basegame": true`) makes `sync` place the proxy; when it can't, the `SyncError` says those enemies will not
  appear. The level check warns when the proxy is not built or the game is not a HarmonyRecomp; the Mod Loader marks
  such chapters ("needs the HoD proxy"). Online, both players need the proxy and the package.
- Version 1 (2026-11-13) was data only and level-editor only. The Enemy Maker, an AI and own colours came with
  §7.5. Still true: nothing hooks or changes a base-game class's think, update, vt+8, vtable or objects (the user's
  rule, 2026-11-14: read base-game AI read-only, clones are fine).

### 7.3 Corrections

- §5.1 used to say `sub_8224D090` fills `+36`. It is `sub_8224BA98` at boot (56 entries from 0x821DDC40, called
  from `sub_82221030` after the manager constructor `sub_8224B0C0`); `sub_8224D090` fills only the record maps
  (`+44`, `+56`, `+92`, `+104`), and nothing erases `+36`.
- ENEMY_AI.md §3 says `sub_8224CA78` has two callers and that `sub_822498E8` places a stage's enemies. Single placed
  enemies use `sub_8224C478`, which repeats the class lookup inline; `sub_822498E8` and `sub_822C69F0` are the
  vt+0x48 of the two group classes `sub_8224C8B8` makes (spawners). Both paths apply the record by the placed name.

### 7.4 To check in the game

- A `zombi.<pp>0` in a test room: the log line, a zombie with the record's HP, the kill counted at its own index,
  its compendium entry; then as a spawner; on both recomps; then without the proxy (missing, no crash).
- That H5 runs before the stage places its enemies (log order).
- A second stage in the same game session (another level, or the same one again after leaving it): the enemies
  there too, and the log's `baseclones:` line (`present`, not `off`). Not checked yet (see §7.1).
- §7.5: see its own list (§7.5.6).

### 7.5 AI and own sprites: per-object vtable copies (2026-11-14, phases 1 and 2)

Approach (c) of `base-game-clones-feasibility.md`, as the user chose it (2026-11-14): per clone object, a copy of
its class's vtable whose first-update (+8) and think (+112) slots point at host functions of the proxy; every other
slot keeps the original pointer. The original class, its vtable and its objects are never written or hooked: the
clone runs the class's own (immutable, read-only) code for every slot it does not replace. No module, no build, no
clone kit: the prebuilt proxy does everything, on Dojutsu installs and Wrexxial installs alike. Static work only:
nothing of it has run in the game yet (§7.5.6).

#### 7.5.1 The facts it rests on [seen; details in the feasibility note §1.4, §3c]

- Each class vtable is read only by its own constructor and destructor; there is no RTTI (the exe is built without
  it: no code reads a word before a vtable, and the words there are not locator pointers: 0 before many, but before
  others ASCII bytes of a string, small numbers or an exe code address, the last slot of a vtable sitting just in
  front, as before halfh, grasha and imp). So nothing before the vtable needs copying. The game calls methods through `obj+0` every time (think at 0x82241978, vt+8 at 0x825BF76C), so a
  new `obj+0` takes effect at the next call. The destructor (slot 0, the original) stores the original vtable again.
- The class factory takes no arguments and returns the object in `r3`; both create paths apply the record (`obj+0xC0`)
  right after it, before vt+8 and think run.
- The runtime exports `FunctionDispatcher::AllocateThunk(PPCFunc*, u32 caller)` in both SDKs (Dojutsu release and
  self-built `rexruntimerd.dll`, Wrexxial `rexruntime.dll` v0.5.1 and v0.6.0): it gives a host function a new guest
  address in the exe's thunk reserve (from 0x828CC8C8) that an exe `bctrl` reaches. Wrexxial caches a thunk per
  function, so each role of each class has its own host function (C++ template instantiations: 129).
- All 487 exe functions involved have identical instruction streams in both generated trees.

#### 7.5.2 The proxy (`tools/hodproxy/hodproxy.cpp`, section "bcx")

- **Boot** (`hook_register`, before guest threads): `AllocateThunk` for 43 classes x {factory, think, first update};
  each address checked (non-zero, aligned, distinct, the dispatcher answers it with our function); the host functions
  checked distinct (no linker folding); the classes' factories and the exe functions below resolved through
  `GetFunction`. Any failure: `bcx: ... data only`, and the clones stay as in §7.1.
- **First ready stage (H5):** one guest heap block (`sub_825FC4B0(*(0x828F5778+0x2C), <total>, 0)` on a borrowed
  frame); for each class that passes `class_ok`, its live vtable copied into the block (the run of words that are exe
  code addresses: at least the 44 base slots, at most 511), slots +8 and +112 set to its thunks, and the live originals
  of those two slots kept as the functions the wrappers call. Long runs (halfh 178, grasha 222, frdm 266 words) are
  not that many virtuals of their own: the next vtables sit right behind in .rdata with no non-code word between, so
  the run goes on through them; that over-copy is harmless (never called through the copy). The sprite loader is
  checked too (its four strings `data/opd/`, `enemy/`, `/p_`, `.opd`, `sub_82240B88` reading `obj+0x30`, and the
  sprite vtable's slot vt+0x34 holding `sub_8225BF80`, which is resolved here once); on a mismatch own sprites are
  off.
- **Settings, each H5:** `hodmods\baseclones.txt` (written by `enemyproxy.sync`), re-read when it changed:
  `engine <n>` (must equal `hodai_exe.h kEngine`), then `clone <name> <mode 0|1|2> <sprites 0|1> <hex|->`. Every line
  is checked: the name's shape and class, mode 2 only for `kReplace` (zombi, ya_skl, axe_am, armc02), sprites not for
  `kNoSprites` (ent, final, buer, troop), the program through `hodai::Program::load` (bounds-checked), at most 64
  clones, a file of at most 8 MB. A bad line is refused and logged (`bcx: line N refused: ...`); that clone stays data
  only.
- **Class map:** a clone with settings gets `hash(name) -> its class's factory thunk`; one without stays
  `-> the class's factory` (data only, unchanged). When the settings change within a session, the proxy rewrites the
  value of its own node (only nodes it added; the map's size check still guards that).
- **Factory thunk:** calls the original factory (a nested guest call: the ctx and frame are the create path's), and if
  the new object's `obj+0` is the class's vtable, writes the copy's address there. Logged once per class.
- **Think thunk:** finds the object's settings through `obj+0xC0` → record name `+0x50` (cached per object address,
  handle `obj+4` and record). No AI: tail-calls the class's own think. Mode 1: the class's own think, then the AI.
  Mode 2: the AI only; while dying (`obj+466`) the class's own think plays the death. The context is saved and put
  back around everything (the FP control word cache kept as the call left it).
- **First-update thunk (own sprites):** does `sub_82242170`'s work with the clone's path through the same exe
  functions (`sub_82249098` temporary string, `sub_822490E8` into `obj+0x34`, `sub_825FC4B0` + `sub_8223FA60` sprite
  object, its vt+0x34 = `sub_8225BF80` load, push into the list at `obj+0x104` or `sub_823916C0`, `obj+0x119 = 1`,
  `sub_82371AF8` frees the temporary); then sets `obj+0x30 = 0` and calls the class's own first update, whose
  `sub_82240B88` skips its main load (its only caller of `sub_82242170`, which returns at once for a null name) and
  whose extra-part loaders read `obj+0x34`, our path; then puts `obj+0x30` and `obj+0x17` back. The path is
  `<drive>:data/opd/enemy/<class>_<pp><k>/p_<stem>.opd`: the drive from the record name's `+92` entry (else the
  package in the name) through `sub_8259B9C0(*(0x8291D9D4), pkg)`, the stem the class's constant name at `obj+0x30`
  (so the opd's derived files and its own file names stay valid). The same form as the exe's own portrait paths
  (`<drive>:data/enemy/dictionary/...`). Any step failing (the sprite object not made, no readable inner object at
  `sprite+4` after the load, the list insert): `obj+0x34` gets its text from before back, nothing is listed and
  `obj+0x119` is not set; the class's own first update then draws the stock look. A missing `p_<stem>.opd` in the
  folder is not that: the copy would be invisible, not stock-coloured, so the tools check the file (`finalize`
  refuses a copied folder without it; `base_clone_settings` writes sprites 1 only when the installed package holds it,
  else a note that Install, Play and the Mod Loader show). The "draws from" log line comes once per class.
- **AI state** (one per clone object, by address): a new object made at an old address starts fresh (the factory
  thunk drops the entry); a stage entry drops only the entries whose object no longer holds its handle and record.
  Whether a stage entry ends every enemy is not known, so a clone object alive across it keeps its state (owed game
  test: a second stage in one session). New settings clear all.
- **Guest calls** from the wrappers (`bcx_call`): a frame 0x400 below the caller's `r1` (refused when the stack has
  no room for it and 8 KB more), 0x300 bytes of our data above the frame's `sp`, the whole context (0x000-0x24F) put
  back afterwards.

#### 7.5.3 The engine (`tools/enemyai/hodai_exe.h`, compiled into the proxy)

`hodai_vm.h` unchanged, plus a binding layer for exe objects (ENEMY_AI.md §4). The DLC-clone engine in modules
(`hodai_engine.cpp`) is not used or changed. Phase 2 (engine 2) added, all on the clone object only and through
read-only exe calls on borrowed frames: `shoot` through the DLC shot path of a stand-in's queue drain
(`sub_82486AB0`, a 460-byte heap block, `sub_8248DB90` with the clone's handle as owner; ENEMY_AI.md §4.2), the
`wall_ahead` / `ledge_ahead` sensors and patrol turns through the exe's stage-guarded collision services
(`0x8225B080` / `0x8225B0C8` / `0x8225B150`), "walls" only on the 28 classes with collision of their own (a no-op on
the 15 others, said in the AI check), the AI waiting for the class's activation (+278), and the four "only my AI"
classes' animations, loop flags and attack boxes read in their code (ENEMY_AI.md §4.5: the zombie's body is shown at
the start; `sub_8225CEC0` gets r7 1 and a start time of 0.0, both wrong in phase 1). The proxy checks the probe
services and the shot path against the code the tools know at the first stage; a mismatch, or a code word that can't
be read (they fail closed), turns only that service off. Review round 34 corrected `on_ground` (`sub_82240348` answers
"airborne": on the ground is 0), made the wall probe follow the clone's own wall points (+320/+324, count +428), made
"gravity" a no-op on the 15 classes without collision (they count as flying for the probes) and caps the settings at
the proxy's 64 clones with a note naming the rest (ENEMY_AI.md §4.2). Review round 35 made the probes follow all of
the clone's own points: `wall_ahead` asks 2 px past every wall point (at most 11: `sub_82243B90` makes n + 1 with n
up to 10) and also takes the game's wall-hit flag +277 when the clone last went the way it faces; `ledge_ahead` asks
6 px below the floor line from the feet points (+400/+404, count +432, at most 3; the lowest + 1 is where the game
stands it), so classes whose position is above their feet (skeleton, axe knight, ...) no longer turn every frame on
flat floor; `anim` / `attack` make a later `anim_done` in the same think ask again; `jump` no longer latches gravity
in mode 1 (no jump there while the class has its gravity off) and never starts while the class's collision is off.
Review round 36 found patrol stuck on 45° slopes; round 37's fixes: `wall_ahead` skips the wall points the game's own
wall loop skips on slopes (its cell a slope, the cell 16 px back a slope, or that a full block with a slope above it or
16 px further back: `sub_82243EA8` 0x82244350..0x82244540), through the exe's read-only cell type query `sub_823C31D8`
given the stage pointer `*0x8291D918` the probe services load, and asks each point at its height plus the game's r25
(the first feet point's floor push, −1 while standing); `ledge_ahead` reports a ledge only when the floor is also free
deeper (12 + how far the feet reach behind + 6 + 2 px: nothing in the game is steeper than 45°) or the floor found there
is 16 px or more down and no slope or slope foot a 45° slope could reach (so the top of every down-slope is no longer
a ledge, a real 16 px drop still is), and not when the floor at its own floor line ahead is solid (a ramp up with an
open underside); a floor answer counts only when negative, as the game's; the +277 flag is read even without the probe
functions; `walls on` never turns collision on for a clone without feet points (syoku and fm68 zero their counts:
forced on in mode 1 they fell through the floor); ledge logic follows the feet points rather than the gravity flag;
the 11th wall point at +400 is read as the game reads it (its first feet point). The proxy checks the cell type query
(its head, the wall loop's calls of it and of the slope sets, the sets' first compares, the stage pointer's `lis`),
`sub_8225CEC0` and `sub_82240348` too, each failing closed alone (without the cell query the probes use fallback
slope rules). Tested in the harness on a stage of 16 px cells read with the game's rules (ported from the generated
code) and on the level editor's real Ch1 hit map (every floor slope run walked both ways by three classes).
Review round 38 (a parity review of the game's own rules against both engines, ENEMY_AI.md §1 "The game's movement
rules"): the probe logic moved into `hodai_game.h`, shared with the DLC engine; turning now mirrors the drawn sprite
(+0x30 of the clone's own sprites of both lists, +244 and +260, set to 2 / 0 as the axe knight's activation does
through vt+0x70 `sub_8225C258`, only on a change of side and only for sprites whose vt+0x70 is that leaf; the proxy
checks it and the slot fail closed); `jump H` rises H px under the game's gravity (600 px/s² and its t² term; the
engine assumed 900) and the engine's own walls-off gravity is 600; a move's speed is at most the game's step cap (8
px a frame); `anim_done` reads !(loop ? +0x4A : +0x49); home is where the clone stands at its first think, not the
spawn point the activation's snap leaves 19 px above a skeleton; an 8 px step down onto a bottom-half platform or half
block is no ledge; a clone with +300 (falls through platforms) asks `sub_823C2D80` itself with that flag; a shot
starts at the front edge of its box at mid-height.
Review round 39: turning flips only the first sprite of +260, as the game's own turns `sub_82242960` / `sub_82242A88`
do (the axe knight's weapon part, +244's first sprite, too: its think copies the flip), and "only my AI" lines that
sprite up with +120 at its start (the zombie's activation sets no flip, so one placed facing right was drawn facing
left); the gravity's t² factor is 0.5·0.8 (0x821C497C), not 0.5·3π/4, times the clone's own gravity scale +232 (pros
0.5, cyupa 0.7); `jump H` is at most 1700 px (what 3000 px/s reaches) and its speed is worked out with the horizontal
speed (the game caps the whole step), the answer kept per enemy; no ledge while rising within 8 px of a floor; the cell
query only with the stage header and layers readable. In the DLC engine a failed code check falls back to the mailbox
probes without a log line (a module has no logging path; the proxy logs the same words' check for base-game clones).

#### 7.5.4 Tools

- `hodlib/customenemies.py`: `BASE_GAME_REPLACE`, `BASE_GAME_SPRITES` (class → its folder in the game's
  `data/opd/enemy`, 39 classes), `BASE_GAME_SPRITES_PARTIAL` (what stays stock), `basegame_folder`,
  `basegame_modes`, `basegame_art_dir`. `check_project` takes `ai` (modes per class) and `art` (sprite classes only)
  on base-game entries. `finalize` copies the class's sprite folder from the player's game into the package as
  `data/opd/enemy/<class>_<pp><k>/`, recoloured (and repainted pages), colours the portrait, and writes
  `"ai": <mode>` and `"sprites": <folder>` into the recipe's `installed` entry. `generated()` leaves those folders out
  of a `.hodchapter` (they come from the player's game).
- `hodlib/enemylib.py`: kind `"basegame"` (any base in `BASE_GAME`), with an AI and colours, no module.
- `hodlib/enemyproxy.py`: `base_clone_settings` compiles each installed base clone's AI from its package's recipe
  (so it always fits the proxy these tools ship) and writes `hodmods\baseclones.txt`; `sync` places, rewrites and
  removes it with the proxy. Its notes (an AI that no longer compiles, a damaged recipe, a missing sprite file) go
  into the sync's problems, which Install, Play and the Mod Loader show.
- `hodlib/chapterpack.py`: a `.hodchapter` whose base-game copies have an AI or colours of their own is format 5
  (`FORMAT_BASEGAME_AI`): a 0.1.1-ALPHA or older loader (formats up to 4) says it needs newer tools instead of
  installing plain copies. Data-only base-game copies stay 3, cloned enemies 4; a mix takes the highest. Levels with
  base-game copies are level format 5 already (`sharepack._new_enemy_kinds`).
- Enemy Maker: the "Make from" list's group "Base game (HoD proxy, no build)"; the kind menu is off for those; the AI
  editor offers "only my AI" for the 4 classes; colours for the 39 (the 4 others say why); no Build button; the AI
  check warns about what the engine on exe objects lacks (`enemyai.basegame_warnings`).

#### 7.5.5 Limits

- On exe objects (phase 2 done: shoot, probes, patrol turns): "walls", "gravity" and "jump" act only on classes with
  collision of their own; the 15 without (flyers, turrets) get no box of the engine's (that needs the DLC engine's
  freeze-safe box check, not ported: too risky without game tests). `shoot` offers the DLC shots of `SHOTS` only: the
  base game's own projectiles (the Skeleton's bone, the Axe Knight's axe) are built-in classes that need a preload at
  construction and take no velocity (ENEMY_AI.md §4.6): left for later. The wall and floor probes follow the
  class's own wall and feet points; without usable points (and for flyers) they are the DLC engine's walker and
  default flyer sizes, not per class. The DLC engine (`hodai_engine.cpp`, cloned modules) had the same down-slope
  problem (its one floor probe at (dir·12, +6) through the mailbox was free at the top of every 45° and 27° down-slope);
  since round 38 it asks the exe's queries itself with the same logic (`hodai_game.h`; ENEMY_AI.md §1), which changed
  its engine number: modules built before are flagged for a rebuild.
- Mode 2 for more classes needs each class's animation numbers and attack box traced (ENEMY_AI.md §4.5 has the four).
- Own sprites for ent, final, buer and troop need per-class loaders (jnt2 or fixed paths).
- Children a class spawns by its constant name (fu_sg's gunmen, the chest's Mimic) are originals.

#### 7.5.6 To check in the game (owed; none run yet)

The list is in the side session's `owed-game-tests.md` (2026-11-14, base-game clones phases 1 and 2): the log lines
(`bcx: 129 thunks made`, `43 vtables copied`, `object ... made with the copied vtable`, `... AI runs`, `... draws
from DLCnn:data/opd/...`), a clone next to an original (the original's `obj+0` still its class's vtable), mode 1 and
mode 2 behaviour, own sprites, a kill (kill count, destructor, leaving the stage), spawners, a second stage, without
the proxy, both recomps. Phase 2: a clone's shots (`bcx: a <class> clone fired shot t:i`, the projectile flies and
hurts, a shot of a DLC not installed), patrol turning at walls and ledges (and not every frame on flat floor for the skeleton and the axe knight, whose
position is above their feet; the zombie at a one-tile block; patrol over 45° slopes up and down without turning,
still turning at a block and a real ledge), `wall_ahead` / `ledge_ahead` with `say`,
walls off and on (a walker falls, stands again; the bat unchanged), the zombie visible and hurting in mode 2, the
four classes' animations by number, an AI that waits for the activation. Round 38 (items 40-48 there): the drawn
flip after turns, `jump 48` rising 48 px, wide DLC walkers and Slogra on patrol (rebuilt modules), `anim_done` on
loops, home with the chaser preset, the step cap.

## Per-copy sprite sets (research 2026-11-16)

Game test 205 (2026-11-16): a recoloured zombi copy placed after a stock zombie looks stock; placed first, the stock
zombies take its colours. Read-only trace over `work/re/default_image.bin` (`tools/ppc.py dis`).

**Mechanism [seen].** The proxy's own-sprite path (`bcx_own_sprite`) calls the sprite's load `sub_8225BF80`, which
builds the inner object with `sub_823D2280(inner, path)`. That copies the path, lower-cases only the extension, and
asks the resource manager `sub_825B5568(path)` (manager `*0x8291D9E8`). `sub_825B5568` splits the path with
`sub_825B5BB8` (drive at +0, the path after `:` at +0x11, +0x8E the offset of the file name after the last `/`, +0x8F
the last `.`). It then hashes **only the bare file name** with `sub_825BFF28` (FNV-1 32: 0x811C9DC5, x 0x01000193,
xor). `sub_825B53A0` looks that hash up in the manager's multimap (+0x7C). Any live entry (state not 0/6/7) is a hit:
its refcount (+0x1C of the 0x34-byte entry at +8) goes up and its index is returned. The drive and folder take no
part in the key. So `DLC01:data/opd/enemy/zombi_090/p_zombi.opd` and `D:data/opd/enemy/zombi/p_zombi.opd` are one
resource: whichever loads first in the stage. It stays while any sprite holds it (refcounted, in practice the stage).
When the opd resource is parsed (`sub_823CD9E0` -> `sub_823CC0B0`), its own files are loaded the same way: the folder
of the opd plus the names stored in the opd, lower-cased. Those are the palette `c_zombi.col` (length byte at
record+5, from header +0x2C -> 0x114) and the pages `f_zombi.csr` (table at header +0x34 -> 0x1FC, 0x26-byte
entries, `.csr` added when missing). Both go through `sub_825B5568`, so they are keyed by bare name too. The proxy's
redirect sits **above** the cache: it picks the folder, the key throws the folder away.

**Candidate fixes** (all act on copies only; stock code, data and objects untouched):
1. **Unique file names per copy (cleanest).** `finalize` writes the copy's three files under names of the same
   length that no other file uses (e.g. the 2-character prefix `p_`/`c_`/`f_` replaced by a code from package+slot;
   never containing `_arc`, which `sub_823D2280` tests for). It also patches the length-prefixed names inside the opd
   in place (`c_zombi.col` at 0x11A, `f_zombi.csr` at 0x20D, and probably the 7-byte `p_zombi` at 0x1B6). Keeping
   the same length means no offset changes. The proxy builds the path from that name: a new field in
   `baseclones.txt`, or the same rule on both sides. Effort: small (tools plus a few proxy lines). Risk: low. Open
   points: what reads `inner+8` (the FNV-1 of the opd base name without extension) and the field at 0x1B6; classes
   whose extra parts load further opds from `obj+0x34` need those files renamed too (per class; zombi has none).
   Packages installed before this need finalizing again.
2. **Proxy-side private parse copy.** After the copy's sprite loads, give its sprites a private copy of the parsed
   opd whose palette handle (+0x24) points at a col loaded under a unique name. This works without renaming the opd,
   but it means deep-copying exe structures that the exe's destructors free. Effort: high. Risk: high (lifetime,
   double free). Not recommended.
3. Rejected: changing the letter case of the path only changes the opd's key (the col/csr names are always
   lower-cased); hooking `sub_825B5568` would change a shared engine function used by every load.

**In-game check:** yes, the zombi stock+copy level, remade: both placement orders plus the copy alone. Pass: the
runtime log opens both `D:\data\opd\enemy\zombi\` and `DLC01:\data\opd\enemy\zombi_090\`, and frames show stock and
magenta zombies together. A multi-part class (e.g. axe_am) next, for the extra parts.

**Blockers:** none hard. The same key explains section 5's DLL clones, which draw with the first-loaded package's
sprites. Their file names come from the DLL's own code, so fix 1 covers them only with renamed files inside the
clone's module data.

**Fix 1 built (2026-11-16, not checked in the game yet).** Open points resolved read-only:
- `inner+8` [seen]: `sub_823D2280` stores the FNV-1 of the opd's base name (up to `_arc` if the path has it, else up
  to the last `.`). `sub_823D2520` (the sprite's "is it ready" step) looks that hash up in the parsed-opd map
  (`*0x8291D920` + 0x18, `sub_823CE048`) and keeps the result at `inner+0xC`. The map is filled by the opd type's
  load callback `sub_823CB8A0` -> `sub_823CD9E0`, keyed by the hash of the resource's bare file name without its
  extension (`sub_823CB510`); an existing entry only gets its refcount raised, the opd is not parsed again. So it is a
  second cache keyed by the bare stem. Renaming the opd renames both keys together.
- `sub_823CC0B0` copies the opd's base name to the parsed object +0 and, when its flag (r6) is 0, loads
  `<folder>/<base>_idx.dds` and `<folder>/<base>_uv.uvb` too (strings 0x821E81FC, 0x821E8208). So those files are
  renamed with the opd (axe_am, amala, dula00, eye, imp, mino_HD, the three demons have them).
- The palette name is read only at section 1 + 5/+6. The str16 at section 1 + 0xA2 ("p_zombi" at 0x1B6) is an
  authoring label: succ's says `p_ya_skl`, frdm's `f_dem`, sakyu's is empty, and those classes draw fine. It is kept
  matching (renamed) only when it is the opd's own stem.
- Extra parts: a scan for readers of the obj+0x34 string finds only `sub_82242600` (a further 0x54 sprite into
  +0x104) and `sub_82242C88` (a 0x48 object into +0xF4). Both load the very same obj+0x34 path, so a class's extra
  parts follow the renamed opd. Parts loaded from fixed paths (the jointed bodies, frank's effect: the classes in
  BASE_GAME_SPRITES_PARTIAL) load stock files and stay stock, as before. No class in BASE_GAME_SPRITES needs to be
  left out. The jnt2 files and unused .col files in a copied folder keep their names.

Tools: `customenemies.rename_copy_sprites` (called by `finalize`) renames the main .opd, its _idx.dds / _uv.uvb, the
palette and the pages the opd names. Each new name is `sprite_code(pkg, k) + old[2:]`, lower-case: the code is base 36
of pkg x 10 + k, never `_`, so it never equals a stock `x_...` name and never makes `_arc`. The names inside the opd
are patched in place, same length (`sprites.Opd.name_fields` gives their offsets). The installed recipe records
`"opd"`. `enemyproxy.base_clone_settings` writes `opd <game name> <file>` after the clone line, or a note for a package
installed before. Proxy: `bcx_read_opd` takes that line, `bcx_own_sprite` builds the path from it. An older proxy
refuses the line alone ("unknown"); the tools replace the proxy on every sync anyway. A package installed before has
no `opd` line and keeps loading p_<stem>.opd, with the shared look, until it is installed again.

### Per-copy sprite sets: in-game results (2026-11-16, parts 24-25)

- **Both recomps:** the new proxy boots. Zombie and Axe Knight copies show beside stock ones in both placement orders, and
  two copies plus stock show three looks.
- **A package installed before the fix** (stock file names, no opd line) keeps the shared look, with the tools' note. No crash.
- **A proxy from before the fix with a renamed package** (only if dxgi.dll is swapped by hand):
  - beside a stock zombie, both draw stock;
  - alone, the copy is invisible (the runtime log shows a FAILED open of p_zombi.opd).
  - The tools always put the current proxy in place on Play, Install and the Mod Loader, so normal use never meets this.

