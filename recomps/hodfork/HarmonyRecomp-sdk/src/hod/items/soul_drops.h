// OpenHoD: souls drop for a character with Soma's `souls` group (HoD Map Editor docs/research/charhost/CAST_ROUTER_PLAN.md
// 5.1, step 6 of T-charmods-mix-mechanics).
//
// [code] An enemy's soul roll sub_82243248 runs on every PC for its first local player (sub_8245CCE8). It goes on only when
// the player's ctrl (player +2340) says, through vt+576, character id 1 (Soma) (`cmpwi cr6,r3,1` at 0x822432C4), and
// vt+156 and vt+168 (dead, skeleton form) are false. A mod character's ctrl answers its run id there (0x822432C4 is no
// template's base_id site), so a character mixed from Soma's `souls` and another frame earned none.
//
// items_walks.cpp's port of sub_82243248 asks Mix just before that compare (gen_items_walks.py LOOT_GATE): yes makes r3 1,
// so the rest runs as for Soma (r3 is loaded again right after the compare, and is not read on the other path). Every
// stock id, Soma's too, is left as it was. The mods' drop lists (loot_game.cpp OnEnemyRolled) leave souls to the soul roll
// for the same characters (Earns), as they do for Soma.
#pragma once

#include <cstdint>

namespace hod::items::souldrop {

constexpr uint32_t kSoma = 1;

// Whether the character (an id as ctrl vt+576 gives it: a mod character's run id) has Soma's `souls` group. Set by the
// engine's host (behaviour/bh_host.cpp: charhost_has_group); nullptr: no engine, Soma alone.
inline bool (*g_souls)(uint32_t character) = nullptr;

// A character other than Soma who earns souls as he does.
inline bool Mix(uint32_t character) { return character != kSoma && g_souls && g_souls(character); }

// Whether the soul roll is the character's (Soma, or Mix).
inline bool Earns(uint32_t character) { return character == kSoma || Mix(character); }

}  // namespace hod::items::souldrop
