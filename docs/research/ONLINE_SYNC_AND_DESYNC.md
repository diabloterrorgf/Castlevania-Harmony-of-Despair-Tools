# Online sync and desync protection

Research (2026-11-29). **Update, same day:** plans (1), (2) and (3) are built.
- **(3), the mod-mismatch notice:** `setup_summary` / `setup_diff` in `steamtunnel.py`. It uses lobby
  member data `set` and `setup`, read every 120 s while in the room, and is information only.
- **(2), the desync check:** `tools/modloader/desync.py`, the Online dialog's "Check for desyncs"
  switch, and `test_desync.py`.
- **(1), steadiness:** steps 1a-1e. These are the control channel, the heartbeat that also warms the
  route, the NoNagle send flag, and the Route column's steady / unstable / no answer. They live in
  `steamtunnel.py` and `steamapi.py`.
- **Beyond the plan (user, same day):** "Match the host's setup" and downloads from the host when it allows
  them (`tools/modloader/roomshare.py`, over the control channel). "Steadier connection" is a switch, on by
  default.
- None of these is game-tested yet: that needs two PCs.

The user confirmed from play that **item drops don't match across netplay** and **the stage timer is per PC**, so
neither one is a desync and the check doesn't compare them. The code facts come from Wrexxial's HarmonyRecomp
v0.6.0 generated code (`recomps/wrexxial/HarmonyRecomp/generated/default`, PowerPC asm in the comments) and its
`src/netplay`. Labels: **CONFIRMED** (read in the code), **INFERRED** (the code points that way), **RUN** (needs a
game run to settle). Background: `NETPLAY_WREXXIAL_VS_DOJUTSU.md`, `STEAM_TUNNEL_SPEC.md`,
`proxy_notes/RESEARCH_BEHAVIOUR_FACTS.md` (Q2, Q3).

## Summary

- **The model.** HoD co-op is not lockstep and not one server. It's a split:
  - each machine owns its own player and sends snapshots of it;
  - the host makes the enemy and boss AI decisions and sends them as commands;
  - **every machine keeps its own enemy HP** and applies damage deltas that the attacker's machine sends;
  - a kill event forces the death everywhere;
  - item drops are rolled locally, and stay the same only because the host sends a shared random seed at stage start.
- **No desync protection at all.** No message carries a checksum, frame counter or state hash. No message sends a
  full world state, so the game has no resync path.
- **Transport.** The game's net library sends every message with flags = 3, which is most likely reliable and in order
  (a QNet-style library; INFERRED). If so, plain packet loss shows up as lag spikes, not desyncs. Wrexxial adds no
  reliability of its own (CONFIRMED).
- **Biggest desync risks:**
  1. **Different enemy lists.** A mod, clone, level or DLC that only some players have shifts the enemy net ids,
     which follow spawn order. Damage and kills then land on the wrong enemy.
  2. **Mods that only some players have.** Their effects are local, or ride the game's no-op event.
  3. **Lost or dropped messages,** if the transport isn't reliable. The game also drops player packets on purpose
     when its queue is full.
  4. **Random draws that drift,** which change item drops.
- **Plan, following the user's decisions** (coordinator message, 2026-11-29). None of these change the exe, the
  runtime or Wrexxial's server.
  - **(1) Steadiness,** through the Steam tunnel only: a heartbeat, pre-warmed routes, a gentler send flag, and
    quality warnings. Small effort, low risk.
  - **(2) Desync detection,** as an **opt-in "Check for desyncs" switch in the Mod Loader's Online dialog**. The Mod
    Loader reads game memory, the same way `tools/dump_guest.py` already does, so no proxy or native code is needed.
    Each player's fingerprints go to the others over the bridge's own control channel. A mismatch that persists
    gives a warning and a log line. Small to medium effort, low risk.
  - **(3) Mod-mismatch notice:** each player's set code and mod list goes in the Steam lobby. The notice is
    information only and never blocks anything. Small effort, no risk to play.
  - **(4) Resync:** research only (section 5). The game's join and host-migration code can't resync. The only
    workable path is narrow repairs through the game's own damage and death paths, made inside the proxy, plus
    "restart the stage" for anything else.

## 1. The sync model in the code

### 1.1 The message layer (CONFIRMED)

- **Send.** `82441518(type, data, len, dest)` writes a u16 header, `(type << 10) | len`, and then the payload. It sends
  through the session object (`[82613970()]+4`, vtable +100 = `826137E8` -> `82614870`).
  - `dest` with its low 16 bits 0xFFFF loops over every remote player (`82614870`: `clrlwi r11,dest,16` /
    `cmplwi r11,65535`). The game passes both -1 (`li r6,-1`) and 0xFFFF (types 0/1 at `82479998`, 3/9 at `8224DCE8`,
    10 at `822AD018`, 15 at `82355E58`).
  - Any other value is one player's small id.
  - Every send uses flags 3 (INFERRED reliable + sequential).
- **Receive.** `82441618(handler, type < 60, ctx)` registers a handler; the handlers get (sender id, data, len, ctx).
- Wrexxial turns each VDP datagram into one plain UDP datagram (`gamesock.cpp:678`). The bytes are the guest's own,
  unencrypted, and a lost datagram is simply lost there.

### 1.2 Message types

