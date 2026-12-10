# Puppet Master (`puppet`): what he needs from a stage (2026-12-10)

Static read of the exe image (`tools/ppc.py`) and the recompiled C (`external/Harmony-of-Despair/generated/default`);
no game run. **[code]** = read in code, **[data]** = the stock stage files, **[game]** = seen in game, **[inferred]** =
deduced, not seen. Earlier notes: `RE_185_PUPPET_INTRO.md` (coordinator-25 side notes: the wake and the entrance) and
`boss-re-others.md`. Level Editor: `BOSS_NEEDS.puppet`, `bossStageNotes`, `checkLevel` (suite `tests/puppetmaster.js`).
Copies made in the Enemy Maker are data only (HP, boss byte), so they run all of this as the stock one does.

## Object

- Factory `822ACCC0`, ctor `822AC0B8`, vtable `821E29E0`: +16 `822AD018` own update (fight start), +28 `822AE278`
  think, +48 `822AEEA8` damage, +64 `822AE5E8` messages, +104 `822ACE58` activation, +112 `822ADEE8` state dispatcher
  (state `+0xF3A8`, setstate `822AFBD8`; the chooser `822AF728` runs while the state's done byte `+0xF3B8` is set).
- States: 0 asleep, 4 entrance `822AFF70`, 3 idle `822B1428`, 6 his other attack `822B2E90` (VX_PAPET_ETC1; up to 5
  objects, handles in the list at `+0xF684`, not traced), 7 iron-maiden attack `822B3218` (VX_PAPET_ATK3/ATK4; a doll
  of his goes into the maiden), 5 fly to an iron maiden
  `822B1540`, 8 defeat `822B48A0` (SE_BS_PUPPET_CRACK/OUT), 9 win `822B5188` (VX_PAPET_WIN). No fixed world
  coordinates (`BOSS_STAGE_DEPENDENCIES.md` §6). No floor or wall probe for his own moves.

## Wake, entrance and fight start

- **Self-wake** [code, RE 185]: the think sets `+279` the first frame the camera zoom is 1.0 (no player or room test),
  then state 0 → 4.
- **Entrance** (state 4) [code]: he is moved into the local camera's view and scaled up (the face close-up), with
  `+0xF3D8` set; at its end (`822B1268..822B1284`) his position goes back to `+0xF3CC/+0xF3D0`, which activation
  `822ACE58` saved from his placed position. So the close-up plays at the stage start in the player's view wherever he
  stands, and he then fights from his placed spot [game: MB-8b, close-up at 6.9-13.9 s with the player 1660 px away]. A
  secret boss (boss rules: Must be beaten, no Target tag) is held until a player reaches his area [game:
  C-proxy-secret-boss-wake PASS].
- **Fight start** [code]: vt+16, while `+0xF664` is 0 and the entrance is over, compares the room (`823C3150`) at his
  `+0x58/+0x5C` (as integers) with the room at each player's point; on a match: boss music `82599F08(0)`,
  `82224210(5, 0)`, `+0xF664 = 1`. Until then the damage handler refuses hits (sets `+0xC/+0xD` of the hit record and
  returns). A Puppet Master whose own point is in no room, or in a room no player reaches, can't be hurt: the stage
  can't be cleared [inferred from code].

## Attacks and iron maidens

- **Attack timer** [code]: with `+0xF664` and the ready byte `+0xF665` (set at the end of states 4, 6 and 7),
  `+0xF668` counts up to `+0xF66C`, then a roll: rand(0, 100) < 40 → state 6, else the iron-maiden attack
  (`+0xF670 = 7`); while state 6's objects live (`+0xF67C`, recounted by `822B7EC8`) always the iron maiden. The next
  wait: rand(1, 2) s (0.5 s with `82223348()`+0xFC4 set), +1 s offline.
- **Iron maidens report to the boss slot** [code]: every ironMaiden in its idle state 2 posts message 518 (0x206) each
  frame to the enemy in the boss slot (`[0x8291D8F4]+652`) when that enemy's `+0x17` (dead) is 0, with its own handle
  and point (`823944B8`, `82394B68..82394C78`). No room, distance or kind test. His vt+64 keeps `{handle, x, y}` in the
  list `+0xF6EC`; his think clears it after each frame (`822AE4D8` → `822B80C8`). **So only the stage's boss gets iron
  maidens**: a mini-boss copy (`+0xEC` 0, no slot) or a second Puppet Master gets none.
- **The pick** `822B5A28` [code]: skips the current one and any with a PushBox within 22 px (`82395468`: a gimmick
  whose name hashes to "PushBox" at the maiden's x - 22, x, x + 22 at its y); list A = Boss uses it on (`+0xF4` = w1 !=
  0, set by `82394090`), list B = off. With `+0xF594` (a u8, set to 1 once HP / max HP ≤ 0.75, in the chooser `822AF728`; the pick reads it with `lbzx`) [code] and B not empty: a
  random one from B; else a random one from A; else none.
- **The iron-maiden path** of the chooser [code]: with a valid, unblocked current maiden used fewer than 3 times
  (`+0xF710`), `822B5D48` returns -1 while he still moves toward his fly point `+0xF598`, else the nearest of his 4
  dolls (four u32 object pointers at `+0xF3FC`, `+0xF400`, `+0xF404`, `+0xF408` [code]; a doll's point is f32 x / y at entry 0 + 8 / + 0xC of the vector whose begin pointer is at doll +4 (`822B9780(doll, 0)`), an offset from him that `824D3CB8` adds to his `+0x58/+0x5C` [code]; not doll `+0x10/+0x14`) that is 20-110 px from the maiden's point; 0-3 → state
  7. Otherwise it picks again: `+0xF6FC` = the handle, `+0xF598` = the maiden's point 80 px toward his side.
- **He does not move above 3/4 health** [code]: his position is written only by the entrance, state 5 and the online
  sync `822B8440`. State 5 runs only below 3/4 health, once per newly picked maiden, and flies him to `+0xF598`; its
  move `822B2198` makes no collision or room call, so he flies through walls and out of his room if the maiden is
  elsewhere.
- **No usable iron maiden → no more attacks** [code; not seen in game]: only the roll writes `+0xF670` (and the resets
  when 6 or 7 starts), and `+0xF665` is set only when 4, 6 or 7 ends. With the iron maiden rolled and none found (none
  placed, none reporting, all blocked, or only "off" ones above 3/4 health), every chooser call re-picks and returns,
  each frame of his idle state, until he dies. The same while the picked one is out of doll reach above 3/4 health,
  until state 5 flies him beside it below 3/4 health. After a state 6 the next roll is the iron maiden while its
  objects live, so without iron maidens he makes at most one attack.
- **Chapter 2** (`library/stage00_01`, both difficulties) [data]: him at (2288, 1116), the middle of room 37 (x
  2032-2544, y 1024-1232, floor at y 1200), 84 px above the floor; ironMaiden kind 0 with Boss uses it on at (2188,
  1175) and (2388, 1175): 100 px to each side of him, 59 px lower (116 px away); the boss chest (style 4) at his point.
  Eight more iron maidens, Boss uses it off, stand in other rooms, most with a PushBox 80-290 px beside them.

## What a level needs (the Level Editor's checks)

1. His own point (x, y) inside a room the players reach (error when it is in no room).
2. He is the stage's boss (the first enemy in the list with the boss byte); a mini-boss copy or a later boss gets no
   iron maidens.
3. At least one ironMaiden with Boss uses it on, kind trap as in Chapter 2: best two on the floor about 100 px to each
   side of him, with him about 80 px above the floor.
4. Those within about 125 px of his point (`PUPPET_MAIDEN_REACH`) [measured 2026-12-10, kit `puppet_reach.json`: one
   maiden 59 px below him and 110 px to his side (125 px away) got state 7 three times in 45 s; at 120 / 130 / 140 / 150 / 200 / 250 / 300
   px (134-306 px away) none, he stalled (kit `puppet_reach2.json`, 120-140). The limit is between 125 and 134 px. It is the distance from his dolls' points
   (offsets from him) to the maiden, 20-110 px, never the player's distance; 125 is the proven end, not the exact limit].
5. Advice only (not checked): iron maidens with Boss uses it off in his room, or none. Below 3/4 health he picks those
   first and flies there [code], but whether one in another room reports at all is not settled (below): Chapter 2 has
   eight in other rooms, and the stock boss is not known to leave his room, so they probably don't [inferred].
6. No PushBox within 22 px of the iron maidens he should use (tip only, not checked).

- **`+0xF595`** [code]: a u8, "already flew to this maiden": when `+0xF594` is set, `+0xF595` is 0, `+0xF6FC` is non-zero and
  the use count `+0xF710` (u32) is 0, the chooser calls setstate(5) and sets `+0xF595` = 1; both go back to 0 when a new
  maiden is picked. It is not the 3/4-health flag (that is `+0xF594`).
- Field widths [code]: `+0xF3A8` state u32, `+0xF670` pending attack u32 (6 or 7), `+0xF664` fight started u8, `+0xF665`
  ready u8, `+0xF6FC` handle u32, HP `+0x98` f32 (max `+0x9C`), position `+0x58/+0x5C` f32.

## Not settled (live captures that would settle it)

- **The stall** (the editor's main warning): a test level with him (high HP) in his room and no iron maiden, a player
  standing in his room for 60 s: read `+0xF3A8`, `+0xF670`, `+0xF665` and `+0xF6FC` every 0.5 s. Expected: at most
  one state 6, then state 3 to the end with `+0xF670` = 7, `+0xF665` = 0 and `+0xF6FC` = 0. Control: Chapter 2's pair
  of iron maidens, where states 6 and 7 keep coming.
- **Doll reach**: in the control, log the 4 dolls' points (f32 at entry 0 + 8 / + 0xC of the vector at doll +4, plus his position [code]; Game-sense field `*0xF3FC+*0x4+*0x0+0x8:f32`, kit `puppet_maidens.json`) against the
  maidens' points, to set `PUPPET_MAIDEN_REACH` from data. Done for the coarse steps (see item 4); a kit at 120-140 px sideways would narrow it.
- **Iron maidens elsewhere**: whether a gimmick outside the camera's room still updates (and so reports): one
  Boss-uses-it-off iron maiden in another room; bring him below 3/4 health; read `+0xF6FC` and his position.
- **His point in no room**: the same test level with his cell's room cleared, a player hitting him: HP (`+0x98`)
  should not drop and `+0xF664` should stay 0.
- Kinds 1 and 2 (no trap) as the boss's iron maiden; what state 6's objects are and whether they need a floor.
