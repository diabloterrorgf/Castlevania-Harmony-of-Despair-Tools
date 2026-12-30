// openhod: boss rooms (bossroom.h; HoD Tools OPENHOD_MODDING_GAPS.md §4a / §4b).
#include "bossroom.h"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdarg>
#include <cstdio>
#include <cstring>
#include <mutex>
#include <string>
#include <unordered_map>
#include <vector>

#include "../levelevents/levelevents.h"
#include "../../widescreen_math.h"
#include "../levelrules/kindrows.h"
#include "../levelrules/levelrules.h"
#include "../levelrules/lr_mem.h"

#if defined(HOD_PORT_TEST)
#define BR_LOG_LINE(s) std::printf("log: %s\n", s)
#else
#include <rex/logging/log_category.h>
#define BR_LOG_LINE(s) REXLOG_INFO("openhod: {}", static_cast<const char*>(s))   // (bh_host.cpp logf)
#endif

namespace hod::bossroom {

using namespace ::hod::levelrules::mem;

namespace {

void Log(const char* f, ...) {
  char buf[512];
  va_list a;
  va_start(a, f);
  std::vsnprintf(buf, sizeof buf, f, a);
  va_end(a);
  BR_LOG_LINE(buf);
}
struct Once {  // (a line logged at most n times per process)
  std::atomic<int> n{0};
  bool operator()(int max = 1) { return ++n <= max; }
};

// the door classes (vtables, §4b): bossDoor, shutterV, shutterH
constexpr uint32_t kDoorVt[] = {0x821E5AB8, 0x821E74D0, 0x821E7F00};
constexpr uint32_t kPlayerList = 0x8291D968;      // (+0x14 the seats' handles; a player: +8 bit 2, feet +0x8D4 / +0x8D8)
constexpr int kSeats = 6;
constexpr uint32_t kIsLocal = 0x930;              // (a player's u32: 1 = this machine's: api model player.is_local)
// the camera (§4b): the renderer [0x8291D9B8] (+664 the zoom), the back buffer's size (ints), the stock clamp's min
constexpr uint32_t kCamera = 0x8291D9B8, kZoomAt = 664, kViewW = 0x8291CFB8, kViewH = 0x8291CFAC, kScrollMin = 0x82931AC0;
constexpr float kCellPx = 16.0f;
constexpr uint32_t kHp = 0x98, kHpMax = 0x9C;     // (an enemy's HP and max HP floats: api model enemy.hp / hp_max)

enum class End : uint8_t { kNone, kClear, kChest };
enum class State : uint8_t { kIdle, kFight, kDone };

constexpr int kRoomNumbers = 256;   // (a room is the map cell's high byte: the stage file's format)
// a fight whose bound enemies are all gone while a boss row's left without dying can't be won: after this many stage
// frames without a live bound enemy (about 5 s; a respawn at the placement comes first) the room opens again
constexpr int kGoneFrames = 300;
constexpr size_t kName = 24;   // (a placement's name: the record's text before its words; 23 characters kept)

struct Room {
  char stage[32];
  int32_t room;
  int8_t diff;   // (-1 both, 0 Normal, 1 Hard)
  End end;
  bool cam, bar;
  bool hold;     // (a hold row: in Survival the view is held to this room, bossroom.h)
  char label[64];   // (a text key or a literal text; "" none)
  bool label_lit;   // (the label was quoted: literal text)
  State state;
  double bar_full;  // (the bar's full HP: the bound enemies' max HP at the fight start, or more when the HP read higher)
  double bar_hp;    // (the live bound enemies' HP this frame)
  uint16_t cx0, cy0, cx1, cy1;   // (the room's cell rect, x1 / y1 exclusive; scanned at the fight start when cam)
  uint32_t rect_map;             // (the map header the rect was scanned from; 0 none)
  int gone;                      // (stage frames in a row of this fight with no live bound enemy)
};
struct Door {
  char stage[32];
  int32_t room;
  int32_t x, y;   // (the gimmick record's words as the make gets them: signed 16-bit)
  char name[kName];
  uint32_t obj, handle;   // (recorded at the make; 0 none)
  int8_t sent;            // (-1 nothing sent to this object, 0 off, 1 on)
};
struct Bind {
  char stage[32];
  int32_t room;
  int32_t px, py;   // (as the spawn gets them: RowX / RowY of the row's words)
  char name[17];
};
// a bound enemy of this stage run (its placement's key, the room it binds, its handle)
struct Bound {
  char stage[32];
  int32_t room;
  int32_t px, py;
  char name[17];
  uint32_t handle;
  bool boss;   // (a boss row: gone without dying is not beaten)
  bool died;   // (seen dying or defeated in this run)
};

// the rows of every installed chapter: as many after the parse as before any stage (BarNow's label pointer needs it),
// and which of them are a stage's
std::vector<Room> g_rooms;
std::vector<Door> g_doors;
std::vector<Bind> g_binds;
levelrules::kindrows::StageRows g_rooms_of, g_doors_of, g_binds_of;
// this stage run's bound enemies, and by their placement's spot (PlaceKey) which they are
std::vector<Bound> g_bound;
std::unordered_multimap<uint64_t, uint32_t> g_bound_at;
uint64_t PlaceKey(int32_t x, int32_t y) { return uint64_t(static_cast<uint32_t>(x)) << 32 | static_cast<uint32_t>(y); }
bool g_on;
bool g_any_cam;   // (a room row has the cam flag: set by the parse, read-only after it)
bool g_any_bar;   // (a room row has the bar flag: as g_any_cam)
bool g_any_hold;  // (there is a hold row: as g_any_cam)
// the camera lock's rect (cells x0 | y0 << 16 | x1 << 32 | y1 << 48; 0 none) and the map header it belongs to: set by
// StageTick, read by the scroll setter's port on the game's render thread without the lock
std::atomic<uint64_t> g_cam{0};
std::atomic<uint32_t> g_cam_map{0};
std::atomic<uint64_t> g_cam_stage{0};   // (the stage's px size as the stock clamp reads it: w | h << 32)
// the HP bar: (its room row's index + 1) | the fraction's float bits << 32; 0 none. Set by StageTick, read by the
// overlay layer on the UI thread (the row's label is the parse's: read-only after it)
std::atomic<uint64_t> g_bar{0};
std::mutex g_mu;   // (all of the above: the make, the spawn and the stage update run on the game's threads)
Once g_norect, g_notdoor, g_door_rec, g_bound_rec, g_send_fail, g_gone, g_noroom, g_survival, g_broken, g_held;

void Copy(char* d, size_t n, const char* s) { std::snprintf(d, n, "%s", s); }
void NameAt(uint8_t* b, uint32_t p, char* out, size_t n) {
  size_t i = 0;
  while (Ptr(p) && L8(b, p) == '+') p++;   // (a linked gimmick's '+' marks: the make skips them too)
  for (; Ptr(p) && i + 1 < n; i++) {
    const char c = static_cast<char>(L8(b, p + static_cast<uint32_t>(i)));
    if (!c) break;
    out[i] = c;
  }
  out[i] = 0;
}
bool NameIs(const char* row, const char* nm, size_t n) { return !std::strcmp(row, "*") || !std::strncmp(row, nm, n); }
bool OnDiff(int8_t d, int diff) { return d < 0 || d == diff; }

// ---- the kind file
// kinds 1
// room[:n|:h] <stage> <room> <end> <flags>   end clear | none | chest; flags cam,bar (comma list) or -
// door <stage> <room> <x> <y> <name>          a door placement of that room (bossDoor, shutterV, shutterH)
// bind <stage> <room> <x> <y> <name>          an extra bound enemy placement
// label <stage> <room> <text key or "text">   the HP bar's label
// hold[:n|:h] <stage> <room>                  in Survival the view is held to this room (feature survival-camera)
// No count is fixed. A row that can't be read, and a door, bind, label or hold row with no room row, is left out alone.
// (hold is a row, not a flag: a build that doesn't know it leaves out that row and keeps the room)
struct Label {
  int line;
  char stage[32];
  int32_t room;
  char text[64];
  bool lit;
};
struct Hold {
  int line;
  char stage[32];
  int32_t room;
  int8_t diff;   // (-1: the room's rows of both; else the row of that difficulty)
};
struct Parsed {   // (the rows as read: a door, bind, label or hold may come before its room)
  std::vector<Door> doors;
  std::vector<Bind> binds;
  std::vector<int> door_line, bind_line;
  std::vector<Label> labels;
  std::vector<Hold> holds;
};

void ClearRows() {
  g_rooms.clear(), g_doors.clear(), g_binds.clear();
  g_rooms_of.clear(), g_doors_of.clear(), g_binds_of.clear();
  g_bound.clear(), g_bound_at.clear();
  g_any_cam = g_any_bar = g_any_hold = false;
}

// one row's reason to be left out (null: taken, or a blank line)
const char* ParseRow(const std::string& ln, int line_no, Parsed& out) {
  if (ln.find_first_not_of(' ') == std::string::npos) return nullptr;
  char k[8] = {}, st[40] = {};
  unsigned room = 0;
  int n = 0;
  if (std::sscanf(ln.c_str(), "%7s %39s %u %n", k, st, &room, &n) != 3) return "not \"room|door|bind|label|hold <stage> <room> ...\"";
  if (std::strlen(st) > 31) return "a stage name is at most 31 characters";
  if (room >= kRoomNumbers) return "a room is 0-255 (the map cell's room byte)";
  int8_t diff = -1;
  if (char* c = std::strchr(k, ':')) {
    if (!std::strcmp(c, ":n")) diff = 0;
    else if (!std::strcmp(c, ":h")) diff = 1;
    else return "a row's difficulty is :n or :h";
    *c = 0;
    if (std::strcmp(k, "room") && std::strcmp(k, "hold")) return "only a room or hold row takes a difficulty";
  }
  const std::string rest = ln.substr(static_cast<size_t>(n));
  if (!std::strcmp(k, "room")) {
    char endw[16] = {}, flags[40] = {};
    int m = 0;
    if (std::sscanf(rest.c_str(), "%15s %39s %n", endw, flags, &m) != 2 || static_cast<size_t>(m) != rest.size())
      return "not \"room[:n|:h] <stage> <room> clear|none|chest <flags>\"";
    Room r{};
    Copy(r.stage, sizeof r.stage, st);
    r.room = static_cast<int32_t>(room);
    r.diff = diff;
    if (!std::strcmp(endw, "clear")) r.end = End::kClear;
    else if (!std::strcmp(endw, "none")) r.end = End::kNone;
    else if (!std::strcmp(endw, "chest")) r.end = End::kChest;
    else return "a room's end is clear, none or chest";
    if (std::strcmp(flags, "-")) {
      for (char* f = std::strtok(flags, ","); f; f = std::strtok(nullptr, ",")) {
        if (!std::strcmp(f, "cam")) r.cam = true;
        else if (!std::strcmp(f, "bar")) r.bar = true;
        else return "a room's flags are cam and bar (comma separated) or -";
      }
    }
    for (uint32_t i : g_rooms_of.Of(st))
      if (g_rooms[i].room == r.room && (g_rooms[i].diff < 0 || diff < 0 || g_rooms[i].diff == diff))
        return "a room has two rows for one difficulty: the first one counts";
    g_any_cam |= r.cam, g_any_bar |= r.bar;
    g_rooms_of.Add(st, g_rooms.size());
    g_rooms.push_back(r);
    return nullptr;
  }
  if (!std::strcmp(k, "door") || !std::strcmp(k, "bind")) {
    unsigned x = 0, y = 0;
    char nm[40] = {};
    int m = 0;
    if (std::sscanf(rest.c_str(), "%u %u %39s %n", &x, &y, nm, &m) != 3 || static_cast<size_t>(m) != rest.size())
      return "not \"door|bind <stage> <room> <x> <y> <name>\"";
    if (k[0] == 'd') {
      if (x > kRowGimmickMax || y > kRowGimmickMax) return "a door's x and y are 0-131071 (a placement's words)";
      if (std::strlen(nm) >= kName) return "a door's name is at most 23 characters";
      Door d{};
      Copy(d.stage, sizeof d.stage, st);
      d.room = static_cast<int32_t>(room);
      d.x = RowGimmick(x);
      d.y = RowGimmick(y);
      Copy(d.name, sizeof d.name, nm);
      d.sent = -1;
      out.doors.push_back(d), out.door_line.push_back(line_no);
    } else {
      if (x > kRowXMax || y > kRowYMax) return "x is 0-262143 and y 0-524287 (a placement's words)";
      if (std::strlen(nm) > 16) return "an enemy's name is at most 16 characters";
      Bind bd{};
      Copy(bd.stage, sizeof bd.stage, st);
      bd.room = static_cast<int32_t>(room);
      bd.px = RowX(x);
      bd.py = RowY(y);
      Copy(bd.name, sizeof bd.name, nm);
      out.binds.push_back(bd), out.bind_line.push_back(line_no);
    }
    return nullptr;
  }
  if (!std::strcmp(k, "label")) {
    std::string t = rest;
    while (!t.empty() && t.back() == ' ') t.pop_back();
    const bool lit = t.size() >= 2 && t.front() == '"' && t.back() == '"';
    if (lit) t = t.substr(1, t.size() - 2);
    else if (t.find(' ') != std::string::npos) return "a label is a text key (no spaces) or \"text\"";
    if (t.empty() || t.size() > 63) return "a label is 1-63 characters";
    Label l{};
    l.line = line_no;
    Copy(l.stage, sizeof l.stage, st);
    l.room = static_cast<int32_t>(room);
    Copy(l.text, sizeof l.text, t.c_str());
    l.lit = lit;
    out.labels.push_back(l);
    return nullptr;
  }
  if (!std::strcmp(k, "hold")) {
    if (rest.find_first_not_of(' ') != std::string::npos) return "not \"hold <stage> <room>\"";
    Hold o{};
    o.line = line_no;
    Copy(o.stage, sizeof o.stage, st);
    o.room = static_cast<int32_t>(room);
    o.diff = diff;
    out.holds.push_back(o);
    return nullptr;
  }
  return "a row is room, door, bind, label or hold";
}

bool Parse(const std::string& text, char* why, size_t whyn) {
  ClearRows();
  bool head = true;
  Parsed in;
  levelrules::kindrows::BadRows bad("boss_rooms", [](const char* line) { BR_LOG_LINE(line); });
  levelrules::kindrows::EachLine(text, [&](int line_no, const std::string& ln) {
    if (line_no == 1) return void(head = ln == "kinds 1");
    if (const char* w = head ? ParseRow(ln, line_no, in) : nullptr) bad.Add(line_no, w);
  });
  if (!head) return std::snprintf(why, whyn, "line 1: the file does not start with \"kinds 1\""), false;
  auto has_room = [&](const char* st, int32_t room) {
    for (uint32_t i : g_rooms_of.Of(st))
      if (g_rooms[i].room == room) return true;
    return false;
  };
  for (size_t i = 0; i < in.doors.size(); i++) {
    const Door& d = in.doors[i];
    if (!has_room(d.stage, d.room)) {
      bad.Add(in.door_line[i], "a door row with no (good) room row");
      continue;
    }
    g_doors_of.Add(d.stage, g_doors.size());
    g_doors.push_back(d);
  }
  for (size_t i = 0; i < in.binds.size(); i++) {
    const Bind& bd = in.binds[i];
    if (!has_room(bd.stage, bd.room)) {
      bad.Add(in.bind_line[i], "a bind row with no (good) room row");
      continue;
    }
    g_binds_of.Add(bd.stage, g_binds.size());
    g_binds.push_back(bd);
  }
  for (const Label& l : in.labels) {
    bool used = false;
    for (uint32_t i : g_rooms_of.Of(l.stage))
      if (g_rooms[i].room == l.room)
        Copy(g_rooms[i].label, sizeof g_rooms[i].label, l.text), g_rooms[i].label_lit = l.lit, used = true;
    if (!used) bad.Add(l.line, "a label row with no (good) room row");
  }
  for (const Hold& o : in.holds) {
    bool used = false;
    for (uint32_t i : g_rooms_of.Of(o.stage))
      if (g_rooms[i].room == o.room && (o.diff < 0 || g_rooms[i].diff == o.diff)) g_rooms[i].hold = used = true;
    if (!used) bad.Add(o.line, "a hold row with no (good) room row");
    g_any_hold |= used;
  }
  bad.Done();
  if (g_rooms.empty()) return std::snprintf(why, whyn, "the file has no room rows"), false;
  return true;
}

// a bound enemy is beaten (under g_mu): seen dying or defeated (kept for the run); gone without being seen so: beaten
// for a need or bind row, not for a boss row (the boss rules' RowBeaten)
bool Beaten(uint8_t* b, Bound& e) {
  const uint32_t o = EntityOf(b, e.handle);
  if (o && EnemyBeaten(b, o)) e.died = true;
  if (e.died) return true;
  if (o) return false;
  if (e.boss && g_gone(8))
    Log("boss-rooms: %s room %d: the boss %s (%d, %d) left without dying: not counted as beaten", e.stage, e.room, e.name,
        static_cast<int>(e.px), static_cast<int>(e.py));
  return !e.boss;
}

// the stage runs (the stage update's own test before its clear test: the stage object's flag 0x40, no end flag)
bool StageRuns(uint8_t* b) {
  const uint32_t s = L32(b, kStageList);
  const uint32_t f = Ptr(s) ? L32(b, s + 8) : 0;
  return (f & 0x40) && !(f & 0xEE00);
}

// an enemy's HP float (HP or max HP), 0 when not a finite positive number
double HpOf(uint8_t* b, uint32_t a) {
  const float v = LF(b, a);
  return std::isfinite(v) && v > 0 ? v : 0.0;
}
// a bound enemy's HP and max HP onto the bar's sums. Dracula's placement is the controller of his three forms (handles
// +0xF3B8..+0xF3C0): his update 8225DAE8 takes the damage off the form's HP, never off its own
void AddHp(uint8_t* b, uint32_t o, double& hp, double& hp_max) {
  constexpr uint32_t kDraculaVt = 0x821E1AE8, kForms = 0xF3B8;
  bool form = false;
  for (uint32_t i = 0; i < 3 && L32(b, o) == kDraculaVt; i++)
    if (const uint32_t f = EntityOf(b, L32(b, o + kForms + 4 * i)))
      hp += HpOf(b, f + kHp), hp_max += HpOf(b, f + kHpMax), form = true;
  if (!form) hp += HpOf(b, o + kHp), hp_max += HpOf(b, o + kHpMax);
}

// record (or renew) a bound enemy under g_mu
void BindLocked(const char* st, int32_t room, const char* nm, int32_t x, int32_t y, uint32_t handle, bool boss) {
  const auto at = g_bound_at.equal_range(PlaceKey(x, y));
  for (auto i = at.first; i != at.second; ++i) {
    Bound& e = g_bound[i->second];
    if (!std::strcmp(e.stage, st) && !std::strncmp(e.name, nm, 16)) {
      e.room = room, e.handle = handle, e.boss = boss, e.died = false;   // (a respawn: the new object counts)
      return;
    }
  }
  Bound e{};
  Copy(e.stage, sizeof e.stage, st);
  e.room = room, e.px = x, e.py = y;
  Copy(e.name, sizeof e.name, nm);
  e.handle = handle, e.boss = boss;
  g_bound_at.emplace(PlaceKey(x, y), static_cast<uint32_t>(g_bound.size()));
  g_bound.push_back(e);
}

int PlayerRooms(uint8_t* b, int rooms[kSeats], bool local[kSeats]) {
  int n = 0;
  const uint32_t list = L32(b, kPlayerList), handles = Ptr(list) ? L32(b, list + 0x14) : 0;
  for (uint32_t i = 0; Ptr(handles) && i < static_cast<uint32_t>(kSeats); i++) {
    const uint32_t p = EntityOf(b, L32(b, handles + 4 * i));
    if (!p || !(L32(b, p + 8) & 2)) continue;
    const int r = RoomAt(b, LF(b, p + 0x8D4), LF(b, p + 0x8D8));
    if (r >= 0) local[n] = L32(b, p + kIsLocal) == 1, rooms[n++] = r;
  }
  return n;
}

// the bounding box of a room's cells (x1 / y1 exclusive) in the running stage's map; false when it has none
bool RoomRect(uint8_t* b, int room, Room& r) {
  const uint32_t s = L32(b, kStageMgr);
  const uint32_t hdr = Ptr(s) ? L32(b, s + 0x10) : 0, cells = Ptr(s) ? L32(b, s + 0x14) : 0;
  if (!Ptr(hdr) || !Ptr(cells)) return false;
  const uint32_t w = L16(b, hdr + 4), h = L16(b, hdr + 6);
  uint32_t x0 = w, y0 = h, x1 = 0, y1 = 0;
  for (uint32_t y = 0; y < h; y++)
    for (uint32_t x = 0; x < w; x++)
      if (L8(b, cells + 2 * (y * w + x)) == room) {
        if (x < x0) x0 = x;
        if (y < y0) y0 = y;
        if (x + 1 > x1) x1 = x + 1;
        if (y + 1 > y1) y1 = y + 1;
      }
  if (x1 <= x0 || y1 <= y0) return false;
  r.cx0 = static_cast<uint16_t>(x0), r.cy0 = static_cast<uint16_t>(y0);
  r.cx1 = static_cast<uint16_t>(x1), r.cy1 = static_cast<uint16_t>(y1);
  r.rect_map = hdr;
  return true;
}

void CamOff() {
  g_cam.store(0, std::memory_order_release);
  g_bar.store(0, std::memory_order_release);
}

// the camera lock on a room's rect (cells), read from the map header `map`; w, h the stage's px size
void CamOn(const Room& r, uint32_t w, uint32_t h) {
  g_cam_map.store(r.rect_map, std::memory_order_release);
  g_cam_stage.store(uint64_t(w) | uint64_t(h) << 32, std::memory_order_release);
  g_cam.store(uint64_t(r.cx0) | uint64_t(r.cy0) << 16 | uint64_t(r.cx1) << 32 | uint64_t(r.cy1) << 48, std::memory_order_release);
}

// Survival: the room with a hold row in which a local player of this machine stands (the first that does) holds the view, fight or none.
// False: no such room (the camera is the game's). Nothing else of a boss room acts there
bool SurvivalHold(PPCContext& ctx, uint8_t* base, const char* st) {
  if (!g_any_hold) return false;
  uint32_t w = 0, h = 0;
  game::StageSize(ctx, base, w, h);
  int rooms[kSeats];
  bool local[kSeats] = {};
  const int nplayers = PlayerRooms(base, rooms, local), diff = Difficulty(base);
  const uint32_t s = L32(base, kStageMgr), hdr = Ptr(s) ? L32(base, s + 0x10) : 0;
  std::lock_guard<std::mutex> g(g_mu);
  for (int p = 0; p < nplayers; p++) {
    if (!local[p]) continue;
    for (uint32_t i : g_rooms_of.Of(st)) {
      Room& r = g_rooms[i];
      if (!r.hold || r.room != rooms[p] || !OnDiff(r.diff, diff)) continue;
      if ((!r.rect_map || r.rect_map != hdr) && !RoomRect(base, r.room, r)) return false;
      g_bar.store(0, std::memory_order_release);
      if (!g_cam.load(std::memory_order_acquire) && g_held(8))
        Log("boss-rooms: %s room %d: Survival: the view is held to it", st, r.room);
      CamOn(r, w, h);
      return true;
    }
  }
  return false;
}

}  // namespace

// =====================================================================================================================
double ClampAxis(double v, double lo, double hi, double smin, double stage, double view, double zoom) {
  const double a = lo * zoom, z = hi * zoom - view;
  double r = z < a ? (lo + hi) * 0.5 * zoom - view * 0.5 : v < a ? a : v > z ? z : v;
  const double smax = stage * zoom - view;   // (then the stock clamp's own test: min first, max only when min held)
  if (smax < smin) return harmony::widescreen::math::SmallStageScroll(smin, smax);
  if (r < smin) r = smin;
  else if (r > smax) r = smax;
  return r;
}

void ClampScroll(uint8_t* base, double& x, double& y) {
  const uint64_t c = g_cam.load(std::memory_order_acquire);
  if (!c) return;
  const uint32_t s = L32(base, kStageMgr);
  const uint32_t hdr = Ptr(s) ? L32(base, s + 0x10) : 0;
  if (!Ptr(hdr) || hdr != g_cam_map.load(std::memory_order_acquire)) return;   // (another stage since: as the game)
  const uint32_t cam = L32(base, kCamera);
  if (!Ptr(cam)) return;
  const double zoom = LF(base, cam + kZoomAt);
  if (!(zoom > 0) || zoom > 64) return;
  const uint64_t sz = g_cam_stage.load(std::memory_order_acquire);
  const double w = double(sz & 0xFFFFFFFF), h = double(sz >> 32);
  if (!(w > 0) || !(h > 0)) return;   // (no stage size read: as the game)
  const double vw = static_cast<int32_t>(L32(base, kViewW)), vh = static_cast<int32_t>(L32(base, kViewH));
  const double x0 = double(c & 0xFFFF) * kCellPx, y0 = double((c >> 16) & 0xFFFF) * kCellPx;
  const double x1 = double((c >> 32) & 0xFFFF) * kCellPx, y1 = double(c >> 48) * kCellPx;
  x = ClampAxis(x, x0, x1, LF(base, kScrollMin), w, vw, zoom);
  y = ClampAxis(y, y0, y1, LF(base, kScrollMin + 4), h, vh, zoom);   // (the stock clamp's y min: the second word)
}

void Boot() {
  static std::once_flag once;
  std::call_once(once, [] {
    if (!levelrules::FeatureNamed("boss-rooms")) return;
    std::string text;
    char why[200];
    const int r = levelrules::KindText("boss_rooms.txt", text);
    if (r == 0) return Log("kinds: boss_rooms off (no boss_rooms.txt)");
    if (r < 0) return Log("kinds: boss_rooms off (boss_rooms.txt can't be read)");
    std::lock_guard<std::mutex> g(g_mu);
    if (!Parse(text, why, sizeof why)) return Log("kinds: boss_rooms off (boss_rooms.txt %s)", why);
    Log("kinds: boss_rooms on (%zu rooms, %zu doors, %zu bind rows; in source)", g_rooms.size(), g_doors.size(),
        g_binds.size());
    g_on = true;
  });
}

bool On() { return g_on; }

void GimmickMade(uint8_t* base, uint32_t obj, uint32_t name, int32_t x, int32_t y) {
  if (!g_on || !Ptr(obj) || Survival(base)) return;
  char st[32], nm[kName];
  StageName(base, st, sizeof st);
  if (!st[0]) return;
  NameAt(base, name, nm, sizeof nm);
  const uint32_t vt = L32(base, obj);
  bool door_class = false;
  for (uint32_t v : kDoorVt) door_class |= v == vt;
  std::lock_guard<std::mutex> g(g_mu);
  for (uint32_t i : g_doors_of.Of(st)) {
    Door& d = g_doors[i];
    if (d.x != x || d.y != y || !NameIs(d.name, nm, kName)) continue;
    if (!door_class) {
      if (g_notdoor(8))
        Log("boss-rooms: %s room %d: the door row's placement %s (%d, %d) is not a bossDoor, shutterV or shutterH "
            "(vtable %08X): left alone", st, d.room, nm, static_cast<int>(x), static_cast<int>(y), static_cast<unsigned>(vt));
      continue;
    }
    d.obj = obj, d.handle = L32(base, obj + 4), d.sent = -1;
    if (g_door_rec(16))
      Log("boss-rooms: %s room %d: door %s (%d, %d) recorded (handle %08X)", st, d.room, nm, static_cast<int>(x),
          static_cast<int>(y), static_cast<unsigned>(d.handle));
  }
}

bool BindsEnemy(uint8_t* base, uint32_t name, int32_t x, int32_t y) {
  if (!g_on || !Ptr(name) || Survival(base)) return false;
  char st[32], nm[17] = {};
  StageName(base, st, sizeof st);
  if (!st[0]) return false;
  for (uint32_t i = 0; i < 16 && (nm[i] = static_cast<char>(L8(base, name + i))); i++) {
  }
  std::lock_guard<std::mutex> g(g_mu);
  for (uint32_t i : g_binds_of.Of(st)) {
    const Bind& bd = g_binds[i];
    if (bd.px == x && bd.py == y && NameIs(bd.name, nm, 16)) return true;
  }
  return false;
}

void EnemySpawned(uint8_t* base, uint32_t name, int32_t x, int32_t y, uint32_t handle) {
  if (!g_on || !handle) return;
  if (Survival(base)) {
    if (g_survival()) Log("boss-rooms: Survival: the rows do nothing");
    return;
  }
  const uint32_t obj = EntityOf(base, handle);
  if (!obj) return;
  char st[32], nm[17];
  StageName(base, st, sizeof st);
  if (!st[0]) return;
  {
    size_t i = 0;
    for (; Ptr(name) && i < 16; i++) {
      nm[i] = static_cast<char>(L8(base, name + static_cast<uint32_t>(i)));
      if (!nm[i]) break;
    }
    nm[i < 16 ? i : 16] = 0;
  }
  const int kind = levelrules::RowKindAt(base, name, x, y);   // (0 none, 1 need, 2 boss: before g_mu, its own lock)
  // the room of the spawn's own point (px: the spawn stores it at +80/+84); never the position floats +88/+92, which
  // are still unset at the spawn's end (the enemy's first update sets them)
  const int at = RoomAt(base, static_cast<float>(x), static_cast<float>(y));
  int bound_room = -1;
  {
    std::lock_guard<std::mutex> g(g_mu);
    for (uint32_t i : g_binds_of.Of(st)) {
      const Bind& bd = g_binds[i];
      if (bd.px != x || bd.py != y || !NameIs(bd.name, nm, 16)) continue;
      bound_room = bd.room;
      break;
    }
    if (bound_room < 0 && kind && at >= 0)
      for (uint32_t i : g_rooms_of.Of(st))
        if (g_rooms[i].room == at) bound_room = at;
    if (bound_room >= 0) BindLocked(st, bound_room, nm, x, y, handle, kind == 2);
  }
  if (bound_room >= 0 && g_bound_rec(16))
    Log("boss-rooms: %s room %d: enemy %s (%d, %d) bound (handle %08X%s)", st, bound_room, nm, static_cast<int>(x),
        static_cast<int>(y), static_cast<unsigned>(handle), kind == 2 ? ", a boss row" : "");
  if (bound_room < 0 && kind && g_noroom(4)) {
    if (at < 0)
      Log("boss-rooms: %s: enemy %s (%d, %d) is off the map at its spawn: bound to no room", st, nm, static_cast<int>(x),
          static_cast<int>(y));
    else
      Log("boss-rooms: %s: enemy %s (%d, %d) spawns in room %d, which has no room row: bound to no room", st, nm,
          static_cast<int>(x), static_cast<int>(y), at);
  }
}

void StageTick(PPCContext& ctx, uint8_t* base) {
  if (!g_on) return;
  char st[32];
  StageName(base, st, sizeof st);
  if (Survival(base) || !st[0]) {   // (no boss room here: nothing held but by a hold row, no bar)
    if (!st[0] || !SurvivalHold(ctx, base, st)) CamOff();
    return;
  }
  const int diff = Difficulty(base);
  uint32_t stage_w = 0, stage_h = 0;
  if (g_any_cam) game::StageSize(ctx, base, stage_w, stage_h);   // (the stock clamp's stage size: before the lock)
  int rooms[kSeats];
  bool local[kSeats] = {};
  const int nplayers = PlayerRooms(base, rooms, local);
  struct Change {
    int32_t room;
    bool done;
    End end;
  };
  std::vector<Change> changes;
  struct Send {
    uint32_t handle;
    bool on;
    uint32_t door;
  };
  std::vector<Send> sends;
  {
    std::lock_guard<std::mutex> g(g_mu);
    const std::vector<uint32_t>& here = g_rooms_of.Of(st);
    // each room's bound enemies, counted in one walk (a room has one row of this difficulty)
    struct Tally {
      bool open, bar;              // (a room row that is not done; it has the bar flag)
      int bound, beaten, alive;
      double hp, hp_max;           // (the live bound enemies' HP and max HP: the bar)
    };
    Tally tally[kRoomNumbers] = {};
    for (uint32_t i : here)
      if (const Room& r = g_rooms[i]; r.state != State::kDone && OnDiff(r.diff, diff))
        tally[r.room].open = true, tally[r.room].bar = r.bar;
    for (Bound& e : g_bound) {
      Tally& t = tally[e.room];
      if (!t.open || std::strcmp(e.stage, st)) continue;
      t.bound++;
      const bool down = Beaten(base, e);
      t.beaten += down;
      const uint32_t o = down ? 0 : EntityOf(base, e.handle);
      t.alive += o != 0;
      if (o && t.bar) AddHp(base, o, t.hp, t.hp_max);
    }
    for (uint32_t i : here) {
      Room& r = g_rooms[i];
      if (r.state == State::kDone || !OnDiff(r.diff, diff)) continue;
      const auto [open, has_bar, bound, beaten, alive, hp, hp_max] = tally[r.room];
      r.bar_hp = hp;
      if (r.state == State::kIdle) {
        bool in = false;
        for (int p = 0; p < nplayers && !in; p++) in = rooms[p] == r.room;
        // (a player in the room while a bound enemy lives; a room with none has nothing to fight: it stays idle)
        if (in && alive) {
          r.state = State::kFight;
          r.bar_full = std::max(hp_max, hp);
          r.gone = 0;
          changes.push_back({r.room, false, r.end});
          if (r.cam && !RoomRect(base, r.room, r) && g_norect(4))
            Log("boss-rooms: %s room %d: no cell of the room in the map: the camera is not held", st, r.room);
        } else if (bound && beaten == bound && StageRuns(base)) {
          // (every bound enemy beaten with no player in the room, from outside or through the door: no fight to come,
          //  so its end now. Not while the stage ends: its enemies are then freed, not beaten.
          //  B-fork-bossroom-idle-death)
          r.state = State::kDone;
          changes.push_back({r.room, true, r.end});
        }
      } else {   // (fight)
        r.bar_full = std::max(r.bar_full, hp);   // (a respawned or healed enemy: the bar stays at most full)
        if (beaten == bound) {   // (every bound enemy beaten)
          r.state = State::kDone;
          changes.push_back({r.room, true, r.end});
        } else if (alive) {
          r.gone = 0;
        } else if (++r.gone >= kGoneFrames) {
          // (a boss row's enemy left without dying: never beaten, so the fight could not end and the players stayed
          //  shut in. The room is idle again: doors open, no end, no done event; a respawn can start the fight again)
          r.state = State::kIdle;
          if (g_broken(8))
            Log("boss-rooms: %s room %d: no enemy of the fight is left and its boss was not beaten: the doors open", st, r.room);
        }
      }
    }
    // the doors: "off" while one of its rooms fights, else "on" (open before and after the fight). A placement two
    // rows list (a door between two boss rooms) is one door: shut while either room fights, one message
    bool fights[kRoomNumbers] = {};
    for (uint32_t i : here)
      if (const Room& r = g_rooms[i]; r.state == State::kFight && OnDiff(r.diff, diff)) fights[r.room] = true;
    const std::vector<uint32_t>& doors = g_doors_of.Of(st);
    std::unordered_map<uint32_t, bool> shut;   // (a live door's handle -> a room of one of its rows fights)
    for (uint32_t i : doors) {
      const Door& d = g_doors[i];
      if (d.handle && EntityOf(base, d.handle) == d.obj) shut[d.handle] |= fights[d.room];
    }
    for (uint32_t i : doors) {
      const Door& d = g_doors[i];
      if (!d.handle || EntityOf(base, d.handle) != d.obj) continue;
      const auto k = shut.find(d.handle);
      if (k == shut.end()) continue;   // (its first row decided for it)
      if (d.sent != (k->second ? 0 : 1)) sends.push_back({d.handle, !k->second, i});
      shut.erase(k);
    }
    // the camera: held to the room of this machine's (first) local player that stands in a fighting cam room
    uint64_t cam = 0;
    uint32_t cam_map = 0;
    for (int p = 0; p < nplayers && !cam; p++) {
      if (!local[p]) continue;
      for (uint32_t i : here) {
        const Room& r = g_rooms[i];
        if (r.state != State::kFight || !r.cam || !r.rect_map || r.room != rooms[p] || !OnDiff(r.diff, diff)) continue;
        cam = uint64_t(r.cx0) | uint64_t(r.cy0) << 16 | uint64_t(r.cx1) << 32 | uint64_t(r.cy1) << 48;
        cam_map = r.rect_map;
        break;
      }
    }
    if (cam) {
      g_cam_map.store(cam_map, std::memory_order_release);
      g_cam_stage.store(uint64_t(stage_w) | uint64_t(stage_h) << 32, std::memory_order_release);
    }
    g_cam.store(cam, std::memory_order_release);
    // the HP bar: as the camera, the (first) local player's fighting room with bar
    uint64_t bar = 0;
    for (int p = 0; p < nplayers && !bar; p++) {
      if (!local[p]) continue;
      for (uint32_t i : here) {
        const Room& r = g_rooms[i];
        if (r.state != State::kFight || !r.bar || r.room != rooms[p] || !OnDiff(r.diff, diff)) continue;
        const float f = BarFrac(r.bar_hp, r.bar_full);
        uint32_t bits;
        std::memcpy(&bits, &f, 4);
        bar = uint64_t(i + 1) | uint64_t(bits) << 32;
        break;
      }
    }
    g_bar.store(bar, std::memory_order_release);
  }
  // the game's calls and the events, outside the lock (the message post and the chest run the game's own code)
  for (const Send& m : sends) {
    const bool ok = game::SendOnOff(ctx, base, m.handle, m.on);
    std::lock_guard<std::mutex> g(g_mu);
    if (ok)
      for (uint32_t k : g_doors_of.Of(st))
        if (g_doors[k].handle == m.handle) g_doors[k].sent = m.on ? 1 : 0;
    if (!ok && g_send_fail(4))
      Log("boss-rooms: the %s message to door %s could not be sent (no message heap): retried next frame",
          m.on ? "open" : "shut", g_doors[m.door].name);
  }
  for (const Change& c : changes) {
    Log("boss-rooms: %s room %d: %s", st, static_cast<int>(c.room),
        c.done ? (c.end == End::kClear ? "the room's enemies are beaten: the doors open and the stage clears"
                  : c.end == End::kChest ? "the room's enemies are beaten: the doors open and the boss chest appears"
                                         : "the room's enemies are beaten: the doors open")
               : "a player came in: the doors shut, the fight starts");
    levelevents::BossRoom(c.room, c.done);
    if (!c.done) continue;
    if (c.end == End::kClear) levelevents::RequestClear();
    else if (c.end == End::kChest) game::BossChest(ctx, base);
  }
}

void StageLeave() { CamOff(); }   // (the stage is gone: the bar must not stay over the menus)

void StageEnter() {
  std::lock_guard<std::mutex> g(g_mu);
  for (Room& r : g_rooms) r.state = State::kIdle, r.rect_map = 0, r.gone = 0;
  CamOff();
  for (Door& d : g_doors) d.sent = -1;   // (the doors are this stage's new objects: sent again)
  g_bound.clear(), g_bound_at.clear();   // (the stage's enemies spawn after the enter, as the boss rules' rule bosses: recorded again)
}

bool AnyBar() { return g_on && g_any_bar; }

float BarFrac(double hp, double full) {
  if (!(full > 0) || !(hp > 0)) return 0.0f;
  return static_cast<float>(std::min(1.0, hp / full));
}

bool BarNow(Bar* out) {
  const uint64_t v = g_bar.load(std::memory_order_acquire);
  const uint32_t i = static_cast<uint32_t>(v & 0xFFFFFFFFu);
  if (!i || i > g_rooms.size()) return false;
  const uint32_t bits = static_cast<uint32_t>(v >> 32);
  std::memcpy(&out->frac, &bits, 4);
  out->label = g_rooms[i - 1].label;   // (the parse's: read-only after it)
  out->literal = g_rooms[i - 1].label_lit;
  return true;
}

float BarForTest() {
  Bar b{};
  return BarNow(&b) ? b.frac : -1.0f;
}

bool ParseForTest(const std::string& text, char* why, size_t whyn) {
  std::lock_guard<std::mutex> g(g_mu);
  g_on = Parse(text, why, whyn);
  return g_on;
}

void ResetForTest() {
  std::lock_guard<std::mutex> g(g_mu);
  g_on = false;
  ClearRows();
  CamOff();
}

bool CamRectForTest(int out[4]) {
  const uint64_t c = g_cam.load();
  for (int i = 0; i < 4; i++) out[i] = static_cast<int>((c >> (16 * i)) & 0xFFFF);
  return c != 0;
}

int RoomStateForTest(int n) {
  std::lock_guard<std::mutex> g(g_mu);
  return n >= 0 && n < static_cast<int>(g_rooms.size()) ? static_cast<int>(g_rooms[n].state) : -1;
}

}  // namespace hod::bossroom
