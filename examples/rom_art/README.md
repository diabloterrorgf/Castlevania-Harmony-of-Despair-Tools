# Art from Dawn of Sorrow and Portrait of Ruin (`ds-sprite`)

`rom-sprite`'s `ds-sprite` source reads sprites from the player's own Dawn of Sorrow (`ACVE`), Portrait of Ruin
(`ACBE`) or Order of Ecclesia (`YR9E`) ROM (also the Japanese `ACVJ`, `ACBJ`, `YR9J` and the Korean `YR9K`). The mod carries no game art: the player's Mod Loader reads their ROM
at Start. Spec: `docs/research/ROM_ART_RECIPES.md` section 12; reference: `docs/HODMOD_REFERENCE_FOR_AI.md` 7.4.

The frame numbers, page files and sha256 values come from the ROM, so these examples are commands you run on your
own ROM, not finished mods. `tools/ds_sprite_info.py` reads the ROM on your PC and prints or writes everything the
recipe needs. Nothing from the ROM leaves your PC; the PNGs it draws are for you to look at.

**Status (2026-12-05):** checked on the USA and Japanese ROMs of all three games and Order of Ecclesia's Korean one, and
tried in the game (Soma's spin, Jonathan's walk and an Order of Ecclesia sprite as a host character's body). The helper reads Dawn of Sorrow
USA or Japan Rev 1, Portrait of Ruin USA or Japan (Rev 0 or Rev 1) and Order of Ecclesia USA, Japan or Korea; it
names the supported dumps when it refuses one. A recipe is made for the release you ran the helper on. Soma's high
jump is animation 10 (frames 164-175). If a step below stops with an error, the error names the address or file it
could not read.

## Dawn of Sorrow: the Hippogryph high jump

1. Find Soma's sprite and the files it needs:

   ```
   python tools/ds_sprite_info.py "Castlevania - Dawn of Sorrow (USA).nds" --player soma
   ```

   This prints the frame and animation counts, the `ds-sprite` source, and the resources files with their sha256.
   If Soma's sprite pointer is a buffer that the game fills while it runs, the helper stops and shows the player
   entry's file-name field. In that case, pass the sprite's address with `--sprite` (DSVEdit's sprite editor shows
   it), along with `--gfx-list` and `--palette`.

2. Find the high jump. The game has a "Hippogryph jumping" state. Draw animations until you find it:

   ```
   python tools/ds_sprite_info.py "<your ROM>" --player soma --anim 20 --png anim20.png
   ```

3. Write the recipe:

   ```
   python tools/ds_sprite_info.py "<your ROM>" --player soma --anim <N> --name hjump --recipe hjump.json
   ```

   `hjump.json` holds two things to paste into a hodmod (see
   [`../script_features/pc98_rusty_art/hodmod.json`](../script_features/pc98_rusty_art/hodmod.json) for the
   surrounding mod):
   - a `resources` block with an `nds-rom` source that accepts `ACVE` and takes each file by path and sha256;
   - a package `make` entry: a `rom-sprite` that packs the animation's frames into `p_hjump.opd`, using
     `opd/skill/rbc/p_rbc08.opd` as the container. Change its key to the folder (`"data/hjump/"`): the run also makes
     the pages and the palette, and a key that names only the `.opd` is refused.

   In a format 1 mod, `needs` must include `resources`, `packages` and `dos-convert`. In a format 2 mod (for OpenHoD)
   there is no `needs` and no package: keep the `resources` block, and write the recipe's `kind` and `params` as an
   entry of `art` (reference 2A.6). You can use `--frames 10,11,12` in place
   of `--anim` to pick single frames.

## Portrait of Ruin: Jonathan

```
python tools/ds_sprite_info.py "Castlevania - Portrait of Ruin (USA).nds" --list-players
python tools/ds_sprite_info.py "<your ROM>" --player jonathan --anim 0 --png jonathan0.png
python tools/ds_sprite_info.py "<your ROM>" --player jonathan --anim 0 --name jona --recipe jona.json
```

As on Order of Ecclesia, a Portrait of Ruin player's sprite is an `so/` file. When the table's sprite pointer is a
buffer, the helper finds the file through the player entry's asset index. In a format 1 mod, use `por-convert` in `needs`.

## The source by hand

```json
"sources": {"soma": {"format": "ds-sprite",
                     "sprite": {"ptr": "0x0222E478"},
                     "pages": ["sc/<page 0>.dat", "sc/<page 1>.dat"],
                     "palettes": {"ptr": "0x0222E47C"},
                     "code": ["arm9", 0, 1, 2, 3, 4, 5]}}
```

- `ptr` reads the address held at that RAM address; this example uses the sprite and palette fields of DSVEdit's
  Soma entry.
- `ram` names the address itself.
- `sprite` can also name an `so/` file.
- `code` lists only what the addresses are in. The helper works this out for you.
- Every `ftc/` file and the header range `{offset 0, size 512}` go into the resources block, as the helper lists them.
- Sounds: `rom-sound` with `"rom": "ACVE"` (or `ACBE`) takes `sdat-strm` and `sdat-wave` from the game's `.sdat`,
  as for Order of Ecclesia. Take the `.sdat` by the path in your ROM's file list.

# Art from the Castlevania NES games (`nes-sprite`)

`rom-sprite`'s `nes-sprite` source and `rom-icon` read the player's own Castlevania (USA, Rev A), Castlevania II:
Simon's Quest (USA) or Castlevania III: Dracula's Curse (USA) `.nes` file. Spec: `docs/research/ROM_ART_RECIPES.md`
section 14. `tools/nes_sprite_info.py` knows each game's characters as presets:

```
python tools/nes_sprite_info.py "Castlevania III - Dracula's Curse (USA).nes" --list
python tools/nes_sprite_info.py "<your .nes>" --preset sypha --png sypha.png
python tools/nes_sprite_info.py "<your .nes>" --preset sypha --frames 1-12 --name sypha --recipe sypha.json
python tools/nes_sprite_info.py "Castlevania (USA) (Rev A).nes" --preset items --icons 80:100,43:101 --recipe icons.json
```

The first `--recipe` writes a `resources` block (an `nes-rom` source that accepts the game by its body's sha256 and
takes the whole body) and a package `make` entry (`rom-sprite`, the frames packed into `p_sypha.opd`; change its key to
the folder, `"data/sypha/"`). In a format 1 mod,
add `resources`, `packages` and `cv3-convert` to `needs` (`cv1-convert` / `cv2-convert` for the other games). The `--icons` form writes
a `rom-icon` overlay on `icon00_sub.dds` instead: give it the `expect_sha256` of the sheet (`hodtools build-hashes`),
and put `file-overlay` in `needs`. In a format 2 mod, use both recipes as `art` entries, without `needs`; leave `sheet` and
`cell` out of the icons, and name the entry in the item's `icon`.

Sounds from the NES games: `rom-sound` with `{"format": "nes-sound", "sound": N}` plays sound N with the game's own
sound driver (effects and songs share the numbers). List them and listen first:

```
python tools/nes_sound_info.py "<your .nes>" --list
python tools/nes_sound_info.py "<your .nes>" --wav 11 --out whip.wav
```

The resources block is the one `--recipe` writes above (the whole body). The Castlevania Double Pack's two games read
their songs with `m4a-song` too (`"rom": "BXKE-ACH"`, `"BXKE-A2C"`, `"BXKP-..."`; the whole 16 MB cart).