| Type | What it carries | Sent by / when | Label |
| --- | --- | --- | --- |
| 0 / 1 | Player record (1 = compressed with `825F20B8`); parsed by `82440108` into the sender's player. Holds the PA* records: PAMA state, PAAT, PADM damage, PASH spawn events, PAUI, PARC recovery | each player's machine, during play (`82479998`) | CONFIRMED |
| 2 | Equipment and abilities: 15 equipment words (item id in the high half, slot in the low), then a 50-byte block from the status object's ability part (vt+0x150; the 44 ability values as signed bytes). Sender `8245F528(player)`; the handler `8247D988` queues it and the stage task applies it (`82479998` -> `8245F690`: equip setter per slot, then the block, `8245B008`) | each player, everyone: at the start countdown (`8247BE48`) and when the menu book closes (`82417208`); the proxy also after a script's mid-stage grant / item / equip change (B-online-midstage-abilities, 2026-12-08) | layout CONFIRMED (2026-12-08 static) |
| 3 | Enemy damage: records of 7 bytes (u16 net id, f32 damage, hit-flag byte), up to 36 per message | the **attacker's** machine (`8224DCE8`, the enemy manager's send pass) | CONFIRMED |
| 9 | Enemy death: records of 10 bytes (net id, two killer handles), up to 25 | the machine where the enemy died (`8224DCE8`) | CONFIRMED |
| 4 | Stage start: u32 seed, chapter/difficulty byte, 16 bytes to gm+264. Applied once (gm+235 guard) | host: lobby Start (`824077B8`) or the stage task (`82479998`) | CONFIRMED |
| 5 | Lobby control: request/answer with a sub-opcode | clients ask, host answers | structure CONFIRMED; opcodes RUN |
| 6 | Start countdown: start = now + 1000 ms − RTT/2 | host (`8247BE48`) | CONFIRMED |
| 7, 8 | Small lobby/stage values (4 and 5 bytes) | `82479998`; `82420C18` | CONFIRMED; meaning RUN |
| 10 | Boss AI: action, time, packed positions, an RNG value (5-44 bytes). Exe bosses (9 classes, §1.6; e.g. Gergoth `8228E608`) and DLC/clone bosses through the stand-in | **host only** (`82441B00` host check) | CONFIRMED |
| 11 / 12 / 13 | Boss sub-objects (probably Dracula's forms, `8225D300`) | host only | CONFIRMED sender; owner INFERRED |
| 14 | Gimmick events (gimmick index, event code, args): switches, doors, elevators, probably chests and breakables | where the event happened; some callers host-gated (`82377978` -> `82377D00`) | CONFIRMED path; which gimmicks INFERRED |
| 15 | Enemy AI command of 12 exe classes (§1.6): u32 net id, time, packed point, action byte. Non-hosts skip their own decisions (frank's think `82316E80`) and take the host's (receiver vt+0x80 via `8224B838`). The 9 bosses use type 10 and the other 35 exe classes send nothing | **host only** | CONFIRMED |
| 16 | Enemy respawn list: slot reset to full HP | host (`82249EF8`, `822C6C00`) | INFERRED host |
| 17 | Menu choice (0..8) + is-host byte, e.g. after a clear or a game over | `825AD338` | CONFIRMED; use RUN |

### 1.3 Who owns what

| Thing | Owner | How the others get it | Label |
| --- | --- | --- | --- |
| Each player (position, action, HP, MP, its attacks) | that player's machine | snapshots (type 0/1), spawn events (PASH), damage and recovery records | CONFIRMED |
| Enemy AI decisions and positions | **every machine** runs every think (§1.6). Decisions are the host's only for 12 exe classes (type 15) and the bosses (type 10) | 12 classes: type 15 at decision points (no per-frame position). The other 35 exe classes: nothing; each machine's copy runs alone on shared, 0.5 s-late player positions | CONFIRMED (2026-12-05) |
| Enemy HP | **nobody**: each machine sums deltas | the attacker applies its hit locally (`8224E700` gate in `82246DF0`) and sends the same amount as type 3. Receivers add it to +576, and the enemy update `82241300` takes it off HP (+152) | CONFIRMED |
| Enemy death | the machine where HP hit 0 | type 9 calls the death (vt+92) on every machine, with no HP check | CONFIRMED |
| Bosses | host | type 10-13 | CONFIRMED |
| Gimmicks | where triggered / host | type 14 | INFERRED |
| Item drops, kill counts | every machine on its own | not sent; **drops differ between machines** | user, from play |
| Stage timer | each PC on its own | not sent | user, from play |
| Net ids of enemies | spawn order on each machine (`8225D300`) | not sent; assumed the same | INFERRED |

### 1.4 Joins, leaves, host migration

- **Leave:** a net callback (`8247D450`, at net+404) handles a player leaving and posts game event 278 (INFERRED).
- **Join mid-stage:** Wrexxial hides a started session only if the game set JoinInProgressDisabled
  (`sessions.cpp:262`). Whether the game sets that flag is RUN. Even if a join goes through, no message sends the
  stage state, so a late joiner would get player records and nothing else (INFERRED).
- **Host migration:** Wrexxial's `Migrate` (`sessions.cpp:422`) only swaps the host flag and address. On the game
  side, the session-error callback `82224450` looks like a disconnect dialog, so the game most likely ends the stage
  (INFERRED; RUN). The host makes the AI, boss, seed and start decisions, so a migrated session with no state handover
  could not go on correctly anyway.

### 1.5 Divergence detection in the game

None. There is no checksum, hash or frame counter in the handlers that were read (types 0-9 and 17). Types 10-16 carry
time values, but only for their own commands (CONFIRMED for the handlers read; types 10-16 weren't scanned for
checks).

### 1.6 Where enemy AI runs (2026-12-05, CONFIRMED by static reading; Opus)

Answers the behaviour spec's E.2 / v0.4 open item. Sources: the generated code and `work/re/default_image.bin`
(class table `0x821DDC40`, each class's factory to its vtable).

- **The think runs on every machine.** The base think wrapper, vt+0x1C `822417E0`, calls vt+0x70 every frame while
  +0x117 (active) is set and +0x220 (stoned) is clear, then the collision `82243EA8`. The base update, vt+0x14
  `82241300` (vt+0x74 the integrate `82241F10`, vt+0x6C the extras), and the manager `8224BB40` have no host test
  either. The manager also runs on every machine: it sends this machine's type 3/9 records (`8224DCE8`) and picks
  targets.
- **Shared, late inputs.** Online, the nearest-player pick (`8224BB40`) and the target write (`822438F0`, +96/+100)
  don't read the player objects. They read the session's per-member position history at session time − 0.5 s
  (`82440B70(out, member, time)`, clock `82440F20`, the 0.5 at `0x82103838`; history samples are packed u16 x/y). The
  local member goes through its own history too (the `82441B00` branch at `0x82440BC8`). So every machine's AI sees
  each player at the same moment. Offline, `82448730` reads the live position.
- **Which classes split host and guest** (each class's vtable slots and their callees, 4 deep, scanned for
  `8243F6D0` / `82441B00` / `82441F48` / `82441518`; vt+0x80 is the type-15 receiver, `825F4170` = `blr`):

| Group | Classes | Online |
| --- | --- | --- |
| Type 15 | YA_SK7, succ, imp, pros, maze, sakyu, final, dula00, frank, frdm, thdm, sedm | The think runs everywhere. Decision points run on the host only. The guest takes the host's action and point at the receiver (read for succ: `82359910` sets +0xF3A4 and the target +0xF4F8; the others by the same receiver and senders, INFERRED per class). No per-frame position write |
| Type 10 (bosses) | fafni, last, death, brau, puppet, x1dr00, x1dr01, DRA3, asyu | Host decides (§1.2 row 10) |
| None | LastBomb, evil, majo, fu_sg, spec00, disk00, snip0, fm68, ya_skl, zombi, axe_am, halfh, nirus, sf_bor, minoHD, matan0, grasha, sf_une, cyupa, ent, mum, syoku, honeb, boosk, oferia, wdrag, amala, armc02, eye, fu_he, harpy, medusa, buer, troop, mimi00 | No host test, no send. Each machine runs the whole AI on its own. Only HP deltas (3), deaths (9) and respawns (16) are shared. medusa's think and honeb's helper ask "online?" only |

  DLC enemies: every module's think runs everywhere (`82252E88` → s7). The module is told whether this machine hosts
  (`82254F80` → s86). The stand-in's vt+0x80 `82254720` forwards type 15 to the module's s83, and `82254750` sends
  what the module queues. Which modules use this is per module.
- **Drift.** The "None" group and Enemy Maker AI copies (they read +96/+100; online they seed their random numbers
  from the handle and the host's type-4 stage seed, or from the handle alone while that seed is not here,
  `AI_ENGINE_SHARED_RULES.md` §1) stay in step only as far as the frame times, start times and local events agree. No message corrects
  them. A death (type 9) still ends the enemy everywhere. Stock wanderers (halfh, fm68, eye) already drift this way.
- **Local-only enemy effects:** type 3's receiver (`8224B5F0`) adds the damage to +0x240 and ORs the hit-flag byte
  into +0x244, and nothing else. An enemy's **poison, curse and stone** are applied only on the attacker's machine
  (`BEHAVIOUR_API_SPEC.md` "Statuses inflicted"). Poison's HP ticks (in `822417E0`) come off there only, and stone
  (+0x220) freezes that machine's copy only, while the others keep acting. HP agrees again at the death. This is
  stock behaviour; `attack_rule` `add_elements` only makes it more common.
- **Enemy-switch groups** (`ENEMY_GATES.md` §2.1): fired by the host only. On a guest, the game's switch update
  `8238F0A8` branches past its fire (`8238F1D0..8238F1F8`), and the host's type-1 message 521 sets +260 there
  (`8238F398`). Deaths agree by type 9, so the host's count is right. The proxy's group gate on a guest only stops
  the nearest-enemy search. No double fire, nothing to fix.
- **Scripted `instead` enemies:** the script runs on every machine. A guest steers its copy to the host's position
  record (spec "Scripted enemies online"), paths included (`hod.enemy_path`). Unchanged.
- **Patrol paths:** they run on every machine, as `ENEMY_PATROL_PATHS.md` §6.1 explains.

### 1.7 Positions on the wire are u16 tenths of a pixel: the 6553.6 px limit (2026-12-12, CONFIRMED by static reading; Opus, B-online-wide-map-x-wrap)

Player report: on custom maps wider than ~410 tiles, other players' x wraps back to the left online, and projectile
enemies stop shooting past that mark.

- **The packer `8243F648(out, in)`** (a leaf): `out = ((int)(x * 10) & 0xFFFF) << 16 | ((int)(y * 10) & 0xFFFF)`
  (vector constant 10 at `0x821F89D0`, `fctidz`, `rlwimi r10,r11,16,0,15`). It wraps, it does not clamp. About 30
  call sites use it: the player record's own sender `8243F738`, boss (type 10) and enemy AI command (type 15) points,
  and others in recomp files 1-11.
- **Unpacking** is inlined at each receiver: `clrlwi ..,16` / `rlwinm ..,16,16,31`, `fcfid`, times **0.1**
  (`0x821037D8`). So any x or y of **6553.6 px or more (409.6 tiles of 16 px)** arrives as `x mod 6553.6`. Height is
  limited the same way as width.
- **The player record parser `82440108(member id, player, data)`** (called by the type 0/1 handlers `8247C840` /
  `8247C8C8`; the player comes from `8247BD18(ctx, member)`): record type byte 0 (PAMA) packs the position (packet
  +4/+8 after decoding) and a second pair (+56/+60, given to char vt+552); type 3 (PASH) packs the sender's position in
  its header (packet +12/+16, written to player +2260/+2264 by the replay). Type 1 decodes a signed pair (`extsh`,
  +4/+8, ±3276.7 px; meaning not traced). The decoded floats go to the queue (`824638F8`) and the replay `824626F0`.
- **The AI's position history:** the parser also calls `82441280(member, &{x, y}, time)` with the decoded (wrapped)
  pair, and the sender `8243F738` does the same for the local member. The ring that `82440B70(out, member, time)` reads
  holds packed u16 words (`82371960`, then the same 0.1 unpack). Online, every enemy's target pick (`8224BB40`,
  `822438F0`, §1.6) therefore sees a player past 6553.6 px at `x mod 6553.6`, on every machine, the local player
  included. Offline (`82448730`, live position) is not affected.
- **Effect:** remote players are drawn at the wrapped x (their own machine applies their hits at the true place, so
  only the look is wrong); enemies online aim at and chase wrapped positions; host-decided enemy and boss points
  (types 10 and 15) wrap on guests.
- **Fix route:** the bits are gone on the wire, so a proxy-route fix can only unwrap on receive (pick the period
  nearest a known true position) and, for jumps, send the period itself on a side channel.

#### 1.7.1 Every packed position on the wire, and where it lands (2026-12-12, CONFIRMED by static reading; Opus, B-online-wide-map-host-points)

`8243F648` has 27 callers in 21 senders. Each receiver unpacks inline (the `rlwinm ..,16,16,31` / `clrlwi ..,16`,
`fcfid`, x 0.1 pattern; none splits the word with `lhz`). Type-10/11/12/13/16 handlers are called through
`82613B68` as `handler(r3 sender, r4 payload, r5 len, r6 this)`. For type 15, `8224B838` calls vt+0x80
`(r3 obj, r4 sender, r5 payload, r6 len)`. The fix column is the proxy's "wide-maps" row (`features.h`
`wmap::kSites`, the replay and history hooks): after the function runs, each listed field it changed is unwrapped
against the object's own +88/+92 from before the call (a spawner: its box centre).

| Type | Object | Sender (bl return) -> payload | Decoded in (hook) | Lands at | Fix |
| --- | --- | --- | --- | --- | --- |
| 0/1 PAMA | remote player | `8243F738` (8243F84C) rec +4/+8 own position | replay `824626F0` | copy +2260/+2264 | unwrap vs copy / hint (7649aec8) |
| 0/1 PAMA | remote player | `8243F738` (8243FB68) rec +56/+60 = ctrl+548/+552, the magnet Shanoa holds; others (-1,-1), which arrives as 6552.6 | replay `824626F0` -> ctrl vt+552 | Shanoa's held magnet | unwrap vs the fixed rec +4/+8 |
| 0/1 PASH | remote player | `8243F738` (8243FF00) rec +12/+16 | replay | +2260/+2264 | unwrap (7649aec8) |
| 0/1 tail | every member | `82479998` (8247AB48): the local player's position history, one word per 64 ms or more, at the message tail | `82441158` -> deque; read by `82440B70` (23 callers: every enemy's online target pick) | out +0/+4 | post-hook 82440B70 (7649aec8) |
| 10 | asyu | `82261D20` (82261D74) +8 own | decoder `82260908` (r3) | obj +88/+92 (a snap) | site |
| 10 | brau | `82269360` (82269480, 822694B8) +12 own, +28 = obj+62764 (AI point) | decoder `82270958` (r3) | +62816, +62764 | site |
| 10 | fafni (Gergoth) | `82290B58` (82290D08), `82290F48` (82291040) +12 own | handler `8229C698` (r6) | +65892 | site |
| 10 | last (Menace) | `8229E548` (8229E6C8, 8229E760) +12 own (dropped by the receiver), +20 = obj+62484 | decoder `822AAA68` (r3) | +62484 | site |
| 10 | puppet | `822B8218` (822B8274, 822B82B8), `822B82E8` (822B839C), `822AF140` (822AF204), `822AEEA8` (822AF068; ignored) | handler `822B8958` (r6), by action | +64624, +64636, +64800, +64924 | site |
| 10 | death | `822BC028` (822BC1F0), `822BA9A0` (822BACD0), `822BB2A8` (822BB3A0), own | handler `822C5AC8` (r6) | [obj+64596] +24/+28 (the think eases +88/+92 to it) | site |
| 11 | Dracula form 1 (x1dr00) | `822796E0` (822797C0) up to 6 fire-pillar targets (players in his room) | handler `82279878` (r6) | +0xF434 + 8i | site |
| 12 | Dracula form 2 (x1dr01) | `82280340` (8228040C) own | handler `822804A0` (r6) | kind 1: +0xF460, and +0xF458 = it - own position; kind 3: +88/+92 via `82280728` | site (+ the difference again) |
| 13 | Dracula form 3 (DRA3) | `8228C970` (8228CA10 kind 4, ignored; 8228CA84 kind 1) own | handler `8228CAC0` (r6) | kind 1: x only, +0xF784, and +0xF77C = it - own | site (+ the difference again) |
| 15 | succ | `82359878` (823598C8) a child's spawn point near it; `82356AE0` (82357CE4) own | decoder `82359910` (r3) | +0xF4F8, +0xF500 | site |
| 15 | final | `823109B0` (82310A7C) a point record (waypoint, INFERRED) | decoder `8230EBE0` (r3) | +0xF434 | site |
| 15 | frank | `82317B68` (82317BD0), `82317C58` (82317CA4) own, or target (nibble 7) | decoder `823162D0` (r3) | +0xF454 or +0xF43C | site |
| 15 | dula00 (Dullahan) | `82309240` (82309308) a point record | decoder `82302000` (r3) | +0xF4E8 | site |
| 16 | enemy spawner | `82249EF8` (8224AB8C), `822C6C00` (822C707C): the respawn point the host drew in the spawn box | vt+0x4C `82249C80` / `822C7760` (from `8224B730`) | slot [[obj+240] + 4 idx] +12/+16; the child respawns there | site, vs the box centre |

