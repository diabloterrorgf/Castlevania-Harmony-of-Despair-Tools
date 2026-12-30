# Brand-new enemies from scratch: research and design (2026-11-15)

The user's direction (2026-11-15): a brand-new enemy must be made from complete scratch and packaged in a level the
way the official DLC packages theirs, with no interpreter. The only reason for our `.dll` (the HoD proxy) is the
hard-coded DLC/DLL paths. Copying an existing enemy is a helper for people who want to skip steps, never a
requirement. Standing rules that apply: the AI calls engine functions every time (functions of its own only as a last
resort); base-game originals are never modified.

This note is static research only. Nothing here was run in the game (the user holds the test lock). Tags:
**[seen]** read in code or data at the place given; **[data]** measured over the shipped files; **[inferred]**
follows from what was seen but was not traced to the end; **[unverified]** a design assumption that needs a check.
Scratch evidence is in the session scratchpad, `scratch_enemy/` (`opd_survey.py` / `.txt`, `opd_limits.py` / `.txt`).

Today's state, for contrast: a "new" enemy is a clone. Either a DLC module's code copied and recompiled
(`hodlib/enemyclone.py`, `enemymodule.py`), or a base-game class with a copied vtable (proxy "bcx"). Its art is
repainted pixels on the base's pages. Its frames, hitboxes and animations are the base's `.opd`. Its AI is bytecode
run by our VM (`tools/enemyai/hodai_vm.h`, run by `hodai_engine.cpp` in a module or `hodai_exe.h` in the proxy). A
clone needs the player to own the base's DLC. Its module is recompiled Konami code, and a clone kit (about 230 MB, plus
Microsoft's C++ components) has to build it.

---

## 1. How an official DLC enemy is made, end to end

### 1.1 Package layout [seen: `game/content/.../Origins.pkg`, `dlc_manifest.json`]

```
Origins.pkg/
  000info/package04.dat                 "PackageInfo\r\n" (package number from the file name)
  dll/enemy/DLL_<name>.dll              one XEX2 DLL per enemy type (23 in Origins)
  dll/shot/dllshot*.dll                 projectile / soul / sub-weapon DLLs (28 in Origins)
  data/enemy/EnemyParam04.dat           0x60-byte stats records, one per DLL_ name (ENEMY_DLLS.md 5.3)
  data/enemy/enemy04_def.dat            0x28-byte records: 32-byte name ("fc_zombi") + u32 0x1009xxxx + u32 0x100Axxxx
  data/enemy/DLL_<name>/                p_<x>.opd (sprite definition), f_<x>.csr (128x128 4bpp pages), c_<x>.col (palette bank)
  data/enemy/DLL_FCcommon/              a sprite folder that several of the pack's DLLs share
  data/enemy/dictionary/enemy_NNN.dds   compendium portraits, NNN = record index
  data/text/textres04_<lang>.txrc       group 9 = compendium names, group 10 = descriptions
  data/sound/VX(J)_ENEMY_*.xsb/.xwb     voice banks (three bosses load them from their own package)
  data/stage/stage00_10_set.dat ...     the stage, which places enemies by name
```

