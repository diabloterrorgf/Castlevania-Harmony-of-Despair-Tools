// proof-familiars, offline (FAMILIARS_BEHAVIOUR_PLAN.md §5 step 2): loads the Lua mod with the real behaviour engine
// against a mock game and checks it, the way tools\hodproxy\tests\harness\test_bh_game.cpp checks the other proofs. The mock:
// three players, 0x1000 this machine's Alucard (character 2) at (100, 200) facing right, 0x2000 a remote Alucard at
// (300, 200), 0x3000 this machine's Soma (character 1); enemies (guest 0x9000 + n) whose hurt boxes the bridge's
// enemy_boxes answers (hod.enemy_boxes, G3: nearest first, dead ones left out), their alive field, the save's copies
// (hod.owned, G5). Reference numbers come from familiars.h's own formulas, copied below in float.
// OFFLINE ONLY: no game, no proxy DLL; the engine's real handler path, budgets and draw lists are included.
// usage: engine_test.exe <proof-familiars folder> <familiars.dat> <art.json> <scratch folder>
#include <windows.h>
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>
#include "../../../bh_thread.h"
#include "../../../bh_engine.h"

using namespace bh;
static int g_fail = 0, g_ok = 0;
#define CHECK(c, what)                                \
  do {                                                \
    if (c) {                                          \
      g_ok++;                                         \
    } else {                                          \
      g_fail++;                                       \
      printf("FAIL %s (line %d)\n", what, __LINE__); \
    }                                                 \
  } while (0)

static std::string g_log;
static void sink(const char* line) {
  g_log += line;
  g_log += "\n";
}
static bool has(const char* s) { return g_log.find(s) != std::string::npos; }
static size_t count_of(const char* s) {
  size_t n = 0;
  for (size_t at = g_log.find(s); at != std::string::npos; at = g_log.find(s, at + 1)) n++;
  return n;
}

// --- the mock game --------------------------------------------------------------------------------------------------------
struct FakeP {
  uint32_t guest;
  double hp, hp_max, mp;
  bool local;
  int index, character;
  double x, y;
  int facing;
  uint32_t equip13, held;
  double int_total;
};
static FakeP g_p[3];
static uint8_t g_fake_base[16];
static int g_ctx_tag;
struct Call {
  GameFn fn;
  uint64_t a[8];
  double f1;
};
static std::vector<Call> g_calls;
static std::vector<StrikeReq> g_made;
static std::vector<std::string> g_cues;
static FakeP* fake(uint32_t g) {
  for (auto& p : g_p)
    if (p.guest == g) return &p;
  return nullptr;
}
// G6/G7/G7b/G8: statuses (bit s = status s, per fake player), the skill power the game answers (negative = a heal),
// whether the skill factory makes an object, the objects made (skill objects and orbs: live until taken out)
static uint32_t g_status[3];
static double g_power = -40;
static bool g_factory = true, g_orbs = true;
struct Cast {
  uint32_t player;
  ShotSpawn r;
};
static std::vector<Cast> g_casts;
struct Orb {
  uint32_t enemy, player, object;
  double x, y;
};
static std::vector<Orb> g_orb_made;
static std::vector<uint32_t> g_live;
static uint32_t g_next_object = 0x7000;
static int status_slot(uint32_t g) { return g == 0x1000 ? 0 : g == 0x2000 ? 1 : g == 0x3000 ? 2 : -1; }
static bool mock_call(void*, uint8_t* base, GameFn fn, const uint64_t* args, int n, const double* f1_in, uint64_t* r3,
                      double* f1_out) {
  if (base != g_fake_base) return false;
  Call c = {fn, {}, f1_in ? *f1_in : 0};
  for (int i = 0; i < n && i < 8; i++) c.a[i] = args[i];
  g_calls.push_back(c);
  if (fn == GF_HAS_STATUS || fn == GF_CURE_STATUS) {
    int s = status_slot((uint32_t)args[0]);
    if (s < 0 || args[1] > 2) return false;
    if (fn == GF_HAS_STATUS) {
      if (r3) *r3 = (g_status[s] >> args[1]) & 1;
      return true;
    }
    g_status[s] &= ~(1u << args[1]);
  } else if (fn == GF_SKILL_POWER) {
    if (std::isnan(g_power)) return false;
    if (f1_out) *f1_out = g_power;
  } else if (fn == GF_RECOVER) {
    FakeP* p = fake((uint32_t)args[0]);
    if (p && f1_in) p->hp = (std::min)(p->hp_max, p->hp + std::floor(*f1_in));
  } else if (fn == GF_INT_TOTAL) {
    FakeP* p = fake((uint32_t)args[0]);
    if (!p) return false;
    if (f1_out) *f1_out = p->int_total;
  } else if (fn == GF_SPAWN_EVENT) {
    if (n == 8 && args[2] == 11 && args[3] == 1)
      ev_net_seen((uint32_t)args[0], (uint32_t)args[1] & 0xFFFF, (uint32_t)args[6] & 0xFFFF, (uint32_t)args[7] & 0xFFFF);
  }
  if (r3) *r3 = 0;
  return true;
}
static bool mock_field(uint8_t* base, uint32_t g, int f, double* out) {
  FakeP* p = base == g_fake_base ? fake(g) : nullptr;
  if (!p) return false;
  switch (f) {
    case PF_HP: *out = p->hp; return true;
    case PF_HP_MAX: *out = p->hp_max; return true;
    case PF_MP: *out = p->mp; return true;
    case PF_LOCAL: *out = p->local; return true;
    case PF_ALIVE: *out = p->hp > 0; return true;
    case PF_NUMBER: *out = p->index; return true;
    case PF_HANDLE: *out = p->guest + 5; return true;
    case PF_X: *out = p->x; return true;
    case PF_Y: *out = p->y; return true;
    case PF_FACING: *out = p->facing; return true;
    case PF_SCALE_X:
    case PF_SCALE_Y: *out = 1.5; return true;
    case PF_HELD: *out = p->local ? p->held : 0; return true;
    case PF_CHARACTER: *out = p->character; return true;
    case PF_BODY_FRAME: *out = 10; return true;
    default:
      if (f >= PF_EQUIP0 && f < PF_COUNT) return *out = (f - PF_EQUIP0 == 13 ? p->equip13 : 0), true;
      return false;
  }
}
static bool mock_set_mp(uint8_t* base, uint32_t g, double mp) {
  FakeP* p = base == g_fake_base ? fake(g) : nullptr;
  return p && (p->mp = mp, true);
}
static int mock_players(uint8_t* base, uint32_t* out, int max) {
  int n = 0;
  for (auto& p : g_p)
    if (base == g_fake_base && n < max) out[n++] = p.guest;
  return n;
}
static bool mock_stage_size(uint8_t* base, double* w, double* h) {
  if (base != g_fake_base) return false;
  *w = 4096, *h = 2048;
  return true;
}
static int mock_sound(void*, uint8_t* base, const char* cue, double, double) {
  if (base != g_fake_base) return -1;
  g_cues.push_back(cue);
  return 1;
}
static int mock_strike(void*, uint8_t* base, const StrikeReq& r) {
  if (base != g_fake_base) return 0;
  g_made.push_back(r);
  return 1;
}
static bool mock_guard_box(uint8_t*, uint32_t, double*) { return false; }
// enemies and their hurt boxes (one box each; guest 0x9000 + n)
struct FakeE {
  uint32_t guest;
  float x0, y0, x1, y1;
  uint8_t kind, guard;
  uint16_t part;
  bool dead;
};
static std::vector<FakeE> g_enemies;
static int g_owned = 1;   // (every card's copies in the save; -1: no such item)
static int mock_enemy_boxes(uint8_t* base, double x, double y, double hw, double hh, uint32_t only, EnemyBox* out, int max) {
  if (base != g_fake_base) return 0;
  std::vector<std::pair<double, EnemyBox>> got;
  for (const FakeE& e : g_enemies) {
    if (e.dead || (only && e.guest != only)) continue;
    if (!only && (e.x1 < x - hw || e.x0 > x + hw || e.y1 < y - hh || e.y0 > y + hh)) continue;
    double dx = (std::max)({e.x0 - x, 0.0, x - e.x1}), dy = (std::max)({e.y0 - y, 0.0, y - e.y1});
    got.push_back({dx * dx + dy * dy, EnemyBox{e.guest, e.x0, e.y0, e.x1, e.y1, e.kind, e.guard, e.part}});
  }
  std::stable_sort(got.begin(), got.end(), [](const auto& a, const auto& b) { return a.first < b.first; });
  int n = 0;
  for (auto& g : got)
    if (n < max) out[n++] = g.second;
  return n;
}
static bool mock_enemy_field(uint8_t* base, uint32_t g, int field, double* out) {
  if (base != g_fake_base) return false;
  for (const FakeE& e : g_enemies)
    if (e.guest == g) {
      if (field == EF_ALIVE) return *out = e.dead ? 0 : 1, true;
      if (field == EF_X) return *out = (e.x0 + e.x1) / 2, true;
      if (field == EF_Y) return *out = (e.y0 + e.y1) / 2, true;
      return false;
    }
  return false;
}
static int mock_owned(uint8_t* base, int type, int index) {
  if (base != g_fake_base || type != -1 || index < 1762 || index > 1766) return -1;
  return g_owned;
}
static bool mock_nearest(uint8_t*, double, double, double, uint32_t*, double*, double*) { return false; }
static uint32_t mock_cast_skill(void*, uint8_t* base, uint32_t player, const ShotSpawn& r) {
  if (base != g_fake_base || !fake(player)) return 0;
  g_casts.push_back({player, r});
  if (!g_factory) return 0;   // (the skill's resources not loaded: the fallback)
  g_live.push_back(g_next_object);
  return g_next_object += 0x100, g_next_object - 0x100;
}
static uint32_t mock_soul_orb(void*, uint8_t* base, uint32_t enemy, uint32_t player, double x, double y) {
  if (base != g_fake_base || !fake(player) || !g_orbs) return 0;
  g_live.push_back(g_next_object | 0x80);   // (orbs: objects of no event kind)
  g_orb_made.push_back({enemy, player, g_next_object | 0x80, x, y});
  return g_next_object += 0x100, (g_next_object - 0x100) | 0x80;
}
static int mock_object_kind(uint8_t* base, uint32_t o) {
  if (base != g_fake_base) return -1;
  if (fake(o)) return K_PLAYER;
  for (const FakeE& e : g_enemies)
    if (e.guest == o) return e.dead ? -1 : K_ENEMY;
  for (uint32_t x : g_live)
    if (x == o) return (o & 0x80) ? K_NONE : K_SHOT;
  return -1;
}
static void orb_arrives(uint32_t o) { g_live.erase(std::remove(g_live.begin(), g_live.end(), o), g_live.end()); }
static int calls_of(GameFn fn, uint32_t g) {
  int n = 0;
  for (auto& c : g_calls) n += c.fn == fn && c.a[0] == g;
  return n;
}

