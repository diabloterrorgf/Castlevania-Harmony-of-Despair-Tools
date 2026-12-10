# Item events: consumables, held items, pickups (RE + proposed `item_use` / `pickup`)

Static reading only, 2026-11-30 (Opus; no game run, no code changed). Source: Wrexxial HarmonyRecomp v0.6.0
generated code (`recomps/wrexxial/HarmonyRecomp/generated/Default/harmonyrecomp_recomp.N.cpp`, cited `recomp.N:line`;
functions are `DEFINE_REX_FUNC(sub_X)`). Labels: **CONFIRMED** read in code; **INFERRED** follows from code but not
read end to end; **RUN** needs a game check (§6). Player fields as in `CAST_EQUIP_ANIM_DRAW_MENU_RESEARCH.md`
(+4 handle, +0x924 / 2340 character object, +0x930 / 2352 control (1 = local), +0x9C8 / 2504 equipment object,
+0x9CC / 2508 inventory object). Item ids decode to (type, index) by the base table at 0x821D4878 (`823C8BE8` gives
the index); types as in `ITEM_SLOTS_SPEC.md` (1 money, 2 hearts, 3 weapon, ..., 6 soul, 9 glyph, 13 consumable,
14 special).

Why: the `cast` event (hook 8244CA98) sees weapons, subweapons, spells and glyphs, but not consumables (no cast kind),
held items, or items picked up in a stage. Mod items such as "a sweet that gives a timed jump boost" need both.

---

## 1. Using a consumable

### 1.1 The button path (CONFIRMED)

`82448F08(player)` (recomp.20:32668, 0x104 words), called from the player update `82446AD8` (vtable; it also calls
`8244FFF8`). Steps:

1. Returns at once unless `player+2352 == 1` (**local player only**) and the character's vt+168 and vt+156 checks
   are 0 (dead / unable; the same pair every item path tests).
2. `char vt+1084` returns the input record; bit `0x800` of its word 0 must be set (`rlwinm r11,r11,21,31,31`; the LT-held bit, so LT is the item button; 0x400 here before 2026-12-06 was a misread).
3. Item = equipment word 14 (`*(player+2504) + 56`, the consumable slot), count = equipment `+76`. It goes on only
   when the item's type is 13 and the count is not 0.
4. If `player+2852 & 4` → **`8245B100(equipment, item, 1)`** (call at 0x82448FDC, lr 0x82448FE0).
5. Then, if `player+2380 < 1`: refreshes the item HUD object kept at `player+2968` (type 7: its timer reset), or
   creates one (`825A1210(owner handle, index, count)`, 24-byte pool object).

`player+2852` bit 4 is set only by player message **261** (`82460F40`, recomp.21:21447: `msg type 261 → +2852 |= 4`).
`825A1210` builds a sub-record whose +12 is 261 (recomp.33:65444), so the HUD object most likely posts 261 back
when its prompt finishes. So the "use" happens a frame or more after the press, while the button is still held.
**INFERRED** (who posts 261 was not found as a literal; RUN check 2).

**The confirm press (2026-12-06, code + game).** The item HUD is a UI widget (vtable `0x821F40E4`; its record at
HUD+16, the 261 sub-record at HUD+20). It does not post 261 on a timer: its base update `825A0B90` takes a confirm
press, and only when all three of these hold:
- vt+12 (`825A0E48`) is true;
- vt+16 (`825A00C0`) is true. It is true only when the float at `*(widget+12)+128` equals 0.2 (constant
  `0x82103D38`): an appear animation of 0.2 s that has to finish [code; "animation" is inferred from the value];
- vt+20 (`825A00E8`) is false.

The press itself is subject to these:
- `8245CCE8` and then `8245CD58` return non-null (the second gives the player: its +2380 and +2356 are read next);
- the player's `+2380 < 1`, pad index `+2356` in 0..3;
- `8259ECA0(code, pad)`, a press edge; `code` is widget record +96, which `825A0970` sets from an options byte,
  `*(82223348()) + 4127`, through the table `0x821D4740` and a switch.

