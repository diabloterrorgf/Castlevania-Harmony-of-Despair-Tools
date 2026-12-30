// OpenHoD: custom palettes (palette.h).
#include "palette.h"

#include <algorithm>
#include <cstring>
#include <iterator>

namespace hod::chars::palette {
namespace {

void P16(std::vector<uint8_t>& o, uint32_t v) { o.push_back(uint8_t(v >> 8)), o.push_back(uint8_t(v)); }
void P32(std::vector<uint8_t>& o, uint32_t v) { P16(o, v >> 16), P16(o, v & 0xFFFF); }
void PutUuid(std::vector<uint8_t>& o, const Uuid& u) { o.insert(o.end(), std::begin(u.b), std::end(u.b)); }
void PutRgb(std::vector<uint8_t>& o, Rgb c) { o.insert(o.end(), {c.r, c.g, c.b}); }

struct In {
  const uint8_t* p;
  size_t left;
  bool ok = true;
  bool Need(size_t n) { return ok = ok && left >= n; }
  uint32_t U(int n) {
    if (!Need(size_t(n))) return 0;
    uint32_t v = 0;
    for (int i = 0; i < n; ++i) v = v << 8 | p[i];
    p += n, left -= size_t(n);
    return v;
  }
  Uuid Id() {
    Uuid u;
    if (Need(16)) std::memcpy(u.b, p, 16), p += 16, left -= 16;
    return u;
  }
  Rgb Color() {
    Rgb c;
    c.r = uint8_t(U(1)), c.g = uint8_t(U(1)), c.b = uint8_t(U(1));
    return c;
  }
};

bool ValidColors(const Colors& c) {
  return !c.empty() && std::all_of(c.begin(), c.end(), [](const auto& e) {
    return e.first.second >= 1 && e.first.second < kRowColors;
  });
}

std::vector<uint8_t> EncodeEntry(const Palette& p) {
  std::vector<uint8_t> o;
  PutUuid(o, p.uuid), PutUuid(o, p.character);
  o.push_back(p.base), o.push_back(uint8_t(p.name.size()));
  o.insert(o.end(), p.name.begin(), p.name.end());
  P16(o, p.made_rows), P16(o, p.made_colors), P16(o, uint32_t(p.colors.size()));
  for (const auto& [at, c] : p.colors) o.push_back(at.first), o.push_back(at.second), PutRgb(o, c);
  o.insert(o.end(), p.more.begin(), p.more.end());
  return o;
}

bool DecodeEntry(const uint8_t* data, size_t size, Palette* out) {
  In in{data, size};
  Palette p;
  p.uuid = in.Id(), p.character = in.Id();
  p.base = uint8_t(in.U(1));
  const size_t name = in.U(1);
  if (!in.Need(name)) return false;
  p.name.assign(reinterpret_cast<const char*>(in.p), name), in.p += name, in.left -= name;
  p.made_rows = uint16_t(in.U(2)), p.made_colors = uint16_t(in.U(2));
  const uint32_t n = in.U(2);
  for (uint32_t i = 0; i < n && in.ok; ++i) {
    const uint8_t row = uint8_t(in.U(1)), color = uint8_t(in.U(1));
    const Rgb c = in.Color();
    if (in.ok && !p.colors.emplace(std::pair{row, color}, c).second) return false;  // twice: not ours to guess
  }
  if (!in.ok) return false;
  p.more.assign(in.p, in.p + in.left);
  if (!Valid(p)) return false;
  *out = std::move(p);
  return true;
}

}  // namespace

Colors FromRow(const Row& row) {
  Colors c;
  for (int i = 1; i < kRowColors; ++i) c[{uint8_t(0), uint8_t(i)}] = row[size_t(i)];
  return c;
}

void Over(const Colors& c, uint8_t row, Row* out) {
  for (int i = 1; i < kRowColors; ++i)
    if (const auto it = c.find({row, uint8_t(i)}); it != c.end()) (*out)[size_t(i)] = it->second;
}

Uuid ContentUuid(const Uuid& character, uint8_t base, const Colors& colors) {
  static constexpr char kWhat[] = "openhod palette 1";  // fixed for ever: peers and replays compare the result
  std::vector<uint8_t> o(kWhat, kWhat + sizeof kWhat);
  PutUuid(o, character);
  o.push_back(base);
  for (const auto& [at, c] : colors) o.push_back(at.first), o.push_back(at.second), PutRgb(o, c);
  uint8_t h[20];
  ids::Sha1(o.data(), o.size(), h);
  Uuid u;
  std::memcpy(u.b, h, 16);
  u.b[6] = uint8_t((u.b[6] & 0x0F) | 0x80);
  u.b[8] = uint8_t((u.b[8] & 0x3F) | 0x80);
  return u;
}

bool IsContentUuid(const Uuid& u) { return (u.b[6] & 0xF0) == 0x80 && (u.b[8] & 0xC0) == 0x80; }

bool Valid(const Palette& p) {
  return !p.uuid.IsNil() && !p.character.IsNil() && p.base < 8 && p.name.size() <= 255 && ValidColors(p.colors);
}

// ---- Store ----
std::vector<const Palette*> Store::Of(const Uuid& character) const {
  std::vector<const Palette*> v;
  for (const auto& p : all_)
    if (p.character == character) v.push_back(&p);
  return v;
}

const Palette* Store::Find(const Uuid& palette) const {
  for (const auto& p : all_)
    if (p.uuid == palette) return &p;
  return nullptr;
}

const std::vector<Uuid>& Store::Contents() const {
  if (!contents_known_) {
    contents_.clear();
    for (const auto& p : all_) contents_.push_back(p.Content());
    contents_known_ = true;
  }
  return contents_;
}

bool Store::Put(Palette p) {
  if (!Valid(p)) return false;
  contents_known_ = false;
  for (auto& q : all_)
    if (q.uuid == p.uuid) {
      q = std::move(p);
      return true;
    }
  all_.push_back(std::move(p));
  return true;
}

bool Store::Erase(const Uuid& palette) {
  contents_known_ = false;
  return std::erase_if(all_, [&](const Palette& p) { return p.uuid == palette; }) != 0;
}

void Store::Clear() { all_.clear(), raw_.clear(), tail_.clear(), contents_known_ = false; }

std::string Store::FreeName(const Uuid& character, const std::string& word) const {
  const auto of = Of(character);
  for (uint32_t n = 1;; ++n) {
    std::string name = word + " " + std::to_string(n);
    if (std::none_of(of.begin(), of.end(), [&](const Palette* p) { return p->name == name; })) return name;
  }
}

std::vector<uint8_t> Store::Encode() const {
  std::vector<uint8_t> o;
  P32(o, uint32_t(all_.size() + raw_.size()));
  const auto add = [&o](const std::vector<uint8_t>& e) {
    P32(o, uint32_t(e.size()));
    o.insert(o.end(), e.begin(), e.end());
  };
  for (const auto& p : all_) add(EncodeEntry(p));
  for (const auto& r : raw_) add(r);
  o.insert(o.end(), tail_.begin(), tail_.end());
  return o;
}

size_t Store::Decode(const uint8_t* data, size_t size) {
  Clear();
  In in{data, size};
  uint32_t n = in.U(4);
  for (; in.ok && n && in.left >= 4; --n) {
    const uint32_t len = uint32_t(in.p[0]) << 24 | uint32_t(in.p[1]) << 16 | uint32_t(in.p[2]) << 8 | in.p[3];
    if (len > in.left - 4) break;
    const uint8_t* e = in.p + 4;
    Palette p;
    if (DecodeEntry(e, len, &p) && !Find(p.uuid))
      all_.push_back(std::move(p));
    else
      raw_.emplace_back(e, e + len);
    in.p += 4 + size_t(len), in.left -= 4 + size_t(len);
  }
  tail_.assign(in.p, in.p + in.left);
  contents_known_ = false;
  return raw_.size() + !tail_.empty();
}

// ---- the message ----
std::vector<uint8_t> WriteWire(const Shared& s) {
  std::map<uint8_t, std::vector<std::pair<uint8_t, Rgb>>> rows;
  for (const auto& [at, c] : s.colors) rows[at.first].emplace_back(at.second, c);
  std::vector<uint8_t> o{kWireVersion};
  PutUuid(o, ContentUuid(s.character, s.base, s.colors)), PutUuid(o, s.character);
  o.push_back(s.base);
  P16(o, uint32_t(rows.size()));
  for (const auto& [row, set] : rows) {
    uint32_t mask = 0;
    for (const auto& e : set) mask |= 1u << e.first;
    o.push_back(row), P16(o, mask);
    for (const auto& e : set) PutRgb(o, e.second);
  }
  return o;
}

bool ReadWire(const uint8_t* data, size_t size, Shared* out, const char** why) {
  const auto bad = [why](const char* w) {
    if (why) *why = w;
    return false;
  };
  if (size < kWireHead || size > kWireMax) return bad("length");
  In in{data, size};
  if (in.U(1) != kWireVersion) return bad("version");
  Shared s;
  s.content = in.Id(), s.character = in.Id();
  s.base = uint8_t(in.U(1));
  if (s.base > 7) return bad("base color");
  if (s.character.IsNil()) return bad("character");
  const uint32_t rows = in.U(2);
  if (!rows || rows > 256) return bad("rows");
  int last = -1;
  for (uint32_t i = 0; i < rows; ++i) {
    const int row = int(in.U(1));
    const uint32_t mask = in.U(2);
    if (!in.ok) return bad("length");
    if (row <= last) return bad("row order");
    if (!mask || (mask & 1)) return bad("mask");
    last = row;
    for (int c = 1; c < kRowColors; ++c)
      if (mask >> c & 1) s.colors[{uint8_t(row), uint8_t(c)}] = in.Color();
  }
  if (!in.ok || in.left) return bad("length");
  if (s.content != ContentUuid(s.character, s.base, s.colors)) return bad("hash");
  *out = std::move(s);
  return true;
}

// ---- Received ----
Received::Take Received::Accept(Sender& s, const uint8_t* data, size_t size, const char** why) {
  Shared got;
  if (!ReadWire(data, size, &got, why)) return Take::Bad;
  std::erase_if(s.kept, [&](const Shared& k) { return k.content == got.content; });
  s.kept.insert(s.kept.begin(), std::move(got));
  if (s.kept.size() > kKeep) s.kept.resize(kKeep);
  return Take::Kept;
}

bool Received::Room(Sender& s, uint64_t now_ms) {
  if (now_ms - s.window >= 1000) s.window = now_ms, s.used = 0;
  if (s.used >= kPerSecond) return false;
  ++s.used;
  return true;
}

Received::Take Received::Put(uint64_t sender, const uint8_t* data, size_t size, uint64_t now_ms, const char** why) {
  if (size < kWireHead || size > kWireMax) {  // never stored, not even to wait
    if (why) *why = "length";
    return Take::Bad;
  }
  Sender& s = senders_[sender];
  if (!Room(s, now_ms)) {
    s.waiting.assign(data, data + size);
    return Take::Later;
  }
  s.waiting.clear();  // this one is newer
  return Accept(s, data, size, why);
}

bool Received::Tick(uint64_t now_ms) {
  bool any = false;
  for (auto& [key, s] : senders_) {
    if (s.waiting.empty() || !Room(s, now_ms)) continue;
    const auto data = std::move(s.waiting);
    s.waiting.clear();
    any |= Accept(s, data.data(), data.size(), nullptr) == Take::Kept;
  }
  return any;
}

const Shared* Received::Find(uint64_t sender, const Uuid& content) const {
  const auto it = senders_.find(sender);
  if (it == senders_.end()) return nullptr;
  for (const auto& k : it->second.kept)
    if (k.content == content) return &k;
  return nullptr;
}

const Shared* Received::Find(const Uuid& content, uint64_t* sender) const {
  for (const auto& [key, s] : senders_)
    for (const auto& k : s.kept)
      if (k.content == content) {
        if (sender) *sender = key;
        return &k;
      }
  return nullptr;
}

std::vector<Shared> Received::All() const {
  std::vector<Shared> out;
  for (const auto& [who, s] : senders_) out.insert(out.end(), s.kept.begin(), s.kept.end());
  return out;
}

bool Received::Waiting() const {
  for (const auto& [who, s] : senders_)
    if (!s.waiting.empty()) return true;
  return false;
}

void Received::Forget(uint64_t sender) { senders_.erase(sender); }

}  // namespace hod::chars::palette
