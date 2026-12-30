// openhod: the type-10 boss message ports (src/hod/net/ports_type10.cpp, OPENHOD_NETPOS_DESIGN.md §1.2, §1.5)
// against copies of the generated originals (gen/netpos_type10.inc).
//
// For every message kind that carries a position (asyu 0; brau 1; fafni 1, 6; last 1; puppet 2 short and long, 5,
// 10, 7; death 1, 2, 4) the sender runs on a fake sender object, the captured message is handed to the receiver on
// a fake receiver object, and the deferred decoder (asyu, brau, last) runs after it:
// - stock equivalence: generated sender -> generated receiver (+decoder) and port sender -> port receiver
//   (+decoder), each on its own copy of the same memory, leave the same bytes in both objects (the port's in-place
//   tail bytes in the puppet / death send buffer excepted) for positions in the stock range [0, 6553.5]; the port's
//   message is the stock message plus 8 bytes per position, and the stock bytes are identical.
// - stock message to a port receiver (the defensive path): generated sender -> port receiver gives the generated
//   result too.
// - wide: positions past 6553.6 px in x and y, and negative, arrive exactly (NetPos::Encode(v).X() / Y()).
//
// The game functions the copies call are fakes: the send captures the message; host / guest, time, the random
// number, the member ids and the handle are fixed values; locks and the other callees do nothing.
#include "gen_harness.h"

#include <functional>
#include <random>
#include <string>

#include <rex/ppc/vmx.h>

#include "../net/mailbox.h"
#include "../net/netpos.h"

using gen_harness::GuestMem;
using gen_harness::NewContext;
namespace net = hod::net;

#define FAKES(X)                                                                                                       \
  X(sub_82224210) X(sub_82228D38) X(sub_822328E8) X(sub_82246DF0) X(sub_82247990) X(sub_8224E4E8) X(sub_8225AFA0)     \
  X(sub_8225CEC0) X(sub_82261E40) X(sub_82266A00) X(sub_82268290) X(sub_8229A6A8) X(sub_8229A9F8) X(sub_8229CE08)     \
  X(sub_8229FDB0) X(sub_822B9C70) X(sub_822BBB88) X(sub_822BBF78) X(sub_822BC260) X(sub_822BD550) X(sub_822BD7C8)     \
  X(sub_822BD880) X(sub_822BE200) X(sub_822BE840) X(sub_822BEBB0) X(sub_822BF498) X(sub_822C01F8) X(sub_822C0AA8)     \
  X(sub_822C0F58) X(sub_822C1718) X(sub_822C1D60) X(sub_822C25E0) X(sub_822C4F28) X(sub_822C57D8) X(sub_822C6498)     \
  X(sub_822C6888) X(sub_82340028) X(sub_82599F08) X(sub_825C07C8) X(sub_825C1CC0) X(sub_825FC4B0)
#define OTHER_CALLEES(X)                                                                                               \
  X(sub_823C70A8) X(sub_8243F648) X(sub_8243F6D0) X(sub_82440E68) X(sub_82440EC0) X(sub_82440F20) X(sub_82441518)     \
  X(sub_82441B00) X(sub_82441F48) X(sub_8245CCE8) X(sub_825C08C8) X(sub_825C09A8) X(rexshim_memcpy)                  \
  X(__imp__RtlEnterCriticalSection) X(__imp__RtlLeaveCriticalSection) X(__savegprlr_21) X(__savegprlr_23)            \
  X(__savegprlr_24) X(__savegprlr_25) X(__savegprlr_26) X(__savegprlr_27) X(__savegprlr_28) X(__savegprlr_29)        \
  X(__restgprlr_21) X(__restgprlr_23) X(__restgprlr_24) X(__restgprlr_25) X(__restgprlr_26) X(__restgprlr_27)        \
  X(__restgprlr_28) X(__restgprlr_29) X(__savefpr_28) X(__restfpr_28)
