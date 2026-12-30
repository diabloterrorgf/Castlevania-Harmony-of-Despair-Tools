// openhod: the five "hop" DLC boss ports (src/hod/net/dlc/dll_fc{bigbat,medusa,mummy,nomi,franc}.cpp, shared code
// hop_common.h; OPENHOD_NETPOS_DESIGN.md §5) against copies of the generated originals (gen/dlc_hop_<m>.inc).
//
// Per module (factory, sender, vt+332 receive, decoder), each pair on its own copy of the same fake memory:
// - factory: the port allocates stock + the wide area, zeroed; the object and the allocator globals are otherwise the
//   same.
// - sender (called directly, and through the decoder's host branch): the object ends up the same except +17408/+17412
//   and the wide area; the stock message (what the stand-in sends: [+17408], [+17412]) equals the first N bytes of
//   the port's message, whose length is N + 8 and whose tail is the NetPos of own +164/+168.
// - guest receive + decode, stock equivalence: generated receive + decoder fed the stock message, port receive +
//   decoder fed the port's message: the whole object is the same, for positions in [0, 6553.5] (and no tail: the port
//   fed the stock message gives the generated result too).
// - wide: positions past 6553.6 px in x and y, and negative, arrive exactly (NetPos::Encode(v).X() / Y()).
// - offline and host: the decoder's other branches (every host state, both fake answers) leave the same object.
// The callees are fakes: memcpy is real; the allocator bumps a heap whose pointer lives in guest memory (so two
// memories stay alike); the vtable's slot 88 (vt+352) sets the pending byte as the base class does; every other
// callee returns g_ret / 1.0f.
#include "gen_harness.h"

#include <algorithm>
#include <memory>
#include <random>

#include <rex/ppc/vmx.h>

#include "../net/netpos.h"

using gen_harness::GuestMem;
using gen_harness::NewContext;
namespace net = hod::net;

#define FAKES(X)                                                                                                       \
  X(sub_888937A8) X(sub_88893E00) X(sub_88893F70) X(sub_88894538) X(sub_888945D0) X(sub_88894640) X(sub_88A128C8)     \
  X(sub_88A12AC0) X(sub_88A12C18) X(sub_88A12D88) X(sub_88A13358) X(sub_88A133F0) X(sub_88A13460) X(sub_88A927A0)     \
  X(sub_88A92990) X(sub_88A92A60) X(sub_88A92B30) X(sub_88A92BB8) X(sub_88A92F50) X(sub_88A93520) X(sub_88A935B8)     \
  X(sub_88A93698) X(sub_88A936F0) X(sub_88A95258) X(sub_88A952D8) X(sub_88B12658) X(sub_88B127C8) X(sub_88B128A0)     \
  X(sub_88B12D40) X(sub_88B13310) X(sub_88B133A8) X(sub_88B13488) X(sub_88B134E0) X(sub_88B150C8) X(sub_88B167D0)     \
  X(sub_88B168B0) X(sub_88B16990) X(sub_88B927D8) X(sub_88B929D0) X(sub_88B92D88) X(sub_88B93358) X(sub_88B933F0)     \
  X(sub_88B934D0) X(sub_88B93528)
#define CTORS(X) X(sub_88A914A0) X(sub_88B114A0) X(sub_88B914A8) X(sub_888914A0) X(sub_88A114A8)
#define OTHER_CALLEES(X)                                                                                               \
  X(sub_88A98EA0) X(__imp__RtlEnterCriticalSection) X(__imp__RtlLeaveCriticalSection) X(__savegprlr_25)               \
  X(__savegprlr_26) X(__savegprlr_27) X(__savegprlr_28) X(__restgprlr_25) X(__restgprlr_26) X(__restgprlr_27)        \
  X(__restgprlr_28)
