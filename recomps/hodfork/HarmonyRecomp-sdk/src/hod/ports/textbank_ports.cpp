// openhod: text banks for every package number (textbank.h), two copy-ports (gen_copyport.py):
// - openhod_text_lookup: the game's text lookup sub_825B3890 (text_lookup.inc) with the bank and group read by
//   textbank.h. textkeys_game.cpp's port, which the hub runs for sub_825B3890, asks it for every id of the game's banks;
// - sub_823FA4B8: the Monster Compendium's list (enemy_list_names.inc), which makes each enemy's name id from the number
//   of the package its record came from, found by the list entry's whole record index (bestiary_ports.h). (The Compendium's page makes it too: compendium_page.inc.)
// Everything else is the generated code unchanged. The equivalence test: src/hod/tests/test_textbanks.cpp.
//
// HOD_PORT_TEST builds the file for that test: plain C functions instead of the hook.
#include "bestiary_ports.h"
#include "textbank.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
// the functions the two call (the test defines them)
extern "C" REX_FUNC(__savegprlr_26);
extern "C" REX_FUNC(__restgprlr_26);
extern "C" REX_FUNC(__savegprlr_27);
extern "C" REX_FUNC(__restgprlr_27);
extern "C" REX_FUNC(sub_8224BA18);
extern "C" REX_FUNC(sub_823DC188);
#else
#include "harmonyrecomp_funcs.h"
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

extern "C" REX_FUNC(openhod_text_lookup) {
#include "text_lookup.inc"
}

PORT_FUNC(sub_823FA4B8) {
#include "enemy_list_names.inc"
}
