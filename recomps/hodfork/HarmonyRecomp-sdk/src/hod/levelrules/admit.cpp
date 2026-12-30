// openhod: whether a mod chapter's stage can take one more enemy (admit.h).
#include "admit.h"

#include <algorithm>
#include <atomic>

#include "../ports/entitytable.h"
#include "../ports/objheap.h"
#include "../ports/port_common.h"

namespace hod::admit {

namespace {

std::atomic<bool> g_decides{false}, g_online{false}, g_load_logged{false};
std::atomic<uint32_t> g_list_max{kListUnagreed}, g_entries{0};
std::atomic<uint32_t> g_owed{0}, g_later{0}, g_admitted{0}, g_refused{0};
std::atomic<Why> g_why{Why::kOk};
std::atomic<uint32_t> g_needed{0}, g_needed_made{0}, g_needed_refused{0};

// The stage loader's thread only: what is still kept back, and the smallest ordinary request refused in this load (the
// load frees nothing, so a bigger one needs no second look at a full memory)
needed::Need g_kept{};
void (*g_on_short)() = nullptr;
bool g_short = false;  // told already in this stage
void (*g_room_log)(const char* when, uint32_t made) = nullptr;
bool g_loading = false;
uint32_t g_load_refused = 0;
Why g_load_why = Why::kOk;

Why Check(PPCContext& ctx, uint8_t* base, uint32_t count, uint32_t next_id, uint32_t needed_objects, uint32_t later) {
  const bool needed = needed_objects != 0;
  // the objects asked for, with those kept back when the request is an ordinary one
  const uint64_t objects = needed ? std::max(count, needed_objects) : static_cast<uint64_t>(count) + g_kept.objects;
  if (next_id + objects + later > kIdsEnd) return Why::kIds;
  const uint64_t keep = needed ? kRowsKept : std::max(kRowsKept, entitytable::LiveRows());
  if (entitytable::FreeRows() < keep + objects + later + g_later.load()) return Why::kRows;
  // (a needed enemy may use kKeep: the ordinary ones left it alone)
  const uint64_t total = (needed ? 0 : kKeep) + static_cast<uint64_t>(g_owed.load()) * kOwed +
                         (static_cast<uint64_t>(g_later.load()) + later) * kLater + objects * (kPiece + kOwed);
  return objheap::HasRoom(ctx, base, objheap::kHeapObjects, kPiece, total) ? Why::kOk : Why::kMemory;
}

// Counts `count` refused enemies; the first refusal, and the first of a needed one, are logged
void Refused(uint32_t count, Why why, bool needed) {
  if (g_refused.fetch_add(count) == 0) {
    g_why = why;
    PORT_LOG("openhod: enemies: refused after %u: %s (%u object rows free, room kept back for %u needed enemies)",
             g_admitted.load(), WhyText(why), entitytable::FreeRows(), g_kept.enemies);
  }
  if (needed && g_needed_refused.fetch_add(count) == 0)
    PORT_LOG("openhod: enemies: a boss or an enemy the stage waits for was refused: %s", WhyText(why));
}

// A needed enemy's request is answered: its share is no longer kept back
void TakeKept(uint32_t count, uint32_t objects, uint32_t later) {
  g_kept.enemies -= std::min(g_kept.enemies, count);
  g_kept.objects -= std::min(g_kept.objects, objects);
  g_kept.later -= std::min(g_kept.later, later);
}

void LogRoom(const char* when) {
  if (g_room_log) g_room_log(when, g_admitted.load());
}

// `count` more enemies made
void Made(uint32_t count) {
  const uint32_t before = g_admitted.fetch_add(count);
  if (before / kLogEvery != (before + count) / kLogEvery) LogRoom("filling");
}

void LogCounts(const char* when) {
  const Counts c = StageCounts();
  if (c.refused != 0)
    PORT_LOG("openhod: enemies: %s: %u made, %u refused (%s); %u of %u needed ones made", when, c.admitted, c.refused,
             WhyText(c.why), c.needed_made, c.needed);
}

}  // namespace

const char* WhyText(Why w) {
  switch (w) {
    case Why::kOk: return "room";
    case Why::kMemory: return "no guest memory left";
    case Why::kRows: return "the game's 16-bit object handles are used up";
    case Why::kIds: return "the game's 16-bit enemy net ids are used up";
    case Why::kList: return "the online enemy limit";
  }
  return "?";
}

void StageStart(bool mod, bool online) {
  g_owed = 0, g_later = 0, g_admitted = 0, g_refused = 0, g_why = Why::kOk, g_load_logged = false;
  g_needed = 0, g_needed_made = 0, g_needed_refused = 0;
  g_kept = {}, g_loading = false, g_load_refused = 0;
  g_decides = mod && !online, g_online = mod && online;
  g_list_max = kListUnagreed, g_entries = 0, g_short = false;
  if (mod) LogRoom("stage start");
}

void SetRoomLog(void (*log)(const char* when, uint32_t made)) { g_room_log = log; }

void StageEnd() {
  LogCounts("stage end");
  g_decides = false, g_online = false;
}

void Updated() {
  g_owed = 0, g_later = 0;
  if ((g_decides || g_online) && g_admitted != 0 && !g_load_logged.exchange(true)) LogCounts("stage load");
}

bool Decides() { return g_decides; }

bool Online() { return g_online; }
void SetListMax(uint32_t entries) { g_list_max = entries; }
uint32_t ListMax() { return g_list_max; }
uint32_t Entries() { return g_entries; }
void SetShort(void (*on_short)()) { g_on_short = on_short; }

uint32_t Offer(PPCContext& ctx, uint8_t* base, uint32_t next_id) {
  // rows: one kept for each living object, as Check asks of an offline stage
  const uint32_t rows = entitytable::FreeRows(), ids = next_id < kIdsEnd ? kIdsEnd - next_id : 0;
  uint32_t lo = 0, hi = std::min({rows / 2, rows > kRowsKept ? rows - kRowsKept : 0, ids});
  while (lo < hi) {  // the largest with room for it
    const uint32_t n = lo + (hi - lo + 1) / 2;
    if (objheap::HasRoom(ctx, base, objheap::kHeapObjects, kPiece, kKeep + n * kEntry)) lo = n;
    else hi = n - 1;
  }
  return lo;
}

Counts StageCounts() {
  return {g_admitted.load(), g_refused.load(), g_why.load(), g_needed.load(), g_needed_made.load(), g_needed_refused.load()};
}

void LoadBegin(const needed::Need& need) {
  g_kept = need, g_needed = need.enemies;
  g_loading = true, g_load_refused = 0;
  LogRoom("before the first enemy");
}

void LoadEnd() { g_kept = {}, g_loading = false; }

bool Listed(PPCContext& ctx, uint8_t* base, uint32_t count, uint32_t needed_objects, uint32_t later, bool copy,
            bool* no_room) {
  *no_room = false;
  if (!g_online || count == 0) return true;
  const bool needed = needed_objects != 0;
  const uint32_t objects = std::max(count, needed_objects);
  const uint64_t ask = static_cast<uint64_t>(objects) + later;
  if (!needed && !copy && g_entries + static_cast<uint64_t>(g_kept.objects) + g_kept.later + ask > g_list_max) {
    Refused(count, Why::kList, false);
    return false;
  }
  if (needed) TakeKept(count, needed_objects, later);
  g_entries += static_cast<uint32_t>(ask);  // (whatever becomes of it here: the others have it)
  const uint64_t total = static_cast<uint64_t>(g_owed.load()) * kOwed +
                         (static_cast<uint64_t>(g_later.load()) + later) * kLater +
                         static_cast<uint64_t>(objects) * (kPiece + kOwed);
  const Why why = entitytable::FreeRows() < ask + g_later.load() ? Why::kRows
                  : objheap::HasRoom(ctx, base, objheap::kHeapObjects, kPiece, total) ? Why::kOk : Why::kMemory;
  if (why != Why::kOk) {
    *no_room = true;
    Refused(count, why, needed);
    if (!g_short && g_on_short) g_short = true, g_on_short();
    return false;
  }
  g_owed += objects, g_later += later;
  if (needed) g_needed_made += count;
  Made(count);
  return true;
}

bool Enemies(PPCContext& ctx, uint8_t* base, uint32_t count, uint32_t next_id, uint32_t needed_objects,
             uint32_t later) {
  if (!g_decides || count == 0) return true;
  const bool needed = needed_objects != 0;
  const bool known = !needed && g_loading && g_load_refused != 0 && count + later >= g_load_refused;
  const Why why = known ? g_load_why : Check(ctx, base, count, next_id, needed_objects, later);
  if (needed) TakeKept(count, needed_objects, later);
  if (why == Why::kOk) {
    g_owed += std::max(count, needed_objects), g_later += later;
    Made(count);
    if (needed) g_needed_made += count, g_load_refused = 0;  // (it may have taken less than was kept back)
    return true;
  }
  // (one refused without a look was as big or bigger: the smallest stays)
  if (!needed && g_loading && !known) g_load_refused = count + later, g_load_why = why;
  Refused(count, why, needed);
  return false;
}

}  // namespace hod::admit
