# Character from a ROM, one click (2026-12-05)

**Status 2026-12-05:** body art for eight DS characters on any of the 12 hosts. Offline tests pass on the player's own
dumps; game check RC-G1 passed (Jonathan from the PoR ROM in chapter 1, section 6). Not yet: voices and SE, weapon art, GBA and CotM characters (section 5).

**Since 2026-12-15 (T-charmods-ds-body) this is a body choice in Build a character**, and the Mod Loader's button is
gone (section 0). Sections 1 and 3 describe the older one-click maker, kept as a command line (`romchar.py`); the
mods it made still work.

## 0. The Builder's body from a ROM

Parts: `"body": {"from": "soma", "rom": "soma-dos"}` (`from` is always the character's twin). `romchar.builder_body`
makes a `rom-sprite` recipe on the **twin's** HoD body, whatever the frame: the twin's animation numbers, ticks and
boxes with the ROM's pictures. So the Builder's motion plan, picks, strikes and moves are the twin body's, unchanged.
Checked offline against the game's art (`test_romchar.test_builder_body`): every animation the two share draws the
same pixels at the same place for seven of the eight (Julius: HoD redrew a few pixels in six animations).

- **Colours:** both use the same colour numbers. Costume 1 is the ROM's palette, costumes 2-8 and the effect rows are
  the twin's `.col` rows; the parts' own costumes go on top. The ROM's effect palettes are matched to the twin's rows
  by colour (PoR 1 -> row 10, Maria's 2 -> 32).
- **File names** come from the character (`p_r<hash4>.opd`): the game keeps pages and palettes by file stem.
- **The ROM's path** is sent with the page's calls and never stored in the parts or the mod.
- **Own animations** (`body.art`, "Make your own move"; T-charmods-rom-body-art): the mod carries the PNGs and the
  `rom-sprite` sprite names them (`"own"`, ROM_ART_RECIPES.md 2.4). On the player's PC `romart.run` draws the body from
  the ROM and `moveart.merge` adds them after its animations, as for a game body, under the recipe's own names (pages
  `<stem>m00.csr` ..., the body's palette file). Their contents are part of the stem.
- **Game checks:** C-charmods-ds-body; with own animations C-charmods-mod-items-rom-art.
- **Two faults of the older maker** (fixed in the code, still in mods it made): Alucard's and Maria's frames have an
  origin of their own, so those bodies were drawn out of place; and only costume 1 had colours.

A tester asked for "a custom character from a ROM in one click": Soma, Jonathan, Shanoa and the rest, with their
own poses, on HoD's character hosts. Code `tools/charhost/romchar.py`, table `tools/charhost/romchar_roles.json`,
tests `tools/charhost/test_romchar.py`, the Mod Loader's **Character from a ROM…** button (`romchar_api` in
`modloader.py`, `dlg-romchar`).

## 1. What the player does

Mod Loader -> **Character from a ROM…** -> choose the ROM (a `.nds` or a `.zip` of one; a
Castlevania collection's `game.exe` lacks the program files the character tables are in) -> pick a character in it and a host (by default its own) -> **Make the character**. The loader makes a
`.hodmod`, adds it as a game mod and takes its files out of that ROM at once (as a mod's "Files from your own games"
would). Turn it on under Game mods and press Install. Making it again (another host, another ROM release) is a
higher version of the same mod (id `romchar-<character>-<host>`), which replaces the one added before.

The mod holds recipes only: a `rom-sprite` make for the body (two entries, one run: the package folder of the host's
body takes the run's folder, and `chost/p_body.opd` takes the run's `p_rmchr.opd` by name, so `seat_names` puts the
folder at the seat's and the body at the seat's body name, `chost13/p_ch13.opd`, the file the seat's clone loads), the host test character's def clone, weapon row, equipment bits, menu
art (a placeholder with the name: no ROM pixels) and behaviour entry, all on seat 13. Nothing of the ROM or the
game is in the file.

| character | game (releases) | its own host |
| --- | --- | --- |
| Soma Cruz, Julius Belmont, Yoko Belnades, Alucard | Dawn of Sorrow (ACVE, ACVJ Rev 1) | soma, julius, yoko, alucard |
| Jonathan Morris, Charlotte Aulin, Maria Renard | Portrait of Ruin (ACBE, ACBJ Rev 0/1) | jonathan, charlotte, maria |
| Shanoa | Order of Ecclesia (YR9E, YR9J, YR9K) | shanoa |

## 2. The facts the mapping rests on (read from the ROMs and the game, 2026-12-05)

- **HoD's DS-era bodies are the DS sprites' animations, index for index**, same steps, same ticks (1/60 s), same
  pixel scale (Jonathan's idle 24x48 in both), and HoD's box counts per frame match the DS frames' (Jonathan 421/4/21
  frames with 0/1/2 boxes against the DS's 401/2/21). Animations whose tick lists match: Jonathan 80 of HoD's 83
  (PoR 80), Soma 99/104 (DoS 101), Shanoa 115/118 (OoE 115), Charlotte 47/53, Maria 43/47, Alucard 60/86, Julius
  29/49, Yoko 31/40. HoD's extra animations are its additions.
- **The DS engine's first 13 animations are shared** by Soma, Julius, Yoko, Jonathan, Charlotte, Maria and Shanoa
  (0 stand, 1 walk loop, 2 walk start, 3 turn, 4 stop, 5 crouch start, 6 crouch, 7 stand up, 8 jump, 9 jump
  forward, 10 double jump, 11 jump up, 12 landing; each one's stop, stand-up and landing end on its idle frames).
  Alucard's DoS sprite has another layout (crouch 12, jump 15): `core_hosts` in the table leaves him out.
- Step tails of every host body are one 17-byte value; frame heads vary but romart writes the template's first (as
  for every rom-sprite body so far, game-checked on three hosts).
- DS player frames carry few boxes (the DS's attacks are weapon entities): attack and hurt boxes always come from
  the host's frames.

## 3. How a body is made (`romchar.body_params`)

For every animation of the host's body (its count, heads and step tails kept):

1. **twin**: the character on its own host, and the ROM animation of that index has the same ticks -> the ROM's
   frames step for step.
2. **core**: host and character both in `core_hosts`, index below 13 -> the same index, sampled.
3. **role**: the host animation's role (`hosts`: from the states that play it, the Character Viewer's state table
   with each module's motion table; `romchar.py --freeze` rewrites it from the game) -> the character's animation
   for that role (`characters`: its twin host's roles, and the core indexes), else the `fallback` chain (air attack
   -> ground attack, launch -> hurt, death -> hurt, double jump -> jump, ...), finally standing. A role whose
   animation is past the ROM's count (a HoD addition) is not used.

Sampling (not twin): each host step takes the ROM step under its start on the ROM animation's time; a one-step host
animation (a held crouch, a death pose) takes the ROM animation's last step. Each output frame is (ROM frame, the
host frame's boxes): the host's hurt and attack boxes, in its order, on the frame that plays at that step.

rom-sprite gained three things for this (ROM_ART_RECIPES.md 2.4/2.5): `"share": true` draws identical images once
(a frame with other boxes reuses the picture), `"pages_max"` (up to 64; HoD's own bodies use up to 61 pages) and a
frame's `"boxes"`, a list of `[x, y, w, h]` (up to 16). Results: Jonathan 368 frames on 47 pages, Soma 393 on 56,
Shanoa 311 on 44; a mod is 5-14 KB.

## 4. Limits

- Moves HoD has no state for (Soma's soul specials, PoR's partner moves, Shanoa's glyph casts) are not new moves: a
  character plays its host's moves, in its own poses where the role is known.
- A host animation no state names (many of the non-DS hosts' extras) shows the character standing.
- One palette for the body (the ROM's first part's; a handful of parts use row 1, drawn in row 0's colours).
- Cross-host sizes: the boxes are the host's (Jonathan on the small Simon host keeps Simon's boxes).
- Seat 13, as the host test characters: one ROM character at a time with them.

## 5. Not done yet (next steps)

- **Voices and SE** through `rom-sound`: OoE's Shanoa has her voices as streams (`STRM_SHA_A*`, `D*`, ...); DoS and
  PoR keep player voices in wave archives whose indexes are not mapped (asked the Character Viewer session, which
  reads voices). The mods carry no voice bank today (RC-G1 checks the host plays silent).
- **Weapon art** (the host's stays).
- **GBA** (Juste, Aria's Soma: `gba-sprite` / `gba-cells` sources exist, ROM_ART_RECIPES.md 13) and **Circle of the
  Moon's Nathan** (`cotm-nathan-art`): they share no animation table with a host, so each needs a hand-made role
  table.
- PoR Richter (his pages are in the code, refused by ds_sprite_info), Stella, Loretta, Albus (no twin host: core
  and roles only).

## 6. Checks

Offline (`test_romchar.py`): roles, fallbacks, sampling, the plan, rows sharing / box lists / page limits and their
parse; on the real dumps Jonathan's 80 twin animations are the ROM's frames step for step with the host's ticks and
boxes, the Jonathan and Simon builds parse as .hodmods carrying no game file, Soma and Shanoa build. The Mod Loader's
`/api/romchar/list`, `detect`, `build` were run against a test server: the build added the mod, took its 26 files from
the ROM and a second build replaced it (version 2).

**RC-G1 PASS (2026-12-05, game-test-results.md):** Jonathan from the PoR USA ROM, on his own host, made through the
Mod Loader into a game copy, chapter 1: the body draws in every move tried (stand, walk, jump, crouch, whip attack,
hurt), the whip hit a zombie, no crash with no voice bank (silent). The first try drew no body: a folder `take` alone
left the body at `chost13/p_body.opd`, not the seat's `p_ch13.opd`; fixed with the second entry (section 1).
