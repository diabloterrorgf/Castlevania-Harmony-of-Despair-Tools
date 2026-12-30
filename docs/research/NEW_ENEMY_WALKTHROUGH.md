# Giving an enemy a new look (reskin): the Wickwalker walkthrough (2026-11-15)

Not a from-scratch enemy: it keeps the base's frames, hitboxes and code (see FROM_SCRATCH_ENEMY_DESIGN.md).

This walks through making an enemy that looks like nothing in the game, with the editor's own UI from start to finish:
original sprite art, the Enemy Maker (look, stats, drops, bestiary, AI, build), then placing it in a level. Every step
was done in the real UI (the Enemy Maker page and the level editor in Edge, driven click by click), and each
screenshot in `new_enemy_walkthrough/` was taken at that step. The game was **not** started (another session held the
game-test lock), so nothing here is checked in the game yet: see "Still to check in the game" at the end.

The example enemy stays in the enemy library as **Wickwalker (example)**, library id `tta9x` (game name `DLL_TTA9X`,
guest address `0x87E00000`). The test level is `projects/zz_test_new_enemy.json`.

## The enemy

**Wickwalker.** A castle candle that has burned for so long its wax learned to walk. It stands in a brass drip-cup on
two stubby wax legs, and its flame is its head, with one dark eye. It paces its spot, waddles after a player who comes
near, and when it is close it rears back, flares up and spits an ember.

| | |
| --- | --- |
| Made from | **R. Fish Man** (`DLL_FCfishman`, Origins), as an **Own module (clone)** |
| Why that base | one small 128x128 page with a clean layout: a 2-frame walk, an attack frame, a small "fire" frame and a splash; its code fires the Origins `fireball` shot; NES-sized 16x32 frames are easy to draw well |
| Stats | HP 60, Attack 18, Defence 4, Magic defence 4, Points 450 |
| Drops | Potion 10 %, Holy Water 4 % (candles drop subweapons), Fire Demon soul 2 % |
| Resistances | Fire 100 (immune), Poison 100, Ice -50 (weak), Strike -25; the rest 0 |
| Behaviour | "Only my AI": patrol, chase a player within 160 px, spit an ember (`attack 2` + `shoot "fireball"`) when within 120 px, at most every 1.5 s or so |

## 1. What the Enemy Maker can change, and what it can't

Read from `tools/editor/static/enemies.{html,js}`, `enemies_ai.js`, `tools/editor/enemymaker.py`,
`tools/hodlib/{enemylib,customenemies,spritepages}.py` and `ENEMY_DLLS.md` / `ENEMY_AI.md`.

**Can change** (all in the UI):