- The exe builds every path from the package's drive. Strings in the TU2 image (`work/re/default_image.bin`)
  [seen]: `game:\data\enemy\EnemyParam.dat` (0x821E17B4), `%s:\data\enemy\EnemyParam%02d.dat` (0x821E1820),
  `:\dll\enemy\` (0x821E17DC), `%s:\data\stage\stage%02d_def.dat` (0x821F3CEC), `%s:\data\sound\bgm%02d_def.dat`.
- `enemyNN_def.dat` looks like a text-id table (the ids are text group 9/10 entries). The editor's custom-enemy
  packages don't write one, and their compendium names showed in the game (ENEMY_DLLS.md 5.2). So it is not needed
  for an enemy to exist. [data; its reader not traced]

### 1.2 How the game creates a DLC enemy [seen, ENEMY_DLLS.md 2, 5.1, 7.3; ENEMY_AI.md §2.0]

1. A stage's set file names the enemy (`DLL_FCzombi`). Single enemies go through `sub_8224C478`, spawners through
   `sub_8224C8B8`, and both reach `sub_8224CA78`. A name containing `DLL_` is looked up in the record map (FNV-1 hash,
   `sub_825BFF28`). The package that brought the record (`+92` map) gives the drive.
2. The exe makes a **stand-in** (`sub_82250B78`), a full exe enemy built on the exe enemy constructor `sub_8223FBB0`.
   - It loads `<drive>:\dll\enemy\<name>.dll` (`XexLoadImage`, `sub_826565F0`).
   - It takes export ordinal 1 (`sub_82656568`) and calls it with the exe's allocate (`0x82441500`) and free
     (`0x8245BE70`).
   - The export returns the DLL's enemy object. The stand-in keeps it at stand-in + 62424.
3. The stand-in hands the object the exe's services through about 12 setters (random: vt+108/112/116; map queries:
   vt+432..452; object query, object position and line test: vt+1164/1168/1204). It reads the boss flag (vt+48) and
   calls vt+44, +120 and +164.
4. From then on, every exe hook on the stand-in does three things:
   - pushes exe state into the DLL object through setters;
   - calls one DLL vtable slot (Init s2, activate s3, think s7 with dt, damaged s31, died s32, revive s81, ...);
   - pulls the object's state back through getters.
5. **The exe does the work.** It integrates position (`sub_82241F10`), collides and applies gravity (`sub_82243EA8`,
   driven by the DLL's probe and box "mailboxes"). It plays the sprite animations the DLL asks for (`sub_8225CEC0`).
   It registers attack boxes from the DLL's attack descriptors and the current frame's opd hitbox (`sub_82256B88`).
   It computes damage, runs the kill (drops, kill count `sub_82247990`, score) and draws. It also empties the DLL's
   sound, effect, shot and spawn queues every frame.

So the DLL is a **state mirror plus decisions**. It reads what the exe pushed in, decides, writes velocity, flags,
part animations and requests, and returns.

### 1.3 Inside an enemy DLL [seen: ENEMY_DLLS.md 3, ENEMY_AI.md §2.1-§2.4; scratchpad `vt_zombie.txt`, `exe_dllcalls.txt`]

- An XEX2 DLL with a fixed image base: regular enemies in 512 KB slots from 0x88080000 to 0x89300000, the four bosses
  all at 0x8BF00000. Its only import is `xboxkrnl.exe`, and everything from the game arrives as pointers.
- **Export 1, the factory** (zombie `sub_884113E8`, 50 instructions):
  - stores allocate/free in module globals;
  - allocates the object (`li r3,17628`);
  - runs the shared base constructor (`sub_88412B28`);
  - sets its vtable (+0) and its name pointer (+56, `"DLL_FCzombi"`);
  - clears its own fields (+17600 and up);
  - returns the object.
- **The vtable has 309 slots, with the same layout in all 42 modules.** Per-enemy overrides appear only in s0-s10,
  s31, s32, s38, s81, s83, s92, s103 and s307. Every other slot is the shared library.
- **The exe calls 231 of the 309 slots** (`exe_dllcalls.txt`: every exe function that loads the DLL pointer from
  stand-in + 62424, and the slots it calls).
- **The shared library is small in substance.** In the zombie's vtable, 272 of the 309 slots are one-line leaves such
  as `lbz r3,61(r3); blr` or `stb r4,543(r3); blr`. Only 35 have a body of 8 or more instructions, and 8 of those are
  the zombie's own overrides. The rest are:
  - vector clear and append (s98-s107);
  - AddPart (s226/s227, 41-43 instructions);
  - the sync masks (s302);
  - a few part getters.
  Beyond the vtable, the library also has the base constructor and destructor, the 132-byte part record constructor
  and the CRT. The library never calls the exe's services itself (ENEMY_AI.md §2.0).
- **The object layout is known.** The base class ends at +17600, and ENEMY_AI.md §2.1 maps it:
  - header and flags;
  - kinematics +152..+200;
  - rooms +543..+545;
  - stats +480..+516;
  - gravity +553;
  - probes +568..+629;
  - mailboxes +640..+689;
  - parts vectors +692 / +708;
  - the queues;
  - the service pointers +72..+92 and +17392..+17404;
  - the attack descriptor +17452..+17480;
  - the sync masks +17568..+17588;
  - the target handle +17596.
  A few fields are still of unknown meaning (+480, +180/+184, +196/+200, +546, +556, +17388, +17424).
- **Sprites:** s92 (vt+368) returns the resource paths by index (zombie: index 0 and 1 are strings in its .rdata,
  e.g. `data/enemy/DLL_FCzombi/p_FCzombi.opd`). The exe loads those, so the DLL names its own sprite files. [seen]
- **How the recomps run it:** each official DLL is recompiled ahead of time into a host library
  (`harmonyrecomp_DLL_FCbat.dll`). The exe registers "guest path → host library" pairs at start through
  `KernelState::RegisterRecompiledModule`. When the game loads the DLL, `KernelState::LoadUserModule` does the rest
  (`external/rexglue-sdk/src/system/kernel_state.cpp` 740-880):
  - looks the normalised guest path up;
  - loads the XEX as data;
  - `LoadLibrary`s the host library;
  - checks `ReXModule_GetImageInfo()` (image base and size must equal the XEX's);
  - sets up the function table for the code range;
  - calls `ReXModule_Register(registrar)`, which does `SetFunction(guest_address, host_fn)` per function;
  - runs the XEX entry point as DllMain when there is one.
  A path that isn't registered loads as data, and its first call traps: there is no interpreter.

### 1.4 What is hard-coded, and why the proxy is needed [seen]

- The exe's list of modules is compiled in (`RegisterRecompiledModules`, `generated/default/module_registry.cpp`).
  A new guest path has no host library unless something registers it, so a new DLL from a package gets no code.
- The proxy (`tools/hodproxy/hodproxy.cpp`) patches the exe's import of `RegisterRecompiledModule`. After the exe's
  first registration it adds the modules in `hodmods\modules.txt`. Each line names the guest path, the PE name and the
  host library. Only the `dll/enemy/dll_xxxxx.dll` shape is accepted (5 letters or digits, no official names), and
  only when the list names the running rexruntime build (time stamp and size).
- That is the one runtime job a from-scratch enemy needs from the proxy: register its module's guest path. Everything
  else (record, sprites, text, portrait, stage placement) the game already reads from the package as it does for
  official DLC.

---

## 2. What a from-scratch enemy needs, piece by piece

| Piece | Format / contract | From scratch with our tools today? | What's missing |
| --- | --- | --- | --- |
| a. Sprite pages + palettes | `f_*.csr` 128x128 4bpp, `c_*.col` 256 rows x 16 colours | Partly: `spritepages.csr_with` writes pixels into an existing csr; `customenemies.recolor_col` edits an existing col | a writer for new csr/col files (header known: magic 0x0374, w/h at 0x20, pixels at 0x230), quantising user art to 16-colour rows, packing frames onto pages |
| b. Animation file (.opd) | sections 0-4 (sprites.py docstring) | No: `opd.py` only copies records of an existing file | a writer for all five sections; the meaning of section 0 and two frame bytes (below) |
| c. Code | a native module implementing the 309-slot object | No | a native enemy library (our own C++), the factory, an AI compiled to C++ |
| d. Guest image | an XEX2 the runtime accepts, with export 1 | No (`enemyclone` rebases an existing XEX) | a minimal XEX2 writer |
| e. Records, names, kills, portrait | EnemyParam record, text groups 9/10, `enemy_NNN.dds` | Yes, except the record starts as a copy of the base's | a record built from defaults |
| f. Packaging, proxy | package folders, `hodmods/<profile>/`, `modules.txt` | Yes (the clone path) | nothing new in the proxy beyond registration (see 2.f) |

### 2.a Sprite pages and palettes from arbitrary art

Facts [data: `opd_limits.txt`, `opd_survey.txt`; 395 opd files, the base game and all DLC]:

- **Pages:** every page in every opd is 128x128 (1020 of 1020 page entries). 4 bits per pixel; index 0 is
  transparent. One opd uses up to 34 pages (Julius). An enemy sprite folder usually has one page; Dracula has one
  (`DLL_FcDracula/f_FCdracula.csr`).
- **Palette bank:** `c_*.col` is 0x20 bytes of header plus 4096 entries of B,G,R,0, which makes 256 rows of 16
  colours. The channels are 5-bit (header byte 0x1F = 2); 6-bit and 8-bit banks exist too. The parts of the shipped
  files use rows up to 32.
- **Parts:** a frame is drawn from parts. Each part is a rectangle (u, v, w, h) on a page, with a palette row and
  flip bits (2 = mirror left/right, 1 = upside down). Parts are at most 128x128 and frames have up to 67 parts.

So any user art fits. The tool:

1. cuts each frame into rectangles of at most 128x128 (most enemy frames are one part);
2. packs them onto 128x128 pages;
3. quantises each frame to a 16-colour row (index 0 transparent);
4. writes the csr pages and a col bank with those rows.

Colour count is the only real limit: 15 colours plus transparent per part. Multi-row art is possible, because each
part picks its own row, so a frame can use several 15-colour groups through several parts. A frame bigger than 128 px
is several parts. The csr header outside w/h (0x00-0x1F, 0x24-0x22F) has to be written. Taking it as the constants
the shipped files hold is **[unverified]** until the loader is read (phase 0).

### 2.b A brand-new .opd from scratch

`hodlib/sprites.py` reads all five sections. `hodlib/opd.py` can only append copies of existing records (frames with
new hitboxes, animations with new keys). It was built for .hodmod recipes. Survey of the bytes nobody has named yet,
over all 395 files [data, `opd_survey.txt`]:

| Field | Values in the shipped files | Plan |
| --- | --- | --- |
| header 0x08-0x17 | always `0f 00..00` | constant |
| header 0x1A-0x1F | zero (one final-version file differs) | constant |
| section count | always 5 | constant |
| section 0 (196 bytes in 374 files, else 178 / 187) | varies (164 different first words; starts `09 0x 00 78`) | **unknown**: phase 0 must find whether the exe reads it |
| section 1 (palette list) | always 232 bytes, holds the `.col` name | write with our col name |
| section 2 (pages) head | always `26 00..` | constant |
| page entry tail | 17 bytes of zeros or stale string bytes, u16 128, u16 128, a byte of 1 (992) or 0 (28) | constant, w/h 128 |
| frames head | always `2d 08 16 00` | constant |
| frame +16..+27 (12 bytes) | mostly zero, else stale bytes (slack of the name) | zero |
| frame +28 u32 | an authoring-tool pointer (non-zero in all but 21) | zero or any [unverified] |
| frame +32 u8 "flag" | 255 (7916), 0 (5472), 1, 2, 3 | **unknown meaning**: phase 0 |
| frame +37..+39, +43..+44 | always zero | constant |
| frame hitbox count | 0-4 | the user's |
| part trailing 6 bytes | mostly zero, else small values | zero [unverified] |
| animation +16..+33 | mostly `00..00 01 00..`: a u16 1 at +20 in 1789 of 2631 | **probably a flag** (loop?): phase 0 |
| animation +35..+38 | always zero | constant |
| key tail (17 bytes) | always `00 00 00 00 00 00 00 01 00 00 00 01 00 00 00 00 00` (18 384 keys) | constant |
| key duration | 1..n sixtieths | the user's |

- Most fields are constants or stale memory from the authoring tool, which writes structures field by field. So a
  writer is a small job once three questions are settled: section 0, the frame flag and the animation +20 word.
  The other way, if the reader turns out to ignore them, is to take the values of a common simple file (e.g. one
  frame flag 255, section 0 a fixed block). That is a fallback, not a plan.
- **Where to read the loader:** the sprite object's load (`sub_8225BF80`, the sprite vtable's vt+0x34) calls
  `sub_823D2280`, which builds a 188-byte sprite instance from the path (its callees `sub_826151C0`, `sub_82615010`,
  `sub_82615080`, `sub_825C01B8`, ...). Reading which offsets those read settles every row above. [seen: the call
  chain; the parse itself not read yet]
- **What the game does with an opd:**
  - pivots (ox, oy) place parts;
  - hitboxes (up to 4 per frame, relative to the pivot):
    - the exe's attack boxes use the current frame's box (`sub_82256B88` reads it through part vt+60/+56/+228/+132/
      +136);
    - the body box for collision comes from hitbox 0 when the enemy asks for it (`+664` frame / `+668` rect
      mailbox);
  - animations: a list of (frame, duration in 1/60 s) keys, with a loop or mode byte passed in at SetAnim (part +43).
  - **Which box the players' attacks hit (the enemy's hurtbox) was not traced** [inferred: the exe's own sprite
    hitbox path on the stand-in's sprites]. Phase 0 traces it.

### 2.c The enemy's code: a native module without an interpreter

What any option must provide (contract from 1.2-1.3):

1. a factory at export 1 that takes (allocate, free) and returns an object in guest memory whose +0 is a vtable of
   309 guest function addresses;
2. the 231 slots the exe calls, with the library's semantics (getters, setters, vectors, AddPart, sync masks, the
   name, the resource paths);
3. the enemy's own overrides (Init s2, activate s3, think s7, damaged s31, died s32, revive s81, release s10, delete
   s0/s307);
4. the field layout the exe's push/pull expects, plus the in-memory layouts the exe reads through pointers the getters
   return:
   - the std::vectors' begin/end/cap words, allocated with the exe's allocator;
   - the 132-byte part records;
   - the 60-byte effect requests, 68-byte spawn requests and 12-byte sound records;
   - the 52-byte attack descriptors.

#### Option (i): our own enemy library in C++, plus the AI turned into C++. Recommended.

- **A module can be hand-written C++ with no recompiled code.** The whole module interface the runtime uses is two
  exports [seen: `generated/dll_fczombi/harmonyrecomp_register.cpp`, `harmonyrecomp_init.cpp`, and
  `kernel_state.cpp`]:
  - `ReXModule_Register(IModuleRegistrar*)`: calls `registrar->SetFunction(addr, fn)`, which is the only virtual
    (slot 0, the same in both SDKs: `external/rexglue-sdk/include/rex/system/function_dispatcher.h:41`,
    `rexglue-sdk/include/rex/system/function_dispatcher.h:41`);
  - `ReXModule_GetImageInfo()`: returns `PPCImageInfo` (code base and size, image base and size, the table base, the
    mappings).
  - A guest function is any host function `void f(PPCContext& ctx, uint8_t* base)`. Guest memory is `base + addr`,
    big endian (`REX_LOAD_U32` and friends are plain pointer arithmetic on Windows).
- **Calling the exe from native code is one runtime import.** The exe's services (the pointers at +72..+92,
  +17392..+17404, +17524/+17528/+17564) and the allocator are reached through
  `rex::runtime::ResolveIndirectFunction(u32)`. Both runtimes export it under the same name
  (`?ResolveIndirectFunction@runtime@rex@@YAP6AXAEAUPPCContext@@PEAE@ZI@Z`: checked in HarmonyRecomp v0.6.0's
  `rexruntime.dll` and Dojutsu's release `rexruntimerd.dll`). Dojutsu's generated modules call it for every indirect
  call. The older PC build reads a guest table first and fall back to it. The call itself is the same frame discipline
  `hodai_engine.cpp`'s `Lib` already uses: r1 lowered, arguments in r3.. and f1.., the context saved and put back.
- **The library to write ("HoD enemy base", our code)** covers:
  - the base constructor's initial state (vectors empty, sync masks −1, +17404 = −1, the attack descriptor
    disabled, ...);
  - the destructor (frees through the stored free pointer);
  - the 231 exe-called slots, most of them one-line field accessors;
  - the vector helpers, AddPart and the part record;
  - PushEffect and spawn push;
  - s92 (our own resource paths) and s11 (our name);
  - an API for the AI.
  It is our own code, written from the contract (field offsets and what each slot does), not copied from a DLC
  module. A rough size is 1 000-1 500 lines of C++.
  - Which DLC library functions it replaces, and what "call engine functions every time" means here: the AI never
    pokes fields. It calls this library's functions (SetVelocity, SetAnim, AddPart, SetFlip, PushShot, ...), which
    are the slots the exe itself uses. Through the exe's service pointers it calls the exe for everything the exe
    offers: map queries, random numbers, object search and position, line of sight, the allocator. Movement,
    collision, gravity, animation playback, damage, the kill and drawing stay the exe's, through the stand-in.
  - Functions of our own are left only where neither the exe nor the library has one: for example a jump arc (no
    DLC base has a jump function: ENEMY_AI.md §2.2).
  - `hodai_game.h` (the probe logic built on the exe's queries) and the shot request building in
    `hodai_engine.cpp` can be reused as they are.
- **The AI as C++:** the Enemy Maker's three ways of writing an AI (rules, state machine, HoD Script) already go
  through one front end (`hodlib/enemyai.py` → the VM's program). A second back end emits C++ that calls the library
  API instead of emitting bytecode. That is a transpiler, not an interpreter. Its output is compiled into the module.
- **What the author's machine needs:** clang++ and lld-link (LLVM; the clone kit already downloads the older PC build's LLVM 20
  toolchain zip). No codegen, no SDK build, no game build tree. Two further cuts are possible:
  - **Freestanding** [unverified]: if the module is built with `-ffreestanding -nostdlib` and its own
    `_DllMainCRTStartup`, memcpy, memset and float helpers (no C++ exceptions, no static constructors), it needs no
    Microsoft headers or libraries. That drops the license question and the 300-500 MB download, and leaves an LLVM
    of about 150 MB once pruned.
  - **One binary for both recomps** [unverified]: the two SDKs' `PPCImageInfo` differ:
    - Dojutsu: `function_table_base` after `image_size`, then the pointer;
    - the older PC build: the pointer after `image_size`, and `table_base` at the end.
    `ReXModule_GetImageInfo` can return the layout of the runtime it was loaded into: check whether
    `rexruntimerd.dll` or `rexruntime.dll` is loaded, or which one exports a symbol only one has. With
    `ResolveIndirectFunction` resolved by `GetProcAddress` instead of a link-time import, one DLL would serve both.
    Today every clone module is built once per recomp.
  - **Prebuilt library:** we ship the library as a prebuilt object or lib, and the author's build compiles only the
    generated AI file and links it: a few seconds.
- **Players need nothing but the package and the proxy.** They get the built host library in the package, as DLC
  ships its compiled code.
- **Effort:** medium. The contract is mostly mapped already. The work is writing and testing the library against it
  (a host harness can drive the 231 slots as the exe's push/pull does, like `vm_test.cpp`), then the transpiler.
- **Risk:** medium.
  - The exe's expectations beyond the slots: phase 0 checks whether any exe code reads DLL object fields directly
    rather than through slots (`exe_dllcalls.py` tracked only vtable calls).
  - The exact initial state of the base object.
  - The records the exe reads through returned pointers.

#### Option (ii): generate PPC guest code and recompile it with the toolchain

- We would write a PPC code generator or assembler for the library and the AI (or ship our own library as PPC we
  write), build a real XEX image, and run each recomp's codegen and compiler on it, as clones are built today.
- **Pro:** the XEX holds real code, so the package would run on hardware or an emulator too, exactly like official
  DLC.
- **Con:** a full PPC back end, the full clone kit on the author's machine (codegen, SDK, LLVM, Microsoft's
  components, about 230 MB plus 1.3 GB), about 40 s a build, and two builds (one per recomp).
- **Effort:** high. **Risk:** high, because codegen has to find every function, including ones reached only through
  tables (ENEMY_DLLS.md 6.3).
- "Calls engine functions" is the same as (i), only through guest calls.

#### Option (iii): other

- **Proxy-hosted class without a module** (the bcx way: `AllocateThunk` host functions, a class-map entry pointing at
  a factory of ours deriving from the exe's enemy constructor `sub_8223FBB0`). No module and no build per enemy. But
  the enemy's code would live in the proxy, not in the package, and the AI would have to be data: an interpreter. Both
  go against the direction. Rejected.
- **Borrowing the DLC library from the player's own DLC** (today's clone, with only the library kept). The user called
  this "not brand-new". It needs the DLC, it needs the full kit, and it can't be shared in a `.hodchapter`. It stays
  available as the optional "start from an existing enemy" helper (2.g).

**Recommendation: (i).** A hand-written native module: our own enemy library plus the AI compiled to C++, built with
LLVM only (if freestanding works), one binary for both recomps if the image-info switch works.

### 2.d The guest image and module identity

- **A module still needs a guest XEX, but no PPC code in it.** The game itself calls `XexLoadImage` on
  `<drive>:\dll\enemy\<name>.dll` and asks for export 1. The runtime loads that XEX (`UserModule::LoadFromFile`) and
  requires the host library's `image_base` / `image_size` to equal the XEX's. It builds the function table over
  `code_base..code_base+code_size` and answers export 1 through `XexModule::GetProcAddress(1)`, giving back a thunk
  when the address is a registered function (`user_module.cpp:239`). It runs the XEX entry point as DllMain when
  there is one.
- **What the image must hold, as our tool writes it:**
  - a PE header and section table;
  - a code range with one 4-byte word per guest function (`blr`, never executed: the runtime calls the host
    function registered there);
  - .rdata with the vtable (309 words) and the strings (name, resource paths);
  - an export table with ordinal 1 → the factory's address;
  - an entry point → a registered function that returns 1 (or none, if the loader accepts that);
  - imports: none needed [unverified].
  - The XEX2 header: plain format (no encryption, no compression: our clones already use it, and both loaders accept
    it), the image base, the entry point, and the export and resource info the loader reads.
  - The loader's exact requirements come from `external/rexglue-sdk/src/system/xex_module.cpp` and the older PC build's copy
    (phase 0). The existing XEX code in `enemyclone.py` / `tools/hodxex` already reads and writes most of these
    fields.
- **Address slots:** the image is a few KB. Today's 1 MB slots from 0x86000000 (image, AI area, call table: ENEMY_DLLS
  6.4) allow 32 modules. A from-scratch image needs maybe 64 KB plus its call table ((code size + 0x10000) × 2), so
  smaller slots would allow far more. Every installed module still needs its own range.
- **Identity:** guest path `dll/enemy/dll_xxxxx.dll` (the proxy's 5-character shape), record name `DLL_XXXXX`, with a
  case flip per package as clones have now (`customenemies.clone_game_name`).
- **The runtime check:** the proxy registers modules only when `modules.txt` names the running rexruntime build, so
  every game update means a rebuild. A from-scratch module depends only on `PPCContext`'s layout, the
  `IModuleRegistrar` vtable, `PPCImageInfo` and one export. A looser check is a proxy design question for the Enemy
  Maker session (memory: proxy changes are that session's): for example "the runtime exports
  `ResolveIndirectFunction` and the image-info layout is a known one". [design option]

### 2.e Records, names, kill counts, portrait

- **Already from scratch except the record's starting values.** `customenemies._finalize` copies the base's
  EnemyParam record, then sets every editable field (HP, attack, defences, points, drops, soul, chances, the 11
  resistances, text entry +0x2A, compendium +0x4C / +0x4E, name +0x50).
- A from-scratch record needs defaults for the rest: +0 enemy id, +0x08 0, +0x28 0, +0x2E 0xFFFF, +0x4A 0xFFFF
  (ENEMY_DLLS.md 5.3). +0 is read by nothing found, but a new value could overrun a table sized for the official ids.
  The safe default is an id already in use, e.g. 66. [inferred, as today]
- Names and descriptions go into text groups 9/10, the portrait to `enemy_<index>.dds` (`_portrait` already turns a
  PNG into the DDS), and kills count at the record's own index (checked in the game for custom enemies, ENEMY_DLLS
  5.2). The limits (package slots 9, 10, 17-20; 10 records each; kill array u32[256]) stay.

### 2.f Packaging like official DLC, and what the proxy still does

```
<package>/
  dll/enemy/DLL_XXXXX.dll                 our minimal XEX (generated)
  data/enemy/EnemyParamNN.dat             its record
  data/enemy/DLL_XXXXX/p_xxxxx.opd, f_xxxxx.csr, c_xxxxx.col   its own art and animation file
  data/enemy/dictionary/enemy_NNN.dds     portrait
  data/text/textresNN_*.txrc              name and description
  data/stage/*_set.dat                    places DLL_XXXXX
  hodmods/<profile or "any">/harmonyrecomp_dll_xxxxx.dll + .json   the host library (native code)
```

- That is the official layout, plus the host library, which only a recomp needs. **Every file is the author's own**,
  so unlike clones (`customenemies.generated()` rebuilds those from the player's DLC on install) the whole enemy can
  travel inside a `.hodchapter`, and players need no DLC.
- **The proxy's job:** register the module (guest path → host library). Today's approval flow
  (`enemyproxy.approve_package`: SHA-256 of native code the player let in) and `modules.txt` sync stay as they are.
  Nothing else in the proxy is needed for a from-scratch enemy. The base-game clone machinery (bcx) is unrelated.
- **Not covered by this:**
  - own projectiles: shot DLLs are a separate module kind, registered at boot from their package (ENEMY_DLLS 5.1);
  - own sounds: cue ids index the game's banks;
  - online play: both players need the package and the proxy, as now.
  A first version uses the installed DLC shot types (`SHOTS`), or spawns a child enemy of its own as a projectile
  (the s119 spawn queue makes an object by name: ENEMY_AI.md §1.8).

### 2.g "Start from an existing enemy": optional helpers, never required

Each piece above has an empty start and an optional pre-fill:

| Piece | Empty start | Optional pre-fill |
| --- | --- | --- |
| Art | draw or import PNGs | import a base's pages (from the player's game, kept out of the `.hodchapter`, as base-game art is now) |
| Frames, pivots, hitboxes | the frame editor | copy a base's frames and hitboxes from its opd (`sprites.Opd`) as a start |
| Animations | the animation editor | copy a base's animation list and timings (`opd.records`) |
| Behaviour | presets ("Start from" already exists: `enemyai` presets) or blank | the base's own AI written down ("Its own AI", ENEMY_AI.md §1) as an editable script |
| Stats, drops, resistances | defaults | a base's record |

Pre-filled art and frames that come from the game are the player's own files. They are rebuilt on install like
today's generated folders and never shipped. The code is always ours (option i), whatever was pre-filled.

---

## 3. Phased plan

### Phase 0: research, no game

1. **The opd loader:** read the parse under `sub_823D2280` (from `sub_8225BF80`) and list every offset it reads. That
   settles section 0, the frame flag +32, the animation word +20, the page entry byte and the csr header bytes.
2. **The exe-called slots as a contract table:** for each of the 231 slots, its semantics from the 42 modules'
   consensus bodies (`vt_zombie.txt`, `map.tsv`).
   - Also: the base constructor's initial state, the destructor, the part record constructor and AddPart.
   - Also: every record the exe reads through returned pointers (vectors, parts, requests, descriptors).
   - Also: a scan of the exe for direct reads of DLL-object fields, not only vtable calls.
3. **The hurtbox:** how a player's attack finds the stand-in's body (which opd box, which list).
4. **The XEX loader:** the minimal XEX2 header and PE fields both SDKs' loaders require (`xex_module.cpp`), whether
   an entry point and imports can be absent, and how `GetProcAddress(1)` reads the export table.
5. **The image-info layouts:** confirm both `PPCImageInfo` layouts and the `PPCContext` offsets, and that a module
   importing only `ResolveIndirectFunction` loads. A host-only test: load the runtime's module path in a stub, or read
   the code.

### Phase 1: tools, offline and tested without the game

- `opd.py write()`: a full opd from a frame, part, hitbox and animation description. Tested by re-writing all 395
  shipped files from their parsed form and comparing every field the loader reads.
- A csr/col writer and an art packer (PNG frames → parts on 128x128 pages, 16-colour rows).
- A minimal XEX2 writer, checked by our own XEX reader and by the SDK loader's rules.
- The native enemy library (C++) and a host harness that drives it as the exe's push/pull does (like `vm_test.cpp`).
- The module build: LLVM only (freestanding if it works), one binary for both recomps if 2.c's switch works.
  Otherwise one build per recomp from the same source.
- Packaging: a new custom-enemy kind "own" in `customenemies` / `enemylib` (no base). Records from defaults, files
  from the author's project, the whole enemy shareable in a `.hodchapter` (a new chapter format number).

### Milestone M1: a dummy brand-new enemy (first game test, when the user allows one)

- Own art (one page), an opd with an idle animation of two frames and one hitbox, its own record and name.
- A module whose think does nothing but keep its attack descriptor on.
- **Checks:**
  - the log shows the module registered and loaded;
  - it stands and animates in its own colours;
  - touching it hurts;
  - it takes hits, dies and drops;
  - the kill counts at its own index and the compendium lists it;
  - a second stage works;
  - both recomps work.

### Milestone M2: movement

Gravity, a body box from hitbox 0, walking, turning at walls and ledges, all through the library calls and the exe's
probes (`hodai_game.h`). The face/flip convention is ours to define, because the art is ours.

### Milestone M3: AI compiled to C++

- The `enemyai` front end with a C++ back end; the same AI features as the VM (move, jump, anim, attack, shoot with
  the installed shot types, spawn, timers, sensors).
- The AI check reports what a from-scratch enemy can't do yet (own projectiles and sounds).
- The VM stays for clones and base-game copies.

### Milestone M4: the editor

- **Art:** import PNG frames (or draw in an external editor), colour rows, automatic packing onto pages.
- **Frames:** pivot, up to 4 hitboxes with their roles (body, attack), parts shown, onion skin. `sprites.Sprite.render`
  already draws frames.
- **Animations:** keys (frame, duration in 1/60 s), loop, a preview at game speed.
- **Behaviour:** the existing AI editor with "Build" compiling to C++ (no "interpreter" mode for these enemies).
- **Optional "Start from…" on each tab** (2.g).
- **Build:** one button, status like today's clone-kit line, with an LLVM-only kit set up from the clone-kit dialog.

### Milestone M5: later

- Own projectiles (from-scratch shot modules, `dll/shot`).
- Own sounds (banks: `music.py` already writes music banks).
- Bosses (boss flags +61..+63, the 0x8BF00000 slot question).
- Several sprite folders per enemy.

### What can be reused

- `sprites.py` (reader, renderer), `opd.py` (record shapes), `spritepages.py` (indices ↔ PNG).
- `customenemies` (records, text, portrait, set-file names, package slots, name hashing and clash checks).
- `enemyproxy` (modules.txt, approval).
- `enemymodule` (build commands, import checks, privacy scan), `clonekit` (downloads and checks of the LLVM zip).
- `enemyai` (front end, presets, checks), `hodai_game.h` (probe logic), the shot request code in `hodai_engine.cpp`.
- The research in ENEMY_AI.md §2-§3 (object layout, services, queues, slots).

### Risks

- An exe expectation outside the mapped contract (a direct field read, an initial value, a record shape). Mitigation:
  phase 0 step 2, the host harness, and M1 kept tiny.
- Opd fields the loader needs that the survey can't explain (section 0). Mitigation: phase 0 step 1.
- XEX loader strictness. Mitigation: phase 0 step 4; our clones already prove a plain XEX2 loads.
- Freestanding or single-binary builds not working. Fallback: per-recomp builds with Microsoft's libraries, as now
  (heavier kit).
- Address-slot budget across installed levels (32 today).
- A game update changing the runtime: rebuilds are needed while the proxy's runtime-stamp rule stays.
- Hurtbox unknown: an enemy that hurts but can't be hit would show in M1.

---

## 4. Open questions for the user

1. **The enemy library:** is our own C++ reimplementation of the DLC enemy library's contract the "engine" for
   from-scratch enemies? The AI calls it and the exe's services every time. The alternative, borrowing the library
   code from the player's DLC, is what makes today's enemies "not brand-new".
2. **Real PPC code:** must the package also run on real hardware or an emulator, like official DLC (option ii: real
   PPC in the XEX, full kit, much more work)? Or is HarmonyRecomp with the proxy enough (option i: the XEX holds only
   addresses)?
3. **Author's kit:** is an LLVM-only kit (about 150 MB, no Microsoft download) acceptable as the requirement for
   making from-scratch enemies? Players need nothing extra.
4. **Projectiles:** until own shot modules exist (M5), may a from-scratch enemy fire the installed DLC's shot types,
   or should it only spawn its own child enemies as projectiles?
5. **The proxy's runtime check:** may it be loosened for from-scratch modules (layout and export check rather than
   exact time stamp), so game updates don't force rebuilds? (A change for the Enemy Maker session.)
6. **Address slots:** smaller guest slots for from-scratch images (more enemies installed at once)? Changing the
   scheme touches the clone path's checks too.
7. **Clones and the VM after M3:** keep both as the optional helpers they become, or retire the bytecode path once
   AI-to-C++ covers it?
8. **First game test:** when the test lock allows, may M1 (the static dummy) be the first one?


## User decisions (2026-11-15)

1. Our own DLC-style library (written by us, no copied DLC code) counts as the engine the AI calls.
2. Packages must also run on real Xbox 360 hardware and emulators, like official DLC: the enemy is real PowerPC guest code in a real XEX (option ii), recompiled for HarmonyRecomp through the same pipeline as clones.
3. Authors need an LLVM-only toolchain if at all possible.
4. No shooting until from-scratch enemies have their own projectiles.


---

## Phase 0 results (2026-11-15)

Static research and offline tool runs only. The game was not launched. Nothing in the repo's code changed. Tags as
above, plus **[tested]**: run here, offline. Scratch evidence is in the session scratchpad, `scratch_enemy/`:

| Folder | What it holds |
| --- | --- |
| `opd_loader/` | disassembly dumps, `hdr_survey.txt`, `check_claims.txt` |
| `contract/` | `scan_exe.py`, `exe_scan.txt` / `.json`, `build_contract.py` |
| `llvm_ppc/` | ABI scans, `t1.c` and its IR, `guest.ld`, the lld link test |
| `xex_proto/` | `make_xex.py`, `run_codegen.py`, generated code, the two host libraries |

The machine-readable contract is `docs/research/enemy_contract.json`.

### P0.0 Short answers

- **Can our own XEX go through the clone pipeline? Yes [tested].**
  - `xex_proto/make_xex.py` writes an XEX2 DLL from nothing: hand-assembled PPC, our own PE and XEX2 writer, a
    309-slot vtable, export 1, `.pdata`.
  - Both recomps' codegens accepted it (Dojutsu `rexgluerd.exe`, and the clone kit's HarmonyRecomp v0.6.0
    `rexglue.exe`) and produced correct C++ for every function.
  - `hodlib/enemymodule.build()` then built a host library from it for **both** recomps, unchanged (10 KB and
    15 KB).
  - The only runtime import is `ResolveIndirectFunction` (Dojutsu adds a perf counter).
- **Can the portable LLVM emit Xbox 360 PPC? No, not as installed [tested].**
  - The three LLVMs on this PC have no PowerPC back end (`llc --version`: AArch64, ARM, BPF, NVPTX, RISC-V, WASM,
    X86). This covers `toolchain/clang+llvm-20.1.8`, the clone kit's LLVM 20 and `C:\Program Files\LLVM`.
  - clang can still produce PowerPC IR, and ld.lld links 32-bit PowerPC ELF objects. Neither can make machine
    code.
  - Even with a PowerPC LLVM, its 32-bit SVR4 ABI differs from the Xbox 360's in ways that need thunks (P0.4).
- **The `.opd` is fully specified (P0.1).** The loader checks one byte (0x08 = 0x0F). Section 0, the frame flag,
  the animation word and all the tails are never read.
- **The contract has no hidden parts (P0.2).**
  - The exe touches the DLL object only through vtable slots; a scan found no direct field reads.
  - The hurtbox is the attack descriptor's box: the current frame's opd hitbox 0. One box both hurts and is hit.
- **Real hardware needs a modded console (P0.3).** An unsigned XEX never loads on a retail Xbox 360.
  - Xenia does no signature checks: rexglue's loader is Xenia's code and checks none.

### P0.1 The .opd format, complete (with .csr and .col)

The real parser is `sub_823CC0B0`, reached through the "opd" type handler `sub_823CB8A0` → `sub_823CD9E0`.
- `sub_823D2280` (named in phase 0's step 1) only lowercases the path, queues it, and hashes the stem (FNV) into the
  instance.
- `.col` is parsed by `sub_823CBD10` and `.csr` by `sub_823CBE18`.
- Sprites, pages and palettes are found **by file stem, not by path** [seen 823D2440-823D25D8, 823CC4A4,
  823CC7C4], and frame textures are cached under `"%s%04x%04x%c"` built from the stem.
- So **every `p_`/`f_`/`c_` stem of a from-scratch enemy must be unique game-wide**, e.g. `p_zz<id>`. Two different
  files with the same stem would share data. 11 stems already collide between shipped folders [data].

**Header (big endian):**

| Off | Field | Read? | Write |
| --- | --- | --- | --- |
| 0x00 | magic `03 74 "950508"` | no | as shipped |
| **0x08** | version | **yes: must be 0x0F**, else the sprite silently loads empty [823CC130] | 0x0F |
| 0x18 | u16 section count | no | 5 |
| 0x20 | u32 file size | no | real |
| 0x24/0x28 | section 0 offset/size | no | real |
| **0x2C / 0x34 / 0x3C / 0x44** | offsets of sections 1-4 (from file start) | **yes** [823CC328/594/8D4/A00] | real |
| 0x30/0x38/0x40/0x48 | section sizes | no | real |
| everything else | | no | 0 |

**Sections:**

- **Section 0** is never read [seen: the header pointer is used only at +0xC/+0x14/+0x1C/+0x24]. Write it empty or
  as 196 zero bytes.
- **Section 1 (palette).** +5 u8 length and +6 the `.col` file name are read; no extension is added
  [823CC334-823CC404]. Write `00 08 00 08 04`, length, name, then zeros to 232 bytes.
- **Section 2 (pages).** +0 u16 count; entries from +0x10, 38 bytes each.
  - Each entry: +0 u8 length, +1 name. ".csr" is appended when missing.
  - The rest of each entry (17 tail bytes, w/h, the 1/0 byte) is not read; the page size comes from the `.csr`.
  - The game also asks for `<stem>_idx.dds` + `<stem>_uv.uvb` and draws from them when both exist
    [823CC244, 823D2690]. Never ship such a pair.
- **Section 3 (frames).** +0 u16 count; records from +0x10. Each record is the 45-byte frame record, then 8 bytes per
  hitbox, then 22 bytes per part.

**Frame record (45 bytes):**

| Off | Field | Read? |
| --- | --- | --- |
| +0 | str16 name | no |
| +28 | u32 | no |
| **+32** | flag byte | **no** |
| **+33 / +35** | s16 ox, oy (pivot) | **yes** |
| **+39** | **u16** hitbox count | **yes** (+39 must be 0 below 256) |
| **+41** | u16 part count | **yes**: 0 parts makes the getter return null; avoid |
| rest | | no (write 0) |

- **Hitbox (8 bytes):** s16 x, s16 y, u16 w, u16 h. The box relative to the pivot is (x − ox, y − oy). Flip bit 2
  mirrors it around ox and flip bit 1 around oy [823D34E0].
- **Part (22 bytes):**
  - read: s16 x, s16 y; u16 page; u16 u, v, w, h; u8 palette row; u8 flip (bit 2 = mirror, bit 1 = upside down);
  - not read: the 6-byte tail;
  - index-0 pixels stay transparent;
  - keep u + w ≤ 128 and v + h ≤ 128 (no bounds check);
  - w and h are rounded up to even when drawn.

**Section 4 (animations):** +0 u16 count; records from +0x10. Each is a 39-byte record, then 21 bytes per key.
- Record: +0 name (not read); **+16..+32, including the "u16 1 at +20", not read**; **+33 u16 key count**, read.
- **Looping is not in the file.** SetAnim `sub_823D1F10` takes the loop flag and a mode (1 forward, 2 reverse)
  from the caller, i.e. from the DLL's part record.
- **Key (21 bytes):**
  - +0 u16 frame and +2 u16 duration (1/60 s): read;
  - **+5 / +7 s16 dx, dy: a per-key draw offset, read** [823D30FC] (0 in every shipped key);
  - the rest is not read. Write the shipped tail.
- Avoid animations with 0 keys and keys of 0 duration.

**`.csr` page:**
- 0x08 version: 0 = one image at 0x230; 2 = 128×128 tiles in a row; anything else draws blank.
- 0x20/0x22: u16 w/h, must be 128/128.
- 0x24: depth (0 = 4 bpp, high nibble = left pixel).
- Nothing else is read. Write `03 74`, zeros, `00 80 00 80 00 00 08 08` at 0x20, zeros to 0x230, then 8192 bytes of
  pixels (8752 bytes in all).

**`.col` palette:**
- 0x08 must be 6, else the palette has no data.
- 0x1F: channel depth (0 = 8-bit, 1 = 6-bit, 2 = 5-bit).
- Then exactly 4096 entries **B, G, R, T**. T is a transparency level 0..15 (alpha = 255 − T·17), not padding:
  write 0 for opaque colours.
- The file is 16 416 bytes.

**Validation:** only the three version bytes above. A wrong one loads empty and doesn't crash.

### P0.2 The enemy contract

Full table: `docs/research/enemy_contract.json`. It holds:
- 309 slot records: slot, vt offset, name, kind, fields, args, return, exe callers and call sites, when, which DLC
  modules override it, the library body, evidence;
- the initial state, 11 record layouts, the direct-read scan, the hurtbox, the minimum dummy and the open questions.

Built by `contract/scan_exe.py`, which reads every exe call site that loads stand-in + 62424, plus the zombie's
library bodies.

- **How the exe drives it** [seen]: push state in, call one slot, pull state back. Each push/pull block is gated by
  s302 `ShouldSync(phase, bit)` over the six masks +17568..+17588. The JSON lists the push and pull bits.
- **Called slots by kind (231):**

  | Kind | Count |
  | --- | --- |
  | part getters | 55 |
  | getters | 47 |
  | setters | 33 |
  | vector getters | 15 |
  | service setters (exe function pointers, first non-null wins) | 12 |
  | mailbox takes | 5 |
  | hooks | 16 |
  | rest | small groups (struct-return getters, iterators, ...) |

- **The hooks**, with exe arguments:

  | Slot | Name | Arguments | When |
  | --- | --- | --- | --- |
  | s1 | OnCreated | | right after export 1 |
  | s2 | Init | | once, phase 9, after s89 spawn number and s146 resistances. Afterwards the exe walks the DLL's part lists and builds one sprite per part from s92(part +88) and the part's +0 animation |
  | s3 | OnActivate | | after s82, the patrol box |
  | s4 | | r4 = the placer's or spawner's value (meaning unknown) | at placement |
  | s5 / s6 / s7 | per-frame updates | f1 = dt | phases 4, 0, 1 |
  | s8 / s9 | draw callbacks | | only when part flags +30/+31 are set |
  | **s10** | Release | | **must destroy the object** (through s307 → vt[0](this, 1)); afterwards the exe clears its pointer and unloads the module |
  | s31 | OnDamaged | r4 = box id or −1 | on damage |
  | s32 | OnDied | r4 = box id or −1 | after the exe's own kill `sub_82247990` (drops, kill count, score) |
  | s38 | link query | | called on *another* enemy's object |
  | s81 | OnReset | | phase 5 |
  | s83 | | | online boss messages |
  | **s92** | | r4 = index | **must return a path for every part's resource index** |
  | s103 | | | optional sound bank name |

- **Initial state** [seen: factory `sub_884113E8`, base constructor `sub_88412B28`].
  - The factory stores allocate/free in module globals **before** allocating, calls `allocate(size)` (r3 only),
    sets the vtable at +0 and the name at +56, and zeroes its own fields from +17600.
  - Non-zero base fields:

    | Offset | Value |
    | --- | --- |
    | +20 | −1.0f |
    | +52 | −1 |
    | +484 | 1 (use descriptor boxes) |
    | +564 | 1.0f |
    | +17380 | this+740 |
    | +17384 | this+9060 |
    | +17388 | 100.0f |
    | +17404, +17452, +17532, +17596 | −1 |
    | six sync masks +17568..+17588 | −1 |
    | one byte per entry in the 16 × 1040-byte block at +740 | 1 |

  - Every vector starts empty: {+4 first, +8 last, +12 end}, with memory from the exe's allocator.
  - The object must reserve the 16 640-byte block at +740: the exe copies a sprite-layer mirror in and out of it
    every frame.
- **Records the exe reads or writes through returned pointers:**
  - the 132-byte part (anim, flags, flip, visible, scale, offsets, resource index, a +108 vector of 16-byte frame
    hitboxes that the exe fills and grows);
  - the 52-byte attack descriptor (+0 box id, written by the exe; +4 part; +8 list; +24 part HP and +28 disabled,
    written by the exe);
  - shot 60 B, spawn 68 B, sound 12 B, the 40/56/60/56/88/100-byte queues (the exe empties them by setting
    last = first);
  - attack-shape pop iterators s104-s106 (rect 36 B, circle 32 B, quad 52 B);
  - the probes and mailboxes.
  The JSON has the field tables.
- **Direct field reads: none** [data: 140 exe functions with displacement 62424 scanned; every access to the object
  is a vtable call].
- **The hurtbox: there is no separate one** [seen chain, flag bits inferred].
  - Each frame stand-in vt+156 → `sub_82256B88` registers one box per enabled descriptor (+28 == 0, s40 true): the
    **current opd frame's hitbox 0** of the descriptor's part (index 1 as a fallback).
  - Its flags are the frame's | (+476, or 0x40000009 when +476 is 0). 0x40000000 is the enemy category,
    bit 0 = hurts on touch and bit 3 = can be hit [inferred].
  - Player hits come to stand-in vt+48 → `sub_82254240` → the exe damage code `sub_82246DF0`.
  - When s40 is false the exe falls back to boxes from every sprite's type-1 hitboxes.
- **Minimum for the M1 dummy:**
  1. The factory, the base state, and all 231 called slots (empty hooks are `blr`).
  2. s11 name, s92 path, s302, and s10 destroying the object.
  3. Init: `AddPart(list 1, anim 0, loop mode, resource 0)`; descriptor +17456 = 0, +17460 = 1, +17480 = 0; +476 = 0;
     gravity +553 = 1 and a feet-point or rect mailbox if it should stand on the floor.
  4. Every frame it shows has a hitbox 0.
  5. The exe does animation, damage, death, drops and the kill count (the compendium).
- **Open:**
  - when a dead enemy is removed, and whether the exe hides its sprites (the zombie hides its own parts on death);
  - the exact flag bits;
  - the s4 argument;
  - many mirrored scalars;
  - the sprite-layer block;
  - who calls stand-in vt+120 / vt+76;
  - whether the exe's vector-grow `sub_8225B578` uses the same heap as the allocator passed to the factory.

### P0.3 The XEX

**What both loaders require** [seen: `external/rexglue-sdk/src/system/xex_module.cpp`, `user_module.cpp`; the older PC build's
copy is the same code]:

- **XEX2 header:**
  - magic `XEX2`; `header_size`; `security_offset`; the optional headers.
  - FILE_FORMAT_INFO (0x3FF): encryption 0, compression 0 is accepted. Encrypted (AES with the retail or devkit
    key) and basic or normal compression also load.
  - IMAGE_BASE (0x10201), or the security info's load address.
  - ENTRY_POINT (0x10100): optional. When present the runtime runs it as DllMain.
  - Module flags 0x9 (title | DLL), as DLC uses.
- **Security info:**
  - `image_size`, `load_address`, the export table address (+0x160);
  - page descriptors (+0x180 count, then {u32 (pages << 4) | type, SHA-1}), with 64 KB pages in the
    0x80000000 range; type 1 = code, 2 = data, 3 = read-only;
  - the code range is the union of code pages.
  - **No RSA signature, header digest or page hash is checked.**
- **Image:**
  - it must start with `4D 5A 90 00`: `is_valid_executable()` compares the first word with 0x00905A4D;
  - PE magic, Machine 0x01F2 (POWERPCBE), Characteristics with 32BIT_MACHINE, a 0xE0-byte optional header with
    magic 0x10B, Subsystem 14 (Xbox);
  - the sections give the binary sections (executable = IMAGE_SCN_MEM_EXECUTE);
  - **the codegen also requires the exception directory (`.pdata`) to be non-empty**. Dojutsu's
    `phase_register.cpp` fails with "Exception DataDirectory not found" otherwise. Entries are {BeginAddress,
    PrologLength:8 | FunctionLength:22 | ThirtyTwoBit:1 | ExceptionFlag:1}. That is also how codegen learns every
    function start, so a generator that writes `.pdata` for every function settles ENEMY_DLLS 6.3's "functions
    reached only through tables" risk.
- **Export 1:** `GetProcAddress(ordinal)` reads the **XEX export table** first: {magic[3], modulenumber[2],
  version[3], imagebaseaddr = base >> 16, count, base ordinal, ordOffset[] = address − (imagebaseaddr << 16)}. The
  runtime hands out a thunk when the address is a registered function. A PE export directory (EXPORTS_BY_NAME) is
  the fallback. DLC modules carry the XEX table, magic words `48000000 00485645 48000000`.
- **Imports:** none needed. With no import library, codegen has no thunk range, which is fine [tested].
- What DLC modules hold beyond that: RESOURCE_INFO (an XDBF blob named for the title), CHECKSUM_TIMESTAMP,
  STATIC_LIBRARIES, SYSTEM_FLAGS, TITLE_WORKSPACE_SIZE, an xboxkrnl import library (75 imports for their CRT),
  `.edata` / `.idata` / `.XBLD` / `.reloc` sections. The runtime needs none of them.
- **Prototype [tested]:** `xex_proto/make_xex.py` (≈170 lines) writes such a DLL.
  - Layout: base 0x86F00000; page 0 holds the headers, `.rdata` (vtable, name, export table) and `.pdata`;
    page 1 `.text`; page 2 `.data`; 0x30000 bytes in all.
  - Our reader (`enemyclone.headers`) and both codegens load it.

**Real Xbox 360 hardware** [external knowledge; not verified here, no hardware]:

- **Retail consoles:** the kernel loads only XEX files signed with Microsoft's RSA key, with valid header and page
  SHA-1 digests. Retail images are also encrypted with the retail key. DLC content arrives in LIVE/PIRS packages
  signed by Microsoft, plus a license. **A self-made enemy DLL can't run on an unmodified retail console**, whatever
  we write.
- **Devkits** load XEX files signed with the devkit key, which only Microsoft's tools hold.
- **Modded consoles** (RGH/JTAG running a patched kernel, e.g. XeBuild's freeBOOT patches, usually with DashLaunch):
  the RSA and content signature checks are patched out, so unsigned, unencrypted, uncompressed XEX files load. That
  is how homebrew is distributed. Several things follow:
  - Our XEX should still carry correct SHA-1 page digests and a correct header digest, so that the RSA check is the
    only thing a patch has to skip. Phase 1 has to get the digest chain right from a reference such as xextool's
    documentation; [unverified] which checks each patch set skips.
  - The package must be an STFS content package. For a modded console that is a CON package, or the folder layout
    its tools accept. Modified DLC also needs the license checks bypassed, which those kernels do.
  - The base addresses must be free in the real title's memory map. 0x86000000-0x87F00000 is in the image range
    (0x80000000-0x8FFFFFFF, 64 KB pages), next to the DLC slots [inferred: free, since no shipped module uses it].
  - No kernel imports means no import-resolution risk.
- **Xenia** loads unsigned, unencrypted XEX files: rexglue's loader is derived from Xenia's and checks no signature or
  digest. Xenia reads content as folders. Unlike the recomps, Xenia runs the guest PPC itself (its JIT), so it tests
  our real guest code independently of the recompiler.
- **What we can promise:** the package runs on HarmonyRecomp and in an emulator, and on modded consoles once the
  STFS/CON packaging exists. A retail console can't run it, and official DLC on retail runs only because Microsoft
  signed it.

### P0.4 PowerPC code from LLVM

**The Xbox 360 guest ABI, from real code** [seen in the exe and in DLL_R43ZM]:

- Integer arguments in r3-r10, floats in f1.., results in r3 or f1.
- Floats seem to use up integer argument positions, as in 64-bit ELFv1 [inferred from one callee, `82227B70`].
- Prologue: `mflr r12; stw r12,-8(r1)`, non-volatile registers saved with **64-bit `std`** below the entry stack
  pointer (or `bl __savegprlr_N`), then `stwu r1,-N(r1)`.
- Frames are multiples of 0x10, at least 0x60. Callees write argument homes into the caller's frame at +0x10..+0x4F,
  and arguments 9 and up sit at +0x50, +0x58 in 8-byte slots.
- r13 is the thread pointer and is never written. There is no TOC: r2 is almost unused.
- Pointers are 32-bit (`lwz`/`stw`). Addresses are built with sign-extending `lis`, which is harmless: the
  recompiler computes every address from the low 32 bits [seen in generated code].
- Vtables hold raw code addresses: `lwz r11,0(r3); lwz r11,N(r11); mtctr r11; bctrl`. No function descriptors.

**LLVM:**

- **No PowerPC back end on this PC** [tested]. A PowerPC-capable clang means building LLVM with `PowerPC` in
  `LLVM_TARGETS_TO_BUILD`, or a bundle that ships every target, e.g. Zig's `zig cc`. Both mean a download, so it's
  the user's call.
- ld.lld itself handles 32-bit PowerPC ELF [tested]:
  - hand-made objects link at 0x88080000 with no dynamic relocations;
  - `llvm-objcopy -O binary` gives a correct flat image;
  - high/low address halves resolve;
  - far calls into the exe get `__LongThunk_` (lis/addi/mtctr/bctr);
  - `--emit-relocs` keeps the relocation list.
- **lld-link has no PowerPC** [tested]. So we write the PE + XEX2 wrapper ourselves. The prototype above is most of
  it.
- **Where LLVM's 32-bit SVR4 code (`powerpc-unknown-linux-gnu`) differs from the Xbox ABI** [inferred; can't be run
  without a back end]:
  1. Exe callees write up to 0x58 bytes into their caller's frame; an SVR4 caller reserves 8. Every call from our
     code into the exe needs a thunk that builds an Xbox frame.
  2. LLVM's 32-bit code saves r14-r31 with `stw`, losing the upper halves the exe keeps in them. Every entry point
     the exe calls needs a thunk that saves them with `std`.
  3. Structs by value, `long long` and varargs are passed differently: forbid them across the boundary.
  4. The float position rule may differ: generate thunks per signature.
  5. Jump tables: codegen recognises only 4 table shapes, so build with `-fno-jump-tables`.
  6. 64-bit math needs `__divdi3`-style helpers and the compiler emits memcpy/memset on its own. We'd need a tiny
     runtime of our own.
  7. r2 and r13 must stay untouched: `-msdata=none` and a post-link check.
  Recommended flags, for the record: `--target=powerpc-unknown-linux-gnu -mcpu=ppc -O2 -ffreestanding -fno-pic
  -fno-jump-tables -mno-altivec -fno-exceptions -fno-unwind-tables`, then `ld.lld -T guest.ld -static -nostdlib
  --emit-relocs` (script in `llvm_ppc/guest.ld`).
- **The alternative this phase found: no compiler at all for guest code.**
  - The prototype shows that a ~40-line assembler for the instructions we need, plus our XEX writer, produces code
    the codegen recompiles correctly [tested].
  - The enemy library is mostly trivial: 272 of the zombie library's 309 slots are one-line field accessors, which a
    generator can emit straight from `enemy_contract.json`. About 35 bodies need real code: constructor,
    destructor, vector append, AddPart, sync masks.
  - The AI already compiles to a small instruction set (the VM's). A Python back end that emits Xbox-ABI PPC for it
    is the "AI to C++" transpiler of the old plan, aimed at PPC instead.
  - All of it follows the Xbox ABI exactly: `std` saves, Xbox frames, no thunks.
  - Authors then need no compiler for the guest side. LLVM is needed only on the host side (P0.5).

### P0.5 Recompiling it for HarmonyRecomp

- **Yes, the codegen takes our XEX as it takes DLC DLLs** [tested]. Pipeline used:
  1. `make_xex.py` writes the XEX;
  2. a manifest (the game's `default.xex` as entrypoint plus its config, and our module under `[[modules]]`, exactly
     as `enemymodule.build` writes it);
  3. `rexglue -f codegen manifest.toml` runs in 17 s for either SDK (most of it the entrypoint pass);
  4. `enemymodule.build()` replays the reference module's compile and link from the recomp's `build.ninja`.
  `build()` with `base=None` already works for a module that isn't a clone.
- **Config needed:** none beyond today's clone manifest.
  - Function starts come from our `.pdata`, so no `module_functions.toml` is needed.
  - The Dojutsu profile needs `function_table_region_base` and the REX_FUNCTION_TABLE_BASE patch, as clones do;
    codegen picked 0x8AD60000 on its own, and `build` moved it to slot + 0xA0000.
- **Generated code check:** our two calls through function pointers became `REX_CALL_INDIRECT_FUNC`, the direct call
  a C call, and `lfs` a float load. DllMain was named `xstart`, which is fine.
- **One build per recomp stays:** the two SDKs' module interfaces differ (`PPCImageInfo`). The XEX is the same for
  both; only codegen and compile run twice.
- **What the host build needs on the author's machine:** the codegen (in the clone kit, 18 MB with its MSVC
  runtime DLLs), the SDK headers and `rexruntime.lib`, clang/lld-link (LLVM), and **Microsoft's C++ headers and
  libraries**. The generated code includes the SDK's `rex/ppc.h`, which pulls in `<atomic>`, `<unordered_map>`,
  `<string_view>`, Tracy and simde, and the module links vcruntime and the UCRT.
- **The LLVM-only route** [unverified; Phase 1 experiment]:
  - Our guest code uses a known small instruction set, so its generated C++ uses a small set of macros.
  - We replace the generated `hodmod_init.h` with our own freestanding header: the `PPCContext` layout and
    REX_LOAD/STORE/CALL macros copied from the SDK, which is BSD-3 licensed, so that is allowed with the notice.
  - Then compile with clang `-ffreestanding -nostdlib`, give it our own `_DllMainCRTStartup`, and link with
    lld-link against an import library for `ResolveIndirectFunction` made by `llvm-dlltool`.
  - Authors would then need the codegen exe plus LLVM, and no Microsoft download.
  - The risk is that our header drifts from the runtime's `PPCContext`. Check the layout against each SDK at build
    time, e.g. with static asserts generated from the kit's headers.

### P0.6 Smoke tests we can't run ourselves (hardware, emulators)

We run none of these; the user or a tester would.

1. **Offline, here:**
   - our XEX reader and a strict validator: every loader rule in P0.3, `.pdata` covering every symbol, the export
     table, digests;
   - both codegens with zero analysis errors for our module;
   - both host builds;
   - a host harness that drives the recompiled library through the 231 slots as the exe's push/pull does (like
     `vm_test.cpp`).
   - Optional: a tiny Python PPC interpreter for our instruction set, which would let the guest library and AI be
     unit-tested with no recompiler at all.
2. **HarmonyRecomp in the game** (M1, when the user allows a launch): the M1 checks below, on both recomps.
3. **Xenia** (only if the user already has it, with their own copy of the game and DLC; no download from us):
   - put the package folder in Xenia's content folder;
   - start a stage that places the enemy;
   - check Xenia's log for the module load (`XexLoadImage` of `dll\enemy\DLL_XXXXX.dll`), no "unimplemented
     instruction" or invalid-access lines, and the same behaviour as in the recomp.
   This is the only test of our real PPC code without the recompiler.
4. **A modded console** (a tester with an RGH/JTAG console only; we can't test it):
   - needs STFS/CON packaging, which is a later milestone;
   - same checks as in Xenia, plus that it loads at all: the patched kernel accepts our header and digests, and the
     base address is free.
   Document it as "untested on hardware" until someone reports back.

### P0.7 Updated plan for option ii

**Architecture (option ii, decided by the user):**

- A real XEX2 per enemy, holding real PPC guest code. All of it is ours:
  - the factory;
  - the enemy library (generated accessors plus a handful of hand-written routines);
  - the AI compiled to PPC.
- Both recomps' codegen plus a host compile turn it into the host library, which ships in the package next to the
  XEX. The proxy only registers it.
- On Xenia or a modded console the same XEX runs as is.

**Phase 1: tools, offline:**

1. `opd.py write()`, plus csr/col writers and an art packer (P0.1 spec).
   - Tested by rewriting the 395 shipped files and comparing every field the loader reads.
   - Unique stems.
2. **Guest toolchain:** depends on decision 1 below.
   - *Default:* our own PPC assembler and linker in Python (`hodlib/ppcasm.py`), a PE + XEX2 writer
     (`hodlib/xexwrite.py`, from the prototype), `.pdata` for every function, optional correct SHA-1 digests.
   - *Alternative:* C through a PowerPC-capable LLVM with ABI thunks.
3. **The enemy library in guest code:**
   - accessors generated from `enemy_contract.json`;
   - hand-written (assembly or the emitter's IR): factory, base constructor, destructor through the stored free,
     vector push and clear with the exe's allocator, AddPart, ShouldSync, the mailbox takes, the iterators, s92/s11.
   - Our own code from the contract; no DLC bytes.
4. **Validators:** an XEX lint (P0.3 rules), a PPC subset check (no r2/r13, no VMX, Xbox frames), zero codegen
   analysis errors.
5. **Host build:** `enemymodule.build(base=None)` per recomp, as tested.
   - Then the LLVM-only experiment: our freestanding header, no Microsoft libraries.
6. **Harness:** drive the host library (or a Python PPC interpreter) through Init, think, damage, death and Release
   the way the stand-in does.
7. **Packaging:** a new custom-enemy kind "own" (records from defaults, no base, whole enemy in a `.hodchapter`).
   Address slots as today; a from-scratch image is about 0x30000 bytes.

**Milestone M1, the static dummy** (first game test when the user allows it):

- **Assets:** own art (one 128×128 page, our own col), an opd with a two-frame idle animation, hitbox 0 on both
  frames, unique stems.
- **Records:** its own EnemyParam record from defaults (an existing id such as 66), name and description, portrait.
- **Code:** a real XEX2 with real PPC:
  - factory and base state;
  - all 231 called slots;
  - Init: AddPart(list 1, idle, loop, resource 0); descriptor part 0, list 1, enabled; +476 = 0 (hurts on touch,
    hittable); gravity and a rect mailbox so it stands on the floor;
  - think: empty;
  - s32: hide the part;
  - s10: delete.
- **Pipeline:** our XEX → both codegens → both host libraries → package + `modules.txt`.
- **Checks:**
  1. both codegens report 0 analysis errors for the module;
  2. the game log shows the module registered and loaded;
  3. it stands and animates in its own colours;
  4. touching it hurts;
  5. it takes hits, dies, drops;
  6. the kill counts at its own index and the compendium lists it;
  7. a second stage works;
  8. both recomps work;
  9. optional: the same package in Xenia, if the user has it.

**After M1:** milestones M2 (movement), M3 (AI → PPC back end from the `enemyai` front end, no shooting: user
decision 4), M4 (editor), M5 (own shot modules first, then sounds, bosses) as before. Each from-scratch build also
goes through the XEX lint and both codegens.

**Risks:**

- **Guest compiler:** no PowerPC LLVM here.
  - With the Python emitter: the AI's expressiveness is limited to our instruction subset (fine for the VM's feature
    set).
  - With LLVM: a custom or third-party build, and ABI thunks whose correctness only a PowerPC back end can confirm.
- **Contract gaps** (P0.2's open list), especially when a dead enemy is removed and the flag bits. M1 is tiny for
  this reason.
- **Unique-stem rule:** a clash silently shares sprite data.
- **Host build weight:** until the LLVM-only header works, authors need the full clone kit plus Microsoft's
  components (as for clones today).
- **Hardware:** unverifiable by us.
  - The digest chain, the patched kernels' rules and STFS packaging are external knowledge.
  - The address range is inferred free.
  - Retail consoles are impossible by design.
- **Runtime stamp rule** in the proxy: every game update needs a rebuild (unchanged from clones).
- **Address-slot budget:** 32 slots shared with clones.

**Decisions needed from the user:**

1. **How authors write guest code:**
   - (a) **recommended:** our own Python PPC emitter and assembler. The library is generated and hand-written once by
     us; the AI is compiled to PPC by the editor. Authors need no compiler for the guest side.
   - (b) C through a PowerPC-capable LLVM. That LLVM doesn't exist on this PC: it means a custom LLVM build, or a
     download such as Zig, plus ABI thunks. More flexible for power users, heavier and riskier.
2. **Host build:** accept the clone kit (with Microsoft's components) for M1, and try the LLVM-only freestanding
   header in Phase 1? Or require LLVM-only before M1?
3. **Hardware scope:**
   - Is "runs in Xenia; on modded consoles once packaged as CON" the target? Retail consoles are impossible without
     Microsoft's signature.
   - Should STFS/CON packaging be planned (after M1), or is the XEX-level compatibility enough for now?
4. **The M1 game test** when the test lock allows (and Xenia too, if the user has it).


## User decisions after Phase 0 (2026-11-15)

1. Enemy code comes from our own generator: library accessors generated from the contract, and the AI compiled straight to PowerPC by our own small assembler. Authors need no compiler.
2. M1 uses the existing clone kit for the host build; an LLVM-only host build is tried in Phase 1.
3. Hardware target: HarmonyRecomp first, with real PowerPC that Xenia can run; modded-console packaging is planned after M1.
4. M1 may be tested in the game on both recomps once built, through the shared lock.


## Phase 1 / M1 results (2026-11-15)

Built and tested offline. The game was not launched; the M1 game test waits for the shared lock (steps in P1.6 and in
the owed-tests list). Tags as above. Nothing here is user-visible in the editor yet (no CHANGELOG line).

### P1.0 Short answers

- **A brand-new enemy can now be made end to end with our own tools [tested offline].** "Gloop", the M1 dummy, has its
  own art (drawn with PIL), its own `.opd`, page and palette, its own record, name, text and portrait, and its own
  code: a real XEX2 holding real PowerPC from our generator, accepted by both recomps' codegens and built into host
  libraries for both. Not one byte comes from the game or a DLC module.
- **Both codegens report 0 analysis problems for our module** and generate all 315 functions. Every "unresolved" line
  in their logs is in the game's own entrypoint (0x822xxxxx-0x826xxxxx).
- **Host builds (the clone-kit path):** Dojutsu (its source tree) 22.5 s, HarmonyRecomp v0.6.0 through the clone kit
  19.7 s; about 17-19 s of each is codegen. Host libraries of 69 632 and 67 072 bytes. Their only import is
  `ResolveIndirectFunction` (Dojutsu adds its perf counter), as in phase 0.
- **The generated library behaves exactly like the DLC library** for every slot it implements. A differential test
  runs our code and the Origins zombie library's code side by side on our PowerPC interpreter: 783 accessor runs and
  108 runs of the hand-written routines on random state, 0 differences. The zombie is only a test oracle, unpacked
  from the player's own DLC at test time.

### P1.1 What was built (`tools/hodlib/scratch/`)

| Module | What it does |
| --- | --- |
| `opdfile.py` | `.opd` model; writer from scratch (frames, pivots, up to 4 hitboxes, parts, animations with per-key dx/dy); reader that keeps every unread byte; `loader_view()` of exactly what the game reads. 0x08 is always 0x0F |
| `csrcol.py` | `.csr` pages (128x128, 4 bpp, version 0) and `.col` banks (0x08 = 6, the depth byte, B,G,R,T entries) |
| `artpack.py` | RGBA frames -> parts of at most 128x128 (even sizes) -> 15-colour rows (exact up to 15 colours a part, median cut above, rows shared) -> shelf-packed pages; repeated parts packed once; frames pivot-relative (pivot 0,0) as the DLC's sprites are laid out |
| `stems.py` | the game-wide stem check (1 797 stems: the game, the DLC, and the names inside every opd) |
| `ppcasm.py` | PowerPC assembler for the Xbox 360 ABI: functions with local labels, `enter()`/`leave()` frames (`std` saves below the entry SP, LR at -8, argument homes left free), `la` for symbol halves, linking with `.pdata` info per function; `check_subset()` refuses r2, r13 and VMX |
| `guestlib.py` | the enemy library in guest code, from `enemy_contract.json`: 261 slots generated from the contract's field lines, 37 hand-written (factory, base constructor state, destructor, AddPart with vector growth, ShouldSync, mailbox takes, shape iterators, queue clears, resistances by value, part pushes, Release/Delete, and Init/Think/OnDied/s92 from an `EnemySpec`), 11 empty hooks |
| `xexwrite.py`, `xexcheck.py` | the PE + XEX2 writer productised from `make_xex.py` (layout from the sizes, `.pdata` for every function, export 1, entry point), and a checker for every P0.3 rule plus the guest slot's room |
| `ppcsim.py`, `harness.py` | a PowerPC interpreter for what we emit (and the reference bodies); a harness that plays an enemy's life on the real XEX the way the stand-in does; the two differential tests |
| `records.py` | a from-scratch EnemyParam record (id 66, 0xFFFF at +0x2E/+0x4A, defaults plus its stats) and the portrait (`customenemies._portrait`) |
| `ownkind.py` | the "own" custom-enemy kind: store, stage into a built package, finalize on install |
| `m1.py` | M1 end to end (`python -m hodlib.scratch.m1` from tools/) |
| `selftest.py` | the offline tests (`python -m hodlib.scratch.selftest`) |

Edits to shared files are all additive: a new branch taken only for `"base": "own"` / `"own"` entries, so no
behaviour of a shipped feature changes.

- `customenemies.py`:
  - `OWN_BASE`;
  - `_check_project` accepts `"base": "own"` with `"own": {name, image_base}`, and checks module names and addresses
    across clones and own enemies together;
  - `write_recipe` stages an own enemy; `_finalize` hands one to `ownkind.finalize_one`.
- `chapterpack.py`: `FORMAT_OWN = 6`, so an older loader says "newer tools" instead of installing it broken;
  `needs_dlc` is false for own enemies.
- `enemyproxy.py` (`plan`):
  - an installed own enemy needs its module like a clone does (its stage is flagged unusable without it);
  - the clone-layout and AI-engine checks are skipped for it.
  - The proxy itself (`hodproxy.cpp`) is unchanged. It registers the module from `modules.txt` like a clone's, and
    `enemymodule.build` already writes a module description its list accepts.
- `build_package.py` (`recipe_enemies_cloned`) and `enemylib.py` (`_project_clone_names`): own enemies count like
  clones (blocking when the module can't run; their build in the store is not a "leftover").

### P1.2 Format facts confirmed while building [tested]

- **opd:**
  - all 395 shipped files read and written back byte for byte;
  - all 395 written again from the bare model (nothing kept) give the same `loader_view`.
  - Three surprises, all handled: page names longer than 15 characters run on into the entry's tail (lengths 16 and
    17 exist: the loader reads `length` bytes from +1); one final-version file has its header end at 0x4C instead of
    0x50; another has a wrong size field at 0x20. Neither field is read.
- **csr/col:** all 1 089 shipped 4 bpp pages and 386 banks read and written back byte for byte, and equal in what the
  game reads when written from bare pixels or entries.
- **Our sprite** reads back with the editor's own reader (`hodlib/sprites.py`) and draws the same as the packer's
  render.
- **The DLC part constructor** leaves padding bytes (+45..+47, +103, +106..+111) uninitialised; ours zeroes them. Its
  vector growth differs (capacity 6 after 5 parts, ours 8). Nothing reads the capacity.

### P1.3 The M1 module (`DLL_Gloop`, guest slot 0x87F00000)

- Size:
  - 315 functions, 6 724 bytes of code;
  - image 0x30000 (a headers/.rdata/.pdata page, a .text page, a .data page), XEX 200 704 bytes;
  - object 17 664 bytes (base 17 600 + 64 bytes kept for the enemy's own fields).
- Init:
  - one list-1 part: animation 0, mode 1 (loop), resource 0; +42 = 1, so the exe puts the package drive in front of
    `data/enemy/DLL_Gloop/p_gloop.opd`;
  - the main attack descriptor = that part's hitbox 0, enabled, max HP / HP from the pushed stats;
  - +476 = 0 (the exe's 0x40000009: hurts on touch, can be hit);
  - gravity off (decision in P1.7).
- Think does nothing (the exe loops the animation). OnDied hides the body part; the exe has already run the kill
  (drops, kill count, score).
- Release (s10) -> Delete (s307) -> destructor: every vector buffer, each part's hitbox vector and the object go back
  through the free pointer the exe gave.
- The harness drives 101 of the 231 exe-called slots through creation, init, activation, 8 frames, a hit, the death
  and the release; both allocations are freed at the end.
- Art:
  - 4 frames (tall, mid, squashed, blink) on one 128x128 page, one palette row of 12 colours;
  - stems `p_gloop`, `f_gloop`, `c_gloop` (free game-wide);
  - idle keys (0,14) (1,8) (2,12) (1,8) (0,20) (3,6); hitbox 0 on every frame.
- Record: HP 30, attack 12, defence 0, points 120, a Potion drop (0xD0001) at 1000 per mille, resistances fire -50,
  ice +50, holy -50; in the compendium with its portrait.

### P1.4 Packaging (the "own" kind, `.hodchapter` format 6) [tested offline]

- A level's entry: `{"id", "base": "own", "name", "desc", "bestiary", stats..., "own": {"name": "DLL_Gloop",
  "image_base": "0x87F00000"}}`.
- The store (git-ignored):
  - `projects/enemymods/DLL_Gloop/own/`: own.json with SHA-256s, the XEX, `sprites/`, `portrait.dds`;
  - `projects/enemymods/DLL_Gloop/<profile>/`: the host library and its description.
- A built package holds `data/enemy/own/dll_gloop/` (staged: not an official path, so a `.hodchapter` carries it) and
  `hodmods/<profile>/`.
- Installed (finalize; package 20, as `DLL_gloop`), exactly the official DLC layout plus the host library:
  - `dll/enemy/DLL_gloop.dll`;
  - `data/enemy/DLL_Gloop/{p_gloop.opd, f_gloop.csr, c_gloop.col}`;
  - `data/enemy/EnemyParam20.dat`, `data/enemy/dictionary/enemy_246.dds`;
  - text groups 9/10 entry 0, the set files' names.
- A `.hodchapter` of the M1 level: format 6, 28 files, the whole enemy inside, no file in an official enemy path,
  `needs_dlc` false, both modules listed. The proxy's plan registers the module and flags the stage when the module
  is missing.

### P1.5 Tests (offline; `python -m hodlib.scratch.selftest`: 9 of 9 pass)

| Test | Result |
| --- | --- |
| opd | 395 shipped files byte for byte and field-equal; a new file read back and drawn |
| csrcol | 1 089 pages and 386 banks; new ones |
| artpack | an exact 4-part frame with two rows; 1 600 colours reduced to 15 |
| stems | M1's free; shipped ones refused |
| ppcasm | 43 encodings equal capstone's decoding |
| module | XEX check clean; harness life cycle |
| reference | 783 + 108 differential runs, 0 differences |
| codegen | both logs: 0 problems in our range, 315 functions generated |
| package | build, stage, export, read back, finalize, proxy plan |

Regression for the shared edits:
- `check_project` on the 37 levels with custom enemies;
- builds of a base-game-enemy level (format 5) and of the M1 level (format 6);
- the proxy plan on the installed content;
- the editor suites `customenemies.js` 48/48, `enemylib.js` 18/18, `enemymaker.js` 45/45 (headless Edge, spare port
  8791).

### P1.6 M1 in-game check (both recomps; owed, needs the lock)

1. Install the level: `build_package.build(project)` with `projects/zz_test_scratch_m1.json`, or the editor's Play.
   Set its "package" to a free safe package (20 by default; HoDEditor_20 already exists here, so 19, 18, 17, 10 or 9).
   The install approves the modules and syncs the proxy.
2. `hodmods/modules.txt` next to the game names `dll/enemy/dll_gloop.dll`, `hodproxy.log` shows it registered, and
   the runtime log shows `dll_gloop.dll` loaded at 0x87F00000 (no trap on an unregistered module).
3. Three slimes stand on the floor near the player starts (x 1650, 1760, 2250, y 735): green with a red eye,
   animating (bob, squash, a blink about every 1.1 s), not falling or floating.
4. Touching one hurts the player (contact damage, knockback).
5. Hits land on it. It dies after a few hits (HP 30), vanishes, drops a Potion (100 %) and gives points. Nothing
   crashes while the stage goes on or when it is left.
6. The Monster Compendium lists "Gloop" with its portrait and text; its kill count goes up with each kill (record
   index 246 for package 20: 56 + 19 x 10 + 0).
7. Leave and start the stage again, then a different stage, then back: no crash, and the slimes appear again (the
   module is unloaded and reloaded through s10).
8. The same on the other recomp (Dojutsu release runtime and HarmonyRecomp v0.6.0).
9. Optional memory reads (fast): the DLL object (stand-in +62424) has our vtable at +0 (an address in
   0x87F01000-0x87F02000) and +56 -> "DLL_Gloop"; the main descriptor +17452 gets a box id >= 0 each frame; after the
   death part 0's +41 = 0.

### P1.7 Open risks and decisions

- **Gravity is off for M1 (decided here).** The dummy stands where it is placed (pivot at its feet), so M1 does not
  depend on the collision mailboxes. If the placed y is not the floor in the game, it floats or sinks visually. M2
  turns gravity on with a body box.
- **When a dead enemy is removed** (P0.2 open): OnDied hides the body. If the exe never removes the stand-in, the
  hidden object stays harmlessly until the stage ends; the test watches for a leftover box that can still be hit.
- **The box flag bits** (0x40000009 by default) are inferred; "hurts on touch" and "can be hit" are M1 checks.
- **One heap for the exe's own vector growth** (part +108, +17544): M1 never lets the exe grow those (part +102 = 0,
  no links), so the assumption is not exercised yet.
- **The XEX digests and signature are zero.** That is fine for both recomps and Xenia. Packaging for a modded
  console (STFS/CON, the digest chain) comes after M1, as decided.
- **LLVM-only host build:** not tried in this pass (M1 used the clone kit, as decided). Next: our freestanding header
  for the generated code, which uses only a handful of macros for our instruction subset.
- **Slot budget:** M1 takes 0x87F00000, the last of the 32 guest slots clones share. An author's tool must pick a free
  slot (`enemylib.free_slot`). The 0x30000 image leaves room for a much larger library and AI.
- **Not in M1:** movement, AI compiled to PowerPC, own projectiles and sounds, bosses, the editor UI (M2-M5).


## M2 results (2026-11-16)

Built and tested offline. The game was not launched; the M2 game test waits for the user (steps in M2.6 and in the
owed-tests list, items 181-192). Tags as above. Nothing here is user-visible in the editor yet (no CHANGELOG line,
as for M1).

### M2.0 Short answers

- **A from-scratch enemy now walks [tested offline].** "Fungo", an original walking mushroom, has its own walk
  animation and a built-in patrol: it walks, turns at walls, turns at ledges (or walks off them when its build says
  so), and stops for 0.5-1.4 s now and then. It keeps M1's behaviours (hurts on touch, takes hits, dies, drops a
  Potion). All of its code is PowerPC from our generator; nothing is copied from an existing enemy.
- **The exe does the physics, as for every DLC enemy.** The module asks for a collision box and turns gravity on;
  the exe then stands it on floors, stops it at walls, walks it over slopes and lets it fall.
- **Every action goes through engine functions:**
  - our library's vtable slots: s123 / s129 velocity, s163 gravity, s186 flip, s199 animation;
  - our library's own routines, which count as the engine: the box request, the probes, the set-velocity helper;
  - the exe's services, called from our PowerPC with the Xbox ABI through the pointers the exe gave the object:
    the map queries and RandInt.
- **Both codegens: 0 analysis problems** in our range, all 326 functions generated.
- **Both host builds:** Dojutsu 19.4 s (86 016 bytes), HarmonyRecomp v0.6.0 through the clone kit 17.8 s (83 456 bytes).
  The only runtime import is `ResolveIndirectFunction`; Dojutsu adds its perf counter.
- **Offline tests:** the selftest passes 15 of 15 (M1's 9 plus 6 new). The module's own wall and ledge routines give
  the same answer as the DLC engine's rules in 3 000 of 3 000 probes.

### M2.1 What the exe needs, and what the module sets [seen in the contract and ENEMY_AI.md 1.5, 1.6, §1 "Box requests"]

| Need | How a DLC enemy gets it | What our module does |
| --- | --- | --- |
| Collision points | the box mailbox: rectangle +668..+680 {l, t, r, b} (ints, px from the pivot), pending byte +688 = 1. The exe's pull (mask 0x20000) takes it through s73 and `sub_82243B90` makes the points: head (centre, t + 1); 3 feet at b − 1 (centre and ±hw, hw ≤ 25); wall points every 16 px up from b − 4. It then sets its +293, so `sub_82243EA8` collides it every frame | `m2_box` writes the rectangle and the pending byte, in Init (s2), in s3 (as the zombie does) and in s81 (revive) |
| Gravity | +553, pushed with s163 and pulled with s165 (mask 0x4000) into exe +285. `sub_82243EA8` adds it only while the enemy collides | Init calls the library's s163(1) through the vtable |
| The box size | the zombie: its frame's hitbox 0 as {l, t + 1, r, b + 1} | `walker.box_from_hitbox(hitbox 0, half=…)`, or a box the author gives (`EnemySpec(box=…)`) |
| Walls and floors seen ahead | the exe's map services, handed to every object: +76 CellCodeAt 0x823C2178, +80 / +84 wall left / right 0x8225B080 / 0x8225B0C8 (x, y, r5 = 0), +92 floor 0x8225B150. All are guarded by the stage pointer: free everywhere with no stage. The DLC engine (`hodai_engine.cpp`) calls the same functions by address | our generated code calls them through those pointers (`m2_cell`, `m2_wall`, `m2_floor`) and applies `hodai_game.h`'s rules |

The probes are separate from the exe's own probe mailbox (+568..+619), which is left off: it gives only one point a
side.

### M2.2 What was built (`tools/hodlib/scratch/`)

| File | What |
| --- | --- |
| `walker.py` (new) | M2 code generation, details below |
| `m2world.py` (new) | the offline world: the module driven like the exe, under the game's own rules (M2.4) |
| `m2.py` (new) | the M2 example "Fungo", end to end, and its test level |
| `selftest_m2.py` (new) | the M2 tests, run by `selftest` |
| `guestlib.py` | additive. `EnemySpec(box=, patrol=)` and think "patrol". Init calls `walker.init_tail` only when a box is given, so M1's XEX stays byte-identical (checked against the stored build). OnDied of a walker also stops it. The patrol's s3 / s7 / s81 replace the empty hooks |
| `ppcasm.py`, `ppcsim.py` | additive. `fctiwz`, `extsw`, `fneg`, `fabs`, `fdivs`; the interpreter runs them as the hardware does |
| `harness.py` | additive. `take_box` is the exe's mailbox pull; `run(services=…)` hosts the exe's services for a moving enemy and checks the box asked for after Init and s3 |
| `m1.py` | `_build_profile(name=, image_base=)`; its defaults are M1's |

What `walker.py` generates:

- **Library routines** (functions of our library, not vtable slots):
  - `m2_box`: the box request;
  - `m2_face(dir)`: s186 on every list-1 part (2 = mirrored = facing right; the art faces left);
  - `m2_set_vx(f1)`: s129 gets (vx, vy), vx is replaced, s123 sets both. vy stays the exe's, because it holds the
    exe's gravity;
  - `m2_set_anim(anim)`: s199 on the body part (loop), only when the animation changes;
  - `m2_rand(lo, hi)`: the exe's RandInt with the object's channel +17404;
  - `m2_cell`, `m2_floor`, `m2_wall`: the exe's map services;
  - `m2_slope`: a 256-byte table of the codes the game's wall loop treats as slopes;
  - `m2_wall_ahead(dir)` and `m2_ledge_ahead(dir)`: `hodai_game.h`'s `wall_ahead` and `ledge_ahead` with the cell
    query, from the box's points (tables built from the box when the module is generated).
- **The patrol (s7)**, using the enemy's own fields from +17600:

  | Offset | Field |
  | --- | --- |
  | +17600 | dir (−1 / +1) |
  | +17604 | state: 0 new, 1 walking, 2 pausing |
  | +17608 | pause timer |
  | +17612 | current animation |
  | +17616 | turn cooldown |
  | +17620 | turn count |
  | +17624 | pause count |

  Each think:
  1. Dead (+64): it stands still.
  2. First think: it takes its facing from the exe's +188 (the placement's facing bit).
  3. Pausing: count down, stand in the idle animation.
  4. Walking: no turn within 0.2 s of the last one. Otherwise a wall ahead, or a ledge ahead (unless the build says
     "walk off"), turns it.
  5. While it stands, a 3/1000 chance a frame (RandInt) starts a pause of 0.5, 0.8, 1.1 or 1.4 s.
  6. Otherwise vx = ±speed and the walk animation.

  Speed, ledges, chance, pause lengths, the animation indices and the cooldown are `walker.Patrol` settings.
- **OnDied** hides the body part and sets vx to 0.

### M2.3 The M2 example: `DLL_Fungo` (guest slot 0x87D00000)

- **Art (PIL, original):** 6 frames on one page, one palette row of 13 colours, stems `p_fungo` / `f_fungo` /
  `c_fungo` (free game-wide).
  - Animation 0 (idle): frames 0/1, (0,30) (1,10) (0,40) (1,10); frame 1 blinks.
  - Animation 1 (walk): frames 2-5, 7/60 s each; the feet step and the body bobs.
  - Every frame has hitbox 0 = cap and stem, (−13, −36)..(13, 0) from the pivot. The pivot is on the feet's lowest
    row.
- **Collision box (−9, −35, 9, 1):**
  - the hitbox's top and bottom by the zombie's +1 rule, with the author's half width 9 (the stem);
  - the exe's points from it: feet at x −9, 0, +9 and y 0; wall points at hw 9, y −3, −19, −35; head (0, −34).
- **Module:** 326 functions, 9 164 bytes of code, image 0x30000. Slots: 261 generated, 39 hand-written, 9 empty
  hooks.
- **Record:**
  - HP 30, attack 12, points 150, a Potion at 1000 per mille;
  - fire +50, ice −50 (the opposite of Gloop);
  - speed 40 px/s;
  - in the compendium with its portrait.
- **Rebuild:** `python -m hodlib.scratch.m2` from tools/, about 45 s with both host builds; `--no-modules` skips
  them.
- **The store:** `projects/enemymods/DLL_Fungo/` (`own/` and the two profiles).
- **M1 (`DLL_Gloop`, 0x87F00000) is untouched.**
- **Packaging [tested]:**
  - the level builds into a package;
  - the `.hodchapter` is format 6 with 28 files, needs no DLC and has no official enemy path;
  - finalizing for package 19 gives `DLL_FUngo`, record index 236;
  - the proxy plan lists `dll/enemy/dll_fungo.dll` for both recomps.

### M2.4 Offline tests (`python -m hodlib.scratch.selftest`: 15 of 15 pass)

**The world model (`m2world.World`).** It drives the real XEX on our PowerPC interpreter in the exe's order:
1. The base update integrates the position, with the 8 px step cap.
2. The think wrapper pushes s122 / s123 / s125 / s132 / s163 / s160 / s34.
3. It calls s7(dt).
4. It pulls back s128 / s129 / s165, the box mailbox s74/s73 and +689, and the part's animation restart (+28) and
   flip (+48).
5. While a box is registered, `sub_82243EA8` runs as `aiscenarios.ground_step`: wall push, feet, slope walking. In
   the air it adds the game's gravity; landing zeroes vy.

The exe's services are host functions over the room's cells: the same ports of the cell, floor and wall queries that
the Enemy Maker's preview uses.

| Test | Result |
| --- | --- |
| m2ppcasm | 13 new encodings equal capstone's; fctiwz (toward zero, saturating) and extsw run correctly |
| m2module | XEX checks and the PowerPC subset are clean. The generators contain no `addi rX, 0, v` (rA = 0 reads 0: this bug froze the turn and pause counters at 1 during development). harness.run's life cycle passes with the box taken after Init and after s3. M1's XEX is unchanged |
| m2probes | 3 000 probes: `m2_wall_ahead` and `m2_ledge_ahead` as PowerPC, both directions, at random positions in the 10 preview rooms, standing, sunk, raised, rising or falling. All equal `aiscenarios.wall_ahead` / `ledge_ahead` |
| m2walk | **floor:** 40 px/s, level, walk animation, flip by facing. **wall / ledge / pit:** one turn each, never falls, never enters the wall. **slopes:** 45° and two-cell, up and down, crossed both ways with no turn. **"walk off":** off the ledge and into the pit, falls 49 px, lands, walks on. **pauses:** 5 in 30 s, idle animation while still, at most 1.4 s each. **death:** vx 0, part hidden. **release:** every block freed |
| m2level | the test level's own room with its 4 walkers placed as in the level (results below); the level file's collision equals `m2.level_cells` |
| m2codegen | both logs: 0 problems in our range, 326 functions generated, host libraries present |

m2level results:
- **A:** x 9-725, turning at the room's left edge and at the wall.
- **B:** 747-1204, the platform's two edges. The wall's top is level with the platform, so B's left edge is the
  wall's.
- **C:** 1226-1460, between the platform's side and the pit.
- **D:** 1563-3125 over 80 s, across both slopes, turning at the pit's far edge and the closing wall.

Regression:
- `check_project` on the 38 levels with custom enemies: none refused.
- `tools/enemyai/vm_test.py`: 4 of 4.
- No shared file outside `tools/hodlib/scratch/` was edited, so the editor suites are untouched by this work.

### M2.5 The test level `projects/zz_test_scratch_m2.json`

- **Size and look:** 200 × 68 cells (at least the game's view), Chapter 1's tiles drawn as the Enemy Maker's
  preview rooms are, package 19, stage `stage19_00`.
- **Player starts:** x 160 on the left floor.
- **Room, left to right (16 px cells; floor top row 63, y 1008):**
  - **A (cols 0-47):** flat floor and a 4-cell wall (cols 46-47).
  - **B (cols 48-75):** a platform 4 cells up.
  - **C (cols 76-111):** floor with a pit at cols 92-96, 3 cells deep.
  - **D (cols 112-199):** a 45° slope up at cols 116-118, a plateau, a two-cell slope down at cols 150-153, a floor
    one cell up, and a closing wall at cols 196-197.

| Fungo | x | y | Facing | Expected |
| --- | --- | --- | --- | --- |
| A | 400 | 1007 | left | walks between the room's left edge and the wall |
| B | 980 | 943 | right | walks the platform, turns at its two edges |
| C | 1400 | 1007 | right | turns at the pit's edge and at the platform's side |
| D | 1950 | 959 | left | walks down the 45° slope, on to the pit's far edge, back up over both slopes, turns at the closing wall |

### M2.6 In-game check (both recomps; owed)

**Keys (`--mnk_mode`):** from each SDK's `mnk_input_driver.cpp` defaults. Neither game has a keybind override:
there is no `keybind_` line in the older PC build's `harmonyrecomp.toml` and no config next to Dojutsu's exe.

| Action (pad button) | Dojutsu | the older PC build |
| --- | --- | --- |
| walk | A / D | A / D |
| jump (A) | Space or ; | Space |
| attack (X) | **L** | **R** |
| menu (Start) | X or Return | Escape |
| zoom toggle (right-stick press) | K | middle mouse |

- On Dojutsu, K toggling the zoom explains M1's note that J/K toggled the whole-stage zoom, and X there is Start.
  ENEMY_DLLS.md already noted "attack is R" for the older PC build.

**Steps:**
1. Install `projects/zz_test_scratch_m2.json` with Play or `build_package.build`, as package 19 (free here).
   `modules.txt` lists `dll/enemy/dll_fungo.dll`, `hodproxy.log` shows it registered, and the runtime log shows it
   loaded at 0x87D00000 with 326 functions.
2. The four Fungos stand on their floors in their own colours (red cap, white spots, cream stem), feet on the
   ground, and walk in the walk animation:
   - flipped when walking right;
   - A starts left and B, C start right; D starts left, so its first turn comes late (step 5).
3. A turns at the room's left edge and at the wall, without pushing into it. B turns at both platform edges and
   never falls off. C turns at the pit and at the platform's side.
4. Now and then one stops (idle animation with a blink) for about 0.5-1.4 s, then walks on.
5. D walks down the 45° slope without stopping, crosses to the pit's far edge and turns. Back the other way it goes
   up the 45° slope, over the plateau, down the two-cell slope and turns at the closing wall. It never turns on a
   slope. This takes about 80 s for the whole loop.
6. **M1's unfinished checks, on Fungo:**
   - **Touch:** walking into one hurts (contact damage, knockback).
   - **The full kill:** attack with L (Dojutsu) or R (the older PC build). Soma did 9 a hit to Gloop, so about 4 hits kill
     a 30-HP Fungo. It vanishes, drops a Potion and gives 150 points (the score goes up).
   - **No leftover box after death:** walk through the spot and swing at it. No damage taken, no hit lands.
   - **It stops on death:** nothing slides or falls.
7. **The compendium:** in the Monster Compendium, "Fungo" has its portrait and text, and its kill count goes up with
   each kill (record index 236 for package 19).
8. **A second stage and back:** restart the stage, then another stage, then back. No crash, and the Fungos appear
   and walk again (the module is released with s10 and reloaded).
9. **The older PC build:** steps 1-8 again, with touch and the kill at least (M1 never got input there; attack is R).
10. **Optional memory reads (fast):** the DLL object (stand-in +62424):

    | Field | Expected |
    | --- | --- |
    | +0 (vtable) | 0x87D01160 |
    | +56 | → "DLL_Fungo" (0x87D01634) |
    | +668..+680 | (−9, −35, 9, 1) |
    | +688 | 0 (taken) |
    | +553 | 1 |
    | +17600 | dir: an s32, −1 / +1 (not a float), flipping at each turn |
    | +17620 / +17624 | the turn and pause counts, going up |
    | +172 | ±40.0 while walking, 0 while pausing |

    The stand-in's +293 should be 1.
11. Optional, Xenia, if the user has it: as M1's item 180.

### M2.7 Open risks

- **The collision box in the game.** The box rule ({l, t + 1, r, b + 1}), the 1 px floor equilibrium and
  `sub_82243EA8`'s step are the parity ports, not checked in the game for a from-scratch enemy. A wrong box would
  show as floating or sinking, or as getting stuck at a wall.
- **The box request in Init.** The zombie asks only in s3. Ours asks in Init and again in s3 and s81; each request
  replaces the points. If a spawner path skipped s3 it would still have its box.
- **The probes run on the position after the exe's integration but before its collision.** That is the exe's order
  as the contract lists it, but the order of vt+16/+20/+28 within a frame is unverified. A one-frame difference only
  shifts where it turns, by under 1 px at 40 px/s.
- **The ledge rule's limit (kept as the DLC engine has it).** A box whose feet reach more than 10 px behind the
  position (`walker.WALKER_HALF_MAX`) takes the top of a 45° down-slope for a ledge. It stands on its rear foot there,
  as the game holds it. This is why Fungo's collision box is 9 px a side while its hitbox is 13.
- **The cooldown.** A walker on a spot narrower than its turn distance (two ledges closer than about 30 px) turns
  every 0.2 s in place.
- **Services trusted as given.** With any map service pointer null the probes say "nothing ahead" and the patrol
  walks on. The exe always gives them.
- **"Walk off" is a build setting**, not per placement: the placement's own values reaching the DLL (s4, the patrol
  box) are not understood well enough. The in-game test level therefore has no walk-off walker; only the offline
  test covers falling.
- **Not in M2:** jumping, chasing, attacks beyond touch, AI compiled from the Enemy Maker (M3), own projectiles (M5),
  sounds.


## M2 game test follow-up (2026-11-16)

The M2 game test (results part 17) passed on both recomps. Two notes from it, checked here:

- **D floated 10-15 px at the foot of the 45° slope while pausing, then dropped.** The offline model shows the same
  thing (a walker stopped there at x 1855 rests 9 px above the floor): it is the game's own 3-feet rule. A stopped
  walker whose rear side foot is still over the slope stands on that foot, up to its half width high; while it walks,
  the game walks it down. DLC walkers with a box get the same feet. **The fix is ours: a patrol never starts a pause
  unless its centre foot is on the floor** (`walker.m2_centre_down`: the floor query 1 px under the centre feet point,
  as the game's feet test). New test `m2perch`: 4 × 40 s of walker D with a 6 % pause chance gives 7 331 paused
  frames, none perched. The old rule gave 443 of 7 518. The box rule ({l, t + 1, r, b + 1}, the zombie's) is
  unchanged.
- **Resting at 1007.5 / 960.5 instead of 1007.0 / 959.0** is the game's collision as well. Any y whose integer part
  puts the feet's test row in the floor is a rest, so after a slope or a fall the fraction stays. The offline model
  lands at 1007.7, and at 1008.6 after a 96 px jump. It is under 2 px, drawn whole, and the same for DLC walkers.
- **+17600 and +188.**
  - +17600 is our own side field: an s32 −1 / +1. The M2.6 table said "dir ±1" without the type; it is now fixed.
  - DLC bases keep a float ±1.0 in a field of their own, but nothing outside the module reads either: the exe
    touches the DLL object only through slots (P0.2's direct-read scan).
  - Our AI reads the side through our library only.
  - +188 is the facing the exe pushes in (s132, from stand-in +120) and is never pulled back (ENEMY_AI.md §2.1). So
    it keeps the placement's facing for every DLC enemy, ours included. The sprite's facing is the part flip (+48),
    which is right.

## M3 results (2026-11-16)

Built and tested offline, then tested in game on both recomps (2026-11-16, part 18 of the test results; see M3.9).
Tags as above. Nothing here is user-visible in the editor yet (no CHANGELOG line, as for M1 and M2).

### M3.0 Short answers

- **An Enemy Maker AI now runs a from-scratch enemy as real PowerPC [tested offline].**
  - The editor's own front end (rules, state machine or HoD Script → `enemyai.compile_script` → the VM's bytecode)
    feeds a new back end, `aicomp`. It compiles that bytecode, instruction by instruction, into straight guest code
    in the enemy's XEX: `ai_step` and `ai_enter`.
  - There is no interpreter, dispatch loop or bytecode in the image. The language is not forked: the bytecode is
    the IR, and the reference VM stays the specification.
- **"Our AI calls engine functions every time".** The compiled code does only arithmetic, its own control flow and
  its own variables. Everything it senses or does is a call into our library (`ailib`, the engine), which uses the
  library's vtable slots and the exe's services: s129/s123 velocity, s131 target, s150/s151 HP, s163 gravity, s75
  collision off, s186 flips, s199 animation, the box mailbox, the exe's map services and RandInt.
- **Differential testing: 0 differences.** Compiled PowerPC on our interpreter against `enemyai.Vm`, frame by frame,
  comparing every action with its arguments bit for bit, plus state, pc, frame, time, entered, wait_until, all
  variables and all `every` timers:
  - all 18 presets an own enemy can run, 600 frames each (the other 14 shoot);
  - 300 generated scripts × 600 frames = 180 000 frames, covering every instruction kind but the projectile ones;
  - two bugs planted on purpose in the compiler (`<=` as `<`, min/max swapped) are caught (in 6 and 47 scripts).
- **Both codegens: 0 analysis problems** in our range, all 369 functions generated. **Both host builds:** Dojutsu
  20.2 s (154 112 bytes), HarmonyRecomp v0.6.0 through the clone kit 18.2 s (152 064 bytes).
- **The example "Snort"**, an original boar, is made end to end. Its AI is an ordinary HoD Script (`m3.SCRIPT`,
  10 states): it paces, notices, squeals, chases, bites, rests and goes home.
- **Selftest: 27 of 27** (M1's 9, M2's 6 plus the new `m2perch`, M3's 11 including the S1 check).

### M3.1 How the AI compiles (`aicomp.py`)

| Bytecode | PowerPC |
| --- | --- |
| the stack | Its depth is static at every instruction; a data-flow pass checks it and refuses otherwise. Slot k is the double at r1 + 0x60 + 8k in `ai_step`'s frame |
| NUM, arithmetic | Doubles, as the VM and hodai_vm.h. The f32 constants are held as exact doubles in `k_aic`. `fadd`/`fsub`/`fmul`/`fdiv` inline; `/` by 0 gives 0 |
| `%` | `ai_fmod`: Python's float %, exact. The remainder comes from subtracting b·2^k, each step exact by Sterbenz's lemma, so no FMA is needed. It handles the zero's sign, NaN and infinities: 4 900 pairs bit-equal to Python |
| comparisons, NOT, JZ | `fcmpu` with branch pairs (≥ is gt or eq), so NaN behaves as in the VM; results 1.0 / 0.0 |
| VAR / SETVAR | doubles in the object (M3.2) |
| SENSOR, chance / random, actions | `bl` to `ailib` with `this` in r3 and the values in f1 / r4 |
| GOTO | `ai_enter`, which ends the frame |
| WAIT | sets wait_until, stores the next pc, ends the frame |
| END | stores the state's start |
| EVERY | the slot's timer: due when time − last ≥ period, then last = time |
| a frame's start | frame++, time += 1/60, nothing more while waiting, then a compare chain over the places a frame can stop: state starts, after each WAIT, loop heads. No jump tables, which codegen recognises only in 4 shapes |

- **The frame budget, the one documented difference.**
  - The VM stops a frame after exactly 2 000 instructions, possibly mid-iteration and mid-expression.
  - Here the count is kept per straight run of code and checked at each loop's jump back. A loop with no wait
    stops at its head once 2 000 are reached and goes on from there next frame.
  - A state whose straight code alone runs over 2 000 instructions in one frame (hundreds of statements with no
    wait) runs to its end here; the VM would stop inside it.
  - Only these two cases can differ. The differential test reports such a script as "budget" instead of comparing
    it; none of the 300 did.
- **Long code:** a script whose step would exceed 30 000 bytes gets inverted conditional branches over `b`, so the
  ±32 KB `bc` range never limits a script (tested: a 12 018-byte bytecode script in that form, and all presets and 60
  generated scripts forced into it, agree with the VM).
- **Refused for own enemies** (`aicomp.check_ai`, used by `ownkind.check_ai` and `customenemies._check_project`):
  - `shoot`, `attack own` and `spawn`: "no projectiles yet: an enemy made from scratch can't shoot until it has
    projectiles of its own (playing an attack animation with `attack N` works: its frames' hitbox 0 hurts)";
  - the mode "extend": there is no AI of its own to run beside, so pick "only my AI".
- **Limits** are the language's own: 32 states, 32 variables, 255 `every` blocks, the code size; shot caps n/a.

### M3.2 The AI's fields in the object

The walker's fields stay at +17600..+17627; +17600 is the side, s32 −1 / +1. The AI's start at +17632
(`ailib.AI`, 8-aligned). The object grows with the script: `aicomp.Program.obj_size` is (17632 + 160 + 8 ×
(variables + every blocks)), rounded up to 16. The factory allocates that size and the base constructor zeroes it.

| Offset | Field | Type |
| --- | --- | --- |
| +17632 | time | f64 |
| +17640 | entered (the state's start time) | f64 |
| +17648 | wait_until | f64 |
| +17656 / +17664 | home x / y | f64 |
| +17672 | leash | f64 |
| +17680 | move speed | f64 |
| +17688 | attack time left | f64 |
| +17696 | this think's jump height | f64 |
| +17704 | fall time while walls are off | f64 |
| +17712..+17735 | jump cache: h, abs(vx), speed | 3 × f64 |
| +17736 | frame count | u32 |
| +17740 | state | u32 |
| +17744 | pc (the bytecode offset to go on from) | u32 |
| +17748 | move mode (−1 none) | s32 |
| +17752 / +17756 | gravity / walls as the AI said (−1 as built) | s32 |
| +17760 | box on | u32 |
| +17764 | descriptor byte before an attack (−1) | s32 |
| +17768 | an attack touched the box | u32 |
| +17772 | started | u32 |
| +17776 / +17780 | `say`: the last text's index / a count (a debug channel) | u32 |
| +17784 | gravity at the start | s32 |
| +17792 | variables, then `every` timers | f64 each |

### M3.3 The engine side (`ailib.py`)

- **Sensors** `ai_s0..ai_s14`, in `enemyai.SENSOR_IDS` order, as hodai_engine.cpp GameHost::sensor:
  - distance / dx / dy to the player use the target point the exe pushes in (s125 → +156/+160, read through the
    library's s131; (0, 0) means no target: distance 1e6, dx/dy 0); home uses the AI's home;
  - facing_player uses our side;
  - on_ground is the exe's +67;
  - wall_ahead / ledge_ahead are M2's probes on our side, through the exe's map services;
  - hp / hp_percent come through s150 / s151;
  - time_in_state is time − entered;
  - anim_done is part 0's +40 (the exe's);
  - players is 1 with a target.
- **The player-position service.** The DLC engine reads the target point the exe pushes every frame (stand-in
  +96/+100 → s125). It has no separate query: the exe gives an enemy its nearest living player. Our sensors read
  the same through the library's getter s131.
- **Actions**, as GameHost for an enemy with a box of its own:
  - `move` stores the mode and speed;
  - `gravity` calls s163;
  - `walls` sends the box request with s75(0), or s75(1) for collision off;
  - `leash`;
  - `face` / `turn` set our side and flip every list-1 part through s186;
  - `jump` works on the ground only. Gravity goes on unless the AI said off. The speed is hodai_game.h's
    jump_speed, ported (the bisection over jump_peak with the game's gravity and step cap; equal to
    `enemyai.jump_speed` within 1e-6); its result is cached by height and |vx|;
  - `anim N` calls s199 on part 0 with the part's own mode and speed;
  - `attack N` plays that animation and turns the body descriptor on for 0.6 s, then puts back the byte it had. The
    descriptor box is the current frame's hitbox 0, so an attack frame with a bigger hitbox hurts further;
  - `say` is a debug channel.
- **Services:** `ai_random01` is the exe's RandInt(0, 65536) on the object's channel / 65536.
- **Each frame (s7):**
  - Dying: the AI rests. It stands still (vx 0, the game's fall kept), and a box an attack turned on goes off.
  - The first think starts the AI: home where it stands, its side from the exe's facing (+188 > 0 = right, as the
    walker), state 0.
  - Then `ai_step`, then `ai_apply`: a port of GameHost::apply for an own enemy. That covers the attack timer, the
    eight move modes (toward / away / forward / home / patrol with wall and ledge turns / fly / hover / stop), the
    step cap on the speed, the leash, a jump's speed again with the final vx, and the engines' fall while walls are
    off. The velocity is clamped and set through s123.
  - s3 asks for the box again. s81 (revive) asks for the box again, sets the gravity as built and restarts the AI.

### M3.4 What was built (`tools/hodlib/scratch/`)

| File | What |
| --- | --- |
| `aicomp.py` (new) | the compiler (M3.1) and the own-enemy AI check |
| `ailib.py` (new) | the engine side (M3.3) and the AI's hooks s3 / s7 / s81 |
| `aidiff.py` (new) | the differential test: the compiled AI with the library's sensors and actions recorded, against `enemyai.Vm` with the same sensor oracle and random sequence; a script generator over the whole language minus projectiles; the presets |
| `m3world.py` (new) | m2world plus a player: the exe's target push (s125) and the AI's fields per frame |
| `m3.py` (new) | the example "Snort" end to end and its test level |
| `selftest_m3.py` (new) | the M3 tests and the S1 own-build test |
| `guestlib.py` | additive: `EnemySpec(think="ai", ai=Program)`, the object size per spec, the AI's library and hooks; S1 fix 4 (below) |
| `walker.py` | the probes also for an AI; `m2_centre_down` and the pause rule (the M2 follow-up) |
| `ppcasm.py`, `ppcsim.py` | additive: `fadd fsub fmul fdiv fsqrt fcfid frsp` (doubles); the interpreter runs them as IEEE (division by zero, overflow) and stores a too-large single as infinity |
| `ownkind.py` | `check_ai`, `ai_sha`, `build_xex`, `build_enemy` (the AI compiled into the XEX; own.json records the AI and its SHA-256; each host library records the XEX it was built from); `stage` refuses a level whose AI differs from its build's; S1 fix 3 |
| `customenemies.py` (shared, additive) | the own branch of `_check_project` checks an own enemy's `ai` (no projectiles) and keeps it for the build |
| `enemyproxy.py` (shared, additive) | `_clean_info` passes `xex_sha256`; `plan` checks own enemies' builds (S1 fix 3); clones are never asked |

### M3.5 The example "Snort" (`DLL_Snort`, guest slot 0x87C00000) and its level

- **Art (PIL, original):** 10 frames on two pages, one palette row of 13 colours, stems `p_snort` / `f_snort` /
  `c_snort` (free game-wide).
  - Animations: 0 idle, 1 walk (4 frames), 2 alert (an "!" over its head), 3 run, 4 bite (its head forward).
  - Hitbox 0 on every frame; the bite's reaches 6 px further forward.
  - Collision box (−9, −24, 9, 1), from hitbox 0 with half width 9.
- **Record:** HP 40, attack 14, points 200, a Potion at 1000 per mille; resistances: holy +50, dark −50.
- **Module:** 369 functions, 17 756 bytes of code (the compiled step 3 304 bytes for 506 bytes of bytecode; the AI
  library 5 196), an image of 0x30000, an object of 17 792 bytes (10 states, no variables).
- **The AI** (`m3.SCRIPT`, `"ai": {"mode": "replace", "level": "script", ...}` in the level's entry):

  | State | What it does |
  | --- | --- |
  | patrol → pace | walk animation, `move patrol 0.6`, kept within 96 px of home by facing back |
  | notice | a player within 160 px and within 48 px up or down: stop, face them, alert frame, `say "!"`, 0.5 s |
  | chase → run | run animation, `move toward player 1.6`; bite under 30 px; rest when over 260 px away, over 320 px from home, more than 64 px up or down, or at a wall or a ledge |
  | bite | stop, face, `attack 4` (the bite frame), 0.6 s |
  | rest → decide | idle, 1 s; chase again if the player is near and the way is clear; face them while near but blocked; else home |
  | home → trot | walk animation, `move home 0.8`; notice again within 120 px; pace once within 4 px of home |

- **Level `projects/zz_test_scratch_m3.json`** (package 19, stage19_00, 200 × 68 cells, Chapter 1's tiles):
  - player starts at x 160;
  - **P (x 328) penned in** by two 2-cell blocks at cols 16 and 24, for the kill check: stand at the left block and
    attack (L on Dojutsu, R on the older PC build);
  - **A (x 900)** on the open floor;
  - **B (x 2000)** on a platform at cols 110-139, 4 cells up;
  - a closing wall at cols 198-199.
- **Rebuild:** `python -m hodlib.scratch.m3` from tools/, about 40 s with both host builds; `--no-modules` skips
  them.
- **Packaging [tested]:** the level builds into a package with the AI recorded; finalized for package 19 it is
  `DLL_SNort`; a level whose AI changed after the build is refused ("build it again"); the proxy plan is clean.

### M3.6 Offline tests (`python -m hodlib.scratch.selftest`: 27 of 27)

| Test | Result |
| --- | --- |
| m3ppcasm | 10 new encodings equal capstone's; division by zero / overflow, fcfid and fsqrt run as IEEE doubles |
| m3fmod | 4 900 pairs equal Python's % bit for bit |
| m3check | shoot / attack own / spawn refused with "no projectiles yet" (scripts and the presets that shoot); extend refused; 33 states refused |
| m3diffpre | 18 presets × 600 frames, 0 differences |
| m3diffgen | 300 generated scripts × 600 frames, 0 differences; every instruction kind ran; a long script in the far-branch form agrees; the two planted bugs caught |
| m3lib | in the game-rules world (m3world): toward / away / forward / face / turn, the step cap, jumps of 16 / 48 / 96 px rise within 1.5 px, jump_speed equals hodai_game.h's rule, walls off (falls) and on (box again), gravity off with fly and hover, the attack box for 0.6 s, say, the leash, patrol turns at a wall and a ledge, home; sensors 0-7, 10-12 and 14 equal the truth in 200 random states (8 / 9 are M2's probes, `m2probes`); random01 calls the exe's RandInt |
| m3example | Snort's script in its level's room. A paces, then notices, chases, bites, rests, trots home and paces again. P stays in its pen and comes to the block by the player. B never leaves its platform, whether the player is below it or on it |
| m3module | XEX and subset checks clean; harness.run's life cycle; the object size; the M1 / M2 builds unchanged |
| m3codegen | both logs: 0 problems in our range, 369 functions; each host library records this XEX |
| m3package | build, the AI recorded, finalize, a changed AI refused, a shot refused at the level check, the proxy plan |
| s1own | S1 fix 3, below |

Regression:
- `tools/enemyai/vm_test.py`: 4 of 4.
- `check_project` on the 39 levels with custom enemies: none refused.
- The proxy plan on the installed content: no problems.

### M3.7 S1 review fixes (done with M3)

1. **`t_opd` counted installed packages.** `selftest._files` now skips `game/content/**/HoDEditor_*`, the levels
   the tools install, so the counts are the base game and the official DLC only.
2. **`selftest_m2` ran nothing when run directly.** It has a main block now, and so does `selftest_m3`.
3. **Two builds of one own enemy** (same name and address) in two installed levels:
   - Every own host library's description now records `xex_sha256`, the XEX it was built from
     (`ownkind.build_modules` / `record_xex`).
   - `ownkind.stage` refuses a module from another build.
   - `ownkind.finalize_one` refuses a package whose modules don't match its XEX. It also refuses another installed
     level carrying the same enemy from a different build: "take that level out first, or give this enemy another
     name". For older modules without the record, it compares their installed XEX.
   - `enemyproxy.plan` flags the stage whose XEX differs from the module used for that name ("another build of the
     same enemy ... take one of the two levels out"). For older modules it compares the module owner's installed XEX.
   - Clones are never asked.
   - Tested in `s1own`: refused on install twice, flagged by the plan, identical builds fine.
4. **The factory stored the free pointer at g_allocate + 4.** It now stores it at `g_free` by its own symbol. This
   changed M1's and M2's XEX, so both were rebuilt (stores, both host libraries each, with the XEX recorded).
   Fungo's rebuild also carries the pause fix. The copies installed for the M2 game test are the old builds.

### M3.8 Open risks

- **The frame budget** (M3.1): only for loops that run 2 000 instructions without a wait, or a state of more than
  2 000 instructions of straight code in one frame.
- **`anim_done` relies on the exe's +40**, as the DLC engine does. Offline it is never set (the model doesn't play
  animations), so a script waiting on it is untested.
- **The target point** is the exe's push (s125). With two players it is the nearest one, as for DLC enemies; `players`
  is 1 or 0.
- **`hypot` is `fsqrt(dx² + dy²)`.** It can differ from std::hypot in the last bit; the effect is under a millionth
  of a px.
- **Facing at the start** comes from the exe's +188 (the placement), as the walker; the DLC engine reads the body's
  flip. The two are the same for our enemies.
- **The `say` channel** is memory only: there is no log line, since writing to the game log would need a service we
  don't call.
- **The size:** the compiled step is about 6.5× its bytecode (3 304 bytes for 506). The longest script the editor
  accepts (0xF000 bytes of bytecode) would far exceed what a guest slot holds with its call table. The XEX check
  refuses such a module, so a script that large can't be built: not seen in practice.
- **The rest is M2's** (the box in the game, the probe order) and P1.7's (contract gaps, the slot budget: Snort takes
  0x87C00000).

### M3.9 In-game test (2026-11-16, both recomps, 8 starts, no crash)

- **Passed, same on Dojutsu and the older PC build:** loads (369 functions); A paces within ~97 px of home, B stays on its
  platform; notice shows "!", charges at vx 96 after 0.5 s; bite 0.64 s, player HP 303 -> 291, rest 1 s, chase
  again; leash: chased to 322 px, rested, trotted home at vx -48, paced; penned kill 5 hits (40 -> -5), Potion,
  nothing hittable after, the AI clock stops at death; memory fields as designed.
- **Points:** two u32s went 0 -> 200 at the kill (likely the score; not on the HUD).
- **M2 Fungo re-check:** the rebuilt pause rule pauses only on the floor, never perched at the slope foot.
- **Leftovers (part 19, 9 starts, no crash):** ledge give-up passed on both (rests, goes home, no freeze at the
  base); the >64 px-up give-up passed; the >260 px walk-away can't be reached on foot (Snort runs 96 px/s, the player
  walks ~100); second stage and back passed on Dojutsu (new objects, AI restarts); not done on the older PC build (the Exit
  Game box would not confirm by keys).
- **Not run:** the compendium (probably behind the lobby; the save's kill-count array did not change for our
  kills, so own enemies probably have no compendium id), Xenia.
- **S2 review:** no majors at all three levels (two clean rounds with S1); the four minors fixed (a WAIT as the last
  instruction refused, the dead fallback raises, a frame-budget differential test, a sensor-13 truth test).

## M4 plan (2026-11-16): editor screens for from-scratch enemies

Design only; nothing built yet. User order: M4, then M5.

- **Kind:** a fourth library kind, `"kind": "own"`. The server turns the enemy's JSON into art files, an `EnemySpec` and
  `ownkind.build_enemy`, the path `m3.build` runs from code. Clone and variant stay as they are; "Start from..." only pre-fills.
- **Data (`own`, `"v": 1`):**
  - name DLL_<ID>, image_base, stem (= id);
  - images or one sheet (cell size, count, margin, spacing);
  - frames: source, pivot, up to 4 boxes (box 0 = body);
  - anims: keys [frame, 1/60 s], loop;
  - move: think idle|patrol|ai, gravity, box auto|[l,t,r,b], half, patrol fields;
  - from: base, pieces, game_art.
- **Screens:** "From scratch" in the kind list, with four tabs:
  - Art: PNG frames or sheet+grid; the packed view with colour-loss warnings.
  - Frames: canvas with pivot and boxes, onion skin, zoom, copy boxes, nudge.
  - Animations: keys, loop, preview.
  - Behaviour: stand still / patrol / my AI, the existing AI editor, the preview room with its own sprites.
  - Action bar: Build both recomps, Test in game, Export, Delete. Level placement goes through the existing library picker.
  - "Start from..." per tab, any installed base.
- **Endpoints:** new, own_import, own_pack, own_sprite, own_start, own_check; build extended; ai with base "own".
- **New code:**
  - `hodlib/scratch/ownedit.py`: JSON -> art -> spec, with a generic per-profile host build;
  - the enemylib own kind (validate/new/to_level/build_own/export/used_slots);
  - a per-animation mode table in `ailib.ai_play`, for loops;
  - the enemymaker ops and `enemies_own.js`.
- **Tests:**
  - Python, `selftest_m4.py`: m4model, m4sheet, m4snort (JSON Snort byte-identical to M3), m4loop, m4start, m4package.
  - JS: ownmaker.js, ownedit.js, plus re-runs of the existing suites.
- **Steps:**
  1. model and pipeline;
  2. Art tab;
  3. Frames and Animations tabs, plus the loop table;
  4. Behaviour tab and the game test;
  5. Start from... helpers and the compendium fix; the chapter export/install path for game-art enemies (rebuild
     from the player's files or refuse, M4 step 1 open risks), and with it the automatic portrait drawn from game
     art for a game-art enemy without a portrait of its own (store only today; a chapter export must not carry it).

### Compendium research (read-only, static)

- **Where kills count:** `sub_82247990` counts a kill (save +14080, kills[idx] capped at 999999) only when all three hold:
  - record +0xC0 is set;
  - the counted byte +0xF3A1 is 0;
  - `sub_8224B910(record+0x50)` < 256.
- **When it's called:** `sub_82254578` (vt+180) calls it only when the killing box id is stand-in +0x1C4 (or -1). +0x1C4 is set from the main
  descriptor's word 0 (0x82256B48).
- **What the compendium shows:** every record index with +0x4C set; a name only when kills[index] != 0. Own records already have
  those fields, so no proxy code is needed: the kill just has to count.
- **Likely cause:** the killing box id differs from +0x1C4 (a descriptor renewed per frame), or the save was read on disk
  after Exit Game.
- **Next:** memory reads at death; the fix goes in our generator (stable main box id, or kill through +64).

### Risks

The generic host build path; the 32-slot budget; colour reduction of painted art; the XEX size with large AIs; a
separate attack box (inferred descriptor flags); `anim_done` untested offline; game-art pre-fills must never reach a share.

### M4 user decisions (2026-11-16)

1. **Hitboxes:** body box first. Box 0 is what players hit and what hurts on touch; a separate attack box comes in step 5.
2. **Game art from "Start from..."** (verbatim): "Allow game art but make it require dependency that the base game or
   dlc is installed." So the enemy keeps a reference (which base, which pieces), never the pictures. Build, install and
   share read the art from that machine's own game files, and refuse with a clear message when the base game or DLC
   is missing.
3. **Menu:** "From scratch" comes first; clone and variant go under "Start from an existing enemy...".
4. **Compendium:** one game test with memory reads at death, via the lock.

### Compendium game test (2026-11-16, part 21, Dojutsu, 2 starts, no crash)

**A from-scratch kill does count:** none of the three hypotheses held.

- **Raw values:**
  - stand-in +0xC0 is set (the record);
  - +0x1C4 = 0x40400000, steady through the killing frame;
  - +0xF3A1 goes 0 -> 1 in the death frame;
  - kills[136] (0x82937CA0 + 136: 56 + (package 9 - 1) * 10 + 0, the Play slot's package) went 0 -> 1.
- **Why it looked lost:** Exit Game reloads the save (kills[136] back to 0 within 1 s), and a process kill doesn't save.
  Earlier reads looked at index 236 or came after the reload. The count stays only once the game saves (a stage
  clear), which the test levels never reach.
- **Result:** no generator or proxy change is needed for the compendium.
- **Still to check:** the compendium screen after a save, i.e. a stage clear or the game's own save point.

## M4 step 1 results (2026-11-16): the data model and pipeline

Built and tested offline; no UI yet, nothing user-visible (no CHANGELOG line). No game launch.

### What was built

- **`hodlib/scratch/ownedit.py` (new):** the `own` section (`"v": 1`; the model is in its docstring) -> frames ->
  `artpack` -> opd / csr / col -> `guestlib.EnemySpec` -> `ownkind.build_enemy`, i.e. `m3.build` driven by data.
  - Art: one picture per frame, or one sheet sliced by cell size, count, margin, spacing and columns (`slice_sheet`
    reports empty cells; a frame on an empty cell is refused).
  - Frames: pivot and up to 4 boxes in picture coordinates; box 0 is the body (hurt box and touch box, decision 1).
  - Movement: think idle | patrol (`walker.Patrol` fields) | ai (`aicomp`); collision box none, `"auto"` (box 0 of
    animation 0's first frame, `walker.box_from_hitbox` with `half`) or by hand. Animation 0's loop flag gives
    Init's part mode.
  - Game art (decision 2): `from: {base, pieces, game_art}` and frames `{"game": k}`. `art_folder` finds the base's
    sprite folder on this PC (game data for a base-game class, the installed DLC for a DLC base) and refuses with
    what to install; `game_frames` draws them at build time. own.json records `game_art: {base, pieces}`.
  - `build_profiles`: the generic host build (enemymodule.available + ownkind.build_modules per profile, unavailable
    ones skipped with the reason, the work folder removed after success). Tested for real once on a throwaway enemy:
    both recomps in 43 s (154 112 / 152 064 bytes, as Snort), then removed.
  - `description_sha` (own section with pictures by bytes, the AI used, the portrait) goes into own.json as
    `desc_sha256`; `build_state` compares it, the stored files and each module's `xex_sha256`.
- **enemylib own kind** (`kind: "own"`, `base: "own"`): validate (v1 accepted, a newer v refused "made with newer
  tools", name DLL_<ID> and stem = id, a draft AI kept with `ai_error`), new (record defaults, a free slot), save
  keeps name and address, to_level (`base: "own"`, AI only for "my AI"), `build_modules` -> `build_own`, list_all's
  `build` state, used_slots and build_users count own enemies; .hodenemy export carries pictures, the store and
  modules only when the build is current and has no game art; import checks every store file against own.json and
  each module against the XEX, never replaces a build that is here.
- **enemymaker.py hooks:** start_build allows own, `new` passes kind own, delete offers to remove an own build.

### Tests (`python -m hodlib.scratch.selftest`: 32 of 32)

m4model (round trips, 25 refusals), m4sheet, **m4snort (Snort as JSON, from pictures and from a sheet: opd, csr,
col and XEX byte-identical to m3's and to the stored M3 build)**, m4package (stale check, build_package, .hodchapter
format 6, finalize for 19, .hodenemy round trip, a damaged build left out; stand-in host libraries; the test enemy is
removed), m4gameart (faked folder lookup with our own art; missing base game / DLC refused). Editor suites (headless
Edge, port 8791): enemylib.js 18/18, enemymaker.js 45/45, customenemies.js 48/48.

### Open risks

- **A .hodchapter of a level with a game-art own enemy still carries the built sprites** (staged store). The
  .hodenemy never does; the chapter export/install path must rebuild them from the player's files or refuse (step 5).
- The portrait of a game-art enemy without its own portrait is drawn from game art (store only, never shared by
  .hodenemy; a chapter export carries it like the sprites: step 5, next to the gap above).

### Review fixes (2026-11-16)

- Infinity, NaN and huge numbers are refused as `OwnEditError` (`_int`, the patrol); the Enemy Maker answers any
  ArithmeticError with a 400.
- own.json records `portrait_sha256` (outside `"sha256"`, whose keys stay the XEX and sprites); `read_store` checks
  the records' shape (`check_info`). A build from before that record: its portrait is **unchecked** (still current).
  build_state, stage and the .hodenemy import check it when recorded.
- `description_sha` of a game-art enemy adds `game_source_sha` (the opd / col / csr files of the base's sprite folder
  here, plus `BASE_GAME_PAL_SHIFT`): a changed install or shift marks it stale. Author-picture enemies keep their SHA.
- A damaged store gives the build state "its build is damaged"; list_all never fails for one enemy; build states are
  cached per enemy by its description and the times and sizes of its pictures, stored files and module descriptions
  (game-art enemies: not cached).
- .hodenemy import: the build is left out when the enemy uses game art; store file names must be this enemy's (XEX
  name, `[pfc]_<stem>` sprites); a non-dict `sha256` is a damaged build; pictures (and a build) written by an import
  that fails later are removed.
- A deleted clone's host libraries under the same DLL_ name: import and build are refused while levels use that clone;
  unused ones are removed at import. used_slots also counts stored-only own builds that levels use.
- Colour loss warnings and the per-animation loop table are steps 2-3; "auto" box uses animation 0's first frame.
- Stems are checked against the game and installed content only, not against other library own enemies' builds
  (ids are unique, so stems are too).

## M4 step 2 results (2026-11-16): the "From scratch" kind and its Art tab

Built and tested offline (headless Edge, port 8793); no game launch. CHANGELOG has an "early: art only" line.

### What was built

- **Kind list** (`enemies.html`/`enemies.js`): "From scratch" first, clone and variant in an optgroup "Start from an
  existing enemy…"; the base menu hides for From scratch. An own enemy shows its tabs (Art; Frames, Animations,
  Behaviour disabled until steps 3-4) in place of the base's Look panel; the AI section, Gravity, Build and Test hide.
  Stats, Bestiary, Save / Export / Delete stay shared. The list tags it "from scratch".
- **Art tab** (`enemies_own.js`/`.css`, new):
  - PNG frames, several at once (client checks PNG; names made safe), or one sheet through the grid dialog: cell size,
    count, margin, spacing, columns, a live overlay that numbers cells, marks empty ones and refuses a count the sheet
    can't hold (the same arithmetic as `ownedit.slice_sheet`). "Edit grid…" re-cuts the stored sheet.
  - Each picture or non-empty cell becomes a frame (pivot: the middle under its lowest opaque row; name from the file).
    Removing a picture or re-cutting renumbers frames and animation keys (keys of removed frames go); a re-cut keeps a
    frame whose cell is still there; game frames are never touched. Pictures and a sheet replace each other (asked).
  - Packed view: pages (each part in its row, at the game's 5-bit colours), palette rows, per-frame Packed / Original
    on the same pivot, and the colour-loss box (click a warning: before / after with the reduced parts outlined).
- **Server** (`enemymaker.py`): `own_import {data, name, sheet?}` (no data: re-grid an asset already there) checks
  name (ASSET_RE + .png, no separators, "..", ":"), PNG magic and PIL format, 16 MB, 4096 px a side, an empty picture,
  an all-empty grid, before writing; same name + other bytes gets `_N`. `own_pack {enemy}`: `ownedit.validate` +
  `frame_inputs` + `artpack.pack`, nothing saved.
- **artpack** (additive): `Packed.reduced` ([{frame, part, colours, kept, rect}]) and `warnings(packed, names)`.
  **ownedit** (additive, 2 lines): `build` logs the warnings and returns them as `warnings`.

### Tests

selftest 33 of 33 (new **m4colours**: a 64-colour part reduced to 15 and reported once, exact parts unchanged, two
parts one warning, the build's log). JS: **ownmaker.js 74/74** (ops, 20 refusals, the page), enemymaker.js 45/45,
enemylib.js 18/18, customenemies.js 48/48, ownai.js 58/58.

### Open risks

- ownmaker.js leaves its small test pictures in projects/assets (zz_ownmaker_*, the same bytes each run: reused);
  uploads are never removed when a picture is (no asset cleanup yet).
- The packed view's colours are the 5-bit rounding of the col writer, not read back from a built .col.
- A large sheet (many frames) sends two PNGs per frame per pack; fine for tens of frames, untested at 256.
- The grid guess (square cells of the sheet's height) is only a start; the user sets the real grid.

## M4 step 3 results (2026-11-16): the Frames and Animations tabs, and the per-animation loop table

Built and tested offline (headless Edge, editor on port 8814); no game launch. CHANGELOG's "early" line now names
frames, boxes and animations.

### What was built

- **Frames tab** (`enemies_own.js`/`.css`, `enemies.html`): a thumbnail list (marked when a frame has no body box), a
  canvas per frame in picture coordinates.
  - Drag the pivot cross. Drag a box to move it, or its corners to resize it (a corner dragged past the other side
    keeps the box the right way round). Number fields set the pivot or box exactly.
  - Arrow keys nudge the picked item by 1 px, 8 with Shift. They work on the canvas or anywhere in the tab, but not in
    a text or number field.
  - Zoom 1-8×; onion skin of the previous frame, on the same pivot, at 30 %.
  - Add box: box 0 goes around the picture's opaque area, boxes 1-3 are smaller, on the pivot. Remove box (removing
    box 0 asks first, since box 1 becomes the body). "Copy boxes to next frames" with a count.
  - Roles: box 0 = body, the hurt box and the touch box (decision 1). Boxes 1-3 are allowed and labelled "kept for
    later". A game frame's defaults (its base frame's pivot and boxes) become its own on the first edit.
  - Checks, clickable to pick the frame:
    - "frame N: box 0 (body) is missing…";
    - a box with no size;
    - a pivot more than 32 px outside its picture;
    - frames with boxes 1-3 (info);
    - the "auto" collision box without box 0 on animation 0's first frame;
    - frames in no animation (info).
- **Animations tab:**
  - a list with Add, Delete (asks first), ▲ / ▼, and renaming in a name field. A patrol's idle / walk numbers follow
    a delete or a move; the AI's `anim N` numbers do not, and the status line says so;
  - keys: a frame menu, a length in 1/60 s (1-65535; ms shown), ▲ / ▼ / ×, Add key (the next frame, the same
    length); a Loops tick and the total in words;
  - the preview draws the packed frames on the pivot at 60 ticks a second, with Pause / Play, Restart and box 0. A
    non-looping animation holds its last frame and says "ended (anim_done)";
  - the timing is `animFrameAt` (new in `enemies.js`), which the Look preview's `drawLoop` now uses too;
  - checks: no animations; an animation without keys; animation 0 playing once (info); a patrol animation that does
    not exist; the cross-check, "the AI plays animation N ("anim N", line L of its script), which doesn't exist".
    The script comes straight from the AI at the script level; for rules or a state machine it is the one
    `/api/enemylib/ai` writes. Only `anim` / `attack` with a plain number are checked.
- **Server** (`enemymaker.py`, additive): each `own_pack` frame also has `src_at` (the opaque area's top left),
  `size`, `pivot` and `boxes`, all in picture coordinates (what the build uses, so game frames' defaults too).
- **Global names:** the new page functions are prefixed `ownTab*`, `of*`, `oa*`, `ownAnim*` and `ownAi*`; no clash
  with enemies.js, enemies_ai.js or enemies_preview.js. `animFrameAt` is the one shared helper.

### The per-animation loop table

- `guestlib.EnemySpec(anim_modes=None)`: optional, AI enemies only, a mode (0 or 1) per animation.
- `ailib.ai_play` with a table loads animation n's mode from `t_amode` (`lbzx`), and Init's mode (part 0's spec mode)
  past its end. Without a table it reads part 0's +43 as before.
- `ownedit.spec` passes the table only for "my AI", and only when some animation's loop flag differs from animation
  0's. With equal flags the part's own mode is the same thing.
- **The XEX:** Snort (all looping) and every M1-M3 build stay byte-identical (m4snort, m3module and m4loop check it),
  so no expectations changed. An enemy with mixed flags gets the table.
- Why the table is needed: s199 writes the mode into the part's +43. Without a table, the first non-looping
  animation would also leave every later `anim` playing once.
- The patrol (walker `m2_set_anim`) still always loops; that is right for its idle and walk animations.

### Tests

- **selftest 35 of 35.** New **m4loop**: Snort's art with the alert and bite animations not looping and a script that
  waits on `anim_done`.
  - Run in m3world with the exe's playback modelled: +40 is set once a mode-0 animation has run its keys.
  - The bite plays with mode 0 and ends after 36 frames (its 36 ticks); `anim_done` moves the AI on. The same for
    the alert (30). The walk loops and never ends.
  - With every flag on there is no table: the bite loops and the AI waits, as in M3.
  - An animation past the table plays with Init's mode.
  - harness.run's life cycle, the XEX and the subset checks pass.
- **JS: ownedit.js 63/63** (new). It covers the tabs, thumbnails, the checks, box 0 from the opaque area, pivot and box
  drags, a corner resize and an inverted corner, number fields, arrow and Shift+arrow nudges (not in a field), zoom
  2/4/8, the onion skin's pixels, box 1's role, Copy boxes to next frames, Remove box, the no-size and pivot checks.
  On the Animations side: add / keys / lengths (0 refused) / key order / rename / loop; the timing at fixed times
  (looping and once) and in the drawn preview (400 ms = tick 24 = key 1; ended); real time (key 1 after ~250 ms);
  Pause; reorder with the patrol following; delete; the patrol and AI cross-checks; Save and the server's pack of the
  saved boxes.
- Re-runs: ownmaker.js 74/74 (its tab check updated: only Behaviour disabled now), ownai.js 58/58, enemymaker.js
  45/45, enemylib.js 18/18, customenemies.js 48/48.

### Open risks

- **`anim_done` in the game:** offline it rests on the modelled +40, which the exe sets per the contract. The Behaviour
  tab's game test (step 4) should watch an attack animation that doesn't loop.
- **Rules / state-machine AIs:** the cross-check reads the script the server writes. An `anim` with an expression
  (not a plain number) is not checked.
- **Deleting or reordering animations** doesn't renumber the AI's `anim N` (on purpose: the status line says so, and
  the cross-check catches numbers past the end).
- **The Frames canvas** draws from the last pack. While a picture change is still packing, the old pictures show for a
  moment.
- ownedit.js leaves three small pictures in projects/assets (`zz_ownedit_f0..2.png`, the same bytes each run: reused),
  as ownmaker.js does.

### M4 reviews (2026-11-16)

- **M4a (step 1):** no majors at medium/high/max. The 11 minors are fixed (see "Review fixes").
- **M4b (steps 2-3 + the M4a fixes):** no majors at all three levels. That is two clean rounds in a row. Selftest 35/35.
- **M4b minors fixed:**
  - the kind menu greys module/variant for a base-game base, with From scratch still selectable;
  - an import removes a deleted clone's unused modules only after the file's build is checked;
  - a module folder an import creates is taken back on failure.
- **M4b minors not changed:** the renamed-upload length (the 64-character limit is on the stem, so `stem[:58]_N` fits), the
  upload race (one local client), and the older clone branch of import_pack (left from before M4).
- **M4d (step 5 + the M4c fixes), fixes:**
  - a stale `source/` (or any other leftover) never leaves the store: `write_store` already empties it on a rebuild;
    `ownkind.listed_files` / `shared_files` now give only what own.json lists, and the .hodenemy export uses them, so
    `check_pack_store` takes the export;
  - Windows' reserved names (CON, PRN, AUX, NUL, COM1-9, LPT1-9, any extension) are refused as picture names
    (ownedit / sharepack / customenemies / ownwalls ASSET_RE) and in a pack's `source/` (`PACK_FILE_RE`);
  - "Start from…" Art returns `removed` (and adds it to its note, shown in the status line): the own pictures were
    removed from the enemy, the files stay in projects/assets;
  - the level editor's map sprite of an imported game-art build (no `sprites/`) is drawn in memory from its rebuild
    record, `source/` and this PC's game files (`enemymaker._own_rebuild_packed`), or says why it can't be;
  - redrawn sprites (and an auto portrait) unlike own.json's SHA-256 install with the note "drawn from your game
    files, which differ from the author's: the pictures may look different"; any other drawing failure is a
    CustomEnemyError naming the enemy and its base;
  - a share pack's own build whose game name a clone holds here (a library clone, any case, or modules without an
    XEX record) is skipped with a note, nothing written beside it.
  - selftest **m4d** covers 1, 2, 3, 5 and 6.
- **M4e (the M4d fixes):** no majors at any level, the second clean round in a row. Minors fixed:
  1. `ownkind.listed_files`: a game-art build lists portrait.dds only when its rebuild record says
     `portrait == "author"`; with no rebuild record it shares neither portrait nor sprites. `sharepack.export` runs
     `check_rebuild` on game-art builds and leaves a failing one out with a note (`export(notes=)`, shown as an export
     warning);
  2. `ownkind.unshared`: a store whose own.json can't be read keeps its `sprites/` and portrait.dds out;
  3. share pack import: an own build whose game name is also a clone's in the same pack is skipped with a note (only
     the clone's modules are written);
  4. the level editor's map sprite cache (`CE_OWN_SPR`) is keyed by game name and the level's description, and is
     re-checked every 5 s against a `version` that `/api/enemylib/own_sprite` returns (a hash of the library
     description and the build's files by size and time), so a rebuild or an edit redraws it;
  5. `enemies_own.js`: the frame thumbnail's `src` is escaped;
  6. a share pack's portrait.dds must pass `records.portrait_dds_ok` (384x272, 32-bit A8R8G8B8, one level, exact
     size, as `records.portrait_dds` makes it). Otherwise it is left out with a note, and own.json loses its portrait
     record, so the build comes in without a bestiary picture.
  - selftest **m4e** covers 1, 2, 3 and 6.

## M4 step 4 results (2026-11-16): the Behaviour tab and the end-to-end flow

Built and tested offline (headless Edge, editor on port 8823); one real host build (the game-test enemy, both
recomps, 36 s); no game launch. The CHANGELOG line is no longer "early": it now lists what is still missing.
- **M4c (step 4): one MAJOR**, found by both the high and max reviewers. A level with a from-scratch enemy was
  saved as format 6, which is the released 0.2.0-ALPHA's own format. So 0.2.0 opened it without a warning and dropped
  the enemy on load.
  - **Fixed:** such a level is now format 7 (editor.js ceOwnUsed/levelFormatOf, sharepack._own_enemies/_level_format)
    and its share pack version 5; version.py notes updated, and cereopen.js passes 19/19 with format 7.
  - **Minors:** the patrol menu's "doesn't exist" option is now escaped. Two were left as notes: a stale build only
    warns in the level check (Install packs the last self-consistent build), and a level keeps its own copy of the
    AI (Install refuses a mismatch).
  - The next round (M4d) covers step 5 and these fixes.

### What was built

- **Behaviour tab** (`enemies_own.js` `ob*`, `enemies.html`, `enemies_own.css`):
  - Movement: stand still / the built-in patrol / my AI (radio buttons).
  - Patrol: `walker.Patrol`'s fields with its defaults (40 px/s, turn, 3 per mille, pauses 0.5-1.4 s, animations 0
    and 1, 0.2 s), hints, its limits checked (speed 1-479, chance 0-1000, 1-8 pauses up to 30 s, cooldown 0-5), and a
    Defaults button. The animation menus list the enemy's animations by name.
  - Gravity: a tick for stand still; forced on, and greyed, for a patrol or an AI (ownedit.validate's rule).
  - Collision box: none (gravity off only), "from box 0" with a half width (empty = box 0's), or by hand (l < r,
    t < b, within 255). The note shows the resulting box exactly as `walker.box_from_hitbox`. A walker wider than 10 px
    a side gets the 45° slope hint (`WALKER_HALF_MAX`).
  - Checks: no animation 0; box 0 missing on the "auto" frame or on any frame; patrol animations that don't exist,
    are the same, or play once; for "my AI", the animations that play once (anim_done) and aicomp's no-projectiles
    line.
- **"My AI"** reuses the AI editor: `#ai-sec` moves into the tab (`obPlaceAi`) and back into the form for other
  enemies. In `enemies_ai.js`:
  - `isOwnAi` / `aiOn` / `simKey` are added; "its base's AI" and "plus mine" are greyed out (extend's title is
    aicomp's own message);
  - the action kind "shoot" is disabled with `aicomp.NO_PROJECTILES`; there is no "its own AI" panel;
  - the messages come from `ai_presets`' new `own_refusals` (`enemymaker._own_refusals`, which asks aicomp itself).
- **AI preview for own enemies** (`enemymaker.py`):
  - `ai` with base "own" + `own: {name, own}` uses `aicomp.check_ai`;
  - `own_room_preview` uses its collision box (`own_box`), its animation lengths, and each animation's loop flag
    (`loops`, `start_loop`, `keep_loop`);
  - `ai` sheets with base "own" draw `own_sheet`: the packed frames with box 0 from the pivot;
  - `own_packed` caches the pack per own section.
- **Action bar** (`enemies.js`):
  - Build modules and Test in game show for own enemies. The modules line (`ownBuildLine`) gives the build state: not
    built / out of date (why) / built for which recomps.
  - The build loop reads `build_status` raw: a failed build's answer has `error`, which `api()` threw before. Its log
    now stays shown after the library reloads (`BUILDING.logFor`).
  - A recomp skipped for the compiler or kit (`buildNeedsKit`: LLVM, clang, compiler, kit, vcvars, MSVC) opens the kit
    dialog, but only where the kit's button shows.
  - Test in game checks `ownReady` first. The server's `arena` and `preview_in_game` refuse a missing, stale or
    wrong-recomp build (`own_ready`).
  - Export's status says whether the build travels.
- **Level editor** (`editor.js`):
  - the load sanitizer keeps base "own" entries (their `own` and a "replace" AI); before this, it dropped them;
  - labels say "made from scratch";
  - the library picker lists them, adds them as `to_level` does (once a level, current build required), and updates
    them;
  - the dialog shows its note, hides colours and locks the base;
  - the level check gives errors / warnings for a missing, stale or one-recomp build, plus the proxy note.
  - Install / Play package them through `ownkind.stage` (checked: a package build of the test level carries `own/` and
    both host libraries).

### The game-test enemy and level

- **"M4 Spikelet"** (`apd3z`, `DLL_APD3Z`, guest slot 0x87400000), made only through the ops
  (scratchpad `m4s4/make_spikelet.py`):
  - 6 PIL frames, 1 page, 1 palette row; walk (loops) and a 0.7 s bite (plays once);
  - box 0 on every frame (the lunge reaches 6 px forward); collision box from box 0, half 8;
  - an AI that bites and waits for `anim_done` (`say "done"`).
  - XEX 200 704 bytes, 369 functions; both host libraries.
- **Level** `projects/zz_test_m4_ui.json`: the M3 room, P penned in, A free.
- **Owed game tests:** items 208-215 (anim_done on the bite, touch damage via box 0, the pen kill, Test / Preview in
  game buttons).

### Tests

- selftest **36 of 36**. New **m4flow**:
  - `own_sheet`, `own_box` (Snort's box with half 9; no box: 16 x 27);
  - the room preview: the one-shot bite plays without looping, then `anim_done` moves the AI to "rest" after its
    0.60 s;
  - aicomp's refusals;
  - `own_ready`: unbuilt / no module / current (stand-in host libraries) / stale after a change;
  - `to_level`.
- JS **ownflow.js 68/68** (new):
  - the Behaviour UI: every control, refusals and checks;
  - the AI editor moved and greyed out; shoot refused;
  - the preview with its own box and sprite;
  - the `ai` op's trace (one-shot then anim_done), extend refused, sheets;
  - Save;
  - Test in game, arena and Preview in game refused when unbuilt;
  - a build that starts and fails on the server (no frames) with its log;
  - the kit dialog on a compiler / kit skip (stubbed answers), not on a clean build;
  - with M4 Spikelet: its "Built for" line, the arena's level entry, and in the level editor zz_test_m4_ui (kept,
    check clean, dialog, picker refuses a second copy, adds it as `to_level`).
- Re-runs, all passing:
  - ownedit.js 63/63 and ownmaker.js 74/74 (tab and action-bar expectations updated);
  - ownai.js 58/58, enemylib.js 18/18, enemymaker.js 45/45 (its build_status read made raw, so an earlier failed build
    doesn't break it), customenemies.js 48/48;
  - previewgame.js 26/26, gravity.js 26/26, cereopen.js 19/19, gimfields.js 99/99, clonekit.js 66/66.

### Open risks

- **anim_done and the per-animation mode table in the game:** first exercised by item 210.
- **The level editor draws an own enemy without a sprite** (no picture on the map or in the list): placement works,
  the look doesn't show there yet.
- **The AI preview runs `enemyai.SimHost`, not m3world:** it is a first look (as for clones), with the own engine's
  timing modelled only through the animation lengths and loop flags.
- **Switching away from "My AI" keeps the AI:** it is unused but saved; `to_level` and the build use it only for "my
  AI". Switching back to a patrol drops the patrol settings on save while "my AI" is picked (validate keeps patrol
  only for a patrol).
- **The kit dialog trigger is a word match** on the skip reasons (`buildNeedsKit`).
- Each ownflow.js run leaves its three pictures in projects/assets (`zz_ownflow_f0..2.png`, reused), as the other
  suites do.

## M4 step 5 results (2026-11-16): "Start from…", game art in shares and installs, the map sprite

Built and tested offline (headless Edge, editor on port 8831); no game launch, no host build. The CHANGELOG line now
lists only the attack box and projectiles as missing.

### What was built

- **"Start from…"** (`hodlib/scratch/ownstart.py`, new; op `own_start {base, piece, enemy}`, nothing saved):
  - a row under the own tabs: an installed base (base game or DLC) and a button that follows the tab (Art / Frames and
    boxes / Animations / AI on Behaviour), plus "Stats from it…". Each asks first (art also says what it will need)
    and replaces only that part (`ownStart*` in `enemies_own.js`).
  - art: every base frame with parts becomes `{"game": k}`, `from: {base, pieces, game_art: true}`, no pictures;
    animation keys past the new frames are dropped, a patrol's animations clamped.
  - frames: a game frame of that base goes back to its base frame's pivot and boxes; an author frame `i` gets base
    frame `i`'s boxes placed on its own pivot.
  - anims: the base opd's animations, keys mapped to its game frames (base frame k -> the frame with `game: k`, else
    k), loop flags from `BASE_GAME_LOOPS` (others loop).
  - ai: `aioriginals.for_base` ("Its own AI") as `{mode: replace, level: script}`; behaviour set to "my AI" (gravity
    on, box "auto" when none). aicomp's refusal, if any, comes back as `problem` (kept as a draft).
  - stats: `enemylib.new`'s record values plus resistances.
  - The Art tab says "Uses <base>'s pictures from your game (needs <the base game / the DLC X (package N)>
    installed)".
