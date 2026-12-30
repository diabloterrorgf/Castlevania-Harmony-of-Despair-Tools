// openhod: the loadout message with u32 ids (src/hod/net/ports_loadout.cpp, loadout_wire.h; row
// T-recomp-fork-moveslots-net) against copies of the generated originals (gen/loadout_net.inc: sub_8245F528 send,
// sub_8245F690 receive).
//
// - stock equivalence: for loadouts of stock ids (< 0x10000) and stats with every kind of float the ability block
//   meets (fractions, negatives, past a byte, past s32, NaN), the port's message holds the same 15 (slot, id) pairs and
//   byte for byte the same ability block as the generated message; and the ported receive, given the port's message,
//   makes exactly the generated receive's calls (the item checks with the character id, the hands' Bare Knuckles
//   fallback, every slot set or clear, the ability apply) with the same arguments, in the same order, and leaves the
//   remote copy's stats object the same;
// - wide: an extension id (>= 0x10000) in any slot crosses whole and reaches the check and the setter;
// - the seams: extra slots and the active set go out and come back (sent after the 15 stock slots); with no apply
//   seam they are counted, not applied; more than one message holds go in further parts, and all arrive;
// - malformed: another format byte or a zero count applies nothing; Count() checks the length when it is given.
#include "gen_harness.h"

#include <climits>
#include <cmath>
#include <limits>
#include <random>
#include <string>
#include <vector>

#include "../net/loadout_wire.h"
#include "../net/ports_loadout.h"

using gen_harness::GuestMem;
namespace lo = hod::net::loadout;

GEN_FUNC(sub_8245F528);
GEN_FUNC(sub_8245F690);

#define FAKE(name) extern "C" REX_FUNC(name)
FAKE(__savegprlr_24);
FAKE(__savegprlr_28);
FAKE(__restgprlr_24);
FAKE(__restgprlr_28);
FAKE(rexshim_memcpy);
FAKE(sub_825FC4B0);
FAKE(sub_825FC588);
FAKE(sub_82441518);
FAKE(sub_823C98B0);
FAKE(sub_8245A400);
FAKE(sub_8245A7D0);
FAKE(sub_8245B008);
// the ports under test
FAKE(sub_8245F528);
FAKE(sub_8245F690);

#include "gen/loadout_net.inc"

namespace {

// ---- fake guest layout
constexpr u32 kConstBase = 0x828F0000, kConstSize = 0x10000;  // the heap pointer 828F57A4
constexpr u32 kHeapPtr = 0x828F57A4;
constexpr u32 kHeap = 0x40000000, kHeapSize = 0x00100000;
constexpr u32 kStack = 0x70000000, kStackSize = 0x10000;
constexpr u32 kData = 0x60000000, kDataSize = 0x00100000;
constexpr u32 kAllocNext = 0x828F0000;  // (outside the compared player data)
// a player: +2504 Loadout, +2340 character object (+0 its vtable: +336 stats, +576 character id)
constexpr u32 kPlayer = 0x60000000, kRemote = 0x60010000;
constexpr u32 kLoadoutOff = 0x8000, kCharOff = 0x9000, kVtOff = 0x9100, kStatsOff = 0xA000;
constexpr u32 kFnStats = 0x82000100, kFnChar = 0x82000200;

u32 F2U(float f) {
  u32 u;
  std::memcpy(&u, &f, 4);
  return u;
}
u32 R32(u8* b, u32 a) { return __builtin_bswap32(*reinterpret_cast<u32*>(b + a)); }
u64 R64(u8* b, u32 a) { return __builtin_bswap64(*reinterpret_cast<u64*>(b + a)); }
void W32(u8* b, u32 a, u32 v) { *reinterpret_cast<u32*>(b + a) = __builtin_bswap32(v); }
void W64(u8* b, u32 a, u64 v) { *reinterpret_cast<u64*>(b + a) = __builtin_bswap64(v); }
void WF(u8* b, u32 a, float f) { W32(b, a, F2U(f)); }

PPCRegister& Gpr(PPCContext& c, int n) { return (&c.r14)[n - 14]; }
void SaveGpr(PPCContext& c, u8* b, int first) {
  for (int r = first; r <= 31; ++r) W64(b, c.r1.u32 - 8 * (32 - r) - 8, Gpr(c, r).u64);
  W32(b, c.r1.u32 - 8, c.r12.u32);
}
void RestGpr(PPCContext& c, u8* b, int first) {
  for (int r = first; r <= 31; ++r) Gpr(c, r).u64 = R64(b, c.r1.u32 - 8 * (32 - r) - 8);
  c.lr = R32(b, c.r1.u32 - 8);
}

// What the code under test did: a call log and the last message sent.
std::vector<std::string> g_log;
std::vector<u8> g_sent;
std::vector<std::vector<u8>> g_parts;  // every message of the last send
u32 g_sent_type = 0, g_sent_dest = 0;
u32 g_character = 3;          // what vt+576 answers
u32 g_refuse_mod = 5;         // sub_823C98B0 refuses an id with id % g_refuse_mod == 1
bool g_knuckles_ok = true;    // whether 172 passes the check

void Log(const char* what, u32 a, u32 b = 0, u32 c = 0) {
  char s[96];
  std::snprintf(s, sizeof s, "%s %08X %08X %08X", what, a, b, c);
  g_log.push_back(s);
}

}  // namespace

