// openhod: a DLC enemy's stand-in (its constructor sub_82250B78) as a copy-port: its generated body (standin_make.inc,
// written by gen_copyport.py from the codegen) with one edit (HoD Tools SCRIPT_ENEMIES_PLAN.md, row T-em-script-enemies):
// a record that is a script enemy gets OpenHoD's own object where the constructor would load a module and ask it for one
// (scriptenemy/body.h). For every other enemy it is the game's code. The behaviour engine's hook owns the name and runs
// this as the game's own function (behaviour/gen_bh_hooks.py PORTED). Tests: tests/test_scriptenemy_game.cpp;
// gen_copyport.py check keeps the copy current.
#include "../scriptenemy/body.h"
#include "../scriptenemy/dlccopy.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#else
#include "harmonyrecomp_funcs.h"
#endif

#define STANDIN_CALLS(X)                                                                                            \
  X(sub_8223FBB0) X(sub_82371AF8) X(sub_822491D0) X(sub_822492F8) X(sub_82523E48) X(sub_826565F0) X(sub_82656568)    \
  X(sub_823C3150) X(sub_8243F6D0) X(sub_82441B00) X(sub_82441F48) X(sub_82440F20) X(sub_8248A690) X(sub_82756D30)
#define X(f) extern "C" REX_FUNC(f);
#if defined(HOD_PORT_TEST)
STANDIN_CALLS(X)
extern "C" REX_FUNC(__savegprlr_23);
extern "C" REX_FUNC(__restgprlr_23);
extern "C" REX_FUNC(rexshim_memcpy);
extern "C" REX_FUNC(rexshim_memset);
#endif
#undef X

extern "C" REX_FUNC(openhod_port_sub_82250B78) {
#include "standin_make.inc"
}
