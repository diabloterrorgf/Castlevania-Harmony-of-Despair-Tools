// openhod: the enemy manager's record loader (sub_8224D090) as a copy-port: its generated body (enemyrec_loader.inc,
// written by gen_copyport.py from the codegen) with four edits (enemyrec.h; HoD Map Editor docs/research/
// OPENHOD_LIMITS.md E1, row T-recomp-fork-limit-enemy-records):
// - the package pass starts the allocator (enemyrec::Begin, with the base file's record count);
// - a package record's index comes from enemyrec::Assign in place of 56 + (N - 1) * 10 + pos: the same index whenever
//   the stock game would load the record, else an index from 1046, so a package is not held to 10 records;
// - the EnemyParam path's buffer gets room for a number of any length (packages.h), the portrait path's for its whole name;
// - the portrait's number follows the record's owner (enemyrec::PortraitNumber).
// After the body, enemyrec::Loaded tells the identity registry that the record map is whole.
// Everything else is the generated code unchanged: the base file, the file objects, the record, name and package maps
// and the highest index (+656). The equivalence test (src/hod/tests/test_enemyrec.cpp) runs it against the generated
// original on stock packages.
//
// HOD_PORT_TEST builds the file for that test: a plain C function instead of the hook.
#include "../enemyrec.h"
#include "packages.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
// the functions the loader calls (the test defines them)
extern "C" REX_FUNC(__savegprlr_14);
extern "C" REX_FUNC(__restgprlr_14);
extern "C" REX_FUNC(sub_825FC4B0);
extern "C" REX_FUNC(sub_8259C750);
extern "C" REX_FUNC(sub_82378958);
extern "C" REX_FUNC(sub_825BFF28);
extern "C" REX_FUNC(sub_8224DFC8);
extern "C" REX_FUNC(sub_827551C0);
extern "C" REX_FUNC(sub_8259C830);
extern "C" REX_FUNC(sub_825FC588);
extern "C" REX_FUNC(sub_82755080);
extern "C" REX_FUNC(sub_82596378);
extern "C" REX_FUNC(sub_8224D6F0);
extern "C" REX_FUNC(sub_823916C0);
#else
#include <rex/logging/log_category.h>

#include "harmonyrecomp_funcs.h"
#define PORT_FUNC(name) REX_HOOK_RAW(name)
namespace {
void LogLine(const std::string& line) { REXLOG_INFO("{}", line); }
const bool kLogSet = (::hod::enemyrec::SetLog(&LogLine), true);
}  // namespace
#endif

static REX_FUNC(EnemyRecordLoader) {
#include "enemyrec_loader.inc"
}

PORT_FUNC(sub_8224D090) {
  EnemyRecordLoader(ctx, base);
  hod::enemyrec::Loaded();
}