- Not on the wire as packed words: type 14 (gimmick events: raw 32-bit args, events 517/527/534 carry raw f32; no
  gimmick calls the packer, and moving gimmicks send no positions at all), and the other 8 type-15 classes (YA_SK7,
  imp, pros, maze, sakyu, frdm, thdm, sedm: times, actions, member slots, random picks only).
- Inline-packed, signed: PAMA +12/+16 and PAAT +4/+8 (`extsh` x 0.1, ±3276.7). PAAT +4/+8 is used only for Axe Armor
  (ctrl vt+464; a vector or offset, not a position, INFERRED). Neither wraps with the stage size.
- **Fixed for the official DLC modules too (proxy route, late hub hooks: `hub.h` ModSpec / late_install, `features.h`
  wmap::module_load with `kModSites` / `kModSpecs`, triggered from the exe module-load wrappers 826565F0 / 826565A8;
  feature wide-maps part dlc-modules; game check C-online-wide-map-dlc-official, machine checks passed, user look
  verdicts pending; T-proxy-wide-maps-dlc-official).** The text below is why the exe hub alone missed them. Limit
  unchanged: the unwrap is right only within +-3276.8 px of the boss; the decide's ease flag comes from the wrapped
  point (harmless). Ryukotsuki official teleports to x 3724-4160, so his case only verifies the hook line.
  Before that fix, DLC bosses decode their type-10 points in their own module code (`dll_fcdeath`
  88392C98, `dll_fudokugan` 89192C68; the stand-in `822510C8` registers `822546D8` as type 10 or 15 for DLC and
  clone bosses), which the exe hub does not hook. `822546D8` only forwards: obj = [stand-in +0xF3D8], then its vt+332
  (s83) with (sender, payload, len); the points are unpacked later, in the module's own code (2026-12-12, Reserve 335,
  CONFIRMED by static reading of the Wrexxial generated code):
  - Grim Reaper (`dll_fcdeath`): his sickle record (+17712: +17716 its time, +17720 the spot packed inline, x in the high
    half) is queued (+17740) on every machine, the host's own draws too, and sent; the sickle fire 88392C98 unpacks the
    queued word and passes the spot as two floats in r4 (x the high word) to the shot request `88393018`. So his
    sickles wrap past the line on the host and offline as well, not only on guests. His hop command (sent by
    88392308: his own +164/+168 packed into +17720) is unpacked on a guest by his decide state 883923E8 as two
    halfwords (`lhz` +17720 / +17722, x 0.1) into +17768 / +17772, where his pause state 88392118 eases him and then puts
    him (found by game run 2026-12-12 15:55, GTC 9: the guest's clone stood 6553.6 px left of the host's and fell
    through the floor, never inside his room's edges to land). So exe-style "no `lhz`" does not hold for the modules.
  - Decapiclops (`dll_fudokugan`): his wait state 89192C68 unpacks a received move into +17896 (x) / +17900 (y), the
    target he eases to from +17904/+17908 (= +17640/+17644); his host's own move goes through his send 89193070 (called
    only from 89192C68), which packs the target into +17868 and unpacks it again (`lhz` +17868 / +17870) into the same
    fields, so his host's target wraps too.
    (+17896/+17900 is a sync point, not a flight target: the host's position when his move command arrives, eased to by
    state 7 (89192B88) once before each fly; the fly state 89192378 turns at +17772/+17776, wall probes from setup
    89191D20. Test level: without walls his room is the whole map and he flies out of it, 60 px/s; 2026-12-12 WD1.)
  - **Fixed for Enemy Maker clones** of these two (their module is built by the tools): the clone engine overrides
    `88393018` (the spot in r4), `883923E8` and `89192C68` (the target fields after the call) in the clone's own code
    (`enemyclone.WIDE_POINTS`, `hodai_engine.cpp` HODAI_WIDE_SPOT / HODAI_WIDE_MOVE, `hodai_game.h` wide_unwrap: the
    same rule as `widemap.h`, against the boss's own +164/+168). The official modules are covered by the proxy's late hooks.
    Limit (Opus max review, 2026-12-12): the nearest-period rule is right only within +-3276.8 px of the boss; the Reaper's
    random-point sickle branch (+17640) in a room wider than about 205 tiles can land one period off.
  - Same guest-only hop as the Reaper's (found by sweeps of all 42 official modules, 2026-12-12, Opus, static reading, not
    game-tested; the other modules pack no position; Dracula's far-spell target is whole pixels, wrapping only past 2048 cells):
    the host's send packs its own +164/+168 x10, a guest's decide state unpacks it (`lhz` x 0.1) into a target pair that
    the pause state moves him to: Phantom Bat (`dll_fcbigbat` 88A922B0 -> +17728), Queen Medusa (88B12088 -> +17712),
    Mummy Man (88B922F0 -> +17708), Hunchback (`dll_fcnomi` 888933D0 -> +17744), The Creature (`dll_fcfranc` 88A12350 ->
    +17704) and Ryukotsuki (`dll_ryukotsu` 8BF11800 writes his own +164/+168 on a guest). Enemy Maker clones of all six are
    fixed by `enemyclone.WIDE_POINTS` ("move"); the official modules are fixed by the late hub hooks (see above).
- Corrections to §1.2 and §2 R2: type-10 handlers sit in a map keyed by type (`82441618` inserts only when the type
  is not there yet; `82441690` removes it), and `82613B68` calls the ONE handler of the type. So only the first
  registered boss gets type-10 messages until it unregisters. x1dr01 registers type 12 and DRA3 type 13. Type 16 is
  the spawner's respawn point: the sender appends one entry per slot, and the receiver reads only the first (a vanilla
  bug, unrelated to wrapping).

