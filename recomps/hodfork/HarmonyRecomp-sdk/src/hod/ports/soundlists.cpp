// openhod: the game's sound lists grow (soundlists.h). Ports of the game's request functions, read from the generated
// code of title update 2:
// - sub_825908D0 (take a ring slot) has no caller left: Enqueue below does its work;
// - sub_82590550 (load a file of the game's own list by number), sub_82590680 (load a file by path) and
//   sub_82590788 (unload every file of a group and kind) are rewritten;
// - sub_8258FED8 (the loader's step, called every 8 ms with the mutex held) and the engine's three "add a bank"
//   functions run the game's code, with the lists topped up or grown around it.
// Up to 32 requests and 64 jobs the memory is the game's, byte for byte (src/hod/tests/test_soundlists.cpp).
//
// HOD_PORT_TEST builds the file for that test: the ports are port_sub_X, and the test routes sub_X to the port or to
// the game's original.
#include "soundlists.h"

#include <cstdio>
#include <cstring>
#include <deque>
#include <string>
#include <vector>

#include <rex/memory/mapped_ptr.h>
#include <rex/ppc/context.h>
#include <rex/ppc/recompiled_code.h>

#if defined(HOD_PORT_TEST)
#define PORT_FUNC(name) extern "C" REX_FUNC(port_##name)
#define PORT_LOG(...) (std::printf("log: "), std::printf(__VA_ARGS__), std::printf("\n"))
#else
#include <rex/logging/log_category.h>
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#define PORT_LOG(...) REXLOG_INFO("{}", Fmt(__VA_ARGS__))
#endif

extern "C" REX_FUNC(sub_82657AA8);  // wait for a handle (r3, r4 = -1: no time limit)
extern "C" REX_FUNC(sub_82657AB0);  // release a mutex (r3)
extern "C" REX_FUNC(sub_826559D0);  // XPhysicalAlloc's wrapper (as soundheap.cpp calls it)
extern "C" REX_FUNC(__imp__sub_8258FED8);
extern "C" REX_FUNC(__imp__sub_825CEFA0);
extern "C" REX_FUNC(__imp__sub_825CED10);
extern "C" REX_FUNC(__imp__sub_825CEE48);

namespace hod::soundlists {

namespace {

#if !defined(HOD_PORT_TEST)
template <typename... A>
std::string Fmt(const char* f, A... a) {
  char buf[256];
  std::snprintf(buf, sizeof buf, f, a...);
  return buf;
}
#endif

inline uint8_t* P(uint8_t* b, uint32_t a) { return rex::memory::GuestPtr<uint8_t*>(b, a); }
inline uint32_t L(uint8_t* b, uint32_t a) {
  return __builtin_bswap32(*reinterpret_cast<volatile uint32_t*>(P(b, a)));
}
inline void S(uint8_t* b, uint32_t a, uint32_t v) {
  *reinterpret_cast<volatile uint32_t*>(P(b, a)) = __builtin_bswap32(v);
}

struct Request {
  uint32_t type, job;
  bool named;        // (a file of the game's own list has no path: the game leaves the slot's path alone)
  std::string path;
};
struct Block {
  uint32_t at, count;
};

// Both only under the loader's mutex.
std::deque<Request> g_waiting;                 // requests the ring has no slot for yet, oldest first
std::vector<Block> g_jobs = {{kJobs, kStockJobs}};

class Locked {
 public:
  Locked(PPCContext& ctx, uint8_t* base) : ctx_(ctx), base_(base) {
    ctx.r3.u64 = L(base, kMutex);
    ctx.r4.s64 = -1;
    sub_82657AA8(ctx, base);
  }
  ~Locked() {
    ctx_.r3.u64 = L(base_, kMutex);
    sub_82657AB0(ctx_, base_);
  }
  Locked(const Locked&) = delete;
  Locked& operator=(const Locked&) = delete;

