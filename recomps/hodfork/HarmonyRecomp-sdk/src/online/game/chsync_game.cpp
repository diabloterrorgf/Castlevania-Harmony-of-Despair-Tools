// OpenHoD online: chapters synced by UUID, the game side (chsync.h, chsync_game.h).
//
// - Our table: every chapter number the identity registry (src/hod/ids) knows a UUID for (the official chapters and
//   the numbers the tools assigned this start, hodmods\identity.txt). Sent on the side channel's reliable lane
//   (kind kKind) to each member when it appears, to a member whose game was started again (Member::joins), and again to
//   all when it changes.
// - A member that is here while one of its tables (chapters, mods, ids) isn't (sent on a link that was going, or forgotten when the host's roster came
//   later than the table) is asked for all its tables again (side::AskAll), kAskAfterMs after it appeared and then every
//   kAskEveryMs, kAskMax times at most. An answer never asks back, and a join that goes well is over long before.
// - Their tables arrive on the pump thread and are kept by virtual address.
// - nettap's dispatch tap (before R1's) translates the chapter byte of a received type-4 / type-5 sub-op 0 message in
//   the receive buffer, before the game's handler reads it. A sender whose table is not here yet is held: its
//   messages are dropped from the receive callback and kept, in order, and the game frame end (hook api_frame_end,
//   subscribed only while something is held) hands them to the receive callback sub_82613B68 again once the table
//   came (the dispatch tap then translates them like any other). After kHoldFrames with no table they are dropped
//   (a stage start: this PC leaves the session, with a notice).
// - A chapter not installed here: the room state goes to the game with a chapter this PC has in its place (the message also
//   tells who its sender is, and the game needs a chapter it knows), but the lobby shows the host's number and the level's name
//   (hod/ports/room_level.h), with a notice; the stage start is dropped and this PC leaves the session with a notice. Never
//   another stage.
// - Another version of a chapter installed here (its stage fingerprints differ, T-recomp-fork-stage-version-check): the
//   room state goes to the game with our number for it (the message also tells who its sender is, and nothing of the stage
//   is loaded for it), with a notice ("You have a different version of this stage than the host"); the stage start is
//   dropped and this PC leaves the session, as for a missing chapter. The host is told who. An unknown fingerprint on
//   either side is never compared.
// - The host is told, when it sends a room state or a stage start, which members have not got that chapter.

#include "chsync_game.h"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstring>
#include <deque>
#include <format>
#include <map>
#include <memory>
#include <mutex>
#include <random>
#include <set>
#include <string>
#include <vector>

#include <rex/kernel/guest_memory.h>
#include <rex/kernel/memory_view.h>
#include <rex/kernel/title_runtime.h>
#include <rex/logging/log_category.h>
#include <rex/ppc/call.h>
#include <rex/ppc/context.h>

#include "../../hod/bus.h"
#include "../../hod/ids/ids_game.h"
#include "../../hod/ids/registry.h"
#include "../../hod/net/char_tail.h"
#include "../../hod/platform/platform.h"
#include "../../hod/ports/chapter_unlocks.h"
#include "../../hod/ports/room_level.h"
#include "../../hod/survivalarena.h"
#include "../../hod/texts.h"
#include "chsync.h"
#include "game.h"
#include "idsync_game.h"
#include "enemywords_game.h"
#include "modmsg_game.h"
#include "modsync_game.h"
#include "members.h"
#include "palsync_game.h"
#include "privacy.h"
#include "countsync_game.h"
#include "seedwait_game.h"
#include "side.h"
#include "vnet.h"
#include "xnet.h"

