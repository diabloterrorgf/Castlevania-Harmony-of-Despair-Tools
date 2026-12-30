// OpenHoD: the mod host's event bus. The rules are in bus.h.
#include "bus.h"

#include <algorithm>
#include <chrono>
#include <cstdarg>
#include <cstdio>
#include <memory>
#include <mutex>
#include <thread>
#include <vector>

#include <rex/platform/thread.h>

namespace hod::bus {

namespace {

// The counters a raise changes are kept once per group of threads, each group's on cache lines of its own: the hooks
// around an enemy's think run on 4 or more worker threads at once, and one shared counter made each raise wait for the
// line from another core.
constexpr int kShards = 16;

int Shard() {
  static std::atomic<unsigned> next{0};
  thread_local constinit int mine = -1;
  if (mine < 0) mine = static_cast<int>(next.fetch_add(1, std::memory_order_relaxed) % kShards);
  return mine;
}

}  // namespace

struct Owner {
  std::string name;
  std::timed_mutex mu;
  // The thread holding mu, and its nesting depth (only that thread touches depth). A thread compares holder with
  // its own id: no other thread can store that id, so a relaxed read is enough.
  std::atomic<std::thread::id> holder{};
  int depth = 0;
  // Bumped by Unsubscribe: a chain entry runs only while its generation is the owner's.
  std::atomic<uint32_t> gen{0};
  std::atomic<bool> enabled{true};  // false after a handler threw (Enable switches it back on)
  // Raises between their generation check and the end of the gate (no lock held there), a counter per thread group:
  // Unsubscribe waits until each was 0 once after it bumped gen.
  struct alignas(64) Gating {
    std::atomic<int> n{0};
  };
  Gating gating[kShards];
  std::atomic<uint64_t> calls{0};
  std::atomic<uint64_t> busy_skips{0};
};

namespace {

struct Entry {
  Owner* owner;
  uint32_t gen;
  int order;
  uint64_t seq;
  Handler handler;
  void* user;
  Gate gate;
};

// (raised is in g_raised)
struct alignas(64) HookCounters {
  std::atomic<uint64_t> overlapped{0};
  std::atomic<uint64_t> consumed{0};
  std::atomic<int> in_flight{0};
  std::atomic<bool> consume_warned{false};
};

constexpr int kSlots = kHookCount == 0 ? 1 : kHookCount;

}  // namespace

struct Chain {
  std::vector<Entry> entries;  // sorted by (order, seq); never changed once published
  bool all_gated = false;      // every entry has a gate: overlaps are not counted (bus.h HookStats)
};

std::atomic<const Chain*> g_chains[kSlots] = {};

namespace {

HookCounters g_hooks[kSlots];
struct alignas(64) RaisedShard {
  std::atomic<uint64_t> n[kSlots];
};
RaisedShard g_raised[kShards];
std::atomic<void (*)(const char*)> g_log{nullptr};
uint64_t g_seq = 0;  // under WriteMutex

// Function statics: built on first use, whatever thread or static initialiser gets there first.
std::mutex& WriteMutex() {
  static std::mutex m;
  return m;
}
// Owners and replaced chains are never freed, not even at exit (a guest thread may still raise a hook then).
std::vector<Owner*>& Owners() {
  static auto* v = new std::vector<Owner*>();
  return *v;
}
std::vector<const Chain*>& Retired() {
  static auto* v = new std::vector<const Chain*>();
  return *v;
}

void Log(const char* format, ...) {
  auto* log = g_log.load(std::memory_order_acquire);
  if (!log) return;
  char line[512];
  va_list args;
  va_start(args, format);
  std::vsnprintf(line, sizeof(line), format, args);
  va_end(args);
  log(line);
}

bool LockOwner(Owner& o) {
  const auto me = std::this_thread::get_id();
  if (o.holder.load(std::memory_order_relaxed) == me) {
    ++o.depth;
    return true;
  }
  if (!o.mu.try_lock_for(std::chrono::milliseconds(kOwnerWaitMs))) return false;
  o.holder.store(me, std::memory_order_relaxed);
  o.depth = 1;
  return true;
}

void UnlockOwner(Owner& o) {
  if (--o.depth == 0) {
    o.holder.store(std::thread::id(), std::memory_order_relaxed);
    o.mu.unlock();
  }
}

bool ValidId(HookId id) {
  const int i = static_cast<int>(id);
  return i >= 0 && i < kHookCount;
}

// Publishes a new chain for hook i (under WriteMutex). An empty list publishes nullptr: the hook is disarmed.
void Publish(int i, std::vector<Entry> entries) {
  const Chain* next = nullptr;
  if (!entries.empty()) {
    std::stable_sort(entries.begin(), entries.end(), [](const Entry& a, const Entry& b) {
      return a.order != b.order ? a.order < b.order : a.seq < b.seq;
    });
    auto chain = std::make_unique<Chain>();
    chain->all_gated = std::all_of(entries.begin(), entries.end(), [](const Entry& e) { return e.gate != nullptr; });
    chain->entries = std::move(entries);
    next = chain.release();
  }
  const Chain* old = g_chains[i].exchange(next, std::memory_order_acq_rel);
  if (old) Retired().push_back(old);
}

}  // namespace

bool Raise(HookId id, PPCRegister* const* regs, int reg_count) {
  if (!ValidId(id)) return false;
  const int i = static_cast<int>(id);
  const Chain* chain = g_chains[i].load(std::memory_order_acquire);
  if (!chain) return false;
  HookCounters& counters = g_hooks[i];
  const int shard = Shard();
  const bool count_overlap = !chain->all_gated;
  g_raised[shard].n[i].fetch_add(1, std::memory_order_relaxed);
  if (count_overlap && counters.in_flight.fetch_add(1, std::memory_order_relaxed) > 0) {
    counters.overlapped.fetch_add(1, std::memory_order_relaxed);
  }
  HookCall call{id, regs, reg_count};
  bool consumed = false;
  for (const Entry& e : chain->entries) {
    Owner& o = *e.owner;
    if (!o.enabled.load(std::memory_order_acquire)) continue;
    Result result = Result::kContinue;
    bool ran = false;
    try {
      if (e.gate) {
        // (gating is raised before the generation is read, both seq_cst, and Unsubscribe bumps the generation
        // before it waits for gating to be 0: either this sees the new generation, or Unsubscribe waits for it)
        std::atomic<int>& gating = o.gating[shard].n;
        gating.fetch_add(1);
        bool open = false;
        try {
          open = o.gen.load() == e.gen && e.gate(call, e.user);
        } catch (...) {
          gating.fetch_sub(1);
          throw;
        }
        gating.fetch_sub(1);
        if (!open) continue;
      } else if (o.gen.load(std::memory_order_acquire) != e.gen) {
        continue;
      }
      if (!LockOwner(o)) {
        o.busy_skips.fetch_add(1, std::memory_order_relaxed);
        continue;
      }
      // Checked again under the lock: Unsubscribe bumps gen and then takes the lock, so a handler that got here
      // after Unsubscribe began never runs.
      if (o.enabled.load(std::memory_order_acquire) && o.gen.load(std::memory_order_acquire) == e.gen) {
        o.calls.fetch_add(1, std::memory_order_relaxed);
        ran = true;
        try {
          result = e.handler(call, e.user);
        } catch (...) {
          UnlockOwner(o);
          throw;
        }
      }
      UnlockOwner(o);
    } catch (const rex::ThreadStop&) {
      // (the runtime ends this guest thread: no fault of the handler, and nothing more may run on the thread)
      if (count_overlap) counters.in_flight.fetch_sub(1, std::memory_order_relaxed);
      throw;
    } catch (...) {
      o.enabled.store(false, std::memory_order_release);
      Log("openhod: bus: %s threw in %s (%s): every handler of it is off", o.name.c_str(), kHooks[i].name,
          ran ? "handler" : "gate");
      continue;
    }
    if (result == Result::kConsume) {
      if (kHooks[i].skippable) {
        consumed = true;
        counters.consumed.fetch_add(1, std::memory_order_relaxed);
        break;
      }
      if (!counters.consume_warned.exchange(true, std::memory_order_relaxed)) {
        Log("openhod: bus: %s consumed %s, which is not skippable: ignored", o.name.c_str(), kHooks[i].name);
      }
    }
  }
  if (count_overlap) counters.in_flight.fetch_sub(1, std::memory_order_relaxed);
  return consumed;
}

Owner* RegisterOwner(const std::string& name) {
  std::lock_guard<std::mutex> lock(WriteMutex());
  for (Owner* o : Owners()) {
    if (o->name == name) return o;
  }
  auto* owner = new Owner();
  owner->name = name;
  Owners().push_back(owner);
  return owner;
}

bool Subscribe(HookId id, Owner* owner, int order, Handler handler, void* user, Gate gate) {
  if (!ValidId(id) || !owner || !handler) return false;
  std::lock_guard<std::mutex> lock(WriteMutex());
  const int i = static_cast<int>(id);
  std::vector<Entry> entries;
  if (const Chain* old = g_chains[i].load(std::memory_order_acquire)) entries = old->entries;
  entries.push_back({owner, owner->gen.load(std::memory_order_acquire), order, g_seq++, handler, user, gate});
  Publish(i, std::move(entries));
  return true;
}

bool Unsubscribe(Owner* owner) {
  if (!owner) return false;
  {
    std::lock_guard<std::mutex> lock(WriteMutex());
    owner->gen.fetch_add(1);  // (seq_cst: see the gate in Raise)
    for (int i = 0; i < kHookCount; ++i) {
      const Chain* old = g_chains[i].load(std::memory_order_acquire);
      if (!old) continue;
      std::vector<Entry> kept;
      for (const Entry& e : old->entries) {
        if (e.owner != owner) kept.push_back(e);
      }
      if (kept.size() != old->entries.size()) Publish(i, std::move(kept));
    }
  }
  if (owner->holder.load(std::memory_order_relaxed) == std::this_thread::get_id()) {
    return false;  // (called from its own handler: waiting would wait for itself)
  }
  // (a gate running now finishes first. One pass over the counters is enough: a raise that adds itself to one already
  // seen at 0 reads the new generation after it, and its gate does not run)
  for (Owner::Gating& g : owner->gating)
    while (g.n.load() != 0) std::this_thread::yield();
  owner->mu.lock();  // (a handler of the owner that is running now finishes first)
  owner->mu.unlock();
  return true;
}

void Enable(Owner* owner) {
  if (owner) owner->enabled.store(true, std::memory_order_release);
}

bool RunAsOwner(Owner* owner, void (*fn)(void* user), void* user) {
  if (!owner || !fn || !owner->enabled.load(std::memory_order_acquire)) return false;
  if (!LockOwner(*owner)) {
    owner->busy_skips.fetch_add(1, std::memory_order_relaxed);
    return false;
  }
  try {
    fn(user);
  } catch (...) {
    UnlockOwner(*owner);
    throw;
  }
  UnlockOwner(*owner);
  return true;
}

int ArmedCount() {
  int n = 0;
  for (int i = 0; i < kHookCount; ++i) {
    if (g_chains[i].load(std::memory_order_acquire)) ++n;
  }
  return n;
}

OwnerStats StatsOf(const Owner* owner) {
  if (!owner) return {};
  return {owner->calls.load(std::memory_order_relaxed), owner->busy_skips.load(std::memory_order_relaxed),
          owner->enabled.load(std::memory_order_relaxed)};
}

HookStats StatsOf(HookId id) {
  if (!ValidId(id)) return {};
  const HookCounters& c = g_hooks[static_cast<int>(id)];
  uint64_t raised = 0;
  for (const RaisedShard& s : g_raised) raised += s.n[static_cast<int>(id)].load(std::memory_order_relaxed);
  return {raised, c.overlapped.load(std::memory_order_relaxed),
          c.consumed.load(std::memory_order_relaxed)};
}

const std::string& NameOf(const Owner* owner) {
  static const std::string none;
  return owner ? owner->name : none;
}

void SetLog(void (*log)(const char* line)) { g_log.store(log, std::memory_order_release); }

void ResetForTest() {
  std::lock_guard<std::mutex> lock(WriteMutex());
  for (int i = 0; i < kHookCount; ++i) {
    Publish(i, {});
    for (RaisedShard& s : g_raised) s.n[i] = 0;
    g_hooks[i].overlapped = 0;
    g_hooks[i].consumed = 0;
    g_hooks[i].consume_warned = false;
  }
  for (Owner* o : Owners()) {
    o->gen.fetch_add(1);
    o->enabled = true;
    o->calls = 0;
    o->busy_skips = 0;
  }
}

}  // namespace hod::bus
