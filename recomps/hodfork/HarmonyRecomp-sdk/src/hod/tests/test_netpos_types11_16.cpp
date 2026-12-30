// openhod: the type 11/12/13/15/16 net-position ports (src/hod/net/ports_types11_16.cpp) against the generated
// originals (gen/netpos_types11_16.inc).
//
// - Stock range: for every kind of every pair, generated sender -> generated receiver (-> decoder) and port sender ->
//   port receiver (-> decoder) run on two fake memories from the same state; both objects, the game calls made and the
//   stock part of the message must be the same, and the port message is the stock one plus 8 bytes per packed word.
// - Stock messages (no tail: a stock peer, a refused tail) decode as stock in the ports.
// - succ kind 2: the send block of the unported 82356AE0 runs with its two redirect targets (HodNetSucc_BoxPoint,
//   HodNetSend_Succ); the wide message goes through the receiver and decoder ports.
// - Spawners (type 16): the generated steps of both spawners (gen/spawner_steps.inc: 82249EF8, 822C6C00 with their
//   redirect targets HodNetSpawner_Draw1/2, HodNetSend_Spawner1/2) run on a fake spawner with any number of enemies
//   dying in one step: nothing but the first entry of the object's 128-byte buffer is written, every slot goes out
//   once, in messages the session takes, and the receiver ports put every one into the same slot. Each entry of a
//   message is received as the generated receiver takes a message of that entry alone.
// - Wide: positions past 6553.6 px (x and y) and negative arrive unwrapped in the object fields each receiver writes.
#include "gen_harness.h"

#include <cmath>
#include <string>
#include <vector>

#include <rex/ppc/vmx.h>

#include "../net/mailbox.h"
#include "../net/netpos.h"

// The game functions the copies call: fakes below (the packer and sub_82340028 run their generated copies).
extern "C" {
REX_FUNC(__imp__RtlEnterCriticalSection); REX_FUNC(__imp__RtlLeaveCriticalSection); REX_FUNC(__restfpr_28);
REX_FUNC(__restgprlr_25); REX_FUNC(__restgprlr_27); REX_FUNC(__restgprlr_28); REX_FUNC(__restgprlr_29);
REX_FUNC(__savefpr_28); REX_FUNC(__savegprlr_25); REX_FUNC(__savegprlr_27); REX_FUNC(__savegprlr_28);
REX_FUNC(__savegprlr_29); REX_FUNC(rexshim_memcpy); REX_FUNC(sub_822328E8); REX_FUNC(sub_82280728);
REX_FUNC(sub_82285218); REX_FUNC(sub_8228D7E8); REX_FUNC(sub_8228DEF0); REX_FUNC(sub_82303040);
REX_FUNC(sub_82316D90); REX_FUNC(sub_82340028); REX_FUNC(sub_8243F648); REX_FUNC(sub_8243F6D0);
REX_FUNC(sub_82440E68); REX_FUNC(sub_82440EC0); REX_FUNC(sub_82440F20); REX_FUNC(sub_82441B00);
REX_FUNC(sub_82441F48); REX_FUNC(sub_8245CCE8); REX_FUNC(sub_825C07C8); REX_FUNC(sub_825C09A8);
REX_FUNC(sub_825FC4B0); REX_FUNC(sub_82441518); REX_FUNC(sub_82613970);
// the spawners' steps
REX_FUNC(__savegprlr_14); REX_FUNC(__restgprlr_14); REX_FUNC(__savefpr_24); REX_FUNC(__restfpr_24);
REX_FUNC(__savefpr_27); REX_FUNC(__restfpr_27); REX_FUNC(sub_8224ADE0); REX_FUNC(sub_8224FB40);
REX_FUNC(sub_822C7AC0); REX_FUNC(sub_822C7D30); REX_FUNC(HodFloorProbe_Enemy); REX_FUNC(sub_823C37D0);
REX_FUNC(sub_82440B70); REX_FUNC(sub_82441B70); REX_FUNC(sub_824486B8); REX_FUNC(sub_8245CD58);
REX_FUNC(sub_825C0958); REX_FUNC(sub_825C08C8); REX_FUNC(sub_825FC588);
REX_FUNC(HodNetSpawner_Draw1); REX_FUNC(HodNetSpawner_Draw2); REX_FUNC(HodNetSend_Spawner1);
REX_FUNC(HodNetSend_Spawner2);
}

#include "gen/netpos_packer.inc"
#include "gen/netpos_types11_16.inc"
#include "gen/spawner_steps.inc"

using gen_harness::GuestMem;
using gen_harness::NewContext;
namespace net = hod::net;

// The ports under test.
extern "C" {
REX_FUNC(sub_822796E0); REX_FUNC(sub_82279878); REX_FUNC(sub_82280340); REX_FUNC(sub_822804A0);
REX_FUNC(sub_8228C970); REX_FUNC(sub_8228CAC0); REX_FUNC(sub_82359878); REX_FUNC(sub_82359720);
REX_FUNC(sub_82359910); REX_FUNC(sub_823109B0); REX_FUNC(sub_82310920); REX_FUNC(sub_8230EBE0);
REX_FUNC(sub_82317B68); REX_FUNC(sub_82317C58); REX_FUNC(sub_823162D0); REX_FUNC(sub_82309240);
REX_FUNC(sub_823091B0); REX_FUNC(sub_82302000); REX_FUNC(sub_82249C80); REX_FUNC(sub_822C7760);
REX_FUNC(HodNetSucc_BoxPoint); REX_FUNC(HodNetSend_Succ);
}

namespace {

constexpr u32 kImage = 0x82000000, kImageSize = 0x980000;
constexpr u32 kSend = 0x40000000;  // the sending object
constexpr u32 kRecv = 0x40100000;  // the receiving object (another peer's copy)
constexpr u32 kObjSize = 0x11000;
constexpr u32 kMsg = 0x50000000;     // the received message
constexpr u32 kRng = 0x50010000;     // [kRng] -> object -> vtable, +16 = kRngFn
constexpr u32 kRngFn = 0x8F000010;
constexpr u32 kSession = 0x50020000;  // sub_82613970's object
constexpr u32 kRec = 0x50030000;      // final / dula position records
constexpr u32 kSlots = 0x50040000;    // spawner slots
constexpr u32 kPool = 0x52000000;     // the spawners' steps: slots, handle table, enemies (per object kPoolSize)
constexpr u32 kPoolSize = 0x400000;
constexpr u32 kHeap = 0x51000000, kHeapSize = 0x100000;
constexpr u32 kStack = 0x70000000, kStackSize = 0x20000;
constexpr u32 kSender = 0x1234;  // r3 of the type 11-13 handlers (who sent)

u32 F2U(float f) {
  u32 u;
  std::memcpy(&u, &f, 4);
  return u;
}
float U2F(u32 u) {
  float f;
  std::memcpy(&f, &u, 4);
  return f;
}

// ---- fakes of the game functions the copies and ports call
struct Call {
  std::string name;
  u64 r3, r4, f1;
  bool operator==(const Call&) const = default;
};
std::vector<Call> g_log;
struct Msg {
  u32 type = 0, len = 0, dest = 0;
  std::vector<u8> bytes;
};
std::vector<Msg> g_sent;
float g_now = 12345.0f;
u32 g_rng = 0xA5A5F00D, g_rng_step = 0;  // (a spawner step on the host: g_rng + 1 more each time)
u32 g_heap = kHeap;

void Log(const char* n, PPCContext& c) { g_log.push_back({n, c.r3.u64, c.r4.u64, c.f1.u64}); }

}  // namespace