static void players_reset() {
  g_p[0] = {0x1000, 100, 200, 50, true, 0, 2, 100, 200, 1, 0, 0, 7};
  g_p[1] = {0x2000, 100, 200, 50, false, 1, 2, 300, 200, 1, 0, 0, 9};
  g_p[2] = {0x3000, 100, 200, 50, true, 2, 1, 500, 200, 1, 0, 0, 5};
  g_calls.clear(), g_made.clear(), g_cues.clear();
  g_status[0] = g_status[1] = g_status[2] = 0;
  g_power = -40, g_factory = true, g_orbs = true;
  g_casts.clear(), g_orb_made.clear(), g_live.clear();
}
static void frame(double dt = 1.0 / 60) {
  ev_frame_mark();
  for (auto& p : g_p) {
    GameScope s(&g_ctx_tag, g_fake_base);
    PlayerReads rd = {};
    rd.has_anim = true, rd.frame = 10;
    ev_before_update(dt, p.guest, p.index);
    ev_player_update(dt, p.guest, p.index, (float)p.hp, &rd);
  }
}
static void frames(int n) {
  for (int i = 0; i < n; i++) frame();
}
struct Drawn {
  DrawCmd c;
  std::vector<QuadVert> v;
};
static std::vector<Drawn> g_drawn;
static void collect_one(void*, const DrawCmd& c, const QuadVert* v) {
  Drawn d = {c, {}};
  if (v) d.v.assign(v, v + c.quad_count);
  g_drawn.push_back(d);
}
static void collect(int index) {
  g_drawn.clear();
  for (int pass = 0; pass < 2; pass++) ev_owner_draws(index, pass, collect_one, nullptr);
}

// --- files and the mod ----------------------------------------------------------------------------------------------------
static std::string g_proof, g_dat, g_art, g_root;
static void write_text(const std::string& path, const std::string& s) {
  FILE* f = fopen(path.c_str(), "wb");
  if (!f) {
    printf("cannot write %s\n", path.c_str());
    exit(2);
  }
  fwrite(s.data(), 1, s.size(), f);
  fclose(f);
}
static std::string read_text(const std::string& path) {
  FILE* f = fopen(path.c_str(), "rb");
  if (!f) return "";
  std::string s;
  char b[4096];
  size_t n;
  while ((n = fread(b, 1, sizeof b, f)) > 0) s.append(b, n);
  fclose(f);
  return s;
}
static const uint32_t kGhost = 1763, kBat = 1762, kFaerie = 1764, kDemon = 1765, kSword = 1766;   // (Dana's ids)
static const char kItems[] =
    "{\"ghost\": {\"kind\": \"soul\", \"type\": 6, \"index\": 300, \"id\": 1763},"
    " \"bat\": {\"kind\": \"soul\", \"type\": 6, \"index\": 299, \"id\": 1762},"
    " \"faerie\": {\"kind\": \"soul\", \"type\": 6, \"index\": 301, \"id\": 1764},"
    " \"demon\": {\"kind\": \"soul\", \"type\": 6, \"index\": 302, \"id\": 1765},"
    " \"sword\": {\"kind\": \"soul\", \"type\": 6, \"index\": 303, \"id\": 1766}}\n";