The code itself is a setting. Which button it names on the 360 layout was not read: the game evidence below points
to RT. `player+2852` is cleared every frame (`stw r30,2852(r31)`, recomp.20:28669), and the timer start value at
`0x821030C4` is 0.0.

Game evidence, Game-sense act runs 2026-12-06:
- The HUD handle (+2968) appears 31-47 ms after LT alone [game], so LT (bit 0x800) makes the HUD.
- With RT tapped 200 ms after LT, about 3 of 8 presses used the item. With LT held 1.5 s, the HUD stayed up and no
  261 came.
- So RT, pressed after the HUD is ready (about 230-250 ms after LT), is the confirm. It came 30-50 ms early, and
  only frame jitter let it count. The 11-30 runner 5 U1 (LT 250 ms, then RT) worked.
- Game-sense now waits for the HUD plus 0.3 s, then taps RT. The live check of this is owed (T-sense-item-use-input).

### 1.2 The effect: `8245B100(equipment r3, item id r4, from_use r5 byte)` (CONFIRMED)

recomp.21:7047, size 0x8B8 (the next function starts at 8245BCA8). The player is found from `equipment+104` (handle →
object). It returns 0 at once when the character's vt+156 or vt+168 check is set. Then it switches on the item's
type:

| type | what it does |
| --- | --- |
| 2 (hearts) | `8245BCA8(equipment, item)` (heart pickup → MP, the known `mp_gain` "hearts" source) |
| 13 (consumable) | the block below |
| 14 (special) | specials (when `from_use` is 0, `82224060(5000)` first: a score add, INFERRED) |
| anything else | returns 0 |

**Consumable block** (index `i = 823C8BE8(item)`, row = `8246D8E8(useset, i, 58)`):

- When `from_use == 0` (a pickup), it first calls `82224060(...)`. That is a score add, nonzero only when
  `game+4024 == 2` (a stage mode, INFERRED).
- **Index 62 is special:** `82449240(player)` and return. 82449240 is local only. It reads a level from save byte
  7503 (high nibble, 1-9), checks MP, spends it (char vt+148), and **casts** `8244CA98(player, index 2, kind 5 = spell,
  sub 0, slot 0, level)`. So the existing `cast` hook already sees it, as (spell, 2). Nothing is consumed in
  8245B100 for 62. `LUCK.md` notes that row 62 is usable only by characters 8 and 9.
- **Row kind** `r24 = 8246EF98(i)`. Kinds 0 and 2 run the HP part, kinds 1 and 2 the MP part, kind 3 inverts the
  status test. **HP:** `8246F000(i)` (s16, so negative = damage). Ability 37 scales a positive heal. The HP change is
  applied with `8244E268(player)`, and the HP before and after are compared through char vt+660. A negative value that
  changed HP clears `game+19404` (a "no damage" flag, INFERRED). **MP:** row +20 (u16). Through
  **`8244E3C8(player, …, 1, …)` at lr 0x8245BA38**, the `mp_gain` "item" source the proxy already labels.
- **Timed stat boosts:** when row +22 > 0, `82454070(player, k)` for each of the row's s16 fields +30, +32, +34, +36,
  +38 that is > 0 (k = 0-4). Which stat each k is: RUN (§6, check 4).
- **Status cures:** the masks 0x400, 0x200, 0x800 of row +26 → `8244DCA0(player, status 0..2, flag)`, each gated by
  char vt+328 (does the player have it).
- **Recovery record:** when HP or MP was given, char vt+316 is called with a stack record (r1+96). This is the
  recovery the net code sends (PARC, `ONLINE_SYNC_AND_DESYNC.md` §1.2), and it also makes the popup. INFERRED.
