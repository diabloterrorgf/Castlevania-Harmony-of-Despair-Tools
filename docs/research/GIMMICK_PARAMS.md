# Gimmick settings: the "Object Findings" sheet checked against the game

Source: the "Object Findings" sheet of *Castlevania HD Data Stuffs.xlsx* (tested in game by changing values).
Checked without running the game, against each gimmick's set-up and update code in the recompiled `default.xex`
(`work/re/notes_gimmicks`: `registry.txt`, `init/`, `fn.py`) and every placement in the 11 installed stages
(`all_gimmicks.txt`). Addresses are guest addresses. Words are 32-bit, big-endian, counted from 0.

Verdicts: **right** = the code does what the sheet says; **more** = right, and the code shows more; **wrong** = the
code does something else; **open** = not settled from the code.

## Where the sheet was right and the editor was wrong
- **switch w0**: 1 = lever with its handle, 0 = a stub without it (draw code 823A8048 picks frame 1 or 7). Looks only.
- **ironMaiden w1**: read by a boss routine (822B5A28): Chapter 2's boss picks iron maidens with it set.
- **treasureBox w2/w3**: drop pools 1 and 2 (-1 = none). The editor showed only w3, as "Chest id".
- **treasureBox w4…**: (item, chance) pairs; the chance is out of 1000 (roll = rand(max(total × 10, 10000))), not a weight.
- **Mimics**: style 6 spawns the enemy `mimi00` (cmpwi 6 in 823A87A0); the editor's enemy-slot count used style 4,
  which is the boss chest (one per stage; it appears when the boss is defeated, as players know from the game).