static void install(const std::string& settings = "", const std::string& art = "") {
  std::string d = g_root + "\\behaviour";
  CreateDirectoryA(d.c_str(), nullptr);
  d += "\\proof-familiars";
  CreateDirectoryA(d.c_str(), nullptr);
  for (const char* f : {"behaviour.txt", "main.lua", "settings.json"}) {
    std::string t = read_text(g_proof + "\\" + f);
    CHECK(!t.empty(), "proof file read");
    if (!settings.empty() && !strcmp(f, "settings.json")) t = settings;
    write_text(d + "\\" + f, t);
  }
  write_text(d + "\\items.json", kItems);
  write_text(d + "\\art.json", art.empty() ? read_text(g_art) : art);
}
static void reset() {
  for (int i = 0; i < g_nmods; i++) loaded_free(g_mods[i]);
  g_nmods = 0;
  g_nsprites = 0;
  g_wants_body_art = false;
  g_log.clear();
  g_frame_no = 0;
  g_frame_done = 0;
  g_tick_acc = 0;
}
static int run() {
  reset();
  SetEnvironmentVariableA("HOD_BEHAVIOUR", "proof-familiars");
  SetEnvironmentVariableA("HOD_FEATURE_DATA", g_root.c_str());
  return load_mods(1, sink);
}
static LoadedMod* mod() { return g_nmods == 1 && !g_mods[0]->mod.off.load() ? g_mods[0] : nullptr; }
static lua_State* L() { return mod() && mod()->lua ? mod()->lua->L : nullptr; }
static bool lua(const char* src) {
  GameScope s(&g_ctx_tag, g_fake_base);
  if (luaL_dostring(L(), src) == LUA_OK) return true;
  printf("lua error: %s\n", lua_tostring(L(), -1));
  lua_pop(L(), 1);
  return false;
}
static double num(const char* expr) {
  std::string s = std::string("FT_V = ") + expr;
  if (!lua(s.c_str())) return -12345;
  lua_getglobal(L(), "FT_V");
  double v = lua_isnumber(L(), -1) ? lua_tonumber(L(), -1) : (lua_isboolean(L(), -1) ? lua_toboolean(L(), -1) : -999);
  lua_pop(L(), 1);
  return v;
}
// the state of player `guest`'s familiar, for num(): FT_S
static const char kFindState[] =
    "FT_S = nil for _, q in ipairs(hod.players()) do if q.index == %d then FT_S = FAMILIARS_TEST.state(q) end end";
static void state_of(int index) {
  char b[200];
  snprintf(b, sizeof b, kFindState, index);
  lua(b);
}
static int strikes_by(uint32_t guest) {
  int n = 0;
  for (auto& s : g_made) n += s.owner == guest;
  return n;
}
static double healed(uint32_t g) {
  double s = 0;
  for (auto& c : g_calls)
    if (c.fn == GF_RECOVER && c.a[0] == g) s += c.f1;
  return s;
}

// --- familiars.h's formulas in float (the reference) ----------------------------------------------------------------------
static int c_angle_of(float dx, float dy) { return (int)std::lround(atan2f(-dy, dx) * 4096 / 6.283185307f) & 0xFFF; }
static int c_step_angle(int target, int current, int step) {
  int d = ((target - current + 2048) & 0xFFF) - 2048;
  d = std::clamp(d, -step, step);
  return (current + d) & 0xFFF;
}
static float c_power(unsigned copies, float lo, float hi, double in, unsigned max_copies = 9) {
  unsigned top = (std::max)(2u, max_copies);
  float p = lo + (hi - lo) * (float)((std::min)(copies, top) - 1) / (float)(top - 1);
  float total = p + (p / 64 + .25f) * (float)in;
  return std::isfinite(total) ? (std::max)(1.0f, std::floor(total)) : 1.0f;
}
static float c_ease(int tick, int duration) {
  float t = std::clamp((float)tick / duration, 0.0f, 1.0f);
  return t * t * (3 - 2 * t);
}
static float c_lerp(float a, float c, float t) { return a + (c - a) * t; }
// sword_slash's tip for a blade at (fx, fy), facing, move (0 circle, 1 rush), approach angle
static void c_sword_tip(float fx, float fy, bool left, int move, float approach, int age, float* tx, float* ty) {
  const float kRad = 3.14159265f / 180;
  int windup = move == 0 ? 30 : 60, active = move == 0 ? 64 : 45, recovery = move == 0 ? 30 : 15;
  int strike_age = age - windup, dir = left ? -1 : 1;
  float angle = 0, advance = 0, drop = 0;
  if (move == 0) {
    int turns = std::clamp(strike_age, 0, active);
    float settle = c_ease(strike_age - active, recovery);
    angle = dir * turns * (360.0f / 32) + c_lerp(approach, 0.0f, settle);
  } else {
    angle = c_lerp(approach, dir * 72.0f, c_ease(age, 20));
    if (strike_age > 0) {
      float drive = std::clamp((float)strike_age / 28, 0.0f, 1.0f), ex = c_ease(strike_age - 28, 17);
      advance = 102 * drive + 20 * ex, drop = 30 * drive - 44 * ex, angle = dir * (72 + 60 * ex);
    }
    if (strike_age > active) angle = c_lerp(angle, 0.0f, c_ease(strike_age - active, recovery));
  }
  float dx = sinf(angle * kRad), dy = cosf(angle * kRad), x = fx + dir * advance, y = fy + drop;
  *tx = x + dx * 26, *ty = y + dy * 26;
}
// the frame map from familiars.dat (parse_art's layout) and step_anim over it
struct CArt {
  uint16_t part_frame[126], anim_start[46];
  std::vector<std::pair<int16_t, int16_t>> steps;
};
static bool c_read_art(const std::string& path, CArt& a) {
  std::string b = read_text(path);
  if (b.size() < 388 || memcmp(b.data(), "HODFMD1\0", 8)) return false;
  memcpy(a.part_frame, b.data() + 40, 252);
  memcpy(a.anim_start, b.data() + 292, 92);
  uint32_t n;
  memcpy(&n, b.data() + 384, 4);
  if (b.size() != 388 + (size_t)n * 4) return false;
  a.steps.resize(n);
  for (uint32_t i = 0; i < n; i++) memcpy(&a.steps[i], b.data() + 388 + 4 * i, 4);
  return true;
}
struct CAnim { int anim = -1, step = 0, ticks = 0; };
static void c_set_anim(const CArt& g, CAnim& a, int anim) {
  if (a.anim == anim || anim < 0 || anim >= 46 || g.anim_start[anim] == 0xFFFF) return;
  a.anim = anim, a.step = g.anim_start[anim], a.ticks = g.steps[a.step].first;
}
static void c_step_anim(const CArt& g, CAnim& a) {
  if (a.anim < 0 || --a.ticks > 0) return;
  if ((size_t)a.step + 1 >= g.steps.size()) return (void)(a.ticks = 1 << 30);
  auto next = g.steps[a.step + 1];
  if (next.first > 0) a.step++, a.ticks = next.first;
  else if (next.first == 0) a.step = g.anim_start[a.anim], a.ticks = g.steps[a.step].first;
  else if (next.first == -1) a.ticks = 1 << 30;
  else {
    int target = next.second;
    a.anim = -1;
    c_set_anim(g, a, target);
  }
}
static uint32_t c_part_frame(const CArt& g, const CAnim& a) {
  int part = a.anim < 0 ? 0 : g.steps[a.step].second;
  return part > 1 && part < 126 ? g.part_frame[part] : 0;
}

