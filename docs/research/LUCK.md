# How Luck (LCK) works in Castlevania: Harmony of Despair

This report comes from static analysis of the game code (the TU2 build that harmonyrecomp runs) and the game's data files. The game was never run. Every claim has a confidence tag:

- **[code]**: read directly from the game's instructions.
- **[data]**: read directly from a shipped data file.
- **[inferred]**: a reasonable reading that the code does not fully prove.

---

## 1. Short version for players

- **The Luck the formulas read** is your character's base LCK, plus the LCK on your equipment, plus any temporary LCK effect. The decimal part is dropped. **[code]**
- **Enemy item drops.** Each point of LCK adds **+1 to a drop chance that counts in thousandths**. So 10 LCK adds about one percentage point to every item drop chance. It is a flat addition, not a multiplier. **[code]**
- **Thief Ring.** Each Thief Ring you wear applies *(chance + 5) × 1.5* once more. It boosts both the rare and the common drop, not only the rare one. **[code]**
- **There is no cap and no floor**, except that a chance at or above 100% always drops. **[code]**
- **The dice are uneven.** Because of how the game builds its roll from random bytes, every item drop chance gets roughly **+0.4 to +1 percentage point for free**, mostly at the low end. A listed 0.5% drop is really about 1.3%. **[code + maths]**
- **Rare is rolled first, then common.** If the rare roll wins, the common roll never happens. If the enemy has *no* rare item but its rare chance is above zero (most enemies have 2%), a winning rare roll gives **nothing at all**. Luck makes this empty win more likely too. **[code + data]**
- **You only get drops your character can equip or use.** If the rare item is not usable by your character, the game skips the rare roll and rolls the common item. **[code]**
- **In co-op, your own Luck counts on your own console.** The drop function always takes the first local player, not the killer or the host. **[code]**
- **Charlotte learning a spell:** chance = **base rate for the spell's rank + LCK × 0.1%**, rolled once per projectile. The LCK is the full total, so equipment LCK counts: a Thief Ring's +10 LCK adds +1 percentage point. The ring's extra drop boost (*(chance + 5) × 1.5*) does not apply here. **[code]**
- **Money:** enemies have no money field and Luck never touches money from enemies. The Gold Ring's ability (id 11) is never read anywhere in the code we searched. **[code/data]**

---

## 1a. The formulas at a glance

**LCK** below always means the total: base LCK + LCK from equipment + timed LCK effects, rounded down.

**Charlotte learning a spell, per absorbed projectile:**

> Learn chance = spell's base rate + 0.1% × LCK (at most 100%)
>
> Base rate by spell rank: rank 1 = 15%, rank 2 = 12%, rank 3 = 8%, rank 4 = 2%, rank 5 = 0.5%.

**Shanoa absorbing a glyph:**

> Absorb chance = glyph's base rate + 0.1% × LCK (at most 100%)
>
> Base rate by glyph rank (5 × the spell rate): rank 1 = 75%, rank 2 = 60%, rank 3 = 40%, rank 4 = 10%.

**Enemy item drop (rare and common, each on its own):**

> Threshold = listed chance (in thousandths) + LCK
>
> For each Thief Ring worn: threshold = (threshold + 5) × 1.5, rounded down
>
> Drop chance ≈ threshold ÷ 10 %, plus a little extra from the uneven roll (see 3.2)

The rare item is rolled first. If it drops, the common item is not rolled.

**Soul drop (Soma):** the same as an item drop, with Soul Eater Rings in place of Thief Rings.

**Examples:**
- Charlotte (LCK 5) with a Thief Ring (+10 LCK) has LCK 15. Deathscythe: 0.5% + 1.5% = **2.0%** per projectile.
- Peeping Eye's Gambler Glasses at LCK 50, no rings: 5 + 50 = 55 thousandths ≈ 5.5% (6.17% with the uneven roll).

---

## 2. What the player sees versus what the code uses

The player's stat block (pointer at status object `+0x58`) holds three separate sets of the five attributes (STR, INT, CON, MND, LCK). LCK is always the fifth one.

