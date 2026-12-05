# How the game switches its music (music zones, 2026-12-02)

Static reading of Wrexxial v0.6.0 (Opus). **Corrected 2026-12-04**: the first game check (the untested-features
sweep) found the stage's music playing in **state 2**, and the first proxy, which switched only in state 5, never
switched. A second reading of the updater and the stage flow confirmed it (see "States" below); the proxy now switches
in state 2 once the stage's cue has begun. The game checks owed are at the end. Used by the
HoD proxy's `hod.music` / `hod.music_now` / `hod.stage` (`tools/hodproxy/features.h` `behaviour_game_music`,
spec: `behaviour_api/BEHAVIOUR_API_SPEC.md`, "Music: `hod.music`") and by the built-in game mod **Music zones**
(`tools/modloader/builtin/music-zones/music_zones.lua`, `tools/hodlib/musiczones.py`), which the Level Editor's
Music zones layer feeds.

## The music manager

`M = [0x8291D9D0]`, one per machine (each machine plays its own music).

| Offset | What |
|---|---|
| +4 | state (see "States"): 1 the stage's bank loading, 2 loaded and **the stage's own music** once begun, 3 fading the old cue out, 4 loading the new track's bank, 5 a switched track playing; 6-15 stop and the clear / game-over jingles |
| +36 | (byte) stop request: in state 5 the updater fades the cue out (6, then 15) |
| +12 / +16 | the track table: a vector of entries; entry +36 the cue name, +64 the bank name (MSVC `std::string`s) |
| +24 | a `std::map` from a cue name's key to a track index |
| +40 / +44 / +48 | the stage / boss / extra slots' track numbers (set by sub_82599E00 at the stage start from the stage's `bgm` / `bgm_boss`) |
| +52 | the slot being switched to |
| +68 | the playing cue's handle |
| +76 | the track playing (or being loaded) |

## Functions

- `sub_825992C0(char*)`: a cue name's key (FNV).
- `sub_82599228(key)`: the key's track index, -1 none. Every track in `bgmNN_def.dat` (stage music, boss music,
  music packs, a level's own imported music) is in the table, so any of them can be asked for by cue name.