// --- the checks -------------------------------------------------------------------------------------------------------------
static void test_load() {
  install();
  CHECK(run() == 1 && mod(), "load: the mod loads with the real frame map");
  if (!mod()) return (void)printf("%s", g_log.c_str());
  CHECK(has("familiars: cards 1763 1762 1764 1765 1766 (ghost, bat, faerie, demon, sword); 76 Faerie steps"),
        "load: items and art read and checked (the compiled log line)");
  CHECK(g_nbanks.load() == 1 && !strcmp(g_banks[0].xsb, "D:\\data\\sound\\SE_FAMILIAR.xsb"), "load: its sound bank");
  CHECK(g_wants_body_art.load() && g_nsprites == 0, "load: hod.body_sprite wants the owner draw with no sprite file (G1)");
  CHECK(g_wants_boxes.load() && g_wants_strikes.load(), "load: hod.enemy_boxes and hod.strike want the box table and strikes");
  // fail closed
  struct Bad {
    const char* settings;
    const char* art;
    const char* why;
  } bad[] = {
      {"{\"ghost_power_l1\": -1}", "", "settings: ghost_power_l1"},
      {"{\"max_copies\": 2.5}", "", "settings: max_copies must be a whole number"},
      {"{\"ghost_power_lx\": 1}", "", "settings: unknown key ghost_power_lx"},
      {"{\"faerie_heal_kind\": 11}", "", "settings: faerie_heal_kind must be a game skill kind 0..10"},
      {"{\"debug_no_wheel_strikes\": 2}", "", "settings: debug_no_wheel_strikes must be a whole number 0..1"},
      {"", "{\"ghost_first\": 1}", "art: ghost_orb"},
  };
  for (auto& b : bad) {
    install(b.settings, b.art);
    int n = run();
    CHECK((n == 0 || !mod()) && has(b.why), b.why);
  }
  // the Faerie's animation 14 missing
  std::string art = read_text(g_art);
  size_t at = art.find("\"anim_start\":[");
  if (at != std::string::npos) {
    size_t p = at + 14;
    for (int k = 0; k < 14; k++) p = art.find(',', p) + 1;
    size_t e = art.find_first_of(",]", p);
    art = art.substr(0, p) + "65535" + art.substr(e);
  }
  install("", art);
  CHECK((run() == 0 || !mod()) && has("the Faerie's animation 14 is missing"), "load: art without animation 14 refused");
}

static void test_pure() {
  install();
  run();
  if (!L()) return;
  bool ok = true;
  for (unsigned c : {1u, 2u, 5u, 8u, 9u, 12u})
    for (double in : {0.0, 7.0, 50.0, 200.0}) {
      char b[160];
      snprintf(b, sizeof b, "FAMILIARS_TEST.power_of(%u, 10, 40, %g)", c, in);
      double lv = num(b), cv = c_power(c, 10, 40, in);
      snprintf(b, sizeof b, "FAMILIARS_TEST.power_of(%u, 20, 60, %g)", c, in);
      double lv2 = num(b), cv2 = c_power(c, 20, 60, in);
      if (lv != cv || lv2 != cv2) ok = false, printf("  power %u cards INT %g: lua %g/%g, compiled %g/%g\n", c, in, lv, lv2, cv, cv2);
    }
  CHECK(ok, "power: the Lua formula gives familiars.h's numbers (1-12 cards, INT 0/7/50/200)");
  ok = true;
  for (int i = 0; i < 64; i++) {
    float dx = (float)((i * 37) % 200 - 100), dy = (float)((i * 53) % 160 - 80);
    char b[160];
    snprintf(b, sizeof b, "FAMILIARS_TEST.angle_of(%g, %g)", dx, dy);
    if ((int)num(b) != c_angle_of(dx, dy)) ok = false;
    int t = (i * 997) & 0xFFF, c = (i * 331) & 0xFFF, st = 32 << (i % 5);
    snprintf(b, sizeof b, "FAMILIARS_TEST.step_angle(%d, %d, %d)", t, c, st);
    if ((int)num(b) != c_step_angle(t, c, st)) ok = false;
  }
  CHECK(ok, "angles: angle_of and step_angle match familiars.h");
  CHECK(num("FAMILIARS_TEST.cooldown('faerie_cure_cooldown_1', 'faerie_cure_cooldown_max', 1)") == 12 &&
            num("FAMILIARS_TEST.cooldown('faerie_cure_cooldown_1', 'faerie_cure_cooldown_max', 9)") == 4 &&
            num("FAMILIARS_TEST.cooldown('faerie_heal_cooldown_1', 'faerie_heal_cooldown_max', 5)") == 32.5,
        "cooldowns: 12 -> 4 s cure, 45 -> 20 s heal by copies");
  ok = true;
  for (int move = 0; move < 2; move++)
    for (int age = 0; age < 140; age += 7) {
      char b[400];
      snprintf(b, sizeof b,
               "FT_F = {x = 120, y = 180, attack = {sword_move = '%s', facing_left = %s, sword_approach_angle = 17}} "
               "FT_P = FAMILIARS_TEST.sword_slash(FT_F, %d)",
               move ? "rush" : "circle", age % 2 ? "true" : "false", age);
      lua(b);
      float tx, ty;
      c_sword_tip(120, 180, age % 2, move, 17, age, &tx, &ty);
      if (fabs(num("FT_P.tip_x") - tx) > 1e-3 || fabs(num("FT_P.tip_y") - ty) > 1e-3) ok = false;
    }
  CHECK(ok, "sword_slash: the blade's tip matches familiars.h (circle and rush, both facings)");
  CHECK(num("FAMILIARS_TEST.remainder(370, 360)") == 10 && num("FAMILIARS_TEST.remainder(190, 360)") == -170 &&
            num("FAMILIARS_TEST.remainder(-190, 360)") == 170 && num("FAMILIARS_TEST.remainder(180, 360)") == 180,
        "remainder: remainderf's nearest multiple (ties to even)");
  // step_anim over the real steps: the Faerie's animations 14, 18, 4, 11, 15 for 400 ticks each
  CArt art;
  if (!c_read_art(g_dat, art)) { CHECK(false, "familiars.dat read for the step_anim reference"); return; }
  ok = true;
  for (int anim : {14, 18, 4, 11, 15, 41}) {
    CAnim ca;
    c_set_anim(art, ca, anim);
    char b[200];
    snprintf(b, sizeof b, "FT_A = FAMILIARS_TEST.new_anim() FAMILIARS_TEST.set_anim(FT_A, %d)", anim);
    lua(b);
    for (int t = 0; t < 400 && ok; t++) {
      if ((int)num("FT_A.anim") != ca.anim || (int)num("FT_A.step") != ca.step ||
          (int)num("FAMILIARS_TEST.part_frame(FT_A)") != (int)c_part_frame(art, ca))
        ok = false, printf("  step_anim %d differs at tick %d\n", anim, t);
      lua("FAMILIARS_TEST.step_anim(FT_A)");
      c_step_anim(art, ca);
    }
  }
  CHECK(ok, "step_anim: the Faerie's animations step as familiars.h over the art recipe's own steps");
}

// enemy 0x9000 + e with one hurt box at (x, y), half sizes hw, hh
static FakeE box(int e, double x, double y, double hw, double hh, uint8_t kind = 1, bool guard = false) {
  return FakeE{0x9000u + e, (float)(x - hw), (float)(y - hh), (float)(x + hw), (float)(y + hh), kind, guard, 1, false};
}
static void boxes(const std::vector<FakeE>& list) { g_enemies = list; }
static void fresh_stage() {
  {
    GameScope s(&g_ctx_tag, g_fake_base);
    ev_stage_end();
    ev_stage_start();
  }
  g_calls.clear(), g_made.clear(), g_cues.clear();
}

