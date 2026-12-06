# Behaviour API research facts (spec v0.3 section E, items 1-4)

Read-only research, 2026-11-25. No game runs. Sources are Wrexxial HarmonyRecomp v0.6.0's generated code
(`recomps/wrexxial/HarmonyRecomp/generated/default/harmonyrecomp_recomp.N.cpp`, cited as `recomp.N:line`; the PPC is in
the comments), our proxy (`tools/hodproxy/`), Nathan's module (`tools/nathanmodule/src/`), Dana's CVHDmods
(`work/cvhdmods_dl/x/CVHDmods-main/`, cited as `cvhd/...`) and our docs.
Labels: **CONFIRMED** = read in code or data (cited). **INFERRED** = follows from code or notes, but not read
directly (the reason is given). **RUN** = only a game run can settle it.

---

## Q1. Which thread each hooked function runs on

### What is known overall

- **Nobody has measured this.** No thread ID is logged for any hook. Our `logf` writes no thread ID. The runtime's
  log has `[tNNNN]` on every line, but no mod line in any `game*/logs/*.log` carries a hook's thread. The runtime
  logs only its own host threads ("XMA Decoder", "Audio Worker", "GPU Commands", "GPU VSync", "Kernel Dispatch"),
  not guest threads. CONFIRMED (searched all 9 log folders).
- **Our own comments disagree.** `hodproxy.cpp:1874-1875` says "the thinks all run on the one game thread" (base
  clones). `shieldrod.h:331` says "owners update on several game threads". That line was copied from Dana's
  `shield_rod.cpp:156`. Dana's notes say enemies register collision shapes "on several game threads"
  (`cvhd/core/core.json:15`, `core/README.md:29`, `hod_hooks.h:104`). They also say Dark Shield "emits 32 rocks
  together on worker threads" (`SHIELD_ROD_HANDOFF.md:916`) and that a familiar's `Landed` runs "on an enemy
  thread" (`alucard_familiar.cpp:379-380`). All of this is Dana's inference from crashes and timing. Nothing
  measured it. INFERRED at best.
- **The game does create guest threads.** CONFIRMED: `ExCreateThread` (import 0x82872DDC) is called only through
  `sub_826581D8` (`recomp.40:28221`). That is reached from `826563B8` (CreateThread-like). Its callers:
  - `82478928` and `82478AE8` (`recomp.22:11292, 11644`): entries 0x82227A78 and 0x82227B00. These call
    `825F2038`/`825F20B8`, and `825F20B8` is the decompressor that `8247C8C8` uses. So these are probably
    loader/decompression threads. INFERRED.
  - `8258FDB0`: audio, entry 0x82590930.
  - `82613D28`: the network library, entry 0x82614D60.
  - `8264E4C0` (`recomp.40:4481`): creates a pool of **6** threads in a loop (`li r11,6`), entry 0x8264DE60, which
    waits on `KeWaitForSingleObject`. Purpose unknown.
  - `825CC430`, `825DDBB8`, `82622ED8`, `826317C8`, `8267B2C8`, `82759110`.
  - So there **are** worker threads. Whether entity updates (enemy thinks, collision registration, collider
    phases) are dispatched to them is not shown. **RUN.**
- **The game guards shared state with its own critical sections.** CONFIRMED for the per-player inbound packet
  queue: `824638F8` pushes and `82463A68` drains under the CS at player+0xAD8 (`recomp.21:27637-27930`,
  RtlEnterCriticalSection 0x82872DFC). Our note says `82388720` enters a CS (obj+0xB0) before it walks the
  collision lists (`hubcore.h:13-16`). Native code expecting concurrent access fits multi-threading. INFERRED.

### Per hook

