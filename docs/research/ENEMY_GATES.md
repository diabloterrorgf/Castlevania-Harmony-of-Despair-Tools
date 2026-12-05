# Gimmicks that turn on when enemies are beaten (2026-12-04)

**Status 2026-12-04: built (Opus, the user asleep), offline-tested; game checks EG-1..EG-5 PASS (01:23, retry 02:24 KST)
(game-test-results.md; the hub decoder learned `bswap` and `cmp eax, imm32` for these hooks), EG-6
online owed (§5). Play writes `boss_rules.txt` since c4d75de (kinds.ENGINE_FILES).**
The user (2026-12-04): "Can we make a gimmick that enables when an enemy, miniboss or boss is defeated? Like a door
opening or a mirror turning on when the enemy associated with it is defeated, if not, add it to [Enhanced Level Editor
Features]."

## 1. What the game already has: `enemySwitch` (static reading of v0.6.0)

One enemy, one switch, no proxy needed. `enemySwitch` (class 821D7BF8, vtable 821E6118) is a trigger gimmick: what is
linked under it gets a trigger (521) or on/off (522) when "its" enemy dies.
- Parameter reader 8238F070: word 0 only (+232: 0 trigger, 1 on, 2 off; 3+ ignored); its spot at +236/+240.
- Update 8238F0A8: every ~1 s (timer +248, count +252) it asks 8224D840 for the **nearest live, active enemy in the
  room of its spot** (r4 = 1: same room) and keeps the handle at +256 (+244 = searched). After 10 tries with none it
  gives up with +256 = 0. Once searched, on the host (8243F6D0 / 82441B00 / 82441F48), a stale handle, the enemy's +23
  or +466 (dying) set clears +256; +256 = 0 sets +260 (fired) and clears +12 bit 0 (no more updates).
- Step 8238F288 (state +228): with +260 set it sends (8238F3C0) to every linked child (handles at +212..+216):
  mode 0 message 521, mode 1/2 message 522 with byte +20 = 1/0; then, online, message 521 (type 1) to the other
  players, whose handler 8238F398 sets +260/+261 there.
- Stock use: chapters 10 and 11 (18 placements, all mode 1 "send on", placed on a mini-boss behind `bossDoor`s).

