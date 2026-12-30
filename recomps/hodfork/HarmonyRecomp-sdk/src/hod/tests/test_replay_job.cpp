// openhod: a replay is packed and unpacked in a thread of its own that begins once its maker is through (src/hod/play/replay_job.cpp),
// on the game's own code (gen/replay_job.inc): the two makers sub_82478928 and sub_82478AE8, the two threads sub_82227A78 and
// sub_82227B00, and the question of the stage's last state, sub_82476C20 ("still at work?"; it takes the unpacking's end as the menu
// does). The packer is a fake, the threads are real ones.
//
// 1. The game's own code, as it was: in the console's order (the thread after its maker) a replay is packed and unpacked; a thread
//    that is finished before its maker goes on leaves both "at work" for ever. (What the ports are for. If this stops failing, the
//    test no longer runs the game's case.)
// 2. The ports: whoever is first, both come to an end with the same bytes as the game's own code in the console's order, the work
//    begins only when the whole job is there, and the thread closes its own handle.
// 3. No thread to be had, a packer without memory (its error stays), one end after another, a maker while the thread of the one before
//    still works, a maker that is stopped: nobody waits for ever, and the next replay is packed.
// 4. The stage's question gives the game's own answer in every state, and leaves the same memory.
// 5. The kits' word (HOD_TEST_REPLAY_JOB): "held-up" comes to an end, "no-wait" never does.
#include "gen_harness.h"

#include <atomic>
#include <chrono>
#include <string>
#include <thread>
#include <vector>

#include "../play/replay_job.h"

#define X(n) extern "C" REX_FUNC(n);
X(sub_825F2038) X(sub_825F20B8) X(sub_82655CB0) X(sub_826563B8) X(sub_826563C8) X(sub_826563D0) X(sub_82656938)
X(sub_82227A78) X(sub_82227B00) X(sub_82476C20)
#undef X
#include "gen/replay_job.inc"

using namespace hod::replayjob;
using gen_harness::NewContext;
using std::chrono::milliseconds;

namespace {

constexpr u32 kSlot = 0x8291D9C0, kMagic = 0x821C9EF0;                      // *: the replay object; the header's first four letters
constexpr u32 kReplay = 0x40000000, kPack = 0x40004000, kUnpack = 0x40004100;   // it, and its two jobs
constexpr u32 kRecord = 0x41000000, kFile = 0x42000000, kArea = 24576, kRoom = 0x2FA000;   // recorded, as a file; the header area, the room behind it
constexpr u32 kStack = 0x60000000, kStackBytes = 0x20000, kStacks = 8;
constexpr u32 kHandle = 0xF8000124;

gen_harness::GuestMem* g_m = nullptr;

enum class Order { kThreadLater, kThreadFirst, kAsItComes, kNoThread, kNoThreadMinusOne, kMakerStopped };
Order g_order = Order::kAsItComes;
bool g_ports = false;                 // the threads run the ports (else the game's own code)
std::atomic<bool> g_go{false};        // kThreadLater: the maker is through
std::atomic<int> g_begun{0}, g_ended{0}, g_early{0};
std::atomic<int> g_closed{0}, g_closed_other{0};   // the maker's handle, another one
std::atomic<int> g_slow_ms{0};        // the next packing takes so long
int g_answer = 0;                     // what the packer says: 0 all right
std::vector<std::thread> g_threads;
struct Stopped {};

PPCContext Context(u32 stack) { return NewContext(kStack + (stack + 1) * kStackBytes - 0x100); }

// Whether all of a job is there: "busy", no error, the thread's handle
void LookAtJob(u32 job) {
  if (g_m->R8(job + 8) != 1 || g_m->R32(job + 4) != 0 || g_m->R32(job) != kHandle) ++g_early;
}

void Join() {
  for (std::thread& t : g_threads) t.join();
  g_threads.clear();
}

}  // namespace

