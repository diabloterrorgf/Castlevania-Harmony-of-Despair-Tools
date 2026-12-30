// OpenHoD online: R1 step 4c part 1, host checks per enemy (hostctx.h).
#include "hostctx.h"

#include <algorithm>
#include <iterator>

namespace online::game::hostctx {

bool IsC1(uint32_t vtable) {
  return std::find(std::begin(kC1Vtables), std::end(kC1Vtables), vtable) != std::end(kC1Vtables);
}

bool IsBoss(uint32_t vtable) {
  for (const Boss& b : kBosses)
    if (b.vtable == vtable) return true;
  return false;
}

bool IsBossHandler(uint32_t handler) {
  for (const Boss& b : kBosses)
    if (b.handler == handler) return true;
  return false;
}

int DraculaForm(uint32_t vtable) {
  for (int i = 0; i < 3; ++i)
    if (kDraculaForms[i] == vtable) return i;
  return -1;
}

namespace {

bool Eq8(const Reader& r, uint32_t off, uint8_t want) {
  uint8_t v = 0;
  return r.U8(off, &v) && v == want;
}
bool Ne8(const Reader& r, uint32_t off, uint8_t not_want) {
  uint8_t v = 0;
  return r.U8(off, &v) && v != not_want;
}
bool Eq32(const Reader& r, uint32_t off, uint32_t want) {
  uint32_t v = 0;
  return r.U32(off, &v) && v == want;
}
bool Ne32(const Reader& r, uint32_t off, uint32_t not_want) {
  uint32_t v = 0;
  return r.U32(off, &v) && v != not_want;
}
constexpr uint32_t kNone = 0xFFFFFFFFu;  // s32 -1: "no pending command"
// The Final Guard's states (all that 8230EBE0 and 823133B0 write to +0xF448 and +0xF450); the first is his wait.
constexpr uint32_t kGuardWait = 0x82310E58u;
constexpr uint32_t kGuardStates[] = {kGuardWait,  0x823110F0u, 0x823113E8u, 0x82311708u, 0x82311BC8u,
                                     0x82311E40u, 0x82312348u, 0x82312740u, 0x82312BC8u};

}  // namespace

std::vector<Write> TakeOver(uint32_t vtable, const Reader& r, bool alone) {
  std::vector<Write> out;
  uint8_t order = 0, mail = 0, flag = 0;
  uint32_t state = 0, life = 0;
  if (vtable == kDullahan) {
    uint8_t awake = 0;
    if (!r.U32(0xF3AC, &state) || !r.U32(0xF3B8, &life) || !r.U8(0xF4E4, &order) || !r.U8(0xF4F8, &mail) ||
        !r.U8(0xF4BE, &flag) || !r.U8(0xF3A8, &awake))
      return out;
    if (flag && !awake) out.push_back({0xF3A8, 1, true});
    if (!alone && state == 13 && !order && !mail && life < 17) {
      out.push_back({0xF3AC, flag ? 12u : 1u});
      out.push_back({0xF3B4, 0});
    }
  } else if (vtable == kFinalGuard) {
    uint32_t room = 0;
    if (!r.U32(0xF448, &state) || !r.U32(0xF3F8, &room) || !r.U8(0xF430, &order) || !r.U8(0xF3B4, &mail) || !r.U8(0xF44C, &flag))
      return out;
    if (!alone && state == kGuardWait && !order && !mail && !flag && (room >> 16)) out.push_back({0xF44C, 1, true});
  } else if (vtable == kDeath) {
    uint32_t mode = 0;
    if (!r.U32(0xF3A4, &state) || !r.U8(0xF3A8, &flag) || !r.U32(0xFAB8, &mode)) return out;
    if (!flag && (((state == 1 || state == 2) && (mode == 2 || mode == 4)) || (state == 0 && mode == 3))) {
      out.push_back({0xFAB4, 0});
      out.push_back({0xFAB8, 0});
    }
  }
  return out;
}

std::vector<Write> NoOrderYet(uint32_t vtable, const Reader& r) {
  uint32_t state = 0, next = 0;
  if (vtable != kFinalGuard || !r.U32(0xF448, &state) || state != kGuardWait || !r.U32(0xF450, &next)) return {};
  if (std::find(std::begin(kGuardStates), std::end(kGuardStates), next) != std::end(kGuardStates)) return {};
  return {{0xF450, kGuardWait}};
}

bool Movable(uint32_t vtable, const Reader& r) {
  switch (vtable) {
    case 0x821E1CD8u:  // asyu: outside idle / ready, no buffered command
      return Ne32(r, 0xF420, 0x822624B8u) && Ne32(r, 0xF420, 0x822626C8u) && Eq8(r, 0xF3A4, 0);
    case 0x821E1F38u: {  // brau: no kind-1 command buffered, not mid-action
      uint32_t state = 0;
      if (!Eq8(r, 0xF3E4, 0) || !Eq8(r, 0xF3B0, 0) || !r.U32(0xF3A4, &state)) return false;
      return state != 1 || Ne32(r, 0xF3AC, kNone);
    }
    case 0x821E2658u:  // fafni: no kind-1 command buffered (the handler sets +0x10144 for every kind and only a
                       // non-owner's decoder clears it; the kind word +0x10140 is 1 only for a buffered kind 1:
                       // R1_4C_RE_PART2C.md B), in state 14, a target picked
      return (Eq8(r, 0x10144, 0) || Ne32(r, 0x10140, 1)) && Eq32(r, 0xF3A4, 14) && Ne32(r, 0xF3A8, kNone);
    case 0x821E2748u:  // last
      return Eq8(r, 0xF7DC, 0) && Eq8(r, 0xF818, 0) && Eq8(r, 0xF844, 0) && Eq8(r, 0xF868, 0) && Eq8(r, 0xF4F9, 0) &&
             Eq8(r, 0xF4FA, 0) && Eq8(r, 0xF4FB, 0) && Eq32(r, 0xF3A4, 1) && Ne32(r, 0xF4E0, kNone);
    case 0x821E29E0u:  // puppet: idle (state 3) with nothing pending
      return Eq32(r, 0xF3A8, 3) && Ne8(r, 0xF665, 0) && Eq32(r, 0xF3B4, 0xB) && Eq8(r, 0xFC38, 0) && Eq8(r, 0xFC6C, 0);
    case 0x821E2C68u: {  // death: no transition, state < 3
      uint32_t state = 0;
      return Eq8(r, 0xF3A8, 0) && r.U32(0xF3A4, &state) && state < 3;
    }
    // Dracula's forms (R1_4C_RE_PART2C.md A3): active (+0x117), not dying (+0x1D2), no command buffered, between actions.
    case 0x821E21A0u:  // fighter: state 1 sub 1 (waiting), no kind 2 pending (+0xF694)
      return Ne8(r, 0x117, 0) && Eq8(r, 0x1D2, 0) && Eq8(r, 0xF694, 0) && Eq32(r, 0xF3A4, 1) && Eq32(r, 0xF3A8, 1);
    case 0x821E22E0u:  // x1dr01: state 0, no kind 1 (+0xF44D) or 2 (+0xF469) pending, a pending state set
      return Ne8(r, 0x117, 0) && Eq8(r, 0x1D2, 0) && Eq8(r, 0xF44D, 0) && Eq8(r, 0xF469, 0) && Eq32(r, 0xF3A4, 0) &&
             Ne32(r, 0xF3AC, kNone);
    case 0x821E2478u:  // DRA3: state 1, no kind 1 pending (+0xF771), a pending state set
      return Ne8(r, 0x117, 0) && Eq8(r, 0x1D2, 0) && Eq8(r, 0xF771, 0) && Eq32(r, 0xF3A4, 1) && Ne32(r, 0xF3AC, kNone);
    case kStandin: {  // a module enemy: any time, a module boss never (T-api-owner-not-host)
      uint32_t type = 0;
      return r.U32(kStandinTypeAt, &type) && type != 10;
    }
    default:
      return true;
  }
}

void Commands::Reset() {
  sent_.clear();
  recv_.clear();
  holds_.clear();
}

void Commands::Sent(uint16_t net_id) { ++sent_[net_id]; }

uint16_t Commands::SentCount(uint16_t net_id) const {
  const auto it = sent_.find(net_id);
  return it == sent_.end() ? 0 : it->second;
}

void Commands::Received(uint32_t from, uint16_t net_id) { ++recv_[{from, net_id}]; }

uint16_t Commands::ReceivedCount(uint32_t from, uint16_t net_id) const {
  const auto it = recv_.find({from, net_id});
  return it == recv_.end() ? 0 : it->second;
}

void Commands::Hold(uint16_t net_id, uint32_t old_owner, uint16_t last_cmd, uint32_t now) {
  holds_[net_id] = Held{old_owner, last_cmd, now};
}

void Commands::Drop(uint16_t net_id) { holds_.erase(net_id); }

std::vector<uint16_t> Commands::HeldIds() const {
  std::vector<uint16_t> out;
  for (const auto& [id, h] : holds_) out.push_back(id);
  return out;
}

bool Commands::Holding(uint16_t net_id, uint32_t now, bool* ended, bool* timed_out) {
  if (ended) *ended = false;
  if (timed_out) *timed_out = false;
  const auto it = holds_.find(net_id);
  if (it == holds_.end()) return false;
  const Held& h = it->second;
  // (counts are u16 and wrap: "has reached" is a signed 16-bit difference)
  const bool caught_up = static_cast<int16_t>(static_cast<uint16_t>(ReceivedCount(h.old_owner, net_id) - h.last_cmd)) >= 0;
  const bool expired = now < h.since || now - h.since >= kHoldFrames;
  if (!caught_up && !expired) return true;
  if (ended) *ended = true;
  if (timed_out) *timed_out = !caught_up;
  holds_.erase(it);
  return false;
}

}  // namespace online::game::hostctx