## 2. Desync risks

| # | Risk | What goes wrong | Likelihood | Label |
| --- | --- | --- | --- | --- |
| R1 | **Different enemy lists** (a level, DLC, mod enemy or Enemy Maker clone that only some players have, or a clone at a different spot) | net ids shift, so type 3/9/15 hit the wrong enemy or none (unknown ids are dropped silently). Enemies die at random, or never die on one machine | High whenever the setups differ | INFERRED; RUN |
| R2 | **Clone and DLC bosses** | every type-10 message goes to every registered boss handler with no id check. A clone boss's own code (DLL s83) must filter them, or it reacts to another boss's commands | Medium (only stages with 2+ bosses, or base + clone) | CONFIRMED (no id check) |
| R3 | **Mods only some players have:** Charlotte's kick (`CHARLOTTE_KICK.md` §3), Shield Rod, Familiars, Nathan (`SHIELD_ROD_PORT.md` §8) | an unknown action id shows a wrong pose. A replicated cast is a no-op on unpatched machines, so the effects and hits are missing there, but the HP deltas still arrive | Certain for those mods | CONFIRMED (no-op event); visuals INFERRED |
| R4 | **Behaviour-engine mods** | local-only state, `hod.rand` (unsynced by design), timers. A mod that changes enemy HP or kills on one machine without going through the game's damage path won't send type 3/9 | Depends on the mod | CONFIRMED (spec §5.12); per mod RUN |
| R5 | **Message loss** | if flags 3 is not reliable, a lost type 3 makes the HP differ for good, and a lost type 9 leaves an enemy alive on one machine. If it is reliable, loss means lag spikes, and long loss means a disconnect | Unknown | INFERRED reliable; RUN |
| R6 | **The game's own 10-deep player queue** | `824638F8` drops a whole player packet when 10 are already waiting (a hitch, loading, alt-tab). Lost PASH events mean lost casts for mods that use the event channel | Low to medium | CONFIRMED |
| R7 | **Random-draw drift** | drops are rolled locally and **do differ** between machines. That is how HoD works, not something to protect against | Certain | user, from play |
| R8 | **Late join / host leaving** | no state transfer, so the stage ends or diverges | Rare | INFERRED; RUN |
| R9 | **Transport stalls** (Steam route setup, a relay change) | the bridge sends game packets with UnreliableNoDelay (`steamapi.py:26`). NoDelay **drops** a packet that can't go out at once, for example while a session is still being set up. With a reliable game library that costs a resend delay; without one it costs data | Medium at session start | CONFIRMED (flag); effect RUN |

