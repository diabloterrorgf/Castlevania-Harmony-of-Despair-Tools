// OpenHoD online: a script mod's messages reach the same mod on the other PCs, the pure core (modsync.h).

#include "modsync.h"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <set>
#include <utility>

namespace online::game::modsync {
namespace {

constexpr size_t kHeader = 4, kFixed = 2 + 16 + 1;
constexpr uint8_t kCastKind = 11, kCastSub = 1;   // the mods' channel (bh_net.h)
constexpr uint16_t kStreamTag = 0x0E02;           // (bh_character.h kStreamTag)

uint16_t Be16(const uint8_t* p) { return static_cast<uint16_t>((p[0] << 8) | p[1]); }
void PutBe16(uint8_t* p, uint16_t v) {
  p[0] = static_cast<uint8_t>(v >> 8);
  p[1] = static_cast<uint8_t>(v);
}

// (it reaches a notice on the other PC: a mod id's own characters only)
bool IdOk(const char* s, size_t n) {
  if (n < 1 || n > kMaxId) return false;
  return std::all_of(s, s + n, [](char c) {
    return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '-' || c == '_' || c == '.';
  });
}

float LoadF32(const uint8_t* p) {
  const uint32_t w = (uint32_t{p[0]} << 24) | (uint32_t{p[1]} << 16) | (uint32_t{p[2]} << 8) | p[3];
  float f;
  std::memcpy(&f, &w, 4);
  return f;
}
void StoreF32(uint8_t* p, float f) {
  uint32_t w;
  std::memcpy(&w, &f, 4);
  for (int i = 0; i < 4; ++i) p[i] = static_cast<uint8_t>(w >> (24 - 8 * i));
}

}  // namespace

std::vector<std::vector<uint8_t>> EncodeTable(const std::vector<Mod>& mods) {
  std::vector<std::vector<uint8_t>> parts;
  std::vector<uint8_t> w(kHeader);
  size_t n = 0;
  auto close = [&](bool last) {
    w[0] = kTableVersion;
    w[1] = static_cast<uint8_t>((parts.empty() ? 1 : 0) | (last ? 2 : 0));
    PutBe16(&w[2], static_cast<uint16_t>(n));
    parts.push_back(std::move(w));
    w.assign(kHeader, 0);
    n = 0;
  };
  std::set<uint16_t> said;
  for (const Mod& m : mods) {
    if (!(m.tag & kTagBit) || !IdOk(m.id.data(), m.id.size()) || !said.insert(m.tag).second) continue;
    const size_t layouts = std::min<size_t>(m.layouts.size(), 0xFFFF), size = kFixed + m.id.size() + 2 + 8 * layouts;
    if (n && w.size() + size > kMaxPartBytes) close(false);
    const size_t at = w.size();
    w.resize(at + size);
    PutBe16(&w[at], m.tag);
    std::copy(m.uuid.begin(), m.uuid.end(), w.begin() + static_cast<std::ptrdiff_t>(at + 2));
    w[at + 18] = static_cast<uint8_t>(m.id.size());
    std::copy(m.id.begin(), m.id.end(), w.begin() + static_cast<std::ptrdiff_t>(at + kFixed));
    uint8_t* p = &w[at + kFixed + m.id.size()];
    PutBe16(p, static_cast<uint16_t>(layouts));
    for (size_t k = 0; k < layouts; ++k)
      for (int i = 0; i < 8; ++i) p[2 + 8 * k + i] = static_cast<uint8_t>(m.layouts[k] >> (56 - 8 * i));
    ++n;
  }
  close(true);  // (no mods: one empty part, "no script mods here")
  return parts;
}

bool DecodePart(const uint8_t* data, size_t size, Part* out) {
  if (!data || !out || size < kHeader || data[0] != kTableVersion) return false;
  Part p;
  p.first = (data[1] & 1) != 0;
  p.last = (data[1] & 2) != 0;
  const size_t n = Be16(data + 2);
  size_t at = kHeader;
  for (size_t i = 0; i < n; ++i) {
    if (size - at < kFixed) return false;
    Mod m;
    m.tag = Be16(data + at);
    std::copy(data + at + 2, data + at + 18, m.uuid.begin());
    const size_t len = data[at + 18];
    at += kFixed;
    if (!(m.tag & kTagBit) || size - at < len || !IdOk(reinterpret_cast<const char*>(data + at), len)) return false;
    m.id.assign(reinterpret_cast<const char*>(data + at), len);
    at += len;
    if (size - at < 2) return false;
    const size_t layouts = Be16(data + at);
    at += 2;
    if ((size - at) / 8 < layouts) return false;
    for (size_t k = 0; k < layouts; ++k, at += 8) {
      uint64_t v = 0;
      for (int b = 0; b < 8; ++b) v = v << 8 | data[at + b];
      m.layouts.push_back(v);
    }
    p.mods.push_back(std::move(m));
  }
  if (at != size) return false;
  *out = std::move(p);
  return true;
}

std::map<uint16_t, uint16_t> Match(const std::vector<Mod>& ours, const std::vector<Mod>& theirs) {
  const Uuid none{};
  std::map<uint16_t, uint16_t> to;
  std::set<uint16_t> taken;  // (ours)
  auto pair = [&](const Mod& t, const Mod& o) {
    to[t.tag] = o.tag;
    taken.insert(o.tag);
  };
  auto each = [&](auto&& same) {
    for (const Mod& t : theirs) {
      if (to.count(t.tag)) continue;
      for (const Mod& o : ours)
        if (!taken.count(o.tag) && same(t, o)) {
          pair(t, o);
          break;
        }
    }
  };
  each([&](const Mod& t, const Mod& o) { return t.uuid != none && t.uuid == o.uuid && t.id == o.id; });
  // (counted once: a table may have up to 32,768 mods, and a pair made below is the only one of its UUID on both sides)
  std::map<Uuid, std::pair<const Mod*, size_t>> there, here;
  for (const Mod& t : theirs)
    if (t.uuid != none && !to.count(t.tag)) there[t.uuid].first = &t, ++there[t.uuid].second;
  for (const Mod& o : ours)
    if (o.uuid != none && !taken.count(o.tag)) here[o.uuid].first = &o, ++here[o.uuid].second;
  for (const auto& [u, t] : there)
    if (const auto o = here.find(u); t.second == 1 && o != here.end() && o->second.second == 1) pair(*t.first, *o->second.first);
  each([&](const Mod& t, const Mod& o) { return t.id == o.id && (t.uuid == none || o.uuid == none); });
  return to;
}

Carrier TagOf(const uint8_t e[20], uint16_t* tag) {
  if (e[6] != kCastKind || e[7] != kCastSub) return Carrier::kNone;
  const uint16_t a = Be16(e + 2), b = Be16(e + 4);
  if (a & kTagBit) {
    *tag = a;
    return b ? Carrier::kMessage : Carrier::kState;
  }
  if (a != 0) return Carrier::kNone;
  if (b & kTagBit) {
    *tag = b;
    return Carrier::kHeld;
  }
  if (b != kStreamTag) return Carrier::kNone;
  const float f = LoadF32(e + 12);
  if (!(f >= 0.f && f < 16777216.f) || f != std::floor(f)) return Carrier::kNone;  // (the engine refuses it too)
  *tag = static_cast<uint16_t>(kTagBit | (static_cast<uint32_t>(f) & 0x7FFF));
  return Carrier::kStream;
}

void SetTag(uint8_t e[20], Carrier c, uint16_t tag) {
  switch (c) {
    case Carrier::kNone: return;
    case Carrier::kMessage:
    case Carrier::kState: PutBe16(e + 2, tag); return;
    case Carrier::kHeld: PutBe16(e + 4, tag); return;
    case Carrier::kStream: {
      const uint32_t w = static_cast<uint32_t>(LoadF32(e + 12));
      StoreF32(e + 12, static_cast<float>((w & ~0x7FFFu) | (tag & 0x7FFFu)));  // (below 2^24: exact)
      return;
    }
  }
}

void Tables::MatchLocked(Member& m) {
  std::vector<Mod> theirs;
  theirs.reserve(m.mods.size());
  for (const auto& [t, x] : m.mods) theirs.push_back(x);
  m.match = Match(ours_, theirs);
}

void Tables::SetOurs(std::vector<Mod> mods) {
  std::lock_guard lock(mu_);
  ours_ = std::move(mods);
  for (auto& [v, m] : by_) MatchLocked(m);
}

std::vector<Mod> Tables::Ours() const {
  std::lock_guard lock(mu_);
  return ours_;
}

void Tables::Apply(uint32_t vaddr, const Part& part) {
  std::lock_guard lock(mu_);
  Member& m = by_[vaddr];
  if (part.first) m.coming.clear(), m.coming_bytes = 0, m.started = true;
  if (!m.started) return;
  for (const Mod& x : part.mods) m.coming_bytes += sizeof(Mod) + x.id.size() + 8 * x.layouts.size();
  if (m.coming_bytes > kMaxTableBytes || m.coming.size() + part.mods.size() > 0x8000) {  // (more than there are tags)
    m.coming = {}, m.started = false;
    return;
  }
  m.coming.insert(m.coming.end(), part.mods.begin(), part.mods.end());
  if (!part.last) return;
  m.mods.clear();
  for (Mod& x : m.coming) m.mods.emplace(x.tag, std::move(x));  // (a tag twice: the first stays)
  m.coming.clear();
  m.started = false;
  m.complete = true;
  MatchLocked(m);
}

void Tables::Forget(uint32_t vaddr) {
  std::lock_guard lock(mu_);
  by_.erase(vaddr);
}

void Tables::Clear() {
  std::lock_guard lock(mu_);
  by_.clear();
}

bool Tables::Complete(uint32_t vaddr) const {
  std::lock_guard lock(mu_);
  auto it = by_.find(vaddr);
  return it != by_.end() && it->second.complete;
}

How Tables::ToLocal(uint32_t vaddr, uint16_t tag, uint16_t* local, Mod* theirs) const {
  *local = tag;
  std::lock_guard lock(mu_);
  auto it = by_.find(vaddr);
  const Member* m = it != by_.end() && it->second.complete && vaddr != 0 ? &it->second : nullptr;
  auto listed = m ? m->mods.find(tag) : std::map<uint16_t, Mod>::const_iterator{};
  if (!m || listed == m->mods.end())
    return std::any_of(ours_.begin(), ours_.end(), [tag](const Mod& o) { return o.tag == tag; }) ? How::kUnknown
                                                                                                  : How::kNobody;
  if (theirs) *theirs = listed->second;
  auto to = m->match.find(tag);
  if (to == m->match.end()) return How::kMissing;
  *local = to->second;
  return *local == tag ? How::kKeep : How::kChanged;
}

bool Tables::LacksLocked(const Member& m, uint16_t tag, Mod* ours) const {
  if (!m.complete) return false;
  auto o = std::find_if(ours_.begin(), ours_.end(), [tag](const Mod& x) { return x.tag == tag; });
  if (o == ours_.end() || std::any_of(m.match.begin(), m.match.end(), [tag](const auto& p) { return p.second == tag; }))
    return false;
  if (ours) *ours = *o;
  return true;
}

bool Tables::HasLayout(uint32_t vaddr, uint16_t tag, uint64_t layout) const {
  std::lock_guard lock(mu_);
  const auto m = by_.find(vaddr);
  if (m == by_.end() || !m->second.complete) return false;
  for (const auto& [theirs, ours] : m->second.match) {
    if (ours != tag) continue;
    const auto mod = m->second.mods.find(theirs);
    return mod != m->second.mods.end() &&
           std::find(mod->second.layouts.begin(), mod->second.layouts.end(), layout) != mod->second.layouts.end();
  }
  return false;
}

bool Tables::Lacks(uint32_t vaddr, uint16_t tag, Mod* ours) const {
  std::lock_guard lock(mu_);
  auto it = by_.find(vaddr);
  return it != by_.end() && LacksLocked(it->second, tag, ours);
}

std::vector<uint32_t> Tables::Lacking(uint16_t tag, Mod* ours) const {
  std::vector<uint32_t> out;
  std::lock_guard lock(mu_);
  for (const auto& [vaddr, m] : by_)
    if (LacksLocked(m, tag, ours)) out.push_back(vaddr);
  return out;
}

}  // namespace online::game::modsync