 private:
  PPCContext& ctx_;
  uint8_t* base_;
};

inline uint32_t WriteSlot(uint8_t* b) { return kRing + L(b, kWrite) * kRequest; }
// The loader clears a slot's type when it is done with it.
inline bool SlotFree(uint8_t* b) { return L(b, WriteSlot(b)) == 0; }

void PutInRing(uint8_t* b, const Request& r) {
  const uint32_t slot = WriteSlot(b);
  S(b, kWrite, (L(b, kWrite) + 1) % kRingSlots);
  S(b, slot + 0, r.type);
  S(b, slot + 4, 1);
  S(b, slot + 8, r.job);
  if (r.named) std::memcpy(P(b, slot + kRequestPath), r.path.c_str(), r.path.size() + 1);
}

void Enqueue(uint8_t* b, Request r) {
  if (g_waiting.empty() && SlotFree(b))
    PutInRing(b, r);
  else
    g_waiting.push_back(std::move(r));
  S(b, kRequests, L(b, kRequests) + 1);
  if (L(b, kState) == 0) S(b, kState, 1);
}

void TopUpRing(uint8_t* b) {
  while (!g_waiting.empty() && SlotFree(b)) {
    PutInRing(b, g_waiting.front());
    g_waiting.pop_front();
  }
}

uint32_t Alloc(PPCContext& ctx, uint8_t* base, uint32_t bytes) {
  ctx.r3.u64 = bytes;
  ctx.r4.s64 = -1;
  ctx.r5.u64 = 2048;  // (the alignment the game passes for its sound heap)
  ctx.r6.u64 = 4;  // (read and write)
  sub_826559D0(ctx, base);
  const uint32_t at = ctx.r3.u32;
  if (at != 0) std::memset(P(base, at), 0, bytes);
  return at;
}

void ClearJob(uint8_t* b, uint32_t job) {  // as sub_8258FDB0 sets the table up
  S(b, job + 0, 0xFFFFFFFF);
  S(b, job + 4, 0xFFFFFFFF);
  S(b, job + 8, 0xFFFFFFFF);
  S(b, job + 12, 0);
  S(b, job + 16, 0);
  *P(b, job + 20) = 0;
  S(b, job + 24, 0xFFFFFFFF);
}

// Calls f(job address) for every record in order until it returns true; that record, or 0.
template <typename F>
uint32_t FindJob(F f) {
  for (const Block& k : g_jobs)
    for (uint32_t i = 0; i < k.count; ++i)
      if (f(k.at + i * kJob)) return k.at + i * kJob;
  return 0;
}

// The first free record, in a new block as big as the table so far when there is none. The game's own table keeps
// kKeptFree free while there is memory for a block. 0: no memory.
uint32_t FreeJob(PPCContext& ctx, uint8_t* base) {
  uint32_t job = 0, free = 0;
  for (uint32_t j = kJobs; j < kJobs + kStockJobs * kJob; j += kJob)
    if (L(base, j) == 0xFFFFFFFF && ++free == 1) job = j;
  if (free > kKeptFree) return job;
  if (const uint32_t added = FindJob([&](uint32_t j) {
        return (j < kJobs || j >= kJobs + kStockJobs * kJob) && L(base, j) == 0xFFFFFFFF;
      }))
    return added;
  const uint32_t more = JobRecords();
  const uint32_t at = Alloc(ctx, base, more * kJob);
  if (at == 0) {
    if (job != 0) return job;
    PORT_LOG("openhod: sound files: no memory for more than %u: a bank is not loaded", more);
    // the game leaves what was queued before this unkicked, and everything that waits for the loader hangs
    if (L(base, kState) == 1) S(base, kState, 2);
    return 0;
  }
  for (uint32_t i = 0; i < more; ++i) ClearJob(base, at + i * kJob);
  g_jobs.push_back({at, more});
  PORT_LOG("openhod: sound files: room for %u", JobRecords());
  return at;
}

void Load(uint8_t* b, uint32_t job, uint32_t id, uint32_t kind, uint32_t group, const char* path) {
  S(b, job + 0, id);
  S(b, job + 4, kind);
  S(b, job + 8, group);
  S(b, job + 12, 0);
  S(b, job + 16, 0);
  *P(b, job + 20) = 1;
  S(b, job + 24, 0xFFFFFFFF);
  Enqueue(b, {1, job, path != nullptr, path ? path : ""});
}

// A bank array with no free entry is copied to one twice its size.
void GrowBanks(PPCContext& ctx, uint8_t* base, uint32_t count_at, uint32_t cap_at, uint32_t array_at,
               const char* what) {
  const uint32_t cap = L(base, cap_at), old = L(base, array_at);
  if (cap == 0 || old == 0 || L(base, count_at) < cap) return;
  const uint64_t r3 = ctx.r3.u64, r4 = ctx.r4.u64, r5 = ctx.r5.u64;
  const uint32_t at = Alloc(ctx, base, 2 * cap * kBank);
  ctx.r3.u64 = r3;
  ctx.r4.u64 = r4;
  ctx.r5.u64 = r5;
  if (at == 0) {
    PORT_LOG("openhod: %s banks: no memory for more than %u: a bank is not loaded", what, cap);
    return;
  }
  std::memcpy(P(base, at), P(base, old), cap * kBank);
  __atomic_thread_fence(__ATOMIC_SEQ_CST);
  S(base, array_at, at);
  __atomic_thread_fence(__ATOMIC_SEQ_CST);
  S(base, cap_at, 2 * cap);
  PORT_LOG("openhod: %s banks: room for %u", what, 2 * cap);
}

}  // namespace

uint32_t JobRecords() {
  uint32_t n = 0;
  for (const Block& k : g_jobs) n += k.count;
  return n;
}

uint32_t WaitingOutsideRing() { return static_cast<uint32_t>(g_waiting.size()); }

void ResetForTest() { NewLaunch(); }

void NewLaunch() {
  g_waiting.clear();
  g_jobs = {{kJobs, kStockJobs}};
}

}  // namespace hod::soundlists

