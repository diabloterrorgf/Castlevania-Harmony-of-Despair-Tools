// openhod: a newcomer who is lost while the host adds it (src/online/game/memberlost_game.cpp, B-fork-rejoin-lockout and
// B-fork-rejoin-member-thrown-out). Runs the library's own start-an-add, commit and link-end functions (copies of the
// originals); what they call is a fake here that counts. The whole library ran in a simulator when the fixes were made:
// see the bugs' rows.
#include "../../online/game/memberlost.h"
#include "gen_harness.h"

#define CALLS(X)                                                                                                  \
  X(__savegprlr_20) X(__restgprlr_20) X(sub_827A55E0) X(sub_827A17D8) X(sub_827A1BF0) X(sub_827A1870)              \
  X(sub_82792D88) X(sub_827A53F0)                                                                                 \
  X(__savegprlr_26) X(__restgprlr_26) X(__savegprlr_27) X(__restgprlr_27) X(rexshim_memcpy) X(sub_82752BF0)       \
  X(sub_82792B10) X(sub_82792E38) X(sub_82793A78) X(sub_82793FC8) X(sub_82794020) X(sub_827962A8) X(sub_82797480) \
  X(sub_82797780) X(sub_82799450) X(sub_82799728) X(sub_82799D90) X(sub_8279D1E0) X(sub_827A12D8) X(sub_827A2D40) \
  X(sub_827A2D98) X(sub_827A2E68) X(sub_827A3100) X(sub_827A3990) X(sub_827A3CA0) X(sub_827A4588) X(sub_827A4F68) \
  X(sub_827A5210) X(sub_8279B5E8)
#define DECLARE(name) extern "C" REX_FUNC(name);
CALLS(DECLARE)

#include "gen/memberlost.inc"

static bool g_started = true;
namespace online::vnet {
bool Started() { return g_started; }
}  // namespace online::vnet

namespace {
constexpr u32 kSession = 0x40000000, kPlayer = 0x40002000, kAdd = 0x40003000, kStack = 0x40010000, kMessage = 0x40004000;
constexpr u32 kPlaces = 6;
constexpr u32 kPlayerId = 0x402, kOwnId = 0x100;
int g_removals = 0, g_linkends = 0, g_drops = 0, g_frees = 0;
u32 g_removed_id = 0, g_error = 0;
int g_told = 0;                     // "this player is gone" to the members
u32 g_told_flags = 0, g_told_id = 0;
u32 g_answer = 0;                   // the host's own answer to an add: 0 or why it fails
std::vector<u32> g_table;           // the players' table when that answer is given
}  // namespace