extern "C" {
REX_FUNC(sub_8243F648) { gen_sub_8243F648(ctx, base); }
REX_FUNC(sub_82340028) { gen_sub_82340028(ctx, base); }
REX_FUNC(sub_82441518) {
  Msg m;
  m.type = ctx.r3.u32;
  m.len = ctx.r5.u32 & 0xFFFF;
  m.dest = ctx.r6.u32;
  m.bytes.assign(base + ctx.r4.u32, base + ctx.r4.u32 + m.len);
  g_sent.push_back(std::move(m));
  ctx.r3.u64 = 1;  // (what a callee may leave in the volatile registers: the same in both runs)
  ctx.r4.u64 = ctx.r5.u64 = ctx.r6.u64 = ctx.r7.u64 = ctx.r8.u64 = ctx.r9.u64 = ctx.r10.u64 = ctx.r11.u64 = 0x5E5E;
}
REX_FUNC(sub_82613970) { ctx.r3.u64 = kSession; }
// sub_822400E0 (the succ's box point): writes the point to the out buffer r3 and returns it, or (no box) returns the
// game's default point in place of the buffer, as far as the caller can tell: r3 points at the 8 bytes it packs.
u32 g_box_mode = 0;  // 0: out buffer, 1: the default
float g_box_x = 0, g_box_y = 0;
REX_FUNC(__imp__sub_822400E0) {
  g_log.push_back({"822400E0", ctx.r3.u64, ctx.r4.u64, 0});
  const u32 out = g_box_mode ? 0x50050000u : ctx.r3.u32;
  *reinterpret_cast<u32*>(base + out) = __builtin_bswap32(F2U(g_box_x));
  *reinterpret_cast<u32*>(base + out + 4) = __builtin_bswap32(F2U(g_box_y));
  ctx.r3.u64 = out;
  ctx.r4.u64 = ctx.r5.u64 = 0x5E5E;
}
REX_FUNC(sub_82440F20) { ctx.f1.f64 = g_now; }
REX_FUNC(sub_825C09A8) { ctx.r3.u64 = kRng; }
REX_FUNC(sub_825C07C8) { Log("825C07C8", ctx); }
REX_FUNC(sub_82440E68) { Log("82440E68", ctx); ctx.r3.u64 = (ctx.r3.u32 * 7 + 3) & 0xFF; }
REX_FUNC(sub_82440EC0) { Log("82440EC0", ctx); ctx.r3.u64 = 0x60000000u + (ctx.r3.u32 & 0xFF) * 16; }
REX_FUNC(sub_8243F6D0) { ctx.r3.u64 = 1; }
bool g_host = false;  // (the spawners' steps: this PC is the host of an online stage)
REX_FUNC(sub_82441B00) { ctx.r3.u64 = g_host; }
REX_FUNC(sub_82441F48) { ctx.r3.u64 = g_host; }
// The random number between f1 and f2, or the next of g_draws.
std::vector<float> g_draws;
size_t g_drawn = 0;
REX_FUNC(sub_825C0958) { ctx.f1.f64 = g_drawn < g_draws.size() ? g_draws[g_drawn++] : ctx.f1.f64; }
REX_FUNC(sub_825C08C8) { ctx.r3.u64 = 0; }
REX_FUNC(sub_8245CD58) { ctx.r3.u64 = 0; }
REX_FUNC(sub_824486B8) {}
REX_FUNC(sub_8224ADE0) {}
REX_FUNC(sub_8224FB40) { ctx.r3.u64 = 0; }
REX_FUNC(sub_822C7AC0) {}
REX_FUNC(sub_822C7D30) { ctx.r3.u64 = 0; }
REX_FUNC(sub_823C37D0) { ctx.r3.u64 = 0; }
REX_FUNC(HodFloorProbe_Enemy) { ctx.r3.u64 = 0; }
REX_FUNC(sub_82440B70) {}
REX_FUNC(sub_82441B70) {}
REX_FUNC(sub_825FC588) {}
REX_FUNC(__savegprlr_14) {}
REX_FUNC(__restgprlr_14) {}
REX_FUNC(__savefpr_24) {}
REX_FUNC(__restfpr_24) {}
REX_FUNC(__savefpr_27) {}
REX_FUNC(__restfpr_27) {}
REX_FUNC(sub_8245CCE8) { Log("8245CCE8", ctx); ctx.r3.u64 = 0x4321; }
REX_FUNC(sub_82285218) { Log("82285218", ctx); }
REX_FUNC(sub_82316D90) { Log("82316D90", ctx); }
REX_FUNC(sub_82303040) { Log("82303040", ctx); }
REX_FUNC(sub_8228D7E8) { Log("8228D7E8", ctx); }
REX_FUNC(sub_822328E8) { Log("822328E8", ctx); }
REX_FUNC(sub_8228DEF0) { Log("8228DEF0", ctx); }
REX_FUNC(sub_825FC4B0) {
  Log("825FC4B0", ctx);
  ctx.r3.u64 = g_heap;
  g_heap += (ctx.r4.u32 + 15) & ~15u;
}
REX_FUNC(sub_82280728) {
  // x1dr01's point handler: record the point it gets (two f32 at r4) and the flag
  g_log.push_back({"82280728", ctx.r3.u64,
                   (u64)__builtin_bswap32(*reinterpret_cast<u32*>(base + ctx.r4.u32)) << 32 |
                       __builtin_bswap32(*reinterpret_cast<u32*>(base + ctx.r4.u32 + 4)),
                   ctx.r5.u64 & 0xFF});
}
REX_FUNC(rexshim_memcpy) { std::memmove(base + ctx.r3.u32, base + ctx.r4.u32, ctx.r5.u32); }
REX_FUNC(__imp__RtlEnterCriticalSection) { Log("Enter", ctx); }
REX_FUNC(__imp__RtlLeaveCriticalSection) { Log("Leave", ctx); }
REX_FUNC(__savegprlr_25) {}
REX_FUNC(__savegprlr_27) {}
REX_FUNC(__savegprlr_28) {}
REX_FUNC(__savegprlr_29) {}
REX_FUNC(__restgprlr_25) {}
REX_FUNC(__restgprlr_27) {}
REX_FUNC(__restgprlr_28) {}
REX_FUNC(__restgprlr_29) {}
REX_FUNC(__savefpr_28) {}
REX_FUNC(__restfpr_28) {}
}

// Indirect calls (gen_harness::g_resolve): the RNG object's vt+16 gives g_rng; every other target (the objects'
// vtables, zero in these tests) is a logged no-op.
namespace {
u32 g_target = 0;
void FakeRng(PPCContext& ctx, u8*) { ctx.r3.u64 = g_rng + (g_host ? g_rng_step++ : 0); }
void FakeVirtual(PPCContext& ctx, u8*) {
  g_log.push_back({"indirect", ctx.r3.u64, g_target, 0});
  ctx.r3.u64 = 0;
}
PPCFunc* ResolveFake(u32 guest) {
  if (guest == kRngFn) return FakeRng;
  g_target = guest;
  return FakeVirtual;
}
}  // namespace

