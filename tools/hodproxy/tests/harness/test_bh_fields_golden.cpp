// A2 golden test (spec v0.30 G): the enemy and shot thunks of tools/hodproxy/features.h, copied verbatim by
// extract_features.py (out\a2_extract.inc, the names in golden\a2_*_names.txt), run on fake guest objects; every write
// they make through the guest write helpers (gc::wr / wrf, hubcore::wr8 / gcopy) is recorded per step, with the
// object-relative address, size and bytes, and compared with golden\a2_<n>_<fixture>.txt.
//   test_bh_fields_golden.exe            compare (the suite run_all runs)
//   test_bh_fields_golden.exe --record   write the golden files (only from the option code before spec v0.30)
// The golden files a2_1..8 were recorded from the options' code (poison_touch, floor_walker, no_collision_dying,
// hide_layers, no_corpses, the Bat sync, the legion_body / zombie_soul ends; df59267) before it was replaced by field
// lines; the new code, given each fixture's options as field lines (spec v0.30 F: translate() below), writes exactly
// the same. a2_9 (fixture 1 with a mismatched think: only the base lines) was written by hand. Then the refusals of
// spec B and the template match (a changed code word turns the template off).
// block_ok here answers "these bytes are readable" for any size. (The proxy's hubcore::block_ok refuses fewer than 4
// and more than 4096 bytes, so in the game floor_walker (0x44A8 bytes), no_collision_dying and sprite.ground (1 byte)
// and the hit absorb never wrote: these files record what the options were written to do.)
// Stubs: the template's own functions (s2, s3, s32, its think) and the mod's handlers write markers without recording,
// so the order of the proxy's writes around them is visible: s2 sets attributes 0x100; s32 sets the corpse mask 3;
// Legion's think sets the corpse mask to 0x10000 (its bits cleared, a marker bit left so `or` shows) and shows every layer; the Bat's think moves its sprite and syncs it; the mod's
// think moves the Bat's sprite; zombie_soul's update raises its limit by 0.5.
#include <windows.h>
#include <cmath>
#include <cstdarg>
#include <cstdio>
#include <atomic>
#include <cstring>
#include <algorithm>
#include <functional>
#include <string>
#include <vector>
#include "../../../../tools/hodproxy/behaviour/bh_thread.h"
#include "../../../../tools/hodproxy/behaviour/bh_game.h"
#include "../../../../tools/hodproxy/behaviour/bh_handles.h"   // (v0.45 hod.actors: the object kinds)
#include "../../../../tools/hodproxy/behaviour/bh_enemies.h"
#include "../../../../tools/hodproxy/behaviour/bh_enemy_templates.h"
#include "../../../../tools/hodproxy/gcfacts.h"   // (gamecore.h's fact rows: the mock gc:: reads them as the proxy does)