#define FAKE(name) extern "C" REX_FUNC(name)
FAKE(__savegprlr_20) { gen___savegprlr_20(ctx, base); }
FAKE(__restgprlr_20) { gen___restgprlr_20(ctx, base); }
FAKE(__savegprlr_26) { gen___savegprlr_26(ctx, base); }
FAKE(__restgprlr_26) { gen___restgprlr_26(ctx, base); }
FAKE(__savegprlr_27) { gen___savegprlr_27(ctx, base); }
FAKE(__restgprlr_27) { gen___restgprlr_27(ctx, base); }
FAKE(sub_8279B5E8) { ++g_linkends; gen_sub_8279B5E8(ctx, base); }
FAKE(__imp__sub_8279D4B8) { gen_sub_8279D4B8(ctx, base); }
FAKE(__imp__sub_82793B78) { gen_sub_82793B78(ctx, base); }
#define RETURNS_0(name) FAKE(name) { ctx.r3.u64 = 0; }
RETURNS_0(sub_82752BF0) RETURNS_0(sub_82792B10) RETURNS_0(sub_82792E38) RETURNS_0(sub_82793A78)
RETURNS_0(sub_82794020) RETURNS_0(sub_82799728) RETURNS_0(sub_827A4588)
RETURNS_0(sub_827A2D98)                                             // no removal of this player is running
FAKE(sub_827962A8) { REX_STORE_U32(ctx.r4.u32 + 288, REX_LOAD_U32(ctx.r4.u32 + 288) & ~0x40000000u); }
FAKE(sub_8279D1E0) { ++g_drops; ctx.r3.u64 = 0; }
FAKE(sub_82799D90) { ++g_frees; }
FAKE(sub_827A3990) {  // starts an operation: kind r7 (2 = remove a player), its data at r8
  g_removals += ctx.r7.u32 == 2;
  g_removed_id = REX_LOAD_U32(ctx.r8.u32);
  ctx.r3.u64 = g_error;
}
// starting an add: the introduction's message is made and sent
FAKE(sub_827A55E0) { REX_STORE_U32(kMessage + 4, 2); ctx.r3.u64 = kMessage; }
FAKE(sub_827A17D8) { REX_STORE_U32(ctx.r3.u32 + 4, 0); }
RETURNS_0(sub_827A1BF0) RETURNS_0(sub_827A1870) RETURNS_0(sub_82792D88) RETURNS_0(sub_827A53F0)
FAKE(rexshim_memcpy) { std::memcpy(base + ctx.r3.u32, base + ctx.r4.u32, ctx.r5.u32); }
FAKE(sub_82797780) {
  ++g_told;
  g_told_flags = REX_LOAD_U32(ctx.r4.u32 + 288), g_told_id = REX_LOAD_U32(ctx.r4.u32 + 60);
  ctx.r3.u64 = 0;
}
FAKE(__imp__sub_827A3CA0) {
  g_answer = ctx.r5.u32;
  g_table.clear();
  for (u32 k = 0; k < kPlaces; ++k) g_table.push_back(REX_LOAD_U32(kSession + 400 + 4 * k));
  ctx.r3.u64 = 0;
}
#define NOT_REACHED(name) \
  FAKE(name) { std::printf("FAIL: %s called\n", #name); std::abort(); }
NOT_REACHED(sub_82793FC8) NOT_REACHED(sub_82797480)
NOT_REACHED(sub_82799450) NOT_REACHED(sub_827A2D40) NOT_REACHED(sub_827A2E68) NOT_REACHED(sub_827A3100)
NOT_REACHED(sub_827A4F68) NOT_REACHED(sub_827A5210) NOT_REACHED(sub_827A12D8)

extern "C" REX_FUNC(sub_8279D4B8);  // the hooks
extern "C" REX_FUNC(sub_82793B78);

int main() {
  gen_harness::GuestMem m;
  m.Map(kSession, 0x20000);
  // one commit: the player's flags before it, whether this PC is the host, why the add failed (0: it didn't)
  struct Result { u32 r3, flags, refs; };
  const auto commit = [&](u32 flags, bool host = true, u32 failed = 0, PPCFunc* f = sub_8279D4B8) {
    g_removals = g_linkends = g_drops = g_frees = 0, g_removed_id = 0;
    m.W32(kSession + 24, host ? kOwnId : 0x201), m.W32(kSession + 28, kOwnId), m.W32(kSession + 148, 1);
    m.W32(kSession + 156, 2), m.W32(kSession + 196, 1), m.W32(kSession + 396, host ? 0x40000000 : 0);
    m.W32(kPlayer, 4), m.W32(kPlayer + 60, kPlayerId), m.W32(kPlayer + 160, 0), m.W32(kPlayer + 164, 0);
    m.W32(kPlayer + 168, 0), m.W32(kPlayer + 288, flags);
    m.W32(kAdd + 52, kPlayer), m.W32(kAdd + 36, 7);
    PPCContext c{};
    c.r1.u64 = kStack, c.msr = 0x8000;
    c.r3.u64 = kSession, c.r4.u64 = kAdd, c.r5.u64 = failed;
    f(c, m.base());
    return Result{c.r3.u32, m.R32(kPlayer + 288), m.R32(kPlayer)};
  };

  // the bug, on the library's own code: the link has ended, the commit confirms the player, no removal starts
  Result r = commit(0xC3000000, true, 0, gen_sub_8279D4B8);
  EXPECT(r.flags == 0x5B000000 && g_removals == 0, "original: flags %08X, %d removals", r.flags, g_removals);

  // the fix: one removal of that player, started by the library's own link-end function; the running removal keeps the
  // player (one reference more)
  r = commit(0xC3000000);
  EXPECT(r.r3 == 0 && r.flags == 0x5B000000 && r.refs == 5, "r3 %08X flags %08X refs %u", r.r3, r.flags, r.refs);
  EXPECT(g_linkends == 1 && g_removals == 1 && g_removed_id == kPlayerId, "%d link ends, %d removals of %X",
         g_linkends, g_removals, g_removed_id);
  EXPECT(m.R32(kSession + 156) == 3 && m.R32(kSession + 196) == 0 && g_frees == 0, "the counts stay the commit's");

  // an operation that can't start is reported to the caller, as after a link end
  g_error = 0x8007000E;
  EXPECT(commit(0xC3000000).r3 == 0x8007000E, "the error comes back");
  g_error = 0;

  // nothing more happens: a healthy newcomer; a link that is lost but not ended (its end comes later and removes the
  // player); a PC that isn't the host; an add that failed; offline
  EXPECT(commit(0xC0000000).flags == 0x50000000 && g_linkends == 0, "healthy");
  EXPECT(commit(0xC2000000).flags == 0x5A000000 && g_linkends == 0, "lost, not ended");
  EXPECT(commit(0xC3000000, false).flags == 0x5B000000 && g_linkends == 0, "not the host");
  commit(0xC2000000, true, 0x807A1011);
  EXPECT(g_linkends == 0 && g_drops == 1, "failed add, link not ended");
  commit(0xC3000000, true, 0x807A1011);
  EXPECT(g_linkends == 0 && g_frees == 1, "failed add, link ended: the commit frees the player itself");

  // starting an add. The table: the host and one older member; the add's number, the lost flag, and the numbers given out
  const auto place = [&](u32 k) { return kSession + 400 + 4 * k; };
  const auto table = [&](std::vector<u32> taken) {
    m.W32(kSession + 160, kPlaces);
    m.W32(kSession + 184, 0);
    for (u32 k = 0; k < kPlaces; ++k) m.W32(place(k), k < taken.size() ? taken[k] : 0);
  };
  const auto start = [&](u32 operation, bool lost, PPCFunc* f = sub_82793B78) {
    g_told = 0, g_told_flags = 0, g_answer = 1;
    m.W32(kPlayer, 4), m.W32(kPlayer + 60, 0), m.W32(kPlayer + 64, 0);
    m.W32(kPlayer + 288, lost ? 0x82000000 : 0x80000000);
    m.W32(kAdd + 36, operation), m.W32(kAdd + 52, kPlayer);
    PPCContext c{};
    c.r1.u64 = kStack, c.msr = 0x8000;
    c.r3.u64 = kSession, c.r4.u64 = kAdd;
    f(c, m.base());
    return m.R32(kPlayer + 60);
  };
  const auto tableIs = [&](std::vector<u32> want) {
    for (u32 k = 0; k < kPlaces; ++k)
      if (m.R32(place(k)) != (k < want.size() ? want[k] : 0)) return false;
    return true;
  };
  constexpr u32 A = 0x40005000, B = 0x40005400;  // the host and an older member, in the session's list of players
  m.W32(A + 60, kOwnId), m.W32(B + 60, 0x201);
  const auto members = [&](bool older, u32 flags = 0x40000000) {
    const u32 list = kSession + 208;
    m.W32(A + 288, 0x40000000), m.W32(B + 288, flags);
    m.W32(list, A + 4), m.W32(A + 4, older ? B + 4 : list), m.W32(B + 4, list);
  };
  commit(0xC0000000);  // (sets the session up: this PC is the host)
  members(true);

  // the original: a healthy newcomer gets the first empty place, one who is lost gets none and nobody is told
  table({A, B});
  EXPECT(start(5, false, gen_sub_82793B78) == 0x502 && tableIs({A, B, kPlayer}) && g_answer == 0, "original, healthy");
  table({A, B});
  EXPECT(start(5, true, gen_sub_82793B78) == 0 && tableIs({A, B}) && g_told == 0 && g_answer == 0x807A1011,
         "original, lost");

  // the fix: the healthy one as before; the lost one gets place and id, the members are told, the add fails as before
  table({A, B});
  EXPECT(start(5, false) == 0x502 && tableIs({A, B, kPlayer}) && g_told == 0 && m.R32(kPlayer) == 5, "healthy");
  table({A, B});
  EXPECT(start(6, true) == 0x602 && tableIs({A, B, kPlayer}) && m.R32(kPlayer) == 5, "lost: id %X", m.R32(kPlayer + 60));
  EXPECT(g_told == 1 && g_told_id == 0x602 && g_told_flags == 0xC2000000 && g_answer == 0x807A1011,
         "told %d (%X, %08X), answer %08X", g_told, g_told_id, g_told_flags, g_answer);
  table({A, B, A, A, A, A});
  EXPECT(start(6, true) == 0 && g_told == 0 && g_answer == 0x807A1005, "no place left: the original's answer");

  // an add that fails with 7 and 8 announced already (the next number is 9): they leave its place out, 9 doesn't
  const auto failed = [&](u32 operation, u32 next, u32 had = 2) {  // add `operation` had this place and fails
    const u32 id = operation << 8 | had;
    g_removals = 0;
    m.W32(kSession + 12, next), m.W32(kPlayer + 60, id), m.W32(kPlayer + 288, 0xC2000000), m.W32(kPlayer, 4);
    m.W32(kAdd + 36, operation), m.W32(kAdd + 52, kPlayer);
    PPCContext c{};
    c.r1.u64 = kStack, c.msr = 0x8000;
    c.r3.u64 = kSession, c.r4.u64 = kAdd, c.r5.u64 = 0x807A1011;
    sub_8279D4B8(c, m.base());
  };
  failed(6, 9);
  table({A, B});
  EXPECT(start(7, false) == 0x703 && tableIs({A, B, 0, kPlayer}), "7 leaves place 2 out: id %X", m.R32(kPlayer + 60));
  EXPECT(g_table == (std::vector<u32>{A, B, 0, kPlayer, 0, 0}), "the table is itself again when the add is answered");
  table({A, B});
  EXPECT(start(8, true) == 0x803 && g_told == 1, "8 too, also when it is lost: id %X", m.R32(kPlayer + 60));
  table({A, B});
  EXPECT(start(9, false) == 0x902, "9 takes it: id %X", m.R32(kPlayer + 60));
  failed(9, 10);
  table({A, B});
  EXPECT(start(10, false) == 0xA02, "nothing was announced: id %X", m.R32(kPlayer + 60));
  members(false);
  failed(10, 12, 1);
  table({A});
  EXPECT(start(11, false) == 0xB01, "the host is alone: id %X", m.R32(kPlayer + 60));
  table({A});
  EXPECT(start(12, true) == 0 && g_told == 0, "the host is alone: nobody to tell");
  members(true, 0x42000000);
  table({A, B});
  EXPECT(start(12, true) == 0 && g_told == 0, "the older member's link is lost: nobody to tell");
  members(true);
  failed(10, 13);
  online::memberlost::SessionMade();
  table({A, B});
  EXPECT(start(11, false) == 0xB02, "a new session starts without them: id %X", m.R32(kPlayer + 60));

  // offline and on a PC that isn't the host: the original
  m.W32(kSession + 24, 0x201);
  table({A, B});
  EXPECT(start(12, true) == 0 && g_told == 0, "not the host");
  m.W32(kSession + 24, kOwnId);
  g_started = false;
  table({A, B});
  EXPECT(start(12, true) == 0 && g_told == 0, "offline: start");
  commit(0xC3000000);
  EXPECT(g_linkends == 0, "offline");
  std::printf("%s: member lost while it is added (%d failures)\n", g_fail ? "FAIL" : "PASS", g_fail);
  return g_fail ? 1 : 0;
}