- **Game art never travels** (user decision 2), `ownkind.py` / `ownedit.py`:
  - a game-art build records `rebuild: {own, portrait: author|auto}` in own.json and copies the author's pictures into
    the store's `source/`;
  - `ownkind.stage` (Install, Play, chapter export) copies `shared_files`: never `sprites/` or an "auto" portrait of
    a game-art build; it checks the rebuild record and refuses early with "<name> needs <…> installed: it uses
    <base>'s pictures from the game…" when the base's files are not on this PC. The recipe's own entry gets
    `game_art: {base, needs}`;
  - `finalize_one` writes sprites and the portrait from `game_art_files`: this PC's own build of the same XEX when it
    is intact (the author's PC: Install/Play use the local build), else `ownedit.rebuild_art` from the record,
    `source/` and this PC's game files, else the "needs … installed" refusal. They land only in `data/enemy/<name>/`
    and the dictionary, which a .hodchapter already leaves out (`generated`);
  - `chapterpack._write_pack` also leaves out `ownkind.unshared` (a package staged before this step); the manifest
    reads `needs_game_art` (and `needs_dlc` for a DLC base).
- **Share packs** (`sharepack.py`): an own enemy's build travels like a clone's modules:
  `enemymods/<name>/own/<shared_files>` plus the host library pairs (`_module_name`, `_own_store_files`). Import
  (`_import_own`) checks it with `ownkind.check_pack_store` (own.json is this enemy's, every listed file with its
  SHA-256, nothing else; a game-art build must not carry sprites or a drawn portrait, must carry its rebuild record
  and source pictures), asks first (native code), never replaces a build that is here, and notes "uses <base>'s
  pictures from the game … needs <…> installed". Modules must record that XEX and the current layout.
- **Level editor map sprite**: op `own_sprite {name}` draws animation 0 from the library enemy's packed art (game frames
  from this PC) or else the store's built sprites; `editor.js` `ceOwnSprite` (cached per game name, retried after
  10 s) feeds `enemySprite` for own enemies, so the map, the catalog and the list show it.
