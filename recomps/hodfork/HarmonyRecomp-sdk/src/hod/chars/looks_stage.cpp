// OpenHoD: looks on the players of a stage and on the book's cards (looks_stage.h).
#include "looks_stage.h"

#include <atomic>
#include <map>
#include <mutex>
#include <optional>
#include <string>

#include "current.h"
#include "looks_game.h"
#include "notinstalled.h"
#include "palette_game.h"

namespace hod::chars::looks {
namespace {

constexpr uint32_t kPlayerList = 20;  // the character table object: -> the players' handles, by slot
constexpr uint32_t kPlayerSlots = 6;  // that list's size (sub_8245C990 refuses a slot past it)
constexpr uint32_t kHandle = 4;       // a player object: its handle
constexpr uint32_t kStandIn = 16;     // the character the game makes when it hasn't got the member's
constexpr uint32_t kShotOwner = 164;  // a shot object: its owner's handle (base constructor 82481D60)

uint32_t L32(const uint8_t* b, uint32_t a) { return current_detail::L32(b, a); }

std::mutex g_late_mu;
std::map<uint32_t, Late> g_late;  // by slot
uint64_t g_late_number = 0;
std::atomic<bool> g_any_late{false};

void DropLate(uint32_t slot) {
  std::lock_guard<std::mutex> lock(g_late_mu);
  g_late.erase(slot);
  g_any_late = !g_late.empty();
}

void ClearLate() {
  std::lock_guard<std::mutex> lock(g_late_mu);
  g_late.clear();
  g_any_late = false;
}

std::optional<Late> LateOf(uint32_t slot) {
  std::lock_guard<std::mutex> lock(g_late_mu);
  const auto it = g_late.find(slot);
  return it == g_late.end() ? std::nullopt : std::optional(it->second);
}

}  // namespace

bool AnyLate() { return g_any_late.load(std::memory_order_relaxed); }

std::vector<Late> Lates() {
  std::lock_guard<std::mutex> lock(g_late_mu);
  std::vector<Late> out;
  for (const auto& [slot, l] : g_late) out.push_back(l);
  return out;
}

void LateColored(const Late& l) {
  const auto all = Installed();
  if (const Look* look = all->Find(l.character, l.look)) SetPlayer(l.slot, std::shared_ptr<const Look>(all, look));
}

std::shared_ptr<const Look> Worn(uint8_t* base, bool own, uint32_t member, uint32_t character) {
  Uuid u;
  if (character == kStandIn || Installed()->All().empty() || !CharacterUuid(character, &u)) return nullptr;
  auto l = own ? LocalLook(base) : OfMember(member, u);
  return l && l->character == u ? l : nullptr;
}

void StageBegin() { ClearPlayers(), ClearLate(), notinstalled::StageBegin(); }

void StageLocal(uint8_t* base) { SetPlayer(0, Worn(base, true, 0, CurrentId(base))); }

uint32_t StageMember(uint8_t* base, uint32_t slot, uint32_t member, bool own, uint32_t position, uint32_t character,
                     uint32_t color) {
  if (!own) notinstalled::StageMember(base, member, character);
  auto l = position == 0xFFFFFFFFu ? nullptr : Worn(base, own, member & 0xFF, character);
  DropLate(slot);
  Uuid u;
  const Uuid said = MemberLook(member & 0xFF);
  const bool custom = !l && !own && position != 0xFFFFFFFFu && character != kStandIn && color < kColors && IsCustom(said) &&
                      CharacterUuid(character, &u);
  bool late = false;
  if (custom) {  // (from one list: colors that come after it find the player late)
    const auto all = Installed();
    const Look* look = all->Find(said);
    if (look && look->character == u) l = std::shared_ptr<const Look>(all, look);
    late = !look;
  }
  SetPlayer(slot, l);
  if (late) {
    std::lock_guard<std::mutex> lock(g_late_mu);
    g_late[slot] = {slot, said, u, uint8_t(color), ++g_late_number};
    g_any_late = true;
  }
  return l ? l->base : color;
}

uint32_t StageRow(uint32_t slot, uint32_t row) {
  const auto l = PlayerLook(slot);
  return l ? l->base : row;
}

int SlotOf(uint8_t* base, uint32_t player) { return SlotOfHandle(base, L32(base, player + kHandle)); }

int SlotOfHandle(uint8_t* base, uint32_t handle) {
  const uint32_t table = L32(base, kTableGlobal), list = table ? L32(base, table + kPlayerList) : 0;
  if (!list || !handle) return -1;
  for (uint32_t i = 0; i < kPlayerSlots; ++i)
    if (L32(base, list + 4 * i) == handle) return int(i);
  return -1;
}

uint32_t SlotBody(uint8_t* base, uint32_t slot) {
  // (first, and also when the look is worn by now: every sprite of this player in this stage takes the same file)
  if (const auto late = LateOf(slot)) {
    if (const uint32_t path = palette::LatePath(base, slot, late->character, late->base)) return path;
    DropLate(slot);
  }
  const auto l = PlayerLook(slot);
  return l ? GuestPath(base, *l) : 0;
}

uint32_t PlayerBody(uint8_t* base, uint32_t player) {
  const int slot = SlotOf(base, player);
  return slot < 0 ? 0 : SlotBody(base, uint32_t(slot));
}

uint32_t EffectPath(uint8_t* base, uint32_t owner, uint32_t path) {
  const int slot = SlotOfHandle(base, owner);
  const auto l = slot < 0 ? nullptr : PlayerLook(uint32_t(slot));
  if (!l || (l->effects.empty() && !l->runtime) || !path) return path;
  std::string file = reinterpret_cast<const char*>(base + path);
  for (char& c : file)
    if (c >= 'A' && c <= 'Z') c = char(c - 'A' + 'a');
  if (l->runtime) {  // (a custom palette: the weapons in the costume's color are found in their files)
    const uint32_t own = file.find(':') == std::string::npos ? palette::WeaponPath(base, l->uuid, file) : 0;
    return own ? own : path;
  }
  for (const Effect& e : l->effects) {  // (`art` is in lower case and has no drive)
    if (e.art != file) continue;
    const uint32_t own = GuestPath(base, l->package, e.body);
    return own ? own : path;
  }
  return path;
}

uint32_t OwnBody(uint8_t* base, uint32_t owner, uint32_t path) {
  const int slot = SlotOfHandle(base, owner);
  const auto l = slot < 0 ? nullptr : PlayerLook(uint32_t(slot));
  if (!l || !path) return path;
  const std::string own = PlayerFile(uint32_t(slot));
  if (own.empty() || FileKey(reinterpret_cast<const char*>(base + path)) != own) return path;
  const uint32_t look = GuestPath(base, *l);
  return look ? look : path;
}

uint32_t ShotBody(uint8_t* base, uint32_t shot, uint32_t path) {
  return shot ? OwnBody(base, L32(base, shot + kShotOwner), path) : path;
}

}  // namespace hod::chars::looks