- `sub_82599F08(slot)`: **the switch.** The slot is -1 (stage, +40), 0 (boss, +44) or 1 (extra, +48): the address is
  `M + (slot + 11) * 4`. It does nothing unless the state is 2 or 5. When that slot's track is the one at +76 it
  keeps playing (**the game's own "already playing" test**: nothing restarts). Otherwise it stores the slot at +52
  and fades the cue out (state 3). Bosses call it with 0 when their fight starts; Dracula's second form with 1.
- `sub_825994D0`: the per-frame update. After the fade it loads the new track's bank with `sub_825912B8`, which
  first unloads the music group's banks (`sub_82590788`): **only one music bank is in memory at a time**, so a
  zone's track takes no more sound memory than the stage's own music (a track too large for it is warned about in
  the editor, as for stage music).

## States

From `sub_825994D0`'s jump table (index = state - 1), the stage start `sub_82599E00`, the switch `sub_82599F08` and
the stage flow `sub_82479998` (2026-12-04; `tools/hodproxy/musicstate.h` holds the proxy's reading of it):

| State | Set by | What the updater does |
|---|---|---|
| 0 | `sub_82592B18` (manager cleared) | nothing (+80 = 0) |
| 1 | stage start: loads the stage track's bank, +76 = -1, +68 = -1 | waits for the bank, then +72 = 1, state 2 |
| 2 | the updater after 1 | **nothing.** At the intro's end the stage flow (`sub_82479998`, 0x8247A640) plays the stage's cue itself (+68 = its handle) and sets +76 = +40. **The state stays 2** while the stage's own music plays; +76 = -1 means the intro (no music yet) |
| 3 | the switch (states 2 and 5 only), when the slot's track is not +76: fades +68 | waits for the cue to end, loads the bank of the slot's (+52) track, +76 = that track, state 4 |
| 4 | the updater after 3 | waits for the bank, plays the cue (+68), state 5 |
| 5 | the updater after 4; or the switch when the slot's track already is +76 | nothing, unless +36 is set: fades the cue, state 6 |
| 6 | after 5 | waits for the cue, state 15 |
| 7 | the stage flow (stage clear / game over: fades +68) | waits, then loads a jingle bank (107-111 by +56), state 8 |
| 8, 9 | the updater | 8: plays the jingle (5733-5737), state 9; 9: waits for it, +64 = 1, state 15 |
| 11-13 | the updater (jingles by +60: banks 104/105, cues 5730/5731) | as 7-9 |
| 10, 14, 15 | | nothing (15: silent at the end) |

So a track a switch may replace is playing in state 5, and in state 2 once +76 >= 0. The switch itself acts in 2 and 5
(the bosses' switch at the fight's start relies on 2). Before the stage flow has started the stage's cue (2 with
+76 = -1) the proxy does not switch: the stage flow would then play the stage's cue on top of the zone's track.

## The stage list

`[0x8291D9C8]` +12 is the running stage's index (written by sub_82593438 at the stage start, -1 between stages)
into the list at +0xCC / +0xD0; an entry's name (`char*`) is at entry +0x10, e.g. `stage31_99`. `hod.stage()`
reads it, so the zones script knows which level's zones apply.

## What the proxy does (`hod.music(cue)`)

1. Key and track index from the cue name (the game's two functions). No track: `false`.
2. No track playing that a switch may replace (the intro: state 2 with +76 = -1; a jingle; a switch under way, 3 or
   4): `nil`, "not now"; the script asks again next update. Taken: state 5, and state 2 with +76 >= 0 (the stage's
   own music; until 2026-12-04 only 5 was taken, so no zone ever switched).
3. +76 already that track: `true`, nothing done (the game's own test, ahead of the call).
4. Otherwise it borrows the extra slot: saves +48, writes the track there and calls the switch with 1. Once the
   updater has left state 3 for 4 or later (it has taken the track) the stage's own +48 goes back
   (`behaviour_music_keep`, after each player update). Dracula's own +48 is therefore never lost. If the state is
   0-2 instead, the manager was cleared or a stage (re)started and wrote its own slots, so nothing is written back
   (until 2026-12-04, state 1 still got the old stage's value).

At most 4 calls per mod per frame. `hod.music_now()` answers the cue playing (2 once begun, 5), being loaded (4) or
faded to (3).

## How the zones use it

- A zone is a rectangle in stage pixels with a cue. A player is in it when **any part of its body box** is
  (`p.box_left` / `box_top` / `box_right` / `box_bottom`, 2026-12-05: the box below, in world pixels; before, only
  the feet counted, so a zone had to reach the feet's height). When one of **this machine's** players
  goes into a zone (from outside or from another zone), the script asks `hod.music(cue)` until the game takes it
  or says no such track.
- Standing in a zone does nothing more, so a boss track that started is never taken back. Walking into another
  zone during a boss fight does switch the boss track away (game-checked 2026-12-04): keep zones out of boss rooms.
  Walking out keeps the music. Where zones overlap, the one listed last counts.
- Online: each machine plays its own music; a zone acts only for the players of the machine they play on.

## Known limits

- **A boss starting during a switch.** The switch does nothing outside states 2 and 5. If a boss calls it while a
  zone's switch is in states 3 / 4 (measured in game: 0.03-0.1 s from 3 to 5), that boss's music call is lost, and a
  boss that calls it only once keeps the zone's track. The window is that short, so it needs a zone entered within a
  frame or two of the fight's start; level authors should keep zones away from boss rooms' doors. Not hit in game
  (check 3 below).
- **`p.y` is not the feet (fixed 2026-12-04).** `p.x` / `p.y` (object +0x8EC / +0x8F0) are the centre of the body
  box, which `sub_82448730` computes each frame as the position +0x8D4 / +0x8D8 plus the middle of the box: +2432
  left, +2436 top, +2440 right, +2444 bottom (floats, relative to the position, y down). Where the position sits
  differs per character, so neither it nor `p.y` is the feet for all. Read in game, standing on a floor at y 736:

  | character (play_chapter index) | position y | box top / bottom | `p.y` | position + bottom |
  |---|---|---|---|---|
  | Soma (0) | 736 | -40 / -1 | 715.5 | 735 |
  | Alucard (1) | 711 | -19 / 24 | 713.5 | 735 |
  | Jonathan (2) | 736 | -43 / -1 | 714.0 | 735 |

  So the proxy's new fields are `feet_x` = `p.x` and `feet_y` = position y + the box's bottom (+0x98C), and the zones
  script (version 2) tested them, falling back to `p.x` / `p.y` on an older proxy. **2026-12-05:** the proxy's
  `box_left` / `box_top` / `box_right` / `box_bottom` are that whole box (position + each edge), and the script
  (version 3) switches when any part of it is in a zone: a zone at the head, the chest or only reached by a jump
  works; on a proxy without them it falls back to the feet. (The re-run notes below said
  "Simon": play_chapter's character 0 is Soma.)

## Game checks owed

2026-12-04 sweep (level `zz_test_sw_music_zones` as stage31_99): stage music played but the manager stayed in state 2
(+76 = 0; stock stage00_00 the same), and with the state-5-only proxy no zone switched (checks 1, 2 and 4 FAIL).
Re-run with the fix the same night (dev proxy md5 362a0468, Simon, the same level): check 1 **PASS** (zone A: state
2 -> 3 -> 5, track 0 -> 3 BGM_1_B1 within 0.1 s of entering; zone C: 5 -> 3 -> 4 -> 5, track 39 BGM_DLC01_05; back
into B: track 3 again; the borrowed +48 back to the stage's 3 at state 4), check 2 **PASS** (A -> B -> A -> B with
the same track: no state change, nothing restarted), check 6 **PASS** (the build booted and loaded the mod). Check 4:
the thin zone D (y 720-740, the body drawn at y 736) did **not** switch, and a second launch read why: Simon
standing on the floor has `p.y` (object +0x8F0) **715.5** while his body is drawn at y 736 (body +328), so `p.y` is
20.5 px above the feet (x is the same, 300.0 both). A zone must reach above the feet to catch a standing player;
zones drawn over whole rooms are unaffected. Checks 3 and 5 are still owed.

Feet fix, 2026-12-04 (dev proxy md5 bb33218a, music-zones version 2, the same level, `--no-mnk` ViGEm pad): check 4
**PASS** for Soma, Alucard and Jonathan: the thin zone D switches 39 -> 0 (BGM_1_1) within 0.06 s of x 1803 each
time; zones A-C as before. (A first build with `feet_y` = the position alone passed for Soma and failed for Alucard,
whose position is 24 px above the floor: hence the box bottom.)

Body box, 2026-12-05 (music-zones version 3, proxy with `box_*`, `--no-mnk` ViGEm pad, Soma: box x -4..4, y
-40..-1): **PASS**. Zone HIGH (y 640-656, above the head): nothing while standing under it; a jump switched it
within 13-23 ms of the box top entering, with the feet never above y 660.9. Zone CHEST (y 688-704): switched on
the first frame the box's right edge reached it, the feet at 735. Walking back out kept the music.

Check 3, 2026-12-04 (level `zz_test_mz_boss` as stage31_99: the Puppet Master at x 1150, boss_room 3; zone E x
850-1000 BGM_DLC01_05, zone G inside the room x 1050-1110 BGM_1_1; Soma): the fight's own switch played the boss
track (track 3, BGM_1_B1) 11.4 s in, from state 2, with no zone entered; walking into E during the fight switched
3 -> 39 and into G 39 -> 0, each 3 -> 4 -> 5 with no hang. So zones never block the boss music at the fight's start
unless a zone switch is under way in that same 0.03-0.1 s, which this run (and the timing) didn't hit; and a zone
entered during the fight replaces the boss track by design of the script (it acts on entering). **PASS** for what
can be seen; the in-switch race itself is left as the known limit above.

1. Walk into a zone: the music fades and the zone's track plays.
2. Walk into a second zone with the same track, and back out and in: nothing restarts.
3. A boss whose fight starts right after a zone switch (see the limit above).
4. `p.y` at the feet or the centre (a thin zone at floor height).
5. Online, two machines: only the player who walked in hears the change.
6. Proxy boot check of the build with `behaviour_game_music`.
