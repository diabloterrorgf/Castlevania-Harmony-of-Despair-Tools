// OpenHoD online: characters and items synced by UUID, the game side (idsync.h, idsync_game.h).
//
// - Our tables: the roster's non-official characters (src/hod/chars/chars.h) and the identity registry's non-official
//   items (src/hod/ids; official ones have one number on every PC). Sent per member on the side channel's reliable lane
//   (kind kKind) right before chsync's chapter table, so chsync's hold (a sender's messages wait for its chapter table)
//   also waits for these.
// - nettap's dispatch tap, through chsync: the sender's character and item numbers become ours in the receive buffer
//   before the game's handler reads it.
// - A character not installed here gets a stand-in (hod/chars/notinstalled.h): a number of its own that the game shows as
//   Axe Armor, with one notice. Its items that aren't here are left out without a word.
// - A character nobody can name (no UUID): the message is dropped (the game never stores another character for that member)
//   and a notice names the member; the host answers a guest's pick or join with one (hod/net/pick_answer.h), so the guest's
//   page doesn't wait for an answer that never comes. An item not installed here: its loadout slot gets the game's own empty value (Bare
//   Knuckles in the hands, else empty) with a notice; a chest's item popup is dropped.

#include "idsync_game.h"

#include <atomic>
#include <cstring>
#include <format>
#include <map>
#include <mutex>
#include <set>
#include <string>
#include <vector>

#include "../../hod/chars/chars.h"
#include "../../hod/chars/chars_game.h"
#include "../../hod/chars/notinstalled.h"
#include "../../hod/ids/ids_game.h"
#include "../../hod/ids/officialdlc.h"
#include "../../hod/ids/registry.h"
#include "../../hod/items/items.h"
#include "../../hod/net/loadout_wire.h"
#include "../../hod/net/pick_answer.h"
#include "../../hod/net/records_ids.h"
#include "../../hod/texts.h"
#include "chsync.h"
#include "idsync_chars.h"
#include "members.h"
#include "side.h"
#include "vnet.h"

// HOD_PORT_TEST builds the file for src/hod/tests/test_pick_answer.cpp: the log, the guest memory and the game's send are
// the test's.
#if defined(HOD_PORT_TEST)
namespace online::game::idsync::test {
void LogSink(const std::string& line);
uint8_t* Memory();
bool GameSend(uint32_t type, const uint8_t* data, uint32_t len, uint32_t member);
}  // namespace online::game::idsync::test
#undef REXLOG_WARN
#define ONLINE_LOG(...) ::online::game::idsync::test::LogSink(std::format(__VA_ARGS__))
#define REXLOG_WARN(...) ::online::game::idsync::test::LogSink(std::format(__VA_ARGS__))
namespace online::game {
inline std::string IpText(uint32_t ip) { return std::format("{:08X}", ip); }
}  // namespace online::game
#else
#include <rex/kernel/guest_memory.h>
#include <rex/kernel/memory_view.h>
#include <rex/kernel/title_runtime.h>
#include <rex/logging/log_category.h>
#include <rex/ppc/call.h>
#include <rex/ppc/context.h>

#include "game.h"
#include "xnet.h"
#endif

