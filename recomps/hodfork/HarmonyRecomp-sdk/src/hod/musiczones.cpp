// openhod: a level's music zones, in source (musiczones.h).
#include "musiczones.h"

#include <cmath>
#include <cstdio>
#include <cstring>
#include <mutex>

#include "levelrules/kindrows.h"
#include "levelrules/lr_mem.h"
#include "platform/platform.h"
#include "ports/port_common.h"

namespace hod::musiczones {

namespace {

using levelrules::mem::EntityOf;
using levelrules::mem::L32;
using levelrules::mem::L8;
using levelrules::mem::LF;
using levelrules::mem::Ptr;

std::mutex g_mu;
Table g_table;                    // (the file's zones; empty: off)
const Table* g_test = nullptr;    // (a test's table in its place)
std::atomic<bool> g_on{false};
std::atomic<uint32_t> g_switch_track{0xFFFFFFFFu};  // (the zone's track of the last zone switch; -1 none)

// the run (StageEnter resets it; all under g_mu)
struct Run {
  bool resolved = false;                     // the running stage's zones looked up
  std::string stage;                         // (the stage they are for)
  const std::vector<Zone>* zones = nullptr;  // nullptr: none here
  uint32_t obj[kSeats] = {};                 // each seat's player object at its last check
  int inside[kSeats] = {-1, -1, -1, -1, -1, -1};  // the zone it was in then (-1 none)
  int want = -1;                             // the zone whose cue is asked for and not yet taken (-1 none)
};
Run g_run;
int g_logs = 0;  // (switch log lines this process: at most 32)

const Table& T() { return g_test ? *g_test : g_table; }

void ResetRunLocked() { g_run = Run{}; }

bool StageOk(const std::string& s) {
  if (s.empty() || s.size() > kMaxName) return false;
  for (char c : s)
    if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_' || c == '-' ||
          c == '.'))
      return false;
  return true;
}
bool CueOk(const std::string& s) {
  if (s.empty() || s.size() > kMaxName) return false;
  for (char c : s)
    if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_')) return false;
  return true;
}
// a whole number 0..99999 with no sign (false: not one)
bool Num(const std::string& s, int32_t& out) {
  if (s.empty() || s.size() > 5) return false;
  out = 0;
  for (char c : s) {
    if (c < '0' || c > '9') return false;
    out = out * 10 + (c - '0');
  }
  return true;
}

}  // namespace

const std::vector<Zone>* Table::find(const char* stage) const {
  const auto i = stages.find(stage);
  return i == stages.end() ? nullptr : &i->second;
}

size_t Table::zones() const {
  size_t n = 0;
  for (const auto& s : stages) n += s.second.size();
  return n;
}

namespace {

// one line's reason to be left out (null: taken)
const char* ParseLine(const std::string& ln, Table& t) {
  std::string w[6];
  size_t k = 0, a = 0;
  for (;;) {
    const size_t sp = ln.find(' ', a);
    if (k == 6) return "not \"<stage> <x> <y> <w> <h> <cue>\"";
    w[k++] = ln.substr(a, sp == std::string::npos ? std::string::npos : sp - a);
    if (sp == std::string::npos) break;
    a = sp + 1;
  }
  if (k != 6) return "not \"<stage> <x> <y> <w> <h> <cue>\"";
  if (!StageOk(w[0])) return "a stage name of letters, digits, _ - . (1-31)";
  int32_t x, y, zw, zh;
  if (!Num(w[1], x) || !Num(w[2], y) || !Num(w[3], zw) || !Num(w[4], zh)) return "x, y, w and h are whole pixels";
  if (x >= kMaxPx || y >= kMaxPx || zw <= 0 || zh <= 0 || zw > kMaxPx - x || zh > kMaxPx - y)
    return "a zone outside the stage or with no size";
  if (!CueOk(w[5])) return "a cue name of letters, digits and _ (1-31)";
  t.stages[w[0]].push_back(Zone{x, y, x + zw, y + zh, w[5]});
  return nullptr;
}

}  // namespace

