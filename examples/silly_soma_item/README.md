# Prismatic Plodders (a silly example item)

Boots for **Soma only**, sold in the lobby shop for 1 gold. While Soma wears them:

- his jumps reach **half their height**;
- **every stat** the engine can change (STR, INT, DEF, LCK, ATK) **drops by 1**;
- his body **pulses through the rainbow**.

Take them off and all of it goes back. It is an example for mod makers, not a Mod Loader default: add it yourself
with the Mod Loader's Add.

It is a **format 2** mod (no slot numbers, docs/HODMOD_REFERENCE_FOR_AI.md section 2A), so it runs on **OpenHoD only**,
and its script runs as `api 2`: the boots and Soma are values found by name (`hod.item("plodders")`,
`hod.character("game:character/soma")`), never numbers. Saves keep the boots by their UUID, the same one the format 1
version had.

## Files

| File | What it is |
| --- | --- |
| `hodmod.json` | The manifest (format 2): one armour item, `plodders`, a copy of the game's Sandals (`"copy_of": "game:armor/sandals"`, made on your PC from your own file), with its shop price, name and description; Soma's `equips` (only he may wear it); the `scripts` and `data` |
| `main.lua` | The script: what the boots do, and the pattern that keeps it working across stages |
| `settings.json` | The numbers: who the effects are for (`character`, `"game:character/soma"`), `jump_height` 0.5, `stat_change` -1, the stats, the rainbow colours and how long one cycle takes |

Pack it with `hodtools pack examples/silly_soma_item -o plodders.hodmod` (it runs the Mod Loader's own checks)
and check it with `hodtools check plodders.hodmod`.

## How it works

- **Jump:** `hod.modifier{stat = "jump", scale = s}` scales the take-off speed. The height goes with the square of the
  speed, so half the height is a scale of `sqrt(0.5)`, about 0.71.
- **Stats:** one `hod.modifier{stat = ..., add = -1}` per stat.
- **Rainbow:** `hod.body_override(p, {tint = {colours..., period = seconds}})`. The engine blends from each colour to
  the next and multiplies the result into the colour the game draws the body with, so it needs no call per frame and
  the game's own flashes still show. `hod.body_override(p)` with no options clears it.
- **Kept across stages:** the `equip` event fires only for a change (boots already worn when a stage starts send
  nothing), and rules made after the mod's load are dropped when a stage clears. So the script checks what Soma wears
  in `after_update`, forgets what it made at `stage_start`, and makes it again on the next update. Taking the boots off
  withdraws exactly the handles it made (`hod.withdraw`), so other items' modifiers on the same stats keep working.

## Offline test

`hodtools test examples/silly_soma_item` runs `tests/wear.json` without the game (behaviour API 2: the offline
runner built with OpenHoD's engine). `equip.3` is the body slot, and `"plodders"` puts the boots there by name.

Tried in OpenHoD: Soma buys and wears the boots (tint, halved jump, stats -1), and nobody else can.
