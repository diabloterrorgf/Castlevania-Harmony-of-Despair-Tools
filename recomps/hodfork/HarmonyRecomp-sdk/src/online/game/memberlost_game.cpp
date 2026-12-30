// OpenHoD online: a newcomer who is lost while the host adds it (B-fork-rejoin-lockout, B-fork-rejoin-member-thrown-out).
//
// The host adds a newcomer in steps. It announces the add to the older members, who prepare the player; when its turn
// comes the host starts it (sub_82793B78) and introduces the newcomer; when all have answered it commits
// (sub_8279D4B8). The game's network library (the session code at 8279xxxx) goes wrong when the newcomer leaves or
// loses its link in between. All of this runs on the host only and uses the library's own messages.
//
// 1. The link ended before a commit that still goes through. When a confirmed member's link ends, sub_8279B5E8 starts
//    the "remove this player" operation, which every member carries out. While the newcomer is not confirmed the same
//    function gives up the add instead. But when the older members' answers win, the commit confirms a player whose
//    link is already gone. The end has been told by then and is not told again, so nobody removes that player: the host
//    keeps the dead link with the newcomer's address and ignores every later attempt to join from there. So right after
//    such a commit the library is told of the link's end once more, and starts the removal.
//
// 2. The link was lost before the host started the add. A player's id is its operation's number and the first empty
//    place in the players' table, and every PC works it out by itself. The host refuses such an add without giving it a
//    place and tells nobody, while the older members hold a place for it until they give up on it (16 s). A player who
//    is added in that time gets one id on the host and another on the older members. They never answer that player, and
//    drop the host over the first message about an id they don't know. So the newcomer gets its place and id here too,
//    and the members are told that it is gone (sub_82797780), as when the link is lost a moment later. The add then
//    fails at once on all of them. Another newcomer who is still joining ignores that message and holds the place for
//    its 16 s, as before: who comes next may have to wait for that, or join again.
//
// 3. An add that was announced before an earlier one failed: the older members prepared it while the failed one still
//    had its place, the host starts it when that place is free again: two ids again. So the host leaves that place out
//    for exactly those adds, when there is an older member. The newcomer itself refuses such an add (sub_8279E030 wants
//    the first empty place to be its own) and has to join again; without this it threw the older members out instead.
#include <rex/ppc/context.h>
#include <rex/ppc/hook.h>
#include <rex/ppc/recompiled_code.h>

#include <cstring>
#include <mutex>
#include <vector>

#include "memberlost.h"
#include "vnet.h"

REX_EXTERN(sub_8279B5E8);         // a player's link has ended (r3 session, r4 player, r5 reason, r6 1 = don't tell anyone)
REX_EXTERN(sub_82797780);         // tells the members that a player is lost (r3 session, r4 player)
REX_EXTERN(__imp__sub_8279D4B8);  // the commit of an add (r3 session, r4 operation, r5 0 or why the add failed)
REX_EXTERN(__imp__sub_82793B78);  // the host starts an add (r3 session, r4 operation)
REX_EXTERN(__imp__sub_827A3CA0);  // this PC's answer to an operation; can complete it (and others) at once

namespace {
// player +288
constexpr uint32_t kUnconfirmed = 0x80000000, kHasPlace = 0x40000000, kRemoveNow = 0x04000000, kLinkLost = 0x02000000,
                   kLinkEnded = 0x01000000;

// (session memory: far below the 0xE0000000 mirror)
uint32_t Load(const uint8_t* base, uint32_t address) {
  uint32_t v;
  std::memcpy(&v, base + address, sizeof(v));
  return __builtin_bswap32(v);
}
void Store(uint8_t* base, uint32_t address, uint32_t value) {
  value = __builtin_bswap32(value);
  std::memcpy(base + address, &value, sizeof(value));
}

struct Session {
  uint8_t* base;
  uint32_t at;
  bool IsHost() const { return Load(base, at + 24) == Load(base, at + 28); }  // own id, the host's id
  uint32_t NextOperation() const { return Load(base, at + 12); }              // the number the next announced one gets
  uint32_t Places() const { return Load(base, at + 160); }
  uint32_t Place(uint32_t k) const { return at + 400 + 4 * k; }
  bool HasOlderMember() const {  // a confirmed one besides the host, whose link isn't known to be lost
    const uint32_t list = at + 208;
    for (uint32_t e = Load(base, list); e && e != list; e = Load(base, e)) {
      const uint32_t player = e - 4;
      if (Load(base, player + 60) != Load(base, at + 28) &&
          !(Load(base, player + 288) & (kUnconfirmed | kRemoveNow | kLinkLost | kLinkEnded)))
        return true;
    }
    return false;
  }
};

PPCContext Below(const PPCContext& ctx) {  // for a call of our own: a frame below the caller's
  PPCContext c = ctx;
  c.r1.u64 = ctx.r1.u32 - 0x100;
  return c;
}

// 3.: a failed add's place, left out for the adds numbered after it and announced before it failed
struct Kept {
  uint32_t session, operation, place, until;
};
// places that look taken while sub_82793B78 looks for the first empty one
struct Covered {
  std::vector<uint32_t> places;
  uint32_t player = 0;
};
std::mutex g_mutex;
std::vector<Kept> g_kept;
Covered g_covered;

void Uncover(uint8_t* base) {
  std::lock_guard lock(g_mutex);
  for (uint32_t place : g_covered.places)
    if (Load(base, place) == g_covered.player) Store(base, place, 0);
  g_covered.places.clear();
}

bool IsKept(uint32_t session, uint32_t operation, uint32_t place) {
  for (const Kept& k : g_kept)
    if (k.session == session && k.place == place && operation > k.operation && operation < k.until) return true;
  return false;
}
}  // namespace