## Where the code shows something other than the sheet
| Gimmick | Sheet | Code |
|---|---|---|
| ceilingEgypt / Guillotine / Pocky w0 | starts active | mode: 0 trigger, 1 timer, 2 zone (3+ = 0). w1 is the timer only in mode 1 (default 0; a fixed 1 s wait follows each rise, the "1 second" seen). Mode 2: w1–w4 are a zone box in stage pixels |
| furiko w1, w4 | unused | arm length (0 = the look's own: 96/160/224/288/224) and start phase (radians) |
| rotateNeedle w0 | no effect | start angle in degrees (shipped 0.2–0.5°, too small to see) |
| snow w0 | active | area: 0 = whole screen following the camera, 1 = a box from its spot (w2/w3 used only then) |
| diffusionFloor | variant, then boxes of 4 | records of 5 words (variant, x1, y1, x2, y2), absolute; variants 3+ = 3 |
| guillotine w0 | no effect | 0 = the pivot snaps up to a ceiling within 64 px (shipped ones already touch one) |
| warpFrame | (linked to a switch) | usable only once its light has placed it (message 518 from the light at set-up sets the y the use check needs, 823AD9F0); a light tells its second frame only with Warp frames = 1 |
| attackSwitch / menuSwitch | no effect / breaks it | w0 (and menuSwitch w1) are the size of the zone players must touch; tiny values make it unreachable. attackSwitch w1 is never read |
| candleDlc w1, w5, w9 | unknown | w1 picture file (p_dest&lt;DLC&gt;_&lt;w1&gt;.opd), w5 glow size, w9 flags (1 mirror, 2 the picture's first box is also hittable (see below), 4/8/16 drop flags) |
| treasureBox w1 | unknown | mirrored |
| attackBreakWall w7, w8 | Chapter 10, unknown | draw layer (0 far, fixed to the screen; 1 background, 2+ front; missing = front) and depth (default 20000) |
| opdObject w4, w6–w8 | unknown | depth, flip (1 upside down, 2 left-right, 3 both), scale, rotation (radians) |
| cloud w0 | unused | picks cloud00/01/02, but the three files are identical |
| light w0 | number of positions | 0 = one frame (beam straight up), 1 = two frames; 2+ turns but only the first frame is told |
| warpFrame w1 | activation order | lit when (its light's state ≠ 0) equals (w1 ≠ 0): first frame 0, second 1 |
| elevator w0 | start at top / bottom | picks a whole built-in shaft (Chapter 1's or Chapter 5's) |
| bossDoor w1 | stays open | the wait after "off" before it shuts; "on" alone keeps it open |
| firePillar w2 | 2 = on with switch, 3 = off with switch | 1 = a trigger puts it out (it relights after Off time and goes out again the next frame: a flash); 2 = a trigger lights it (it goes out after Burn time and relights the next frame: a blink); 3 = follows its trigger both ways (update 82390590: the target byte +348 is never reset) |

## Confirmed as the sheet says (with limits the code adds)
attackBreakWall w0–w6 (the box is relative to the spot snapped to 16 px, used only when left &lt; right and top &lt; bottom),
bossDoor w0, candle w0–w1 (style ranges per mount: free 0–13, ceiling 0–4, floor 0–31; optional w2 drop flags),
candleDlc w0, w2–w4, w6–w8, cellController (types 0–2 clear, 3–5 solid), chandelier (2 looks), eraseWall w0–w1 (w2 ignored),
firePillar w0, w1, w3–w5, footBreakFloor, footSwitch, gear0 (w1 is seconds per turn), gearobj (0–25; only exactly 1
mirrors), hammer (0 = 1; 127/255 are Chapter 3's values), magnetHook, moveFloor/moveFloor2, opdObject w0–w3, w5, piano
(w0 = the prize; position fixed), Rock, searchSwitch, SearchLight, setItem, shutterH, shutterV, survivalItem, turnFloor
(0 = 0.15 s), viscera (all ten; colours are R,G,B,A, see below), warpFrame w2–w4, warpMirror. Hard-wired places:
drawBridge, sluice, sluiceWater (Chapter 1), piano (Chapter 2), elevator (two shafts). clockHand follows the real clock.

## Formerly open (settled from the code, 2026-12-07)
- **setItem pickup flag** **[seen]**: setItem has no flag word. Its set-up (823A4F88) reads records of 3 words (x, y,
  item word: table `0x821D4878[w >> 16] + (w & 0xFFFF)`) and, when the item manager `[0x8292D8FC]` exists, spawns each
  with 82377E78(x, y, item, **1**). The 1 is a fixed spawn flag, stored at item +48. In the item's waiting state (4,
  82374440 and 82374718) bit 1 skips the age timer (+56 against the lifetime +60) that would move it to state 5 (fade
  out). So setItem pickups never time out, unlike enemy drops. Bit 0x10 is clear, so the spawn snaps to the floor as
  drops do (82377E78); bits 2/4/8 (fade handling, lifetime choice) are unset.
- **candleDlc w9 value 2** **[seen]**: set-up 82383328 turns w9 & 1 into candle byte +280 |= 2 (mirror, passed to the
  sprite) and w9 & 2 into +280 |= 1. The box builder 82382268 reads +280 & 1 only when the picture's frame has
  2+ boxes: box 0 normally gives only the centre point (+324/+328, where the drop spawns, 823814D8) and boxes 1+ go into
  the hit list (+308, tested against attacks in the update 82381638); with the bit set, box 0 also joins the hit list.
  With 0 or 1 box the bit does nothing. All 206 shipped candleDlc placements use w9 = 2. Which DLC pictures have 2+
  boxes was not checked (needs the `p_dest*.opd` files).

## viscera's colours
Words 6 and 7 are R,G,B,A from the high byte down (alpha in the low byte). viscera draws through the engine's 2D
primitive (allocated 826151c0, set up 82615080: 40-byte vertices, colour at byte 28) and blends the two words byte by
byte (825BFDD8). The candle glow uses the same primitive and writes its colour as 0xFFB440xx (82381C10: oris 0xFFB4,
ori 0x4000, the low byte computed each frame): read as R,G,B,A that is a warm orange (255, 180, 64) whose opacity
flickers, the only sensible reading. So Chapter 3's outer colour 0x333333FF is opaque dark grey. (Code only.)

## Words read without a size check, and routes the game cannot follow
- Ceiling traps (8239CF58) read word 1 in timer mode and words 1-4 in zone mode without checking the block size:
  a 1-word block in zone mode reads the next gimmick's header bytes. The editor pads to 2 / 5 words on the mode.
- cellController (82388330) counts rows and columns down to 0, skipping only exactly 0: a negative count runs
  about 4 billion times.
- moveFloor (next point 8239CA60, move loop 8239C2D0): with no points it reads an empty list when it loops with
  speed > 0 or goes back and forth with speed < 0; one point with a loop, points all on one spot (any speed) make a
  0-long leg the move loop never finishes (a freeze); one point back and forth with speed < 0 reads past it.

## Rock
Word 0 becomes the rock's direction (init 823A3680 stores it as a number at +236; each rock gets it at +384, 82508B38).
The rock's movement (82509048) only asks whether it is above 0 (825092A4): above 0 rolls right, 0 or below left. Its
speed (+368) starts low and grows by 2 x 133.3 px/s per second to at most 400 px/s, the same for every value. The
size of word 0 multiplies only its spin (+364 += direction x travel x -2.73 degrees, wrapped at 360): 1 spins
normally, 3 three times as fast, 0 not at all. Word 1 is the time between rocks in tenths of a second, word 2 how many
(0 = endless). (Code only, not tried in game.)

## searchSwitch "Needs"
Word 2 is compared with the player's current state (823A4BD8, from the method at vt+960 of the object at player+2340).
States are slots of each character's state table (Jonathan's built in sub_83130090): 7-9 crouching and standing up,
10 slide, 12 double jump, 22 dive kick, 23-25 attacks, 33 holding Up. State 12 is the double jump: the only code that
enters it, sub_8313C550 in dllJonathan, is the double-jump check (refused once ctrl+598 says it was used, unless +724),
called from the airborne states; docs/research/CHARLOTTE_DIVE_KICK.md lists slot 12 as the double jump in the shared
table too. So Needs 4 = a double jump inside the zone. (Code only, not tried in game.)

## Draw layers
The renderer keeps one list per layer (82472DC8), drawn in the order of each pass's priority (passes made in 82471B10,
names at 828F55C4); within a layer, pictures are sorted by depth (8261AE30), higher in front.
| Layer | Game's name | What draws there |
|---|---|---|
| 0 | SRN2D_STATICBG | the far picture (depth 10000); gimmick setting "far". Its view never follows the camera (the camera update 82472740 sets only layers 2-6), so a gimmick here stays put on the screen |
| 1 | SRN2D_BG2 | almost unused |
| 2 | SRN2D_BG | the background tiles (10000); gimmick setting "background"; candles by default |
| 3 | SRN2D_ORTHO2D | players and enemies (the default of every sprite) |
| 4 | SRN2D_PERS2D | perspective; no users found |
| 5 | SRN2D_FRONT | the foreground tiles (15000, drawn here and on 2); gimmick setting "front" |
| 6–10 | SRN2D_FRONT_PERS2D, UI_GAME, UI_BG, UI_PERS, UI_FG | perspective front, then the HUD and menus |
opdObject w3 and attackBreakWall w7 map 0, 1, 2 to layers 0, 2, 5; candleDlc w7 maps 0 to 2 and other values to 5.

## warpMirror (and hidden mirrors)
One warpMirror gimmick is **both** mirrors (vtable 821E7908). Its parameter reader (823ADF68) reads words 0-2 only:
its own spot is the first end, w0/w1 the second (any point, never another gimmick), w2 the mode (1: only its own
spot can be entered; 2: both; 3+ acts as 0). The update (823AE168) checks the player-in-box zone of the first one or
two ends, shows the prompt and warps the player to the other end (823AE418). The draw (823AEBF8) always draws both
ends, on layer 2 (in front of the background tiles, behind the foreground tiles) and writes nothing to the object.
The pictures are fixed game files (`data/gimmick/wmirror00/`), and no parameter or message turns the drawing off.
(Two mode-2 mirrors pointing at each other, as in the Example Castle, draw each end twice; one does the job.)
**Hidden:** word 3 = 0x48494445 ("HIDE", never read by the game) makes the HoD proxy's `hidden-warp` feature
(`tools/hodproxy/hiddenwarp.h`, in the game mod Enhanced Level Editor Features) skip the draw; zones, prompt, warp
and sound stay. warpFrame is no substitute: only its light makes it usable, and the light draws a beam. (The hidden
mirror passed in the game, 2026-11-30: prompt "RT Enter mirror", warp 0.4 s after RT.)
**How RT starts the warp (2026-11-30):** idle (+0xE4 = 2), the update keeps the end the player is in at +0x1A4 (-1:
none) and sends message 0x10C (word +8 = the mirror's +4) to the player. The player's handler (82460B38) checks the
player can act (82449450) and calls 82461BF8, which makes the prompt with 825A0E88: text id 0x000C001A = group 12
line 26 of `data/text/textres_<lang>.txrc` ("Enter mirror"; line 27 "Enter painting", line 28 "Enter"), reply 267.
RT comes back as 0x10D; the player sends message 521 to the mirror, whose handler (823AF7D0) only sets byte +0x1A8.
The step (823AE6C0), idle with +0x1A8 set and an end in +0x1A4, copies it to +0x1AC and starts the warp state
machine (+0x1B4 = 1, run by 823AE418, which aborts if the player can't act). **Automatic** (word 3 "AUTO"): the proxy
sets +0x1A8 in 82461BF8 for the first end and makes no prompt. **"Enter" door** (word 3 "DOOR"): the proxy changes
825A0E88's text id to 0x000C001C for that mirror's prompt.

## Found in passing
The editor's candle preview pictures use the style number as the picture file. The game looks the style up in a
51-row table per mount (0x821D73F0), so most candle previews show the wrong look (the game itself is fine).
