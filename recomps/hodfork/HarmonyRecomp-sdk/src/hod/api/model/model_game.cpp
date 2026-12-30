// OpenHoD game API: the model in the game (model_game.h). The guest memory behind the views (the runtime's memory
// view: only committed bytes the title itself could read or write; an address it can't is a refused read, never a
// host fault)
// and the boot check against the running build's function table. Reads only at boot.
#include "model_game.h"

#include <cstring>

#include <rex/kernel/guest_memory.h>
#include <rex/kernel/heap.h>
#include <rex/kernel/memory_view.h>
#include <rex/kernel/title_runtime.h>
#include <rex/logging/log_category.h>
#include <rex/ppc/context.h>

#include "model.h"

namespace hod::api::model {

namespace {

class GuestMem final : public Mem {
 public:
  bool Read(uint32_t addr, void* out, uint32_t n) const override {
    const uint8_t* p = At(addr, n, rex::kernel::kMemoryProtectRead);
    if (!p) return false;
    std::memcpy(out, p, n);
    return true;
  }
  bool Write(uint32_t addr, const void* in, uint32_t n) const override {
    uint8_t* p = const_cast<uint8_t*>(At(addr, n, rex::kernel::kMemoryProtectRead | rex::kernel::kMemoryProtectWrite));
    if (!p) return false;
    std::memcpy(p, in, n);
    return true;
  }

 private:
  // Committed with the protect bits `need` (TryTranslateVirtual checks only the protect bits, which a page the title
  // only reserved also has while the host has no memory behind it: the game's heap reserves PAGE_READWRITE, 8265B5F0;
  // the same rule as src/online/game/desync_game.cpp Readable).
  static bool Usable(rex::kernel::GuestAddressSpace& space, uint32_t a, uint32_t need) {
    rex::kernel::BaseHeap* heap = space.LookupHeap(a);
    uint32_t protect = 0, state = 0;
    return heap && heap->QueryProtect(a, &protect, &state) && (state & rex::kernel::kMemoryAllocationCommit) &&
           (protect & need) == need;
  }
  // The host address of [addr, addr + n) when the title could access its first and last byte with `need` on committed
  // pages (the reads here are at most a page: the first and last byte's pages cover them), else null.
  static const uint8_t* At(uint32_t addr, uint32_t n, uint32_t need) {
    if (addr < 0x10000u || !n || n > 0x1000 || uint64_t(addr) + n > 0x100000000ull) return nullptr;
    auto* runtime = REX_RUNTIME();
    if (!runtime) return nullptr;
    auto& space = static_cast<rex::kernel::GuestAddressSpace&>(runtime->GetGuestHeap());
    if (!Usable(space, addr, need) || !Usable(space, addr + n - 1, need)) return nullptr;
    const auto* first = space.TranslateVirtual<const uint8_t*>(addr);
    const auto* last = space.TranslateVirtual<const uint8_t*>(addr + n - 1);
    if (!first || last != first + (n - 1)) return nullptr;
    return first;
  }
};

GuestMem g_mem;
Model g_model(&g_mem);

uint8_t* GuestBase() {   // (the hooks' base: the calling guest thread's, else the memory view's)
  const rex::ppc::BoundThread bound = rex::ppc::GetBoundThread();
  if (bound.base) return bound.base;
  auto* memory = REX_GUEST_MEMORY();
  return memory ? memory->GetView().GetVirtualMembase() : nullptr;
}
FastGuestMem g_fast_mem(&GuestBase);
Model g_fast(&g_fast_mem);

}  // namespace

const Model& Live() { return g_model; }
const Model& LiveFast() { return g_fast; }
const Mem& FastMem() { return g_fast_mem; }

void Boot(rex::kernel::TitleRuntime& title, const char* build) {
  Model::Env env;
  env.build = build ? build : "";
  env.function_exists = [&title](uint32_t fn) {
    const auto f = title.FindFunction(fn);
    return f && *f != nullptr;
  };
  for (const std::string& line : g_model.Check(env)) REXLOG_INFO("openhod: {}", line);
  g_fast = g_model;   // (its names; Boot runs before the game's threads, so no hot reader sees the copy half-made)
  g_fast.SetMem(&g_fast_mem);
}

}  // namespace hod::api::model