- **Compendium:** no change needed (the M4 compendium game test).

### Tests

- selftest **38 of 38**. New:
  - **m4start**: the faked zombi folder; art (10 game frames, `game_art`, "the base game"), anims (names, keys, loop
    flags; it builds), frames (Snort's boxes back on its pivots; a game frame reset), ai (aioriginals' script, compiles),
    stats (the real record), 4 refusals.
  - **m4share**: a game-art enemy with an author frame and an auto portrait. The staged package and the .hodchapter
    hold no sprites or portrait (`needs_game_art` = zombi). Finalize uses the local build; without it, it rebuilds
    byte-identical sprites and portrait from the game files; without those files it refuses ("needs the base game
    installed"). A chapter re-exported from the installed package is still clean. The share pack carries own.json,
    the XEX, source/ and the modules; import asks first, then Install draws from the game files, and a missing base
    is refused at stage. A pack with game sprites is refused. A no-game-art enemy round-trips its whole build and
    modules through a share pack and stages.
- JS: **ownflow.js 84/84** (new: No leaves it unchanged, stats, art + the note + packed game frames, anims, frames,
  AI, two server refusals, `own_sprite` for M4 Spikelet, the map sprite in zz_test_m4_ui). Re-runs: ownedit 63/63,
  ownmaker 74/74, ownai 58/58, enemymaker 45/45, enemylib 18/18, customenemies 48/48, previewgame 26/26, gravity
  26/26, cereopen 19/19, gimfields 99/99, clonekit 66/66.

### Open risks

- **A rebuild elsewhere uses that PC's game files.** A different game version could pack the frames differently
  (pages, palette rows). The XEX doesn't depend on that, except the "auto" collision box, which comes from the
  author's box 0 and is already compiled in.
- `ownedit.art_folder` finds base-game art through `library.GAME_DATA`; the Mod Loader's `game_data` argument isn't
  passed down to it yet.
- A game-art build made before this step has no rebuild record: stage refuses it ("build it again").
- "Start from…" Art replaces all frames, so the author's pictures go too (asked first). Mixing in more game frames
  later isn't offered yet.
- A share-imported own enemy has no library entry on the receiving PC (as with clones): it can be placed and
  installed, not edited.
- The level editor's check doesn't yet say up front that a game-art own enemy needs a base installed: Install
  refuses with that message instead.

### M4 in-game test (2026-11-16, part 23, both recomps, 10 starts, no crash)

"M4 Spikelet" (DLL_APD3Z, made only through the new editor ops):
- loads (369 functions);
- patrols at 30 px/s in its own colours;
- **non-looping bite + anim_done: pass.** The bite plays once (0.7 s), then "done", a 1 s rest and walking again,
  8 times with no loop and no early "done";
- touch hurts (-10) at rest and during the lunge;
- penned kill in 4 hits, no drop, nothing hittable after.

Not run: the Enemy Maker's own Test in game / Preview in game buttons (214/215, they need the UI), touch while walking
(it bites first), and the points.

Also found:
- **Base-game copies:** the game loads one sprite set per enemy class per stage, from the instance placed first. This
  is general: with a zombie copy placed after a stock zombie, both look stock; placed first, both take the copy's look.
  The Look panel now says so.
- **Ectoplasm:** the blob alternates between rows 7 and 8 only.

## M5 (2026-11-30): a separate attack box, and own projectiles

Offline only; built while the user slept (Opus decided; nothing game-tested yet). The rest of M5 for these enemies
(own sounds: `sound` is still a format-2 word aicomp refuses; boss flags) is not part of this step.

### The attack box (own `"attack_box": true`, `"touch": false`)

- **Box 1 of each frame is the attack box** (opt-in, so older enemies keep their XEX and description SHA). It hurts
  players and can't be hit. Box 0 stays the body: what players hit and (unless `"touch": false`) what hurts on touch.
- **How the exe makes boxes [seen].** `sub_82256B88` registers, for each enabled descriptor, the current opd frame's
  hitbox 0 of the descriptor's sprite (index 1 only when 0 fails; a frame with no hitbox registers nothing). The flags
  are sprite `+0x40 | +0x3C | (+476 or 0x40000009)`: the stand-in sprite class (vtable 0x821E1408) keeps two flag words
  at +0x3C/+0x40 (vt+0xC4/C8, +0xCC/D0), fed from the part's +124/+128. Hits on an extra descriptor's box change only
  that descriptor's HP.
- **So:** a second list-1 part, the *ghost*, is drawn through a palette row that is fully transparent (T = 15). Its
  animation is always the body's + G (G = the enemy's animation count): opd frame F + i is frame i's copy, with box 1
  as its only hitbox (none when frame i has no box 1), and animation G + k is animation k on those frames. The library's
  SetPart1Anim (s199) sets the ghost with the body, so the patrol, the AI and the exe stay in step. Init adds an extra
  descriptor (+17432 = 1, one 52-byte element at +17436) for the ghost, +476 = 0x40000000 (the category alone), and
  the part flags: body 8 (can be hit) | 1 (touch), ghost 1. OnDied hides the ghost.
