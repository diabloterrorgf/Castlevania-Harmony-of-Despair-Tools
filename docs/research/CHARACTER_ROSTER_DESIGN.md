# Character roster: more than four new characters, the save limits, a UUID in the save (design, 2026-12-05)

Coordinator 14's brief "character and save limits" (the user: "extend the playable character limit and extend the save
file limit (and have it write uuid)"). Opus, design step. Builds on CHARACTER_SLOTS_DESIGN (seats 12-15, the save
move S6), CHARACTER_HOST_DESIGN (host clones, one build per seat and template) and MOD_SAVE_DATA (v0.22 stores).
Evidence marks: **[code]** read in `work/re/default_image.bin` with `tools/ppc.py` today; **[doc]** an earlier design's
finding; **[plan]** not read yet (an R-task below).

## 0. Summary

- **Why four:** a new character needs a game id, and only 12-15 work. Ids are capped at 16 by the save itself, not by
  a check that a hook could lift: the save model is a fixed 15,104-byte block with per-id rows sized for 16 ids (row A
  at 0x0028 + 60c reaches the inventory at 0x03E8 with c = 16) **[doc: SAVE_NUMBER_KEYED_FIELDS §2]**; 12 equipment
  readers refuse id >= 16 **[doc: CHARACTER_SLOTS §2]**; the select screen holds 16 rows **[doc + code 82411668]**; id 16
  is Axe Armor. More ids would mean moving save fields and rewriting game functions: against the rules (no exe
  changes; copy the engine). **So the limit is lifted by a roster, not by more ids.**
- **Roster:** any number of new characters can be on. Four of them sit on the seats at a time; the rest are on the
  **bench**. On the character-select screen a seat's row can be **swapped** to a bench character (same host template),
  in game, without a restart. The proxy does the swap: it rewrites the seat's runtime character record (art paths,
  text ids, stats: all data **[code 8245D4A8]**), points the seat's per-seat file names at the new holder's files
  (redirect aliases), rebinds the seat's behaviour scripts (`g_seat_mod`), and swaps the 290 save bytes in the live
  model. The player module stays (same template, same seat build).
- **The save writes UUIDs:** at every game save write (the existing 8259CC08 hub row) the proxy writes
  `characters.json` next to the profile's stores: `{seat: character uuid, mod uuid}` plus the bench characters' rows
  it holds. The Mod Loader's mover reads that first (today it trusts only the record it wrote at the start, and with
  no record parks rows as "unclaimed"). Progress follows the UUID through seat changes made at a start **or** in game.
- **Save limits found:** (1) savedata.dat: fixed size, rows for 16 ids: handled by the roster (bench rows live beside
  the save, per UUID, as `character_rows.bin` already does). (2) Mod save data: 64 KB and 1,024 keys per mod store
  (`bh_store.h` kStoreMaxBytes / kStoreMaxKeys, `modstores.FILE_MAX`): can be raised in the proxy and tools without
  touching vanilla saves. (3) Profile save slots: one savedata.dat per profile (not a slot count we control). Which of
  these the user means is the open question (§5); the default build raises (2) and does (1).
- Vanilla saves: unchanged format; a save with no `characters.json` and no record is handled as today.

## 1. What limits the count today

| Limit | Value | Where | Liftable? |
|---|---|---|---|
| Seats | 12-15 | `charseats.SEATS`; id 16 = Axe Armor | no (ids) |
| Save rows per id | 16 ids | savedata.dat fixed 0x3B00, row A runs into the inventory at c = 16 | no |
| Equipment readers | id < 16 | 12 functions `cmplwi id,16` | no (game code) |
| Select list | 16 rows, last record hidden | 82411668 fills +0x54+4i / +0x94+4i for i < count, no clamp | no, but 15 listed covers 11 + 4 |
| Online | id byte at +1488, `c <= 15` | 82477D00 | id-based: same as seats |
| Player modules | one image per (seat, template) at the seat's base | pool 0x85700000-0x86000000 (seats 13-15 use 6 MB; 3 MB left = 1 slot) | no more seats; one spare slot |
| Mod Loader rule | a 5th character's mod is incompatible | `charseats` step 3 | **yes (bench)** |

