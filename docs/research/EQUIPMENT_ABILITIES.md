# Equipment abilities: every armour ability, where the game sums it and where it reads it

Static reading of Wrexxial v0.6.0 with title update 2 (`recomps/wrexxial/HarmonyRecomp/generated`, guest addresses),
2026-12-04, ability-grants session (Opus). Builds on `LUCK.md` (Appendix A) and `CHARLOTTE_DIVE_KICK.md`. Tags as in
LUCK.md: **[code]** read in the code, **[data]** read in the game's files, **[inferred]** not proved.

## 1. Where the ability total lives

- A guardset row (78 bytes) has its ability id as a u16 at `+14` (`8246E5F0` reads it) and its value as an s16 at
  `+44`. **[code]**
- **The sum.** `8245ABE8(r3 = the equipment object, player +0x9C8)` clears a record on its stack (`82459D78`) and,
  unless the status object's `vt+168` flag is set (the special state, LUCK.md §3), runs every worn slot through
  `8245DF78`; an armour row goes to `8245E2B0`, which adds the row's stats to the record's `+28..+44` and its ability
  to the record's ability part at `+96` (220 bytes) by the rule in §2. `8245AD10(r3 the equipment object, r4 the
  record)` then applies the stats (status `vt+244..+312`) and calls `8245B008(player, record +96)`, which copies the
  ability part into the status object (`vt+332` = `memcpy(stat +360, record +96, 220)`, dllCharlotte `831C4C08`).
  **[code]**
- **Who sums.** `8245ABE8` runs after every equip change (the equip setter `8245A400`), item pickups (`82460F40`),
  the special state's end, and the player's setup (`8244ECE0` and its neighbour). Entering the special state calls
  `8245AD10` with an empty record. **[code]** Another machine's copy of a player gets its record from
  `8245F690`, which fills it from signed bytes (`extsb`) and calls `8245B008` directly. These bytes are the
  owner's message type 2 (`8245F528`, ONLINE_SYNC_AND_DESYNC.md §1.2) **[code]**; the game sends it only at the
  start countdown and when the menu book closes, so the proxy sends it again after a mid-stage grant
  (B-online-midstage-abilities, 2026-12-08).
- **The readers.** `82452ED0(player, id)` (0 in the special state) and the status `vt+340(id)` both return
  `stat[+404 + 4 id]` (= record `+96 +44 +4 id`), ids 0-43 (`831C4C40`). **[code]**

## 2. How a worn row adds its ability (8245E2B0 from 8245EA94) [code]

- Ids 1-43 only. The value must be > 0, except ids 20, 21, 22, 27 and 30, whose value must be < 0; any other row's
  ability is skipped.
- Ids 10-14 and 18 add **1 per row** (a count), whatever the value.
- Id 1 keeps the **highest** value (record `+28`), id 2 the highest (`+36`), id 36 the highest (`+40`), id 30 the
  **lowest** (`+32`). Ids 7, 6, 9, 8 add into `+0`, `+4`, `+8`, `+12` (scaled by constants in `8245B008`, then status
  `vt+116..+128`). These ids are not in the `+44 + 4 id` array, so `82452ED0` reads 0 for them.
- Ids 24 and 25 call `8245ECE8(6, 18, -, 1, record)` / `(18, 6, ...)`: when the clock's hour is between the two
  (the online clock if there is one, else the PC's), the value is added to all five stats at record `+28..+44`.
- Every other id adds its value at `+44 + 4 id`.

## 3. Inventory (all base-game and DLC guardset rows, `guardset.dat` + installed `guardset_dlcNN.dat`) [data]

| Id | Worn on (value) | What the game says / does | Read by [code] |
|---|---|---|---|
| 1 | Winged Boots 50, Mercury Boots 20, Sonic Boots 60, Retro Boots 40, Fuma's Greaves 50 | running speed (highest counts) | record `+28` (not via 82452ED0) |
| 2 | Slick Boots 10, Slide Boots 40 | sliding (highest) | record `+36` |
| 3 | Spiked Boots 50 | kick damage | `82451758`; every character module's kick (e.g. dllCharlotte `831C4F80`) via vt+340 |
| 4 | Combo Boots 10 | kick damage per bounce | every character module's kick via vt+340 |
| 5 | Gambler Glasses 1 | shows drop chances | no reader found (the display) |
| 6 | Chaos Ring 2, Sage Ring 1, Robe Decollete 2, Fuma's Armor 3, Fuma's Helm 2, Bishamon Raiment 3 | MP recovery | record `+4` -> `8245B008` |
| 7, 8 | none | | record `+0`, `+12` -> `8245B008` |
| 9 | Healing Mail 1 | HP while walking | record `+8` -> `8245B008` |
| 10 | Soul Eater Ring (count) | soul drops | soul roll `82243248`; chests count worn rings themselves (`823AAD18`, max 2) |
| 11 | Gold Ring, Daikoku Raiment (count) | money luck | heart pickups count worn rings (`82382BA0`, from `823814D8` when hearts are full) |
| 12 | Master Ring (count) | mastery | `8245D008` |
| 13 | Miser Ring (count) | attack by wealth | no reader found |
| 14 | Thief Ring, Ebisu Raiment (count) | drop chances | item roll `82242F18` (LUCK.md §3.2); chests count worn rings (`823AAC68`, max 2) |
| 15 | Astral Ring 30 | HP instead of MP | every character module via vt+340 |
| 17 | Astral Brooch 1, Blood Cloak 1 | damage into MP / hearts | `8244BF10` (hurt) |
| 18 | Heart Brooch (count) | heart finds | heart pickups count worn brooches (`82382AF8`) |
| 19 | Hercules Ring 10 | ignore blows | `8244C6F8` |
| 20 | Fool's Tablet -10 (DLC) | | `8244DF80` |
| 21 | Skull Ring -10 | curse | `8244DF80` |
| 23 | Tough Ring 30 | shorter stun | every character module via vt+340 |
| 24 | Sunstone 2, Apollonian Ring 4 | stats by day | the stats (`8245ECE8`) |
| 25 | Moonstone 2, Artemisian Ring 4 | stats by night | the stats (`8245ECE8`) |
| 26 | Staurolite 10 | Cross sub-weapon | `82533878` |
| 27 | Feather Gear -20 | knock-back distance | `8244C6F8`, `82452198` |
| 28 | Impervious Mail 80, Impervious Helm 80 | blocks attacks | `8244BF10` |
| 29 | Ancient Armor 20 | damage = 20 % of max HP | `8244BF10`, `82452010` |
| 30 | Heavy Armor -20 | slower (lowest counts) | record `+32` |
| 31 | Benten Raiment 50 (DLC) | | `8245BCA8` |
| 32 | Spiked Mail 20 | | `8244A450` |
| 33 | Brilliant Mail 5, Retro Armor 8, Retro Helm 4, Retro Cloak 3 | sub-weapon strength | `82533878` |
| 34 | Fury Plate 50 | DEF when hurt | `8244BF10`, `82451AA8` (DEF) |
| 35 | Cape of Invisibility 5 | invisible | `82452F48`, `82453440` |
| 36 | Moonwalkers 20, Feather Boots 40 | backdash (highest) | record `+40` |
| 37 | Blessed Ankh 30 | recovery items | `8245B100` (item apply) |
| 38-40 | none | | `8244DCA0` (by index) |
| 41 | Dragon Helm 20 | frightens enemies | `8245F3C8` |
| 42 | Bloodstone 30 | blood healing | `82460B38` |
| 43 | Berserker Mail 50 | damage dealt and taken | `8244BF10`, `8245F478` |
| 16, 22 | none | | none found |

- **No per-character gate on an ability.** The boots' character mask 0x63F (CHARLOTTE_DIVE_KICK.md) only decides who
  may wear the boots; every character module, Charlotte's included, reads ids 3 and 4 from the total. **[code]**
- **Caps.** The drop roll has no cap on the Thief Ring count **[code]**; worn, it reaches 3 at most (two rings and
Ebisu Raiment) **[inferred]**. The chest counters stop at 2. **[code]**

## 4. The design (Opus): `hod.modifier{stat = "ability.<name or id>"}`

- **Copy the engine.** The proxy hooks `8245AD10` and, before it applies the record, adds each granted ability of
  that player to the record by the rule of §2 (calling `8245ECE8` itself for 24 and 25). The status copy, every
  reader of `82452ED0` / vt+340, and the record fields read by `8245B008` then see worn + granted, as for a second
  worn item. When a player's grants change (made, changed, withdrawn, expired, dropped with the stage), the proxy
  calls `8245ABE8` after that player's update, as an equip change does.
- **The counters that look at worn items** instead of the total (the chests' `823AAC68` / `823AAD18`, the heart
  pickups' `82382AF8` / `82382BA0`) are hooked too: a grant adds its count to their answer, under the chests' cap of 2.
- **Caps kept and added.** A count grant adds `floor(n)`, the total held at 6 (one per armour slot); a value is held
  at -127..127 (another machine's copy is filled from signed bytes). A grant of the wrong sign is skipped, as a worn
  row of that value is. In the special state nothing is added (the game adds no worn armour then either).
- **The boots' mask does not apply to a grant**: the mask is an equip permission, not part of the ability, and the
  script decides who gets the grant. A Spiked Boots grant on Charlotte makes her kick stronger (her module reads id 3).
- **Local players only.** Grants go into the owner's sum; other machines get the owner's record as for worn armour
  **[inferred]**. A grant on a remote copy is ignored.
- Stage rule like the other modifiers; the script withdraws it when the item comes off (the fused ring example).

## 5. What can't be granted, and why

- **Gambler Glasses (5) and Miser Ring (13)**: the total rises like any other, but no reader of it was found in the
  main image or the character modules; whatever shows the drop chances or scales attack by money may count worn
  items in code not found here. Owed: a game check.
- Ids 16, 22: no item and no reader. Ids 7, 8, 38-40: no item; granting them changes what their readers read, effect
  unknown.
- The Sunstone's day/night window is the game's clock check; a grant can't change the hours.