namespace online::game::idsync {
namespace {

using hod::texts::Both;
using hod::texts::In;
using hod::texts::Msg;

struct State {
  std::atomic<bool> armed{false};
  Tables tables;
  std::mutex send_mu;  // one PC's tables at a time: older ones never go out after newer ones, nor between their parts
  std::mutex mu;  // guards below
  std::vector<std::vector<uint8_t>> parts;  // our tables' side messages (characters, then items)
  std::set<std::string> noticed;            // notices given once per session
  Resolver resolver[2];                     // [0] items, [1] characters (nullptr: the registry)
  // What we last sent (OnSend), judged again when a member's whole table comes later (OnPart): our character (type 5
  // sub-ops 0 and 1 state it; 2 and 4 only ask the host, which answers) and our loadout's items (type 2).
  bool sent_char_set = false;
  Uuid sent_char{};
  std::vector<Uuid> sent_items;
  std::set<uint32_t> stand_in;  // members whose character isn't installed here and is shown as another
  // Members whose last character message named a character not installed here (dropped): a stage start while one of
  // them is still here is refused (this PC has no lobby entry with their character, so it can't play them).
  std::map<uint32_t, Uuid> unplayable;  // member -> its character's UUID (zero: the sender had none for it)
  std::atomic<uint64_t> changed{0}, same{0}, missing{0}, no_uuid{0}, too_wide{0}, parts_in{0}, parts_out{0};
  std::atomic<uint64_t> rec_mapped{0}, rec_missing{0};  // items inside player records (MapRecord)
};

State& S() {
  static State* s = new State();  // never destroyed: the pump or a game thread may still call in at exit
  return *s;
}

hod::ids::Kind KindOf(Content c) { return c == Content::kItem ? hod::ids::Kind::Item : hod::ids::Kind::Character; }
int Slot(Content c) { return c == Content::kItem ? 0 : 1; }

#if defined(HOD_PORT_TEST)
uint8_t* GuestBase() { return test::Memory(); }
#else
uint8_t* GuestBase() {
  auto* memory = REX_GUEST_MEMORY();
  return memory ? memory->GetView().GetVirtualMembase() : nullptr;
}
#endif

std::string Text(const Uuid& u) {
  static const char* hex = "0123456789abcdef";
  std::string s;
  for (size_t i = 0; i < 16; ++i) {
    if (i == 4 || i == 6 || i == 8 || i == 10) s += '-';
    s += hex[u[i] >> 4];
    s += hex[u[i] & 15];
  }
  return s;
}

// The DLC that brings the character `u`, one of the game's own (nullptr: none).
const hod::ids::CharacterDlc* DlcOfCharacter(const Uuid& u) {
  for (const auto& d : hod::ids::kCharacterDlc)
    if (ToUuid(hod::ids::OfficialUuid(hod::ids::Kind::Character, d.character)) == u) return &d;
  return nullptr;
}

// The content for a notice: its name, else its UUID.
std::string NameText(int lang, const Uuid& u, const std::string& name) {
  return name.empty() ? Text(u) : In(lang, Msg::kNamed, {name});
}
// (a DLC character's is its DLC's title; the registry names no official one)
std::string OurName(Content c, const Uuid& u) {
  if (const auto* d = c == Content::kCharacter ? DlcOfCharacter(u) : nullptr) return hod::ids::OfficialDlcOfNumber(d->number)->title;
  return CleanLabel(hod::ids::NameOf(KindOf(c), FromUuid(u)));
}

Local LocalFor(Content c) {
  const hod::ids::Kind k = KindOf(c);
  Local l;
  Resolver r;
  {
    std::lock_guard lock(S().mu);
    r = S().resolver[Slot(c)];
  }
  if (c == Content::kCharacter) {
    // (the roster numbers the characters; the registry numbers none)
    l = CharacterLocal(hod::chars::Global(), GuestBase());
    if (r) l.number_of = r;
    return l;
  }
  if (r) l.number_of = r;
  else
    // (what a character DLC brings for its character is only here with it: hod/ids/officialdlc.h)
    l.number_of = [k, base = GuestBase()](const Uuid& u, uint32_t* out) {
      if (!hod::ids::IndexOf(k, FromUuid(u), out)) return false;
      const auto* d = hod::ids::CharacterDlcOfItem(*out);
      return !d || !LacksCharacter(base, d->character);
    };
  l.uuid_of = [k](uint32_t n, Uuid* out) {
    hod::ids::Uuid id;
    if (!hod::ids::UuidOf(k, n, &id)) return false;
    *out = ToUuid(id);
    return true;
  };
  l.official_uuid_of = [k](uint32_t n, Uuid* out) {
    if (!hod::ids::IsOfficial(k, n)) return false;
    *out = ToUuid(hod::ids::OfficialUuid(k, n));
    return true;
  };
  return l;
}

std::vector<Entry> OurTable(Content c) {
  const hod::ids::Kind k = KindOf(c);
  std::vector<Entry> t;
  if (c == Content::kCharacter) {
    t = CharacterTable(hod::chars::Global(), GuestBase());
    for (Entry& e : t) {
      e.name = OurName(c, e.uuid);
      const hod::chars::ToOthers o = hod::chars::ForOthers(FromUuid(e.uuid));
      e.template_id = uint8_t(o.template_id);
      e.mod = CleanLabel(o.mod);
    }
    return t;
  }
  for (const auto& e : hod::ids::Current()->NonOfficial())
    if (e.kind == k) t.push_back({e.number, ToUuid(e.uuid), CleanLabel(hod::ids::NameOf(k, e.uuid))});
  return t;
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

// make(lang) -> the notice in that language (the log's is English).
template <class F>
void Notice(const std::string& key, F make) {
  if (!FirstTime(key)) return;
  const hod::texts::Line line = Both(make);
  REXLOG_WARN("[online] ids: {}", line.log);
  vnet::PostNotice(line.text);
}

// Whether member `vaddr` (whole table here) has our character or item `u`; a notice (once) when it hasn't.
void Judge(uint32_t vaddr, Content c, const Uuid& u, const Local& local) {
  if (S().tables.Contains(vaddr, c, u, local)) return;
  // (its game starts: judged when its tables come again. Items too: until then nobody knows whether it has our character)
  if (!SaysWhatIsThere(S().tables, vaddr)) return;
  if (c == Content::kItem && LacksOurCharacter(vaddr)) return;  // (it was told of the character: its items show on nobody there)
  if (c == Content::kCharacter)
    Notice(std::format("{}/lacks-c/{}", vaddr, Text(u)),
           [&](int lang) { return In(lang, Msg::kTheyLackCharacter, {MemberName(vaddr, lang), NameText(lang, u, OurName(c, u))}); });
  else
    Notice(std::format("{}/lacks-i/{}", vaddr, Text(u)),
           [&](int lang) { return In(lang, Msg::kTheyLackItem, {MemberName(vaddr, lang), NameText(lang, u, OurName(c, u))}); });
}

void OnPart(uint32_t from, const uint8_t* data, size_t size) {  // (pump thread)
  Part p;
  if (!DecodePart(data, size, &p)) {
    ONLINE_LOG("ids: a malformed id table from {} ({} bytes): ignored", IpText(from), size);
    return;
  }
  S().parts_in.fetch_add(1, std::memory_order_relaxed);
  if (p.first)
    ONLINE_LOG("ids: {} sent its {} table ({} non-official in this part)", MemberName(from),
               p.content == Content::kItem ? "item" : "character", p.entries.size());
  S().tables.Apply(from, p);
  if (!p.last) return;
  // (its whole table is here: what we sent before it came is judged now; OnSend skipped this member then)
  std::vector<Uuid> sent;
  {
    std::lock_guard lock(S().mu);
    if (p.content == Content::kCharacter) {
      if (S().sent_char_set) sent.push_back(S().sent_char);
    } else {
      sent = S().sent_items;
    }
  }
  if (sent.empty()) return;
  const Local local = LocalFor(p.content);
  for (const Uuid& u : sent) Judge(from, p.content, u, local);
}

std::vector<std::vector<uint8_t>> OurParts(size_t* chars, size_t* items) {
  std::vector<std::vector<uint8_t>> parts;
  for (Content c : {Content::kCharacter, Content::kItem}) {
    const auto t = OurTable(c);
    (c == Content::kItem ? *items : *chars) = t.size();
    for (auto& w : EncodeTable(c, t)) parts.push_back(std::move(w));
  }
  return parts;
}

// A rebuild of the character table changed which characters are in it: our tables again, to every member (a first part
// replaces what a member had; the reliable lane keeps them in order).
void CharactersChanged() {
  if (!S().armed.load()) return;
  // (one at a time, so an older snapshot never replaces a newer one)
  static std::mutex one_at_a_time;
  std::lock_guard serial(one_at_a_time);
  size_t chars = 0, items = 0;
  auto parts = OurParts(&chars, &items);
  {
    std::lock_guard lock(S().mu);
    S().parts = std::move(parts);
  }
  const uint32_t self = vnet::SelfAddress();
  for (const auto& m : vnet::Members())
    if (m.online && m.vaddr && m.vaddr != self) SendTablesTo(m.vaddr);
  ONLINE_LOG("ids: our character table changed ({} non-official installed): sent again", chars);
}

// Member `vaddr` plays a character shown as another here: what it uses and isn't here is no news.
bool StandInNow(uint32_t vaddr) {
  std::lock_guard lock(S().mu);
  return S().stand_in.count(vaddr) > 0;
}

// The game's 17 item type bases (hod::items::kTypeTable, big-endian in the image). False before the image is there.
bool TypeTable(uint32_t out[17]) {
  const uint8_t* b = GuestBase();
  if (!b) return false;
  b += hod::items::kTypeTable;
  for (uint32_t k = 0; k < 17; ++k)
    out[k] = (uint32_t(b[4 * k]) << 24) | (uint32_t(b[4 * k + 1]) << 16) | (uint32_t(b[4 * k + 2]) << 8) | b[4 * k + 3];
  return true;
}

// records_ids.h's mapper (set while armed): an item inside a player record (the parser's port, game thread), the
// sender named by its game member id. As OnDispatch: a sender with no item table maps only its official numbers; an
// item not installed here is never taken for another (the parser drops the shot / the guardian soul).
hod::net::records::Map MapRecord(uint32_t member, uint32_t type, uint32_t index, uint32_t limit, uint32_t* local) {
  using hod::net::records::Map;
  *local = index;
  if (!S().armed.load(std::memory_order_relaxed)) return Map::kKeep;
  members::Member m;
  if (!members::ById(static_cast<uint8_t>(member & 0xFF), &m) || m.vaddr == 0 || m.local) return Map::kKeep;
  uint32_t table[17];
  if (!TypeTable(table)) return Map::kKeep;
  static const std::vector<Entry> kNone;
  const Local ours = LocalFor(Content::kItem);
  const uint32_t vaddr = m.vaddr;
  const RecordItem r = MapRecordItem(table, type, index, limit, [&](uint32_t theirs) {
    Mapped x = S().tables.ToLocal(vaddr, Content::kItem, theirs, ours);
    if (x.how == How::kNoTable) x = MapNumber(&kNone, theirs, ours);
    return x;
  });
  switch (r.how) {
    case RecordHow::kKeep: return Map::kKeep;
    case RecordHow::kMapped:
      S().rec_mapped.fetch_add(1, std::memory_order_relaxed);
      *local = r.index;
      return Map::kMapped;
    case RecordHow::kMissing: break;
  }
  S().rec_missing.fetch_add(1, std::memory_order_relaxed);
  // (a notice only on the sender's whole table: before it, an official number is all this PC can tell)
  if (S().tables.Complete(vaddr, Content::kItem) && !StandInNow(vaddr)) {
    const auto what = [&](int lang) {
      return r.too_wide                  ? In(lang, Msg::kItemTooWide, {NameText(lang, r.mapped.uuid, OurName(Content::kItem, r.mapped.uuid))})
             : r.mapped.uuid == Uuid{} ? In(lang, Msg::kItemNoId, {std::to_string(r.their_id)})
                                         : NameText(lang, r.mapped.uuid, S().tables.NameFor(vaddr, Content::kItem, r.mapped.uuid));
    };
    Notice(std::format("{}/r/{}", vaddr, r.their_id),
           [&](int lang) { return In(lang, Msg::kShotNotShown, {MemberName(vaddr, lang), what(lang)}); });
  }
  return Map::kMissing;
}

// The game's own message send, to one member (guest threads only). False: it can't go out now.
#if defined(HOD_PORT_TEST)
bool GameSend(uint32_t type, const uint8_t* data, uint32_t len, uint32_t member) {
  return test::GameSend(type, data, len, member);
}
#else
constexpr uint32_t kNetSend = 0x82441518;  // (type, data, len, destination member)

bool GameSend(uint32_t type, const uint8_t* data, uint32_t len, uint32_t member) {
  auto* runtime = REX_RUNTIME();
  auto found = runtime ? runtime->FindFunction(kNetSend) : nullptr;
  PPCFunc* fn = found ? *found : nullptr;
  if (!fn) return false;
  const uint32_t buf = SystemAlloc(len);
  uint8_t* bytes = buf ? G<uint8_t>(buf) : nullptr;
  if (bytes) {
    std::memcpy(bytes, data, len);
    rex::ppc::HostToGuestCall<void>(fn, type, buf, len, member);
  }
  SystemFree(buf);
  return bytes != nullptr;
}
#endif

// This PC is the host and member `to` asks it for a character that isn't installed here: the answer its page waits for
// (hod/net/pick_answer.h). Guest threads only (the dispatch tap). False: not the host, or nothing to answer (a guest's
// page asks again every second, so one that can't go out now goes out then).
bool AnswerMissing(uint8_t to, uint32_t type, const uint8_t* data, uint32_t len) {
  namespace pa = hod::net::pickanswer;
  uint8_t answer[pa::kBytes];
  if (!pa::Refuse(type, data, len, answer)) return false;
  members::Member host;
  if (!members::Host(&host) && !(members::Refresh() && members::Host(&host))) return false;
  return host.local && GameSend(5, answer, pa::kBytes, to);
}

}  // namespace

void Arm(bool title_update) {
  if (S().armed.load() || !title_update) return;
  size_t chars = 0, items = 0;
  auto parts = OurParts(&chars, &items);
  hod::chars::Global().SetOnChange(&CharactersChanged);
  {
    std::lock_guard lock(S().mu);
    S().parts = std::move(parts);
    S().noticed.clear();
    S().sent_char_set = false;
    S().sent_items.clear();
    S().unplayable.clear();
    S().stand_in.clear();
  }
  S().tables.Clear();
  side::SetKindHandler(kKind, &OnPart);
  S().armed.store(true);
  // (the table is built once per title visit: a build between the snapshot above and here must not be missed)
  parts = OurParts(&(chars = 0), &(items = 0));
  {
    std::lock_guard lock(S().mu);
    S().parts = std::move(parts);
  }
  hod::net::records::SetMapper(&MapRecord);
  ONLINE_LOG("ids: characters and items synced by UUID ({} non-official characters, {} non-official items here)", chars,
             items);
}

void Disarm() {
  if (!S().armed.exchange(false)) return;
  hod::net::records::SetMapper(nullptr);
  side::SetKindHandler(kKind, nullptr);
  S().tables.Clear();
  ONLINE_LOG("ids: {} numbers translated, {} the same, {} missing here, {} with no UUID, {} too wide; parts {} in, {} out; "
             "record items {} mapped, {} missing",
             S().changed.load(), S().same.load(), S().missing.load(), S().no_uuid.load(), S().too_wide.load(),
             S().parts_in.load(), S().parts_out.load(), S().rec_mapped.load(), S().rec_missing.load());
}

void SendTablesTo(uint32_t vaddr) {
  if (!S().armed.load()) return;
  std::lock_guard serial(S().send_mu);  // (the pump at a join, another thread as the characters change)
  std::vector<std::vector<uint8_t>> parts;
  {
    std::lock_guard lock(S().mu);
    parts = S().parts;
  }
  for (const auto& w : parts)
    if (side::SendKind(kKind, vaddr, w.data(), w.size(), side::Lane::kReliable))
      S().parts_out.fetch_add(1, std::memory_order_relaxed);
}

bool TablesHere(uint32_t vaddr) {
  return !S().armed.load() || (S().tables.Complete(vaddr, Content::kCharacter) && S().tables.Complete(vaddr, Content::kItem));
}

void Forget(uint32_t vaddr) {
  S().tables.Forget(vaddr);
  std::lock_guard lock(S().mu);
  S().unplayable.erase(vaddr);  // (stand_in stays until LeftRoom: after a short loss of the link in a stage its character isn't said again)
}

void LeftRoom(uint32_t vaddr) {
  std::lock_guard lock(S().mu);
  S().unplayable.erase(vaddr);
  S().stand_in.erase(vaddr);
}

bool LacksOurCharacter(uint32_t vaddr) {
  if (!S().armed.load(std::memory_order_relaxed)) return false;
  Uuid u;
  {
    std::lock_guard lock(S().mu);
    if (!S().sent_char_set) return false;
    u = S().sent_char;
  }
  return SaysWhatIsThere(S().tables, vaddr) &&
         !S().tables.Contains(vaddr, Content::kCharacter, u, LocalFor(Content::kCharacter));
}

bool ShowsStandIn(uint32_t vaddr) { return S().armed.load(std::memory_order_relaxed) && StandInNow(vaddr); }

bool UnplayableIn(const std::set<uint32_t>& online, uint32_t host, uint32_t* vaddr) {
  if (!S().armed.load(std::memory_order_relaxed)) return false;
  std::map<uint32_t, Uuid> marks;
  {
    std::lock_guard lock(S().mu);
    marks = S().unplayable;
  }
  const Local local = LocalFor(Content::kCharacter);
  for (const auto& [v, u] : marks) {
    if (!online.count(v)) continue;
    // (the host hasn't got it either: it never seated them, so the stage has no such player. A character the sender
    // has no UUID for can't be judged on the host: refused, as never taken for another one.)
    if (v != host && u != Uuid{} && !S().tables.Contains(host, Content::kCharacter, u, local)) continue;
    if (vaddr) *vaddr = v;
    return true;
  }
  return false;
}

bool Carries(uint32_t type, const uint8_t* data, uint32_t len) {
  if (!S().armed.load(std::memory_order_relaxed)) return false;
  return type == 2 || !Fields(type, data, len).empty();  // (every loadout: a malformed one is dropped below)
}

bool OnArrive(uint8_t sender, uint32_t type, const uint8_t* data, uint32_t len, uint32_t guest) {
  if (type != 5 || !data) return false;
  ForgetReceived(type, len, guest);
  if (S().armed.load(std::memory_order_relaxed)) return false;  // (OnDispatch maps it)
  if (!Unmappable(type, data, len, CharacterLocal(hod::chars::Global(), GuestBase()))) return false;
  ONLINE_LOG("ids: a type-5 message names a mod character while characters aren't synced by UUID: dropped");
  AnswerMissing(sender, type, data, len);
  return true;
}

bool OnDispatch(uint8_t sender, uint32_t vaddr, uint32_t type, uint8_t* data, uint32_t len, uint32_t guest) {
  if (!S().armed.load(std::memory_order_relaxed)) return false;
  if (type == 2 && hod::net::loadout::Count(data, len) == 0) {  // (not the fork's loadout form: never applied)
    ONLINE_LOG("ids: a malformed loadout from {} ({} bytes): dropped", MemberName(vaddr), len);
    return true;
  }
  const auto fields = Fields(type, data, len);
  if (fields.empty()) return false;
  const uint32_t op = len >= 2 ? (uint32_t(data[0]) << 8) | data[1] : 0;
  for (const Field& f : fields) {
    const uint32_t theirs = ReadField(data, f);
    if (theirs == 0) continue;  // (no character / an empty slot / no item)
    const Local local = LocalFor(f.content);
    bool too_wide = false;  // (a message without the character tail: its u8 can't hold a mod character's run id)
    const Mapped r = S().tables.MapField(vaddr, f, data, local, &too_wide);
    const bool item = f.content == Content::kItem;
    // Sub-ops 0, 1 and 4 (the u8 field, or the fork's u32 tail) state the sender's character; sub-op 2 only asks the
    // host for one, which it may refuse: a pick never marks or clears a member (an accepted pick is followed by its
    // sub-op 0).
    const bool states_character = !item && type == 5 && op != 2;
    auto playable = [&] {  // (their character is here again: they may play)
      if (!states_character) return;
      std::lock_guard lock(S().mu);
      S().unplayable.erase(vaddr);
      S().stand_in.erase(vaddr);
    };
    switch (r.how) {
      case How::kSame:
        S().same.fetch_add(1, std::memory_order_relaxed);
        playable();
        continue;
      case How::kNoUuid:
        S().no_uuid.fetch_add(1, std::memory_order_relaxed);
        playable();
        continue;
      case How::kChanged:
        S().changed.fetch_add(1, std::memory_order_relaxed);
        playable();
        continue;
      case How::kMissing:
      case How::kNoTable:
        (too_wide ? S().too_wide : S().missing).fetch_add(1, std::memory_order_relaxed);
        break;
    }
    const auto what = [&](int lang) {
      return r.uuid == Uuid{} ? In(lang, Msg::kNumberNoId, {std::to_string(theirs)})
                              : NameText(lang, r.uuid, S().tables.NameFor(vaddr, f.content, r.uuid));
    };
    if (!item && r.uuid != Uuid{} && !too_wide && f.width == 4) {
      // (its own number here, shown as Axe Armor: the lobby and the stage go on as with any other)
      const Entry e = S().tables.Find(vaddr, f.content, r.uuid);
      WriteField(data, f, hod::chars::notinstalled::NumberFor(FromUuid(r.uuid)));
      if (!states_character) continue;  // (a pick: the sub-op 0 that follows says it)
      {
        std::lock_guard lock(S().mu);
        S().unplayable.erase(vaddr);
        S().stand_in.insert(vaddr);
      }
      Notice(std::format("{}/stand-in/{}", vaddr, Text(r.uuid)), [&](int lang) {
        if (DlcOfCharacter(r.uuid)) return In(lang, Msg::kPlaysStandInDlc, {MemberName(vaddr, lang), OurName(f.content, r.uuid)});
        return e.mod.empty() ? In(lang, Msg::kPlaysStandIn, {MemberName(vaddr, lang), what(lang)})
                             : In(lang, Msg::kPlaysStandInMod, {MemberName(vaddr, lang), what(lang), e.mod});
      });
      continue;
    }
    if (!item) {
      // (a pick, or a join: the host says no, and nobody plays it. A guest hears of an accepted one in the sub-op 0 or 1
      // that follows, so a pick says nothing here.)
      const bool answered = AnswerMissing(sender, type, data, len);
      if (type == 5 && op == 2 && !answered) return true;
      if (answered) {
        Notice(std::format("{}/refused/{}/{}", vaddr, op, theirs),
               [&](int lang) {
                 return In(lang, op == 2 ? Msg::kPickRefused : Msg::kJoinRefused, {MemberName(vaddr, lang), what(lang)});
               });
        return true;
      }
      if (states_character) {
        std::lock_guard lock(S().mu);
        S().unplayable[vaddr] = r.uuid;  // (a stage start while they're here is refused: chsync_game.cpp)
      }
      Notice(std::format("{}/c/{}", vaddr, theirs),
             [&](int lang) { return In(lang, Msg::kPlaysMissing, {MemberName(vaddr, lang), what(lang)}); });
      return true;  // (never stored as another character)
    }
    if (type == 14) {
      ONLINE_LOG("ids: {}'s chest item isn't installed here ({}): its name popup is not shown", MemberName(vaddr),
                 what(hod::textkeys::kEn));
      return true;
    }
    // (the loadout's ids are u32 since T-recomp-fork-moveslots-net, so every item of ours fits: only a missing one
    // gets here)
    WriteField(data, f, EmptyLoadoutValue(f.slot));
    if (!StandInNow(vaddr)) Notice(std::format("{}/i/{}", vaddr, theirs),
           [&](int lang) { return In(lang, Msg::kItemEmptyHere, {MemberName(vaddr, lang), what(lang)}); });
  }
  KeepReceived(GuestBase(), type, data, len, guest);
  return false;
}

void OnSend(uint32_t type, const uint8_t* data, uint32_t len) {
  if (!S().armed.load(std::memory_order_relaxed)) return;
  const auto fields = Fields(type, data, len);
  if (fields.empty()) return;
  // (a pick or a join only asks the host, which answers one it hasn't got; once taken, a sub-op 0 or 1 states it)
  if (type == 5 && (data[1] == 2 || data[1] == 4)) return;
  // (what we send, with its UUID here; remembered so a member whose table comes later is judged then: OnPart)
  std::vector<std::pair<Field, Uuid>> sent;
  for (const Field& f : fields) {
    const uint32_t ours = ReadField(data, f);
    if (ours == 0) continue;
    Uuid u{};
    if (!LocalFor(f.content).uuid_of(ours, &u)) continue;  // (no UUID here: the receiver keeps the number)
    sent.push_back({f, u});
  }
  {
    std::lock_guard lock(S().mu);
    if (type == 5) {  // (sub-ops 0 and 1 carry our own character)
      const Uuid now = sent.empty() ? Uuid{} : sent.front().second;
      // (another character: the last stage's items were the old one's, and its own go out with its loadout)
      if (now != (S().sent_char_set ? S().sent_char : Uuid{})) S().sent_items.clear();
      S().sent_char_set = !sent.empty(), S().sent_char = now;
    } else if (type == 2) {
      if (hod::net::loadout::PartOf(data) == 0) S().sent_items.clear();  // (a later part adds its items)
      for (const auto& s : sent) S().sent_items.push_back(s.second);
    }
  }
  if (sent.empty()) return;
  const uint32_t self = vnet::SelfAddress();
  const auto members = vnet::Members();
  for (const auto& [f, u] : sent) {
    if (f.content == Content::kItem && type != 2) continue;  // (a chest's item: its popup only, no notice)
    const Local local = LocalFor(f.content);
    for (const auto& m : members) {
      if (!m.online || !m.vaddr || m.vaddr == self) continue;
      if (!S().tables.Complete(m.vaddr, f.content)) continue;  // (judged when its whole table comes: OnPart)
      Judge(m.vaddr, f.content, u, local);
    }
  }
}

void SetResolver(Content c, Resolver fn) {
  std::lock_guard lock(S().mu);
  S().resolver[Slot(c)] = std::move(fn);
}

bool ItemToLocal(uint32_t vaddr, uint32_t theirs, uint32_t* ours) {
  if (!S().armed.load(std::memory_order_relaxed) || theirs == 0) {
    *ours = theirs;
    return true;
  }
  static const std::vector<Entry> kNone;
  const Local local = LocalFor(Content::kItem);
  Mapped r = S().tables.ToLocal(vaddr, Content::kItem, theirs, local);
  if (r.how == How::kNoTable) r = MapNumber(&kNone, theirs, local);
  if (r.how == How::kSame || r.how == How::kChanged || r.how == How::kNoUuid) {
    *ours = r.local;
    return true;
  }
  return false;
}

}  // namespace online::game::idsync
