// OpenHoD: extra slot groups (groups.h).
#include "groups.h"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstring>
#include <mutex>
#include <set>

#include "../ids/json_min.h"
#include "../ports/port_common.h"

namespace hod::chars::groups {
namespace {

using hod::port::Get16;
using hod::port::Get32;
using hod::port::Put16;
using hod::port::Put32;

// [code] the equipment menu's row -> stock slot map at 0x821D3C80 (OPENHOD_MOVE_SLOTS.md §4.4a)
constexpr uint8_t kRowSlot[kStockSlots] = {0, 1, 12, 13, 8, 9, 10, 11, 2, 3, 5, 4, 6, 7, 14};

struct RingState {
  Pos front;                     // the stock position when not set
  std::map<Pos, Item> stored;    // every position's item but the front's
  Item dormant;                  // the front's item that did not resolve when it was rotated in
  bool Idle() const { return front.Stock() && stored.empty() && dormant.Empty(); }
};
struct CharState {
  std::map<uint8_t, RingState> rings;  // by host slot
  bool Idle() const {
    for (const auto& [h, r] : rings)
      if (!r.Idle()) return false;
    return true;
  }
};

std::recursive_mutex g_mu;
std::map<Uuid, CharState> g_store;
std::map<Uuid, Layout> g_layouts;  // set once at launch
std::atomic<ItemUuidFn> g_item_uuid{nullptr};
std::atomic<ItemIdFn> g_item_id{nullptr};

bool ItemUuid(uint32_t id, Uuid* out) {
  const ItemUuidFn f = g_item_uuid.load();
  return id != 0 && f && f(id, out);
}
bool ItemId(const Uuid& u, uint32_t* out) {
  const ItemIdFn f = g_item_id.load();
  return !u.IsNil() && f && f(u, out) && *out != 0;
}
Item FromWord(uint32_t id) {
  Item i;
  i.id = id;
  if (id) ItemUuid(id, &i.uuid);
  return i;
}
// An item's id this run (0: its mod is off)
uint32_t Resolve(const Item& i) {
  if (i.uuid.IsNil()) return i.id;
  uint32_t id = 0;
  return ItemId(i.uuid, &id) ? id : 0;
}

bool ValidName(const std::string& s) {
  if (s.empty() || s.size() > kMaxName) return false;
  for (size_t i = 0; i < s.size(); ++i) {
    const char c = s[i];
    const bool ok = (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || (c == '-' && i > 0);
    if (!ok) return false;
  }
  return true;
}

// sub_82224F48's duplicate groups (its jump table on the slot, [code] menus_re asm 82224F48)
int DupGroup(uint32_t slot) {
  if (slot <= 1) return 0;
  if (slot == 6 || slot == 7) return 6;
  if (slot >= 8 && slot <= 11) return 8;
  return static_cast<int>(slot);
}

std::vector<Pos> RingLocked(const Uuid& ch, uint8_t host) {
  std::vector<Pos> out{Pos{}};
  auto it = g_layouts.find(ch);
  if (it == g_layouts.end()) return out;
  for (const Group& g : it->second)
    if (g.host == host)
      for (uint32_t k = 0; k < g.slots; ++k) out.push_back(Pos{g.name, static_cast<uint16_t>(k)});
  return out;
}

// A position the ring at `host` has (the stock position only while some group still shares the host: with none, the
// stock slot holds the front's item and a stored stock item is in no slot)
bool InLayout(const Uuid& ch, uint8_t host, const Pos& p) {
  auto it = g_layouts.find(ch);
  if (it == g_layouts.end()) return false;
  if (p.Stock()) return std::any_of(it->second.begin(), it->second.end(), [&](const Group& g) { return g.host == host; });
  for (const Group& g : it->second)
    if (g.name == p.name) return g.host == host && p.index < g.slots;
  return false;
}

size_t PlaceOf(const std::vector<Pos>& ring, const Pos& p) {
  for (size_t i = 0; i < ring.size(); ++i)
    if (ring[i] == p) return i;
  return ring.size();
}

}  // namespace

// ---- layouts

int HostOf(std::string_view a) {
  if (a == "weapon") return 0;
  if (a == "armor") return 6;
  const size_t colon = a.find(':');
  if (colon == std::string_view::npos) return -1;
  static const std::set<std::string_view> kSlotKinds = {"glyph", "spell", "subweapon", "soul", "spirit", "beast",
                                                        "darkmagic", "martial"};
  if (!kSlotKinds.count(a.substr(0, colon))) return -1;
  const std::string_view slot = a.substr(colon + 1);
  if (slot == "special") return 12;
  if (slot == "enchant") return 13;
  return -1;
}

std::map<Uuid, Layout> ParseLayouts(std::string_view text, std::vector<std::string>* log) {
  std::map<Uuid, Layout> out;
  hod::json::Value root;
  std::string err;
  if (!hod::json::Parse(text, &root, &err) || !root.IsObject()) return out;
  const hod::json::Value* ver = root.Get("version");
  if (!ver || ver->type != hod::json::Value::Type::Number || ver->number != 1) return out;
  const hod::json::Value* lay = root.Get("layouts");
  if (!lay || !lay->IsArray()) return out;  // (the skill sets' parse logs a bad "layouts")
  for (size_t n = 0; n < lay->items.size(); ++n) {
    const hod::json::Value& e = lay->items[n];
    const hod::json::Value* gs = e.IsObject() ? e.Get("groups") : nullptr;
    if (!gs) continue;
    const std::string at = "items.json: layouts[" + std::to_string(n) + "].groups";
    Uuid ch;
    if (!ids::Parse(e.Str("character"), &ch) || ch.IsNil()) continue;  // (logged by the skill sets' parse)
    if (out.count(ch)) {
      log->push_back(at + ": the character's groups were given by an earlier entry: left out");
      continue;
    }
    if (!gs->IsArray()) {
      log->push_back(at + ": not a list of groups: left out");
      continue;
    }
    Layout l;
    std::set<std::string> names;
    for (size_t k = 0; k < gs->items.size(); ++k) {
      const hod::json::Value& g = gs->items[k];
      const std::string gat = at + "[" + std::to_string(k) + "]";
      if (!g.IsObject()) {
        log->push_back(gat + ": not an object: left out");
        continue;
      }
      Group grp;
      grp.name = g.Str("name");
      if (!ValidName(grp.name) || names.count(grp.name)) {
        log->push_back(gat + ": \"name\" is not a-z, 0-9 and - (up to 24), or is used twice: left out");
        continue;
      }
      const hod::json::Value* s = g.Get("slots");
      if (!s || s->type != hod::json::Value::Type::Number || std::floor(s->number) != s->number || s->number < 1 ||
          s->number > kMaxGroupSlots) {
        log->push_back(gat + ": \"slots\" is not a whole number 1-" + std::to_string(kMaxGroupSlots) + ": left out");
        continue;
      }
      grp.slots = static_cast<uint16_t>(s->number);
      const hod::json::Value* acc = g.Get("accepts");
      int host = -1;
      if (acc && acc->IsArray() && !acc->items.empty() && acc->items[0].IsString())
        host = HostOf(acc->items[0].text);
      if (host < 0) {
        log->push_back(gat + " (" + grp.name + "): its first \"accepts\" kind has no stock slot to share (weapon, "
                       "armor, <kind>:special or <kind>:enchant; skill items use the skill sets): left out");
        continue;
      }
      grp.host = static_cast<uint8_t>(host);
      for (size_t a = 1; a < acc->items.size(); ++a) {
        const std::string t = acc->items[a].IsString() ? acc->items[a].text : std::string("?");
        if (HostOf(t) != host)
          log->push_back(gat + " (" + grp.name + "): accepts \"" + t + "\" is not supported (the group holds what "
                         "stock slot " + std::to_string(host) + " takes)");
      }
      if (const hod::json::Value* t = g.Get("title"); t && t->IsObject())
        for (const auto& [lang, v] : t->fields)
          if (v.IsString() && !v.text.empty() && v.text.size() <= 160) grp.title[lang] = v.text;
      if (!grp.title.count("en")) grp.title["en"] = grp.name;
      names.insert(grp.name);
      l.push_back(std::move(grp));
    }
    if (!l.empty()) out.emplace(ch, std::move(l));
  }
  return out;
}

void SetLayouts(std::map<Uuid, Layout> layouts) {
  std::lock_guard lock(g_mu);
  g_layouts = std::move(layouts);
}

bool AnyGroups() {
  std::lock_guard lock(g_mu);
  return !g_layouts.empty();
}

bool HasGroups(const Uuid& ch) {
  std::lock_guard lock(g_mu);
  return g_layouts.count(ch) != 0;
}

std::vector<Pos> Ring(const Uuid& ch, uint8_t host) {
  std::lock_guard lock(g_mu);
  return RingLocked(ch, host);
}

std::vector<uint8_t> Hosts(const Uuid& ch) {
  std::lock_guard lock(g_mu);
  std::set<uint8_t> hs;
  if (auto it = g_layouts.find(ch); it != g_layouts.end())
    for (const Group& g : it->second) hs.insert(g.host);
  return {hs.begin(), hs.end()};
}

int HostOfRow(const Uuid& ch, uint32_t row) {
  if (row >= kStockSlots) return -1;
  const uint8_t slot = kRowSlot[row];
  for (uint8_t h : Hosts(ch))
    if (h == slot) return h;
  return -1;
}

// ---- the store

void SetResolvers(ItemUuidFn item_uuid, ItemIdFn item_id) {
  g_item_uuid.store(item_uuid);
  g_item_id.store(item_id);
}

Pos Front(const Uuid& ch, uint8_t host) {
  std::lock_guard lock(g_mu);
  auto it = g_store.find(ch);
  if (it == g_store.end()) return Pos{};
  auto r = it->second.rings.find(host);
  return r == it->second.rings.end() ? Pos{} : r->second.front;
}

size_t FrontPlace(const Uuid& ch, uint8_t host) {
  std::lock_guard lock(g_mu);
  return PlaceOf(RingLocked(ch, host), Front(ch, host));
}

RotateResult Rotate(const Uuid& ch, uint8_t host, int dir, const Guest& g) {
  std::lock_guard lock(g_mu);
  RotateResult r;
  const std::vector<Pos> ring = RingLocked(ch, host);
  r.count = ring.size();
  CharState& cs = g_store[ch];
  RingState& rs = cs.rings[host];
  r.from = rs.front;
  const size_t at = PlaceOf(ring, rs.front);
  r.to_place = at;
  if (ring.size() <= 1 || dir == 0) {
    if (rs.Idle()) cs.rings.erase(host);
    if (cs.Idle()) g_store.erase(ch);
    return r;
  }
  size_t next;
  if (at >= ring.size()) next = dir > 0 ? 0 : ring.size() - 1;
  else next = dir > 0 ? (at + 1) % ring.size() : (at + ring.size() - 1) % ring.size();
  r.to = ring[next];
  r.to_place = next;
  // the live word becomes the old front's stored item (an empty slot whose dormant item was never placed keeps it)
  const uint32_t w = g.word(host);
  const Uuid pending = g.pending ? g.pending(host) : Uuid{};  // (taken also when the slot is filled again)
  Item cur = w ? FromWord(w) : rs.dormant;
  if (cur.Empty() && !pending.IsNil()) cur.uuid = pending;
  if (!cur.Empty()) rs.stored[rs.front] = cur;
  else rs.stored.erase(rs.front);
  Item nx;
  if (auto it = rs.stored.find(r.to); it != rs.stored.end()) {
    nx = it->second;
    rs.stored.erase(it);
  }
  rs.dormant = Item{};
  rs.front = r.to;
  // the slot cleared first (no state holds one item twice), then the new front's item through the check and the set
  g.clear(host);
  if (!nx.Empty()) {
    const uint32_t id = Resolve(nx);
    if (!id || (!nx.uuid.IsNil() && g.row && !g.row(id))) {
      // its mod is off, or its table is not in the game: kept, the slot stays empty
      if (nx.uuid.IsNil() || !g.keep || !g.keep(host, nx.uuid)) rs.dormant = nx;
      r.dormant = true;
    } else if (g.check(id, host) && g.set(id, host)) {
      r.placed = true;
    } else {
      r.dropped = true;
      PORT_LOG("openhod: slot groups: item %u left out of %s slot %u (the game's equip check refused it)", id,
               r.to.Stock() ? "the stock" : r.to.name.c_str(), unsigned(r.to.index));
    }
  }
  r.rotated = true;
  if (rs.Idle()) cs.rings.erase(host);
  if (cs.Idle()) g_store.erase(ch);
  return r;
}

std::string Title(const std::string& text, size_t place, size_t count) {
  if (count <= 1) return text;
  const std::string k = place < count ? std::to_string(place + 1) : std::string("?");
  return text + " < " + k + "/" + std::to_string(count) + " >";
}

std::string PosText(const Uuid& ch, const Pos& p, const std::string& lang) {
  if (p.Stock()) return std::string();
  std::lock_guard lock(g_mu);
  auto it = g_layouts.find(ch);
  if (it == g_layouts.end()) return p.name;
  for (const Group& g : it->second) {
    if (g.name != p.name) continue;
    auto t = g.title.find(lang);
    std::string s = t != g.title.end() ? t->second : g.title.at("en");
    if (g.slots > 1) s += " " + std::to_string(p.index + 1);
    return s;
  }
  return p.name;
}

std::vector<std::pair<uint8_t, uint32_t>> Live(const Uuid& ch) {
  std::lock_guard lock(g_mu);
  std::vector<std::pair<uint8_t, uint32_t>> out;
  auto it = g_store.find(ch);
  if (it == g_store.end()) return out;
  for (const auto& [host, rs] : it->second.rings)
    for (const auto& [pos, item] : rs.stored) {
      if (!InLayout(ch, host, pos)) continue;  // (kept for a layout that comes back, not live)
      if (const uint32_t id = Resolve(item)) out.emplace_back(host, id);
    }
  return out;
}

namespace {
std::optional<std::vector<uint32_t>> g_replay;  // (under g_mu)
}

void SetReplay(std::optional<std::vector<uint32_t>> items) {
  std::lock_guard lock(g_mu);
  g_replay = std::move(items);
}

bool Replayed(std::vector<uint32_t>* items) {
  std::lock_guard lock(g_mu);
  if (!g_replay) return false;
  *items = *g_replay;
  return true;
}

uint32_t Copies(const Uuid& ch, uint32_t slot, uint32_t id) {
  if (!id || slot >= kStockSlots) return 0;
  uint32_t n = 0;
  for (const auto& [host, item] : Live(ch))
    if (item == id && DupGroup(host) == DupGroup(slot)) ++n;
  return n;
}

std::vector<Uuid> Characters() {
  std::lock_guard lock(g_mu);
  std::vector<Uuid> out;
  for (const auto& [u, cs] : g_store) out.push_back(u);
  return out;
}

std::map<Pos, uint32_t> Stored(const Uuid& ch, uint8_t host) {
  std::lock_guard lock(g_mu);
  std::map<Pos, uint32_t> out;
  auto it = g_store.find(ch);
  if (it == g_store.end()) return out;
  auto r = it->second.rings.find(host);
  if (r == it->second.rings.end()) return out;
  for (const auto& [p, item] : r->second.stored) out[p] = Resolve(item);
  return out;
}

// ---- the save

void Clear() {
  std::lock_guard lock(g_mu);
  g_store.clear();
}

bool NeedsChunk() {
  std::lock_guard lock(g_mu);
  for (const auto& [u, cs] : g_store)
    if (!cs.Idle()) return true;
  return false;
}

namespace {
// The entries a ring saves: its front (when not the stock slot), its stored items, its dormant item.
size_t EntriesOf(const RingState& rs) {
  return (rs.front.Stock() ? 0 : 1) + rs.stored.size() + (rs.dormant.Empty() ? 0 : 1);
}
}  // namespace

uint16_t ChunkVersion() {
  std::lock_guard lock(g_mu);
  for (const auto& [u, cs] : g_store)
    for (const auto& [host, rs] : cs.rings) {
      if (EntriesOf(rs) > 0xFF || rs.front.index > 0xFF) return 2;
      for (const auto& [p, item] : rs.stored)
        if (p.index > 0xFF) return 2;
    }
  return 1;
}

std::vector<uint8_t> Encode(uint16_t* version) {
  std::lock_guard lock(g_mu);
  const uint16_t v = ChunkVersion();
  if (version) *version = v;  // (under the one lock: the stamp and the layout can't differ)
  const bool wide = v >= 2;
  std::vector<uint8_t> o(2, 0);
  uint16_t count = 0;
  unsigned unsaved = 0;
  auto put_entry = [&](uint8_t what, const Pos& p, const Item* item) {
    o.push_back(what);
    if (wide) {
      o.push_back(static_cast<uint8_t>(p.name.size()));
      o.push_back(static_cast<uint8_t>(p.index >> 8));
      o.push_back(static_cast<uint8_t>(p.index));
    } else {
      o.push_back(static_cast<uint8_t>(p.index));
      o.push_back(static_cast<uint8_t>(p.name.size()));
      o.push_back(0);
    }
    o.insert(o.end(), p.name.begin(), p.name.end());
    if (!item) return;
    Uuid u = item->uuid;
    if (u.IsNil() && item->id && !ItemUuid(item->id, &u)) ++unsaved;  // (no UUID: kept this run only)
    o.insert(o.end(), u.b, u.b + 16);
  };
  for (const auto& [ch, cs] : g_store) {
    if (cs.Idle() || count == 0xFFFF) continue;
    ++count;
    o.insert(o.end(), ch.b, ch.b + 16);
    uint8_t rings = 0;
    for (const auto& [h, rs] : cs.rings) rings += rs.Idle() ? 0 : 1;
    o.push_back(rings);
    o.insert(o.end(), 3, 0);
    for (const auto& [host, rs] : cs.rings) {
      if (rs.Idle()) continue;
      const size_t entries = EntriesOf(rs);
      o.push_back(host);
      if (wide) {
        o.insert(o.end(), 7, 0);
        Put32(o.data() + o.size() - 4, static_cast<uint32_t>(entries));
      } else {
        o.push_back(static_cast<uint8_t>(entries));
        o.insert(o.end(), 2, 0);
      }
      if (!rs.front.Stock()) put_entry(0, rs.front, nullptr);
      for (const auto& [p, item] : rs.stored) put_entry(1, p, &item);
      if (!rs.dormant.Empty()) put_entry(2, rs.front, &rs.dormant);
    }
  }
  Put16(o.data(), count);
  if (unsaved) PORT_LOG("openhod: slot groups: %u stored item(s) have no UUID (no identity line): not saved", unsaved);
  return o;
}

bool Decode(const uint8_t* p, size_t n, uint16_t version) {
  std::lock_guard lock(g_mu);
  if (n < 2 || version < 1 || version > kChunkVersion) return false;
  const bool wide = version >= 2;
  const size_t ring_head = wide ? 8 : 4;
  const uint16_t count = Get16(p);
  size_t at = 2;
  auto uuid_at = [&](size_t a) {
    Uuid u;
    std::memcpy(u.b, p + a, 16);
    return u;
  };
  for (uint16_t c = 0; c < count; ++c) {
    if (at + 20 > n) return false;
    const Uuid ch = uuid_at(at);
    const uint8_t rings = p[at + 16];
    at += 20;
    CharState cs;
    for (uint8_t r = 0; r < rings; ++r) {
      if (at + ring_head > n) return false;
      const uint8_t host = p[at];
      const uint32_t entries = wide ? Get32(p + at + 4) : p[at + 1];
      at += ring_head;
      if (host >= kStockSlots || cs.rings.count(host)) return false;
      RingState rs;
      for (uint32_t e = 0; e < entries; ++e) {
        if (at + 4 > n) return false;
        const uint8_t what = p[at], len = p[at + (wide ? 1 : 2)];
        const uint16_t index = wide ? Get16(p + at + 2) : p[at + 1];
        at += 4;
        if (what > 2 || len > kMaxName || at + len > n) return false;
        Pos pos{std::string(reinterpret_cast<const char*>(p + at), len), index};
        at += len;
        if (!pos.Stock() && !ValidName(pos.name)) return false;
        if (what == 0) {
          rs.front = pos;
          continue;
        }
        if (at + 16 > n) return false;
        Item item;
        item.uuid = uuid_at(at);
        at += 16;
        ItemId(item.uuid, &item.id);
        if (item.uuid.IsNil()) continue;
        if (what == 1) rs.stored[pos] = item;
        else rs.dormant = item;
      }
      rs.stored.erase(rs.front);  // (the front's item is the stock word's)
      if (!rs.Idle()) cs.rings[host] = std::move(rs);
    }
    if (!ch.IsNil() && !cs.Idle()) g_store[ch] = std::move(cs);
  }
  return at == n;
}

}  // namespace hod::chars::groups
