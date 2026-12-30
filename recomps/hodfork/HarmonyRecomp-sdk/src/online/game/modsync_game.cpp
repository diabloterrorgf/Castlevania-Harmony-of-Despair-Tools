// OpenHoD online: a script mod's messages reach the same mod on the other PCs, the game side (modsync.h).
//
// - Our table (the behaviour engine's mods, SetOurMods) goes to each member on the side channel's reliable lane.
// - The cast record's parser (hod/net/ports_player.cpp, through records_ids.h) asks MapEntry for each entry on the mods'
//   channel: the sender's number for a mod becomes ours before the engine sees it, or the entry is left out.
// - The players are told once per member and mod: on the PC that lacks the mod when a message of it comes in, and on the
//   sender's when one goes out. A script character's own records say nothing: a missing character has idsync's notice.

#include "modsync_game.h"

#include <atomic>
#include <format>
#include <mutex>
#include <set>
#include <string>
#include <utility>

#include <rex/logging/log_category.h>

#include "../../hod/net/records_ids.h"
#include "../../hod/texts.h"
#include "chsync.h"
#include "game.h"
#include "idsync_game.h"
#include "members.h"
#include "side.h"
#include "vnet.h"
#include "xnet.h"

namespace online::game::modsync {
namespace {

using hod::texts::Both;
using hod::texts::In;
using hod::texts::Msg;

struct State {
  std::atomic<bool> armed{false};
  Tables tables;
  std::mutex send_mu;  // one table at a time: an older one never goes out after a newer one, nor between its parts
  std::mutex mu;  // guards below
  std::set<std::string> noticed;  // notices given once per session
  std::set<uint16_t> sent;        // our mods that sent a message: a member whose table comes later is judged then
  std::atomic<uint64_t> changed{0}, missing{0}, unknown{0}, parts_in{0}, parts_out{0};
};

State& S() {
  static State* s = new State();  // never destroyed: the pump or a game thread may still call in at exit
  return *s;
}

// How the notices call it: a level's script has no name of its own (tools/hodlib/levelscript.py: level-<part of its UUID>).
std::string Label(const Mod& m, int lang) {
  return m.id.rfind("level-", 0) == 0 ? In(lang, Msg::kLevelScript) : In(lang, Msg::kTheMod, {m.id});
}

std::string MemberName(uint32_t vaddr, int lang = hod::textkeys::kEn) {
  for (const auto& m : vnet::Members())
    if (m.vaddr == vaddr && !m.name.empty()) return m.name;
  return In(lang, Msg::kMember, {IpText(vaddr)});
}

bool FirstTime(const std::string& key) {
  std::lock_guard lock(S().mu);
  return S().noticed.size() < chsync::kMaxSaid && S().noticed.insert(key).second;
}

void Notice(Msg m, uint32_t vaddr, const Mod& mod) {
  const hod::texts::Line line =
      Both([&](int lang) { return In(lang, m, {MemberName(vaddr, lang), Label(mod, lang)}); });
  REXLOG_WARN("[online] mods: {}", line.log);
  vnet::PostNotice(line.text);
}

void TellSender(uint32_t vaddr, const Mod& ours) {
  if (idsync::LacksOurCharacter(vaddr)) return;  // (it was told: the script is the character's, else the join is refused)
  if (!FirstTime(std::format("{}/lacks/{}", vaddr, ours.id))) return;
  Notice(Msg::kTheyLackMod, vaddr, ours);
}

void TellReceiver(uint32_t vaddr, const Mod& theirs) {
  if (idsync::ShowsStandIn(vaddr)) return;
  if (!FirstTime(std::format("{}/sends/{}", vaddr, theirs.id))) return;
  Notice(Msg::kYouLackMod, vaddr, theirs);
}

void OnPart(uint32_t from, const uint8_t* data, size_t size) {  // (pump thread)
  Part p;
  if (!DecodePart(data, size, &p)) {
    ONLINE_LOG("mods: a malformed mod table from {} ({} bytes): ignored", IpText(from), size);
    return;
  }
  S().parts_in.fetch_add(1, std::memory_order_relaxed);
  if (p.first) ONLINE_LOG("mods: {} sent its script mods ({} in this part)", MemberName(from), p.mods.size());
  S().tables.Apply(from, p);
  if (!p.last) return;
  std::set<uint16_t> sent;
  {
    std::lock_guard lock(S().mu);
    sent = S().sent;
  }
  for (uint16_t tag : sent)
    if (Mod ours; S().tables.Lacks(from, tag, &ours)) TellSender(from, ours);
}

// records_ids.h's second slot (set while armed): an entry on the mods' channel, from game member `member`, in place.
// False: it is left out. The thread that parses records.
bool MapEntry(uint32_t member, uint8_t entry[20]) {
  if (!S().armed.load(std::memory_order_relaxed)) return true;
  uint16_t tag = 0, local = 0;
  const Carrier c = TagOf(entry, &tag);
  if (c == Carrier::kNone) return true;
  members::Member m;
  const uint8_t id = static_cast<uint8_t>(member & 0xFF);
  if (!members::ById(id, &m) && !(members::Refresh() && members::ById(id, &m))) m = {}, m.vaddr = 0;  // (not known)
  else if (m.local) return true;
  Mod theirs;
  switch (S().tables.ToLocal(m.vaddr, tag, &local, &theirs)) {
    case How::kKeep:
    case How::kNobody: return true;
    case How::kChanged:
      S().changed.fetch_add(1, std::memory_order_relaxed);
      SetTag(entry, c, local);
      return true;
    case How::kMissing:
      S().missing.fetch_add(1, std::memory_order_relaxed);
      if (c == Carrier::kMessage) TellReceiver(m.vaddr, theirs);
      return false;
    case How::kUnknown: S().unknown.fetch_add(1, std::memory_order_relaxed); return false;
  }
  return true;
}

}  // namespace

void SetOurMods(std::vector<Mod> mods) {
  S().tables.SetOurs(std::move(mods));
  if (!S().armed.load()) return;
  const uint32_t self = vnet::SelfAddress();
  for (const auto& m : vnet::Members())
    if (m.online && m.vaddr && m.vaddr != self) SendTablesTo(m.vaddr);
}

void Arm(bool on) {
  if (S().armed.load() || !on) return;
  {
    std::lock_guard lock(S().mu);
    S().noticed.clear();
    S().sent.clear();
  }
  S().tables.Clear();
  side::SetKindHandler(kKind, &OnPart);
  S().armed.store(true);
  hod::net::records::SetModMapper(&MapEntry);
  ONLINE_LOG("mods: script messages find their mod by UUID ({} script mods here)", S().tables.Ours().size());
}

void Disarm() {
  if (!S().armed.exchange(false)) return;
  hod::net::records::SetModMapper(nullptr);
  side::SetKindHandler(kKind, nullptr);
  S().tables.Clear();
  ONLINE_LOG("mods: {} records renumbered, {} of mods not here, {} of unlisted ones; parts {} in, {} out",
             S().changed.load(), S().missing.load(), S().unknown.load(), S().parts_in.load(), S().parts_out.load());
}

bool SendTablesTo(uint32_t vaddr) {
  if (!S().armed.load()) return true;
  std::lock_guard serial(S().send_mu);  // (the pump at a join, the game thread as the scripts change)
  for (const auto& w : EncodeTable(S().tables.Ours())) {
    if (!side::SendKind(kKind, vaddr, w.data(), w.size(), side::Lane::kReliable)) return false;
    S().parts_out.fetch_add(1, std::memory_order_relaxed);
  }
  return true;
}

bool TablesHere(uint32_t vaddr) { return !S().armed.load() || S().tables.Complete(vaddr); }

void Forget(uint32_t vaddr) { S().tables.Forget(vaddr); }

bool FromMember(uint32_t vaddr, uint16_t tag, uint16_t* local, bool message) {
  *local = tag;
  if (!S().armed.load(std::memory_order_relaxed)) return false;
  Mod theirs;
  switch (S().tables.ToLocal(vaddr, tag, local, &theirs)) {
    case How::kKeep: return true;
    case How::kChanged: S().changed.fetch_add(1, std::memory_order_relaxed); return true;
    case How::kMissing:
      S().missing.fetch_add(1, std::memory_order_relaxed);
      if (message) TellReceiver(vaddr, theirs);
      return false;
    case How::kNobody:
    case How::kUnknown: S().unknown.fetch_add(1, std::memory_order_relaxed); return false;
  }
  return false;
}

bool SameLayout(uint32_t vaddr, uint16_t tag, uint64_t layout) {
  return !S().armed.load(std::memory_order_relaxed) || S().tables.HasLayout(vaddr, tag, layout);
}

void OnModSend(uint16_t tag) {
  if (!S().armed.load(std::memory_order_relaxed)) return;
  {
    std::lock_guard lock(S().mu);
    S().sent.insert(tag);
  }
  Mod ours;
  for (uint32_t vaddr : S().tables.Lacking(tag, &ours)) TellSender(vaddr, ours);
}

}  // namespace online::game::modsync
