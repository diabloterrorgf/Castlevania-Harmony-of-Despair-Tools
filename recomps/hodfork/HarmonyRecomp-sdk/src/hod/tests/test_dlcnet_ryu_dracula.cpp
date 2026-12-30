// openhod: the DLC net ports of Ryukotsuki (src/hod/net/dlc/dll_ryukotsu.cpp) and Dracula (dll_fcdracula.cpp),
// OPENHOD_NETPOS_DESIGN.md §5, against copies of the generated originals (gen/dlc_ryu_ports.inc, dlc_dra_ports.inc).
//
// Each check runs the generated functions on one fake memory and the ports on another, both set up the same way:
// - stock equivalence: for positions stock can carry (Ryukotsuki [0, 6553.5] px, Dracula +-32767 px) the objects end
//   identical (the wide area and the stand-in's payload pointer / length excepted) and the port's message is the stock
//   message plus the tail; a stock message (no tail) to the port receiver gives the generated result too;
// - wide: positions past the stock range in x and y, and negative, arrive exactly (Ryukotsuki 0.1 px:
//   NetPos::Encode(v).X() / Y(); Dracula whole pixels: the far spell's point is float(x), float(y - 48));
// - offline: the functions that run offline are bit-exact (Ryukotsuki: all of them do nothing; Dracula: capture, far
//   spell within +-32767 px, the 0x82 sender);
// - every message kind: Ryukotsuki's one record (with the queue's overflow clear, its grow path and an unported
//   clear in between); Dracula's state-10 record, another state record and the 0x82 record (the pointer rule).
//
// The module's other functions are fakes: locks, ctors and state changes do nothing; the allocator is a bump
// allocator; the vtable calls set the send flag or return fixed values.
#include "gen_harness.h"

#include <cmath>
#include <functional>
#include <utility>
#include <vector>

#include <rex/ppc/vmx.h>

#include "../net/netpos.h"

using gen_harness::GuestMem;
namespace net = hod::net;

#define CTORS(X) X(sub_8BF15FC8) X(sub_8BF11550)
#define NOOPS(X)                                                                                                      \
  X(sub_8BF12360) X(sub_8BF14FA8) X(sub_8BF129A8) X(sub_8BF12380) X(sub_8BF113E8)    \
  X(sub_8BF125B8) X(sub_8BF148E8) X(__imp__RtlInitializeCriticalSection) X(__imp__RtlEnterCriticalSection)          \
  X(__imp__RtlLeaveCriticalSection)
#define NEVER(X) X(sub_8BF15998) X(sub_8BF160E0) X(sub_8BF16138) X(sub_8BF16000) X(sub_8BF15F68)
#define OTHER(X)                                                                                                      \
  X(sub_8BF17BE0) X(sub_8BF15558) X(sub_8BF15270) X(sub_8BF15758) X(sub_8BF157D0) X(__savegprlr_24)                 \
  X(__restgprlr_24) X(__savegprlr_28) X(__restgprlr_28) X(__savegprlr_29) X(__restgprlr_29)
#define PORTS(X)                                                                                                      \
  X(sub_8BF113F0) X(sub_8BF11678) X(sub_8BF11800) X(sub_8BF119F0) X(sub_8BF11490) X(sub_8BF12268) X(sub_8BF145F0)    \
  X(sub_8BF14EF0) X(sub_8BF15068) X(sub_8BF11830) X(sub_8BF12800)
#define DECL(f) REX_FUNC(f);
extern "C" {
CTORS(DECL)
NOOPS(DECL)
NEVER(DECL)
OTHER(DECL)
PORTS(DECL)
}

#include "gen/dlc_ryu_ports.inc"
#include "gen/dlc_dra_ports.inc"