namespace {

using Fn = void (*)(PPCContext&, u8*);

// One fake game: image constants, two objects, a stack.
struct World {
  GuestMem m;
  World() {
    m.Map(0, 0x1000);  // (null vtables read here: an indirect call to 0 is logged)
    m.Map(kImage, kImageSize);
    for (int i = 0; i < 4; ++i) m.W32(0x821F89D0 + 4 * i, F2U(10.0f));  // the packer's 10.0f
    m.W32(0x820F4E74, F2U(1000.0f));  // time scale
    m.W32(0x821037D8, F2U(0.1f));     // tenths
    m.W32(0x821DE404, F2U(0.001f));   // ms -> s
    m.W32(0x821DF940, F2U(-0.001f));  // (the other diff scale)
    m.W32(0x821030C4, F2U(0.0f));
    m.W32(0x82102FDC, F2U(1.5f));
    m.W32(0x821030C8, F2U(2.5f));
    m.Map(kSend, kObjSize);
    m.Map(kRecv, kObjSize);
    m.Map(kMsg, 0x1000);
    m.Map(kRng, 0x1000);
    m.W32(kRng, kRng + 0x10);
    m.W32(kRng + 0x10, kRng + 0x20);
    m.W32(kRng + 0x20 + 16, kRngFn);
    m.Map(kSession, 0x1000);
    m.W32(kSession + 4, 1);
    m.W32(kSession + 432, 1000u << 16);  // (u16 1000)
    m.Map(kRec, 0x1000);
    m.Map(0x50050000, 0x1000);  // (the box point's default)
    m.Map(kSlots, 0x10000);
    m.Map(kHeap, kHeapSize);
    m.Map(kStack, kStackSize);
    for (u32 o : {kSend, kRecv}) {
      m.W8(o + 466, 0);
      for (u32 lock : {62536u, 62600u, 63404u, 62396u, 62436u, 62408u, 62736u}) m.W8(o + lock + 28, 1);
      m.W32(o + 4, 0x77);
    }
  }
  u8* b() { return m.base(); }
  void F(u32 a, float f) { m.W32(a, F2U(f)); }
  float RF(u32 a) const { return U2F(m.R32(a)); }
  PPCContext Ctx() { return NewContext(kStack + kStackSize - 0x400); }
  // Puts a message at kMsg.
  void Put(const Msg& msg) { std::memcpy(b() + kMsg, msg.bytes.data(), msg.bytes.size()); }
};

void Reset() {
  g_log.clear();
  g_sent.clear();
  g_heap = kHeap;
  net::GameMailbox().Clear();
}

// Handlers: types 11-13 (r3 sender, r4 payload, r5 len, r6 this); type 15 (r3 obj, r4 sender, r5 payload, r6 len);
// type 16 (r3 obj, r4 sender, r5 payload + 4, r6 len - 4).
void Recv1113(World& w, Fn recv, u32 len) {
  PPCContext c = w.Ctx();
  c.r3.u64 = kSender;
  c.r4.u64 = kMsg;
  c.r5.u64 = len;
  c.r6.u64 = kRecv;
  recv(c, w.b());
}
void Recv15(World& w, Fn recv, Fn decode, u32 len) {
  PPCContext c = w.Ctx();
  c.r3.u64 = kRecv;
  c.r4.u64 = kSender;
  c.r5.u64 = kMsg;
  c.r6.u64 = len;
  recv(c, w.b());
  PPCContext d = w.Ctx();
  d.r3.u64 = kRecv;
  decode(d, w.b());
}
void Recv16(World& w, Fn recv, u32 len) {
  PPCContext c = w.Ctx();
  c.r3.u64 = kRecv;
  c.r4.u64 = kSender;
  c.r5.u64 = kMsg + 4;
  c.r6.u64 = (len - 4) & 0xFFFF;
  recv(c, w.b());
}

struct Run {
  std::vector<Call> log;
  std::vector<Msg> sent;
};
Run Take() { return Run{g_log, g_sent}; }

// Compares the two worlds after a pair ran: both objects, the calls, and the message (stock part and tail size).
void Same(const char* what, World& g, const Run& rg, World& p, const Run& rp, u32 n_wide) {
  const u32 ds = GuestMem::FirstDiff(g.m, p.m, kSend, kObjSize), dr = GuestMem::FirstDiff(g.m, p.m, kRecv, kObjSize);
  EXPECT(ds == 0, "%s: sender objects differ at +%u (%08X vs %08X)", what, ds - kSend, g.m.R32(ds & ~3u),
         p.m.R32(ds & ~3u));
  EXPECT(dr == 0, "%s: receiver objects differ at +%u (%08X vs %08X)", what, dr - kRecv, g.m.R32(dr & ~3u),
         p.m.R32(dr & ~3u));
  const u32 dh = GuestMem::FirstDiff(g.m, p.m, kHeap, 0x4000);
  EXPECT(dh == 0, "%s: heap differs at %08X", what, dh);
  EXPECT(rg.log == rp.log, "%s: game calls differ (%zu vs %zu)", what, rg.log.size(), rp.log.size());
  if (rg.log != rp.log)
    for (size_t i = 0; i < std::max(rg.log.size(), rp.log.size()); ++i) {
      const Call* a = i < rg.log.size() ? &rg.log[i] : nullptr;
      const Call* q = i < rp.log.size() ? &rp.log[i] : nullptr;
      std::printf("   %zu: %s %llX %llX | %s %llX %llX\n", i, a ? a->name.c_str() : "-", a ? a->r3 : 0, a ? a->r4 : 0,
                  q ? q->name.c_str() : "-", q ? q->r3 : 0, q ? q->r4 : 0);
    }
  EXPECT(rg.sent.size() == rp.sent.size(), "%s: %zu vs %zu sends", what, rg.sent.size(), rp.sent.size());
  for (size_t i = 0; i < rg.sent.size() && i < rp.sent.size(); ++i) {
    const Msg &a = rg.sent[i], &q = rp.sent[i];
    EXPECT(a.type == q.type && a.dest == q.dest, "%s: send %zu type/dest", what, i);
    EXPECT(q.len == a.len + net::kWireSize * n_wide, "%s: send %zu len %u, stock %u + 8 * %u", what, i, q.len, a.len,
           n_wide);
    EXPECT(q.bytes.size() >= a.bytes.size() && std::memcmp(a.bytes.data(), q.bytes.data(), a.bytes.size()) == 0,
           "%s: send %zu stock bytes differ", what, i);
  }
}

// A sender -> receiver pair, run as generated and as ported. setup(w) prepares a world, send(c) sets the sender's
// arguments; recv runs the receiving side on the captured message. Returns the port world for extra checks.
template <class Setup, class Args, class Recv>
void Pair(const char* what, Fn gen_send, Fn port_send, Setup setup, Args args, Recv recv, Fn gen_recv, Fn port_recv,
          u32 n_wide, World* keep = nullptr) {
  World g, p;
  setup(g);
  setup(p);
  Reset();
  {
    PPCContext c = g.Ctx();
    c.r3.u64 = kSend;
    args(c);
    gen_send(c, g.b());
  }
  if (g_sent.size() != 1) {
    EXPECT(false, "%s: generated sender sent %zu messages", what, g_sent.size());
    return;
  }
  const Msg gm = g_sent[0];
  g.Put(gm);
  recv(g, gen_recv, gm.len);
  const Run rg = Take();
  Reset();
  {
    PPCContext c = p.Ctx();
    c.r3.u64 = kSend;
    args(c);
    port_send(c, p.b());
  }
  if (g_sent.size() != 1) {
    EXPECT(false, "%s: port sender sent %zu messages", what, g_sent.size());
    return;
  }
  const Msg pm = g_sent[0];
  p.Put(pm);
  recv(p, port_recv, pm.len);
  const Run rp = Take();
  Same(what, g, rg, p, rp, n_wide);
  if (keep) keep->m.CopyFrom(p.m);
}

// A stock message (built here) received by the generated and the ported receiver.
template <class Setup, class Recv>
void StockIn(const char* what, Setup setup, const Msg& msg, Recv recv, Fn gen_recv, Fn port_recv) {
  World g, p;
  setup(g);
  setup(p);
  Reset();
  g.Put(msg);
  recv(g, gen_recv, msg.len);
  const Run rg = Take();
  Reset();
  p.Put(msg);
  recv(p, port_recv, msg.len);
  const Run rp = Take();
  Same(what, g, rg, p, rp, 0);
}

// The decoded value of one coordinate as a wide receiver must give it.
float Wide(float v) { return net::FromTenths(net::ToTenths(v)); }
void ExpectAt(const char* what, World& w, u32 ax, u32 ay, float x, float y) {
  EXPECT(F2U(w.RF(ax)) == F2U(Wide(x)), "%s: x %g, want %g", what, w.RF(ax), Wide(x));
  if (ay) EXPECT(F2U(w.RF(ay)) == F2U(Wide(y)), "%s: y %g, want %g", what, w.RF(ay), Wide(y));
}

struct Pt {
  float x, y;
};
const Pt kStockPts[] = {{0.0f, 0.0f}, {123.4f, 567.8f}, {6553.5f, 0.05f}, {1000.06f, 6553.4f}, {16.0f, 3000.0f}};
const Pt kWidePts[] = {{6553.6f, 100.0f}, {100.0f, 6553.6f}, {9000.25f, 12000.5f}, {-160.0f, 80.0f},
                       {50.0f, -3276.9f}, {-20000.0f, -7000.0f}, {70000.0f, 200.0f}};

// ---------------------------------------------------------------- type 11: x1dr00
void Type11(const Pt* pts, int npts, bool wide) {
  for (u32 kind : {1u, 2u, 3u, 5u})
    for (u32 count : (kind == 3 ? std::vector<u32>{0, 1, 3, 6, 7} : std::vector<u32>{0})) {
      auto setup = [&](World& w) {
        w.m.W8(kSend + 62507, kind == 1 ? 1 : 0);
        w.m.W32(kSend + 44, 0x31);
        w.m.W32(kSend + 62380, 0x12);
        w.m.W32(kSend + 62384, 0x34);
        for (u32 i = 0; i < 6; ++i) {  // (6 targets: the count at 62564 is right after them)
          const Pt q = pts[(i + count) % npts];
          w.F(kSend + 62516 + 8 * i, q.x);
          w.F(kSend + 62520 + 8 * i, q.y);
        }
        w.m.W32(kSend + 62564, count);
        w.m.W32(kSend + 62568, 0x42);
      };
      char what[64];
      std::snprintf(what, sizeof what, "type 11 kind %u count %u%s", kind, count, wide ? " wide" : "");
      World keep;
      Pair(what, gen_sub_822796E0, sub_822796E0, setup, [&](PPCContext& c) { c.r4.u64 = kind; },
           Recv1113, gen_sub_82279878, sub_82279878, kind == 3 && count <= 8 ? count : 0, &keep);
      if (wide && kind == 3 && count <= 6)
        for (u32 i = 0; i < count; ++i) {
          const Pt q = pts[(i + count) % npts];
          ExpectAt(what, keep, kRecv + 62516 + 8 * i, kRecv + 62520 + 8 * i, q.x, q.y);
        }
    }
}
// Wide pairs end to end (port sender -> port receiver) can't be compared with the generated pair (it wraps): run the
// ports only and check the fields.
template <class Setup, class Args, class Recv>
void PortOnly(World& p, Setup setup, Args args, Recv recv, Fn port_send, Fn port_recv) {
  setup(p);
  Reset();
  PPCContext c = p.Ctx();
  c.r3.u64 = kSend;
  args(c);
  port_send(c, p.b());
  if (g_sent.size() != 1) {
    EXPECT(false, "port sender sent %zu messages", g_sent.size());
    return;
  }
  const Msg pm = g_sent[0];
  p.Put(pm);
  recv(p, port_recv, pm.len);
}

void Type11Wide() {
  for (int k = 0; k < 2; ++k) {
    const u32 count = 6;
    World p;
    PortOnly(
        p,
        [&](World& w) {
          w.m.W32(kSend + 62564, count);
          for (u32 i = 0; i < count; ++i) {
            const Pt q = kWidePts[(i + k) % std::size(kWidePts)];
            w.F(kSend + 62516 + 8 * i, q.x);
            w.F(kSend + 62520 + 8 * i, q.y);
          }
        },
        [](PPCContext& c) { c.r4.u64 = 3; }, Recv1113, sub_822796E0, sub_82279878);
    for (u32 i = 0; i < count; ++i) {
      const Pt q = kWidePts[(i + k) % std::size(kWidePts)];
      ExpectAt("type 11 wide", p, kRecv + 62516 + 8 * i, kRecv + 62520 + 8 * i, q.x, q.y);
    }
  }
}

// ---------------------------------------------------------------- type 12: x1dr01
auto Setup12(Pt q) {
  return [q](World& w) {
    w.F(kSend + 88, q.x);
    w.F(kSend + 92, q.y);
    w.F(kSend + 120, 3.0f);
    w.m.W32(kSend + 62456, 0x55);
    w.m.W32(kSend + 62380, 0x21);
    w.F(kRecv + 88, 40.0f);
    w.F(kRecv + 92, 50.0f);
  };
}
void Type12() {
  for (const Pt& q : kStockPts)
    for (u32 kind : {1u, 2u, 3u, 4u}) {
      char what[64];
      std::snprintf(what, sizeof what, "type 12 kind %u (%g, %g)", kind, q.x, q.y);
      Pair(what, gen_sub_82280340, sub_82280340, Setup12(q), [&](PPCContext& c) { c.r4.u64 = kind; }, Recv1113,
           gen_sub_822804A0, sub_822804A0, kind == 1 || kind == 3 ? 1 : 0);
    }
  for (const Pt& q : kWidePts)
    for (u32 kind : {1u, 3u}) {
      World p;
      PortOnly(p, Setup12(q), [&](PPCContext& c) { c.r4.u64 = kind; }, Recv1113, sub_82280340, sub_822804A0);
      if (kind == 1) {
        ExpectAt("type 12 kind 1 wide", p, kRecv + 62560, kRecv + 62564, q.x, q.y);
      } else {
        const Call* h = nullptr;
        for (const Call& c : g_log)
          if (c.name == "82280728") h = &c;
        EXPECT(h && F2U(U2F(u32(h->r4 >> 32))) == F2U(Wide(q.x)) && F2U(U2F(u32(h->r4))) == F2U(Wide(q.y)),
               "type 12 kind 3 wide (%g, %g): handler got (%g, %g)", q.x, q.y, h ? U2F(u32(h->r4 >> 32)) : 0.0f,
               h ? U2F(u32(h->r4)) : 0.0f);
      }
    }
}

// ---------------------------------------------------------------- type 13: DRA3
auto Setup13(Pt q) {
  return [q](World& w) {
    w.F(kSend + 88, q.x);
    w.F(kSend + 92, q.y);
    w.m.W32(kSend + 63276, 0x99);
    w.m.W32(kSend + 44, 0x17);
    w.m.W32(kSend + 62380, 0x23);
    w.F(kRecv + 88, 40.0f);
    w.F(kRecv + 92, 50.0f);
  };
}
void Type13() {
  for (const Pt& q : kStockPts)
    for (u32 kind : {1u, 2u, 3u, 4u}) {
      char what[64];
      std::snprintf(what, sizeof what, "type 13 kind %u (%g, %g)", kind, q.x, q.y);
      Pair(what, gen_sub_8228C970, sub_8228C970, Setup13(q),
           [&](PPCContext& c) {
             c.r4.u64 = kind;
             c.r5.u64 = 0x2C;
           },
           Recv1113, gen_sub_8228CAC0, sub_8228CAC0, kind == 1 || kind == 4 ? 1 : 0);
    }
  for (const Pt& q : kWidePts) {
    World p;
    PortOnly(p, Setup13(q), [](PPCContext& c) { c.r4.u64 = 1; }, Recv1113, sub_8228C970, sub_8228CAC0);
    ExpectAt("type 13 kind 1 wide", p, kRecv + 63364, 0, q.x, q.y);
    EXPECT(p.RF(kRecv + 63368) == 50.0f, "type 13 kind 1: y is the receiver's own");
  }
}

// ---------------------------------------------------------------- type 15: succ
void Succ() {
  auto setup = [](World& w) {
    w.m.W32(kSend + 552, 0x00070000);  // (lhz 552 = 7)
    w.m.W32(kRecv + 62372, 2);
  };
  auto recv = [](World& w, Fn r, u32 len) {
    Recv15(w, r, (r == sub_82359720) ? sub_82359910 : gen_sub_82359910, len);
  };
  for (const Pt& q : kStockPts) {
    char what[64];
    std::snprintf(what, sizeof what, "succ kind 1 (%g, %g)", q.x, q.y);
    const u64 pair = u64(F2U(q.x)) << 32 | F2U(q.y);
    for (u32 state : {0u, 1u, 2u})
      Pair(what, gen_sub_82359878, sub_82359878, setup,
           [&](PPCContext& c) {
             c.r4.u64 = state;
             c.r5.u64 = 1;
             c.r6.u64 = pair;
           },
           recv, gen_sub_82359720, sub_82359720, 1);
  }
  // kinds 2 and 3 from a stock sender (no tail): the ports decode them as stock
  for (u32 kind : {2u, 3u})
    for (const Pt& q : kStockPts) {
      Msg m;
      m.type = 15;
      m.len = 12;
      m.bytes = {0, 7, 0, 0, u8(kind), 0, 0, 2, 0, 0, 0, 0};
      const u32 w = net::Pack16(q.x, q.y);
      for (int i = 0; i < 4; ++i) m.bytes[8 + i] = u8(w >> (24 - 8 * i));
      char what[64];
      std::snprintf(what, sizeof what, "succ kind %u stock (%g, %g)", kind, q.x, q.y);
      StockIn(what, setup, m, recv, gen_sub_82359720, sub_82359720);
    }
  for (const Pt& q : kWidePts) {
    World p;
    PortOnly(
        p, setup,
        [&](PPCContext& c) {
          c.r4.u64 = 0;
          c.r5.u64 = 0;
          c.r6.u64 = u64(F2U(q.x)) << 32 | F2U(q.y);
        },
        recv, sub_82359878, sub_82359720);
    ExpectAt("succ wide", p, kRecv + 62712, kRecv + 62716, q.x, q.y);
  }
}

// ---------------------------------------------------------------- type 15: final, frank (one receive), dula00
auto SetupRec(u32 recfield, Pt q) {  // final / dula: the position is two s32 at [obj+recfield]+24/+28
  return [recfield, q](World& w) {
    w.m.W32(kSend + 552, 0x00090000);
    w.m.W32(kSend + recfield, kRec);
    w.m.W32(kRec + 24, static_cast<u32>(static_cast<int32_t>(q.x)));
    w.m.W32(kRec + 28, static_cast<u32>(static_cast<int32_t>(q.y)));
    w.m.W32(kRec + 40, 0xBEEF);
  };
}
void Final() {
  const Pt ints[] = {{0, 0}, {100, 200}, {6553, 6553}, {3000, 17}};
  auto recv = [](World& w, Fn r, u32 len) { Recv15(w, r, r == sub_82310920 ? sub_8230EBE0 : gen_sub_8230EBE0, len); };
  for (const Pt& q : ints)
    for (u32 kind : {0u, 1u, 2u, 3u, 4u, 5u, 6u, 7u, 8u, 9u, 15u}) {
      char what[64];
      std::snprintf(what, sizeof what, "final kind %u (%g, %g)", kind, q.x, q.y);
      Pair(what, gen_sub_823109B0, sub_823109B0, SetupRec(62440, q), [&](PPCContext& c) { c.r4.u64 = kind; }, recv,
           gen_sub_82310920, sub_82310920, 1);
    }
  const Pt wide[] = {{6554, 10}, {10, 7000}, {-16, 32}, {40000, -40000}};
  for (const Pt& q : wide) {
    World p;
    PortOnly(p, SetupRec(62440, q), [](PPCContext& c) { c.r4.u64 = 1; }, recv, sub_823109B0, sub_82310920);
    ExpectAt("final wide", p, kRecv + 62516, kRecv + 62520, q.x, q.y);
  }
}
auto SetupFrank(Pt own, Pt k7, float cmp) {
  return [=](World& w) {
    w.m.W32(kSend + 552, 0x000A0000);
    w.F(kSend + 88, own.x);
    w.F(kSend + 92, own.y);
    w.F(kSend + 62524, k7.x);
    w.F(kSend + 62528, k7.y);
    w.F(kSend + 62448, cmp);
  };
}
void Frank() {
  auto recv = [](World& w, Fn r, u32 len) { Recv15(w, r, r == sub_82310920 ? sub_823162D0 : gen_sub_823162D0, len); };
  for (const Pt& q : kStockPts)
    for (float cmp : {-1.0f, 1.0f}) {
      const Pt k7{q.y, q.x};
      for (u32 kind = 0; kind < 16; ++kind) {
        char what[64];
        std::snprintf(what, sizeof what, "frank kind %u cmp %g (%g, %g)", kind, cmp, q.x, q.y);
        Pair(what, gen_sub_82317B68, sub_82317B68, SetupFrank(q, k7, cmp), [&](PPCContext& c) { c.r4.u64 = kind; },
             recv, gen_sub_82310920, sub_82310920, 1);
      }
      char what[64];
      std::snprintf(what, sizeof what, "frank send 2 cmp %g (%g, %g)", cmp, q.x, q.y);
      Pair(what, gen_sub_82317C58, sub_82317C58, SetupFrank(q, k7, cmp), [](PPCContext&) {}, recv, gen_sub_82310920,
           sub_82310920, 1);
    }
  for (const Pt& q : kWidePts) {
    const Pt k7{q.y, q.x};
    {
      World p;
      PortOnly(p, SetupFrank(q, k7, 1.0f), [](PPCContext& c) { c.r4.u64 = 2; }, recv, sub_82317B68, sub_82310920);
      ExpectAt("frank kind 2 wide", p, kRecv + 62548, kRecv + 62552, q.x, q.y);
    }
    {
      World p;
      PortOnly(p, SetupFrank(q, k7, 1.0f), [](PPCContext& c) { c.r4.u64 = 7; }, recv, sub_82317B68, sub_82310920);
      ExpectAt("frank kind 7 wide", p, kRecv + 62524, kRecv + 62528, k7.x, k7.y);
    }
    {
      World p;
      PortOnly(p, SetupFrank(q, k7, -1.0f), [](PPCContext&) {}, recv, sub_82317C58, sub_82310920);
      ExpectAt("frank send 2 wide", p, kRecv + 62548, kRecv + 62552, q.x, q.y);
    }
  }
}
void Dula() {
  const Pt ints[] = {{0, 0}, {100, 200}, {6553, 6553}, {3000, 17}};
  auto recv = [](World& w, Fn r, u32 len) { Recv15(w, r, r == sub_823091B0 ? sub_82302000 : gen_sub_82302000, len); };
  for (const Pt& q : ints)
    for (u32 kind : {0u, 1u, 5u, 0x81u}) {
      char what[64];
      std::snprintf(what, sizeof what, "dula kind %u (%g, %g)", kind, q.x, q.y);
      Pair(what, gen_sub_82309240, sub_82309240, SetupRec(62656, q), [&](PPCContext& c) { c.r4.u64 = kind; }, recv,
           gen_sub_823091B0, sub_823091B0, 1);
    }
  const Pt wide[] = {{6554, 10}, {10, 7000}, {-16, 32}, {40000, -40000}};
  for (const Pt& q : wide) {
    World p;
    PortOnly(p, SetupRec(62656, q), [](PPCContext& c) { c.r4.u64 = 1; }, recv, sub_82309240, sub_823091B0);
    ExpectAt("dula wide", p, kRecv + 62696, kRecv + 62700, q.x, q.y);
  }
}
// A type-15 message with the stock length (a stock peer): the ports decode the word, and a stale mailbox entry of
// another position is ignored.
void Type15Stale() {
  const Pt q{1234.5f, 678.9f};
  World g, p;
  for (World* w : {&g, &p}) SetupRec(62440, {1234, 678})(*w);
  Msg m;
  m.type = 15;
  m.len = 16;
  m.bytes = {0, 9, 0, 0, 0, 0, 0x30, 0x39, 0, 0, 0, 0, 0, 0, 0, 3};
  const u32 wd = net::Pack16(q.x, q.y);
  for (int i = 0; i < 4; ++i) m.bytes[8 + i] = u8(wd >> (24 - 8 * i));
  Reset();
  g.Put(m);
  Recv15(g, gen_sub_82310920, gen_sub_8230EBE0, 16);
  const Run rg = Take();
  Reset();
  net::GameMailbox().Put(kRecv, 62400, net::NetPos{99999, 99999});  // (left over from an older message)
  p.Put(m);
  Recv15(p, sub_82310920, sub_8230EBE0, 16);
  const Run rp = Take();
  Same("final stock length", g, rg, p, rp, 0);
  net::GameMailbox().Clear();
  World s;
  SetupRec(62440, {1234, 678})(s);
  Reset();
  net::GameMailbox().Put(kRecv, 62400, net::NetPos{99999, 99999});
  s.Put(m);
  s.m.W8(kRecv + 62388, 1);  // a pending record the port receive did not write (a stale mailbox entry)
  for (int i = 0; i < 16; ++i) s.m.W8(kRecv + 62392 + i, m.bytes[i]);
  PPCContext e = s.Ctx();
  e.r3.u64 = kRecv;
  sub_8230EBE0(e, s.b());
  ExpectAt("final stale mailbox ignored", s, kRecv + 62516, kRecv + 62520, net::Unpack16X(wd), net::Unpack16Y(wd));
}

// ---------------------------------------------------------------- type 16: the spawners
// A spawner with `nslots` slots at [obj+240..244); the sending one's hold the message's points.
struct SpawnMsg {
  std::vector<u8> idx;
  std::vector<Pt> pts;
};
void SetupSpawner(World& w, u32 obj, u32 nslots, bool active) {
  const u32 at = kSlots + (obj == kRecv ? 0x8000 : 0);
  w.m.W32(obj + 172, obj + 44);
  w.m.W32(obj + 240, at);
  w.m.W32(obj + 244, at + 4 * nslots);
  for (u32 i = 0; i < nslots; ++i) {
    const u32 slot = at + 0x100 + 0x40 * i;
    w.m.W32(at + 4 * i, slot);
    w.m.W8(slot + 4, active ? 1 : 0);
    w.F(slot + 8, 2.0f);
    w.F(slot + 12, 1.0f + i);
    w.F(slot + 16, 2.0f + i);
  }
  // the receiver side's vector at [obj+276]+4/+8 (spawner 2's rng values)
  w.m.W32(obj + 280, kSlots + 0x7000);
  w.m.W32(obj + 284, kSlots + 0x7000 + 4 * nslots);
}
Msg BuildSpawnMsg(const SpawnMsg& s, u32 entry) {
  Msg m;
  m.type = 16;
  m.bytes = {0, 3, 0, 5, 0, 0, 0x30, 0x39};
  for (size_t k = 0; k < s.idx.size(); ++k) {
    const u32 w = net::Pack16(s.pts[k].x, s.pts[k].y);
    m.bytes.push_back(s.idx[k]);
    for (int i = 0; i < 4; ++i) m.bytes.push_back(u8(w >> (24 - 8 * i)));
    const float rest[2] = {1.25f, 0.5f};
    for (u32 r = 0; r < (entry - 5) / 4; ++r) {
      const u32 v = entry == 13 && r == 0 ? 0xC0FFEE00u + k : F2U(rest[r]);
      for (int i = 0; i < 4; ++i) m.bytes.push_back(u8(v >> (24 - 8 * i)));
    }
  }
  m.len = static_cast<u32>(m.bytes.size());
  return m;
}
// The same message with the positions, and the number of 256-slot blocks before its slots.
Msg WideSpawnMsg(const SpawnMsg& s, u32 entry, u32 block) {
  Msg m = BuildSpawnMsg(s, entry);
  for (const Pt& p : s.pts) {
    u8 b[8];
    net::Store(b, net::NetPos::Encode(p.x, p.y));
    m.bytes.insert(m.bytes.end(), b, b + 8);
  }
  if (block)
    for (int i = 0; i < 4; ++i) m.bytes.push_back(u8(block >> (24 - 8 * i)));
  m.len = static_cast<u32>(m.bytes.size());
  return m;
}
struct SpawnKind {
  const char* name;
  u32 entry;
  Fn step, gen_recv, port_recv;
};
const SpawnKind kSpawnKinds[] = {{"spawner 1", 9, gen_sub_82249EF8, gen_sub_82249C80, sub_82249C80},
                                 {"spawner 2", 13, gen_sub_822C6C00, gen_sub_822C7760, sub_822C7760}};
// The receivers: a message of n entries does what the generated receiver does with n messages of one entry.
void Spawners() {
  for (const SpawnKind& k : kSpawnKinds)
    for (int n : {1, 2, 3, 5})
      for (bool active : {true, false})
        for (int set = 0; set < 2; ++set) {
          const Pt* src = set ? kWidePts : kStockPts;
          const int nsrc = set ? (int)std::size(kWidePts) : (int)std::size(kStockPts);
          SpawnMsg s;
          for (int i = 0; i < n; ++i) {
            s.idx.push_back(u8((i + 1) % 6));
            s.pts.push_back(src[(i + n) % nsrc]);
          }
          char what[96];
          std::snprintf(what, sizeof what, "%s n %d %s %s", k.name, n, active ? "active" : "new", set ? "wide" : "stock");
          World g, p, q;
          for (World* w : {&g, &p, &q}) SetupSpawner(*w, kRecv, 6, active);
          Reset();
          const Msg stock = BuildSpawnMsg(s, k.entry), wide = WideSpawnMsg(s, k.entry, 0);
          for (int i = 0; i < n; ++i) {
            Msg one = stock;  // (the header and entry i)
            one.len = 8 + k.entry;
            one.bytes.assign(stock.bytes.begin(), stock.bytes.begin() + 8);
            one.bytes.insert(one.bytes.end(), stock.bytes.begin() + 8 + k.entry * i,
                             stock.bytes.begin() + 8 + k.entry * (i + 1));
            g.Put(one);
            Recv16(g, k.gen_recv, one.len);
          }
          const Run rg = Take();
          for (int form = 0; form < 2; ++form) {  // with the positions, and a message without them
            World& w = form ? q : p;
            const Msg& m = form ? stock : wide;
            Reset();
            w.Put(m);
            Recv16(w, k.port_recv, m.len);
            const Run rp = Take();
            if (form == 0 && set) {
              for (int i = 0; i < n; ++i) {
                const u32 slot = w.m.R32(w.m.R32(kRecv + 240) + 4 * s.idx[i]);
                ExpectAt(what, w, slot + 12, slot + 16, s.pts[i].x, s.pts[i].y);
              }
              EXPECT(rg.log == rp.log, "%s: game calls differ", what);
            } else {
              Same(what, g, rg, w, rp, 0);
              const u32 d = GuestMem::FirstDiff(g.m, w.m, kSlots, 0x10000);
              EXPECT(d == 0, "%s: slots differ at %08X (form %d)", what, d, form);
            }
          }
        }
  // entries that name no slot, and messages too short for one, change nothing
  for (const SpawnKind& k : kSpawnKinds) {
    const SpawnMsg s{{6, 255}, {{10, 20}, {30, 40}}};
    for (const Msg& m : {WideSpawnMsg(s, k.entry, 0), WideSpawnMsg(s, k.entry, 1), WideSpawnMsg(s, k.entry, 0xFFFFFFFF),
                         BuildSpawnMsg(s, k.entry), BuildSpawnMsg(SpawnMsg{}, k.entry)}) {
      World g, p;
      SetupSpawner(g, kRecv, 6, false);
      SetupSpawner(p, kRecv, 6, false);
      Reset();
      const Run none = Take();
      p.Put(m);
      Recv16(p, k.port_recv, m.len);
      Same(k.name, g, none, p, Take(), 0);
      EXPECT(GuestMem::FirstDiff(g.m, p.m, kSlots, 0x10000) == 0, "%s: len %u: a slot changed", k.name, m.len);
    }
  }
}

// A spawner with its enemies, as the steps read them: slots, the enemy table [[0x8291D9F0]+172], enemies.
u32 PoolSlot(u32 obj, u32 i) { return kPool + (obj == kRecv ? kPoolSize : 0) + 0x10000 + 0x20 * i; }
u32 PoolEnemy(u32 i) { return kPool + 0x80000 + 0x300 * i; }
void SetupPool(World& w, u32 obj, u32 nslots) {
  const u32 at = kPool + (obj == kRecv ? kPoolSize : 0);
  w.m.W8(obj + 176, 1);
  w.m.W8(obj + 177, 1);
  w.m.W32(obj + 172, obj + 44);
  w.m.W32(obj + 240, at);
  w.m.W32(obj + 244, at + 4 * nslots);
  w.m.W32(obj + 252, 3);
  w.m.W32(obj + 268, 1);  // (spawner 2: its enemies are placed)
  w.m.W32(obj + 280, at + 0x8000);
  w.m.W32(obj + 284, at + 0x8000 + 4 * nslots);
  for (u32 i = 0; i < nslots; ++i) {
    w.m.W32(at + 4 * i, PoolSlot(obj, i));
    w.m.W32(PoolSlot(obj, i), i + 1);  // the enemy's handle
    w.m.W32(kPool + 0x40000 + 16 * (i + 1), i + 1);
    w.m.W32(kPool + 0x40000 + 16 * (i + 1) + 4, PoolEnemy(i));
  }
}
// `dying` enemies of a pool of `nslots` die in one step of the host's spawner; a guest takes its messages.
void SpawnerStep(const SpawnKind& k, u32 nslots, const std::vector<u32>& dying, u32 limit) {
  char what[96];
  std::snprintf(what, sizeof what, "%s step: %zu of %u, limit %u", k.name, dying.size(), nslots, limit);
  World w;
  w.m.Map(kPool, 2 * kPoolSize);
  w.m.W32(0x8291D9F0, kPool + 0x3F0000);
  w.m.W32(kPool + 0x3F0000 + 172, kPool + 0x40000);
  w.m.W32(kSession + 432, limit << 16);
  SetupPool(w, kSend, nslots);
  SetupPool(w, kRecv, nslots);
  Reset();
  g_draws.clear();
  g_drawn = 0;
  g_rng_step = 0;
  std::vector<Pt> pts;
  std::vector<float> timers;
  for (size_t i = 0; i < dying.size(); ++i) {
    w.m.W8(PoolEnemy(dying[i]) + 466, 1);
    pts.push_back({100.0f + 20.0f * i, 9000.5f + i});
    timers.push_back(3.0f + 0.001f * i);
    g_draws.push_back(timers[i]);
    if (k.entry == 9)
      g_draws.push_back(pts[i].x);
    else
      pts[i].x = 0.0f;  // (spawner 2 takes x from its box)
    g_draws.push_back(pts[i].y);
  }
  std::vector<u8> before(w.b() + kSend + 44, w.b() + kSend + 292);
  g_host = true;
  const auto step = [&] {
    PPCContext c = w.Ctx();
    c.r3.u64 = kSend;
    c.f1.f64 = 1.0 / 60.0;
    const u32 sp = c.r1.u32;
    k.step(c, w.b());
    EXPECT(c.r1.u32 == sp, "%s: r1", what);
  };
  step();
  g_host = false;
  // the object: its buffer's header and first entry, nothing else
  for (u32 i = 0; i < before.size(); ++i)
    if (i >= 8 + k.entry && w.m.R8(kSend + 44 + i) != before[i]) {
      EXPECT(false, "%s: the spawner's +%u was overwritten", what, 44 + i);
      break;
    }
  const std::vector<Msg> sent = g_sent;
  // a second step with no new death says nothing
  g_host = true;
  step();
  g_host = false;
  EXPECT(g_sent.size() == sent.size(), "%s: %zu messages more without a death", what, g_sent.size() - sent.size());
  size_t total = 0;
  for (const Msg& m : sent) {
    EXPECT(m.type == 16 && m.dest == 0xFFFFFFFF, "%s: type %u dest %X", what, m.type, m.dest);
    EXPECT(m.len + 2 <= limit && m.len <= 0x3FF, "%s: a message of %u bytes is dropped", what, m.len);
    EXPECT(m.bytes[0] == 0 && m.bytes[1] == 3, "%s: the spawner's id", what);
    total += (m.len - 8) / (k.entry + 8);
  }
  EXPECT(total == dying.size(), "%s: %zu entries sent", what, total);
  if (k.entry == 9 && limit >= 1000)
    EXPECT(sent.size() <= dying.size() / 58 + nslots / 256 + 1, "%s: %zu messages", what, sent.size());
  g_log.clear();
  for (const Msg& m : sent) {
    w.Put(m);
    Recv16(w, k.port_recv, m.len);
  }
  size_t kills = 0;
  for (const Call& c : g_log) kills += c.name == "indirect";
  EXPECT(kills == dying.size(), "%s: %zu enemies killed on the guest", what, kills);
  std::vector<int> which(nslots, -1);
  for (size_t i = 0; i < dying.size(); ++i) which[dying[i]] = (int)i;
  int bad = 0;
  for (u32 i = 0; i < nslots; ++i) {
    const u32 slot = PoolSlot(kRecv, i);
    const int d = which[i];
    const bool ok = d < 0 ? w.m.R8(slot + 4) == 0 && w.m.R32(slot + 8) == 0 && w.m.R32(slot + 12) == 0
                          : w.m.R8(slot + 4) == 1 && w.RF(slot + 8) == timers[d] && w.RF(slot + 12) == Wide(pts[d].x) &&
                                w.RF(slot + 16) == Wide(pts[d].y) &&
                                (k.entry == 9 || w.m.R32(w.m.R32(kRecv + 280) + 4 * i) == g_rng + d);
    if (!ok && !bad++) EXPECT(false, "%s: the guest's slot %u is wrong", what, i);
  }
}
void SpawnerSteps() {
  for (const SpawnKind& k : kSpawnKinds) {
    for (u32 n : {1u, 9u, 10u, 13u, 14u, 15u, 58u, 59u, 60u, 256u, 257u, 700u}) {
      std::vector<u32> all;
      for (u32 i = 0; i < n; ++i) all.push_back(i);
      for (u32 limit : {1022u, 100u}) SpawnerStep(k, n, all, limit);
    }
    SpawnerStep(k, 700, {}, 1022);
    SpawnerStep(k, 700, {0, 44, 300, 556, 699}, 1022);  // (44, 300 and 556 have the same low byte)
  }
}

// ---------------------------------------------------------------- succ kind 2 (82356AE0, redirected)
// The send block of 82356AE0 (82357C98-82357D10) on a fake object, with the two redirect targets in place of its
// calls: the box point (HodNetSucc_BoxPoint), its 8 bytes to the packer, the payload, the send (HodNetSend_Succ).
// `earlier` box points are asked first (82356AE0's other calls of 822400E0); the last one is the one packed.
Msg SuccKind2Send(World& w, Pt q, const std::vector<Pt>& earlier, u32 mode) {
  const u32 sp = w.Ctx().r1.u32;
  auto box = [&](Pt b) {
    g_box_x = b.x;
    g_box_y = b.y;
    g_box_mode = mode;
    PPCContext c = w.Ctx();
    c.r3.u64 = sp + 128;
    c.r4.u64 = kSend;
    c.r5.u64 = c.r6.u64 = 0;
    const size_t n = g_log.size();
    HodNetSucc_BoxPoint(c, w.b());
    // the wrapper returns what the original returns (r3, and the bytes it points at)
    EXPECT(g_log.size() == n + 1 && c.r3.u32 == (mode ? 0x50050000u : sp + 128), "box point wrapper result");
    EXPECT(F2U(w.RF(c.r3.u32)) == F2U(b.x) && F2U(w.RF(c.r3.u32 + 4)) == F2U(b.y), "box point wrapper bytes");
    return c.r3.u32;
  };
  for (const Pt& e : earlier) box(e);
  const u32 pt = box(q);
  // ld r11,0(r3) / std r11,96(r1) / packer (r3 = r1+144, r4 = r1+96) / the payload at obj+62376 / the send
  for (u32 i = 0; i < 8; ++i) w.m.W8(sp + 96 + i, w.m.R8(pt + i));
  PPCContext c = w.Ctx();
  c.r3.u64 = sp + 144;
  c.r4.u64 = sp + 96;
  gen_sub_8243F648(c, w.b());
  w.m.W32(kSend + 62376, 7);
  w.m.W8(kSend + 62380, 2);
  w.m.W8(kSend + 62382, 0xFF);
  w.m.W32(kSend + 62384, w.m.R32(sp + 144));
  g_sent.clear();
  PPCContext s = w.Ctx();
  s.r3.u64 = 15;
  s.r4.u64 = kSend + 62376;
  s.r5.u64 = 12;
  s.r6.u64 = 0xFFFFFFFF;
  HodNetSend_Succ(s, w.b());
  EXPECT(s.r1.u32 == sp, "succ send keeps r1");
  return g_sent.size() == 1 ? g_sent[0] : Msg{};
}
void SuccKind2() {
  auto recv = [](World& w, Fn r, u32 len) {
    Recv15(w, r, (r == sub_82359720) ? sub_82359910 : gen_sub_82359910, len);
  };
  const std::vector<Pt> earlier = {{1.0f, 2.0f}, {9000.0f, 9000.0f}};
  for (u32 mode : {0u, 1u})
    for (int set = 0; set < 2; ++set)
      for (const Pt& q : set ? std::vector<Pt>(std::begin(kWidePts), std::end(kWidePts))
                             : std::vector<Pt>(std::begin(kStockPts), std::end(kStockPts))) {
        char what[96];
        std::snprintf(what, sizeof what, "succ kind 2 %s (%g, %g)%s", set ? "wide" : "stock", q.x, q.y,
                      mode ? " default point" : "");
        World ws;
        Reset();
        const Msg wide = SuccKind2Send(ws, q, earlier, mode);
        EXPECT(wide.type == 15 && wide.len == 20 && wide.bytes.size() == 20, "%s: len %u", what, wide.len);
        if (wide.len != 20) continue;
        EXPECT((net::Load(wide.bytes.data() + 12) == net::NetPos::Encode(q.x, q.y)), "%s: tail", what);
        Msg stock = wide;
        stock.len = 12;
        stock.bytes.resize(12);
        EXPECT(ws.m.R32(kSend + 62384) == net::Pack16(q.x, q.y), "%s: stock word", what);
        // receive: generated on the stock message vs port on the wide one
        World g, p;
        Reset();
        g.Put(stock);
        recv(g, gen_sub_82359720, 12);
        const Run rg = Take();
        Reset();
        p.Put(wide);
        recv(p, sub_82359720, 20);
        const Run rp = Take();
        if (!set)
          Same(what, g, rg, p, rp, 0);
        else
          ExpectAt(what, p, kRecv + 62720, kRecv + 62724, q.x, q.y);
      }
  // a recorded point that is not the packed one (e.g. the box moved after the call) sends stock
  {
    World w;
    Reset();
    SuccKind2Send(w, {100.0f, 200.0f}, {}, 0);
    net::GameMailbox().Put(kSend, 62384, net::NetPos::Encode(7000.0f, 200.0f));
    g_sent.clear();
    PPCContext s = w.Ctx();
    s.r3.u64 = 15;
    s.r4.u64 = kSend + 62376;
    s.r5.u64 = 12;
    s.r6.u64 = 0xFFFFFFFF;
    HodNetSend_Succ(s, w.b());
    EXPECT(g_sent.size() == 1 && g_sent[0].len == 12, "succ: a point that is not the packed one goes stock");
  }
  // no recorded point, or another message through the same target: stock, unchanged
  for (u32 len : {12u, 16u}) {
    World w;
    Reset();
    w.m.W32(kSend + 62384, 0x01020304);
    PPCContext s = w.Ctx();
    s.r3.u64 = 15;
    s.r4.u64 = kSend + 62376;
    s.r5.u64 = len;
    s.r6.u64 = 0xFFFFFFFF;
    HodNetSend_Succ(s, w.b());
    EXPECT(g_sent.size() == 1 && g_sent[0].len == len, "succ: no point, len %u goes stock", len);
  }
}

}  // namespace

int main() {
  std::setvbuf(stdout, nullptr, _IONBF, 0);
  gen_harness::g_resolve = ResolveFake;
  Type11(kStockPts, (int)std::size(kStockPts), false);
  Type11Wide();
  std::printf("type 11 done (%d failures)\n", g_fail);
  Type12();
  std::printf("type 12 done (%d failures)\n", g_fail);
  Type13();
  std::printf("type 13 done (%d failures)\n", g_fail);
  Succ();
  SuccKind2();
  std::printf("succ done (%d failures)\n", g_fail);
  Final();
  Frank();
  Dula();
  Type15Stale();
  std::printf("final/frank/dula done (%d failures)\n", g_fail);
  Spawners();
  SpawnerSteps();
  std::printf("spawners done (%d failures)\n", g_fail);
  if (g_fail) {
    std::printf("test_netpos_types11_16: %d FAILED\n", g_fail);
    return 1;
  }
  std::printf("test_netpos_types11_16: ok\n");
  return 0;
}
