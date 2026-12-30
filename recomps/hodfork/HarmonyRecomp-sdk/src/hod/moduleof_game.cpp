// OpenHoD: the module of a guest module handle, read from the runtime (moduleof.h).
#include "moduleof.h"

#include <rex/kernel/object/module_object.h>
#include <rex/kernel/object/object_table.h>
#include <rex/kernel/title_runtime.h>

namespace hod::moduleof {

bool OfHandle(void* entry, Module* out) {
  auto* runtime = REX_RUNTIME();
  if (!runtime || !entry) return false;
  const auto handle = rex::kernel::ModuleObject::FromHModule(*runtime, entry);
  if (!handle) return false;
  auto module = runtime->GetObjectTable().Get<rex::kernel::ModuleObject>(handle);   // (pinned while it is read)
  if (!module) return false;
  const rex::kernel::XEXModule* xex = module->GetXEX();
  if (!xex || !xex->GetBaseAddress() || !xex->GetImageSize()) return false;
  out->path = module->user.recompiled_key;
  out->base = xex->GetBaseAddress();
  out->size = xex->GetImageSize();
  out->fixed = FixedAt(out->base, out->path);
  return true;
}

}  // namespace hod::moduleof
