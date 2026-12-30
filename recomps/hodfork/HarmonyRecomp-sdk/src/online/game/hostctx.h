// OpenHoD online: R1 step 4c part 1 (c1), host checks per enemy for type-15 classes (HoD Tools
// docs/research/R1_NETSYNC_DESIGN.md §1.3, §3.2 step 5, §9 "Step 4c ... answered", "4c split").
//
// The game decides for a type-15 enemy where `82441F48(me)` ("my member is the host") says yes. With an enemy context
// (the enemy whose vt+0x10 / vt+0x14 / vt+0x1C or type-15 receiver runs on this thread), the fork's hook at 82441F48
// answers "this PC owns the current enemy" instead, for the c1 classes only and only while the enemy's owner is not the
// host (before any handoff the answer is the stock one). The old owner then takes the new owner's commands as a stock
// guest does (its receiver's host test says no), and the new owner decides.
//
// Stale commands (§3.2 step 5b): each PC counts the type-15 commands it sends per enemy, and per sender the ones it
// receives. OWN carries the old owner's count (last_cmd); the new owner makes no decision of its own (answers "no")
// until it has received that many from the old owner, or kHoldFrames net frames have passed. Counts run from the stage
// start on every PC (a lost command ends the hold by the timeout). Commands are not filtered by sender in c1: a
// non-owner sends type 15 only for player-driven events (succ action 3, frank's target-player sends, imp, sakyu),
// which the stock game sends from any PC too.
//
// Pure (unit-tested by src/online/tests/test_hostctx.cpp).
#pragma once

#include <cstddef>
#include <cstdint>
#include <map>
#include <unordered_map>
#include <utility>
#include <vector>