- **To check in game (owed):** the flag bits (bit 0 hurts, bit 3 can be hit are inferred; the zombie's 0x40000008 is a
  doubt): the attack box must hurt, a hit on it must do nothing, the body must still be hit; touch off must not hurt.
  Fallback if the bits are wrong: +476 back to 0, the ghost hittable (its hits only drain its own descriptor HP).

### Own projectiles (own `"shots"`, `"shot_id"` or `"shot_base"`)

- **The contract:** `docs/research/SHOT_MODULE_CONTRACT.md` and `shot_contract.json` (356 slots; 210 exe-called).
  The exe moves a shot (pos += vel·dt, 600 px/s cap), draws its parts, submits every box of its current opd frame as
  an attack area while +0x208 is on, runs up to 4 map probes, and removes it once +0x1F0 is set. The module decides
  when it ends.
- **One shot module per enemy** (`hodlib/scratch/shotlib.py`, real PPC, none of it copied): `dllshot<its 5 letters>`
  in `dll/shot/` of its package. The boot scan registers it under **(11, an id from the enemy's UUID)** (`shot_id`,
  given by `enemylib.save`; OpenHoD, since 2026-12-20). An enemy made before that, or for another game, has a guest slot
  for it (`shot_base`) and the id 0x6000 + the enemy's slot number. 174 accessors are generated from the contract's role lines (equal to dllshotFCbone's
  library on 582 random runs, the reference only as a test oracle); 40 are hand-written: the factory and base state
  (the reference factory run in ppcsim), destroy, the resource (the enemy's own .opd, package-relative), GetInfo,
  Setup, Update, the hit, Kill, AddPart, the part pushes, mailboxes, queue clears, iterators, ShouldSync, services.
- **Each shot:** `{"name", "anim" (one of the enemy's animations, looped), "at": [dx ahead, dy], "life" (s), "walls":
  "end"|"pass", "hit": "end"|"pass"}`, up to 8. Setup picks the row by the request's +32 (clamped), adds the part,
  mirrors it when it flies right (+0x21C = 0: our art faces left), turns the attack on and, for walls "end", the four
  probes (floor, ceiling, both walls) at the first frame's box edges. Update ends it at its life or when a probe
  reports anything. A hit on a player (s17; also s16 / s18) ends it for hit "end"; the exe's terrain contact
  (s14) ends it for walls "end" (corrected 2026-11-30, see "Cause found" below).
- **Firing ("copy the engine"):** the AI's `shoot "NAME" speed S angle A` (own shots only; a DLC shot is refused)
  compiles to `ai_shoot`, which fills the game's 60-byte request exactly as the DLC engine's shoot does (start = the
  position + the shot's at, mirrored by the side; velocity S·60 by cos/sin of A, clamped; key; +24 side; +32 the
  index; +36 power = +496; +40 0x4000002A; +44 = +480), under the VM's caps (3 a frame, 8 a second), and pushes it on
  +456 (grown with the exe's allocator); the exe's own drain fires it. s1 pushes one request of the key, which the
  stand-in constructor drains as a preload (sub_8248A690), as Legion's init does.
- **Packaging:** the store keeps `dllshotXXXXX.xex` (own.json "shot", sha256); Build modules builds its host
  libraries beside the enemy's (enemymodule.build with guest_dir dll/shot); stage copies them, refusing ones from
  another build; install copies the XEX to `dll/shot/`; the proxy sync lists it (`enemyproxy.is_own_shot_name`:
  dllshot + 5, never an official or kit name, only with its XEX in the package); share packs and .hodchapter
  manifests carry it.
- **Needs a proxy change (asked of the proxy owner through the coordinator, 2026-11-30):** modules.txt must accept
  `module dll/shot/dllshot<5>.dll|dllshot<5>.dll|modules\harmonyrecomp_dllshot<5>.dll` like the dll/enemy clone
  shape (not dllshotfcaxe). Until then the shot module isn't registered and nothing is fired (the request finds no
  registry entry: nothing is made).
- **To check in game (owed):** boot registers the key; the preload draws the shot; a fired shot flies, draws its
  animation mirrored by side, hurts on touch with the enemy's power, ends at its life, at a wall (probe values: 0 =
  nothing assumed) and on a hit; "pass" settings; the 600 px/s cap (+0x2F5 = 1 kept: S up to 10 px a frame). (The
  preload request is erased by the constructor right after its drain loop [seen: 82250F78..82250FBC], so it is never
  fired.)

