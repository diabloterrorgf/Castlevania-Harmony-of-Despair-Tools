// openhod: the player records' writer sub_82461F50(player r3, type r4, record r5, for the send r6): the game's own, then
// the two values its fields cut, whole (records_wide.h). The game fills both only for the send.
//
// Type 3, the player's spawn events (his shots and casts, mod messages, scripted enemies' records): the writer puts the
// count of the list at player+2548 in 5 bits and then empties the list, so of 32 or more only count mod 32 were sent and
// the rest was lost. Here it writes the first 31 and the others stay, in order, for the next record: player+2732 = 3
// asks for one, as the game's own 8244CA98 does when it adds an event (the send loop of 82479998 looks twice a frame).
#include <cmath>
#include <cstdint>
#include <vector>

#include <rex/ppc/context.h>
#include <rex/ppc/recompiled_code.h>
#include <rex/types.h>

#include "history.h"
#include "records_wide.h"

extern "C" REX_FUNC(sub_824626F0);  // the replay (player, record, received)
extern "C" REX_FUNC(sub_82656938);  // the game's memory copy (to, from, bytes)

#if defined(HOD_PORT_TEST)
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
extern "C" REX_FUNC(__imp__sub_82461F50);
#else
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
REX_EXTERN(__imp__sub_82461F50);
#endif

namespace {
constexpr uint32_t kPlayerSoul = 2696;                          // s32, -1 = none
constexpr uint32_t kEventsBegin = 2552, kEventsEnd = 2556;       // the spawn events: a vector of 20-byte entries
constexpr uint32_t kEventBytes = 20, kRecordEvents = 31;        // the record's 5-bit count
constexpr uint32_t kPendingEvents = 2732, kTypeEvents = 3;      // a record of type 3 is to be sent (6: none)
constexpr uint32_t kDamage = 2736, kGivenBack = 2888;           // s32 the damage taken; f32 the HP his attacker gets
constexpr uint32_t kHealHp = 2804, kHealMp = 2808;              // s32 (the writer clears both)
constexpr uint32_t kPlayerSpot[4] = {2892, 2896, 2912, 2916};   // f32 pixels, the order of wide::Spot

// The game's fctiwz: toward zero; what is below the s32 range gives its lowest value, above its highest. NaN gives 0, as
// the s16 the game cut from it.
int32_t Whole(float v) {
  if (std::isnan(v)) return 0;
  if (v <= -2147483648.0f) return INT32_MIN;
  if (v >= 2147483648.0f) return INT32_MAX;
  return static_cast<int32_t>(v);
}

// The events past the 31st, taken off the list before the game's writer runs.
std::vector<uint32_t> TakeRest(uint8_t* base, uint32_t player) {
  const uint32_t begin = hod::net::guest::L32(base, player + kEventsBegin), end = hod::net::guest::L32(base, player + kEventsEnd);
  std::vector<uint32_t> rest;
  if (end <= begin || (end - begin) / kEventBytes <= kRecordEvents) return rest;
  const uint32_t cut = begin + kRecordEvents * kEventBytes;
  rest.reserve((end - cut) / 4);
  for (uint32_t at = cut; at + 4 <= end; at += 4) rest.push_back(hod::net::guest::L32(base, at));
  hod::net::guest::S32(base, player + kEventsEnd, cut);
  return rest;
}

// The writer emptied the list and kept its memory, which held these: they go to its front.
void PutBack(uint8_t* base, uint32_t player, const std::vector<uint32_t>& rest) {
  uint32_t at = hod::net::guest::L32(base, player + kEventsBegin);
  for (uint32_t v : rest) hod::net::guest::S32(base, at, v), at += 4;
  hod::net::guest::S32(base, player + kEventsEnd, at);
  hod::net::guest::S32(base, player + kPendingEvents, kTypeEvents);
}
}  // namespace

PORT_FUNC(sub_82461F50) {
  const uint32_t player = ctx.r3.u32, type = ctx.r4.u32, rec = ctx.r5.u32;
  const bool send = (ctx.r6.u32 & 0xFF) != 0;
  const uint32_t heal_hp = hod::net::guest::L32(base, player + kHealHp), heal_mp = hod::net::guest::L32(base, player + kHealMp);
  std::vector<uint32_t> rest;
  if (type == kTypeEvents) rest = TakeRest(base, player);
  __imp__sub_82461F50(ctx, base);
  if (!rest.empty()) PutBack(base, player, rest);
  hod::net::wide::DropSide(rec);
  if (!send) return;
  if (type == 0) {
    hod::net::wide::SetSoul(base, rec, hod::net::guest::L32(base, player + kPlayerSoul));
    hod::net::wide::Side side;
    side.has_most = hod::net::wide::ReadMost(base, player, &side.most);
    hod::net::wide::SetSide(rec, side);
  } else if (type == 2) {
    for (int i = 0; i < 4; ++i)
      hod::net::wide::SetSpot(base, rec, i, Whole(hod::net::guest::LF(base, player + kPlayerSpot[i])));
    hod::net::wide::SetAmounts(rec, static_cast<int32_t>(hod::net::guest::L32(base, player + kDamage)),
                               Whole(hod::net::guest::LF(base, player + kGivenBack)));
  } else if (type == 4 || type == 5) {
    hod::net::wide::SetAmounts(rec, static_cast<int32_t>(heal_hp), static_cast<int32_t>(heal_mp));
  }
}

// The queue of the received records, sub_824638F8, copies each one for the replay (harmonyrecomp_netredirects.toml: its copy
// call): what is beside the record goes with the copy.
extern "C" REX_FUNC(HodNetQueue_CopyRecord) {
  const uint32_t to = ctx.r3.u32, from = ctx.r4.u32;
  sub_82656938(ctx, base);
  hod::net::wide::CopySide(from, to);
}

// The hit a player takes with no enemy behind it, sub_82452010 (harmonyrecomp_netredirects.toml: its replay call): it writes its own
// record of type 2, with r29 the damage, and replays it at once. Ancient Armor's is a share of the most HP, so it can be past
// the s16 there.
extern "C" REX_FUNC(HodNetReplay_OwnHit) {
  const uint32_t rec = ctx.r4.u32;
  hod::net::wide::SetAmounts(rec, ctx.r29.s32, hod::net::wide::Amount(base, rec, hod::net::wide::kPadmAmounts, 1));
  sub_824626F0(ctx, base);
  hod::net::wide::DropSide(rec);
}