#define PORTS(X)                                                                                                       \
  X(sub_88A913F0) X(sub_88A92200) X(sub_88A92100) X(sub_88A922B0)                                                     \
  X(sub_88B113F0) X(sub_88B11FD8) X(sub_88B11EA8) X(sub_88B12088)                                                     \
  X(sub_88B913F8) X(sub_88B92218) X(sub_88B920E8) X(sub_88B922F0)                                                     \
  X(sub_888913F0) X(sub_888932F8) X(sub_888931C8) X(sub_888933D0)                                                     \
  X(sub_88A113F8) X(sub_88A12250) X(sub_88A12110) X(sub_88A12350)
#define DECL(f) REX_FUNC(f);
extern "C" {
FAKES(DECL)
CTORS(DECL)
OTHER_CALLEES(DECL)
PORTS(DECL)
}

#include "gen/dlc_hop_bigbat.inc"
#include "gen/dlc_hop_franc.inc"
#include "gen/dlc_hop_medusa.inc"
#include "gen/dlc_hop_mummy.inc"
#include "gen/dlc_hop_nomi.inc"

namespace {

// ---- memory map
constexpr u32 kVtbl = 0x50002000;   // the object's vtable: slot i -> kStub + 4 * i
constexpr u32 kStub = 0x8F000000;   // fake virtuals (through gen_harness::g_resolve)
constexpr u32 kAlloc = 0x8F100000;  // the module's allocator / free (recorded in its globals by the factory)
constexpr u32 kFree = 0x8F100004;
constexpr u32 kObj = 0x40000000, kObjMap = 0x6000;
constexpr u32 kHeap = 0x60000000, kHeapSize = 0x100000;
constexpr u32 kHeapPtr = 0x5F000000;   // the fake allocator's state, in guest memory: next, last size, last free
constexpr u32 kPayload = 0x5F001000;   // the message handed to vt+332
constexpr u32 kStack = 0x70000000, kStackSize = 0x10000;
constexpr u32 kSentinel = 0x5F002000;  // the list's head node (std::list sentinel)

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

u32 g_ret = 1;      // what the generic fakes return in r3
u32 g_slot = 0;     // the vtable slot of the current fake virtual call
int g_sends = 0;    // vt+352(1) calls (pending set)

PPCRegister& Gpr(PPCContext& c, int k) {
  switch (k) {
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

}  // namespace

extern "C" {
#define GENERIC(f)                     \
  REX_FUNC(f) {                        \
    ctx.r3.u64 = g_ret;                \
    ctx.f1.f64 = 1.0;                  \
  }
FAKES(GENERIC)
#define CTOR(f)                                          \
  REX_FUNC(f) {                                          \
    REX_STORE_U32(ctx.r3.u32 + 0, kVtbl);                \
    REX_STORE_U32(ctx.r3.u32 + 4, 0x12345678);           \
    REX_STORE_U32(ctx.r3.u32 + 17408, 0);                \
  }
CTORS(CTOR)
#define SAVE(n)                                         \
  REX_FUNC(__savegprlr_##n) { SaveGpr(ctx, base, n); } \
  REX_FUNC(__restgprlr_##n) { RestGpr(ctx, base, n); }
SAVE(25) SAVE(26) SAVE(27) SAVE(28)
REX_FUNC(__imp__RtlEnterCriticalSection) {}
REX_FUNC(__imp__RtlLeaveCriticalSection) {}
REX_FUNC(sub_88A98EA0) { std::memmove(base + ctx.r3.u32, base + ctx.r4.u32, ctx.r5.u32); }  // bigbat's memcpy
REX_FUNC(FakeAlloc) {
  const u32 next = REX_LOAD_U32(kHeapPtr), size = ctx.r3.u32;
  std::memset(base + next, 0xCD, size);  // a heap does not zero
  REX_STORE_U32(kHeapPtr, next + ((size + 15) & ~15u));
  REX_STORE_U32(kHeapPtr + 4, size);
  ctx.r3.u64 = next;
}
REX_FUNC(FakeFree) { REX_STORE_U32(kHeapPtr + 8, ctx.r3.u32); }
REX_FUNC(FakeVirtual) {
  if (g_slot == 352 / 4) {  // the base class's s88: pending byte
    REX_STORE_U8(ctx.r3.u32 + 17417, ctx.r4.u8);
    if (ctx.r4.u8) ++g_sends;
    return;
  }
  ctx.r3.u64 = 0;
  ctx.f1.f64 = 1.0;
}
}

namespace {

using Fn = void (*)(PPCContext&, u8*);

struct Mod {
  const char* name;
  u32 image, obj_size, buf, len, alloc_g, free_g;
  u32 list, flag, gate, tx, ty;
  u32 pack_k, unpack_k;
  std::vector<u32> fields;  // what the sender / decoder read besides the record (random small floats)
  std::vector<u32> states;  // the host branch's states (+17600) the branch test runs
  Fn gfac, pfac, gsend, psend, gs83, ps83, gdec, pdec;
  u32 Area() const { return std::max(32u, (len + 8 + 7) & ~7u); }
};

std::vector<Mod> Mods() {
  return {
      {"bigbat", 0x88A80000, 17740, 17664, 32, 0x88AB1564, 0x88AB1568, 17696, 17708, 17660, 17728, 17732,
       0x88A81D54, 0x88A81D50, {17560, 17612, 17632, 17636, 17648, 17652}, {0, 1, 2},
       gen_sub_88A913F0, sub_88A913F0, gen_sub_88A92200, sub_88A92200, gen_sub_88A92100, sub_88A92100,
       gen_sub_88A922B0, sub_88A922B0},
      {"medusa", 0x88B00000, 17760, 17664, 20, 0x88B31564, 0x88B31568, 17684, 17696, 0, 17712, 17716,
       0x88B01D34, 0x88B01D30, {17560, 17612, 17636, 17640, 17644, 17648}, {0, 1, 2},
       gen_sub_88B113F0, sub_88B113F0, gen_sub_88B11FD8, sub_88B11FD8, gen_sub_88B11EA8, sub_88B11EA8,
       gen_sub_88B12088, sub_88B12088},
      {"mummy", 0x88B80000, 17752, 17660, 20, 0x88BB13E4, 0x88BB13E8, 17680, 17692, 0, 17708, 17712,
       0x88B81D24, 0x88B81D20, {17560, 17612, 17624, 17652, 17672, 17676}, {0, 1, 2},
       gen_sub_88B913F8, sub_88B913F8, gen_sub_88B92218, sub_88B92218, gen_sub_88B920E8, sub_88B920E8,
       gen_sub_88B922F0, sub_88B922F0},
      {"nomi", 0x88880000, 17788, 17696, 20, 0x888B14A4, 0x888B14A8, 17716, 17728, 0, 17744, 17748,
       0x88881D20, 0x88881CE0, {17560, 17612, 17628, 17668, 17676, 17752}, {8, 9, 0},
       gen_sub_888913F0, sub_888913F0, gen_sub_888932F8, sub_888932F8, gen_sub_888931C8, sub_888931C8,
       gen_sub_888933D0, sub_888933D0},
      {"franc", 0x88A00000, 17748, 17660, 16, 0x88A313E4, 0x88A313E8, 17676, 17688, 0, 17704, 17708,
       0x88A01D14, 0x88A01D10, {17560, 17612, 17628, 17632, 17636, 17712}, {0, 1, 2},
       gen_sub_88A113F8, sub_88A113F8, gen_sub_88A12250, sub_88A12250, gen_sub_88A12110, sub_88A12110,
       gen_sub_88A12350, sub_88A12350},
  };
}

void WF(GuestMem& m, u32 a, float v) { m.W32(a, F2U(v)); }

GuestMem* NewMem(const Mod& md) {
  auto* m = new GuestMem;
  m->Map(0, 0x10000);  // reads through null pointers of the fake world land here (both runs alike)
  m->Map(md.image, 0x80000);
  for (u32 a = md.image; a < md.image + 0x10000; a += 4) WF(*m, a, 1.0f);  // every constant 1.0f, except:
  WF(*m, md.pack_k, 10.0f);   // the sender's pack factor
  WF(*m, md.unpack_k, 0.1f);  // the decoder's unpack factor (the port's NetPos::X/Y use 0.1f too)
  m->W32(md.alloc_g, kAlloc);
  m->W32(md.free_g, kFree);
  m->Map(kVtbl, 0x1000);
  for (u32 i = 0; i < 0x1000; i += 4) m->W32(kVtbl + i, kStub + i);
  m->Map(kHeapPtr, 0x4000);
  m->W32(kHeapPtr, kHeap);
  m->Map(kHeap, kHeapSize);
  m->Map(kObj, kObjMap);
  m->Map(kStack, kStackSize);
  return m;
}
GuestMem* Clone(const GuestMem& from) {
  auto* m = new GuestMem;
  m->CopyFrom(from);
  return m;
}

PPCContext Call(GuestMem& m, Fn f, u32 r3, u32 r4 = 0, u64 r5 = 0, u32 r6 = 0, u64 r4w = 0) {
  PPCContext c = NewContext(kStack + kStackSize - 0x1000);
  c.r3.u64 = r3;
  c.r4.u64 = r4w ? r4w : r4;
  c.r5.u64 = r5;
  c.r6.u64 = r6;
  c.f1.f64 = 1.0 / 60.0;
  f(c, m.base());
  return c;
}

// A built object (as the factory + ctor + net init leave it, plus the fields the tests vary).
void Object(GuestMem& m, const Mod& md, std::mt19937& rng, bool online, bool host) {
  std::uniform_real_distribution<float> small(0.0f, 100.0f);
  m.W32(kObj + 0, kVtbl);
  for (u32 f : md.fields) WF(m, kObj + f, small(rng));
  m.W32(kObj + 17600, rng() % 3);  // the host branch's state
  m.W8(kObj + 17418, online);
  m.W8(kObj + 17416, host);
  m.W8(kObj + 17419, online);
  m.W32(kObj + 17408, online ? kObj + md.buf : 0);  // the net init
  m.W32(kObj + 17412, online ? md.len : 0);
  m.W32(kObj + 17420, rng() & 0xFFFF);  // spawn number (u16 at +17420)
  if (md.gate) m.W8(kObj + md.gate, 1);
  m.W8(kObj + md.flag, 0);
  m.W32(kSentinel, kSentinel);  // empty std::list: head node, next = prev = itself, size 0
  m.W32(kSentinel + 4, kSentinel);
  m.W32(kObj + md.list + 4, kSentinel);
  m.W32(kObj + md.list + 8, 0);
}

void Pos(GuestMem& m, float x, float y) {
  WF(m, kObj + 164, x);
  WF(m, kObj + 168, y);
}

// What the stand-in would send: [+17408] for [+17412] & 0xFFFF bytes.
std::vector<u8> Message(const GuestMem& m) {
  const u32 p = m.R32(kObj + 17408), n = m.R32(kObj + 17412) & 0xFFFF;
  std::vector<u8> v(n);
  for (u32 i = 0; i < n; ++i) v[i] = m.R8(p + i);
  return v;
}
void PutPayload(GuestMem& m, const std::vector<u8>& v) {
  for (u32 i = 0; i < v.size(); ++i) m.W8(kPayload + i, v[i]);
}

// The object is the same in both memories, except [skip_a, skip_b) (the stand-in's pointer / length).
bool SameObject(const GuestMem& a, const GuestMem& b, const Mod& md, bool skip_ptr) {
  const u32 end = kObj + md.obj_size;
  u32 at = kObj;
  while (at < end) {
    const u32 d = GuestMem::FirstDiff(a, b, at, end - at);
    if (!d) return true;
    if (!(skip_ptr && d >= kObj + 17408 && d < kObj + 17416)) {
      std::printf("  object differs at +%u: %02X vs %02X\n", d - kObj, a.R8(d), b.R8(d));
      return false;
    }
    at = d + 1;
  }
  return true;
}

// ---- cases

void TestFactory(const Mod& md) {
  std::unique_ptr<GuestMem> a(NewMem(md));
  std::unique_ptr<GuestMem> b(Clone(*a));
  const PPCContext ca = Call(*a, md.gfac, kAlloc, kFree);
  const PPCContext cb = Call(*b, md.pfac, kAlloc, kFree);
  EXPECT(ca.r3.u32 == kHeap && cb.r3.u32 == kHeap, "%s factory: object %08X / %08X", md.name, ca.r3.u32,
         cb.r3.u32);
  EXPECT(a->R32(kHeapPtr + 4) == md.obj_size, "%s factory: stock size %u", md.name, a->R32(kHeapPtr + 4));
  EXPECT(b->R32(kHeapPtr + 4) == md.obj_size + md.Area(), "%s factory: port size %u", md.name, b->R32(kHeapPtr + 4));
  EXPECT(GuestMem::FirstDiff(*a, *b, kHeap, md.obj_size) == 0, "%s factory: object differs", md.name);
  EXPECT(a->R32(md.alloc_g) == b->R32(md.alloc_g) && a->R32(md.free_g) == b->R32(md.free_g), "%s factory: globals",
         md.name);
  bool zero = true;
  for (u32 i = 0; i < md.Area(); ++i) zero &= b->R8(kHeap + md.obj_size + i) == 0;
  EXPECT(zero, "%s factory: wide area not zeroed", md.name);
  // a failed allocation (null allocator) returns null in both
  std::unique_ptr<GuestMem> c(NewMem(md));
  EXPECT(Call(*c, md.pfac, 0, kFree).r3.u32 == 0, "%s factory: null allocator", md.name);
}

// The sender, called directly: stock bytes equal, the port's message = stock + NetPos(own).
int TestSender(const Mod& md, std::mt19937& rng, float x, float y, bool expect_stock_equal) {
  std::unique_ptr<GuestMem> a(NewMem(md));
  Object(*a, md, rng, true, true);
  Pos(*a, x, y);
  std::unique_ptr<GuestMem> b(Clone(*a));
  const u64 r4 = (u64(F2U(x * 0.5f)) << 32) | rng(), r5 = (u64(rng()) << 32) | rng();
  Call(*a, md.gsend, kObj, 0, r5, 0, r4);
  Call(*b, md.psend, kObj, 0, r5, 0, r4);
  const std::vector<u8> sa = Message(*a), sb = Message(*b);
  EXPECT(SameObject(*a, *b, md, true), "%s send (%g, %g): object", md.name, x, y);
  EXPECT(a->R8(kObj + 17417) == 1 && b->R8(kObj + 17417) == 1, "%s send: pending", md.name);
  EXPECT(sa.size() == md.len, "%s send: stock len %zu", md.name, sa.size());
  EXPECT(sb.size() == md.len + 8 && b->R32(kObj + 17408) == kObj + md.obj_size, "%s send: port len %zu", md.name,
         sb.size());
  if (sb.size() != md.len + 8 || sa.size() != md.len) return 0;
  EXPECT(std::memcmp(sa.data(), sb.data(), md.len) == 0, "%s send (%g, %g): stock bytes differ", md.name, x, y);
  const net::NetPos t = net::Load(sb.data() + md.len), want = net::NetPos::Encode(x, y);
  EXPECT(t == want, "%s send (%g, %g): tail %d,%d want %d,%d", md.name, x, y, t.x10, t.y10, want.x10, want.y10);
  (void)expect_stock_equal;
  return 1;
}

// One host send then one guest receive + decode, generated chain vs port chain.
//   mode 0: in range, stock message -> generated, port message -> port: whole object equal.
//   mode 1: in range, stock message -> both (the port's defensive path): whole object equal.
//   mode 2: wide: port chain; the target is the exact position.
int TestGuest(const Mod& md, std::mt19937& rng, float x, float y, int mode) {
  // host
  std::unique_ptr<GuestMem> h(NewMem(md));
  Object(*h, md, rng, true, true);
  Pos(*h, x, y);
  std::unique_ptr<GuestMem> hp(Clone(*h));
  const u64 r4 = (u64(rng()) << 32) | rng(), r5 = (u64(rng()) << 32) | rng();
  Call(*h, md.gsend, kObj, 0, r5, 0, r4);
  Call(*hp, md.psend, kObj, 0, r5, 0, r4);
  const std::vector<u8> stock = Message(*h), wide = Message(*hp);
  // guest
  std::unique_ptr<GuestMem> ga(NewMem(md));
  Object(*ga, md, rng, true, false);
  std::uniform_real_distribution<float> own(0.0f, 6000.0f);
  Pos(*ga, own(rng), own(rng));
  std::unique_ptr<GuestMem> gb(Clone(*ga));
  PutPayload(*ga, stock);
  PutPayload(*gb, mode == 1 ? stock : wide);
  Call(*ga, md.gs83, kObj, 1, kPayload, static_cast<u32>(stock.size()));
  Call(*gb, md.ps83, kObj, 1, kPayload, static_cast<u32>(mode == 1 ? stock.size() : wide.size()));
  EXPECT(ga->R32(kHeapPtr + 4) == 8 + md.len && gb->R32(kHeapPtr + 4) == 16 + md.len, "%s s83: node sizes %u / %u",
         md.name, ga->R32(kHeapPtr + 4), gb->R32(kHeapPtr + 4));
  EXPECT(ga->R32(kObj + md.list + 8) == 1 && gb->R32(kObj + md.list + 8) == 1, "%s s83: list size", md.name);
  Call(*ga, md.gdec, kObj);
  Call(*gb, md.pdec, kObj);
  EXPECT(gb->R32(kObj + md.list + 8) == 0 && gb->R32(kHeapPtr + 8) != 0, "%s decode: node not popped / freed", md.name);
  const float tx = U2F(gb->R32(kObj + md.tx)), ty = U2F(gb->R32(kObj + md.ty));
  if (mode == 2) {
    const net::NetPos want = net::NetPos::Encode(x, y);
    EXPECT(F2U(tx) == F2U(want.X()) && F2U(ty) == F2U(want.Y()), "%s wide (%g, %g): target (%.9g, %.9g) want (%.9g, %.9g)",
           md.name, x, y, tx, ty, want.X(), want.Y());
  } else {
    EXPECT(SameObject(*ga, *gb, md, false), "%s guest mode %d (%g, %g): object", md.name, mode, x, y);
    const float sx = U2F(ga->R32(kObj + md.tx)), sy = U2F(ga->R32(kObj + md.ty));
    EXPECT(F2U(sx) == F2U(tx) && F2U(sy) == F2U(ty), "%s guest (%g, %g): target", md.name, x, y);
    const net::NetPos want = net::NetPos::Encode(x, y);
    EXPECT(F2U(tx) == F2U(want.X()) && F2U(ty) == F2U(want.Y()), "%s guest (%g, %g): target is not the position",
           md.name, x, y);
  }
  return 1;
}

// The decoder's other branches: offline (never packs) and host (decides, sends): generated vs port on the same object.
int TestBranches(const Mod& md, std::mt19937& rng, int* sends) {
  int runs = 0;
  for (int online = 0; online <= 1; ++online)
    for (u32 state : md.states)
      for (u32 ret = 0; ret <= 1; ++ret) {
        std::unique_ptr<GuestMem> a(NewMem(md));
        Object(*a, md, rng, online, true);
        a->W32(kObj + 17600, state);
        std::uniform_real_distribution<float> p(-20000.0f, 20000.0f);
        Pos(*a, p(rng), p(rng));
        std::unique_ptr<GuestMem> b(Clone(*a));
        g_ret = ret;
        const int before = g_sends;
        Call(*a, md.gdec, kObj);
        const bool sent = g_sends != before;
        Call(*b, md.pdec, kObj);
        g_ret = 1;
        ++runs;
        if (!online) {
          EXPECT(GuestMem::FirstDiff(*a, *b, kObj, kObjMap) == 0 && GuestMem::FirstDiff(*a, *b, kHeap, 0x1000) == 0,
                 "%s offline state %u ret %u: memory differs", md.name, state, ret);
          continue;
        }
        EXPECT(SameObject(*a, *b, md, true), "%s host state %u ret %u: object", md.name, state, ret);
        if (!sent) continue;
        ++*sends;
        const std::vector<u8> sa = Message(*a), sb = Message(*b);
        EXPECT(sb.size() == md.len + 8 && std::memcmp(sa.data(), sb.data(), md.len) == 0,
               "%s host state %u: message", md.name, state);
        const net::NetPos want =
            net::NetPos::Encode(U2F(b->R32(kObj + 164)), U2F(b->R32(kObj + 168)));
        EXPECT(sb.size() == md.len + 8 && net::Load(sb.data() + md.len) == want, "%s host state %u: tail", md.name,
               state);
      }
  return runs;
}

}  // namespace

int main() {
  std::mt19937 rng(1213);
  gen_harness::g_resolve = [](u32 guest) -> PPCFunc* {
    if (guest == kAlloc) return FakeAlloc;
    if (guest == kFree) return FakeFree;
    if (guest >= kStub && guest < kStub + 0x1000) {
      g_slot = (guest - kStub) / 4;
      return FakeVirtual;
    }
    return nullptr;
  };
  int total = 0;
  for (const Mod& md : Mods()) {
    const int before = g_fail;
    int runs = 0, sends = 0;
    TestFactory(md);
    ++runs;
    std::uniform_real_distribution<float> in(0.0f, 6553.5f), past(6553.6f, 60000.0f), below(-60000.0f, -0.1f);
    const float edges[][2] = {{0, 0}, {6553.5f, 6553.5f}, {0.1f, 6553.4f}, {1234.56f, 0.05f}};
    for (auto& e : edges) {
      runs += TestSender(md, rng, e[0], e[1], true);
      for (int mode = 0; mode <= 1; ++mode) runs += TestGuest(md, rng, e[0], e[1], mode);
    }
    for (int i = 0; i < 200; ++i) {
      const float x = in(rng), y = in(rng);
      runs += TestSender(md, rng, x, y, true);
      runs += TestGuest(md, rng, x, y, i & 1);
    }
    const float wide[][2] = {{6553.6f, 100.0f}, {100.0f, 6553.6f}, {65535.9f, 70000.0f}, {-0.1f, -6553.6f},
                             {-12345.6f, 23456.7f}, {300000.5f, -300000.5f}};
    for (auto& w : wide) {
      runs += TestSender(md, rng, w[0], w[1], false);
      runs += TestGuest(md, rng, w[0], w[1], 2);
    }
    for (int i = 0; i < 100; ++i) {
      runs += TestGuest(md, rng, past(rng), below(rng), 2);
      runs += TestGuest(md, rng, below(rng), past(rng), 2);
    }
    runs += TestBranches(md, rng, &sends);
    EXPECT(sends > 0, "%s: the decoder's host branch never reached the sender", md.name);
    std::printf("%-8s %s (%d runs, %d host sends through the decoder)\n", md.name, g_fail == before ? "ok" : "FAILED",
                runs, sends);
    total += runs;
  }
  if (g_fail) {
    std::printf("test_dlcnet_hop5: %d FAILED\n", g_fail);
    return 1;
  }
  std::printf("test_dlcnet_hop5: ok (%d runs)\n", total);
  return 0;
}
