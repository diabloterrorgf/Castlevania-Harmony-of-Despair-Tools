// openhod: the counts behind capacity.h, read on the game's thread (the API's drain point).
#include "capacity.h"

#include <rex/kernel/guest_memory.h>
#include <rex/kernel/heap.h>
#include <rex/kernel/memory_view.h>
#include <rex/kernel/title_runtime.h>
#include <rex/logging/log_category.h>
#include <rex/ppc/context.h>

#include "levelrules/admit.h"
#include "ports/entitytable.h"
#include "ports/guestroom.h"
#include "ports/leftout.h"
#include "ports/listchain.h"
#include "ports/objheap.h"

namespace hod::capacity {
namespace {

bool Look(Stage* s) {
  auto* memory = REX_GUEST_MEMORY();
  uint8_t* base = memory ? memory->GetView().GetVirtualMembase() : nullptr;
  if (!base) return false;
  const admit::Counts c = admit::StageCounts();
  s->by_room = admit::Decides();
  s->made = c.admitted, s->refused = c.refused;
  s->needed = c.needed, s->needed_made = c.needed_made, s->needed_refused = c.needed_refused;
  s->why = c.refused ? admit::WhyText(c.why) : "";
  s->rows_live = entitytable::LiveRows(), s->rows_free = entitytable::FreeRows();
  const objheap::Totals h = objheap::HeapTotals(base, objheap::kHeapObjects);
  s->heap = h.bytes, s->heap_blocks = h.blocks, s->heap_objects = h.live;
  const guestroom::Free f = guestroom::Look();
  s->outside = f.outside, s->game = f.game, s->game_pieces = f.game_pieces, s->floor = f.floor, s->budget = f.budget;
  s->pictures = listchain::LastPictures(), s->commands = listchain::LastBytes();
  for (uint32_t i = 0; i < 2; i++) s->lists[i] = listchain::Lists(i);
  s->list_bytes = listchain::ListBytes();
  s->left_out = leftout::g_total.load(std::memory_order_relaxed);
  return true;
}

// Where a filling stage stands (admit.h). The textures' memory is the console's 512 MiB, in an address range of its own.
void LogRoom(const char* when, uint32_t made) {
  auto* runtime = REX_RUNTIME();
  if (!runtime) return;
  auto& space = static_cast<rex::kernel::GuestAddressSpace&>(runtime->GetGuestHeap());
  const auto mib = [](uint64_t bytes) { return static_cast<uint32_t>(bytes >> 20); };
  const guestroom::Free f = guestroom::Look();
  auto* textures = space.GetPhysicalHeap();
  const uint64_t free = textures ? uint64_t{textures->GetUnreservedPageCount()} * textures->GetPageSize() : 0;
  REXLOG_INFO(
      "openhod: memory: {}: {} enemies made; {} MiB left for more (free: {} MiB outside the game's range, {} MiB in it, {} "
      "MiB of that the game's); textures: {} MiB free; the game holds {} MiB",
      when, made, mib(guestroom::Left(true)), mib(f.outside), mib(f.game), mib(f.floor), mib(free),
      mib(uint64_t{space.GetTitlePages()} * 4096));
}

[[maybe_unused]] const bool g_set = (g_look = &Look, admit::SetRoomLog(&LogRoom), true);

}  // namespace
}  // namespace hod::capacity