static void test_follow_and_draw() {
  install();
  run();
  if (!L()) return;
  players_reset();
  g_p[0].equip13 = kGhost, g_p[1].equip13 = kGhost, g_p[2].equip13 = kGhost;
  fresh_stage();
  frames(120);
  CHECK(has("familiars: Ghost on for player 0 (local), 1 card(s)") && has("familiars: Ghost on for player 1 (remote)"),
        "ghost: on for both Alucards (local and remote)");
  CHECK(!has("on for player 2"), "ghost: not for Soma holding the card (p.character, G9)");
  state_of(0);
  double gx = num("FT_S.x"), gy = num("FT_S.y");
  CHECK(fabs(gx - 82) < 12 && fabs(gy - 168) < 8, "ghost: follows behind Alucard at -18/-32 with the bob");
  collect(0);
  bool dr = g_drawn.size() == 1;
  if (dr) {
    const DrawCmd& c = g_drawn[0].c;
    dr = c.sprite == (uint32_t)kBodyAsset && c.frame >= 284 && c.frame < 292 && c.depth == 40000 && c.list == 5 &&
         c.scale_x == 1.5f && c.opacity >= 0.79f && c.opacity <= 1.0f;
  }
  CHECK(dr, "ghost draw: one frame of Alucard's body sprite (G1), depth 40000 and list 5 (G2), the body's scale");
  collect(2);
  CHECK(g_drawn.empty(), "ghost draw: none for Soma");
  collect(1);
  CHECK(g_drawn.size() == 1 && g_drawn[0].c.sprite == (uint32_t)kBodyAsset + 1, "ghost draw: the remote copy draws too");
  CHECK(g_made.empty(), "ghost: no target, no strike (no hurt boxes: G3 not built)");
  // card swap: the Bat, state reset
  g_p[0].equip13 = kBat;
  frames(30);
  CHECK(has("familiars: Bat on for player 0"), "swap: the Bat starts on a card change");
  collect(0);
  CHECK(g_drawn.size() == 1 && g_drawn[0].c.frame >= 305 && g_drawn[0].c.frame < 315 && g_drawn[0].c.flip == 1,
        "bat draw: its flight loop, mirrored (the disc's Bat faces left)");
  g_p[0].equip13 = kDemon;
  frames(30);
  collect(0);
  CHECK(g_drawn.size() == 1 && g_drawn[0].c.frame >= 315 && g_drawn[0].c.frame < 320, "demon draw: its flap frames");
  g_p[0].equip13 = kSword;
  frames(30);
  collect(0);
  CHECK(g_drawn.size() == 1 && g_drawn[0].c.frame == 332, "sword draw: the plain sword below max copies");
  // the card taken off: no draw
  g_p[0].equip13 = 0;
  frames(2);
  collect(0);
  CHECK(g_drawn.empty(), "off: no familiar without a card");
  // the Faerie: frames from the part map, wings
  g_p[0].equip13 = kFaerie;
  frames(60);
  collect(0);
  bool fr = !g_drawn.empty() && g_drawn.size() <= 2;
  for (auto& d : g_drawn) fr = fr && d.c.frame >= 335 && d.c.depth == 40000 && d.c.list == 5;
  CHECK(fr, "faerie draw: her figure (and wings) from the part map");
  // low HP: she flies over and uses; the Heal object from the skill factory (G7), once (45 s cooldown)
  g_p[0].hp = 50;
  frames(500);
  bool cast = g_casts.size() == 1;
  if (cast) {
    const ShotSpawn& r = g_casts[0].r;
    cast = g_casts[0].player == 0x1000 && r.kind == 8 && r.id == 2 && r.level == 0 && r.x == 100 && r.y == 200 && r.dir == 1;
  }
  CHECK(cast && count_of("familiars: Faerie cast Heal (level 1)") == 1 && healed(0x1000) == 0,
        "faerie: below 33 % HP she casts Charlotte's Heal once (G7: game kind 8, index 2, level 0, at Alucard, facing)");
  CHECK(std::find(g_cues.begin(), g_cues.end(), "SE_FM_0887") != g_cues.end(), "faerie: her heal voice line");
  // death: "oh no"
  g_cues.clear();
  g_p[0].hp = 0;
  frames(2);
  CHECK(std::find(g_cues.begin(), g_cues.end(), "SE_FM_0891") != g_cues.end(), "faerie: \"oh no\" when Alucard dies");
  g_p[0].hp = 100;
}

