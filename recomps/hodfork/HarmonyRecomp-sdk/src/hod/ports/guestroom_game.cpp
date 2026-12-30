// openhod: guestroom.h's Host over the runtime's guest address space.
#include <rex/kernel/guest_memory.h>
#include <rex/kernel/heap.h>
#include <rex/kernel/title_runtime.h>

#include "guestroom.h"
#include "listchain.h"

namespace hod::guestroom {
namespace {

rex::kernel::GuestAddressSpace* Space() {
  auto* runtime = REX_RUNTIME();
  return runtime ? &static_cast<rex::kernel::GuestAddressSpace&>(runtime->GetGuestHeap()) : nullptr;
}

bool HostTake(uint32_t lo, uint32_t hi, uint32_t bytes, uint32_t* out) {
  auto* space = Space();
  rex::kernel::BaseHeap* heap = space ? space->LookupHeap(lo) : nullptr;
  // (no kMemoryAllocationTitle: it would count against the game's budget, guestroom.h)
  // (the runtime rounds the top end up to the alignment: the last unit's start, not its last byte)
  return heap && heap->AllocRange(lo, hi - kUnit, bytes, kUnit,
                                  rex::kernel::kMemoryAllocationReserve | rex::kernel::kMemoryAllocationCommit,
                                  rex::kernel::kMemoryProtectRead | rex::kernel::kMemoryProtectWrite, true, out);
}

bool HostTakeAt(uint32_t address, uint32_t bytes) {
  auto* space = Space();
  rex::kernel::BaseHeap* heap = space ? space->LookupHeap(address) : nullptr;
  constexpr uint32_t kReadWrite = rex::kernel::kMemoryProtectRead | rex::kernel::kMemoryProtectWrite;
  // (reserved first, on its own: only then does the runtime refuse pages someone has; reserve and commit in one call
  // takes them over)
  if (!heap || !heap->AllocFixed(address, bytes, kUnit, rex::kernel::kMemoryAllocationReserve, kReadWrite)) return false;
  if (heap->AllocFixed(address, bytes, kUnit, rex::kernel::kMemoryAllocationCommit, kReadWrite)) return true;
  heap->Release(address);
  return false;
}

void HostGive(uint32_t address) {
  auto* space = Space();
  if (rex::kernel::BaseHeap* heap = space ? space->LookupHeap(address) : nullptr) heap->Release(address);
}

bool HostRegion(uint32_t address, uint32_t* bytes, bool* free) {
  auto* space = Space();
  rex::kernel::BaseHeap* heap = space ? space->LookupHeap(address) : nullptr;
  rex::kernel::HeapAllocation info{};
  if (!heap || !heap->QueryRegionInfo(address, &info)) return false;
  *bytes = info.region_size;
  *free = info.state == 0;
  return true;
}

uint32_t HostBudgetLeft() {
  auto* space = Space();
  const uint64_t budget = space ? space->GetBudgetPages() : 0, used = space ? space->GetTitlePages() : 0;
  if (budget == 0) return 0xFFFFFFFFu;
  const uint64_t left = budget > used ? (budget - used) * 4096 : 0;
  return left > 0xFFFFFFFFull ? 0xFFFFFFFFu : static_cast<uint32_t>(left);
}

[[maybe_unused]] const bool g_set = (SetHost({&HostTake, &HostGive, &HostRegion, &HostBudgetLeft, &HostTakeAt}),
                                     listchain::g_free_pages = [] { return Look().game_pieces; }, true);

}  // namespace
}  // namespace hod::guestroom