## 3. Plan (1)-(3), following the user's decisions

The constraints for all of them:
- no exe or runtime change on disk;
- nothing that changes, loads or depends on Wrexxial's server (the Steam tunnel runs with `netplay_server = ""`);
- mod mismatches are information only, never a block.

### (1) Connection steadiness, through Steam (`steamtunnel.py`, `steamapi.py`)

| Step | What | Effort | Risk |
| --- | --- | --- | --- |
| 1a | **Bridge control channel.** Port 0 in the existing packet header (version 1, port, data) for the bridge's own messages, sent reliable (`_out` sends reliable only for the lobby port today, so this is a
small change). The game never sees them. Peers on an older bridge drop an unknown port already (`unpack`) | Small | Low |
| 1b | **Heartbeat** every 1 s on the control channel, carrying a sequence number and a send time. This keeps the Steam session and the SDR route warm (Steam closes idle Messages sessions after a while: Steamworks docs, not measured), and gives each peer's liveness, ping and loss | Small | Low |
| 1c | **Pre-warm** the sessions as soon as everyone is in the room, before "Start the game online", so the relay route is up before the game's first packet | Small | Low |
| 1d | **Send game packets with `UnreliableNoNagle` (1)** instead of `UnreliableNoDelay` (5), so Steam queues briefly instead of dropping (R9). A/B the lag in the two-PC test | Tiny | Low; needs the test |
| 1e | **Quality warnings** in the Online dialog's player table, from `GetSessionConnectionInfo` (ping, quality, state) and the heartbeat: "unstable" after more than 5% loss or 2 s without a heartbeat. Each one goes to the log too | Small | None |
| 1f | **Wrexxial's relay path:** nothing, as the user decided. The 45 s re-addressing (issue #28) can't happen in the tunnel, because the stand-in addresses are pinned. It stays an upstream matter for Wrexxial | — | — |