#define PORTS(X)                                                                                                       \
  X(sub_82261D20) X(sub_82261A80) X(sub_82260908) X(sub_82269360) X(sub_822707E0) X(sub_82270958) X(sub_82290B58)     \
  X(sub_82290F48) X(sub_8229C698) X(sub_8229E548) X(sub_822AAD78) X(sub_822AAA68) X(sub_822B8218) X(sub_822B82E8)     \
  X(sub_822AF140) X(sub_822AEEA8) X(sub_822B8958) X(sub_822BC028) X(sub_822BA9A0) X(sub_822BB2A8) X(sub_822C5AC8)
#define DECL(f) REX_FUNC(f);
extern "C" {
FAKES(DECL)
OTHER_CALLEES(DECL)
PORTS(DECL)
}

#include "gen/netpos_type10.inc"

namespace {

// ---- memory map
constexpr u32 kImage = 0x82000000, kImageSize = 0xA00000;
constexpr u32 kPtrPage = 0x50000000;  // every word -> kObjPage
constexpr u32 kObjPage = 0x50001000;  // every word -> kVtbl (a fake object: its vtable)
constexpr u32 kVtbl = 0x50002000;     // every word -> kStub
constexpr u32 kStub = 0x8F000000;     // a fake function address (FakeVirtual, through gen_harness::g_resolve)
constexpr u32 kHandle = 0x4321;       // what every fake virtual returns (the vt+16 handle)
constexpr u32 kEntTable = 0x50010000, kEntBase = 0x50011000, kEntity = 0x50012000;  // puppet kind 5's entity
constexpr u32 kDamage = 0x50020000;   // puppet kind 7's damage record
constexpr u32 kS = 0x40000000, kR = 0x40100000, kObjSize = 0x11000;
constexpr u32 kPayload = 0x40200000;
constexpr u32 kStack = 0x70000000, kStackSize = 0x10000;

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

// ---- fake state
bool g_host = true;
float g_hit_x = 0, g_hit_y = 0;
struct Sent {
  u32 type, len;
  std::vector<u8> bytes;
};
std::vector<Sent> g_sent;

PPCRegister& Gpr(PPCContext& c, int k) {
  switch (k) {
    case 21: return c.r21;
    case 22: return c.r22;
    case 23: return c.r23;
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
// The game's __savegprlr_N / __restgprlr_N: rN..r31 at r1 - 8*(32-k) - 8, the link word at r1 - 8.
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
#define NOOP(f) \
  REX_FUNC(f) { ctx.r3.u64 = 0; }
FAKES(NOOP)
#define SAVE(n) \
  REX_FUNC(__savegprlr_##n) { SaveGpr(ctx, base, n); } \
  REX_FUNC(__restgprlr_##n) { RestGpr(ctx, base, n); }
SAVE(21) SAVE(23) SAVE(24) SAVE(25) SAVE(26) SAVE(27) SAVE(28) SAVE(29)
REX_FUNC(__savefpr_28) {
  REX_STORE_U64(ctx.r12.u32 - 32, ctx.f28.u64);
  REX_STORE_U64(ctx.r12.u32 - 24, ctx.f29.u64);
  REX_STORE_U64(ctx.r12.u32 - 16, ctx.f30.u64);
  REX_STORE_U64(ctx.r12.u32 - 8, ctx.f31.u64);
}
REX_FUNC(__restfpr_28) {
  ctx.f28.u64 = REX_LOAD_U64(ctx.r12.u32 - 32);
  ctx.f29.u64 = REX_LOAD_U64(ctx.r12.u32 - 24);
  ctx.f30.u64 = REX_LOAD_U64(ctx.r12.u32 - 16);
  ctx.f31.u64 = REX_LOAD_U64(ctx.r12.u32 - 8);
}
REX_FUNC(__imp__RtlEnterCriticalSection) {}
REX_FUNC(__imp__RtlLeaveCriticalSection) {}
REX_FUNC(rexshim_memcpy) { std::memmove(base + ctx.r3.u32, base + ctx.r4.u32, ctx.r5.u32); }
REX_FUNC(sub_82440F20) { ctx.f1.f64 = 12.5; }                // the session clock
REX_FUNC(sub_82440E68) { ctx.r3.u64 = (ctx.r3.u32 + 1) & 0xFF; }  // member slot -> wire id
REX_FUNC(sub_82440EC0) { ctx.r3.u64 = (ctx.r3.u32 + 2) & 0xFF; }  // wire id -> member slot
REX_FUNC(sub_8243F6D0) { ctx.r3.u64 = 1; }                   // online
REX_FUNC(sub_82441B00) { ctx.r3.u64 = g_host ? 1 : 0; }
REX_FUNC(sub_82441F48) { ctx.r3.u64 = g_host ? 1 : 0; }
REX_FUNC(sub_8245CCE8) { ctx.r3.u64 = 0x77; }                // rand
REX_FUNC(sub_825C08C8) { ctx.r3.u64 = 7; }
REX_FUNC(sub_825C09A8) { ctx.r3.u64 = kPtrPage; }            // -> object -> vtable -> vt+16 gives the handle
REX_FUNC(sub_823C70A8) {                                      // the damage record's hit point, to r3
  REX_STORE_U32(ctx.r3.u32, F2U(g_hit_x));
  REX_STORE_U32(ctx.r3.u32 + 4, F2U(g_hit_y));
}
REX_FUNC(sub_8243F648) {  // the packer (bit-exact with the generated sub_8243F648: test_netpos)
  REX_STORE_U32(ctx.r3.u32, net::Pack16(U2F(REX_LOAD_U32(ctx.r4.u32)), U2F(REX_LOAD_U32(ctx.r4.u32 + 4))));
}
REX_FUNC(sub_82441518) {
  Sent s{ctx.r3.u32, ctx.r5.u32, {}};
  s.bytes.assign(base + ctx.r4.u32, base + ctx.r4.u32 + ctx.r5.u32);
  g_sent.push_back(std::move(s));
  ctx.r3.u64 = 1;
}
REX_FUNC(FakeVirtual) { ctx.r3.u64 = kHandle; }  // every virtual of the fake world (vt+16 gives the handle)
}

namespace {

using Fn = void (*)(PPCContext&, u8*);

struct In {
  float ox, oy, px, py;  // own position (+88/+92), the second point (AI point, target, hit point)
};

void WF(GuestMem& m, u32 a, float v) { m.W32(a, F2U(v)); }

// What every object looks like before a case sets its own fields: a vtable, the +4 pointer, death's pointer table.
void BaseObject(GuestMem& m, u32 o) {
  m.W32(o + 0, kVtbl);
  m.W32(o + 4, kObjPage);
  m.W32(o + 264, kPtrPage);
  m.W32(o + 44, 3);
}

GuestMem* NewMem() {
  auto* m = new GuestMem;
  m->Map(0, 0x10000);  // reads through null pointers of the fake world land here (both runs alike)
  m->Map(kImage, kImageSize);
  WF(*m, 0x821037D8, 0.1f);   // the receivers' 0.1f (the port uses hod::net::kFromTenths: they must agree)
  WF(*m, 0x820F4E74, 60.0f);  // the time scale
  m->Map(kPtrPage, 0x30000);
  for (u32 i = 0; i < 0x1000; i += 4) {
    m->W32(kPtrPage + i, kObjPage);
    m->W32(kObjPage + i, kVtbl);
    m->W32(kVtbl + i, kStub);
  }
  // puppet kind 5: the entity handle table (global at 0x8291D9F0 -> [+172] -> entries of 16 bytes)
  m->W32(0x8291D9F0, kEntTable);
  m->W32(kEntTable + 172, kEntBase);
  m->W32(kEntBase + 0x10, 1);
  m->W32(kEntBase + 0x14, kEntity);
  m->W32(kEntity + 8, 1);
  m->W32(kEntity + 140, 0xCAFEBABE);
  m->Map(kS, kObjSize);
  m->Map(kR, kObjSize);
  m->Map(kPayload, 0x1000);
  m->Map(kStack, kStackSize);
  BaseObject(*m, kS);
  BaseObject(*m, kR);
  return m;
}

struct Check {
  u32 off;  // receiver object offset of x (y at +4)
  int which;  // 0 own, 1 point
};

struct Case {
  std::string name;
  Fn gen_send, port_send, gen_recv, port_recv, gen_dec, port_dec;
  u32 stock_len, n;              // the stock message length and its positions
  u32 inplace;                   // sender offset of the in-place send buffer (0: sent from a stack copy)
  std::function<void(GuestMem&, const In&)> setup;
  std::function<void(PPCContext&)> send_args;  // r3 = kS is set
  std::vector<Check> checks;
  std::vector<int> tail_src;     // per tail entry: 0 own, 1 point (what the sender packed)
  bool send_as_host = true;      // puppet kind 7 is a guest's message
};

struct Result {
  GuestMem* m = nullptr;
  Sent msg;
  bool sent = false;
};

// One run: the sender on kS (as host), its last message to the receiver on kR (as guest), then the decoder.
Result Run(const Case& c, const In& in, bool port_send, bool port_recv) {
  Result r;
  r.m = NewMem();
  GuestMem& m = *r.m;
  u8* const base = m.base();
  net::GameMailbox().Clear();
  c.setup(m, in);
  g_hit_x = in.px;
  g_hit_y = in.py;
  g_sent.clear();
  g_host = c.send_as_host;
  {
    PPCContext ctx = NewContext(kStack + kStackSize - 0x100);
    ctx.r3.u64 = kS;
    c.send_args(ctx);
    (port_send ? c.port_send : c.gen_send)(ctx, base);
  }
  if (g_sent.empty()) return r;
  r.sent = true;
  r.msg = g_sent.back();
  std::memcpy(base + kPayload, r.msg.bytes.data(), r.msg.len);
  g_host = false;
  {
    PPCContext ctx = NewContext(kStack + kStackSize - 0x100);
    ctx.r3.u64 = 1;
    ctx.r4.u64 = kPayload;
    ctx.r5.u64 = r.msg.len;
    ctx.r6.u64 = kR;
    (port_recv ? c.port_recv : c.gen_recv)(ctx, base);
  }
  if (c.gen_dec) {
    PPCContext ctx = NewContext(kStack + kStackSize - 0x100);
    ctx.r3.u64 = kR;
    (port_recv ? c.port_dec : c.gen_dec)(ctx, base);
  }
  return r;
}

bool SameObjects(const Case& c, const Result& a, const Result& b, const char* what, const In& in) {
  bool ok = true;
  const u32 dr = GuestMem::FirstDiff(*a.m, *b.m, kR, kObjSize);
  EXPECT(dr == 0, "%s %s: receiver differs at +%u (in %g,%g %g,%g)", c.name.c_str(), what, dr - kR, in.ox, in.oy,
         in.px, in.py);
  ok &= dr == 0;
  // the sender: all of it, except the in-place tail bytes after the stock message
  const u32 tail_lo = c.inplace ? kS + c.inplace + c.stock_len : kS + kObjSize;
  const u32 tail_hi = c.inplace ? tail_lo + 8 * c.n : kS + kObjSize;
  u32 ds = GuestMem::FirstDiff(*a.m, *b.m, kS, tail_lo - kS);
  if (ds == 0 && tail_hi < kS + kObjSize) ds = GuestMem::FirstDiff(*a.m, *b.m, tail_hi, kS + kObjSize - tail_hi);
  EXPECT(ds == 0, "%s %s: sender differs at +%u", c.name.c_str(), what, ds - kS);
  ok &= ds == 0;
  return ok;
}

float Src(const In& in, int which, bool y) { return which == 0 ? (y ? in.oy : in.ox) : (y ? in.py : in.px); }

int RunCase(const Case& c, std::mt19937& rng) {
  int runs = 0;
  std::uniform_real_distribution<float> stock(0.0f, 6553.5f);
  // ---- stock range: generated == port (and a stock message to the port receiver == generated)
  for (int i = 0; i < 40; ++i) {
    In in{stock(rng), stock(rng), stock(rng), stock(rng)};
    if (i == 0) in = {0.0f, 0.0f, 6553.5f, 6553.5f};
    if (i == 1) in = {6553.5f, 0.05f, 0.1f, 1234.56f};
    Result g = Run(c, in, false, false), p = Run(c, in, true, true), d = Run(c, in, false, true);
    EXPECT(g.sent && p.sent && d.sent, "%s: no message", c.name.c_str());
    if (g.sent && p.sent) {
      EXPECT(g.msg.type == 10 && p.msg.type == 10, "%s: type %u / %u", c.name.c_str(), g.msg.type, p.msg.type);
      EXPECT(g.msg.len == c.stock_len, "%s: stock len %u", c.name.c_str(), g.msg.len);
      EXPECT(p.msg.len == c.stock_len + 8 * c.n, "%s: port len %u", c.name.c_str(), p.msg.len);
      EXPECT(p.msg.len >= g.msg.len && std::memcmp(g.msg.bytes.data(), p.msg.bytes.data(), g.msg.len) == 0,
             "%s: the port's stock bytes differ", c.name.c_str());
      SameObjects(c, g, p, "gen/port", in);
      if (d.sent) {
        const u32 dr = GuestMem::FirstDiff(*g.m, *d.m, kR, kObjSize);
        EXPECT(dr == 0, "%s stock msg -> port receiver: differs at +%u", c.name.c_str(), dr - kR);
      }
    }
    delete g.m;
    delete p.m;
    delete d.m;
    ++runs;
  }
  // ---- wide: past 6553.6 and negative arrive exactly
  std::vector<In> wide = {{7000.3f, 6600.1f, 6553.6f, 9000.0f},
                          {-120.5f, 9000.0f, 20000.7f, -3.2f},
                          {65536.0f, -6553.6f, -1.0f, -1.0f},
                          {123456.7f, 98765.4f, 6553.7f, 0.0f}};
  std::uniform_real_distribution<float> wd(-40000.0f, 40000.0f);
  for (int i = 0; i < 20; ++i) wide.push_back({wd(rng), wd(rng), wd(rng), wd(rng)});
  for (const In& in : wide) {
    Result p = Run(c, in, true, true);
    EXPECT(p.sent, "%s wide: no message", c.name.c_str());
    if (p.sent && p.msg.len == c.stock_len + 8 * c.n) {
      for (u32 k = 0; k < c.n; ++k) {
        const net::NetPos t = net::Load(p.msg.bytes.data() + c.stock_len + 8 * k);
        const int w = c.tail_src[k];
        const net::NetPos want = net::NetPos::Encode(Src(in, w, false), Src(in, w, true));
        EXPECT(t == want, "%s wide: tail %u = %d,%d, want %d,%d", c.name.c_str(), k, t.x10, t.y10, want.x10, want.y10);
      }
      for (const Check& ck : c.checks) {
        const net::NetPos want = net::NetPos::Encode(Src(in, ck.which, false), Src(in, ck.which, true));
        const float x = U2F(p.m->R32(kR + ck.off)), y = U2F(p.m->R32(kR + ck.off + 4));
        EXPECT(F2U(x) == F2U(want.X()) && F2U(y) == F2U(want.Y()), "%s wide: +%u = %g,%g, want %g,%g (in %g,%g)",
               c.name.c_str(), ck.off, x, y, want.X(), want.Y(), Src(in, ck.which, false), Src(in, ck.which, true));
      }
    } else {
      EXPECT(false, "%s wide: len %u", c.name.c_str(), p.msg.len);
    }
    delete p.m;
    ++runs;
  }
  return runs;
}

void Own(GuestMem& m, const In& in) {
  WF(m, kS + 88, in.ox);
  WF(m, kS + 92, in.oy);
}
void PuppetBuffers(GuestMem& m) {
  m.W32(kS + 64548, kS + 64246);
  m.W32(kR + 64548, kR + 64246);
  m.W32(kR + 64552, kR + 64504);
}
void DeathBuffers(GuestMem& m) {
  for (u32 o : {kS, kR}) {
    m.W32(o + 64560, o + 64300);
    m.W32(o + 64596, o + 64564);
  }
}

#define G(f) gen_##f
#define BOTH(f) G(f), f

std::vector<Case> Cases() {
  std::vector<Case> v;
  // asyu kind 0: sender 82261D20, receive 82261A80, decoder 82260908 (snaps the receiver to +88/+92)
  v.push_back({"asyu 0", BOTH(sub_82261D20), BOTH(sub_82261A80), BOTH(sub_82260908), 16, 1, 0,
               [](GuestMem& m, const In& in) {
                 Own(m, in);
                 m.W32(kR + 62496, 0x822626C8);  // a state the decoder takes the record in
               },
               [](PPCContext& c) { c.r4.u64 = 3; c.r5.u64 = 1; c.r6.u64 = 0; },
               {{88, 0}}, {0}});
  // brau kind 1: own + AI point
  v.push_back({"brau 1", BOTH(sub_82269360), BOTH(sub_822707E0), BOTH(sub_82270958), 32, 2, 0,
               [](GuestMem& m, const In& in) {
                 Own(m, in);
                 WF(m, kS + 62764, in.px);
                 WF(m, kS + 62768, in.py);
                 m.W32(kS + 62380, 0xFFFFFFFF);
               },
               [](PPCContext& c) { c.r4.u64 = 5; c.r6.u64 = 0; c.f1.f64 = 0.0; },
               {{62816, 0}, {62764, 1}}, {0, 1}});
  // fafni kind 1 (82290B58) and kind 6 (82290F48): handler 8229C698 decodes to 65892/65896
  v.push_back({"fafni 1", BOTH(sub_82290B58), BOTH(sub_8229C698), nullptr, nullptr, 24, 1, 0,
               [](GuestMem& m, const In& in) {
                 Own(m, in);
                 m.W32(kS + 62376, 0xFFFFFFFF);
                 m.W32(kS + 62488, kObjPage);
               },
               [](PPCContext& c) { c.r4.u64 = 4; c.r6.u64 = 0; c.f1.f64 = 0.0; },
               {{65892, 0}}, {0}});
  v.push_back({"fafni 6", BOTH(sub_82290F48), BOTH(sub_8229C698), nullptr, nullptr, 24, 1, 0,
               [](GuestMem& m, const In& in) {
                 Own(m, in);
                 m.W8(kS + 62401, 1);
                 m.W32(kS + 62372, 1);  // (skips the nested kind 1 send)
               },
               [](PPCContext& c) { (void)c; },
               {{65892, 0}}, {0}});
  // last kind 1: own (dropped by the receive, as stock) + point -> 62484/62488; 62492/62496 stay 0 (stock)
  v.push_back({"last 1", BOTH(sub_8229E548), BOTH(sub_822AAD78), BOTH(sub_822AAA68), 44, 2, 0,
               [](GuestMem& m, const In& in) {
                 Own(m, in);
                 WF(m, kS + 62484, in.px);
                 WF(m, kS + 62488, in.py);
                 m.W32(kS + 62688, 0xFFFFFFFF);
               },
               [](PPCContext& c) { c.r4.u64 = 6; c.r5.u64 = 0; },
               {{62484, 1}}, {0, 1}});
  // puppet kind 2, short (one point) and long (two)
  v.push_back({"puppet 2 short", BOTH(sub_822B8218), BOTH(sub_822B8958), nullptr, nullptr, 9, 1, 64246,
               [](GuestMem& m, const In& in) {
                 Own(m, in);
                 PuppetBuffers(m);
               },
               [](PPCContext& c) { c.r4.u64 = 0; },
               {{64624, 0}}, {0}});
  v.push_back({"puppet 2 long", BOTH(sub_822B8218), BOTH(sub_822B8958), nullptr, nullptr, 14, 2, 64246,
               [](GuestMem& m, const In& in) {
                 Own(m, in);
                 PuppetBuffers(m);
                 m.W32(kS + 63124, 2);
               },
               [](PPCContext& c) { c.r4.u64 = 1; },
               {{64624, 0}, {64636, 0}}, {0, 0}});
  v.push_back({"puppet 5", BOTH(sub_822B82E8), BOTH(sub_822B8958), nullptr, nullptr, 13, 1, 64246,
               [](GuestMem& m, const In& in) {
                 PuppetBuffers(m);
                 m.W32(kS + 63228, 1);  // the entity handle
                 WF(m, kS + 63232, in.px);
                 WF(m, kS + 63236, in.py);
               },
               [](PPCContext& c) { (void)c; },
               {{64800, 1}}, {1}});
  v.push_back({"puppet 10", BOTH(sub_822AF140), BOTH(sub_822B8958), nullptr, nullptr, 13, 1, 64246,
               [](GuestMem& m, const In& in) {
                 Own(m, in);
                 PuppetBuffers(m);
               },
               [](PPCContext& c) { c.r4.u64 = 0; c.r5.u64 = 0; },
               {{64924, 0}}, {0}});
  // puppet kind 7 (a guest's hit): the receive ignores the hit point (stock); the wire carries it
  v.push_back({"puppet 7", BOTH(sub_822AEEA8), BOTH(sub_822B8958), nullptr, nullptr, 13, 1, 64246,
               [](GuestMem& m, const In& in) {
                 Own(m, in);
                 PuppetBuffers(m);
                 m.W8(kS + 63076, 1);
                 m.W32(kS + 63168, 0x55);
                 m.W32(kDamage + 0, kDamage + 0x100);  // the record's attacker block
                 m.W32(kDamage + 4, kDamage + 0x200);
                 m.W32(kDamage + 0x200, 0x55);
                 m.W32(kDamage + 0x100 + 16, 0x77);   // == rand: the send branch
               },
               [](PPCContext& c) { c.r4.u64 = 1; c.r5.u64 = kDamage; },
               {}, {1}, false});
  // death kind 1 (822BC028, action 1), kind 2 (822BA9A0), kind 4 (822BB2A8): receive 822C5AC8 -> rs+24/+28
  v.push_back({"death 1", BOTH(sub_822BC028), BOTH(sub_822C5AC8), nullptr, nullptr, 15, 1, 64300,
               [](GuestMem& m, const In& in) {
                 Own(m, in);
                 DeathBuffers(m);
               },
               [](PPCContext& c) { c.r4.u64 = 1; c.f1.f64 = 0.0; },
               {{64588, 0}}, {0}});
  v.push_back({"death 2", BOTH(sub_822BA9A0), BOTH(sub_822C5AC8), nullptr, nullptr, 10, 1, 64300,
               [](GuestMem& m, const In& in) {
                 Own(m, in);
                 DeathBuffers(m);
                 m.W8(kS + 62376, 1);
                 WF(m, kS + 62384, -5.0f);
               },
               [](PPCContext& c) { c.f1.f64 = 0.0; },
               {{64588, 0}}, {0}});
  v.push_back({"death 4", BOTH(sub_822BB2A8), BOTH(sub_822C5AC8), nullptr, nullptr, 13, 1, 64300,
               [](GuestMem& m, const In& in) {
                 Own(m, in);
                 DeathBuffers(m);
               },
               [](PPCContext& c) { (void)c; },
               {{64588, 0}}, {0}});
  return v;
}

}  // namespace

int main() {
  std::mt19937 rng(1013);
  gen_harness::g_resolve = [](u32 guest) -> PPCFunc* { return guest == kStub ? FakeVirtual : nullptr; };
  int runs = 0;
  for (const Case& c : Cases()) {
    const int before = g_fail;
    const int n = RunCase(c, rng);
    runs += n;
    std::printf("%-16s %s (%d runs)\n", c.name.c_str(), g_fail == before ? "ok" : "FAILED", n);
  }
  if (g_fail) {
    std::printf("test_netpos_type10: %d FAILED\n", g_fail);
    return 1;
  }
  std::printf("test_netpos_type10: ok (%d runs)\n", runs);
  return 0;
}
