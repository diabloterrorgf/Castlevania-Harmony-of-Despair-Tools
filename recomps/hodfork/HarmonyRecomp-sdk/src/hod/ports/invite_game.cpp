// openhod: the team lobby's invite entries (invite.h).
//
// The window, as sub_8240CA08 makes the lobby's own: 4 bytes from the game's heap, sub_823DDBA0 puts the window in them; its
// record [window]: +0 the text id, +8 1 (shown), +12 the page's scene, +24 the kind (1: A closes it). sub_823DDC70: 0 no
// answer yet, else answered; sub_823DBB88 ends it.
#include "invite.h"

#include "../../online_page.h"
#include "../guestaddr.h"
#include "../textkeys.h"
#include "online_page_game.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#else
#include <rex/logging/log_category.h>
#include <rex/ppc/recompiled_code.h>
#endif

extern "C" REX_FUNC(sub_823DBB88);  // a message window: ended
extern "C" REX_FUNC(sub_823DC270);  // a menu sound
extern "C" REX_FUNC(sub_823DC940);  // a hand: moves again
extern "C" REX_FUNC(sub_823DCA50);  // a hand: stands still (f1)
extern "C" REX_FUNC(sub_823DDBA0);  // a message window: made
extern "C" REX_FUNC(sub_823DDC70);  // its answer
extern "C" REX_FUNC(sub_825FC4B0);  // the game's allocator (heap, size, 0)

namespace hod::invite {

namespace {

namespace model = harmony::onlinepage;
using textkeys::ForkText;

constexpr uint32_t kHeap = 0x828F5778 + 4;     // *: the menus' heap
constexpr uint32_t kHandStill = 0x821030C8;    // the f1 the lobby gives sub_823DCA50 (lfs 12488 at 0x82100000)
constexpr uint32_t kKindAOnly = 1;
constexpr int kSoundAccept = 4, kSoundRefused = 3;

uint32_t L32(uint8_t* b, uint32_t a) { return __builtin_bswap32(*reinterpret_cast<volatile uint32_t*>(GuestAt(b, a))); }
void S32(uint8_t* b, uint32_t a, uint32_t v) { *reinterpret_cast<volatile uint32_t*>(GuestAt(b, a)) = __builtin_bswap32(v); }

uint32_t Call(PPCContext& c, uint8_t* b, PPCFunc* f, uint32_t r3, uint32_t r4 = 0, uint32_t r5 = 0) {
  c.r3.u64 = r3;
  c.r4.u64 = r4;
  c.r5.u64 = r5;
  f(c, b);
  return c.r3.u32;
}

ForkText TextOf(model::Invite what) {
  using model::Invite;
  switch (what) {
    case Invite::kRoomCode: return ForkText::kInviteRoomCode;
    case Invite::kRoom: return ForkText::kInviteRoom;
    case Invite::kRoomAndCode: return ForkText::kInviteRoomAndCode;
    case Invite::kCode: return ForkText::kInviteCode;
    case Invite::kHomeCode: return ForkText::kInviteHomeCode;
    case Invite::kNotYet: return ForkText::kInviteNotYet;
    case Invite::kHostHasIt: return ForkText::kInviteHostHasIt;
    case Invite::kOffline: break;
  }
  return ForkText::kInviteOffline;
}

void Open(PPCContext& ctx, uint8_t* base, uint32_t page, const Lobby& lobby, ForkText text) {
  const uint32_t room = Call(ctx, base, &sub_825FC4B0, L32(base, kHeap), 4, 0);
  const uint32_t window = room ? Call(ctx, base, &sub_823DDBA0, room) : 0;
  if (!window) return;
  const uint32_t rec = L32(base, window);
  if (!rec) return;
  S32(base, rec + 12, L32(base, page + lobby.scene));
  S32(base, rec + 0, textkeys::ForkId(text));
  S32(base, rec + 24, kKindAOnly);
  *GuestAt(base, rec + 8) = 1;
  S32(base, page + lobby.window, window);
  if (const uint32_t hand = L32(base, page + lobby.hand)) {
    const uint32_t still = L32(base, kHandStill);
    ctx.f1.f64 = __builtin_bit_cast(float, still);
    Call(ctx, base, &sub_823DCA50, hand);
  }
}

}  // namespace

void Press(PPCContext& ctx, uint8_t* base, uint32_t page, const Lobby& lobby) {
  if (L32(base, page + lobby.window)) return;
  std::string text;
  const model::Invite what = model::InviteOf(online::game::Look(), &text);
  if (!text.empty()) onlinepage::CopyText(text);
#if !defined(HOD_PORT_TEST)
  REXLOG_INFO("[online] lobby invite: {}", model::NameOf(what));  // (what kind, never the number or the code)
#endif
  Call(ctx, base, &sub_823DC270, static_cast<uint32_t>(text.empty() ? kSoundRefused : kSoundAccept));
  Open(ctx, base, page, lobby, TextOf(what));
}

bool Window(PPCContext& ctx, uint8_t* base, uint32_t page, const Lobby& lobby) {
  const uint32_t window = L32(base, page + lobby.window);
  if (!window) return false;
  if (!Call(ctx, base, &sub_823DDC70, window)) return true;
  Call(ctx, base, &sub_823DBB88, window);
  S32(base, page + lobby.window, 0);
  if (const uint32_t hand = L32(base, page + lobby.hand)) Call(ctx, base, &sub_823DC940, L32(base, hand));
  return true;  // (the A that closed it presses nothing in the list)
}

void OnlyRow(uint8_t* base, uint32_t page, const Lobby& lobby) { S32(base, page + lobby.state - 4, 0); }

uint32_t StateForBar(uint8_t* base, uint32_t page, const Lobby& lobby) {
  const uint32_t state = L32(base, page + lobby.state);
  return state == 1 && L32(base, page + lobby.window) ? 2 : state;
}

}  // namespace hod::invite