namespace online::game::hostctx {

constexpr uint32_t kCmdType = 15;     // the game's type-15 enemy command
constexpr uint32_t kHoldFrames = 30;  // the new owner's longest wait for the old owner's commands (§3.2 step 5b)

// The c1 classes (vtables; R1_4C_RE_TYPE15.md): every host check of theirs runs under a context point.
// YA_SK7, succ, pros, maze, final, dula00, frank; part 2a: frdm, thdm, sedm (their vt+0x30 host checks run only when
// their own collider queries, inside their think: R1_4C_RE_PART2.md Q1). Not yet: the bosses (part 2b); imp and sakyu
// have no host checks (the target player's PC decides).
constexpr uint32_t kC1Vtables[] = {0x821E3998u, 0x821E5090u, 0x821E4BE0u, 0x821E4698u, 0x821E3FB0u,
                                   0x821E3DC0u, 0x821E40A8u, 0x821E4188u, 0x821E5238u, 0x821E4E30u};
bool IsC1(uint32_t vtable);

// Part 2b: the bosses whose host checks answer per enemy (R1_4C_RE_BOSSES.md, R1_4C_RE_PART2.md, R1_4C_RE_PART2B.md):
// asyu, brau, fafni, last, puppet, death, with their type-10 handlers (called by the session's receive callback at
// 82613BE0, this = r6, handler = r10). Part 2c: Dracula's forms (fighter, x1dr01, DRA3; types 11 / 12 / 13, handlers
// R1_4C_RE_PART2C.md A2) answer per enemy too; they change owner as one group (owners.h Give), at the active form's
// safe point (Movable).
struct Boss {
  uint32_t vtable;
  uint32_t handler;
  const char* name;
};
constexpr Boss kBosses[] = {{0x821E1CD8u, 0x82261A80u, "asyu"},  {0x821E1F38u, 0x822707E0u, "brau"},
                            {0x821E2658u, 0x8229C698u, "fafni"}, {0x821E2748u, 0x822AAD78u, "last"},
                            {0x821E29E0u, 0x822B8958u, "puppet"}, {0x821E2C68u, 0x822C5AC8u, "death"},
                            {0x821E21A0u, 0x82279878u, "fighter"}, {0x821E22E0u, 0x822804A0u, "x1dr01"},
                            {0x821E2478u, 0x8228CAC0u, "DRA3"}};
// Commands sent from a shot's code, outside their boss's context, so the send tap cannot count them and the receive
// side skips them too: asyu's catch (u8 kind 1 at payload +0; R1_4C_RE_PART2B.md Q1.3) and DRA3's grab (u8 kind 2 at
// payload +0x10, sent by its hand shot; R1_4C_RE_PART2C.md A5). `kind_at` reads the payload's byte at an offset.
template <typename KindAt>
bool UncountedCommand(uint32_t vtable, KindAt&& kind_at) {
  uint8_t kind = 0;
  if (vtable == 0x821E1CD8u) return kind_at(0u, &kind) && kind == 1;      // asyu catch
  if (vtable == 0x821E2478u) return kind_at(0x10u, &kind) && kind == 2;   // DRA3 grab
  return false;
}
// Part 2c-2, the receive filter (§3.2 step 5a; R1_4C_RE_PART2C.md C): is this command of a boss of class `vtable` one
// that only its owner sends in the stock flow? Kinds any PC sends (deaths, hits, catches, fight starts, acks) and
// unreadable payloads are never owner-only. Dracula's controller is not in kBosses: its start (sent by the real host)
// is always kept.
template <typename KindAt>
bool OwnerOnlyCommand(uint32_t vtable, KindAt&& kind_at) {
  uint8_t k = 0, k2 = 0;
  auto u8 = [&](uint32_t off) { return kind_at(off, &k); };
  auto u16 = [&](uint32_t off, uint16_t* v) {  // (big-endian)
    if (!kind_at(off, &k) || !kind_at(off + 1, &k2)) return false;
    *v = static_cast<uint16_t>((k << 8) | k2);
    return true;
  };
  uint16_t w = 0;
  switch (vtable) {
    case 0x821E1CD8u:  // asyu: kind 0 "action" with action (low nibble of +0xD) != 10 (her death)
      return u8(0) && k == 0 && kind_at(0xDu, &k2) && (k2 & 0xF) != 10;
    case 0x821E1F38u:  // brau: u16 kind 1
      return u16(0, &w) && w == 1;
    case 0x821E2658u:  // fafni: kind 1
      return u8(0x10) && k == 1;
    case 0x821E2748u:  // last: u16 kinds 1, 7, 8, 9
      return u16(0, &w) && (w == 1 || w == 7 || w == 8 || w == 9);
    case 0x821E29E0u:  // puppet: kinds 1, 2, 5, 8
      return u8(0) && (k == 1 || k == 2 || k == 5 || k == 8);
    case 0x821E2C68u:  // death: kinds 1, 2
      return u8(0) && (k == 1 || k == 2);
    case 0x821E21A0u:  // fighter: kinds 1, 2, 3
      return u8(0x20) && k >= 1 && k <= 3;
    case 0x821E22E0u:  // x1dr01: kinds 1, 2
      return u8(0xC) && (k == 1 || k == 2);
    case 0x821E2478u:  // DRA3: kinds 1, 3
      return u8(0x10) && (k == 1 || k == 3);
    default:
      return false;
  }
}
// The game's message registrants (82441618 / the receive callback 82613B68): [kRegistrants] + 8 holds up to
// kRegistrantMax 12-byte entries {u16 type, u32 handler @+4, u32 object @+8}, their count a u32 at +0x180.
constexpr uint32_t kRegistrants = 0x8291DA84u, kRegistrantCountAt = 0x180, kRegistrantMax = 32;

// Dracula's forms, in the order of their net ids from the group's base (the controller x1dr00's +0xF3A4: DRA3 = base,
// x1dr01 = base + 1, fighter = base + 2; R1_4C_RE_PART2C.md A1); the controller (no net id of its own) holds the
// phase (u32 +0xF3A8: 0 fighter, 1 x1dr01, 2 DRA3).
constexpr uint32_t kDraculaForms[] = {0x821E2478u /*DRA3*/, 0x821E22E0u /*x1dr01*/, 0x821E21A0u /*fighter*/};
constexpr uint32_t kDraculaController = 0x821E1AE8u;
constexpr uint32_t kControllerBaseAt = 0xF3A4, kControllerPhaseAt = 0xF3A8;
// A form's index from the group's base (0-2), or -1 for any other class.
int DraculaForm(uint32_t vtable);
bool IsBoss(uint32_t vtable);
bool IsBossHandler(uint32_t handler);
// T-api-owner-not-host: the stand-in class of DLC and Enemy Maker module enemies (ctor 82250B78). Its think 82252E88
// runs under the think context and first pushes s86 = 82441F48(me) to the module (82254F80), so with the stand-in
// answered the module decides where this PC owns the enemy; its type-15 receiver (vt+0x80 82254720 -> s83) has no host
// test, so the old owner takes the new owner's commands. The other pushes (init, activate, damaged, died) run without
// a context and give the stock answer until the next think (the modules read s86 in their think). A module boss (s12)
// sends type 10 instead (+0xF3DC, written by 822510C8 online: 10 for a boss, else 15): kept with the host (Movable).
// HoD Tools docs/research/R1_OWNER_NOT_HOST_DLC_RE.md.
constexpr uint32_t kStandin = 0x821E1960u;
constexpr uint32_t kStandinTypeAt = 0xF3DC;
// The classes whose host checks answer per enemy: the c1 classes, the bosses and the module stand-in.
inline bool IsAnswered(uint32_t vtable) { return IsC1(vtable) || IsBoss(vtable) || vtable == kStandin; }
// The game's boss command types (10; Dracula's forms 11-13).
constexpr bool IsBossType(uint32_t type) { return type >= 10 && type <= 13; }

// Reads the owner's copy of an enemy: u8 / u32 at a byte offset from the object (false when unreadable).
struct Reader {
  virtual bool U8(uint32_t offset, uint8_t* out) const = 0;
  virtual bool U32(uint32_t offset, uint32_t* out) const = 0;
  virtual ~Reader() = default;
};
// May the enemy of class `vtable` change owner now? True for every class but the bosses, which change owner only at
// their safe point (between actions, no command pending: R1_4C_RE_PART2.md summary table). A Dracula form only while it
// is the active one (+0x117) at its safe point (R1_4C_RE_PART2C.md A3); its group follows it. A module stand-in only
// when it is not a module boss (kStandinTypeAt not 10: a boss has no known safe point, so it stays with the host). An
// unreadable field counts as "not now".
bool Movable(uint32_t vtable, const Reader& r);

// A new owner takes over (B-fork-owner-change-sleeps). Where the owner decides, Dullahan and the Final Guard put every other PC's
// copy in a wait state that only an order ends (the owner's own copy has its order at once). On a PC that comes to own
// one while its copy waits there nothing would ever decide again, on the old owner's PC neither: he stood still for good.
// The other type-15 classes ask for their owner again while they wait.
//   Dullahan (82305700): command +0xF3AC 13, no order (+0xF4E4) and none in the mailbox (+0xF4F8). His rest (12) decides
//     at its end; before his entrance (+0xF4BE is set at its end, on every PC) he is still asleep: command 1, which looks for
//     a player each frame. The step is +0xF3B4, and from 17 on +0xF3B8 is his death, which command 13 begins itself.
//     His wake byte +0xF3A8 is set only where he is decided for, or was hit: without it an awake one would sleep again,
//     or play his entrance twice (82302B70).
//   Final Guard (82310E58): state +0xF448, no order (+0xF430), none in the mailbox (+0xF3B4), his fight room known
//     (u16 +0xF3F8). With +0xF44C set he begins the state again, and there he decides. (Alone: NoOrderYet below.)
//   Death (822BC260): every PC picks its brain's mode (+0xFAB8) itself, so near the fight's start, or when the players leave
//     his room, one PC can be in mode 2 or 4 (before the fight, nobody there) while the owner fights. It leaves them only
//     in state 0 (+0xF3A4), which a fight has only during a transition (+0xF3A8), when the brain doesn't run. In state 1
//     or 2 its owner goes to mode 0 with its timer (+0xFAB4) up, and picks again. (An owner that picked 2 or 4 itself
//     is in a transition at once, and then in another state.)
//     In state 0 without a transition (the end of a command 0) his owner goes through mode 1 to 3 and orders command 1 in the same think.
//     A copy that came to mode 3 first waits there for that command (822BC2EC), for as long as a player is in his room: when its PC owns
//     him then, he goes to mode 0 in the same way, and orders it. His owner is never there himself: his order is a transition at once,
//     or alone state 1 (B-fork-death-second-wait). Modes 2 and 4 the game leaves by itself in state 0.
constexpr uint32_t kDullahan = 0x821E3DC0u, kFinalGuard = 0x821E3FB0u, kDeath = 0x821E2C68u;
constexpr bool Parks(uint32_t vtable) { return vtable == kDullahan || vtable == kFinalGuard || vtable == kDeath; }
struct Write {
  uint32_t offset = 0, value = 0;
  bool byte = false;  // else a u32
};
// What to write before the think of an enemy this PC decides for now: empty when it needs nothing, or a field is unreadable.
// `alone`: nobody else is in the room. The game is offline then (8243F6D0), and Dullahan and the Final Guard wait a moment without an
// order before each move and end that wait themselves. Begun anew before every think it would never end, so it is left alone.
// Death's modes the game doesn't leave by itself then either.
std::vector<Write> TakeOver(uint32_t vtable, const Reader& r, bool alone);
// Before every think of a Final Guard in his wait, whoever decides for him (B-fork-final-guard-no-order-crash). Alone the game ends the wait by
// calling what is in his next state +0xF450. Only an order (8230EBE0) or his own choice (823133B0) writes it, not his constructor: when his
// owner leaves before the first order of all, it is no state of his and the game crashes. The wait itself goes in: he begins it again,
// alone, and there he chooses. The next order or choice overwrites it; nothing else reads the field.
std::vector<Write> NoOrderYet(uint32_t vtable, const Reader& r);

// Type-15 payloads start with the enemy's net id as a u32 (big-endian; the enemy's u16 at +552).
constexpr uint16_t NetIdOf(uint32_t first_word) { return static_cast<uint16_t>(first_word & 0xFFFFu); }

class Commands {
 public:
  void Reset();
  // This PC sent a type-15 command for `net_id`.
  void Sent(uint16_t net_id);
  uint16_t SentCount(uint16_t net_id) const;
  // A type-15 command for `net_id` arrived from the member `from` (virtual address).
  void Received(uint32_t from, uint16_t net_id);
  uint16_t ReceivedCount(uint32_t from, uint16_t net_id) const;
  // An OWN gave `net_id` to this PC from `old_owner`, whose count was `last_cmd`: hold decisions.
  void Hold(uint16_t net_id, uint32_t old_owner, uint16_t last_cmd, uint32_t now);
  // Ownership left this PC (or a newer OWN replaced the hold): no hold.
  void Drop(uint16_t net_id);
  // True while the hold for `net_id` lasts at net frame `now`; a finished hold is removed (`ended` set once, with
  // `timed_out` telling why).
  bool Holding(uint16_t net_id, uint32_t now, bool* ended = nullptr, bool* timed_out = nullptr);
  size_t Holds() const { return holds_.size(); }
  std::vector<uint16_t> HeldIds() const;

 private:
  struct Held {
    uint32_t old_owner = 0;
    uint16_t last_cmd = 0;
    uint32_t since = 0;
  };
  std::map<uint16_t, uint16_t> sent_;
  std::map<std::pair<uint32_t, uint16_t>, uint16_t> recv_;
  std::map<uint16_t, Held> holds_;
};

// One enemy whose owner is not the host (owners::Owners::NotHost).
struct Row {
  uint16_t net_id = 0;
  uint32_t owner = 0;
};

// The answers for the hook: net id -> "this PC owns it and may decide now". Only enemies whose owner is not the
// host are listed; any other enemy keeps the stock answer. `holding(net_id)` says whether a hold lasts.
template <typename HoldFn>
std::unordered_map<uint16_t, bool> Answers(const std::vector<Row>& not_host, uint32_t self, HoldFn&& holding) {
  std::unordered_map<uint16_t, bool> out;
  out.reserve(not_host.size());
  for (const Row& r : not_host) out[r.net_id] = r.owner == self && !holding(r.net_id);
  return out;
}

}  // namespace online::game::hostctx