**[code] The select row art is data.** `8245D4A8` (called by the table builder 8245BFA8 for every def record) writes
the menu art paths into the 808-byte runtime record with `sprintf("data/menu/ui_face%02d.dds", id - 1)` and its
siblings (`chara_SEL`, `ui_chara`, `g_face`: format strings at 0x821E92E4.., slots +0x105/+0x145/+0x185/+0x1C5, 64
bytes each; the model path from the def at +0x205, whose object is made at +0x2A8). The select fill `82411668`
loads each row's art through `8245CDD8(position, kind)`, which only returns the record's path slot. So a seat's
menu art follows whatever its record says: a proxy that rewrites the record's path slots and re-runs the fill shows
another character, with no file named per seat.

## 2. The roster (characters)

**R-a. Mod Loader (tools; no RE):**
- `charseats` step 3 changes: a character mod that gets no seat is **benched**, not incompatible, when the proxy has
  the roster (mark `hodroster 1`); with an older proxy the old rule stands.
- Seats are given as today (deterministic, UUID order, preferred seat), so the same set gives the same seats on every
  PC. Bench order: UUID order. A seat's template is its seated character's.
- Each benched character's package is built once per **template it could swap onto** (the seats whose template it
  shares), with its files under per-character names (`chr_<uuid8>/...`, menu art `data/menu/chr_<uuid8>_face.dds`
  ...), never the per-seat names; a bench character whose template no seat has is shown "no seat with template X this
  start" (playable after turning a seated one off).
- The start writes `roster.txt` for the proxy: per seat its template and holder; per bench character its uuid, mod
  uuid, template, def record source (its def-clone built with a parking id, below), file aliases and behaviour mod.