namespace {

// ---- memory map
#define kImage (0x8BF00000u + rex_moved_by)  // module constants and globals, where the module lies
constexpr u32 kImageSize = 0x40000;
constexpr u32 kArena = 0x40000000, kArenaSize = 0x400000;  // objects, payloads, heap
constexpr u32 kHeap = 0x40200000;                          // bump allocator start
constexpr u32 kVtbl = 0x50002000;                          // fake vtable: word k -> kStub + k
constexpr u32 kStub = 0x8F000000;
constexpr u32 kAllocFn = 0x8F100000, kFreeFn = 0x8F100004;
constexpr u32 kStack = 0x70000000, kStackSize = 0x10000;

// ---- fake state (reset per run, so the two memories see the same sequence)
u32 g_bump = kHeap;
u32 g_alloc_size = 0;
std::vector<std::pair<float, float>> g_spell;  // 8BF15558's point (the far spell's target)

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
void WF(GuestMem& m, u32 a, float f) { m.W32(a, F2U(f)); }
float RF(const GuestMem& m, u32 a) { return U2F(m.R32(a)); }
void W16(GuestMem& m, u32 a, u16 v) {
  m.W8(a, u8(v >> 8));
  m.W8(a + 1, u8(v));
}

PPCRegister& Gpr(PPCContext& c, int k) {
  switch (k) {
    case 24: return c.r24;
    case 25: return c.r25;
    case 26: return c.r26;
    case 27: return c.r27;
    case 28: return c.r28;
    case 29: return c.r29;
    case 30: return c.r30;
    default: return c.r31;
  }
}
void SaveGpr(PPCContext& ctx, u8* base, int n) {
  for (int k = n; k <= 31; ++k) REX_STACK_STORE_U64(ctx.r1.u32 - 8 * (32 - k) - 8, Gpr(ctx, k).u64);
  REX_STACK_STORE_U32(ctx.r1.u32 - 8, ctx.r12.u32);
}
void RestGpr(PPCContext& ctx, u8* base, int n) {
  for (int k = n; k <= 31; ++k) Gpr(ctx, k).u64 = REX_STACK_LOAD_U64(ctx.r1.u32 - 8 * (32 - k) - 8);
  ctx.r12.u64 = REX_STACK_LOAD_U32(ctx.r1.u32 - 8);
  ctx.lr = ctx.r12.u64;
}

// ---- vtable and allocator fakes
REX_FUNC(VtSetSend) { REX_STORE_U8(ctx.r3.u32 + 17417, ctx.r4.u8); }  // vt+352
REX_FUNC(VtRet0) { ctx.r3.u64 = 0; }
REX_FUNC(VtRet1) { ctx.r3.u64 = 1; }
REX_FUNC(FakeAlloc) {
  (void)base;
  g_alloc_size = ctx.r3.u32;
  const u32 p = g_bump;
  g_bump += (ctx.r3.u32 + 15) & ~15u;
  ctx.r3.u64 = p;
}
REX_FUNC(FakeFree) { (void)base; (void)ctx; }
PPCFunc* Resolve(u32 a) {
  if (a == kAllocFn) return FakeAlloc;
  if (a == kFreeFn) return FakeFree;
  if (a >= kStub && a < kStub + 0x1000) {
    switch (a - kStub) {
      case 352: return VtSetSend;
      case 52: return VtRet1;
      default: return VtRet0;  // 132 (the capture's "skip" query) and the rest
    }
  }
  return nullptr;
}

void MapAll(GuestMem& m) {
  m.Map(kImage, kImageSize);
  m.Map(kArena, kArenaSize);
  m.Map(kVtbl, 0x1000);
  for (u32 k = 0; k < 0x1000; k += 4) m.W32(kVtbl + k, kStub + k);
  m.Map(kStack, kStackSize);
}

PPCContext Call(GuestMem& m, PPCFunc* f, u32 r3, u32 r4 = 0, u32 r5 = 0, u32 r6 = 0, double f1 = 0.0) {
  PPCContext c = gen_harness::NewContext(kStack + kStackSize - 0x400);
  c.r3.u64 = r3;
  c.r4.u64 = r4;
  c.r5.u64 = r5;
  c.r6.u64 = r6;
  c.f1.f64 = f1;
  f(c, m.base());
  return c;
}

// The first differing address in [addr, addr+size) outside the skipped ranges, or 0.
u32 Diff(const GuestMem& a, const GuestMem& b, u32 addr, u32 size, std::vector<std::pair<u32, u32>> skip = {}) {
  for (u32 i = 0; i < size; ++i) {
    const u32 x = addr + i;
    bool skipped = false;
    for (auto& s : skip) skipped |= (x >= s.first && x < s.first + s.second);
    if (!skipped && a.R8(x) != b.R8(x)) return x;
  }
  return 0;
}

// =====================================================================================================================
// Ryukotsuki
namespace ryu {

constexpr u32 kSize = 17768, kWide = 32;
constexpr u32 kH = 0x40000000, kG = 0x40010000, kVec = 0x40020000, kPayload = 0x40030000;
constexpr u32 kHeapEnd = kHeap + 0x10000;  // compared after the grow path

struct Fns {
  PPCFunc *send, *recv, *decode;
};
const Fns kGen{gen_sub_8BF119F0, gen_sub_8BF11678, gen_sub_8BF11800};
const Fns kPort{sub_8BF119F0, sub_8BF11678, sub_8BF11800};

void Setup(GuestMem& m, bool online = true, u32 cap_records = 64) {
  MapAll(m);
  WF(m, kImage + 0x1D24, 0.1f);  // the module's constants (DLL_Ryukotsu.dll image)
  WF(m, kImage + 0x1D40, 10.0f);
  WF(m, kImage + 0x1D44, 0.0f);
  WF(m, kImage + 0x1D48, -1.0f);
  WF(m, kImage + 0x1E88, 1.0f);
  // host: online, host, own queue empty
  m.W32(kH, kVtbl);
  m.W8(kH + 17418, online);
  m.W8(kH + 17416, 1);
  m.W32(kH + 17600, 1);
  WF(m, kH + 17640, -1.0f);
  m.W8(kH + 17698, 1);
  m.W8(kH + 17615, 0x5A);
  for (u32 i = 0; i < 4; ++i) m.W8(kH + 17632 + i, u8(0x11 * (i + 1)));
  m.W32(kH + 17712, 0x00001234);  // the low 13 bits the sender keeps
  m.W32(kH + 17408, kH + 17712);
  m.W32(kH + 17412, 12);
  // guest: online, not host, state 1 (applies every record), an empty queue with room for cap_records
  m.W32(kG, kVtbl);
  m.W8(kG + 17418, online);
  m.W32(kG + 17600, 1);
  m.W32(kG + 17728, kVec);
  m.W32(kG + 17732, kVec);
  m.W32(kG + 17736, kVec + cap_records * 12);
  m.W32(kG + 17408, kG + 17712);
  m.W32(kG + 17412, 12);
  g_bump = kHeap;
}

// The host sends one record of kind `kind` at (x, y); the exe hands [kH+17408] / [kH+17412] to the guest's vt+332.
void SendTo(GuestMem& m, const Fns& tx, const Fns& rx, float x, float y, u32 kind = 1) {
  m.W32(kH + 17600, kind);
  WF(m, kH + 164, x);
  WF(m, kH + 168, y);
  Call(m, tx.send, kH);
  const u32 p = m.R32(kH + 17408), len = m.R32(kH + 17412);
  std::memcpy(m.base() + kPayload, m.base() + p, len);
  m.W8(kH + 17417, 0);  // the stand-in's vt+352(0) after the send
  Call(m, rx.recv, kG, 0, kPayload, len);
}

std::vector<std::pair<u32, u32>> SkipH() { return {{kH + 17408, 8}}; }

void TestFactory() {
  GuestMem a, b;
  Setup(a);
  Setup(b);
  for (u32 i = 0; i < 0x8000; ++i) a.W8(kHeap + i, 0xCD), b.W8(kHeap + i, 0xCD);
  g_bump = kHeap;
  const u32 ra = Call(a, gen_sub_8BF113F0, kAllocFn, kFreeFn).r3.u32;
  const u32 sa = g_alloc_size;
  g_bump = kHeap;
  const u32 rb = Call(b, sub_8BF113F0, kAllocFn, kFreeFn).r3.u32;
  const u32 sb = g_alloc_size;
  EXPECT(ra == kHeap && rb == kHeap, "ryu factory: object %08X / %08X", ra, rb);
  EXPECT(sa == kSize && sb == kSize + kWide, "ryu factory: sizes %u / %u", sa, sb);
  EXPECT(Diff(a, b, kHeap, kSize) == 0, "ryu factory: objects differ at %08X", Diff(a, b, kHeap, kSize));
  EXPECT(Diff(a, b, kImage + 0x314E0, 16) == 0, "ryu factory: allocator globals differ");
  bool zero = true;
  for (u32 i = 0; i < kWide; ++i) zero &= b.R8(rb + kSize + i) == 0;
  EXPECT(zero, "ryu factory: wide area not zeroed");
}

// Sender alone: the stock record identical, the port's message = stock record + NetPos.
void TestSend(float x, float y, bool online) {
  GuestMem a, b;
  Setup(a, online);
  Setup(b, online);
  WF(a, kH + 164, x), WF(a, kH + 168, y);
  WF(b, kH + 164, x), WF(b, kH + 168, y);
  Call(a, gen_sub_8BF119F0, kH);
  Call(b, sub_8BF119F0, kH);
  if (!online) {
    EXPECT(Diff(a, b, kH, kSize + kWide) == 0, "ryu send offline (%g, %g): differs", x, y);
    return;
  }
  const u32 d = Diff(a, b, kH, kSize, SkipH());
  EXPECT(d == 0, "ryu send (%g, %g): object differs at +%u", x, y, d - kH);
  EXPECT(b.R32(kH + 17408) == kH + kSize && b.R32(kH + 17412) == 20, "ryu send: pointer %08X len %u",
         b.R32(kH + 17408), b.R32(kH + 17412));
  EXPECT(Diff(a, b, kH + 17712, 12) == 0 && std::memcmp(a.base() + kH + 17712, b.base() + kH + kSize, 12) == 0,
         "ryu send (%g, %g): stock bytes differ", x, y);
  const net::NetPos p = net::Load(b.base() + kH + kSize + 12);
  EXPECT(p == net::NetPos::Encode(x, y), "ryu send (%g, %g): tail %d,%d", x, y, p.x10, p.y10);
  EXPECT(net::Matches(p, a.R32(kH + 17720)), "ryu send (%g, %g): tail does not match the stock word", x, y);
}

// Pipeline: sends at the given points, then as many decodes, generated on a and ports (or a mix) on b.
struct Point {
  float x, y;
  u32 kind;
};
void Pipeline(GuestMem& m, const Fns& tx, const Fns& rx, const std::vector<Point>& pts,
              const std::function<void(GuestMem&, size_t)>& between = nullptr) {
  for (size_t i = 0; i < pts.size(); ++i) {
    if (between) between(m, i);
    SendTo(m, tx, rx, pts[i].x, pts[i].y, pts[i].kind);
  }
}
void Decode(GuestMem& m, const Fns& rx) { Call(m, rx.decode, kG); }

bool InStock(float v) { return v >= 0.0f && v <= 6553.5f; }

void TestPipeline(const std::vector<Point>& pts, u32 cap, const char* what) {
  bool stock = true;
  for (auto& p : pts) stock &= InStock(p.x) && InStock(p.y);
  // Each memory runs its whole sequence before the next starts: the ports' side ring is keyed by the object's guest
  // address, which the three memories share. The guest object is kept after every decode.
  auto run = [&](GuestMem& m, const Fns& tx, const Fns& rx) {
    Setup(m, true, cap);
    Pipeline(m, tx, rx, pts);
    std::vector<std::vector<u8>> snaps;
    for (size_t i = 0; i < pts.size(); ++i) {
      Decode(m, rx);
      snaps.emplace_back(m.base() + kG, m.base() + kG + kSize);
    }
    return snaps;
  };
  GuestMem a, b, c;
  const auto sa = run(a, kGen, kGen), sb = run(b, kPort, kPort);
  const auto sc = run(c, kGen, kPort);  // stock messages to the ported receiver
  auto diff = [](const std::vector<u8>& x, const std::vector<u8>& y, bool skip_pos) -> u32 {
    for (u32 i = 0; i < x.size(); ++i)
      if (x[i] != y[i] && !(skip_pos && i >= 164 && i < 172)) return i;
    return 0xFFFFFFFF;
  };
  for (size_t i = 0; i < pts.size(); ++i) {
    const net::NetPos e = net::NetPos::Encode(pts[i].x, pts[i].y);
    float gx, gy;
    std::memcpy(&gx, sb[i].data() + 164, 4), std::memcpy(&gy, sb[i].data() + 168, 4);
    const u32 ux = __builtin_bswap32(F2U(gx)), uy = __builtin_bswap32(F2U(gy));  // guest bytes are big-endian
    gx = U2F(ux), gy = U2F(uy);
    EXPECT(gx == e.X() && gy == e.Y(), "ryu %s #%zu (%g, %g): got (%g, %g) want (%g, %g)", what, i, pts[i].x,
           pts[i].y, gx, gy, e.X(), e.Y());
    EXPECT(diff(sa[i], sc[i], false) == 0xFFFFFFFF, "ryu %s #%zu: stock message to the port differs at +%u", what, i,
           diff(sa[i], sc[i], false));
    EXPECT(diff(sa[i], sb[i], !stock) == 0xFFFFFFFF, "ryu %s #%zu: guest differs at +%u", what, i,
           diff(sa[i], sb[i], !stock));
  }
  EXPECT(Diff(a, b, kH, kSize, SkipH()) == 0, "ryu %s: host differs", what);
  EXPECT(Diff(a, b, kVec, 64 * 12) == 0 && Diff(a, b, kHeap, kHeapEnd - kHeap) == 0, "ryu %s: queue differs", what);
}

void TestOverflowAndClear() {
  // 32 queued kind-0 records, then a kind-1 record: the receive's overflow clear drops all 32 first.
  std::vector<Point> pts;
  for (int i = 0; i < 32; ++i) pts.push_back({10.0f * float(i), 20.0f, 0});
  for (float x : {100.5f, 9000.25f}) {
    std::vector<Point> all = pts;
    all.push_back({x, 7000.0f + x, 1});
    GuestMem a, b;
    Setup(a);
    Setup(b);
    Pipeline(a, kGen, kGen, all);
    Pipeline(b, kPort, kPort, all);
    EXPECT(a.R32(kG + 17732) - a.R32(kG + 17728) == 12 && b.R32(kG + 17732) - b.R32(kG + 17728) == 12,
           "ryu overflow: queue not cleared");
    Decode(a, kGen);
    Decode(b, kPort);
    const net::NetPos e = net::NetPos::Encode(x, 7000.0f + x);
    EXPECT(RF(b, kG + 164) == e.X() && RF(b, kG + 168) == e.Y(), "ryu overflow: got (%g, %g)", RF(b, kG + 164),
           RF(b, kG + 168));
    EXPECT(Diff(a, b, kG, kSize, {{kG + 164, 8}}) == 0, "ryu overflow: guest differs");
  }
  // an unported clear (8BF11B38 / 8BF11E70: end = begin) between pushes: the ring follows the queue
  auto clear = [](GuestMem& m, size_t i) {
    if (i == 2) m.W32(kG + 17732, m.R32(kG + 17728));
  };
  GuestMem a, b;
  Setup(a);
  Setup(b);
  const std::vector<Point> p3 = {{7000.0f, 10.0f, 1}, {8000.0f, 20.0f, 1}, {9000.5f, 12345.5f, 1}};
  Pipeline(a, kGen, kGen, p3, clear);
  Pipeline(b, kPort, kPort, p3, clear);
  Decode(a, kGen);
  Decode(b, kPort);
  EXPECT(RF(b, kG + 164) == net::NetPos::Encode(9000.5f, 12345.5f).X() &&
             RF(b, kG + 168) == net::NetPos::Encode(9000.5f, 12345.5f).Y(),
         "ryu clear: got (%g, %g)", RF(b, kG + 164), RF(b, kG + 168));
  EXPECT(Diff(a, b, kG, kSize, {{kG + 164, 8}}) == 0, "ryu clear: guest differs");
  // a record the state gate holds back (state 2, kind 1) stays queued with its ring entry; kind 3 applies
  GuestMem c;
  Setup(c);
  c.W32(kG + 17600, 2);
  Pipeline(c, kPort, kPort, {{7777.7f, 8888.8f, 1}});
  Decode(c, kPort);
  EXPECT(c.R32(kG + 17732) - c.R32(kG + 17728) == 12, "ryu gate: record not kept");
  c.W32(kG + 17600, 1);
  Decode(c, kPort);
  EXPECT(RF(c, kG + 164) == net::NetPos::Encode(7777.7f, 8888.8f).X(), "ryu gate: held record lost its tail");
}

void TestOffline() {
  GuestMem a, b;
  Setup(a, false);
  Setup(b, false);
  const std::vector<Point> pts = {{100.0f, 200.0f, 1}, {9000.0f, -5.0f, 3}};
  Pipeline(a, kGen, kGen, pts);
  Pipeline(b, kPort, kPort, pts);
  Decode(a, kGen);
  Decode(b, kPort);
  EXPECT(Diff(a, b, kArena, 0x40000) == 0, "ryu offline: differs at %08X", Diff(a, b, kArena, 0x40000));
}

void Run() {
  TestFactory();
  for (float x : {0.0f, 0.05f, 1234.56f, 6553.5f, 6553.6f, 9999.95f, -1.0f, -6553.7f, 214000.3f})
    for (float y : {0.0f, 3000.3f, 6553.5f, 8000.1f, -250.25f}) {
      TestSend(x, y, true);
      TestSend(x, y, false);
    }
  TestPipeline({{0.0f, 0.0f, 1}, {12.3f, 45.6f, 5}, {6553.5f, 6553.5f, 3}, {1000.05f, 2000.95f, 9}}, 64, "stock");
  TestPipeline({{6553.6f, 100.0f, 1}, {100.0f, 6600.0f, 1}, {-5.0f, -0.5f, 7}, {123456.7f, 98765.4f, 11}}, 64, "wide");
  TestPipeline({{1.0f, 2.0f, 1}, {7000.0f, 8000.0f, 1}, {3.0f, 4.0f, 1}}, 1, "grow");  // 8BF17BE0 path
  TestPipeline({{1.0f, 2.0f, 1}, {5.5f, 6.5f, 1}}, 1, "grow stock");
  TestOverflowAndClear();
  TestOffline();
}

}  // namespace ryu

// =====================================================================================================================
// Dracula
namespace dra {

constexpr u32 kSize = 17912, kWide = 32;
constexpr u32 kH = 0x40000000, kG = 0x40010000, kPayload = 0x40030000, kScratch = 0x40038000;
constexpr u32 kSentA = 0x40039000, kSentB = 0x40039100;  // list sentinels of the guest (17888, 17900)

struct Fns {
  PPCFunc *capture, *spell, *send, *send82, *recv, *decode;
};
const Fns kGen{gen_sub_8BF12268, gen_sub_8BF145F0, gen_sub_8BF14EF0,
               gen_sub_8BF15068, gen_sub_8BF11830, gen_sub_8BF12800};
const Fns kPort{sub_8BF12268, sub_8BF145F0, sub_8BF14EF0, sub_8BF15068, sub_8BF11830, sub_8BF12800};

void SetupObj(GuestMem& m, u32 o, bool online, bool host) {
  m.W32(o, kVtbl);
  m.W8(o + 17418, online);
  m.W8(o + 17416, host);
  m.W8(o + 17616, 1);  // the capture's "armed" byte
  m.W8(o + 544, 1);    // 544 != 545: the capture runs
  m.W32(o + 696, kScratch);
  m.W32(o + 17624, 1);  // 8BF15068's state gate
  m.W32(o + 17408, o + 17852);
  m.W32(o + 17412, 8);
}
void Setup(GuestMem& m, bool online = true) {
  MapAll(m);
  m.W32(kImage + 0x314C4, kAllocFn);  // the module's allocator pair (the factory stores them)
  m.W32(kImage + 0x314C8, kFreeFn);
  SetupObj(m, kH, online, true);
  SetupObj(m, kG, online, false);
  // the guest's two lists: {?, head sentinel, size}, each sentinel pointing at itself
  for (auto [list, s] : {std::pair{kG + 17888, kSentA}, std::pair{kG + 17900, kSentB}}) {
    m.W32(s, s);
    m.W32(s + 4, s);
    m.W32(list + 4, s);
    m.W32(list + 8, 0);
  }
  g_bump = kHeap;
  g_spell.clear();
}

// The capture of a target at (x, y) on object o (vt+500 stores the target player's position at +156 / +160).
void Capture(GuestMem& m, const Fns& f, u32 o, float x, float y) {
  WF(m, o + 156, x);
  WF(m, o + 160, y);
  Call(m, f.capture, o);
}
// The far spell (state dispatch case 2): returns 8BF15558's point.
std::pair<float, float> Spell(GuestMem& m, const Fns& f, u32 o) {
  m.W32(o + 17608, 2);
  WF(m, o + 17612, 0.0f);
  g_spell.clear();
  Call(m, f.spell, o, 0, 0, 0, 1.0);
  return g_spell.empty() ? std::pair{NAN, NAN} : g_spell.back();
}
// 8BF11E40's move of every queued record from list 17888 to list 17900 (both FIFO; 17900 empty here).
void Drain(GuestMem& m) {
  const u32 ha = m.R32(kG + 17892), sa = m.R32(kG + 17896);
  m.W32(kG + 17892, m.R32(kG + 17904));
  m.W32(kG + 17896, m.R32(kG + 17908));
  m.W32(kG + 17904, ha);
  m.W32(kG + 17908, sa);
}
// The host sends the state-10 record of a target at (x, y); the guest receives it.
void SendTarget(GuestMem& m, const Fns& tx, const Fns& rx, float x, float y) {
  Capture(m, tx, kH, x, y);
  Call(m, tx.send, kH, 10, 1);
  const u32 p = m.R32(kH + 17408), len = m.R32(kH + 17412);
  std::memcpy(m.base() + kPayload, m.base() + p, len);
  m.W8(kH + 17417, 0);
  Call(m, rx.recv, kG, 0, kPayload, len);
}

bool InStock(float v) { return std::fabs(v) <= 32767.0f && std::fabs(v - 48.0f) <= 32767.0f; }

void TestFactory() {
  GuestMem a, b;
  Setup(a);
  Setup(b);
  for (u32 i = 0; i < 0x8000; ++i) a.W8(kHeap + i, 0xCD), b.W8(kHeap + i, 0xCD);
  g_bump = kHeap;
  const u32 ra = Call(a, gen_sub_8BF11490, kAllocFn, kFreeFn).r3.u32;
  const u32 sa = g_alloc_size;
  g_bump = kHeap;
  const u32 rb = Call(b, sub_8BF11490, kAllocFn, kFreeFn).r3.u32;
  const u32 sb = g_alloc_size;
  EXPECT(ra == kHeap && rb == kHeap, "dra factory: object %08X / %08X", ra, rb);
  EXPECT(sa == kSize && sb == kSize + kWide, "dra factory: sizes %u / %u", sa, sb);
  EXPECT(Diff(a, b, kHeap, kSize) == 0, "dra factory: objects differ");
  bool zero = true;
  for (u32 i = 0; i < kWide; ++i) zero &= b.R8(rb + kSize + i) == 0;
  EXPECT(zero, "dra factory: wide area not zeroed");
}

// Capture and far spell on one machine (offline, or the online host).
void TestCaptureSpell(float x, float y, bool online) {
  GuestMem a, b;
  Setup(a, online);
  Setup(b, online);
  Capture(a, kGen, kH, x, y);
  Capture(b, kPort, kH, x, y);
  const int32_t xi = static_cast<int32_t>(std::trunc(x)), yi = static_cast<int32_t>(std::trunc(y)) - 48;
  EXPECT(Diff(a, b, kH, kSize) == 0, "dra capture (%g, %g): object differs at +%u", x, y, Diff(a, b, kH, kSize) - kH);
  EXPECT(net::LoadS32(b.base() + kH + kSize + 16) == xi && net::LoadS32(b.base() + kH + kSize + 20) == yi,
         "dra capture (%g, %g): slot %d,%d", x, y, net::LoadS32(b.base() + kH + kSize + 16),
         net::LoadS32(b.base() + kH + kSize + 20));
  const auto pa = Spell(a, kGen, kH), pb = Spell(b, kPort, kH);
  EXPECT(pb.first == float(xi) && pb.second == float(yi), "dra spell (%g, %g): point (%g, %g)", x, y, pb.first,
         pb.second);
  if (InStock(x) && InStock(y)) {
    EXPECT(pa == pb, "dra spell (%g, %g): stock point (%g, %g) vs port (%g, %g)", x, y, pa.first, pa.second, pb.first,
           pb.second);
    EXPECT(Diff(a, b, kH, kSize) == 0, "dra spell (%g, %g): object differs", x, y);
  }
  // halves written by anything but the two ported writers: the slot no longer belongs, the stock halves count
  GuestMem c, d;
  Setup(c, online);
  Setup(d, online);
  Capture(c, kGen, kH, x, y);
  Capture(d, kPort, kH, x, y);
  W16(c, kH + 17630, 0x1234), W16(d, kH + 17630, 0x1234);
  EXPECT(Spell(c, kGen, kH) == Spell(d, kPort, kH), "dra spell (%g, %g): foreign halves not stock", x, y);
}

// The pointer rule: state 10 moves +17408/+17412 to the wide area, any other record and the 0x82 record put it back.
void TestSenders() {
  for (bool online : {true, false}) {
    GuestMem a, b;
    Setup(a, online);
    Setup(b, online);
    for (GuestMem* m : {&a, &b}) {
      const Fns& f = (m == &a) ? kGen : kPort;
      Capture(*m, f, kH, 40000.5f, -1000.25f);
      Call(*m, f.send, kH, 10, 1);
    }
    if (online) {
      EXPECT(Diff(a, b, kH, kSize, {{kH + 17408, 8}}) == 0, "dra send 10: object differs");
      EXPECT(b.R32(kH + 17408) == kH + kSize && b.R32(kH + 17412) == 16, "dra send 10: pointer %08X len %u",
             b.R32(kH + 17408), b.R32(kH + 17412));
      EXPECT(std::memcmp(a.base() + kH + 17852, b.base() + kH + kSize, 8) == 0, "dra send 10: stock bytes differ");
      EXPECT(a.R32(kH + 17852) >> 24 == 0x81 && (a.R32(kH + 17852) >> 16 & 0xFF) == 10, "dra send 10: record %08X",
             a.R32(kH + 17852));
      EXPECT(net::LoadS32(b.base() + kH + kSize + 8) == 40000 && net::LoadS32(b.base() + kH + kSize + 12) == -1048,
             "dra send 10: tail %d,%d", net::LoadS32(b.base() + kH + kSize + 8),
             net::LoadS32(b.base() + kH + kSize + 12));
    } else {
      EXPECT(Diff(a, b, kH, kSize) == 0, "dra send 10 offline: differs");
    }
    // another state record: stock pointer again
    Call(a, kGen.send, kH, 1, 1);
    Call(b, kPort.send, kH, 1, 1);
    EXPECT(Diff(a, b, kH, kSize) == 0, "dra send 1 (online %d): differs at +%u", online, Diff(a, b, kH, kSize) - kH);
    // state 10 again, then the 0x82 record
    for (GuestMem* m : {&a, &b}) Call(*m, (m == &a) ? kGen.send : kPort.send, kH, 10, 1);
    Call(a, kGen.send82, kH);
    Call(b, kPort.send82, kH);
    EXPECT(a.R32(kH + 17852) >> 24 == 0x82, "dra send82: record %08X", a.R32(kH + 17852));
    EXPECT(Diff(a, b, kH, kSize) == 0, "dra send82 (online %d): differs at +%u", online, Diff(a, b, kH, kSize) - kH);
    // the guest's decoder calls the sender with send = 0: nothing moves
    Call(b, kPort.send, kH, 10, 0);
    EXPECT(b.R32(kH + 17408) == kH + 17852 && b.R32(kH + 17412) == 8, "dra send 10 (no send): pointer moved");
  }
}

// Host -> guest: the guest decodes the target and casts the far spell there.
void TestPipeline(const std::vector<std::pair<float, float>>& pts, const char* what) {
  bool stock = true;
  for (auto& p : pts) stock &= InStock(p.first) && InStock(p.second);
  // Each memory runs its whole sequence before the next starts (the side ring is keyed by the guest address the
  // memories share); the guest object and the far spell's point are kept after every decode.
  struct Snap {
    std::pair<float, float> point;
    std::vector<u8> obj;
  };
  auto run = [&](GuestMem& m, const Fns& tx, const Fns& rx) {
    Setup(m);
    for (auto& p : pts) SendTarget(m, tx, rx, p.first, p.second);
    Drain(m);
    std::vector<Snap> snaps;
    for (size_t i = 0; i < pts.size(); ++i) {
      Call(m, rx.decode, kG);
      const auto pt = Spell(m, rx, kG);
      snaps.push_back({pt, std::vector<u8>(m.base() + kG, m.base() + kG + kSize)});
    }
    return snaps;
  };
  GuestMem a, b, c;
  const auto sa = run(a, kGen, kGen), sb = run(b, kPort, kPort);
  const auto sc = run(c, kGen, kPort);  // stock messages to the ported receiver
  for (size_t i = 0; i < pts.size(); ++i) {
    const int32_t xi = int32_t(std::trunc(pts[i].first)), yi = int32_t(std::trunc(pts[i].second)) - 48;
    const auto pa = sa[i].point, pb = sb[i].point, pc = sc[i].point;
    EXPECT(pb.first == float(xi) && pb.second == float(yi), "dra %s #%zu (%g, %g): point (%g, %g)", what, i,
           pts[i].first, pts[i].second, pb.first, pb.second);
    EXPECT(pa == pc, "dra %s #%zu: stock message to the port: (%g, %g) vs (%g, %g)", what, i, pa.first, pa.second,
           pc.first, pc.second);
    EXPECT(sa[i].obj == sc[i].obj, "dra %s #%zu: stock message to the port: guest differs", what, i);
    EXPECT(sa[i].obj == sb[i].obj, "dra %s #%zu: guest differs", what, i);
    if (stock) EXPECT(pa == pb, "dra %s #%zu: stock point differs", what, i);
  }
  EXPECT(b.R32(kG + 17908) == 0 && b.R32(kG + 17896) == 0, "dra %s: lists not drained", what);
  EXPECT(Diff(a, b, kH, kSize, {{kH + 17408, 8}}) == 0, "dra %s: host differs", what);
}

void Run() {
  TestFactory();
  for (bool online : {false, true})
    for (float x : {0.0f, 100.7f, -0.5f, 32767.9f, 32768.0f, 40000.5f, -40000.5f, 2000000.25f})
      for (float y : {47.9f, 200.2f, 32815.0f, 50000.25f, -100.0f, -32720.0f})
        TestCaptureSpell(x, y, online);
  TestSenders();
  TestPipeline({{100.0f, 200.0f}, {-3000.5f, 32000.0f}, {32767.0f, -32719.0f}}, "stock");
  TestPipeline({{40000.5f, 200.0f}, {100.0f, 50000.0f}, {-70000.0f, -70000.0f}}, "wide");
}

}  // namespace dra

}  // namespace