- **Consuming** happens only if something was applied (r22) **and** `from_use`:
  - Local player only: the save byte `save+4120+12984+(char-1)` is decremented. At 0, the save's slot-14 word
    `save+4120+96+(char-1)*60` is cleared.
  - `equipment+76` is decremented. At 0, `8245A7D0(equipment, 14)` unequips the slot (this is the equip-diff path the
    `equip` event already sees).
  - `82459188(player+2508, item, 1)` takes one from the inventory (INFERRED name: inventory remove).
  - So **a use that applies nothing consumes nothing**, silently.
- **Feedback** (applied, or any pickup): voice `82453918(player, 183)` unless it was damage; the use motion
  `82453960(player, char vt+1120(i))`; and for type 13, `824490C8(player, i)`. 824490C8 makes a 376-byte effect
  object (`82509B08`) for indexes 0, 1 and 34, plus some local-only counting.
- Return: r22 (1 = something applied). Neither caller reads it.

**Callers (CONFIRMED, the only two):** `82448F08` (button, `from_use = 1`) and `82460F40` (instant pickup,
`from_use = 0`, lr 0x824610B4).

### 1.3 Online

There is **no item-use packet.** The button path runs only on the owner's machine (step 1 above). The other machines
learn the outcome from:

- the recovery record and snapshots: HP, MP, popup;
- the type 0/1 player record: stat totals (the packet builder 82461F50 reads the STR/INT totals,
  `RESEARCH_BEHAVIOUR_FACTS.md`);
- the equipment packet: slot 14 emptied.

The eating effect (824490C8) is spawned only by the owner (INFERRED; RUN check 7). The index-62 cast is replayed by
the spawn-event packet like any cast.

---

## 2. Held items (824501D0 / 824504F0) = Soma's guardian souls

**`824501D0(player r3, f1 drain)`** (recomp.20:50516, size 0x320), called from the player update `8244FFF8` (lr
0x8245016C). CONFIRMED:

- Item = equipment word 12 (`equipment+48`), which must be type **6 (soul)**. Level = `823CA6D8(char, 6, index)`.
  It goes on only when `8246EA48(index)` (the soul's category) is **5, 9 or 14**: the toggled ("guardian") souls.
- It reports the soul to the character through char vt+556(6, index, `8246EC00(index)` cost, level), which is the
  HUD (INFERRED).
- Edge of input bit `0x80` (char vt+1084 record, word +4):
  - **Turn on** (no held object at `player+2688`): only if MP (vt+144) ≥ the cost and char vt+568 agrees. Then factory
    `82487EF8(kind 0, index, owner handle, pos from 82448730, vt+648, level-1, 0)`, giving `+2688` the object,
    `+2696` the index and `+2700` the level. Motion `82453960(player, vt+1116(3, index))`.
  - **Turn off** (held object present): `82487E28(object)`, clear +2688/+2696/+2700 (the old object goes to +2692),
    then char vt+564.
- **Every frame while held:** if MP < f1, the soul turns off as above. Otherwise char vt+148(-f1) drains f1 MP.

**`824504F0(player r3, index r4 or -1, level r5)`** (recomp.20:50976), called from the packet drain `824626F0` (lr
0x82463334). It is for **remote players only** (returns when +2352 == 1). The same category test applies. It makes or
kills the guardian object from the sent index (-1 = off), with no MP check or drain.

So held items are a soul-toggle mechanism, not "items". The player's machine decides, and the others mirror the state.
They fire neither `cast` nor `item_use`. They are not part of the item events proposed here. A later `toggle` event
(player, kind 6, index, on) could hook 824501D0 before its factory call, with 824504F0 as the replay. Out of scope.

---

## 3. Picking items up

### 3.1 The pickup message: player message 260 (CONFIRMED)

Every item give goes through **player message 260**, a 32-byte pooled message. Layout:

| offset | content |
| --- | --- |
| +0 | vtable 0x821E5798 |
| +4 | type 260 (bit 31 masked off on read) |
| +8 | source object handle |
| +12 | target player handle |
| +16 | 0 |
| +20 | item id |
| +24 | instant byte |
| +28 | sender flag |

The message is posted with `825BECC0(msg)`, which pushes it onto the object manager's queue (`[0x8291D9F0]` +4..+12,
under its lock at +16). It is delivered later to the player's message handler `82460B38` (vtable), which calls
**`82460F40(player r3, msg r4)`** (recomp.21:21447, size 0x718) for type 260. `82460F40`:

1. Returns when the character's vt+168 or vt+156 check is set.
2. Decides whether to show the name popup (r26): the item has a name (`823C8D50(item) != -1`), or it is money with a
   value.
3. **Applies only when `player+4 == 8245CCE8()`**, the first local player's handle, i.e. on the owner's machine:
   - instant byte set → `8245B100(equipment, item, 0)` (§1.2; hearts, consumables, specials);
   - else consumable index 22 → `player+2684 = 1` (a one-shot flag, not the inventory; INFERRED to be the
     co-op revive item, `CHEST_POOLS.md` "Water of Life (useset 22)");
   - else type 1 (money) → value `823C9C98(item)`, gold at `save+4120+9332` (capped at 99,999,999; 1,000,000 or more
     unlocks via `82227480(10)`);
   - else → `82459050(player+2508, item, 1)` (inventory add, INFERRED name) and `8245ABE8(equipment)` (stats);
   - for every type but money: the "found" bit `save+4120+1000+item |= 1` (item ids < 8331).
4. On **every** machine that runs the message: the name popup above the player (object at `player+2972`).

### 3.2 Who sends 260, and what decides "instant" (CONFIRMED)

| source | function | target | instant byte | sender flag (+28) |
| --- | --- | --- | --- | --- |
| **field item object** (enemy drops, `setItem`) | `82374ED0` (recomp.13:3, called from its three update states 82374440 / 82374718 / 82374BB8) | the **first local player** (`8245CCE8`) | **1 for types 2, 13, 14**; 0 for money, equipment, souls/skills and the rest | `82441B00()` (is host) in a net game |
| chest | `823A8F78` (recomp.15:3; the post at :1187) | the opener (`chest+360`) | 1 for types 2 and 14 only, **so chest consumables go to the inventory** | `82440E68(opener)` in a net game |
| chest, network replay | `823A9B20` (chest message type 10, net game only) | `82440EC0(small id)` = that player's object here | as sent | as sent |
| glyph absorb | `82230300` | the absorbing player (`obj+1668`) | as computed there | yes |
| soul absorb (INFERRED) | `822398D0` | `obj+180` | as computed there | yes |

**The field item object** (`82374ED0`; fields: +64 item id, +68 item type, +124 parent, +129 armed, +130 done):

- While armed, it tests overlap with **this machine's first local player only**. It uses the collision manager:
  `823C3150` / `823C5098(…, flags 0x40000002, player handle)`, then the hit's +4 bit 8.
- On touch it:
  - clears +129;
  - posts the 260 message;
  - plays the pickup sound/effect `82250AD8(id, x, y)` (35 hearts, 40 consumable, 37 special, 292 money,
    39 weapon/armor, 41 skills, 38 other);
  - if it has a parent (`+124`, the gimmick that placed it), posts message 535 to that parent;
  - returns 1 (remove me).
- So **a consumable lying in the stage is eaten on touch**, not put into the inventory. The type decides that; the
  level data has no say.

### 3.3 Online (CONFIRMED where cited; else INFERRED)

- **Field items:** every machine has its own drops (rolled per machine: `LUCK.md` §3, `ONLINE_SYNC_AND_DESYNC.md`
  §1.3, "drops differ between machines", user). Each machine's copy is picked up only by that machine's local player,
  and the 260 message stays on that machine. So a field pickup runs on the owner's machine only. Another machine's
  copy of the "same" item is untouched by a remote player (and may not exist).
- **Chests:** the opener's machine gives the item. The chest's type-10 gimmick message replays the 260 on the other
  machines, so `82460F40` runs there too. It applies only on the owner (step 3), and the rest only show the popup.