### (2) Desync detection: the opt-in "Check for desyncs" switch

**UI.** A checkbox in the Online dialog, "Check for desyncs (warns and logs; changes nothing in the game)", off by
default and remembered in the Mod Loader's settings. Each player chooses for themselves; checks run between the players
who turned it on. Warnings show in the dialog and as a short line in the Mod Loader log, with details in
`online_desync.log` in the Mod Loader's data folder.

**How it reads the game.** The Mod Loader already reads guest memory with `ReadProcessMemory` (`tools/dump_guest.py`,
`play_chapter.py`: guest address G is host `0x100000000 + G`, big-endian). Reading needs no proxy, no native code and
no hook. It touches nothing in the game, so the "never hook base-game AI" rule is kept. Twice a second it reads:

| Fingerprint part | Where (guest) | Label |
| --- | --- | --- |
| Enemy list | enemy manager `[0x8291D8F4]`, handle vector +20..+24; handle table `[0x8291D9F0]+172`, 16-byte entries (handle, object) | CONFIRMED (read by `8224DCE8`, `8224B5F0`) |
| Per enemy: net id, class, HP, pending damage, alive | object +552 (u16 id), vtable (class), +152 (HP f32), +576 (incoming damage), death state | id, HP, +576 CONFIRMED; the alive/death field RUN |
| Players | `[0x8291D968]+0x14` -> 6 handles | CONFIRMED (`ONLINE_COOP_LESSONS.md` §2) |
| Stage | chapter gm+4035, difficulty gm+4036, the type-4 seed | CONFIRMED offsets; the seed is kept at lobby +240 (lobby = [gm+19228]; +235 = 1 once applied; 82401E90, static read 2026-12-10) |
| Gimmicks | gimmick tree `[0x8291D8FC]`, count and a state byte per gimmick | pointer CONFIRMED; the state field RUN |

