// openhod: the wide player record and position history (src/hod/net/ports_player.cpp, history.cpp;
// OPENHOD_NETPOS_DESIGN.md §1.2, §1.6) against copies of the generated originals (gen/netpos_player.inc).
//
// Two fake guest memories are set up the same way, with the game's own trail object built by the generated
// sub_8243F528 and the generated deque code. Memory A runs the generated sender -> generated receiver, memory B the
// ported pair; each sends records of every kind (0-7, 6 sent as 0) with history samples in between (the guest block
// of sub_82479998 around the packer, with the generated packer on A and HodNetHistory_SampleLocal on B) and receives
// them as a remote member.
//
// - stock equivalence (positions in the stock range): the port's wire, narrowed back to 16-bit words, is byte for
//   byte the generated wire; the receiver side is identical: the records queued on the player (824638F8), the floats
//   handed to 82441280 (the slots' echo entries), the 82440E68/82224158 calls, the remote and local history (the
//   rings against the guest deques) and sub_82440B70's results for the local player, a remote member and an unknown
//   one at many times;
// - wide: positions past 6553.6 px and negative arrive exactly (to the 0.1 step) in every pair, the magnet's (-1, -1)
//   as exactly -1.0f, the history trail and reads too;
// - the trail cap: never more samples than the ring holds (stock announced [G+96] even past 60), and a PASH with 31
//   entries plus a full ring stays within the record limit;
// - HodNetHistory_SampleLocal writes the generated packer's word and pushes the wide sample; the reset empties the
//   rings; the rings belong to one G.
#include "gen_harness.h"

#include <climits>
#include <cmath>
#include <memory>
#include <random>

#include <rex/ppc/vmx.h>

#include "../chars/current.h"
#include "../chars/notinstalled.h"
#include "../net/history.h"
#include "../net/netpos.h"
#include "../net/records_ids.h"
#include "../net/records_wide.h"
#include "../quitstage/quitstage.h"

using gen_harness::GuestMem;
namespace net = hod::net;
namespace quitstage = hod::quitstage;

// ---- the generated originals and the game functions they call
#define GEN_DECL(name) GEN_FUNC(name);
GEN_DECL(sub_8243F648)
GEN_DECL(sub_8243F738)
GEN_DECL(sub_82440108)
GEN_DECL(sub_82441038)
GEN_DECL(sub_82441158)
GEN_DECL(sub_82440B70)
GEN_DECL(sub_82440F78)
GEN_DECL(sub_82441280)
GEN_DECL(sub_82393C08)
GEN_DECL(sub_82393CD0)
GEN_DECL(sub_82371960)
GEN_DECL(sub_82441470)
GEN_DECL(sub_8238AFB8)
GEN_DECL(sub_82757470)
GEN_DECL(sub_8243F528)
GEN_DECL(sub_8243F488)
GEN_DECL(sub_8237F898)

#define FAKE(name) extern "C" REX_FUNC(name)
FAKE(__savegprlr_20);
FAKE(__savegprlr_23);
FAKE(__savegprlr_24);
FAKE(__savegprlr_26);
FAKE(__savegprlr_27);
FAKE(__savegprlr_28);
FAKE(__restgprlr_20);
FAKE(__restgprlr_23);
FAKE(__restgprlr_24);
FAKE(__restgprlr_26);
FAKE(__restgprlr_27);
FAKE(__restgprlr_28);
FAKE(__savefpr_27);
FAKE(__restfpr_27);
FAKE(__imp__RtlEnterCriticalSection);
FAKE(__imp__RtlLeaveCriticalSection);
FAKE(rexshim_memcpy);
FAKE(sub_822232D8);
FAKE(sub_82223348);
FAKE(sub_82223F00);
FAKE(sub_82223FF8);
FAKE(sub_822240F0);
FAKE(sub_82224158);
FAKE(sub_822269F0);
FAKE(sub_82226B70);
FAKE(sub_82227048);
FAKE(sub_82227110);
FAKE(sub_82371AF8);
FAKE(sub_8243F648);
FAKE(sub_82440E68);
FAKE(sub_82441B00);
FAKE(sub_82461ED8);
FAKE(sub_82461F50);
FAKE(sub_824638F8);
FAKE(sub_825FC4B0);
FAKE(sub_825FC588);
FAKE(sub_82755080);
// what the ports call that the generated copies provide
FAKE(sub_82441280);
FAKE(sub_82441470);
FAKE(sub_8238AFB8);
FAKE(sub_82757470);
FAKE(sub_82371960);
FAKE(sub_82393C08);
// the ports under test
FAKE(sub_8243F738);
FAKE(sub_82440108);
FAKE(sub_82441038);
FAKE(sub_82441158);
FAKE(sub_82440B70);
FAKE(sub_82440F78);

#include "gen/netpos_packer.inc"
#include "gen/netpos_player.inc"

namespace {

// ---- fake guest layout
constexpr u32 kConstBase = 0x820F0000, kConstSize = 0x00850000;  // 820F0000-82940000: every constant and pointer
constexpr u32 kOwnerPtr = 0x8291D95C;
constexpr u32 kHeapPtr = 0x828F57A4;
constexpr u32 kHeap = 0x40000000, kHeapSize = 0x02000000, kBlock = 0x100;
constexpr u32 kStack = 0x70000000, kStackSize = 0x10000;
constexpr u32 kData = 0x60000000, kDataSize = 0x00400000;
constexpr u32 kPlayer = 0x60000000;
constexpr u32 kMain = 0x60001000;
constexpr u32 kSizes = 0x60010000;     // u32 record size per type (sub_82461ED8)
constexpr u32 kImages = 0x60020000;    // the player's record per type, 0x400 each (sub_82461F50 from the player)
constexpr u32 kDefaults = 0x60030000;  // the receive's default record (sub_82461F50 defaults)
constexpr u32 kBuf = 0x60040000;       // the message buffer (+304 in the game)
constexpr u32 kOut = 0x60041000;       // sub_82440B70's out
constexpr u32 kXY = 0x60041100;        // the test's packer in/out
constexpr u32 kAllocNext = 0x60050000;
constexpr u32 kAllocSizes = 0x60060000;  // u32 per heap block: the size asked
constexpr u32 kLastRec = 0x600F0000;     // the last record queued on the player (its bytes)
constexpr u32 kLog = 0x60100000;         // u32 used, then {u32 tag, u32 n, n bytes}
constexpr u32 kOwnKey = 3, kMember = 5, kStranger = 9;
constexpr u32 kTagCheck = 1, kTagDesync = 2, kTagQueue = 3;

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
u32 R32(u8* b, u32 a) { return __builtin_bswap32(*reinterpret_cast<u32*>(b + a)); }
u64 R64(u8* b, u32 a) { return __builtin_bswap64(*reinterpret_cast<u64*>(b + a)); }
u32 R16(u8* b, u32 a) { return u32(b[a]) << 8 | b[a + 1]; }
void W32(u8* b, u32 a, u32 v) { *reinterpret_cast<u32*>(b + a) = __builtin_bswap32(v); }
void W64(u8* b, u32 a, u64 v) { *reinterpret_cast<u64*>(b + a) = __builtin_bswap64(v); }
void WF(u8* b, u32 a, float f) { W32(b, a, F2U(f)); }
float RF(u8* b, u32 a) { return U2F(R32(b, a)); }

void Log(u8* b, u32 tag, const u8* data, u32 n) {
  const u32 used = R32(b, kLog);
  W32(b, kLog + 4 + used, tag);
  W32(b, kLog + 8 + used, n);
  std::memcpy(b + kLog + 12 + used, data, n);
  W32(b, kLog, used + 8 + n);
}
void LogWords(u8* b, u32 tag, u32 w0, u32 w1) {
  u8 d[8];
  for (int i = 0; i < 4; ++i) d[i] = u8(w0 >> (24 - 8 * i)), d[4 + i] = u8(w1 >> (24 - 8 * i));
  Log(b, tag, d, 8);
}

int g_cs_depth = 0;

PPCRegister& Gpr(PPCContext& c, int n) { return (&c.r14)[n - 14]; }
PPCRegister& Fpr(PPCContext& c, int n) { return (&c.f0)[n]; }
void SaveGpr(PPCContext& c, u8* b, int first) {
  for (int r = first; r <= 31; ++r) W64(b, c.r1.u32 - 8 * (32 - r) - 8, Gpr(c, r).u64);
  W32(b, c.r1.u32 - 8, c.r12.u32);
}
void RestGpr(PPCContext& c, u8* b, int first) {
  for (int r = first; r <= 31; ++r) Gpr(c, r).u64 = R64(b, c.r1.u32 - 8 * (32 - r) - 8);
  c.lr = R32(b, c.r1.u32 - 8);
}

}  // namespace

