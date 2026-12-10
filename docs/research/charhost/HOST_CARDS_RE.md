# Cards on a host seat: what gates equipping, and how to open it (RE, 2026-11-30)

**Status:** research only, Opus, read-only (no code changed, no game launch). Answers DSS_PLAN §10 **G8** (the host
seat can't hold a card). **Result:** no per-character list or table in the exe gates cards. Two fields in data decide
it, and both can be set as data: the item row's character mask and the def's equipment-row mask. The one missing piece
is generic and on the Mod Loader side: `item_slots` items can't name a character yet. The proxy needs nothing for the
gate itself.

Sources: the recompiled exe in `recomps/wrexxial/HarmonyRecomp/generated/default/` (functions named below), Dana's
CVHDmods notes (`core/runtime/equip_card_icon.cpp`, `mods/familiars/tools/alucard_familiars.py`,
`mods/nathan/tools/nathan_cards.py`), `LUCK.md` §3, `SHOP_RE.md` §2, `CHEST_POOLS.md`, CHARACTER_HOST_DESIGN §12g-§12i,
ITEM_SLOTS_SPEC §3/§5/§10c.

## 1. The gates, in the game code

Offsets are from the game's record pointer, which is 4 bytes after the table-row layout's row start. ITEM_SLOTS §3
offsets are therefore these + 4: the soul mask is game +0x08 = layout +0x0C.

| # | What | Where | Depends on the character? |
|---|---|---|---|
| G-a | **canUse(item id, character)**: finds the item's kind (16 id ranges at 0x821D4878), looks up its record, tests `mask & 1 << (character - 1)`. Kinds 0-2 and 14 always pass. Per kind: weapon +0x34, armour +0x10, sub-weapon +0x1E, **soul +0x08** (60-byte rows, table pointer at 0x8291D994), martial +0x2A, others +0x2A | `sub_823C98B0` (recomp.16:18487) | **yes: the row's mask bit is the only character test** |
| G-b | item → equipment word (15 words a character): kind 6 goes through the soul type (`sub_8246EA48`, game +0x0C) in `sub_8246EC70`: soul type (the u16 at soul-row +0x0C, 1-14; `sub_8246EC70` maps it): types 5, 9, 10, 13, 14 → word 12 (RB); types 3 (Enchanted), 4, 6, 7, 8, 11, 12 → word 13; types 1, 2 (and 0 or above 14) → word 8 (not -1). Checked in the recompiled code 2026-12-07 (the jump table bytes themselves not read). Other kinds: weapon 0, armour 8, and so on | `sub_823C96C8` | no (item only) |
| G-c | **equipment-row mask**: def +0x2C (u16), bit w = equipment word w is shown on the equipment screen. Simon 0x4FFC (words 2-11, 14), Alucard 0x4FFF. Words 12 (RB) and 13 (Enchanted) are off for everyone but Soma | the def record; reader not traced (no `lhz ,44()` + variable shift found in recomp.16-18) | per def, i.e. per character record |
| G-d | ownership: inventory nibble `save+0x1018 + 1000 + id` (high 4 bits), shared by all characters | `sub_8245A000`, `sub_823ED898` | no |

G-c has been proven in game twice: Familiars turns on Alucard's row 13 (0x4FFF → 0x6FFF, `alucard_familiars.py`
36-39, FAMILIARS_PORT #5), and Nathan's compiled def-clone uses `|0x3300 &~3` (= 0x7FFC: rows 12 and 13 added). Both
characters equip soul-type cards in those rows. The def's default equipment is the 15 u32 at +0x30 + 4 × word: +0x34
is word 1 (Card Swap), +0x60 is word 12 (Mercury), +0x64 is word 13 (Salamander) in Nathan's def-clone.

**Readers of G-a** (all take the character from the game context byte +0xFC1 = 4033 or from the player): the equipment
list `sub_823EAC40` (it keeps owned items whose word matches the cursor's row, from the display-slot → word table at
0x821D3C80, and filters them with G-a); the stage-start keep `sub_8245A000` (called from `sub_82459E30`: ownership,
word match, then G-a; §12g's diagnosis); the Martial Arts lists `sub_823E42B0`/`sub_823ED898` (ids 0x8AD-0x910); the
drop roll `sub_82242F18` (LUCK §3.2); chests `sub_823A9CD0`/`sub_823AA600` (CHEST_POOLS); the shop `sub_82435418`
(SHOP_RE §2); `sub_82224948` and `sub_8245F690` (not traced; same call shape). The equipment list indexes the save
equipment as `save+0x1018 + (character × 15 + word − 5) × 4` (i.e. `save + 0x28 + (c − 1) × 60 + 4w`, as in
`nathan.h` `save_equipment`), guarded by `character < 16` and `word < 15`, so seats 12-15 fit.

**Not a gate:** the Enchanted-row *icon*. The five icon-column draws show slot 3 only while the screen's "character is
Soma" byte is set. The proxy's `card-icon` feature already covers up to five characters (`cardicon.h` `character_1..5`;
`hodmod.CARD_ICON_MAX = 5`). Without it the row still lists and equips; only its icon is missing. The def's collection
list (+0x8C, mode 1 = sum of owned cards, `sub_8245D320`) scales the Hunter Whip's ATK and hit level. It is not an
equip gate.

**So why the host can't hold a card today** (G8): its 20 card rows (`item_slots` souls 90-110 except 101) carry only
mask 0x800, the compiled Nathan's seat 12. The host def-clone (`make_hodmods.nathan_host_package`) sets only `weapon`,
so its def +0x2C stays Simon's 0x4FFC: rows 12/13 are off. Either fault alone blocks him.

## 2. Proposal (data first; one small generic Mod Loader feature)

**P1. `item_slots` items name characters (Mod Loader: `tools/hodlib/itemslots.py`, `hodmod.check`, `hodmods.scan`).**
A new optional item key `"characters": [<ref>, ...]`. Each ref is `{"character": "<uuid>"}` (the mod's own) or the
other-mod form with `"tested"`, as the seat registry already defines (CHARACTER_SLOTS §3, `charseats`). At each start,
the step ORs each listed character's seat bit `1 << (seat − 1)` into the kind's mask (`Kind.mask`, after `set`, in
`item_row`). Rules:
- Refused for kinds whose mask is unknown (`Kind.mask is None`: consumable, special; subweapon was until its mask
  +0x22 was found, 2026-12-04), with a reason.
- A listed character with no seat this start follows the seat registry's existing rule for its other references (the
  mod is refused with the "no seat" reason). No silent drop.
- References are resolved where `check(seats=)` resolves the others. `hodmod.py`'s own docstring says "not behaviour
  rows or items yet": this adds items. `itemslots.build` gets the resolved bits, or a `seats` object.
- No overlay sha issue: item tables are made by the step on every start, never pinned by an overlay's sha.
- It also closes §12g's open item ("items take no character references") for every kind with a known mask, not only
  cards. Example: a host mod's own new armour or glyph.

**P2. Nathan's cards use it (Nathan mod builder: `tools/make_hodmods.py`, the session that owns the Nathan mod).**
Each of the 20 card items gets `"characters": [compiled Nathan's UUID (charseats.NATHAN), the host's UUID]`, and its
mask `set` goes to 0. Then the mask is the OR of the Nathans seated on that start. Keeping a fixed 0x800 instead would
open the cards to whichever character gets seat 12 once the compiled Nathan is dropped (it is "kept until the user
drops it", §12i). Build-time record check: the mask is now the loader's, so leave it out of the compared fields.

**P3. The host def-clone opens rows 12/13 (same builder; the recipe already takes it).** Add
`"bits": [[0x2C, "u16", 0x3000, 0]]` (HOST_DEF_KEYS has `bits`). Optionally, so a fresh seat starts with a pair, add
`fields`: `equip_60` = Mercury's item id, `equip_64` = Salamander's (both template "mod" fields; the card ids are fixed,
ITEM_SLOTS §10c, so plain numbers are fine). Leave `equip_1` (Card Swap at word 1, Y) to step 7 / G2: Simon's 0x4FFC
already has word 1 off, as the compiled def has. The collection list (+0x8C, 20 cards) needs `cut`/`append`, which the
host form refuses. That is a separate, optional recipe change (host def-clone `collection`), needed only for the whip
scaling, and Lua can do that instead.

**P4. The icon (Nathan mod builder + Mod Loader; cosmetic).** The mod's second character also wants the Enchanted icon.
`card-icon` takes one `"character"` a mod (`HUB_SETTINGS["card-icon"]`). Either let it be a list, or allow a second
`card-icon` entry, with the host given as `{"character": <host uuid>, "as": "id"}`. `merge_settings` already spreads
the values over character_1..5. The proxy needs no change.

**Not chosen:**
- A `table-bits` overlay on the card table: that table is made by the loader's step at start, not a game file, so an
  overlay can't be pinned to it.
- A proxy hook on `sub_823C98B0`: engine code for something data already expresses, and it would touch every
  canUse caller (drops, chests, shop).
- A Nathan-specific rule anywhere.

**Who builds it:** P1 Mod Loader (shared rule → Opus; tests beside `test_itemslots`/`test_charslots`). P2-P4 the Nathan
mod builder (`make_hodmods.py`; Sonnet is enough once P1 exists). Proxy writer: nothing. charhost: nothing (the
template already marks `permission_bits`, `equip_60`, `equip_64` as "mod").

## 3. In-game checks (runner; after P1-P3, with the `--nathan-host` build)

Setup: a save that **owns** cards (G-d; the compiled Nathan's GrantOwned or earlier runs). The host has no grant yet:
G2. Clear the host seat's saved equipment first (§12g: old rows keep stale items).
1. Lobby equipment screen as host Nathan (seat 13): the RB and Enchanted rows are present (P3). RB lists only the 10
   Action cards and Enchanted only the 10 Attribute cards (G-b). With P4, the Enchanted row shows the card icon.
2. Equip Mercury + Salamander, start a stage: Lua's `equip.12` / `equip.13` read the two card ids. The stage-start keep
   (`sub_82459E30`) did not drop them.
3. Re-seat the host to 14 (compiled Nathan off, or another host on 13). The same cards still list and keep. Bit 0x2000
   is in the built `soulset` rows (read the made table in the content root).
4. Compiled Nathan alone (host off): his cards still equip at 12. With **both** Nathans off but the mod's other content
   on (if possible), nobody else lists the cards.
5. Simon / Soma / Alucard: their screens are unchanged (Soma's own souls, Alucard's familiar cards in row 13).
6. Offline first: `itemslots` tests for P1 (mask OR, refused kinds, no-seat refusal, a re-seat changing only the bit),
   and the Nathan mod's package test showing def +0x2C = 0x7FFC in the host def.

## 4. As built (2026-11-30, Opus; the user away, so decided here)

- **P1:** `itemslots.parse_block` reads `"characters"` (1-4 refs `{"character", "tested", "name"}`, no `"as"`; refused
  for kinds with `Kind.mask is None`); `hodmod.parse_manifest` checks them with `charseats.ref_uuids`. Per start,
  `hodmods.scan` calls `itemslots.seat_bits(slots, seats, ...)` right after `char_seats`: `slots.bits[item uuid]` = the
  OR of the seats' bits, or `slots.errors[mod]` with the seat registry's "no seat" reason. `hodmod.check(seats=)`
  resolves them too, so the reason survives the scan's later passes. `item_row(bits=)` ORs them into the mask after
  `set` (a sold item with `characters` may have mask 0); `build` refuses an item with characters whose bits are
  missing (never a silent mask 0). Tests: `test_itemslots.py` `test_characters` and the scan's "fox" case.
- **P2:** `make_hodmods.nathan_items(host)`: with `--nathan-host` each card names `charseats.NATHAN` and the host's
  UUID, mask set 0, and the record check skips the mask. The default build (v5) is unchanged byte for byte.
- **P3:** `NATHAN_HOST_CARD_BITS` `[[0x2C, "u16", 0x3000, 0]]` and `NATHAN_HOST_CARD_FIELDS` (`equip_60` Mercury,
  `equip_64` Salamander, as the compiled def) in the host def-clone. `equip_1` (Card Swap) and the collection list are
  left for G2 / Lua.
- **P4:** `card-icon`'s `"character"` may be a list (`hodmod.LIST_SETTINGS`); `merge_settings` spreads lists. The host
  build gives `[12, {"character": <host uuid>, "as": "id"}]`.
- Owed: the §3 game checks (the coordinator's notes, "host_cards_checks_2026-11-30.md").