bool Parse(const std::string& text, Table& out, char* why, size_t why_n, void (*log)(const char*)) {
  out.stages.clear();
  int head = 0;   // (0 not seen, 1 right, -1 another file)
  int first = 1;
  levelrules::kindrows::BadRows bad("music_zones", log);
  levelrules::kindrows::EachLine(text, [&](int line, const std::string& ln) {
    if (ln.empty() || head < 0) return;
    if (!head) return first = line, void(head = ln == "musiczones 1" ? 1 : -1);
    if (const char* w = ParseLine(ln, out)) bad.Add(line, w);
  });
  bad.Done();
  if (head == 1) return true;
  std::snprintf(why, why_n, "line %d: the file does not start with \"musiczones 1\"", first);
  return false;
}

int ZoneAt(const std::vector<Zone>& zs, double l, double t, double r, double b) {
  for (size_t i = zs.size(); i-- > 0;) {
    const Zone& z = zs[i];
    if (r >= z.x0 && l < z.x1 && b >= z.y0 && t < z.y1) return static_cast<int>(i);
  }
  return -1;
}

uint32_t CueKey(const char* cue) {
  if (!cue || !*cue) return 0;  // (sub_825992C0: a null or empty name is 0, not the hash)
  uint32_t h = 0x811C9DC5u;     // (sub_825BFF28: FNV-1 32)
  for (const unsigned char* p = reinterpret_cast<const unsigned char*>(cue); *p; ++p) h = (h * 0x01000193u) ^ *p;
  return h;
}

int32_t TrackOf(uint8_t* b, uint32_t m, uint32_t key) {
  // sub_82599228 on M's std::map<key, index> at +24 (+28 its head node: +4 the root; a node +0 left, +8 right, +12
  // the key, +16 the index, +21 the nil byte): the lower bound of key, then the index when its key is key
  if (!m) return -1;
  const uint32_t head = L32(b, m + 28);
  uint32_t node = L32(b, head + 4), found = head;
  for (int guard = 0; !L8(b, node + 21) && guard < 64; guard++) {  // (a damaged tree: no endless walk)
    if (L32(b, node + 12) < key) {
      node = L32(b, node + 8);
    } else {
      found = node;
      node = L32(b, node + 0);
    }
  }
  if (found == head || key < L32(b, found + 12)) return -1;
  return static_cast<int32_t>(L32(b, found + 16));
}

void Boot() {
  std::lock_guard<std::mutex> lock(g_mu);
  g_table.stages.clear();
  g_on.store(false, std::memory_order_release);
  std::string text;
  const platform::FileRead read = platform::ReadWholeFile(platform::KindFile("music_zones.txt"), levelrules::kindrows::kMaxFileBytes, &text);
  if (read == platform::FileRead::kMissing) return;  // (no file: off, quiet)
  if (read != platform::FileRead::kOk) {
    PORT_LOG("openhod: kinds: music_zones off (music_zones.txt can't be read)");
    return;
  }
  char why[200];
  if (!Parse(text, g_table, why, sizeof why, [](const char* line) { PORT_LOG("openhod: %s", line); })) {
    PORT_LOG("openhod: kinds: music_zones off (music_zones.txt %s)", why);
    return;
  }
  g_on.store(g_table.zones() > 0, std::memory_order_release);
  PORT_LOG("openhod: kinds: music_zones on (%zu zones in %zu stages; in source)", g_table.zones(),
           g_table.stages.size());
}

bool On() { return g_on.load(std::memory_order_acquire); }

void StageEnter() {
  std::lock_guard<std::mutex> lock(g_mu);
  ResetRunLocked();
}

void StageLeave() {
  std::lock_guard<std::mutex> lock(g_mu);
  ResetRunLocked();
}