extern "C" REX_FUNC(__imp__sub_82478928) { gen_sub_82478928(ctx, base); }
extern "C" REX_FUNC(__imp__sub_82478AE8) { gen_sub_82478AE8(ctx, base); }
extern "C" REX_FUNC(__imp__sub_82227A78) { gen_sub_82227A78(ctx, base); }
extern "C" REX_FUNC(__imp__sub_82227B00) { gen_sub_82227B00(ctx, base); }

extern "C" REX_FUNC(sub_82656938) { std::memmove(base + ctx.r3.u32, base + ctx.r4.u32, ctx.r5.u32); }
extern "C" REX_FUNC(sub_826563C8) { ctx.r3.u64 = 8; }   // (the last error: no memory)
extern "C" REX_FUNC(__imp__sub_82476C20) { gen_sub_82476C20(ctx, base); }
extern "C" REX_FUNC(__imp__sub_82655CB0) {   // (a handle is closed)
  ++(ctx.r3.u32 == kHandle ? g_closed : g_closed_other);
  ctx.r3.u64 = 1;
}
extern "C" REX_FUNC(sub_826563D0) { ++g_ended; }        // (the thread ends: nothing follows in the copy)
// The packer (r3 *: the room, then the size; r4 the stream: +0 from, +4 bytes, +12 to): its length and every byte turned over
extern "C" REX_FUNC(sub_825F2038) {
  ++g_begun;
  if (g_ports) LookAtJob(kPack);
  if (const int ms = g_slow_ms.exchange(0)) std::this_thread::sleep_for(milliseconds(ms));
  const u32 from = REX_LOAD_U32(ctx.r4.u32), n = REX_LOAD_U32(ctx.r4.u32 + 4), to = REX_LOAD_U32(ctx.r4.u32 + 12);
  EXPECT(REX_LOAD_U32(ctx.r3.u32) == kRoom, "the packer's room");
  REX_STORE_U32(to, n);
  for (u32 i = 0; i < n; ++i) REX_STORE_U8(to + 4 + i, static_cast<u8>(~REX_LOAD_U8(from + i)));
  REX_STORE_U32(ctx.r3.u32, n + 4);
  ctx.r3.s64 = g_answer;
}
// The unpacker (r3 to, r4 *: the room, then the size, r5 from, r6 bytes)
extern "C" REX_FUNC(sub_825F20B8) {
  ++g_begun;
  if (g_ports) LookAtJob(kUnpack);
  const u32 n = REX_LOAD_U32(ctx.r5.u32);
  EXPECT(ctx.r6.u32 == n + 4, "the unpacker's bytes %u of %u", ctx.r6.u32, n + 4);
  for (u32 i = 0; i < n; ++i) REX_STORE_U8(ctx.r3.u32 + i, static_cast<u8>(~REX_LOAD_U8(ctx.r5.u32 + 4 + i)));
  REX_STORE_U32(ctx.r4.u32, n);
  ctx.r3.s64 = g_answer;
}
// A thread is made (r5 where it begins, r6 its job, r7 0: it runs at once)
extern "C" REX_FUNC(sub_826563B8) {
  EXPECT(ctx.r7.u32 == 0, "made to run at once");
  if (g_order == Order::kNoThread || g_order == Order::kNoThreadMinusOne) {
    ctx.r3.u64 = g_order == Order::kNoThread ? 0 : 0xFFFFFFFFu;
    return;
  }
  const u32 at = ctx.r5.u32, job = ctx.r6.u32, stack = 1 + static_cast<u32>(g_threads.size()) % (kStacks - 1);
  const int ended = g_ended;
  g_threads.emplace_back([at, job, stack, base, later = g_order == Order::kThreadLater] {
    while (later && !g_go) std::this_thread::sleep_for(milliseconds(1));
    PPCContext c = Context(stack);
    c.r3.u64 = job;
    if (at == 0x82227A78) (g_ports ? &sub_82227A78 : &gen_sub_82227A78)(c, base);
    else if (at == 0x82227B00) (g_ports ? &sub_82227B00 : &gen_sub_82227B00)(c, base);
    else EXPECT(false, "a thread begins at %08X", at);
  });
  if (g_order == Order::kThreadFirst)   // (its maker loses its processor here, until the thread is finished or some time went by)
    for (const auto until = std::chrono::steady_clock::now() + milliseconds(150); g_ended == ended && std::chrono::steady_clock::now() < until;)
      std::this_thread::sleep_for(milliseconds(1));
  if (g_order == Order::kMakerStopped) throw Stopped{};
  ctx.r3.u64 = kHandle;
}

