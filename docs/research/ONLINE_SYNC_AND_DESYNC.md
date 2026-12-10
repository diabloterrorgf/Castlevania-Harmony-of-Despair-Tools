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
  - `dest = -1` loops over every remote player.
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
