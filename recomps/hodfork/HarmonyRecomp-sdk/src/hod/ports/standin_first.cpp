// openhod: the DLC stand-in's first update (sub_822510C8, the vtable 0x821E1960's slot +8) as a copy-port: its
// generated body (standin_first.inc, written by gen_copyport.py from the codegen) with one edit (dlcvar.h; HoD Map
// Editor row T-recomp-fork-dlc-variant-names): right before the sprite load of each part (vt+0x34), a recoloured DLC
// variant listed in baseclones.txt's dlcopd lines gets its main .opd by its own name. Everything else is the generated
// code unchanged. The tests (src/hod/tests/test_dlcvar.cpp) cover the rule; gen_copyport.py check keeps the copy current.
#include "../dlcvar.h"

#include <rex/logging/log_category.h>

#include "harmonyrecomp_funcs.h"
#include "port_common.h"

namespace {
void LogLine(const std::string& line) { REXLOG_INFO("openhod: {}", line); }
const bool kLogSet = (::hod::dlcvar::SetLog(&LogLine), true);
}  // namespace

PORT_FUNC(sub_822510C8) {
#include "standin_first.inc"
}