namespace online::memberlost {
void SessionMade() {
  std::lock_guard lock(g_mutex);
  g_kept.clear();
}
}  // namespace online::memberlost

REX_HOOK_RAW(sub_82793B78) {
  const Session session{base, ctx.r3.u32};
  if (!::online::vnet::Started() || !session.IsHost()) return __imp__sub_82793B78(ctx, base);

  const uint32_t operation = Load(base, ctx.r4.u32 + 36);
  const uint32_t player = Load(base, ctx.r4.u32 + 52);
  const uint32_t flags = Load(base, player + 288);
  uint32_t place = 0;
  {
    std::lock_guard lock(g_mutex);
    std::erase_if(g_kept, [&](const Kept& k) { return k.session == session.at && operation >= k.until; });
    while (place < session.Places() &&
           (Load(base, session.Place(place)) || IsKept(session.at, operation, place)))
      ++place;
    if (place < session.Places() && !(flags & kLinkLost)) {
      for (uint32_t k = 0; k < place; ++k) {
        if (Load(base, session.Place(k))) continue;
        Store(base, session.Place(k), player);
        g_covered.places.push_back(session.Place(k));
        g_covered.player = player;
      }
    }
  }
  if (place < session.Places() && (flags & kLinkLost) && !(flags & kHasPlace) &&
      session.HasOlderMember()) {  // 2.
    Store(base, player + 64, operation);
    Store(base, player + 60, operation << 8 | place);
    Store(base, player, Load(base, player) + 1);  // the table's reference: the failed commit gives it back
    Store(base, session.Place(place), player);
    Store(base, player + 288, flags | kHasPlace);
    PPCContext c = Below(ctx);
    c.r3.u64 = session.at;
    c.r4.u64 = player;
    sub_82797780(c, base);
  }
  __imp__sub_82793B78(ctx, base);
  Uncover(base);
}

// sub_82793B78 has taken its place by the time it answers; what the answer completes must see the real table
REX_HOOK_RAW(sub_827A3CA0) {
  if (::online::vnet::Started()) Uncover(base);
  __imp__sub_827A3CA0(ctx, base);
}

REX_HOOK_RAW(sub_8279D4B8) {
  const Session session{base, ctx.r3.u32};
  const uint32_t operation = ctx.r4.u32;
  const uint32_t player = Load(base, operation + 52);
  if (!player || !::online::vnet::Started() || !session.IsHost()) return __imp__sub_8279D4B8(ctx, base);

  if (ctx.r5.u32) {  // the add failed: the original frees the place, and maybe the player
    if ((Load(base, player + 288) & kHasPlace) && session.HasOlderMember()) {  // (else nobody prepared the later adds)
      const Kept kept{session.at, Load(base, operation + 36), Load(base, player + 60) & 0xFF, session.NextOperation()};
      std::lock_guard lock(g_mutex);
      if (kept.operation + 1 < kept.until) g_kept.push_back(kept);
    }
    return __imp__sub_8279D4B8(ctx, base);
  }

  __imp__sub_8279D4B8(ctx, base);
  if (ctx.r3.u32) return;
  if ((Load(base, player + 288) & (kUnconfirmed | kHasPlace | kRemoveNow | kLinkLost | kLinkEnded)) !=
      (kHasPlace | kLinkLost | kLinkEnded))
    return;
  PPCContext c = Below(ctx);  // 1.
  c.r3.u64 = session.at;
  c.r4.u64 = player;
  c.r5.u64 = Load(base, player + 168);  // the reason the commit has just written for this player
  c.r6.u64 = 0;
  sub_8279B5E8(c, base);
  ctx.r3 = c.r3;
}
