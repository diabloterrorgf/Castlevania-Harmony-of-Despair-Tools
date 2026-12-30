// openhod: the weapon object's art loader (sub_8246E108) as a copy-port: its generated body (weapon_art.inc, written by
// gen_copyport.py "weapon_art" from the codegen) with one edit (HoD Map Editor docs/research/OPENHOD_CHAR_MODULES.md
// §6 "Weapon sprites", row T-recomp-fork-uuid-weapon-sprites): the character id it gets from the player's ctrl entry
// 144 goes through wsprites::SpriteId (src/hod/chars/wsprites.h) before anything reads it, so the weapon row's sprite
// slot (row+0x50+4*(id-1)), the part count and sub_8246CA28's path id follow a mod character's declaration or seat.
// The builder of one part's path (sub_8246CA28, weapon_path.inc "weapon_path") is ported the same way: it reads the same
// slot by the id it is given (r5). Any id that is no run id keeps the game's own slot: then the ports are the generated
// code unchanged. The equivalence test (src/hod/tests/test_wsprites.cpp) runs them against the generated originals
// (gen/weapon_art.inc, gen/weapon_path.inc).
//
// Four more edits (items/weapon_files.h; MODS_100_INSTALL_PLAN.md §4.3) ask the item table of format 2 mods: a weapon
// with .opd files of its own has that many parts and those paths, one with a "like" reads a game weapon's row, prefix
// and category. A weapon the table doesn't list is answered with what the port asked with. The test for these:
// src/hod/tests/test_weapon_files.cpp.
//
// One more in the art loader (chars/looks_stage.h EffectPath; OPENHOD_LOOKS.md): a file the look of the weapon's owner has a
// copy of is loaded from the look. With no look it is the path the game built.
//
// HOD_PORT_TEST builds the file for that test: plain C functions instead of the hooks (the path builder as port_<name>:
// the test gives the art loader a fake one).
#include "../chars/looks_stage.h"
#include "../chars/wsprites.h"
#include "../items/weapon_files.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
// the functions the loader calls (the test defines them)
extern "C" REX_FUNC(__savegprlr_28);
extern "C" REX_FUNC(__restgprlr_28);
extern "C" REX_FUNC(sub_8246D8E8);
extern "C" REX_FUNC(sub_8246CA28);
extern "C" REX_FUNC(sub_82483720);
extern "C" REX_FUNC(sub_82371AF8);
// the functions the path builder calls
extern "C" REX_FUNC(__savegprlr_25);
extern "C" REX_FUNC(__restgprlr_25);
extern "C" REX_FUNC(sub_8225B198);
extern "C" REX_FUNC(sub_82249098);
extern "C" REX_FUNC(sub_822492F8);
extern "C" REX_FUNC(sub_822495B8);
extern "C" REX_FUNC(sub_8246C700);
extern "C" REX_FUNC(sub_8246D800);
extern "C" REX_FUNC(sub_827552F0);
#else
#include <rex/logging/log_category.h>
#include <rex/ppc/context.h>
#include <rex/ppc/hook.h>
#include <rex/ppc/recompiled_code.h>

#include "harmonyrecomp_funcs.h"
#define PORT_FUNC(name) REX_HOOK_RAW(name)

namespace {
const bool kLogSet = (hod::items::weapon_files::SetLog([](const std::string& l) { REXLOG_WARN("openhod: weapon art: {}", l); }),
                      true);
}  // namespace
#endif

PORT_FUNC(sub_8246E108) {
#include "weapon_art.inc"
}

#if defined(HOD_PORT_TEST)
#undef PORT_FUNC
#define PORT_FUNC(name) extern "C" REX_FUNC(port_##name)
#endif

PORT_FUNC(sub_8246CA28) {
#include "weapon_path.inc"
}