### Tests

`python -m hodlib.scratch.selftest m5attack m5shotlib m5shoot`; browser suite `tests/ownshots.js`.

### Game test 2026-11-30 (HarmonyRecomp v0.6.0, release proxy with 07c6b60)

Scripts: `docs/start_here/enemy_maker_scripts/m5_test_enemies.py` (builds DLL_M5atk / DLL_M5sht), `m5_bite_walk.py`,
`m5_shots.py`. Night runner's first pass: `side-session-notes\local_6bf31d7f-…\m5_attack_box_results.md`.

- **The attack box works as designed [seen].** During the bite the extra descriptor's box is registered every frame:
  flags 0x40000001 (category | the ghost part's 1; the body's record is 0x40000008 with touch off), power 14 (shown
  as 12 HP off), owner = the stand-in's handle, mirrored with the facing (box left of a left-facing biter, right of a
  right-facing one), none on frames without box 1. A player inside it loses 12 HP per bite; the body with touch off
  never hurts; the body takes hits. So the flag bits are right (bit 0 hurts, bit 3 can be hit) and no fallback is
  needed.
- **Why check 3 failed: geometry, not code.** The player's hurt box is **8 px wide** (x ± 4) and 39 px tall (feet to
  39 px up), and `distance(player)` measures to the player's target point, about 19.5 px above the feet. Snort's AI
  bites at `distance(player) < 30`, i.e. at about 20 px apart on flat ground, with the player already inside the
  body box. The test enemy's box 1 (file x −45..−27, from the mouth outwards) then lay wholly beyond the player
  (box 825..843, player 846.6..854.6). A box that reaches into the front of the body (file x −46..−6) hits every bite
  with the player standing still (HP 279 → 183 in 8 bites). The Enemy Maker now warns when a frame's attack box
  overlaps its body box by less than 8 px (enemies_own.js `ownFrameMsgs`).