static void test_attacks() {
  install();
  run();
  if (!L()) return;
  players_reset();
  g_p[0].equip13 = kGhost, g_p[1].equip13 = kGhost;
  fresh_stage();
  boxes({box(77, 160, 180, 12, 20), box(78, 360, 180, 12, 20)});
  bool ring = false;
  for (int i = 0; i < 400; i++) {
    frame();
    collect(0);
    int orbs = 0;
    for (auto& d : g_drawn) orbs += d.c.frame == 304 && d.c.blend == 1 && d.c.depth == 40000 && d.c.list == 5;
    ring = ring || (orbs == 8 && g_drawn.size() == 9);
  }
  CHECK(ring, "ghost draw: the orb ring (8 additive orbs) before the strike");
  int mine = strikes_by(0x1000);
  CHECK(mine >= 2 && strikes_by(0x2000) == 0, "ghost: strikes from this machine's Alucard only (the remote copy none)");
  float want = c_power(1, 10, 40, 7);
  bool pw = mine > 0;
  for (auto& s : g_made)
    if (s.owner == 0x1000) pw = pw && s.power == want && s.hw == 16 && s.hh == 16 && s.key == 0 && fabsf(s.repeat - 0.25f) < 1e-6f;
  CHECK(pw, "ghost: power at 1 card with INT 7, reach 16, the familiars' key and quarter-second repeat");
  CHECK(has("familiars: Ghost target ") && has("familiars: Ghost attack ") && has(": 12 power"), "ghost: the compiled log lines");
  bool tg = mine > 0;
  for (auto& s : g_made)
    if (s.owner == 0x1000) tg = tg && s.target == 0x9000 + 77 && std::isinf(s.min_y);
  CHECK(tg, "ghost: every hit targets its enemy (G11: re-aimed at its box at prepare)");
  CHECK(std::find(g_cues.begin(), g_cues.end(), "SE_FM_06B0") != g_cues.end(), "ghost: the orb ring's glass shards");
  // soul steal from 8 cards (G8): a hit that took HP sends the game's orb from the enemy to Alucard; min(HP, 8) is
  // healed when the orb arrives (hod.exists false), after 180 ticks at most, or the next tick when no orb is made
  g_owned = 9;
  fresh_stage();
  boxes({box(77, 160, 180, 12, 20)});
  frames(10);
  frames(200);
  if (g_made.empty()) { CHECK(false, "soul steal: a strike to land"); return; }
  auto land = [](double hp) {
    GameScope s(&g_ctx_tag, g_fake_base);
    ev_obj_hit(0x1000, K_PLAYER, 0x9000 + 77, K_ENEMY, hp, 0, g_made.back().packed);
  };
  g_p[0].hp = 100;
  land(20);
  frames(3);
  bool orb = g_orb_made.size() == 1;
  if (orb) {
    const Orb& o = g_orb_made[0];
    orb = o.enemy == 0x9000 + 77 && o.player == 0x1000 && fabs(o.x - g_made.back().x) < 1e-3 && fabs(o.y - g_made.back().y) < 1e-3;
  }
  CHECK(orb, "soul steal: one orb from the struck enemy to this Alucard, from the strike's point (G8 hod.soul_orb)");
  frames(60);
  CHECK(healed(0x1000) == 0, "soul steal: no heal while the orb flies");
  g_cues.clear();
  if (!g_orb_made.empty()) orb_arrives(g_orb_made[0].object);
  frames(2);
  CHECK(healed(0x1000) == 8 && std::find(g_cues.begin(), g_cues.end(), "SE_FM_068E") != g_cues.end(),
        "soul steal: 8 HP through the game's recovery (hod.heal) when the orb arrives (hod.exists false), the heal cue");
  land(5);   // (an orb that never arrives: healed at 180 ticks)
  frames(150);
  CHECK(g_orb_made.size() == 2 && healed(0x1000) == 8, "soul steal: an orb still flying after 150 ticks: no heal yet");
  frames(40);
  CHECK(healed(0x1000) == 13, "soul steal: healed (5 HP) after 180 ticks however the orb does");
  auto restrike = []() {   // (a fresh strike to land: the mod forgets strikes 240 ticks old)
    size_t n = g_made.size();
    for (int i = 0; i < 400 && g_made.size() == n; i++) frame();
  };
  g_orbs = false;   // (the game makes no orb: healed the next tick)
  restrike();
  land(30);
  frames(3);
  CHECK(g_orb_made.size() == 2 && healed(0x1000) == 21, "soul steal: no orb made: 8 HP the next tick (familiars.h)");
  g_orbs = true;
  restrike();
  g_enemies[0].dead = true;   // (the enemy gone: no orb asked for)
  land(30);
  frames(3);
  CHECK(g_orb_made.size() == 2 && healed(0x1000) == 29, "soul steal: the enemy gone: no orb, 8 HP the next tick");
  g_owned = 1;
  // Bat, Demon, Sword
  struct A {
    uint32_t card;
    float lo, hi;
    int hw;
    const char* line;
  } as[] = {{kBat, 8, 30, 18, "familiars: Bat attack "},
            {kDemon, 14, 48, 26, ": 17 power, element 100"},
            {kSword, 12, 44, 15, ""}};
  for (auto& a : as) {
    g_p[0].equip13 = a.card, g_p[1].equip13 = 0;
    fresh_stage();
    boxes({box(77, 170, 195, 14, 24)});
    frames(400);
    bool ok = strikes_by(0x1000) >= 1;
    for (auto& s : g_made) ok = ok && s.power == c_power(1, a.lo, a.hi, 7) && s.hw == a.hw;
    CHECK(ok, a.card == kBat ? "bat: dives and strikes" : a.card == kDemon ? "demon: strikes" : "sword: swings and strikes");
    if (a.card != kSword) CHECK(has(a.line), a.line);
  }
  // the demon's elements in turn
  bool el = g_made.size() > 0;
  g_p[0].equip13 = kDemon;
  fresh_stage();
  boxes({box(77, 170, 195, 14, 24)});
  frames(900);
  el = g_made.size() >= 3 && g_made[0].elements == 0x100 && g_made[1].elements == 0x200 &&
       g_made[2].elements == 0x400;
  CHECK(el, "demon: fire, ice, lightning in turn");
  // a remote Alucard's Bat: no strike from this machine, but it banks away after its hit as the owner's does
  g_p[0].equip13 = 0, g_p[1].equip13 = kBat;
  fresh_stage();
  boxes({box(77, 370, 195, 14, 24)});
  bool banked = false;
  for (int i = 0; i < 400 && !banked; i++) {
    frame();
    state_of(1);
    banked = num("FT_S and FT_S.attack.struck") == 1;
  }
  CHECK(banked && g_made.empty(), "bat remote: struck (banks away) with no strike made on this machine");
  // a sword swing crosses two enemies: each once
  g_p[0].equip13 = kSword;
  fresh_stage();
  boxes({box(77, 160, 210, 10, 24), box(79, 190, 214, 10, 24)});
  // one swing's trail quads: drawn (solid, alpha in the colour) and the winding the game gets (its vertex i = the
  // mod's {0, 3, 2, 1}[i], y up) as familiars.h's: area >= 0. Returns whether every quad had that winding.
  bool trail = false;
  auto swing = [&]() {
    bool w = true;
    for (int i = 0; i < 300; i++) {
      frame();
      collect(0);
      for (auto& d : g_drawn)
        if (d.c.kind == 1 && d.c.frame == 334 && d.c.list == 5 && !d.v.empty() && d.v.size() % 4 == 0) {
          bool vok = true;
          for (auto& v : d.v) vok = vok && v.u == 0.5f && v.v == 0.5f && (v.color & 0xFFFFFF) == 0xFFFFFF && (v.color >> 24) > 0;
          trail = trail || vok;
          static const int kCorner[4] = {0, 3, 2, 1};
          for (size_t k = 0; k + 4 <= d.v.size(); k += 4) {
            double area = 0;
            for (int a = 0; a < 4; a++) {
              const QuadVert &p = d.v[k + kCorner[a]], &q = d.v[k + kCorner[(a + 1) % 4]];
              area += p.x * -q.y - -p.y * q.x;
            }
            w = w && area >= 0;
          }
        }
    }
    return w;
  };
  bool wound = swing();
  std::vector<StrikeReq> swung = g_made;
  lua("FAMILIARS_TEST.trail_order[2], FAMILIARS_TEST.trail_order[4] = 2, 4");   // (the old order 1, 2, 3, 4)
  fresh_stage();
  bool reversed_caught = !swing();
  lua("FAMILIARS_TEST.trail_order[2], FAMILIARS_TEST.trail_order[4] = 4, 2");
  g_made = swung;
  CHECK(reversed_caught, "sword draw: the winding check catches the reversed order (1, 2, 3, 4)");
  CHECK(trail, "sword draw: the trail as solid quads of the trail frame (draw_quads on the body sprite, alpha in the colour)");
  CHECK(trail && wound, "sword draw: the trail quads reach the game with familiars.h's winding");
  bool t77 = false, t79 = false;
  for (auto& s : g_made) t77 = t77 || s.target == 0x9000 + 77, t79 = t79 || s.target == 0x9000 + 79;
  CHECK(t77 && t79, "sword: one swing that crosses two enemies hits each of them (both targets)");
  // immune probe: two strikes without HP lost mark the box; it is then skipped (no strike for a while)
  g_p[0].equip13 = kGhost;
  fresh_stage();
  g_log.clear();
  boxes({box(77, 160, 180, 12, 20)});
  bool marked = false;
  for (int i = 0; i < 600 && !marked; i++) frame(), marked = has("takes no damage: skipped for a while");
  size_t before = g_made.size();
  frames(400);
  CHECK(marked && before >= 2 && g_made.size() == before,
        "probe: two ghost strikes that took no HP skip the box (no strike at it for the next 400 frames)");
}