namespace online::game::chsync {
namespace {

namespace ct = hod::net::chartail;
using hod::texts::Both;
using hod::texts::In;
using hod::texts::Msg;

constexpr uint32_t kReceive = 0x82613B68;  // the session's receive callback (sender member id, type, data, len)
constexpr int kRosterSlot = 2;             // vnet roster hook slot (0 lobby, 1 side channel)
constexpr int kHoldFrames = 600;           // ~10 s at 60 fps: a sender's table that has not come by then never will
constexpr size_t kHoldLimit = 16384;       // held messages of all senders (a guard: at most 1 KB each, ~10 s of them); beyond it new
                                           // ones are dropped (counted)
constexpr uint64_t kAskAfterMs = 1000, kAskEveryMs = 2000;
constexpr uint32_t kContextMode = 0x800B, kModeSurvival = 1;   // a session's context: co-op or Survival
constexpr uint64_t kSayAgainMs = 20000;   // one level missing here (a search's room, or the host picks it again) is said again only after that
constexpr int kAskMax = 10;  // ~19 s: longer than a dead direct link takes to be noticed (the questions go into it until then)
// The stage list (sub_825926B0 / sub_82592710): [0x8291D9C8] -> +0xCC begin, +0xD0 end of a vector of entry
// pointers; an entry's first word is its chapter number.
constexpr uint32_t kStageListGlobal = 0x8291D9C8, kListBegin = 0xCC, kListEnd = 0xD0;

struct Held {
  uint8_t id = 0;       // the game's member id of the sender
  uint32_t vaddr = 0;   // 0 while the member map does not know the sender yet
  uint32_t type = 0;
  uint32_t room = 0;    // members::Rooms() when it came: `id` names its sender in that room only
  std::vector<uint8_t> bytes;
  int frames = 0;
};

struct Wait {
  uint64_t next_ask = 0;  // SteadyMs
  int asks = 0;
};

uint64_t SteadyMs() {
  return static_cast<uint64_t>(std::chrono::duration_cast<std::chrono::milliseconds>(
                                   std::chrono::steady_clock::now().time_since_epoch())
                                   .count());
}

struct State {
  std::atomic<bool> armed{false};
  hod::bus::Owner* owner = nullptr;
  Tables tables;
  std::mutex mu;  // guards below
  std::vector<Entry> ours;     // our table as last made (Renew), its version and its wire form
  uint64_t version = 0;
  std::vector<uint8_t> wire;
  hod::chapters::online::Unlock open;  // what this PC has open, as the game said it last (StateUnlocks)
  std::map<uint32_t, uint32_t> told;   // members that have our current table -> the Member::joins of the game that has it
  std::map<uint32_t, uint32_t> joins;  // the online members' Member::joins as last seen
  std::map<uint32_t, Wait> waiting;    // online members whose tables haven't all come since they appeared or were started again
  uint64_t (*now_ms)() = &SteadyMs;    // (tests have their own clock)
  std::deque<Held> held;
  // Senders whose held messages were taken out of `held` and are being handed over now: a new message from one of
  // them waits (is held) until that batch has gone, so its messages keep their order.
  std::map<uint8_t, int> draining;
  std::atomic<void (*)(const std::string&)> screen{nullptr};
  std::map<std::string, uint64_t> said;   // a level that is missing here ("<search or room>/<vaddr>/<uuid>/..") -> when that was said last
  std::set<std::string> noticed;   // notices given once per session ("<vaddr>/<uuid>/<what>")
  // This PC's stage fingerprints by chapter UUID (the Mod Loader's kinds\stage_fp.txt, read at Arm; empty: none known,
  // nothing compared). Written only at Arm, before the handlers are set.
  std::map<Uuid, uint64_t> fingerprints;
  std::atomic<bool> any_held{false};  // held or draining is not empty
  std::atomic<bool> any_waiting{false};  // waiting is not empty
  // The guest address of the buffer being handed to the receive callback by Deliver (0: none). Only a message in
  // that buffer is a re-injected one: a message another thread receives meanwhile has its own buffer.
  std::atomic<uint32_t> reinject_buf{0};
  std::atomic<uint64_t> translated{0}, same{0}, missing{0}, no_uuid{0}, held_count{0}, held_dropped{0},
      reinjected{0}, tables_in{0}, tables_out{0}, asked{0}, different{0};
};

State& S() {
  static State* s = new State();  // never destroyed: the pump or a game thread may still call in at exit
  return *s;
}

bool LocalOfImpl(const Uuid& u, uint32_t* out) {
  hod::ids::Uuid id;
  std::memcpy(id.b, u.data(), 16);
  uint32_t n = 0;
  if (!hod::ids::IndexOf(hod::ids::Kind::Chapter, id, &n) || n == 0 || n > kLastChapter) return false;
  *out = n;
  return true;
}

bool UuidOfImpl(uint32_t n, Uuid* out) {
  hod::ids::Uuid id;
  if (!hod::ids::UuidOf(hod::ids::Kind::Chapter, n, &id)) return false;
  std::memcpy(out->data(), id.b, 16);
  return true;
}

// This PC's game has a chapter of that number: its stage list, as RowToNumber reads it. True while the list isn't
// made yet or can't be read (the number is then kept, as without this check).
uint32_t RowCount() {
  const auto word = [](uint32_t addr) {
    const uint8_t* b = G<uint8_t>(addr);
    return b ? (uint32_t(b[0]) << 24) | (uint32_t(b[1]) << 16) | (uint32_t(b[2]) << 8) | b[3] : 0u;
  };
  const uint32_t list = word(kStageListGlobal);
  if (!list) return 0;
  const uint32_t begin = word(list + kListBegin), end = word(list + kListEnd);
  return begin && end > begin ? (end - begin) / 4 : 0;
}
bool HasNumberImpl(uint32_t n) {
  bool any = false;
  for (uint32_t row = 0, rows = RowCount(); row < rows; ++row) {
    uint32_t at = 0;
    if (!RowToNumber(row, &at)) continue;
    if (at == n) return true;
    any = true;
  }
  return !any;
}

uint8_t* GuestBase() {
  auto* memory = REX_GUEST_MEMORY();
  return memory ? memory->GetView().GetVirtualMembase() : nullptr;
}
bool InSurvivalRoom() {
  uint8_t* base = GuestBase();
  return base && hod::survivalarena::InRoom(base);
}
// Survival can play our chapter of that number (hod/survivalarena.h).
bool SurvivalPlays(uint32_t n) {
  uint8_t* base = GuestBase();
  return !base || hod::survivalarena::PlaysChapter(base, n);
}

uint64_t FpOfImpl(const Uuid& u) {
  auto it = S().fingerprints.find(u);
  return it == S().fingerprints.end() ? 0 : it->second;
}

// kinds\stage_fp.txt (T-recomp-fork-stage-version-check). No file or a bad one: no fingerprints, nothing compared.
void LoadFingerprints() {
  S().fingerprints.clear();
  std::string text;
  const hod::platform::FileRead read = hod::platform::ReadWholeFile(hod::platform::KindFile("stage_fp.txt"), 4u << 20, &text);
  if (read == hod::platform::FileRead::kMissing) return;
  std::string why;
  if (read != hod::platform::FileRead::kOk || !ParseFingerprints(text, &S().fingerprints, &why)) {
    REXLOG_WARN("[online] chapters: stage_fp.txt {}: stage versions are not compared",
                read != hod::platform::FileRead::kOk ? std::string("can't be read") : why);
    return;
  }
  ONLINE_LOG("chapters: {} stage fingerprint(s) from stage_fp.txt", S().fingerprints.size());
}

std::string OurName(const Uuid& u) {
  hod::ids::Uuid id;
  std::memcpy(id.b, u.data(), 16);
  return CleanLabel(hod::ids::NameOf(hod::ids::Kind::Chapter, id));
}

// The level, for a notice: its name, else its UUID, or (kMissing with no UUID from the sender) that the numbers name two levels.
std::string LevelText(const Uuid& u, const std::string& name, int lang) {
  return u == Uuid{}     ? In(lang, Msg::kLevelNoId)
         : name.empty() ? In(lang, Msg::kLevelId, {FormatUuid(u)})
                        : In(lang, Msg::kNamed, {name});
}

// The room's host may be the sender: it is, or the host isn't known yet.
bool NotTheHosts(uint8_t id);

// A chapter this PC has, whatever it is (0: the stage list isn't there).
uint32_t AnyChapter() {
  uint32_t n = 0;
  for (uint32_t row = 0; RowToNumber(row, &n); ++row)
    if (n) return n;
  return 0;
}

std::set<uint32_t> OnlineMembers() {  // (call with no lock of ours held: vnet takes its own)
  std::set<uint32_t> online;
  const uint32_t self = vnet::SelfAddress();
  for (const auto& m : vnet::Members())
    if (m.online && m.vaddr && m.vaddr != self) online.insert(m.vaddr);
  return online;
}

// Drop held messages of senders that are gone (call with S().mu held).
void DropHeldLocked(const std::set<uint32_t>& online, int only_id) {
  for (auto it = S().held.begin(); it != S().held.end();) {
    const bool gone = only_id >= 0 ? it->id == only_id : (it->vaddr && !online.count(it->vaddr));
    if (gone) {
      S().held_dropped.fetch_add(1, std::memory_order_relaxed);
      it = S().held.erase(it);
    } else {
      ++it;
    }
  }
  S().any_held.store(!S().held.empty() || !S().draining.empty());
}

// Our table: every chapter number with a UUID, and every one of the stage list (`open` has them all), with what is open.
std::vector<Entry> OurTable(const hod::chapters::online::Unlock& open) {
  std::set<uint32_t> numbers;
  for (const uint32_t n : hod::ids::Current()->Numbers(hod::ids::Kind::Chapter)) numbers.insert(n);
  for (const auto& [n, o] : open.of) numbers.insert(n);
  std::vector<Entry> t;
  t.reserve(numbers.size());
  for (const uint32_t n : numbers) {
    Entry e;
    e.number = n;
    if (UuidOfImpl(n, &e.uuid)) {
      e.fingerprint = FpOfImpl(e.uuid);
      if (!hod::ids::IsOfficial(hod::ids::Kind::Chapter, n)) e.name = OurName(e.uuid);  // (every PC knows the others)
    }
    const auto o = open.At(n);
    e.normal = o.normal;
    e.hard = o.hard;
    t.push_back(std::move(e));
  }
  return InOrder(std::move(t));
}

// (S().mu held) Our table made anew: true when it isn't as last sent, and then it has the next version.
bool RenewLocked() {
  std::vector<Entry> now = OurTable(S().open);
  if (!S().wire.empty() && now == S().ours) return false;
  S().ours = std::move(now);
  ++S().version;
  S().wire = EncodeTable(S().ours, S().version);
  return true;
}

std::string MemberName(uint32_t vaddr, int lang = hod::textkeys::kEn) {
  for (const auto& m : vnet::Members())
    if (m.vaddr == vaddr && !m.name.empty()) return m.name;
  return In(lang, Msg::kMember, {IpText(vaddr)});
}

// Once per session for one key.
bool FirstTime(const std::string& key) {
  std::lock_guard lock(S().mu);
  return S().noticed.size() < chsync::kMaxSaid && S().noticed.insert(key).second;
}

// (they come in this order on one lane, but the host's word that the member is offline can fall between them and have the first
// ones forgotten: the chapter table alone doesn't say that the others are here)
bool AllTablesHere(uint32_t vaddr) {
  return S().tables.Has(vaddr) && modsync::TablesHere(vaddr) && idsync::TablesHere(vaddr);
}

// (roster hook, pump thread) Our table to every online member that has not got it; forget those gone. A member whose game was
// started again may never have been offline (its game crashed, and was back before the old link timed out): all is new to it.
// What it told us before stays until its new tables replace it: they may be here already, ahead of the roster.
void OnRoster() {
  if (!S().armed.load()) return;
  std::vector<uint8_t> wire;
  uint64_t version = 0;
  const std::vector<mesh::Member> all = vnet::Members();
  const uint32_t self = vnet::SelfAddress();
  std::map<uint32_t, uint32_t> online;  // address -> joins
  for (const auto& m : all)
    if (m.online && m.vaddr && m.vaddr != self) online[m.vaddr] = m.joins;
  std::vector<std::pair<uint32_t, uint32_t>> to;
  std::vector<uint32_t> restarted;
  std::set<uint32_t> complete;  // (read before our lock: the other two have their own)
  for (const auto& [v, joins] : online)
    if (AllTablesHere(v)) complete.insert(v);
  {
    std::lock_guard lock(S().mu);
    std::set<uint32_t> same;  // (the game we knew)
    for (const auto& [v, joins] : online) {
      const auto was = S().joins.find(v);
      const bool again = was != S().joins.end() && was->second != joins;
      if (again) restarted.push_back(v);
      else same.insert(v);
      // (started again: the table we have may be the old game's. Should the new one have come ahead of the roster, it only
      // comes once more.)
      if (again || (was == S().joins.end() && !complete.count(v))) S().waiting[v] = {S().now_ms() + kAskAfterMs, 0};
    }
    for (auto it = S().waiting.begin(); it != S().waiting.end();)
      it = online.count(it->first) ? std::next(it) : S().waiting.erase(it);
    S().any_waiting.store(!S().waiting.empty());
    S().joins = online;
    DropHeldLocked(same, -1);  // (a sender gone: its held messages never go to the game, nor time out into a leave)
    if (RenewLocked()) S().told.clear();  // (a new table: everyone hears it again)
    wire = S().wire;
    version = S().version;
    for (auto it = S().told.begin(); it != S().told.end();)
      it = online.count(it->first) ? std::next(it) : S().told.erase(it);
    for (const auto& [v, joins] : online)
      if (auto t = S().told.find(v); t == S().told.end() || t->second != joins) to.push_back({v, joins});
  }
  for (uint32_t v : restarted) {
    ONLINE_LOG("chapters: {}'s game was started again: our tables go to it again", MemberName(v));
    idsync::LeftRoom(v);  // (the character it had in the room went with the old game)
    modmsg::Forget(v);    // (nothing is on the way to the old game)
    enemywords::Forget(v);
  }
  // (theirs: a member gone sends a new table when it comes back)
  for (const auto& m : all)
    if (!m.online && m.vaddr) {
      S().tables.Forget(m.vaddr);
      idsync::Forget(m.vaddr);
      modsync::Forget(m.vaddr);
      modmsg::Forget(m.vaddr);
      enemywords::Forget(m.vaddr);
    }
  bool newer = false;
  for (const auto& [v, joins] : to) {
    const bool mods = modsync::SendTablesTo(v);
    idsync::SendTablesTo(v);  // (first, on the same ordered lane: our chapter table arriving means these did too)
    if (side::SendKind(kKind, v, wire.data(), wire.size(), side::Lane::kReliable) && mods) {
      std::lock_guard lock(S().mu);
      S().tables_out.fetch_add(1, std::memory_order_relaxed);
      if (S().version == version) S().told[v] = joins;
      else newer = true;  // (StateUnlocks made another one meanwhile, and did not know that this member has a table)
    }
  }
  if (newer) OnRoster();
}

// (game thread, chapter_unlocks.h SetStateUnlocks) What this PC has open, just before a message that counts on it: a change
// goes to everyone who has our table, on the reliable lane. The message names the version, so it can't be read too early.
uint64_t StateUnlocks(const hod::chapters::online::Unlock& now) {
  if (!S().armed.load()) return 0;
  std::vector<uint32_t> to;
  std::vector<uint8_t> wire;
  uint64_t version = 0;
  {
    std::lock_guard lock(S().mu);
    if (!S().wire.empty() && now == S().open) return S().version;
    S().open = now;
    if (!RenewLocked()) return S().version;
    version = S().version;
    wire = S().wire;
    for (const auto& [v, joins] : S().told) to.push_back(v);  // (the others get it with the rest of our tables: OnRoster)
  }
  for (const uint32_t v : to) {
    if (side::SendKind(kKind, v, wire.data(), wire.size(), side::Lane::kReliable)) {
      S().tables_out.fetch_add(1, std::memory_order_relaxed);
      continue;
    }
    std::lock_guard lock(S().mu);
    S().told.erase(v);
  }
  return version;
}

// (pump thread) A member that never got our tables asks for them: they go again, at once or when it is in our roster.
void OnAskedAll(uint32_t from) {
  if (!S().armed.load()) return;
  ONLINE_LOG("chapters: {} asks for our tables again", MemberName(from));
  {
    std::lock_guard lock(S().mu);
    S().told.erase(from);
  }
  OnRoster();
  palsync::AskedAll(from);  // (the worn custom palette too)
}

// (game thread) Ask the members whose tables should have come by now.
void AskWaiting() {
  std::vector<std::pair<uint32_t, int>> ask;
  {
    std::lock_guard lock(S().mu);
    const uint64_t now = S().now_ms();
    for (auto it = S().waiting.begin(); it != S().waiting.end();) {
      Wait& w = it->second;
      if (now < w.next_ask) {
        ++it;
        continue;
      }
      ask.push_back({it->first, ++w.asks});
      w.next_ask = now + kAskEveryMs;
      it = w.asks >= kAskMax ? S().waiting.erase(it) : std::next(it);
    }
    S().any_waiting.store(!S().waiting.empty());
  }
  for (const auto& [v, n] : ask) {
    if (n == 1 || n == kAskMax)
      ONLINE_LOG("chapters: {}'s tables haven't come: asking for them{}", MemberName(v), n == 1 ? "" : " a last time");
    side::AskAll(v);
    S().asked.fetch_add(1, std::memory_order_relaxed);
  }
}

void OnTable(uint32_t from, const uint8_t* data, size_t size) {  // (pump thread)
  std::vector<Entry> table;
  uint64_t version = 0;
  if (!DecodeTable(data, size, &table, &version)) {
    ONLINE_LOG("chapters: a malformed chapter table from {} ({} bytes): ignored", IpText(from), size);
    return;
  }
  S().tables_in.fetch_add(1, std::memory_order_relaxed);
  ONLINE_LOG("chapters: {} sent its chapter table ({} chapters)", MemberName(from), table.size());
  S().tables.Set(from, std::move(table), version);
  if (!AllTablesHere(from)) return;  // (asked for, unless the member isn't here yet: OnRoster sees to it then)
  std::lock_guard lock(S().mu);
  S().waiting.erase(from);
  S().any_waiting.store(!S().waiting.empty());
}

void Tell(const hod::texts::Line& line) {
  REXLOG_WARN("[online] chapters: {}", line.log);
  vnet::PostNotice(line.text);
}

// ... and over the game's picture: what this PC's player has to know, for he lacks something and may have no HoD Tools open.
void Show(const hod::texts::Line& line) {
  Tell(line);
  if (auto* const fn = S().screen.load()) fn(privacy::Private(line.text));
}

// Whether `key` wasn't said in the last kSayAgainMs (then it counts as said now).
bool NotJustSaid(const std::string& key) {
  std::lock_guard lock(S().mu);
  const uint64_t now = S().now_ms();
  std::erase_if(S().said, [&](const auto& s) { return now - s.second >= kSayAgainMs; });
  return S().said.size() < kMaxSaid && S().said.emplace(key, now).second;
}

// This PC cannot play what the host started: leave, with a notice.
void Refuse(const hod::texts::Line& why) {
  Show(why);
  if (!seedwait::LeaveRoom()) LeaveOnlineGame(why.log, why.text);   // (the room only: the group's link stays)
}

hod::bus::Result OnFrameEnd(hod::bus::HookCall&, void*);

bool HeldGate(const hod::bus::HookCall&, void*) {
  return S().any_held.load(std::memory_order_relaxed) || S().any_waiting.load(std::memory_order_relaxed);
}

void Hold(uint8_t id, uint32_t vaddr, uint32_t type, const uint8_t* bytes, uint32_t len) {
  std::lock_guard lock(S().mu);
  if (S().held.size() >= kHoldLimit) {
    S().held_dropped.fetch_add(1, std::memory_order_relaxed);
    return;
  }
  Held h;
  h.id = id;
  h.vaddr = vaddr;
  h.type = type;
  h.room = members::Rooms();
  if (bytes && len) h.bytes.assign(bytes, bytes + len);
  S().held.push_back(std::move(h));
  S().held_count.fetch_add(1, std::memory_order_relaxed);
  S().any_held.store(true);
}

// A type 4 message: the seed (u32), the chapter with the hard flag (u8), 16 bytes more, the whole chapter (u32). Both senders
// send all of it.
constexpr uint32_t kStartBytes = ct::kStartBytes;

uint64_t NeededVersion(uint32_t type, const uint8_t* bytes, uint32_t len) {
  return bytes ? ct::TableVersion(type, bytes, len) : 0;
}

// The room's host is known and it is another member than `id` (the game's list is read again first: the host may be new).
bool NotTheHosts(uint8_t id) {
  members::Member m;
  if (members::ById(id, &m) && m.host) return false;
  members::Refresh();
  return members::Host(&m) && m.id != id;
}

uint32_t AddressOf(uint8_t id) {
  members::Member m;
  return members::ById(id, &m) ? m.vaddr : 0;
}

bool HoldingFor(uint8_t id) {
  std::lock_guard lock(S().mu);
  if (S().draining.count(id)) return true;
  for (const Held& h : S().held)
    if (h.id == id) return true;
  return false;
}

void Deliver(const Held& h) {  // (game thread)
  auto* runtime = REX_RUNTIME();
  if (!runtime) return;
  auto found = runtime->FindFunction(kReceive);
  PPCFunc* fn = found ? *found : nullptr;
  if (!fn) return;
  const uint32_t len = static_cast<uint32_t>(h.bytes.size());
  const uint32_t buf = SystemAlloc(len ? len : 4);
  uint8_t* host = buf ? G<uint8_t>(buf) : nullptr;
  if (!host) {
    SystemFree(buf);
    return;
  }
  if (len) std::memcpy(host, h.bytes.data(), len);
  S().reinject_buf.store(buf);
  rex::ppc::HostToGuestCall<void>(fn, static_cast<uint32_t>(h.id), h.type, buf, len);
  S().reinject_buf.store(0);
  SystemFree(buf);
  S().reinjected.fetch_add(1, std::memory_order_relaxed);
}

hod::bus::Result OnFrameEnd(hod::bus::HookCall&, void*) {  // (game thread, only while something is held or a table is missing)
  if (S().any_waiting.load()) AskWaiting();
  if (!S().any_held.load()) return hod::bus::Result::kContinue;
  std::vector<Held> ready;
  bool timed_out_start = false;
  bool unknown_sender = false;
  const std::set<uint32_t> online = OnlineMembers();
  bool start = false;
  {
    std::lock_guard lock(S().mu);
    const uint32_t room = members::Rooms();
    // (this PC left that room: the group's link, and so the sender, can still be there)
    S().held_dropped.fetch_add(std::erase_if(S().held, [&](const Held& h) { return h.room != room; }), std::memory_order_relaxed);
    start = std::any_of(S().held.begin(), S().held.end(), [](const Held& h) { return h.type == 4; });
  }
  members::Member host;
  if (start) members::Refresh();  // (who the host is now)
  const bool host_known = members::Host(&host);
  {
    std::lock_guard lock(S().mu);
    // In arrival order: a sender's messages go once its table is here; one that is not ready keeps the ones after it
    // from the same sender waiting too.
    std::set<uint8_t> blocked;
    for (auto it = S().held.begin(); it != S().held.end();) {
      Held& h = *it;
      ++h.frames;
      if (!h.vaddr) {
        members::Member m;
        if (members::ById(h.id, &m) && m.vaddr) h.vaddr = m.vaddr;
        else unknown_sender = true;
      }
      const bool not_host = h.type == 4 && host_known && host.id != h.id;
      const bool have = h.vaddr && !not_host &&
                        S().tables.Has(h.vaddr, NeededVersion(h.type, h.bytes.data(), static_cast<uint32_t>(h.bytes.size())));
      if (!blocked.count(h.id) && have) {
        ++S().draining[h.id];  // (until it has been handed over: HoldingFor keeps the sender's newer ones behind it)
        ready.push_back(std::move(h));
        it = S().held.erase(it);
        continue;
      }
      if (h.frames >= kHoldFrames) {
        S().held_dropped.fetch_add(1, std::memory_order_relaxed);
        // (a stage start from a member still in the session: this PC can't follow it. One from a sender gone is
        // only dropped, and so is one from a member that never became the host.)
        if (h.type == 4 && !not_host && h.vaddr && online.count(h.vaddr)) timed_out_start = true;
        it = S().held.erase(it);
        continue;
      }
      blocked.insert(h.id);
      ++it;
    }
    S().any_held.store(!S().held.empty() || !S().draining.empty());
  }
  if (unknown_sender) members::Refresh();  // (a guest thread: the game's member list)
  for (const Held& h : ready) {
    Deliver(h);
    std::lock_guard lock(S().mu);
    if (auto d = S().draining.find(h.id); d != S().draining.end() && --d->second <= 0) S().draining.erase(d);
    S().any_held.store(!S().held.empty() || !S().draining.empty());
  }
  if (timed_out_start)
    Refuse(Both(Msg::kNoChapterList));
  return hod::bus::Result::kContinue;
}

}  // namespace

void Arm(bool title_update) {
  if (S().armed.load() || !title_update) return;
  if (!S().owner) S().owner = hod::bus::RegisterOwner("F7 online (chapters by UUID)");
  if (!hod::bus::Subscribe(hod::HookId::ApiFrameEnd, S().owner, 0, &OnFrameEnd, nullptr, &HeldGate)) {
    hod::bus::Unsubscribe(S().owner);
    REXLOG_WARN("[online] chapters: the frame-end hook could not be subscribed: chapter numbers are not translated");
    return;
  }
  {
    std::lock_guard lock(S().mu);
    S().ours.clear();
    S().wire.clear();
    S().open = {};
    S().version = VersionOf(std::random_device{}() | 1u, 0);  // (never 0: 0 names no version)
    S().told.clear();
    S().joins.clear();
    S().waiting.clear();
    S().held.clear();
    S().draining.clear();
    S().noticed.clear();
    S().said.clear();
  }
  S().tables.Clear();
  LoadFingerprints();
  S().any_held.store(false);
  S().any_waiting.store(false);
  hod::roomlevel::g_room_now = &members::Rooms;
  side::SetKindHandler(kKind, &OnTable);
  side::SetAskedAllHandler(&OnAskedAll);
  S().armed.store(true);
  vnet::SetRosterHookSlot(kRosterSlot, &OnRoster);
  hod::chapters::online::SetStateUnlocks(&StateUnlocks);
  const auto t = OurTable({});
  ONLINE_LOG("chapters: synced by UUID ({} chapters with a UUID here)",
             std::count_if(t.begin(), t.end(), [](const Entry& e) { return e.uuid != Uuid{}; }));
  OnRoster();
}

void Disarm() {
  if (!S().armed.exchange(false)) return;
  hod::chapters::online::SetStateUnlocks(nullptr);
  vnet::SetRosterHookSlot(kRosterSlot, nullptr);
  side::SetKindHandler(kKind, nullptr);
  hod::roomlevel::Clear();
  side::SetAskedAllHandler(nullptr);
  hod::bus::Unsubscribe(S().owner);
  {
    std::lock_guard lock(S().mu);
    S().waiting.clear();
    S().held.clear();
    S().draining.clear();
  }
  S().any_held.store(false);
  S().any_waiting.store(false);
  S().tables.Clear();
  ONLINE_LOG("chapters: {} translated, {} the same, {} missing here, {} with no UUID, {} another stage version; {} held, {} handed over again, "
             "{} dropped; tables {} in, {} out, {} asked for",
             S().translated.load(), S().same.load(), S().missing.load(), S().no_uuid.load(), S().different.load(),
             S().held_count.load(),
             S().reinjected.load(), S().held_dropped.load(), S().tables_in.load(), S().tables_out.load(),
             S().asked.load());
}

bool OnDispatch(uint32_t sender, uint32_t type, uint32_t data, uint32_t len) {
  if (!S().armed.load(std::memory_order_relaxed)) return false;
  if (seedwait::TestDrops(type)) return true;
  if (type == 6 && countsync::OnDispatch(static_cast<uint8_t>(sender & 0xFF), type)) return true;
  uint8_t* bytes = G<uint8_t>(data);
  const uint8_t id = static_cast<uint8_t>(sender & 0xFF);
  // A stage start: only the room's host's, and whole (its handler 8247CA48 reads kStartBytes whatever came). First of all:
  // a short one carries no chapter, so it would go straight on. Another member's waits: the host may have gone, and this PC
  // not know yet that the sender is the new one. If it never is, it is dropped (OnFrameEnd).
  if (type == 4 && (len != kStartBytes || NotTheHosts(id))) {
    if (FirstTime(std::format("start/{}", id)))
      REXLOG_WARN("[online] chapters: a stage start from member {} ({} bytes) {}", id, len,
                  len != kStartBytes ? "dropped: not a stage start of this version" : "waits: it isn't the room's host");
    const bool again = data != 0 && S().reinject_buf.load() == data;
    if (len == kStartBytes && !again) Hold(id, AddressOf(id), type, bytes, len);
    return true;
  }
  // (a member's message with another length than this version's: what it says would be read wrong. The admission lets no
  // other version in.)
  if (const uint32_t stock = ct::StockLength(type, bytes, len); stock && len != stock + ct::kTailBytes) {
    if (FirstTime(std::format("length/{}", id)))
      REXLOG_WARN("[online] chapters: a message of type {} from member {} has {} bytes: dropped", type, id, len);
    return true;
  }
  // (a chapter, what the sender has open, or a character or item number: a sender whose tables are not here yet is held, and
  // so is one whose unlocks are in a newer table than the one here)
  uint32_t theirs = 0;
  const bool has_chapter = ReadChapter(type, bytes, len, &theirs);
  const uint64_t need = NeededVersion(type, bytes, len);
  const bool carries = has_chapter || need || idsync::Carries(type, bytes, len);
  // (reinjected: hand it over now, translated when it carries a chapter)
  const bool injecting = data != 0 && S().reinject_buf.load() == data;
  if (!injecting && S().any_held.load() && HoldingFor(id)) {  // (keep a held sender's messages in order)
    members::Member m;
    Hold(id, members::ById(id, &m) ? m.vaddr : 0, type, bytes, len);
    return true;
  }
  if (!carries) return false;
  members::Member m;
  const uint32_t vaddr = members::ById(id, &m) ? m.vaddr : 0;
  if (!vaddr || !S().tables.Has(vaddr, need)) {
    if (injecting) return true;  // (its table went with the member while it waited: dropped)
    Hold(id, vaddr, type, bytes, len);
    ONLINE_LOG("chapters: a type-{} message from member {} waits for its chapter table", type, id);
    return true;
  }
  // (a held message must be as it came: its numbers are translated when it is handed over, so its chapter is read before
  // anything is written into it; its tables can be forgotten on the pump thread at any moment)
  Mapped r;
  if (has_chapter) {
    r = S().tables.ToLocal(vaddr, theirs, &LocalOfImpl, &UuidOfImpl, &HasNumberImpl, &FpOfImpl);
    if (r.how == How::kNoTable) {
      if (injecting) return true;
      Hold(id, vaddr, type, bytes, len);
      return true;
    }
  }
  // (a Survival room on a level whose copy here has no Survival layout: another version, whatever the fingerprints say)
  if (has_chapter && theirs && (r.how == How::kSame || r.how == How::kChanged || r.how == How::kNoUuid) &&
      InSurvivalRoom() && !SurvivalPlays(r.local))
    r.how = How::kDifferent;
  // Characters and items first (idsync_game.cpp): a character not installed here drops the whole message.
  if (idsync::OnDispatch(id, vaddr, type, bytes, len, data)) return true;
  if (type == 4) {  // (a member whose character isn't here has no lobby entry on this PC: it can't be played with)
    uint32_t who = 0;
    if (idsync::UnplayableIn(OnlineMembers(), vaddr, &who)) {
      Refuse(Both([&](int lang) { return In(lang, Msg::kStageWithMissing, {MemberName(who, lang)}); }));
      return true;
    }
  }
  if (!has_chapter) return false;
  const bool room = type == 5 && theirs && !NotTheHosts(id);  // (a guest's own record says none, or the one he asks the host for: "Request a Chapter")
  if (room && r.how != How::kMissing) hod::roomlevel::Clear();
  switch (r.how) {
    case How::kSame:
      S().same.fetch_add(1, std::memory_order_relaxed);
      return false;
    case How::kChanged: {
      PutChapter(type, bytes, len, r.local);
      S().translated.fetch_add(1, std::memory_order_relaxed);
      if (FirstTime(std::format("{}/{}/map", vaddr, theirs)))
        ONLINE_LOG("chapters: {}'s chapter {} is chapter {} here ({})", MemberName(vaddr), theirs, r.local,
                   FormatUuid(r.uuid));
      return false;
    }
    case How::kNoUuid:
      S().no_uuid.fetch_add(1, std::memory_order_relaxed);
      if (FirstTime(std::format("{}/{}/nouuid", vaddr, theirs)))
        REXLOG_WARN("[online] chapters: {} has no UUID for its chapter {}: taken as chapter {} here", MemberName(vaddr),
                    theirs, theirs);
      return false;
    case How::kNoTable: return true;  // (held above)
    case How::kDifferent:
      // (never started with other files; the room shows the level by our number, as the host's does)
      S().different.fetch_add(1, std::memory_order_relaxed);
      if (type == 4) {
        Refuse(Both([&](int lang) {
          return In(lang, Msg::kStageDiffersStarted,
                    {std::to_string(theirs), std::to_string(r.local), LevelText(r.uuid, OurName(r.uuid), lang)});
        }));
        return true;
      }
      if (room && FirstTime(std::format("{}/{}/{}/different", vaddr, theirs, FormatUuid(r.uuid)))) {   // (a guest's: what he asks for)
        Show(Both([&](int lang) {
          return In(lang, Msg::kStageDiffers,
                    {std::to_string(theirs), std::to_string(r.local), LevelText(r.uuid, OurName(r.uuid), lang)});
        }));
      }
      PutChapter(type, bytes, len, r.local);
      return false;
    case How::kMissing:
      break;
  }
  S().missing.fetch_add(1, std::memory_order_relaxed);
  const std::string name = S().tables.NameFor(vaddr, r.uuid);
  if (type == 4) {
    Refuse(Both([&](int lang) {
      return In(lang, Msg::kChapterMissingStarted, {std::to_string(theirs), LevelText(r.uuid, name, lang)});
    }));
    return true;
  }
  // (the room's record comes all the time: said when the host goes to the level, and again when he comes back to it later)
  const bool picked = room && hod::roomlevel::Get().number != theirs && NotJustSaid(std::format("room/{}/{}", vaddr, FormatUuid(r.uuid)));
  if (FirstTime(std::format("{}/{}/{}/missing", vaddr, theirs, FormatUuid(r.uuid))) || picked) {
    ONLINE_LOG("chapters: {}'s chapter {} isn't installed here ({})", MemberName(vaddr), theirs, FormatUuid(r.uuid));
    const auto line = Both([&](int lang) {
      return In(lang, Msg::kChapterMissing, {std::to_string(theirs), LevelText(r.uuid, name, lang)});
    });
    picked ? Show(line) : Tell(line);
  }
  if (room) hod::roomlevel::Set({theirs, name});
  const uint32_t ours = AnyChapter();
  if (!ours) return true;
  PutChapter(type, bytes, len, ours);
  return false;
}

void OnSend(uint32_t type, uint32_t data, uint32_t len) {
  if (!S().armed.load(std::memory_order_relaxed)) return;
  const uint8_t* bytes = G<uint8_t>(data);
  idsync::OnSend(type, bytes, len);
  uint32_t ours = 0;
  if (!ReadChapter(type, bytes, len, &ours)) return;
  if (ours) hod::roomlevel::Clear();  // (this PC is the host, maybe since a moment ago: the lobby shows the chapter it will start)
  Uuid u{};
  if (!UuidOfImpl(ours, &u)) return;
  const uint32_t self = vnet::SelfAddress();
  for (const auto& m : vnet::Members()) {
    if (!m.online || !m.vaddr || m.vaddr == self) continue;
    // (a member whose table is not here yet is not judged)
    if (!S().tables.Has(m.vaddr)) continue;
    if (S().tables.Contains(m.vaddr, u)) {
      // (the member has the chapter: told only when both fingerprints are known and differ)
      const uint64_t mine = FpOfImpl(u), theirs = S().tables.FingerprintFor(m.vaddr, u);
      if (!mine || !theirs || mine == theirs) continue;
      if (FirstTime(std::format("{}/{}/{:016x}/differs", m.vaddr, FormatUuid(u), theirs))) {
        Tell(Both([&](int lang) {
          return In(lang, Msg::kTheirStageDiffers,
                    {MemberName(m.vaddr, lang), std::to_string(ours), LevelText(u, OurName(u), lang)});
        }));
      }
      continue;
    }
    if (FirstTime(std::format("{}/{}/lacks", m.vaddr, FormatUuid(u)))) {
      ONLINE_LOG("chapters: {} hasn't got our chapter {} ({})", MemberName(m.vaddr), ours, FormatUuid(u));
      Tell(Both([&](int lang) {
        return In(lang, Msg::kTheyLackChapter,
                  {MemberName(m.vaddr, lang), std::to_string(ours), LevelText(u, OurName(u), lang)});
      }));
    }
  }
}

void AddToAd(std::vector<lobby::Property>* props) {
  AddChapterUuid(props, &UuidOfImpl);
  uint32_t level = 0;
  if (uint8_t* base = GuestBase(); base && hod::survivalarena::InRoom(base, &level)) AddSurvivalUuid(props, level, &UuidOfImpl);
}

// (a search's answer) The game says only that it found no team: why, and which level it is. Its name is in the host's table, which
// may still be on its way: then again once it is here.
static void TellHidden(const lobby::Found& f, const Uuid& level) {
  const std::string name = S().tables.NameFor(f.host, level);
  if (NotJustSaid(std::format("search/{}/{}/{}", f.host, FormatUuid(level), !name.empty())))
    Show(Both([&](int lang) { return In(lang, Msg::kRoomChapterMissing, {MemberName(f.host, lang), LevelText(level, name, lang)}); }));
}

void SetScreen(void (*fn)(const std::string&)) { S().screen.store(fn); }

void Localize(std::vector<lobby::Found>* found) {
  if (!found) return;
  // (Survival: a room on a level this PC can't play is left out; the game has no chapter to hide it by)
  std::erase_if(*found, [](lobby::Found& f) {
    bool missing = false;
    Uuid level{};
    if (TakeSurvivalUuid(&f.ad.properties, &LocalOfImpl, &SurvivalPlays, &missing, &level)) return false;
    if (missing) TellHidden(f, level);
    ONLINE_LOG("chapters: the Survival room of {} plays a level this PC can't: left out of the list", f.ad.host_name);
    return true;
  });
  for (auto& f : *found) {
    const Mapped r = LocalizeAd(&f.ad.properties, &LocalOfImpl, &UuidOfImpl, &HasNumberImpl);
    if (r.how == How::kChanged)
      ONLINE_LOG("chapters: the room of {} plays chapter {} here", f.ad.host_name, r.local);
    else if (r.how == How::kMissing) {
      ONLINE_LOG("chapters: the room of {} plays a chapter not installed here ({}): hidden from the list",
                 f.ad.host_name, FormatUuid(r.uuid));
      // (only co-op hides a room for its chapter, sub_82410388. A Survival room's advertisement still has its host's last co-op chapter:
      // the game never takes that property back)
      const bool survival = std::any_of(f.ad.contexts.begin(), f.ad.contexts.end(), [](const lobby::Context& c) { return c.id == kContextMode && c.value == kModeSurvival; });
      if (!survival && !InSurvivalRoom()) TellHidden(f, r.uuid);
    }
  }
}

void OnMemberLeft(uint8_t id) {
  if (!S().armed.load(std::memory_order_relaxed)) return;
  if (members::Member m; members::ById(id, &m) && m.vaddr && !members::Twice(id)) idsync::LeftRoom(m.vaddr);
  std::lock_guard lock(S().mu);
  DropHeldLocked({}, id);  // (member ids are reused: a later member must never get the one gone's messages)
}

std::optional<hod::chapters::online::Unlock> PeerOpen(uint32_t vaddr, uint32_t* missing) {
  if (!S().armed.load(std::memory_order_relaxed)) return std::nullopt;
  const auto table = S().tables.Get(vaddr);
  if (!table) return std::nullopt;
  hod::chapters::online::Unlock out;
  for (const Entry& e : *table) {
    if (!e.normal && !e.hard) continue;
    // (another version of a level stays in the room's list, or the room would go to another chapter without a word:
    // both PCs are told)
    const Mapped r = MapNumber({e}, e.number, &LocalOfImpl, &UuidOfImpl, &HasNumberImpl, nullptr);
    if (r.how == How::kMissing) {
      if (missing) ++*missing;
      continue;
    }
    auto& o = out.of[r.local];
    o.normal = o.normal || e.normal;
    o.hard = o.hard || e.hard;
  }
  // (a level the member hasn't got at all is not one it hasn't unlocked: it stays in the room's list too. It is told, and
  // leaves at the start)
  std::set<Uuid> has;
  for (const Entry& e : *table) has.insert(e.uuid);
  for (const uint32_t n : hod::ids::Current()->Numbers(hod::ids::Kind::Chapter)) {
    Uuid u{};
    if (UuidOfImpl(n, &u) && !has.count(u)) out.of[n] = {true, true};
  }
  return out;
}

PeerChapter PeerToLocal(uint32_t vaddr, uint32_t theirs, uint32_t* ours) {
  if (!S().armed.load(std::memory_order_relaxed)) {  // (no translation this start: numbers as they came)
    *ours = theirs;
    return PeerChapter::kMapped;
  }
  const Mapped r = S().tables.ToLocal(vaddr, theirs, &LocalOfImpl, &UuidOfImpl, &HasNumberImpl, &FpOfImpl);
  if (r.how == How::kSame || r.how == How::kChanged || r.how == How::kNoUuid) {
    *ours = r.local;
    return PeerChapter::kMapped;
  }
  if (r.how == How::kDifferent) {
    *ours = r.local;
    return PeerChapter::kDifferent;
  }
  return r.how == How::kNoTable ? PeerChapter::kNoTable : PeerChapter::kMissing;
}

PeerChapter PeerHas(uint32_t vaddr, const hod::ids::Uuid& id) {
  Uuid chapter;
  std::copy(id.b, id.b + 16, chapter.begin());
  if (!S().armed.load(std::memory_order_relaxed) || !S().tables.Has(vaddr)) return PeerChapter::kNoTable;
  if (!S().tables.Contains(vaddr, chapter)) return PeerChapter::kMissing;
  const uint64_t ours = FpOfImpl(chapter), theirs = S().tables.FingerprintFor(vaddr, chapter);
  return ours && theirs && ours != theirs ? PeerChapter::kDifferent : PeerChapter::kMapped;
}

bool RowToNumber(uint32_t row, uint32_t* number) {
  auto be32 = [](uint32_t addr, uint32_t* out) {
    const uint8_t* b = G<uint8_t>(addr);
    if (!b) return false;
    *out = (uint32_t(b[0]) << 24) | (uint32_t(b[1]) << 16) | (uint32_t(b[2]) << 8) | b[3];
    return true;
  };
  uint32_t list = 0, begin = 0, end = 0, entry = 0, n = 0;
  if (!be32(kStageListGlobal, &list) || !list || !be32(list + kListBegin, &begin) || !be32(list + kListEnd, &end))
    return false;
  if (end < begin || row >= (end - begin) / 4) return false;
  if (!be32(begin + row * 4u, &entry) || !entry || !be32(entry, &n) || n > kLastChapter) return false;
  *number = n;
  return true;
}

}  // namespace online::game::chsync
