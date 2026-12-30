// OpenHoD online: a new member's first messages wait until the host has confirmed it (B-fork-newmember-early-message).
//
// The game's network library (the session code at 8279xxxx) lets a newcomer finish as soon as it has exchanged its
// introduction (the 169-byte "add player" data) with every member. An older member finishes later, when the host's
// commit arrives (sub_827A44B8 > sub_8279D4B8). A message of the newcomer that comes in between makes the older member
// close that link (sub_8279F350, 0x807A1002): both players then miss each other in the lobby. On a console's local
// network the gap was small; over the internet the way through the host is often the longer one.
//
// The library has its own answer, option 0x10007, which the game never turns on: a session made with it pauses a
// newcomer's link once its introduction is read (sub_82792E38, link option 26) and lets it go on at the commit, or when
// adding the newcomer failed. (A link that ends while it is paused says so only then.) The pause is local: the messages are received and acknowledged and wait in order in the link
// (sub_827ABFF0 hands them out one by one), so nothing changes on the wire and a PC without it can play along.
//
// The session's constructor (sub_82795F78) copies the option, so it is set right before a session is made.
//
// The host may go while a newcomer is half joined (B-fork-netlib-host-change-waits). The member with the lowest number
// becomes the host, and waits until every player it can still reach has told it what it knows, the newcomer too, or its
// link has ended (sub_82799450, sub_82799290). On a paused link neither is heard, and the pause would end only with the
// commit that the new host gives after that: nobody could join or leave any more. So a member who becomes the host lets
// all links go on, and a host pauses none.
#include <rex/ppc/context.h>
#include <rex/ppc/hook.h>
#include <rex/ppc/recompiled_code.h>

#include <cstring>

#include "memberlost.h"
#include "vnet.h"

#if defined(HOD_PORT_TEST)
#define NEWMEMBER_LOG(...) (void)0
#else
#include <rex/logging/log_category.h>
#define NEWMEMBER_LOG(...) REXLOG_INFO(__VA_ARGS__)
#endif

REX_EXTERN(sub_827940C8);          // the library's own "set a global option" (r3 option, r4 its value's address, r5 size)
REX_EXTERN(sub_82792E38);          // pauses a player's link or lets it go on (r3 session, r4 player, r5 1 or 0)
REX_EXTERN(__imp__sub_82792E38);
REX_EXTERN(__imp__sub_82799450);   // the host is lost: finds the next one (r3 session)
REX_EXTERN(__imp__sub_8279D800);   // makes a session: the host's own, or the joiner's

namespace {
uint32_t Load(const uint8_t* base, uint32_t address) {  // (session memory: far below the 0xE0000000 mirror)
  uint32_t v;
  std::memcpy(&v, base + address, sizeof(v));
  return __builtin_bswap32(v);
}
bool IsHost(const uint8_t* base, uint32_t session) {  // +24 this PC's id, +28 the host's
  return Load(base, session + 24) && Load(base, session + 24) == Load(base, session + 28);
}
constexpr uint32_t kPaused = 0x00080000;  // player +288
}  // namespace

REX_HOOK_RAW(sub_82792E38) {
  if (ctx.r5.u32 && ::online::vnet::Started() && IsHost(base, ctx.r3.u32)) {
    ctx.r3.u64 = 0;
    return;
  }
  __imp__sub_82792E38(ctx, base);
}

REX_HOOK_RAW(sub_82799450) {
  const uint32_t session = ctx.r3.u32, players = session + 208;
  __imp__sub_82799450(ctx, base);
  if (!::online::vnet::Started() || !IsHost(base, session)) return;
  for (uint32_t e = Load(base, players); e && e != players; e = Load(base, e)) {  // (a player's place in the list: +4)
    if (!(Load(base, e + 284) & kPaused)) continue;
    PPCContext c = ctx;
    c.r1.u64 = ctx.r1.u32 - 0x100;
    c.r3.u64 = session;
    c.r4.u64 = e - 4;
    c.r5.u64 = 0;
    sub_82792E38(c, base);
    NEWMEMBER_LOG("[online] this PC is the host now and listens to the half joined player {:X}", Load(base, e + 56));
  }
}

REX_HOOK_RAW(sub_8279D800) {
  ::online::memberlost::SessionMade();
  if (::online::vnet::Started()) {
    constexpr uint32_t kPauseNewMembers = 0x10007;
    PPCContext c = ctx;
    const uint32_t frame = ctx.r1.u32 - 0x100;   // a frame of our own below the caller's, for the value
    const uint32_t value = frame + 0x50;
    const uint32_t on = __builtin_bswap32(1u);
    std::memcpy(base + value, &on, sizeof(on));
    c.r1.u64 = frame;
    c.r3.u64 = kPauseNewMembers;
    c.r4.u64 = value;
    c.r5.u64 = sizeof(on);
    sub_827940C8(c, base);
  }
  __imp__sub_8279D800(ctx, base);
}
