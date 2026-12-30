// openhod: no "Xbox LIVE Party" in the menus (HoD Tools T-recomp-fork-invite-button; the user: "Just Remove the Xbox Live
// Party buttons"). There is no such party on a PC or a phone, and the entries did nothing. The text ids 0x100090 and 0x1001FF
// stand in three widget tables and nowhere else in the game:
//
// - the Multiplayer page (page 2, sub_824095F0): its third and last row. The label and its highlight copy (widgets 5 and 8)
//   stay hidden, and the cursor (+56) goes round after two rows (make_ports.py).
// - the team lobby's "Invite to Team" list, the host's (page 14) and a guest's: its first of two rows. Its label stays hidden,
//   "Invite a Friend" stands in the middle of the place the two had, and is row 0, the only one: up and down do nothing
//   (ports/invite.h OnlyRow). The game's own row functions take it as their row 1.
//
// The pages set every label's visible byte in each draw, so ours is cleared after it. Game thread only.
#include <cstdint>
#include <cstring>

#include "../guestaddr.h"
#include "invite.h"
#include "port_common.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
PPCFunc* TestResolve(uint32_t guest);
#define PORT_RESOLVE(a) TestResolve(a)
#else
#include <rex/ppc/recompiled_code.h>
#define PORT_RESOLVE(a) rex::ppc::ResolveFunction(a)
#endif

extern "C" REX_FUNC(__imp__sub_82409800);  // the Multiplayer page's data: drawn
extern "C" REX_FUNC(__imp__sub_82409DD0);  // a guest's team lobby: made
extern "C" REX_FUNC(__imp__sub_8240AA30);  // its data: drawn
extern "C" REX_FUNC(__imp__sub_8240B000);  // its invite list's row chosen (data, row)
extern "C" REX_FUNC(__imp__sub_8240B2A0);  // the host's team lobby: made
extern "C" REX_FUNC(__imp__sub_8240C088);
extern "C" REX_FUNC(__imp__sub_8240C8B0);
extern "C" REX_FUNC(sub_823DC940);         // a hand: put at its place

namespace {

constexpr uint32_t kPageData = 156;       // a book page's data block
constexpr uint32_t kVisible = 14;         // a text widget's visible byte
constexpr uint32_t kScale = 0x821DB770;   // the pages' 1920x1080 table values to the widgets' units (2/3)

// An invite list: its two labels' widgets, and the page's table of places (x, y for each widget).
struct List {
  uint32_t party, friend_, places, hand;
};
constexpr List kHostList = {11, 12, 0x828FB528, hod::invite::kHost.hand};
constexpr List kGuestList = {6, 7, 0x828FB408, hod::invite::kGuest.hand};

uint32_t L32(uint8_t* b, uint32_t a) { return __builtin_bswap32(*reinterpret_cast<volatile uint32_t*>(hod::GuestAt(b, a))); }
float LF(uint8_t* b, uint32_t a) {
  const uint32_t u = L32(b, a);
  float f;
  std::memcpy(&f, &u, 4);
  return f;
}
void SF(uint8_t* b, uint32_t a, float f) {
  uint32_t u;
  std::memcpy(&u, &f, 4);
  *reinterpret_cast<volatile uint32_t*>(hod::GuestAt(b, a)) = __builtin_bswap32(u);
}

void Hide(uint8_t* base, uint32_t data, uint32_t widget) {
  if (const uint32_t w = L32(base, data + 4 * widget)) *hod::GuestAt(base, w + kVisible) = 0;
}

// How far "Invite a Friend" moves (table units): to the middle between the two rows.
float Up(uint8_t* base, const List& l) {
  return (LF(base, l.places + 8 * l.party + 4) - LF(base, l.places + 8 * l.friend_ + 4)) / 2;
}

// A text widget's record: its place at +48 and +52 (where sub_8240C8B0 and sub_8240B000 read the label's), 0: none.
uint32_t Record(uint8_t* base, uint32_t w) {
  const uint32_t a = L32(base, w + 16), b = a ? L32(base, a) : 0;
  return b ? L32(base, b + 4) : 0;
}

// The list's label at its new place, once the page is made (r3: the page, kept). It moves from where it stands, not from
// the table's place: the page's maker (sub_823DC628) put it higher, by the text's height above its baseline (its anchor is the top now).
void Place(PPCContext& ctx, uint8_t* base, const List& l) {
  const uint64_t page = ctx.r3.u64;
  const uint32_t data = page ? L32(base, static_cast<uint32_t>(page) + kPageData) : 0;
  const uint32_t w = data ? L32(base, data + 4 * l.friend_) : 0;
  if (const uint32_t rec = w ? Record(base, w) : 0) {
    ctx.f1.f64 = LF(base, rec + 48);
    ctx.f2.f64 = static_cast<float>(LF(base, rec + 52) + Up(base, l) * LF(base, kScale));
    ctx.r3.u64 = w;
    PORT_RESOLVE(L32(base, L32(base, w)))(ctx, base);  // (vtable +0: its place)
  }
  ctx.r3.u64 = page;
}

// The one row (0) chosen: the game's row 1, then the hand beside the label's new place. The highlight copy takes the
// label's place by itself.
void Choose(PPCContext& ctx, uint8_t* base, const List& l, PPCFunc* original) {
  const uint32_t data = ctx.r3.u32;
  const bool row = ctx.r4.s32 >= 0;
  if (row) ctx.r4.s64 = 1;
  original(ctx, base);
  const uint32_t hand = row ? L32(base, data + l.hand) : 0;
  const uint32_t rec = hand ? L32(base, hand) : 0;
  if (!rec) return;
  SF(base, rec + 4, LF(base, rec + 4) + Up(base, l));
  ctx.r3.u64 = rec;
  sub_823DC940(ctx, base);
}

}  // namespace

PORT_FUNC(sub_82409800) {
  const uint32_t data = ctx.r3.u32;
  __imp__sub_82409800(ctx, base);
  Hide(base, data, 5);
  Hide(base, data, 8);
}

PORT_FUNC(sub_8240B2A0) {
  __imp__sub_8240B2A0(ctx, base);
  Place(ctx, base, kHostList);
}
PORT_FUNC(sub_82409DD0) {
  __imp__sub_82409DD0(ctx, base);
  Place(ctx, base, kGuestList);
}

PORT_FUNC(sub_8240C088) {
  const uint32_t data = ctx.r3.u32;
  __imp__sub_8240C088(ctx, base);
  Hide(base, data, kHostList.party);
}
PORT_FUNC(sub_8240AA30) {
  const uint32_t data = ctx.r3.u32;
  __imp__sub_8240AA30(ctx, base);
  Hide(base, data, kGuestList.party);
}

PORT_FUNC(sub_8240C8B0) { Choose(ctx, base, kHostList, &__imp__sub_8240C8B0); }
PORT_FUNC(sub_8240B000) { Choose(ctx, base, kGuestList, &__imp__sub_8240B000); }
