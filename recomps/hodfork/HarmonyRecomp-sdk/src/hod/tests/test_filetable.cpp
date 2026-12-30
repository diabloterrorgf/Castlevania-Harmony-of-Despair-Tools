// openhod: the game's file table grows while its workers use it (src/hod/ports/filetable.cpp, guestroom.cpp's
// TakePlaces): the game's own constructor, loader, release, search, name map and queues (gen/filetable.inc) with the ports
// of the constructor and of the two take-a-record functions (cut from chapters_gen.cpp by run_tests.cmd). Faked: the
// allocator, the device that reads a file, the kind of object a file becomes, the runtime's address space.
#include "gen_harness.h"

#include <algorithm>
#include <atomic>
#include <map>
#include <mutex>
#include <set>
#include <string>
#include <thread>
#include <vector>

#include "../ports/filetable.h"
#include "../ports/guestroom.h"
#include "../ports/port_common.h"

using gen_harness::GuestMem;
using gen_harness::NewContext;
namespace ft = hod::filetable;
namespace gr = hod::guestroom;

#define X(f) extern "C" REX_FUNC(f);
X(sub_82223200) X(sub_822269F0) X(sub_82226B70) X(sub_82227048) X(sub_82227110) X(sub_82371AF8) X(sub_825B3E18)
X(sub_825B51E8) X(sub_825FC4B0) X(sub_825FC588) X(sub_82600CF0) X(sub_82755080) X(rexshim_memcpy)
X(__imp__RtlEnterCriticalSection) X(__imp__RtlLeaveCriticalSection)
X(__imp__RtlInitializeCriticalSectionAndSpinCount)
#undef X

