// OpenHoD: replacing the host function of a guest address (guestfn.h).
#include "guestfn.h"

#include <rex/kernel/function_dispatcher.h>
#include <rex/kernel/object/module_object.h>
#include <rex/kernel/object/object_table.h>
#include <rex/kernel/title_runtime.h>

namespace hod::guestfn {

rex::kernel::FunctionDispatcher* DispatcherOf(rex::kernel::TitleRuntime& title) {
  for (auto& module : title.GetObjectTable().All<rex::kernel::ModuleObject>()) {
    const rex::kernel::XEXModule* xex = module->GetXEX();  // (nullptr: a kernel module, xam / xboxkrnl)
    if (xex && xex->GetFunctionDispatcher()) return xex->GetFunctionDispatcher();
  }
  return nullptr;
}

bool SetIn(rex::kernel::FunctionDispatcher* dispatcher, uint32_t addr, ::PPCFunc* f) {
  // (FindCallerModuleBase first: the dispatcher's SetFunction treats an address in no module as a fatal mistake)
  return dispatcher && f && dispatcher->FindCallerModuleBase(addr) && dispatcher->SetFunction(addr, f);
}

bool Set(rex::kernel::TitleRuntime& title, uint32_t addr, ::PPCFunc* f) { return SetIn(DispatcherOf(title), addr, f); }

}  // namespace hod::guestfn
