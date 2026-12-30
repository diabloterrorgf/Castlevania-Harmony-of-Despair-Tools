// openhod: guest memory outside the game's own heap (guestroom.h): the policy, over a Host.
#include "guestroom.h"

#include <algorithm>
#include <iterator>
#include <mutex>

namespace hod::guestroom {

namespace {

std::mutex g_mu;
Host g_host{};
bool g_known = false;
uint64_t g_left = 0;

// The free bytes of a range: every free piece, and those of kLeastPiece or more
void Walk(const Range& r, uint64_t* all, uint64_t* usable) {
  *all = *usable = 0;
  for (uint64_t at = r.lo; at < r.hi;) {
    uint32_t bytes = 0;
    bool free = false;
    if (!g_host.region(static_cast<uint32_t>(at), &bytes, &free) || bytes == 0) return;
    const uint64_t n = std::min<uint64_t>(bytes, r.hi - at);
    if (free) {
      *all += n;
      if (n >= kLeastPiece) *usable += n;
    }
    at += n;
  }
}

uint32_t FloorLocked() { return std::min(kGameFloor, g_host.budget_left()); }

}  // namespace

void SetHost(const Host& h) {
  std::lock_guard<std::mutex> lock(g_mu);
  g_host = h;
  g_known = false;
}

void NewLaunch() {
  std::lock_guard<std::mutex> lock(g_mu);
  g_known = false;
}

uint32_t Floor() {
  std::lock_guard<std::mutex> lock(g_mu);
  return g_host.take ? FloorLocked() : 0;
}

uint32_t Take(uint32_t bytes) {
  std::lock_guard<std::mutex> lock(g_mu);
  if (!g_host.take || bytes == 0 || bytes > 0xFFFFFFFFu - (kUnit - 1)) return 0;
  bytes = (bytes + kUnit - 1) & ~(kUnit - 1);
  for (const Range& r : kRanges) {
    if (bytes > r.hi - r.lo) continue;
    if (r.game) {
      uint64_t all = 0, usable = 0;
      Walk(r, &all, &usable);
      if (all < static_cast<uint64_t>(bytes) + FloorLocked()) continue;
    }
    uint32_t at = 0;
    if (g_host.take(r.lo, r.hi, bytes, &at) && at != 0) {
      g_known = false;
      return at;
    }
  }
  return 0;
}

void Give(uint32_t address) {
  std::lock_guard<std::mutex> lock(g_mu);
  if (!g_host.give || address == 0) return;
  g_host.give(address);
  g_known = false;
}

namespace {

// Where a table's `count` records from number k on would lie, in whole units.
struct Place {
  uint32_t at = 0, bytes = 0;  // the units under them
  uint32_t skip = 0;           // not free: how many bytes further to look again (0: free)
};

Place Fit(const Table& t, uint64_t k, uint32_t count, const Range* ranges, size_t n_ranges) {
  const uint32_t start = t.base + static_cast<uint32_t>(k * t.size);
  const uint64_t end = static_cast<uint64_t>(start) + static_cast<uint64_t>(count) * t.size;
  Place p;
  p.at = start & ~(kUnit - 1);
  const uint64_t bytes = ((end + kUnit - 1) & ~static_cast<uint64_t>(kUnit - 1)) - p.at;
  bool in = false;
  uint32_t next = 0xFFFFFFFFu;  // the way to the next range's start, around the end of the address space too
  for (size_t i = 0; i < n_ranges; ++i) {
    in |= p.at >= ranges[i].lo && p.at + bytes <= ranges[i].hi;
    if (const uint32_t way = ranges[i].lo - start; way != 0) next = std::min(next, way);
  }
  if (!in) {
    p.skip = next;
    return p;
  }
  p.bytes = static_cast<uint32_t>(bytes);
  for (uint64_t at = p.at; at < p.at + bytes;) {
    uint32_t run = 0;
    bool free = false;
    if (!g_host.region(static_cast<uint32_t>(at), &run, &free) || run == 0) run = kUnit, free = false;
    at += run;
    if (!free) {
      // (on to the next whole unit: a piece can end inside one, also before `start`)
      p.skip = static_cast<uint32_t>(((at + kUnit - 1) & ~static_cast<uint64_t>(kUnit - 1)) - start);
      return p;
    }
  }
  return p;
}

}  // namespace

uint32_t TakePlaces(const Table (&tables)[2], uint32_t first, uint32_t count, uint32_t (&blocks)[2]) {
  std::lock_guard<std::mutex> lock(g_mu);
  constexpr uint64_t kEnd = 0x80000000ull;
  const Table &ta = tables[0], &tb = tables[1];
  if (!g_host.take_at || !g_host.region || count == 0 || ta.size == 0 || tb.size == 0) return kNoPlace;
  if (static_cast<uint64_t>(count) * std::max(ta.size, tb.size) > 0x10000000u) return kNoPlace;
  const uint64_t step = kUnit / std::max(ta.size, tb.size) + 1;  // (a place that can't be had: a unit further)
  for (int pass = 0; pass < 3; ++pass) {
    Range ranges[std::size(kRanges)] = {};
    size_t n = 0;
    for (const Range& r : kRanges) {
      if (r.game && pass < 2) continue;
      if (r.game) {
        uint64_t all = 0, usable = 0;
        Walk(r, &all, &usable);
        if (all < static_cast<uint64_t>(count) * (ta.size + tb.size) + 4 * kUnit + FloorLocked()) continue;
      }
      ranges[n++] = r;
      if (pass == 0) {
        ranges[0].hi = r.lo + (r.hi - r.lo) / 3;
        break;
      }
    }
    for (uint64_t k = first; k + count <= kEnd;) {
      const Place a = Fit(ta, k, count, ranges, n);
      if (a.skip) {
        k += (static_cast<uint64_t>(a.skip) + ta.size - 1) / ta.size;
        continue;
      }
      const Place b = Fit(tb, k, count, ranges, n);
      if (b.skip) {
        k += (static_cast<uint64_t>(b.skip) + tb.size - 1) / tb.size;
        continue;
      }
      const bool same = a.at < b.at + b.bytes && b.at < a.at + a.bytes;  // (both in one free piece)
      if (!same && g_host.take_at(a.at, a.bytes)) {
        if (g_host.take_at(b.at, b.bytes)) {
          g_known = false;
          blocks[0] = a.at, blocks[1] = b.at;
          return static_cast<uint32_t>(k);
        }
        g_host.give(a.at);  // (someone else took the other one meanwhile)
      }
      k += step;
    }
  }
  return kNoPlace;
}

Free Look() {
  std::lock_guard<std::mutex> lock(g_mu);
  Free f;
  if (!g_host.region) return f;
  for (const Range& r : kRanges) {
    uint64_t all = 0, usable = 0;
    Walk(r, &all, &usable);
    if (r.game) f.game += all, f.game_pieces += usable;
    else f.outside += usable;
  }
  f.floor = FloorLocked(), f.budget = g_host.budget_left();
  return f;
}

uint64_t Left(bool fresh) {
  std::lock_guard<std::mutex> lock(g_mu);
  if (!g_host.region) return 0;
  if (g_known && !fresh) return g_left;
  g_left = 0;
  for (const Range& r : kRanges) {
    uint64_t all = 0, usable = 0;
    Walk(r, &all, &usable);
    if (r.game) {
      const uint64_t floor = FloorLocked();
      usable = all > floor ? std::min(usable, all - floor) : 0;
    }
    g_left += usable;
  }
  g_known = true;
  return g_left;
}

}  // namespace hod::guestroom