// one Sword Brothers wheel against 32 enemies at `fps` (each frame runs 60/fps ticks): its strikes, its log line and
// the costliest frame's Lua instructions (the engine's budget peak line at stage end)
static void wheel(const uint32_t* seq, int fps, bool budget = true) {
  g_p[0].mp = 50;
  fresh_stage();
  std::vector<FakeE> list;
  for (int i = 0; i < 32; i++) {
    double a = i * 0.7, r = 60 + i * 18;
    list.push_back(box(100 + i, 100 + cos(a) * r, 160 + sin(a) * r * 0.5, 10, 18));
  }
  boxes(list);
  frames(5);
  for (int i = 0; i < 7; i++) g_p[0].held = seq[i], frame();
  g_p[0].held = 0;
  for (int i = 0; i < 500 * fps / 60; i++) frame(1.0 / fps);
  char what[160];
  snprintf(what, sizeof what, "brothers %d fps: the wheel finishes with the hit log", fps);
  CHECK(has("sword hits sent"), what);
  // (each wheel strike: aimed at its enemy's box, found when released, so made without a target and submitted at
  //  once, as familiars.h's hit(); the strikes per enemy are the queue's: one per crossing sword, 2 ticks apart)
  size_t brothers = 0, targeted = 0, outside = 0;
  std::vector<int> per(list.size(), 0);
  for (auto& s : g_made)
    if (s.repeat == 0 && s.key == -1) {
      brothers++;
      if (s.target) targeted++;
      int in = -1;
      for (size_t k = 0; k < list.size() && in < 0; k++)
        if (s.x >= list[k].x0 && s.x <= list[k].x1 && s.y >= list[k].y0 && s.y <= list[k].y1) in = (int)k;
      if (in < 0) outside++;
      else per[in]++;
    }
  int struck = 0, most = 0;
  for (int n : per) struck += n > 0, most = n > most ? n : most;
  snprintf(what, sizeof what, "brothers %d fps: the swords strike every one of the 32 enemies (repeat 0, no key)", fps);
  CHECK(struck == 32, what);
  snprintf(what, sizeof what, "brothers %d fps: every wheel strike is made at once at its enemy's box (no target, none outside)", fps);
  CHECK(targeted == 0 && outside == 0, what);
  unsigned sent = 0;
  size_t sl = g_log.rfind("Sword Brothers: ");
  if (sl != std::string::npos) sscanf(g_log.c_str() + sl, "Sword Brothers: %u sword hits sent", &sent);
  snprintf(what, sizeof what, "brothers %d fps: the strikes made are the log's \"sent\" (%zu)", fps, brothers);
  CHECK(sent == brothers && brothers > 0, what);
  printf("  %d fps: strikes per enemy: most %d, enemies struck %d\n", fps, most, struck);
  {
    GameScope s(&g_ctx_tag, g_fake_base);
    ev_stage_end();
  }
  size_t at = g_log.rfind("budget peak: owner=player 0");   // (this stage's: the wheel's)
  std::string peak = at == std::string::npos ? "" : g_log.substr(at, g_log.find('\n', at) - at);
  size_t bl = g_log.rfind("Sword Brothers: ");
  printf("  %d fps: %zu wheel strikes; %s\n    %s\n", fps, brothers,
         bl == std::string::npos ? "(no wheel log)" : g_log.substr(bl, g_log.find('\n', bl) - bl).c_str(),
         peak.empty() ? "(no budget peak line)" : peak.c_str());
  size_t lp = peak.find("lua=");
  long lua_n = lp == std::string::npos ? -1 : strtol(peak.c_str() + lp + 4, nullptr, 10);
  snprintf(what, sizeof what, "brothers %d fps: the costliest frame stays under 150,000 Lua instructions (plan 3.3)", fps);
  if (budget) CHECK(lua_n >= 0 && lua_n < 150000, what);
  g_log.clear();
}

static void test_brothers() {
  install();
  run();
  if (!L()) return;
  players_reset();
  g_p[0].equip13 = kSword, g_p[1].equip13 = kSword;
  fresh_stage();
  frames(10);
  // the combo, facing right: down, down-right, right, up-right, up, down, then X (one frame each)
  const uint32_t seq[] = {8, 8 | 2, 2, 4 | 2, 4, 8, 8 | 0x20};
  for (uint32_t h : seq) g_p[0].held = h, frame();
  g_p[0].held = 0;
  frames(2);
  CHECK(has("familiars: Sword Brothers cast for 30 MP (20 left)") && g_p[0].mp == 20, "brothers: the combo casts, 30 MP");
  size_t sent = 0;
  for (auto& c : g_calls) sent += c.fn == GF_SPAWN_EVENT && c.a[0] == 0x1000 && c.a[1] == 1 && c.a[2] == 11;
  CHECK(sent >= 1, "brothers: announced through the game's spawn event (hod.net, value = the copies)");
  CHECK(!has("familiars: online player 0 cast Sword Brothers"), "brothers: the caster's own net echo ignored");
  // the online path: messages from the remote Alucard (0x2000) as the spawn-event hook queues them
  {
    uint32_t mt = net_mod_tag(mod()->mod), bro = net_name_tag("brothers", 8), cop = net_name_tag("copies", 6);
    GameScope s(&g_ctx_tag, g_fake_base);
    ev_net_seen(0x2000, 9, mt, cop);
    ev_net_seen(0x2000, 5, mt, bro);
    ev_net_seen(0x2000, 500, mt, bro);   // (out of range: ignored)
  }
  frames(2);
  state_of(1);
  CHECK(has("familiars: online player 1 cast Sword Brothers") && count_of("online player 1 cast") == 1,
        "brothers online: a remote cast starts the wheel on its copy (a bad value ignored)");
  CHECK(num("FT_S.copies") == 5 && num("FT_S.brothers.step") >= 0, "brothers online: the remote copy uses the sent copies");
  CHECK(strikes_by(0x2000) == 0, "brothers online: the remote wheel makes no strike here");
  {
    GameScope s(&g_ctx_tag, g_fake_base);
    ev_net_seen(0x2000, 7, net_mod_tag(mod()->mod), net_name_tag("copies", 6));
  }
  frames(2);
  state_of(1);
  CHECK(num("FT_S.copies") == 7, "copies online: a remote owner's copies reach its copy");
  // too slow (31 frames between two steps): nothing
  g_p[0].mp = 50;
  fresh_stage();
  frames(5);
  g_p[0].held = 8, frame();
  g_p[0].held = 0;
  frames(31);
  for (uint32_t h : {8u | 2, 2u, 4u | 2, 4u, 8u, 8u | 0x20}) g_p[0].held = h, frame();
  g_p[0].held = 0;
  frames(2);
  CHECK(g_p[0].mp == 50, "brothers: a step after its 30 frames resets the combo");
  // MP short: refused
  g_p[0].mp = 10;
  for (uint32_t h : seq) g_p[0].held = h, frame();
  g_p[0].held = 0;
  frames(2);
  CHECK(g_p[0].mp == 10 && has("familiars: Sword Brothers: 30 MP needed, 10 left"), "brothers: refused below 30 MP");
  // the wheel against 32 enemies at 60, 30 and 15 fps (1, 2 and 4 ticks a frame): strikes, the log, the budget peak
  for (int fps : {60, 30, 15}) wheel(seq, fps);
  // the angular prefilter changes nothing: the same strikes, in the same order, with every box given to every sword
  wheel(seq, 30);
  std::vector<StrikeReq> with = g_made;
  lua("FAMILIARS_TEST.no_prefilter = true");
  wheel(seq, 30, false);   // (every box to every sword costs about 4x: no budget check)
  lua("FAMILIARS_TEST.no_prefilter = nil");
  bool same = with.size() == g_made.size() && !with.empty();
  for (size_t i = 0; same && i < with.size(); i++)
    same = with[i].x == g_made[i].x && with[i].y == g_made[i].y && with[i].power == g_made[i].power;
  CHECK(same, "brothers: the swords' angular prefilter gives the same strikes as testing every box");
  // the test switch (settings debug_no_wheel_strikes, true or 1): the wheel plays and finishes, no strike, one log line
  install("{\"debug_no_wheel_strikes\": true}");
  run();
  if (!L()) return;
  players_reset();
  g_p[0].equip13 = kSword, g_p[1].equip13 = kSword;
  g_p[0].mp = 50;
  fresh_stage();
  std::vector<FakeE> list;
  for (int i = 0; i < 32; i++) {
    double a = i * 0.7, r = 60 + i * 18;
    list.push_back(box(100 + i, 100 + cos(a) * r, 160 + sin(a) * r * 0.5, 10, 18));
  }
  boxes(list);
  frames(5);
  for (int i = 0; i < 7; i++) g_p[0].held = seq[i], frame();
  g_p[0].held = 0;
  for (int i = 0; i < 500; i++) frame();
  size_t wheel_strikes = 0;
  for (auto& st : g_made) wheel_strikes += st.repeat == 0 && st.key == -1;
  CHECK(has("Sword Brothers cast for 30 MP") && has("familiars: Sword Brothers: 0 sword hits sent") && wheel_strikes == 0 &&
            count_of("debug_no_wheel_strikes: this Sword Brothers wheel makes no strikes") == 1,
        "brothers debug_no_wheel_strikes: the wheel plays and ends with no strike (one log line)");
  g_log.clear();
}