namespace {

// The stage's last state asks
bool AtWork() {
  PPCContext c = Context(0);
  (g_ports ? &sub_82476C20 : &gen_sub_82476C20)(c, g_m->base());
  return c.r3.u8 != 0;
}
int State(u32 job_at) { return static_cast<int>(g_m->R32(kReplay + job_at + 4)); }

void Set(u32 bytes, u8 seed) {   // a stage was recorded
  g_m->W32(kSlot, kReplay);
  std::memcpy(g_m->At(kMagic), "HDRP", 4);
  for (u32 a : {0u, 4u, 16u, 20u}) g_m->W32(kReplay + a, 0);
  g_m->W32(kReplay + 28, kRecord), g_m->W32(kReplay + 32, kFile), g_m->W32(kReplay + 10080, kPack), g_m->W32(kReplay + 10088, kUnpack);
  for (u32 i = 0; i < kArea; ++i) g_m->W8(kRecord + i, static_cast<u8>(i * 7 + seed));
  std::memcpy(g_m->At(kRecord), "HDRP", 4);
  g_m->W32(kRecord + 12, bytes), g_m->W32(kRecord + 40, 0x10001), g_m->W32(kRecord + 48, 3600), g_m->W32(kRecord + 88, 13), g_m->W32(kRecord + 96, 2);
  for (u32 i = 0; i < bytes; ++i) g_m->W8(kRecord + kArea + i, static_cast<u8>(i * i + seed));
}
void New() {   // as at the game's start: no job was done yet
  for (u32 job : {kPack, kUnpack}) {
    for (u32 a = 0; a < 28; a += 4) g_m->W32(job + a, 0);
    g_m->W32(job, 0xFFFFFFFFu);
  }
  g_m->W32(kReplay + 10084, 0xFFFFFFFFu), g_m->W32(kReplay + 10092, 0xFFFFFFFFu);
  g_answer = 0, g_early = 0, g_closed = 0, g_closed_other = 0;
}

// One pack or unpack to its end, or `ms` long. True: nobody waits for it any more
bool Run(bool pack, Order order, bool ports, int ms = 2000) {
  g_order = order, g_ports = ports, g_go = false;
  PPCContext c = Context(0);
  const u64 r1 = c.r1.u64;
  if (pack) (ports ? &Save : &gen_sub_82478928)(c, g_m->base());
  else (ports ? &Load : &gen_sub_82478AE8)(c, g_m->base());
  EXPECT(c.r1.u64 == r1, "the maker's stack");
  g_go = true;
  Join();
  for (const auto until = std::chrono::steady_clock::now() + milliseconds(ms);; std::this_thread::sleep_for(milliseconds(1))) {
    const bool waits = AtWork();   // (it also takes the unpacking's end)
    if (!waits && State(pack ? 10080 : 10088) != 0) return true;
    if (std::chrono::steady_clock::now() >= until) return false;
  }
}
std::vector<u8> Bytes(u32 at, u32 n) { return {g_m->At(at), g_m->At(at) + n}; }

const char* const kNames[] = {"the thread after its maker", "the thread before its maker goes on", "as it comes"};

}  // namespace

