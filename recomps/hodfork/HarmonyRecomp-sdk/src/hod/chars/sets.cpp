// OpenHoD: skill sets (sets.h).
#include "sets.h"

#include <chrono>

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstring>
#include <mutex>

#include "../ids/json_min.h"
#include "../ports/port_common.h"

namespace hod::chars::sets {
namespace {

using hod::port::Get16;
using hod::port::Put16;

struct CharSets {
  uint16_t active = 0;
  std::map<uint16_t, Set4> stored;  // the sets that are not active
  Set4 dormant;                    // the active set's items that did not resolve when it was switched in
  bool Idle() const {
    if (active != 0 || !stored.empty()) return false;
    for (const Item& i : dormant)
      if (!i.Empty()) return false;
    return true;
  }
};

std::recursive_mutex g_mu;
std::map<Uuid, CharSets> g_store;
std::map<Uuid, uint16_t> g_counts;  // set once at launch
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

// An item word of this run as a stored item (its UUID when it has one).
Item FromWord(uint32_t id) {
  Item i;
  i.id = id;
  if (id) ItemUuid(id, &i.uuid);
  return i;
}

// ---- the chord's state (atomics only: the filter runs under the SDK's input lock on any thread)
std::atomic<bool> g_held{false};
std::atomic<uint32_t> g_pending{0};
constexpr uint32_t kUsers = 4;
// Per device the SDK reads (a user may read several: shared pads, the idle pad, the keyboard pad): the flags below,
// and the binding they were taken for in the high byte (a new binding starts over). The filter's calls are serialized
// by the SDK's input lock, so a slot is claimed without a race; ClearChord (game thread) only touches the flags.
// kLatched: a counted press, masked until the button is read up. kWasDown: down at the last state call.
// kReleaseRead: the latch ended at this read's state call (that read's extremes still carry the held trigger: masked).
// kUpBoth: up at the last read's state call and this one (an extremes pull of a bound trigger is a tap between reads).
constexpr uint16_t kLatched = 1, kWasDown = 2, kReleaseRead = 4, kUpBoth = 8;
constexpr size_t kDeviceSlots = 16;
struct DeviceSlot {
  std::atomic<uint64_t> key{0};  // device + 1 (0: free)
  std::atomic<uint32_t> user{0};  // the user that read it last
  std::atomic<int64_t> seen{0};   // when it was read last (steady clock, ms)
  std::atomic<uint16_t> state{0};
};
std::array<DeviceSlot, kDeviceSlots> g_pad{};

int64_t NowMs() {
  return std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now().time_since_epoch())
      .count();
}

DeviceSlot* SlotOf(uint64_t device, uint32_t user) {
  const uint64_t key = device + 1;
  const int64_t now = NowMs();
  for (auto& d : g_pad) {
    if (d.key.load(std::memory_order_relaxed) == key) {
      d.user.store(user, std::memory_order_relaxed);
      d.seen.store(now, std::memory_order_relaxed);
      return &d;
    }
  }
  for (auto& d : g_pad) {
    if (d.key.load(std::memory_order_relaxed) == 0) {
      d.state.store(0xFF00, std::memory_order_relaxed);  // (bound to nothing yet: its first call starts over)
      d.user.store(user, std::memory_order_relaxed);
      d.seen.store(now, std::memory_order_relaxed);
      d.key.store(key, std::memory_order_relaxed);
      return &d;
    }
  }
  // All taken: the device not read for the longest goes. (A pad plugged in again can come with a new id each time.)
  DeviceSlot* oldest = &g_pad[0];
  for (auto& d : g_pad)
    if (d.seen.load(std::memory_order_relaxed) < oldest->seen.load(std::memory_order_relaxed)) oldest = &d;
  oldest->state.store(0xFF00, std::memory_order_relaxed);
  oldest->user.store(user, std::memory_order_relaxed);
  oldest->seen.store(now, std::memory_order_relaxed);
  oldest->key.store(key, std::memory_order_relaxed);
  return oldest;
}

// Another device of the same user holds a latch: one press seen on two devices of a seat (input.inject adds its
// buttons to every pad-filtered device: the pad and the idle pad; a shared pad the driver did not de-duplicate) is
// one switch. The other device latches (masks) without counting. Only devices read in the last kSeenMs count: a
// device that stopped being read (unplugged while its button was held) keeps a latch nothing ends.
constexpr int64_t kSeenMs = 250;
bool OtherLatched(const DeviceSlot* self, uint32_t user) {
  const int64_t now = NowMs();
  for (const auto& d : g_pad) {
    if (&d == self || d.key.load(std::memory_order_relaxed) == 0) continue;
    if (now - d.seen.load(std::memory_order_relaxed) > kSeenMs) continue;
    if (d.user.load(std::memory_order_relaxed) == user && (d.state.load(std::memory_order_relaxed) & kLatched)) return true;
  }
  return false;
}

// The XINPUT bit of a physical button 0-8 (controls.h: 0 A, 1 B, 2 X, 3 Y, 4 LB, 5 RB, 6 LT, 7 RT, 8 BACK); 0 for the
// triggers (6, 7) and anything else.
uint16_t ButtonBit(uint8_t b) {
  switch (b) {
    case 0: return 0x1000;
    case 1: return 0x2000;
    case 2: return 0x4000;
    case 3: return 0x8000;
    case 4: return 0x0100;
    case 5: return 0x0200;
    case 8: return 0x0020;
    default: return 0;
  }
}
constexpr uint8_t kTriggerDown = 30;  // XINPUT_GAMEPAD_TRIGGER_THRESHOLD

}  // namespace