void StageTick(PPCContext& ctx, uint8_t* b) {
  if (!On() || !b) return;
  std::string cue;
  {
    std::lock_guard<std::mutex> lock(g_mu);
    char st[32];
    levelrules::mem::StageName(b, st, sizeof st);
    if (!st[0]) return;  // (no stage name yet: asked again next frame)
    if (!g_run.resolved || g_run.stage != st) {  // (a run's first frame with a name; or the stage changed under it)
      ResetRunLocked();
      g_run.resolved = true;
      g_run.stage = st;
      g_run.zones = T().find(st);
    }
    if (!g_run.zones) return;
    const std::vector<Zone>& zs = *g_run.zones;
    const uint32_t list = L32(b, kPlayerList), handles = Ptr(list) ? L32(b, list + 0x14) : 0;
    for (int s = 0; s < kSeats; s++) {
      const uint32_t p = Ptr(handles) ? EntityOf(b, L32(b, handles + 4 * s)) : 0;
      if (!p || !(L32(b, p + 8) & 2)) {  // (an empty seat, or not a player: one who comes later starts outside)
        g_run.obj[s] = 0, g_run.inside[s] = -1;
        continue;
      }
      if (g_run.obj[s] != p) g_run.obj[s] = p, g_run.inside[s] = -1;
      if (L32(b, p + 0x930) != 1) continue;  // (another machine's player: its own machine plays its music)
      // (the proxy's box_* sums, in float: the position plus each edge of the box)
      const float px = LF(b, p + 0x8D4), py = LF(b, p + 0x8D8);
      if (px == 0.0f && py == 0.0f) continue;  // (a new object's position, not set before its first update)
      const float l = px + LF(b, p + 0x980), t = py + LF(b, p + 0x984);
      const float r = px + LF(b, p + 0x988), bo = py + LF(b, p + 0x98C);
      if (!std::isfinite(l) || !std::isfinite(t) || !std::isfinite(r) || !std::isfinite(bo)) continue;
      const int at = ZoneAt(zs, l, t, r, bo);
      if (at != g_run.inside[s]) {
        g_run.inside[s] = at;
        if (at >= 0) g_run.want = at;  // (walked into a zone: its track; walking out keeps the music)
      }
    }
    if (g_run.want < 0) return;
    cue = zs[static_cast<size_t>(g_run.want)].cue;
  }
  // the ask, as hod.music answered it: 0 no such track, -1 not now, 1 taken (switching or already playing)
  int r = -1;
  int32_t track = -1;
  const uint32_t m = L32(b, kMusicManager);
  if (Ptr(m)) {
    const uint32_t key = CueKey(cue.c_str());
    track = key ? TrackOf(b, m, key) : -1;
    const uint32_t lo = L32(b, m + 12), hi = L32(b, m + 16);
    const bool entry = track >= 0 && Ptr(lo) && hi >= lo &&
                       static_cast<uint32_t>(track) < (hi - lo) / 4 && Ptr(L32(b, lo + 4 * static_cast<uint32_t>(track)));
    if (!entry) {
      r = 0;
    } else if (!CanSwitch(L32(b, m + 4), static_cast<int32_t>(L32(b, m + 76)))) {
      r = -1;
    } else if (static_cast<int32_t>(L32(b, m + 76)) == track) {
      r = 1;  // (playing it already: the game's own test, ahead of it)
    } else {
      g_switch_track.store(static_cast<uint32_t>(track), std::memory_order_release);
      const PPCContext saved = ctx;
      ctx.r3.s64 = kZoneSlot;
      ZoneSwitchBody(ctx, b);
      ctx = saved;
      r = 1;
      std::lock_guard<std::mutex> lock(g_mu);
      if (g_logs < 32 && ++g_logs)
        PORT_LOG("openhod: music_zones: %s: switched to %s (track %d)", g_run.stage.c_str(), cue.c_str(),
                 static_cast<int>(track));
    }
  }
  if (r == -1) return;
  std::lock_guard<std::mutex> lock(g_mu);
  if (r == 0 && g_logs < 32 && ++g_logs)
    PORT_LOG("openhod: music_zones: %s: no track named %s in the game: the zone does nothing", g_run.stage.c_str(),
             cue.c_str());
  if (g_run.want >= 0 && g_run.zones && (*g_run.zones)[static_cast<size_t>(g_run.want)].cue == cue) g_run.want = -1;
}

uint32_t SlotTrack(uint32_t slot, uint32_t stock) {
  return slot == static_cast<uint32_t>(kZoneSlot) ? g_switch_track.load(std::memory_order_acquire) : stock;
}

uint32_t SwitchTrack() { return g_switch_track.load(std::memory_order_acquire); }

void SetTableForTest(const Table* t) {
  std::lock_guard<std::mutex> lock(g_mu);
  g_test = t;
  g_on.store(t && t->zones() > 0, std::memory_order_release);
  g_switch_track.store(0xFFFFFFFFu, std::memory_order_release);
  g_logs = 0;
  ResetRunLocked();
}

void SetSwitchTrackForTest(uint32_t track) { g_switch_track.store(track, std::memory_order_release); }

}  // namespace hod::musiczones
