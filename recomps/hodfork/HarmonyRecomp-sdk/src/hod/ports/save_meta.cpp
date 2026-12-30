// openhod: the save's meta chunk OHMT (save_meta.h).
#include "save_meta.h"

#include <algorithm>
#include <atomic>
#include <cstring>
#include <mutex>
#include <unordered_map>

#include "../chars/current.h"
#include "../ids/registry.h"
#include "port_common.h"
#include "savefile.h"

#ifndef OPENHOD_VERSION
#define OPENHOD_VERSION "dev"
#endif

namespace hod::savemeta {

using port::Get16;
using port::Get32;
using port::Put16;
using port::Put32;

namespace {

std::mutex g_mu;
bool g_numbered = false;
Meta g_meta;  // the last load's chunk (numbers without duplicates)
std::unordered_map<uint64_t, ids::Uuid> g_by_number;  // (kind << 32 | number) -> UUID

uint64_t Key(ids::Kind k, uint32_t n) { return (uint64_t(static_cast<uint8_t>(k)) << 32) | n; }

void ForgetLocked() {
  g_numbered = false;
  g_meta = Meta{};
  g_by_number.clear();
}

void PutUuid(std::vector<uint8_t>* o, const ids::Uuid& u) { o->insert(o->end(), u.b, u.b + 16); }

bool OfficialCharacter(const ids::Uuid& u) {
  for (uint32_t n = 1; n <= 16; ++n)
    if (chars::IsOfficialId(n) && ids::OfficialUuid(ids::Kind::Character, n) == u) return true;
  return false;
}

}  // namespace

std::vector<uint8_t> Encode(const Meta& m) {
  const size_t stamp = std::min(m.stamp.size(), kMaxStamp);
  std::vector<uint8_t> o;
  o.reserve(2 + stamp + 32 + 8 + 4 + m.numbers.size() * kNumberBytes);
  uint8_t w[8];
  Put16(w, uint16_t(stamp));
  o.insert(o.end(), w, w + 2);
  o.insert(o.end(), m.stamp.begin(), m.stamp.begin() + stamp);
  PutUuid(&o, m.last_chapter);
  PutUuid(&o, m.selected_character);
  Put32(w, uint32_t(m.table_hash >> 32));
  Put32(w + 4, uint32_t(m.table_hash));
  o.insert(o.end(), w, w + 8);
  Put32(w, uint32_t(m.numbers.size()));
  o.insert(o.end(), w, w + 4);
  for (const Number& e : m.numbers) {
    o.push_back(static_cast<uint8_t>(e.kind));
    Put32(w, e.number);
    o.insert(o.end(), w, w + 4);
    PutUuid(&o, e.uuid);
  }
  return o;
}

bool Decode(const uint8_t* p, size_t n, Meta* out, std::string* why) {
  auto fail = [&](const char* w) {
    if (why) *why = w;
    return false;
  };
  *out = Meta{};
  if (n < 2) return fail("shorter than its stamp length");
  const size_t stamp = Get16(p);
  size_t at = 2;
  if (n - at < stamp) return fail("the stamp runs past the chunk");
  out->stamp.assign(reinterpret_cast<const char*>(p + at), stamp);
  at += stamp;
  if (n - at < 16 + 16 + 8 + 4) return fail("shorter than its fixed fields");
  std::memcpy(out->last_chapter.b, p + at, 16);
  std::memcpy(out->selected_character.b, p + at + 16, 16);
  at += 32;
  out->table_hash = (uint64_t(Get32(p + at)) << 32) | Get32(p + at + 4);
  at += 8;
  const uint32_t count = Get32(p + at);
  at += 4;
  if ((n - at) / kNumberBytes < count) return fail("the numbers count does not fit");
  if (n - at != size_t(count) * kNumberBytes) return fail("bytes after the last number");
  std::unordered_map<uint64_t, bool> seen;
  for (uint32_t i = 0; i < count; ++i, at += kNumberBytes) {
    if (p[at] >= ids::kKindCount) return fail("a number of an unknown kind");
    Number e;
    e.kind = static_cast<ids::Kind>(p[at]);
    e.number = Get32(p + at + 1);
    std::memcpy(e.uuid.b, p + at + 5, 16);
    if (!seen.emplace(Key(e.kind, e.number), true).second) continue;  // the same number twice: the first is kept
    out->numbers.push_back(e);
  }
  return true;
}

bool Numbered() {
  std::lock_guard<std::mutex> lock(g_mu);
  return g_numbered;
}

bool OldUuid(ids::Kind k, uint32_t old_number, ids::Uuid* out) {
  std::lock_guard<std::mutex> lock(g_mu);
  if (!g_numbered) return false;
  const auto it = g_by_number.find(Key(k, old_number));
  if (it == g_by_number.end()) return false;
  if (out) *out = it->second;
  return true;
}

std::vector<Number> Numbers() {
  std::lock_guard<std::mutex> lock(g_mu);
  return g_numbered ? g_meta.numbers : std::vector<Number>{};
}

Meta Last() {
  std::lock_guard<std::mutex> lock(g_mu);
  return g_meta;
}

bool Early(const std::vector<uint8_t>* data) {
  std::lock_guard<std::mutex> lock(g_mu);
  ForgetLocked();
  if (!data) return true;
  Meta m;
  std::string why;
  if (!Decode(data->data(), data->size(), &m, &why)) {
    PORT_LOG("openhod: save: OHMT is malformed (%s)", why.c_str());
    return false;
  }
  for (const Number& e : m.numbers) g_by_number.emplace(Key(e.kind, e.number), e.uuid);
  g_meta = std::move(m);
  g_numbered = true;
  PORT_LOG("openhod: save: OHMT: written by %s, %zu number(s)%s", g_meta.stamp.c_str(), g_meta.numbers.size(),
           g_meta.table_hash == ids::TableHash() ? " (the same numbering as this run)" : "");
  return true;
}

namespace {
std::atomic<CharacterUuidOf> g_char_uuid_of{nullptr};
std::atomic<CharacterIdOf> g_char_id_of{nullptr};
}  // namespace

void SetCharacterResolvers(CharacterUuidOf uuid_of, CharacterIdOf id_of) {
  g_char_uuid_of.store(uuid_of);
  g_char_id_of.store(id_of);
}

void Apply(uint8_t* base, uint32_t model) {
  Meta m;
  {
    std::lock_guard<std::mutex> lock(g_mu);
    if (!g_numbered) return;
    m = g_meta;
  }
  // a UUID that resolves this run goes in at this run's number; one that doesn't leaves the stock byte (the game
  // falls back from a chapter it doesn't have, sub_822244B0)
  uint32_t n = 0;
  if (!m.last_chapter.IsNil() && ids::IndexOf(ids::Kind::Chapter, m.last_chapter, &n))
    chars::KeepWideByte(base, model + kLastChapter, n, chars::Narrow::kChapter);  // (past 255: the byte 1, the number kept)
  if (!m.selected_character.IsNil()) {
    const CharacterIdOf id_of = g_char_id_of.load();
    const bool got = id_of ? id_of(m.selected_character, &n) : ids::IndexOf(ids::Kind::Character, m.selected_character, &n);
    if (got) chars::PutWideByte(base, model + kSelectedCharacter, n, chars::Narrow::kId);  // (a run id: kept wide)
  }
}

std::vector<uint8_t> Write(uint8_t* base, uint32_t model) {
  const std::shared_ptr<const ids::Table> t = ids::Current();
  const std::vector<ids::Entry> nonofficial = t->NonOfficial();
  Meta m;
  m.stamp = OPENHOD_VERSION;
  t->UuidOf(ids::Kind::Chapter, chars::GetWideByte(base, model + kLastChapter), &m.last_chapter);
  const uint32_t selected = chars::GetWideByte(base, model + kSelectedCharacter);
  if (const CharacterUuidOf uuid_of = g_char_uuid_of.load())
    uuid_of(selected, &m.selected_character);
  else
    t->UuidOf(ids::Kind::Character, selected, &m.selected_character);
  const bool mod_selected = !m.selected_character.IsNil() && !OfficialCharacter(m.selected_character);
  if (nonofficial.empty() && !mod_selected) return {};
  if (mod_selected) savefile::KeepAlone();  // (the stock block holds 1 for it)
  m.table_hash = t->Hash();
  m.numbers.reserve(nonofficial.size());
  for (const ids::Entry& e : nonofficial) m.numbers.push_back(Number{e.kind, e.number, e.uuid});
  return Encode(m);
}

namespace {

bool EarlyReader(const savefile::Chunk* c) { return Early(c ? &c->data : nullptr); }
// (a save came into the model: what was kept for the last chapter's byte belongs to the one before it)
void Loaded(bool, uint8_t*) { chars::ForgetWideByte(savefile::Model() + kLastChapter); }
bool Reader(const savefile::Chunk&, uint8_t* base) {
  Apply(base, savefile::Model());
  return true;
}
bool Writer(savefile::Chunk* out, uint8_t* base) {
  out->data = Write(base, savefile::Model());
  return !out->data.empty();
}

// Required: a build that doesn't know OHMT would read the stock block's non-official numbers in its own numbering.
const bool g_registered = [] {
  savefile::Register(savefile::Tag("OHMT"), kVersion, true, Reader, Writer, Loaded);
  savefile::RegisterEarly(savefile::Tag("OHMT"), EarlyReader);
  return true;
}();

}  // namespace

}  // namespace hod::savemeta