#define SAVE_REST(N)                                               \
  extern "C" REX_FUNC(__savegprlr_##N) { SaveGpr(ctx, base, N); } \
  extern "C" REX_FUNC(__restgprlr_##N) { RestGpr(ctx, base, N); }
SAVE_REST(24)
SAVE_REST(28)
extern "C" REX_FUNC(rexshim_memcpy) { std::memmove(base + ctx.r3.u32, base + ctx.r4.u32, ctx.r5.u32); }
extern "C" REX_FUNC(sub_825FC4B0) {
  const u32 at = R32(base, kAllocNext);
  W32(base, kAllocNext, at + ((ctx.r4.u32 + 0xFF) & ~0xFFu) + 0x100);
  ctx.r3.u64 = at;
}
extern "C" REX_FUNC(sub_825FC588) { Log("free", 0); }
extern "C" REX_FUNC(sub_82441518) {
  g_sent_type = ctx.r3.u32;
  g_sent_dest = ctx.r6.u32;
  g_sent.assign(base + ctx.r4.u32, base + ctx.r4.u32 + (ctx.r5.u32 & 0xFFFF));
  g_parts.push_back(g_sent);
}
extern "C" REX_FUNC(sub_823C98B0) {
  const u32 id = ctx.r3.u32, ch = ctx.r4.u32;
  Log("check", id, ch);
  const bool ok = id == 172 ? g_knuckles_ok : (id % g_refuse_mod) != 1;
  ctx.r3.u64 = ok ? 0x101 : 0x100;  // (the caller keeps the low byte)
}
extern "C" REX_FUNC(sub_8245A400) {
  Log("set", ctx.r3.u32, ctx.r4.u32, ctx.r5.u32);
  W32(base, ctx.r3.u32 + 4 * (ctx.r5.u32 & 0xFF), ctx.r4.u32);
}
extern "C" REX_FUNC(sub_8245A7D0) {
  Log("clear", ctx.r3.u32, ctx.r4.u32);
  W32(base, ctx.r3.u32 + 4 * (ctx.r4.u32 & 0xFF), 0);
}
extern "C" REX_FUNC(sub_8245B008) {
  Log("abilities", ctx.r3.u32, ctx.r4.u32);
  for (u32 o = 20; o < 44 + 4 * 44; o += 4) Log("  stat", o, R32(base, ctx.r4.u32 + o));
}

namespace {

REX_FUNC(FakeStats) { ctx.r3.u64 = ctx.r3.u32 - kCharOff + kStatsOff; }
REX_FUNC(FakeCharacter) {
  Log("char?", ctx.r3.u32);
  ctx.r3.u64 = g_character;
}
PPCFunc* Resolve(u32 a) {
  if (a == kFnStats) return &FakeStats;
  if (a == kFnChar) return &FakeCharacter;
  return nullptr;
}

PPCContext Ctx() { return gen_harness::NewContext(kStack + kStackSize - 0x200); }

void SetupPlayer(u8* b, u32 p, bool char_obj) {
  W32(b, p + 2504, p + kLoadoutOff);
  W32(b, p + 2340, char_obj ? p + kCharOff : 0);
  W32(b, p + kCharOff, p + kVtOff);
  W32(b, p + kVtOff + 336, kFnStats);
  W32(b, p + kVtOff + 576, kFnChar);
}

void Setup(GuestMem& m) {
  u8* b = m.base();
  m.Map(kConstBase, kConstSize);
  m.Map(kHeap, kHeapSize);
  m.Map(kStack, kStackSize);
  m.Map(kData, kDataSize);
  W32(b, kHeapPtr, 0x0BADF00D);
  W32(b, kAllocNext, kHeap);
  SetupPlayer(b, kPlayer, true);
  SetupPlayer(b, kRemote, true);
}

// What the game's own items give: whole numbers that a signed byte holds.
void FillStockStats(u8* b, u32 p, std::mt19937& rng) {
  const u32 s = p + kStatsOff;
  W32(b, s + 20, rng() & 0xFF);
  b[s + 24] = u8(rng() % 3);
  for (u32 o = 28; o < 44 + 4 * 44; o += 4) WF(b, s + o, static_cast<float>(static_cast<int>(rng() % 256) - 128));
}
// The stats floats the ability block is built from.
void FillStats(u8* b, u32 p, std::mt19937& rng) {
  const u32 s = p + kStatsOff;
  const float odd[] = {0.0f, -0.0f, 0.99f, -0.99f, 1.5f, -1.5f, 127.9f, 128.0f, 255.0f, 256.0f, -128.0f, -129.0f,
                       300.7f, -300.7f, 3e9f, -3e9f, 2147483520.0f, std::numeric_limits<float>::quiet_NaN(),
                       std::numeric_limits<float>::infinity(), -std::numeric_limits<float>::infinity()};
  W32(b, s + 20, rng());
  b[s + 24] = u8(rng() % 3);
  for (u32 o = 28; o < 44 + 4 * 44; o += 4) {
    const u32 r = rng() % 4;
    const float f = r == 0 ? odd[rng() % (sizeof odd / sizeof odd[0])]
                           : static_cast<float>(static_cast<int>(rng() % 600) - 300) / (r == 1 ? 1.0f : 3.0f);
    WF(b, s + o, f);
  }
}

void FillLoadout(u8* b, u32 p, std::mt19937& rng, bool wide) {
  for (u32 i = 0; i < 15; ++i) {
    u32 id = 0;
    const u32 r = rng() % 6;
    if (r == 0) id = 0;
    else if (wide && r == 1) id = 0x10000 + ((3 + rng() % 13) << 20) + (rng() % 50);
    else id = 1 + rng() % 8330;
    W32(b, p + kLoadoutOff + 4 * i, id);
  }
}

std::vector<u8> SendWith(u8* b, bool port) {
  g_parts.clear();
  g_sent.clear();
  PPCContext c = Ctx();
  c.r3.u64 = kPlayer;
  (port ? sub_8245F528 : gen_sub_8245F528)(c, b);
  return g_sent;
}

std::vector<std::string> ReceiveWith(u8* b, bool port, const std::vector<u8>& msg) {
  g_log.clear();
  const u32 at = kData + 0x80000;
  std::memcpy(b + at, msg.data(), msg.size());
  PPCContext c = Ctx();
  c.r3.u64 = kRemote;
  c.r4.u64 = at;
  c.r5.u64 = msg.size();  // (the fork's stage task passes the queued length; the original ignores r5)
  (port ? sub_8245F690 : gen_sub_8245F690)(c, b);
  return g_log;
}

// The seams' test doubles.
std::vector<lo::SlotItem> g_extra_out;
uint16_t g_set_out = 0;
lo::Extra g_extra_in;
lo::Assembly g_remote_in;
int g_applies = 0;
void ReadSeam(PPCContext&, uint8_t*, uint32_t player, uint32_t loadout, lo::Extra* out) {
  EXPECT(player == kPlayer && loadout == kPlayer + kLoadoutOff, "ReadExtra got player %08X loadout %08X", player,
         loadout);
  out->slots = g_extra_out;
  out->active_set = g_set_out;
}
void ApplySeam(PPCContext&, uint8_t*, uint32_t player, uint32_t loadout, const lo::Extra& in) {
  EXPECT(player == kRemote && loadout == kRemote + kLoadoutOff, "ApplyExtra got player %08X loadout %08X", player,
         loadout);
  g_extra_in = in;
  g_remote_in.Take(in.serial, in.part, in.active_set, in.slots);
  ++g_applies;
}

}  // namespace

int main() {
  gen_harness::g_resolve = &Resolve;

  // ---- stock equivalence
  int rounds = 0;
  u32 sent = 0;  // (the loadouts the port sent: their numbers)
  for (u32 seed = 1; seed <= 400; ++seed) {
    GuestMem a, p;
    Setup(a);
    Setup(p);
    std::mt19937 rng(seed);
    FillStockStats(a.base(), kPlayer, rng);
    FillLoadout(a.base(), kPlayer, rng, false);
    // the remote copy's own state before the message (both the same)
    FillStats(a.base(), kRemote, rng);
    FillLoadout(a.base(), kRemote, rng, false);
    p.CopyFrom(a);
    g_character = seed % 7;
    g_refuse_mod = 3 + seed % 5;
    g_knuckles_ok = (seed % 4) != 0;

    const std::vector<u8> stock = SendWith(a.base(), false);
    const std::vector<u8> ours = SendWith(p.base(), true);
    EXPECT(stock.size() == 110 && g_sent_type == 2 && g_sent_dest == 0xFFFFFFFFu, "seed %u: stock send", seed);
    EXPECT(ours.size() == lo::SizeFor(15) && g_sent_type == 2 && g_sent_dest == 0xFFFFFFFFu,
           "seed %u: port send size %zu", seed, ours.size());
    if (ours.size() != lo::SizeFor(15) || stock.size() != 110) continue;
    EXPECT(lo::Count(ours.data(), static_cast<u32>(ours.size())) == 15 && lo::ActiveOf(ours.data()) == 0 &&
               lo::PartOf(ours.data()) == 0 && g_parts.size() == 1 && lo::SerialOf(ours.data()) == uint8_t(sent++),
           "seed %u: header", seed);
    {
      u8 cut[50] = {ours[lo::kAbilityAt + 3], ours[lo::kAbilityAt + 7]};
      for (u32 i = 0; i < 48; ++i) {
        const u8* q = ours.data() + lo::kAbilityAt + 8 + 4 * i;
        const u32 u = u32(q[0]) << 24 | u32(q[1]) << 16 | u32(q[2]) << 8 | q[3];
        float f;
        std::memcpy(&f, &u, 4);
        cut[2 + i] = u8(int(f));
      }
      EXPECT(std::memcmp(cut, stock.data() + 60, 50) == 0, "seed %u: ability block differs", seed);
    }
    for (u32 i = 0; i < 15; ++i) {
      const u32 w = (u32(stock[4 * i]) << 24) | (u32(stock[4 * i + 1]) << 16) | (u32(stock[4 * i + 2]) << 8) |
                    stock[4 * i + 3];
      EXPECT(lo::SlotAt(ours.data(), i) == (w & 0xFFFF) && lo::IdAt(ours.data(), i) == (w >> 16),
             "seed %u: slot %u: stock word %08X, port slot %u id %08X", seed, i, w, lo::SlotAt(ours.data(), i),
             lo::IdAt(ours.data(), i));
    }
    const auto la = ReceiveWith(a.base(), false, stock);
    const auto lp = ReceiveWith(p.base(), true, ours);
    EXPECT(la == lp, "seed %u: the receive's calls differ (%zu vs %zu)", seed, la.size(), lp.size());
    if (la != lp)
      for (size_t i = 0; i < std::max(la.size(), lp.size()); ++i) {
        const std::string x = i < la.size() ? la[i] : "-", y = i < lp.size() ? lp[i] : "-";
        if (x != y) {
          std::printf("  first difference at %zu: gen [%s] port [%s]\n", i, x.c_str(), y.c_str());
          break;
        }
      }
    const u32 d = GuestMem::FirstDiff(a, p, kData, 0x80000);  // (the players; the message copies differ by form)
    EXPECT(d == 0, "seed %u: memory differs at %08X", seed, d);
    ++rounds;
  }
  EXPECT(rounds == 400, "only %d rounds compared", rounds);

  // ---- no Loadout, or no player: nothing sent or applied
  {
    GuestMem p;
    Setup(p);
    W32(p.base(), kPlayer + 2504, 0);
    EXPECT(SendWith(p.base(), true).empty(), "a player without a Loadout sent a message");
    PPCContext c = Ctx();
    c.r3.u64 = 0;
    g_sent.clear();
    sub_8245F528(c, p.base());
    EXPECT(g_sent.empty(), "player 0 sent a message");
    W32(p.base(), kRemote + 2504, 0);
    const std::vector<u8> msg(lo::SizeFor(15), 0);
    EXPECT(ReceiveWith(p.base(), true, msg).empty(), "a remote without a Loadout was applied");
  }

  // ---- ability values of any size arrive as they are (B-fork-online-ability-over-127); what is no number is 0
  for (float v : {127.0f, 128.0f, -129.0f, 1000.0f, 30000.0f, -30000.0f, 1e9f, 0.5f, std::numeric_limits<float>::quiet_NaN(),
                  std::numeric_limits<float>::infinity()}) {
    GuestMem p;
    Setup(p);
    u8* b = p.base();
    std::mt19937 rng(9);
    FillStockStats(b, kPlayer, rng);
    FillStockStats(b, kRemote, rng);
    FillLoadout(b, kPlayer, rng, false);
    for (u32 i = 0; i < 48; i += 3) WF(b, kPlayer + kStatsOff + 28 + 4 * i, v);
    g_refuse_mod = 1u << 30;
    ReceiveWith(b, true, SendWith(b, true));
    for (u32 i = 0; i < 48; ++i) {
      const u32 at = kStatsOff + 28 + 4 * i;
      EXPECT(R32(b, kRemote + at) == (i % 3 == 0 && !std::isfinite(v) ? 0u : R32(b, kPlayer + at)), "ability float %u of %g", i, v);
    }
    EXPECT(R32(b, kRemote + kStatsOff + 20) == (R32(b, kPlayer + kStatsOff + 20) & 0xFF), "the count at +20");
    EXPECT(b[kRemote + kStatsOff + 24] == (b[kPlayer + kStatsOff + 24] != 0), "the flag at +24");
  }

  // ---- wide: extension ids cross whole
  {
    GuestMem p;
    Setup(p);
    u8* b = p.base();
    std::mt19937 rng(77);
    FillStats(b, kPlayer, rng);
    for (u32 i = 0; i < 15; ++i) W32(b, kPlayer + kLoadoutOff + 4 * i, i == 4 ? 0 : 0x10000 + (7u << 20) + i * 3);
    g_character = 2;
    g_refuse_mod = 1u << 30;  // (nothing refused)
    const auto msg = SendWith(b, true);
    for (u32 i = 0; i < 15; ++i)
      EXPECT(lo::IdAt(msg.data(), i) == R32(b, kPlayer + kLoadoutOff + 4 * i), "wide: slot %u id %08X", i,
             lo::IdAt(msg.data(), i));
    const auto log = ReceiveWith(b, true, msg);
    for (u32 i = 0; i < 15; ++i)
      EXPECT(R32(b, kRemote + kLoadoutOff + 4 * i) == R32(b, kPlayer + kLoadoutOff + 4 * i),
             "wide: remote slot %u is %08X", i, R32(b, kRemote + kLoadoutOff + 4 * i));
    bool checked_wide = false;
    for (const auto& s : log) checked_wide |= s.rfind("check 00710006", 0) == 0;
    EXPECT(checked_wide, "wide: the check was not asked with the whole id");
  }

  // ---- the seams: extra slots and the active set
  {
    GuestMem p;
    Setup(p);
    u8* b = p.base();
    std::mt19937 rng(5);
    FillStats(b, kPlayer, rng);
    FillLoadout(b, kPlayer, rng, true);
    g_refuse_mod = 1u << 30;
    lo::ResetStats();
    g_extra_out = {{15, 0x10000 + (4u << 20) + 9}, {16, 2200}, {19, 0}};
    g_set_out = 2;
    // no seams: 15 slots, set 0
    auto msg = SendWith(b, true);
    EXPECT(lo::Count(msg.data(), u32(msg.size())) == 15 && lo::ActiveOf(msg.data()) == 0, "no read seam: extras were sent");
    lo::SetExtraSeams(&ReadSeam, nullptr);
    msg = SendWith(b, true);
    EXPECT(lo::Count(msg.data(), u32(msg.size())) == 18 && lo::ActiveOf(msg.data()) == 2 && msg.size() == lo::SizeFor(18),
           "read seam: count %u set %u", lo::Count(msg.data(), u32(msg.size())), msg.empty() ? 0 : lo::ActiveOf(msg.data()));
    for (u32 i = 0; i < 15; ++i) EXPECT(lo::SlotAt(msg.data(), i) == i, "read seam: entry %u slot", i);
    for (u32 i = 0; i < 3; ++i)
      EXPECT(lo::SlotAt(msg.data(), 15 + i) == g_extra_out[i].slot && lo::IdAt(msg.data(), 15 + i) == g_extra_out[i].id,
             "read seam: extra %u", i);
    ReceiveWith(b, true, msg);
    EXPECT(lo::Stats().extra_ignored == 3 && g_applies == 0, "no apply seam: extras not counted as ignored");
    lo::SetExtraSeams(&ReadSeam, &ApplySeam);
    ReceiveWith(b, true, msg);
    EXPECT(g_applies == 1 && g_extra_in.active_set == 2 && g_extra_in.slots.size() == 3, "apply seam: %d applies",
           g_applies);
    for (u32 i = 0; i < 3 && i < g_extra_in.slots.size(); ++i)
      EXPECT(g_extra_in.slots[i].slot == g_extra_out[i].slot && g_extra_in.slots[i].id == g_extra_out[i].id,
             "apply seam: extra %u", i);
    for (u32 i = 0; i < 15; ++i)
      EXPECT(R32(b, kRemote + kLoadoutOff + 4 * i) == R32(b, kPlayer + kLoadoutOff + 4 * i), "seams: stock slot %u", i);
    // more than one message holds: parts, each within the session's limit, and everything arrives. 116: 30 skill sets
    // (29 stored, 4 skills each); 86 and 87: the first part full, and one over; 70000: slots past 16 bits
    EXPECT(lo::MaxEntries(0) == 101 && lo::MaxEntries(1) == 126, "a part holds %u, then %u", lo::MaxEntries(0),
           lo::MaxEntries(1));
    for (const u32 n : {86u, 87u, 116u, 86u + 126u, 87u + 126u, 1000u}) {
      g_extra_out.clear();
      for (u32 i = 0; i < n; ++i) g_extra_out.push_back({(n == 1000 ? 70000 : 0x100) + i, 0x10000 + i});
      g_set_out = static_cast<uint16_t>(n + 300);
      SendWith(b, true);
      const auto parts = g_parts;
      const u32 want = n <= 86 ? 1 : 1 + (n - 86 + 125) / 126;
      EXPECT(parts.size() == want, "%u extras: %zu parts, not %u", n, parts.size(), want);
      g_remote_in = lo::Assembly{};
      const int before = g_applies;
      for (u32 k = 0; k < parts.size(); ++k) {
        const auto& m = parts[k];
        EXPECT(m.size() <= lo::kMaxLen && m.size() >= lo::kMinLen && lo::Count(m.data(), u32(m.size())) != 0 &&
                   lo::PartOf(m.data()) == k && lo::SerialOf(m.data()) == lo::SerialOf(parts[0].data()),
               "%u extras: part %u", n, k);
        const auto log = ReceiveWith(b, true, m);
        EXPECT(k == 0 ? !log.empty() : log.empty(), "%u extras: part %u made %zu calls", n, k, log.size());
      }
      EXPECT(g_applies - before == int(want) && g_remote_in.active == g_set_out, "%u extras: active set %u", n,
             g_remote_in.active);
      bool same = g_remote_in.slots.size() == n;
      for (u32 i = 0; same && i < n; ++i)
        same = g_remote_in.slots[i].slot == g_extra_out[i].slot && g_remote_in.slots[i].id == g_extra_out[i].id;
      EXPECT(same, "%u extras: %zu arrived, or others", n, g_remote_in.slots.size());
      for (u32 i = 0; i < 15; ++i)
        EXPECT(R32(b, kRemote + kLoadoutOff + 4 * i) == R32(b, kPlayer + kLoadoutOff + 4 * i), "parts: stock slot %u", i);
      // a lost part, a part twice, and a part of another loadout: the slots after the gap stay out, nothing is mixed
      if (parts.size() >= 3) {
        g_remote_in = lo::Assembly{};
        ReceiveWith(b, true, parts[0]);
        ReceiveWith(b, true, parts[2]);
        EXPECT(g_remote_in.slots.size() == 86, "a part after a gap was taken");
        ReceiveWith(b, true, parts[1]);
        ReceiveWith(b, true, parts[1]);
        EXPECT(g_remote_in.slots.size() == 86 + 126, "a part was taken twice");
        auto other = parts[2];
        ++other[1];
        ReceiveWith(b, true, other);
        EXPECT(g_remote_in.slots.size() == 86 + 126, "another loadout's part was taken");
        ReceiveWith(b, true, parts[0]);
        EXPECT(g_remote_in.slots.size() == 86, "part 0 did not start over");
      }
    }
    // what skill sets send (sets.h ForWire, T-recomp-fork-loadout-parts-pace): a high active set and no extra slots, one
    // message, so nothing of the player's waits behind loadout parts
    g_extra_out.clear();
    g_set_out = 939;
    SendWith(b, true);
    EXPECT(g_parts.size() == 1 && lo::Count(g_parts[0].data(), u32(g_parts[0].size())) == 15 &&
               lo::ActiveOf(g_parts[0].data()) == 939,
           "active set only: %zu parts", g_parts.size());
    // a stock slot missing from the message is cleared; a duplicate's last entry wins
    g_extra_out.clear();
    g_set_out = 0;
    msg = SendWith(b, true);
    msg[lo::EntriesAt(0) + lo::kEntryBytes * 3 + 3] = 2;  // (entry 3 now names slot 2: slot 3 has no entry, slot 2 gets entry 3's id)
    const u32 id3 = lo::IdAt(msg.data(), 3);
    for (u32 i = 0; i < 15; ++i) W32(b, kRemote + kLoadoutOff + 4 * i, 0xEEEE);
    ReceiveWith(b, true, msg);
    EXPECT(R32(b, kRemote + kLoadoutOff + 12) == 0, "missing slot 3 not cleared");
    EXPECT(R32(b, kRemote + kLoadoutOff + 8) == id3, "duplicate slot 2: %08X", R32(b, kRemote + kLoadoutOff + 8));
    lo::SetExtraSeams(nullptr, nullptr);
  }

  // ---- malformed
  {
    GuestMem p;
    Setup(p);
    u8* b = p.base();
    lo::ResetStats();
    std::vector<u8> msg(lo::SizeFor(15), 0);
    msg[0] = lo::kFormat + 1;
    msg[3] = 15;
    EXPECT(ReceiveWith(b, true, msg).empty() && lo::Stats().malformed == 1, "another format was applied");
    msg[0] = lo::kFormat;
    msg[3] = 0;
    EXPECT(ReceiveWith(b, true, msg).empty() && lo::Stats().malformed == 2, "count 0 was applied");
    msg[2] = 0x01;  // (count 256: more than the bytes)
    EXPECT(ReceiveWith(b, true, msg).empty() && lo::Stats().malformed == 3, "count 256 was applied");
    msg[2] = 0;
    msg[3] = 15;
    {  // (a queued copy shorter than its count says: never read past it)
      const std::vector<u8> cut(msg.begin(), msg.end() - lo::kEntryBytes);
      EXPECT(ReceiveWith(b, true, cut).empty() && lo::Stats().malformed == 4, "a cut message was applied");
      const std::vector<u8> tiny(msg.begin(), msg.begin() + 40);
      EXPECT(ReceiveWith(b, true, tiny).empty() && lo::Stats().malformed == 5, "a 40-byte message was applied");
    }
    EXPECT(lo::Count(msg.data(), u32(msg.size())) == 15, "Count of a good message");
    EXPECT(lo::Count(msg.data(), u32(msg.size()) - 1) == 0 && lo::Count(msg.data(), u32(msg.size()) + lo::kEntryBytes) == 0,
           "Count accepted a wrong length");
    EXPECT(lo::Count(msg.data(), 207) == 0 && lo::Count(msg.data(), 8) == 0 && lo::Count(nullptr, 0) == 0, "Count of a short or null message");
    EXPECT(lo::Count(msg.data(), 0) == 0, "Count with no length");
    const std::vector<u8> old(54 + 6 * 15, 1);  // (the form of protocol 3 to 14)
    EXPECT(lo::Count(old.data(), u32(old.size())) == 0, "Count took the form before this one");
  }

  if (g_fail) {
    std::printf("test_loadout_net: %d failed\n", g_fail);
    return 1;
  }
  std::printf("test_loadout_net: all passed (%d stock rounds)\n", rounds);
  return 0;
}
