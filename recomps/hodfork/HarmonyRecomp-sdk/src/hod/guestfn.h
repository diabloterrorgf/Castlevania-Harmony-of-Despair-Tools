// OpenHoD: replacing the host function of a guest address, for every caller (B-fork-module-answers-exe-calls).
//
// The SDK keeps two tables, and a guest's indirect call (bctrl: a vtable word, a function pointer) picks one by where
// the target lies (generated harmonyrecomp_pch.h REX_RESOLVE_INDIRECT_FUNC):
//   - a target inside the calling module: the module's guest dispatch table (behind its image);
//   - any other target, e.g. the exe calling a player module's ctrl vtable: rex::ppc::ResolveFunction, the
//     FunctionDispatcher's host map. TitleRuntime::FindFunction reads that map too.
// GuestAddressSpace::SetFunction writes the guest table alone, so an answer set with it is never seen by the exe, and
// FindFunction still gives the module's own code. FunctionDispatcher::SetFunction writes both. Every replacement of a
// loaded module's function in src/hod goes through Set (check_guestfn.py, run by run_tests).
#pragma once

#include <cstdint>

#include <rex/ppc/recompiled_code.h>

namespace rex::kernel {
class FunctionDispatcher;
class TitleRuntime;
}  // namespace rex::kernel

namespace hod::guestfn {

// The title's dispatcher, from any loaded XEX module (nullptr: no title is loaded). Not kept: the SDK's "Restart"
// makes a new one.
rex::kernel::FunctionDispatcher* DispatcherOf(rex::kernel::TitleRuntime& title);

// f runs for every later indirect call of addr, from its own module and from any other (a module's own direct bl is not
// redirected). False: no dispatcher, no f, or addr is in no loaded module.
bool SetIn(rex::kernel::FunctionDispatcher* dispatcher, uint32_t addr, ::PPCFunc* f);
bool Set(rex::kernel::TitleRuntime& title, uint32_t addr, ::PPCFunc* f);

}  // namespace hod::guestfn