int main() {
  gen_harness::GuestMem m;
  g_m = &m;
  m.Map(kSlot, 4), m.Map(kMagic, 4), m.Map(kReplay, 0x5000), m.Map(kRecord, 0x300000), m.Map(kFile, 0x300000), m.Map(kStack, kStacks * kStackBytes);
  constexpr u32 kBytes = 5000;

  // 1. the game's own code
  Set(kBytes, 3), New();
  EXPECT(Run(true, Order::kThreadLater, false) && State(10080) == 1, "the game packs in the console's order");
  const std::vector<u8> file = Bytes(kFile, kArea + kBytes + 4), record = Bytes(kRecord + kArea, kBytes);
  std::memset(m.At(kRecord + kArea), 0, kBytes);
  EXPECT(Run(false, Order::kThreadLater, false) && State(10088) == 1, "the game unpacks in the console's order");
  EXPECT(Bytes(kRecord + kArea, kBytes) == record, "what was packed comes back");
  New();
  EXPECT(!Run(true, Order::kThreadFirst, false, 300) && State(10080) == 0 && m.R8(kPack + 8) == 1 && m.R32(kPack + 24) == kBytes + 4,
         "the game's own packing waits for ever when the thread is finished first");
  EXPECT(g_closed == 0 && g_closed_other == 1 && m.R32(kPack) == kHandle, "(and its handle stays open)");
  New();
  EXPECT(!Run(false, Order::kThreadFirst, false, 300) && State(10088) == 0 && m.R8(kUnpack + 8) == 1,
         "the game's own unpacking waits for ever when the thread is finished first");

  // 2. the ports
  for (const Order order : {Order::kThreadLater, Order::kThreadFirst, Order::kAsItComes}) {
    const char* name = kNames[static_cast<int>(order)];
    Set(kBytes, 3), New();
    std::memset(m.At(kFile), 0, kArea + kBytes + 4);
    EXPECT(Run(true, order, true) && State(10080) == 1, "packed: %s", name);
    EXPECT(Bytes(kFile, kArea + kBytes + 4) == file, "the file is the game's own: %s", name);
    std::memset(m.At(kRecord + kArea), 0, kBytes);
    EXPECT(Run(false, order, true) && State(10088) == 1, "unpacked: %s", name);
    EXPECT(Bytes(kRecord + kArea, kBytes) == record, "what was packed comes back: %s", name);
    EXPECT(g_early == 0, "the work began before its job was whole: %s", name);
    EXPECT(g_closed == 2 && g_closed_other == 0 && m.R32(kPack) == 0xFFFFFFFFu && m.R32(kUnpack) == 0xFFFFFFFFu, "each thread closed its own handle: %s", name);
  }
  for (int i = 0; i < 1000; ++i) {   // one stage's end after another
    Set(100 + i % 7, static_cast<u8>(i)), New();
    if (!Run(i % 4 != 3, Order::kAsItComes, true)) { EXPECT(false, "end %d", i); break; }
  }
  EXPECT(g_early == 0, "the work began before its job was whole");

  // 3. what can go wrong
  for (const Order order : {Order::kNoThread, Order::kNoThreadMinusOne}) {
    Set(kBytes, 3), New();
    EXPECT(Run(true, order, true) && State(10080) == -1 && m.R8(kPack + 8) == 0, "no thread to pack: failed, and nobody waits");
    EXPECT(Run(true, Order::kThreadFirst, true) && State(10080) == 1, "the next replay is packed");
    EXPECT(Run(false, order, true) && State(10088) == -1 && m.R8(kUnpack + 8) == 0, "no thread to unpack: failed, and nobody waits");
    EXPECT(Run(false, Order::kThreadFirst, true) && State(10088) == 1, "the next replay is unpacked");
  }
  for (const Order order : {Order::kThreadFirst, Order::kAsItComes}) {
    Set(kBytes, 3), New();
    g_answer = -4;   // (no memory)
    EXPECT(Run(true, order, true) && State(10080) == -1 && m.R8(kPack + 8) == 0 && static_cast<int>(m.R32(kPack + 4)) == -4, "the packer failed: its error stays, nobody waits");
    g_answer = 0;
    EXPECT(Run(true, order, true) && State(10080) == 1, "the next replay is packed after a failure");
    m.W8(kFile + kArea + 9, static_cast<u8>(m.R8(kFile + kArea + 9) ^ 1));
    const int begun = g_begun;
    EXPECT(Run(false, order, true) && State(10088) == -1 && g_begun == begun, "a damaged file is refused as before");
  }
  Set(kBytes, 3), New();
  g_order = Order::kAsItComes, g_ports = true, g_slow_ms = 100;   // (not in the game: a stage isn't left before its replay is packed)
  for (int i = 0; i < 2; ++i) {
    PPCContext c = Context(0);
    Save(c, m.base());
  }
  Join();
  EXPECT(!AtWork() && State(10080) == 1, "a second packing while the first is at work");
  for (int i = 0; i < 2; ++i) {
    Set(kBytes, 3), New();
    EXPECT(Run(true, Order::kThreadFirst, true), "a file to load");
    g_order = Order::kMakerStopped, g_ports = true;
    bool stopped = false;
    PPCContext c = Context(0);
    try {
      i ? Load(c, m.base()) : Save(c, m.base());
    } catch (const Stopped&) {
      stopped = true;
    }
    Join();   // (a thread that still waited for its maker would keep the test here)
    EXPECT(stopped, "the maker was stopped");
    Set(kBytes, 3), New();
    EXPECT(Run(true, Order::kThreadFirst, true) && State(10080) == 1, "the next replay is packed after a stopped maker");
  }

  // 4. the stage's question, with and without a replay object, in every state of the two jobs
  for (int i = 0; i < 2 * 3 * 2 * 2 * 3 * 2 * 2; ++i) {
    int k = i;
    const auto next = [&k](int n) { const int v = k % n; k /= n; return v; };
    Set(100, 5), New();
    m.W32(kReplay + 10084, static_cast<u32>(next(3) - 1)), m.W8(kPack + 8, static_cast<u8>(next(2))), m.W32(kPack + 4, next(2) ? 8 : 0), m.W32(kPack + 24, 104);
    m.W32(kReplay + 10092, static_cast<u32>(next(3) - 1)), m.W8(kUnpack + 8, static_cast<u8>(next(2))), m.W32(kUnpack + 4, next(2) ? 8 : 0);
    if (next(2)) m.W32(kSlot, 0);
    const std::vector<u8> before = Bytes(kReplay, 0x5000), before_file = Bytes(kFile, kArea + 200);
    g_ports = false;
    const bool game = AtWork();
    const std::vector<u8> after = Bytes(kReplay, 0x5000), after_file = Bytes(kFile, kArea + 200);
    std::memcpy(m.At(kReplay), before.data(), before.size()), std::memcpy(m.At(kFile), before_file.data(), before_file.size());
    g_ports = true;
    const bool ours = AtWork();
    EXPECT(ours == game && Bytes(kReplay, 0x5000) == after && Bytes(kFile, kArea + 200) == after_file, "the stage's question, case %d", i);
  }

  // 5. the kits' word
  EXPECT(TestOf("held-up") == Test::kHeldUp && TestOf("no-wait") == Test::kNoWait && TestOf("") == Test::kOff && TestOf("1") == Test::kOff && TestOf(nullptr) == Test::kOff, "the word");
  Set(kBytes, 3), New();
  SetTest(Test::kHeldUp);
  EXPECT(Run(true, Order::kAsItComes, true) && State(10080) == 1 && Bytes(kFile, kArea + kBytes + 4) == file, "held up: packed all the same");
  EXPECT(Run(false, Order::kAsItComes, true) && State(10088) == 1, "held up: unpacked all the same");
  EXPECT(Run(true, Order::kNoThread, true) && State(10080) == -1, "held up without a thread: nobody waits");
  Set(kBytes, 3), New();
  EXPECT(Run(true, Order::kAsItComes, true) && State(10080) == 1, "a file to load");
  SetTest(Test::kNoWait);
  EXPECT(!Run(false, Order::kAsItComes, true, 300) && State(10088) == 0 && m.R8(kUnpack + 8) == 1, "without the wait the menu waits for ever");
  Set(kBytes, 3), New();
  EXPECT(!Run(true, Order::kAsItComes, true, 300) && State(10080) == 0 && m.R8(kPack + 8) == 1, "without the wait the stage never ends");
  SetTest(Test::kOff);

  std::printf("replay job: %d failed\n", g_fail);
  return g_fail ? 1 : 0;
}