**What it compares,** sent as a small message on the control channel (1a) every 2 s, with the stage's time.
Machines aren't frame-locked, so it only reports mismatches that **persist**:

| Check | Fires when | Catches |
| --- | --- | --- |
| **Enemy roster at stage start** | the (net id, class) lists differ after loading. This is checked once, so it needs no tolerance | R1 and R2 right away, naming the first differing id and both classes |
| **Alive/dead** | an enemy is dead on one machine and alive on another for more than 5 s | R5 (lost type 9), R1 |
| **HP** | after both sides have had 3 s with no damage on that enemy (+576 = 0 and HP steady), the HP values differ by more than 1 | R5 (lost type 3), R4 |
| **Players** | the player count or slots differ for more than 5 s | R8, a half-dropped peer |
| **Stage** | the chapter, difficulty or seed differ | a broken start |

**Output.** A warning such as "Desync with Alex: enemy 23 (Skeleton) has 140 HP here, 95 there", plus a log line with
both fingerprints. At most one warning per enemy per minute. No change to the game. The log is also the evidence for
R5 (does the transport lose messages?) and R7.

**Effort.** Small to medium. About 300 lines of Python next to `steamtunnel.py` (reader, fingerprint, compare), the
dialog checkbox, and unit tests with recorded fingerprints. One static pass first, to pin down the RUN fields (the
death field and the gimmick state). **Risk:** low.
- A read can catch an object mid-update. Only persistent mismatches count, so a torn read gives no warning.
- An object can be freed during a read. That gives a failed read, which is skipped, never a crash: reads don't touch
  the game's memory.
- Cost: a few KB read twice a second.
- Needs the two-PC test from `STEAM_TUNNEL_SPEC.md` §6. A one-PC unit test with two recorded fingerprints covers the
  compare logic.

### (3) Mod-mismatch notice (information only)

- Each player writes their own lobby member data (`SetLobbyMemberData`): `set` = the set code, and `mods` = a short
  list of same-set game mods and chapter numbers. The Mod Loader already computes both (`/api/list/current`,
  `loader.js:1575`).
- The Online dialog shows a line per player who differs: "Alex has a different set: missing Shield Rod; chapter 33 is
  a different level. Effects may not show for both, and enemies may not match." It never blocks Host, Join or Start.
  It sits beside the existing version-mismatch note (`steamtunnel.py:702-708`).