// ---- set counts

std::map<Uuid, uint16_t> ParseLayouts(std::string_view text, std::vector<std::string>* log) {
  std::map<Uuid, uint16_t> out;
  hod::json::Value root;
  std::string err;
  if (!hod::json::Parse(text, &root, &err) || !root.IsObject()) return out;
  const hod::json::Value* ver = root.Get("version");
  if (!ver || ver->type != hod::json::Value::Type::Number || ver->number != 1) return out;
  const hod::json::Value* lay = root.Get("layouts");
  if (!lay) return out;
  if (!lay->IsArray()) {
    log->push_back("items.json: \"layouts\" is not a list: every character has 1 skill set");
    return out;
  }
  for (size_t n = 0; n < lay->items.size(); ++n) {
    const hod::json::Value& e = lay->items[n];
    const std::string at = "items.json: layouts[" + std::to_string(n) + "]";
    if (!e.IsObject()) {
      log->push_back(at + ": not an object: left out");
      continue;
    }
    Uuid ch;
    if (!ids::Parse(e.Str("character"), &ch) || ch.IsNil()) {
      log->push_back(at + ": no valid \"character\" UUID: left out");
      continue;
    }
    const hod::json::Value* s = e.Get("sets");
    if (!s && e.Get("pages")) continue;  // (an entry for the weapon category pages only: items/wcat.h)
    const bool sets_ok = s && s->type == hod::json::Value::Type::Number && std::floor(s->number) == s->number &&
                         s->number >= 1 && s->number <= kMaxSets;
    if (!sets_ok) {
      log->push_back(at + ": \"sets\" is not a whole number 1-" + std::to_string(kMaxSets) + ": left out");
      continue;
    }
    const uint16_t v = static_cast<uint16_t>(s->number);
    auto it = out.find(ch);
    if (it == out.end()) out.emplace(ch, v);
    else if (v > it->second) it->second = v;  // (the Mod Loader merges already: the highest wins, as it does)
  }
  return out;
}

void SetCounts(std::map<Uuid, uint16_t> counts) {
  std::lock_guard lock(g_mu);
  g_counts = std::move(counts);
}

uint16_t Count(const Uuid& ch) {
  std::lock_guard lock(g_mu);
  auto it = g_counts.find(ch);
  return it == g_counts.end() ? 1 : it->second;
}

bool AnyLayouts() {
  std::lock_guard lock(g_mu);
  for (const auto& [u, n] : g_counts)
    if (n > 1) return true;
  return false;
}

// ---- the store

void SetResolvers(ItemUuidFn item_uuid, ItemIdFn item_id) {
  g_item_uuid.store(item_uuid);
  g_item_id.store(item_id);
}

uint16_t Target(uint16_t active, uint32_t steps, uint16_t count) {
  if (count <= 1 || steps == 0) return active;
  if (active >= count) return static_cast<uint16_t>((steps - 1) % count);
  return static_cast<uint16_t>((active + steps % count) % count);
}

bool MenuRow(uint32_t row) { return row >= 4 && row <= 7; }