- **Boot crash with own shots (fixed).** The boot scan loads **every package file whose name contains "dllshot"**
  (case-sensitive find, `sub_82486CC8` / `sub_8224E350`, ENEMY_AI.md §2.3), not only `dll/shot/`. The staged store copy
  `data/enemy/own/<name>/dllshot<5>.xex` is a real XEX at the shot module's address under no registered module name:
  "Call to invalid or unregistered function at guest address 0x86B10000" at boot. `ownkind.staged_name` now carries it
  as `shot<5>.xex` in packages (finalize renames an older package's copy). The host libraries in `hodmods/<profile>/`
  (`harmonyrecomp_dllshot….dll`, `dllshot….<profile>.json`) are tried too, but the loader refuses them harmlessly
  ("Unknown module magic").
- **Own shots [seen, after the fix]:** the proxy registers `dll/shot/dllshot<5>.dll`, the boot scan loads it; shots fire
  from `shoot`, fly at S·60 px/s by the angle (3 → (−180, 0); 1 at 20° → (−56, −21)), draw their animation mirrored by
  side (art faces left), hurt the player (−12 for power 14), end at their life (1.5 s: 270 px; 4 s), and a "walls
  end" spit the penned biter fired toward its pen's right pillar ended within 0.2 s there (x 345 → 367; the wall probe
  is the likely cause, not proven). "pass" lobs flew through the player and on.
