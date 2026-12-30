// openhod: the Monster Compendium's page (sub_823F82A0) as a copy-port: its generated body (compendium_page.inc,
// written by gen_copyport.py from the codegen) with two edits in each of its two halves (OPENHOD_UUID_CONTENT.md §3.2):
// - the record index comes from the list entry's u32 at +8 (bestiary_ports.cpp's list), not the byte at +4 that
//   wraps above 255; the text bank lookup (sub_8224BA18) gets the real record;
// - the kills shown come from the Compendium table by the record's UUID (bestiary::KillsOf), for any index.
// And four in each half for the item-id codec (OPENHOD_MOVE_SLOTS.md §3.1; gen_items_walks.py ports every other
// function that reads the item type table, and leaves this one to this copy-port):
// - the record's item fields (type << 16 | index) become ids through hod::items::BuildId (ItemBuildId below): the
//   game's `T[type] + index` for an index in its kind's stock range, the extension id past it.
// And one in each half for the text bank of the package the record came from, for package numbers above 63 (textbank.h).
// And one at the end, for both halves: the drops that mods give the enemies shown (compendium_drops.h).
// Everything else is the generated code unchanged. The equivalence test (src/hod/tests/test_bestiary.cpp) runs it
// against the generated original on stock entries.
//
// HOD_PORT_TEST builds the file for that test: a plain C function instead of the hook.
#include "bestiary_ports.h"
#include "compendium_drops.h"
#include "textbank.h"

#include "../bestiary.h"
#include "../chars/current.h"  // (compendium_page.inc: the wide current character, chars/wide_sites.py)

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
// the functions the page calls (the test defines them)
extern "C" REX_FUNC(__savegprlr_17);
extern "C" REX_FUNC(__restgprlr_17);
extern "C" REX_FUNC(__savefpr_28);
extern "C" REX_FUNC(__restfpr_28);
extern "C" REX_FUNC(sub_82223348);
extern "C" REX_FUNC(sub_8224BA18);
extern "C" REX_FUNC(sub_823717A0);
extern "C" REX_FUNC(sub_82371880);
extern "C" REX_FUNC(sub_823C8D50);
extern "C" REX_FUNC(sub_823CA6D8);
extern "C" REX_FUNC(sub_823DC188);
extern "C" REX_FUNC(sub_823F9370);
extern "C" REX_FUNC(sub_823FEB30);
extern "C" REX_FUNC(sub_823FEC10);
extern "C" REX_FUNC(sub_823FECF0);
extern "C" REX_FUNC(sub_8245D9A0);
extern "C" REX_FUNC(sub_82755180);
extern "C" REX_FUNC(sub_827551C0);
extern "C" REX_FUNC(rexshim_memcpy);
#else
#include "harmonyrecomp_funcs.h"
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

#include "../items/items.h"

namespace {
// `T[type] + index` with T read from the game image (items.h BuildId).
inline uint64_t ItemBuildId(uint8_t* base, uint64_t base_word, uint64_t index) {
  uint32_t t[17];
  for (uint32_t k = 0; k < 17; ++k) t[k] = REX_LOAD_U32(::hod::items::kTypeTable + 4 * k);
  return ::hod::items::BuildId(t, base_word, index);
}
}  // namespace

PORT_FUNC(sub_823F82A0) {
#include "compendium_page.inc"
}