| Offset | Meaning | Where it comes from | Confidence |
|---|---|---|---|
| `+0x4C..+0x5C` (LCK at `+0x5C`) | **Base** stats | `player_default.def`, per character (see the table below), copied in by status vtable `+36` | [code][data] |
| `+0x60..+0x70` (LCK at `+0x70`) | **Equipment** totals | Sum over 15 equipment slots of each item's `guardset` attribute fields (`+46..+54`: STR, INT, CON, MND, LCK; LCK at `+54`) | [code] |
| `+0xE8..+0xF8` (LCK at `+0xF8`) | **Timed effects** | Sum over a list of active timed effects (112-byte entries), rebuilt every tick | [code] (what creates the entries: [inferred]) |

**The LCK the formulas read is `trunc(base + equipment + timed)`.** The function is `sub_822300F0`: status vtable `+796` (equipment + timed) plus vtable `+724` (base).

The game has no levels, so base LCK never grows. HoD's status screen most likely shows this same total. We did not trace the menu code, so that part is **[inferred]**.

Base LCK by character (`player_default.def`, record byte `+0x26`) **[data]**:

| Character | STR INT CON MND **LCK** (file order) |
|---|---|
| Soma | 5 5 5 5 **5** |
| Alucard | 6 5 5 5 **4** |
| Jonathan | 5 3 7 4 **6** |
| Shanoa | 5 6 5 6 **3** |
| Charlotte | 4 7 3 6 **5** |
| Axe Armor | 0 0 0 0 **0** |