| Hook | Called from (direct callers in the exe) | Thread, as far as known | Label |
|---|---|---|---|
| 8244BF10 incoming damage | `8244B258`, `8244BB88`, `8244DF80`; also a player-class vtable slot (pointer 0x82202008, `cvhd/.../CATACOMBS_NOTES.md:133`) | Runs inside the hit resolution of whoever hit the player (enemy update or collider phase). Same thread as the enemy/collider code. | INFERRED; RUN |
| 82246DF0 enemy HP | 16 enemy functions in 0x82247978..0x82366CA8 (enemy code) | The enemy's hit handling, so the thread that runs enemy updates. Dana: an "enemy thread" (`alucard_familiar.cpp:380`). Our familiars handler uses `try_lock` so "an enemy thread never waits" (`familiars.h:1525`). | INFERRED; RUN |
| 824519C8 weapon ATK | `8244A450`, `82450FA8`, `824516B8`, `82451908`, `82465F20`, `82533878` (spell power) | Player code and spell power. Callers that build or resolve attacks may run in collider or enemy contexts. | INFERRED; RUN |
| 82452658 STR total | `8244A450`, `824519C8`, `82461F50` (the net packet builder) | The player update and the PAxx packet build. | INFERRED |
| 82451AA8 physical DEF | `82452198` only | Damage calculation, so same as 8244BF10. | INFERRED |
| 824526D0 INT total | `82461F50`, `82533878` (x2) | Packet build and spell power. | INFERRED |
| Arma Custos's recursive mutex | `cvhd/mods/glyphs/src/arma_custos.cpp:104`: "STR queries may arrive while a cast holds it" | This is **same-thread re-entry** (a cast's game call queries STR, which re-enters the 82452658 hook), not proof of another thread. Our port (`glyphs.h:865`) uses a plain SRW lock and makes no game call while holding it. | CONFIRMED (the comment's meaning, the port's design) |
| 8246C408 attack build (weapon flags) | `82469D18` (weapon collision query), `8246F5C0` (whip hit setup) | Player weapon code. **Not hooked in our port**: `nathan_dss_guest.h:168-174` reads the hit itself instead (X4). | CONFIRMED (not hooked); thread INFERRED player update |
| 8244E3C8 MP gain | `8244BF10`, `8244DF80`, `8245B100`, `8245BCA8` (heart pickup) | Called from incoming damage too, so it can run wherever 8244BF10 runs. Dana scoped it with a `thread_local` (`nathan.h:53`). | INFERRED; RUN |
| 8245D008 mastery | `82490CF0`, `8249A050`, `824D5D30`, `824DE2B8`, `82500640`, `8250DE78`, `82534B38` (shots and subweapons) | Shot and subweapon code, so possibly a collider or enemy-hit context. | INFERRED; RUN |
| 8246D8E8 subweapon cost | About 60 callers: menus (`823C90C0`, `823E4AB0`, `823FD200`), the player (`8245B100`, `8245E2B0`) and the spawn path (`8246C4B0`) | A generic item-table lookup, used by both menus and player updates. Not in our hub (Nathan's module refunds MP instead: `nathan_module.cpp:288`). | CONFIRMED (callers); thread INFERRED |
| 823C4C40 shape registration | More than 150 callers: enemy code 0x82245AF8..0x8258F8C0, player code `8244A450`, `82469D18`, collider submit `82484180` | Enemies and players both register. Dana says enemies do it on several threads. Our lock: `hubcore.h:22-58` (an RLock keyed on `GetCurrentThreadId`), order 90. | INFERRED (multi-threaded); RUN |
| 824823A0 / 824827F0 collider prepare / attack | Through the collider vtable. Our ports put hub thunks in each collider's vtable copy and never hook the shared methods (`shieldrod.h:51-53`, `familiars.h:61-62`). | Dana: the collider phases do not line up with enemy updates ("seen only when the threads happened to line up", `alucard_familiar.cpp:505-512`). | INFERRED; RUN |
| 8244CA98 spawn event | `82449240`, `8244CE88` (player code), `824626F0` (packet replay) | **Sender:** the local player's update. **Receiver:** `824626F0` called from `82463A68`, which drains the player's inbound queue. That drain is reached through a vtable (an entity update). The network thread only **pushes** (`824638F8` <- `82440108` <- `8247C840`/`8247C8C8`, the registered net callbacks). So replays do not run on the network thread. | CONFIRMED (push/drain split, CS); drain thread INFERRED |
| 8244FFF8 player update | `82446AD8` only (through a vtable) | The entity update thread. | INFERRED |
| 824476B8 owner draw | No direct caller (vtable) | The draw path. Nathan's port tags its draw scope with the drawing thread's ID (`nathan.h:944-963`), because draws and updates might differ. | INFERRED; RUN |

**What settles Q1 (RUN):** a hub "thread census". For each hooked guest address, record the first 4 distinct
`GetCurrentThreadId()` values and a count, and log them once at stage end. Run a stage with 6+ enemies, Dark Shield
(32 rocks), a familiar and the menu. This is a proxy change, so it belongs to the HoD-proxy session.

---

## Q3. The spawn-event channel (8244CA98, kind 11 / sub 1)

### What the native handler reads (CONFIRMED, `recomp.20:41843-42467`)

- Entry: r3 owner, r4 id, r5 kind, r6 sub, r7 slot, r8, r9, r10, f1. Three stack words are read at entry, before
  any branch: `lwz r25,380(r1)`, `r24,372(r1)`, `r20,364(r1)`, which are the caller's sp+0x6C, +0x64 and +0x5C.
- `cmpwi r5,11` / `addi r10,r6,-1; subfic; subfe; and`: when kind == 11 **and** sub == 1, `beq 0x8244CDA4` skips the
  whole spawn block. That block is `8246C4B0` (spawn), the slot table, `82453960(r20)`, and the slot 1-4 stores to
  owner+0xA40..+0xA50. **Nothing is read from id, slot, r8, r9, r10, f1 or the stack bytes except to copy them.**
- At `8244CDA4` it checks `owner+0x930 == 1` (local) and `8243F6D0()` (net game). Only then does it build a 20-byte
  record on its stack and append it to the PASH vector at owner+0x9F4 (begin +0x9F8, end +0x9FC; it grows through
  `824543A0`).
- It also writes **owner+0xAAC = 3** (`stw r11,2732(r31)`) on every queued event. Meaning unknown; probably a
  "send soon" flag or timer. This is the only native side effect.
- Record layout (offset: field): +0 id (sth, u16); +2 r9 (u16); +4 r10 (u16); +6 kind (u8); +7 sub (u8); +8 r7
  (u8); +9 r8 (u8); +0xC f1 (stfs, f32); +0x10, +0x11, +0x12 the three stack words' low bytes.
  **Bytes +0xA, +0xB and +0x13 are never written** (stack garbage).

### Wire format (CONFIRMED)

- The builder is `82461F50` type 3 (`recomp.21:23828`, lines ~81-150 of the function). The count goes into a 5-bit
  field (`rlwimi r11,r10,24,3,7`). It copies that many 20-byte records, then **clears the whole queue**
  (end = begin). The header also carries the player's position (+0xC/+0x10) and two facing/state bits.
- The deserializer is `82440108` case 3 (`recomp.20:11339+`, `loc_824401F8`). It reads the 5-bit count and the
  position as two u16 times a scale. Then it **memcpy's each 20-byte record raw** (`li r5,20; bl 0x827567d0`).
  Records are not field-serialized. (Dana's "deserializes field by field" note, `SHIELD_ROD_HANDOFF.md:133`, holds
  for the other PA* packets, not for PASH records.)
- Replay is `824626F0` tag index 3 (`recomp.21:24945`, `loc_82462914`). For each record, in order, it reloads the
  fields (`lhz`, or `lbz` with `extsb` for sub, and `lfs` f1) and the three stack bytes into its own frame
  (sp+92/100/108). Then it calls `8244CA98` on **the player object the packet was queued on**. On that copy +0x930
  is not 1, so the event is not queued again.

### Answers

| Question | Answer | Label |
|---|---|---|
| Fields the native code reads for kind 11 / sub 1 | Only r3 (owner+0x930 and the PASH vector), r5 and r6 (to take the branch), and the 3 stack words (loaded at entry). It reads nothing else. id, r7, r8, r9, r10 and f1 are only copied into the record. | CONFIRMED |
| Payload capacity | Carried bits: id 16 + r9 16 + r10 16 + r7 8 + r8 8 + f1 32 + 3 stack bytes 24 = **120 bits** per event. Today's ports spend 32 of them on the r9/r10 tag, leaving **88 bits** free. Integers: the 16-bit fields are zero-extended (`lhz`), and r7, r8 and the stack bytes are u8. | CONFIRMED (layout) |
| Caveat on f1 | It goes through `stfs`/`lfs` twice (sender, then replay). A host-side double-to-single conversion quiets signalling NaNs and may flush denormals. Use only normal finite floats, for example an integer below 2^24 stored as a float, or leave f1 at 0. | INFERRED (x86 float semantics) |
| Bytes +0xA/+0xB/+0x13 | Garbage. Not usable. | CONFIRMED |
| Reserved "item" value | Any u16, including 0xFFFF, is safe **for native code**: the id is never used on either side for kind 11 / sub 1. The real constraint is the other handlers on the chain. Shield Rod, Familiars and Nathan match id plus the r9/r10 tag (`familiars.h:1556-1560`; `nathan_dss_guest.h:113-115`, tag "NA"/"TH"). A new channel needs its own r9/r10 tag. | CONFIRMED |
| Lossy? | **Yes, by design in three places.** (1) Sender: a 5-bit count and a full clear per packet. 32 events queued between two sends means **all 32 are lost** (count 0), and 33 means only 1 is sent. (2) Receiver: `824638F8` **drops a whole packet when that player's inbound queue already holds 10** (`cmplwi r11,10; bge` -> return; applies to every PA* packet). (3) Transport: game traffic is UDP (VDP over UDP, `src/netplay/gamesock.cpp:1, 678`), and oversize datagrams are dropped (`gamesock.cpp:339, 373`). Whether the game's net library (0x8261xxxx) retransmits is not known. How often PASH is sent is not verified. | CONFIRMED (1, 2); transport reliability RUN |
| Reordered? | Within one packet the replay keeps record order (an increasing loop). Across packets the order depends on the transport (UDP) and the 10-deep queue, which is FIFO (begin to end). Nathan already resends state every 2 s and ignores repeats (`nathan_module.cpp:36-49`), so it assumes loss. | CONFIRMED within a packet; across packets RUN |
| Owner forgeable? | **The record has no owner field.** The receiver applies it to the player object the packet was routed to. `8247C840`/`8247C8C8` (registered by `82479998` through `82441618` as message types 0/1) look the player up with `8247BD18(manager, byte)`. That scans the net-entry list for entry+4 == byte, the network player index. The byte arrives as r3 from the session library's callback (`82613B68`, registered in `824417D0`). So a peer cannot name another owner inside a PASH record. Whether that byte is the transport's sender identity or a header byte the sending peer writes was not traced: it is inside the 0x8261 net library and Wrexxial's netplay layer. | CONFIRMED (no owner in the record; lookup by index byte); sender binding INFERRED; needs more static work or a 3-machine test |

---

## Q4. Fields

| Field | Answer | Label |
|---|---|---|
| Element bits (attack mask, enemy side) | `82240538` (stats-row setter, `recomp.1:9475-10109`) sets object+0xDC bit 0x20 << i for each positive row s16 at +0x30 + 2i, giving 0x20, 0x40, 0x80, 0x100, 0x200, 0x400, 0x800, 0x1000. The row's order is slash, strike, pierce, fire, ice, **lightning, holy, dark**, poison, curse, stone (`docs/research/ENEMY_DLLS.md:181`; `hodlib/customenemies.py:320-321`; the order was settled from the data: zombie weak to fire and holy, axe armour -100 lightning). So **0x400 = lightning, 0x800 = holy, 0x1000 = dark**, matching Dana's `ONLINE_COOP_LESSONS.md:85` and `CATACOMBS_NOTES.md:134`. The "0x400 = stone" and "0x1000 = lightning" readings are wrong for the attack/element mask. | Bit mapping CONFIRMED (code); names INFERRED-strong (from data, no game string found: the xex is compressed) |
| Status bits (player side) | `8244BF10` tests a mask word (sp+104, filled by a callee) for bit 0x4000 (calls `8244DCA0(owner, 0)` poison), 0x2000 (status 1, curse) and 0x8000 (status 2, stone) (`recomp.20:40074+`, `rlwinm. r11,r30,0,17,17 / 18,18 / 16,16`). Dana's "Jupiter + Cockatrice clears 0x8000 to block stone" fits. The familiars' "poison 0x400, curse 0x200, stone 0x800" (`alucard_familiar.cpp:1328`) is a different field (the status flags), not the attack mask. | CONFIRMED (bits); the source of sp+104 INFERRED |
| Max MP | **stats+20 + stats+32** (stats = player+88). The Alucard module's getter `83017768` (`generated/dllalucard/harmonyrecomp_recomp.0.cpp`) is `lfs f0,32(r11); lfs f13,20(r11); fadds`, next to the max-HP getter `83017738` (+28 + +16). The MP setter `83016720` (line 15831) clamps f1 to +20 + +32 and stores to stats+8. So the block reads: +4 HP, +8 MP, +16/+28 max HP base/bonus, +20/+32 max MP base/bonus, +0x2C MP regen (Dana `nathan_dss.cpp:139`). Seen in Alucard's DLL. The other characters' DLLs are expected to share the base class. | CONFIRMED (Alucard); other characters INFERRED |
| Enemy clone +0x229 (553) | **Gravity on (u8).** `ENEMY_AI.md:570` (marked seen): DLL vtable +0x28C (652) stores +553, mirrored to exe+285, and `82243EA8` adds gravity to vy only when exe+285 is set. Verified here: `recomp.1` `sub_82243EA8` has `lbz r11,285(r29); cmplwi; beq` before the vy integration (lfs +232 times dt into +288). The zombie sets it to 1 in Init and to 0 on death. The Bat's death clears it too. Dana's and our CotM comment "collision goes off at once (+0x229)" (`pworm_module.cpp:238`) misnames it: clearing it stops gravity, it does not turn collision off. Collision off is +689 (`ENEMY_AI.md:48`). | CONFIRMED |

---

## Q2. Where enemies run online, and who decides a client's hit

| Question | Answer | Label |
|---|---|---|
| Do enemies run on every machine? | Enemy hit handling runs on every machine. `82246DF0` itself branches on `8243F6D0()` (net game) and on `8224E700(attacker handle)` (is the attack's owner local?) (`recomp.1:25780+`; two calls to 8224E700). Remote players' attack rectangles collide on every machine and show hits and numbers (`ONLINE_COOP_LESSONS.md:19-29`). That only works if each machine has the enemies. The six packet tags found (PAMA, PAAT, PADM, PASH, PAUI, PARC, table 0x82903C40) are all player records. No enemy-sync tag has been looked for. Whether enemy AI thinks run everywhere, or only on the host with corrections, is not settled. | INFERRED (every machine); RUN |
| Where is a client's hit on an enemy decided? | On the **attacker's machine**. In a net game, `82246DF0` takes HP off (+152) only when `8224E700` says the attack's owner is local. For a remote attacker it only adds the damage to enemy+556 (a damage accumulator, probably for display). How the attacker's HP change reaches the other machines (an enemy packet, or each machine's own copy) was not found. | CONFIRMED (the 8224E700 gate on HP); the HP-sync path RUN |

---

## Follow-ups worth doing (not done here)

1. The thread census (Q1), as a proxy feature, by the HoD-proxy session.
2. Trace the `82613B68` callback's r3 back into the net library to settle whether a peer can forge the routing
   byte (Q3).
3. Find how often PASH is sent (who calls `82461F50` type 3) and whether the net library retransmits.
4. Look for enemy-state packets beyond the six PA* tags (Q2).

---

## Game run 2026-11-25, 18:54-19:2x KST (the user: "test now"): thread census + captures (HoD proxy session)

**Setup.**
- Copy recomps\wrexxial\game_release. Dev proxy with -DHOD_THREAD_CENSUS=1 (features.h `census`: a pass-through at order 1 on each listed function; it logs every distinct calling thread, up to 4 per function, next to the hub's boot thread).
- HOD_FEATURES = census, nathan-dss, card-icon (collision-guard implied); the kit loader's redirect table and feature data.
- Nathan in the Catacombs test chapter (stage09_99). He walked, whipped, used DSS (Apollo + Salamander, Pluto, Uranus), threw sub-weapons, hit the worm and was hit by the Skeleton Bomber (HP 300 → 278).
- The whole hub booted: `features: on (census: 16 hooks, collision-guard: 3 hooks, nathan-dss: 22 hooks, card-icon: 6 hooks; 36 hooked functions ...)`.
- Logs: work\release_tests\census_run1.log (54 census lines) and census_run2.log.

### 1. Threads: CONFIRMED in game. There is no single "game thread"

Every listed function ran on at least 4 distinct host threads; the census stops at 4, so there may be more. None was the hub's boot thread (the module-registration thread). The same 4 threads showed up for nearly everything: 47940, 45604, 34120, 36388 (plus 30884 for the first sub-weapon-cost calls at load).

| function | distinct threads seen (cap 4) | first calls |
| --- | --- | --- |
| 8244FFF8 player update | 4 (47940, 45604, 34120, 36388) | all 4 within its first 8 calls: it rotates |
| 823C4C40 shape register / 823C5098 collision lists | 4 each, the same 4 | in step with the player update |
| 8244BF10 incoming damage / 82451AA8 physical DEF | 4 each | from the first hits taken |
| 824519C8 / 82452658 (stat getter, attack/STR) / 8246C408 attack build | 4 each | |
| 82246DF0 enemy HP | ≥1 seen (47940) | only a few hits landed |
| 8244CA98 spawn event | 3 (47940, 36388, 45604) | |
| 824823A0 collider prepare / 824827F0 collider attack | 4 each | |
| 824476B8 owner draw | 4 | draws on the same worker threads, not a separate render thread |
| 8246D8E8 sub-weapon cost | 4 (30884, 45604, 47940, 34120) | 30884 during loading |
| 8244E3C8 MP gain, 8245D008 mastery | not called in this run | no heart was picked up and no mastery was awarded |

**What the census can't tell:** whether these calls overlap in time (a job system running entity updates in parallel) or rotate one at a time across a pool. That needs a concurrency probe (an in-flight counter per function, logging its maximum).

**Consequences for the API and for our code (follow-ups, not fixed):**
- A behaviour API must assume any hook can run on any of several worker threads.
- Per-entity state needs locking, or ownership by entity, not by thread.
- **Nathan's scopes:** nathan.h's draw/select/weapon scope records (g_draw, g_select, g_weapon: one global each, tagged with a thread id) are correct only if each scope opens and closes on one thread. Two players' updates or draws on different threads at the same time would overwrite each other's record. The likely result is a skipped or wrong DSS draw that frame, not a crash.
- **Base clones:** hodproxy.cpp's readability cache (BcxOkCache, a plain static; its comment says "the thinks all run on the one game thread") is shared by enemy thinks on different threads. If thinks run concurrently, one could trust a range another thread checked. Base clones have shipped since 0.2.0 with no crash reported, which hints at rotation rather than overlap, but that's unproven.
- **Locks:** Dana's and our locks (the collision lock, Shield Rod's and Familiars' state locks) were right to exist.

### 3. Spawn event

Seen on 3 worker threads in one run (not just one), so replays are drained on the entity-update threads. The rest of question 3 is unchanged; it needs two machines.

### 2. Online enemy AI: can't be told from one machine

With one player every machine is the host. What this run does show: enemy HP changes (82246DF0) and incoming damage run on the same worker pool as the player update. Telling host-only AI from everywhere-AI needs two machines, or a trace of the enemy-state packets.

### Captures (the user's earlier findings)

- **Uranus summons (68eb579): CONFIRMED whole.** Uranus with Serpent (blue dragon), Unicorn and Thunderbird all showed their full creature, lower body and tail included, with no flat cut edges. Frames: work\release_tests\uranus_*.png, thunder_*.png (Unicorn), tbird_*.png (Thunderbird); enlargements *_zoom_*.png.
- **Skeleton Bomber (731e6aa): CONFIRMED on the floor**, once the level was installed again: bomber2_zoom_03.png shows its feet on the floor line, level with Nathan's.
  - On first launch the level still had the 00:20 art (p_SBomb.opd md5 05498ed6). A level copies its mod enemies' sprites at install, so after a mod's art changes, its levels need installing again.
  - That is worth a loader note: the plan session's area. It could re-install levels whose mod art changed.

## Martial arts: how the game checks and pays MP (moved 2026-12-06 from the retired NATHAN_KNOWN_BUGS_ANALYSIS.md)

Read from the generated code (Simon's module `dllTest12`, image base 0x836C0000, as Nathan's template; the exe's
`harmonyrecomp_recomp.20.cpp`), 2026-11-30. `hod.cast_skill{kind = "martial_art"}` relies on this: the game checks
and takes the cost itself, so a script or module must not pay it again (that double payment was the compiled
Nathan's Tackle bug, fixed in 74b54311).

1. **Matcher** `82449A40` (exe, called from the actor update `82446AD8`) matches the input and asks player vtable
   entry 268 (0x430) what the command is. For type 10 (martial art) it reads the cost, the u16 at +34 of the row
   pointer from `8246E8E8` (that pointer is the row start + 4, so the field is row +0x26), then calls entry 89
   (0x164) with the cost in f1.
2. **Entry 89** `836D4360` stores the request: +352 = 1 (the request flag, cleared every frame by entry 4,
   `836D2200`), +356 = the state (37), +364 = the row, +376 (0x178) = the cost. While +356 is non-zero it ignores
   new requests.
3. **Command starter** `836DD610`, called by the neutral states' updates inside the player update `836D1FC8`. It
   needs the request flag, +556 == 1, +596, and MP (entry 36, 0x90 = `836D26E8`, stats+8) >= the cost. When all
   hold, it ends the current state (state vtable +0x10), queues state 37 (entry 86, 0x158 = +580), copies +356 to
   +360, **pays the cost** (entry 37, 0x94 = `836D2778`, adds -cost to stats+8, clamped) and returns 1. Otherwise
   it returns 0 and pays nothing.
4. **The next player update** (`836D1FC8`, 836D2054..20CC) applies +580 through set-state `836D46B0`, which resets
   the state timer +0x238, then calls the new state's enter (state 37's vtable `836C2DB0` [0] = `836D16C8`) and its
   update (`836D17A8`).

The starter's payment happens inside the native player update, so a hook that watches MP drops in that update
(as the compiled Nathan's sub-weapon throw detection did) sees it as an ordinary MP drop.