- **Local co-op caveat:** step 3 compares against the *first* local player, so a second local player on one console
  would never be given items. Moot today (`LOCAL_COOP.md`: no second local player exists).

---

## 4. Threads (INFERRED; the thread census in `RESEARCH_BEHAVIOUR_FACTS.md` Q1 settles them)

- The button use (`82448F08 → 8245B100`) runs inside the player update `82446AD8`, the same context as `cast`
  (8244CE88 → 8244CA98) and `before_update` / `after_update`.
- The pickup handler `82460F40` (and an instant pickup's `8245B100`) runs in the **object manager's message drain**.
  That drain was not located; it pops the queue `825BECC0` fills. It is not the network thread: net callbacks only push
  (as for the 8244CA98 replays).
- The field item's touch runs in that object's update (any worker).

---

## 5. Proposed spec addition (v0.25 candidate; to be merged into `BEHAVIOUR_API_SPEC.md` by the spec owner)

### 5.1 Events (§5.1 table rows)

| Event | When | Args → return |
| --- | --- | --- |
| `item_use` | the owner's game applies a consumable (from the item button, or an instant pickup) (`filter={kind, index, player, how}`) | (player, kind, index, how) → `"native"` (default) / `"handled"` / `"refuse"` |
| `pickup` | the owner's game is about to give an item that was touched in the stage, taken from a chest, or absorbed (`filter={kind, index, player}`) | (player, kind, index, x, y, src) → `"native"` / `"handled"` / `"refuse"` |

- `kind` = the **item type** (1 money, 2 hearts, 3 weapon, 4 armor, 5 subweapon, 6 soul, 9 glyph, 13 consumable,
  14 special, …; new table `hod.item_kinds`, names as in `ITEM_SLOTS_SPEC.md`). It is *not* `hod.cast_kinds`: item
  types are what pickups and consumables carry, and many have no cast kind.
- `index` = the index within that type (`823C8BE8`). It is this start's index for a mod's `item_slots` row, as in
  `cast`.
- `how` = `"button"` (from_use = 1) or `"pickup"` (from_use = 0, an instant item from 82460F40).
- `x, y` = the source object's position when `src` (msg +8) is a live object, else the player's.
- `src` = the source handle (field item, chest, enemy-side glyph or soul object), or nil.

### 5.2 Hook points

**`item_use`: hook 8245B100 before** (r3 equipment, r4 item id, r5 from_use).

- Player = handle `equipment+104`.
- Fire only for type 13 (consumables). Hearts (2) and specials (14) stay native. Their effects already have
  events/modifiers (`mp_gain` "hearts"), and no use was asked.
- Skip index 62: the cast hook already covers it as (spell, 2).
- Skip when the player is not local (+2352 != 1). The button path never is; the pickup path is filtered upstream.
- Skip when char vt+156 / vt+168 says unable. The native returns 0 then anyway; firing would announce a use that
  didn't happen.

**`pickup`: hook 82460F40 before** (r3 player, r4 msg).

- Fire only when `msg+4 & 0x7FFFFFFF == 260` **and** `player+4 == 8245CCE8()`, i.e. on the machine that applies it.
  Replays elsewhere don't fire, which matches the owner-only effects rule.
- Item = msg +20, instant = msg +24, src = msg +8.
- It runs **before** the `item_use` it may lead to: an instant consumable fires `pickup` and then, if native,
  `item_use(…, "pickup")`.

### 5.3 What the answers do

| | `item_use` | `pickup` |
| --- | --- | --- |
| `"native"` | 8245B100 runs | 82460F40 runs |
| `"refuse"` | skip 8245B100 (r3 = 0). Button: nothing applied, **nothing consumed**, no voice; the press is wasted. Pickup: the item was already taken, so its effect is lost (refuse at `pickup` instead) | skip 82460F40: no give, no popup, no found bit. A field item is still gone (removed when it posted); a chest's item is gone. Keeping a field item in the stage is a later option (§5.6) |
| `"handled"` | skip 8245B100's effect and do **only the native consume and feedback**, by calling the game's own functions (copy the engine): when `how == "button"`, the save byte and slot word (§1.2), `equipment+76` decrement and `8245A7D0(equipment, 14)` at 0, `82459188(player+2508, item, 1)`; then, for both values of `how`, `82453918(player, 183)` and `82453960(player, char vt+1120(index))`. Not 824490C8 (its effect object is tied to base indexes) | run 82460F40 with the **give** suppressed: a thread-scoped flag, read by the hooks on 8245B100 (skip, r3 = 0) and 82459050 (skip, r3 = 0), so the popup and the found bit stay. For money (type 1) and consumable 22, which give without those calls, `"handled"` skips 82460F40 entirely |

The handler does its own effect (`hod.buff`, `hod.heal`, …). Those are owner-only actions, and the handler runs on
the owner. The HP/MP actions sync through the game's recovery path (§5.2 of the spec: "popup + sync").

### 5.4 Declared answers and misses (the v0.21 "a function decides when it runs" model; no claim table)

- Each registration declares `result=` and `miss=` (default = `result`). When the handler runs, **its return value
  decides**. When it can't run (busy mod lock, a filter that leaves it out), `miss` applies, never the native default.
- **No claim table.** `cast` needs `claim_skill` only because replays on other machines are answered under the
  82463A68 lock with no script. `item_use` and `pickup` have no replay (§5.5), so a claim would buy nothing, and a
  claim that decides would override the handler's answer (the §5.7 example depends on that answer).
- **Loader default:** a mod's consumable rows (`item_slots` of kind consumable) answer `refuse` in both events when
  no registration of that mod matches. This is a default with no registration behind it: any matching handler
  overrides it. Today `rows` only derives kinds with a cast kind, so the loader must add consumables. The reason: a
  mod row's useset data is whatever the recipe wrote, and running it natively with no script is never intended.
- Both events are **blocking** (add them to the v0.7 list): the native is held until the handler returns, bounded
  like `cast`.

### 5.5 Online

- **`item_use`** fires on the owner's machine only (the button is local only; instant pickups apply only on the
  owner). Other players see the outcome through the actions' own sync (`heal` / `restore_mp` → the recovery record;
  buffs → the stat totals in the player record). There is no replay to answer, so no claim needs to agree across
  machines for a consumable, unlike skill claims.
