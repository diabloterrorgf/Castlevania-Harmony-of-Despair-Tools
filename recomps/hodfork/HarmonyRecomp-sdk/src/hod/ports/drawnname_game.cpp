// openhod: a player's name as the game draws it (drawnname.h).
#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_RESOLVE(a) gen_harness::Resolve(a)
#else
#include "../../../generated/default/harmonyrecomp_pch.h"
#include "harmonyrecomp_funcs.h"
#include <rex/kernel/guest_memory.h>
#include <rex/kernel/title_runtime.h>
#define PORT_RESOLVE(a) rex::ppc::ResolveFunction(a)
#endif

#include "../drawnname.h"

#include <algorithm>
#include <cstring>
#include <string>

#include "../texts.h"
#include "mixedtext.h"
#include "port_common.h"

extern "C" REX_FUNC(__imp__sub_82441CB0);
extern "C" REX_FUNC(__imp__sub_8241EF18);

namespace hod::drawnname {
namespace {

constexpr uint32_t kSessionMembers = 0x829034E0 + 32;           // the session's member container (online/game/members.h)
constexpr uint32_t kCallCount = 52, kCallAt = 56, kCallId = 120;  // virtual calls: of the container, of a member
constexpr uint32_t kMostMembers = 255;                          // (a member's id is a byte)

std::string PlayerN(int place) { return texts::Say(texts::Msg::kPlayerPlace, {std::to_string(place)}); }

uint32_t CallVirtual(PPCContext& c, uint8_t* base, uint32_t object, uint32_t slot, uint32_t r4 = 0) {
  c.r3.u64 = object;
  c.r4.u64 = r4;
  PORT_RESOLVE(port::L32(base, port::L32(base, object) + slot))(c, base);
  return c.r3.u32;
}

// The member's place in the room, from 1: by the members' ids, which the host gives out in the order they came and every PC
// knows alike.
int PlaceOf(PPCContext& ctx, uint8_t* base, uint8_t id) {
  const uint32_t members = port::L32(base, kSessionMembers);
  if (members == 0) return 1;
  PPCContext c = ctx;
  int place = 1;
  const uint32_t n = std::min(CallVirtual(c, base, members, kCallCount), kMostMembers);
  for (uint32_t i = 0; i < n; i++) {
    const uint32_t member = CallVirtual(c, base, members, kCallAt, i);
    if (member != 0 && static_cast<uint8_t>(CallVirtual(c, base, member, kCallId)) < id) place++;
  }
  ctx.fpscr = c.fpscr;
  return place;
}

}  // namespace

std::string OfPlayer(std::string_view name, int place) {
  return OnCard(name, [&] { return PlayerN(place); });
}

}  // namespace hod::drawnname

// sub_82441CB0(member id, 16 bytes): a member's name as the menus show it: on the players' cards (CardNames: sub_82400140, the
// book's and the lobby's cards, book_cards.cpp; sub_8241EF18 below), and in the room's record of the member (sub_82401F10,
// sub_824023A8), which the message that a player left takes it from
PORT_FUNC(sub_82441CB0) {
  const uint8_t id = ctx.r3.u8;
  const uint32_t out = ctx.r4.u32;
  __imp__sub_82441CB0(ctx, base);
  char* text = reinterpret_cast<char*>(::hod::GuestAt(base, out));
  const std::string name(text, strnlen(text, hod::drawnname::kDrawnBytes + 1));
  const auto player = [&] { return hod::drawnname::PlayerN(hod::drawnname::PlaceOf(ctx, base, id)); };
  const std::string drawn =
      hod::drawnname::CardNames::Now()
          ? hod::drawnname::OnCard(name, player)
          : hod::drawnname::Drawn(name, [&](uint32_t c) { return hod::mixedtext::MenuFontsHave(base, c); }, player);
  if (drawn == name) return;
  std::memcpy(text, drawn.data(), drawn.size());
  text[drawn.size()] = 0;
}

// sub_8241EF18: a page's list of the players in the room, whose names the cards' letters draw too (sub_8241EAF8)
PORT_FUNC(sub_8241EF18) {
  const hod::drawnname::CardNames cards;
  __imp__sub_8241EF18(ctx, base);
}
