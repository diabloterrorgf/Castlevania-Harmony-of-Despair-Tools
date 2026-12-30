// OpenHoD: the Shanoa / Fuma copy-ports with a per-character weapon index (modules.h E-3; OPENHOD_CHAR_MODULES.md
// E-3; T-recomp-fork-uuid-char-modules). The bodies are charmod_ports.inc (gen_charmod_ports.py: the codegen's bodies
// of the template functions, checked against the plain module's code); modules_game.cpp checks each loaded template
// image against charmod_ports_words.inc and registers these over the image's functions (SetFunction), and answers
// CHARMOD_PARAMS: the image's base and the weapon index for the player whose ctrl the function runs for.
// CHARMOD_WEAPON: the index Shanoa's states compare for a weapon (a mod's as a glyph or as the player's own weapon:
// items/glyphw.h).
#include "generated/default/harmonyrecomp_init.h"  // the codegen's macros and GPR helpers (as items_walks.cpp)
#include <rex/ppc/hook.h>

#include "../items/glyphw_game.h"
#include "modules.h"

namespace hod::chars::modules {
PortParams ParamsFor(const PPCContext& ctx, uint8_t* base, int tmpl, uint32_t ctrl);  // modules_game.cpp
}  // namespace hod::chars::modules

#define CHARMOD_PORT(t, name) extern "C" REX_FUNC(openhod_charmod_##t##_##name)
#define CHARMOD_PARAMS(t, ctrl) \
  ::hod::chars::modules::ParamsFor(ctx, base, ::hod::chars::modules::kPort_##t, (ctrl))

#define CHARMOD_WEAPON(index) ::hod::items::glyphw::As(ctx, base, (index), p.value)

#include "charmod_ports.inc"

namespace hod::chars::modules {

// The port function of kPortDefs[i] (PortDefs); nullptr past the end.
PPCFunc* PortFunction(size_t i) {
#define CHARMOD_PORT_FN(t, name) &openhod_charmod_##t##_##name,
  static PPCFunc* const kFns[] = {CHARMOD_PORT_LIST(CHARMOD_PORT_FN)};
#undef CHARMOD_PORT_FN
  return i < std::size(kFns) ? kFns[i] : nullptr;
}

}  // namespace hod::chars::modules