- **`pickup`** fires on the owner only. Field items are per machine. Chest replays on other machines run natively and
  only show the popup (their give is skipped by the native owner check anyway).
- A mod that wants the others to see something (a sparkle) sends `net:<name>` from the handler (§5.12).

### 5.6 Later options (not in this proposal)

- Keep a refused field item in the stage: an after-hook on 82374ED0 that, when the scope saw its 260 refused,
  restores +129 = 1 and returns 0. It needs a per-object latch so it doesn't fire every frame while the player stands
  on it. RUN first.
- Held souls `toggle` event (§2).

### 5.7 Example: a mod sweet with a timed jump boost

Manifest: an `item_slots` consumable `sweet` (its useset row's HP/MP/stat/cure fields 0). Placed with `setItem` or as a
custom enemy's drop it is eaten on touch (§3.2). Found in a chest or bought, it goes to the inventory and is used with
the item button.

```lua
local SWEET = hod.my_item("sweet")    -- this start's consumable index of the mod's item_slots id (name to settle)

hod.on("item_use", function(p, kind, index, how)
  if hod.buff(p, "jump", 1.5, 10) then   -- owner-only modifier: jump x1.5 for 10 s (§5.4 `stat = "jump"`)
    return "handled"                     -- consumed (button) and the use voice/motion played
  end
  return "refuse"                        -- not applied: keep the sweet
end, {filter = {kind = 13, index = SWEET}, result = "handled", miss = "handled"})
```

`miss = "handled"` makes a busy lock consume the sweet without the buff: lossy. A mod that prefers never to lose one
declares `miss = "refuse"` (the press is wasted and the player presses again). Field sweets need no `pickup` handler:
the native pickup leads to `item_use(…, "pickup")`. (If `hod.buff` has no boolean result, the handler simply returns
"handled".)

---

## 6. In-game checks (Wrexxial, offline first; one online pass)

1. **Button use fires once.** Equip a potion, use it. Log 8245B100 entries (r4, r5, lr). Expected: one call,
   r5 = 1, lr 0x82448FE0, on the player update thread; the count goes down by 1.
2. **261 timing.** Log `player+2852` and the message types the player handler gets (82460B38 r4+4) from the press
   to the use. Expected: 261 arrives from the HUD object, and the use comes the frame after. Holding versus tapping
   the button: does a tap use the item? After a `"refuse"`, does the HUD post 261 again each frame while the button
   is held (then `item_use` needs a once-per-press latch)? +2852 is rewritten each frame at `82445D78`.
3. **Nothing-applied uses.** Use a potion at full HP (row with HP only). Expected: r22 = 0, nothing consumed (§1.2).
   This proves why `"handled"` must consume by itself.
4. **Stat-boost mapping.** Use each boosting consumable and read the stats before and after, to map 82454070's k
   (0-4) to STR / INT / CON / MND / LCK (the stat block's order, LUCK.md §2; the k mapping is unchecked), and the duration source (row +22?).
5. **Field consumable is instant.** `setItem` with a potion (type 13): touching it calls 8245B100 with r5 = 0
   (lr 0x824610B4), the inventory is unchanged, and the pickup sound is 40. A chest with the same potion → inventory
   +1 (82459050), and no 8245B100.
6. **Pickup owner check online.** Two machines. A chest opened by B: on A, 82460F40 runs for B's player with
   `player+4 != 8245CCE8()` → popup only. A field drop picked by B is not removed on A (or doesn't exist there).
7. **Eating effect online.** Index 0/1/34 food used by B: is the effect object seen on A?
8. **Threads.** Census of `GetCurrentThreadId` for 82448F08, 8245B100 (both lrs) and 82460F40, compared with the
   player update's thread.
9. **Index 62.** Who can use it (characters 8/9). `cast` fires with (spell, 2) and level = save 7503 >> 4.
10. **Prototype** (with the hooks built): the sweet example above. Button and field both give jump ×1.5 for 10 s.
    The button consumes one. `"refuse"` keeps the count. A miss declared `"refuse"` keeps it too.

---

## Shop

See `SHOP_RE.md`. The lobby shop lists every table row with shop class 1 and a price, so a mod item gets in through
an item-slots `shop` key the Mod Loader writes. A `shop_list` event is optional, for stock that changes at run time.

---

## 7. Address summary

| address | what | args | runs on |
| --- | --- | --- | --- |
| 82448F08 | consumable button (player update) | r3 player | owner |
| 8245B100 | apply item (hearts / consumable / special), consume when from_use | r3 equipment, r4 item id, r5 from_use | owner |
| 0x82448FE0 / 0x824610B4 | 8245B100 return addresses: button / pickup | | |
| 8245A7D0 | unequip slot (14 when used up) | r3 equipment, r4 slot | |
| 82459188 / 82459050 | inventory remove / add (INFERRED names) | r3 player+2508, r4 item, r5 count | owner |
| 82449240 | consumable 62: casts (spell, 2) | r3 player | owner |
| 824501D0 / 824504F0 | guardian soul toggle, local / remote replay | r3 player, f1 drain / r4 index or -1, r5 level | owner / others |
| 82460B38 → 82460F40 | player message handler → item message 260 (261 = use flag) | r3 player, r4 msg | every machine that gets the message; gives on the owner only |
| 825BECC0 | post a message to the object queue | r3 msg | |
| 82374ED0 | field item touch (drops, setItem) | r3 item object | per machine, its local player |
| 823A8F78 / 823A9B20 | chest give / chest net replay | | opener / others |
| 82230300 / 822398D0 | glyph / soul absorb → 260 | | |
| 8245CCE8 | first local player's handle | | |