uint16_t MenuStep(uint16_t active, uint16_t count, int dir) {
  if (count <= 1 || dir == 0) return active;
  if (active >= count) return dir > 0 ? uint16_t(0) : static_cast<uint16_t>(count - 1);
  return static_cast<uint16_t>(dir > 0 ? (active + 1) % count : (active + count - 1) % count);
}

std::string MenuTitle(const std::string& base, uint16_t active, uint16_t count) {
  if (count <= 1) return base;
  const std::string k = active < count ? std::to_string(active + 1) : std::string("?");
  return base + " < " + k + "/" + std::to_string(count) + " >";
}

SwitchResult Switch(const Uuid& ch, uint16_t to, const Guest& g) {
  std::lock_guard lock(g_mu);
  SwitchResult r;
  CharSets& cs = g_store[ch];
  r.from = cs.active;
  r.to = to;
  if (to == cs.active || to >= kMaxSets) {
    if (cs.Idle()) g_store.erase(ch);
    return r;
  }
  // 1-2: the live words become the stored set `active` (an empty slot whose dormant item was never placed keeps it)
  Set4 cur;
  bool any = false;
  for (uint32_t j = 0; j < kSlots; ++j) {
    const uint32_t w = g.word(kFirstSlot + j);
    const Uuid pending = g.pending ? g.pending(kFirstSlot + j) : Uuid{};  // (taken also when the slot is filled again)
    cur[j] = w ? FromWord(w) : cs.dormant[j];
    if (cur[j].Empty() && !pending.IsNil()) cur[j].uuid = pending;
    any = any || !cur[j].Empty();
  }
  if (any) cs.stored[cs.active] = cur;
  else cs.stored.erase(cs.active);
  Set4 next;
  if (auto it = cs.stored.find(to); it != cs.stored.end()) {
    next = it->second;
    cs.stored.erase(it);
  }
  cs.dormant = Set4{};
  // 3: clear all four first
  for (uint32_t j = 0; j < kSlots; ++j) g.clear(kFirstSlot + j);
  // 4: equip the new set through the game's check and set
  for (uint32_t j = 0; j < kSlots; ++j) {
    Item it = next[j];
    if (it.Empty()) continue;
    uint32_t id = 0;
    if (!it.uuid.IsNil()) {
      if (!ItemId(it.uuid, &id) || (g.row && !g.row(id))) {
        // its mod is off, or its table is not in the game: kept, the slot stays empty
        if (!g.keep || !g.keep(kFirstSlot + j, it.uuid)) cs.dormant[j] = it;
        ++r.dormant;
        continue;
      }
    } else {
      id = it.id;  // (no UUID: this run's id)
    }
    if (g.check(id, kFirstSlot + j) && g.set(id, kFirstSlot + j)) {
      ++r.placed;
    } else {
      ++r.dropped;
      PORT_LOG("openhod: skill sets: item %u left out of set %u slot %u (the game's equip check refused it)", id,
               unsigned(to), unsigned(kFirstSlot + j));
    }
  }
  cs.active = to;
  r.switched = true;
  if (cs.Idle()) g_store.erase(ch);
  return r;
}

uint16_t Active(const Uuid& ch) {
  std::lock_guard lock(g_mu);
  auto it = g_store.find(ch);
  return it == g_store.end() ? 0 : it->second.active;
}

View ViewOf(const Uuid& ch, const std::array<uint32_t, kSlots>& live) {
  std::lock_guard lock(g_mu);
  View v;
  v.sets = 1;
  if (auto c = g_counts.find(ch); c != g_counts.end()) v.sets = c->second;
  const CharSets* cs = nullptr;
  if (auto it = g_store.find(ch); it != g_store.end()) cs = &it->second;
  v.active = cs ? cs->active : 0;
  size_t n = v.sets;
  if (cs) {
    n = std::max<size_t>(n, size_t(cs->active) + 1);
    if (!cs->stored.empty()) n = std::max<size_t>(n, size_t(cs->stored.rbegin()->first) + 1);
  }
  v.items.assign(n, {});
  v.items[v.active] = live;
  if (cs) {
    for (const auto& [k, s] : cs->stored)
      for (uint32_t j = 0; j < kSlots; ++j) {
        uint32_t id = s[j].id;
        if (!s[j].uuid.IsNil()) ItemId(s[j].uuid, &id);
        v.items[k][j] = id;
      }
  }
  return v;
}