using namespace hod::soundlists;

// sub_82590550(id, kind, group): loads a file of the game's own list, once. 1, or 0 when there is no room.
PORT_FUNC(sub_82590550) {
  const uint32_t id = ctx.r3.u32, kind = ctx.r4.u32, group = ctx.r5.u32;
  uint32_t r = 1;
  {
    Locked lock(ctx, base);
    if (!FindJob([&](uint32_t j) { return L(base, j) == id && L(base, j + 4) == kind; })) {
      if (const uint32_t job = FreeJob(ctx, base))
        Load(base, job, id, kind, group, nullptr);
      else
        r = 0;
    }
  }
  ctx.r3.u64 = r;
}

// sub_82590680(path, kind, group): loads a file by its path. 1, or 0 when there is no room.
PORT_FUNC(sub_82590680) {
  const uint32_t path = ctx.r3.u32, kind = ctx.r4.u32, group = ctx.r5.u32;
  uint32_t r = 0;
  {
    Locked lock(ctx, base);
    if (const uint32_t job = FreeJob(ctx, base)) {
      Load(base, job, 0xEFFF, kind, group, reinterpret_cast<const char*>(P(base, path)));
      r = 1;
    }
  }
  ctx.r3.u64 = r;
}

// sub_82590788(group, kind or -1): asks for the unload of every file of the group and kind, unless one was asked for
// already. Always 1: a request always has room.
PORT_FUNC(sub_82590788) {
  const uint32_t group = ctx.r3.u32, kind = ctx.r4.u32;
  {
    Locked lock(ctx, base);
    const auto same = [&](uint32_t job) { return L(base, job + 8) == group && L(base, job + 4) == kind; };
    bool asked = false;
    for (uint32_t i = 0; i < kRingSlots && !asked; ++i) {
      const uint32_t slot = kRing + i * kRequest;
      asked = L(base, slot) == 2 && same(L(base, slot + 8));
    }
    for (const Request& q : g_waiting) asked = asked || (q.type == 2 && same(q.job));
    if (!asked)
      FindJob([&](uint32_t job) {
        if (L(base, job + 8) == group && (kind == 0xFFFFFFFF || L(base, job + 4) == kind))
          Enqueue(base, {2, job, false, {}});
        return false;
      });
  }
  ctx.r3.u64 = 1;
}

// sub_8258FED8(): the loader's step, with the mutex held. It works through the ring until something is not ready, and
// sets its state to idle when the ring is empty: not while requests wait outside it.
PORT_FUNC(sub_8258FED8) {
  for (;;) {
    TopUpRing(base);
    __imp__sub_8258FED8(ctx, base);
    if (g_waiting.empty() || L(base, kState) != 0) return;
    S(base, kRequests, WaitingOutsideRing());
    S(base, kState, 2);
  }
}

// sub_825CEFA0(name, data, size): adds a sound bank. sub_825CED10(name, data, size) and sub_825CEE48(name, file): a
// wave bank. Each returns the bank's index, or -1.
PORT_FUNC(sub_825CEFA0) {
  GrowBanks(ctx, base, kSoundCount, kSoundCap, kSounds, "sound");
  __imp__sub_825CEFA0(ctx, base);
}
PORT_FUNC(sub_825CED10) {
  GrowBanks(ctx, base, kWaveCount, kWaveCap, kWaves, "wave");
  __imp__sub_825CED10(ctx, base);
}
PORT_FUNC(sub_825CEE48) {
  GrowBanks(ctx, base, kWaveCount, kWaveCap, kWaves, "wave");
  __imp__sub_825CEE48(ctx, base);
}