**R-b. Proxy (native; RE first):**
- **Bench records:** a bench character's def-clone carries a parking id (17 + bench index). Its package also carries
  a stand-in file `data/player/dllTest<seat>_b<parking>.dll` (512 zero bytes, `modpackage.bench_module`): 8245BFA8
  makes a package's records only for def entries whose module name ("Test<seat>") is part of the path of a
  `data\player\` .dll in that package (joint roster check, 2026-12-05); the file is never loaded. The table builder sorts
  them after Axe Armor (16). A hook after 8245BFA8 takes every record with id >= 17 out of the vector into proxy-held
  copies (guest memory the game allocated stays owned by the table until its reset 8245BE80, which the proxy follows:
  copies dropped, rebuilt with the table) and sets GameData+60 back to entries - 1, so the list is unchanged (Axe
  Armor last, hidden). **R1:** that the vector can be shortened in place (end pointer +8) and nothing else counted the
  records.
- **Swap:** on the select screen, a button on a seat's row cycles that seat through its holder and the bench
  characters of its template. The proxy: writes the bench record's fields over the seat's record keeping +0 (the
  seat id) and +0x6C (`Test<seat>`, the module), writes the art path slots with the character's names, re-runs the
  row's art load, rebinds `g_seat_mod[seat]`, switches the redirect alias `seat<N>` (the per-seat body / voice names
  of the host clone) to the character's files, and swaps the 290 save bytes in the live model (outgoing rows into
  the proxy's bench store, incoming rows out of it; 0x2628 = 0 for a character with no rows, so the game gives its
  default equipment). **R2:** the select run 82411980's input reads and a free button; how to refresh one row (call
  the row's art load again, or the whole fill 82411668). **R3:** that stage files under the per-seat names are opened
  at stage load (not cached from boot), so a redirect alias switched at select time takes effect.
- **Redirect aliases:** `redirects.h` gains `alias <name> <folder>` groups and an in-process switch; only alias lines
  can change at run time, and only between stages (the swap runs on the select screen).
- **Online:** the profile record carries only the id byte. A swap tells the room (seat, 8-byte uuid hash); a PC that
  has the character on its bench swaps its seat the same way (if no local player is on that seat); otherwise it shows
  its own holder on the seat's record, and a room member on that seat is shown as Axe Armor, the game's own stand-in
  for a character it doesn't have (§2b). A seat a remote player stands on cannot be swapped locally. Limit per room:
  four new characters at once (the four seats), any number per PC. Built 2026-12-05: §2b (the carrier is the game's
  own message type 63, not `hod.net`'s spawn event).

### 2a. RE as read (2026-12-05, Opus, [code])

- **The runtime record (808 bytes, built by `8245D4A8(record, module path string, def record, flag, prefix)`):**
  +0x00 id; +0x04 the module path (length byte + 255 chars; `8245BD98` loads each party member's module from +0x05);
  +0x104 / +0x144 / +0x184 / +0x1C4 the menu art paths (length byte + 63, `<package prefix>data/menu/ui_face%02d.dds`
  and siblings, `%02d` = id - 1); +0x204 the model path (prefix + def +0x78); +0x244 a name string; +0x284 a flag;
  +0x28C..+0x2C4 stats (floats, halves); +0x2C8 15 permission bytes; +0x2D8 60 bytes from def +0x2C (text ids...);
  +0x298..+0x2A8 words and the model object (made from +0x205); +0x314 / +0x316 counts; **+0x318 a container**
  (`82523E48` constructs it, `824B96F8` appends the def's start items): it owns heap memory.
  - So a swap **exchanges** the two records' bytes from +0x104 to the end (never copies: the container and the
    model object must stay owned once), and keeps +0x00 (the seat id) and +0x04 (the seat's module path). The bench
    copy that holds the seat's old bytes is never destroyed by the game (a leak at worst, only until the table's
    reset, after which the proxy drops its copies).
  - The table builder also ORs `1 << id` into [0x8291D968]+0x10 (a mask of present ids, 32 bits: ids up to 31 fit).
    Only the builder and the clear (`8245D8D0`) touch it through the table pointer (a scan of all 50 functions
    that load it).
- **The table is cleared and rebuilt at every title visit:** `8245BFA8` is called by the title (`824802F8`, twice;
  `8247FCF8`) and starts with the clear `8245D8D0`, which zeroes the mask, destroys each record's +0x318 container
  and frees its +0x2A8 model object for [begin, end) only. So after each build the proxy drops its bench copies
  (records it pulled out are never destroyed: their objects leak, a few KB per title visit), pulls the new ones, and
  re-applies every seat's current holder by the same exchange. The save model's rows are not touched by a rebuild
  (they already belong to the current holders).
- **The party's module list** ([0x8291D968]+0x1C, 12-byte entries) holds **table positions**. Bench records sort
  after Axe Armor (ids >= 17), so pulling them off the end of the vector moves no other position.
- **Select screen buttons:** the run `82411980` reads logical buttons 1 / 17 (up / down, pressed and held), 9 / 10,
  13 (A), 14 (B) and 16 through `82445228` / `824451B0` / `824452A0` (button, user). The logical -> pad binding is the
  input manager's table (`FAST_PLAY.md` §3: [*0x8291D964] + 4·(22 + b)). The swap is logical 8 = **RB** (binding
  mask 0x800; game-tested 2026-12-05: of RB, LB, RT, LT, BACK and X only RB swapped; the cursor is screen +0x138).
  The joint check (2026-12-05, game-test-results.md): R1 (exchange, a stage as the swapped seat), R3 (a padded
  aliased `p_chNN.opd` body in a stage), characters.json after a save and the next Start's filing all passed.

### 2b. Online, as built (2026-12-05, Opus, [code]; game: GT-2a rerun PASS for swap seen, occupied seat, joiner; no-bench (Axe Armor) PASS, GT-2a case 2, 9e9e67e5)

Code: `roster_core.h` "online" (pure, `test_roster.cpp` simulates peers), `roster.h` (hooks).
- **Carrier: the game's own message, type 63.** `82441518(type, data, len, dest)` sends `(type << 10 | len)` + the
  bytes through the session (nothing without one; dest -1 = every other member). On receipt `826141A8` reads the
  header (`rlwinm r4, hdr, 22, 26, 31`: any type 0-63) and calls the session callback `82613B68(sender, type, data,
  len)`, which looks the type up in the handler map (`82441618` registers only types < 60) and does nothing for an
  unknown one. The game sends types 0-17 only (a scan of every `82441518` / `82441618` call), so 63 is never the
  game's, and a PC without the roster drops it. `hod.net`'s carrier (the player spawn event 8244CA98) can't be used:
  it needs this PC's live player, and Character Select / the lobby have none. Nothing mod-specific: the message names
  seats and hashes only.
- **Message** (big-endian, 4 + 15 per seat, at most 64 bytes): `'R'`, 1 (format), stand (the sender's player's seat
  12-15, or 0), n (0-4), then n × (seat, seq u16 >= 1, nonce u32, hash 8 bytes). The hash is the first 8 bytes of the
  SHA-256 of the character uuid, lower case without dashes. Anything else is dropped whole (one log line).
- **Who wins (races):** each seat has a version (seq, nonce); a swap makes (seq + 1, this PC's nonce: random per game
  start); a received version replaces the PC's own only when larger (seq, then nonce). So two PCs that swap one seat
  at once both end on the larger nonce's character, whatever order the messages arrive in.
- **The standing player's PC is the seat's authority:** a PC whose own player stands on a seat (GameData+0xFC1 is that
  seat's id) never brings that seat to the room's version; it answers a newer one naming another character with
  (seq + 1, its nonce, its holder), which every other PC then takes; the same answer goes out when its player
  steps onto a seat whose last room version names another character. RB on a seat another PC's player stands on does
  nothing (each message carries the sender's stand; a stand is believed for 6 s after its sender's last message).
  This is also the save-row rule: a remote version never runs the swap on the seat this PC's own player holds, so
  its save rows for that seat never move. On other seats a remote swap moves rows exactly as a local one (the
  outgoing holder's rows to its bench rows, the incoming one's in), so each character keeps this PC's own progress.
- **No bench: Axe Armor, the game's own stand-in** (user decision 2026-12-05). A PC without the character (or one that
  can't seat it now: `can_take`) keeps its own holder on the seat's record (and its Character Select row), and a room
  member standing on that seat is shown as **Axe Armor**, the way the game shows an official DLC character this PC
  doesn't own. The engine path, read in generated/default: `8245C6E8(id)` returns the id's table position or -1, and
  four sites that read a room member's character retry with id 16 (Axe Armor, the hidden base-game record) on -1:
  `824004BC` (82400140, the lobby's member panel: the member's profile record `824021F8` byte +1), `8247A0DC` and
  `8247A3A0` (82479998, the stage start: each member's module position for `8245C740`, and each member's player through
  `8247B9D0`, which takes a -1 position as id 16's), `825A9CAC` (825A9C00, a player's character byte +121 = 16). The
  proxy's hook on `8245C6E8` (`roster.h` `id_lookup`) answers -1 at those four return addresses only, for a seat
  `net_fallback` names (online, a room version for the seat, this PC's player not on it, its character not here or not
  seatable), so the game's own code makes the Axe Armor player: its module, its record, its character byte. Everywhere
  else (this PC's Character Select rows, its own player) the lookup answers as always. A seat with no seat line here
  has no record with that id at all, so the stock lookup already misses there. Logged once per version from
  `net_apply` ("... is not on this PC's bench: a player on that seat is shown as Axe Armor ...; the seat's row here
  keeps ...") and from the hook ("... shown as Axe Armor (id 16), the game's own stand-in ... (site ...)").
  Game check (GT-2a case 2, 9e9e67e5, proxy a90a84aa): PASS. The receiver logged both lines (site 824004BC), showed the host as "???" with the Axe Armor portrait in the lobby and as Axe Armor in a Chapter 1 stage, 60 s, no crash.
- **Timing:** received messages (any thread) only update the versions, under the roster's lock. The records, rows,
  aliases and engine follow on the game thread with no stage running: on this PC's Character Select run (with the
  row's art) and at the stage task's enter (`82479490`, before the stage loads its modules and files; no art). In the
  lobby menu itself another player's portrait can stay the old character until one of those two points.
- **Sending:** the menu book's update (`824172F8`, every frame from the main loop `82222C08`) and Character Select's
  run ask the online state every 500 ms (the session's interface `[0x82931CE4 + 4]` non-zero, the test the
  game's send `82441518` makes through `82613970`, and more than one member: `[0x82903500]` vtable +0x34, the count
  `8243F6D0` reads; the interface stays set once a lobby was made, so the count is the room's boundary) and
  GameData+0xFC1, and send at once
  after a change (a swap, the stand moved, an answer) and every 2 s while there is anything to say (a versioned seat or
  a stand).
  - Fixed after GT-2a (2026-12-05): the first build asked `8243F6D0` & 0xFF (enemysync.h's online test). It also
    needs `[0x8291D95C]` and read off line in the lobby and on Character Select (on only from a stage's start to its
    end), so no swap was told before a stage and the receiver never brought it in. The member count's value in the lobby is
    logged ("roster: online: in a room ... (N members)") for the rerun to confirm.
- **Joiners:** the periodic state tells a late joiner every seat's holder. Versions start over at each session (going
  on or off line resets them); going online claims seq 1 for every seat whose holder is not its seat line's (this
  PC's own earlier swaps), so the room's history wins over them, except on the joiner's own player's seat.
- **Not covered:** a PC without the roster says nothing about its player's seat, so a swap there is not refused (no
  online restriction). Two seats whose room holders are each other's characters here (a cycle) stay as they are
  (logged).

## 3. The save writes the UUID

- **Where:** `<content root>\hodmods\_profiles\<XUID>\characters.json` (next to C2's `numbers.json`), written by the
  proxy after each good game save write (8259CC08, the stores' hook), temp + replace:
  the §7 schema, with the sha256 of the 15,104 bytes the game just wrote (the save it describes).
- **Who reads it:** `charsave.mover` at the next start takes the seat holders from `characters.json` **only when its
  `save_sha256` equals the sha256 of the `savedata.dat` it is moving** (a new game, a restored backup or an imported
  save then never takes another save's map), else from the record (today's rule), else the no-record rule. Bench rows
  in it carry the item numbers of the start that wrote them, which is the record (`numbers.json`) found at the next
  start before its own remap: the mover remaps them from that record's item map, as its step 2 does, and files them
  into each mod's `character_rows.bin`.
- **A new game save** (the proxy's set-aside, `bh_store.h` §8b.1): the proxy clears its bench rows (a new save has no
  progress for anyone) and the next write describes the new save.
- **The UUID source:** the character entry's `uuid` in the mod manifest (S2, minted by the tool; `make_hodmods`
  stores fixed ones for built-ins). A manifest without one is refused today (`charseats` ENTRY_KEYS); the package
  build mints one when a creator's entry lacks it (written back into the project, never into an installed mod).
- Even with no swap (the roster off), the file makes the holders robust: a lost or damaged `numbers.json` no longer
  parks a seat's rows as unclaimed.

## 4. Mod save data cap

- Today: 64 KB serialized, 1,024 keys, 4,096-byte strings, tables of 256 per store (`bh_store.h`,
  `modstores.FILE_MAX`). Proposal: 1 MB and 16,384 keys (strings and tables unchanged), in the proxy and the Mod
  Loader together, with a new proxy mark `hodstores 3` (`hodstores 2` already means the version guard; `modstores.PROXY_MARK3`); a proxy without it keeps 64 KB (the tools check the mark). The store
  is written whole on every game save, so the write stays on the save job's worker (no frame cost); 1 MB of JSON
  writes in a few ms.

## 5. Open question (to coordinator 14)

"Save file limit": (a) the mod save data cap (64 KB / 1,024 keys per mod), (b) the per-character rows (16 ids, handled
by the roster's side file), or (c) something else (profile slots, chapters 32)? Default if no answer: (a) and (b).

## 6. Build order

1. B1 `characters.json` (proxy write + charsave read) and B2 the store cap: no RE left, offline tests. **Build now.**
2. R1-R3 RE (Opus), then R-a (tools) and R-b (proxy).
3. Game checks: a 5th character swapped in on the select screen and played; its rows kept after a swap back and a
   restart; a vanilla save (no record, no characters.json) loads; boot check of every proxy build.

## 7. The contract between the Mod Loader and the proxy (roster.txt, characters.json)

Fixed here so the tools piece (R-a) and the proxy piece (R-b) can be built apart.

**`HOD_FEATURE_DATA\roster.txt`** (UTF-8, LF; written at Start only when a character is benched and the placed proxy
carries the mark `hodroster 1`; `#` lines and empty lines skipped; any bad line refuses the whole file: roster off,
seats as the Mod Loader gave them, one log line):
```
roster 1
seat <seat 12-15> <template> <character uuid> <mod uuid>
bench <parking id 17-31> <template> <character uuid> <mod uuid>
alias <seat 12-15> <character uuid> <game path>\t<absolute replacement>
rows <character uuid> <hex of 290 bytes>
```
- One `seat` line per seated character, one `bench` line per benched one (parking ids handed out 17, 18, ... in
  bench order, which is UUID order; at most 15: ids 17-31, the id mask's limit).
- `alias` lines: for each seat whose template the character shares, the files that the seat's per-seat names must
  serve while that character holds the seat (body sprite `data/opd/player/ch<seat>/p_ch<seat>.opd`, the voice banks
  `data/sound/VX_CH<seat>.*`, `VXJ_CH<seat>.*`): the seated holder's lines too, so a swap back restores them. Paths as
  redirects.h's table (relative to `root game`, or `content:`), replacements inside the roster's own folder.
- `rows`: a benched character's 290 save bytes for this profile, already remapped to this start's item numbers (the
  mover's existing step 2); none = zeros (the game gives default equipment).
- A bench character's package: its def-clone gets the parking id (`{"character": uuid, "as": "id"}` resolves to it),
  internal name `Test<seat>` of the first seat with its template (its module path is never used: a swap keeps the
  seat's), menu art at NN = parking id - 1 (unique per bench character), body and voice files at bench names
  (`chb<parking id>/...`) that the alias lines point at.

**`<content root>\hodmods\_profiles\<XUID>\characters.json`** (the proxy, after each good game save write; temp +
replace):
```
{"format": 1, "written": "<ISO time>", "save_sha256": "<hex of the savedata.dat just written>",
 "seats": {"12": {"character": "<uuid>", "mod": "<uuid>"}, ...},
 "bench": {"<character uuid>": {"mod": "<uuid>", "rows": "<hex 290>"}}}
```
- `seats` = who holds each seat in the live save model at the write; `bench` = the rows of every benched character
  as the proxy holds them (item numbers of the start that wrote them: the record in force while the game ran).
- The Mod Loader's mover at the next start: only when `save_sha256` matches the `savedata.dat` being moved, its seats
  are the holders (instead of the record's `character` kind), and its bench rows are remapped from the record found
  before this start's remap and filed into each mod's `character_rows.bin`; then the file is left as it is (the
  next write replaces it). No match (another save, a restored backup): ignored, today's rules.