- When detection (2) finds a roster mismatch at stage start, the warning points back at this notice when the sets
  differ.
- **Effort:** small. **Risk:** none to play. Member data is public to the room, which is already the case for the
  persona name.
- **Worth it:** yes, the user decided so. It's the cheapest protection, and R1/R3 are the biggest risks.

## 4. Resync: research only (user's decision: don't implement)

| Route | Verdict |
| --- | --- |
| The game's join path | No. No message carries world state (1.4). A rejoin restarts nothing and copies nothing |
| Host migration | No. Wrexxial swaps the host flag only, and the game most likely ends the stage (RUN) |
| Injecting game messages from the bridge | No. The game library's stream is most likely reliable and sequenced (1.1), so a forged packet would break its sequence and could drop the session |
| **Narrow repairs inside the proxy** (`dxgi.dll`, the HoD-proxy session's area) | Possible, through the game's own paths. **HP:** agree on the **lower** HP (damage can be lost but not invented) and add the difference to the enemy's own +576, so its update applies it as normal damage. **Dead on one machine, alive on another:** the machine where it died re-sends its type-9 record (`82441518(9, ...)`), so the others run their own death call. Bosses and AI commands: nothing to repair, because the host keeps sending them |
| "Restart the stage" | The only full resync. Everyone returns to the lobby and starts again, getting a new type-4 seed and the same net ids. The detector can suggest it, for example after a roster mismatch |

**Narrow repairs: effort medium, risk medium.**
- They need the detector's agreement first, so the detector comes first.
- They are proxy code (the proxy session owns it).
- They write into base-game enemies' damage field. Base-game enemies are never edited or hooked; this is a gameplay
  interaction through their normal damage path, which the rules allow. Still, the user should confirm it before any
  build.
- A repair based on a stale read could kill an enemy that is just respawning (type 16), so it must skip any enemy that
  respawned in the last few seconds.
- Not worth building until the detector's logs show that HP or death desyncs happen in real games.

## 5. Open (RUN, settled by the detector's logs or the two-PC test)

1. Is flags 3 really reliable? Settled by the detector: if HP never diverges under loss, yes.
2. Whether the game blocks a mid-stage join, and what happens when the host quits mid-stage.
3. ~~Stage timer and drops~~: settled by the user, both are per PC.
4. ~~The enemy death field and the gimmick state field~~: settled by a static pass (2026-12-07, generated code and
   `work/re/default_image.bin` via `tools/ppc.py`).
   - **Enemy dead byte = object +0x1D2 (u8; 0 alive, 1 dead)** [seen]. The base death, vt+0x5C `822404D8` (base
     vtable `821E1500`), runs only while +0x1D2 is 0: it calls vt+0x98, sets +0x1D2 = 1 and HP +0x98 = 0.0. The
     type-9 receiver `8224B478` (registered with type 3/15/16 in `8224DB18`) finds the enemy by +0x228 (net id) and
     calls vt+0x5C. The attacker's kill path in `82246DF0` (HP <= 0 and +0x1D2 == 0, store at `82247778`) and the
     update `82241300` (incoming +0x240 takes HP to <= 0, vt+0x5C at `822413E4`) set it locally too. Both respawns
     clear it to 0 (`8224AC90` in `82249EF8`, `822C71FC` in `822C6C00`). The manager `8224BB40` and the sender
     `8224D840` skip enemies with +0x1D2 set. Many class functions also read or write +0x1D2 (vt+0x5C overrides
     per class not checked), so read the byte, not a class's death routine.
   - **Gimmicks have no common state byte** [seen]. The type-14 receiver `82377D00` reads the gimmick world
     `[0x8291D8FC]`, takes the payload's first u32 as an index into its pointer vector +0x14..+0x18 (count =
     (+0x18 − +0x14) / 4) and tail-calls that gimmick's own **vt+0x74** with the event. State lives in per-class
     fields (example: vtable `821E7700`'s vt+0x74 `823A9B20` sets its byte +0x16C on event 13). The fingerprint can
     carry the count and each slot's vtable (class) cheaply; per-gimmick state needs a per-class field table, built
     only for the gimmicks a desync report names.
5. ~~Which exe boss class is which type-10 registrar~~: settled [seen]. Each is the constructor its class factory
   (class table `0x821DDC40`, name/factory pairs) calls after allocating, and each calls `82441618(handler, 10, this)`:

   | Registrar | Class | Factory | Handler | Note |
   | --- | --- | --- | --- | --- |
   | `8225D180` | `x1dr00` (Dracula controller) | `8225D2B0` | r7 − 0x2060 (hi not traced) | |
   | `8225F5E0` | `asyu` (Astarte) | `8225FAB0` | r10 + 0x1A80 (hi not traced) | |
   | `82268368` | `brau` | `82268C30` | `822707E0` | registers only when `[0x8291D95C]` is set |
   | `8229D490` | `last` | `8229DD60` | `822AAD78` | registers only when `[0x8291D95C]` is set |
   | `822AC0B8` | `puppet` (Puppet Master) | `822ACCC0` | `822B8958` | |
   | `822B9DC8` | `death` (Death) | `822BA248` | `822C5AC8` | |

   The other three type-10 classes (`fafni`, `x1dr01`, `DRA3`) register elsewhere (Gergoth `8228E608`, §1.2).