The fifth value is LCK. The first four follow the copy order into the stat block: STR, INT, CON, MND. That order was seen in game on 2026-12-07 (C-proxy-con-mnd: the status page's CON and MND match `p.con` / `p.mnd`, and the Royal Crown raises INT, the second field), so it is **[game]**. The DLC characters' values are not in this file.

Equipment LCK examples (`guardset.dat`, s16 at `+54`) **[data]**:

| Item | LCK |
|---|---|
| Thief Ring | +10 (and the rare-finder ability, id 14) |
| Three 7s | +7 |
| Lucky Charm | +1 |
| Skull Necklace | −1 |

**Special state.** When the status flag `+0x138` is set, all stats are replaced by a zeroed record. Then LCK is 0 and every ability (including Thief Ring) reads as 0. This is most likely the "dead / skeleton" state in co-op, but that is **[inferred]**. Soul drops are blocked in this state as well. **[code]**

---

## 3. Enemy item drops

### 3.1 Data (EnemyParam.dat, records of 0x60 bytes after a 12-byte header) [data]

| Offset | Field |
|---|---|
| `+0x1C` u32 | Common item, as `type<<16 \| index` (0 = none) |
| `+0x20` u32 | Rare item (0 = none) |
| `+0x24` u32 | Soul (Soma only), as type<<16 \| index |
| `+0x2C` u16 | Soul chance, in 1/1000 |
| `+0x46` u16 | **Common chance, in 1/1000** |
| `+0x48` u16 | **Rare chance, in 1/1000** |
| `+0x18` u32 | Points per kill (added unchanged to a counter; no Luck involved). It is not EXP, because HoD has no levels. |

### 3.2 The roll (sub_82242F18, called from the death handler sub_82247990) [code]

```
P      = first LOCAL player (sub_8245CCE8)
L      = trunc(P.LCK)                  (base + equipment + timed)
N      = trunc(P.ability[14])          (Thief Ring count; 0 in the special state)
boost(x): repeat N times:  x = trunc((float(x & 0xFFFF) + 5.0) * 1.5)

-- rare --
if rare_chance > 0 and canUse(rare_item, P.character):
    r = Roll1000()
    if r < boost(rare_chance + L):
        drop rare_item  (if rare_item == 0: drop NOTHING, and common is not rolled)
        stop
-- common --
if common_chance > 0:
    r = Roll1000()
    if canUse(common_item, P.character) and r < boost(common_chance + L):
        drop common_item
```

- **Roll1000()** takes `x` = the next output of the enemy's own random generator and returns `((x & 0xFF) + (x >> 24)) * ((x >> 16) & 0xFF) mod 1000`. This is not uniform. Value 0 comes up 1.05% of the time instead of 0.1%. Low thresholds therefore succeed more often than they read:

| Threshold T | Naive T/10 | Real chance |
|---|---|---|
| 1 | 0.10% | 1.05% |
| 5 | 0.50% | 1.33% |
| 20 | 2.00% | 2.66% |
| 50 | 5.00% | 5.66% |
| 100 | 10.00% | 10.48% |
| 300 | 30.00% | 30.54% |
| 500 | 50.00% | 50.48% |

  These are exact, assuming the generator state is uniform (full-period LCG), computed over all 2^24 byte combinations.
- **The random generator** is one per object. The game looks it up by the object's handle (`enemy+4`) in a map at `[0x8291DA08]`. It is an LCG: `s = s*0x6C078965 + 1`, and the default seed is 5489. Each object's generator is re-seeded with `session_seed + handle + 1` (`sub_825BE878`), so every console uses the same random sequence. **[code]**
- **canUse** (`sub_823C98B0`) tests the item's character bitmask (`1 << (charId-1)`) in its set record:

  | Set | Mask offset |
  |---|---|
  | weaponset | +52 |
  | guardset | +16 |
  | subweaponset | +30 |
  | soulset | +8 |
  | learning, glyph and the other sets | +42 |

  Money, special items and "none" always pass. One consumable (useset #62) passes only for characters 8 and 9.
- **Integer or float:** the chance, LCK and threshold are integers. Only the Thief Ring step is float, truncated toward zero. **[code]**

### 3.3 Whose Luck counts in co-op

`sub_8245CCE8` returns the first of up to 6 player slots whose control type (`player+2352`) is 1, which means local to this console. It ignores who killed the enemy, and the host has no special role. Drops are decided on each console using that console's own player, and the result is stored on the enemy at `+0xF398`. **[code]**

That each player therefore sees their own drops is **[inferred]**. We did not trace the networking.

### 3.4 Worked examples (real enemy data)

The roll uses real (uneven-dice) odds. "Rings" means the number of Thief Rings worn; one row per Luck value.

**Peeping Eye** (`eye`): common Monocle 50‰, rare Gambler Glasses 5‰

| LCK | Rings | Rare threshold | P(Gambler Glasses) | Common threshold | P(Monocle) |
|---|---|---|---|---|---|
| 0 | 0 | 5 | 1.33% | 50 | 5.58% |
| 50 | 0 | 55 | 6.17% | 100 | 9.84% |
| 100 | 0 | 105 | 11.18% | 150 | 13.72% |
| 255 | 0 | 260 | 26.64% | 305 | 22.94% |
| 0 | 1 | 15 | 2.20% | 82 | 8.71% |
| 50 | 1 | 90 | 9.59% | 157 | 14.68% |
| 100 | 1 | 165 | 17.07% | 232 | 19.67% |
| 255 | 1 | 397 | 40.26% | 465 | 28.19% |
| 100 | 2 | 255 | 26.21% | 355 | 26.67% |
| 255 | 2 | 603 | 61.09% | 705 | 27.66% |

**Axe Knight** (`axe_am`): common Axe 80‰, rare Shaman Shield 20‰

| LCK | Rings | P(Shaman Shield) | P(Axe) | P(nothing) |
|---|---|---|---|---|
| 0 | 0 | 2.66% | 8.24% | 89.10% |
| 50 | 0 | 7.58% | 12.60% | 79.83% |
| 100 | 0 | 12.43% | 16.15% | 71.42% |
| 255 | 0 | 28.10% | 24.55% | 47.35% |
| 255 | 2 | 64.33% | 27.75% | 7.92% |

**Zombie** (`zombi`): common Hobo's Clothes 40‰, *no* rare item but rare chance 20‰. Here the "rare" win is an empty drop:

| LCK | Rings | P(empty, rare roll won) | P(Hobo's Clothes) |
|---|---|---|---|
| 0 | 0 | 2.66% | 4.43% |
| 50 | 0 | 7.58% | 8.87% |
| 100 | 0 | 12.43% | 12.69% |
| 255 | 0 | 28.10% | 21.65% |

The common item still always gains from Luck, but less than it would without the empty rare roll in front of it.

These rows assume the item is usable by your character. If the rare item is not usable, its row is 0 and the common item uses the full single-roll chance.

### 3.5 Soul drops (Soma only) [code]

Soul drops use the same formula, in `sub_82243248`:

- Threshold: `boost(soul_chance + L)`.
- The boost count comes from **ability 10 (Soul Eater Ring)**, not 14.
- The roll happens only if the character id is 1 (Soma), status `+0x134` is 0, and the special-state flag is clear.
- The soul's global id is `0x673 + EnemyParam[+0x26]`.

---

## 4. Charlotte's spell learning

### 4.1 What makes an attack learnable [code]

1. The enemy's shot object carries a learningset item id (type 8, global `0x745 + n`) at **shot `+280`**. Each spell's shot constructor stores it. A scan for that store found constructors carrying 14 different base-game spells (marked \* in 4.3), for example:

   | Constructor | Spell (learningset index) |
   |---|---|
   | sub_824FD480 | Thunderbolt (13) |
   | sub_824F9FA0 | Demonseed (10) |
   | sub_824EFF68 | Deathscythe (16) |
   | sub_824DA258 | Fireball (8) |

2. The hit must arrive through Charlotte's hit-handler path with hit flag bit 0 and box attribute `0x10` (`sub_8244B258`). Otherwise it becomes normal damage. That this box is her absorb/guard box is **[inferred]**.
3. In `sub_8244B838`:
   - Charlotte's control type is not 2.
   - Status vtable `+1060` returns true for argument 16 (the absorbing state, **[inferred]**).
   - The game mode is not 2.
   - The shot's flags `& 0x18` are set.
   - `sub_82452CD0` finds no conflicting active box.
   - The shot's id (`+164`) is not already in the player's recent-absorb list at `+2712` (up to 32 entries). **Each projectile gets one try.**

### 4.2 The chance (sub_823CA1E8) [code]

```
rank   = learningset[n] u16 at +56, clamped to 5
base   = {15, 1500, 1200, 800, 200, 50}[rank]      (table at 0x821D4924, in 1/10000)
roll   = next value of Charlotte's own random generator
learn if (roll mod 10000) < 10 * trunc(Charlotte.LCK) + base
```

On success the spell is added to her inventory (`sub_82459050`) and she enters state 386. On failure she enters state 383. `Charlotte.LCK` is the full total from `sub_822300F0` (base + equipment + timed, the same function the drop roll uses), so LCK from equipment counts: a Thief Ring's +10 LCK adds 100/10000 = +1 percentage point. Ring abilities (such as the Thief Ring's drop boost, ability 14) do not enter this formula. There is no cap: at LCK 850 or more, everything is learned.

### 4.3 Charlotte's spells by rank (learningset.dat, rank at `+56`) [data]

**Learn chance per projectile = base rate + 0.1% × LCK** (at most 100%).

| Rank | Base rate | Spells |
|---|---|---|
| 1 | 15% | Heal, Summon Skeleton\*, Featherblades, Sickle Moon\*, R. Fireball (DLC), R. Summon Skeleton (DLC) |
| 2 | 12% | Fireball\*, Poison Spores, R. Deathscythe (DLC) |
| 3 | 8% | Nightmare, Summon Gunman, Raging Fire\*, Splash Needle, Flame Shot\*, Ice Fang\*, Thunderbolt\*, Delta Spark\*, Energy Flow, Ghost Chaser\* |
| 4 | 2% | Acidic Bubbles\*, Piercing Beam, Ice Needle, Demonseed\*, Hellfire\*, Dark Inferno\* |
| 5 | 0.5% | Deathscythe\* |

\* An enemy attack that carries this spell was found in the code (a shot constructor storing its id at shot `+280`), so Charlotte can learn it by absorbing that attack. The unmarked spells were not found on any enemy attack. They may come from chests or drops, or the search missed them. The three DLC spells were not searched. The rate only matters for spells learned from an attack. **[code, partial search]**

The same chances at sample LCK values:

| Rank | Base | LCK 0 | LCK 5 (Charlotte base) | LCK 15 (base + Thief Ring) | LCK 50 | LCK 100 | LCK 255 |
|---|---|---|---|---|---|---|---|
| 1 | 15% | 15.0% | 15.5% | 16.5% | 20.0% | 25.0% | 40.5% |
| 2 | 12% | 12.0% | 12.5% | 13.5% | 17.0% | 22.0% | 37.5% |
| 3 | 8% | 8.0% | 8.5% | 9.5% | 13.0% | 18.0% | 33.5% |
| 4 | 2% | 2.0% | 2.5% | 3.5% | 7.0% | 12.0% | 27.5% |
| 5 | 0.5% | 0.5% | 1.0% | 2.0% | 5.5% | 10.5% | 26.0% |

The rate is per spell. Nothing in the formula depends on the enemy.

### 4.4 Shanoa's glyphs by rank (glyphset.dat, rank at `+56`) [code][data]

`sub_82230300` (enemy glyph object) calls the same `sub_823CA1E8`. The glyph id is `0x80D + idx`, and the LCK is that of the absorbing player. For glyphs (item type 9) the base is multiplied by **5**. Luck is not multiplied.

**Absorb chance = base rate + 0.1% × LCK** (at most 100%).

| Rank | Base rate | Glyphs |
|---|---|---|
| 1 | 75% | Ignis, Grando, Magnes, Acerbatus (DLC) |
| 2 | 60% | Fulgur |
| 3 | 40% | Nitesco, Luminatio (DLC) |
| 4 | 10% | Globus (DLC) |

Which glyphs can actually be absorbed from enemies was not checked. The rate applies only when one is.

| Rank | Base | LCK 0 | LCK 3 (Shanoa base) | LCK 13 (base + Thief Ring) | LCK 50 | LCK 100 | LCK 255 |
|---|---|---|---|---|---|---|---|
| 1 | 75% | 75.0% | 75.3% | 76.3% | 80.0% | 85.0% | 100% |
| 2 | 60% | 60.0% | 60.3% | 61.3% | 65.0% | 70.0% | 85.5% |
| 3 | 40% | 40.0% | 40.3% | 41.3% | 45.0% | 50.0% | 65.5% |
| 4 | 10% | 10.0% | 10.3% | 11.3% | 15.0% | 20.0% | 35.5% |

---

## 5. Other places Luck matters (found while tracing, briefly checked)

- **Treasure chests** (`sub_823A8CD0` and `sub_823AA6D8`) use the local player's LCK, clamped to 0..300. **[code]** Each loot entry's weight `w` changes as follows:
  - **Types 0, 3–5, 7–12:** `w = w + LCK`, then once per Thief Ring (max 2): `w = (w+20)*12/10`.
  - **Souls:** the same, but counting Soul Eater Rings.
  - **Money and consumables (types 1, 2, 13, 14):** `w = w / {1, 2, 4}` by total rings worn (0 / 1 / 2 or more), minimum 1.

  The pick is a random number in `[0, max(Σw, 10000))`. **[code]** Whatever is left over goes to a fallback entry, which is **[inferred]**.
- **Status-effect check** in `sub_8244BF10` is also luck-based. **[code]** It passes when `(roll mod 10000) < 10*LCK + ability[28]*k`. Ability 28 is on Impervious Mail. That this is resistance to a status ailment is **[inferred]**.

---

## 6. Where the code disagrees with common belief

Public HoD-specific sources are thin. The Castlevania wiki only says higher Luck makes certain drops more likely. In Order of Ecclesia, the Thief Ring is described as a rare-drop booster. Compared with that, the code shows:

1. Luck is a **flat +0.1 percentage point per point** on each drop, not a percentage multiplier.
2. The Thief Ring boosts **both** rare and common drops, and two rings stack.
3. **Drop chances are not what the data lists**, because the roll is uneven. Tiny listed chances are 2–3 times higher in practice.
4. An enemy with an empty rare slot can still "win" its rare roll and drop nothing. This affects most of the base game's enemies, since nearly all list a 20‰ rare chance.
5. Charlotte's learning depends only on total Luck (equipment LCK included) and the spell's rank. It does not depend on the enemy, and the Thief Ring's drop boost does not apply to it.

Sources:

- [Castlevania Wiki – LCK](https://castlevania.fandom.com/wiki/LCK)
- [Castlevania Advance Collection discussion (Steam)](https://steamcommunity.com/app/1552550/discussions/0/3155328042348232208)

---

## Appendix A: addresses and offsets (TU2 main image; DLL addresses are dllCharlotte TU2 unless noted)

| What | Where |
|---|---|
| Item drop roll | `sub_82242F18`; result stored at `enemy+0xF398` (62360) |
| Soul drop roll | `sub_82243248`; result at `enemy+0xF39C` |
| Death handler calling both | `sub_82247990` (call at `0x82247B78`) |
| First local player | `sub_8245CCE8` (slots at `[0x8291D978]+20`; `player+2352 == 1`) |
| Handle → object | table `[0x8291D9F0]+172`, 16-byte entries |
| Effective LCK | `sub_822300F0` = status vt+796 + vt+724 |
| Other effective stats | `sub_82452658`, `sub_824526D0`, `sub_82451AA8`, `sub_82452198` |
| Ability value | `sub_82452ED0(player, id)` → status vt+340 = `stat[+0x194 + 4*id]` (44 abilities); 0 when vt+168 flag is set |
| Ability ids | 5 Gambler Glasses, 10 Soul Eater Ring, 11 Gold Ring, 12 Master Ring, 13 Miser Ring, 14 Thief Ring, 15 Astral Ring (guardset u16 `+14`; value u16 `+44`) |
| canUse | `sub_823C98B0(globalId, charId)`; char id from status vt+576 (Charlotte = 7) |
| Item type base table | `0x821D4878` (types 0..15) |
| Rarity rank getter | `sub_823C9ED8` (weapon `+144`, guard `+72`, sub `+64`, soul `+58`, learning/glyph `+56`) |
| Learn/absorb chance | `sub_823CA1E8(globalId, roll, lck)`; base table `0x821D4924` = 15, 1500, 1200, 800, 200, 50 |
| Charlotte learning | `sub_8244B838` (from hit handler `sub_8244B258`); learnability check `sub_82452CD0` |
| Glyph absorb | `sub_82230300` |
| Chest weights | `sub_823AA6D8`; LCK cached by `sub_823A8CD0`; ring counters `sub_823AAC68` (14), `sub_823AAD18` (10) |
| Random generator object | vtable `0x821F68AC`; next = `sub_826064A0` (`s=s*0x6C078965+1`); seed = `sub_82668F08`; reset = 5489 (`sub_82606478`) |
| RNG map / lookup | `[0x8291DA08]`; `sub_825C09A8(&key)`; create `sub_825C0558`; reseed all `sub_825BE878`; range `sub_825C08C8` |
| Float constants | `0x821D8700` = 5.0, `0x821C67C8` = 1.5 |
| Stat block | status `+0x58`: base `+0x4C..+0x5C`, equipment `+0x60..+0x70`, timed `+0xE8..+0xF8`, abilities `+0x194`, special flag `+0x138` |
| Base stats source | `player_default.def` bytes `+0x22..+0x26` → char info `+692..+708` (`sub_8245D4A8`) → `sub_8245CE90` → status vt+36 (base `831C3120`, TU2 `sub_831C3148`) |
| Equipment stats | `sub_8245ABE8` → `sub_8245DF78`/`sub_8245E2B0` (guardset `+46..+54` → record `+28..+44`) → `sub_8245AD10` (vt+244..+260) |
| Timed effects | `sub_831C6A00` (TU2) sums 112-byte entries (vector at stat `+580`) into `+0xDC..+0x12C` |
| Charlotte status vtable | base DLL `0x831B2EA0` (TU2 getters are the same code, shifted by about +0x88) |

## Appendix B: method and limits

- **Main code:** the TU2 assembly embedded in `generated/default/*.cpp`, plus the guest image `work/re/default_image.bin`, which holds the constants and tables.
- **Charlotte vtable:** read from a base (non-TU) `dllCharlotte.dll` decrypted into the scratchpad. Each getter we relied on was checked against its TU2 equivalent in `generated/dllcharlotte`: `sub_831C4658`, `sub_831C4378`, `sub_831C4C40` and `sub_831C3148`.
- **Not traced:**
  - the Gambler Glasses display;
  - what creates timed LCK effects;
  - DLC characters' base LCK;
  - DLC EnemyParam files (the same code applies to them);
  - networking of drop results.
- **Probabilities** assume the random generator state is uniform when the roll happens. The rare and common rolls are treated as independent.
