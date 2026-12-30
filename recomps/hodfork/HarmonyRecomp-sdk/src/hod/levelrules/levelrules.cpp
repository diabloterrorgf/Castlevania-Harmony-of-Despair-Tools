// openhod: a level's rules in the game's own code: the kind files, hidden warp mirrors and boss rules (levelrules.h;
// patrol paths: paths.cpp). The rules are the HoD proxy's (tools/hodproxy hiddenwarp.h, bossrules.h; the research in
// HoD Tools docs/research/GIMMICK_PARAMS.md, MULTI_BOSS.md, ANY_ENEMY_BOSS.md, ENEMY_GATES.md), now asked by the game's
// own functions at the instruction that decides (LEVEL_EDITOR_FORK_SOURCE.md §2c). What the proxy needed to work
// around from outside is gone: no boss slot or +467 written and put back for the clear or the intro, no return-address
// or thread check for the boss byte, no object records for the mirrors (a mirror keeps its tag in its own bytes).
#include "levelrules.h"

#include <atomic>
#include <cmath>
#include <cstdarg>
#include <cstdio>
#include <cstring>
#include <mutex>
#include <string>
#include <unordered_map>
#include <vector>

#include <rex/ppc/recompiled_code.h>

#include "../platform/platform.h"
#include "../spawn/spawn.h"
#include "kindrows.h"
#include "lr_mem.h"
#include "paths_internal.h"

#if defined(HOD_PORT_TEST)
#define LR_LOG_LINE(s) std::printf("log: %s\n", s)
#else
#include <rex/logging/log_category.h>
#define LR_LOG_LINE(s) REXLOG_INFO("openhod: {}", static_cast<const char*>(s))   // (bh_host.cpp logf)
#endif

REX_EXTERN(sub_82599F08);  // the music manager's switch to the boss slot (r3 0)