// the game's _savegprlr_N / _restgprlr_N: rN .. r31 under the caller's r1, the return address at -8
namespace {
PPCRegister* Gpr(PPCContext& c, int n) {
  PPCRegister* const r[] = {&c.r14, &c.r15, &c.r16, &c.r17, &c.r18, &c.r19, &c.r20, &c.r21, &c.r22,
                            &c.r23, &c.r24, &c.r25, &c.r26, &c.r27, &c.r28, &c.r29, &c.r30, &c.r31};
  return r[n - 14];
}
void SaveGprs(PPCContext& c, u8* b, int from) {
  for (int n = from; n < 32; ++n) *reinterpret_cast<u64*>(b + c.r1.u32 - 8 * (33 - n)) = Gpr(c, n)->u64;
  *reinterpret_cast<u32*>(b + c.r1.u32 - 8) = c.r12.u32;
}
void RestoreGprs(PPCContext& c, u8* b, int from) {
  for (int n = from; n < 32; ++n) Gpr(c, n)->u64 = *reinterpret_cast<u64*>(b + c.r1.u32 - 8 * (33 - n));
  c.r12.u64 = *reinterpret_cast<u32*>(b + c.r1.u32 - 8);
  c.lr = c.r12.u64;
}
}  // namespace
#define GPRS(n)                                                              \
  extern "C" REX_FUNC(__savegprlr_##n) { SaveGprs(ctx, base, n); }           \
  extern "C" REX_FUNC(__restgprlr_##n) { RestoreGprs(ctx, base, n); }
GPRS(16) GPRS(21) GPRS(22) GPRS(23) GPRS(24) GPRS(25) GPRS(26) GPRS(27) GPRS(28) GPRS(29)

#include "gen/filetable.inc"

// the ports, calling the game's functions beside them
extern "C" REX_FUNC(__imp__sub_825B45E0) { gen_sub_825B45E0(ctx, base); }
extern "C" REX_FUNC(sub_825B45E0);
#define sub_825B53A0 gen_sub_825B53A0
#define sub_825B59E0 gen_sub_825B59E0
#define sub_825B5BB8 gen_sub_825B5BB8
#define sub_825B5E30 gen_sub_825B5E30
#define sub_825BDD98 gen_sub_825BDD98
#define sub_825BFF28 gen_sub_825BFF28
#include "filetable_ports.inc"

namespace {

constexpr u32 kGlobals = 0x8291C000, kParents = 0x828F5000, kConst = 0x82100000;
constexpr u32 kHeap = 0x40000000, kHeapSize = 0x08000000;  // the game's heaps
constexpr u32 kStacks = 0x70000000, kStackSize = 0x10000;
constexpr u32 kTable = kHeap + 0x100;
constexpr u32 kVt = 0x820E0000;     // the fakes' vtables, one function an address
enum : u32 { kKindVt = kVt, kObjVt = kVt + 0x100, kReaderVt = kVt + 0x200 };
constexpr u32 kKind = kHeap + 0x400;  // the kind of object: accepts every path

// ---- the runtime's address space (guestroom::Host) over the test's guest memory
struct Pages {
  std::recursive_mutex mu;
  std::map<u32, u32> taken;  // start -> bytes
  bool none = false;         // no memory is left
  int steal = 0;             // the next n places asked for are someone else's by then
  int steal_second = 0;      // the same, for n second places of a pair
  int gives = 0;
  bool second = false;       // the last place asked for was had: the next one is a pair's second
} g_pages;
GuestMem* g_mem = nullptr;
u8* g_base = nullptr;

bool Free(u32 at, u32 bytes) {
  for (const auto& [s, n] : g_pages.taken)
    if (s < static_cast<u64>(at) + bytes && at < static_cast<u64>(s) + n) return false;
  return true;
}
bool HostTakeAt(u32 at, u32 bytes) {
  std::lock_guard lock(g_pages.mu);
  EXPECT(at % gr::kUnit == 0 && bytes % gr::kUnit == 0, "whole units (%08X, %X)", at, bytes);
  if (g_pages.none || !Free(at, bytes)) return false;
  if (g_pages.second && g_pages.steal_second > 0) return --g_pages.steal_second, g_pages.second = false;
  if (!g_pages.second && g_pages.steal > 0) return --g_pages.steal, false;
  g_pages.second = !g_pages.second;
  g_pages.taken[at] = bytes;
  if (g_mem) g_mem->Map(at, bytes), std::memset(g_base + at, 0xCD, bytes);
  return true;
}
bool HostTake(u32, u32, u32, u32*) { return false; }
void HostGive(u32 at) {
  std::lock_guard lock(g_pages.mu);
  ++g_pages.gives;
  EXPECT(g_pages.taken.erase(at) == 1, "%08X given back, never taken", at);
}
bool HostRegion(u32 at, u32* bytes, bool* free) {
  std::lock_guard lock(g_pages.mu);
  *free = !g_pages.none, *bytes = 0xFFFF0000u - at;
  for (const auto& [s, n] : g_pages.taken) {
    if (at >= s && at < static_cast<u64>(s) + n) return *free = false, *bytes = s + n - at, true;
    if (s > at) return *bytes = s - at, true;
  }
  return true;
}
u32 HostBudget() { return 0xFFFFFFFFu; }

// ---- the game's allocator: pieces by size, given back ones first
std::mutex g_heap_mu;
u32 g_heap_top = 0;
std::map<u32, std::vector<u32>> g_heap_free;
std::map<u32, u32> g_heap_live;

u32 Alloc(u32 n) {
  std::lock_guard lock(g_heap_mu);
  n = (n + 31) & ~31u;
  auto& f = g_heap_free[n];
  u32 a;
  if (!f.empty()) {
    a = f.back(), f.pop_back();
  } else {
    a = g_heap_top, g_heap_top += n;
    if (g_heap_top > kHeap + kHeapSize) std::printf("FAIL: the test's heap is full\n"), std::abort();
  }
  g_heap_live[a] = n;
  std::memset(g_base + a, 0xCD, n);
  return a;
}
void Release(u32 a) {
  std::lock_guard lock(g_heap_mu);
  const auto it = g_heap_live.find(a);
  if (it == g_heap_live.end()) std::printf("FAIL: %08X freed, never given out\n", a), std::abort();
  std::memset(g_base + a, 0xDD, it->second);
  g_heap_free[it->second].push_back(a);
  g_heap_live.erase(it);
}
size_t Live() {
  std::lock_guard lock(g_heap_mu);
  return g_heap_live.size();
}

u32 R(u32 a) { return __builtin_bswap32(*reinterpret_cast<volatile u32*>(g_base + a)); }
void W(u32 a, u32 v) { *reinterpret_cast<volatile u32*>(g_base + a) = __builtin_bswap32(v); }
u32 Rec(u32 id) { return R(kTable + ft::kBegin) + id * ft::kRecord; }
u32 Name(u32 id) { return R(kTable + ft::kNames) + id * ft::kName; }

u32 Hash(const char* s) {
  u32 h = 0x811C9DC5;
  for (; *s; ++s) h = (h * 0x01000193) ^ static_cast<u8>(*s);  // FNV-1 (sub_825BFF28)
  return h;
}
std::string FileName(u32 i) {
  char t[32];
  std::snprintf(t, sizeof t, "f%u_%u.opd", i % 97, i);
  return t;
}
u32 Content(u32 i) { return Hash(FileName(i).c_str()) | 1; }

// a guest thread: its own registers and stack
struct Thread {
  PPCContext c;
  u32 top, text;
  explicit Thread(int n) : c(NewContext(kStacks + (n + 1) * kStackSize - 0x400)), top(c.r1.u32),
                           text(kStacks + (n + 1) * kStackSize - 0x200) {}
  u32 Call(void (*f)(PPCContext&, u8*), u32 r3 = 0, u32 r4 = 0, u32 r5 = 0) {
    c.r3.u64 = r3, c.r4.u64 = r4, c.r5.u64 = r5;
    c.r20.u64 = c.r28.u64 = c.r31.u64 = 0x3131;
    f(c, g_base);
    if (c.r1.u32 != top || c.r20.u64 != 0x3131 || c.r28.u64 != 0x3131 || c.r31.u64 != 0x3131)
      std::printf("FAIL: registers not kept\n"), std::abort();
    return c.r3.u32;
  }
  u32 Path(u32 i) {
    const std::string p = "data/test/" + FileName(i);
    std::memcpy(g_base + text, p.c_str(), p.size() + 1);
    return text;
  }
  u32 Open(u32 i) { return Call(sub_825B5568, Path(i)); }
  // a file whose bytes are there already (the table gets them)
  u32 Give(u32 i) {
    const u32 data = Alloc(32);
    W(data, Content(i));
    return Call(sub_825B57D0, Path(i), data, 32);
  }
  void Close(u32 id) { Call(gen_sub_825B5760, kTable, id); }
  void Pump() { Call(gen_sub_825B4A70, kTable), Call(gen_sub_825B4FC0, kTable); }
};

// ---- the fakes behind the vtables
std::atomic<u32> g_objects{0}, g_readers{0};
std::atomic<bool> g_slow{false};
#define V(name) void name(PPCContext& ctx, u8* base)
V(KindAccepts) { (void)base, ctx.r3.u64 = 1; }
V(KindEarly) { (void)base, ctx.r3.u64 = 0; }  // (no object before the bytes are there)
V(KindMake) {                                 // (kind, id): reads the file's record by its number, as the game's kinds do
  const u32 rec = Rec(ctx.r4.u32), o = Alloc(32);
  (void)base;
  ++g_objects;
  W(o, kObjVt), W(o + 4, ctx.r4.u32), W(o + 8, R(R(rec + 4)));
  ctx.r3.u64 = o;
}
V(KindDrop) { (void)ctx, (void)base; }
V(ObjDelete) { (void)base, --g_objects, Release(ctx.r3.u32); }
V(ObjStart) {  // (called without the table's lock)
  (void)base, (void)ctx;
  if (g_slow) std::this_thread::yield();
}
V(ObjBusy) { (void)base, ctx.r3.u64 = 0; }
V(ReaderDelete) { (void)base, --g_readers, Release(ctx.r3.u32); }
V(Nothing) { (void)ctx, (void)base; }
V(ReaderSize) { (void)base, ctx.r3.u64 = 32; }
V(ReaderRead) { (void)base, W(ctx.r4.u32, R(ctx.r3.u32 + 4)); }
V(ReaderBusy) { (void)base, ctx.r3.u64 = 0; }
#undef V

PPCFunc* Resolve(u32 a) {
  switch (a) {
    case kKindVt + 4: return &KindAccepts;
    case kKindVt + 12: return &KindEarly;
    case kKindVt + 16: return &KindMake;
    case kKindVt + 20: return &KindDrop;
    case kObjVt + 0: return &ObjDelete;
    case kObjVt + 4: return &ObjStart;
    case kObjVt + 8: return &ObjBusy;
    case kObjVt + 12: return &Nothing;
    case kReaderVt + 0: return &ReaderDelete;
    case kReaderVt + 4:
    case kReaderVt + 8:
    case kReaderVt + 24:
    case kReaderVt + 40: return &Nothing;
    case kReaderVt + 12: return &ReaderSize;
    case kReaderVt + 16: return &ReaderRead;
    case kReaderVt + 32: return &ReaderBusy;
  }
  return nullptr;
}

std::recursive_mutex g_cs;
std::atomic<int> g_cs_depth{0};

// The free list from its head: how many, each inside the records, none twice; -1 when it is damaged
int FreeRecords() {
  std::set<u32> seen;
  for (u32 i = R(kTable + ft::kFreeHead); i != 0xFFFFFFFFu; i = R(Rec(i) + ft::kNextFree))
    if (!seen.insert(i).second || R(Rec(i) + 24) != 0) return -1;
  return static_cast<int>(seen.size());
}

// Is file i loaded in record id as itself: its state, its name, its bytes, its object
bool Loaded(u32 id, u32 i) {
  const u32 rec = Rec(id);
  if (R(rec + 24) != 5 || R(rec) != Hash(FileName(i).c_str()) || R(R(rec + 4)) != Content(i)) return false;
  const u32 o = R(rec + 36);
  if (R(o + 4) != id || R(o + 8) != Content(i)) return false;
  const char* name = reinterpret_cast<const char*>(g_base + Name(id)) + 17;
  return std::string(name, 126).find(FileName(i)) != std::string::npos;
}

void Boot(GuestMem& m, Thread& t) {
  g_mem = &m, g_base = m.base();
  g_pages.taken.clear();
  g_pages.none = false;
  g_heap_free.clear(), g_heap_live.clear();
  g_heap_top = kHeap + 0x1000;
  m.Map(kGlobals, 0x2000), m.Map(kParents, 0x1000), m.Map(kConst, 0x10000), m.Map(kVt, 0x1000);
  m.Map(0x820D0000, 0x40000), m.Map(kStacks, 0x100000), m.Map(kHeap, kHeapSize);
  for (const auto& [a, n] : {std::pair{kHeap, kHeapSize}, {kStacks, 0x100000u}}) g_pages.taken[a] = n;
  for (u32 vt : {kKindVt, kObjVt, kReaderVt})
    for (u32 k = 0; k < 48; k += 4) W(vt + k, vt + k);
  W(kKind, kKindVt);
  std::memset(g_base + kTable, 0xCD, 168);
  t.Call(sub_825B45E0, kTable, ft::kStockRecords);
  W(ft::kTableGlobal, kTable);
  const u32 kinds = Alloc(4);  // the one kind of object
  W(kinds, kKind), W(kTable + 108, kinds), W(kTable + 112, kinds + 4), W(kTable + 116, kinds + 4);
}

}  // namespace

// ---- the game's functions the copies call
#define NEVER(f) extern "C" REX_FUNC(f) { std::printf("FAIL: %s called\n", #f), std::abort(); }
NEVER(sub_822269F0) NEVER(sub_82226B70) NEVER(sub_82227048) NEVER(sub_82227110) NEVER(sub_82371AF8)
#define FAKE(f) extern "C" REX_FUNC(f)
FAKE(sub_82223200) {}
FAKE(sub_825B51E8) {}
FAKE(sub_82600CF0) { REX_STORE_U32(ctx.r3.u32 + 72, 1); }
FAKE(sub_825B3E18) {  // the reader of one file: (this, record's name, the path)
  ++g_readers;
  const char* p = reinterpret_cast<const char*>(base + ctx.r5.u32);
  const std::string path(p, strnlen(p, 120));
  W(ctx.r3.u32, kReaderVt);
  W(ctx.r3.u32 + 4, Hash(path.substr(path.find_last_of("/\\") + 1).c_str()) | 1);
}
FAKE(sub_825FC4B0) { ctx.r3.u64 = Alloc(ctx.r4.u32); }
FAKE(sub_825FC588) { Release(ctx.r3.u32); }
FAKE(sub_82755080) { std::memmove(base + ctx.r3.u32, base + ctx.r5.u32, ctx.r6.u32); }  // memmove_s
FAKE(rexshim_memcpy) { std::memmove(base + ctx.r3.u32, base + ctx.r4.u32, ctx.r5.u32); }
FAKE(__imp__RtlInitializeCriticalSectionAndSpinCount) { ctx.r3.u64 = 0; }
FAKE(__imp__RtlEnterCriticalSection) { g_cs.lock(), ++g_cs_depth; }
FAKE(__imp__RtlLeaveCriticalSection) { --g_cs_depth, g_cs.unlock(); }

namespace {

constexpr u32 kFiles = 40000;  // well over the 16,384 records made at boot

void OneThread() {
  GuestMem m;
  Thread t(0);
  Boot(m, t);
  EXPECT(R(kTable) == ft::kRecords && FreeRecords() == static_cast<int>(ft::kRecords), "the table at boot: %u records, %d free",
         R(kTable), FreeRecords());
  const u32 begin = R(kTable + ft::kBegin), names = R(kTable + ft::kNames);
  const size_t pages = g_pages.taken.size();
  std::vector<u32> id(kFiles);
  std::set<u32> seen;
  bool order = true, own = true;
  for (u32 i = 0; i < ft::kRecords; ++i) order &= (id[i] = t.Open(i)) == i, seen.insert(id[i]);
  EXPECT(order, "the first %u numbers are the game's, in order", ft::kRecords);
  EXPECT(g_pages.taken.size() == pages && R(kTable) == ft::kRecords, "  and take no memory more");
  // a record in the middle of its loading, as the workers hold it over an unlock
  const u32 held = Rec(id[77]);
  for (u32 i = ft::kRecords; i < kFiles; ++i)
    own &= (id[i] = i % 5 ? t.Open(i) : t.Give(i)) != 0xFFFFFFFFu && seen.insert(id[i]).second && static_cast<i32>(id[i]) > 0;
  EXPECT(own, "every file past them has a number of its own");
  EXPECT(R(kTable + ft::kBegin) == begin && R(kTable + ft::kNames) == names && Rec(id[77]) == held, "nothing moved");
  const u32 blocks = (kFiles - ft::kRecords + ft::kMore - 1) / ft::kMore;
  EXPECT(R(kTable) == ft::kRecords + blocks * ft::kMore && g_pages.taken.size() == pages + 2 * blocks,
         "%u records in %u further blocks", R(kTable), blocks);
  EXPECT(t.Open(39999) == id[39999] && R(Rec(id[39999]) + 28) == 2, "a file asked for twice is one record");
  t.Close(id[39999]);
  for (int n = 0; n < 40 && R(kTable + 68); ++n) t.Pump();
  while (R(kTable + 68) || R(kTable + 100)) t.Pump();
  u32 good = 0;
  for (u32 i = 0; i < kFiles; ++i) good += Loaded(id[i], i);
  EXPECT(good == kFiles, "%u of %u files are loaded as themselves", good, kFiles);
  EXPECT(g_objects == kFiles && g_readers == 0, "an object each (%u), no reader left (%u)", g_objects.load(), g_readers.load());

  // the stage ends: every record is free again, the memory of all files too; the next stage needs no more blocks
  const u32 records = R(kTable);
  for (u32 i = 0; i < kFiles; ++i) t.Close(id[i]);
  while (R(kTable + 68) || R(kTable + 100)) t.Pump();
  EXPECT(FreeRecords() == static_cast<int>(records) && g_objects == 0, "all %u free (%d), %u objects", records, FreeRecords(),
         g_objects.load());
  for (u32 i = 0; i < records; ++i) id[i % kFiles] = t.Open(i + 100000);
  EXPECT(R(kTable) == records && R(kTable + ft::kFreeHead) == 0xFFFFFFFFu, "the next stage takes the same records");

  // no memory: no file, and nothing is written
  g_pages.none = true;
  const u32 full = ft::FullCount();
  const size_t live = Live();
  std::vector<u8> before(g_base + kTable, g_base + kTable + 168);
  EXPECT(t.Open(7) == 0xFFFFFFFFu && t.Give(8) == 0xFFFFFFFFu, "no memory: no file");
  EXPECT(ft::FullCount() == full + 2 && Live() == live && g_cs_depth == 0, "  counted, its bytes freed, unlocked");
  EXPECT(std::memcmp(before.data(), g_base + kTable, 168) == 0, "  the table as before");
  g_pages.none = false;
  EXPECT(t.Open(7) != 0xFFFFFFFFu && R(kTable) == records + ft::kMore, "with memory again it grows");
}

// Threads ask for files and give them back while the loader's thread works and the table grows.
void ManyThreads() {
  GuestMem m;
  Thread t(0);
  Boot(m, t);
  g_slow = true;
  constexpr int kAskers = 5;
  std::atomic<int> running{kAskers};
  std::vector<std::vector<u32>> ids(kAskers);
  std::atomic<u32> bad{0}, reused{0};
  constexpr u32 kEach = 8000;
  std::vector<std::thread> askers;
  for (int a = 0; a < kAskers; ++a)
    askers.emplace_back([&, a] {
      Thread me(a + 1);
      auto& id = ids[a];
      for (u32 i = 0; i < kEach; ++i) {
        const u32 file = a * kEach + i;
        id.push_back(me.Open(file));  // (Give looks for the name without the lock, in the game too: one thread's)
        if (id.back() == 0xFFFFFFFFu) ++bad;
        if (i % 11 == 0) {  // a file that comes and goes: its record is used again, also while it is still loading
          const u32 gone = me.Open(1000000 + file);
          if (gone == 0xFFFFFFFFu) ++bad;
          me.Close(gone), ++reused;
        }
        if (i % 64 == 0) {  // read one that was asked for before, without the lock, as the game's readers do
          const u32 rec = Rec(id[i / 2]);
          if (R(rec) != Hash(FileName(a * kEach + i / 2).c_str())) ++bad;
        }
      }
      --running;
    });
  std::thread loader([&] {
    Thread me(9);
    for (;;) {
      const bool last = running == 0;
      me.Pump();
      std::lock_guard lock(g_cs);
      if (last && R(kTable + 68) == 0 && R(kTable + 100) == 0) return;
    }
  });
  for (auto& a : askers) a.join();
  loader.join();
  EXPECT(bad == 0, "%u wrong answers", bad.load());
  u32 good = 0;
  std::set<u32> all;
  for (int a = 0; a < kAskers; ++a)
    for (u32 i = 0; i < kEach; ++i) good += Loaded(ids[a][i], a * kEach + i), all.insert(ids[a][i]);
  EXPECT(good == kAskers * kEach && all.size() == good, "%u of %u files loaded as themselves, %zu numbers", good, kAskers * kEach,
         all.size());
  const u32 records = R(kTable);
  EXPECT(records > ft::kRecords && FreeRecords() == static_cast<int>(records - good), "%u records, %d free, %u files", records,
         FreeRecords(), good);
  // given back by all threads at once
  askers.clear();
  for (int a = 0; a < kAskers; ++a)
    askers.emplace_back([&, a] {
      Thread me(a + 1);
      for (u32 id : ids[a]) me.Close(id);
    });
  for (auto& a : askers) a.join();
  while (R(kTable + 68) || R(kTable + 100)) t.Pump();
  EXPECT(FreeRecords() == static_cast<int>(records) && g_objects == 0 && g_readers == 0, "all free again (%d of %u)",
         FreeRecords(), records);
  std::printf("  %u files by %d threads beside the loader, %u came and went, %u records\n", good, kAskers, reused.load(), records);
  g_slow = false;
}

bool Inside(u32 a, u32 n) {
  for (const gr::Range& r : gr::kRanges)
    if (a >= r.lo && a + n <= r.hi) return true;
  return false;
}

// guestroom::TakePlaces on fake address spaces: the places are free, whole and at the sums; it ends when there are none
void Places() {
  g_mem = nullptr;
  const gr::Table tables[2] = {{0x40012340, ft::kRecord}, {0x40100010, ft::kName}};
  constexpr u32 n = ft::kMore;
  u32 rng = 12345;
  const auto next = [&] { return rng = rng * 1664525 + 1013904223, rng >> 8; };
  for (int round = 0; round < 50; ++round) {
    g_pages.taken.clear();
    g_pages.taken[0x40000000] = 0x08000000;
    if (round == 1) g_pages.taken[0x01000000] = 0x2F000000;                // nothing below the game's heap
    if (round >= 2)                                                       // more and more small pieces everywhere
      for (int i = 0; i < round * 40; ++i) {
        u32 at = 0x01000000 + (next() % 0x7D00) * gr::kUnit, bytes = (1 + next() % 32) * gr::kUnit;
        if (round >= 30 && at < 0x40000000) at += next() % 16 * 0x1000, bytes = (1 + next() % 100) * 0x1000;  // (4 KiB pages)
        if (Free(at, bytes)) g_pages.taken[at] = bytes;
      }
    // (a module's image and its table, or one page: they end inside a unit of 64 KiB)
    const bool part = round >= 30 && round < 33;
    if (part) g_pages.taken.clear(), g_pages.taken[0x40000000] = 0x08000000;
    if (round == 30) g_pages.taken[0x01000000] = 0x80000, g_pages.taken[0x01080000] = 0x41000;
    if (round == 31) g_pages.taken[0x01000000] = 0x1000;
    if (round == 32) g_pages.taken[0x01000000] = 0x44000, g_pages.taken[0x0CC90000] = 0x9000;
    const auto start = g_pages.taken;
    g_pages.steal = round % 4;
    g_pages.steal_second = round % 3, g_pages.gives = 0, g_pages.second = false;
    u32 first = 0x4000, got = 0;
    std::set<u32> ks;
    for (; got < 40; ++got) {
      u32 blocks[2] = {};
      const u32 k = gr::TakePlaces(tables, first, n, blocks);
      if (k == gr::kNoPlace) break;
      EXPECT(k >= first && static_cast<u64>(k) + n <= 0x80000000ull && ks.insert(k).second, "round %d: number %u", round, k);
      for (int i = 0; i < 2; ++i) {
        const u32 at = tables[i].base + k * tables[i].size, bytes = g_pages.taken[blocks[i]];
        EXPECT(at >= blocks[i] && static_cast<u64>(at) + n * tables[i].size <= static_cast<u64>(blocks[i]) + bytes &&
                   Inside(blocks[i], bytes) && !start.count(blocks[i]),
               "round %d: %08X in the block at %08X of %X", round, at, blocks[i], bytes);
      }
      if ((round == 0 || part) && got < 4) EXPECT(blocks[0] < 0x11000000 && blocks[1] < 0x11000000, "round %d: low (%08X, %08X)", round, blocks[0], blocks[1]);
    }
    EXPECT(got == 40, "round %d: %u blocks", round, got);
    EXPECT(g_pages.gives == round % 3 && g_pages.taken.size() == start.size() + 80, "round %d: a first block without its second goes back",
           round);
  }
  g_pages.taken.clear();  // only the game's own heap has room, more than what it keeps
  g_pages.taken[0x01000000] = 0x3F000000 + 0x08000000;
  g_pages.taken[0x70000000] = 0x0F000000;
  {
    u32 at[2] = {};
    const u32 k = gr::TakePlaces(tables, 0x4000, n, at);
    EXPECT(k != gr::kNoPlace && at[0] >= 0x48000000 && at[0] < 0x70000000 && at[1] >= 0x48000000 && at[1] < 0x70000000,
           "in the game's heap when nothing else is free (%08X, %08X)", at[0], at[1]);
  }
  g_pages.taken.clear();  // nothing free but what the game keeps for itself
  g_pages.taken[0x01000000] = 0x3F000000;
  g_pages.taken[0x40000000] = 0x30000000 - (gr::kGameFloor + 0x80000);
  g_pages.taken[0x70000000] = 0x0F000000;
  u32 blocks[2];
  EXPECT(gr::TakePlaces(tables, 0x4000, n, blocks) == gr::kNoPlace, "the game's own heap keeps its floor");
  EXPECT(gr::TakePlaces(tables, 0x4000, 0, blocks) == gr::kNoPlace && gr::TakePlaces(tables, 0, 0xFFFFFFFF, blocks) == gr::kNoPlace,
         "no block of none or of too many");
}

LONG WINAPI Fault(EXCEPTION_POINTERS* e) {
  if (e->ExceptionRecord->ExceptionCode == EXCEPTION_ACCESS_VIOLATION && g_base)
    std::printf("FAIL: a fault at guest %llX\n", e->ExceptionRecord->ExceptionInformation[1] - reinterpret_cast<u64>(g_base));
  return EXCEPTION_CONTINUE_SEARCH;
}

}  // namespace

int main() {
  AddVectoredExceptionHandler(1, &Fault);
  std::setvbuf(stdout, nullptr, _IONBF, 0);
  gen_harness::g_resolve = &Resolve;
  gr::SetHost({&HostTake, &HostGive, &HostRegion, &HostBudget, &HostTakeAt});
  Places();
  OneThread();
  ManyThreads();
  std::printf("test_filetable: %d failed\n", g_fail);
  return g_fail ? 1 : 0;
}
