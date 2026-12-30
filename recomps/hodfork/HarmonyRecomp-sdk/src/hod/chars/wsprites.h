// OpenHoD: a non-official character's weapon art by its declaration, not by a seat's sprite slot (HoD Tools
// docs/research/OPENHOD_CHAR_MODULES.md §6 "Weapon sprites", OPENHOD_UUID_CONTENT.md §4c.3a; rows
// T-recomp-fork-uuid-weapon-sprites, T-recomp-fork-chars-unlimited-table).
//
// A weapon row (WEPN, 150 bytes, from sub_8246D8E8(table, item)) holds one u32 of sprite ids per character id 1-16 at
// row+0x50+4*(id-1) (HoD Tools' template.py counts the file record from 4 bytes earlier: +0x54). The weapon object's
// art loader sub_8246E108 asks the player's ctrl entry 144 for the character id, reads that slot, counts its parts
// (bytes other than 0xFF) and has sub_8246CA28 build each part's path (wp/p_wp%.2x.opd, or the special forms of ids 2
// and 6, prefixed with the device of the package that holds the row). These are the only readers of the slot
// (RE sweep 2026-12-14). A mod character's run id (0x120 and up, chars.h) has no slot, so both are copy-ports
// (ports/weapon_art.cpp) that read the slot of SpriteId(id) instead: the first of these the character has
//   1. the official character its "weapon_sprites" names;
//   2. its def id's Mod Loader seat (12-15): the Mod Loader wrote the seat's art into that slot at install;
//   3. the official character its "equips" "like" names;
//   4. none: 0, the stock answer for "no such character" (the weapon has no sprite part).
//
// A non-official character that declares in its package's openhod_ids.json
//
//   "weapon_sprites": {"like": "<official character UUID>"}
//
// draws every weapon with that official character's slot and its path forms: the port of sub_8246E108
// (ports/weapon_art.inc, gen_copyport.py "weapon_art") replaces the id it got from ctrl entry 144 with SpriteId(id)
// before anything reads it, so the slot, the part count and sub_8246CA28's id all follow; the port of sub_8246CA28
// itself (weapon_path.inc, "weapon_path") does the same with the id it is given (r5), for any other caller. A
// package's own weapon row (a host table-row) carries the art its author chose in that official character's slot (the
// tools write it there: recipes._host_table_row), so a seatless character's weapon draws with no seat slot used.
// Official ids, and the id 12-15 of a record no package declares, keep the game's own slot.
//
// No SDK headers: unit-tested natively (src/hod/tests/test_wsprites.cpp).
#pragma once

#include <cstdint>
#include <map>
#include <string>

#include "../ids/registry.h"
#include "../ids/uuid.h"

namespace hod::chars::wsprites {

using ids::Uuid;

// The official id of `like` (1-11 or 16), 0 when it is not an official character's UUID.
uint32_t OfficialIdOf(const Uuid& like);
// A character's declaration -> the official id it draws with; 0 when it has no "like" or the "like" is not an official
// character's UUID (*why says which; the declaration is then ignored).
uint32_t LikeIdFrom(const ids::WeaponSpritesDecl& d, std::string* why);

// ---- the running game's map (any thread) ----
// Run id -> character UUID (chars::Global().UuidOfRun), run id -> its def id's seat (chars::Global().SeatOfRun: 12-15,
// else 0), character UUID -> its "equips" "like" as an official id (equip::LikeIdOf, 0: none). Unset: none.
using RunUuidFn = bool (*)(uint32_t run, Uuid* out);
using SeatFn = uint32_t (*)(uint32_t run);
using EquipsLikeFn = uint32_t (*)(const Uuid& character);
void SetResolver(RunUuidFn run_uuid, SeatFn seat_of_run = nullptr, EquipsLikeFn equips_like = nullptr);
// Character UUID -> the official id whose sprite slot it draws with (replaces the previous map).
void SetMap(std::map<Uuid, uint32_t> like_ids);
size_t Count();

// By character UUID (the map above; for other readers of a character's weapon art, e.g. Julius's whip art at ctrl
// vtable entry 152): the official character a non-official character declared, false when it declared none.
bool LikeOf(const Uuid& character, Uuid* like);
// The same as an official id (1-11 or 16), 0 when none.
uint32_t LikeIdOf(const Uuid& character);

// The ports' question: the character id whose slot the weapon of character `id` reads (above; `id` itself for any id
// that is no run id).
uint32_t SpriteId(uint32_t id);

}  // namespace hod::chars::wsprites