// --- fake guest memory ---------------------------------------------------------------------------------------------------
static std::vector<uint8_t> g_low(0x400000), g_slot(0x200000), g_exe(0x10000), g_exe2(0x10000), g_data(0x10000);
// (g_code: exe code whose words are checked: v0.45 small calls 0x82480000.., hod.hurtbox's call site 8244ADEC / 8244ADF0)
static std::vector<uint8_t> g_code(0x1A0000);
static const uint32_t kCode = 0x82440000u, kHbCode = 0x8244A000u;
static const uint32_t kSlot = 0x86000000u, kExe = 0x821D0000u;   // (g_exe: the exe's data tables, G7's widget tables)
static const uint32_t kExe2 = 0x821B0000u, kData = 0x82910000u;   // (menu_palette: a lookup constant; Character Select's manager)
static uint8_t* gp(uint32_t a, uint32_t n) {
  if (n == 0) return nullptr;
  if (a >= kExe && a - kExe < 0x10000 && n <= 0x10000 - (a - kExe)) return &g_exe[a - kExe];
  if (a >= kExe2 && a - kExe2 < 0x10000 && n <= 0x10000 - (a - kExe2)) return &g_exe2[a - kExe2];
  if (a >= kData && a - kData < 0x10000 && n <= 0x10000 - (a - kData)) return &g_data[a - kData];
  if (a >= 0x1000 && a < 0x400000 && n <= 0x400000 - a) return &g_low[a];
  if (a >= kSlot && a - kSlot < 0x200000 && n <= 0x200000 - (a - kSlot)) return &g_slot[a - kSlot];
  if (a >= kCode && a - kCode < 0x1A0000 && n <= 0x1A0000 - (a - kCode)) return &g_code[a - kCode];
  return nullptr;
}
static void put32(uint32_t a, uint32_t v) {
  if (uint8_t* p = gp(a, 4)) p[0] = (uint8_t)(v >> 24), p[1] = (uint8_t)(v >> 16), p[2] = (uint8_t)(v >> 8), p[3] = (uint8_t)v;
}
static uint32_t get32(uint32_t a) {
  uint8_t* p = gp(a, 4);
  return p ? (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | p[3] : 0;
}
static void putf(uint32_t a, float f) {
  uint32_t v;
  memcpy(&v, &f, 4);
  put32(a, v);
}
static float getf(uint32_t a) {
  uint32_t v = get32(a);
  float f;
  memcpy(&f, &v, 4);
  return f;
}
static void put8(uint32_t a, uint8_t v) {
  if (uint8_t* p = gp(a, 1)) *p = v;
}

// --- the write record ----------------------------------------------------------------------------------------------------
struct Block {
  const char* name;
  uint32_t base, size;
};
static std::vector<Block> g_blocks;
static std::string g_out;   // (the fixture's record)
static bool g_rec;
static void rec(uint32_t a, uint32_t n) {
  if (!g_rec) return;
  char line[256];
  const char* name = "?";
  uint32_t off = a;
  for (const Block& k : g_blocks)
    if (a >= k.base && a - k.base < k.size) name = k.name, off = a - k.base;
  int m = snprintf(line, sizeof line, "%s+0x%X %u ", name, (unsigned)off, (unsigned)n);
  uint8_t* p = gp(a, n);
  if (n <= 32) {
    for (uint32_t i = 0; i < n; i++) m += snprintf(line + m, sizeof line - m, "%02X", p ? p[i] : 0);
  } else {
    uint64_t h = 1469598103934665603ull;
    for (uint32_t i = 0; i < n; i++) h = (h ^ (p ? p[i] : 0)) * 1099511628211ull;
    snprintf(line + m, sizeof line - m, "fnv=%016llX", (unsigned long long)h);
  }
  g_out += line;
  g_out += "\n";
}

// --- what features.h calls ----------------------------------------------------------------------------------------------
struct Ctx {
  uint64_t r[32];
  uint64_t lr;   // (+0x100, as the proxy's context: behaviour_self_hp reads the return address there)
  double f1;
};
static uint64_t& reg(void* c, int n) { return ((Ctx*)c)->r[n]; }
static double& behaviour_f1(void* c) { return ((Ctx*)c)->f1; }
static void logf(const char* fmt, ...) {
  char buf[512];
  va_list ap;
  va_start(ap, fmt);
  vsnprintf(buf, sizeof buf, fmt, ap);
  va_end(ap);
  (void)buf;   // (log lines are not part of the record: the new code words them differently)
}
static bool behaviour_enemy_mod_off(int) { return false; }
// (v0.45 small calls: the stage hod.actors needs; the guest probe gok is the one below)
static bool g_stage_on = true;
static bool behaviour_game_stage_name(uint8_t*, char* out, size_t n) {
  if (g_stage_on && n) snprintf(out, n, "s");
  return g_stage_on;
}
// The real hubcore::block_ok answers false for n < 4 or n > 4096: each such call is counted (g_gate_bad). The old option
// code makes them (floor_walker 0x44A8, the 1-byte checks), so its files record intended writes; the new code must make
// none (a 1-byte field write gated by block_ok would be refused in the game while passing here): when golden\a2_names.txt
// does not start with the line "# old option code", any such call fails the run.
static int g_gate_bad;
// A probe of bytes that aren't there: in the game one caught access violation, for which the game's vectored crash
// logger writes a crash_*.txt (a player's 0.7.1 log: five per stage start, from behaviour_game_enemy_decl)
static int g_probe_miss;
namespace hubcore {
static bool block_ok(uint8_t*, uint32_t a, uint32_t n) {
  if (n < 4 || n > 4096) g_gate_bad++;
  if (!gp(a, n)) return g_probe_miss++, false;
  return true;
}
static uint8_t rd8(uint8_t*, uint32_t a) {
  uint8_t* p = gp(a, 1);
  return p ? *p : 0;
}
static uint16_t rd16(uint8_t*, uint32_t a) {
  uint8_t* p = gp(a, 2);
  return p ? (uint16_t)(p[0] << 8 | p[1]) : 0;
}
constexpr bool guest_object(uint32_t p) { return p >= 0x10000 && p < 0xE0000000u && !(p & 3); }
static bool off_limits(uint32_t a, uint32_t n) { return a < 0x1000 || (uint64_t)a + n > 0x100000000ull; }
static bool readable4(uint8_t*, uint32_t a) {   // (the guarded small-write check's probe)
  if (!gp(a, 4)) return g_probe_miss++, false;
  return true;
}
static void wr16(uint8_t*, uint32_t a, uint16_t v) {
  uint8_t* p = gp(a, 2);
  if (!p) return;
  p[0] = (uint8_t)(v >> 8), p[1] = (uint8_t)v;
  rec(a, 2);
}
static void wr8(uint8_t*, uint32_t a, uint8_t v) {
  if (!gp(a, 1)) return;
  put8(a, v);
  rec(a, 1);
}
static bool gcopy(uint8_t*, uint32_t dst, uint32_t src, uint32_t n) {
  uint8_t *d = gp(dst, n), *s = gp(src, n);
  if (!d || !s) return false;
  memmove(d, s, n);
  rec(dst, n);
  return true;
}
}  // namespace hubcore
namespace gc {
static uint32_t rd(uint8_t*, uint32_t a) { return get32(a); }
static float rdf(uint8_t*, uint32_t a) { return getf(a); }
static void wr(uint8_t*, uint32_t a, uint32_t v) {
  if (!gp(a, 4)) return;
  put32(a, v);
  rec(a, 4);
}
static void wrf(uint8_t*, uint32_t a, float f) {
  if (!gp(a, 4)) return;
  putf(a, f);
  rec(a, 4);
}
static uint32_t g_entity_handle, g_entity_obj;   // (menu_value_rows, hod.hurtbox's row: one handle -> object; none else)
static uint32_t entity_of(uint8_t*, uint32_t h) { return h && h == g_entity_handle ? g_entity_obj : 0; }
constexpr uint32_t kFnLocalPlayer = 0x8245CCE8;
static const uint32_t kEntityManager = 0x3E0000;   // (v0.45 hod.actors: the manager pointer's word, in g_low here)
// (behaviour_game_call's address table, gamecore.h / bh_gamefacts.h's values; the stage manager's word, in g_low here)
constexpr uint32_t kFnSpellPower = 0x82533878, kFnRecover = 0x8244E268, kFnAddMastery = 0x8245D008,
                   kFnIntTotal = 0x824526D0, kFnHearts = 0x8244E3C8, kFnFloorPush = 0x823C2D80, kFnWallLeft = 0x823C2468,
                   kFnWallRight = 0x823C2720, kFnSpawnEvent = 0x8244CA98;
static const uint32_t kStageManager = 0x3E0010;
// (bh_gamefacts.h's: the game object, here a fixed block or none; its save model and the inventory bytes in it)
constexpr uint32_t kSaveModel = 0x1018, kSaveInventory = 0x3E8;
static uint32_t g_game_obj = 0x340000;
static uint32_t game_object(uint8_t*) { return g_game_obj; }
static uint32_t save(uint8_t*) { return g_game_obj ? g_game_obj + kSaveModel : 0; }   // (bh_gamefacts.h's)
// (gamecore.h's fact accessors over the fake memory: the entity manager's and the stage world's slots are the words
//  above in g_low, the game object g_game_obj; every other global its real address (g_data holds 0x8291xxxx))
static uint32_t global(uint8_t* b, G g) {
  if (g == G::entity_manager) return get32(kEntityManager);
  if (g == G::stage_world) return get32(kStageManager);
  if (g == G::game_data) return g_game_obj;
  if (g == G::save) return save(b);
  const GlobalFact& x = kGlobalFacts[(int)g];
  return x.slot ? get32(x.addr) : x.addr;
}
static uint32_t get(uint8_t*, F f, uint32_t obj, uint32_t extra = 0) {
  const FieldFact& x = kFieldFacts[(int)f];
  uint32_t a = obj + x.at + extra;
  if (x.type == FactType::U8) return gp(a, 1) ? *gp(a, 1) : 0;
  if (x.type == FactType::U16) return gp(a, 2) ? (uint32_t)(gp(a, 2)[0] << 8 | gp(a, 2)[1]) : 0;
  return get32(a);
}
static float getf(uint8_t*, F f, uint32_t obj, uint32_t extra = 0) { return ::getf(obj + kFieldFacts[(int)f].at + extra); }
static void setf(uint8_t* b, F f, uint32_t obj, float v) { wrf(b, obj + kFieldFacts[(int)f].at, v); }
static void set(uint8_t* b, F f, uint32_t obj, uint32_t extra, uint32_t v) {
  const FieldFact& x = kFieldFacts[(int)f];
  uint32_t a = obj + x.at + extra;
  if (x.type != FactType::U8) return wr(b, a, v);
  if (uint8_t* q = gp(a, 1)) *q = (uint8_t)v, rec(a, 1);
}
static uint32_t addr_of(uint8_t*, F f, uint32_t obj) { return obj ? obj + kFieldFacts[(int)f].at : 0; }
static bool is_player(uint8_t* b, uint32_t o) { return (get(b, F::entity_kind, o) & 2) != 0; }
static bool is_enemy(uint8_t* b, uint32_t o) { return (get(b, F::entity_kind, o) & 4) != 0; }
static int32_t number(uint8_t* b, uint32_t p) { return (int32_t)get(b, F::player_number, p); }
static bool local(uint8_t* b, uint32_t owner) { return get(b, F::player_is_local, owner) == 1; }   // (gamecore.h's)
// (bh_art.h, for hod.menu_draw's game side: the resource manager and registry words in the fake memory; the art's
//  keep / lookup / draw recorded: each lookup answers 0x500000 + 0x100 x the art's index, a draw records its
//  arguments and the template copy's depth)
constexpr uint32_t kSpriteBytes = 192, kScrBytes = 0x280, kResourceManager = 0x3F0000, kResourceRegistry = 0x3F0004;
struct Art {
  std::atomic<bool> on;
  uint32_t frames, found_for, stage_for;
};
static std::string g_art_log;
static void art_keep(Art& a, void*, uint8_t*, uint32_t body, float, uint32_t stage) {
  char l[96];
  snprintf(l, sizeof l, "keep body %X stage %u\n", (unsigned)body, (unsigned)stage);
  g_art_log += l;
  a.found_for = get32(kResourceManager);
  a.stage_for = stage;
}
static uintptr_t g_art_base;   // (g_bh_art's address: the art's index)
static uint32_t art_resource(Art& a, void*, uint8_t*, uint32_t body) {
  char l[96];
  snprintf(l, sizeof l, "lookup body %X\n", (unsigned)body);
  g_art_log += l;
  return 0x500000 + 0x100 * (uint32_t)((&a - (const Art*)g_art_base));
}
static uint32_t art_resource_found(Art& a, void* c, uint8_t* b, uint32_t body, uint32_t stage) {   // (bh_art.h's gate)
  uint32_t manager = get32(kResourceManager);
  return manager && a.found_for == manager && a.stage_for == stage ? art_resource(a, c, b, body) : 0;
}
static uint32_t copy_draw(void*, uint8_t*, uint32_t scr, uint32_t body, uint32_t res, uint32_t frame, float x, float y,
                          float sx, float sy, float opacity, bool additive, float rotation, bool flip, uint32_t rgb,
                          int16_t pivot_x, int16_t pivot_y, float depth, uint32_t list, int palette_row) {
  char l[320];
  snprintf(l, sizeof l,
           "draw scr %X body %X (depth %g, list %u) res %X frame %u at %g %g scale %g %g opacity %g add %d angle %g "
           "flip %d rgb %06X pivot %d %d depth %g list %X row %d\n",
           (unsigned)scr, (unsigned)body, ::getf(body + 0x60), (unsigned)get32(body + 0x78), (unsigned)res,
           (unsigned)frame, x, y, sx, sy, opacity, (int)additive, rotation, (int)flip, (unsigned)rgb, (int)pivot_x,
           (int)pivot_y, depth, (unsigned)list, palette_row);
  g_art_log += l;
  return 0;
}

static uint32_t player_of(uint8_t* b, uint32_t owner) { return owner && is_player(b, owner) ? get(b, F::player_ctrl, owner) : 0; }
static uint32_t stats_of(uint8_t* b, uint32_t owner) {
  uint32_t p = player_of(b, owner);
  return p ? get(b, F::player_ctrl_stats, p) : 0;
}
static bool facing_left(uint8_t* b, uint32_t owner) {
  uint32_t p = player_of(b, owner);
  return p && get(b, F::player_ctrl_facing_left, p) == 1;
}
}  // namespace gc
static bool gok(uint8_t*, uint32_t a, uint32_t n, uint32_t = 4) { return gp(a, n) != nullptr; }   // (hodproxy.cpp's)

// The fixture's stand-ins for the template's own functions and the mod's handlers
struct Fixture;
static Fixture* g_fx;
static std::function<void(uint32_t fn)> g_module_fn;   // (hub::call of a module function)
// (hub::call of an exe function with its arguments: the answer and r3; unset = true, r3 untouched; body_equip)
static std::function<bool(uint32_t fn, const uint64_t* args, int n, uint64_t* r3)> g_call_hook;
namespace hub {
static int g_next_calls;   // (how many times a handler passed the call on to the rest of the chain)
static std::function<void()> g_next_hook;   // (optional: runs inside each next(), to see the state a handler set up)
struct Next {
  int hook, pos;
  void operator()(void*, uint8_t*) const {
    ++g_next_calls;
    if (g_next_hook) g_next_hook();
  }
};
constexpr uint32_t kRefused = 0xFFFFFFFFu;
static double g_call_f1 = -1;   // (the f1 the last hooked call was given; -1 none)
static std::function<double(uint32_t fn)> g_call_f1_ret;   // (optional: the f1 a hooked call answers, f1_out given)
static bool call(void*, uint8_t*, uint32_t guest, const uint64_t* args, int n, uint64_t* r3 = nullptr,
                 const double* f1_in = nullptr, double* f1_out = nullptr) {
  g_call_f1 = f1_in ? *f1_in : -1;
  if (g_call_f1_ret && f1_out) *f1_out = g_call_f1_ret(guest);
  if (g_call_hook) return g_call_hook(guest, args, n, r3);
  bool was = g_rec;
  g_rec = false;
  if (g_module_fn) g_module_fn(guest);
  g_rec = was;
  if (g_rec) {
    char line[64];
    snprintf(line, sizeof line, "call +0x%X\n", (unsigned)(guest >= kSlot ? (guest - kSlot) & 0xFFFFF : guest));
    g_out += line;
  }
  return true;
}
static uint32_t block(const char*, uint32_t, void*, uint8_t*) { return 0x380000; }
struct FrameByte {
  uint8_t off, value;
};
// (hub::call_ex: recorded by the test's hook; unset = false)
static std::function<bool(uint32_t fn, const uint64_t* args, int n, uint64_t* r3, const double* f1, const double* f2,
                          const FrameByte* frame, int nframe)>
    g_call_ex_hook;
static bool call_ex(void*, uint8_t*, uint32_t guest, const uint64_t* args, int n, uint64_t* r3, const double* f1_in,
                    const double* f2_in, const FrameByte* frame, int nframe) {
  return g_call_ex_hook && g_call_ex_hook(guest, args, n, r3, f1_in, f2_in, frame, nframe);
}
static uint32_t thunk(const char*, const char* name) {
  static const char* const names[] = {"enemy_think", "enemy_setup", "enemy_activate", "enemy_died", "enemy_bank",
                                      "shot_think", "shot_end_now"};
  for (int i = 0; i < 7; i++)
    if (!strcmp(name, names[i])) return 0x7F000010u + 0x10u * (uint32_t)i;
  return 0;
}
}  // namespace hub
static std::function<void()> g_mod_think;
static int g_dying_n;
static bool g_dying_beside;
namespace bh {
// (hod.hurt_self: the incoming-damage hook's engine calls, recorded; bh_handles.h's kinds)
static const uint8_t EV_HURT = 1;   // (ev_wants: subweapon_cost's mock below, true unless that test turns it off)
struct HurtSeen {
  uint32_t target, source, by;
  Kind sk;
  double amount;
  int n;
};
static HurtSeen g_hurt_seen;
static const uint32_t kStatusMask = 0xE000;   // (bh_api.h)
static bool ev_hurt(uint32_t target, Kind, uint32_t source, Kind sk, double* amount, uint32_t*, bool*, bool*,
                    uint32_t by, bool* = nullptr) {   // (the last: a damage rule's absorb, v0.47; never set here)
  g_hurt_seen = {target, source, by, sk, *amount, g_hurt_seen.n + 1};
  return false;
}
static void ev_obj_hit(uint32_t, Kind, uint32_t, Kind, float, uint32_t, uint32_t = 0) {}
static void ev_note_hurt(uint32_t, Kind) {}   // (damage rules' after_hit_seconds, v0.47)
// (G7's retained rows, bh_menutext.h: art 11 = "345{attack}", art 63 = "", none else)
static const int kMartialArts = 64, kMenuTextBytes = 16;
// (hod.anchor, bh_anchor.h: the held position; weapon_clip's per-player lookup, bh_weaponclip.h)
static bool g_anchor_on;
static bool anchor_take(uint32_t, double, float* x, float* y) {
  if (g_anchor_on) *x = 12.5f, *y = -4.0f;
  return g_anchor_on;
}
static uint32_t move_bits(float f) {
  uint32_t v;
  memcpy(&v, &f, 4);
  return v;
}
// (hod.item_text / hod.menu_footer rows, bh_menuitems.h: item 0x7D0 text 0x01020003, footer lv 3 mp hidden)
enum MenuItemKind : uint8_t { MI_TEXT = 1, MI_FOOTER };
static bool menu_item_get(uint8_t kind, uint32_t item, int32_t* a, int32_t* b) {
  if (item != 0x7D0) return false;
  if (kind == MI_TEXT) *a = 0x01020003;
  else *a = 3, *b = -1;
  return true;
}
// (hod.menu_value rows, bh_menuitems.h: any rows at all (g_mitems_n); character 3 gets str (word 7) set to 123 and
//  atk1 (word 4) + 10; any other character nothing. g_mv_char: the character the last apply was asked for)
static std::atomic<int> g_mitems_n{0};
static const int kMenuValueWords = 24;
static uint32_t g_mv_char;
static bool menu_value_apply(uint32_t character, float w[kMenuValueWords], uint32_t* touched) {
  g_mv_char = character, *touched = 0;
  if (character != 3) return false;
  w[7] = 123, w[4] += 10, *touched = 1u << 7 | 1u << 4;
  return true;
}
// (hod.item_name rows: item 0x7D0 the string row 5 "Chain Whip", item 0x7D1 the text id 0x00010005)
static const uint32_t kNameTextBase = 0xFFFF0000u;
static const int kMenuItemMax = 256, kItemNameBytes = 63;
static bool menu_item_name(uint32_t item, uint32_t* id) {
  if (item == 0x7D0) return *id = kNameTextBase | 5, true;
  if (item == 0x7D1) return *id = 0x00010005, true;
  return false;
}
static size_t menu_name_text(uint32_t row, char* out, size_t cap) {
  static const char kName[] = "Chain Whip";
  size_t n = row == 5 && cap >= sizeof kName ? sizeof kName - 1 : 0;
  memcpy(out, kName, n);
  out[n] = 0;
  return n;
}
// (hod.menu_palette, bh_menupal.h: seat 12's body "p_ch12" costume 3 -> row 40; the preview of seat 13 costume 0 ->
//  row 7; g_mp_live false: a stage runs / no row; seat 13 has rows, 14 none)
static bool g_mp_live = true;
static uint32_t mp_fnv1(const char* s) {
  uint32_t h = 0x811C9DC5u;
  for (; *s; s++) h = (h * 0x01000193u) ^ (uint8_t)*s;
  return h;
}
static bool menu_palette_on() { return true; }
static bool menu_palette_live() { return g_mp_live; }
static bool menu_palette_seat_set(int seat) { return seat == 13; }
static bool menu_palette_answer(uint32_t hash, int preview_seat, uint32_t costume, int* row) {
  if (!g_mp_live) return false;
  if (preview_seat == 13 && costume == 0) return *row = 7, true;
  if (preview_seat < 0 && hash == mp_fnv1("p_ch12") && costume == 3) return *row = 40, true;
  return false;
}
static bool menu_martial_text(int art, uint8_t glyph, char out[kMenuTextBytes + 1]) {
  if (art == 11) return out[0] = '3', out[1] = '4', out[2] = '5', out[3] = (char)glyph, out[4] = 0, true;
  if (art == 63) return out[0] = 0, true;
  return false;
}
// (hod.hurtbox, bh_hurtbox.h: the live table's answer for one player object)
enum HurtboxMode : uint8_t { HB_REPLACE = 0, HB_GROW = 1 };
struct HurtboxPick {
  uint8_t mode;
  bool has_crouch;
  float box[4], crouch[4];
};
static std::atomic<int> g_hurtbox_live{0};
static uint32_t g_hb_guest;
static HurtboxPick g_hb_pick;
static bool hurtbox_for(uint32_t guest, HurtboxPick* out) {
  if (!guest || guest != g_hb_guest) return false;
  *out = g_hb_pick;
  return true;
}
// (subweapon_cost's call site: ev_wants, the event's answer and what it was called with)
enum { EV_SUBWEAPON_COST = 1 };
static bool g_sc_wants = true;
static int g_sc_calls;
static uint32_t g_sc_player, g_sc_item, g_sc_cost_in, g_sc_answer;   // (answer: the cost to give back; 0xFFFFFFFF none)
static bool ev_wants(uint8_t) { return g_sc_wants; }
static int32_t owner_of_number(int32_t n) { return n; }
static bool ev_subweapon_cost(uint32_t player, int32_t, int32_t item, uint32_t* cost) {
  g_sc_calls++, g_sc_player = player, g_sc_item = (uint32_t)item, g_sc_cost_in = *cost;
  if (g_sc_answer == 0xFFFFFFFFu) return false;
  *cost = g_sc_answer;
  return true;
}
static int ev_enemy_dying(uint32_t, int, bool* beside) {
  if (beside) *beside = g_dying_beside;
  if (g_rec) g_out += "event dying\n";
  return g_dying_n;
}
static bool ev_enemy_think(uint32_t, int, double) {
  bool was = g_rec;
  g_rec = false;
  if (g_mod_think) g_mod_think();
  g_rec = was;
  if (g_rec) g_out += "event think\n";
  return true;
}
static bool ev_shot_think(uint32_t, int, double) {
  if (g_rec) g_out += "event shot_think\n";
  return true;
}
// (shot_path, WASM_LOADTIME_COMPILE.md 16: x = 10 t, y = 5; g_path_off: no answer)
static bool g_path_off;
static double g_path_t;
static bool ev_pure_path(int, double t, double* dx, double* dy) {
  if (g_path_off) return false;
  g_path_t = t;
  *dx = 10 * t, *dy = 5;
  return true;
}
// (hod.menu_draw, bh_menudraw.h / bh_draw_api.h: the rows the menu's draw is given, a copy of bh_menudraw.h's struct)
static const int kMaxSprites = 255, kMenuDrawMax = 64, kMenuDrawNameBytes = 31;
enum MenuScreen : uint8_t { MS_SELECT = 0, MS_EQUIP, MS_823E6340, MS_823F4090, MS_82434480, MS_8243A600, MS_MARTIAL };
struct Mod;
struct MenuDrawRow {
  const Mod* mod;
  uint8_t screen;
  char name[kMenuDrawNameBytes + 1];
  int16_t sprite;
  uint16_t frame;
  float x, y, scale_x, scale_y, angle, opacity, depth;
  uint32_t tint;
  int16_t pivot_x, pivot_y;
  int16_t palette;
  uint8_t blend, flip;
};
static std::atomic<int> g_mdraw_n{0};
static std::vector<MenuDrawRow> g_md_rows;
static bool g_md_busy;   // (a writer holds the table: the snapshot answers -1)
static int menu_draw_snapshot(int screen, MenuDrawRow* out, int cap) {
  if (g_md_busy) return -1;
  int n = 0;
  for (const MenuDrawRow& r : g_md_rows)
    if (r.screen == screen && n < cap) out[n++] = r;
  return n;
}
static int g_ready[kMaxSprites];   // (sprite_set_ready's last answer: 1 ready, 0 not, -1 never told)
static void sprite_set_ready(int i, bool ready) {
  if (i >= 0 && i < kMaxSprites) g_ready[i] = ready ? 1 : 0;
}
// (menu_column, bh_character.h char_menu_as: seat 13 as Soma (1), seat 14 as Alucard (2), the others none)
static const int kFirstHostSeat = 12, kMaxHostChars = 4;
static std::atomic<bool> g_menucol_any{true};
static int char_menu_as(int seat) { return seat == 13 ? 1 : seat == 14 ? 2 : 0; }
}  // namespace bh
static uint32_t ld32(uint8_t*, uint32_t a) { return get32(a); }

#include "../../../../tools/hodproxy/enemysync.h"   // (behaviour_enemy_sync: offline, the role stays offline)
// (the martial launcher's host-seat answer, charhost.h: the ctrl at 0x3A0000 is a host seat whose `commands` answer
//  command 0 with type 10, art 9; every other ctrl gets the stock query)
static bool behaviour_martial_host(uint8_t*, uint32_t ctrl, int32_t cmd, int32_t* ty, int32_t* art) {
  if (ctrl != 0x3A0000 || cmd != 0) return false;
  return *ty = 10, *art = 9, true;
}
// (charhost.h's stock-command-into-a-script-slot test: the host ctrl's command g_slot_cmd starts a script slot)
static int g_slot_cmd = -1;
static bool behaviour_martial_slot(uint8_t*, uint32_t ctrl, int32_t cmd) { return ctrl == 0x3A0000 && cmd == g_slot_cmd; }
static bh::Kind behaviour_kind(uint8_t* b, uint32_t obj);   // (features.h declares it before hod.actors' walk)
static int g_cancelled_asks;
static bool behaviour_cancelled_hit(uint8_t*, uint32_t) { return ++g_cancelled_asks, false; }
// (v0.47 option keys: the heal path of the incoming-damage hook; heals pass unchanged, no Nathan collider)
static bool behaviour_heal_rules(uint32_t, double*) { return true; }
static bool behaviour_nathan_collider(uint8_t*, uint32_t) { return false; }
#include "../../../../tools/hodproxy/srwwait.h"   // (the art lock's bounded wait, features.h g_bh_art_wait)
#include "out/a2_extract.inc"

// (features.h makes g_bh_art and g_bh_art_res at boot, n = the sprites the mods asked for: the tests' own n)
static void art_table(int n) {
  static gc::Art arts[8];
  g_bh_art = arts;
  g_bh_art_res.assign((size_t)n, 0u);
}

// --- fixtures -----------------------------------------------------------------------------------------------------------
static int g_ok, g_fail;
static bool g_record;
static Ctx g_ctx;
static uint8_t* const B = nullptr;   // (the helpers above ignore the base)
static const uint32_t kStandin = 0x100000, kObj = 0x120000, kSprite = 0x130000, kLayers = 0x140000;
static const uint32_t kWrapper = 0x200000, kShotObj = 0x210000, kShotSlot = kSlot + 0x100000;

static const bhtmpl::EnemyTemplateGen* tmpl_row(const char* name) {
  for (int i = 0; i < bhtmpl::kNumTemplates; i++)
    if (!strcmp(bhtmpl::kTemplates[i].name, name)) return &bhtmpl::kTemplates[i];
  return nullptr;
}
static void reset_state() {
  memset(g_bh_enemy_copy, 0, sizeof g_bh_enemy_copy);
  memset(g_bh_enemy_map, 0, sizeof g_bh_enemy_map);
  memset(g_bh_shot_map, 0, sizeof g_bh_shot_map);
  memset(g_low.data(), 0, g_low.size());
  memset(g_slot.data(), 0, g_slot.size());
  g_blocks.clear();
  g_module_fn = nullptr;
  g_mod_think = nullptr;
  g_out.clear();
  bh::g_nenemy_decls = 0;
}
// Spec v0.30 F: the Mod Loader's translation of the five old option names into field lines, in its order
// (poison_touch, floor_walker, no_collision_dying, no_corpses, hide_layers); other options stay options
using Opts = std::vector<std::pair<const char*, const char*>>;
static std::vector<std::string> translate(const Opts& opts, Opts* rest) {
  std::vector<std::string> out;
  const char *poison = nullptr, *walker = nullptr, *coll = nullptr, *corpses = nullptr, *layers = nullptr;
  for (auto& o : opts) {
    if (!strcmp(o.first, "poison_touch")) poison = o.second;
    else if (!strcmp(o.first, "floor_walker")) walker = o.second;
    else if (!strcmp(o.first, "no_collision_dying")) coll = o.second;
    else if (!strcmp(o.first, "no_corpses")) corpses = o.second;
    else if (!strcmp(o.first, "hide_layers")) layers = o.second;
    else rest->push_back(o);
  }
  if (poison) out.push_back("setup attributes or 0x4000");
  if (walker) {
    std::string n = *walker ? walker : "8";
    for (const char* l : {"setup collision_on set 1", "setup floor_probe set [1,1,1,1]", "setup sensor_x set 12", "setup sensor_y set 0",
                          "setup body_top set -34", "setup body_left set -8", "setup body_right set -14"})
      out.push_back(l);
    out.push_back("setup floor_sensor set " + n);
    for (const char* l : {"setup collision_mask set 0x24012", "setup collision_mask2 set 0", "setup body_bottom set -14", "setup sprite.ground set 1"})
      out.push_back(l);
  }
  if (coll) out.push_back("death_start collision_on set 0");
  if (corpses) out.push_back("died corpse_mask or 0x1FF"), out.push_back("death_beside corpse_mask or 0x1FF");
  if (layers) {
    std::string r = layers;
    std::string ab = r.substr(0, r.find('-')) + ".." + r.substr(r.find('-') + 1);
    out.push_back("activate layer[0].shown set 1");
    out.push_back("activate layer[" + ab + "].shown set 0");
    out.push_back("death_beside:after layer[0].shown set 1");
    out.push_back("death_beside:after layer[" + ab + "].shown set 0");
  }
  return out;
}
// One declaration from option lines and the field lines of their translation (the real parsers); its clone's vtable at
// slot + vt_rva, whose think slot (s7, or s9 for a shot) points at slot + think (think_words written there); mismatch:
// the think at another place
static bool declare(const char* id, uint32_t slot, bool shot, bool instead, const Opts& opts, const char* tmpl, uint32_t vt_rva,
                    bool mismatch = false) {
  bh::EnemyDecl& d = bh::g_enemy_decls[bh::g_nenemy_decls];
  memset(&d, 0, sizeof d);
  snprintf(d.id, sizeof d.id, "%s", id);
  d.slot = slot, d.shot = shot, d.instead = instead;
  char why[128] = "";
  Opts rest;
  std::vector<std::string> lines = translate(opts, &rest);
  for (auto& o : rest)
    if (!bh::enemy_option_parse(&d.o, o.first, o.second, why, sizeof why, shot)) return printf("FAIL option: %s\n", why), false;
  if (!bh::enemy_options_check(d.o, why, sizeof why)) return printf("FAIL options: %s\n", why), false;
  for (auto& l : lines)
    if (!bh::enemy_field_add(&d, l.c_str(), why, sizeof why)) return printf("FAIL field %s: %s\n", l.c_str(), why), false;
  bh::g_nenemy_decls++;
  const bhtmpl::EnemyTemplateGen* t = tmpl_row(tmpl);
  uint32_t think = t->think + (mismatch ? 0x40 : 0), vt = slot + vt_rva;
  uint32_t slots = shot ? t->vt_slots : kBhVtSlots;   // (a shot's whole vtable: 356 slots on the DLL shot modules)
  for (uint32_t i = 0; i < slots; i++) put32(vt + 4 * i, slot + 0x10000 + 4 * i);
  put32(vt + 4 * slots, 0);   // (the word after it: no code pointer, behaviour_vt_fits)
  put32(vt + (shot ? kBhShotUpdateAt : kBhThinkAt), slot + think);
  if (!strcmp(tmpl, "zombie_soul")) put32(vt + 4 * 16, slot + 0x12038);   // (its end_now slot, s16)
  for (int i = 0; i < 8; i++) put32(slot + t->think + 4 * i, t->words[i]);
  g_blocks.push_back({shot ? "vt" : "vt", vt, 4 * slots + 4});
  g_blocks.push_back({"copies", 0x380000, kBhEnemyBlock});
  return true;
}
static void fill(uint32_t a, uint32_t n, const char* name) {
  memset(gp(a, n), 0xA5, n);
  g_blocks.push_back({name, a, n});
}
// An enemy: the stand-in (its module object at +62424, enemy flag +8 bit 4, dying byte +466), the module object
static void enemy_objects(uint32_t vt, bool sprite, bool layers) {
  fill(kObj, 0x4600, "obj");
  fill(kSprite, 0x100, "sprite");
  fill(kLayers, 0x84 * 31, "layers");
  g_blocks.push_back({"standin", kStandin, 0x10000});
  put32(kStandin + kBhModuleObjAt, kObj);
  put32(kStandin + 8, 4);
  put8(kStandin + 466, 0);
  put32(kObj, vt);
  put8(kObj + 64, 0);
  put32(kObj + 0x2B8, sprite ? kSprite : 0);
  put32(kObj + 0x2C8, layers ? kLayers : 0);
  for (uint32_t i = 0; i < 8; i++) put8(kSprite + 0x40 + i, (uint8_t)(0x30 + i));
}
static void step(const char* label, const std::function<void()>& fn) {
  g_out += std::string("-- ") + label + "\n";
  g_rec = true;
  fn();
  g_rec = false;
}
static void finish(const char* file) {
  std::string path = std::string("golden\\") + file;
  if (g_record) {
    FILE* f = fopen(path.c_str(), "wb");
    if (!f) return printf("FAIL cannot write %s\n", path.c_str()), void(g_fail++);
    fwrite(g_out.data(), 1, g_out.size(), f);
    fclose(f);
    printf("recorded %s (%zu bytes)\n", path.c_str(), g_out.size());
    g_ok++;
    return;
  }
  std::string want;
  if (FILE* f = fopen(path.c_str(), "rb")) {
    char buf[4096];
    size_t n;
    while ((n = fread(buf, 1, sizeof buf, f)) > 0) want.append(buf, n);
    fclose(f);
  }
  if (want == g_out) {
    g_ok++;
    return;
  }
  g_fail++;
  if (getenv("A2_DUMP"))   // (the record it made, beside the golden file, to compare by hand)
    if (FILE* f = fopen((path + ".got").c_str(), "wb")) fwrite(g_out.data(), 1, g_out.size(), f), fclose(f);
  size_t i = 0;
  while (i < want.size() && i < g_out.size() && want[i] == g_out[i]) i++;
  size_t ls = want.rfind('\n', i ? i - 1 : 0);
  ls = ls == std::string::npos ? 0 : ls + 1;
  printf("FAIL %s differs at byte %zu:\n  want: %s\n  got:  %s\n", file, i, want.substr(ls, want.find('\n', ls) - ls).c_str(),
         g_out.substr(ls, g_out.find('\n', ls) - ls).c_str());
}
static void think(const char* label) {
  step(label, [] {
    g_ctx.r[3] = kObj;
    g_ctx.f1 = 1.0 / 60;
    behaviour_enemy_think(&g_ctx, B);
  });
}
static void made() {
  step("made", [] {
    g_ctx.r[3] = kStandin;
    behaviour_standin_made(hub::Next{0, 0}, &g_ctx, B);
  });
}
static void die() { put8(kStandin + 466, 1); }
// The Bat's module functions: s2 sets attributes 0x100; its think moves the sprite and syncs it (BatSpriteSync); the
// mod's think moves the sprite too (as the game moves the body the sprite follows)
static int g_tick;
static void bat_world(uint32_t slot) {
  g_tick = 0;
  g_module_fn = [slot](uint32_t fn) {
    if (fn == slot + 0x10000 + 4 * 2) put32(kObj + 0x1DC, 0x100);   // (its own s2)
    if (fn == slot + 0x117E8 || fn == slot + 0x117E8 + 0x40) {       // (its think)
      for (uint32_t i = 0; i < 8; i++) put8(kSprite + 0x40 + i, (uint8_t)(0x80 + g_tick + i));
      memcpy(gp(kSprite + 0xC4, 8), gp(kSprite + 0x40, 8), 8);
      g_tick++;
    }
  };
  g_mod_think = [] {
    if (get32(kObj + 0x2B8))
      for (uint32_t i = 0; i < 8; i++) put8(kSprite + 0x40 + i, (uint8_t)(0x10 + g_tick + i));
    g_tick++;
  };
}
// Bat, instead: poison_touch, floor_walker (8), no_collision_dying (mismatch: its think is not the template's;
// sprite: its sprite pointer set)
static void fixture_bat_instead(const char* file, bool sprite, bool mismatch) {
  reset_state();
  if (!declare("bomber", kSlot, false, true, {{"template", "bat"}, {"poison_touch", ""}, {"floor_walker", ""}, {"no_collision_dying", ""}},
               "bat", 0x1D90, mismatch))
    return void(g_fail++);
  enemy_objects(kSlot + 0x1D90, sprite, false);
  bat_world(kSlot);
  made();
  step("s2", [] {
    g_ctx.r[3] = kObj;
    behaviour_enemy_setup(&g_ctx, B);
  });
  think("think 1 (first)");
  think("think 2");
  think("think 3");
  die();
  g_dying_n = 3, g_dying_beside = false;
  think("think 4 (death start, sequence 1/3)");
  think("think 5 (sequence 2/3)");
  think("think 6 (sequence 3/3)");
  think("think 7 (dying, after)");
  finish(file);
}
static void fixture_bat_beside(const char* file, bool seq_beside) {
  reset_state();
  if (!declare("walker", kSlot, false, false, {{"template", "bat"}, {"floor_walker", "20"}}, "bat", 0x1D90)) return void(g_fail++);
  enemy_objects(kSlot + 0x1D90, true, false);
  bat_world(kSlot);
  made();
  step("s2", [] {
    g_ctx.r[3] = kObj;
    behaviour_enemy_setup(&g_ctx, B);
  });
  think("think 1 (first)");
  think("think 2");
  die();
  g_dying_n = 3, g_dying_beside = seq_beside;
  think("think 3 (death start, sequence 1/3)");
  think("think 4 (sequence 2/3)");
  think("think 5 (sequence 3/3)");
  think("think 6 (dying, after)");
  finish(file);
}
// Legion: s32 sets the corpse mask 3; its think clears the corpse mask and shows every layer
static void legion_world(uint32_t slot) {
  g_module_fn = [slot](uint32_t fn) {
    if (fn == slot + 0x10000 + 4 * 32) put32(kObj + 0x44C4, 3);   // (its own s32)
    if (fn == slot + 0x12548) {
      put32(kObj + 0x44C4, 0x10000);
      for (uint32_t k = 0; k < 31; k++) put8(kLayers + 0x84 * k + 0x29, 1);
    }
  };
  g_mod_think = nullptr;
}
static void fixture_legion(const char* file, const char* range, bool corpses, bool seq_beside = true) {
  reset_state();
  std::vector<std::pair<const char*, const char*>> o = {{"template", "legion"}, {"hide_layers", range}};
  if (corpses) o.push_back({"no_corpses", ""});
  if (!declare("cerberus", kSlot, false, false, o, "legion", 0x1E60)) return void(g_fail++);
  enemy_objects(kSlot + 0x1E60, false, true);
  legion_world(kSlot);
  made();
  step("s3", [] {
    g_ctx.r[3] = kObj;
    behaviour_enemy_activate(&g_ctx, B);
  });
  think("think 1 (first)");
  if (corpses)
    step("s32", [] {
      g_ctx.r[3] = kObj;
      g_ctx.r[4] = 0x150000;
      behaviour_enemy_died(&g_ctx, B);
    });
  die();
  g_dying_n = 3, g_dying_beside = seq_beside;
  think("think 2 (death start, sequence 1/3)");
  think("think 3 (sequence 2/3)");
  think("think 4 (sequence 3/3)");
  think("think 5 (dying, after)");
  think("think 6 (dying, after)");
  finish(file);
}
// Shots: legion_body end and die, zombie_soul end over 3 thinks; reads before and after
static void shot_objects(uint32_t vt, uint32_t state_at, int32_t state) {
  fill(kShotObj, 0x400, "obj");
  g_blocks.push_back({"wrapper", kWrapper, kBhShotWrapperBytes});
  put32(kWrapper + 8, 0x08);
  put32(kWrapper + kBhShotModuleAt, kShotObj);
  put32(kShotObj, vt);
  putf(kShotObj + 0x64, 100.0f);
  putf(kShotObj + 0x68, -50.0f);
  put32(kShotObj + 0x23C, (uint32_t)-10);
  put32(kShotObj + 0x240, 0);
  put32(kShotObj + state_at, (uint32_t)state);
}
static void reads(const char* label) {
  step(label, [] {
    // (spec v0.30 D: state, dir, wall_left, wall_right are catalogued names now, read by field code)
    uint8_t t = 0;
    const struct {
      const char* name;
      int f;
    } kF[] = {{"state", bh::tmpl_field_code("state", 5, true, &t)}, {"dir", bh::tmpl_field_code("dir", 3, true, &t)},
              {"wall_left", bh::tmpl_field_code("wall_left", 9, true, &t)},
              {"wall_right", bh::tmpl_field_code("wall_right", 10, true, &t)}, {"vx", bh::SF_VX}, {"vy", bh::SF_VY}};
    for (auto& f : kF) {
      double v = 0;
      char line[96];
      if (behaviour_game_shot_field(B, kWrapper, f.f, &v)) snprintf(line, sizeof line, "read %s = %.9g\n", f.name, v);
      else snprintf(line, sizeof line, "read %s = nil\n", f.name);
      g_out += line;
    }
  });
}
static void shot_think(const char* label) {
  step(label, [] {
    g_ctx.r[3] = kShotObj;
    g_ctx.f1 = 1.0 / 60;
    behaviour_shot_think(&g_ctx, B);
  });
}
static void shot_made() {
  step("made", [] {
    g_ctx.r[3] = kWrapper;
    behaviour_shot_made(hub::Next{0, 0}, &g_ctx, B);
  });
}
static void shot_end(double x) {
  char label[32];
  snprintf(label, sizeof label, "shot_end(%g)", x);
  step(label, [x] {
    bool ok = behaviour_game_shot_op(B, kWrapper, bh::SO_END, x, 0);
    g_out += ok ? "returns true\n" : "returns false\n";
  });
}
static void fixture_shots() {
  reset_state();
  // legion_body, end
  if (!declare("body", kShotSlot, true, false, {{"template", "legion_body"}}, "legion_body", 0x1D88)) return void(g_fail++);
  g_module_fn = nullptr;
  g_out += "== legion_body end\n";
  shot_objects(kShotSlot + 0x1D88, 0x324, 1);
  shot_made();
  reads("reads before");
  shot_think("think 1");
  shot_end(0);
  shot_think("think 2 (end)");
  shot_think("think 3");
  reads("reads after");
  // legion_body, die (a new object of the same declaration)
  g_out += "== legion_body die\n";
  memset(g_bh_shot_map, 0, sizeof g_bh_shot_map);
  shot_objects(kShotSlot + 0x1D88, 0x324, 1);
  shot_made();
  shot_end(1);
  shot_think("think 1 (die)");
  reads("reads after");
  // zombie_soul, end over 3 thinks; its update raises its limit by 0.5
  std::string kept = g_out;
  reset_state();
  g_out = kept;
  if (!declare("soul", kShotSlot, true, false, {{"template", "zombie_soul"}}, "zombie_soul", 0x1D90)) return void(g_fail++);
  g_module_fn = [](uint32_t fn) {
    if (fn == kShotSlot + 0x11D38) putf(kShotObj + 0x32C, getf(kShotObj + 0x32C) + 0.5f);
  };
  g_out += "== zombie_soul end\n";
  shot_objects(kShotSlot + 0x1D90, 0x318, 3);
  putf(kShotObj + 0x320, 5.0f);
  putf(kShotObj + 0x324, -2.0f);
  putf(kShotObj + 0x32C, 40.0f);
  shot_made();
  reads("reads before");
  shot_end(1);
  shot_end(0);
  shot_think("think 1 (end)");
  shot_think("think 2 (end)");
  shot_think("think 3 (end)");
  reads("reads after");
  finish("a2_6_shots.txt");
}

// Spec B refusals (the line and its enemy refused, the reason given) and the template match
static void check(bool ok, const char* what) {
  if (ok) g_ok++;
  else g_fail++, printf("FAIL %s\n", what);
}
// s.level (SF_LEVEL): the module's +0x204; while it is 0 (before the shot's first update, B-proxy-shot-level-zero-
// before-update) the wrapper's +0x9E, where the registry constructor 8248E1C8 keeps the factory's level
static void shot_level_reads() {
  reset_state();
  if (!declare("soul", kShotSlot, true, false, {{"template", "zombie_soul"}}, "zombie_soul", 0x1D90)) return void(g_fail++);
  shot_objects(kShotSlot + 0x1D90, 0x318, 3);
  shot_made();
  auto level = [](double* v) { return behaviour_game_shot_field(B, kWrapper, bh::SF_LEVEL, v); };
  double v = -1;
  put8(kShotObj + 0x204, 0), put8(kWrapper + 0x9E, 3);
  check(level(&v) && v == 3, "level before the first update: the wrapper's +0x9E (3)");
  put8(kShotObj + 0x204, 3);
  check(level(&v) && v == 3, "level after the push: the module's +0x204 (3)");
  put8(kShotObj + 0x204, 2);
  check(level(&v) && v == 2, "a module value wins over the wrapper's (2)");
  put8(kShotObj + 0x204, 0), put8(kWrapper + 0x9E, 0);
  check(level(&v) && v == 0, "level 0 in both: 0");
  put32(kWrapper + kBhShotModuleAt, 0);
  check(!level(&v), "no module object: nil");
}
static void refuse(const char* tmpl, bool shot, const char* line, const char* want) {
  bh::EnemyDecl d;
  memset(&d, 0, sizeof d);
  d.shot = shot;
  char why[160] = "";
  if (tmpl) check(bh::enemy_option_parse(&d.o, "template", tmpl, why, sizeof why, shot), "template option");
  bool ok = bh::enemy_field_add(&d, line, why, sizeof why);
  if (!ok && strstr(why, want)) return void(g_ok++);
  g_fail++;
  printf("FAIL field '%s' (template %s): %s, '%s' (want a refusal with '%s')\n", line, tmpl ? tmpl : "-", ok ? "accepted" : "refused",
         why, want);
}
// The vtable copies cover the whole vtable (2026-12-01, the scripted CotM crash: a shot deleted through slot 355 of a
// 309-slot copy called 0): every template's vt_slots fits its copy; a shot copy's slot 355 is the module's own; a
// vtable longer than its template says gets no copy (the object keeps its own vtable)
static void vt_copies() {
  for (int i = 0; i < bhtmpl::kNumTemplates; i++) {
    const bhtmpl::EnemyTemplateGen& t = bhtmpl::kTemplates[i];
    if (t.kind == bhtmpl::TK_SHOT)
      check(t.vt_slots >= 1 && t.vt_slots <= kBhShotVtMax && t.end_now < t.vt_slots, "vt: a shot template's vtable fits its copy");
    if (t.kind == bhtmpl::TK_ENEMY) check(t.vt_slots == kBhVtSlots, "vt: an enemy template's vtable is the enemy copy's 309 slots");
  }
  bool rec = g_rec;
  g_rec = false;
  uint32_t vt = kShotSlot + 0x1D88;
  for (int pass = 0; pass < 2; pass++) {
    reset_state();
    if (!declare("body", kShotSlot, true, false, {{"template", "legion_body"}}, "legion_body", 0x1D88)) return void(g_fail++);
    if (pass == 1) put32(vt + 4 * 356, kShotSlot + 0x20000);   // (one more code pointer after: vt_slots too small)
    g_module_fn = nullptr;
    shot_objects(vt, 0x324, 1);
    g_ctx.r[3] = kWrapper;
    behaviour_shot_made(hub::Next{0, 0}, &g_ctx, B);
    uint32_t copy = gc::rd(B, kShotObj);
    if (pass == 0)
      check(copy != vt && gc::rd(B, copy + 4 * 355) == gc::rd(B, vt + 4 * 355) && gc::rd(B, copy + 4 * 355) != 0 &&
                gc::rd(B, copy + 4 * 310) == gc::rd(B, vt + 4 * 310),
            "vt: a shot copy's slots 310 and 355 (the deleting destructor) are the module's own");
    else
      check(copy == vt, "vt: a vtable longer than the template's vt_slots gets no copy (the object keeps its own)");
  }
  g_rec = rec;
}
static void refusals() {
  refuse("bat", false, "setup no_such set 1", "unknown field");
  refuse("bat", false, "setup collision_on poke 1", "op 'poke'");
  refuse(nullptr, false, "setup floor_probe set 1", "needs option template");
  refuse("bat", false, "activate layer[0].shown set 1", "not a field of template bat");
  refuse("bat", false, "setup collision_on set 256", "does not fit u8");
  refuse("bat", false, "setup attributes set -1", "does not fit u32");
  refuse("bat", false, "setup floor_probe set [1,1,1]", "3 values for a run of 4");
  refuse("bat", false, "setup floor_probe[4] set 1", "no element 4");
  refuse("legion", false, "activate layer[0..31].shown set 1", "index out of 0..30");
  refuse("legion", false, "activate layer.shown set 1", "array field");
  refuse("bat", false, "setup:before collision_on set 1", "takes no :before/:after");
  refuse("legion", false, "died:middle corpse_mask or 1", "suffix 'middle'");
  refuse("bat", false, "after_think sprite.drawn_pos copy sensor_x", "not the same type and count");
  refuse("bat", false, "setup sensor_x copy sensor_y 1", "refused at setup and activate");
  refuse("bat", false, "setup sensor_x or 1", "for integer fields");
  refuse("bat", false, "never collision_on set 1", "moment 'never'");
  refuse("legion_body", true, "setup vel_x set 0", "field lines are for enemy lines");
  {
    bh::EnemyDecl d;
    memset(&d, 0, sizeof d);
    char why[160] = "";
    for (int i = 0; i < 32; i++) bh::enemy_field_add(&d, "setup collision_on set 1", why, sizeof why);
    check(d.nfields == 32 && !bh::enemy_field_add(&d, "setup collision_on set 1", why, sizeof why) && strstr(why, "more than 32"),
          "the 33rd field line is refused");
  }
  for (const char* o : {"poison_touch", "floor_walker", "no_collision_dying", "hide_layers", "no_corpses"}) {
    bh::EnemyOptions eo{};
    char why[160] = "";
    char msg[96];
    snprintf(msg, sizeof msg, "option %s refuses with 'use field lines'", o);
    check(!bh::enemy_option_parse(&eo, o, "", why, sizeof why, false) && strstr(why, "use field lines (spec v0.30)"), msg);
  }
  {   // (accepted forms: a run's list, a range, a suffix, copy with k at a moment that runs once, hex and negatives)
    bh::EnemyDecl d;
    memset(&d, 0, sizeof d);
    char why[160] = "";
    check(bh::enemy_option_parse(&d.o, "template", "legion", why, sizeof why, false), "template legion");
    check(bh::enemy_field_add(&d, "death_beside:after layer[1..30].shown set 0", why, sizeof why) && d.fields[0].first == 1 &&
              d.fields[0].last == 30 && d.fields[0].side == bhtmpl::FS_AFTER && d.fields[0].moment == bhtmpl::FM_DEATH_BESIDE,
          "a range with a suffix");
    check(bh::enemy_field_add(&d, "died corpse_mask clear 0x1FF", why, sizeof why) && d.fields[1].op == bhtmpl::FOP_CLEAR &&
              d.fields[1].vals[0] == 0x1FF,
          "clear with a hex value");
    bh::EnemyDecl e;
    memset(&e, 0, sizeof e);
    check(bh::enemy_option_parse(&e.o, "template", "bat", why, sizeof why, false) &&
              bh::enemy_field_add(&e, "death_start sensor_x copy sensor_y -1.5", why, sizeof why) && e.fields[0].nvals == 1 &&
              e.fields[0].vals[0] == -1.5 && bh::enemy_field_add(&e, "setup floor_probe set [1,0,1,255]", why, sizeof why) &&
              e.fields[1].nvals == 4 && e.fields[1].vals[3] == 255,
          "copy with k, a run's list");
  }
  // reads: catalogued names and their forms
  uint8_t t = 0;
  check(bh::tmpl_field_code("floor_probe[2]", 14, false, &t) == bh::kTmplFieldCode + 6 * 64 + 2 && t == 2, "read code floor_probe[2]");
  check(bh::tmpl_field_code("layer[30].shown", 15, false, &t) >= 0 && bh::tmpl_field_code("layer[31].shown", 15, false, &t) < 0,
        "read code of an array element");
  check(bh::tmpl_field_code("layer.shown", 11, false, &t) < 0 && bh::tmpl_field_code("nope", 4, false, &t) < 0 &&
            bh::tmpl_field_code("state", 5, false, &t) < 0,
        "read codes refused: an array without index, an unknown name, a shot name on an enemy");
  check(bh::tmpl_field_code("state", 5, true, &t) == bh::kTmplFieldCode + 21 * 64, "read code state: its first row (legion_body's)");
  // the template match: a changed code word turns the template off (its lines don't run, its reads are nil)
  reset_state();
  if (!declare("bomber", kSlot, false, true, {{"template", "bat"}, {"poison_touch", ""}}, "bat", 0x1D90)) return void(g_fail++);
  put32(kSlot + 0x117E8 + 8, 0x60000000);   // (a nop where the template has a store)
  enemy_objects(kSlot + 0x1D90, true, false);
  made();
  check(g_bh_enemy_copy[0].copy && !g_bh_enemy_copy[0].tmpl_ok, "a clone whose think's words differ does not match");
  reset_state();
  if (!declare("bomber", kSlot, false, true, {{"template", "bat"}}, "bat", 0x1D90)) return void(g_fail++);
  enemy_objects(kSlot + 0x1D90, true, false);
  made();
  check(g_bh_enemy_copy[0].tmpl_ok, "the same clone with the template's words matches");
  // enemy reads (spec D) through the bridge's enemy field read: after the setup lines, the catalogued names
  {
    const char* setup_lines[] = {"setup floor_probe set [1,2,3,4]", "setup sensor_x set 12", "setup sprite.ground set 7",
                                 "setup attributes or 0x4000"};
    char why[160] = "";
    for (const char* l : setup_lines) check(bh::enemy_field_add(&bh::g_enemy_decls[0], l, why, sizeof why), l);
    g_ctx.r[3] = kObj;
    behaviour_enemy_setup(&g_ctx, B);
    put32(kStandin + 8, 4);
    uint8_t t = 0;
    auto rd = [&](const char* n, double* v) { return behaviour_game_enemy_field(B, kStandin, bh::tmpl_field_code(n, strlen(n), false, &t), v); };
    double v1 = 0, v2 = 0, v3 = 0, v4 = 0, v5 = 0;
    check(rd("floor_probe[2]", &v1) && v1 == 3 && rd("floor_probe", &v2) && v2 == 1 && rd("sensor_x", &v3) && v3 == 12 &&
              rd("sprite.ground", &v4) && v4 == 7 && rd("attributes", &v5) && v5 == (double)(0x4000 | get32(kObj + 0x1DC)),
          "enemy reads: an element, a run's first, an f32, a field behind a pointer, a base field");
    check(get32(kObj + 0x1DC) & 0x4000, "the setup lines wrote");
    double v = 0;
    check(!rd("layer[0].shown", &v), "enemy reads: another template's field is nil");
    put32(kObj + 0x2B8, 0);
    check(!rd("sprite.ground", &v), "enemy reads: a field behind a 0 pointer is nil");
    g_bh_enemy_copy[0].tmpl_ok = false;
    check(!rd("sensor_x", &v) && rd("attributes", &v), "enemy reads: a mismatch makes template fields nil, base fields stay");
  }
  g_out.clear();
}

// body_override's frame check (features.h behaviour_body_frames / _frame_drawn, 823D1660's reading): the resource's
// count at *(res+0x38), entries at *(res+0x44), an entry's part count at +41 (unaligned u16)
static void body_frames() {
  const uint32_t res = 0x300000, sec = 0x301000, tab = 0x302000, e10 = 0x303000, e11 = 0x303100;
  put32(res + 0x38, sec), put32(res + 0x44, tab);
  put8(sec, 425 >> 8), put8(sec + 1, 425 & 0xFF);   // (Soma's p_soma.opd: 425 frames)
  put32(tab + 4 * 10, e10), put32(tab + 4 * 11, e11), put32(tab + 4 * 12, 0);
  put8(e10 + 41, 0), put8(e10 + 42, 2);   // (two parts)
  put8(e11 + 41, 0), put8(e11 + 42, 0);   // (an empty frame)
  int bad = g_gate_bad;
  check(behaviour_body_frames(B, res) == 425, "body frames: the count at *(res+0x38) (425)");
  check(behaviour_body_frames(B, 0) == 0 && behaviour_body_frames(B, 0x310000) == 0, "body frames: no resource / no section -> 0");
  check(behaviour_body_frame_drawn(B, res, 10), "body frames: an entry with parts is drawn");
  check(!behaviour_body_frame_drawn(B, res, 11) && !behaviour_body_frame_drawn(B, res, 12),
        "body frames: an empty entry or none is not");
  check(g_gate_bad == bad, "body frames: every block_ok size is one the game takes (4 or more)");
}

// B-online-midstage-abilities (features.h behaviour_net_resend_*): a script's change marks this machine's player
// (one slot per local player); the player's update then sends the game's type-2 block 8245F528(player) once, only in
// a net game (8243F6D0), at most once a second per player and not in a stage's first 2 s (the last change kept for a
// later frame), and drops a mark from another stage. Markers: hod.equip and hod.modify_item (give and take)
static void net_resend() {
  const uint32_t p = 0x320000, p2 = 0x328000, q = 0x324000, eq = 0x321000;
  put32(p + 8, 2), put32(p + 0x930, 1), put32(p + 0x9C8, eq), put32(p + 0x938, 0);
  put32(p2 + 8, 2), put32(p2 + 0x930, 1), put32(p2 + 0x9C8, eq), put32(p2 + 0x938, 1);
  put32(q + 8, 2), put32(q + 0x930, 0), put32(q + 0x9C8, eq);
  std::vector<uint32_t> calls, sent;
  uint64_t online = 1;
  g_call_hook = [&](uint32_t fn, const uint64_t* args, int n, uint64_t* r3) {
    calls.push_back(fn);
    if (fn == 0x8245F528 && n == 1) sent.push_back((uint32_t)args[0]);
    if (r3) *r3 = fn == 0x8243F6D0 ? online : fn == 0x8245A000 || fn == 0x8245A400 ? 1 : fn == 0x823C9800 ? 9 : 0;
    return true;
  };
  auto marked = [](uint32_t who) {
    BehaviourNetResend* x = behaviour_net_resend_slot(who, false);
    return x && x->marked.load();
  };
  auto clear = [] {
    for (auto& x : g_bh_net_resend) x.owner.store(0), x.gen.store(0), x.marked.store(false), x.last.store(0);
  };
  auto settle = [] {   // (the stage's first 2 s over)
    g_bh_net_stage_gen.store(bh::g_stage_gen.load()), g_bh_net_stage_t.store(GetTickCount64() - 5000);
  };
  clear();
  settle();
  behaviour_net_resend_flush(nullptr, B, p);
  check(calls.empty(), "resend: nothing marked: no call");
  behaviour_net_resend_mark(B, q);
  check(!marked(q), "resend: a remote copy is never marked");
  uint64_t r3 = 0;
  check(behaviour_equip(nullptr, B, p, 12, 13, 0x6D9, &r3) && marked(p), "resend: hod.equip marks this machine's player");
  calls.clear();
  behaviour_net_resend_flush(nullptr, B, q);
  check(calls.empty() && marked(p), "resend: another player's update leaves the mark");
  behaviour_net_resend_flush(nullptr, B, p);
  check(sent.size() == 1 && sent[0] == p && calls.size() == 2 && calls[0] == 0x8243F6D0 && !marked(p),
        "resend: online: the net test, then 8245F528(player), mark cleared");
  behaviour_net_resend_mark(B, p);
  calls.clear();
  behaviour_net_resend_flush(nullptr, B, p);
  check(calls.empty() && sent.size() == 1 && marked(p), "resend: within a second: not yet, the mark kept");
  behaviour_net_resend_mark(B, p2);   // (a second local player in that second: its own slot and clock)
  behaviour_net_resend_flush(nullptr, B, p2);
  check(sent.size() == 2 && sent[1] == p2 && marked(p) && !marked(p2), "resend: two local players: neither mark lost");
  behaviour_net_resend_slot(p, false)->last.store(GetTickCount64() - 1500);
  behaviour_net_resend_flush(nullptr, B, p);
  check(sent.size() == 3 && sent[2] == p && !marked(p), "resend: a second later: the kept change goes");
  online = 0;
  behaviour_net_resend_slot(p, false)->last.store(0);
  behaviour_net_resend_mark(B, p);
  calls.clear();
  behaviour_net_resend_flush(nullptr, B, p);
  check(sent.size() == 3 && calls.size() == 1 && calls[0] == 0x8243F6D0 && !marked(p),
        "resend: offline: no send, the mark dropped");
  online = 1;
  behaviour_net_resend_mark(B, p);
  bh::g_stage_gen.fetch_add(1);
  calls.clear();
  behaviour_net_resend_flush(nullptr, B, p);
  check(calls.empty() && sent.size() == 3 && !marked(p), "resend: a mark from another stage: dropped, no call");
  behaviour_net_resend_mark(B, p);   // (this stage's first flush above started its 2 s)
  behaviour_net_resend_flush(nullptr, B, p);
  check(sent.size() == 3 && marked(p), "resend: a stage's first 2 s: held, the mark kept");
  settle();
  behaviour_net_resend_flush(nullptr, B, p);
  check(sent.size() == 4 && !marked(p), "resend: after the first 2 s: sent");
  // hod.modify_item marks on a give and on a take (the save count byte at game +0x1018 +0x3E8 + item, >> 4)
  clear();
  settle();
  const uint32_t item = 0x6D9;
  uint32_t game = gc::game_object(B);
  if (game && gp(game + gc::kSaveModel + gc::kSaveInventory + item, 1)) {
    put32(p + 0x9CC, 0x322000);
    uint8_t* cnt = gp(game + gc::kSaveModel + gc::kSaveInventory + item, 1);
    *cnt = 0x10;
    r3 = 0;
    check(behaviour_modify_item(nullptr, B, p, 12, item, 1, &r3) && r3 == 1 && marked(p), "resend: modify_item give marks");
    clear();
    settle();
    *cnt = 0x20;
    r3 = 0;
    check(behaviour_modify_item(nullptr, B, p, 12, item, -1, &r3) && r3 == 1 && marked(p), "resend: modify_item take marks");
  } else {
    check(false, "resend: no fake game object for modify_item");
  }
  clear();
  g_call_hook = nullptr;
}

// hod.equip's game side (features.h behaviour_equip, DSS G2): the equip menu's commit, call by call: 822248A8 for item
// 0 (the slot's default), the check 8245A000(character, item, slot), the setter 8245A400(equipment, item, slot)
static void equip_menu_calls() {
  const uint32_t p = 0x320000, eq = 0x321000;
  put32(p + 8, 2), put32(p + 0x930, 1), put32(p + 0x9C8, eq);
  struct C {
    uint32_t fn;
    uint64_t a[4];
    int n;
  };
  std::vector<C> calls;
  uint64_t refuse = 0, dflt = 172;   // (822248A8: 172 for slots 0-1)
  g_call_hook = [&](uint32_t fn, const uint64_t* args, int n, uint64_t* r3) {
    C c = {fn, {}, n};
    for (int i = 0; i < n && i < 4; i++) c.a[i] = args[i];
    calls.push_back(c);
    if (r3) *r3 = fn == 0x822248A8 ? dflt : fn == 0x8245A000 ? (args[1] == refuse ? 0 : 1) : fn == 0x8245A400 ? 1 : 0;
    return true;
  };
  uint64_t r3 = 9;
  bool ok = behaviour_equip(nullptr, B, p, 12, 13, 0x6D9, &r3);
  check(ok && r3 == 1 && calls.size() == 2 && calls[0].fn == 0x8245A000 && calls[0].n == 3 && calls[0].a[0] == 12 &&
            calls[0].a[1] == 0x6D9 && calls[0].a[2] == 13 && calls[1].fn == 0x8245A400 && calls[1].n == 3 &&
            calls[1].a[0] == eq && calls[1].a[1] == 0x6D9 && calls[1].a[2] == 13,
        "equip: the check (character, item, slot), then the setter (equipment, item, slot)");
  calls.clear(), r3 = 9;
  ok = behaviour_equip(nullptr, B, p, 12, 1, 0, &r3);
  check(ok && r3 == 1 && calls.size() == 2 && calls[0].fn == 0x822248A8 && calls[0].n == 2 && calls[0].a[0] == 12 &&
            calls[0].a[1] == 1 && calls[1].fn == 0x8245A400 && calls[1].a[1] == 172 && calls[1].a[2] == 1,
        "equip: item 0 sets the slot's default (822248A8(character, slot)) without the check, as the menu's remove");
  calls.clear(), r3 = 9, refuse = 0x999;
  ok = behaviour_equip(nullptr, B, p, 12, 13, 0x999, &r3);
  check(ok && r3 == 0 && calls.size() == 1, "equip: the check's refusal: no setter, r3 0");
  calls.clear(), r3 = 9;
  put32(p + 0x930, 0);
  check(!behaviour_equip(nullptr, B, p, 12, 13, 0x6D9, &r3) && r3 == 0 && calls.empty(), "equip: a remote copy: no call");
  put32(p + 0x930, 1);
  check(!behaviour_equip(nullptr, B, p, 0, 13, 0x6D9, &r3) && !behaviour_equip(nullptr, B, p, 16, 13, 0x6D9, &r3) &&
            !behaviour_equip(nullptr, B, p, 12, 15, 0x6D9, &r3) && !behaviour_equip(nullptr, B, p, 12, 13, 0x208B, &r3) &&
            calls.empty(),
        "equip: character 1-15, slot 0-14, item up to 8330");
  put32(p + 0x9C8, 0);
  check(!behaviour_equip(nullptr, B, p, 12, 13, 0x6D9, &r3) && calls.empty(), "equip: no equipment object: no call");
  put32(p + 8, 0), put32(p + 0x9C8, eq);
  check(!behaviour_equip(nullptr, B, p, 12, 13, 0x6D9, &r3) && calls.empty(), "equip: not a player object: no call");
  dflt = 0x208B, put32(p + 8, 2);
  check(!behaviour_equip(nullptr, B, p, 12, 1, 0, &r3) && calls.size() == 1, "equip: a default past 8330: nothing set");
  // slot 14 (B-proxy-equip-consumable-no-count): the menu's commit writes the save's per-character count byte, the
  // copies owned, before the setter (which copies it into equipment +76 for a consumable); 0 on a remove
  const uint32_t save = gc::g_game_obj + gc::kSaveModel, potion = 0x1E52, per_char = save + 12984 + 11;
  uint8_t seen = 0xEE;
  g_call_hook = [&](uint32_t fn, const uint64_t* args, int n, uint64_t* r3) {
    C c = {fn, {}, n};
    for (int i = 0; i < n && i < 4; i++) c.a[i] = args[i];
    calls.push_back(c);
    if (fn == 0x8245A400) seen = g_low[per_char];
    if (r3) *r3 = fn == 0x822248A8 ? 0 : 1;
    return true;
  };
  dflt = 0, calls.clear(), r3 = 9;
  g_low[save + gc::kSaveInventory + potion] = 0x23, put8(per_char, 0), put8(per_char - 1, 0x55), put8(per_char + 1, 0x66);
  ok = behaviour_equip(nullptr, B, p, 12, 14, potion, &r3);
  check(ok && r3 == 1 && calls.size() == 2 && calls[1].fn == 0x8245A400 && calls[1].a[2] == 14 && seen == 2 &&
            g_low[per_char] == 2 && g_low[per_char - 1] == 0x55 && g_low[per_char + 1] == 0x66,
        "equip: slot 14: the character's count byte = the copies owned (2), written before the setter");
  calls.clear(), seen = 0xEE;
  ok = behaviour_equip(nullptr, B, p, 12, 14, 0, &r3);
  check(ok && calls.size() == 2 && calls[1].fn == 0x8245A400 && calls[1].a[1] == 0 && seen == 0 && g_low[per_char] == 0,
        "equip: slot 14 remove: the count byte 0 before the setter");
  calls.clear(), put8(per_char, 7);
  ok = behaviour_equip(nullptr, B, p, 12, 13, potion, &r3);
  check(ok && g_low[per_char] == 7, "equip: other slots leave the count byte");
  gc::g_game_obj = 0, calls.clear();
  check(!behaviour_equip(nullptr, B, p, 12, 14, potion, &r3) && calls.size() == 1 && calls[0].fn == 0x8245A000,
        "equip: slot 14 without a game object: no setter");
  gc::g_game_obj = 0x340000, g_low[save + gc::kSaveInventory + potion] = 0;
  g_call_hook = nullptr;
}

// hod.modify_item's game side (features.h behaviour_modify_item): the maximum 823C9800, the chest's give 82459050 (n
// clamped to the room), the consumable's take 82459188 (n at most the copies), the stats refresh 8245ABE8; a take to 0
// unequips: slot 14 by the consumable's path (+76, the per-character count byte and slot-14 word, 8245A7D0), slots 0-13
// by the menu's remove (822248A8, 8245A400)
static void grant_calls() {
  const uint32_t p = 0x330000, eq = 0x331000, inv = 0x332000, item = 0x38, ch = 12;
  const uint32_t save = gc::g_game_obj + gc::kSaveModel, count_at = save + gc::kSaveInventory + item;
  const uint32_t per_char = save + 12984 + (ch - 1), slot14 = save + 0x28 + (ch - 1) * 60 + 56;
  put32(p + 8, 2), put32(p + 0x930, 1), put32(p + 0x9C8, eq), put32(p + 0x9CC, inv);
  struct C {
    uint32_t fn;
    uint64_t a[4];
    int n;
  };
  std::vector<C> calls;
  uint64_t max = 9;
  auto count = [&]() { return (int)(g_low[count_at] >> 4); };
  auto set_count = [&](int k) { g_low[count_at] = (uint8_t)(k << 4 | (k ? 3 : 0)); };
  g_call_hook = [&](uint32_t fn, const uint64_t* args, int n, uint64_t* r3) {
    C c = {fn, {}, n};
    for (int i = 0; i < n && i < 4; i++) c.a[i] = args[i];
    calls.push_back(c);
    uint64_t r = 0;
    if (fn == 0x823C9800) r = max;
    else if (fn == 0x82459050) set_count((std::min)(9, count() + (int)args[2]));
    else if (fn == 0x82459188) set_count((std::max)(0, count() - (int)args[2]));
    else if (fn == 0x8245A400) put32(eq + 4 * (uint32_t)args[2], (uint32_t)args[1]), r = 1;
    else if (fn == 0x8245A7D0) put32(eq + 4 * (uint32_t)args[1], 0);
    if (r3) *r3 = r;
    return true;
  };
  auto fns = [&]() {
    std::string s;
    for (auto& c : calls) {
      char b[16];
      snprintf(b, sizeof b, "%s%08X", s.empty() ? "" : " ", c.fn);
      s += b;
    }
    return s;
  };
  uint64_t r3 = 9;
  set_count(0);
  bool ok = behaviour_modify_item(nullptr, B, p, ch, item, 3, &r3);
  check(ok && r3 == 1 && fns() == "823C9800 82459050 8245ABE8" && calls[0].a[0] == item && calls[1].n == 3 &&
            calls[1].a[0] == inv && calls[1].a[1] == item && calls[1].a[2] == 3 && calls[2].a[0] == eq && count() == 3,
        "grant: give: the maximum, the chest's give (inventory, item, n), the stats refresh");
  calls.clear(), set_count(8);
  ok = behaviour_modify_item(nullptr, B, p, ch, item, 3, &r3);
  check(ok && r3 == 1 && calls.size() == 3 && calls[1].a[2] == 1 && count() == 9, "grant: have 8 + 3 gives 1 (the room)");
  calls.clear(), r3 = 9;
  ok = behaviour_modify_item(nullptr, B, p, ch, item, 1, &r3);
  check(ok && r3 == 0 && fns() == "823C9800", "grant: full: nothing given, r3 0");
  calls.clear(), r3 = 9, max = 0, set_count(0);
  ok = behaviour_modify_item(nullptr, B, p, ch, item, 2, &r3);
  check(ok && r3 == 0 && fns() == "823C9800" && count() == 0, "grant: a maximum of 0: nothing given");
  max = 9;
  calls.clear(), r3 = 9;
  ok = behaviour_modify_item(nullptr, B, p, ch, item, -1, &r3);
  check(ok && r3 == 0 && fns() == "823C9800", "grant: nothing to take: no take, r3 0");
  calls.clear(), set_count(3);
  ok = behaviour_modify_item(nullptr, B, p, ch, item, -1, &r3);
  check(ok && r3 == 1 && fns() == "823C9800 82459188 8245ABE8" && calls[1].a[0] == inv && calls[1].a[1] == item &&
            calls[1].a[2] == 1 && count() == 2,
        "grant: take: the consumable's take (inventory, item, n), the stats refresh; nothing equipped, no remove");
  // a take to 0 with the item in slot 3: the menu's remove
  calls.clear(), set_count(2), put32(eq + 12, item);
  ok = behaviour_modify_item(nullptr, B, p, ch, item, -9, &r3);
  check(ok && r3 == 1 && fns() == "823C9800 82459188 8245ABE8 822248A8 8245A400" && calls[1].a[2] == 2 &&
            calls[3].a[0] == ch && calls[3].a[1] == 3 && calls[4].a[0] == eq && calls[4].a[1] == 0 &&
            calls[4].a[2] == 3 && get32(eq + 12) == 0 && count() == 0,
        "grant: -9 takes every copy; slot 3 holding it: the menu's remove (822248A8(character, 3), 8245A400)");
  // a take to 0 with the item in slot 14: the consumable's own path
  calls.clear(), set_count(2), put32(eq + 56, item), put32(eq + 76, 2), put8(per_char, 2), put32(slot14, item);
  ok = behaviour_modify_item(nullptr, B, p, ch, item, -2, &r3);
  check(ok && r3 == 1 && fns() == "823C9800 82459188 8245ABE8 8245A7D0" && calls[3].a[0] == eq && calls[3].a[1] == 14 &&
            get32(eq + 76) == 0 && g_low[per_char] == 0 && get32(slot14) == 0 && get32(eq + 56) == 0,
        "grant: slot 14 to 0: +76, the character's count byte and slot-14 word cleared, then 8245A7D0(equipment, 14)");
  // a partial take with the item in slot 14: the counts follow the copies left
  calls.clear(), set_count(3), put32(eq + 56, item), put32(eq + 76, 3), put8(per_char, 3), put32(slot14, item);
  ok = behaviour_modify_item(nullptr, B, p, ch, item, -1, &r3);
  check(ok && r3 == 1 && fns() == "823C9800 82459188 8245ABE8" && get32(eq + 76) == 2 && g_low[per_char] == 2 &&
            get32(slot14) == item && get32(eq + 56) == item,
        "grant: a partial take in slot 14: +76 and the count byte lowered to the copies left; the slot stays");
  put32(eq + 56, 0);
  // refusals: no call
  calls.clear(), r3 = 9;
  put32(p + 0x930, 0);
  check(!behaviour_modify_item(nullptr, B, p, ch, item, 1, &r3) && r3 == 0 && calls.empty(), "grant: a remote copy: no call");
  put32(p + 0x930, 1);
  check(!behaviour_modify_item(nullptr, B, p, 0, item, 1, &r3) && !behaviour_modify_item(nullptr, B, p, 16, item, 1, &r3) &&
            !behaviour_modify_item(nullptr, B, p, ch, 0, 1, &r3) && !behaviour_modify_item(nullptr, B, p, ch, 0x208B, 1, &r3) &&
            !behaviour_modify_item(nullptr, B, p, ch, item, 0, &r3) &&
            !behaviour_modify_item(nullptr, B, p, ch, item, 10, &r3) &&
            !behaviour_modify_item(nullptr, B, p, ch, item, -10, &r3) && calls.empty(),
        "grant: character 1-15, item 1-8330, change -9..9 not 0");
  put32(p + 0x9CC, 0);
  check(!behaviour_modify_item(nullptr, B, p, ch, item, 1, &r3) && calls.empty(), "grant: no inventory object: no call");
  put32(p + 0x9CC, inv), gc::g_game_obj = 0;
  check(!behaviour_modify_item(nullptr, B, p, ch, item, 1, &r3) && calls.empty(), "grant: no game object: no call");
  gc::g_game_obj = 0x340000, put32(p + 8, 0);
  check(!behaviour_modify_item(nullptr, B, p, ch, item, 1, &r3) && calls.empty(), "grant: not a player object: no call");
  g_call_hook = nullptr;
}

// The Martial Arts page's retained rows (features.h behaviour_martial_rows, DSS G7): each row k < min(count, 5) whose
// item is 0x8AD + art with a mod's text gets it on its two widgets' set-text (label, text, 1), its own 0x20 bytes of the
// block; "{attack}" by the save's byte 0 (game 82223348 + 0x1018)
static void martial_rows() {
  const uint32_t page = 0x330000, game = 0x340000, blk = 0x380000;
  for (uint32_t k = 0; k < 6; k++) put32(0x821D34B4 + 4 * k, 10), put32(0x821D356C + 4 * k, 11);
  const uint32_t w[2] = {0x331000, 0x332000};
  for (int i = 0; i < 2; i++) {
    put32(page + (10 + i) * 4, w[i]);
    put32(w[i] + 0x10, w[i] + 0x100), put32(w[i] + 0x100, w[i] + 0x200), put32(w[i] + 0x200, w[i] + 0x300);
    put32(w[i] + 0x308, 0x82000100 + 0x100 * i);
  }
  const uint32_t items[6] = {0x8AD + 11, 0x8AD + 2, 0x8AD + 64, 0x8AD + 63, 0x8AD + 11, 0x8AD + 11};
  for (uint32_t k = 0; k < 6; k++) put32(page + 0xC4 + 4 * k, items[k]);
  put32(page + 0xB8, 3);
  struct C {
    uint32_t fn;
    uint64_t a[3];
    int n;
  };
  std::vector<C> calls;
  uint32_t ctx = game;
  g_call_hook = [&](uint32_t fn, const uint64_t* args, int n, uint64_t* r3) {
    C c = {fn, {}, n};
    for (int i = 0; i < n && i < 3; i++) c.a[i] = args[i];
    calls.push_back(c);
    if (r3) *r3 = fn == 0x82223348 ? ctx : 0;
    return true;
  };
  put8(game + 0x1018, 5);
  behaviour_martial_rows(nullptr, B, page);
  auto text = [&](uint32_t at) { return std::string((const char*)gp(at, 1)); };
  check(calls.size() == 3 && calls[0].fn == 0x82223348 && calls[1].fn == 0x82000100 && calls[1].n == 3 &&
            calls[1].a[0] == w[0] + 0x200 && calls[1].a[1] == blk && calls[1].a[2] == 1 && calls[2].fn == 0x82000200 &&
            calls[2].a[0] == w[1] + 0x200 && calls[2].a[1] == blk && text(blk) == "345`",
        "martial rows: row 0 (art 11) on both widgets' set-text, {attack} = button 5's glyph; art 2 unset, 64 out");
  calls.clear(), put32(page + 0xB8, 9), put8(game + 0x1018, 9);
  behaviour_martial_rows(nullptr, B, page);
  check(calls.size() == 7 && calls[0].fn == 0x82223348 && calls[3].a[1] == blk + 0x60 && text(blk + 0x60) == "" && calls[5].a[1] == blk + 0x80 &&
            text(blk + 0x80) == "345 ",
        "martial rows: at most 5 rows, each its own 0x20 bytes; an empty row; a button past 8: a space");
  calls.clear(), put32(page + 0xB8, 1), ctx = 0;
  behaviour_martial_rows(nullptr, B, page);
  check(calls.size() == 3 && text(blk) == "345X", "martial rows: no save: button 2's glyph");
  calls.clear(), put32(w[1] + 0x200, 0);
  behaviour_martial_rows(nullptr, B, page);
  check(calls.size() == 2 && calls[1].fn == 0x82000100, "martial rows: a widget without a set-text is skipped");
  calls.clear();
  behaviour_martial_rows(nullptr, B, 0);
  put32(page + 0xC4, 0x8AD + 2);
  behaviour_martial_rows(nullptr, B, page);
  check(calls.empty(), "martial rows: no page, or no row with a mod's text: no call");
  put32(page + 0xC4, 0x8AD + 63), put32(w[1] + 0x200, w[1] + 0x300);
  behaviour_martial_rows(nullptr, B, page);
  check(calls.size() == 2 && calls[0].fn == 0x82000100 && text(blk) == "", "martial rows: no {attack}: no save read");
  g_call_hook = nullptr;
}

// weapon_clip's game side: 823D31C8 / 823D4098 in the weapon scope play the owner's clip for animation 0 or 1 only;
// hod.anchor's: the six position fields after the native update
static void weapon_clip_and_anchor() {
  Ctx c = {};
  const uint32_t spr = 0x350000;
  putf(spr + 32, 1.0f);
  g_bh_weapon = {GetCurrentThreadId(), 1.0f, 17};
  c.r[3] = spr, c.r[4] = 1;
  behaviour_weapon_rate(hub::Next{}, &c, B);
  bool rate_kept = getf(spr + 32) == 1.0f;
  check(c.r[4] == 17 && rate_kept, "weapon_clip: 823D31C8 animation 1 -> the clip; the rate untouched at k 1");
  c.r[4] = 2;
  behaviour_weapon_rate(hub::Next{}, &c, B);
  check(c.r[4] == 2, "weapon_clip: animation 2 stays (not the attack's)");
  c.r[4] = 0;
  behaviour_weapon_clip_query(hub::Next{}, &c, B);
  check(c.r[4] == 17, "weapon_clip: 823D4098 animation 0 -> the clip");
  g_bh_weapon = {GetCurrentThreadId(), 1.0f, -1};
  c.r[4] = 0;
  behaviour_weapon_clip_query(hub::Next{}, &c, B);
  check(c.r[4] == 0, "weapon_clip: none: native");
  g_bh_weapon = {GetCurrentThreadId() + 1, 1.0f, 17};
  behaviour_weapon_clip_query(hub::Next{}, &c, B);
  check(c.r[4] == 0, "weapon_clip: another thread's scope: native");
  g_bh_weapon = {};
  const uint32_t p = 0x360000;
  for (uint32_t o = 0x8D4; o < 0x8F4; o += 4) putf(p + o, 99);
  bh::g_anchor_on = true;
  behaviour_anchor(B, p, 1.0 / 60);
  check(getf(p + 0x8D4) == 12.5f && getf(p + 0x8DC) == 12.5f && getf(p + 0x8EC) == 12.5f && getf(p + 0x8D8) == -4.0f &&
            getf(p + 0x8E0) == -4.0f && getf(p + 0x8F0) == -4.0f && getf(p + 0x8E4) == 99,
        "anchor: x into +0x8D4/+0x8DC/+0x8EC, y into +0x8D8/+0x8E0/+0x8F0, nothing else");
  bh::g_anchor_on = false;
  putf(p + 0x8EC, 99);
  behaviour_anchor(B, p, 1.0 / 60);
  check(getf(p + 0x8EC) == 99, "anchor: none: no write");
}

// item_text's game side: 823C90C0's answer (r3, the text id) for an item with a row; menu_footer's: the footer's
// out words and show bytes as layout 1, r3 = 1
static void menu_items_rows() {
  Ctx c = {};
  c.r[3] = 0x7D0;
  behaviour_item_text(hub::Next{}, &c, B);
  check(c.r[3] == 0x01020003, "item_text: the row's text id in r3");
  c.r[3] = 0x7D1;
  behaviour_item_text(hub::Next{}, &c, B);
  check(c.r[3] == 0x7D1, "item_text: no row: the game's answer stays");
  const uint32_t o = 0x370000;
  put32(o, 9), put32(o + 4, 9), put8(o + 8, 7), put8(o + 9, 7);
  c.r[3] = 4;
  behaviour_footer_row(&c, B, 0x7D0, o, o + 4, o + 8, o + 9);
  check(get32(o) == 3 && *gp(o + 8, 1) == 1 && get32(o + 4) == 0 && *gp(o + 9, 1) == 0 && c.r[3] == 1,
        "menu_footer: LV 3 shown, MP hidden, layout 1");
  c.r[3] = 4, put32(o, 9);
  behaviour_footer_row(&c, B, 0x7D1, o, o + 4, o + 8, o + 9);
  check(get32(o) == 9 && c.r[3] == 4, "menu_footer: no row: the game's footer");
}

// item_name's game side: 823C8D50's answer (r3) for an item with a row; the text lookup 825B3890 for a name string's
// id (category 0x3FF, table 0x3F, index the row): the row's text into the buffer r4 (size r5), r3 0; a row with no
// string: "" and r3 2; any other id: passed on untouched
// menu_value's game side: the status summary 8245D9A0's out block (r4) after the game filled it: the rows of the
// character r3, or for r3 0 the live local player's (8245CCE8 -> object -> component +0x924 -> its vt+576); only the
// words a row touched are written; no rows, no local player or no component: nothing
static void menu_value_rows() {
  Ctx c = {};
  const uint32_t o = 0x372000, obj = 0x373000, comp = 0x374000, vt = 0x375000, fn = 0x82999990u;
  auto fill = [&] { for (uint32_t i = 0; i < 24; i++) putf(o + 4 * i, (float)(i + 1)); };
  auto others = [&] {
    for (uint32_t i = 0; i < 24; i++)
      if (i != 4 && i != 7 && getf(o + 4 * i) != (float)(i + 1)) return false;
    return true;
  };
  fill(), bh::g_mitems_n = 0, bh::g_mv_char = 99;
  behaviour_menu_values(&c, B, 3, o);
  check(bh::g_mv_char == 99 && getf(o + 0x1C) == 8, "menu_value: no rows in the table: not asked, nothing written");
  bh::g_mitems_n = 1;
  behaviour_menu_values(&c, B, 3, o);
  check(bh::g_mv_char == 3 && getf(o + 0x1C) == 123 && getf(o + 0x10) == 15 && others(),
        "menu_value: character r3's rows: str set, atk1 added, no other word");
  fill();
  behaviour_menu_values(&c, B, 5, o);
  check(bh::g_mv_char == 5 && getf(o + 0x1C) == 8 && others(), "menu_value: a character without rows: nothing");
  put32(obj + 0x924, comp), put32(comp, vt), put32(vt + 576, fn);
  gc::g_entity_handle = 0x10055, gc::g_entity_obj = obj;
  uint32_t self = 0;
  g_call_hook = [&](uint32_t f, const uint64_t* a, int n, uint64_t* r3) {
    if (f == gc::kFnLocalPlayer) return *r3 = 0x10055, true;
    if (f == fn && n == 1) return self = (uint32_t)a[0], *r3 = 3, true;
    return false;
  };
  fill(), bh::g_mv_char = 99;
  behaviour_menu_values(&c, B, 0, o);
  check(self == comp && bh::g_mv_char == 3 && getf(o + 0x1C) == 123 && getf(o + 0x10) == 15 && others(),
        "menu_value: r3 0: the local player's component's vt+576 id (r3 = the component)");
  fill(), bh::g_mv_char = 99, put32(obj + 0x924, 0);
  behaviour_menu_values(&c, B, 0, o);
  check(bh::g_mv_char == 99 && getf(o + 0x1C) == 8, "menu_value: r3 0, no component: nothing");
  put32(obj + 0x924, comp), gc::g_entity_handle = 0;
  behaviour_menu_values(&c, B, 0, o);
  check(bh::g_mv_char == 99 && getf(o + 0x1C) == 8, "menu_value: r3 0, no local player: nothing");
  g_call_hook = nullptr, bh::g_mitems_n = 0, gc::g_entity_obj = 0;
}

static void item_name_rows() {
  Ctx c = {};
  hub::g_next_calls = 0;
  c.r[3] = 0x7D0;
  behaviour_item_name(hub::Next{}, &c, B);
  check(c.r[3] == 0xFFFF0005u, "item_name: a string row: kNameTextBase | row in r3");
  c.r[3] = 0x7D1;
  behaviour_item_name(hub::Next{}, &c, B);
  check(c.r[3] == 0x00010005, "item_name: a text id row: the id in r3");
  c.r[3] = 0x7D2;
  behaviour_item_name(hub::Next{}, &c, B);
  check(c.r[3] == 0x7D2, "item_name: no row: the game's answer stays");
  check(hub::g_next_calls == 3, "item_name: the game's own name function runs every time (before the row)");
  const uint32_t o = 0x371000;
  for (uint32_t i = 0; i < 16; i++) put8(o + i, 0x55);
  hub::g_next_calls = 0;
  c.r[3] = 0x1234, c.r[4] = o, c.r[5] = 256, c.r[6] = 0x3FF, c.r[7] = 0x3F, c.r[8] = 5;
  behaviour_text_lookup(hub::Next{}, &c, B);
  check(!memcmp(gp(o, 11), "Chain Whip", 11) && *gp(o + 11, 1) == 0x55 && c.r[3] == 0,
        "text lookup: a name string's id: the row's text and its NUL, r3 0");
  put8(o, 0x55), c.r[3] = 0x1234, c.r[8] = 6;
  behaviour_text_lookup(hub::Next{}, &c, B);
  check(*gp(o, 1) == 0 && c.r[3] == 2, "text lookup: a row without a string: empty, r3 2");
  put8(o, 0x55), c.r[3] = 0x1234, c.r[5] = 8, c.r[8] = 5;
  behaviour_text_lookup(hub::Next{}, &c, B);
  check(*gp(o, 1) == 0 && c.r[3] == 2, "text lookup: a buffer too small for the name: empty, r3 2");
  check(hub::g_next_calls == 0, "text lookup: a name string's id never reaches the game's lookup");
  put8(o, 0x55), c.r[3] = 0x1234, c.r[5] = 256, c.r[6] = 0x004, c.r[7] = 0x3F;
  behaviour_text_lookup(hub::Next{}, &c, B);
  c.r[6] = 0x3FF, c.r[7] = 0x02;
  behaviour_text_lookup(hub::Next{}, &c, B);
  c.r[7] = 0x3F, c.r[8] = 256;
  behaviour_text_lookup(hub::Next{}, &c, B);
  check(*gp(o, 1) == 0x55 && c.r[3] == 0x1234 && hub::g_next_calls == 3, "text lookup: other ids go to the game untouched");
}

// hod.hurtbox's row: 823C4C40 returning to 8244ADF4 (box 0) with the player's handle in r6 and the rect shape in r3;
// the corners rewritten (each axis in the game's own order) from the table's pick, mirrored when facing left, the
// crouch box at posture 1; every other call, a non-rect or a non-player, an inverted grow, an empty table or a call
// site with other code words: untouched. The game's register runs once every time.
static void hurtbox_site() {
  const uint32_t e = 0x374000, ctrl = 0x375000, s = 0x376000, h = 0x10005;
  gc::g_entity_handle = h, gc::g_entity_obj = e;
  put32(e + 8, 2), put32(e + 0x924, ctrl), put32(ctrl + 0x250, 0), put32(ctrl + 0x134, 2);
  putf(e + 0x8D4, 100), putf(e + 0x8D8, 200);
  put32(kHbCode + 0xDEC, 0x386101E0u), put32(kHbCode + 0xDF0, 0x4BF79E51u);
  auto shape = [&](uint32_t kind, float ax, float ay, float bx, float by) {
    put32(s, 0x821E0000u), put32(s + 4, kind), putf(s + 8, ax), putf(s + 12, ay), putf(s + 16, bx), putf(s + 20, by);
  };
  auto run = [&](uint32_t ret) {
    Ctx c = {};
    c.lr = ret;   // (lr_of: the 8 bytes at +0x100)
    c.r[3] = s, c.r[4] = 0x80000008u, c.r[6] = h;
    hub::g_next_calls = 0;
    behaviour_hurtbox_shape(hub::Next{}, &c, B);
    return hub::g_next_calls;
  };
  auto at = [&](float ax, float ay, float bx, float by) {
    return getf(s + 8) == ax && getf(s + 12) == ay && getf(s + 16) == bx && getf(s + 20) == by;
  };
  bh::g_hurtbox_live = 1, bh::g_hb_guest = e;
  bh::g_hb_pick = {bh::HB_REPLACE, false, {-12, -60, 12, -1}, {}};
  shape(1, 96, 160, 104, 199);
  check(run(0x8244ADF4) == 1 && at(88, 140, 112, 199), "hurtbox: replace: feet point + box, the register runs once");
  bh::g_hb_pick = {bh::HB_REPLACE, false, {-2, -60, 20, -1}, {}};
  put32(ctrl + 0x250, 1), shape(1, 96, 160, 104, 199);
  check(run(0x8244ADF4) == 1 && at(80, 140, 102, 199), "hurtbox: replace facing left: mirrored in x");
  put32(ctrl + 0x250, 0), put32(ctrl + 0x134, 1), shape(1, 96, 184, 104, 199);
  check(run(0x8244ADF4) == 1 && at(98, 140, 120, 199), "hurtbox: posture 1 with no crouch box: the box");
  bh::g_hb_pick = {bh::HB_REPLACE, true, {-2, -60, 20, -1}, {-10, -20, 10, -1}};
  shape(1, 96, 184, 104, 199);
  check(run(0x8244ADF4) == 1 && at(90, 180, 110, 199), "hurtbox: posture 1: the crouch box");
  put32(ctrl + 0x134, 2), shape(1, 96, 160, 104, 199);
  check(run(0x8244ADF4) == 1 && at(98, 140, 120, 199), "hurtbox: posture 2 (air): the standing box");
  bh::g_hb_pick = {bh::HB_GROW, false, {-8, -4, 8, 2}, {}};
  shape(1, 104, 199, 96, 150);   // (an art box with its corners the other way round)
  check(run(0x8244ADF4) == 1 && at(112, 201, 88, 146), "hurtbox: grow: the game's box plus the deltas, its corner order kept");
  bh::g_hb_pick = {bh::HB_GROW, false, {0, 0, 10, 0}, {}};
  put32(ctrl + 0x250, 1), shape(1, 96, 150, 104, 199);
  check(run(0x8244ADF4) == 1 && at(86, 150, 104, 199), "hurtbox: grow facing left: the deltas mirrored");
  put32(ctrl + 0x250, 0);
  bh::g_hb_pick = {bh::HB_GROW, false, {10, 0, -10, 0}, {}};
  shape(1, 96, 150, 104, 199);
  check(run(0x8244ADF4) == 1 && at(96, 150, 104, 199), "hurtbox: an inverted grow: the game's box");
  bh::g_hb_pick = {bh::HB_REPLACE, false, {-12, -60, 12, -1}, {}};
  check(run(0x8244AE6C) == 1 && run(0x8246A0BC) == 1 && at(96, 150, 104, 199), "hurtbox: other call sites: untouched");
  shape(2, 8, 0, 100, 180);
  check(run(0x8244ADF4) == 1 && getf(s + 8) == 8 && getf(s + 16) == 100, "hurtbox: a shape that is not a rect: untouched");
  shape(1, 96, 150, 104, 199);
  put32(e + 8, 4);
  check(run(0x8244ADF4) == 1 && at(96, 150, 104, 199), "hurtbox: an object that is not a player: untouched");
  put32(e + 8, 2), bh::g_hb_guest = 0;
  check(run(0x8244ADF4) == 1 && at(96, 150, 104, 199), "hurtbox: no box for this player: untouched");
  bh::g_hb_guest = e, bh::g_hurtbox_live = 0;
  check(run(0x8244ADF4) == 1 && at(96, 150, 104, 199), "hurtbox: an empty table: untouched");
  bh::g_hurtbox_live = 1, g_bh_hurt_site = 0, put32(kHbCode + 0xDF0, 0x4BF79E55u);
  check(run(0x8244ADF4) == 1 && at(96, 150, 104, 199) && !behaviour_game_hurtbox_site(B),
        "hurtbox: other code words at the call site: untouched, and the site refused");
  put32(kHbCode + 0xDF0, 0x4BF79E51u);
  check(!behaviour_game_hurtbox_site(B), "hurtbox: the site's answer is kept (checked once)");
  g_bh_hurt_site = 0;
  check(behaviour_game_hurtbox_site(B), "hurtbox: the known words: the site is the known code");
  bh::g_hurtbox_live = 0, bh::g_hb_guest = 0, gc::g_entity_handle = 0, gc::g_entity_obj = 0;
}

// subweapon_cost's call site: 823CA298 (r3 type, r4 index -> cost r3) at the throw's return 0x82450ED8 with the player in
// r26 and the item in r31; the other callers, a remote or dead player, an item outside 1-8331 and a missing event go
// straight on; the answer is written back into r3 (the u16 cost); nothing else changes
static void subweapon_cost_site() {
  using bh::g_sc_wants, bh::g_sc_calls, bh::g_sc_player, bh::g_sc_item, bh::g_sc_cost_in, bh::g_sc_answer;
  const uint32_t p = 0x372000;
  put32(p + 8, 2), put32(p + 0x930, 1), put32(p + 0x938, 0);
  auto run = [&](uint32_t ret, uint32_t item, uint32_t native, uint32_t answer, uint32_t* r3out) {
    Ctx c = {};
    c.lr = ret;   // (lr_of: the 8 bytes at +0x100)
    c.r[26] = p, c.r[31] = item, c.r[3] = 0xABCD0000u | native;
    g_sc_calls = 0, g_sc_answer = answer;
    hub::g_next_calls = 0;
    behaviour_subweapon_cost(hub::Next{}, &c, B);
    *r3out = (uint32_t)c.r[3];
  };
  uint32_t r3;
  run(0x82450ED8, 1551, 12, 6, &r3);
  check(hub::g_next_calls == 1 && g_sc_calls == 1 && g_sc_player == p && g_sc_item == 1551 && g_sc_cost_in == 12 && r3 == 6,
        "subweapon_cost: the throw's call: the u16 cost goes to the event, its answer is r3");
  run(0x82450ED8, 1551, 12, 0xFFFFFFFFu, &r3);
  check(g_sc_calls == 1 && r3 == (0xABCD0000u | 12), "subweapon_cost: no change: r3 untouched");
  run(0x823E4E2C, 1551, 12, 6, &r3);
  check(hub::g_next_calls == 1 && g_sc_calls == 0 && r3 == (0xABCD0000u | 12), "subweapon_cost: a menu's call goes on untouched");
  run(0x824460B0, 1551, 12, 6, &r3);
  check(g_sc_calls == 0 && r3 == (0xABCD0000u | 12), "subweapon_cost: the construction's call goes on untouched");
  run(0x82450ED8, 0, 12, 6, &r3);
  check(g_sc_calls == 0, "subweapon_cost: item 0: no event");
  run(0x82450ED8, 8332, 12, 6, &r3);
  check(g_sc_calls == 0, "subweapon_cost: item past 8331: no event");
  put32(p + 0x930, 2);
  run(0x82450ED8, 1551, 12, 6, &r3);
  check(g_sc_calls == 0 && hub::g_next_calls == 1, "subweapon_cost: a remote player: no event");
  put32(p + 0x930, 1), put32(p + 8, 4);
  run(0x82450ED8, 1551, 12, 6, &r3);
  check(g_sc_calls == 0, "subweapon_cost: not a player entity: no event");
  put32(p + 8, 2);
  g_sc_wants = false;
  run(0x82450ED8, 1551, 12, 6, &r3);
  check(g_sc_calls == 0 && hub::g_next_calls == 1 && r3 == (0xABCD0000u | 12), "subweapon_cost: nothing wants the event: no call");
  g_sc_wants = true;
}

// The martial-art launcher's bridge (features.h behaviour_martial, GF_MARTIAL): player 0x390000 -> ctrl 0x392000
// (+528 bit 1, 3 commands, type 10, arts {4, 3, 6} at 0x393000), the usable test 0x82100000 (art 6: 0), the row getter
// (art 3: a row whose u16 at +34 is 15; others none), entry 89 at vtable +356 = 0x82200000 (stores +356 / +364 as the
// game's). Op 0 answers the command index and cost; op 1 calls entry 89 as the matcher does.
static void martial_bridge() {
  const uint32_t p = 0x390000, ctrl = 0x392000, vt = 0x392800, table = 0x393000, row = 0x394000, host = 0x3A0000;
  for (uint32_t o = 0; o < 0x1000; o += 4) put32(ctrl + o, 0), put32(host + o, 0);
  put32(p + 8, 2), put32(p + 0x924, ctrl);
  put32(ctrl, vt), put32(ctrl + 528, 0x41), put32(ctrl + 340, 3), put32(ctrl + 344, 10), put32(ctrl + 348, table);
  put32(ctrl + 836, 0x82100000u), put32(ctrl + 336, 0x393100);
  put32(table, 4), put32(table + 4, 3), put32(table + 8, 6);
  put32(0x393100, 37), put32(0x393104, 38), put32(0x393108, 39);   // (the commands' states, (ctrl+336)[i])
  put32(vt + 356, 0x82200000u);
  put8(row + 34, 0), put8(row + 35, 15);
  std::vector<uint64_t> e89;   // (entry 89's arguments, the last call)
  int calls89 = 0;
  g_call_hook = [&](uint32_t fn, const uint64_t* a, int n, uint64_t* r3) {
    if (fn == 0x82100000u) return *r3 = a[1] == 6 ? 0 : 1, a[0] == 12;
    if (fn == kBhMartialRow) return *r3 = a[0] == 3 ? row : 0, true;
    if (fn == 0x82200000u) {
      calls89++, e89.assign(a, a + n);
      uint32_t c = (uint32_t)a[0];
      if (!get32(c + 356)) put32(c + 356, get32(get32(c + 336) + 4 * (uint32_t)a[1])), put32(c + 364, (uint32_t)a[2]);
      return true;
    }
    return false;
  };
  Ctx c = {};
  auto op = [&](uint32_t player, int o, int art, uint64_t* r3, double* f1) {
    uint64_t a[3] = {player, (uint64_t)o, (uint64_t)(uint32_t)art};
    *r3 = 0xDEAD, *f1 = -1;
    return behaviour_martial(&c, B, a, 3, r3, f1);
  };
  uint64_t r3;
  double f1;
  check(op(p, 0, 3, &r3, &f1) && (int64_t)r3 == 1 && f1 == 15 && calls89 == 0, "martial: op 0 art 3 -> command 1, cost 15");
  check(op(p, 0, 4, &r3, &f1) && (int64_t)r3 == 0 && f1 == 0, "martial: art 4 -> command 0, cost 0 (no base row)");
  check(op(p, 0, 7, &r3, &f1) && (int64_t)r3 == -2, "martial: an art no command answers -> -2");
  check(op(p, 0, 6, &r3, &f1) && (int64_t)r3 == -3, "martial: the usable test answers 0 -> -3");
  put32(ctrl + 344, 9);
  check(op(p, 0, 3, &r3, &f1) && (int64_t)r3 == -2, "martial: type 9 commands (spells) -> -2");
  put32(ctrl + 344, 10), put32(ctrl + 528, 0x40);
  check(op(p, 0, 3, &r3, &f1) && (int64_t)r3 == -1, "martial: ctrl+528 bit 1 off (no commands) -> -1");
  put32(ctrl + 528, 0x41), put32(ctrl + 836, 0);
  check(op(p, 0, 3, &r3, &f1) && (int64_t)r3 == -3, "martial: no usable function -> -3 (entry 267 drops it)");
  put32(ctrl + 836, 0x82100000u), put32(ctrl + 356, 41);
  check(op(p, 0, 3, &r3, &f1) && (int64_t)r3 == -4, "martial: a request pending (ctrl+356) -> -4");
  check(op(p, 1, 3, &r3, &f1) && r3 == 0 && calls89 == 0, "martial: op 1 with a request pending: no call, r3 0");
  put32(ctrl + 356, 0);
  check(op(p, 1, 3, &r3, &f1) && r3 == 1 && calls89 == 1, "martial: op 1 art 3 -> entry 89 called, r3 1");
  check(e89.size() == 7 && e89[0] == ctrl && e89[1] == 1 && e89[2] == 3 && e89[3] == 0xFFFFFFFFu && e89[4] == 0 &&
            e89[5] == 0 && e89[6] == 1 && hub::g_call_f1 == 15,
        "martial: entry 89 gets (ctrl, command 1, art 3, -1, 0, 0, 1) and f1 = the row's cost 15");
  check(get32(ctrl + 356) == 38 && get32(ctrl + 364) == 3, "martial: the request is the command's state 38 with art 3");
  check(op(p, 1, 3, &r3, &f1) && r3 == 0 && calls89 == 1, "martial: a second op 1 finds it pending: nothing more");
  put32(ctrl + 356, 0);
  check(op(p, 1, 7, &r3, &f1) && r3 == 0 && calls89 == 1, "martial: op 1 for an art it hasn't: no call");
  check(!op(p, 2, 3, &r3, &f1), "martial: an unknown op: false");
  check(op(0x395000, 0, 3, &r3, &f1) && (int64_t)r3 == -1, "martial: not a player object -> -1");
  // a host seat: its `commands` answer command 0 (type 10, art 9) instead of the stock table
  put32(p + 0x924, host);
  put32(host, vt), put32(host + 528, 1), put32(host + 340, 2), put32(host + 344, 10), put32(host + 348, table);
  put32(host + 836, 0x82100000u), put32(host + 336, 0x393100);
  check(op(p, 0, 9, &r3, &f1) && (int64_t)r3 == 0, "martial: a host seat's commands answer art 9 at command 0");
  check(op(p, 0, 3, &r3, &f1) && (int64_t)r3 == 1, "martial: ... and its other commands the stock table");
  check(op(p, 0, 4, &r3, &f1) && (int64_t)r3 == -2, "martial: ... the stock answer at command 0 is replaced");
  g_slot_cmd = 1;   // (T-api-script-only-states: Maria's stock command 0 -> 37, here command 1, into a script slot)
  check(op(p, 0, 3, &r3, &f1) && (int64_t)r3 == -2, "martial: a host's stock command into a script slot is skipped");
  check(op(p, 1, 3, &r3, &f1) && r3 == 0, "martial: ... and never placed (no script state entered by cast_skill)");
  check(op(p, 0, 9, &r3, &f1) && (int64_t)r3 == 0, "martial: ... the mod's own answer still goes");
  g_slot_cmd = -1;
  g_call_hook = [](uint32_t fn, const uint64_t*, int, uint64_t* r3) { return fn == 0x82100000u ? (*r3 = 1, true) : false; };
  put32(p + 0x924, ctrl);
  check(!op(p, 0, 3, &r3, &f1), "martial: the row getter can't be called: false (no game call now)");
  g_call_hook = nullptr;
}

// (v0.60) p.con / p.mnd's bridge (features.h behaviour_game_call GF_CON_TOTAL / GF_MND_TOTAL): no exe getter; the
// player component's (+0x924) vt+788 + vt+716 (CON) or vt+792 + vt+720 (MND), each called with r3 = the component,
// their f1 answers summed. A method outside 0x82000000..0x90000000, no component, not a player object or a failed call:
// false
static void con_mnd_bridge() {
  const uint32_t p = 0x3B0000, comp = 0x3B2000, vt = 0x3B2800;
  for (uint32_t o = 0; o < 0x1000; o += 4) put32(comp + o, 0);
  put32(p + 8, 2), put32(p + 0x924, comp), put32(comp, vt);
  put32(vt + 788, 0x82110000u), put32(vt + 716, 0x82120000u), put32(vt + 792, 0x82130000u), put32(vt + 720, 0x82140000u);
  std::vector<std::pair<uint32_t, uint64_t>> seen;   // (fn, r3 argument)
  bool fail_next = false;
  g_call_hook = [&](uint32_t fn, const uint64_t* a, int n, uint64_t*) {
    seen.push_back({fn, n == 1 ? a[0] : 0xBAD});
    return !fail_next;
  };
  hub::g_call_f1_ret = [](uint32_t fn) {
    return fn == 0x82110000u ? 12.0 : fn == 0x82120000u ? 3.5 : fn == 0x82130000u ? 20.0 : fn == 0x82140000u ? -2.0 : 0.0;
  };
  Ctx c = {};
  auto get = [&](bh::GameFn fn, uint32_t player, double* v) {
    uint64_t a[1] = {player};
    *v = -1;
    return behaviour_game_call(&c, B, fn, a, 1, nullptr, nullptr, v);
  };
  double v;
  check(get(bh::GF_CON_TOTAL, p, &v) && v == 15.5 && seen.size() == 2 && seen[0].first == 0x82110000u &&
            seen[1].first == 0x82120000u && seen[0].second == comp && seen[1].second == comp,
        "con: component vt+788 then vt+716, each (component) -> f1, summed");
  seen.clear();
  check(get(bh::GF_MND_TOTAL, p, &v) && v == 18 && seen.size() == 2 && seen[0].first == 0x82130000u &&
            seen[1].first == 0x82140000u,
        "mnd: component vt+792 then vt+720, summed");
  seen.clear();
  put32(vt + 716, 0x7FFF0000u);
  check(!get(bh::GF_CON_TOTAL, p, &v) && seen.size() == 1, "con: a second method outside the code range: false");
  put32(vt + 716, 0x82120000u), seen.clear();
  put32(vt + 792, 0);
  check(!get(bh::GF_MND_TOTAL, p, &v) && seen.empty(), "mnd: no method: false, no call");
  put32(vt + 792, 0x82130000u);
  fail_next = true;
  check(!get(bh::GF_CON_TOTAL, p, &v), "con: a call that can't run: false");
  fail_next = false, seen.clear();
  put32(p + 0x924, 0);
  check(!get(bh::GF_CON_TOTAL, p, &v) && seen.empty(), "con: no component: false, no call");
  put32(p + 0x924, comp), put32(p + 8, 0);
  check(!get(bh::GF_MND_TOTAL, p, &v) && seen.empty(), "mnd: not a player object: false, no call");
  put32(p + 8, 2);
  check(!get(bh::GF_CON_TOTAL, 0, &v) && seen.empty(), "con: no player: false");
  g_call_hook = nullptr, hub::g_call_f1_ret = nullptr;
}

// hod.menu_draw's game side (features.h behaviour_select_template, behaviour_menu_draw; spec v0.42 part 1): Character
// Select's template is the instance at menu +212 while the menu's byte +334 is set; each row of the screen's snapshot
// is drawn after the sprites with a row there were kept and looked up on the template; a row's depth moves the
// template copy's depth (down too), its list is the template's own (0xFF passed: never raised); a frame past the
// file's count, a sprite the boot check didn't make, or no resource manager: nothing drawn; a busy table: the last copy
static bool has_line(const std::string& log, const char* text) { return log.find(text) != std::string::npos; }
static int count_of(const std::string& log, const char* text) {
  int n = 0;
  for (size_t at = log.find(text); at != std::string::npos; at = log.find(text, at + 1)) n++;
  return n;
}
static void menu_draw_rows() {
  const uint32_t menu = 0x300000, tmpl = 0x310000;
  memset(gp(menu, 0x200), 0, 0x200);
  memset(gp(tmpl, 192), 0, 192);
  put32(menu + 212, tmpl);
  put8(menu + 334, 0);
  check(behaviour_select_template(B, menu) == 0, "menu_draw: no template while the menu's +334 byte is clear");
  put8(menu + 334, 1);
  check(behaviour_select_template(B, menu) == tmpl && behaviour_select_template(B, 0) == 0,
        "menu_draw: the template is the instance at menu +212");
  putf(tmpl + 0x60, 2.5f);
  put32(tmpl + 0x78, 10);
  art_table(3);
  gc::g_art_base = (uintptr_t)g_bh_art;
  for (int i = 0; i < 3; i++) g_bh_art[i].on = i < 2, g_bh_art[i].frames = 8, g_bh_art[i].found_for = 0;
  g_bh_nart = 3;
  g_bh_art_on = true;
  put32(gc::kResourceManager, 0x7000);
  put32(gc::kResourceRegistry, 0x7100);
  bh::MenuDrawRow r = {};
  r.screen = bh::MS_SELECT, r.sprite = 0, r.frame = 3, r.x = 10.5f, r.y = 20, r.scale_x = 2, r.scale_y = 1;
  r.angle = 0.25f, r.opacity = 0.5f, r.depth = -5, r.tint = 0x123456, r.pivot_x = -4, r.pivot_y = 7, r.palette = 3;
  r.blend = 1, r.flip = 1;
  bh::g_md_rows.clear();
  bh::g_md_rows.push_back(r);
  r.sprite = 1, r.frame = 9, r.depth = 0, r.blend = 0, r.flip = 0, r.palette = -1;   // (past its 8 frames)
  bh::g_md_rows.push_back(r);
  r.sprite = 2, r.frame = 0;   // (off at boot)
  bh::g_md_rows.push_back(r);
  r.sprite = 0, r.screen = bh::MS_EQUIP;   // (another screen)
  bh::g_md_rows.push_back(r);
  bh::g_mdraw_n = 4;
  for (int& v : bh::g_ready) v = -1;
  gc::g_art_log.clear();
  behaviour_menu_draw(&g_ctx, B, bh::MS_SELECT, tmpl);
  const std::string& log = gc::g_art_log;
  check(count_of(log, "keep body 310000") == 2 && count_of(log, "lookup body 310000") == 2,
        "menu_draw: the two sprites with a row there kept and looked up on the template (not the off one)");
  check(bh::g_ready[0] == 1 && bh::g_ready[1] == 1 && bh::g_ready[2] == -1, "menu_draw: sprite_ready told");
  check(count_of(log, "draw ") == 1, "menu_draw: one draw (a frame past the count, an off sprite, another screen: none)");
  check(has_line(log, "draw scr 380000 body 380280 (depth -2.5, list 10) res 500000 frame 3 at 10.5 20 scale 2 1 "
                      "opacity 0.5 add 1 angle 0.25 flip 1 rgb 123456 pivot -4 7 depth "),
        "menu_draw: a copy of the template, its depth moved by the row's (-5: below), its list kept, the row's values");
  check(has_line(log, " list FF row 3\n"), "menu_draw: copy_draw keeps the template's list and gets the palette row");
  check(getf(tmpl + 0x60) == 2.5f, "menu_draw: the game's own template untouched");
  gc::g_art_log.clear();
  bh::g_md_busy = true;   // (a mod writing this instant: the last copy drawn again)
  behaviour_menu_draw(&g_ctx, B, bh::MS_SELECT, tmpl);
  check(count_of(gc::g_art_log, "draw ") == 1, "menu_draw: a busy table: the last copy of this screen");
  gc::g_art_log.clear();
  behaviour_menu_draw(&g_ctx, B, bh::MS_EQUIP, tmpl);
  check(count_of(gc::g_art_log, "draw ") == 0, "menu_draw: a busy table on another screen: nothing");
  bh::g_md_busy = false;
  gc::g_art_log.clear();
  put32(gc::kResourceManager, 0);   // (no resource manager on this menu: G3)
  for (int i = 0; i < 3; i++) g_bh_art[i].found_for = 0;
  behaviour_menu_draw(&g_ctx, B, bh::MS_SELECT, tmpl);
  check(count_of(gc::g_art_log, "lookup") == 0 && count_of(gc::g_art_log, "draw ") == 0 && bh::g_ready[0] == 0,
        "menu_draw: no resource manager: not looked up, not drawn, not ready");
  put32(gc::kResourceManager, 0x7000);
  gc::g_art_log.clear();
  behaviour_menu_draw(&g_ctx, B, bh::MS_SELECT, 0);
  check(gc::g_art_log.empty(), "menu_draw: no template: nothing");
  bh::g_mdraw_n = 0;
  behaviour_menu_draw(&g_ctx, B, bh::MS_SELECT, tmpl);
  check(gc::g_art_log.empty(), "menu_draw: no rows: nothing");
  bh::g_md_rows.clear();
  g_bh_art_on = false;
  g_bh_nart = 0;
}

// menu_column {as_character} (features.h behaviour_menu_column): the screen's "Soma" byte is (base == 1) for the
// column's call only, then put back; base characters and seats without the key: untouched
static void menu_column_rows() {
  Ctx c = {};
  const uint32_t screen = 0x376000;
  int seen = -1;
  hub::g_next_hook = [&] { seen = hubcore::rd8(B, screen + 216); };
  auto draw = [&](int id, uint8_t before) {
    put8(gc::g_game_obj + 0xFC1, (uint8_t)id), put8(screen + 216, before);
    seen = -1, hub::g_next_calls = 0, c.r[3] = screen;
    behaviour_menu_column_216(hub::Next{}, &c, B);
    return hub::g_next_calls == 1 && hubcore::rd8(B, screen + 216) == before;
  };
  check(draw(13, 0) && seen == 1, "menu_column: a seat as Soma: the Enchanted byte set for the draw, then put back");
  check(draw(14, 1) && seen == 0, "menu_column: a seat as another base: the byte clear for the draw, then put back");
  check(draw(15, 0) && seen == 0 && draw(15, 1) && seen == 1, "menu_column: a seat without the key: the game's byte");
  check(draw(1, 1) && seen == 1 && draw(2, 0) && seen == 0, "menu_column: base characters: the game's byte");
  bh::g_menucol_any = false;
  check(draw(13, 0) && seen == 0, "menu_column: no host entry names it: the game's byte");
  bh::g_menucol_any = true;
  put8(gc::g_game_obj + 0xFC1, 13), put8(screen + 456, 0), seen = -1, c.r[3] = screen;
  hub::g_next_hook = [&] { seen = hubcore::rd8(B, screen + 456); };
  behaviour_menu_column_456(hub::Next{}, &c, B);
  check(seen == 1 && hubcore::rd8(B, screen + 456) == 0, "menu_column: the +456 column (823EA810)");
  put8(screen + 224, 0), seen = -1;
  hub::g_next_hook = [&] { seen = hubcore::rd8(B, screen + 224); };
  behaviour_menu_column_224(hub::Next{}, &c, B);
  check(seen == 1 && hubcore::rd8(B, screen + 224) == 0, "menu_column: the +224 columns (823F46A8, 823F47C8)");
  hub::g_next_calls = 0, c.r[3] = 0;
  behaviour_menu_column_216(hub::Next{}, &c, B);
  check(hub::g_next_calls == 1, "menu_column: no screen: the game's call only");
  const uint32_t keep = gc::g_game_obj;
  gc::g_game_obj = 0, put8(screen + 216, 0), seen = -1, c.r[3] = screen;
  hub::g_next_hook = [&] { seen = hubcore::rd8(B, screen + 216); };
  behaviour_menu_column_216(hub::Next{}, &c, B);
  check(seen == 0, "menu_column: no game object: the game's byte");
  gc::g_game_obj = keep;
  put8(gc::g_game_obj + 0xFC1, 0);
  hub::g_next_hook = nullptr;
}

// hod.menu_draw part 2 (features.h behaviour_lobby_template, behaviour_page_menu_draw): the lobby pages' template is
// the UI object's instance *(*(0x8291D950)) +56 while its render list is 10; a page's rows are drawn only while its
// data's shown byte (page +156, the byte its draw tests) is set, on the template; a screen with no page gate (select)
// gets none here
static void menu_draw_pages() {
  const uint32_t ui = 0x320000, obj = 0x321000, tmpl = 0x322000, page = 0x323000, data = 0x324000;
  memset(gp(obj, 0x100), 0, 0x100);
  memset(gp(tmpl, 192), 0, 192);
  memset(gp(page, 0x100), 0, 0x100);
  memset(gp(data, 0x200), 0, 0x200);
  put32(0x8291D950, ui);
  put32(ui, obj);
  put32(obj + 56, tmpl);
  put32(tmpl + 0x78, 10);
  putf(tmpl + 0x60, 1.5f);
  put32(page + 156, data);
  check(behaviour_lobby_template(B) == tmpl, "menu_draw pages: the template is the UI object's instance at +56");
  put32(tmpl + 0x78, 3);
  check(behaviour_lobby_template(B) == 0, "menu_draw pages: no template once its list isn't the UI list");
  put32(tmpl + 0x78, 10);
  put32(obj + 56, 0);
  check(behaviour_lobby_template(B) == 0, "menu_draw pages: no instance: no template");
  put32(obj + 56, tmpl);
  put32(0x8291D950, 0);
  check(behaviour_lobby_template(B) == 0, "menu_draw pages: no UI object: no template");
  put32(0x8291D950, ui);
  check(behaviour_page_gate(bh::MS_EQUIP) == 437 && behaviour_page_gate(bh::MS_823E6340) == 197 &&
            behaviour_page_gate(bh::MS_823F4090) == 205 && behaviour_page_gate(bh::MS_82434480) == 429 &&
            behaviour_page_gate(bh::MS_8243A600) == 429 && behaviour_page_gate(bh::MS_MARTIAL) == 189 &&
            behaviour_page_gate(bh::MS_SELECT) == 0,
        "menu_draw pages: each draw's shown byte");
  art_table(3);
  gc::g_art_base = (uintptr_t)g_bh_art;
  g_bh_art[0].on = true, g_bh_art[0].frames = 8, g_bh_art[0].found_for = 0;
  g_bh_nart = 1;
  g_bh_art_on = true;
  put32(gc::kResourceManager, 0x7000);
  put32(gc::kResourceRegistry, 0x7100);
  bh::MenuDrawRow r = {};
  r.screen = bh::MS_EQUIP, r.sprite = 0, r.frame = 3, r.x = 40, r.y = 50, r.scale_x = 1, r.scale_y = 1, r.opacity = 1;
  r.tint = 0xFFFFFF, r.palette = -1;
  bh::g_md_rows.clear();
  bh::g_md_rows.push_back(r);
  r.screen = bh::MS_MARTIAL, r.x = 60;
  bh::g_md_rows.push_back(r);
  bh::g_mdraw_n = 2;
  gc::g_art_log.clear();
  behaviour_page_menu_draw(&g_ctx, B, page, bh::MS_EQUIP);
  check(count_of(gc::g_art_log, "draw ") == 0, "menu_draw pages: the page's shown byte clear: nothing drawn");
  put8(data + 437, 1);
  gc::g_art_log.clear();
  behaviour_page_menu_draw(&g_ctx, B, page, bh::MS_EQUIP);
  check(count_of(gc::g_art_log, "keep body 322000") == 1 && count_of(gc::g_art_log, "draw ") == 1 &&
            has_line(gc::g_art_log, "(depth 1.5, list 10) res 500000 frame 3 at 40 50 "),
        "menu_draw pages: shown: the equipment row drawn on a copy of the lobby template, its list kept");
  gc::g_art_log.clear();
  behaviour_page_menu_draw(&g_ctx, B, page, bh::MS_MARTIAL);
  check(count_of(gc::g_art_log, "draw ") == 0, "menu_draw pages: the Martial Arts page's own byte (+189) clear");
  put8(data + 189, 1);
  gc::g_art_log.clear();
  behaviour_page_menu_draw(&g_ctx, B, page, bh::MS_MARTIAL);
  check(count_of(gc::g_art_log, "draw ") == 1 && has_line(gc::g_art_log, "frame 3 at 60 50 "),
        "menu_draw pages: the Martial Arts row on its page");
  gc::g_art_log.clear();
  put8(data + 197, 1);
  behaviour_page_menu_draw(&g_ctx, B, page, bh::MS_823E6340);
  check(count_of(gc::g_art_log, "draw ") == 0, "menu_draw pages: a screen with no rows: nothing");
  put32(tmpl + 0x78, 2);
  gc::g_art_log.clear();
  behaviour_page_menu_draw(&g_ctx, B, page, bh::MS_EQUIP);
  check(count_of(gc::g_art_log, "draw ") == 0, "menu_draw pages: a template off the UI list: nothing");
  put32(tmpl + 0x78, 10);
  put32(page + 156, 0);
  gc::g_art_log.clear();
  behaviour_page_menu_draw(&g_ctx, B, page, bh::MS_EQUIP);
  check(count_of(gc::g_art_log, "draw ") == 0, "menu_draw pages: no page data: nothing");
  bh::g_mdraw_n = 0;
  bh::g_md_rows.clear();
  put32(0x8291D950, 0);
  g_bh_art_on = false;
  g_bh_nart = 0;
}

// menu_palette's game side: the palette lookup 823D7170 (sprite r3, float* r4) after the game's own: a host body
// sprite's row (name hash +8, costume +0x55) or the Character Select preview's, as float(float(row) * f[0x821BDD38]) *
// f[0x821DF924] into *r4; nothing else written; the preview captured only while the select draw's scope holds
static void menu_palette_rows() {
  Ctx c = {};
  const float f1 = 1.0f / 256, f2 = 0.75f;
  putf(0x821BDD38, f1), putf(0x821DF924, f2);
  const uint32_t sprite = 0x372000, out = 0x372100, preview = 0x372200;
  put32(sprite + 8, bh::mp_fnv1("p_ch12")), put8(sprite + 0x55, 3);
  auto look = [&](uint32_t s) {
    putf(out, -1.0f);
    hub::g_next_calls = 0;
    c.r[3] = s, c.r[4] = out;
    behaviour_palette_lookup(hub::Next{}, &c, B);
    return getf(out);
  };
  float want = (float)40 * f1;
  want = want * f2;
  check(look(sprite) == want && hub::g_next_calls == 1 && c.r[4] == out,
        "menu_palette: a host body's costume: the row's V after the game's lookup");
  put8(sprite + 0x55, 2);
  check(look(sprite) == -1.0f, "menu_palette: a costume without a row: the game's V");
  put8(sprite + 0x55, 3), put32(sprite + 8, bh::mp_fnv1("p_simon"));
  check(look(sprite) == -1.0f, "menu_palette: another sprite: the game's V");
  put32(sprite + 8, bh::mp_fnv1("p_ch12")), bh::g_mp_live = false;
  check(look(sprite) == -1.0f && hub::g_next_calls == 1, "menu_palette: a stage running: the game's V");
  bh::g_mp_live = true;
  check(look(0) == -1.0f, "menu_palette: no sprite: untouched");
  // (the preview: Character Select's menu, the manager's records at 0x373000 (0x328 bytes each), cursor index 2 on a
  //  record of character 13; the preview sprite at menu + (2 + 0x38) * 4)
  const uint32_t menu = 0x374000, recs = 0x373000;
  put32(0x8291D968, 0x375000), put32(0x375004, recs), put32(0x375008, recs + 3 * 0x328);
  put32(recs + 2 * 0x328, 13), put32(menu + 0x138, 2), put32(menu + (2 + 0x38) * 4, preview);
  put32(preview + 8, bh::mp_fnv1("p_other")), put8(preview + 0x55, 0);
  check(look(preview) == -1.0f, "menu_palette: the preview sprite outside the select draw: the game's V");
  float pv = (float)7 * f1;
  pv = pv * f2;
  {
    MenuPalPreviewScope scope(B, menu);
    check(look(preview) == pv, "menu_palette: the preview of a host seat with rows, inside the select draw: its row");
    check(look(sprite) == want, "menu_palette: other sprites inside the select draw: by their name hash");
  }
  check(look(preview) == -1.0f, "menu_palette: the capture ends with the select draw");
  put32(recs + 2 * 0x328, 14);
  {
    MenuPalPreviewScope scope(B, menu);
    check(look(preview) == -1.0f, "menu_palette: a preview of a seat without rows: not captured");
  }
  put32(recs + 2 * 0x328, 13), put32(menu + 0x138, 3);
  {
    MenuPalPreviewScope scope(B, menu);
    check(look(preview) == -1.0f, "menu_palette: a cursor past the records: not captured");
  }
  check(get32(sprite + 8) == bh::mp_fnv1("p_ch12") && *gp(sprite + 0x55, 1) == 3 && *gp(preview + 0x55, 1) == 0,
        "menu_palette: the sprites are never written");
}

// v0.45 small calls' game side. The cue stop 82591AB8(gh, 0) and state 82591BF0(gh): no call until their words (and
// 825CEB68's) are the ones the tools know, never with the handle -1. The object table walk (hod.actors): live entries of
// the asked kind only (free, wrong-index, torn and other-kind entries left out), max, -1 without a stage. The shot
// preload 8248A690(category, id): its words checked, category 0-11 only
static void small_calls_game() {
  struct Words {
    uint32_t at, w[6];
  };
  static const Words kWords[] = {
      {0x82591AB8u, {0x7D8802A6u, 0x9181FFF8u, 0x9421FE10u, 0x2F03FFFFu, 0x409A000Cu, 0x3860FFFFu}},
      {0x82591BF0u, {0x7D8802A6u, 0x481C4AC1u, 0x9421FF80u, 0x2F03FFFFu, 0x419A0030u, 0x4803CF65u}},
      {0x825CEB68u, {0x7D8802A6u, 0x48187B4Du, 0x9421FF80u, 0x7C7F1B78u, 0x2F03FFFFu, 0x409A000Cu}},
      {0x8248A690u, {0x7D8802A6u, 0x482CC029u, 0x9421FF90u, 0x7C7D1B78u, 0x7C9E2378u, 0x38600000u}}};
  struct Seen {
    uint32_t fn;
    uint64_t a0, a1;
    int n;
  };
  std::vector<Seen> calls;
  g_call_hook = [&](uint32_t fn, const uint64_t* a, int n, uint64_t* r3) {
    calls.push_back({fn, n > 0 ? a[0] : 0, n > 1 ? a[1] : 0, n});
    if (fn == 0x82591BF0u && r3) *r3 = a[0] == 0x00030005u ? 1 : 0;
    return true;
  };
  Ctx c = {};
  g_bh_snd_stop_code = 0, g_bh_preload_code = 0;
  check(behaviour_game_stop_sound(&c, B, 0x00030005u) == -1 && behaviour_game_sound_alive(&c, B, 0x00030005u) == -1 &&
            behaviour_game_shot_preload(&c, B, 8, 3) == -1 && calls.empty(),
        "small calls: other code words: no stop, state or preload call");
  for (const Words& w : kWords)
    for (int i = 0; i < 6; i++) put32(w.at + 4 * i, w.w[i]);
  g_bh_snd_stop_code = 0, g_bh_preload_code = 0;
  check(behaviour_game_stop_sound(&c, B, 0x00030005u) == 1 && calls.size() == 1 && calls[0].fn == 0x82591AB8u &&
            calls[0].a0 == 0x00030005u && calls[0].a1 == 0 && calls[0].n == 2,
        "stop_sound: 82591AB8(handle, 0)");
  check(behaviour_game_sound_alive(&c, B, 0x00030005u) == 1 && behaviour_game_sound_alive(&c, B, 0x00040005u) == 0 &&
            calls.size() == 3 && calls[1].fn == 0x82591BF0u && calls[1].n == 1,
        "sound_playing: 82591BF0(handle): true while it plays, false for another generation");
  calls.clear();
  check(behaviour_game_stop_sound(&c, B, 0xFFFFFFFFu) == -1 && behaviour_game_sound_alive(&c, B, 0xFFFFFFFFu) == -1 &&
            calls.empty(),
        "stop_sound / sound_playing: never called with -1 (82591BF0(-1) asks about every cue)");
  check(behaviour_game_shot_preload(&c, B, 8, 3) == 1 && calls.size() == 1 && calls[0].fn == 0x8248A690u &&
            calls[0].a0 == 8 && calls[0].a1 == 3,
        "preload_shot: 8248A690(category, id)");
  check(behaviour_game_shot_preload(&c, B, 12, 0) == -1 && calls.size() == 1, "preload_shot: category 12: no call");
  g_call_hook = nullptr;
  // the object table: manager 0x3E1000 -> table 0x3E2000, 6 entries
  const uint32_t m = 0x3E1000, t = 0x3E2000;
  put32(gc::kEntityManager, m);
  put32(m + 0xAC, t), put32(m + 0xB0, t + 6 * 16);
  struct Ent {
    uint32_t h, o, self, flags;
  };
  const Ent ents[6] = {{0, 0, 0, 0},
                       {0x00070001u, 0x3E8000, 0x00070001u, 4},       // (an enemy)
                       {0x00080002u, 0x3E8100, 0x00080002u, 0x10},    // (a shot)
                       {0x00090005u, 0x3E8200, 0x00090005u, 4},       // (an index that isn't the entry's)
                       {0x000A0004u, 0x3E8300, 0x00012345u, 4},       // (torn: the object's own handle differs)
                       {0x000B0005u, 0x3E8400, 0x000B0005u, 4}};      // (an enemy)
  for (int i = 0; i < 6; i++) {
    put32(t + 16 * i, ents[i].h), put32(t + 16 * i + 4, ents[i].o);
    if (ents[i].o) put32(ents[i].o + 4, ents[i].self), put32(ents[i].o + 8, ents[i].flags);
  }
  uint32_t out[8] = {}, walked = 0;
  int n = behaviour_game_actors(B, bh::K_ENEMY, out, 8, &walked);
  check(n == 2 && out[0] == 0x3E8000 && out[1] == 0x3E8400 && walked == 6,
        "actors: the live enemies only (free, wrong-index, torn and shot entries left out), all entries read");
  n = behaviour_game_actors(B, bh::K_ENEMY, out, 1, &walked);
  check(n == 1 && out[0] == 0x3E8000 && walked == 2, "actors: max stops the walk");
  n = behaviour_game_actors(B, bh::K_SHOT, out, 8, &walked);
  check(n == 1 && out[0] == 0x3E8100, "actors: the shots");
  check(behaviour_game_actors(B, bh::K_PLAYER, out, 8, &walked) == 0, "actors: no players: none");
  put32(m + 0xB0, t - 16);
  check(behaviour_game_actors(B, bh::K_ENEMY, out, 8, &walked) == 0, "actors: a table that ends before it begins: none");
  put32(m + 0xB0, t + 6 * 16);
  g_stage_on = false;
  check(behaviour_game_actors(B, bh::K_ENEMY, out, 8, &walked) == -1, "actors: no stage: -1");
  g_stage_on = true;
}

// hod.hurt_self's game side (spec "v0.46: hod.hurt_self"): behaviour_hurt_self's 8244BF10 call (the hazard's and poison
// tick's arguments, the reaction byte at sp+87, the hit point in the guest block, the mark around the call), the HP
// clamp behaviour_self_hp on 8244E268 (only BF10's damage step, return 0x8244C5B0, of a non-lethal self-hurt of that
// player on this thread), and the incoming-damage hook's source for a self-hurt (the player itself)
static const uint32_t kHsP = 0x3B0000, kHsComp = 0x3B1000, kHsStats = 0x3B2000;
static void hs_player(float hp, bool left, uint32_t local = 1) {
  put32(kHsP + 8, 2), put32(kHsP + 0x930, local), put32(kHsP + 0x924, kHsComp), put32(kHsComp + 88, kHsStats);
  put32(kHsComp + 0x250, left ? 1 : 0), putf(kHsStats + 4, hp), putf(kHsP + 0x8D4, 200), putf(kHsP + 0x8D8, 300);
}
struct HsCall {
  uint32_t fn;
  uint64_t a[8];
  int n, nframe;
  double f1, f2;
  hub::FrameByte fb[4];
  bool marked, lethal;
};
static std::vector<HsCall> g_hs_calls;
static bool hs_call(uint32_t opts, uint32_t el, double amount, uint64_t* r3 = nullptr) {
  uint64_t a[3] = {kHsP, opts, el};
  return behaviour_hurt_self(nullptr, B, a, 3, &amount, r3);
}
static void hurt_self_rows() {
  g_hs_calls.clear();
  hub::g_call_ex_hook = [](uint32_t fn, const uint64_t* a, int n, uint64_t* r3, const double* f1, const double* f2,
                           const hub::FrameByte* fb, int nfb) {
    HsCall c = {fn, {}, n, nfb, f1 ? *f1 : -1, f2 ? *f2 : -1, {}, bh::self_hurt_on(kHsP), bh::g_self_hurt.lethal};
    for (int i = 0; i < n && i < 8; i++) c.a[i] = a[i];
    for (int i = 0; i < nfb && i < 4; i++) c.fb[i] = fb[i];
    g_hs_calls.push_back(c);
    if (r3) *r3 = 0;
    return true;
  };
  bh::g_self_hp_on.store(true);
  hs_player(100, false);
  uint64_t r3 = 99;
  check(hs_call(bh::kHurtReaction, 0x100 | 0x4000, 20, &r3) && r3 == 0 && g_hs_calls.size() == 1,
        "hurt_self: a reaction hit: called once, r3 the game's answer");
  if (g_hs_calls.size() == 1) {
    const HsCall& c = g_hs_calls[0];
    check(c.fn == 0x8244BF10 && c.n == 8 && c.a[0] == kHsP && c.a[1] == 0x380000 && c.a[2] == 0 && c.a[3] == 0 &&
              c.a[4] == 0x100 && c.a[5] == 0 && c.a[6] == 0 && c.a[7] == 0x380008,
          "hurt_self: 8244BF10 (r3 the player, r4 the point, r5 0, r7 the element bits only, r9 0, r10 the 2nd pair)");
    check(c.f1 == 20 && c.f2 == 1.0 && c.nframe == 1 && c.fb[0].off == 87 && c.fb[0].value == 1,
          "hurt_self: f1 the amount, f2 the hazard's 1.0, the reaction byte 1 at sp+87");
    check(c.marked && !c.lethal && !bh::self_hurt_on(), "hurt_self: the mark names the player during the call only");
  }
  check(getf(0x380000) == 216 && getf(0x380004) == 276 && getf(0x380008) == 216 && getf(0x38000C) == 276,
        "hurt_self: the hit point 16 px in front (facing right) and 24 px up, twice");
  hs_player(100, true);
  hs_call(bh::kHurtReaction | bh::kHurtFromBack, 0, 5);
  check(getf(0x380000) == 216, "hurt_self: facing left, from behind: the point on the right");
  hs_call(bh::kHurtReaction, 0, 5);
  check(getf(0x380000) == 184, "hurt_self: facing left, from the front: the point on the left");
  g_hs_calls.clear();
  check(hs_call(0, 0x800, 7.5) && g_hs_calls.size() == 1 && g_hs_calls[0].f2 == 0.0 && g_hs_calls[0].fb[0].value == 0 &&
            g_hs_calls[0].a[4] == 0x800 && g_hs_calls[0].f1 == 7.5,
        "hurt_self: the poison form: f2 0, the byte 0");
  g_hs_calls.clear();
  check(hs_call(bh::kHurtReaction | bh::kHurtLethal, 0, 9999) && g_hs_calls.size() == 1 && g_hs_calls[0].lethal,
        "hurt_self: lethal: the mark says so");
  hs_player(1, false);
  g_hs_calls.clear();
  r3 = 99;
  check(hs_call(0, 0, 5, &r3) && g_hs_calls.empty() && r3 == 0, "hurt_self: the poison form at 1 HP: nothing to do (true)");
  check(hs_call(bh::kHurtReaction, 0, 5) && g_hs_calls.size() == 1,
        "hurt_self: a reaction hit at 1 HP still runs (the flinch; the clamp keeps HP)");
  hs_player(100, false);
  g_hs_calls.clear();
  bh::g_self_hp_on.store(false);
  check(!hs_call(bh::kHurtReaction, 0, 5) && hs_call(bh::kHurtReaction | bh::kHurtLethal, 0, 5) && hs_call(0, 0, 5) &&
            g_hs_calls.size() == 2,
        "hurt_self: without the clamp hook a non-lethal reaction hit is refused; lethal and poison run");
  bh::g_self_hp_on.store(true);
  g_hs_calls.clear();
  hs_player(100, false, 2);
  check(!hs_call(bh::kHurtReaction, 0, 5), "hurt_self: a remote copy: refused");
  hs_player(100, false);
  put32(kHsP + 8, 4);
  check(!hs_call(bh::kHurtReaction, 0, 5), "hurt_self: not a player object: refused");
  hs_player(100, false);
  check(!hs_call(8, 0, 5) && !hs_call(bh::kHurtReaction, 0, 0) && !hs_call(bh::kHurtReaction, 0, -3),
        "hurt_self: an unknown opts bit, an amount not above 0: refused");
  putf(kHsStats + 4, 0);
  check(!hs_call(bh::kHurtReaction, 0, 5), "hurt_self: a dead player: refused");
  hs_player(100, false);
  bh::g_self_hurt.player = kHsP;
  bh::g_self_hurt.tid = GetCurrentThreadId();
  check(!hs_call(bh::kHurtReaction, 0, 5), "hurt_self: never inside another self-hurt");
  bh::g_self_hurt = {};
  check(g_hs_calls.empty(), "hurt_self: no call for any refusal");
  hub::g_call_ex_hook = nullptr;
  check(!hs_call(bh::kHurtReaction, 0, 5) && !bh::self_hurt_on(), "hurt_self: no call service: false, the mark cleared");
  bh::g_self_hp_on.store(false);
}
static void self_hp_rows() {
  hs_player(100, false);
  auto run = [](double f1, uint64_t lr = 0x8244C5B0, uint32_t p = kHsP) {
    Ctx c = {};
    c.r[3] = p, c.lr = lr, c.f1 = f1;
    hub::g_next_calls = 0;
    behaviour_self_hp(hub::Next{}, &c, B);
    return c.f1;
  };
  bh::g_self_hurt.player = kHsP, bh::g_self_hurt.lethal = false;
  bh::g_self_hurt.tid = GetCurrentThreadId();
  check(run(-150) == -99 && hub::g_next_calls == 1, "self_hp: non-lethal: cut to leave 1 HP, the game's change runs");
  check(run(-20) == -20 && hub::g_next_calls == 1, "self_hp: a hit under the HP: unchanged");
  putf(kHsStats + 4, 1);
  check(run(-20) == -20 && hub::g_next_calls == 0, "self_hp: at 1 HP: consumed (no change, no number)");
  putf(kHsStats + 4, 1.5f);
  check(hub::g_next_calls == 0 && (run(-20), hub::g_next_calls == 0), "self_hp: HP 1.5: nothing whole to take: consumed");
  putf(kHsStats + 4, 100);
  check(run(-150, 0x8244BFC0) == -150 && hub::g_next_calls == 1, "self_hp: another call site (BF10's heal step): untouched");
  check(run(-150, 0x8244C5B0, kHsP + 4) == -150 && hub::g_next_calls == 1, "self_hp: another player: untouched");
  check(run(40) == 40 && hub::g_next_calls == 1, "self_hp: a heal: untouched");
  bh::g_self_hurt.lethal = true;
  check(run(-150) == -150 && hub::g_next_calls == 1, "self_hp: lethal: untouched");
  bh::g_self_hurt.lethal = false;
  bh::g_self_hurt.tid = GetCurrentThreadId() + 1;
  check(run(-150) == -150 && hub::g_next_calls == 1, "self_hp: the mark on another thread: untouched");
  bh::g_self_hurt = {};
  check(run(-150) == -150 && hub::g_next_calls == 1, "self_hp: no mark: untouched");
}
static void player_hurt_rows() {
  hs_player(100, false);
  Ctx c = {};
  c.r[3] = kHsP, c.r[7] = 0x100, c.r[9] = 0x1234, c.f1 = 20;
  bh::g_hurt_seen = {};
  g_cancelled_asks = 0;
  bh::g_self_hurt.player = kHsP;
  bh::g_self_hurt.tid = GetCurrentThreadId();
  behaviour_player_hurt(hub::Next{}, &c, B);
  check(bh::g_hurt_seen.n == 1 && bh::g_hurt_seen.target == kHsP && bh::g_hurt_seen.source == kHsP &&
            bh::g_hurt_seen.sk == bh::K_PLAYER && bh::g_hurt_seen.by == kHsP && g_cancelled_asks == 0,
        "player_hurt: a self-hurt: source and by the player itself, kind player (no attack-cancel check)");
  bh::g_self_hurt.player = kHsP + 4;
  behaviour_player_hurt(hub::Next{}, &c, B);
  check(bh::g_hurt_seen.n == 2 && bh::g_hurt_seen.source == 0 && bh::g_hurt_seen.sk == bh::K_NONE &&
            bh::g_hurt_seen.by == 0 && g_cancelled_asks == 1,
        "player_hurt: the mark on another player: the attacker handle's entity as before");
  bh::g_self_hurt = {};
  behaviour_player_hurt(hub::Next{}, &c, B);
  check(bh::g_hurt_seen.n == 3 && bh::g_hurt_seen.source == 0 && g_cancelled_asks == 2, "player_hurt: no mark: as before");
}

// shot_path's call site (behaviour_shot_think -> behaviour_shot_path): the origin and facing before the first update,
// the position = origin + (mirror dx, dy) at the summed age, the velocity the step from the last point; no answer: nothing.
// Position / velocity are the MODULE OBJECT's +0x5C..+0x68 (the wrapper's are other fields: game 7d crash, 2026-12-03)
static void shot_path_site() {
  reset_state();
  if (!declare("pathshot", kShotSlot, true, false, {{"template", "legion_body"}}, "legion_body", 0x1D88)) return void(g_fail++);
  bh::EnemyDecl& d = bh::g_enemy_decls[bh::g_nenemy_decls - 1];
  char why[128] = "";
  check(bh::enemy_option_parse(&d.o, "path", "pp", why, sizeof why, true), "path: option path parses on a shot");
  d.o.path_fn = 0;   // (the manifest's check sets it; test_bh_pure covers that)
  g_module_fn = nullptr;
  shot_objects(kShotSlot + 0x1D88, 0x324, 1);
  putf(kShotObj + 0x5C, 100.0f), putf(kShotObj + 0x60, 200.0f), putf(kShotObj + 0x64, -30.0f), putf(kShotObj + 0x68, 0);
  put32(kWrapper + 0x5C, 0x8A5C5C5C), put32(kWrapper + 0x64, 0x8A646464);   // (the wrapper's own fields: never written)
  g_ctx.r[3] = kWrapper;
  behaviour_shot_made(hub::Next{0, 0}, &g_ctx, B);
  bool was = g_rec;
  g_rec = false;
  bh::g_path_off = false;
  g_ctx.r[3] = kShotObj, g_ctx.f1 = 0.25;
  behaviour_shot_think(&g_ctx, B);
  check(bh::g_path_t == 0.25 && getf(kShotObj + 0x5C) == 97.5f && getf(kShotObj + 0x60) == 205.0f,
        "path: frame 1: origin (100, 200) + (-10 * 0.25, 5): started moving left, x mirrored");
  check(getf(kShotObj + 0x64) == -10.0f && getf(kShotObj + 0x68) == 20.0f, "path: frame 1: velocity = step / dt");
  g_ctx.r[3] = kShotObj, g_ctx.f1 = 0.125;
  behaviour_shot_think(&g_ctx, B);
  check(bh::g_path_t == 0.375 && getf(kShotObj + 0x5C) == 96.25f && getf(kShotObj + 0x60) == 205.0f,
        "path: frame 2: age summed (0.375), from the same origin");
  check(getf(kShotObj + 0x64) == -10.0f && getf(kShotObj + 0x68) == 0.0f, "path: frame 2: velocity from the last point");
  bh::g_path_off = true;
  putf(kShotObj + 0x5C, 1.0f);
  g_ctx.r[3] = kShotObj, g_ctx.f1 = 0.25;
  behaviour_shot_think(&g_ctx, B);
  check(getf(kShotObj + 0x5C) == 1.0f && getf(kShotObj + 0x64) == -10.0f, "path: no answer: nothing written");
  check(get32(kWrapper + 0x5C) == 0x8A5C5C5C && get32(kWrapper + 0x64) == 0x8A646464, "path: the wrapper's +0x5C/+0x64 untouched");
  bh::g_path_off = false;
  g_rec = was;
  memset(g_bh_shot_map, 0, sizeof g_bh_shot_map);
}

// A base-game enemy hurt, or read through hod's enemy fields, while a mod declares enemies (a player's 0.7.1 crash files,
// 2026-12-04: dxgi raw_ld32 <- readable4 <- behaviour_game_enemy_decl <- bh::ev_hurt <- behaviour_damage_scale, reading
// guest 0x3F800000): kBhModuleObjAt is 62 KB past the object's start, so on an object that isn't a stand-in it holds
// some other object's bytes (1.0f there) and probing that as a pointer faults. Only stand-ins the constructor hook gave
// a vtable copy (a map entry) are looked at; the declared enemy beside it still answers.
static void base_enemy_probes() {
  reset_state();
  if (!declare("bomber", kSlot, false, true, {{"template", "bat"}}, "bat", 0x1D90)) return void(g_fail++);
  enemy_objects(kSlot + 0x1D90, true, false);
  made();
  check(g_bh_enemy_copy[0].copy != 0, "base enemy probes: the declared enemy got its copy");
  const uint32_t base = 0x160000;   // (a base enemy: enemy flag, its +62424 word another object's 1.0f)
  g_blocks.push_back({"base", base, 0x10000});
  put32(base + 8, 4);
  put32(base + kBhModuleObjAt, 0x3F800000);
  const uint32_t base2 = 0x180000;  // (the second crash: 0x00100000 there; here an address the fake memory lacks)
  g_blocks.push_back({"base2", base2, 0x10000});
  put32(base2 + 8, 4);
  put32(base2 + kBhModuleObjAt, 0x00500000);
  int miss = g_probe_miss;
  double v = -1;
  check(behaviour_game_enemy_decl(B, base) == -1 && behaviour_game_enemy_decl(B, base2) == -1,
        "base enemy probes: a base enemy is no declared enemy");
  check(behaviour_game_enemy_field(B, base, bh::EF_DEATH_TICKS, &v) && v == 0, "base enemy probes: its death ticks read 0");
  behaviour_enemy_absorb(B, base);
  check(g_probe_miss == miss, "base enemy probes: no probe of a non-pointer (no caught fault, no crash file in the game)");
  for (int s = 0; s < kBhEnemyMap; s++)
    if (g_bh_enemy_map[s].obj) check(!g_bh_enemy_map[s].absorb, "base enemy probes: absorbing a base enemy marks no entry");
  check(behaviour_game_enemy_decl(B, kStandin) == 0, "base enemy probes: the declared stand-in still answers");
  behaviour_enemy_absorb(B, kStandin);
  bool marked = false;
  for (int s = 0; s < kBhEnemyMap; s++)
    if (g_bh_enemy_map[s].obj == kObj && g_bh_enemy_map[s].standin == kStandin) marked = g_bh_enemy_map[s].absorb;
  check(marked, "base enemy probes: the declared stand-in's absorb still lands");
  put32(kStandin + kBhModuleObjAt, 0x3F800000);   // (its slot reused by another object: the old entry no longer pairs)
  check(behaviour_game_enemy_decl(B, kStandin) == -1 && g_probe_miss == miss,
        "base enemy probes: a stale entry whose stand-in no longer names its object is no declared enemy, unprobed");
  reset_state();
  g_out.clear();
}

int main(int argc, char** argv) {
  g_record = argc > 1 && !strcmp(argv[1], "--record");
  fixture_bat_instead("a2_1_bat_instead.txt", true, false);
  fixture_bat_beside("a2_2_bat_beside.txt", true);
  fixture_legion("a2_3_legion_beside.txt", "1-30", true);
  fixture_legion("a2_4_legion_layers.txt", "3-7", false);
  fixture_bat_instead("a2_5_bat_no_sprite.txt", false, false);
  fixture_shots();
  // (beside declarations whose death answer is not beside: the template's think is off for the sequence, so the
  //  Bat syncs its sprite and Legion's death_beside lines don't run)
  fixture_bat_beside("a2_7_bat_beside_seq_off.txt", false);
  fixture_legion("a2_8_legion_seq_off.txt", "1-30", true, false);
  if (!g_record) {   // (spec v0.30 F's one difference, written by hand; and the refusals)
    fixture_bat_instead("a2_9_bat_mismatch.txt", true, true);
    refusals();
    shot_level_reads();
    vt_copies();
    body_frames();
    equip_menu_calls();
    net_resend();
    martial_rows();
    weapon_clip_and_anchor();
    menu_items_rows();
    item_name_rows();
    subweapon_cost_site();
    menu_value_rows();
    martial_bridge();
    con_mnd_bridge();
    grant_calls();
    menu_draw_rows();
    menu_draw_pages();
    menu_palette_rows();
    menu_column_rows();
    small_calls_game();
    hurt_self_rows();
    self_hp_rows();
    player_hurt_rows();
    hurtbox_site();
    shot_path_site();
    base_enemy_probes();
  }
  bool old_code = false;
  if (FILE* f = fopen("golden\\a2_names.txt", "rb")) {
    char line[64] = "";
    old_code = fgets(line, sizeof line, f) && !strncmp(line, "# old option code", 17);
    fclose(f);
  }
  printf("block_ok calls the game would refuse (n < 4 or n > 4096): %d%s\n", g_gate_bad,
         old_code ? " (the old option code: expected)" : "");
  if (g_gate_bad && !old_code) g_fail++, printf("FAIL the new code gates writes with block_ok sizes the game refuses\n");
  printf("fields golden: %d ok, %d failed\n", g_ok, g_fail);
  return g_fail ? 1 : 0;
}