namespace hod::levelrules {

namespace official {  // (the official numbers: kOfficialChapterLast, from the tools' tables)
#include "../ids/official.inc"
}  // namespace official

using namespace mem;

namespace {

void Log(const char* f, ...) {
  char buf[512];
  va_list a;
  va_start(a, f);
  std::vsnprintf(buf, sizeof buf, f, a);
  va_end(a);
  LR_LOG_LINE(buf);
}
// a line logged at most n times per process
struct Once {
  std::atomic<int> n{0};
  bool operator()(int max = 1) { return ++n <= max; }
};

// HOD_FEATURES names this id (comma separated, spaces around ids ignored: hub.h named())
bool Named(const char* id) {
  const std::string features = platform::Env("HOD_FEATURES");
  if (features.empty() || features.size() >= 4096) return false;
  for (const char* p = features.c_str(); *p;) {
    const char* e = std::strchr(p, ',');
    std::string w(p, e ? static_cast<size_t>(e - p) : std::strlen(p));
    while (!w.empty() && (w.back() == ' ' || w.back() == '\t')) w.pop_back();
    while (!w.empty() && (w[0] == ' ' || w[0] == '\t')) w.erase(0, 1);
    if (w == id) return true;
    p = e ? e + 1 : p + std::strlen(p);
  }
  return false;
}

}  // namespace

// The kind file's text: 1 read, 0 no file, -1 unreadable (or no kind file by its size: kindrows.h)
int KindText(const char* file, std::string& out) {
  switch (platform::ReadWholeFile(platform::KindFile(file), kindrows::kMaxFileBytes, &out, platform::Share::kAnyone)) {
    case platform::FileRead::kOk: return 1;
    case platform::FileRead::kMissing: return 0;
    default: return -1;
  }
}
void LogLine(const char* line) { LR_LOG_LINE(line); }

// =====================================================================================================================
// Hidden warp mirrors (gimmick_tags.txt: "kinds 1" or "kinds 2", then "tag warpMirror <tag hex8> <draw 0|1>
// <prompt|touch|switched> <text hex8> <mod>"; identical rows from two mods are one row; of two different rows for one
// tag the first counts. A bad row is left out alone: kindrows.h)
namespace mirrors {
constexpr uint32_t kVtable = 0x821E7908;  // (warpMirror's)
struct Tag {
  uint32_t value;  // (word 3)
  bool draw, touch, switched;
  uint32_t text;  // (0: the game's own)
  char mod[65];
};
std::vector<Tag> g_tags;  // (fixed after the parse)
std::unordered_map<uint32_t, uint32_t> g_tag_of;  // (a tag's word 3 -> its row; fixed after the parse)
bool g_on;
// the running stage's tagged mirrors: the object -> its row in g_tags. The mirror's own byte kMirrorTagged says whether
// it is in here, so an untagged mirror costs one read
std::unordered_map<uint32_t, uint32_t> g_row_of;
std::mutex g_row_lock;
Once g_first, g_auto, g_text, g_switched_on;

const Tag* Find(uint32_t w3) {
  const auto i = g_tag_of.find(w3);
  return i == g_tag_of.end() ? nullptr : &g_tags[i->second];
}
// one row's reason to be left out (null: taken, or a blank line or one a row before it says too)
const char* ParseRow(const std::string& ln) {
  if (ln.find_first_not_of(' ') == std::string::npos) return nullptr;
  char a[16], g[32], act[16], mod[80];
  unsigned tag = 0, text_id = 0;
  int draw = -1, n = 0;
  if (std::sscanf(ln.c_str(), "%15s %31s %8x %d %15s %8x %79s %n", a, g, &tag, &draw, act, &text_id, mod, &n) != 7 ||
      std::strcmp(a, "tag") || static_cast<size_t>(n) != ln.size())
    return "not \"tag <gimmick> <tag> <draw> <activation> <text> <mod>\"";
  if (std::strcmp(g, "warpMirror")) return "an unknown gimmick (v1: warpMirror)";
  bool printable = true;
  for (int k = 0; k < 4; k++) printable = printable && ((tag >> (8 * k)) & 0xFF) >= 0x20 && ((tag >> (8 * k)) & 0xFF) <= 0x7E;
  if (!tag || !printable) return "a tag is 4 printable characters";
  if (draw != 0 && draw != 1) return "draw is 0 or 1";
  const bool touch = !std::strcmp(act, "touch"), switched = !std::strcmp(act, "switched");
  if (!touch && !switched && std::strcmp(act, "prompt")) return "activation is prompt, touch or switched";
  Tag t{tag, draw == 1, touch, switched, text_id, {}};
  std::snprintf(t.mod, sizeof t.mod, "%s", mod);
  if (const Tag* o = Find(tag))
    return o->draw != t.draw || o->touch != t.touch || o->switched != t.switched || o->text != t.text
               ? "a row before it says something else for the same tag"
               : nullptr;
  g_tag_of[tag] = static_cast<uint32_t>(g_tags.size());
  g_tags.push_back(t);
  return nullptr;
}
bool Parse(const std::string& text, char* why, size_t whyn) {
  g_tags.clear(), g_tag_of.clear();
  bool head = true;
  kindrows::BadRows bad("gimmick_tags", &LogLine);
  kindrows::EachLine(text, [&](int line_no, const std::string& ln) {
    if (line_no == 1) return void(head = ln == "kinds 1" || ln == "kinds 2");
    if (const char* w = head ? ParseRow(ln) : nullptr) bad.Add(line_no, w);
  });
  bad.Done();
  if (!head) return std::snprintf(why, whyn, "line 1: the file does not start with \"kinds 1\" or \"kinds 2\""), false;
  if (g_tags.empty()) return std::snprintf(why, whyn, "the file has no tag rows"), false;
  return true;
}
void Boot() {
  if (!Named("gimmick-tags")) return;
  std::string text;
  char why[200];
  const int r = KindText("gimmick_tags.txt", text);
  if (r == 0) return Log("kinds: gimmick_tags off (no gimmick_tags.txt)");
  if (r < 0) return Log("kinds: gimmick_tags off (gimmick_tags.txt can't be read)");
  if (!Parse(text, why, sizeof why)) return Log("kinds: gimmick_tags off (gimmick_tags.txt %s)", why);
  std::string mods;
  for (const Tag& t : g_tags) {
    if (mods.size() > 200) break;
    if (mods.find(t.mod) == std::string::npos) mods += (mods.empty() ? "" : ", ") + std::string(t.mod);
  }
  if (mods.size() > 200) mods = mods.substr(0, 197) + "...";
  Log("kinds: gimmick_tags on (%zu tags from %s; in source)", g_tags.size(), mods.c_str());
  g_on = true;
}
// the mirror's tag row (null: untagged, or not a warpMirror)
const Tag* TagOf(uint8_t* b, uint32_t o) {
  if (!g_on || !Ptr(o) || L32(b, o) != kVtable) return nullptr;
  if (L8(b, o + kMirrorTagged) != 1) return nullptr;
  std::lock_guard<std::mutex> l(g_row_lock);
  const auto i = g_row_of.find(o);
  return i == g_row_of.end() ? nullptr : &g_tags[i->second];
}
// the warpMirror whose handle (+4) is the sender word w (0: none)
uint32_t OfSender(uint8_t* b, uint32_t w) {
  const uint32_t o = EntityOf(b, w);
  return Ptr(o) && L32(b, o) == kVtable && L32(b, o + 4) == w ? o : 0;
}
#if defined(HOD_PORT_TEST)
size_t RowsForTest() { return g_tags.size(); }
#endif
}  // namespace mirrors

bool MirrorsOn() { return mirrors::g_on; }

void MirrorSetup(uint8_t* base, uint32_t mirror, uint32_t word3) {
  // (both bytes every time while gimmick_tags is on: they are the object's padding, which neither its constructor nor
  //  the heap clears; TagOf reads them only while it is on. A switched mirror starts off; any other mirror counts as on)
  if (!mirrors::g_on) return;  // (off: the game's own function, not a byte more)
  const mirrors::Tag* t = mirrors::Find(word3);
  {
    std::lock_guard<std::mutex> l(mirrors::g_row_lock);
    if (t) mirrors::g_row_of[mirror] = static_cast<uint32_t>(t - mirrors::g_tags.data());
    else mirrors::g_row_of.erase(mirror);
  }
  S8(base, mirror + kMirrorTagged, t ? 1 : 0);
  S8(base, mirror + kMirrorOn, t && t->switched ? 0 : 1);
  if (t && mirrors::g_first()) Log("gimmick-tags: a tagged warp mirror was set up");
}

bool MirrorHidden(uint8_t* base, uint32_t mirror) {
  const mirrors::Tag* t = mirrors::TagOf(base, mirror);
  return t && (!t->draw || (t->switched && !L8(base, mirror + kMirrorOn)));
}

bool MirrorPrompt(uint8_t* base, uint32_t sender_word) {
  if (!mirrors::g_on) return false;
  const uint32_t o = mirrors::OfSender(base, sender_word);
  const mirrors::Tag* t = o ? mirrors::TagOf(base, o) : nullptr;
  if (!t) return false;
  if (t->switched && !L8(base, o + kMirrorOn)) return true;  // (a switched mirror still off: no prompt)
  if (!t->touch) return false;
  // a touch mirror: its own first end (+0x1A4 = 0) while idle (+0xE4 = 2) starts the warp as RT on the prompt does
  // (message 521 sets +0x1A8); never a prompt (its second end shows nothing)
  if (L32(base, o + 0x1A4) == 0 && L32(base, o + 0xE4) == 2) {
    S8(base, o + 0x1A8, 1);
    if (mirrors::g_auto()) Log("gimmick-tags: a touch warp mirror started a warp");
  }
  return true;
}

uint32_t MirrorText(uint8_t* base, uint32_t sender_word, uint32_t stock_text) {
  if (!mirrors::g_on) return stock_text;
  const uint32_t o = mirrors::OfSender(base, sender_word);
  const mirrors::Tag* t = o ? mirrors::TagOf(base, o) : nullptr;
  if (!t || !t->text) return stock_text;
  if (mirrors::g_text()) Log("gimmick-tags: a tagged mirror's prompt reads text %08X", static_cast<unsigned>(t->text));
  return t->text;
}

bool MirrorMessage(uint8_t* base, uint32_t mirror, uint32_t message) {
  const mirrors::Tag* t = Ptr(message) ? mirrors::TagOf(base, mirror) : nullptr;
  if (!t || !t->switched) return false;
  const uint32_t id = L32(base, message + 4) & 0x7FFFFFFF;
  if (id == 522) {
    const bool on = L8(base, message + 20) != 0;
    S8(base, mirror + kMirrorOn, on ? 1 : 0);
    if (on && mirrors::g_switched_on()) Log("gimmick-tags: a switched warp mirror was turned on");
    return false;
  }
  return id == 521 && !L8(base, mirror + kMirrorOn);  // (off: no warp)
}

// =====================================================================================================================
// Boss rules (boss_rules.txt; bossrules.h's top comment has the format and the rules)
namespace boss {
constexpr uint32_t kEnemyMgr = 0x8291D8F4;
constexpr uint32_t kDying = 466, kBeaten = 467, kBossByte = 236, kFrozen = 544;
constexpr uint32_t kStandinVt = 0x821E1960;  // (a DLC enemy's exe object: its module owns +236)
constexpr uint32_t kMusicMgr = 0x8291D9D0, kPlayerList = 0x8291D968;   // (the stage manager: lr_mem.h kStageMgr)
constexpr uint32_t kSwitchVtable = 0x821E6118, kGateMagic = 0x4547;  // (enemySwitch's; word 1's high half "EG")
constexpr uint32_t kMaxGate = 0xFFFF;  // (a group's id: word 1's low half)
// the 9 exe boss classes, which start their own boss music (bossrules.h)
const uint32_t kBossClassVt[] = {0x821E2658, 0x821E2748, 0x821E2C68, 0x821E1F38, 0x821E29E0,
                                 0x821E1AE8, 0x821E22E0, 0x821E2478, 0x821E1CD8};
struct Row {
  bool need, tag, boss;
  bool pan;              // (a tag / boss row: the intro pans to it; a bossnopan row: not)
  bool died, gone_said;  // (seen dying or defeated in this run; its "left without dying" logged)
  int8_t diff;           // (-1 both, 0 Normal, 1 Hard)
  char stage[32];
  int32_t px, py;  // (what the spawn gets: x >> 1, y's low 14 bits sign-extended)
  char name[17];
  uint32_t handle, gen;
  uint16_t gate;
  bool down, woke, held;
  uint32_t died_at;              // (when it was seen beaten, in this run's order: the last boss's handle is the event's)
  std::vector<uint32_t> others;  // (other enemies this run spawned at the row's point that are not beaten yet)
};
std::vector<Row> g_rows;        // (every installed chapter's; as many after the parse as before any stage)
kindrows::StageRows g_of;       // (a stage's rows)
bool g_on;
std::mutex g_lock;  // (the rows' run state: the spawn, the stage update and the HUD run on the game's threads)
uint32_t g_gen = 1, g_run = 1, g_died = 0;
char g_stage[32];
Once g_rec, g_clear, g_tag, g_p2, g_p2_skip, g_gone, g_music_log, g_music_wait, g_held, g_woke, g_sw_log, g_open,
    g_nogate, g_survival, g_nopan;

int32_t SpawnX(uint32_t x) { return RowX(x); }
int32_t SpawnY(uint32_t y) { return RowY(y); }
// one row's reason to be left out (null: taken, or a blank line)
const char* ParseRow(const std::string& ln) {
  if (ln.find_first_not_of(' ') == std::string::npos) return nullptr;
  char k[16], st[40], nm[24];
  unsigned x = 0, y = 0, gid = 0;
  int n = 0;
  const bool gate = !std::strncmp(ln.c_str(), "gate", 4);
  if (gate ? std::sscanf(ln.c_str(), "%15s %39s %u %u %23s %u %n", k, st, &x, &y, nm, &gid, &n) != 6
           : std::sscanf(ln.c_str(), "%15s %39s %u %u %23s %n", k, st, &x, &y, nm, &n) != 5)
    return "not \"tag|need|boss|bossnopan[:n|:h] <stage> <x> <y> <name>\" or \"gate[:n|:h] <stage> <x> <y> <name> <id>\"";
  if (static_cast<size_t>(n) != ln.size()) return "a row has more fields";
  if (gate && (gid < 1 || gid > kMaxGate)) return "a gate row's id is 1-65535 (half of the switch's parameter word)";
  int8_t diff = -1;
  if (char* c = std::strchr(k, ':')) {
    if (!std::strcmp(c, ":n")) diff = 0;
    else if (!std::strcmp(c, ":h")) diff = 1;
    else return "a row's difficulty is :n or :h";
    *c = 0;
  }
  const bool nopan = !std::strcmp(k, "bossnopan");  // (a Stage boss the stage-start camera does not visit)
  const bool bossrow = nopan || !std::strcmp(k, "boss"), need = bossrow || !std::strcmp(k, "need"),
             tag = bossrow || !std::strcmp(k, "tag");
  if (!need && !tag && std::strcmp(k, "gate")) return "a row is tag, need, boss, bossnopan or gate";
  if (std::strlen(st) > 31 || std::strlen(nm) > 16) return "a stage name is at most 31 characters, an enemy name 16";
  if (x > kRowXMax || y > kRowYMax) return "x is 0-262143 and y 0-524287 (a placement's words)";
  Row r{};
  r.need = need, r.tag = tag, r.boss = bossrow, r.pan = tag && !nopan;
  r.gate = static_cast<uint16_t>(gate ? gid : 0);
  r.diff = diff;
  std::snprintf(r.stage, sizeof r.stage, "%s", st);
  std::snprintf(r.name, sizeof r.name, "%s", nm);
  r.px = SpawnX(x), r.py = SpawnY(y);
  g_of.Add(r.stage, g_rows.size());
  g_rows.push_back(r);
  return nullptr;
}
bool Parse(const std::string& text, char* why, size_t whyn) {
  g_rows.clear(), g_of.clear();
  bool head = true;
  kindrows::BadRows bad("boss_rules", &LogLine);
  kindrows::EachLine(text, [&](int line_no, const std::string& ln) {
    if (line_no == 1) return void(head = ln == "kinds 1" || ln == "kinds 2" || ln == "kinds 3");
    if (const char* w = head ? ParseRow(ln) : nullptr) bad.Add(line_no, w);
  });
  bad.Done();
  if (!head)
    return std::snprintf(why, whyn, "line 1: the file does not start with \"kinds 1\", \"kinds 2\" or \"kinds 3\""), false;
  if (g_rows.empty()) return std::snprintf(why, whyn, "the file has no rows"), false;
  return true;
}
void Boot() {
  if (!Named("boss-rules")) return;
  std::string text;
  char why[200];
  const int r = KindText("boss_rules.txt", text);
  if (r == 0) return Log("kinds: boss_rules off (no boss_rules.txt)");
  if (r < 0) return Log("kinds: boss_rules off (boss_rules.txt can't be read)");
  if (!Parse(text, why, sizeof why)) return Log("kinds: boss_rules off (boss_rules.txt %s)", why);
  int needs = 0, gates = 0, bosses = 0;
  for (const Row& q : g_rows) bosses += q.boss, needs += q.need && !q.boss, gates += q.gate != 0;
  Log("kinds: boss_rules on (%d tag rows, %d need rows, %d boss rows, %d gate rows; in source)",
      static_cast<int>(g_rows.size()) - needs - gates - bosses, needs, bosses, gates);
  g_on = true;
}

// (r one of the running stage's rows)
bool Match(const Row& r, const char* nm, int32_t x, int32_t y) {
  return r.px == x && r.py == y && (!std::strcmp(r.name, "*") || !std::strncmp(r.name, nm, 16));
}
bool OnDiff(const Row& r, int diff) { return r.diff < 0 || r.diff == diff; }
void NameOf(uint8_t* b, uint32_t np, char nm[17]) {
  std::memset(nm, 0, 17);
  for (int i = 0; i < 16 && Ptr(np); i++) {
    nm[i] = static_cast<char>(L8(b, np + static_cast<uint32_t>(i)));
    if (!nm[i]) break;
  }
}
// the same class as the vtable ref: ref itself, or a copy (the clones keep the first slot +0: bossrules.h)
bool SameClass(uint8_t* b, uint32_t vt, uint32_t ref) {
  if (vt == ref) return true;
  const uint32_t u = Ptr(vt) ? L32(b, vt) : 0;
  return u && u == L32(b, ref);
}
bool OwnMusic(uint8_t* b, uint32_t o) {
  const uint32_t vt = L32(b, o);
  if (SameClass(b, vt, kStandinVt)) return true;
  for (uint32_t v : kBossClassVt)
    if (SameClass(b, vt, v)) return true;
  return false;
}

// The objects a boss row's placement gave the boss byte (B-stage-boss-normal-class: they apply their pending damage
// in the base update like any enemy). An object counts while its handle word +4 is the one recorded at its spawn
// (the object -> that handle; 0: given the byte, its spawn not returned yet. g_nrb: how many, read without the lock
//  first: 0, the base update's one compare)
std::unordered_map<uint32_t, uint32_t> g_rb;
std::mutex g_rb_lock;
std::atomic<uint32_t> g_nrb{0};

// an enemy of a row is still to beat: alive, not seen dying or defeated
bool Alive(uint8_t* b, uint32_t handle) {
  const uint32_t o = EntityOf(b, handle);
  return o && !L8(b, o + 23) && !EnemyBeaten(b, o);
}
// two enemies of one kind on the same point share their row(s): the ones recorded before the row's handle, beaten or
// gone ones dropped. Under g_lock.
bool OthersLeft(uint8_t* b, Row& r) {
  std::erase_if(r.others, [b](uint32_t h) { return !Alive(b, h); });
  return !r.others.empty();
}

// a need / boss row (recorded in this run) is beaten once seen dying or defeated (kept for the run); a stale handle
// never seen so "left without dying": beaten for a need row, not for a boss row (P3). Under g_lock.
bool RowBeaten(uint8_t* b, Row& r, const char* st) {
  const uint32_t o = EntityOf(b, r.handle);
  if (!r.died && o && EnemyBeaten(b, o)) r.died = true, r.died_at = ++g_died;
  if (OthersLeft(b, r)) return false;
  if (r.died) return true;
  if (o) return false;
  if (!r.gone_said) {
    r.gone_said = true;
    if (g_gone(8))
      Log("boss-rules: %s: placement %s (%d, %d) left without dying (its handle %08X is gone)%s", st, r.name,
          static_cast<int>(r.px), static_cast<int>(r.py), static_cast<unsigned>(r.handle),
          r.boss ? ": a stage boss, not counted as beaten" : ": counted as beaten");
  }
  return !r.boss;
}

struct View {
  int rows = 0, needs = 0, needs_rec = 0, bosses = 0, nopan = 0;
  bool all_beaten = true, bosses_beaten = true;
  uint32_t boss_handle = 0;  // (the boss row's handle beaten last in this run, 0 none: its object is the one still there)
  uint32_t boss_at = 0;
  std::vector<uint32_t> tags;   // (the Target tags' handles)
  std::vector<uint32_t> music;  // (the live stage bosses with no music of their own: objects)
};
void Look(uint8_t* b, View& v) {
  char st[32];
  StageName(b, st, sizeof st);
  if (!st[0]) return void(v.all_beaten = false);
  const int diff = Difficulty(b);
  std::lock_guard<std::mutex> g(g_lock);
  const bool same = !std::strcmp(st, g_stage);
  for (uint32_t i : g_of.Of(st)) {
    Row& r = g_rows[i];
    if (r.gate || !OnDiff(r, diff)) continue;
    v.rows++;
    const bool rec = same && r.handle && r.gen == g_gen;
    const uint32_t o = rec ? EntityOf(b, r.handle) : 0;
    if (r.need) {
      v.needs++;
      v.bosses += r.boss;
      const bool down = rec && RowBeaten(b, r, st);
      v.needs_rec += rec;
      if (!down) v.all_beaten = false;
      if (!down && r.boss) v.bosses_beaten = false;
      if (r.boss && down && r.died_at >= v.boss_at) v.boss_at = r.died_at, v.boss_handle = r.handle;
      if (r.boss && o && !down && !OwnMusic(b, o)) v.music.push_back(o);
    }
    if (r.pan && o) v.tags.push_back(r.handle);
    v.nopan += r.boss && !r.pan;
  }
}

// the map area at a point (the stage cell's high byte, as sub_823C3150 reads it); -1 out of the map or no stage
int AreaAt(uint8_t* b, float x, float y) { return RoomAt(b, x, y); }
// a player stands where the boss object o is: in its map area, or (area 0) within 400 x 240 px
bool PlayerNear(uint8_t* b, uint32_t o) {
  float ox, oy;
  EnemyPoint(b, o, &ox, &oy);  // (asked from the spawn's end on, before the first update has placed the boss)
  const int area = AreaAt(b, ox, oy);
  if (area < 0) return false;
  const uint32_t list = L32(b, kPlayerList), handles = Ptr(list) ? L32(b, list + 0x14) : 0;
  for (uint32_t i = 0; Ptr(handles) && i < 6; i++) {
    const uint32_t p = EntityOf(b, L32(b, handles + 4 * i));
    if (!p || !(L32(b, p + 8) & 2)) continue;
    const float px = LF(b, p + 0x8D4), py = LF(b, p + 0x8D8);
    if (area ? AreaAt(b, px, py) == area : std::fabs(px - ox) <= 400 && std::fabs(py - oy) <= 240) return true;
  }
  return false;
}
// secret: a need row without a tag whose recorded object has the boss byte (not the stand-in) stays frozen (+544, the
// base "no think, no update step" byte) until a player first stands in its map area; then +544 = 0 once
void HoldSecret(uint8_t* b) {
  char st[32];
  StageName(b, st, sizeof st);
  if (!st[0]) return;
  const int diff = Difficulty(b);
  std::lock_guard<std::mutex> g(g_lock);
  if (std::strcmp(st, g_stage)) return;
  for (uint32_t i : g_of.Of(st)) {
    Row& r = g_rows[i];
    if (r.gate || !r.need || r.tag || r.woke || !r.handle || r.gen != g_gen || !OnDiff(r, diff)) continue;
    const uint32_t o = EntityOf(b, r.handle);
    if (!o || !L8(b, o + kBossByte) || SameClass(b, L32(b, o), kStandinVt) || L8(b, o + kDying) || L8(b, o + kBeaten))
      continue;
    if (PlayerNear(b, o)) {
      r.woke = true;
      if (r.held) {
        S8(b, o + kFrozen, 0);
        if (g_woke(8))
          Log("boss-rules: %s: a player reached the secret boss %s (%d, %d): it wakes", st, r.name, static_cast<int>(r.px),
              static_cast<int>(r.py));
      }
      continue;
    }
    if (!r.held && g_held(8))
      Log("boss-rules: %s: the secret boss %s (%d, %d) sleeps until a player reaches its area", st, r.name,
          static_cast<int>(r.px), static_cast<int>(r.py));
    r.held = true;
    S8(b, o + kFrozen, 1);
  }
}

// the boss music of the run: 0 not started, 1 switched, 2 faded or nothing to do
uint32_t g_music_run;
int g_music;
bool CanSwitch(uint32_t state, int32_t playing) { return state == 5 || (state == 2 && playing >= 0); }  // (musicstate.h)
void BossMusic(PPCContext& ctx, uint8_t* b, const View& v) {
  if (!v.bosses) return;
  uint32_t run;
  {
    std::lock_guard<std::mutex> g(g_lock);
    run = g_run;
  }
  if (g_music_run != run) g_music_run = run, g_music = 0;
  const uint32_t m = L32(b, kMusicMgr);
  if (!Ptr(m)) return;
  if (g_music == 0 && !v.music.empty() && !v.bosses_beaten) {
    uint32_t o = 0;
    for (uint32_t boss : v.music)
      if (PlayerNear(b, boss)) {
        o = boss;
        break;
      }
    if (!o) return;
    if (!CanSwitch(L32(b, m + 4), static_cast<int32_t>(L32(b, m + 76)))) {
      if (g_music_wait())
        Log("boss-rules: a player reached the stage boss (object %08X); the switch waits (music state %u, playing %d)",
            static_cast<unsigned>(o), static_cast<unsigned>(L32(b, m + 4)), static_cast<int>(L32(b, m + 76)));
      return;
    }
    // the game's own switch to the boss slot (an empty bgm_boss is the stage's own track: nothing changes)
    const PPCContext saved = ctx;
    ctx.r3.u64 = 0;
    sub_82599F08(ctx, b);
    ctx = saved;
    g_music = 1;
    if (g_music_log(4))
      Log("boss-rules: a player reached the stage boss (object %08X): the boss music starts (track %d)",
          static_cast<unsigned>(o), static_cast<int>(L32(b, m + 44)));
    return;
  }
  if (g_music == 1 && v.bosses_beaten) {  // (every boss row beaten: the fade the bosses write, once)
    S8(b, m + 36, 1);
    g_music = 2;
    Log("boss-rules: every stage boss is beaten: the boss music fades");
  }
}

// the intro: the Target tags of this run's intro (taken when it enters state 8), the one shown now
std::vector<uint32_t> g_intro_tags;
size_t g_intro_idx;
bool g_intro_rows;  // (the running stage has rows: its intro shows only tagged placements, or none)
bool g_intro_none;  // (a Stage boss here has his camera intro off and nothing else has a Target: no pan at all)
std::mutex g_intro_lock;  // (the HUD's intro and the stage enter; held for these four only)
void IntroClear() {
  std::lock_guard<std::mutex> l(g_intro_lock);
  g_intro_tags.clear(), g_intro_idx = 0, g_intro_rows = false, g_intro_none = false;
}

// enemy-switch groups: the switches of the running stage with a group id (records keyed by the switch object, set
// by its parameter reader, which every enemySwitch runs when it is set up; dropped at the stage enter)
std::unordered_map<uint32_t, uint16_t> g_sw;  // (the switch object -> its group)
std::atomic<uint32_t> g_nsw{0};               // (how many: read without the lock first)
std::mutex g_sw_lock;
#if defined(HOD_PORT_TEST)
size_t RowsForTest() { return g_rows.size(); }
#endif
}  // namespace boss

bool BossRulesOn() { return boss::g_on; }

void BeforeHpSetter(uint8_t* base, uint32_t obj, uint32_t name, int32_t x, int32_t y) {
  if (!boss::g_on || !Ptr(obj) || Survival(base)) return;
  if (spawn::RunTime()) return;  // (a script's spawn is no placement: at a stage boss's point it is no boss)
  char st[32], nm[17];
  StageName(base, st, sizeof st);
  if (!st[0]) return;
  boss::NameOf(base, name, nm);
  const int diff = Difficulty(base);
  bool row = false;
  {
    std::lock_guard<std::mutex> g(boss::g_lock);
    for (uint32_t i : boss::g_of.Of(st))
      if (const boss::Row& r = boss::g_rows[i]; r.boss && boss::OnDiff(r, diff) && boss::Match(r, nm, x, y)) {
        row = true;
        break;
      }
  }
  if (!row) return;
  const uint32_t vt = L32(base, obj);
  if (boss::SameClass(base, vt, boss::kStandinVt)) {  // (a DLC enemy: its module decides its boss byte)
    if (boss::g_p2_skip())
      Log("boss-rules: stage boss object %08X (vtable %08X) keeps its own boss byte %u (a DLC enemy)",
          static_cast<unsigned>(obj), static_cast<unsigned>(vt), static_cast<unsigned>(L8(base, obj + boss::kBossByte)));
    return;
  }
  if (L8(base, obj + boss::kBossByte)) return;  // (a boss class already: the game's own rules)
  S8(base, obj + boss::kBossByte, 1);
  {
    // (a respawn at an address an earlier rule boss of this run had: its record is the new one's, its handle again 0
    //  until the spawn returns, so RuleBoss sees it)
    std::lock_guard<std::mutex> l(boss::g_rb_lock);
    boss::g_rb[obj] = 0;
    boss::g_nrb = static_cast<uint32_t>(boss::g_rb.size());
  }
  if (boss::g_p2(4))
    Log("boss-rules: stage boss object %08X (vtable %08X): boss byte set before its HP", static_cast<unsigned>(obj),
        static_cast<unsigned>(vt));
}

bool RuleBoss(uint8_t* base, uint32_t obj) {
  if (!boss::g_nrb.load(std::memory_order_acquire)) return false;
  std::lock_guard<std::mutex> l(boss::g_rb_lock);
  const auto i = boss::g_rb.find(obj);
  return i != boss::g_rb.end() && (!i->second || L32(base, obj + 4) == i->second);
}

void Spawned(PPCContext& ctx, uint8_t* base, uint32_t name, int32_t x, int32_t y, uint32_t handle) {
  (void)ctx;
  if (!boss::g_on || !handle) return;
  if (Survival(base)) {  // (Survival: the rows' stage name is the index-0 stage's; boss_rules stays out)
    if (boss::g_survival()) Log("boss-rules: Survival: the rows do nothing");
    return;
  }
  const uint32_t obj = EntityOf(base, handle);
  if (obj && boss::g_nrb) {
    std::lock_guard<std::mutex> l(boss::g_rb_lock);
    const auto i = boss::g_rb.find(obj);
    if (i != boss::g_rb.end() && !i->second) i->second = handle;
  }
  char st[32], nm[17];
  StageName(base, st, sizeof st);
  if (!st[0]) return;
  boss::NameOf(base, name, nm);
  int hits = 0;
  {
    std::lock_guard<std::mutex> g(boss::g_lock);
    if (std::strcmp(st, boss::g_stage)) std::snprintf(boss::g_stage, sizeof boss::g_stage, "%s", st), boss::g_gen++, boss::g_run++;
    for (uint32_t i : boss::g_of.Of(st)) {
      boss::Row& r = boss::g_rows[i];
      if (!boss::Match(r, nm, x, y)) continue;
      // (beaten in another stage run: not this one's; a respawn in this run stays beaten)
      if (r.gen != boss::g_gen) r.down = false, r.died = false, r.woke = false, r.held = false, r.others.clear();
      else if (r.handle != handle && boss::Alive(base, r.handle)) r.others.push_back(r.handle);
      if (r.handle != handle) r.gone_said = false, r.woke = false, r.held = false;
      r.handle = handle, r.gen = boss::g_gen, hits++;
    }
  }
  if (hits && boss::g_rec())
    Log("boss-rules: %s: placement %s (%d, %d) recorded (handle %08X)", st, nm, static_cast<int>(x), static_cast<int>(y),
        static_cast<unsigned>(handle));
  if (hits) boss::HoldSecret(base);  // (before its first think: a self-waking boss waits from its first frame)
}

void StageTick(PPCContext& ctx, uint8_t* base) {
  if (!boss::g_on || Survival(base)) return;
  boss::HoldSecret(base);
  boss::View v;
  boss::Look(base, v);
  boss::BossMusic(ctx, base, v);
}

bool ModChapter(uint8_t* base) {
  uint32_t chapter = 0;
  return mem::StageChapter(base, &chapter) && chapter > official::kOfficialChapterLast;
}


uint32_t StageClear(uint8_t* base, uint32_t stock) {
  // (Survival: the rows' stage name is the index-0 stage's; the game's own clear, as the proxy)
  if (!boss::g_on || Survival(base)) return stock;
  boss::View v;
  boss::Look(base, v);
  if (!v.needs) return stock;  // (no need rows in this stage: the game's own rule, the boss slot's holder)
  if (!v.all_beaten) return 0;
  if (boss::g_clear()) Log("boss-rules: every required enemy is beaten (%d): the stage clears", v.needs);
  return 1;
}

int RowKindAt(uint8_t* base, uint32_t name, int32_t x, int32_t y) {
  if (!boss::g_on || Survival(base)) return 0;
  char st[32], nm[17];
  StageName(base, st, sizeof st);
  if (!st[0]) return 0;
  boss::NameOf(base, name, nm);
  const int diff = Difficulty(base);
  int kind = 0;
  std::lock_guard<std::mutex> g(boss::g_lock);
  for (uint32_t i : boss::g_of.Of(st)) {
    const boss::Row& r = boss::g_rows[i];
    if (r.need && boss::OnDiff(r, diff) && boss::Match(r, nm, x, y)) kind = r.boss ? 2 : 1;
    if (kind == 2) break;
  }
  return kind;
}

bool RowNeeds(uint8_t* base, uint32_t name, int32_t x, int32_t y) {
  if (!boss::g_on || Survival(base)) return false;
  char st[32], nm[17];
  StageName(base, st, sizeof st);
  if (!st[0]) return false;
  boss::NameOf(base, name, nm);
  const int diff = Difficulty(base);
  std::lock_guard<std::mutex> g(boss::g_lock);
  for (uint32_t i : boss::g_of.Of(st)) {
    const boss::Row& r = boss::g_rows[i];
    if ((r.need || r.gate) && boss::OnDiff(r, diff) && boss::Match(r, nm, x, y)) return true;
  }
  return false;
}

bool FeatureNamed(const char* id) { return Named(id); }

bool StageBossDown(uint8_t* base, uint32_t* handle) {
  if (handle) *handle = 0;
  if (!boss::g_on || Survival(base)) return false;
  boss::View v;
  boss::Look(base, v);
  if (!v.bosses || !v.bosses_beaten) return false;  // (no boss row here, or one not recorded / not beaten in this run)
  if (handle) *handle = v.boss_handle;
  return true;
}

void IntroBegin(uint8_t* base) {
  if (!boss::g_on) return;
  {
    // a new run: the run before's freed handles are not "beaten" now, its gates and dead rows start again
    std::lock_guard<std::mutex> g(boss::g_lock);
    for (boss::Row& r : boss::g_rows) {
      if (r.handle && !EntityOf(base, r.handle)) r.handle = 0;
      r.down = false, r.died = false, r.gone_said = false;
    }
    boss::g_run++;
  }
  boss::IntroClear();
  if (Survival(base)) return;
  boss::View v;
  boss::Look(base, v);
  const size_t ntags = v.tags.size();
  {
    std::lock_guard<std::mutex> l(boss::g_intro_lock);
    boss::g_intro_rows = v.rows > 0;
    boss::g_intro_none = v.nopan > 0 && ntags == 0;
    boss::g_intro_tags = std::move(v.tags);
  }
  if (v.rows > 0 && boss::g_tag()) Log("boss-rules: intro with %zu Target tags", ntags);
  if (v.nopan > 0 && boss::g_nopan(4))
    Log("boss-rules: %d stage bosses have their camera intro off: %s", v.nopan,
        ntags ? "the camera visits only the Target tags" : "no camera pan, the stage starts at once");
}

uint32_t IntroTarget(uint8_t* base, uint32_t stock) {
  (void)base;
  if (!boss::g_on) return stock;
  std::lock_guard<std::mutex> l(boss::g_intro_lock);
  if (!boss::g_intro_rows) return stock;
  // (a level with rows: only its tagged placements get the Target; none: 0, the game's no-boss intro, a pan to the
  //  player, so an untagged required boss stays secret)
  return boss::g_intro_idx < boss::g_intro_tags.size() ? boss::g_intro_tags[boss::g_intro_idx] : 0;
}

bool IntroNone() {
  if (!boss::g_on) return false;
  std::lock_guard<std::mutex> l(boss::g_intro_lock);
  return boss::g_intro_none;
}

bool IntroNext(uint8_t* base) {
  (void)base;
  if (!boss::g_on) return false;
  std::lock_guard<std::mutex> l(boss::g_intro_lock);
  if (!boss::g_intro_rows || boss::g_intro_idx + 1 >= boss::g_intro_tags.size()) return false;
  boss::g_intro_idx++;
  return true;
}

void SwitchSetup(uint8_t* base, uint32_t sw, uint32_t word1) {
  (void)base;
  if (!boss::g_on || !Ptr(sw)) return;
  const int g = (word1 >> 16) == boss::kGateMagic ? static_cast<int>(word1 & 0xFFFF) : 0;  // (0: no group)
  {
    std::lock_guard<std::mutex> l(boss::g_sw_lock);
    if (g) boss::g_sw[sw] = static_cast<uint16_t>(g);
    else boss::g_sw.erase(sw);
    boss::g_nsw = static_cast<uint32_t>(boss::g_sw.size());
  }
  if (g && boss::g_sw_log()) Log("boss-rules: an enemy switch of group %d was set up", g);
}

Gate SwitchGate(uint8_t* base, uint32_t sw) {
  if (!boss::g_on || boss::g_nsw == 0 || Survival(base) || L32(base, sw) != boss::kSwitchVtable) return kGateStock;
  int g = 0;
  {
    std::lock_guard<std::mutex> l(boss::g_sw_lock);
    const auto i = boss::g_sw.find(sw);
    if (i != boss::g_sw.end()) g = i->second;
  }
  if (!g) return kGateStock;
  char st[32];
  StageName(base, st, sizeof st);
  if (!st[0]) return kGateStock;
  const int diff = Difficulty(base);
  int rows = 0, down = 0;
  {
    std::lock_guard<std::mutex> l(boss::g_lock);
    const bool same = !std::strcmp(st, boss::g_stage);
    for (uint32_t i : boss::g_of.Of(st)) {
      boss::Row& r = boss::g_rows[i];
      if (r.gate != g || !boss::OnDiff(r, diff)) continue;
      rows++;
      const bool rec = same && r.handle && r.gen == boss::g_gen;
      if (rec && !r.down) {
        // a gate enemy is beaten: its handle stale, or the object +23 (the switch's own test), +466 or +467
        const uint32_t o = EntityOf(base, r.handle);
        if (!o || L8(base, o + 23) || EnemyBeaten(base, o)) r.down = !boss::OthersLeft(base, r);
      }
      down += rec && r.down;
    }
  }
  if (!rows) {  // (no enemies listed for this group here: the game's own switch, the nearest enemy)
    if (boss::g_nogate())
      Log("boss-rules: %s: enemy switch group %d has no enemies in this stage: it watches the nearest enemy", st, g);
    return kGateStock;
  }
  if (down < rows) return kGateWait;
  if (boss::g_open()) Log("boss-rules: %s: enemy switch group %d fires: its %d enemies are beaten", st, g, rows);
  return kGateOpen;
}

// =====================================================================================================================
void StageEnter(uint8_t* base) {
  // (a stage's objects are gone: the rule bosses and the group switches of the stage before, and what the rows saw in
  //  the run before. A restart of the same stage is a new run too: without this its rows kept "died" and the old
  //  handles until the intro, and the clear test could run first: B-fork-rule-rows-restart-stale)
  {
    std::lock_guard<std::mutex> l(boss::g_rb_lock);
    boss::g_rb.clear();
    boss::g_nrb = 0;
  }
  {
    std::lock_guard<std::mutex> l(boss::g_lock);
    for (boss::Row& r : boss::g_rows) {
      r.handle = 0;
      r.others.clear();
      r.died = r.gone_said = r.down = r.woke = r.held = false;
    }
    boss::g_stage[0] = 0;   // (the first spawn of the new run names the stage and starts a generation)
    boss::g_run++;
  }
  {
    std::lock_guard<std::mutex> l(boss::g_sw_lock);
    boss::g_sw.clear();
    boss::g_nsw = 0;
  }
  boss::IntroClear();
  {
    std::lock_guard<std::mutex> l(mirrors::g_row_lock);
    mirrors::g_row_of.clear();
  }
  PathsStageEnter(base);
}

void Boot() {
  static std::once_flag once;
  std::call_once(once, [] {
    mirrors::Boot();
    boss::Boot();
    PathsBoot();
  });
}

}  // namespace hod::levelrules
