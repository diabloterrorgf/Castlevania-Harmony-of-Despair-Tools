// openhod: enemies spawned at run time, the core (spawn.h). No SDK or game headers.
#include "spawn.h"

#include <algorithm>
#include <bit>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <mutex>
#include <set>
#include <thread>
#include <unordered_map>

#include "../ids/uuid.h"

namespace hod::spawn {
namespace {

struct Core {
  std::mutex mu;
  Facts facts;
  std::unordered_map<std::string, Record> by_name;     // the run's records
  std::unordered_map<std::string, std::vector<std::string>> by_uuid;  // UUID text (lower case) -> names, in index order
  std::set<std::string> placed;                        // this stage's placed kinds
  std::vector<std::pair<int32_t, std::string>> mod_kinds;   // as given (names or UUID text)
  std::deque<Request> queue;
  uint32_t next_ticket = 1;
  std::unordered_map<uint32_t, Answer> answers;
  std::deque<uint32_t> answer_order;   // (oldest first: the first forgotten)
  Counts counts;
};

Core& C() {
  static Core* c = new Core();   // never destroyed: a game worker may still call in at exit
  return *c;
}

// A run-time call's net ids, for the glue's own call on its own thread only
struct NetId {
  std::mutex mu;
  bool active = false;     // BeginCall .. EndCall
  std::thread::id thread;
  bool override_first = false;
  uint16_t want = 0;       // the host's first id (a guest's SPN)
  bool have_first = false;
  uint16_t first = 0;
};
NetId& N() {
  static NetId* n = new NetId();
  return *n;
}

std::string (*g_module_of)(const std::string& name) = nullptr;
std::string ModuleOf(const std::string& name) { return g_module_of ? g_module_of(name) : name; }

std::string Lower(std::string s) {
  for (char& ch : s)
    if (ch >= 'A' && ch <= 'Z') ch = static_cast<char>(ch - 'A' + 'a');
  return s;
}

bool ValidName(const std::string& s) {
  if (s.empty() || s.size() > kNameMax) return false;
  for (const char ch : s)
    if (static_cast<unsigned char>(ch) <= 0x20 || static_cast<unsigned char>(ch) >= 0x7F) return false;
  return true;
}

void Remember(Core& c, uint32_t ticket, const Answer& a) {
  if (!c.answers.count(ticket)) {
    c.answer_order.push_back(ticket);
    while (c.answer_order.size() > static_cast<size_t>(kKeep)) {
      c.answers.erase(c.answer_order.front());
      c.answer_order.pop_front();
    }
  }
  c.answers[ticket] = a;
}

// (under c.mu) of the records of one enemy, this stage's (spawn.h Resolve)
const std::string& HereLocked(const Core& c, const std::vector<std::string>& names) {
  for (const std::string& n : names)
    if (c.placed.count(n)) return n;
  if (c.facts.package)
    for (const std::string& n : names)
      if (const auto rec = c.by_name.find(n); rec != c.by_name.end() && rec->second.package == c.facts.package) return n;
  return names.front();
}

// (under c.mu) the name of a kind text: a record name, or a UUID's record
bool ResolveLocked(Core& c, const std::string& kind, std::string* name, uint8_t uuid[16], bool* has_uuid, Why* why) {
  ids::Uuid u;
  if (kind.size() == 36 && ids::Parse(kind, &u)) {
    const auto it = c.by_uuid.find(Lower(kind));
    if (it == c.by_uuid.end()) {
      *why = Why::kNoRecord;   // (no record of the run has this UUID: not installed, or not an enemy)
      return false;
    }
    *name = HereLocked(c, it->second);
  } else if (ValidName(kind)) {
    *name = kind;
  } else {
    *why = Why::kBadKind;
    return false;
  }
  const auto rec = c.by_name.find(*name);
  *has_uuid = rec != c.by_name.end() && rec->second.has_uuid;
  if (*has_uuid) std::memcpy(uuid, rec->second.uuid, 16);
  else std::memset(uuid, 0, 16);
  return true;
}

bool DeclaredLocked(Core& c, const std::string& name) {
  if (c.placed.count(name)) return true;
  for (const auto& [chapter, text] : c.mod_kinds) {
    if (chapter >= 0 && chapter != c.facts.chapter) continue;
    if (text == name) return true;
    if (text.size() == 36) {
      const auto it = c.by_uuid.find(Lower(text));
      if (it != c.by_uuid.end() && std::find(it->second.begin(), it->second.end(), name) != it->second.end()) return true;
    }
  }
  return false;
}

}  // namespace

const char* WhyText(Why w) {
  switch (w) {
    case Why::kOk: return "ok";
    case Why::kNoStage: return "not in a stage";
    case Why::kOfficial: return "an official chapter (spawns are for mod chapters)";
    case Why::kNotHost: return "online: only the host spawns";
    case Why::kNoPeerSupport: return "online: a member's OpenHoD cannot spawn";
    case Why::kBadKind: return "not an enemy record name or UUID";
    case Why::kNotDeclared: return "not declared in this stage (placed here, or a spawn line)";
    case Why::kNoRecord: return "no enemy record";
    case Why::kBoss: return "a boss class";
    case Why::kOutside: return "outside the stage map";
    case Why::kQueueFull: return "too many spawns waiting";
    case Why::kListFull: return "the stage's enemy list is full";
    case Why::kFailed: return "the spawn made nothing";
    case Why::kStageEnded: return "the stage ended first";
  }
  return "?";
}

void SetFacts(const Facts& f) {
  std::lock_guard<std::mutex> lock(C().mu);
  C().facts = f;
}

Facts GetFacts() {
  std::lock_guard<std::mutex> lock(C().mu);
  return C().facts;
}

void SetRecords(std::vector<Record> recs) {
  Core& c = C();
  std::lock_guard<std::mutex> lock(c.mu);
  c.by_name.clear();
  c.by_uuid.clear();
  for (auto& r : recs) {
    if (r.name.empty() || c.by_name.count(r.name)) continue;   // (two records with one name: the first, index order)
    if (r.has_uuid) {
      ids::Uuid u;
      std::memcpy(u.b, r.uuid, 16);
      c.by_uuid[Lower(ids::Format(u))].push_back(r.name);
    }
    c.by_name.emplace(r.name, std::move(r));
  }
}

void AddPlaced(const char* name, size_t n) {
  size_t len = 0;
  while (len < n && name[len]) len++;
  std::string s(name, len);
  if (!ValidName(s)) return;
  std::lock_guard<std::mutex> lock(C().mu);
  C().placed.insert(std::move(s));
}

void SetModKinds(std::vector<std::pair<int32_t, std::string>> kinds) {
  std::lock_guard<std::mutex> lock(C().mu);
  C().mod_kinds = std::move(kinds);
}

void ResetStage() {
  Core& c = C();
  std::lock_guard<std::mutex> lock(c.mu);
  c.placed.clear();
  for (const Request& r : c.queue) {
    Answer a;
    a.state = State::kRefused;
    a.why = Why::kStageEnded;
    Remember(c, r.ticket, a);
  }
  c.queue.clear();
  c.counts = {};
}

bool Resolve(const std::string& kind, std::string* name, uint8_t uuid[16], bool* has_uuid, Why* why) {
  std::lock_guard<std::mutex> lock(C().mu);
  return ResolveLocked(C(), kind, name, uuid, has_uuid, why);
}

bool RecordOf(const std::string& name, Record* out) {
  Core& c = C();
  std::lock_guard<std::mutex> lock(c.mu);
  const auto it = c.by_name.find(name);
  if (it == c.by_name.end()) return false;
  if (out) *out = it->second;
  return true;
}

void SetModuleOf(std::string (*module_of)(const std::string& name)) { g_module_of = module_of; }

std::string BaseOf(const std::string& record) {
  const std::string name = ModuleOf(record);
  Core& c = C();
  std::lock_guard<std::mutex> lock(c.mu);
  const auto own = c.by_name.find(name);
  if (own != c.by_name.end() && own->second.official) return name;
  const size_t dot = name.rfind('.');
  if (dot != std::string::npos && dot > 0 && name.size() - dot >= 4 &&
      name.find_first_not_of("0123456789x", dot + 1) == std::string::npos && name[dot + 1] != 'x')
    return name.substr(0, dot);  // (a copy's name: clones.h CopyName; from package 100 on with an x)
  const std::string low = Lower(name);
  if (low.rfind("dll_", 0) == 0)
    for (const auto& [n, rec] : c.by_name)
      if (rec.official && n.size() == name.size() && Lower(n) == low) return n;
  return record;
}

bool IsBossName(const std::string& name) {
  // the exe bosses and Dracula's controller (clones.cpp kBossClasses), the DLC Astarte's record, Dracula's three
  // forms and the hidden boss (honeb and x1dr00 have their own net-id steps in the spawn), and Queen Medusa's DLC module (the
  // game's own "medusa" is the Medusa Head, no boss)
  static const char* const kBoss[] = {"fafni", "puppet", "last", "brau", "death", "asyu", "x1dr00", "x1dr01", "DRA3", "honeb"};
  const std::string base = name.substr(0, name.find('.'));   // (a clone "<class>.NNN" is its class's copy)
  for (const char* b : kBoss)
    if (base == b) return true;
  const std::string module = Lower(ModuleOf(name));
  return module.substr(0, module.find('.')) == "dll_fcmedusa";
}

AreaWrites AreaOf(const std::string& base, int32_t x, int32_t y, uint8_t facing, int32_t width) {
  const bool head = base == "medusa";
  if (!head && base != "DLL_FCmeduhead") return {};
  const int64_t least = std::min(x, 0), most = width > 0 ? std::max(x, width) : int64_t{x} + kFlight;   // (outside the stage: as asked for)
  const auto end = [&](bool right) { return right ? std::min(int64_t{x} + kFlight, most) : std::max(int64_t{x} - kFlight, width > 0 ? least : int64_t{x} - kFlight); };
  bool right = facing != 0;
  if (std::abs(end(right) - x) < kFlightLeast && std::abs(end(!right) - x) > std::abs(end(right) - x)) right = !right;
  const auto f = [](int64_t v) { return std::bit_cast<uint32_t>(static_cast<float>(v)); };
  const uint32_t left = f(right ? x : end(false)), to = f(right ? end(true) : x), high = f(y);
  // the Medusa Head's own fields (822C7648 fills them; her states 0: 822D9CB0, 1: 822D9C38, 2: 822D9A10, which sees the way she flies)
  if (head) return {{{62504, f(x)}, {62508, f(x)}, {62512, high}, {62516, high}}, {{62504, left}, {62508, to}}};
  // a DLC enemy's area on the game's side (82249AA0); its module gets it when it is set up (822524A8)
  return {{{62340, 1, 1}, {62344, left}, {62348, high}, {62352, to}, {62356, high}}, {}};
}

bool Declared(const std::string& name) {
  std::lock_guard<std::mutex> lock(C().mu);
  return DeclaredLocked(C(), name);
}

static bool Outside(const Facts& f, int32_t x, int32_t y) {
  return x < 0 || y < 0 || (f.w_px > 0 && x >= f.w_px) || (f.h_px > 0 && y >= f.h_px);
}

uint32_t Push(const std::string& kind, int32_t x, int32_t y, int facing, uint32_t param, Why* why) {
  Core& c = C();
  std::lock_guard<std::mutex> lock(c.mu);
  const Facts& f = c.facts;
  Why w = Why::kOk;
  Request r;
  if (!f.in_stage) w = Why::kNoStage;
  else if (!f.mod_chapter) w = Why::kOfficial;
  else if (f.online && !f.host) w = Why::kNotHost;
  else if (f.online && !f.peers_ok) w = Why::kNoPeerSupport;
  else if (!ResolveLocked(c, kind, &r.name, r.uuid, &r.has_uuid, &w)) {
  } else if (IsBossName(r.name)) w = Why::kBoss;
  else if (!c.by_name.count(r.name)) w = Why::kNoRecord;
  else if (!DeclaredLocked(c, r.name)) w = Why::kNotDeclared;
  else if (Outside(f, x, y)) w = Why::kOutside;
  if (w != Why::kOk) {
    if (why) *why = w;
    return 0;
  }
  r.ticket = c.next_ticket++;
  if (c.next_ticket > 0x7FFFFFFFu) c.next_ticket = 1;   // (WASM: a positive i32)
  r.x = x;
  r.y = y;
  r.facing = facing < 0 ? 0 : 1;
  r.param = param;
  Answer a;
  a.state = State::kPending;
  Remember(c, r.ticket, a);
  c.queue.push_back(std::move(r));
  if (why) *why = Why::kOk;
  return c.queue.back().ticket;
}

bool ChildRequest(const std::string& enemy, int32_t x, int32_t y, uint8_t facing, Request* out, Why* why) {
  Core& c = C();
  Request r;
  bool outside = false;
  {
    std::lock_guard<std::mutex> lock(c.mu);
    if (const auto rec = c.by_name.find(enemy); rec != c.by_name.end()) {
      r.name = enemy, r.has_uuid = rec->second.has_uuid;
      if (r.has_uuid) std::memcpy(r.uuid, rec->second.uuid, 16);
    } else if (!ResolveLocked(c, enemy, &r.name, r.uuid, &r.has_uuid, why)) {
      return false;
    }
    if (!c.by_name.count(r.name)) return *why = Why::kNoRecord, false;
    outside = Outside(c.facts, x, y);
  }
  if (IsBossName(r.name)) return *why = Why::kBoss, false;
  if (outside) return *why = Why::kOutside, false;
  r.x = x, r.y = y, r.facing = facing;
  *out = std::move(r), *why = Why::kOk;
  return true;
}

std::vector<Request> Take() {
  Core& c = C();
  std::lock_guard<std::mutex> lock(c.mu);
  std::vector<Request> out(std::make_move_iterator(c.queue.begin()), std::make_move_iterator(c.queue.end()));
  c.queue.clear();
  return out;
}

void Done(uint32_t ticket, uint32_t handle, uint32_t obj, uint16_t net_id) {
  Core& c = C();
  std::lock_guard<std::mutex> lock(c.mu);
  Answer a;
  a.state = State::kDone;
  a.handle = handle;
  a.obj = obj;
  a.net_id = net_id;
  if (ticket) Remember(c, ticket, a);
  c.counts.made++;
}

void Refuse(uint32_t ticket, Why why) {
  Core& c = C();
  std::lock_guard<std::mutex> lock(c.mu);
  Answer a;
  a.state = State::kRefused;
  a.why = why;
  if (ticket) Remember(c, ticket, a);
  c.counts.refused++;
}

Answer Query(uint32_t ticket) {
  Core& c = C();
  std::lock_guard<std::mutex> lock(c.mu);
  const auto it = c.answers.find(ticket);
  return it == c.answers.end() ? Answer{} : it->second;
}

Counts StageCounts() {
  std::lock_guard<std::mutex> lock(C().mu);
  return C().counts;
}

void CountApplied(bool id_fixed) {
  std::lock_guard<std::mutex> lock(C().mu);
  C().counts.applied++;
  if (id_fixed) C().counts.id_fixed++;
}

// ---- SPN
namespace {
void Put32(std::vector<uint8_t>& o, uint32_t v) {
  for (int s = 24; s >= 0; s -= 8) o.push_back(static_cast<uint8_t>(v >> s));
}
uint32_t Get32(const uint8_t* p) {
  return (uint32_t(p[0]) << 24) | (uint32_t(p[1]) << 16) | (uint32_t(p[2]) << 8) | p[3];
}
}  // namespace

std::vector<uint8_t> Encode(const Spn& s) {
  std::vector<uint8_t> o;
  o.reserve(kSpnBytes);
  o.push_back(kSpnVersion);
  Put32(o, s.seq);
  Put32(o, static_cast<uint32_t>(s.chapter));
  o.push_back(static_cast<uint8_t>(s.net_id >> 8));
  o.push_back(static_cast<uint8_t>(s.net_id));
  o.insert(o.end(), s.name, s.name + 16);
  o.insert(o.end(), s.uuid, s.uuid + 16);
  Put32(o, static_cast<uint32_t>(s.x));
  Put32(o, static_cast<uint32_t>(s.y));
  o.push_back(s.facing);
  Put32(o, s.param);
  Put32(o, s.run);
  Put32(o, static_cast<uint32_t>(s.parent) << 16 | s.entry);
  Put32(o, s.asker);
  Put32(o, s.number);
  return o;
}

Fit SpnFits(const Spn& s, int32_t chapter, int32_t here, uint32_t run_here) {
  if (chapter != here) return Fit::kOtherChapter;
  return s.run && run_here && s.run != run_here ? Fit::kOtherRun : Fit::kYes;
}

bool Decode(const uint8_t* d, size_t size, Spn* out) {
  if (!d || size != kSpnBytes || d[0] != kSpnVersion) return false;
  Spn s;
  size_t at = 1;
  s.seq = Get32(d + at), at += 4;
  s.chapter = static_cast<int32_t>(Get32(d + at)), at += 4;
  s.net_id = static_cast<uint16_t>((d[at] << 8) | d[at + 1]), at += 2;
  std::memcpy(s.name, d + at, 16), at += 16;
  std::memcpy(s.uuid, d + at, 16), at += 16;
  s.x = static_cast<int32_t>(Get32(d + at)), at += 4;
  s.y = static_cast<int32_t>(Get32(d + at)), at += 4;
  s.facing = d[at], at += 1;
  s.param = Get32(d + at), at += 4;
  s.run = Get32(d + at), at += 4;
  s.parent = static_cast<uint16_t>(Get32(d + at) >> 16), s.entry = static_cast<uint16_t>(Get32(d + at)), at += 4;
  s.asker = Get32(d + at), at += 4;
  s.number = Get32(d + at), at += 4;
  s.name[15] = 0;   // (a name is at most 15 letters)
  if (s.facing > 1) return false;
  *out = s;
  return true;
}

Why SpnAllowed(const Spn& s, const std::string& name, bool from_host, const Facts& f) {
  if (!from_host) return Why::kNotHost;
  if (!f.mod_chapter) return Why::kOfficial;
  if (name.empty() || s.net_id == 0xFFFF) return Why::kBadKind;   // (0xFFFF: no net id at all)
  if (IsBossName(name)) return Why::kBoss;
  return Outside(f, s.x, s.y) ? Why::kOutside : Why::kOk;
}

// ---- the net id
uint32_t NetIdFor(uint32_t counter) {
  NetId& n = N();
  std::lock_guard<std::mutex> lock(n.mu);
  if (!n.active || n.have_first || n.thread != std::this_thread::get_id()) return counter;
  const uint32_t id = n.override_first ? n.want : counter;   // (the counter is a word; +552 keeps its low half)
  n.have_first = true;
  n.first = static_cast<uint16_t>(id);
  return id;
}

void BeginCall(bool override_first, uint16_t first) {
  NetId& n = N();
  std::lock_guard<std::mutex> lock(n.mu);
  n.active = true;
  n.thread = std::this_thread::get_id();
  n.override_first = override_first;
  n.want = first;
  n.have_first = false;
  n.first = 0;
}

bool EndCall(uint16_t* first) {
  NetId& n = N();
  std::lock_guard<std::mutex> lock(n.mu);
  n.active = false;
  if (first) *first = n.first;
  return n.have_first;
}

bool HostsCopy() {
  NetId& n = N();
  std::lock_guard<std::mutex> lock(n.mu);
  return n.active && n.override_first && n.thread == std::this_thread::get_id();
}

bool RunTime() {
  NetId& n = N();
  std::lock_guard<std::mutex> lock(n.mu);
  return n.active && n.thread == std::this_thread::get_id();
}

}  // namespace hod::spawn