// ---- the module functions the copies and ports call
extern "C" {
#define NOOP(f) \
  REX_FUNC(f) { ctx.r3.u64 = 0; }
NOOPS(NOOP)
#define CTOR(f) \
  REX_FUNC(f) { (void)base; (void)ctx; }  // a ctor returns its object (r3 unchanged)
CTORS(CTOR)
#define ABORT(f)                                                     \
  REX_FUNC(f) {                                                      \
    std::printf("FAIL: %s called (list size overflow path)\n", #f); \
    std::abort();                                                    \
  }
NEVER(ABORT)
REX_FUNC(__savegprlr_24) { SaveGpr(ctx, base, 24); }
REX_FUNC(__restgprlr_24) { RestGpr(ctx, base, 24); }
REX_FUNC(__savegprlr_28) { SaveGpr(ctx, base, 28); }
REX_FUNC(__restgprlr_28) { RestGpr(ctx, base, 28); }
REX_FUNC(__savegprlr_29) { SaveGpr(ctx, base, 29); }
REX_FUNC(__restgprlr_29) { RestGpr(ctx, base, 29); }
// Ryukotsuki's vector insert at the end (8BF17BE0: r3 the vector {?, begin, end, cap}, r4 = end, r5 the record):
// a bigger buffer from the bump allocator.
REX_FUNC(sub_8BF17BE0) {
  const u32 v = ctx.r3.u32, begin = REX_LOAD_U32(v + 4), end = REX_LOAD_U32(v + 8);
  const u32 n = (end - begin) / 12, cap = 2 * n + 2;
  const u32 nb = g_bump;
  g_bump += cap * 12;
  if (n) std::memmove(base + nb, base + begin, n * 12);
  std::memmove(base + nb + n * 12, base + ctx.r5.u32, 12);
  REX_STORE_U32(v + 4, nb);
  REX_STORE_U32(v + 8, nb + (n + 1) * 12);
  REX_STORE_U32(v + 12, nb + cap * 12);
}
// Dracula's spell spawn at a point (r4: x, y floats).
REX_FUNC(sub_8BF15558) {
  float x, y;
  u32 ux = REX_LOAD_U32(ctx.r4.u32), uy = REX_LOAD_U32(ctx.r4.u32 + 4);
  std::memcpy(&x, &ux, 4);
  std::memcpy(&y, &uy, 4);
  g_spell.emplace_back(x, y);
}
REX_FUNC(sub_8BF15270) { gen_sub_8BF15270(ctx, base); }
REX_FUNC(sub_8BF15758) { gen_sub_8BF15758(ctx, base); }
REX_FUNC(sub_8BF157D0) { gen_sub_8BF157D0(ctx, base); }
}

int main() {
  gen_harness::g_resolve = Resolve;
  // (at their own base, then moved: another of the big bosses is there, whose image isn't mapped here)
  for (const u32 by : {0u, 0x05340000u}) {
    rex_moved_by = by;
    ryu::Run();
    dra::Run();
  }
  if (g_fail) {
    std::printf("test_dlcnet_ryu_dracula: %d FAILED\n", g_fail);
    return 1;
  }
  std::printf("test_dlcnet_ryu_dracula: all passed\n");
  return 0;
}