- **FAIL: "hits end" doesn't end the shot.** A spit fired from range ("!" pose, before any bite) hurt the player and then
  flew on past it to the end of its life (+0x1F0 stayed 0 until then). So the exe doesn't reach the hit hook that
  shotlib ends it in (s14 / s16 / s18) when it hits a player, or that hook doesn't set +0x1F0 in time. Owed: find the
  slot the exe calls on a shot's hit on a player (the DLC shots' own hit handlers), then re-test.
  **Cause found (static, 2026-11-30):** a hit on a player reaches the module as **s17**: wrapper s12 kind 2 → exe
  handler `82484918`, which calls wrapper s32 when the other record has the body bit 0x08. Our s17 was a nop. s14 (wrapper
  s27) is the exe's terrain contact from the move step. shotlib now ends a shot in s17 (and s16 / s18) for "hit":
  "end", and in s14 only for "walls": "end" (`CONTACT_ENDS`; SHOT_MODULE_CONTRACT.md §2 "Correction"). Game re-check
  owed.
- **Not checked:** the 600 px/s cap; a hit on the attack box doing nothing (the ghost's flags lack bit 3).

## Own sounds (2026-12-01): design

Enemies made from scratch get sounds of their own and the game's sounds, as clones and base-game copies have had since
2026-11-29 (`hodlib/enemysounds.py`, ENEMY_SOUNDS_RUNTIME.md). Offline only; nothing here is game-tested. Boss flags
are left out (they need a game test).

### What the author does

- **Sounds list** (the Enemy Maker's existing one, now shown for own enemies too): import any audio file ffmpeg reads
  (wav, mp3, ogg, flac, ...; `enemysounds.import_sound`: PCM16 mono 22050 Hz WAV in `projects/assets`, cut to 10 s).
  Up to 16 sounds, names as `NAME_RE`, the bank (one language) at most 512 KB (about 11 s in all).
- **Per action**, in the new "Sounds on" box of the own enemy's Behaviour tab and in each row of its Shots tab: a sound
  for *hurt* (each hit that leaves it alive), *death*, and *each shot when fired*. Each pick is one of its own sounds
  (by name) or one of the game's sound effects (by number, the AI tab's existing Sounds… picker list).
- **In the script** (needs "my AI"): `sound "NAME"` (its own) and `sound N` (the game's), as for clones.

Data: the level / library entry keeps `"sounds": [{"name", "file"}]` as for clones; the own section (ownedit) gets
`"sound_on": {"hurt": REF, "death": REF}` and `"sound": REF` per shot, REF = a name (str, one of its sounds) or a game
sound number (int 0..65535). Absent = no sound; an own enemy without sounds builds the same XEX as before.

### How it plays (the engine's own calls, no proxy change)

- **The bank load is the stand-in's own.** The stand-in's Init (`822510C8`, 822521B4..82252294) calls the module's
  **s103 GetSoundBankName**; a non-empty answer N makes it load `"<mount>:" + "\data\sound\" + N` with `825912B8`, the
  path Dracula's, Warg's and Beelzebub's modules use for their voices. The mount is the package the stand-in came from,
  so the bank is read from the enemy's own package. Today guestlib's s103 returns 0.
- **The tag** is `O_` + the 5 letters of its build name (`DLL_Gloop` -> `O_Gloop`; `_` added when it would end in
  "SEL", as `clone_tag`): bank `VX_ENEMY_O_Gloop` (+ the `VXJ_` twin the game swaps to with Japanese voices), cues
  `VX_O_Gloop_S00`.. in the Sounds list's order. The tag is fixed in the XEX at build (the cue names are in its data), so
  it comes from the build name, not the install's case-flipped game name. Another package with the same build brings the
  same bank name: the first one loaded serves both (same build; if its author changed a WAV under the same name
  between the two levels' builds, one level plays the other's audio: a rare case, accepted, as the XEX holds no audio).
- **Once a stage, not once an instance.** Init runs for every placed copy, and the game loads a bank again each time it
  is asked (2 of the loader's 32 ring requests while queued, 2 of its 64 jobs and the whole bank in the 16 MiB heap
  until stage end: ENEMY_SOUNDS_RUNTIME.md §6). So our s103 answers the name only when (a) no load request in the ring
  (`0x8291A2A0`, 32 x 0x10C, type 1) and no in-use entry of the sound-bank list (`*0x8291CCF8`, capacity
  `*0x8291CCF4`, +0x100 non-zero) has a path ending in `_ENEMY_<tag>.xsb` (either language; a pending unload, a
  type-2 ring record, counts as "not loaded"), (b) there is room: live requests `*0x82902840` <= 28, at least 4 free
  jobs (`0x8291C420`, 64 x 0x1C, +0 = -1), both bank lists below capacity (`*0x8291CCE4` < `*0x8291CCF4`,
  `*0x8291CCE8` < `*0x8291CCEC`), and (c) the module has not asked yet this stage (design review 2026-12-01: a load
  that fails, heap full, leaves nothing in the lists, so without (c) every copy would try again, each holding 2 jobs
  till stage end). (c) is a module global set on answering; the stage is the stage manager `*0x8291D9C8` and its
  elapsed seconds (+0x50, 0 at each stage start): another manager or a smaller elapsed time than the largest seen is a
  new stage, and s5 (every frame of a live copy) keeps the largest seen, so a new stage at the same manager address is
  told apart even when every Init runs at t = 0. Otherwise 0 (no load from this copy). The ring, job table and list
  headers are plain `0x8291xxxx` globals; the list array behind `*0x8291CCF8` lies above 0xE0000000, where the
  recompiled module's own loads add the SDK's 0x1000 themselves (`REX_PHYS_HOST_OFFSET`).
- **Its own sound:** a 12-byte record `{cue name pointer, float x, float y}` pushed on the **s94 queue (+252)**; the
  exe's drain `82257310` calls `82239218(name, (int)x, (int)y, 0)` after the hook and clears it (s99). With force 0 it
  plays only while the stage runs; an unknown cue (bank not loaded yet or failed) plays nothing.
- **A game sound:** `{u32 id, float x, float y}` on the **s95 queue (+236)** -> `82250AD8(id, x, y)`, the call every
  base-game and DLC enemy uses for `sound N`.
- Both queues grow through the exe's allocator like the shot queue (`_pushreq`): a generic `_pushq` (12-byte records, at
  most 8 queued per queue, else dropped). The position is the enemy's (+164 / +168).
- **Where:** the script's `sound` words (EXT 38 / 43, so far refused by aicomp: now compiled to `ai_gsound` /
  `ai_osound`, under the VM's cap of 2 a frame and 8 in 60 frames, `hodai_vm.h` Rate, the same argument checks as the
  engines: finite, 0 <= N < 0x10000 / < its sound count); **hurt** in **s31 OnDamaged** (inside push(2)/pull(2), only
  while HP +488 > 0); **death** in **s32 OnDied** (the zombie plays its death sound there); a **shot's** sound in
  `ai_shoot` once its request is queued. Event sounds are not capped (the exe's hit cooldown and the shot caps bound
  them). Other AI words with format 2 (velocity, room, sin, ...) stay refused.

### Build, packaging, install

- **Build** (ownedit.build): the AI is checked with the sound names (`aicomp.check_ai(ai, shots, sounds)`); the XEX
  gets s103 + the queue routines + a cue name table only when the enemy has sounds or picks game sounds. own.json
  records `"sounds": [names]` (only when it has any) and the description SHA covers the names, so adding, removing or
  renaming a sound makes the build stale ("build it again"); a changed WAV under the same name does not (the XEX does
  not depend on the audio).
- **Level check / staging:** own enemies may have `sounds` (customenemies.check_project); a level's entry's names must
  equal its build's (`ownkind.stage`), else "its sounds differ from the ones its build was made with: build it again".
  The WAV files travel as clones' do (`data/enemy/custom/sounds/ce_<id>_NN.wav`, also in a .hodchapter).
- **Install** (`ownkind.finalize_one`): `enemysounds.bank_from_assets(own_tag(name), sounds, ...)` writes
  `data/sound/VX(J)_ENEMY_O_<letters>.xsb/.xwb` into the package, as finalize does for clones.

### Limits and the sound memory estimate

16 sounds, 10 s each, 512 KB a bank (enemysounds); the bank counts in the Mod Loader's sound memory estimate like any
level pack's `VX_ENEMY_*` bank once installed (soundbudget `_classify` "stage"). With several own enemies with sounds in
one stage the "Bigger sound and object memory" mod may be needed: the estimate says so. A bank that does not fit loads
as nothing (no crash): the enemy is silent.

### Validation messages (all at save / AI check / build / level check)

- `sound "X"` with no such sound: enemyai's OWN_SOUND_UNKNOWN / OWN_SOUND_NONE (unchanged).
- A pick naming a sound that is not in its list: "<enemy>: its <hurt|death|shot NAME> sound "X" is not one of its
  sounds"; a number outside 0..65535: "... must be a sound name or a game sound number 0 to 65535".
- Bad or too many sounds, too long a bank: enemysounds' existing messages.
- A level's sounds differing from the build's (above).

### Owed game checks (next runner; note in side-session-notes)

1. The bank loads once with 3 copies placed (bank lists: one `VX_ENEMY_O_*` entry; ring never above 28).
2. `sound "NAME"`, `sound N`, hurt, death and a shot's sound are heard at the enemy (audio meter).
3. Japanese voices on: the `VXJ_` twin loads and plays.
4. A second stage start: the bank loads again (the game unloaded it at stage end).

## Boss setting (2026-12-02)

Offline only; nothing here is game-tested. An enemy made from scratch can be a boss to the game, as a DLC clone made a
boss (`enemyclone.clone_fixes` + `hodai_engine.cpp` HODAI_MADE_BOSS, game-tested 2026-11-29 with an Axe Armor clone).
No base-game or DLC code is edited or hooked: everything is in the enemy's own module, through the slots the exe
already calls (BOSS_STAGE_DEPENDENCIES.md §1, §5; ENEMY_AI.md §1.1).

- **The author:** the Enemy Maker's "Counts as the stage's boss" (the same box as clones and base-game copies) for
  kind "own". Data: the own section's `"boss": true` (written only when on, so other enemies keep their XEX and
  description SHA). The build records `"boss": true` in own.json; the level entry's own part carries `"boss": true`
  (enemylib._own_entry, ceFromLib, sanitizeProject, ownkind.clean) so the level check counts it among the stage's bosses
  (isBossName / ceBossSet: the boss chest, the first-boss rules); `ownkind.stage` refuses a level whose setting differs
  from its build ("build it again").
- **The module** (guestlib `EnemySpec.boss`):
  - the base constructor stores **+61 = 1**; s12 (IsBoss, the generic `lbz r3,61`) answers it, and the stand-in
    constructor stores it at its +0xEC, so the spawn (`0x8224C478`) makes the first such enemy the stage's boss
    (the intro, the Boss tag, the boss HP scaling of the HP setter `0x82240538`; the HUD's boss bar follows the same
    boss slot [inferred]);
  - **s13 TakeBossStart** raises **+62** once a player's room is its own (+544 target room == +545 own room) while it
    lives (+64 == 0), and keeps it (the stand-in latches it too): the boss music, as Legion's pre-think does;
  - **s14 / s35** raise **+63** (the music fades) and **+65** (-> the exe's +467 on that pull: the stage clear when it
    is the stage's boss) once it is dead (+64), as R. The Count's defeat does.
  The events come from the getters, not the think, so idle, patrol and AI enemies all get them. Difference from the
  clone engine: there the bytes are set in the think and read at the next pull; here the getter sets and returns them
  in the same pull (+65 reaches +467 on the pull that reads the death) [inferred harmless: exe bosses set +467 right
  after +466].
- **Several placed:** the first one created is the stage's boss; the others still play their boss music and never
  clear the stage (as clones). A boss needs a boss chest (treasureBox style 4) in the level: the level check flags it.
- **Tests:** `python -m hodlib.scratch.selftest bossunit bossxex bosspackage` (selftest_boss.py); browser suite
  `tests/ownboss.js`.
- **Owed game checks:** `docs/start_here/enemy_maker_scripts/owed-game-tests.md` items 233-235 (own sounds: 236; the
  M5 attack-box hit check: 237).

## ROM art and sound for enemies made from scratch (design, 2026-12-05)

Asked by the user (through coordinator 14): an enemy made from scratch takes its sprites and its sounds from the
player's own ROM or game, through the same readers as the `rom-sprite` / `rom-sound` recipes (ROM_ART_RECIPES.md).
Packages carry only the recipe; each player's tools draw the art and sounds from their own copy. It is the M4 step 5
"game art" path (pictures referenced, never embedded, drawn again on the player's PC) with a ROM in place of the base
game or DLC, and the ROM taken through the Mod Loader's resources machinery (`hodlib/resources.py`).

### Data (the own section, version 2 only when it is used)

```json
"rom": {"game": "AAME", "table": "cotm", "enemy": "skeleton",
        "resources": {"sources": [{"id": "rom", "label": "...", "kind": "gba-rom", "required": true,
                                   "accept": [{"id": "usa", "label": "...", "game_code": "AAME",
                                               "files": {}, "sha256": "<whole ROM>"}]}],
                      "files": [{"name": "raw/rom/rom.bin", "from": "rom", "get": {"offset": 0, "size": 8388608},
                                 "sha256": "<...>"}], "make": []},
        "sources": {"body": {"format": "cotm-enemy", "enemy": 12}}},
"frames": [{"rom": {"src": "body", "frame": 3}, "palette": 0, "pivot": [x, y]?, "boxes": [...]?}, ...]
```

- `rom.resources` is a resources block (format 1) with exactly one source, id `rom`; `rom.sources` are `romart`
  source dicts of a `rows`-capable format (`cotm-enemy`, `gba-sprite`, `gba-cells`, `ds-sprite`, `ooe-sprite`, ...),
  checked by `romart`'s own source parser against `rom.game`. `table`/`enemy` only say which picker entry it came from.
- A frame `{"rom": {"src", "frame"} | {"src", "anim", "step"}}` is that source frame composed into one picture
  (`romart`'s `image`, flips applied) in palette `palette` (index into the source's palettes); its pivot defaults to
  the source frame's origin, its boxes to none (the author draws them, as always: hit boxes stay the maker's).
- Own sounds: a library enemy's `sounds` entry may be `{"name", "rom": {<rom-sound source dict>}}` in place of
  `{"name", "file"}`; it needs the same `rom` block (one ROM per enemy). Decoded by `romsound` to PCM16 mono 22050 Hz.
- `v` is 2 when `rom` is present (older tools then say "made with newer tools"); 1 otherwise, so existing enemies
  are unchanged.

### Where the ROM's files are kept

`Resources(<loader data>/enemy-resources, <enemy game name>, rom.resources)`: the same class, folder layout and checks
as a mod's resources (`<name>-RESOURCES-<spec hash>/raw/...`, sha256-checked), in the tools' own data folder (never
%LOCALAPPDATA%, never the game). The editor takes them when the author picks the ROM; on another PC the Mod Loader
takes them when the player picks theirs. Only the files the block names are kept (the sprite's files, or the GBA ROM
range); they never go into a package, share pack or `.hodenemy`.

### Picking an enemy (the editor)

Per game, a table `tools/hodlib/rom_enemies/<table>.json` (shipped; offsets, frame numbers and sha256 only, no game
data): `{"game", "label", "kind", "accept", "enemies": [{"id", "name", "files", "sources", "frames": [frame refs],
"anims": [{"name", "keys", "loop"}], "sounds": {"hurt": {...}, "death": {...}}}]}`. The Art tab's "From a ROM…" asks
for the game and the ROM file, takes the files, lists the table's enemies with their first frame, and on "Use" sets
`rom`, the frames, the animations (as "Start from…" does, asked first) and the hurt/death sounds. Tables are made
from the author's ROM by scripts (`tools/rom_enemy_tables.py`), checked against it in tests when it is present.

### Build, packaging, install

- Build: `frame_inputs` draws ROM frames from the enemy's resources folder (Reader); a missing or damaged folder says
  "pick your <label> in the Enemy Maker (Art: From a ROM…)".
- Like game art: own.json gets the rebuild record plus `rom: {game, label, spec hash}`; `ownkind.stage` never copies
  sprites drawn from a ROM, an auto portrait, or a bank holding ROM sounds; `finalize_one` uses the local build when
  intact, else draws again from this PC's enemy-resources folder, else refuses: "<enemy> needs your <label>: choose
  it in the Mod Loader". The chapter manifest lists `needs_rom: [{enemy, label, game}]`.
- Mod Loader: a chapter whose manifest has `needs_rom` shows, per enemy, the ROM it needs and a "Choose your copy…"
  button (the native file dialog), which runs `Resources.extract` for that enemy's block (taken from the installed
  package's rebuild record); Start refuses until it is ready.

### Not in this step

Other ROM sources than the tables made here (a modder may still write `rom` by hand), per-part palettes (one palette
per frame), animations' timing beyond the table's, a ROM per frame (one ROM per enemy).

### As built (2026-12-05, parts 1 and 2)

Where the build differs from the design above, or adds to it:

- **Tables:** no enemy has hurt or death sounds (the game's AI code plays them, no table ties them). Instead each
  table has a top-level `"sounds"`: Circle of the Moon `{"format": "m4a-song", "songs": 455, "files": []}` (any song
  number; music and effects share them), Order of Ecclesia `{"format": "sdat-strm", "sdat": "data/sound_data.sdat",
  "strm": [198 STRM_EN_* names], "files": [the sdat]}`. The table's store (`table-<id>`) takes the sounds' files too.
- **Editor ops** (`tools/editor/enemymaker.py`): `own_rom_games`, `own_rom_take` (no `path`: the system's file
  dialog), `own_rom_enemies` (each ROM file read once), `own_rom_use` (also gives each ROM frame a body box from its
  drawn outline when the ROM is on this PC; ROM sounds of another ROM leave the Sounds list, named in the note),
  `own_rom_sounds`, `own_rom_listen` (a WAV data URL), `own_rom_sound` (adds `{name, rom}`; the enemy's block takes the
  sdat when a stream needs it). `own_sounds_info` counts ROM sounds in the bank estimate when the ROM is here.
- **Editor page:** Art tab "From a ROM…" dialog (`enemies_own.js` ownRom*): the game, "Choose your copy…", the enemy
  grid with Use (asked first), and the ROM's sounds (a stream list or a song number, Listen, Add). The Sounds list
  shows ROM sounds ("ROM №355 · 2.83 s"), plays them, keeps the source on a rename, and has "From the ROM…". The
  level editor keeps `{name, rom}` sounds in a level's copy of the enemy (`editor.js`).
- **Mod Loader:** the needs come from the chapter's custom enemy recipe (its own sections carry the rom block;
  `ownrom.pack_needs`), not from an installed package. The card shows the ROM and "Choose your copy…"
  (`/api/chapter/rom`, `dump:<kind>` dialog, `ownrom.take` for every enemy of that ROM). **Install** (and the plan's
  Install) refuses until it is ready; Start needs nothing more, because an installed chapter's sprites were drawn at
  install.
- **Store folders:** `dll-abcde-RESOURCES-<hash>` per enemy, `table-<id>-RESOURCES-<hash>` for the picker; an enemy's
  folder is filled from the table's when the files match (`fill_from_table`).
- **CotM idle frame:** `cotm_gfx.enemy_sprite`'s idle frame now maps animation 0's first step (a part index) to the
  frame starting at that part (`frame_of_part`); the Worm and Bomber ports are unchanged (one part per frame / 0).
- **Examples:** `examples/rom_enemies/` (CotM Skeleton on the patrol, OoE Bat), made by `make_examples.py`.
- **Tests:** `python -m hodlib.scratch.selftest romunit rompackage`, `python -m hodlib.test_rom_enemies` (both USA
  ROMs at the checkout root), `rom_enemy_tables.py --check`, page suite `tools/run_suites.py ownrom` (needs both ROMs
  taken on this PC; skips otherwise).
