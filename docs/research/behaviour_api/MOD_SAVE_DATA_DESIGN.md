# Mod save data: design (2026-11-29; one Sonnet review applied; R8 decisions open, §9; R1-R7 researched in code 2026-11-30, §8b; stores moved next to the game save 2026-11-30, §1.2)

**Location change (user, 2026-11-30, §9 items 1 and 6):** stores no longer live in each HoD Tools install's
`loader_data`. They live under the game's content root, next to the game save:
`<content root>\hodmods\<uuid32>-SAVES\<xuid>\` (`Documents\harmonyrecomp` by default). Every section below uses
the new place. The proxy learns the root from the start (§1.5), and two installs that share one save share the
stores and one lock (§1.6).

**Build status (2026-11-30):** the Mod Loader's side is in `tools/hodlib/modstores.py` (paths, file + CRC, lock,
list / view / Export / Import / Clear / Restore / Delete, the remove dialog's delete, `stores.txt`) and
`tools/hodlib/behaviourmod.py` (the block's `store_from`, the `uuid` / `store_from` / `debug_store` lines); tests in
`tools/hodlib/test_modstores.py`. Its decisions are §9 items 9-15. Wired into the Mod Loader: the start
(`Mods.write_behaviour`), `Mods.remove`'s "Also delete its save data", `/api/stores/*` and the "Mod save data…"
dialog under "Clear chapter save data…". Debug mode's test store is a third choice of the Debug option
("On, and use a test store", value `store`: `behaviourmod.DEBUG_STORE`; a choice rather than a second tick box, so it
can't be set with debug mode off; 2026-11-30). Not built: the proxy's part (brief for the HoD proxy session in the side notes, `mod_save_proxy_brief.md`). Until a
proxy build carries `hodstores 1`, stores are off and nothing is written.

**Correction (2026-11-30, §8b.1):** the save's load and writer were swapped in earlier text. The **writer is 8259CC08**
(file write 826573F0); the **load is 8259CF98** (file read 82657128). §8a and `SAVE_NUMBER_KEYED_FIELDS.md` are fixed.

Plan entry: `docs/start_here/MAIN_COORDINATOR_START_HERE.md` §4 task 6. Design only, no code. The proposed spec text
(v0.22) is at the end and is **not** merged into `BEHAVIOUR_API_SPEC.md` yet (two other sessions are working on the
behaviour API; the coordinator decides when it goes in).

## 0. Summary

- Each mod gets a small **key-value store per game save** ("mod store"): `hod.store.get/set`.
- **Where (user, 2026-11-30, replacing 2026-11-29's "in the mod's own folder"):** next to the game save, under the
  game's content root: `<content root>\hodmods\<uuid32>-SAVES\<xuid>\store.json`, one folder per mod and one
  sub-folder per game profile. The content root is `Documents\harmonyrecomp` by default; it is the folder the Mod
  Loader launches the game with. The folder name has no version or hash in it, so a mod update, a reinstall or a new
  resources folder never moves or wipes it. Every HoD Tools install that plays this game save sees the same stores
  (§1.2, §1.6, §6).
- **Who writes:** the HoD proxy while the game runs; the Mod Loader only reads, clears, exports and imports. It does
  so only while no game holds the stores' lock, from any install (§1.6), which is stricter than
  `_need_game_closed`.
- **When:** a mod's changes are committed **when the game commits its own save** (so mod progress and game progress
  never disagree), plus an optional rate-limited `hod.store.flush()` for data that isn't tied to the game's progress.
- **Safety:** each handler call's changes roll back if it fails; written right after the game's own save write
  (on the game's save worker; §2.4) with temp file + flush + replace and a `.bak`; a CRC over the exact bytes; a damaged file falls back to `.bak`; nothing
  but the player's own Clear ever deletes a store.
- **Caps:** 64 KB serialized and 1,024 keys per mod per save; values like `hod.shared` (numbers, strings ≤4 KB, flat
  tables).
- **Online:** each machine keeps its own player's store; a mod only ever sees the local save's store. Other players'
  progress is never visible unless the mod sends it with `hod.net`. No online restriction.

## 1. Where the file lives

### 1.1 Facts (from the repo)

- The game's save: `<content_root>\<xuid>\58410A7A\00000001\dchd_savedata\savedata.dat`, 15,104 (0x3B00) bytes,
  big-endian, no checksum, fixed arrays (32 chapters; high scores 13020, best times 13276, music 13520/13913, cleared
  flags 14012; kill counters; one inventory byte per item id at +0x3E8, copies in the high nibble). `<xuid>` is the
  profile (e.g. `B13EBABEBABEBABE`); `0000000000000000` is "all profiles" (DLC), never a save owner.
  (`tools/modloader/modloader.py` `saves()`, `save_folders()`, `clear_chapters()`; `tools/hodlib/savemusic.py`.)
- In memory the game keeps the same block at GameData +0x1018 (the "save model": `tools/hodproxy/familiars.h`
  `kSaveModel`, `nathan.h` `card_copies`, `save_equipment`). The game itself has no room for mod data in it.
- One save per profile (`dchd_savedata`); several profiles can exist on one PC (the Mod Loader already lists every
  `<xuid>` folder).
- **The content root** is the Mod Loader's `content_root` setting (`modloader.py` `config()`, `content_root_for`).
  The Mod Loader launches the game with `--user_data_root <content root>` (`hodlib/dlcdiag.py` note 3). It is
  `Documents\harmonyrecomp` by default (`gamepaths.default_content_roots`). All Wrexxial installs share it unless a
  launch passes another `--user_data_root` (§8b.7). `loader_data`, by contrast, belongs to one HoD Tools install
  (`<game>\HoD Editor Files\tools\modloader\loader_data`).

### 1.2 Decision (user, 2026-11-30): next to the game save

The first decision (2026-11-29: "Mods can already have their own folder (for assets), saves should go there as
well") put the stores beside the mod's resources in `loader_data\hodmods\`. R7 then showed that one game save can be
played from several HoD Tools installs, each with its own `loader_data` (§8b.7, §9 item 6). The user chose
(2026-11-30) to put the stores **under the content root, next to the game save**, so mod progress goes wherever the
game's progress goes.

```
<content root>\                              Documents\harmonyrecomp by default (§1.1)
    B13EBABEBABEBABE\58410A7A\00000001\dchd_savedata\savedata.dat    the game's save (not ours)
    0000000000000000\...                     the game's DLC (not ours)
    hodmods\                                 HoD Tools' folder in the content root (created by the first write)
        store.lock                           held by a running game's proxy (§1.6); empty
        store.lock.info                      who took it last: exe path, PID, time (information only)
        3f2a...c9-SAVES\                     one mod's saves (its UUID's 32 hex digits): never touched by install,
                                             update or sweep
            owner.json                       {"uuid", "name", "id"}: for display only (UUID_IDENTITY §8)
            B13EBABEBABEBABE\                one folder per game profile (the game's save owner, §1.1)
                store.json                   the mod's store for that profile's save (§3)
                store.json.bak               the previous good copy
                save_id.json                 which game save this store belongs to (§1.4)
            B13EBABEBABEBABE.old-20261129-2104\   a store set aside when its game save was replaced (§1.4)
            debug\B13EBABEBABEBABE\          the test store of debug mode (§4.5)
        _profiles\B13EBABEBABEBABE\numbers.json   the numbering the profile's save is in (UUID_IDENTITY §6; §6.1)
        _backups\                            copies made before a Clear, a Remove's delete or an Import (§2.1, §6)
```

- **The key is the mod's UUID** (32 lowercase hex digits, no dashes), as UUID_IDENTITY §8 decided. If the store is
  built before UUID piece C4, the build may use the mod id in its place (`shield-rod-SAVES`). C4 then renames the
  folders as UUID_IDENTITY §8 says. Nothing ships before C4, so no player sees an id-named folder.
- **Built-in mods** (the ones in the tools' `mods\` folder) use the same `<content root>\hodmods\<uuid32>-SAVES\`.
- **Nothing in HoD Tools' install, update or sweep code reaches this folder.** `resources.sweep`/`delete_all` only
  look in `loader_data\hodmods\`. `behaviourmod.write_mods` only writes `<feature root>\behaviour\`. The Mod Loader
  never treats a store as an orphan because its mod is not installed *here*: another install may have it (§1.6, §6).
  The code must keep it that way. Test it: install, update, reinstall, re-extract resources and remove a mod, and
  check `-SAVES` is still there each time.
- **The game's own folders:** `hodmods` has no `58410A7A\00000001\...\savedata.dat` inside, so `saves()` and
  `save_folders()` (which glob `*\58410A7A\00000001\*\savedata.dat`) never list it as a profile. The runtime is not
  known to care about extra folders in the content root (owed check 6, §8b.9).
- **HoD Tools updates and uninstalls** don't matter any more: stores aren't in `loader_data`. Deleting a HoD Tools
  install keeps every mod's saves, as it keeps the game's save.
- **Not the proxy's `<game>\hodmods\`:** the game folder's `hodmods` (modules.txt, baseclones.txt, fastplay files) is
  another folder with the same name. If a content root is ever the game folder itself, the two would be one folder.
  The start then refuses stores with a message, and the proxy refuses them too (§1.5).

### 1.3 Following the game's save slot

HoD has one save per profile (`dchd_savedata`), so "save slot" = profile here:
- The proxy finds the profile the game loaded and uses `<root>\hodmods\<uuid32>-SAVES\<xuid>\`. **R2 (§8b.2):** on Wrexxial v0.6.0
  there is exactly one profile per run, user 0, with the SDK's fixed offline XUID `B13EBABEBABEBABE`; it can't change in
  a run. Take the `<xuid>` from the save folder path (the host-side open of `...\dchd_savedata\savedata.dat`), or the
  SDK default (the same open gives the root check of §1.5); **never from `XamUserGetXUID` with type mask 2 or 4**, which Wrexxial's netplay answers with the
  *online* XUID. Another profile gets another folder; switching profiles in a run switches stores (the `store` event,
  §2.3); on Wrexxial that can't happen today.
- `0000000000000000` is never a save owner; with no profile found, the store stays not ready (`hod.store.ready()`
  false) and nothing is written.
- If the runtime ever has two local profiles at once, the store follows the profile of the game's player 1 (R2).

### 1.4 A fresh, deleted or replaced game save

The store sits beside the game's save but in its own file, so the proxy must notice when the game save it belonged
to is gone. It
must **never hide or drop a store on a guess** (review M1): file creation times change with `clear_chapters`
(temp + replace), sync clients, backups and copies to another PC, so they are no evidence.
- **The only automatic trigger:** the proxy sees the game **create** `savedata.dat` where none existed (R1, §8b.1:
  the writer 8259CC08 starts with the save manager's cached content data, 0x82931EB8+0xE8, at 0: the load found no
  `dchd_savedata` (result 0x12) or failed, and the title reset the model with 82224608 before this write). Then it renames
  `<xuid>\` to `<xuid>.old-<yyyymmdd-hhmmss>\` (never deletes) and starts empty. The Mod Loader lists set-aside
  stores and can restore one (§6).
- `save_id.json` (`{"format": 1, "xuid": "...", "first_seen": "<date>", "save_size": 15104, "save_mtime": ...}`),
  written by the proxy with the first store write for that profile, is information only. When it doesn't match what
  the Mod Loader sees (a save folder moved to another profile, a restored file), the Mod Loader shows "may belong to
  another save" next to the store, and the player decides (keep, clear, move to another profile). The proxy keeps
  using the store. (The earlier `content_root` field is dropped: the store now sits inside that root, and a moved or
  copied root carries its stores along, which is right.)
- **The player copies an older `savedata.dat` over the current one:** the store may be ahead of the game. Accepted: a
  store is "what the mod saw", not proof of game state (§4.4).
- **The whole content root copied to another PC** (or backed up and restored) takes the stores along, since
  `hodmods\` is inside it. **Only `savedata.dat` copied** doesn't: the Mod Loader's Export/Import (§6) does that.
- **The Mod Loader's "Clear chapter save data…"** doesn't touch stores. Mods that keep per-chapter data see
  `stage_start` for a chapter whose records are empty and may decide themselves.

### 1.5 How the proxy learns the root, and the only places it writes

- **The start writes one file for all mods,** `<feature root>\behaviour\stores.txt`, in UTF-8 without a BOM, with LF
  line ends. `behaviour.txt` stays ASCII, and a Documents path may hold non-ASCII letters (a user name). This is a
  loader-contract addition, like `LOADER_CONTRACT_2026-11-29.md`'s `row` lines:
  ```
  format 1
  root C:\Users\<name>\Documents\harmonyrecomp      the content root this start launches with (absolute)
  tools 0.5.6-SUPERALPHA                            the HoD Tools version (information, §3.1)
  ```
  Each behaviour mod's `behaviour.txt` gains `uuid <uuid32>` (its store's key) and up to 4 `store_from <uuid32>`
  lines (§6). With no `stores.txt` (an older loader, or a launch without the Mod Loader), stores are off. Every mod
  then sees `hod.store.ready()` false and status `"off"`, and nothing is written.
- **The proxy builds every path itself:** `<root>\hodmods\` plus `<uuid32>-SAVES\<xuid>[.old-<date>]\` or
  `<uuid32>-SAVES\debug\<xuid>\`, plus a fixed file name (`store.json`, `.tmp`, `.bak`, `save_id.json`, `*.bad-<date>`),
  and `store.lock` / `store.lock.info`. Each part is checked against its pattern: `[0-9a-f]{32}` (or the pre-C4 mod id rule), a 16-hex
  xuid that is not all zeros, a fixed name. No path from a script or a data file ever reaches the file system. The
  proxy writes nowhere else. In particular it never writes `_profiles` (the Mod Loader writes it, UUID_IDENTITY §6)
  or `_backups`.
- **The root is checked before it is used.** It must be absolute, a local drive or a UNC path, with no `..`, and not
  the game's own folder. It must also be **the root of the save the game actually opens**: R2's host-side open of
  `<root>\<xuid>\58410A7A\00000001\dchd_savedata\savedata.dat` gives that root, and the two are compared
  case-insensitively after `GetFullPathNameW`. If they differ (for example a launch script passed another
  `--user_data_root`), the stores stay not ready (status `"off"`) and the log says `store: root <a> is not the
  save's root <b>: stores off`, so a mod's data never lands beside the wrong game save.
- **No following links:** if `hodmods` or a `-SAVES` folder is a reparse point (a junction or a symlink), the
  proxy refuses it (status `"off"`, logged). The Mod Loader shows the same, and the player can fix it.
- Folders are created on the first write, never at load: a mod that never sets a key leaves nothing behind.

### 1.6 Several HoD Tools installs, one game save

The stores now follow the game save, so two installs that share a content root **share the same stores**. Used one
after the other, that is the point of the decision: each install's mods see the progress the other made. What needs
rules:
- **One writer at a time: `store.lock`.** At boot, whenever a valid `stores.txt` is present (with or without
  behaviour mods on), the proxy opens `<root>\hodmods\store.lock` with `CreateFileW(..., GENERIC_READ|GENERIC_WRITE,
  share 0, OPEN_ALWAYS)` and keeps the handle until the process ends. (It creates `hodmods` for that: the one folder
  made before a write.) Windows frees the handle when the process dies, crash included, so a lock is never left
  behind. The lock file itself stays empty, because nobody else can read it while it is held. Right after taking it,
  the proxy writes `store.lock.info` beside it (a normal file: the game's exe path, PID and time; information only,
  never trusted as the lock).
  - **Boot timing:** if the open fails, the proxy retries for 5 seconds before giving up. This covers a Mod Loader
    action that is just ending. The Mod Loader always **releases the lock before it spawns the game**: a start that
    holds it for the `numbers.json` remap closes the handle first, so the game it launches never locks itself out.
  - A **second game** on the same root (two installs run at once) still can't open it after the retries. Its stores
    stay read-only and not ready, with status `"in_use"`, and the log says `store: <root>\hodmods\store.lock is held
    (<store.lock.info's exe, if readable>): stores read-only`. Two games on one save already fight over
    `savedata.dat`, so nothing more is promised.
  - **The Mod Loader of any install** takes the same lock, the same way, for the length of each store action (§6):
    View, Export, Import, Clear, Restore, the remove dialog's delete and C4's folder rename. It also takes the lock
    for the start's `numbers.json` remap (UUID_IDENTITY §6; §6.1 here). If the lock is held, it refuses with "a game
    using this save folder is running, maybe from another HoD Tools install (`<store.lock.info's exe>`): close it
    first". Two Mod Loaders at once are serialized by the same lock.
  - **A game that holds no lock:** an older loader, or a launch without the Mod Loader (no `stores.txt`), writes
    `savedata.dat` but never a store, so it can't corrupt one. The remap rewrites the save itself, though. So the
    remap, and every store action, also refuse while **any** `harmonyrecomp.exe` is running (`procs.running`, the
    image-name check; any install, read-only). This is stricter than `_need_game_closed`, whose `game_running` only
    sees this install's exe. A game in another user's session or on another PC that shares the folder over the
    network is not covered (accepted: rare).
- **Different mod versions in the two installs:** both write the same `store.json`. A mod's `data_version` (§3.3)
  may then be newer than the code reading it. The engine cannot know what is "newer" for a mod's own schema, so this
  is a mod-maker pattern (§4.4): if `version()` is higher than your code knows, treat the store as read-only. A newer
  file `format` (an older proxy in the other install) is already handled: status `"newer"`, read-only (§3.1).
- **Item numbers differ between installs** (each has its own registry). The save itself is kept right by the shared
  `numbers.json` (UUID_IDENTITY §6, now next to the save: §6.1). A store never holds raw item numbers: §4.4 already
  says to keep names or UUIDs.
- **What the Mod Loader shows:** the "Mod save data…" table marks a store whose mod isn't installed in this install
  as "not installed here" (never "orphan"). It shows `owner.json`'s name and the HoD Tools version that last wrote
  the store (§3.1 `tools`).

## 2. Who writes it, and when

### 2.1 Proxy at runtime, Mod Loader offline

- Only the proxy runs while the game runs, and only it knows when the game commits. It **loads** a mod's store when
  the game has loaded its save (R1) and **writes** it at commit points (2.2).
- The Mod Loader **never writes a store while a game holds `store.lock`** (any install's game on this content root,
  §1.6). Its actions (§6) hold the lock themselves. Before changing anything they keep a copy in
  `<content root>\hodmods\_backups\`, beside the stores, so the copy follows them like the stores follow the game
  save, and any install can restore it. (`clear_chapters` keeps its game-save copies in `loader_data\save_backups`
  as today: that is the game save's history, not a store's.)
- Install, update, reinstall, re-extracting resources, turning a mod off and the start's `behaviour\` rewrite never
  touch `<uuid32>-SAVES\` (§1.2, §6).

### 2.2 Commit points

| Point | What is written |
|---|---|
| **The game commits `savedata.dat`** (hook R1) | every mod store with committed changes since the last write (2.4) |
| `hod.store.flush()` (only at `stage_end` or in a `menu` event; ≤1 per 10 s per mod) | that mod's store |
| Clean exit (quit to desktop, window close) | nothing new: the game's own unsaved progress is lost too. An in-flight `flush()` write is finished first (2.4) |
| Crash | nothing new; the last write stands |

Rationale: the usual mod data is tied to the game's progress (an item given once, a quest step, a kill count of a mod
enemy). Writing it only with the game's save keeps both in step after a crash or a quit without saving. Data that
must survive anyway (a mod's own statistics, a "seen the tutorial" flag) uses `flush()`.

R1 is found (§8b.1), so the fallback (write at every `stage_end`) isn't needed. What the code shows about when the game
commits:
- **Never inside a stage:** the save helper refuses while GameData+0xFC7 ("in a stage", set at stage start 8247A3E8,
  cleared by 8247C4E0) is set, online or not. The stage task never asks for a write itself.
- **Only from the title and from menu-book pages:** the title writes a new save (§1.4); about nine menu pages
  commit through the save helper 823DBCC0 (§8b.1).
- **Not on quit:** closing the window kills the guest threads (§8b.6). Returning to the title doesn't save; the
  title resets the model and loads the save again after Start.
- **Never in the trial version:** GameData+0x4B50 is set when the license check fails, and nothing is saved.

So a mod's `set` during a stage is written at the first menu commit after it. `stage_end` + `flush()` (2.2 table)
still covers data that must not wait for that.

### 2.3 Load and the `store` event (spec §2: scripts run only at game-thread points)

- The load hook (R1) runs no script: it reads the files, and queues the event **`store`** `(reason)` for the next
  game-thread point (review M5). The store is ready (`hod.store.ready()` true) from the moment that event is delivered;
  before it `get` returns nil and `set` returns false.
- Reasons: `"loaded"` (first ready) and `"profile"` (R2: the profile changed; the old store is written first only if
  the game committed, else its unwritten changes are dropped like the game's).
- Order (R5, §8b.5): the mods always load first (the proxy's `install_hooks`, before any guest thread). The save
  loads later, at the title after Start. So `store` comes after the mods' first events. It is still delivered
  **before the first `stage_start`** (a stage needs a save). Mods migrate in this handler (§3.3).
- **Return to the title (§8b.1):** the title's constructor (8247FE00) resets the model and clears "save loaded"
  (GameData+0x4B18). The proxy does the same to the stores: unwritten changes are dropped like the game's, the store
  is not ready, and the next successful load delivers `store` `"loaded"` again.
- **A failed or declined load:** the player can go on without a save (the title resets the model and continues).
  The store then stays not ready until the game writes a new save, which counts as the new-save case (§1.4).

### 2.4 Transactions, snapshots and writing safely

**Per handler call (review M3).** A mod's `set`/`clear`/`set_version` calls inside one handler call (one event
handler, timer or callback, nested same-mod entries included) form one change: if the call fails (error, budget stop,
refused argument), its store changes are rolled back with the rest of the fail-closed undo (spec §2). A mod turned off
by fail-closed keeps its last committed store; its store goes read-only for the rest of the start.

**Snapshot on the game thread (review M4).** Committed values live in the engine's copy of each store. **R1 (§8b.1):
the game's write is not on the game thread.** The game thread *requests* it (8259E7B8 with op 2, from the title or a
menu page). The write itself (8259CC08) runs later on a worker of the game's job pool. So:
1. **At the request** (hook 8259E7B8, `r4 == 2`, game thread): serialize every changed store (≤64 KB each) into a
   pending snapshot. Scripts never run on the worker.
2. **When the game's write ends** (hook 8259CC08's return, worker thread): if the save manager's result
   (0x82931EB8+0x20) is 0, write the pending snapshots there, synchronously, with the steps below. If it failed, drop
   the snapshot; the changes stay pending for the next commit (as the game's own progress does).
3. A second request before the first write ends replaces the pending snapshot. The game itself works one save job
   at a time: its callers poll 8259E438, which reports busy while 0x82931EB8+0x1C is set, before they ask again.

Mod data and the game's save land together, after the game's file. A crash between the two loses only that commit
of the mod data, which is accepted. **`flush()` writes synchronously on the game thread** (≤64 KB, at `stage_end` or
in a menu, ≤1 per 10 s). So there is no proxy worker and nothing to wait for at exit. This replaces the earlier
"worker + 2 s exit wait", which had no exit point to run in (§8b.6).

**The write:**
1. write `store.json.tmp`, `FlushFileBuffers`;
2. `ReplaceFileW(store.json, store.json.tmp, store.json.bak)` (the old one becomes `.bak`); first write: `MoveFileExW`
   with `MOVEFILE_WRITE_THROUGH`; a few retries on a sharing error (a sync client may hold the file, as
   `chapterpack.retry` does for the save);
3. on failure log `<mod>: store: write failed (<why>)`, keep the changes for the next commit, never block or crash the
   game.

**On load:** `store.json` checks (3.1) -> use it; else `store.json.bak` -> use it and log; else empty and log.
`hod.store.status()` says which: `"ok"`, `"new"`, `"backup"` (restored from `.bak`), `"lost"` (both unreadable; the
bad files are renamed `*.bad-<date>` for the Mod Loader to show).

## 3. Format, versioning, caps

### 3.1 File

Two lines of UTF-8 JSON, LF: a header, then the data exactly as written (review M2: the check is over those bytes, never
over a re-serialization, so the proxy, the Mod Loader and later versions all agree):

```
{"format":1,"mod":"shield-rod","mod_version":3,"data_version":2,"written":"2026-11-29T21:04:11Z","tools":"0.5.6-SUPERALPHA","data_bytes":71,"crc32":"8c1d2a0f"}
{"rod_level":4,"seen_intro":true,"kills":{"bone_pillar":12}}
```

- `crc32` covers the exact bytes of line 2 (`data_bytes` long) plus the header's `format` and `data_version` (as the
  text `"<format>:<data_version>:"` before the data). The Mod Loader's View pretty-prints a copy; Import and Export
  move the files byte for byte and check the CRC; nothing but the proxy rewrites line 2.
- `format`: this layout (1). A newer one than the proxy knows: the file is left alone, the mod gets status `"newer"`
  and an empty, read-only store (an old proxy never overwrites a newer tool's data).
- `mod_version`: the `.hodmod` `version` that wrote it (information for the Mod Loader).
- `tools`: the HoD Tools version that started the game (`stores.txt`, §1.5): information, so the Mod Loader can show
  which install last wrote a shared store (§1.6). Optional on read.
- `data_version`: the mod's own schema number (3.3).

### 3.2 Values and caps (per mod, per save)

- Keys: `^[a-z0-9_.-]{1,64}$`; ≤1,024 keys.
- Values: as `hod.shared` (§5.10): finite numbers (NaN and infinities refused; integers exact up to 2^53), booleans,
  strings ≤4 KB, flat tables (one level, ≤256 entries, the same value kinds except tables; either string keys or a
  Lua array 1..n, never mixed; WASM: a JSON object or array). nil deletes a key.
- Serialized size ≤**64 KB**: a `set` that would go past it is refused (`false, "store full"`), the store unchanged.
- No engine-wide cap: 64 KB × the mods on is small.

### 3.3 Versioning by the mod

- `hod.store.version()` -> the stored `data_version` (0 for a new store); `hod.store.set_version(n)` (integer ≥0).
- The mod migrates in its `store` handler: read the old version, rewrite keys, set the new version **last**. A
  migration that fails is rolled back whole (2.4), so the next start migrates again from the old data.

### 3.4 Version guard (user, 2026-11-30; §9 item 8; spec v0.24)

An older version of a mod never overwrites a store that a newer version wrote. The engine enforces it; the mod can't
forget a call. This replaces §1.6's "mod-maker pattern" for different mod versions and §4.4's "another install" bullet
(`data_version` stays the mod's schema number, for migration only).
- **Versions compared.** R = the running mod's `.hodmod` `version` (1-1,000,000), which the start now writes into
  `behaviour.txt` as `mod_version <n>`. S = the header's `mod_version` (3.1), which the engine stamps with R at **every**
  write. No line (an older Mod Loader): R = 0. A header without `mod_version`, or with 0 (every store written before
  the stamp: the v0.22 proxy wrote 0): S = 0, so old stores stay writable. A value that isn't an integer 0-1,000,000
  makes the header bad (3.1, then the `.bak`).
- **Decided once, at load** (the store from the file actually used, `store.json` or `.bak`): S > R makes the store
  read-only for the whole start. Nothing can raise S during the start (the game holds `store.lock`, §1.6). S ≤ R:
  writable, and the next write stamps R, so S never goes down.
- **Refused:** `set` (deleting with nil too), `clear` and `set_version` return `false, "newer mod version"` (WASM 0);
  `flush()` returns false (nothing changed). Not an error, never fail-closed. **Reads stay allowed:** `ready`, `get`,
  `keys`, `version`, `size`, `status`.
- **What the mod sees:** `status()` is the new **`newer_mod`** (WASM 8) instead of `ok` or `backup` (a debug store
  keeps `debug`). The new call **`hod.store.writable()`** (WASM `store_writable() i`) is false whenever a write would
  be refused for any read-only reason (4.3), this one included. The `store` event keeps its reason `"loaded"`; the
  mod checks `writable()` there.
- **Log:** at load, once: `<mod>: store: written by version <S> of this mod, this is version <R>: store read-only`;
  at the first refused write of the start, once: `<mod>: store: write refused (newer mod version)`.
- **Debug and `store_from`.** A debug store has its own stamp and the same rule. A `store_from` source belongs to
  another mod, so its stamp is not compared; the mod's first write stamps its own R.
- **Online:** each machine checks its own store with its own installed version (§5). Nothing more.
- **Mod Loader.** The store table shows the stamp ("v3") and, when it is above the installed version, "written by a
  newer version: read-only in game". Start's summary adds a line per enabled behaviour mod with such a store (live or,
  with `debug_store`, debug): "`<title>`: its save data is from version S; version R only reads it. Update the mod, or
  Clear the data in Mod save data…". Clear is the way back for a deliberate downgrade (a backup first). Import moves
  the stamp with the bytes; its confirm says when the incoming store is from a newer version. Neither is refused.
- **Gate:** the proxy carries a second mark, `hodstores 2`, beside `hodstores 1`. The Mod Loader writes `mod_version`
  only when it finds `hodstores 2` (older proxies refuse unknown lines). A `hodstores 1`-only proxy neither checks nor
  keeps the stamp. No released proxy keeps stores yet, so every shipped store-keeping proxy will guard.

## 4. The `hod.*` calls

### 4.1 Lua

| Call | Returns | Notes |
|---|---|---|
| `hod.store.ready()` | bool | |
| `hod.store.get(key)` | value or nil | a copy (tables are copied) |
| `hod.store.set(key, value)` | true, or false + reason | nil deletes; refused when not ready, read-only (4.3), full, or a bad key/value |
| `hod.store.keys()` | array of keys | sorted |
| `hod.store.clear()` | true/false | all keys of this mod in this save |
| `hod.store.version()` / `hod.store.set_version(n)` | int / bool | |
| `hod.store.status()` | string | `ok`, `new`, `backup`, `lost`, `newer`, `debug` (4.5), `off` (no or bad store root, §1.5), `in_use` (another game holds the lock, §1.6) |
| `hod.store.flush()` | bool | false when not allowed here, limited (2.2) or nothing changed |
| `hod.store.size()` | bytes used, bytes allowed | |

Each mod sees only its own store (keyed by the mod's UUID, §9 item 11; corrected 2026-11-30 at the v0.22 merge); all
scripts of one mod share it.

### 4.2 WASM

Same calls, ABI as §8.3 (JSON for values):
`hod_store_ready() -> i32`; `hod_store_get(key_ptr, key_len) -> i32` (writes the value's JSON into a buffer from
`hod_alloc`; returns its length, 0 for nil); `hod_store_set(key_ptr, key_len, json_ptr, json_len) -> i32`
(1 ok, 0 refused; `json_len == 0` deletes); `hod_store_keys() -> i32` (JSON array, as get); `hod_store_clear() -> i32`;
`hod_store_version() -> i32`; `hod_store_set_version(i32) -> i32`; `hod_store_status() -> i32` (0 ok, 1 new,
2 backup, 3 lost, 4 newer, 5 debug, 6 off, 7 in_use); `hod_store_flush() -> i32`; `hod_store_size(out_ptr) -> i32` (writes two i32
little-endian at `out_ptr`, used then allowed; bounds-checked; returns 1).

### 4.3 Budgets and where calls are allowed

- Cost: like v0.21 C's metered C calls: one node per key or table entry, one per 64 bytes of string, counted in the
  handler's budget. `keys()` walks ≤1,024 nodes.
- **Allowed everywhere scripts run**, including `condition` and state-hook handlers (v0.21 B): `get`/`set` touch only
  the engine's own copy, never game code. `flush()` is refused there; it is allowed only in `stage_end` and `menu`
  handlers.
- **Read-only** (`set`, `clear`, `set_version` return false):
  - in copies of a remote player's actions (`hod.is_replay() == true`): they must not write the local save;
  - before the `store` event, with status `newer`, `off` or `in_use`, and after the mod was turned off by
    fail-closed (with `off` and `in_use` the store is never ready, so `get` returns nil too);
  - in the offline test runner (v0.20 F) unless the test lists a store (`tests/*.json` `"store": {...}`): then a
    throwaway in-memory one.
- Declared forms (v0.21 A) don't reach the store in v1.

### 4.4 Patterns for mod makers (MODDING_NOTES)

- "Give once": check a key, give the item, set the key. Both land in the same game commit, so a crash before the save
  loses both and the item is given again: fine. **Don't `flush()` such a key**: then a crash keeps the key but loses
  the item.
- A count the game must agree with (item copies) belongs in the game's save; read it with `hod.saved_equip` / `hod.owned(nil, ...)`, don't
  mirror it in the store.
- Kills of a mod's enemy online: the enemy runs on the host; the host's enemy script sends `hod.net` to the killer's
  machine, whose own script counts it in its store.
- **Another install may share your store** (§1.6): if `hod.store.version()` is higher than the schema your code
  knows, a newer version of your mod wrote it. Don't write then (or only keys you know are safe), so the newer
  version doesn't find its data downgraded.
- Never keep raw item or chapter numbers in the store: they can differ between installs and PCs. Keep names or
  UUIDs.

### 4.5 Debug mode

A mod in debug mode (v0.20 A) can tick "Use a test store": the start uses `<uuid32>-SAVES\debug\<xuid>\` instead (a `debug_store 1` line in
the mod's `behaviour.txt`), so
testing never touches real progress (`status()` -> `debug`). "Reload" (v0.20 F) keeps the store in memory (it is the
same start); the reloaded scripts see the committed values.

## 5. Online

- HoD runs each player's character on their own machine, and each machine has its own profile and save. So **each
  machine keeps the store of its own local save**, host and guest alike, and writes it when its own game commits.
- **A mod sees only the local save's store.** It never sees another player's store, and no store data goes over the
  network by itself. A mod that wants to show or use another player's progress sends what it needs with `hod.net`
  (8-byte payloads, untrusted on the receiving side).
- Mods may differ between players (the netcode doesn't need the same mods; no online restriction). A guest without the
  mod has nothing; a host without it simply never sends.
- Enemy scripts run on the host; their `hod.store` is the host's own save. A guest's progress from a mod enemy goes
  through `hod.net` (4.4).
- Writes from replayed remote actions are refused (4.3).

## 6. A mod removed, updated, reinstalled or renamed; the Mod Loader's UI

The rule (user): **a save is never wiped** by anything but the player's own Clear.
- **Updated or reinstalled** (same UUID; `Mods.add` replaces only the `.hodmod` file): `<uuid32>-SAVES\` stays as it
  is; a new resources folder (new spec hash) doesn't matter. The mod migrates by `data_version` (3.3).
- **Turned off:** nothing changes; the store is back when it is on again.
- **Removed** (`Mods.remove`): the `.hodmod` and its resources folders go from this install's `loader_data` as today,
  but **`<uuid32>-SAVES\` stays** unless the player ticks "Also delete its save data" in the remove dialog (off by
  default). The stores are now shared, so the tick has two extra rules:
  - the dialog says where the data is and who else uses it: "Its save data is kept with your game save in
    `<content root>\hodmods\`. Every HoD Tools install that plays this game save uses it." When the Mod Loader knows
    of another install on the same root, it names it ("…including the install in `<path>`"). It learns of other
    installs from the `tools` header field (§3.1) and `store.lock.info`'s exe path, which the last game left (§1.6). An install it doesn't know
    about is still covered by the general sentence;
  - deleting needs the lock (§1.6), and the folder first goes to
    `<content root>\hodmods\_backups\<uuid32>-SAVES-<yyyymmdd-hhmmss>.zip`, where any install can restore it.

  A later install of the same mod (same UUID), in this install or another, finds its saves again.
- **Renamed id or title:** nothing to do, since folders are keyed by UUID (UUID_IDENTITY §8). `"behaviour":
  {"store_from": ["<uuid>", ...]}` (≤4 UUIDs) is only for taking over **another** mod's data. At the first load with
  no store of its own for this profile, the proxy **copies** the first listed mod's store that exists
  (`<other uuid32>-SAVES\<xuid>\`). The old folder stays until cleared. (Before C4, the entries are mod ids.)
- **Code to keep it so** (a test for each): no sweep or remove code looks under the content root except the
  remove dialog's ticked delete; `resources.sweep`/`delete_all` stay inside `loader_data\hodmods\`;
  `behaviourmod.write_mods` only ever touches `<feature root>\behaviour\`; `Mods.remove` deletes `-SAVES` only on the
  tick, after the backup.
- **Mod Loader, "Mod save data…"** button next to "Clear chapter save data…". Every action holds `store.lock` (§1.6);
  while a game holds it (from any install), the window lists stores read-only and greys out the actions:
  - pick a profile (the profiles with a game save, as `saves()` lists them: never `0000000000000000`), or "all";
  - a table of stores: mod (`owner.json`'s name, or the catalog's latest name; the UUID if neither), profile, size,
    `data_version`, last written and by which HoD Tools version (`tools`), status (ok / backup / bad / "may belong to
    another save", §1.4), and "installed" / "not installed here";
  - **View** (read-only, pretty JSON); **Export** (one store, all of a mod's or a profile's, as a `.zip`; a
    profile's export also takes `_profiles\<xuid>\numbers.json`, UUID_IDENTITY §8); **Import** (an exported `.zip`
    or `store.json`: checks format and CRC, asks before replacing, can import into another profile; a replaced store
    goes to `_backups` first); **Clear** (one store, a mod's or a profile's; a copy goes to `_backups` first).
    Export/Import is now for moving data **to another PC or another content root** (a save copied alone, §1.4).
    Installs on one root don't need it: they share the stores;
  - set-aside stores (`<xuid>.old-*`, §1.4) and `*.bad-*` files listed with Restore / Delete (Delete: to `_backups`
    first);
  - one generation of `.bak` is kept per store; the zips in `<content root>\hodmods\_backups\` are the longer history.
    The window shows their total size and offers to delete those older than 90 days (the player's choice, never
    automatic).
- `.hodmod` data mods without scripts: **not in v1** (nothing writes a store without a script). A later version could
  let a data mod declare default values that a behaviour mod reads.

### 6.1 Hook for the item-slots registry (from the skill-slot session, `docs/research/ITEM_SLOTS_SPEC.md`)

**Superseded by UUID_IDENTITY §6** (the snapshot is `numbers.json`, all kinds, written by the Mod Loader at each
start; no proxy hook). What this design still decides is **where** it lives: with the stores, next to the game save,
at `<content root>\hodmods\_profiles\<xuid>\numbers.json`.

That place is now required, not just tidy. The registry (`loader_data\identity.json`, `item_slots.json`) belongs to
each install, and two installs on one root may number the same item differently. The snapshot records the numbering
**the save file is in**, so it must sit with the save file. Kept per install, install B would trust its own old
snapshot while the save was last remapped by install A, and would mis-remap the save. Next to the save, every start
from any install reads the save's real numbering and remaps from it. The start's remap takes `store.lock` and refuses while any
game process runs (§1.6), so no game from another install is running on that save while it is rewritten. It
releases the lock before it launches the game. Export/Import of a profile's stores
(§6) takes `numbers.json` along. It is not a mod store: there is no `hod.*` access, and the proxy never writes it.

## 7. Not in v1

- Sharing a store between mods; a mod reading another mod's store.
- Per-character stores (a mod keys by character itself: `"nathan.level"`).
- Writing into `savedata.dat` (never).
- Several save slots per profile (HoD has one).

## 8. To check in code and in game (RE tasks: Opus, per the rules)

| # | What | How to find it | Why |
|---|---|---|---|
**Status 2026-11-30 (code only, Opus; details and owed game checks in §8b):** R1 **done** · R2 **done** · R3 **done** ·
R4 **partly** (code says each machine saves its own file, never in a stage; when a guest commits after an online
session needs a game run) · R5 **done** · R6 **done** (no commit on quit; no guest exit point; design changed to
synchronous writes) · R7 **done** (stores carry over; one new open point, §9 item 6).

| R1 | **The game's save commit, load and "create new"**: the guest function that writes the 0x3B00 block to `savedata.dat`, the one that reads it at boot / sign-in, the path that makes a new save; which thread; whether commits happen at stage end, on menu changes, on quit | in `external/Harmony-of-Despair/generated/default`: callers of the Xam content imports (`XamContentCreateEx` with its create/open disposition, `XamContentClose`) and of the file write with size 0x3B00 / source GameData+0x1018; confirm with a hook logging each call (and the thread) in a test start | commit points (2.2), load (2.3), snapshots (2.4), new save (1.4) |
| R2 | **The signed-in profile** (XUID) at runtime and whether it can change during a run | the runtime's `XamUserGetXUID` / the path it builds under the content root; or the host-side `CreateFileW` of `savedata.dat` the proxy can observe | which `<xuid>\` folder (1.3), the `"profile"` reason (2.3) |
| R3 | **Does the game ever delete or recreate its save** (new game, damaged save, sign-out) | R1's create path; game test: delete `savedata.dat`, boot, check the proxy's log | the only trigger that sets a store aside (1.4) |
| R4 | **Online:** guests commit their own save during and after an online session (and when) | R1's hook logging on a guest | 5 |
| R5 | **Order at boot**: does the save load before or after the proxy loads behaviour mods | R1's hook vs the proxy's mod-load log line | the `store` event (2.3) |
| R6 | **Clean exit path**: a game commit on quit to title or on closing the window; a proxy exit point that isn't `DllMain` | R1's hook; the proxy's window/present hooks | 2.2, 2.4 |
| R7 | **HoD Tools updates:** how installed mods in `loader_data` carry over to a new HoD Tools version (same folder, copy, or not at all) | the release package and its update notes (`RELEASES_START_HERE.md`) | `-SAVES` must go wherever installed mods go (1.2); since 2026-11-30 moot: stores sit under the content root |

| R8 | **A new character's save rows** (Nathan, id 12): where the character id indexes the save, whether an id outside 1-16 or a borrowed id can work with the rows kept in the mod's save | done in code 2026-11-29, §8a | the user's ask: Nathan's progress in his mod's save, not in `savedata.dat` |

R1-R6 are engine/RE facts (Opus); R7 is a packaging check. R1 is partly answered by §8a (the save's load and write
functions).

Game tests after the code (each needs the user's OK to launch): a mod sets a key, the game saves, relaunch -> the
key is back; kill the game between `set` and the game's save -> the key is not there; `flush()` survives a kill; a
handler that errors after a `set` -> the key is not there; update and reinstall the mod -> the key is still there;
a new save -> empty store and the old one set aside; online host + guest each keep their own value.

## 8a. R8: a new character's progress in its mod's save (Nathan; RE 2026-11-29, Opus; not game-checked)

The user asked: "Can we make it so Nathan's stuff is entirely saved within his own Mod's save instead and not using up
the Savedata Id?" Short answer: **the id can't leave 1-16, but his save rows can.** All of his rows found in the code
can live in his mod's save folder, so `savedata.dat` should hold nothing of his. That depends on two checks, R8-c
(8a.4) and the model diff (8a.5), and on checks R8-d and R8-e before the build. The id then works like a seat the mod takes only
while it is on. It is no longer a save slot used up for good. The proxy does all of it with two guest-function hooks;
the exe and runtime are not touched. Addresses are guest addresses in `external/Harmony-of-Despair/generated/default`.
"c" is the character id minus 1.

### 8a.1 Where the character id indexes the save (save model = GameData +0x1018 = the file's bytes)

There are seven per-character arrays, each exactly 16 entries (ids 1-16), packed back to back. **288 bytes per
character**:

| Rows | Offset in the save | Per character | What (seen in) |
|---|---|---|---|
| A | 0x0028 + c*60 | 15 u32 | saved equipment slots (MODDING_NOTES; status page 824132B0, menus 823EF520/823EF5D0, writer 8245B100) |
| B | 0x2478 + c*4 (= 0x2474 + id*4) | u32 | play time in seconds (824132B0 divides by 3600) |
| C | 0x24B8 + c*4 | u32 | a counter shown on the status page (824132B0) |
| D | 0x24F8 + c*4 | u32 | a second per-character counter (82477D00, 824626F0) |
| E | 0x2538 + c*15 | 15 bytes | per-slot bytes written by the equipment menu (823EB730) |
| F | 0x2638 + c*200 | 50 u32 | subweapon / glyph mastery (FIELD_CATALOGUE `0x98E*4`; awarded by 8245D008) |
| G | 0x32B8 + c | 1 byte | a per-character counter, decremented together with an equipment slot (8245B100) |

Evidence that this list is complete (strong, not proven; the model diff in 8a.5 confirms it): the online profile builder **82477D00** copies exactly these seven rows for the
current character, plus shared data: the whole inventory (8,331 bytes from +0x3E8), the single word at 0x2474, 1 KB
from 0x36FC, bytes 0-8, 32-37. Nothing else in the save is per character: chapters, scores, times, music, kills and the
inventory are shared. The 16-byte gap 0x2628-0x2637 and the 20 bytes at 0x32C8-0x32DB are unused, as far as seen.

The game has no character levels or EXP. Souls, cards and the whip are **inventory items** (one byte per item id at
+0x3E8), shared by all characters. They aren't per-character rows.

### 8a.2 An id outside 1-16: not safe

- **Writers don't check the id.** 823EB730 writes `save + 0x2538 + c*15 + k`, with c from GameData+4033 (the current
  character's id). 8245B100 writes `save + 0x32B8 + c` and an equipment row, with c from the player's vt+0x240, the
  id function Nathan's module patches to `li r3,12`. Neither has a bounds check.
- **What id 17 would overwrite:** equipment row A lands on the inventory bytes of items 0x00-0x3B. Play time B lands
  on id 1's C, C on id 1's D, and D on id 1's E bytes. Mastery F lands on G and the high scores at 0x32DC. Higher ids
  go further. This is the same kind of corruption as chapters above 32.
- **The online profile clamps the index** (82477D00 builds it, 82478148 restores it): `c = id-1; if (c >= 16) c = 15`.
  Id 17 would silently send and restore id 16's rows.
- Making it safe would mean hooking every menu, status and award function that indexes by id (dozens, 823E4xxx-
  8245xxxx), or changing the exe. Both are out (runtime-only rule).

**Runtime tables:**
- The character table at 0x8291D968 is a vector (begin +4, end +8) of 808-byte entries, built from the data. Entry +0
  is the id. GameData+4032 is the lobby's index into it; GameData+4033 is the current character's id.
- So the runtime count isn't fixed at 16. The save arrays and the clamped profile are.
- The equipment masks in `guardset`/`subweaponset` use bit `1 << (id-1)` (Nathan 0x800).
- Menu files are named by the character index (`*11.dds`).
- **An id stays 1-16.** With the official ones going up to 11, **12-15 are the seats new characters can use**: 4 at
  once. Id 16 is taken: the base game's `player_default.def` holds Axe Armor there (hidden from the select list; the
  equipment readers refuse an id ≥ 16, so it has no saved equipment), CHARACTER_SLOTS_DESIGN §2.

### 8a.3 Borrowing an id with the rows kept in the mod's save: safe, recommended

The game keeps **one** writer of the save, **8259CC08** (corrected 2026-11-30, §8b.1; this text first had load and
writer swapped). It opens `save:\savedata.dat` for writing (CREATE_ALWAYS) and writes 0x3B00 bytes straight from
GameData+0x1018 with the guest file-write function **826573F0** (`r3` handle, `r4` buffer, `r5` length; it calls
NtWriteFile). The load is **8259CF98**: it finds `dchd_savedata`, opens the file for reading and reads 0x3B00 bytes
straight into the model with **82657128**. Both are job classes' run methods, reached through their vtables (no
direct callers), so they hook through the dispatcher like the proxy's other hooks. The direct-call alternative for
the writer is 826573F0 filtered as below. 8243DEE8 only asks for the storage device (job op 1) and doesn't write.

The plan:
1. **At runtime Nathan keeps his id, 12.** The game's arrays, masks, menus and the online profile all work as today.
2. **Load (hook 8259CF98, after it returns with the save manager's result 0x82931EB8+0x20 == 0):**
   - Remember the file's own 288 bytes of id 12's rows (normally zeros once migrated, see 4).
   - Then copy the rows from Nathan's mod save into the model: `<uuid32>-SAVES\<xuid>\character_rows.bin` (§1.2). If there is
     no file yet, leave the model's rows as they are.
   - Set a per-profile **"overlay done"** flag.
   - **Until a load succeeds, the remembered rows are zeros.** That covers a new save, a missing or damaged
     `savedata.dat`, and a write before any load.
3. **Write (hook 826573F0; act only when `r4 == GameData+0x1018` and `r5 == 0x3B00`; this runs on the game's job
   worker, §8b.1):**
   - Copy the model to a guest scratch buffer of 0x3B00 bytes, allocated once.
   - Stage the scratch's id-12 rows for `character_rows.bin`. They are committed with the game's write (§2.2, 2.4:
     temp + replace, `.bak`, CRC).
   - **Stage only when "overlay done" is set, or when no `character_rows.bin` exists yet.** This way a failed or skipped
     load never replaces his real progress with the model's default rows.
   - If a rows file exists but no load succeeded, overlay it at this first write and leave the file as it is. The
     game's write still goes out scrubbed.
   - One scratch buffer is used under a lock. Two writes at once take turns.
   - Put the remembered file rows back into the scratch, point `r4` at it, and call the original.
   - **The live model is never changed**, so no race with the 4+ threads that read it.
   - The file write and `character_rows.bin` stay in step, as §2.2 wants.
4. **Migration, once:** a profile whose `savedata.dat` already holds id-12 rows and that has no `character_rows.bin`
   gets those rows copied into it at the first load. Whether the file's old rows are then cleared is decision R8-1
   (§9).
5. **Items (optional, decision R8-2):** the same scrub for Nathan's item bytes:
   - The bytes are his cards 0x6CD-0x6E1 and the Hunter Whip. They live in a second small file,
     `character_items.bin`, as `{item id: byte}`.
   - Then a save played with the mod off holds nothing of Nathan at all. Today it holds orphan cards and a whip
     (NATHAN_PORT risk 9).
   - With item slots (ITEM_SLOTS_SPEC) keyed by name, this file also takes care of the remap for his items.
6. **Mod off:** nothing loads. Id 12's rows in the model are the file's own (zeros), and Nathan's data waits in his
   folder. **Removed:** `<uuid32>-SAVES\` stays (§6), so a reinstall finds his progress again.
7. **Manifest opt-in:** a character mod declares `"character": {"id": 12, "save_rows": "mod"}` (this runtime plan
   is on hold: CHARACTER_SLOTS_DESIGN gives seats per start by character UUID, with only a preferred `seat` in the
   manifest, and moves the rows offline at the start, §3 and §5 there). The proxy acts only for
   a mod that is on and that declares it, and never for ids 1-11. The rows files aren't `hod.store` keys: they don't
   count against the 64 KB cap, and no script can read or write them. "Mod save data…" (§6) lists, exports and clears
   them with the store.

**What this frees:** the save no longer ties a character to an id. Any number of character mods can be installed; up
to 4 can be on at once (12-15; 16 is Axe Armor's). This is what the character registry in ITEM_SLOTS_SPEC §10c item 1 needs: a seat
handed out per start, because progress no longer moves with the number. **What it doesn't free:** two character mods
still can't share one id in the same start, and the id must stay 12-15.

### 8a.4 Online: what other players get

- The profile record (82477D00, in the buffer the global at 0x8291D9C0 points to; its header is version 0x10001 with
  the XUID and the gamertag) carries:
  - the current character's id (byte +1488);
  - its seven rows;
  - the whole inventory;
  - the shared words listed in 8a.1.
- It is built from the **live model**, so Nathan's rows and cards go out exactly as today. The redirect changes only
  what is written to disk, so the online behaviour is unchanged.
- 82478148 restores such a record into the model when GameData+4040 is set, clamped to c ≤ 15. Its writes land in the
  live model.
- **Not known yet (R8-d, RE before the build):**
  - It isn't known whose record that is. Its source is the same buffer 82477D00 fills, which points to the local
    player's own snapshot restored after an online session. But that isn't proven.
  - If it can be another player's record, the next commit would save their rows into this player's Nathan folder.
    Today the same thing would go into `savedata.dat`.
  - Until R8-d is answered, the build skips staging `character_rows.bin` while GameData+4040 is set, and at the first
    write after a restore.
- **Risk, as today:** the other machine looks the character up by the id byte in its own table. A guest without the
  mod, or with another character on id 12, sees someone else. A per-start registry makes this more likely: two PCs
  can give one id to different characters. Online would then need the same seat for the same mod, for example sent
  with `hod.net` or a fixed id while online. That belongs to the registry piece, not here.
- **To check (R8-c, reframed 2026-11-30, §8b.1):** 8259DE38 doesn't write: it is job op 7, which **reads** a saved
  replay, `save:\replay%03d.dat` in the content `replay%03d` (strings 0x821F3F68 / 0x821F3F5C), 0x300000 bytes with
  82657128. The replay **writer** is job op 6, **8259DA80** (CREATE_ALWAYS, 826573F0). Replays are lasting files in
  the profile's saved-game folder, beside `dchd_savedata`. Still open: does the buffer 8259DA80 writes hold the
  profile record (then a replay holds the current character's rows and the inventory)? If so, it needs the same scrub,
  or the promise becomes "nothing in `savedata.dat`". **Answer it before the build.**
- **To check (R8-e):** 8259CC08 and 8259CF98 are reached only through their job vtables. Confirm that the dispatcher
  hook catches them, with the R1 hook log, before the rest is built.

### 8a.5 Cost and risks

- **Proxy:**
  - two hooks (the load 8259CF98 through the dispatcher; the file write 826573F0, filtered);
  - one guest scratch allocation (0x3B00);
  - the rows files with §2.4's write rules;
  - the manifest key;
  - the migration step.
  - About 250-350 lines with tests. It belongs to the HoD-proxy session (`tools/hodproxy/`), after the mod store itself
    (§2) exists, because it shares the profile folder, commit and backup code.
- **Mod Loader:** pass the key through; list the rows files in "Mod save data…"; about 50 lines.
- **Nathan's package:** the manifest key. Nothing in his module changes.
- **Risks:**
  - **A missed per-character field.** The profile builder is good evidence the list is complete. Check it in game:
    diff the model before and after a Nathan stage. Every changed byte must be inside his rows or shared data.
  - **A second writer of the model.** Only 8259CC08 was found (the only `li r5,0x3B00` call to the file write
    826573F0). The R1 hook log confirms it.
  - **Order at boot (R5).** The overlay runs at the load's return, so it is always before any menu reads.
  - **826573F0 is the shared file-write function** (replays use it too): the filter must be exact (buffer address and
    length).
  - **The 3 MB file (R8-c).**
  - **Online seat mismatch** (8a.4).
- **Game checks** (each needs the user's OK; on a copy, never `game_fresh_v060`):
  1. Play Nathan, save, quit. The file's id-12 rows are zero, and `character_rows.bin` holds them.
  2. Relaunch: his equipment, mastery and play time are back.
  3. Mod off: a stock start. The save has no Nathan bytes (and no cards or whip, with R8-2).
  4. Mod back on: everything returns.
  5. The model diff check above.
  6. An online session as host and as guest: his equipment shows on the other machine, and both saves stay clean.

## 8b. R1-R7 findings (RE 2026-11-30, Opus; code only, no game run)

Guest addresses in `external/Harmony-of-Despair/generated/default` / `work/re/default_image.bin`. The save functions
were compared with Wrexxial v0.6.0 earlier (`SAVE_NUMBER_KEYED_FIELDS.md` §5: identical). Runtime facts are from
Wrexxial's own source (`recomps/wrexxial/HarmonyRecomp/src`, `recomps/wrexxial/rexglue-sdk/src`).

### 8b.1 R1: the save manager, its jobs, load, write and "create new"

**The save manager** is a global at **0x82931EB8**: +0x1C busy (byte), +0x20 result of the last job (Win32 code: 0 ok,
0x12 no save found, 0x15 no storage device, 0x4E5 no signed-in user, 0x70 disk full, 0x570 corrupt), +0x90 storage
device id, +0xE8 the cached `XCONTENT_DATA` of `dchd_savedata` (0x134 bytes; set by a load that found it or by a
write; freed on failure). **8259E7B8(mgr, op, arg)** makes a job object (2-entry vtables at 0x821F3FD0-0x821F4008: base
destructor 8245C948 + run method) and queues it on the game's job pool (`*0x8291DA0C` +0, vtable 0x821F6920, queue
method 82609390: critical section + NtReleaseSemaphore). **The jobs run on a pool worker thread, not the game thread**
(strong evidence; the thread id is a game check). The game thread polls 8259E438 (busy) and reads +0x20.

| op | run method | what |
|---|---|---|
| 1 | 8259C9D0 | pick the storage device (XamShowDeviceSelectorUI) |
| 2 | **8259CC08** | **write the save:** if +0xE8 is 0, check free space for 0x3B00 (82656210) and build a new `XCONTENT_DATA` ("dchd_savedata", type 1, display name "Save Data"); XamContentCreateEx (82656290) on root `save` with 0x12 (create always); CreateFile `save:\savedata.dat` GENERIC_WRITE + CREATE_ALWAYS (82656E38); **826573F0**(handle, GameData+0x1018, 0x3B00) = NtWriteFile; close |
| 3 | **8259CF98** | **load the save:** enumerate saved games (XamContentCreateEnumerator 826561F8, XamEnumerate 82656CF0) for `dchd_savedata`; none → result 0x12; else open it (0x3 open existing), CreateFile GENERIC_READ + OPEN_EXISTING, **82657128**(handle, GameData+0x1018, 0x3B00) = file read; keeps +0xE8 |
| 4 | 8259D410 | only checks that `dchd_savedata` exists (0 / 0x12) |
| 5 | 8259D5C8 | reads the replay list (0x88-byte headers) |
| 6 | 8259DA80 | **writes a replay** `save:\replay%03d.dat` (826573F0) |
| 7 | 8259DE38 | reads a replay (0x300000 bytes, 82657128) |
| 8 | 8259E280 | deletes a replay (XamContentDelete 826561D8) |

**Who asks for a write (op 2):**
- the title 824802F8 at **82480EBC** (new save, below);
- 8241E600 at 8241E9F0 (after a storage-device change, op 1 then op 2);
- the **save helper 823DBCC0** at 823DBE64 (a 13-state helper with the "saving" message box; 823DBC00 starts it).
  It refuses while GameData+0xFC7 (in a stage) or +0x4B50 (trial) is set. If no save is loaded (GameData+0x4B18 == 0),
  it asks first with message 0x100194.

823DBCC0 is called from menu-book page code: page 38 (8241E3C8), 39 the main menu (8243DB98), 57 (82427DB8),
58 the options page (824248F8), and 823E7490, 823EDFC0, 823F1048, 823F5988, 82437400 (pages about 17 and 21-23, and
59; the equipment/item menus are in this range). Which player action reaches each one is a game check.
**The stage task (82479620 / 82479998) never asks for a write**; the stage results it writes into the model wait for
the next menu commit.

**Load (op 3)** is asked only by the title, state 7 (82480848). The result is handled at 824809B4:
- 0 → 824811C8 and GameData+0x4B18 = 1 ("save loaded");
- 0x12 → message 0x100194 ("no save"; state 9);
- 0x570 → message 0x100268;
- others → message 0x100249.

**"Create new"** (the trigger of §1.4): after "no save", the title's answer handler resets the model (**82224608**
on GameData+0x1018, at 82480E90) and writes (op 2, 82480EBC). The writer then starts with +0xE8 == 0 and creates the
content. So the proxy's rule: **a successful op-2 write that started with 0x82931EB8+0xE8 == 0 made a new save.**
Read +0xE8 when 8259CC08 is entered; success means +0x20 == 0 at its return. A corrupt save replaced the same way also
counts: the game wrote a reset model over it.

**Model resets (82224608) happen at:** GameData init 822234BC (boot); the title constructor 8247FE00 (made by
8247F528, every time the title appears; also clears +0x4B18); and the title's "no save" answers (824808D8: go on
without a save; 82480E90: create one).

### 8b.2 R2: the profile

- The game uses one user index, GameData+4. It is set only by 82223C30, called from the title when Start is pressed
  (824805B4, 82480620, 82480770). It is 0xFE at boot (822233D8, 8222341C). Sign-in and storage changes come through
  the notification handler 822236B0 (0xA sign-in changed, 0xB storage devices changed: message 0x100183).
- **Wrexxial v0.6.0:** `XamUserGetSigninInfo` answers only user 0 (`src/netplay/hooks.cpp`). The SDK profile's
  offline XUID is the constant **0xB13EBABEBABEBABE** (`rexglue-sdk/src/system/xam/user_profile.cpp:28`); `saves.cpp`
  hard-codes the same folder. So there is one profile per run, and it can't change during a run.
- **Trap:** with netplay on, `XamUserGetXUID(0, mask & (2|4))` returns the **online** XUID (hooks.cpp:90-97), not
  the save owner. The proxy takes `<xuid>` from the save path, or uses the SDK default.

### 8b.3 R3: does the game delete or recreate its save

- **It never deletes it.** The only XamContentDelete caller in the save code is op 8, for replays.
- **It recreates it at every write:** the content is created with "create always", and the file is CREATE_ALWAYS.
- **A new save** happens only through the title's "no save" answer, or after a load failed (8b.1).
- **Sign-out:** handled by 822236B0; the save stays. Wrexxial's one fixed profile can't sign out, so this isn't
  tested.

### 8b.4 R4: online

- **No host/guest branch.** The save code (8259E7B8, 8259CC08, 823DBCC0) never reads an online flag. Each machine
  writes its own `dchd_savedata` under its own profile. This confirms §5.
- **Nothing is saved inside a stage**, online or not (GameData+0xFC7, set at stage start 8247A3E8 on both the host and
  the guest paths of 82479998, cleared by 8247C4E0).
- **Owed (game):** whether, and from which page, a guest commits after an online session. Log 8259E7B8 op 2 with its
  caller (LR) on a guest: play one online stage, go back to the lobby, then to the main menu.

### 8b.5 R5: order at boot

- The proxy loads behaviour mods in `install_hooks` (`tools/hodproxy/hodproxy.cpp`, `bh::boot`), run from the
  runtime's first module register, **before any guest thread runs**.
- The save is loaded only by the title, after Start (8b.1).
- So mods are always loaded first. The `store` event follows the load (§2.3).
- Fast play's title hook (FAST_PLAY.md H1) presses Start automatically, but still after boot.

### 8b.6 R6: clean exit

- **The game never commits on quit.** Closing the window runs `ReXApp::OnClosing` → `KernelState::TerminateTitle`
  (`rexglue-sdk/src/ui/rex_app.cpp:421`, `system/kernel_state.cpp:861`). That suspends and terminates every guest
  thread; no guest code runs after it (no title-terminate callbacks).
- **A save job running at that moment is killed mid-write.** That is the game's own risk today. The proxy's
  temp + replace keeps the stores safe.
- **Return to the title** doesn't commit; it resets the model (8247FE00).
- **There is no guest exit point.** The host-side ones are `DllMain` (loader lock) and the runtime's `OnShutdown`
  (not hookable without runtime changes).
- **Design change:** no proxy worker; `flush()` is synchronous (§2.4), so nothing is pending at exit.
- The shutdown routine 82221D60 → 8259E618 (frees the save jobs) is seen only on a guest-side shutdown path.

### 8b.7 R7: HoD Tools updates

- `loader_data` is never in a release: `tools/make_package.py` skips it (TOOL_DIRS `"modloader": ("loader_data",)`,
  and `copy_tree(..., skip=("loader_data", ...))`). `build_exe.py` skips it too.
- In an install it is `<game>\HoD Editor Files\tools\modloader\loader_data`.
- The README's update rule is "unzip the new version over the old one, into the same place", and "never delete or
  replace HoD Editor Files". So anything in `loader_data` carries over with the installed mods.
- **New point (§9 item 6):** the game's save is shared, `loader_data` is not.
  - The game save lives in the **user data root**, `Documents\harmonyrecomp` by default. All Wrexxial installs share
    it unless a launch passes `--user_data_root` (`hodlib/gamepaths.py`).
  - `loader_data` is **per HoD Tools install**.
  - With stores in `loader_data`, two game folders, each with its own HoD Tools, would play one `savedata.dat` with
    two separate sets of mod stores. **Settled (user, 2026-11-30):** the stores move under the content root
    (§1.2), shared by every install on it, with one lock (§1.6). HoD Tools updates then don't touch them at all.

### 8b.8 Build-plan changes from these findings

- **Proxy hooks for the store (coordinator §4 task 6):**
  - 8259E7B8 (direct calls; act on `r4 == 2`): the snapshot;
  - 8259CC08 entry and return (dispatcher; read +0xE8 on entry, +0x20 on return): write the snapshot, and the
    new-save trigger;
  - 8259CF98 return (dispatcher; +0x20 == 0): load the store;
  - 8247FE00 (the title constructor): unload.
  - The R8 redirect, if it is ever built, hooks 8259CF98 and 826573F0 (§8a, corrected).
- **Timing:** writes happen on the game's worker after the game's file; `flush()` is synchronous; no exit hook (§2.4).
- **XUID:** from the save path, never from netplay's `XamUserGetXUID`. The same path gives the content root, which
  must match `stores.txt`'s `root` (§1.5).
- **Lock:** `store.lock` opened at boot with share 0 and held to the end of the process (§1.6). This is a host-side
  file handle, so no `thread_local` and nothing in `DllMain` beyond what boot already does.
- **Loader contract:** `stores.txt` (UTF-8: `format`, `root`, `tools`) and, per mod, `uuid`, `store_from` and
  `debug_store` lines in `behaviour.txt` (§1.5, §4.5).
- **UUID piece C4:** nothing changes (folder naming only). `SAVE_NUMBER_KEYED_FIELDS.md` §5's note about the two hooks
  is corrected there.

### 8b.9 Owed game checks (each needs the user's OK; on a copy, never `game_fresh_v060`)

1. **Hook log:** one test start with log-only hooks on 8259E7B8 (op, LR, thread id), 8259CC08 and 8259CF98 (entry +
   return, +0xE8, +0x20, thread id) and the present thread's id. Expect: requests on the game thread, jobs on another
   thread, the dispatcher catching both vtable methods (R8-e).
   **Ran 2026-12-07 20:35** (kit `mod_save_data` L1 H1 PASS; dev build `work/save_hook_log_1207`, `-DHOD_SAVE_LOG=1`,
   `tools/hodproxy/savelog.h`). The write and load jobs ran on one pool worker through one dispatcher LR, 82607FF8.
   The page commit (op 2) came on the menu thread, but the title's op 1 and op 3 came from two other threads. The
   only commit on C2's route was op 2 from the save helper (LR 823DBE68), called from page 38 (8241E498), on A after
   a stage; main, gear and shop did not commit. Details: game-test-results.md 20:35-20:37.
2. Which pages commit, by player action: equip, shop, options, the main menu, back from a stage to the lobby, to the
   main menu, and to the title (the LR of each op 2).
3. New save: rename `dchd_savedata`, boot, Start, accept "create". Expect op 3 → 0x12, then op 2 with +0xE8 == 0.
4. Online guest (R4, 8b.4).
5. Close the window during a commit: is the game's file whole? (Information only.)
6. With the first store build: a `hodmods\` folder (with `store.lock` held) in the content root. Expect the game to
   boot, load and save normally, and the runtime to leave the folder alone at start and at exit.

## 9. Decisions

1. **File location:** settled by the user (2026-11-29): the mod's own folder (`loader_data\hodmods\<id>-SAVES\`).
   **Changed by the user (2026-11-30, item 6):** the `-SAVES` folders go under the game's content root instead
   (`<content root>\hodmods\<uuid32>-SAVES\<xuid>\`, `Documents\harmonyrecomp` by default), so they follow the game
   save. The whole doc and the v0.22 text use the new place (2026-11-30): §1.2 layout, §1.5 how the proxy learns the
   root and where it may write, §1.6 the lock for several installs, §6 remove/Export/Import, §6.1 `numbers.json`.
2. **When mod data is written:** settled by the user (2026-11-29, "go with your recommendations"): with the game's
   save, plus `flush()` for data that isn't tied to the game's progress.
3. **Removing a mod:** settled by the user (2026-11-29, same answer): its saves stay unless the player ticks "Also
   delete its save data" (off by default; a backup is made first). Since the stores are shared (item 6), the dialog
   says that every install on this game save uses the data, and the backup goes to
   `<content root>\hodmods\_backups\` (§6).

Everything else follows the spec's existing rules and needs no decision.

Open, for R8 (§8a; for the user, through the coordinator):

4. **R8-1, an old save's id-12 rows after they are copied into Nathan's folder.** Recommended: **clear them** in
   `savedata.dat` at the next write, keeping a backup first (`loader_data\save_backups`), so the save is clean.
   Otherwise they stay as a frozen copy that nothing reads.
5. **R8-2, Nathan's items (cards, whip) too.** Recommended: **yes**. With the mod off, the save then holds nothing of
   his; otherwise his cards stay in the shared inventory as orphan items.

**R8 status (user, 2026-11-29): "Ok, he keeps that Id for now."**
- Nathan stays on id 12, with his rows in `savedata.dat` as today.
- The §8a redirect is **on hold, not scheduled**. R8-1 and R8-2 wait with it.
- The user is asking Wrexxial for part-ownership of the recomp. If changes to the exe or runtime become allowed:
  - The real fix for ids above 16 is a wider save layout: a new file version with arrays for more characters, and the
    16-entry clamp in the online profile raised.
  - That needs its own RE pass over every function that indexes these arrays.
  - Until then, the 16-id limit and §8a stand.

From R7 (§8b.7):

6. **One game save, several HoD Tools installs.** **Settled by the user (2026-11-30): the alternative**, stores
   under the content root, next to the game save (item 1 updated). The problem was that the game's save is in the
   shared user data root (`Documents\harmonyrecomp`), while mod stores were in each HoD Tools install's
   `loader_data`. Two game folders, each with its own tools, would have played one `savedata.dat` with two sets of mod
   stores. What follows from the decision (2026-11-30, this session's design; no user choice needed):
   - the proxy learns the root from the start's `stores.txt` and checks it against the save it sees opened (§1.5);
   - all installs on one root share the stores; one writer at a time through `store.lock`, held by a running game
     and taken by any Mod Loader action and by the start's remap (§1.6);
   - store backups, and UUID_IDENTITY's per-profile `numbers.json`, move next to the stores, so they follow the save
     too (§2.1, §6.1).

Points from the move. The design session decided both on 2026-11-30, with the user away (coordinator's rule for
that night); the user may still overturn either:

7. **The folder's name in the content root.** `hodmods` (as the decision was worded) shares its name with the game
   folder's own `hodmods\` (the proxy's modules.txt). **Decided: keep `hodmods`.** The two are never the same folder
   unless a content root is the game folder, which §1.5 refuses. It is also the name the user used.
8. **A store written by a newer version of the mod** (another install, §1.6). **Decided by the user 2026-11-30:
   engine rule, see §3.4** (the version guard: the engine stamps the mod's `.hodmod` version into every write and makes
   the store read-only for an older version). The overnight choice (a mod-maker pattern only) is replaced.

From the Mod Loader build (2026-11-30, `tools/hodlib/modstores.py`; decided by the build session, Opus, with the user
away; the user may overturn any):

9. **"May belong to another save" (§1.4)** is shown when `save_id.json`'s `xuid` differs from its folder, when the
   profile has no game save now, or when the game save's last write is more than 2 s older than `save_id.json`'s
   `save_mtime` (a restored or copied older save). File times are never a reason to hide or move a store. For the
   last rule the proxy updates `save_mtime` after each store write that follows a game commit.
10. **Import does not import `numbers.json`.** A profile's Export still carries it (§6), but a store never holds raw
    numbers (§4.4). The numbering belongs to the save file and travels with the save's own export (UUID C2's
    `.hodsave`). Importing it with stores alone could mis-remap a save it doesn't describe.
11. **Stores are keyed by UUID from the first build.** Every mod has a UUID since UUID A1/B1 (a mod without one gets
    its migrated v5 UUID), so no `<id>-SAVES` folder is ever made and C4 has no store rename to do.
12. **Gate on the proxy build:** the start writes `stores.txt` and the `uuid` / `store_from` / `debug_store` lines only
    when the placed proxy carries the mark `hodstores 1`. Today's proxy refuses unknown `behaviour.txt` lines, so
    without the gate every behaviour mod would stop loading. Without the mark, stores are off and the start says so.
13. **`owner.json` is the Mod Loader's:** the start refreshes it in a mod's existing `-SAVES` folder (never creating
    one: §1.5), skipped while a game holds the lock. The Mod Loader never writes `store.lock.info` (the proxy's note of
    the last game, `exe` / `pid` / `time` / `tools` lines).
14. **Actions:** Clear takes a profile's live stores and their debug stores; set-aside stores have their own Restore and
    Delete; a `*.bad-*` file can only be deleted (it is unreadable, so there is nothing to restore). Export takes what
    the proxy would load: `store.json`, or a good `.bak` in its place; an unreadable store is listed as skipped.
    Import replaces a store only after the player says yes, with a copy in `_backups` first; the old `.bak` and
    `save_id.json` go with it (they described the old data).
15. **The Mod Loader's lock wait** is 1 s (the proxy's is 5 s at boot, §1.6); a refusal names `store.lock.info`'s exe.

**User review, 2026-11-30 (afternoon):** kept as decided: 7, 9, 10, 11, 12, 13, 14, 15; also kept the spec's
Mod Loader install refusals (ML-1) and the character host's per-start re-seat (CHARACTER_HOST_DESIGN §12d).
**Changed: 8.** The user wants the engine to refuse it: a mod must not overwrite a store that a newer version of the
mod wrote. The rule (what version the engine compares, which calls it refuses, what the mod and the log see, the
Mod Loader's part) is to be designed as a spec addition and then built in the proxy; until then item 8's
mod-maker pattern stands.

## 10. Changes other docs need (from the 2026-11-30 move; not edited here)

**UUID_IDENTITY_DESIGN.md: applied 2026-11-30** by the store build (§3, §6, §8, §11, §13). Its C2 row now lists the
follow-up: C2 as built (7b98a79) keeps `numbers.json` in `loader_data` and takes no lock.

- **`docs/research/UUID_IDENTITY_DESIGN.md`** (another session had uncommitted edits in it on 2026-11-30, so it was
  left alone):
  - §3 "Mod Loader data" list: the `numbers.json` line becomes `<content root>/hodmods/_profiles/<xuid>/numbers.json`
    and the stores line `<content root>/hodmods/<uuid32>-SAVES/`. Both are no longer in `loader_data`.
  - §6 "Snapshot": the same path, with the reason from §6.1 here. The registry is per install, but the snapshot
    records the save's numbering, so it sits with the save. The start's remap holds `store.lock` (§1.6). It refuses
    while the lock is held or any `harmonyrecomp.exe` runs (`game_running` only sees this install's exe), and it
    releases the lock before the launch. The remap's game-save backup may stay in `loader_data/save_backups`.
  - §8: "still the mod's own folder beside its resources (the user's decision)" becomes "next to the game save under
    the content root (user, 2026-11-30)". The C4 rename of `<id>-SAVES` runs under the content root, with the lock.
  - §11 (the MOD_SAVE_DATA bullet): add "stores under the content root, `stores.txt`, `store.lock`" to what this doc
    now has.
  - §13: **C2** writes `numbers.json` under the content root and takes the lock; **C4** renames there.
- **`docs/research/CHARACTER_SLOTS_DESIGN.md`:** no change needed. It names `<A's mod uuid>-SAVES\<xuid>\
  character_rows.bin` without a root, and that now resolves under the content root. A reader may want one line
  saying so, at the CS-3 move-out step.
- **`docs/research/ITEM_SLOTS_SPEC.md`** §10a: no change needed (it points here without a path).
- **`docs/start_here/MAIN_COORDINATOR_START_HERE.md`** §4 task 6 and the HoD proxy start-here, if they describe the
  store's place: "under the content root; `stores.txt`, `store.lock`".

---

## Proposed spec addition (v0.22; **merged 2026-11-30** into BEHAVIOUR_API_SPEC.md as v0.22, which is now the contract
## and settles four differences in its part I; kept here as history)

> # v0.22 amendments: mod save data (design: MOD_SAVE_DATA_DESIGN.md)
>
> ## A. Store
> Each mod has a key-value store per game profile's save, next to the game save, under the content root the game
> runs with (`Documents\harmonyrecomp` by default): `<root>\hodmods\<uuid32>-SAVES\<xuid>\store.json`, keyed by the
> mod's UUID. The loader writes `<feature root>\behaviour\stores.txt` (UTF-8: `format 1`, `root <path>`,
> `tools <version>`) and a `uuid <uuid32>` line in each mod's `behaviour.txt`. The proxy builds every path itself
> from those checked parts and writes nowhere else. It uses the root only if it is the root of the save the game
> opens; otherwise the stores are off (status `off`). Two LF lines of UTF-8 JSON: a header (`format` 1, `mod`,
> `mod_version`, `data_version`, `written`, `tools`, `data_bytes`, `crc32` over the exact data bytes with format and
> data_version) and the data; `.bak` kept; written with temp + `FlushFileBuffers` + `ReplaceFileW`. Keys
> `^[a-z0-9_.-]{1,64}$`, ≤1,024; values as `hod.shared` (§5.10), finite numbers only; ≤64 KB per store, beyond it
> `set` is refused and the store is unchanged. Install, update, reinstall, resources and turning a mod off never touch
> `-SAVES`; removing a mod keeps it unless the player asks. Only the game creating a new save sets a store aside
> (`<xuid>.old-<date>`); the proxy never deletes one.
>
> **Shared by installs, one writer:** every HoD Tools install that plays this content root sees the same stores. A
> running game's proxy holds `<root>\hodmods\store.lock` (opened with no sharing, from boot to the end of the
> process). A second game on the same root gets read-only, never-ready stores (status `in_use`). The Mod Loader of
> any install views, exports, imports and clears stores only while it holds the lock itself and no game process
> runs. It releases the lock before it launches a game. Its copies go to `<root>\hodmods\_backups\` first.
>
> ## B. Commits and transactions
> A handler call's store changes are one transaction, rolled back with the fail-closed undo; a mod turned off keeps
> its last committed store, read-only. When the game asks for its save write (on the game thread), the changed
> stores are serialized into a snapshot. When the game's own write of `savedata.dat` has succeeded (on the game's
> save worker), the snapshot is written right after it. If the game's write failed, the changes wait for the next
> commit. `hod.store.flush()` writes one store synchronously on the game thread: only in `stage_end` and `menu`
> handlers, ≤1 per 10 s per mod. Nothing else is written at exit or crash.
>
> ## C. Calls (Lua; WASM `hod_store_*` with JSON values, §8.3)
> `hod.store.ready()`, `get(key)`, `set(key, value)` (nil deletes), `keys()`, `clear()`, `version()`,
> `set_version(n)`, `status()` (`ok|new|backup|lost|newer|debug|off|in_use`), `flush()`, `size()`. Event `store(reason)`
> (`"loaded"`, `"profile"`), queued from the load hook to the next game-thread point and delivered before the first
> `stage_start`; the store is ready from then. Metered as v0.21 C (one node per key or table entry, one per 64 bytes
> of string). Allowed in every handler, condition and state hooks included, except `flush()`. Read-only (`set`,
> `clear`, `set_version` return false): before `store`, with status `newer`, `off` or `in_use`, after fail-closed,
> and when
> `hod.is_replay()` is true.
>
> ## D. Online
> Each machine keeps and sees only its own local save's store; nothing is sent by itself (use `hod.net`). No online
> restriction.
>
> ## E. `.hodmod`
> `"behaviour": {"store_from": ["<uuid>", ...]}` (≤4 other mods' UUIDs; passed as `store_from` lines in
> `behaviour.txt`): on the first load with no store of its own for the profile, the proxy copies the first listed
> mod's store that exists. A renamed id needs nothing (stores are keyed by UUID). Debug mode may use a test store
> (`-SAVES\debug\<xuid>\`, a `debug_store 1` line; status `debug`). The offline runner uses a throwaway store from the test's `"store"`.
