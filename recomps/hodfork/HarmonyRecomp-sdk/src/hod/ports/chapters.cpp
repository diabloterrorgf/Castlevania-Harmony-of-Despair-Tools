// openhod: chapters 33 and up (chapters.h). The section, the accessors, the CHUU chunk and the reset port; the ported
// game functions themselves are in chapters_gen.cpp (make_ports.py).
#include "chapters.h"

#include <algorithm>
#include <cstring>
#include <map>
#include <mutex>
#include <set>

#include "../chars/current.h"
#include "../ids/registry.h"
#include "port_common.h"
#include "save_meta.h"
#include "savefile.h"

namespace hod::chapters {

using port::Get32;
using port::Put32;

namespace {

std::mutex g_mu;
std::map<uint32_t, Record> g_sec;                       // chapters above 32 that were written: the others are Defaults()
std::map<uint32_t, std::array<uint32_t, 3>> g_menu_keys;  // the BGM menu's copy of their keys
bool g_menu_taken = false;
std::map<uint32_t, std::array<uint8_t, 16>> g_music;    // by chapter number: the music pack UUID read with it
std::vector<Entry> g_dormant;
// this load's chapter numbers CHUU placed, the UUIDs it had, and OHMT's legacy records (chapters.h)
std::set<uint32_t> g_taken;
std::vector<std::array<uint8_t, 16>> g_chuu_seen;
std::vector<Entry> g_legacy;

bool InSection(uint32_t c) { return c > kStock && c <= kMax; }
// A record to write into (made with the reset values), and one to read (never made).
Record& Sec(uint32_t c) { return g_sec.try_emplace(c, Defaults()).first->second; }
Record SecOf(uint32_t c) {
  const auto it = g_sec.find(c);
  return it == g_sec.end() ? Defaults() : it->second;
}

struct FieldInfo {
  uint32_t first;  // model offset of the first element of chapter `c0`
  uint32_t stride;
  uint32_t width;  // bytes per element
  uint32_t c0;     // the chapter at `first`
};
constexpr FieldInfo Info(Field f) {
  switch (f) {
    case Field::HiScore: return {kHiScore, 8, 4, 1};
    case Field::Best: return {kBest, 8, 4, 1};
    case Field::Bgm: return {kBgm, 12, 4, 0};
    case Field::BgmFlag: return {kBgmFlags, 3, 1, 0};
    case Field::Cleared: return {kCleared, 2, 1, 1};
  }
  return {0, 1, 1, 0};
}

uint32_t& Word(Record& r, Field f, uint32_t e) {
  switch (f) {
    case Field::HiScore: return reinterpret_cast<uint32_t&>(r.hiscore[e]);
    case Field::Best: return reinterpret_cast<uint32_t&>(r.best[e]);
    default: return r.bgm[e];
  }
}
uint8_t& Byte(Record& r, Field f, uint32_t e) { return f == Field::Cleared ? r.cleared[e] : r.bgm_flags[e]; }

bool Official(uint32_t c) { return ids::IsOfficial(ids::Kind::Chapter, c); }

bool UuidOf(uint32_t c, std::array<uint8_t, 16>* out) {
  ids::Uuid u;
  if (!ids::UuidOf(ids::Kind::Chapter, c, &u)) return false;
  std::memcpy(out->data(), u.b, 16);
  return true;
}

bool NumberOf(const std::array<uint8_t, 16>& uuid, uint32_t* c) {
  ids::Uuid u;
  std::memcpy(u.b, uuid.data(), 16);
  return ids::IndexOf(ids::Kind::Chapter, u, c);
}

Record GetLocked(uint8_t* base, uint32_t model, uint32_t c) {
  if (InSection(c)) return SecOf(c);
  Record r{};
  for (uint32_t d = 0; d < 2; ++d) {
    r.hiscore[d] = int32_t(port::L32(base, model + kHiScore + (c - 1) * 8 + d * 4));
    r.best[d] = int32_t(port::L32(base, model + kBest + (c - 1) * 8 + d * 4));
    r.cleared[d] = port::L8(base, model + kCleared + (c - 1) * 2 + d);
  }
  for (uint32_t i = 0; i < 3; ++i) {
    r.bgm[i] = port::L32(base, model + kBgm + c * 12 + i * 4);
    r.bgm_flags[i] = port::L8(base, model + kBgmFlags + c * 3 + i);
  }
  return r;
}

void SetLocked(uint8_t* base, uint32_t model, uint32_t c, const Record& r) {
  if (InSection(c)) {
    Sec(c) = r;
    return;
  }
  for (uint32_t d = 0; d < 2; ++d) {
    port::S32(base, model + kHiScore + (c - 1) * 8 + d * 4, uint32_t(r.hiscore[d]));
    port::S32(base, model + kBest + (c - 1) * 8 + d * 4, uint32_t(r.best[d]));
    port::S8(base, model + kCleared + (c - 1) * 2 + d, r.cleared[d]);
  }
  for (uint32_t i = 0; i < 3; ++i) {
    port::S32(base, model + kBgm + c * 12 + i * 4, r.bgm[i]);
    port::S8(base, model + kBgmFlags + c * 3 + i, r.bgm_flags[i]);
  }
}

}  // namespace

Record Defaults() {
  Record r{};
  r.hiscore[0] = r.hiscore[1] = -1;
  r.best[0] = r.best[1] = 600000;
  return r;
}

bool Locate(Field f, uint32_t off, uint32_t* chapter, uint32_t* element) {
  const FieldInfo fi = Info(f);
  if (off < fi.first) return false;
  const uint32_t rel = off - fi.first;
  if (rel % fi.width != 0) return false;
  const uint32_t c = rel / fi.stride + fi.c0;
  const uint32_t e = (rel % fi.stride) / fi.width;
  if (!InSection(c)) return false;
  if (chapter) *chapter = c;
  if (element) *element = e;
  return true;
}

uint32_t Load32(uint8_t* base, uint32_t model, Field f, uint32_t off) {
  uint32_t c, e;
  if (!Locate(f, off, &c, &e)) return port::L32(base, model + off);
  std::lock_guard<std::mutex> lock(g_mu);
  Record r = SecOf(c);
  return Word(r, f, e);
}

void Store32(uint8_t* base, uint32_t model, Field f, uint32_t off, uint32_t v) {
  uint32_t c, e;
  if (!Locate(f, off, &c, &e)) return port::S32(base, model + off, v);
  std::lock_guard<std::mutex> lock(g_mu);
  Word(Sec(c), f, e) = v;
}

uint8_t Load8(uint8_t* base, uint32_t model, Field f, uint32_t off) {
  uint32_t c, e;
  if (!Locate(f, off, &c, &e)) return port::L8(base, model + off);
  std::lock_guard<std::mutex> lock(g_mu);
  Record r = SecOf(c);
  return Byte(r, f, e);
}

void Store8(uint8_t* base, uint32_t model, Field f, uint32_t off, uint8_t v) {
  uint32_t c, e;
  if (!Locate(f, off, &c, &e)) return port::S8(base, model + off, v);
  std::lock_guard<std::mutex> lock(g_mu);
  Byte(Sec(c), f, e) = v;
}

Record Get(uint8_t* base, uint32_t model, uint32_t c) {
  std::lock_guard<std::mutex> lock(g_mu);
  return GetLocked(base, model, c);
}

void Set(uint8_t* base, uint32_t model, uint32_t c, const Record& r) {
  std::lock_guard<std::mutex> lock(g_mu);
  SetLocked(base, model, c, r);
}

std::vector<uint8_t> EncodeEntries(const std::vector<Entry>& es) {
  std::vector<uint8_t> out(es.size() * kEntrySize, 0);
  uint8_t* p = out.data();
  for (const Entry& e : es) {
    std::memcpy(p, e.uuid.data(), 16);
    for (int d = 0; d < 2; ++d) Put32(p + 16 + d * 4, uint32_t(e.rec.hiscore[d]));
    for (int d = 0; d < 2; ++d) Put32(p + 24 + d * 4, uint32_t(e.rec.best[d]));
    for (int i = 0; i < 3; ++i) Put32(p + 32 + i * 4, e.rec.bgm[i]);
    for (int i = 0; i < 3; ++i) p[44 + i] = e.rec.bgm_flags[i];
    p[47] = e.rec.cleared[0];
    p[48] = e.rec.cleared[1];
    // 49..51: pad
    std::memcpy(p + 52, e.music.data(), 16);
    p += kEntrySize;
  }
  return out;
}

bool DecodeEntries(const std::vector<uint8_t>& data, std::vector<Entry>* out) {
  out->clear();
  if (data.size() % kEntrySize != 0) return false;
  for (size_t at = 0; at < data.size(); at += kEntrySize) {
    const uint8_t* p = data.data() + at;
    Entry e;
    std::memcpy(e.uuid.data(), p, 16);
    for (int d = 0; d < 2; ++d) e.rec.hiscore[d] = int32_t(Get32(p + 16 + d * 4));
    for (int d = 0; d < 2; ++d) e.rec.best[d] = int32_t(Get32(p + 24 + d * 4));
    for (int i = 0; i < 3; ++i) e.rec.bgm[i] = Get32(p + 32 + i * 4);
    for (int i = 0; i < 3; ++i) e.rec.bgm_flags[i] = p[44 + i];
    e.rec.cleared[0] = p[47];
    e.rec.cleared[1] = p[48];
    std::memcpy(e.music.data(), p + 52, 16);
    out->push_back(e);
  }
  return true;
}

void OnLoaded(bool area, uint8_t* base, uint32_t model, bool numbered) {
  std::lock_guard<std::mutex> lock(g_mu);
  g_sec.clear();
  g_music.clear();
  g_dormant.clear();
  g_taken.clear();
  g_chuu_seen.clear();
  g_legacy.clear();
  if (!area) return;
  // with OHMT, the stock records at the old numbers it names are held by UUID first (step 7)
  ids::Uuid old;
  if (numbered) {
    for (uint32_t c = kFirstMod; c <= kStock; ++c) {
      if (Official(c) || !savemeta::OldUuid(ids::Kind::Chapter, c, &old)) continue;
      Entry e;
      std::memcpy(e.uuid.data(), old.b, 16);
      e.rec = GetLocked(base, model, c);
      g_legacy.push_back(e);
    }
  }
  // the stock block's non-official chapters whose bytes were the numbering of the run that wrote the file start from
  // the reset values; their records come from CHUU (or start empty). Without OHMT: those that have a UUID this run.
  // With OHMT: those whose old number it names; one it doesn't name had no UUID then, so the game read its record at
  // its number and it stays (a CHUU entry for its UUID this run still lands there)
  std::array<uint8_t, 16> u;
  for (uint32_t c = kFirstMod; c <= kStock; ++c)
    if (!Official(c) && (numbered ? savemeta::OldUuid(ids::Kind::Chapter, c, &old) : UuidOf(c, &u)))
      SetLocked(base, model, c, Defaults());
}

void OnFinished(uint8_t* base, uint32_t model) {
  std::lock_guard<std::mutex> lock(g_mu);
  if (g_legacy.empty()) return;
  unsigned placed = 0, kept = 0, held = 0;
  for (const Entry& e : g_legacy) {
    bool seen = false;
    for (const auto& s : g_chuu_seen) seen = seen || s == e.uuid;
    if (seen) {
      ++held;  // CHUU holds the chapter: its entry is the truth
      continue;
    }
    uint32_t c = 0;
    if (NumberOf(e.uuid, &c) && c >= 1 && c <= kMax && !Official(c) && g_taken.insert(c).second) {
      SetLocked(base, model, c, e.rec);
      ++placed;
    } else {
      g_dormant.push_back(e);
      ++kept;
    }
  }
  g_legacy.clear();
  PORT_LOG("openhod: chapters: OHMT legacy: %u chapter record(s) placed, %u kept for chapters not installed, %u held "
           "by CHUU", placed, kept, held);
}

bool ReadChunk(const std::vector<uint8_t>& data, uint8_t* base, uint32_t model) {
  std::vector<Entry> es;
  if (!DecodeEntries(data, &es)) {
    PORT_LOG("openhod: chapters: CHUU is %zu bytes, not whole %u-byte entries", data.size(), kEntrySize);
    return false;
  }
  std::lock_guard<std::mutex> lock(g_mu);
  unsigned placed = 0;
  for (const Entry& e : es) {
    g_chuu_seen.push_back(e.uuid);
    uint32_t c = 0;
    if (NumberOf(e.uuid, &c) && c >= 1 && c <= kMax && !Official(c)) {
      if (!g_taken.insert(c).second) continue;  // the same chapter twice: the first entry is kept
      SetLocked(base, model, c, e.rec);
      g_music[c] = e.music;
      ++placed;
    } else {
      g_dormant.push_back(e);
    }
  }
  PORT_LOG("openhod: chapters: %u chapter records placed, %zu kept for chapters not installed", placed,
           g_dormant.size());
  return true;
}

std::vector<uint8_t> WriteChunk(uint8_t* base, uint32_t model) {
  std::lock_guard<std::mutex> lock(g_mu);
  // (this run's non-official chapters, by number)
  std::vector<std::pair<uint32_t, std::array<uint8_t, 16>>> installed;
  for (const ids::Entry& n : ids::Current()->NonOfficial()) {
    if (n.kind != ids::Kind::Chapter || n.number < 1 || n.number > kMax) continue;
    auto& [c, u] = installed.emplace_back();
    c = n.number;
    std::memcpy(u.data(), n.uuid.b, 16);
  }
  std::sort(installed.begin(), installed.end());
  std::vector<Entry> es;
  for (const auto& [c, u] : installed) {
    Entry e;
    e.uuid = u;
    e.rec = GetLocked(base, model, c);
    if (const auto m = g_music.find(c); m != g_music.end()) e.music = m->second;
    es.push_back(e);
  }
  const size_t live = es.size();
  for (const Entry& d : g_dormant) {
    bool dup = false;
    for (size_t i = 0; i < live && !dup; ++i) dup = es[i].uuid == d.uuid;
    if (!dup) es.push_back(d);
  }
  return EncodeEntries(es);
}

void MenuSnapshot() {
  std::lock_guard<std::mutex> lock(g_mu);
  g_menu_keys.clear();
  for (const auto& [c, r] : g_sec) g_menu_keys[c] = {r.bgm[0], r.bgm[1], r.bgm[2]};
  g_menu_taken = true;
}

bool MenuChanged() {
  std::lock_guard<std::mutex> lock(g_mu);
  if (!g_menu_taken) return false;
  // (the section only grows while the menu is open: a chapter it had no record of then had no keys)
  for (const auto& [c, r] : g_sec) {
    const auto it = g_menu_keys.find(c);
    for (uint32_t i = 0; i < 3; ++i)
      if ((it == g_menu_keys.end() ? 0u : it->second[i]) != r.bgm[i]) return true;
  }
  return false;
}

uint8_t MenuTrackByte(uint32_t chapter, uint32_t track) { return uint8_t(track | (chapter >> 8 & 0x3F) << 2); }
uint32_t MenuNumber(uint8_t* base, uint32_t row) { return port::L8(base, row) | uint32_t(port::L8(base, row + 1) >> 2) << 8; }
uint32_t MenuTrack(uint8_t* base, uint32_t row) { return port::L8(base, row + 1) & 3; }

size_t DormantCount() {
  std::lock_guard<std::mutex> lock(g_mu);
  return g_dormant.size();
}

uint32_t Highest() {
  uint32_t top = 0;
  for (const ids::Entry& n : ids::Current()->NonOfficial())
    if (n.kind == ids::Kind::Chapter && InSection(n.number)) top = std::max(top, n.number);
  std::lock_guard<std::mutex> lock(g_mu);
  return g_sec.empty() ? top : std::max(top, g_sec.rbegin()->first);
}

void ResetForTest() {
  std::lock_guard<std::mutex> lock(g_mu);
  g_sec.clear();
  g_music.clear();
  g_menu_keys.clear();
  g_dormant.clear();
  g_taken.clear();
  g_chuu_seen.clear();
  g_legacy.clear();
  g_menu_taken = false;
}

namespace {

bool Reader(const savefile::Chunk& c, uint8_t* base) { return ReadChunk(c.data, base, savefile::Model()); }
bool Writer(savefile::Chunk* out, uint8_t* base) {
  out->data = WriteChunk(base, savefile::Model());
  return true;
}
void Loaded(bool area, uint8_t* base) { OnLoaded(area, base, savefile::Model(), area && savemeta::Numbered()); }
void Finished(bool, uint8_t* base) { OnFinished(base, savefile::Model()); }

// CHUU, version 1, required: an older build would otherwise keep the stock block's numbers and drop the records.
const bool g_registered = [] {
  savefile::Register(savefile::Tag("CHUU"), 1, true, Reader, Writer, Loaded, Finished);
  return true;
}();

}  // namespace

}  // namespace hod::chapters

// sub_82224608(model): the game's reset of the save model (a new save). The game's code, then the chapters section
// and every other extension chunk's state back to empty.
extern "C" REX_FUNC(__imp__sub_82224608);
PORT_FUNC(sub_82224608) {
  const uint32_t model = ctx.r3.u32;
  __imp__sub_82224608(ctx, base);
  hod::chars::ForgetWideByte(model + hod::savemeta::kLastChapter);  // (the game's store of a new save's last chapter)
  hod::savefile::AfterReset(base, model);
}