So **one enemy → door** works in any editor level today: place an enemySwitch on the enemy (same room, closer to it
than any other enemy at the first search), set "When its enemy dies" to send on (bossDoor, shutterV/H; eraseWall
needs a trigger), and link the door under it (Link tool: the switch, then the door). Limits: one enemy (the nearest,
which may move before the first search or be the wrong one), a 10 s give-up, and a `warpMirror` ignores 522 (its
handler 823AF7D0 reacts to 521 only, which is the player's "use": no message turns a mirror on).

## 2. Design (copy the engine)

Two generic engine additions in the HoD proxy's existing kinds; the editor and loader write the data. Everything
that sends, syncs online and opens is the game's own code.

### 2.1 Enemy-switch groups (boss_rules kind, hub feature `boss-rules`)
- A placement's `"gates": [1-255, ...]` puts it in switch groups. `bossrules.project_rows` makes rows
  `{"kind": "gate", x, y, name, "gate": n, "layer"?}` (same placement identity, layers and "*" names as tag/need
  rows); `bossrules.text` writes `gate[:n|:h] <stage> <x> <y> <name> <n>` and starts the file "kinds 2".
- An enemySwitch with params word 1 = `0x4547xxxx` ("EG", group) is that group's switch. The game never reads word 1.
- Proxy (`bossrules.h`): the spawn hook records gate rows like need rows. Hook 8238F070 records the switch object and
  its group. Hook 8238F0A8, for a group switch not yet fired: rows of its group in the running stage (this
  difficulty); none → the game's update unchanged (the nearest enemy). Otherwise the game's update does not run while
  any row is unrecorded or not beaten (stale, +23, +466 or +467; a row stays beaten for the run, so a respawn doesn't
  undo it). When all are beaten: +244 = 1, +256 = 0, then the game's update: it fires on the host, its step sends to
  the children and tells the other players. Gate rows never count as tag/need rows (no effect on the intro or clear).
- `down` flags reset at a new run (the HUD before its intro, as the handles) and when a row is recorded in another run.

### 2.2 Switched mirrors (gimmick_tags kind, hub feature `gimmick-tags`)
- New activation `"switched"`; Enhanced Level Editor Features declares tag `SWON` (draw true, switched). A file with a
  switched row starts "kinds 2".
- Proxy (`hiddenwarp.h`): hook 823AF7D0: a SWON mirror takes 522 byte +20 as on/off and drops 521 while off. While
  off its draw is skipped and the player's mirror prompt (82461BF8, 0x10C) is not made. Each mirror object starts off
  at its parameter reader. Online: each machine's own switch fires (host, then the sync message), so each mirror turns
  on locally.
- Link a SWON mirror under a switch that sends **on**: an enemySwitch (mode 1, with or without a group), a lever, a
  light... "off" hides it again.

### 2.3 Versions and refusals
- Mark `hodgates 1` (`bossrules.h` kGatesMark, logged at boot) = gate rows and switched tags. `kinds.GATES_MARK`;
  the Mod Loader refuses a start whose boss_rules.txt or gimmick_tags.txt starts "kinds 2" without it.
- ELEF version 10 (SWON). Every start with ELEF writes gimmick_tags "kinds 2", so it needs the new proxy.
- A level with groups or a SWON mirror needs ELEF (`build_package`: `bossrules.uses_gates`, `HIDDEN_WARP_SWON`).

### 2.4 Editor
- enemySwitch: "Waits for": the nearest enemy (the game's) or group 1-20 (word 1). Its note counts the group.
- Enemy placement: "Opens switch groups" (numbers 1-255).
- warpMirror Behaviour: "off until switched on" (word 3 SWON); notes warn when nothing is linked above it or the
  parent sends a trigger.
- Level check: a group with enemies and no switch, a switch whose group has no enemies, a gated enemy placed only in
  solo or co-op (its group never fires in the other).

How to make "door opens when these enemies are beaten": place the enemies, type the same group in each one's "Opens
switch groups"; place an enemySwitch anywhere, "When its enemy dies" = send on, "Waits for" = that group; Link tool:
the switch, then the door (or a mirror with Behaviour "off until switched on"). Several doors can hang under one
switch; one enemy can be in several groups. The example level Group Switch Example
(examples/levels, made by examples/build_group_switch_example.py; the editor adds it to projects/ once) shows both:
a group door and a switched mirror.

## 3. Not covered
- Other gimmicks that ignore 522/521 (see the editor's TRIG_ACCEPTS) don't react, as with any switch.
- Enemies spawned later by spawners are not placements: they can't be in a group.

## 4. Tests (offline)
`tools/hodlib/test_bossrules.py` (gate rows, text, word 1, proxy parser/mark), `tools/modloader/test_kinds.py`
(SWON row, "kinds 2", refusal without the mark), editor suites `gates` and `hiddenwarp`.

## 5. Owed in game (runner; owed-game-tests.md)
- EG-1 boot: log `kinds: boss_rules on (... gate rows; hodgates 1)` and gimmick_tags on with 4 tags, no warnings for
  8238F070 / 8238F0A8 / 823AF7D0.
- EG-2 a group of 2 penned enemies + a bossDoor under a group switch (send on): the door stays shut after the first
  kill, opens after the second (log "enemy switch group N fires").
- EG-3 a SWON mirror under a group switch: not drawn and no prompt before; drawn and usable after the group is beaten.
- EG-4 a plain enemySwitch (no group) still fires for the nearest enemy (stock behaviour unchanged).
- EG-5 retry the stage: the door is shut again and the group waits again.
- EG-6 online (two players): the door opens for both.