// ---- the fakes (Xbox 360 ABI helpers, kernel, game functions)
#define SAVE_REST(N)                                                                 \
  extern "C" REX_FUNC(__savegprlr_##N) { SaveGpr(ctx, base, N); }                   \
  extern "C" REX_FUNC(__restgprlr_##N) { RestGpr(ctx, base, N); }
SAVE_REST(20)
SAVE_REST(23)
SAVE_REST(24)
SAVE_REST(26)
SAVE_REST(27)
SAVE_REST(28)
extern "C" REX_FUNC(__savefpr_27) {
  for (int f = 27; f <= 31; ++f) W64(base, ctx.r12.u32 - 8 * (32 - f), Fpr(ctx, f).u64);
}
extern "C" REX_FUNC(__restfpr_27) {
  for (int f = 27; f <= 31; ++f) Fpr(ctx, f).u64 = R64(base, ctx.r12.u32 - 8 * (32 - f));
}
extern "C" REX_FUNC(__imp__RtlEnterCriticalSection) { ++g_cs_depth; }
extern "C" REX_FUNC(__imp__RtlLeaveCriticalSection) { --g_cs_depth; }
extern "C" REX_FUNC(rexshim_memcpy) { std::memmove(base + ctx.r3.u32, base + ctx.r4.u32, ctx.r5.u32); }
extern "C" REX_FUNC(sub_82755080) {  // memcpy_s(dst, dst size, src, count)
  std::memmove(base + ctx.r3.u32, base + ctx.r5.u32, ctx.r6.u32);
  ctx.r3.u64 = 0;
}
extern "C" REX_FUNC(sub_822232D8) { base[ctx.r3.u32 + 28] = 1; }  // critical section init: enabled
extern "C" REX_FUNC(sub_82223348) { ctx.r3.u64 = kMain; }
extern "C" REX_FUNC(sub_82223F00) { ctx.r3.u64 = 0x1000; }
extern "C" REX_FUNC(sub_82223FF8) { ctx.r3.u64 = 0x20020; }
extern "C" REX_FUNC(sub_822240F0) { ctx.r3.u64 = 0xFFFFFF00u; }
static u32 g_score_member = 0, g_score = 0;
extern "C" REX_FUNC(sub_82224158) {
  g_score_member = ctx.r3.u32, g_score = ctx.r4.u32;
  LogWords(base, kTagDesync, ctx.r3.u32, ctx.r4.u32);
}
extern "C" REX_FUNC(sub_82440E68) {
  LogWords(base, kTagCheck, ctx.r3.u32, ctx.r4.u32);
  ctx.r3.u64 = 0x77;
}
static void Throw(const char* what) {
  std::printf("FATAL: the deque code threw (%s)\n", what);
  std::exit(3);
}
extern "C" REX_FUNC(sub_822269F0) { Throw("822269F0"); }
extern "C" REX_FUNC(sub_82226B70) { Throw("82226B70"); }
extern "C" REX_FUNC(sub_82227048) { Throw("82227048"); }
extern "C" REX_FUNC(sub_82227110) { Throw("82227110"); }
extern "C" REX_FUNC(sub_82371AF8) { Throw("82371AF8"); }
extern "C" REX_FUNC(sub_8243F648) { gen_sub_8243F648(ctx, base); }
extern "C" REX_FUNC(sub_82441B00) { ctx.r3.u64 = kOwnKey; }
extern "C" REX_FUNC(sub_82461ED8) { ctx.r3.u64 = R32(base, kSizes + 4 * (ctx.r4.u32 & 7)); }
// The whole HP, MP, STR, INT and attack of a record the port parsed -> what the stock wire makes of them.
static bool g_stock_values = false;
static net::wide::Side g_send_side, g_last_side;  // beside the record: what the writer keeps, what the queue got
static float StockValue(float v, u32 off) {
  if (off == 36 || off == 40) return float(double(i16(u16(i32(float(double(v) * 10.0f)))))) * 0.1f;
  return float(double(u16(i64(float(double(v) * 256.0f))))) * (1.0f / 256.0f);
}
constexpr u32 kWhole[6] = {20, 24, 36, 40, 76, 80};
extern "C" REX_FUNC(sub_82461F50) {
  net::wide::SetSide(ctx.r5.u32, ctx.r6.u32 ? g_send_side : net::wide::Side{});
  const u32 type = ctx.r4.u32 & 7, rec = ctx.r5.u32, size = R32(base, kSizes + 4 * type);
  std::memcpy(base + rec, base + (ctx.r6.u32 ? kImages + 0x400 * type : kDefaults), size);
}
// A bump allocator in blocks of 256 bytes over a heap filled with a pattern of the offset in the block, so memory
// the receive leaves unwritten reads the same in both memories even where their allocations differ in address.
extern "C" REX_FUNC(sub_825FC4B0) {
  const u32 size = ctx.r4.u32, at = R32(base, kAllocNext);
  const u32 blocks = (size + kBlock - 1) / kBlock + (size == 0);
  if (at + blocks * kBlock > kHeap + kHeapSize) Throw("fake heap full");
  W32(base, kAllocSizes + 4 * ((at - kHeap) / kBlock), size);
  W32(base, kAllocNext, at + blocks * kBlock);
  ctx.r3.u64 = at;
}
extern "C" REX_FUNC(sub_825FC588) {}
extern "C" REX_FUNC(sub_824638F8) {
  const u32 rec = ctx.r4.u32, size = R32(base, kAllocSizes + 4 * ((rec - kHeap) / kBlock));
  if (!net::wide::GetSide(rec, &g_last_side)) g_last_side = {};
  if (g_stock_values && std::memcmp(base + rec, base + kDefaults, 4) == 0 && size >= 97)
    for (u32 off : kWhole) WF(base, rec + off, StockValue(RF(base, rec + off), off));
  std::memset(base + kLastRec, 0, 0x400);
  std::memcpy(base + kLastRec, base + rec, size);
  Log(base, kTagQueue, base + rec, size);
}
extern "C" REX_FUNC(sub_82441280) { gen_sub_82441280(ctx, base); }
extern "C" REX_FUNC(sub_82441470) { gen_sub_82441470(ctx, base); }
extern "C" REX_FUNC(sub_8238AFB8) { gen_sub_8238AFB8(ctx, base); }
extern "C" REX_FUNC(sub_82757470) { gen_sub_82757470(ctx, base); }
extern "C" REX_FUNC(sub_82371960) { gen_sub_82371960(ctx, base); }
extern "C" REX_FUNC(sub_82393C08) { gen_sub_82393C08(ctx, base); }

namespace {

PPCContext Ctx() { return gen_harness::NewContext(kStack + kStackSize - 0x200); }

// One memory: the constants, the heap, the player and the game's own trail object G (generated sub_8243F528).
void Setup(GuestMem& m, u32 seed) {
  u8* b = m.base();
  m.Map(kConstBase, kConstSize);
  m.Map(kHeap, kHeapSize);
  m.Map(kStack, kStackSize);
  m.Map(kData, kDataSize);
  const struct {
    u32 a;
    float v;
  } consts[] = {{0x820F4E74, 1000.0f}, {0x821037D8, 0.1f},  {0x82103838, 0.1f},     {0x821030C4, 0.0f},
                {0x82103568, 1e-6f},   {0x82103B00, 10.0f}, {0x821C0828, 100.0f},   {0x821C4464, 256.0f},
                {0x821C8AF0, 1.0f / 256.0f}, {0x821DE404, 0.001f}, {0x821DF6C4, 0.01f}, {0x821DFBD4, 0.064f}};
  for (const auto& c : consts) WF(b, c.a, c.v);
  for (int i = 0; i < 4; ++i) WF(b, 0x821F89D0 + 4 * i, 10.0f);
  W64(b, 0x82931AC0, 0x4142434445464748ull);
  W32(b, kHeapPtr, 0x0BADF00D);
  for (u32 a = 0; a < kHeapSize; ++a) b[kHeap + a] = u8((a & (kBlock - 1)) * 7 + 3);
  W32(b, kAllocNext, kHeap);
  W32(b, kPlayer + 4, 0x11112222);
  W32(b, kMain + 19396, 0xA1);
  W32(b, kMain + 19400, 0xB2);
  const u32 sizes[8] = {97, 16, 36, 20, 16, 8, 97, 16};
  for (int t = 0; t < 8; ++t) W32(b, kSizes + 4 * t, sizes[t]);
  std::mt19937 rng(seed);
  for (u32 i = 0; i < 0x400; ++i) b[kDefaults + i] = u8(rng());
  PPCContext c = Ctx();
  gen_sub_8243F528(c, b);
}
u32 Owner(u8* b) { return R32(b, kOwnerPtr); }

// The guest block of sub_82479998 around the local sample (0x8247AB24-0x8247ABAC): the packer (generated, or the
// redirect target), the push into the deque at G+56, its cut to 60, G+88 = now (us), G+96 += 1.
void Sample(u8* b, bool port, float x, float y, u64 now_us) {
  const u32 owner = Owner(b);
  if (owner == 0) return;
  WF(b, kXY + 8, x);
  WF(b, kXY + 12, y);
  PPCContext c = Ctx();
  c.r3.u64 = kXY;
  c.r4.u64 = kXY + 8;
  if (port)
    HodNetHistory_SampleLocal(c, b);
  else
    gen_sub_8243F648(c, b);
  c = Ctx();
  c.r3.u64 = owner + 56;
  c.r4.u64 = kXY;
  gen_sub_82393C08(c, b);
  const u32 dq = owner + 56;
  if (R32(b, owner + 84) > 60) {
    const u32 size = R32(b, dq + 28);
    if (size != 0) {
      const u32 off = R32(b, dq + 24) + 1;
      W32(b, dq + 24, off);
      if (!(R32(b, dq + 20) * 4 > off)) W32(b, dq + 24, 0);
      W32(b, dq + 28, size - 1);
      if (size - 1 == 0) W32(b, dq + 24, 0);
    }
  }
  W64(b, owner + 88, now_us);
  W32(b, owner + 96, R32(b, owner + 96) + 1);
}

u32 Send(u8* b, bool port, u32 type, double time) {
  PPCContext c = Ctx();
  c.r3.u64 = kBuf;
  c.r4.u64 = kPlayer;
  c.r5.u64 = type;
  c.f1.f64 = time;
  (port ? sub_8243F738 : gen_sub_8243F738)(c, b);
  return c.r3.u32 & 0xFFFF;
}
void Receive(u8* b, bool port, u32 member) {
  PPCContext c = Ctx();
  c.r3.u64 = member;
  c.r4.u64 = kPlayer;
  c.r5.u64 = kBuf;
  (port ? sub_82440108 : gen_sub_82440108)(c, b);
}
u64 Read(u8* b, bool port, u32 member, double time) {
  W64(b, kOut, 0);
  PPCContext c = Ctx();
  c.r3.u64 = kOut;
  c.r4.u64 = member;
  c.f1.f64 = time;
  (port ? sub_82440B70 : gen_sub_82440B70)(c, b);
  return R64(b, kOut);
}

// The port's wire back to the stock layout: every NetPos becomes the stock word (low 16 bits of each tenths count).
std::vector<u8> Narrow(const u8* w, u32 extra) {
  std::vector<u8> o(w, w + 5);
  const auto n8 = [&](u32 off) {
    const net::NetPos v = net::Load(w + off);
    const u32 word = (u32(v.x10) & 0xFFFF) << 16 | (u32(v.y10) & 0xFFFF);
    for (int i = 0; i < 4; ++i) o.push_back(u8(word >> (24 - 8 * i)));
  };
  const auto raw = [&](u32 off, u32 n) { o.insert(o.end(), w + off, w + off + n); };
  const auto whole = [&](u32 off, float scale) {
    const float v = U2F(u32(w[off]) << 24 | u32(w[off + 1]) << 16 | u32(w[off + 2]) << 8 | w[off + 3]);
    const u16 k = u16(i64(float(double(v) * scale)));
    o.push_back(u8(k >> 8)), o.push_back(u8(k));
  };
  u32 p = 5;
  switch (w[4]) {
    case 0:
      n8(p);
      n8(p + 8);
      whole(p + 16, 256), whole(p + 20, 256);  // HP, MP
      raw(p + 24, 4);
      whole(p + 28, 10), whole(p + 32, 10);  // STR, INT
      raw(p + 36, 12);
      n8(p + 48);
      raw(p + 56, 12);
      whole(p + 68, 256), whole(p + 72, 256);  // the weapons' attack
      raw(p + 76, 10);  // (the soul's u32 and the most HP and MP are the fork's own)
      raw(p + 106, extra);
      p += 106 + extra;
      break;
    case 1:
      raw(p, 4);
      n8(p + 4);
      raw(p + 12, 1);
      p += 13;
      break;
    case 3: {
      const u32 n = w[p + 4] & 31;
      raw(p, 5);
      n8(p + 5);
      raw(p + 13, 20 * n);
      p += 13 + 20 * n;
      break;
    }
    case 2: raw(p, 36), p += 36 + 8; break;  // (the two whole amounts are the fork's own)
    case 4: raw(p, 16), p += 16 + 8; break;
    case 5: raw(p, 8), p += 8 + 8; break;
    default: break;
  }
  const u32 n = w[p];
  o.push_back(u8(n));
  if (n) {
    raw(p + 1, 4);
    for (u32 k = 0; k < n; ++k) n8(p + 5 + 8 * k);
  }
  return o;
}

// The receiver-side state of a memory, independent of where its allocations landed: per member slot the key, the
// newest echo time, the trail time, the echo entries (time, x, y) and the remote history as floats; the local
// history as floats; G+88, G+96. The history comes from the guest deques (generated) or the rings (port).
struct State {
  std::vector<u32> words;
  bool operator==(const State&) const = default;
};
u32 DequeAt(u8* b, u32 dq, u32 i) {
  PPCContext c = Ctx();
  c.r3.u64 = dq;
  c.r4.u64 = i;
  gen_sub_82441470(c, b);
  return R32(b, c.r3.u32);
}
State Snapshot(u8* b, bool port) {
  State s;
  auto& w = s.words;
  const u32 owner = Owner(b);
  const u32 count = R32(b, owner + 820);
  w.push_back(count);
  const auto hist = [&](u32 dq, const net::history::Ring& ring) {
    const u32 size = port ? ring.Size() : R32(b, dq + 28);
    w.push_back(size);
    for (u32 i = 0; i < size; ++i) {
      if (port) {
        const net::NetPos v = ring.FromNewest(i);
        w.push_back(F2U(v.X())), w.push_back(F2U(v.Y()));
      } else {
        const u32 word = DequeAt(b, dq, size - 1 - i);
        w.push_back(F2U(net::Unpack16X(word))), w.push_back(F2U(net::Unpack16Y(word)));
      }
    }
  };
  for (u32 i = 0; i < count; ++i) {
    const u32 slot = owner + 148 + 112 * i;
    w.push_back(R32(b, slot)), w.push_back(R32(b, slot + 4)), w.push_back(R32(b, slot + 76));
    const u32 n = R32(b, slot + 44 + 28);
    w.push_back(n);
    for (u32 j = 0; j < n; ++j) {
      const u32 e = DequeAt(b, slot + 44, j);
      w.push_back(R32(b, e)), w.push_back(R32(b, e + 4)), w.push_back(R32(b, e + 8));
    }
    hist(slot + 80, net::history::Remote(owner, i));
  }
  hist(owner + 56, net::history::Local(owner));
  w.push_back(u32(R64(b, owner + 88) >> 32)), w.push_back(u32(R64(b, owner + 88))), w.push_back(R32(b, owner + 96));
  return s;
}

// ---- record images (the player's record of a type, what sub_82461F50 fills for the send)
struct Rng {
  std::mt19937 r;
  explicit Rng(u32 seed) : r(seed) {}
  float U(float lo, float hi) { return std::uniform_real_distribution<float>(lo, hi)(r); }
  u32 W() { return r(); }
};
using Image = std::vector<u8>;
void PutF(Image& im, u32 off, float f) {
  const u32 u = F2U(f);
  for (int i = 0; i < 4; ++i) im[off + i] = u8(u >> (24 - 8 * i));
}
void PutW(Image& im, u32 off, u32 u) {
  for (int i = 0; i < 4; ++i) im[off + i] = u8(u >> (24 - 8 * i));
}
constexpr float kU = 6553.5f, kS = 3276.7f;  // the stock range: unsigned pairs [0, kU], signed pairs [-kS - 0.1, kS]
Image Pama(Rng& g, u32 size, float x, float y, float sx, float sy, float mx, float my) {
  Image im(size);
  for (auto& v : im) v = u8(g.W());
  PutF(im, 4, x), PutF(im, 8, y), PutF(im, 12, sx), PutF(im, 16, sy);
  PutF(im, 20, g.U(0, 250)), PutF(im, 24, g.U(0, 250));
  PutW(im, 28, g.W()), PutW(im, 32, g.W() & 1);  // (+32: one flag, records_wide.h)
  PutF(im, 36, g.U(-3000, 3000)), PutF(im, 40, g.U(-3000, 3000));
  PutF(im, 56, mx), PutF(im, 60, my);
  PutF(im, 76, g.U(0, 250)), PutF(im, 80, g.U(0, 250)), PutF(im, 84, g.U(0, 600));
  PutF(im, 88, g.U(-30, 30)), PutF(im, 92, g.U(-30, 30));
  return im;
}
Image Paat(Rng& g, float x, float y) {
  Image im(16);
  for (auto& v : im) v = u8(g.W());
  PutF(im, 4, x), PutF(im, 8, y);
  if (g.W() & 1) im[12] = u8(0x60 | (im[12] & 0x0F));  // the 6 nibble the send clears
  return im;
}
Image Pash(Rng& g, u32 n, float x, float y) {
  Image im(20 * (n + 1));
  for (auto& v : im) v = u8(g.W());
  im[4] = u8((im[4] & 0xE0) | n);
  for (u32 k = 0; k < n; ++k) im[20 + 20 * k + 8] %= 5;  // (a cast's slot: the game has 0-4, net/castfits.h)
  PutF(im, 12, x), PutF(im, 16, y);
  return im;
}
Image Raw(Rng& g, u32 n) {
  Image im(n);
  for (auto& v : im) v = u8(g.W());
  return im;
}
void Install(u8* b, u32 type, const Image& im) {
  W32(b, kSizes + 4 * type, u32(im.size()));
  std::memcpy(b + kImages + 0x400 * type, im.data(), im.size());
}

// ======================================================================================================================
// stock equivalence
void TestEquivalence() {
  auto A = std::make_unique<GuestMem>(), B = std::make_unique<GuestMem>();
  Setup(*A, 77);
  B->CopyFrom(*A);
  u8 *a = A->base(), *b = B->base();
  const u32 owner = Owner(a);
  EXPECT(owner != 0 && owner == Owner(b), "G made");
  net::history::Reset(owner);

  Rng g(1213);
  u64 now = 5'000'000;  // us
  double t = 5.0;
  int sends = 0, reads = 0, found = 0, kinds[8] = {};
  const u32 order[] = {0, 1, 2, 3, 4, 5, 6, 7};
  for (int step = 0; step < 400; ++step) {
    // 0-2 history samples
    for (u32 k = g.W() % 3; k > 0; --k) {
      now += 64001 + g.W() % 6000;
      const float x = g.U(0, kU), y = g.U(0, kU);
      Sample(a, false, x, y, now);
      Sample(b, true, x, y, now);
    }
    // one record of some type (each kind in turn first, then random; type 0 first makes the member slot)
    const u32 type = step < 8 ? order[step] : (g.W() % 4 == 0 ? g.W() % 8 : 0);
    Image im;
    u32 extra = 0;
    switch (type) {
      case 0:
      case 6: {
        const u32 size = (g.W() % 8 == 0) ? 120 : 97;  // and the record tail past 97 sometimes
        extra = size - 97;
        const bool none = g.W() % 5 == 0;
        im = Pama(g, size, g.U(0, kU), g.U(0, kU), g.U(-kS - 0.1f, kS), g.U(-kS - 0.1f, kS),
                  none ? 0.0f : g.U(0, kU), none ? 0.0f : g.U(0, kU));
        break;
      }
      case 1: im = Paat(g, g.U(-kS - 0.1f, kS), g.U(-kS - 0.1f, kS)); break;
      case 3: im = Pash(g, g.W() % 6, g.U(0, kU), g.U(0, kU)); break;
      case 2: im = Raw(g, 36); break;
      case 4: im = Raw(g, 16); break;
      case 5: im = Raw(g, 8); break;
      default: im = Raw(g, 16); break;
    }
    const u32 slot_type = type == 6 ? 0 : type;
    Install(a, slot_type, im);
    Install(b, slot_type, im);
    t += 0.07;
    const u32 la = Send(a, false, type, t), lb = Send(b, true, type, t);
    ++sends, ++kinds[type];
    const std::vector<u8> narrow = Narrow(b + kBuf, extra);
    EXPECT(narrow.size() == la, "type %u: narrowed port length %zu (port %u), generated %u", type, narrow.size(), lb, la);
    EXPECT(narrow.size() == la && std::memcmp(narrow.data(), a + kBuf, la) == 0,
           "type %u: the port's wire narrowed differs from the generated wire", type);
    Receive(a, false, kMember);
    g_stock_values = type == 0 || type == 6;
    Receive(b, true, kMember);
    g_stock_values = false;
    EXPECT(std::memcmp(a + kLastRec, b + kLastRec, 0x400) == 0, "type %u: queued record differs", type);
    EXPECT(g_cs_depth == 0, "critical sections unbalanced (%d)", g_cs_depth);
    // history reads: the local player, the member, a stranger, around now
    for (int r = 0; r < 4; ++r) {
      const u32 who = r == 0 ? kOwnKey : r == 1 ? kStranger : kMember;
      const double at = double(now) * 1e-6 + g.U(-4.5f, 0.6f);
      const u64 ga = Read(a, false, who, at), gb = Read(b, true, who, at);
      EXPECT(ga == gb, "read member %u at %.4f: generated %016llX, port %016llX", who, at, (unsigned long long)ga,
             (unsigned long long)gb);
      ++reads;
      found += ga != 0x4142434445464748ull;
    }
  }
  EXPECT(R32(a, kLog) == R32(b, kLog) && std::memcmp(a + kLog, b + kLog, R32(a, kLog) + 4) == 0,
         "call logs differ (82440E68 / 82224158 / 824638F8)");
  EXPECT(Snapshot(a, false) == Snapshot(b, true), "receiver state differs (slots, echo entries, histories)");
  std::printf("equivalence: %d sends (", sends);
  for (int k = 0; k < 8; ++k) std::printf("%s%d x type %d", k ? ", " : "", kinds[k], k);
  std::printf("), %d history reads (%d found a sample)\n", reads, found);

  // the reset: generated and port leave the same G, and the port's rings are empty
  {
    PPCContext c = Ctx();
    gen_sub_82440F78(c, a);
    c = Ctx();
    sub_82440F78(c, b);
    EXPECT(Snapshot(a, false) == Snapshot(b, true), "state after reset differs");
    EXPECT(net::history::Local(owner).Size() == 0 && net::history::Remote(owner, 0).Size() == 0, "rings not empty");
    EXPECT(Read(b, true, kOwnKey, double(now) * 1e-6) == 0x4142434445464748ull, "read after reset");
  }
}

// ======================================================================================================================
// wide positions, the magnet sentinel, the trail cap
float Wide(float v) { return net::NetPos::Encode(v, 0).X(); }
bool Near(float got, float v) { return std::fabs(got - v) <= 0.1f + std::fabs(v) * 2e-7f; }

void TestWide() {
  auto M = std::make_unique<GuestMem>();
  Setup(*M, 78);
  u8* b = M->base();
  const u32 owner = Owner(b);
  net::history::Reset(owner);
  Rng g(99);
  double t = 10.0;
  u64 now = 10'000'000;

  // PAMA: position past 6553.6 in x and y, the signed pair past the s16 range and negative, the magnet wide
  {
    const float x = 10000.3f, y = 7000.1f, sx = -5000.4f, sy = 4000.6f, mx = 8000.5f, my = -20.25f;
    Install(b, 0, Pama(g, 97, x, y, sx, sy, mx, my));
    const u32 len = Send(b, true, 0, t += 0.1);
    EXPECT(len == 111 + 1, "PAMA length %u (111 + an empty trail)", len);
    Receive(b, true, kMember);
    const float got[6] = {RF(b, kLastRec + 4),  RF(b, kLastRec + 8),  RF(b, kLastRec + 12),
                          RF(b, kLastRec + 16), RF(b, kLastRec + 56), RF(b, kLastRec + 60)};
    const float want[6] = {x, y, sx, sy, mx, my};
    for (int i = 0; i < 6; ++i)
      EXPECT(F2U(got[i]) == F2U(Wide(want[i])) && Near(got[i], want[i]), "PAMA field %d: %g for %g", i, got[i],
             want[i]);
    // the member slot's echo got the decoded floats
    const u32 count = R32(b, owner + 820);
    bool found = false;
    for (u32 i = 0; i < count; ++i) {
      const u32 slot = owner + 148 + 112 * i;
      if (R32(b, slot) != kMember) continue;
      const u32 n = R32(b, slot + 72);
      const u32 e = DequeAt(b, slot + 44, n - 1);
      found = RF(b, e + 4) == Wide(x) && RF(b, e + 8) == Wide(y);
    }
    EXPECT(found, "member echo has the wide position");
  }
  // the magnet's "no point": stock sends 0xFFF6FFF6 (6552.6 on receive); the port's arrives as exactly -1.0
  {
    Install(b, 0, Pama(g, 97, 1, 2, 3, 4, -1.0f, -1.0f));
    Send(b, true, 0, t += 0.1);
    EXPECT(b[kBuf + 5 + 48] == 0xFF && net::IsNoPoint(net::Load(b + kBuf + 5 + 48)), "no-point on the wire");
    Receive(b, true, kMember);
    EXPECT(RF(b, kLastRec + 56) == -1.0f && RF(b, kLastRec + 60) == -1.0f, "magnet (-1, -1) arrives as %g, %g",
           RF(b, kLastRec + 56), RF(b, kLastRec + 60));
    // and the generated pair, for the record: 6552.6
    auto G = std::make_unique<GuestMem>();
    Setup(*G, 78);
    Install(G->base(), 0, Pama(g, 97, 1, 2, 3, 4, -1.0f, -1.0f));
    Send(G->base(), false, 0, 1.0);
    Receive(G->base(), false, kMember);
    EXPECT(std::fabs(RF(G->base(), kLastRec + 56) - 6552.6f) < 0.01f, "stock magnet %g",
           RF(G->base(), kLastRec + 56));
  }
  // PAAT and PASH
  {
    Install(b, 1, Paat(g, -12345.6f, 9999.9f));
    EXPECT(Send(b, true, 1, t += 0.1) == 18 + 1, "PAAT length");
    Receive(b, true, kMember);
    EXPECT(RF(b, kLastRec + 4) == Wide(-12345.6f) && RF(b, kLastRec + 8) == Wide(9999.9f) &&
               Near(RF(b, kLastRec + 4), -12345.6f) && Near(RF(b, kLastRec + 8), 9999.9f),
           "PAAT %g %g", RF(b, kLastRec + 4), RF(b, kLastRec + 8));
    const Image im = Pash(g, 2, 7000.5f, -1.5f);
    Install(b, 3, im);
    EXPECT(Send(b, true, 3, t += 0.1) == 18 + 40 + 1, "PASH length");
    Receive(b, true, kMember);
    EXPECT(RF(b, kLastRec + 12) == Wide(7000.5f) && RF(b, kLastRec + 16) == Wide(-1.5f) &&
               Near(RF(b, kLastRec + 12), 7000.5f) && Near(RF(b, kLastRec + 16), -1.5f),
           "PASH %g %g", RF(b, kLastRec + 12), RF(b, kLastRec + 16));
    EXPECT(std::memcmp(b + kLastRec + 20, im.data() + 20, 40) == 0 && b[kLastRec + 4] == im[4], "PASH entries");
    // a slot the game doesn't have (a changed client): that entry is left out, the other stays
    for (const u32 slot : {5u, 0x80u, 0xFFu}) {
      Image bad = im;
      bad[20 + 8] = u8(slot), bad[20 + 6] = 1;
      Install(b, 3, bad);
      Send(b, true, 3, t += 0.1);
      Receive(b, true, kMember);
      EXPECT((b[kLastRec + 4] & 0x1F) == 1 && std::memcmp(b + kLastRec + 20, im.data() + 40, 20) == 0, "PASH slot %u", slot);
    }
  }
  // the trail: wide samples arrive exactly, and the history reads return them (local and remote)
  {
    for (int k = 0; k < 10; ++k) {
      now += 64000;
      Sample(b, true, 7000.0f + 10.0f * k, -100.0f - k, now);
    }
    Install(b, 5, Raw(g, 8));
    t = double(now) * 1e-6;
    const u32 len = Send(b, true, 5, t);
    EXPECT(len == 21 + 5 + 80, "trail of 10: length %u", len);
    EXPECT(R32(b, owner + 96) == 0, "unsent count cleared");
    Receive(b, true, kMember);
    for (int back = 0; back < 10; ++back) {
      const float wx = Wide(7000.0f + 10.0f * (9 - back)), wy = Wide(-100.0f - (9 - back));
      const u64 local = Read(b, true, kOwnKey, double(now) * 1e-6 + 0.1 - 0.064 * back);
      const u64 remote = Read(b, true, kMember, double(u32(now / 1000)) * 0.001 + 0.1 - 0.064 * back);
      const u64 want = u64(F2U(wx)) << 32 | F2U(wy);
      EXPECT(local == want, "local read %d back: %g %g", back, U2F(u32(local >> 32)), U2F(u32(local)));
      EXPECT(remote == want, "remote read %d back: %g %g", back, U2F(u32(remote >> 32)), U2F(u32(remote)));
    }
  }
  // the cap: 300 samples unsent (stock would announce 300 as a u8 and write none past 60)
  {
    for (int k = 0; k < 300; ++k) {
      now += 64000;
      Sample(b, true, 100.0f + k, 200.0f + k, now);
    }
    EXPECT(R32(b, owner + 96) == 300, "unsent 300");
    Install(b, 0, Pama(g, 97, 1, 2, 3, 4, 5, 6));
    const u32 len = Send(b, true, 0, t += 0.1);
    EXPECT(len == 111 + 5 + 60 * 8, "capped trail: length %u", len);
    EXPECT(b[kBuf + 111] == 60, "capped trail: n %u", b[kBuf + 111]);
    EXPECT(net::Load(b + kBuf + 111 + 5) == net::NetPos::Encode(100.0f + 240, 200.0f + 240), "capped trail: oldest");
    EXPECT(net::Load(b + kBuf + 111 + 5 + 59 * 8) == net::NetPos::Encode(100.0f + 299, 200.0f + 299),
           "capped trail: newest");
    Receive(b, true, kMember);
    // a PASH of 31 entries with a full ring: the record stays within the limit (the oldest samples stay behind)
    for (int k = 0; k < 60; ++k) {
      now += 64000;
      Sample(b, true, 9000.0f + k, -9000.0f - k, now);
    }
    Install(b, 3, Pash(g, 31, 1, 1));
    const u32 plen = Send(b, true, 3, t += 0.1);
    const u32 at = 18 + 620;
    EXPECT(plen == at + 5 + 45 * 8 && plen <= 1005, "PASH 31 + full ring: length %u", plen);
    EXPECT(b[kBuf + at] == 45, "PASH 31: trail n %u", b[kBuf + at]);
    EXPECT(net::Load(b + kBuf + at + 5) == net::NetPos::Encode(9000.0f + 15, -9000.0f - 15), "PASH 31: oldest sent");
    Receive(b, true, kMember);
    const net::history::Ring r = net::history::Remote(owner, 1);  // (slot 0 is the own echo, 1 the member)
    EXPECT(R32(b, owner + 148 + 112) == kMember && r.Size() == 60 &&
               r.FromNewest(0) == net::NetPos::Encode(9059.0f, -9059.0f),
           "member ring after the capped trails: size %u", r.Size());
  }
  // the local sample: the generated packer's word for any input, and the wide sample in the ring
  {
    std::uniform_real_distribution<float> any(-30000.0f, 30000.0f);
    int n = 0;
    for (int i = 0; i < 3000; ++i) {
      const float x = any(g.r), y = any(g.r);
      WF(b, kXY + 8, x);
      WF(b, kXY + 12, y);
      PPCContext c = Ctx();
      c.r3.u64 = kXY;
      c.r4.u64 = kXY + 8;
      gen_sub_8243F648(c, b);
      const u32 want = R32(b, kXY);
      c = Ctx();
      c.r3.u64 = kXY;
      c.r4.u64 = kXY + 8;
      HodNetHistory_SampleLocal(c, b);
      EXPECT(R32(b, kXY) == want, "SampleLocal word %08X, packer %08X", R32(b, kXY), want);
      EXPECT(net::history::Local(owner).FromNewest(0) == net::NetPos::Encode(x, y), "SampleLocal ring");
      ++n;
    }
    std::printf("SampleLocal == sub_8243F648 on %d pairs\n", n);
  }
  // the rings belong to one G
  {
    EXPECT(net::history::Local(owner).Size() == 60, "local ring full");
    EXPECT(net::history::Local(owner + 0x1000).Size() == 0 && net::history::Remote(owner + 0x1000, 1).Size() == 0,
           "another G starts empty");
    EXPECT(net::history::Local(owner).Size() == 0, "and the old G's rings are gone");
  }
  EXPECT(g_cs_depth == 0, "critical sections unbalanced (%d)", g_cs_depth);
}

// ======================================================================================================================
// HP, MP, STR, INT and attack of any size arrive as they are, with the most HP and MP beside the record, and so do the damage and
// healing amounts (B-fork-online-hp-over-655)
void TestWholeValues() {
  auto M = std::make_unique<GuestMem>();
  Setup(*M, 81);
  u8* b = M->base();
  net::history::Reset(Owner(b));
  Rng g(3);
  double t = 10.0;
  for (float v : {0.0f, 0.004f, 300.25f, 655.35f, 656.0f, 10000.0f, 100000.0f, 16777216.0f, 3e9f}) {
    Image im = Pama(g, 97, 1, 2, 3, 4, 5, 6);
    for (u32 off : kWhole) PutF(im, off, v);
    PutF(im, 24, v / 2);
    Install(b, 0, im);
    g_send_side = {};
    g_send_side.has_most = true;
    g_send_side.most = {v + 1, v / 2 + 1, 25.5f, -0.5f};
    EXPECT(Send(b, true, 0, t += 0.1) == 111 + 1, "PAMA length");
    g_last_side = {};
    Receive(b, true, kMember);
    for (u32 off : kWhole) EXPECT(RF(b, kLastRec + off) == (off == 24 ? v / 2 : v), "+%u: %g for %g", off, RF(b, kLastRec + off), v);
    const auto& m = g_last_side.most;
    EXPECT(g_last_side.has_most && m.hp == v + 1 && m.mp == v / 2 + 1 && m.hp_bonus == 25.5f && m.mp_bonus == -0.5f, "most HP and MP of %g", v);
  }
  // what is no number: 0, and no most HP
  for (u32 bits : {0x7FC00000u, 0x7F800000u, 0xFF800000u}) {
    Send(b, true, 0, t += 0.1);
    W32(b, kBuf + 5 + 16, bits), W32(b, kBuf + 5 + 90, bits);
    Receive(b, true, kMember);
    EXPECT(RF(b, kLastRec + 20) == 0.0f && !g_last_side.has_most, "HP bits %08X", bits);
  }
  g_send_side = {};
  Send(b, true, 0, t += 0.1);
  Receive(b, true, kMember);
  EXPECT(!g_last_side.has_most, "no most HP known, none sent");
  // the amounts
  for (u32 type : {2u, 4u, 5u})
    for (i32 v : {0, 656, -5, 32767, 32768, 65536, 100000, 2147483647, -2147483647}) {
      const u32 n = type == 2 ? 36 : type == 4 ? 16 : 8, at = net::wide::AmountsAt(type);
      Image im = Raw(g, n);
      const i32 w = v / 3;
      im[at] = u8(u32(v) >> 8), im[at + 1] = u8(v), im[at + 2] = u8(u32(w) >> 8), im[at + 3] = u8(w);
      Install(b, type, im);
      net::wide::SetAmounts(1, v, w);
      if (!net::wide::GetSide(1, &g_send_side)) g_send_side = {};
      EXPECT(Send(b, true, type, t += 0.1) == 5 + n + 8 + 1, "type %u length", type);
      g_last_side = {};
      Receive(b, true, kMember);
      net::wide::SetSide(kLastRec, g_last_side);
      EXPECT(net::wide::Amount(b, kLastRec, at, 0) == v && net::wide::Amount(b, kLastRec, at, 1) == w, "type %u: %d, %d for %d, %d", type,
             net::wide::Amount(b, kLastRec, at, 0), net::wide::Amount(b, kLastRec, at, 1), v, w);
      EXPECT(std::memcmp(b + kLastRec, im.data(), n) == 0, "type %u: the struct", type);
    }
  g_send_side = {};
  net::wide::ClearSides();
}

// items inside the records (records_ids.h): the mapper is asked for each PASH entry of an item kind and the PAMA
// guardian soul; a missing entry is left out (the flags' count says how many are kept), a missing soul becomes none
struct MapCall {
  u32 member, type, index, limit;
};
std::vector<MapCall> g_map_calls;
net::records::Map FakeMapper(u32 member, u32 type, u32 index, u32 limit, u32* local) {
  g_map_calls.push_back({member, type, index, limit});
  *local = index;
  if (type == 9 && index == 7) return *local = 9, net::records::Map::kMapped;      // a glyph numbered 9 here
  if (type == 9 && index == 8) return net::records::Map::kMissing;                  // a glyph not here
  if (type == 6 && index == 3) return *local = 5, net::records::Map::kMapped;      // a soul numbered 5 here
  if (type == 6 && index == 4) return net::records::Map::kMissing;                  // a soul not here
  return net::records::Map::kKeep;
}

// A member whose character isn't installed here (chars/notinstalled.h): his record's state is one of his stand-in's, all else is
// as he sent it. Another member's record is untouched.
void TestStandIn() {
  namespace ni = hod::chars::notinstalled;
  auto M = std::make_unique<GuestMem>();
  Setup(*M, 80);
  u8* b = M->base();
  net::history::Reset(Owner(b));
  M->Map(hod::chars::kTableGlobal & ~0xFFFu, 0x1000);  // (Axe Armor, whose module has none of 37 to 52)
  hod::ids::Uuid u;
  u.b[0] = 0xC4;
  const u32 number = ni::NumberFor(u);
  Rng g(9);
  double t = 40.0;
  constexpr u32 kCtrl = 0x600E0000;   // the stand-in's controller (+308: 2 and 3 in the air)
  W32(b, kPlayer + 2340, kCtrl);
  const struct {
    u32 state, want;
    float vy;
  } cases[] = {{2, 2, 0.f}, {23, 23, -50.f}, {31, 31, 0.f}, {53, 53, 0.f}, {38, 1, 0.f}, {46, 1, 0.f}, {45, 15, 120.f}, {200, 1, 0.f}, {0, 1, 0.f}};
  for (bool here : {false, true}) {
    ni::StageBegin();
    if (here) ni::StageMember(b, kMember, number);
    else ni::StageMember(b, kMember + 1, number);
    for (const auto& cs : cases) {
      Image im = Pama(g, 97, 1, 2, 3, cs.vy, 5, 6);
      im[72] = 255;
      const u32 before = (u32(im[28]) << 24 | u32(im[29]) << 16 | u32(im[30]) << 8 | im[31]) & ~0x7F800000u;
      PutW(im, 28, before | cs.state << 23);
      Install(b, 0, im);
      Send(b, true, 0, t += 0.1);
      W32(b, kCtrl + 308, cs.vy != 0.f ? 2 : 0);
      ni::StageBegin();
      Receive(b, true, kMember);
      std::vector<u8> plain(b + kLastRec, b + kLastRec + 97);
      const u32 sent = R32(b, kLastRec + 28);
      if (here) ni::StageMember(b, kMember, number);
      Receive(b, true, kMember);
      // his y stays the sender's, whatever the copy's body: the replay (824626F0) puts Axe Armor's height right, once
      WF(b, kPlayer + 2848, 2000.f);
      Receive(b, true, kMember);
      EXPECT(RF(b, kLastRec + 8) == 2.f, "stand-in y %g", RF(b, kLastRec + 8));
      const u32 got = R32(b, kLastRec + 28), want = here ? cs.want : cs.state;
      EXPECT((sent >> 23 & 0xFF) == cs.state && (got >> 23 & 0xFF) == want, "stand-in state %u: got %u, want %u", cs.state,
             got >> 23 & 0xFF, want);
      EXPECT((got & 0x80007FFF) == (sent & 0x80007FFF), "stand-in state %u: the other bits %08X for %08X", cs.state, got, sent);
      EXPECT((got >> 15 & 0xFF) == (want == cs.state ? sent >> 15 & 0xFF : 0), "stand-in state %u: argument", cs.state);
      W32(b, kLastRec + 28, sent);
      EXPECT(std::memcmp(b + kLastRec, plain.data(), 97) == 0, "stand-in state %u: another field changed", cs.state);
    }
  }
  // In the air or not (state 46, which Axe Armor lacks): by his way up from record to record and by the stand-in's own module, never by the
  // speed alone. Each row: the sent y and speed, the module's air mode when the record comes -> standing (1) or falling (15)
  {
    ni::StageBegin();
    ni::StageMember(b, kMember, number);
    const struct {
      float y, vy;
      u32 mode, want;
    } rows[] = {{735.f, 0.f, 0, 1},   {700.f, -200.f, 0, 15}, {690.f, 0.f, 2, 15},   {690.f, 0.f, 2, 15},  // jumps, hangs still in the air
                {710.f, 150.f, 2, 15}, {735.f, 301.f, 0, 1},   // comes down; the copy has landed already
                {735.f, 480.f, 0, 1},  {735.f, 480.f, 1, 1},   {735.f, 480.f, 0, 1},   // on the floor with the speed he had: stands
                {731.f, 0.f, 0, 1},    {727.f, 0.f, 1, 1},     // up a slope
                {740.f, 60.f, 0, 1},   {760.f, 60.f, 3, 15},   {760.f, 0.f, 0, 1},     // off a ledge: once the copy falls itself
                {750.f, 60.f, 0, 1}};  // (a lift up, in a state with a speed down)
    int i = 0;
    for (const auto& r : rows) {
      Image im = Pama(g, 97, 1, r.y, 3, r.vy, 5, 6);
      im[72] = 255;
      PutW(im, 28, ((u32(im[28]) << 24 | u32(im[29]) << 16 | u32(im[30]) << 8 | im[31]) & ~0x7F800000u) | 46u << 23);
      Install(b, 0, im);
      Send(b, true, 0, t += 0.1);
      W32(b, kCtrl + 308, r.mode);
      Receive(b, true, kMember);
      const u32 got = R32(b, kLastRec + 28) >> 23 & 0xFF;
      EXPECT(got == r.want, "stand-in in the air, row %d: got %u, want %u", i, got, r.want);
      ++i;
    }
  }
  // Maria's fourth beast (kind 8, slot 1) loses its slot on every stand-in; the casts' place stays the sender's, whatever the
  // copy's body (the replay puts Axe Armor's height right, 8246295C)
  WF(b, kPlayer + 2848, 2000.f);
  u.b[0] = 0xC5;
  const u32 foreign = ni::NumberFor(u);
  for (const u32 who : {0u, number, foreign}) {
    ni::StageBegin();
    if (who) ni::StageMember(b, kMember, who);
    Image im = Pash(g, 2, 100.0f, 200.0f);
    for (u32 k = 0; k < 2; ++k) im[20 + 20 * k + 6] = k ? 5 : 8, im[20 + 20 * k + 7] = 0, im[20 + 20 * k + 8] = 1;
    Install(b, 3, im);
    Send(b, true, 3, t += 0.1);
    Receive(b, true, kMember);
    EXPECT(b[kLastRec + 28] == (who ? 0 : 1) && b[kLastRec + 48] == 1, "a beast's slot %u, a spell's %u", b[kLastRec + 28], b[kLastRec + 48]);
    EXPECT(RF(b, kLastRec + 12) == 100.f && RF(b, kLastRec + 16) == 200.f, "the casts' place %g, %g", RF(b, kLastRec + 12), RF(b, kLastRec + 16));
  }
  ni::StageBegin();
}

void TestRecordsMapper() {
  auto M = std::make_unique<GuestMem>();
  Setup(*M, 79);
  u8* b = M->base();
  net::history::Reset(Owner(b));
  Rng g(7);
  double t = 20.0;
  net::records::SetMapper(&FakeMapper);
  // PASH: e0 glyph 7 (mapped to 9), e1 glyph 8 (missing: left out), e2 weapon skill 8 (kind 9: never asked),
  // e3 union sub 1 (kind 11: never asked), e4 glyph 2 (kept)
  {
    Image im = Pash(g, 5, 100.0f, 200.0f);
    const struct {
      u32 index, kind, sub;
    } es[5] = {{7, 6, 0}, {8, 6, 0}, {8, 9, 0}, {3, 11, 1}, {2, 6, 0}};
    for (u32 k = 0; k < 5; ++k) {
      const u32 e = 20 + 20 * k;
      im[e] = u8(es[k].index >> 8), im[e + 1] = u8(es[k].index), im[e + 6] = u8(es[k].kind), im[e + 7] = u8(es[k].sub);
    }
    Install(b, 3, im);
    Send(b, true, 3, t += 0.1);
    g_map_calls.clear();
    Receive(b, true, 0x1205);  // (the member id is the low byte)
    EXPECT(g_map_calls.size() == 3, "PASH: the mapper was asked %zu times (3 glyph entries)", g_map_calls.size());
    for (const auto& c : g_map_calls)
      EXPECT(c.member == 5 && c.type == 9 && c.limit == 0xFFFF, "PASH call: member %u type %u limit %u", c.member,
             c.type, c.limit);
    EXPECT((b[kLastRec + 4] & 0x1F) == 4 && (b[kLastRec + 4] & 0xE0) == (im[4] & 0xE0), "PASH flags %02X (4 kept)",
           b[kLastRec + 4]);
    const u32 want_index[4] = {9, 8, 3, 2};
    const u32 from[4] = {0, 2, 3, 4};
    for (u32 k = 0; k < 4; ++k) {
      const u32 e = kLastRec + 20 + 20 * k;
      EXPECT(R16(b, e) == want_index[k], "PASH entry %u: index %u, want %u", k, R16(b, e), want_index[k]);
      EXPECT(std::memcmp(b + e + 2, im.data() + 20 + 20 * from[k] + 2, 18) == 0, "PASH entry %u: the rest changed",
             k);
    }
  }
  // the mods' channel (kind 11 / sub 1, MapMod): e0 renumbered, e1 left out, e2 a weapon with the same bytes (never asked)
  {
    net::records::SetModMapper([](u32 member, u8* e) {
      if (member != 5 || e[6] != 11 || e[7] != 1 || e[2] == 0x99) return false;
      e[2] = 0x81, e[3] = 0x23;
      return true;
    });
    Image im = Pash(g, 4, 100.0f, 200.0f);
    for (u32 k = 0; k < 4; ++k) {
      const u32 e = 20 + 20 * k;
      im[e + 2] = k == 1 ? 0x99 : 0x98, im[e + 6] = k == 2 ? 1 : 11, im[e + 7] = 1;
    }
    Install(b, 3, im);
    Send(b, true, 3, t += 0.1);
    Receive(b, true, 0x1205);
    EXPECT((b[kLastRec + 4] & 0x1F) == 3 && (b[kLastRec + 4] & 0xE0) == (im[4] & 0xE0), "mods' channel: flags %02X (3 kept)",
           b[kLastRec + 4]);
    const u32 from[3] = {0, 2, 3};
    for (u32 k = 0; k < 3; ++k) {
      Image want(im.begin() + 20 + 20 * from[k], im.begin() + 40 + 20 * from[k]);
      if (from[k] != 2) want[2] = 0x81, want[3] = 0x23;
      EXPECT(std::memcmp(b + kLastRec + 20 + 20 * k, want.data(), 20) == 0, "mods' channel: entry %u", k);
    }
    net::records::SetModMapper(nullptr);
  }
  // PAMA: soul 3 -> 5, soul 4 -> none (255), none -> never asked; the level byte after it untouched
  {
    const struct {
      u8 soul, want;
      size_t calls;
    } cases[3] = {{3, 5, 1}, {4, 255, 1}, {255, 255, 0}};
    for (const auto& cs : cases) {
      Image im = Pama(g, 97, 1, 2, 3, 4, 5, 6);
      im[72] = cs.soul;
      im[73] = 0x2A;
      Install(b, 0, im);
      Send(b, true, 0, t += 0.1);
      g_map_calls.clear();
      Receive(b, true, kMember);
      EXPECT(b[kLastRec + 72] == cs.want && b[kLastRec + 73] == 0x2A, "PAMA soul %u: got %u level %u, want %u",
             cs.soul, b[kLastRec + 72], b[kLastRec + 73], cs.want);
      EXPECT(g_map_calls.size() == cs.calls, "PAMA soul %u: %zu calls", cs.soul, g_map_calls.size());
      if (!g_map_calls.empty())
        EXPECT(g_map_calls[0].type == 6 && g_map_calls[0].limit == 0x7FFFFFFE, "PAMA call type %u limit %u",
               g_map_calls[0].type, g_map_calls[0].limit);
    }
  }
  // PAMA: a soul past the u8 (records_wide.h), asked whole, here under a low number, a high one, or not at all; and a
  // number past what a record holds is none, never asked
  {
    const struct {
      u32 soul, want;
      size_t calls;
    } cases[5] = {{300, 12, 1}, {301, 70000, 1}, {302, net::wide::kSoulNone, 1}, {303, 303, 1}, {0xFFFFFFFE, net::wide::kSoulNone, 0}};
    net::records::SetMapper([](u32 member, u32 type, u32 index, u32 limit, u32* local) {
      g_map_calls.push_back({member, type, index, limit});
      *local = index == 300 ? 12 : index == 301 ? 70000 : index;
      return index == 302 ? net::records::Map::kMissing : index == 303 ? net::records::Map::kKeep : net::records::Map::kMapped;
    });
    for (const auto& cs : cases)
      for (u32 flag : {0u, 1u}) {
        Image im = Pama(g, 97, 1, 2, 3, 4, 5, 6);
        PutW(im, 32, flag);
        Install(b, 0, im);
        net::wide::SetSoul(b, kImages, cs.soul);
        Send(b, true, 0, t += 0.1);
        if (cs.soul > net::wide::kSoulMax) W32(b, kBuf + 5 + 86, cs.soul);  // (as a broken sender's)
        g_map_calls.clear();
        Receive(b, true, kMember);
        EXPECT(net::wide::Soul(b, kLastRec) == cs.want && (R32(b, kLastRec + 32) & 1) == flag, "PAMA soul %u: got %u flag %u",
               cs.soul, net::wide::Soul(b, kLastRec), R32(b, kLastRec + 32) & 1);
        EXPECT(g_map_calls.size() == cs.calls && (!cs.calls || g_map_calls[0].index == cs.soul), "PAMA soul %u: %zu calls",
               cs.soul, g_map_calls.size());
      }
  }
  net::records::SetMapper(nullptr);
  EXPECT(g_cs_depth == 0, "critical sections unbalanced (%d)", g_cs_depth);
}

}  // namespace

// The scores that a player record brings, and this PC's own, while a script's points stand (B-fork-survival-points-overwritten)
void TestStandingPoints() {
  auto M = std::make_unique<GuestMem>();
  Setup(*M, 81);
  u8* b = M->base();
  net::history::Reset(Owner(b));
  Rng g(4);
  double t = 10.0;
  Install(b, 0, Pama(g, 97, 1, 2, 3, 4, 5, 6));
  const auto round = [&](u32 score, u32* own, u32* got) {   // (what is written for this PC's player and for the sender)
    Send(b, true, 0, t += 0.1);
    *own = g_score, *got = 0;
    const u32 self = g_score_member & 0xFF;
    W32(b, kBuf + 5 + 82, score);
    Receive(b, true, kMember);
    EXPECT(g_score_member == 0x77, "the sender's member id");
    *got = g_score;
    return self;
  };
  u32 own0 = 0, own = 0, got = 0;
  const u32 self = round(40, &own0, &got);
  EXPECT(got == 40, "before: the record's score, %u", got);
  std::vector<u8> table(0x5000);   // (WritePoints' memory: it begins at the game data)
  quitstage::WritePoints(table.data() - 0x82933588u, {{0x77, 3}, {u8(self), 2}}, u8(self));
  round(40, &own, &got);
  EXPECT(own == 2 && got == 3, "the points stand: %u and %u", own, got);
  quitstage::WritePoints(table.data() - 0x82933588u, {{u8(self), 2}}, u8(self));
  round(40, &own, &got);
  EXPECT(got == 0, "a player the points leave out has none: %u", got);
  quitstage::NewRound();
  round(41, &own, &got);
  EXPECT(own == own0 && got == 41, "the next stage: %u and %u", own, got);
}

int main() {
  {
    PPCContext c{};
    EXPECT(&Gpr(c, 31) == &c.r31 && &Fpr(c, 31) == &c.f31, "register file layout");
  }
  TestEquivalence();
  TestWide();
  TestWholeValues();
  TestRecordsMapper();
  TestStandIn();
  TestStandingPoints();
  if (g_fail) {
    std::printf("test_netpos_player: %d FAILED\n", g_fail);
    return 1;
  }
  std::printf("test_netpos_player: ok\n");
  return 0;
}
