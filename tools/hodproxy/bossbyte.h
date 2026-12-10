// bossbyte.h: THE one list of exe classes that get the boss byte +236 (+0xEC) from these tools (decision 2026-12-06,
// coordinator 15, "go (b)": an explicit allow-list). Every other class gets no boss byte: normal HP scaling, no boss
// slot; a Stage boss row's Target tag, must-be-beaten (the clear) and boss music still apply.
// Read by:
//   * bossrules.h hp_setter (P2): a Stage boss row's placement whose class (or a copy of it: the vtable's first slot +0,
//     bossrules::same_class) is listed gets +236 = 1 before the HP setter; any other class keeps its own byte;
//   * tools/hodlib/bossbyte.py ALLOW, generated from the lines between the BEGIN and END markers below (`py -3 -I
//     tools/hodlib/bossbyte.py --write` after an edit here; the built hodtools.exe has no proxy sources): the copy path
//     (a base-game copy with "boss": true gets "poke <game name> EC 01" only for a listed base, hodlib/enemyproxy.
//     base_clone_settings), the editor's Stage boss note and the Enemy Maker's "Counts as the stage's boss" note.
//   tools/hodlib/test_bossrules.py fails when ALLOW differs from this list (bossbyte.py --check), checks the vtables
//   against hodproxy.cpp's class table and bossrules.h's kBossClassVt, and runs test_bossrules.cpp on this same list.
// Why a list: the base update sub_82241300 (vt+20 of nearly every exe class, Dullahan and the bosses below included)
// jumps past the pending damage +576 -> HP +152 while +236 is set, so a class whose damage only that update applies
// never loses HP as a boss [game 2026-12-06 AB-1/AB-2: a Zombie copy and a Skeleton kept full HP through ~180 hits].
// The exe bosses apply their pending damage in their own code (vt+28, x1dr00 in its own vt+20); Dullahan is listed
// on its game test. docs/research/ANY_ENEMY_BOSS.md R1.
// RULE: an entry is added only after a game test of that class as a Stage boss placement or a boss copy (cite it on its
// line). The exe bosses below are listed on their code reading only: UNTESTED as Stage boss placements
// (docs/research/TEST_STATUS_INDEX.md C-proxy-boss-allow-<name>).
// Line format (parsed): {"<exe class name>", 0x<vtable>},   // <evidence>
#pragma once
#include <cstdint>
namespace bossbyte {
struct Entry {
  const char* name;
  uint32_t vt;
};
static const Entry kAllow[] = {
    // BOSS-BYTE-LIST BEGIN
    {"dula00", 0x821E3DC0},   // tested: 2026-11-29 a Dullahan copy (EC 01) took the boss slot and cleared the stage (BOSS_STAGE_DEPENDENCIES.md §5; TEST_STATUS_INDEX C-editor-boss-exe-copy)
    {"fafni", 0x821E2658},    // untested: pending damage in its own vt+28 8228FD28
    {"puppet", 0x821E29E0},   // untested: pending damage in its own vt+28 822AE278
    {"last", 0x821E2748},     // untested: pending damage in its own vt+28 8229E898
    {"brau", 0x821E1F38},     // untested: pending damage in its own vt+28 82269C48
    {"death", 0x821E2C68},    // untested: pending damage in its own vt+28 822BA5E0
    {"asyu", 0x821E1CD8},     // untested: pending damage in its own vt+28 82260D70
    {"x1dr00", 0x821E1AE8},   // untested: pending damage in its own update vt+20 8225DAE8 (not the base update)
    {"x1dr01", 0x821E22E0},   // untested: pending damage in its own vt+28 8227B1B8
    {"DRA3", 0x821E2478},     // untested: pending damage in its own vt+28 82284350
    // BOSS-BYTE-LIST END
};
}  // namespace bossbyte
