// openhod: the game's file table grows (filetable.h).
#include "filetable.h"

#include <atomic>
#include <cstring>

#include "guestroom.h"
#include "port_common.h"

using hod::port::L32;
using hod::port::S32;

namespace hod::filetable {

namespace {
std::atomic<uint32_t> g_full{0};
}

uint32_t RecordsFor(uint32_t game_count) { return game_count < kRecords ? kRecords : game_count; }

int32_t More(uint8_t* base, uint32_t table) {
  const uint32_t count = L32(base, table), begin = L32(base, table + kBegin), names = L32(base, table + kNames);
  const guestroom::Table tables[2] = {{begin, kRecord}, {names, kName}};
  uint32_t blocks[2] = {};
  const uint32_t first = guestroom::TakePlaces(tables, count, kMore, blocks);
  if (first == guestroom::kNoPlace) {
    if (g_full.fetch_add(1, std::memory_order_relaxed) == 0)
      PORT_LOG("openhod: file table: %u files are loaded and there is no memory for more: a file was not loaded", count);
    return -1;
  }
  // as the constructor leaves them: state 0 and no name, each naming the next free one (all below 0x80000000, where
  // guest and host addresses differ by `base` alone)
  const uint32_t records = begin + first * kRecord, name = names + first * kName;
  std::memset(base + records, 0, kMore * kRecord);
  std::memset(base + name, 0, kMore * kName);
  for (uint32_t i = 1; i < kMore; ++i)
    S32(base, records + i * kRecord + kNextFree, i + 1 < kMore ? first + i + 1 : 0xFFFFFFFFu);
  S32(base, records + kNextFree, 0xFFFFFFFFu);  // (the first one is taken)
  S32(base, table + kFreeHead, first + 1);
  S32(base, table, count + kMore);
  PORT_LOG("openhod: file table: %u records in use, %u more (from number %u: records at %08X, names at %08X)", count,
           kMore, first, records, name);
  return static_cast<int32_t>(first);
}

uint32_t FullCount() { return g_full.load(std::memory_order_relaxed); }

}  // namespace hod::filetable

// sub_825B45E0(table, count): the file table's constructor, called once at boot (sub_82221030, count 0x800). The
// game's own code, with the count raised.
extern "C" REX_FUNC(__imp__sub_825B45E0);
PORT_FUNC(sub_825B45E0) {
  const uint32_t game = ctx.r4.u32;
  ctx.r4.u64 = hod::filetable::RecordsFor(game);
  PORT_LOG("openhod: file table: %u records (the game's %u)", ctx.r4.u32, game);
  __imp__sub_825B45E0(ctx, base);
}