Wire ForWire(const View& v) {
  Wire w;
  if (v.sets <= 1 && v.items.size() <= 1) return w;
  w.send = true;
  w.active = v.active;
  return w;
}

std::vector<Uuid> Characters() {
  std::lock_guard lock(g_mu);
  std::vector<Uuid> out;
  for (const auto& [u, cs] : g_store) out.push_back(u);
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

uint16_t ChunkVersion() {
  std::lock_guard lock(g_mu);
  for (const auto& [u, cs] : g_store)
    if (cs.active >= kV1Sets || (!cs.stored.empty() && cs.stored.rbegin()->first >= kV1Sets)) return 2;
  return 1;
}

std::vector<uint8_t> Encode(uint16_t* version) {
  std::lock_guard lock(g_mu);
  const uint16_t v = ChunkVersion();
  if (version) *version = v;  // (under the one lock: the stamp and the layout can't differ)
  const bool wide = v >= 2;
  std::vector<uint8_t> o(2, 0);
  auto put_num = [&](size_t v) {  // (a set's number or a count of sets)
    if (wide) o.push_back(static_cast<uint8_t>(v >> 8));
    o.push_back(static_cast<uint8_t>(v));
  };
  uint16_t count = 0;
  unsigned unsaved = 0;
  auto put_uuid = [&](const Item& i) {
    Uuid u = i.uuid;
    if (u.IsNil() && i.id) {
      if (!ItemUuid(i.id, &u)) ++unsaved;  // (an item with no UUID: kept this run only)
    }
    o.insert(o.end(), u.b, u.b + 16);
  };
  for (const auto& [ch, cs] : g_store) {
    if (cs.Idle() || count == 0xFFFF) continue;
    ++count;
    o.insert(o.end(), ch.b, ch.b + 16);
    put_num(cs.active);
    put_num(cs.stored.size());
    uint8_t mask = 0;
    for (uint32_t j = 0; j < kSlots; ++j)
      if (!cs.dormant[j].uuid.IsNil()) mask |= uint8_t(1u << j);
    o.push_back(mask);
    o.insert(o.end(), wide ? 3 : 1, 0);
    for (const auto& [k, s] : cs.stored) {
      put_num(k);
      o.insert(o.end(), wide ? 2 : 3, 0);
      for (const Item& i : s) put_uuid(i);
    }
    for (uint32_t j = 0; j < kSlots; ++j)
      if (mask & (1u << j)) o.insert(o.end(), cs.dormant[j].uuid.b, cs.dormant[j].uuid.b + 16);
  }
  Put16(o.data(), count);
  if (unsaved) PORT_LOG("openhod: skill sets: %u stored item(s) have no UUID (no identity line): not saved", unsaved);
  return o;
}

bool Decode(const uint8_t* p, size_t n, uint16_t version) {
  std::lock_guard lock(g_mu);
  if (n < 2 || version < 1 || version > kChunkVersion) return false;
  const bool wide = version >= 2;
  const size_t head = wide ? 24 : 20;
  const uint16_t count = Get16(p);
  size_t at = 2;
  auto uuid_at = [&](size_t a) {
    Uuid u;
    std::memcpy(u.b, p + a, 16);
    return u;
  };
  for (uint16_t c = 0; c < count; ++c) {
    if (at + head > n) return false;
    const Uuid ch = uuid_at(at);
    const uint16_t active = wide ? Get16(p + at + 16) : p[at + 16];
    const uint16_t stored = wide ? Get16(p + at + 18) : p[at + 17];
    const uint8_t mask = p[at + (wide ? 20 : 18)];
    at += head;
    if (active >= kMaxSets || (mask & 0xF0)) return false;
    CharSets cs;
    cs.active = active;
    for (uint32_t s = 0; s < stored; ++s) {
      if (at + 4 + 16 * kSlots > n) return false;
      const uint16_t k = wide ? Get16(p + at) : p[at];
      if (k >= kMaxSets || k == active) return false;
      at += 4;
      Set4 set;
      for (uint32_t j = 0; j < kSlots; ++j, at += 16) {
        set[j].uuid = uuid_at(at);
        if (!set[j].uuid.IsNil()) ItemId(set[j].uuid, &set[j].id);
      }
      cs.stored[k] = set;
    }
    for (uint32_t j = 0; j < kSlots; ++j) {
      if (!(mask & (1u << j))) continue;
      if (at + 16 > n) return false;
      cs.dormant[j].uuid = uuid_at(at);
      at += 16;
    }
    if (!ch.IsNil() && !cs.Idle()) g_store[ch] = std::move(cs);
  }
  return at == n;
}

// ---- the chord

void SetSkillHeld(bool held) { g_held.store(held, std::memory_order_release); }
bool SkillHeld() { return g_held.load(std::memory_order_acquire); }

bool FilterPad(uint32_t user, uint64_t device, Pass pass, uint16_t* buttons, uint8_t* lt, uint8_t* rt, uint8_t bind) {
  if (user >= kUsers) return false;
  DeviceSlot* slot = SlotOf(device, user);
  if (!slot) return false;
  std::atomic<uint16_t>& st = slot->state;
  uint16_t s = st.load(std::memory_order_relaxed);
  const uint16_t bit = ButtonBit(bind);
  uint8_t* trigger = bind == 6 ? lt : bind == 7 ? rt : nullptr;
  if (!bit && !trigger) {  // unbound (or no such button): nothing to read or mask
    if (pass == Pass::kState) st.store(uint16_t(bind) << 8, std::memory_order_relaxed);
    return false;
  }
  const bool down = bit ? (*buttons & bit) != 0 : *trigger >= kTriggerDown;
  if ((s >> 8) != bind) {
    // (held when bound: not a press. Off the state call the button's level is unknown: taken as held until the
    // next state call says otherwise, so a rebinding never counts a press it did not see start)
    s = uint16_t((uint16_t(bind) << 8) | (pass != Pass::kState || down ? kWasDown : 0));
  }
  bool counted = false;
  bool mask = false;
  if (pass == Pass::kState) {
    // (a press the presses call of the last read already counted is latched: not counted again here)
    if (down && !(s & (kWasDown | kLatched)) && SkillHeld()) {
      s |= kLatched;
      counted = true;
    }
    const bool latched = (s & kLatched) != 0;
    // (not on the read that ends a latch: its extremes may still hold that pull)
    const bool up_both = !down && !(s & kWasDown) && !latched;
    s = uint16_t(s & 0xFF00);
    if (down) s |= uint16_t(kWasDown | (latched ? kLatched : 0));
    else if (latched) s |= kReleaseRead;  // (the latch ends; this read's extremes are still masked)
    if (up_both) s |= kUpBoth;
    mask = (s & kLatched) != 0;
  } else if (pass == Pass::kPresses) {
    if (bit && down && !(s & (kWasDown | kLatched)) && SkillHeld()) {
      // a tap between two reads (down and up again before the state call saw it), or a press the state sample
      // missed: latched until a state call reads it up
      s |= kLatched;
      counted = true;
    }
    mask = (s & kLatched) != 0;
  } else {
    if (trigger && down && (s & kUpBoth) && !(s & kLatched) && SkillHeld()) {
      // a bound trigger pulled between two reads (presses never carry triggers): one switch, the flick masked and
      // latched (pulled after the state sample, it may still be held at the next state call: not counted again)
      counted = true;
      s = uint16_t((s & ~kUpBoth) | kLatched);
    }
    mask = counted || (s & (kLatched | kReleaseRead)) != 0;
  }
  if (counted && OtherLatched(slot, user)) counted = false;  // (latched above all the same: masked, one switch)
  if (counted) g_pending.fetch_add(1, std::memory_order_acq_rel);
  if (mask) {
    if (bit) *buttons = uint16_t(*buttons & ~bit);
    else *trigger = 0;
  }
  st.store(s, std::memory_order_relaxed);
  return counted;
}

uint32_t TakePending() { return g_pending.exchange(0, std::memory_order_acq_rel); }
uint32_t Pending() { return g_pending.load(std::memory_order_acquire); }

void ClearChord() {
  g_pending.store(0, std::memory_order_release);
  for (auto& d : g_pad) {
    // (a latch stays until a state call reads its button up: dropping it while the button is down would show the game a
    // press, or count it again)
    const uint16_t s = d.state.load(std::memory_order_relaxed);
    if (!(s & (kWasDown | kLatched))) d.state.store(uint16_t(s & 0xFF00), std::memory_order_relaxed);
  }
}

}  // namespace hod::chars::sets
