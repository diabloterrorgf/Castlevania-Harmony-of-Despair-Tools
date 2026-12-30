// OpenHoD: a mod's copy of one of the game's skills is cast as its original (castas.h).
#include "castas.h"

#include <mutex>
#include <optional>
#include <unordered_map>

#include "../ports/port_common.h"
#include "items_shots.h"

REX_EXTERN(__imp__sub_8244CE88);
REX_EXTERN(__imp__sub_8244CA98);

namespace hod::items::castas {
namespace {

struct Cast {
  uint32_t item_class = 0, index = 0, original = 0;
};
std::mutex g_mu;
std::unordered_map<uint32_t, Cast> g_casts;  // by ctrl: the copy it casts, until it takes another cast
std::unordered_map<uint32_t, Cast> g_held;   // by ctrl: the copy of a guardian soul its player holds

constexpr uint32_t kFirstSkill = 2, kLastSkill = 8;       // the classes of the game's skills
constexpr uint32_t kFirstSlotKind = 2, kEndSlotKind = 6;  // the slot kinds of a skill cast (0 and 1: weapons, 6: none)

constexpr bool IsSkill(uint32_t item_class) { return item_class >= kFirstSkill && item_class <= kLastSkill; }
// The class's item type (items.h) is three more: 2 -> 5 sub-weapon ... 8 -> 11 beast.
int32_t ShotTypeOfClass(uint32_t item_class) { return IsSkill(item_class) ? shots::ShotTypeOf(item_class + 3) : -1; }

void Keep(std::unordered_map<uint32_t, Cast>* casts, uint32_t ctrl, uint32_t item_class, uint32_t index, uint32_t original) {
  std::lock_guard<std::mutex> lock(g_mu);
  if (original == index) casts->erase(ctrl);
  else (*casts)[ctrl] = {item_class, index, original};
}
std::optional<Cast> Kept(const std::unordered_map<uint32_t, Cast>& casts, uint32_t ctrl) {
  std::lock_guard<std::mutex> lock(g_mu);
  const auto it = casts.find(ctrl);
  return it == casts.end() ? std::nullopt : std::optional<Cast>(it->second);
}

}  // namespace

uint32_t ForModule(uint32_t item_class, uint32_t index) {
  const int32_t type = ShotTypeOfClass(item_class);
  return type < 0 ? index : shots::ShotOf(static_cast<uint32_t>(type), index);
}

void Taken(uint32_t ctrl, uint32_t item_class, uint32_t index) {
  if (shots::AnyCopies()) Keep(&g_casts, ctrl, item_class, index, ForModule(item_class, index));
}

uint32_t Held(uint32_t ctrl, uint32_t index) {
  if (!shots::AnyCopies()) return index;
  const uint32_t original = ForModule(kSoulClass, index);
  Keep(&g_held, ctrl, kSoulClass, index, original);
  return original;
}

uint32_t HeldItem(uint32_t ctrl, uint32_t item_type, uint32_t index) {
  if (item_type != kSoulType || !shots::AnyCopies()) return index;
  const auto held = Kept(g_held, ctrl);
  return held && held->original == index ? held->index : index;
}

void ResolveQueue(uint8_t* base, uint32_t ctrl) {
  using port::L32;
  using port::S32;
  if (!shots::AnyCopies() || !ctrl) return;
  // (another attack or soul since, or another player object at this address: what it queued is its own)
  auto cast = Kept(g_casts, ctrl);
  if (cast && (L32(base, ctrl + kClassAt) != cast->item_class || L32(base, ctrl + kIndexAt) != cast->original)) cast.reset();
  auto held = Kept(g_held, ctrl);
  if (held && (L32(base, ctrl + kHeldTypeAt) != kSoulType || L32(base, ctrl + kHeldAt) != held->original)) held.reset();
  if (!cast && !held) return;
  const uint32_t end = L32(base, ctrl + kQueueEndAt);
  for (uint32_t r = L32(base, ctrl + kQueueAt); r && r < end; r += kRecordBytes) {
    const uint32_t index = L32(base, r), kind = L32(base, r + 4), tie = L32(base, r + kRecordTie);
    const uint32_t slot_kind = L32(base, r + kRecordSlotKind);
    if (cast && slot_kind >= kFirstSlotKind && slot_kind < kEndSlotKind) {
      if (kind == cast->item_class && index == cast->original) {
        S32(base, r, cast->index);
      } else if (IsSkill(kind) && index < kOtherIndexes && tie != 4) {
        S32(base, r, cast->index);
        S32(base, r + 4, cast->item_class);
        S32(base, r + kRecordWord, OtherWord(kind, index));
      }
    } else if (held && slot_kind == kEndSlotKind && tie != 0 && kind == kSoulClass && index == held->original) {
      // a guardian state's own shot, tied to it (the modules' other souls outside a cast, 23, are not)
      S32(base, r, held->index);
    }
  }
}

void ResetForTest() {
  std::lock_guard<std::mutex> lock(g_mu);
  g_casts.clear();
  g_held.clear();
}

}  // namespace hod::items::castas

namespace castas = hod::items::castas;
namespace shots = hod::items::shots;

// The player's late update of his shots (r3 the player): casts what his module queued, then ends the tied ones.
PORT_FUNC(sub_8244CE88) {
  castas::ResolveQueue(base, hod::port::L32(base, ctx.r3.u32 + castas::kPlayerCtrl));
  __imp__sub_8244CE88(ctx, base);
}

// A cast (r3 the player, r4 index, r5 kind, r7 the tie slot, r10 the record's word), this machine's or another player's. It
// fires at once, through the factory. The behaviour engine's hook of the same function runs this as the game's own
// (behaviour/gen_bh_hooks.py PORTED).
extern "C" REX_FUNC(openhod_port_sub_8244CA98) {
  const uint32_t index = ctx.r4.u32, kind = ctx.r5.u32, word = ctx.r10.u32 & 0xFFFF;
  const uint32_t other = word >> castas::kOtherShift & 0xF;
  if ((word & castas::kOther) && ctx.r7.u32 != 4 && castas::IsSkill(kind) && castas::IsSkill(other) &&
      castas::ForModule(kind, index) != index) {
    const shots::Instead instead({static_cast<uint32_t>(castas::ShotTypeOfClass(other)), word & (castas::kOtherIndexes - 1)});
    __imp__sub_8244CA98(ctx, base);
    return;
  }
  __imp__sub_8244CA98(ctx, base);
}
