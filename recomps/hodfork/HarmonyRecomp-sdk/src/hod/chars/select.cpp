// OpenHoD: Character Select by UUID (select.h).
#include "select.h"
#include "../guestaddr.h"
#include "modules.h"
#include "rowblocks.h"

#include <algorithm>
#include <cctype>
#include <cstdio>
#include <cstring>
#include <map>
#include <memory>
#include <set>

#include "../ids/json_min.h"
#include "../net/pick_answer.h"
#include "../texts.h"

namespace hod::chars::select {

namespace {

inline uint32_t L32(uint8_t* b, uint32_t a) {
  uint32_t v;
  std::memcpy(&v, ::hod::GuestAt(b, a), 4);
  return __builtin_bswap32(v);
}
inline void S32(uint8_t* b, uint32_t a, uint32_t v) {
  v = __builtin_bswap32(v);
  std::memcpy(::hod::GuestAt(b, a), &v, 4);
}

std::mutex g_mu;  // (the select runs on the game thread; the lock only keeps the map sound)
std::map<uint32_t, std::unique_ptr<Session>> g_sessions;
Sources g_src;
void (*g_log)(const char*) = nullptr;

template <typename... A>
void Logf(const char* f, A... a) {
  char buf[384];
  std::snprintf(buf, sizeof buf, f, a...);
  Log(buf);
}

std::string Lower(std::string s) {
  for (char& c : s) c = char(std::tolower(static_cast<unsigned char>(c)));
  return s;
}

}  // namespace

void SetSources(Sources s) { g_src = std::move(s); }
const Sources& Src() { return g_src; }
void SetLogSink(void (*fn)(const char*)) { g_log = fn; }
void Log(const char* text) {
  if (g_log) g_log(text);
}

// ---- the list ----

std::vector<size_t> Order(const std::vector<Candidate>& c, const std::vector<Uuid>& saved) {
  std::vector<size_t> out;
  std::vector<bool> used(c.size(), false);
  std::multimap<Uuid, size_t> at;  // (equal ones keep their order)
  if (!saved.empty())
    for (size_t i = 0; i < c.size(); ++i)
      if (!c[i].hidden) at.emplace(c[i].uuid, i);
  for (const Uuid& u : saved) {
    if (u.IsNil()) continue;
    const auto it = at.find(u);
    if (it == at.end()) continue;
    const auto first = at.lower_bound(u);
    used[first->second] = true;
    out.push_back(first->second);
    at.erase(first);
  }
  for (size_t i = 0; i < c.size(); ++i)
    if (!used[i] && !c[i].hidden && c[i].official) {
      used[i] = true;
      out.push_back(i);
    }
  std::vector<size_t> mods;
  for (size_t i = 0; i < c.size(); ++i)
    if (!used[i] && !c[i].hidden) mods.push_back(i);
  std::stable_sort(mods.begin(), mods.end(), [&](size_t a, size_t b) {
    const std::string na = Lower(c[a].name), nb = Lower(c[b].name);
    if (na != nb) return na < nb;
    return c[a].uuid < c[b].uuid;
  });
  out.insert(out.end(), mods.begin(), mods.end());
  return out;
}

bool ParseOrder(std::string_view text, std::vector<Uuid>* out, std::string* why) {
  out->clear();
  json::Value v;
  std::string err;
  if (!json::Parse(text, &v, &err)) {
    if (why) *why = "not JSON: " + err;
    return false;
  }
  if (!v.IsObject()) {
    if (why) *why = "not an object";
    return false;
  }
  const json::Value* ver = v.Get("version");
  if (!ver || ver->type != json::Value::Type::Number || ver->number != 1) {
    if (why) *why = "version is not 1";
    return false;
  }
  const json::Value* order = v.Get("order");
  if (!order) return true;
  if (!order->IsArray()) {
    if (why) *why = "order is not a list";
    return false;
  }
  std::set<Uuid> seen;
  for (const json::Value& e : order->items) {
    Uuid u;
    if (!e.IsString() || !ids::Parse(e.text, &u) || u.IsNil()) {
      if (why) *why += (why->empty() ? "" : "; ") + std::string("a bad entry skipped");
      continue;
    }
    if (!seen.insert(u).second) {
      if (why) *why += (why->empty() ? "" : "; ") + std::string("a repeated entry skipped");
      continue;
    }
    out->push_back(u);
  }
  return true;
}

// ---- menu art ----

std::string Uuid32(const Uuid& u) {
  static const char hex[] = "0123456789abcdef";
  std::string s;
  for (uint8_t x : u.b) {
    s += hex[x >> 4];
    s += hex[x & 15];
  }
  return s;
}

std::string OwnArtPath(std::string_view path, const Uuid& u, const ArtExists& exists) {
  static constexpr std::string_view kDir = "data/menu/", kExt = ".dds";
  const size_t at = path.rfind(kDir);
  if (at == std::string_view::npos || !exists) return {};
  const std::string_view tail = path.substr(at + kDir.size());
  // <name><NN>.dds: a name of letters and '_', two digits
  if (tail.size() < kExt.size() + 3 || tail.substr(tail.size() - kExt.size()) != kExt) return {};
  const std::string_view stem = tail.substr(0, tail.size() - kExt.size());
  if (!std::isdigit(static_cast<unsigned char>(stem[stem.size() - 1])) ||
      !std::isdigit(static_cast<unsigned char>(stem[stem.size() - 2])))
    return {};
  const std::string_view n = stem.substr(0, stem.size() - 2);
  if (n.empty()) return {};
  for (char ch : n)
    if (!(std::isalpha(static_cast<unsigned char>(ch)) || ch == '_')) return {};
  const std::string file = std::string(n) + std::string(kExt);
  for (const std::string& own : {"c" + modules::Tag(u) + "_" + file, Uuid32(u) + "/" + file})
    if (exists(u, own)) return std::string(path.substr(0, at)) + std::string(kDir) + "chara/" + own;
  return {};
}

// ---- residency ----

Span Resident(uint32_t count, uint32_t top) {
  if (count <= kStockRows) return {0, count};
  const uint32_t lo = top > kMargin ? top - kMargin : 0;
  uint32_t hi = top + kVisible + kMargin;
  if (hi > count) hi = count;
  return {lo, hi};
}

// ---- sessions ----

namespace {
std::mutex g_notice_mu;
LastNotice g_notice;
}  // namespace

void Notify(const std::string& text) {
  {
    std::lock_guard<std::mutex> lk(g_notice_mu);
    g_notice.seq++;
    g_notice.text = text;
  }
  if (g_src.notice) g_src.notice(text);
}

LastNotice Notice() {
  std::lock_guard<std::mutex> lk(g_notice_mu);
  return g_notice;
}

Session* Find(uint32_t obj) {
  std::lock_guard lock(g_mu);
  auto it = g_sessions.find(obj);
  return it == g_sessions.end() ? nullptr : it->second.get();
}

bool Cursor(uint8_t* base, Uuid* u) {
  std::lock_guard lock(g_mu);
  *u = Uuid{};
  if (g_sessions.empty()) return false;
  const Session& s = *g_sessions.rbegin()->second;
  uint32_t row;
  std::memcpy(&row, base + s.obj + kObjCursor, 4);
  row = __builtin_bswap32(row);
  if (row < s.rows.size()) *u = s.rows[row].uuid;
  return true;
}

Session& Make(uint32_t obj) {
  std::lock_guard lock(g_mu);
  auto& p = g_sessions[obj];
  p = std::make_unique<Session>();
  p->obj = obj;
  return *p;
}

void Drop(uint32_t obj) {
  std::lock_guard lock(g_mu);
  g_sessions.erase(obj);
}

void DropAll() {
  std::lock_guard lock(g_mu);
  g_sessions.clear();
}

namespace {
// The table's record at position p as a list candidate.
Candidate CandidateAt(uint8_t* base, uint32_t p) {
  Candidate k;
  k.table_id = RecordId(base, p);
  if (IsOfficialId(k.table_id)) {
    k.uuid = ids::OfficialUuid(ids::Kind::Character, k.table_id);
    k.official = true;
  } else if (!(g_src.uuid_of_run && g_src.uuid_of_run(k.table_id, &k.uuid))) {
    k.uuid = Uuid{};
    k.official = true;  // (a no-UUID record: listed with the official group, as stock lists it)
  }
  k.hidden = !k.uuid.IsNil() && g_src.hidden && g_src.hidden(k.uuid);
  if (!k.official && g_src.name) k.name = g_src.name(k.uuid);
  return k;
}

void ClearArt(Session* s) {
  const size_t count = s->rows.size();
  s->tex.assign(count, 0xFFFFFFFFu);
  s->face.assign(count, 0);
  s->model.assign(count, 0);
  s->own_path.assign(count, 0);
}
}  // namespace

void BuildList(uint8_t* base, uint32_t stock_count, Session* s) {
  std::vector<Candidate> c;  // (by table position)
  const uint32_t n = RecordCount(base);
  c.reserve(n);
  for (uint32_t p = 0; p < n; ++p) c.push_back(CandidateAt(base, p));
  const std::vector<size_t> order = Order(c, g_src.saved_order);
  s->rows.clear();
  bool identity = order.size() == stock_count;
  for (size_t r = 0; r < order.size(); ++r) {
    const Candidate& k = c[order[r]];
    s->rows.push_back({k.uuid, k.table_id, k.official});
    if (order[r] != r) identity = false;  // (identity: row r is the table's position r)
  }
  s->identity = identity;
  ClearArt(s);
}

uint32_t BuildTableList(uint8_t* base, uint32_t stock_count, Session* s) {
  s->rows.clear();
  const uint32_t n = RecordCount(base);
  for (uint32_t p = 0; p < n && p < stock_count; ++p) {
    const Candidate k = CandidateAt(base, p);
    if (k.hidden) break;
    s->rows.push_back({k.uuid, k.table_id, k.official});
  }
  s->identity = true;
  s->block = s->view = s->paths = 0;
  ClearArt(s);
  return uint32_t(s->rows.size());
}

// ---- the ports' accessors ----

uint32_t RowTable(uint8_t* base, uint32_t obj) {
  const Session* s = Find(obj);
  if (s && !s->identity && s->view) return s->view;
  return TableObject(base);
}

uint32_t ArtPath(uint8_t* base, uint32_t obj, uint32_t row, uint32_t kind) {
  const uint32_t t = RowTable(base, obj);
  if (!t) return 0;
  const uint32_t b = L32(base, t + kBegin), e = L32(base, t + kEnd);
  const int32_t n = int32_t(e - b) / int32_t(kRecBytes);  // (divw, as sub_8245CDD8)
  if (uint32_t(n) <= row) return 0;
  if (kind > 5) return 0;
  if (kind == 4) {
    const Session* s = Find(obj);
    if (s && s->paths && row < s->own_path.size() && s->own_path[row]) return s->paths + row * kPathBytes;
  }
  return b + row * kRecBytes + kRecSlotOffset[kind];
}

int32_t RowOfId(uint8_t* base, uint32_t obj, uint32_t id) {
  const Session* s = Find(obj);
  if (!s || s->identity) return PositionOf(base, id);  // (sub_8245C6E8 on the table)
  const uint32_t t = s->view;
  for (uint32_t r = 0; r < s->rows.size(); ++r)
    if (L32(base, L32(base, t + kBegin) + r * kRecBytes) == id && id != 0) return int32_t(r);
  return -1;
}

bool IsResident(uint8_t* base, uint32_t obj, uint32_t row) {
  const Session* s = Find(obj);
  if (!s) return true;
  return Resident(uint32_t(s->rows.size()), L32(base, obj + kObjTop)).Has(row);
}

namespace {
uint32_t Get(uint8_t* base, uint32_t obj, uint32_t row, std::vector<uint32_t> Session::*vec, uint32_t off) {
  const Session* s = Find(obj);
  if (s && row < (s->*vec).size()) return (s->*vec)[row];
  if (!s && row < kStockRows) return L32(base, obj + off + 4 * row);
  return off == kObjTex ? 0xFFFFFFFFu : 0;
}
void Set(uint8_t* base, uint32_t obj, uint32_t row, uint32_t v, std::vector<uint32_t> Session::*vec, uint32_t off) {
  Session* s = Find(obj);
  if (s && row < (s->*vec).size()) (s->*vec)[row] = v;
  if (row < kStockRows) S32(base, obj + off + 4 * row, v);  // (the object's own array, as stock)
}
}  // namespace

uint32_t Tex(uint8_t* base, uint32_t obj, uint32_t row) { return Get(base, obj, row, &Session::tex, kObjTex); }
uint32_t Face(uint8_t* base, uint32_t obj, uint32_t row) { return Get(base, obj, row, &Session::face, kObjFace); }
uint32_t Model(uint8_t* base, uint32_t obj, uint32_t row) { return Get(base, obj, row, &Session::model, kObjModel); }
void SetTex(uint8_t* base, uint32_t obj, uint32_t row, uint32_t v) { Set(base, obj, row, v, &Session::tex, kObjTex); }
void SetFace(uint8_t* base, uint32_t obj, uint32_t row, uint32_t v) {
  Set(base, obj, row, v, &Session::face, kObjFace);
}
void SetModel(uint8_t* base, uint32_t obj, uint32_t row, uint32_t v) {
  Set(base, obj, row, v, &Session::model, kObjModel);
}

uint32_t RowWord(uint8_t* base, uint32_t stock_addr, uint32_t field) {
  return L32(base, RowEA(base, stock_addr, field == 0x2478 ? kRowPlay : kRowCnt1));
}

uint32_t PositionOfRow(uint8_t* base, uint32_t obj, uint32_t row) {
  const Session* s = Find(obj);
  if (!s || s->identity) return row;
  const uint32_t id = L32(base, L32(base, s->view + kBegin) + row * kRecBytes);
  const int p = id ? PositionOf(base, id) : -1;
  if (p < 0) {
    Logf("chars: select: the picked row %u (id %u) has no record in the table", row, id);
    return row;
  }
  return uint32_t(p);
}

bool Pick(uint8_t* base, uint32_t obj) {
  const Session* s = Find(obj);
  const uint32_t row = L32(base, obj + kObjCursor);
  if (!s || s->identity || !s->view || row >= s->rows.size()) return true;
  const uint32_t id = L32(base, L32(base, s->view + kBegin) + row * kRecBytes);
  if (id && PositionOf(base, id) >= 0) return true;
  Logf("chars: select: the character of row %u (id %u, %s) can't be picked: it has no record in the table", row, id,
       Uuid32(s->rows[row].uuid).substr(0, 8).c_str());
  Notify(texts::Say(texts::Msg::kCharacterGone));
  return false;
}

bool Refused(uint8_t* base, uint32_t obj, uint32_t answer) {
  if (answer != net::pickanswer::kNoCharacter) return false;
  const Session* s = Find(obj);
  const uint32_t row = L32(base, obj + kObjCursor);
  std::string name;
  if (s && row < s->rows.size() && Src().name) name = Src().name(s->rows[row].uuid);
  Logf("chars: select: the host hasn't got the character of row %u (%s): back to the list", row,
       s && row < s->rows.size() ? Uuid32(s->rows[row].uuid).substr(0, 8).c_str() : "?");
  Notify(texts::Say(texts::Msg::kHostLacksPick, {name.empty() ? texts::Say(texts::Msg::kThisCharacter) : name}));
  return true;
}

}  // namespace hod::chars::select