// the Faerie's cure (G6) and Heal (G7, the G7b fallback), against familiars.h's faerie_act / faerie_heal
static void heal_ready(int index) {   // (her heal cooldown over: the next low-HP check acts)
  state_of(index);
  lua("FT_S.faerie.heal_cooldown = 0");
}
static void test_faerie() {
  install();
  run();
  if (!L()) return;
  players_reset();
  g_p[0].equip13 = kFaerie, g_p[1].equip13 = kFaerie;
  fresh_stage();
  frames(30);
  CHECK(calls_of(GF_HAS_STATUS, 0x1000) > 0 && calls_of(GF_HAS_STATUS, 0x2000) > 0 && calls_of(GF_HAS_STATUS, 0x3000) == 0,
        "faerie: asks both Alucards' statuses (G6 hod.has_status: any player), not Soma's");
  CHECK(calls_of(GF_CURE_STATUS, 0x1000) == 0 && g_casts.empty() && !has("Faerie cured"),
        "faerie: no status, full HP: nothing to do");
  // poison and stone on both Alucards
  g_status[0] = g_status[1] = 1 | 4;
  g_cues.clear();
  frames(500);
  CHECK(has("familiars: Faerie cured status 0") && has("familiars: Faerie cured status 2") && !has("cured status 1"),
        "cure: her log line for each status she saw (poison 0, stone 2)");
  CHECK(g_status[0] == 0 && calls_of(GF_CURE_STATUS, 0x1000) == 2,
        "cure: the Remedy call at p's drain for each status (G6 hod.cure_status)");
  CHECK(g_status[1] == 5 && calls_of(GF_CURE_STATUS, 0x2000) == 0, "cure: the remote Alucard's Faerie cures nothing");
  CHECK(std::find(g_cues.begin(), g_cues.end(), "SE_FM_0885") != g_cues.end(), "cure: her healing voice line");
  state_of(0);
  double cd = num("FT_S.faerie.cure_cooldown");
  CHECK(cd > 0 && cd <= 12, "cure: the cooldown starts (12 s at 1 card)");
  // the cooldown: a new status waits for it
  g_status[0] = 2;   // (curse)
  int before = calls_of(GF_CURE_STATUS, 0x1000);
  frames((int)(cd * 60) - 30);
  CHECK(calls_of(GF_CURE_STATUS, 0x1000) == before && g_status[0] == 2, "cure: none again before the cooldown ends");
  frames(600);
  CHECK(calls_of(GF_CURE_STATUS, 0x1000) == before + 1 && g_status[0] == 0 && has("Faerie cured status 1"),
        "cure: the curse cured once the cooldown allows");
  g_status[1] = 0;
  // the Heal: the factory makes nothing (resources not loaded): the skill power through the game's recovery (G7b)
  g_factory = false, g_power = -37.25;
  g_p[0].hp = 50, g_p[1].hp = 50;
  g_calls.clear(), g_casts.clear();
  heal_ready(0);
  frames(500);
  bool pw = false;
  for (auto& c : g_calls)
    if (c.fn == GF_SKILL_POWER) pw = c.a[0] == 8 && c.a[1] == 2 && c.a[2] == 0x1000 + 5 && c.a[3] == 0;
  CHECK(pw && !g_casts.empty() && g_casts[0].r.kind == 8, "heal fallback: the factory tried, then 82533878 (game kind 8, index 2, Alucard's handle, level 0)");
  CHECK(healed(0x1000) == 38 && has("familiars: Faerie: no Heal object (level 1); 38 HP through the game's recovery"),
        "heal fallback: ceil(37.25) = 38 HP (hod.heal), familiars.h's log line");
  CHECK(healed(0x2000) == 0 && calls_of(GF_SKILL_POWER, 0x2000) == 0, "heal: the remote Alucard's Faerie heals nothing");
  for (auto& c : g_casts) CHECK(c.player == 0x1000, "heal: only this machine's Alucard casts");
  // capped at max HP: 400 power from 50 of 200 gains 150
  g_power = -400;
  g_p[0].hp = 50;
  g_calls.clear();
  heal_ready(0);
  frames(500);
  CHECK(healed(0x1000) == 150 && has("; 150 HP through"), "heal fallback: gained up to max HP (150 of 400)");
  // no power (or not a heal): nothing
  g_power = std::nan(""), g_p[0].hp = 50;
  g_calls.clear();
  heal_ready(0);
  frames(500);
  CHECK(healed(0x1000) == 0, "heal fallback: no skill power, no heal");
  g_power = 12, g_calls.clear();   // (a positive power is no heal)
  heal_ready(0);
  frames(500);
  CHECK(healed(0x1000) == 0, "heal fallback: a positive power heals nothing");
  // 9 cards: level 8 (the skill's level 9), the cure cooldown 4 s and the heal's 20 s
  g_factory = true, g_owned = 9, g_casts.clear(), g_p[0].hp = 50;
  frames(70);   // (the copies follow the save within a second)
  heal_ready(0);
  frames(500);
  CHECK(!g_casts.empty() && g_casts.back().r.level == 8 && has("familiars: Faerie cast Heal (level 9)"),
        "heal: 9 cards cast at level 8 (shown as level 9), familiars.h's cap");
  state_of(0);
  double hc = num("FT_S.faerie.heal_cooldown");
  CHECK(hc > 20 - 500.0 / 60 && hc <= 20, "heal: the cooldown at 9 cards is 20 s (at 1 card 45)");
  g_owned = 1;
  g_p[0].hp = 100, g_p[1].hp = 100;
}

int main(int argc, char** argv) {
  setvbuf(stdout, nullptr, _IONBF, 0);
  if (argc < 5) {
    printf("usage: engine_test.exe <proof-familiars folder> <familiars.dat> <art.json> <scratch folder>\n");
    return 2;
  }
  g_proof = argv[1], g_dat = argv[2], g_art = argv[3], g_root = argv[4];
  CreateDirectoryA(g_root.c_str(), nullptr);
  thread_init();
  clock_calibrate();
  handles_init(g_handles, 1u << 16);
  g_game = {};
  g_game.call = &mock_call;
  g_game.field = &mock_field;
  g_game.set_mp = &mock_set_mp;
  g_game.players = &mock_players;
  g_game.stage_size = &mock_stage_size;
  g_game.sound = &mock_sound;
  g_game.strike = &mock_strike;
  g_game.guard_box = &mock_guard_box;
  g_game.nearest_enemy = &mock_nearest;
  g_game.enemy_field = &mock_enemy_field;
  g_game.enemy_boxes = &mock_enemy_boxes;
  g_game.owned = &mock_owned;
  g_game.cast_skill = &mock_cast_skill, g_game.soul_orb = &mock_soul_orb, g_game.object_kind = &mock_object_kind;
  players_reset();
  test_load();
  test_pure();
  test_follow_and_draw();
  test_attacks();
  test_faerie();
  test_brothers();
  printf("%d ok, %d failed\n", g_ok, g_fail);
  if (g_fail) printf("--- last engine log\n%s", g_log.c_str());
  return g_fail ? 1 : 0;
}