- **Name** (40 characters), **bestiary text** (120), **listed** in the Monster Compendium or not, and its **picture**
  (any PNG/JPG, fitted into the game's 384x272).
- **Stats**: HP 1-999999, Attack 0-9999, Defence and Magic defence 0-999, Points 0-999999.
- **Drops**: common and rare item (any item of the game or an installed DLC), soul, each with a chance in % (0.1 steps).
- **Resistances**: the 11 elements, -100 (weak) to 100 (immune).
- **Colours**: hue/saturation/light sliders, and each palette colour on its own (the swatches).
- **Sprite pages** (clones, and base-game enemies that have a sprite folder of their own): each `.csr` page can be
  downloaded as a PNG and replaced by your own picture.
- **AI** (clones and base-game enemies): its base's own AI, its base's AI plus yours, or only yours, written as rules,
  a state machine or a script in Lua.

**Can't change** (the base decides):

- **The frames.** Where each frame's picture sits on the page, its size, its pivot, its hitboxes, and which frames
  each animation plays and for how long all come from the base's animation file (`.opd`). New art must fit inside the
  base's frame rectangles. You can draw anything inside a rectangle, but you can't make a frame bigger, add frames or add
  animations.
- **Page format**: same size as the base's page (128x128 here), **indexed** (palette) PNG, colour numbers 0-15 only,
  0 = transparent. Which 16-colour palette row a frame uses is also fixed (R. Fish Man has a single row, row 0).
- **The colours of the picture you upload are ignored.** Only the colour numbers (the indices) are kept; the colours
  come from the enemy's palette, set with the swatches (see finding 1).
- **Its code**: how it takes hits, dies, its body size for collision, its sounds and its death effect stay the base's.
  The AI decides where it goes, which animation plays and what it fires.
- **Projectiles** are the game's shot types (`fireball`, `axe`, `bone`, …, in the AI reference). They are drawn by the
  shot's own code: the ember the Wickwalker spits is Origins' stock fireball. It is most likely drawn from Origins'
  shared `DLL_FCcommon` sprite (which has a "fireball" frame), which a clone doesn't repaint. Not checked in the game.
- A clone needs a free **guest address** (32 in all) and a **module build** for each recomp (about 40 s for both here),
  and players need the HoD proxy (`dxgi.dll`), which the editor and the Mod Loader put next to the game.

### R. Fish Man's page layout (`f_FCfishman.csr`, 128x128, row 0)

| Frame | Rectangle on the page (x, y, w x h) | Animation (number for `anim` / `attack`) | Hitbox (from the pivot) |
| --- | --- | --- | --- |
| 0 walk | 0, 0, 16x32 | 0 "walk" (frames 0, 1: 15 + 12 sixtieths) | -5, -31, 11x31 |
| 1 walk | 16, 0, 16x32 | (also 1 "jump": frame 0) | -5, -31, 11x31 |
| 2 attack | 32, 0, 16x32 | 2 "attack" | -5, -27, 11x27 |
| 3 fire | 48, 0, 8x8 | 3 "fire" | -4, -2, 4x4 |
| 4 shibuki (splash) | 48, 16, 16x16 | 4 "shibuki" | none |

The pivot (where it stands) is the middle of each 16x32 frame's bottom edge (the part is drawn at -8, -32). The art
faces **left**; the game mirrors it to face right. Everything outside these rectangles is never drawn.

How to find this for another base: the Enemy Maker's **Look** preview with "all frames" and **hitboxes**, the animation
menu (it lists `anim #N` numbers), and **Download** of each page. For the exact rectangles,
`hodlib/sprites.Opd(path).frames[i].parts` gives `u, v, w, h` (page position and size) of each part.

## 2. Drawing the pages

The art is drawn by `new_enemy_walkthrough/make_wickwalker_pages.py` (PIL only; run it to rebuild everything). Each
frame is a text grid, one character per pixel, mapped to the 16 colour numbers:

| No. | Char | Colour | For |
| --- | --- | --- | --- |
| 0 | `.` | (transparent) | background |
| 1 | `O` | #1c1224 | outline |
| 2 | `w` | #a8875a | wax shade |
| 3 | `m` | #e2cc98 | wax |
| 4 | `l` | #fff4d6 | wax light |
| 5 | `k` | #3b2a22 | wick |
| 6 | `r` | #c8281c | flame red |
| 7 | `o` | #f27a1a | flame orange |
| 8 | `y` | #ffd23c | flame yellow |
| 9 | `W` | #fffbd0 | flame core |
| 10 | `e` | #3a0c46 | eye |
| 11 | `b` | #7a4a18 | brass dark |
| 12 | `B` | #c99032 | brass |
| 13 | `h` | #f6d676 | brass light |
| 14 | `d` | #8a6a44 | leg wax |
| 15 | `s` | #ff4a2a | ember |

The script checks every frame's size against its rectangle, then writes:

- `f_FCfishman_wickwalker.png`: the page to upload: 128x128, mode P (indexed), colour 0 transparent;
- `wickwalker_palette.txt`: the 15 colours for the swatches;
- `wickwalker_frames_x6.png`: the five frames enlarged;
- `wickwalker_portrait.png`: the Monster Compendium picture (384x272).

![The frames, 6x](new_enemy_walkthrough/wickwalker_frames_x6.png)

Art rules that worked:

- Keep a 1 px dark outline (colour 1) all round: at game scale the frames are 16x32 px and outlines are what make
  them readable against busy castle backgrounds.
- Stand the feet on the frame's last row (row 31): the pivot is the bottom edge, so empty rows under the feet would
  make it float.
- Keep the body inside the hitbox columns (x 3-13 of the frame here): drawing far outside them makes the enemy look
  bigger than what hits and can be hit.
- Walk frames: a 1 px bob between them (frame 2 drawn one row lower, legs one row shorter) and a flame that leans the
  other way gives life to a 2-frame walk.
- Use colour 0 only for "nothing". Any other colour number is drawn, even if you paint it black in your program.
- Paint programs must keep the picture **indexed** when saving (Aseprite, GraphicsGale, GIMP in Image > Mode >
  Indexed, Paint.NET with an indexed-PNG plugin). An RGB PNG is refused ("the picture is not indexed any more").

## 3. In the Enemy Maker (every click)

Open the Enemy Maker: the **Enemy Maker** tab of HoD Tools, or **Enemy Maker…** in the level editor's Custom enemies
dialog (in a browser: `http://localhost:<port>/enemies`).

![The Enemy Maker](new_enemy_walkthrough/01_enemy_maker_opened.png)

1. **Make from** (top right): pick **R. Fish Man** under *Origins*. Leave the kind at **Own module (clone)**. The line at
   the top says which recomps modules can be built for here ("Modules can be built here for: Dojutsu's Harmony of
   Despair and the older PC build").
   ![Make from R. Fish Man](new_enemy_walkthrough/02_make_from_fish_man.png)
2. Click **New enemy**. It is saved at once as "My Fish Man" with R. Fish Man's values, a game name (`DLL_TTA9X`) and a
   guest address (`0x87E00000`).
   ![The new enemy](new_enemy_walkthrough/03_new_enemy_made.png)
3. **Sprite pages** (right column): the base's page, `f_FCfishman.csr · 128×128`. **Download** gives it as an indexed
   PNG to paint over if you prefer starting from the original.
   ![The page before](new_enemy_walkthrough/04_sprite_page_before.png)
4. **Upload…** under the page: pick `f_FCfishman_wickwalker.png`. The status line says "f_FCfishman.csr repainted",
   the page shows "repainted" and an **Original** button (back to the base's page).
5. In the animation menu under the **Look** preview pick **walk (2 frames) · anim #0**. The shape is the Wickwalker,
   but in R. Fish Man's colours (cyan flame, purple wax): the upload kept only the colour numbers.
   ![Uploaded, still in the base's colours](new_enemy_walkthrough/05_page_uploaded_base_colours.png)
6. **Colours**: the row of swatches is palette row 0, colours 0-15 (0 is the transparent checker). Click each swatch
   1-15 and set the colour from `wickwalker_palette.txt` (swatch 1 = #1c1224, 2 = #a8875a, … 15 = #ff4a2a). A swatch you
   set gets a green frame; right-click one to undo it. The preview now shows the Wickwalker in its own colours.
   ![Colours set](new_enemy_walkthrough/06_colours_set.png)
7. **Name**: `Wickwalker (example)`. **Bestiary text**: "A castle candle that burned so long its wax learned to walk.
   It spits embers at intruders."
8. **Stats**: HP 60, Attack 18, Defence 4, Magic defence 4, Points 450.
9. **Drops**: Common **Potion**, Chance % 10; Rare **Holy Water**, 4; Soul **Fire Demon**, 2.
10. **Resistances**: Slash 0, Strike -25, Pierce 0, Fire 100, Ice -50, Lightning 0, Holy 0, Dark 0, Poison 100,
    Curse 0, Stone 0 (R. Fish Man's own values were weak to lightning, poison, curse and stone; set every box).
11. **Monster Compendium**: keep **listed** ticked; **Upload…** next to Picture: `wickwalker_portrait.png` (status:
    "fitted into the game's 384×272").
    ![Name, stats, drops, resistances, picture](new_enemy_walkthrough/07_name_stats_drops.png)
12. **Save** ("Wickwalker (example) saved (version 2)"). The list on the left takes the new name only now.
13. **Behaviour (AI)**: pick **Only my AI** in the first menu. The note says R. Fish Man's code still draws it, takes
    hits and dies. The "Its own AI: R. Fish Man" box summarises what the base does by itself (it waits under water and
    leaps out), which is why we replace it.
14. **Start from…**: **Walks toward the nearest player when near, goes home when far** (the Chaser). It fills the
    **State machine** tab: states *wait*, *chase*, *back*, with their arrows. A good look at how states work.
    ![Start from: Chaser](new_enemy_walkthrough/08_ai_start_from_chaser.png)
15. Click **Change it in Lua**. The **Script** tab shows the same AI in Lua. Replace it with the Wickwalker's
    script (below). It is checked as you type. (The pictures are from before Lua, with the old language.)
16. The **preview** beside the script (below it in a narrow window) plays it in a test room for 10 s: pick **Character** Shanoa, **Layout** Same level,
    **Distance** 240, **Facing** toward the player. It patrols, notices her, walks up, rears back (animation 2) and spits
    a fireball, and its touch hits ("hit"). **Run again** replays it.
    ![The script, checked, and the preview](new_enemy_walkthrough/09_ai_script_checked.png)
    ![Preview: patrol, chase, spit, hit](new_enemy_walkthrough/10_ai_preview_sequence.png)
17. **Look**: pick **attack (1 frames) · anim #2** and tick **hitboxes**: the red box is the body box the attack frame
    hurts with (the attack animation turns the touch box on for 0.6 s).
    ![Attack frame with hitbox](new_enemy_walkthrough/11_look_attack_hitboxes.png)
18. **Save**, then **Build modules**. The log shows codegen, compiling and linking for each recomp; here it took
    **42 s** for both (started 21:42:22, done 21:43:06). Afterwards: "Modules built for: Dojutsu's Harmony of Despair,
    The older PC build." (The log box closes when the build ends; the status line keeps the result.)
    ![Built](new_enemy_walkthrough/13_build_done.png)

Changing the AI later needs **no** rebuild: the AI is written into the module when a level is installed. (Here the
script was corrected after the build, saved as version 4, and the modules stayed valid.)

### The Wickwalker's AI

```lua
-- Wickwalker: patrols its spot, waddles after a player who comes near
-- and spits an ember when it is close enough.
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("wickwalker")
enemy.first = "start"

enemy.states.start = function(me)
  me:walls(true)                        -- R. Fish Man has no collision of its own with "only my AI"
  me:gravity(true)
  return "patrol"
end

enemy.states.patrol = {
  on_enter = function(me)
    me:play("walk")                     -- walk: said once, on entering
    me:patrol(36)
  end,
  each_frame = function(me)
    if me:distance("player") < 160 then
      return "chase"
    end
  end,
}

enemy.states.chase = {
  on_enter = function(me)
    me:play("walk")
    me:walk_toward("player", 60)
  end,
  each_frame = function(me)
    if me:distance("player") < 120 and me:time_in_state() > 1.5 then
      return "spit"
    end
    if me:distance("player") > 260 then
      return "patrol"
    end
  end,
}

enemy.states.spit = function(me)
  me:stop()
  me:face("player")
  me:attack("animation_2")              -- the attack frame, with its touch box on
  me:wait(0.3)
  me:shoot("fireball", {speed = 150})
  me:wait(0.9)
  return "chase"
end
```

How it reads: a state runs from its top in every frame until a `return` or a `me:wait`. A walking order stays until the next one, so
*patrol* and *chase* give it once, in `on_enter`, and then only check distances. `me:time_in_state()` counts from the end of `on_enter`,
so after each spit it walks at least 1.5 s before the next one. `me:attack("animation_2")` plays the attack frame, which hurts;
`me:shoot("fireball")` fires Origins' fireball where it faces (players need Origins, which they have anyway for R. Fish Man).

## 4. Placing it in a level

1. Level editor: **New** → Start from **A copy of Ch 1 (stage00_00)**, Name `zz_test_new_enemy`, Title
   `Wickwalker test`, **Create**. (Any level works; a copy of a stage gives rooms, floors and player starts at once.)
   ![New level](new_enemy_walkthrough/14_new_test_level.png)
2. Click the **Enemies** layer, then **Custom enemies…** (above the enemy list). Under **From your enemy library**
   pick **Wickwalker (example) (R. Fish Man, own module)** and click **Add**. The dialog shows it next to R. Fish Man,
   with its values and "Own module DLL_TTA9X … From your enemy library (version 3)". Close the dialog.
   ![Added to the level](new_enemy_walkthrough/15_level_custom_enemies_added.png)
3. Under **Your enemies** (top of the catalog) click **Wickwalker (example)**, then click the floor of the first hall,
   right of the player starts: it lands with its feet on the floor. Switch **Normal** to **Hard** in the toolbar and
   place it again (each difficulty has its own enemies). Select it (**V**, click) to see its type, stats and drops in
   the inspector.
   ![Placed](new_enemy_walkthrough/16_wickwalker_placed.png)
4. **Save**. The level check (✓) lists two notes for it: it is an own-module enemy (players need the HoD proxy, and the
   level carries native code), and the level installs only into packages 9, 10, 17-20 and needs Origins.
5. After changing the enemy in the Enemy Maker, the level keeps its own copy: **Custom enemies…** → select it → the
   note says "Your library has a newer version (4; this level has 3)" → **Update from library** (it asks first) →
   Save.
   ![Update from library](new_enemy_walkthrough/17_level_update_from_library.png)

To try it in the game: **Play** (or the Enemy Maker's **Test in game**, which builds a small test room). Not done here.

## 5. Troubleshooting

| Problem | Why, and what to do |
| --- | --- |
| "the picture is not indexed any more (it is RGBA)" | Your paint program saved RGB. Save as an indexed/palette PNG (GIMP: Image > Mode > Indexed). |
| "the picture is 256x256; this page is 128x128" | Pages must keep their exact size; scale your art to fit the frame rectangles instead. |
| "the picture uses colour number 23" | Only colours 0-15 are allowed. Reduce the palette to 16 entries and keep colour 0 for transparent. |
| The preview shows the wrong colours after an upload | Expected: only colour numbers are uploaded. Set the colours in the swatches. |
| Part of the art never shows / is cut off | It is outside a frame rectangle, or past the rectangle's edge. Check with "all frames" and the page layout table. |
| It floats or sinks a little | The feet are not on the frame's last row. |
| It falls through the floor (preview or game) with "Only my AI" | R. Fish Man (and Fish Head, bats, ghosts…) has no collision of its own in that mode: start the AI with `walls on` and `gravity on`. |
| The walk animation is stuck on its first frame | On a DLC clone `anim N` starts the animation over each time it runs. Say it once when entering a state, not every frame (finding 3). |
| "No module built yet" / the level editor says "has no built module yet" | Update OpenHoD: today's runs this enemy without a module. In a checkout that builds modules, press **Build modules** (about 40 s). |
| "Modules cannot be built here" | Update OpenHoD, or make a Variant instead. |
| The level still has the old version | Levels keep their own copy: **Update from library** in Custom enemies. |
| Its fireball looks like the stock one | Projectiles are drawn by the shot's own code, not the clone's pages. |

## 6. Findings

1. **The colours of an uploaded page are dropped, silently.** The page thumbnail then shows your picture in your
   picture's colours, while the preview shows it in the base's palette. For a brand-new enemy, the 15 colours then
   have to be typed into the swatches one by one. A note after the upload ("only the colour numbers are kept: set the
   colours in the swatches") or a "Use this picture's colours" button would remove the surprise. Not changed: it is a
   design gap, not a bug.
2. **The level editor named a custom enemy by its internal id** when you pick it for placing ("Click on the map to
   place @j4npxf"). **Fixed** in `tools/editor/static/editor.js` (catalog click): it now says "Click on the map to
   place Wickwalker (example)". Checked in the page after a reload.
3. **No warning for `anim N` every frame on a DLC clone.** The guide's AI annex says the animation starts over each
   time on a clone, so an `anim 0` at a state's top level freezes it on its first frame. My first script did exactly
   that; the AI check said "OK" and the preview showed the same thing (the trace's animation time stayed at 0.017 s),
   but there is no warning. A warning like the one for `shoot` every frame would catch it. Not changed here
   (`hodlib/enemyai.py` was being edited by another session, and the page's warning scan must match it).
4. **The Enemy Maker's AI note for "play animation" is only for base-game enemies.** The sentence about "play
   animation" of the animation already playing doing nothing applies to base-game enemies; for clones it is the opposite
   (finding 3). The page shows it only for base-game enemies, which is right, but nothing says what clones do.
5. **The build log closes when the build ends** (the form is drawn again), so its lines can't be read afterwards; the
   status line and "Modules built for …" keep the result. Minor.
6. **New enemy saves at once** as "My <base>", before you name it, and the list keeps the old name until Save. Fine
   once you know it.
7. **"Start from…" needs an empty AI or a yes**: it asks before replacing an AI you have (correct). Changing a
   library enemy also asks before **Update from library** replaces a level's copy (correct).
8. The status bar at the bottom of the Enemy Maker spans only half the window at 1500 px wide (cosmetic).

Nothing had to be done outside the UI except drawing the art (any paint program would do; here a script).

## 7. Still to check in the game

- The Wickwalker walks, turns and stands on floors with `walls on` + `gravity on` on an R. Fish Man clone in "only my
  AI" (the engine's body box for the Fish Man; ENEMY_AI.md says Merman/Fish Head get it, not checked for this base).
- `attack 2` shows the attack frame and hurts; the fireball comes out at a sensible height and keeps its stock look.
- The repainted page and the 15 colours show in the game as in the preview; the bestiary entry and picture.
- Drops (Potion, Holy Water, Fire Demon soul) and the resistances.

## Files

- `docs/research/new_enemy_walkthrough/make_wickwalker_pages.py`: draws everything below.
- `f_FCfishman_wickwalker.png`, `wickwalker_palette.txt`, `wickwalker_frames_x6.png`, `wickwalker_portrait.png`.
- Screenshots `01`-`17` (16 PNGs; 12 was dropped).
- `guide_chapter.html`: this walkthrough as a chapter for the HoD Editor guide PDF.
- `projects/zz_test_new_enemy.json`: the test level; library entry `projects/enemies/tta9x.json`, modules in `projects/enemymods/DLL_TTA9X`.
