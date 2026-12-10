// Offline harness for tools/hodproxy/charhost.h (the host characters' guest half, H5) with the real engine: Simon's
// unpacked image (out\simon_image.bin, from tools/charhost template.unpack) at its own base 0x835A0000 in a fake guest
// space, its id stub patched to seat 13, one player object, and the game calls the guest half makes (the clone's
// allocator, the state-object constructor, TryHurt, the no-floor check, vt[4], the martial query) as stubs.
// usage (from tools\hodproxy\tests\harness): out\test_charhost.exe   (exit 0 when every check passed)
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <array>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <string>
#include <vector>

static std::string g_logtext;
static void logf(const char* fmt, ...) {
  char buf[1024];
  va_list a;
  va_start(a, fmt);
  vsnprintf(buf, sizeof buf, fmt, a);
  va_end(a);
  g_logtext += buf;
  g_logtext += '\n';
}
static void sink(const char* line) {
  g_logtext += line;
  g_logtext += '\n';
}
static bool readable(const void* p, size_t n) {
  MEMORY_BASIC_INFORMATION mi;
  return p && VirtualQuery(p, &mi, sizeof mi) && mi.State == MEM_COMMIT &&
         (uintptr_t)p + n <= (uintptr_t)mi.BaseAddress + mi.RegionSize;
}
namespace collshapes {
inline uint64_t fnv64(const void* p, size_t n) {
  uint64_t h = 0xcbf29ce484222325ull;
  for (size_t i = 0; i < n; i++) h = (h ^ ((const uint8_t*)p)[i]) * 0x100000001b3ull;
  return h;
}
}  // namespace collshapes
#include "../../../../tools/hodproxy/behaviour/bh_thread.h"
#include "../../../../tools/hodproxy/behaviour/bh_engine.h"
#include "../../../../tools/hodproxy/hub.h"
static uint64_t& reg(void* ctx, int n) {
  int i = n == 3 ? 0 : n == 0 ? 1 : n == 1 ? 2 : n == 2 ? 3 : n;
  return ((uint64_t*)ctx)[i];
}
static uint32_t ld32(uint8_t* base, uint32_t a) { return _byteswap_ulong(*(uint32_t*)(base + a)); }
static void st32(uint8_t* base, uint32_t a, uint32_t v) { *(uint32_t*)(base + a) = _byteswap_ulong(v); }
static bool gok(uint8_t* base, uint32_t a, uint32_t n, uint32_t align = 4) {
  if (!a || (a & (align - 1)) || uint64_t(a) + n > 0x100000000ull) return false;
  return readable(base + a, n);
}
#include "../../../../tools/hodproxy/hubcore.h"
#include "../../../../tools/hodproxy/gamecore.h"
#include "../../../../tools/hodproxy/charhost.h"
static bool behaviour_air_jumps_owned(uint32_t) { return false; }   // (features.h's; no air_jumps modifier here)

static int g_fail, g_pass;
#define CHECK(c, what)                                \
  do {                                                \
    if (c) g_pass++;                                  \
    else {                                            \
      g_fail++;                                       \
      printf("FAIL: %s (line %d)\n", what, __LINE__); \
    }                                                 \
  } while (0)

static uint8_t* B;
constexpr uint32_t IMG = 0x835A0000, ENT = 0x10000000, CTRL = 0x10001000, BODY = 0x10002000, JUMP = 0x10003000,
                   INP = 0x10004000, OBJ37 = 0x10005000, OBJ23 = 0x10005200, HEAP = 0x10100000, GHEAP = 0x10200000, FN_ALLOC = 0x82000010,
                   TH_ENTER = 0x82100000, TH_UPDATE = 0x82100008, TH_EXIT = 0x82100010, TH_CMD = 0x82100018,
                   TH_SET = 0x82100020, TH_VOICE = 0x82100028, CUE_DAM = IMG + 0x1C68;
static void put(uint32_t a, uint32_t v) { st32(B, a, v); }
static uint32_t get(uint32_t a) { return ld32(B, a); }
static void putf(uint32_t a, float f) {
  uint32_t v;
  memcpy(&v, &f, 4);
  put(a, v);
}
static float getf(uint32_t a) { return gc::rdf(B, a); }
static void commit(uint32_t a, uint32_t n) { VirtualAlloc(B + (a & ~0xFFFu), n + (a & 0xFFF), MEM_COMMIT, PAGE_READWRITE); }

// ---- the game calls
struct Call {
  uint32_t fn;
  uint64_t a[8];
};
static std::vector<Call> g_calls;
static uint32_t g_heap = HEAP, g_gheap = GHEAP;
static bool g_hurt, g_nofloor;
static int count_calls(uint32_t fn) {
  int n = 0;
  for (auto& c : g_calls) n += c.fn == fn;
  return n;
}
static void thunk_call(uint32_t fn, uint32_t r3) {
  uint64_t ctx[64] = {};
  reg(ctx, 3) = r3;
  if (fn == TH_ENTER) charhost_thunk_enter(ctx, B);
  if (fn == TH_UPDATE) charhost_thunk_update(ctx, B);
  if (fn == TH_EXIT) charhost_thunk_exit(ctx, B);
}
static bool fake_call(void*, uint8_t* b, uint32_t fn, const uint64_t* args, int n, uint64_t* r3, const double*, double*) {
  Call c{fn, {}};
  for (int i = 0; i < n && i < 8; i++) c.a[i] = args[i];
  g_calls.push_back(c);
  uint64_t ret = 0;
  if (fn == FN_ALLOC) {
    ret = g_heap, g_heap += 0x40;
  } else if (fn == IMG + 0x1C6F8) {   // (the constructor: +0 base vtable, +4 ctrl, +8 body, +12 input, +16 0)
    uint32_t o = (uint32_t)args[0], ctrl = (uint32_t)args[1];
    put(o, IMG + 0x3584), put(o + 4, ctrl), put(o + 8, get(ctrl + 88)), put(o + 12, get(ctrl + 704)), putf(o + 16, 0);
  } else if (fn == IMG + 0x1C760) {   // (TryHurt: on a hit, exit (vt[2]) then setState 26)
    if (g_hurt) {
      uint32_t o = (uint32_t)args[0];
      thunk_call(get(get(o) + 8), o);
      put(get(o + 4) + 580, 26);
      ret = 1;
    }
  } else if (fn == IMG + 0x1C8B0) {
    ret = g_nofloor ? 1 : 0;
  } else if (fn == IMG + 0x1BEF8) {   // (an attack state's vt[5], start motion: 584, the restart flags, rate 1, obj+28)
    uint32_t o = (uint32_t)args[0], ctrl = get(o + 4);
    put(ctrl + 584, (uint32_t)args[1]), b[ctrl + 7] = 1, b[ctrl + 8] = 1, putf(ctrl + 12, 1.0f), put(o + 28, (uint32_t)args[2]);
  } else if (fn == IMG + 0x14638) {   // (the stock martial query: art -1, type 9)
    put((uint32_t)args[2], 9), put((uint32_t)args[3], 0xFFFFFFFF);
  } else if (fn == IMG + 0x11378) {   // (the stock voice cue: indexes 6-11 name VX_CIM_DAM, others none)
    ret = args[1] >= 6 && args[1] <= 11 ? CUE_DAM : 0;
  }
  if (r3) *r3 = ret;
  (void)b;
  return true;
}
static uint32_t fake_alloc(void*, uint8_t*, uint32_t bytes) {
  uint32_t a = g_gheap;
  g_gheap += (bytes + 15) & ~15u;
  return a;
}

// ---- the engine's bridge (as features.h's, over the fake space)
static bool bridge_field(uint8_t* b, uint32_t p, int f, double* out) {
  uint32_t ctrl = gc::rd(b, p + 0x924);
  switch (f) {
    case bh::PF_CHARACTER: {
      int id = chg::character_id(b, ctrl);
      return id >= 0 && (*out = id, true);
    }
    case bh::PF_LOCAL: return *out = gc::rd(b, p + 0x930) == 1, true;
    case bh::PF_NUMBER: return *out = (int32_t)gc::rd(b, p + 0x938), true;
    case bh::PF_HP: return *out = 100, true;
    case bh::PF_ALIVE: return *out = 1, true;
    case bh::PF_X: return *out = 100, true;
    case bh::PF_Y: return *out = 200, true;
    default: return false;
  }
}
static int bridge_strike(void*, uint8_t*, const bh::StrikeReq&) { return 1; }

static void world(bool local) {
  memset(B + ENT, 0, 0x6000);
  put(ENT + 8, 2), put(ENT + 0x924, CTRL), put(ENT + 0x930, local ? 1 : 0), put(ENT + 0x938, 0);
  put(CTRL, IMG + 0x28E8), put(CTRL + 88, BODY), put(CTRL + 0x88, JUMP), put(CTRL + 704, INP);
  put(CTRL + 556, local ? 1 : 0), put(CTRL + 572, 1), putf(CTRL + 564, 1.0f / 60);
  put(CTRL + 92 + 4 * 37, OBJ37), put(OBJ37, IMG + 0x2DB0), put(OBJ37 + 4, CTRL), put(OBJ37 + 8, BODY);
  put(CTRL + 92 + 4 * 23, OBJ23), put(OBJ23, IMG + 0x2D68), put(OBJ23 + 4, CTRL), put(OBJ23 + 8, BODY);   // (state 23's own)
  putf(BODY + 316, 90);
  put(INP, 0), put(INP + 4, 0);
}
static std::string g_root;
static void write_text(const std::string& path, const std::string& s) {
  FILE* f = fopen(path.c_str(), "wb");
  if (!f) exit(2);
  fwrite(s.data(), 1, s.size(), f);
  fclose(f);
}
static std::string read_text(const std::string& path) {
  FILE* f = fopen(path.c_str(), "rb");
  if (!f) return "";
  std::string s;
  char buf[4096];
  size_t n;
  while ((n = fread(buf, 1, sizeof buf, f)) > 0) s.append(buf, n);
  fclose(f);
  return s;
}
static void load(const char* list) {
  for (int i = 0; i < bh::g_nmods; i++) bh::loaded_free(bh::g_mods[i]);
  bh::g_nmods = 0;
  g_logtext.clear();
  for (auto& p : chg::g_hp) p = chg::HostPlayer{};
  for (auto& s : chg::g_seat) s = chg::SeatClone{};
  for (auto& r : g_mmap) r = CharhostMotionMap{};
  SetEnvironmentVariableA("HOD_BEHAVIOUR", list);
  SetEnvironmentVariableA("HOD_FEATURE_DATA", g_root.c_str());
  bh::load_mods(1, sink);
}
static bool has(const char* s) { return g_logtext.find(s) != std::string::npos; }
static int before() {
  uint64_t ctx[64] = {};
  return charhost_before(ctx, B, ENT);
}
static void after(int seat) {
  uint64_t ctx[64] = {};
  charhost_after(ctx, B, ENT, seat);
}
// One frame as the proxy runs it: before, the engine's player update (timers), the base update's state dispatch, after
static void frame(bool dispatch = true) {
  int seat = before();
  {
    bh::GameScope s(B, B);
    bh::ev_frame_mark();
    bh::ev_before_update(1.0 / 60, ENT, 0);
  }
  if (seat >= 0) charhost_motion_map(B, ENT, seat);   // (features.h: right after before_update)
  if (dispatch) {   // (the base update: a requested state, its enter once, then its update)
    uint32_t next = get(CTRL + 580);
    if (next) put(CTRL + 576, get(CTRL + 572)), put(CTRL + 572, next), put(CTRL + 580, 0), put(CTRL + 560, 0);
    uint32_t obj = get(CTRL + 92 + 4 * get(CTRL + 572));
    if (obj && get(obj) == chg::g_seat[1].vt_copy && chg::g_seat[1].vt_copy) {
      if (!get(CTRL + 560)) thunk_call(get(get(obj)), obj), put(CTRL + 560, 1);
      thunk_call(get(get(obj) + 4), obj);
    }
  }
  {
    bh::GameScope s(B, B);
    bh::ev_player_update(1.0 / 60, ENT, 0, 100.f);
  }
  if (seat >= 0) after(seat);
}

static void test_setup_and_smoke() {
  world(true);
  std::string src = "..\\..\\..\\..\\tools\\hodproxy\\behaviour\\proof\\proof-nathan-host\\smoke\\";
  std::string d = g_root + "\\behaviour\\smoke";
  CreateDirectoryA((g_root + "\\behaviour").c_str(), nullptr);
  CreateDirectoryA(d.c_str(), nullptr);
  write_text(d + "\\behaviour.txt", read_text(src + "behaviour.txt"));
  write_text(d + "\\main.lua", read_text(src + "main.lua"));
  load("smoke");
  CHECK(has("behaviour: 1 of 1 mods loaded"), "smoke loads");
  g_calls.clear();
  int seat = before();
  CHECK(seat == 13, "the seat-13 player is a host player");
  CHECK(chg::g_seat[1].ok && chg::g_seat[1].base == IMG && chg::g_seat[1].input_off == 704, "the clone checks out");
  uint32_t vt = chg::g_seat[1].vt_copy;
  CHECK(vt && get(vt) == TH_ENTER && get(vt + 4) == TH_UPDATE && get(vt + 8) == TH_EXIT && get(vt + 12) == IMG + 0x19DA0 &&
            get(vt + 16) == IMG + 0x1CB18,
        "the slot vtable: three thunks, the template's accept/reset");
  CHECK(get(OBJ37) == vt, "slot 37's native object gets the slot vtable");
  bool made = true;
  for (int s = 38; s <= 52; s++) {
    uint32_t o = get(CTRL + 92 + 4 * s);
    made = made && o >= HEAP && get(o) == vt && get(o + 4) == CTRL && get(o + 8) == BODY && get(o + 12) == INP;
  }
  CHECK(made && count_calls(FN_ALLOC) == 15 && count_calls(IMG + 0x1C6F8) == 15, "slots 38-52: made by the clone's allocator and constructor");
  CHECK(get(CTRL + 92 + 4 * 53) == 0 && get(CTRL + 92 + 4 * 36) == 0, "no other slot touched");
  CHECK(get(IMG + 0x28E8 + 268 * 4) == IMG + 0x14638, "no commands: the martial query word stays");
  CHECK(has("smoke: spawn character=smoke seat=13 walk_base=90.0"), "character_spawn ran (hod.character, the fields)");
  g_calls.clear();
  CHECK(before() == 13 && !count_calls(FN_ALLOC), "the next update: nothing made again");
  // the smoke's timer: 2 s, then every 4 s; enter, updates (with the interrupts first), exit
  for (int i = 0; i < 60 * 6 + 10 && !has("smoke: enter"); i++) frame();
  CHECK(has("smoke: enter from=1") && get(CTRL + 572) == 37, "set_state -> the game's change -> enter");
  CHECK(has("smoke: update n=1 vx=120") && has("smoke: strike ok"), "the script update ran (velocity, strike)");
  CHECK(count_calls(IMG + 0x1C760) >= 1 && count_calls(IMG + 0x1C8B0) >= 1, "TryHurt and the no-floor check ran first");
  for (int i = 0; i < 60 && !has("smoke: exit"); i++) frame();
  CHECK(has("leaving") && has("smoke: exit to=1") && get(CTRL + 572) == 1, "back to idle: the engine ran exit (after-update)");
  // a hit inside a script state: TryHurt exits it (vt[2] = the exit thunk), the update zeroes the velocity, vt[4]
  g_logtext.clear();
  put(CTRL + 580, 37);
  frame();
  putf(BODY + 336, 50), putf(BODY + 344, 7);
  g_logtext.clear();
  g_hurt = true;
  g_calls.clear();
  frame();
  g_hurt = false;
  int vt4 = count_calls(IMG + 0x1CB18);
  CHECK(has("smoke: exit to=nil") && getf(BODY + 336) == 0 && getf(BODY + 344) == 0 && vt4 == 1,
        "Q1: a hit in a script state exits it, zeroes body+336..348, resets the attack fields");
  CHECK(!has("smoke: update n="), "Q1: the script update is skipped on a hit");
  frame();
  CHECK(get(CTRL + 572) == 26, "Q1: the hurt state follows");
  int n_exit = 0;
  for (size_t at = g_logtext.find("smoke: exit"); at != std::string::npos; at = g_logtext.find("smoke: exit", at + 1)) n_exit++;
  CHECK(n_exit == 1, "Q1: exit ran once (the after-update saw it done)");
  // a new stage: the player object rebuilt at the same addresses (init made only the native state objects)
  for (int s = 38; s <= 52; s++) put(CTRL + 92 + 4 * s, 0);
  put(OBJ37, IMG + 0x2DB0), put(CTRL + 572, 1), put(CTRL + 580, 0);
  g_calls.clear();
  g_logtext.clear();
  CHECK(before() == 13 && count_calls(FN_ALLOC) == 15 && get(OBJ37) == chg::g_seat[1].vt_copy &&
            get(get(CTRL + 92 + 4 * 38)) == chg::g_seat[1].vt_copy,
        "a rebuilt player object at the same addresses: set up again");
  CHECK(has("smoke: spawn character=smoke"), "a rebuilt player object: character_spawn again");
  g_calls.clear();
  CHECK(before() == 13 && !count_calls(FN_ALLOC), "and only once");
}

// base_template (FAIL EM2): an ordinary Soma player's module runs the title update's code (dllSoma.dllp), so it is
// recognised by the TU2 fingerprints as well as the plain ones; anything else is no template, with one log line per
// ctrl vtable. Vectors: out\test_tu2_words.h (find_tu2_sigs.py --words: game code, never committed)
#if __has_include("out/test_tu2_words.h")
#include "out/test_tu2_words.h"
static void base_module(uint32_t base, uint32_t ctor_rva, const uint32_t* ctor, int nc, uint32_t th_rva,
                        const uint32_t* th, int nt, uint32_t ctrl, int id) {
  commit(base, 0x30000);
  for (int i = 0; i < nc; i++) put(base + ctor_rva + 4 * i, ctor[i]);
  for (int i = 0; i < nt; i++) put(base + th_rva + 4 * i, th[i]);
  uint32_t vt = base + 0x2E50, stub = base + 0x100;
  put(stub, 0x38600000u | (uint32_t)id), put(stub + 4, 0x4E800020u);   // (entry 144: li r3,id; blr)
  put(vt + 144 * 4, stub);
  commit(ctrl, 0x1000);
  put(ctrl, vt);
}
static void test_base_template_tu2() {
  const uint32_t C1 = 0x10030000, C2 = 0x10031000, C3 = 0x10032000, C4 = 0x10033000, C5 = 0x10034000;
  base_module(0x83090000, 0x1B148, kSoma_ctor_tu2, 26, 0x1B1B0, kSoma_tryhurt_tu2, 84, C1, 0);   // (the game's)
  base_module(0x830C0000, 0x1B020, kSoma_ctor_plain, 26, 0x1B088, kSoma_tryhurt_plain, 84, C2, 0);
  base_module(0x830F0000, 0x1B148, kSoma_ctor_tu2, 26, 0x1B1B0, kSoma_tryhurt_tu2, 84, C3, 0);
  put(0x830F0000 + 0x1B1B0 + 4 * 30, get(0x830F0000 + 0x1B1B0 + 4 * 30) ^ 0x10);   // (one TryHurt word off)
  base_module(0x83120000, 0x1B148, kSoma_ctor_tu2, 26, 0x1B1B0, kSoma_tryhurt_tu2, 84, C4, 13);   // (a host seat)
  base_module(0x83150000, 0x1B020, kSoma_ctor_tu2, 26, 0x1B088, kSoma_tryhurt_tu2, 84, C5, 0);   // (TU2 words, plain rvas)
  g_logtext.clear();
  const charhost::Template* t = chg::base_template(B, C1);
  CHECK(t && !strcmp(t->name, "soma"), "a TU2 Soma module: base template soma");
  CHECK(g_logtext.find("ctrl vtable 83092E50): base template soma (TU2 code)") != std::string::npos, "its log line");
  t = chg::base_template(B, C2);
  CHECK(t && !strcmp(t->name, "soma"), "a plain Soma module: still soma");
  CHECK(g_logtext.find("ctrl vtable 830C2E50): base template soma (plain code)") != std::string::npos,
        "its log line says plain");
  CHECK(!chg::base_template(B, C3), "a TryHurt word off: no template");
  CHECK(g_logtext.find("ctrl vtable 830F2E50): no base template matches") != std::string::npos, "one line says so");
  CHECK(!chg::base_template(B, C4), "a host seat (id 13): none, and no check");
  CHECK(!chg::base_template(B, C5), "TU2 words at the plain rvas: none");
  size_t n = g_logtext.size();
  t = chg::base_template(B, C1);
  CHECK(t && !strcmp(t->name, "soma"), "cached: soma again");
  CHECK(!chg::base_template(B, C3) && g_logtext.size() == n, "cached: no second log line");
  CHECK(g_logtext.find("83122E50") == std::string::npos, "the host seat logs nothing");
  CHECK(g_logtext.find("ctrl vtable 83152E50): no base template matches") != std::string::npos, "nor TU2 words moved");
}
#else
static void test_base_template_tu2() { printf("SKIP base_template TU2: out\\test_tu2_words.h missing\n"); }
#endif

// attack_speed's "attacking" test (features.h behaviour_attacking, extracted; B-proxy-attack-speed-state53): the attack
// kind ctrl+608 0-5 or the busy byte ctrl+597, or the state is the player's template's X / Y action state (53, the co-op
// skeleton form's throw, where ctrl+608 stays 6). A base Simon module (the image copied to IMG2 without the seat patch,
// id 10), the seat-13 clone once charhost checked it, a module no template matches
#include "out/charhost_extract.inc"
static void test_attacking_state53() {
  bool all53 = true;
  for (int i = 0; i < charhost::kNumTemplates; i++) all53 = all53 && charhost::action_state(charhost::kTemplates[i]) == 53;
  CHECK(all53, "every template's action state (native_off action_53's redirect source) is 53");
  const uint32_t IMG2 = 0x83700000, C1 = 0x10040000, C2 = 0x10041000, C3 = 0x10042000;
  commit(IMG2, 0x80000), commit(C1, 0x3000);
  memcpy(B + IMG2, B + IMG, 0x80000);
  put(IMG2 + 0x11150, 0x3860000A);   // (entry 144: li r3,10, base Simon; the copied vtable's words still point at IMG)
  put(IMG2 + 0x28E8 + 144 * 4, IMG2 + 0x11150);
  put(C1, IMG2 + 0x28E8), put(C2, IMG + 0x28E8), put(C3, 0x10043000);   // (C3: a vtable in no template's module)
  auto at = [](uint32_t c, uint32_t st, uint32_t kind, uint8_t busy) {
    put(c + 572, st), put(c + 608, kind), B[c + 597] = busy;
  };
  at(C1, 53, 6, 0);
  CHECK(chg::character_id(B, C1) == 10 && behaviour_attacking(B, C1), "base Simon in state 53 (ctrl+608 6): attacking");
  at(C1, 52, 6, 0);
  CHECK(!behaviour_attacking(B, C1), "base Simon in state 52, no attack kind: not attacking");
  at(C1, 1, 6, 0);
  CHECK(!behaviour_attacking(B, C1), "idle: not attacking");
  at(C1, 23, 2, 0);
  CHECK(behaviour_attacking(B, C1), "attack kind 2: attacking (as before)");
  at(C1, 1, 6, 1);
  CHECK(behaviour_attacking(B, C1), "the busy byte: attacking (as before)");
  at(C3, 53, 6, 0);
  CHECK(!behaviour_attacking(B, C3), "a module no template matches, state 53: not attacking");
  CHECK(!behaviour_attacking(B, 0) && !behaviour_attacking(B, 0x7FFF0000), "no ctrl, unreadable ctrl: not attacking");
  // the seat-13 host clone: only once charhost checked it
  world(true);
  load("smoke");
  CHECK(before() == 13 && chg::g_seat[1].ok, "seat 13's clone checked");
  at(C2, 53, 6, 0);
  CHECK(behaviour_attacking(B, C2), "the seat-13 clone in state 53: attacking");
  chg::g_seat[1].ok = false;
  CHECK(!behaviour_attacking(B, C2), "a seat clone that did not pass charhost's check: not attacking in state 53");
  chg::g_seat[1].ok = true;
}

static void test_fail_closed() {
  world(true);
  uint32_t a = IMG + 0x1C760 + 8, keep = get(a);
  put(a, keep ^ 0x00000400);   // (a byte of TryHurt changed)
  load("smoke");
  CHECK(before() == -1, "a clone whose TryHurt differs: not a host player");
  CHECK(has("behaviour: seat 13 (host simon) off: TryHurt at 835BC760 differs from host simon's"), "one log line says why");
  CHECK(get(OBJ37) == IMG + 0x2DB0, "nothing changed in the clone");
  put(a, keep);
}

static void test_commands_native_off() {
  world(true);
  std::string d = g_root + "\\behaviour\\hero";
  CreateDirectoryA(d.c_str(), nullptr);
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ndata characters\ndata cmds\ncharacter hero 13 simon\n");
  write_text(d + "\\main.lua", "hod.state{id = \"dash\"}\n");
  write_text(d + "\\characters.json",
             "{\"hero\": {\"host\": \"simon\", \"states\": [\"dash\"], \"native_off\": [\"weapon_y\", \"action_53\"],"
             " \"move\": {\"walk_speed\": 1.5}, \"commands\": \"cmds\"}}");
  write_text(d + "\\cmds.json", "{\"martial_query\": [{\"command\": 0, \"art\": 11, \"type\": 10}]}");
  load("hero");
  CHECK(has("behaviour: 1 of 1 mods loaded"), "hero loads");
  CHECK(before() == 13, "hero: a host player");
  CHECK(get(IMG + 0x28E8 + 268 * 4) == TH_CMD, "commands: the clone's martial query word points to the thunk");
  CHECK(getf(BODY + 316) == 135, "move.walk_speed 1.5 at spawn: walk_base 135");
  uint64_t ctx[64] = {};
  reg(ctx, 3) = CTRL, reg(ctx, 4) = 0, reg(ctx, 5) = 0x10006000, reg(ctx, 6) = 0x10006004;
  charhost_thunk_command(ctx, B);
  CHECK(get(0x10006000) == 10 && get(0x10006004) == 11, "command 0: type 10, art 11");
  reg(ctx, 4) = 3;
  g_calls.clear();
  charhost_thunk_command(ctx, B);
  CHECK(count_calls(IMG + 0x14638) == 1 && get(0x10006000) == 9 && get(0x10006004) == 0xFFFFFFFF, "command 3: the stock answer");
  // native_off: weapon_y's pressed 0x40 out of the input object, its state 53 and action_53's redirect
  put(INP + 4, 0x40 | 0x20 | 0x80);
  put(CTRL + 580, 53);
  before();
  CHECK(get(INP + 4) == (0x20 | 0x80), "weapon_y: pressed 0x40 taken out, the others kept");
  CHECK(get(CTRL + 580) == 1, "a next state 53 becomes the idle state");
  // a remote copy: nothing suppressed
  put(CTRL + 556, 0), put(ENT + 0x930, 0), put(INP + 4, 0x40);
  before();
  CHECK(get(INP + 4) == 0x40, "a remote copy's input is not touched");
  put(CTRL + 556, 1), put(ENT + 0x930, 1);
  // the fallback: the mod off -> the CH-2 line once, a player in a slot to idle, commands native again
  bh::g_mods[0]->mod.off.store(true);
  put(CTRL + 572, 37), put(CTRL + 580, 0);
  before();
  CHECK(has("hero: scripts stopped; playing on the host's own moves"), "CH-2: the line");
  CHECK(get(CTRL + 580) == 1, "CH-2: out of the script state to idle");
  put(INP + 4, 0x40);
  put(CTRL + 572, 1), put(CTRL + 580, 0);
  before();
  CHECK(get(INP + 4) == 0x40, "CH-2: the template's own buttons work again");
  reg(ctx, 4) = 0;
  g_calls.clear();
  charhost_thunk_command(ctx, B);
  CHECK(count_calls(IMG + 0x14638) == 1 && get(0x10006000) == 9, "CH-2: the command answers are withdrawn");
  size_t first = g_logtext.find("scripts stopped");
  CHECK(first != std::string::npos && g_logtext.find("scripts stopped", first + 1) == std::string::npos, "CH-2: once");
}

// T-api-script-only-states: Simon's own command (his weapon skill: init's ctrl+332/336/340 = rva 0x2644 / 0x2648, 1;
// the image's table word 0x2648 = 37) starts state 37, a script slot. With no `commands` answer the martial query
// thunk is installed anyway and answers "no command" (type 0, art -1) for it; a mod's answer still wins; the mod
// fallen: still none (the slot's object is the engine's)
static void test_native_command_into_slot() {
  world(true);
  put(IMG + 0x28E8 + 268 * 4, IMG + 0x14638);   // (the clone's word back to stock: an earlier test installed the thunk)
  put(CTRL + 332, IMG + 0x2644), put(CTRL + 336, IMG + 0x2648), put(CTRL + 340, 1);
  CHECK(get(IMG + 0x2648) == 37, "the image: Simon's command table holds state 37");
  std::string d = g_root + "\\behaviour\\gun";
  CreateDirectoryA(d.c_str(), nullptr);
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ndata characters\ncharacter gun 13 simon\n");
  write_text(d + "\\main.lua", "hod.state{id = \"slide\"}\n");
  write_text(d + "\\characters.json", "{\"gun\": {\"host\": \"simon\", \"states\": [\"slide\"]}}");
  load("gun");
  CHECK(has("behaviour: 1 of 1 mods loaded"), "gun loads");
  CHECK(before() == 13, "gun: a host player");
  CHECK(get(IMG + 0x28E8 + 268 * 4) == TH_CMD, "no commands, but a native command into a slot: the thunk is installed");
  uint64_t ctx[64] = {};
  reg(ctx, 3) = CTRL, reg(ctx, 4) = 0, reg(ctx, 5) = 0x10006000, reg(ctx, 6) = 0x10006004;
  put(0x10006000, 9), put(0x10006004, 5);
  g_calls.clear();
  g_logtext.clear();
  charhost_thunk_command(ctx, B);
  CHECK(!count_calls(IMG + 0x14638) && get(0x10006000) == 0 && get(0x10006004) == 0xFFFFFFFF,
        "command 0 (-> 37, a slot): no command (type 0, art -1), the stock query not called");
  CHECK(has("seat 13: the host's command 0 would start state 37, a script slot: no command"), "the refusal's line");
  g_logtext.clear();
  charhost_thunk_command(ctx, B);
  CHECK(!has("would start state"), "the line once");
  reg(ctx, 4) = 1;
  g_calls.clear();
  charhost_thunk_command(ctx, B);
  CHECK(count_calls(IMG + 0x14638) == 1 && get(0x10006000) == 9, "command 1 (past ctrl+340): the stock answer");
  put(IMG + 0x2648, 36);   // (a command into a native state: the stock answer)
  reg(ctx, 4) = 0;
  g_calls.clear();
  charhost_thunk_command(ctx, B);
  CHECK(count_calls(IMG + 0x14638) == 1 && get(0x10006000) == 9, "a command into native state 36: the stock answer");
  put(IMG + 0x2648, 37);
  // the mod fallen (CH-2): the slot's object is still the engine's, so the command stays off
  bh::g_mods[0]->mod.off.store(true);
  g_calls.clear();
  charhost_thunk_command(ctx, B);
  CHECK(!count_calls(IMG + 0x14638) && get(0x10006000) == 0, "the mod fallen: still no command into the slot");
  // a mod that answers the command (the Nathan proof's form: commands.json) keeps it: its answer, as before
  put(IMG + 0x28E8 + 268 * 4, IMG + 0x14638);
  std::string h = g_root + "\\behaviour\\hero2";
  CreateDirectoryA(h.c_str(), nullptr);
  write_text(h + "\\behaviour.txt", "api 1\nlua main\ndata characters\ndata cmds\ncharacter hero2 13 simon\n");
  write_text(h + "\\main.lua", "hod.state{id = \"tackle\"}\n");
  write_text(h + "\\characters.json", "{\"hero2\": {\"host\": \"simon\", \"states\": [\"tackle\"], \"commands\": \"cmds\"}}");
  write_text(h + "\\cmds.json", "{\"martial_query\": [{\"command\": 0, \"art\": 11, \"type\": 10}]}");
  world(true);
  put(CTRL + 332, IMG + 0x2644), put(CTRL + 336, IMG + 0x2648), put(CTRL + 340, 1);
  load("hero2");
  CHECK(before() == 13 && get(IMG + 0x28E8 + 268 * 4) == TH_CMD, "hero2: the thunk");
  charhost_thunk_command(ctx, B);
  CHECK(get(0x10006000) == 10 && get(0x10006004) == 11, "hero2: command 0 answers type 10, art 11 (the mod's)");
  put(CTRL + 332, 0), put(CTRL + 336, 0), put(CTRL + 340, 0);
}

// The voice cue as the game calls it (ctrl entry 276, r3 ctrl, r4 index): the clone's word, whatever it holds
static uint32_t voice_cue(uint32_t ctrl, uint32_t index) {
  uint32_t w = get(IMG + 0x28E8 + 276 * 4);
  uint64_t ctx[64] = {};
  reg(ctx, 3) = ctrl, reg(ctx, 4) = index;
  if (w == TH_VOICE) charhost_thunk_voice(ctx, B);
  else if (w == IMG + 0x11378) reg(ctx, 3) = index >= 6 && index <= 11 ? CUE_DAM : 0;
  else reg(ctx, 3) = 0xDEADBEEF;
  return (uint32_t)reg(ctx, 3);
}

// Named motions (the player's table copy at entity+0x74, a state's motion at its enter) and the voice cue word
static void test_motions_voice() {
  world(true);
  std::string d = g_root + "\\behaviour\\moves";
  CreateDirectoryA(d.c_str(), nullptr);
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ndata motions\ncharacter nathan 13 simon\n");
  write_text(d + "\\main.lua",
             "hod.state{id = \"tackle\", motion = \"tackle\"}\n"
             "hod.on(\"character_spawn\", function(p) hod.mute_native_voice(p, true)\n"
             "  hod.after(1, function() hod.log(\"info\", \"go \" .. tostring(hod.set_state(p, \"tackle\"))) end) end)\n");
  write_text(d + "\\motions.json", "{\"tackle\": {\"anim\": 26}, \"whip_spin\": {\"action\": 191, \"anim\": 28}}");
  put(ENT + 0x74 + 8 * 191, 0xFF), put(ENT + 0x74 + 8 * 191 + 4, 2), put(ENT + 0x74 + 8 * 193 + 4, 7);
  const uint32_t voice = IMG + 0x28E8 + 276 * 4;
  load("moves");
  CHECK(has("behaviour: 1 of 1 mods loaded"), "moves loads");
  CHECK(chg::g_seat[1].base == 0 && get(voice) == IMG + 0x11378, "the voice word: stock before");
  CHECK(before() == 13 && chg::g_seat[1].voice_ok, "moves: a host player; the voice word checks out");
  CHECK(get(ENT + 0x74 + 8 * 193) == 26 && get(ENT + 0x74 + 8 * 193 + 4) == 0, "tackle: id 193, anim 26, flags 0");
  CHECK(get(ENT + 0x74 + 8 * 191) == 28 && get(ENT + 0x74 + 8 * 191 + 4) == 2, "whip_spin remaps 191: anim 28, flags kept");
  CHECK(get(ENT + 0x74 + 8 * 192) == 0, "nothing else written");
  CHECK(get(voice) == TH_VOICE, "mute_native_voice: the clone's voice word points at the voice thunk");
  g_calls.clear();
  CHECK(voice_cue(CTRL, 6) == 0 && !count_calls(IMG + 0x11378), "one player, muted: no cue, the stock never asked");
  for (int i = 0; i < 60 * 2 + 5 && get(CTRL + 572) != 37; i++) frame();
  CHECK(get(CTRL + 572) == 37 && get(CTRL + 584) == 193, "entering tackle requests its motion (ctrl+584 = 193)");
  for (int i = 0; i < bh::g_nmods; i++) bh::g_mods[i]->mod.off.store(true);
  CHECK(voice_cue(CTRL, 6) == CUE_DAM, "the mod off: the thunk gives the stock answer at once");
  before();
  CHECK(get(voice) == IMG + 0x11378, "the mod off: the voice word back to stock");
  CHECK(get(ENT + 0x74 + 8 * 193) == 26, "the mod off: the motions stay (CH-2)");
  put(voice, IMG + 0x11378);
}

// hod.motion_map (K7 C4 prep): word 0 of the player's own table copy for the map's ids from the same update; ids
// that leave the map, a cleared map and a fallen mod give back the words they had
static CharhostMotionMap* mmap_rec(uint32_t p) {
  for (auto& r : g_mmap)
    if (r.entity == p) return &r;
  return nullptr;
}
static void test_motion_map() {
  world(true);
  std::string d = g_root + "\\behaviour\\mmap";
  CreateDirectoryA(d.c_str(), nullptr);
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ndata motions\ncharacter nathan 13 simon\n");
  write_text(d + "\\main.lua",
             "step = 0\n"
             "hod.on(\"before_update\", function(p)\n"
             "  step = step + 1\n"
             "  if step == 1 then ok1 = hod.motion_map(p, {[187] = 31, [191] = 33}) end\n"
             "  if step == 3 then ok2 = hod.motion_map(p, {[187] = 32}) end\n"
             "  if step == 5 then ok3 = hod.motion_map(p) end\n"
             "  if step == 7 then hod.motion_map(p, {[188] = 40}) end\n"
             "end, {filter = {character = \"nathan\"}})\n");
  write_text(d + "\\motions.json", "{\"whip_spin\": {\"action\": 191, \"anim\": 28}}");
  put(ENT + 0x74 + 8 * 187, 16), put(ENT + 0x74 + 8 * 188, 17), put(ENT + 0x74 + 8 * 187 + 4, 5);
  load("mmap");
  CHECK(has("behaviour: 1 of 1 mods loaded"), "mmap loads");
  auto w = [](int id) { return get(ENT + 0x74 + 8 * id); };
  frame(false);   // (step 1: the map set inside before_update, held the same update)
  CHECK(w(187) == 31 && w(191) == 33 && get(ENT + 0x74 + 8 * 187 + 4) == 5, "motion_map: 187 -> 31, 191 -> 33, word 1 kept");
  frame(false);
  CHECK(w(187) == 31 && w(191) == 33 && mmap_rec(ENT) && mmap_rec(ENT)->n == 2, "motion_map: held each update, two words remembered");
  frame(false);   // (step 3: only 187, now 32)
  CHECK(w(187) == 32 && w(191) == 28, "motion_map: a new map; 191 back to the named remap's 28");
  frame(false);
  frame(false);   // (step 5: cleared)
  CHECK(w(187) == 16 && w(191) == 28 && w(188) == 17 && !mmap_rec(ENT), "motion_map(p): every word back, the record free");
  frame(false);
  frame(false);   // (step 7: 188 -> 40)
  CHECK(w(188) == 40, "motion_map: mapped again");
  for (int i = 0; i < bh::g_nmods; i++) bh::g_mods[i]->mod.off.store(true);
  frame(false);
  CHECK(w(188) == 17 && w(187) == 16 && w(191) == 28, "the mod off: the words back");
  // a new player object for the seat: a new record, the old object's table untouched
  for (int i = 0; i < bh::g_nmods; i++) bh::g_mods[i]->mod.off.store(false);
  g_mmap[0] = {ENT + 0x10, 268, 1, {187}, {99}, 0};
  frame(false);
  CHECK(w(187) == 16, "a record of another object is never given back into this one's table");
}

// B-proxy-motion-map-per-seat (2026-12-07): two players on one host character (this machine's player and a remote
// copy, both seat 13), each with its own map and record: neither call reaches the other's table, a clear gives back
// only that player's words, a new player object starts with no map, a fallen mod gives every player's words back
static void test_motion_map_two_players() {
  world(true);
  constexpr uint32_t ENT2 = 0x10008000, CTRL2 = 0x10009000;
  memset(B + ENT2, 0, 0x2000);
  put(ENT2 + 8, 2), put(ENT2 + 0x924, CTRL2), put(ENT2 + 0x930, 0), put(ENT2 + 0x938, 1);
  put(CTRL2, IMG + 0x28E8), put(CTRL2 + 556, 0), put(CTRL2 + 572, 1);
  std::string d = g_root + "\\behaviour\\mmap2";
  CreateDirectoryA(d.c_str(), nullptr);
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ncharacter nathan 13 simon\n");
  write_text(d + "\\main.lua",
             "n = {}\n"
             "hod.on(\"before_update\", function(p)\n"
             "  local k = p.is_local and 1 or 2\n"
             "  n[k] = (n[k] or 0) + 1\n"
             "  if k == 1 and n[k] == 1 then ok1 = hod.motion_map(p, {[187] = 31}) end\n"
             "  if k == 2 and (n[k] == 1 or n[k] == 5) then ok2 = hod.motion_map(p, {[187] = 50, [188] = 51}) end\n"
             "  if k == 1 and n[k] == 3 then hod.motion_map(p) end\n"
             "end, {filter = {character = \"nathan\"}})\n");
  for (uint32_t e : {ENT, ENT2}) put(e + 0x74 + 8 * 187, 16), put(e + 0x74 + 8 * 188, 17);
  load("mmap2");
  CHECK(has("behaviour: 1 of 1 mods loaded"), "mmap2 loads");
  auto w = [](uint32_t e, int id) { return get(e + 0x74 + 8 * id); };
  auto frame2 = [&]() {   // (the remote copy's update: its before_update, then the hold, as features.h)
    {
      bh::GameScope s(B, B);
      bh::ev_before_update(1.0 / 60, ENT2, 1);
    }
    charhost_motion_map(B, ENT2, 13);
  };
  frame(false), frame2();
  CHECK(w(ENT, 187) == 31 && w(ENT, 188) == 17 && w(ENT2, 187) == 50 && w(ENT2, 188) == 51,
        "two players on one seat: each table gets its own player's map");
  frame(false), frame2();
  frame(false);   // (this machine's player clears its map: only its own words come back)
  CHECK(w(ENT, 187) == 16 && w(ENT, 188) == 17 && w(ENT2, 187) == 50 && w(ENT2, 188) == 51 && !mmap_rec(ENT) &&
            mmap_rec(ENT2) && mmap_rec(ENT2)->n == 2,
        "a clear gives back only that player's words; the other's record keeps its two");
  frame2(), frame(false);
  CHECK(w(ENT, 187) == 16 && w(ENT2, 187) == 50, "held: no flip between the two players' tables");
  {
    int32_t id[16], an[16];
    bh::GameScope s(B, B);
    bh::char_spawn(ENT2, 1, 13);   // (a new player object at ENT2: no map until its script sends one)
    CHECK(bh::char_motion_map(13, ENT2, id, an, 16) == 0, "a new player object starts with no map");
  }
  frame2();
  CHECK(w(ENT2, 187) == 16 && w(ENT2, 188) == 17 && !mmap_rec(ENT2), "its old words given back, the record free");
  frame2();   // (its fifth update: mapped again)
  CHECK(w(ENT2, 187) == 50 && w(ENT2, 188) == 51 && w(ENT, 187) == 16, "the new object's own map");
  for (int i = 0; i < bh::g_nmods; i++) bh::g_mods[i]->mod.off.store(true);
  frame(false), frame2();
  CHECK(w(ENT, 187) == 16 && w(ENT2, 187) == 16 && w(ENT2, 188) == 17 && !mmap_rec(ENT2), "the mod off: the words back");
}

// B-proxy-mute-voice-per-seat (2026-12-07): two players on one host character (this machine's player and a remote
// copy, both seat 13, one clone vtable): the voice thunk answers per player object, so one player's mute never silences
// the other; the word goes back to stock once neither is muted (a new player object starts unmuted)
static void test_voice_two_players() {
  world(true);
  constexpr uint32_t ENT2 = 0x10008000, CTRL2 = 0x10009000;
  memset(B + ENT2, 0, 0x2000);
  put(ENT2 + 8, 2), put(ENT2 + 0x924, CTRL2), put(ENT2 + 0x930, 0), put(ENT2 + 0x938, 1);
  put(CTRL2, IMG + 0x28E8), put(CTRL2 + 556, 0), put(CTRL2 + 572, 1);
  std::string d = g_root + "\\behaviour\\voice2";
  CreateDirectoryA(d.c_str(), nullptr);
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ncharacter nathan 13 simon\n");
  write_text(d + "\\main.lua",
             "n = {}\n"
             "hod.on(\"before_update\", function(p)\n"
             "  local k = p.is_local and 1 or 2\n"
             "  n[k] = (n[k] or 0) + 1\n"
             "  if k == 1 and n[k] == 1 then ok1 = hod.mute_native_voice(p, true) end\n"
             "  if k == 1 and n[k] == 3 then hod.mute_native_voice(p, false) end\n"
             "  if k == 2 and n[k] == 3 then ok2 = hod.mute_native_voice(p, true) end\n"
             "end, {filter = {character = \"nathan\"}})\n");
  const uint32_t voice = IMG + 0x28E8 + 276 * 4;
  load("voice2");
  CHECK(has("behaviour: 1 of 1 mods loaded"), "voice2 loads");
  auto frame2 = [&]() {   // (the remote copy's update: its before_update)
    bh::GameScope s(B, B);
    bh::ev_before_update(1.0 / 60, ENT2, 1);
  };
  frame(false);   // (this machine's player: set up, then muted in its first before_update)
  {
    AcquireSRWLockExclusive(&chg::g_lk);   // (the remote copy's record, as its own first update makes it)
    chg::HostPlayer* hp = chg::player_rec(B, ENT2, true);
    hp->ctrl = CTRL2, hp->seat = 13, hp->index = 1, hp->spawned = true;
    ReleaseSRWLockExclusive(&chg::g_lk);
  }
  frame2();
  CHECK(bh::char_voice_muted(13, ENT) && !bh::char_voice_muted(13, ENT2), "one player muted, the other not");
  frame(false), frame2();
  CHECK(get(voice) == TH_VOICE, "a muted player on the seat: the word points at the voice thunk");
  g_calls.clear();
  CHECK(voice_cue(CTRL, 6) == 0 && !count_calls(IMG + 0x11378), "the muted player: no cue");
  CHECK(voice_cue(CTRL2, 6) == CUE_DAM && count_calls(IMG + 0x11378) == 1 && g_calls.back().a[0] == CTRL2 &&
            g_calls.back().a[1] == 6,
        "the other player on the same seat: the stock answer (its ctrl, its index)");
  CHECK(voice_cue(CTRL2, 40) == 0, "the other player: the stock's own none for an unnamed index");
  frame(false), frame2();   // (this machine's player unmutes; the remote copy mutes)
  CHECK(!bh::char_voice_muted(13, ENT) && bh::char_voice_muted(13, ENT2), "the switches swapped, each its own");
  frame(false);
  CHECK(get(voice) == TH_VOICE && voice_cue(CTRL, 6) == CUE_DAM && voice_cue(CTRL2, 6) == 0,
        "now the remote copy is silent and this machine's player speaks");
  {
    bh::GameScope s(B, B);
    bh::char_spawn(ENT2, 1, 13);   // (a new player object at ENT2: its native voice)
  }
  CHECK(!bh::char_voice_muted(13, ENT2) && !bh::char_voice_muted(13), "a new player object starts unmuted");
  frame(false);
  CHECK(get(voice) == IMG + 0x11378, "no player muted: the word back to stock");
  put(voice, IMG + 0x11378);
}

// The motion end: vt[2] is also the game's motion-end call (ctrl entry 98, from the draw, while ctrl+4 is set): only
// TryHurt's call exits; any other runs motion_end once per (state, motion) until ctrl+4 clears; no enter loop
static int count_of(const char* what) {
  int n = 0;
  for (size_t at = g_logtext.find(what); at != std::string::npos; at = g_logtext.find(what, at + 1)) n++;
  return n;
}
static void draw_end(uint32_t obj) {   // (the draw with the motion-end flag set: entry 98 -> vt[2])
  B[CTRL + ::charhost::kEndedAt] = 1;
  thunk_call(get(get(obj) + 8), obj);
}
static void test_motion_end() {
  world(true);
  std::string d = g_root + "\\behaviour\\mend";
  CreateDirectoryA(d.c_str(), nullptr);
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ndata motions\ncharacter m 13 simon\n");
  write_text(d + "\\main.lua",
             "local n = 0\n"
             "hod.state{id = \"pose\", motion = \"pose\", enter = function(p, from) n = 0 hod.log(\"info\", \"enter pose\") end,\n"
             "  update = function(p, dt) n = n + 1 end,\n"
             "  exit = function(p, to) hod.log(\"info\", \"exit pose to=\" .. tostring(to)) end,\n"
             "  motion_end = function(p) hod.log(\"info\", \"mend n=\" .. n) end}\n"
             "hod.state{id = \"b\", enter = function(p) hod.log(\"info\", \"enter b\") end,\n"
             "  exit = function(p, to) hod.log(\"info\", \"exit b to=\" .. tostring(to)) end}\n"
             "hod.on(\"character_spawn\", function(p) hod.after(1, function() hod.set_state(p, \"pose\") end) end)\n");
  write_text(d + "\\motions.json", "{\"pose\": {\"anim\": 25}, \"spin\": {\"anim\": 28, \"loop\": true},"
                                   " \"whip_spin\": {\"action\": 191, \"anim\": 28, \"loop\": false}}");
  put(ENT + 0x74 + 8 * 191 + 4, 2), put(ENT + 0x74 + 8 * 194 + 4, 7);
  load("mend");
  CHECK(has("behaviour: 1 of 1 mods loaded"), "mend loads");
  CHECK(before() == 13, "mend: a host player");
  CHECK(get(ENT + 0x74 + 8 * 193 + 4) == 0 && get(ENT + 0x74 + 8 * 194 + 4) == 2 && get(ENT + 0x74 + 8 * 191 + 4) == 0,
        "loop: a new motion without it 0, with true 2, a remap with false 0");
  for (int i = 0; i < 60 * 2 + 5 && get(CTRL + 572) != 37; i++) frame();
  CHECK(get(CTRL + 572) == 37 && count_of("enter pose") == 1, "pose entered once");
  for (int i = 0; i < 5; i++) frame();
  g_logtext.clear();
  for (int i = 0; i < 6; i++) draw_end(OBJ37), frame();
  CHECK(count_of("mend n=") == 1 && has("mend n=6"), "a motion end: motion_end once while ctrl+4 stays set");
  CHECK(!has("exit pose") && !has("enter pose") && get(CTRL + 572) == 37, "a motion end is not an exit: no exit, no re-enter");
  B[CTRL + ::charhost::kEndedAt] = 0;
  frame();
  draw_end(OBJ37);
  CHECK(count_of("mend n=") == 2, "ctrl+4 cleared, then set again: motion_end again");
  B[CTRL + ::charhost::kEndedAt] = 0;
  g_logtext.clear();
  g_hurt = true;
  frame();
  g_hurt = false;
  CHECK(count_of("exit pose to=nil") == 1 && !has("mend n="), "TryHurt's own vt[2] call is the exit");
  frame();
  frame();
  CHECK(get(CTRL + 572) == 26 && count_of("exit pose") == 1 && !has("enter pose"), "hurt follows: exit once, no re-enter");
  // a script state over a script state (the after-update never sees the first one left), and over itself
  put(CTRL + 580, 37);
  frame();
  g_logtext.clear();
  put(CTRL + 580, 38);
  frame();
  CHECK(count_of("exit pose to=b") == 1 && count_of("enter b") == 1 && get(CTRL + 572) == 38, "pose -> b: pose's exit, to = b");
  frame();
  CHECK(count_of("exit pose") == 1, "and only once");
  g_logtext.clear();
  put(CTRL + 580, 38);
  frame();
  CHECK(count_of("exit b to=b") == 1 && count_of("enter b") == 1, "b -> b: exit, then enter");
  put(CTRL + 580, 1);
  frame();
}

// `held` rules (Dana's hold-to-spin, generic): the clone's setState word -> the thunk; in the rule's state with the
// button held, setState(release) is refused and the rule's motion starts; letting go requests release
static void setstate(uint32_t st) {
  uint64_t ctx[64] = {};
  reg(ctx, 3) = CTRL, reg(ctx, 4) = st, reg(ctx, 5) = 0;
  charhost_thunk_setstate(ctx, B);
}
static void test_held() {
  const uint32_t word = IMG + 0x28E8 + 86 * 4, stock = IMG + 0x14690;
  world(true);
  std::string d = g_root + "\\behaviour\\spin";
  CreateDirectoryA(d.c_str(), nullptr);
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ndata characters\ndata moves\ncharacter spin 13 simon\n");
  write_text(d + "\\main.lua", "hod.state{id = \"dash\"}\n");
  write_text(d + "\\moves.json", "{\"whip_spin\": {\"action\": 191, \"anim\": 28, \"loop\": true, \"speed\": 1.5}}");
  // (audit A5: the first rule names a phase field, here attack_kind (ctrl+608, an i32 the template has); the second
  //  names none, so the old fixed write to ctrl+612 must not happen)
  std::string rule = "{\"state\": 23, \"release\": 1, \"swing\": 187, \"motion\": \"whip_spin\", \"button\": \"whip\", "
                     "\"phase\": {\"field\": \"attack_kind\", \"held\": 2, \"release\": 3}}";
  write_text(d + "\\characters.json",
             "{\"spin\": {\"host\": \"simon\", \"motions\": \"moves\", \"held\": [" + rule +
                 ", {\"state\": 24, \"release\": 8, \"swing\": 188, \"motion\": 192, \"button\": \"whip\"}]}}");
  CHECK(get(word) == stock, "setState word: stock before");
  load("spin");
  CHECK(has("behaviour: 1 of 1 mods loaded"), "spin loads");
  CHECK(has("behaviour: character spin: 2 held rule(s) (23 -> 191, 24 -> 192)"), "the load line: the parsed rules");
  CHECK(before() == 13 && get(word) == TH_SET && chg::g_seat[1].setstate_stock == stock, "held rules: setState word -> the thunk");
  CHECK(has("behaviour: seat 13: setState rules: 2 held, hurt_react off, setState word 835A2A40 -> thunk 82100020 (read "
            "back 82100020, stock 835B4690)") &&
            !has("no start-motion function"), "the install line (the start-motion function checks out)");
  // a new stage whose module image came back at the same base: the stock word again, the seat's check cached
  put(word, stock);
  for (int s = 38; s <= 52; s++) put(CTRL + 92 + 4 * s, 0);
  g_logtext.clear();
  CHECK(before() == 13 && get(word) == TH_SET, "a stock word at the next set-up: installed again (no one-time latch)");
  CHECK(has("setState rules: 2 held, hurt_react off, setState word"), "and logged again");
  {   // (runner 7, 2026-12-01: the runtime maps the module image READ-ONLY; a plain store faulted silently)
    put(word, stock);
    for (int s = 38; s <= 52; s++) put(CTRL + 92 + 4 * s, 0);
    DWORD old = 0, now = 0;
    VirtualProtect(B + word, 4, PAGE_READONLY, &old);
    g_logtext.clear();
    CHECK(before() == 13 && get(word) == TH_SET && !has("WRITE DID NOT LAND"), "a read-only image page: the install still lands");
    MEMORY_BASIC_INFORMATION mi = {};
    VirtualQuery(B + word, &mi, sizeof mi);
    CHECK(mi.Protect == PAGE_READONLY, "and the page's protection is put back");
    VirtualProtect(B + word, 4, PAGE_READWRITE, &now);   // (the harness's own plain stores again; the word stays installed)
  }
  g_logtext.clear();
  before();
  CHECK(!has("setState rules"), "an installed word: nothing logged each update");
  CHECK(get(ENT + 0x74 + 8 * 191 + 4) == 2, "whip_spin loops (word 1 = 2)");
  // (held-spin fix 2: the word read stock again after the set-up is re-installed by the update, and logged)
  put(word, stock);
  g_logtext.clear();
  before();
  CHECK(get(word) == TH_SET && has("behaviour: seat 13: setState word 835A2A40 reads 835B4690 (stock), not thunk 82100020: "
                                   "re-installed (read back 82100020; 1 time(s) for this image)"),
        "a stock word at an update: re-installed, logged");
  put(word, stock);
  g_logtext.clear();
  before();
  CHECK(get(word) == TH_SET && has("re-installed (read back 82100020; 2 time(s)"), "the second re-install: logged (1, 2, 4, ...)");
  put(word, stock);
  g_logtext.clear();
  before();
  CHECK(get(word) == TH_SET && !has("re-installed"), "the third: re-installed, not logged");
  put(word, 0x12345678);
  g_logtext.clear();
  before();
  CHECK(get(word) == 0x12345678 && has("setState word 835A2A40 reads 12345678, neither thunk 82100020 nor stock 835B4690: "
                                       "setState rules off"),
        "a foreign word: left, logged");
  g_logtext.clear();
  before();
  CHECK(!has("neither thunk"), "a foreign word: logged once");
  put(word, TH_SET);
  put(CTRL + 572, 23), put(CTRL + 584, 187), put(CTRL + 580, 0), put(CTRL + 608, 0), put(CTRL + 612, 0x77), put(INP, 0x20);
  g_calls.clear();
  g_logtext.clear();
  setstate(1);
  CHECK(has("behaviour: seat 13: setState thunk's first call since the install: ctrl ") && has("state 23 -> 1, motion 187, "
                                                                                                "held 00000020, local 1, rules 2"),
        "the thunk's first call since the (re-)install: logged");
  CHECK(get(CTRL + 580) == 0 && get(CTRL + 584) == 191 && getf(CTRL + 12) == 1.5f && get(CTRL + 608) == 2 &&
            count_calls(IMG + 0x1BEF8) == 1 && g_calls.size() == 1 && B[CTRL + 7] == 1 && B[CTRL + 8] == 1,
        "held during the swing: the change refused, whip_spin starts through state 23's vt[5] (its speed after), phase 2");
  CHECK(g_calls[0].a[0] == OBJ23 && g_calls[0].a[1] == 191 && g_calls[0].a[2] == 0, "vt[5](state 23's object, 191, 0)");
  g_calls.clear();
  put(CTRL + 608, 0);
  setstate(1);
  CHECK(get(CTRL + 580) == 0 && get(CTRL + 584) == 191 && get(CTRL + 608) == 2 && g_calls.empty(), "held in the spin: refused again");
  before();
  CHECK(get(CTRL + 580) == 0 && get(CTRL + 608) == 2, "held: the update keeps the state");
  put(INP, 0);
  before();
  CHECK(get(CTRL + 580) == 1 && get(CTRL + 588) == 0 && get(CTRL + 608) == 3, "let go in the spin: release (1), phase 3");
  CHECK(get(CTRL + 612) == 0x77, "A5: no fixed attack-phase write (ctrl+612 untouched)");
  put(CTRL + 580, 0), put(CTRL + 584, 187);
  g_logtext.clear();
  setstate(1);
  CHECK(count_calls(stock) == 1 && get(CTRL + 584) == 187, "not held: the stock setState");
  CHECK(has("behaviour: seat 13 held rule 1: setState(1) in state 23 passed on: held 00000000 (mask 00000020), motion 187 "
            "(swing 187, spin 191)"), "the first refusal: one line naming the fields");
  g_logtext.clear();
  put(INP, 0x20), put(CTRL + 584, 100);
  setstate(1);
  CHECK(count_calls(stock) == 2, "held, but another motion: stock");
  CHECK(!has("passed on"), "the refusal line: once per rule");
  put(CTRL + 584, 187);
  setstate(5);
  CHECK(count_calls(stock) == 3, "held, but another change: stock");
  put(CTRL + 572, 24), put(CTRL + 584, 188);
  setstate(8);
  CHECK(get(CTRL + 584) == 192 && count_calls(stock) == 3 && !count_calls(IMG + 0x1BEF8),
        "the crouch rule: a native motion id (no state-24 object here: a bare write)");
  CHECK(get(CTRL + 612) == 0x77 && get(CTRL + 608) == 3, "A5: a rule without a phase writes no phase field");
  put(CTRL + 556, 0);
  put(CTRL + 584, 188);
  g_logtext.clear();
  setstate(8);
  CHECK(count_calls(stock) == 4, "a remote copy: stock");
  CHECK(has("setState thunk: not this machine's player (ctrl+556), no fresh held record: the stock function"),
        "a remote copy: logged once");
  put(CTRL + 556, 1);
  bh::g_mods[0]->mod.off.store(true);
  put(CTRL + 584, 188);
  g_logtext.clear();
  setstate(8);
  CHECK(count_calls(stock) == 5, "the mod off: stock");
  CHECK(has("setState thunk: no held rules now: the stock function"), "the mod off: logged once");
  put(word, stock);
  // refused shapes
  const char* bad[] = {
      "{\"state\": 37, \"release\": 1, \"swing\": 187, \"motion\": 191, \"button\": \"whip\"}",   // (a script slot)
      "{\"state\": 23, \"release\": 1, \"swing\": 187, \"motion\": 191, \"button\": \"action_53\"}",   // (not buttons)
      "{\"state\": 23, \"release\": 1, \"swing\": 187, \"motion\": \"nope\", \"button\": \"whip\"}",   // (no such motion)
      "{\"state\": 23, \"release\": 23, \"swing\": 187, \"motion\": 191, \"button\": \"whip\"}",
      // (audit A5: a phase field that is not a ctrl i32/u32 of the template, or a value that doesn't fit)
      "{\"state\": 23, \"release\": 1, \"swing\": 187, \"motion\": 191, \"button\": \"whip\", \"phase\": {\"field\": \"jump_g\", \"held\": 2, \"release\": 3}}",
      "{\"state\": 23, \"release\": 1, \"swing\": 187, \"motion\": 191, \"button\": \"whip\", \"phase\": {\"field\": \"nope\", \"held\": 2, \"release\": 3}}",
      "{\"state\": 23, \"release\": 1, \"swing\": 187, \"motion\": 191, \"button\": \"whip\", \"phase\": {\"field\": \"attack_kind\", \"held\": 2.5, \"release\": 3}}",
      "{\"state\": 23, \"release\": 1, \"swing\": 187, \"motion\": 191, \"button\": \"whip\", \"phase\": {\"field\": \"attack_kind\", \"held\": 2}}"};
  for (const char* r : bad) {
    write_text(d + "\\characters.json",
               std::string("{\"spin\": {\"host\": \"simon\", \"motions\": \"moves\", \"held\": [") + r + "]}}");
    load("spin");
    CHECK(has("held rule") && !has("1 of 1 mods loaded"), r);
  }
  write_text(d + "\\characters.json", "{\"spin\": {\"host\": \"simon\", \"motions\": \"moves\", \"held\": [" + rule + ", " + rule + "]}}");
  load("spin");
  CHECK(has("two held rules for state 23"), "two rules for one state: refused");
}

// hurt_react (spec v0.44): TryHurt's own setState(26-30) (its return address, TryHurt+0x58) on this machine's player is
// answered by the mod's hurt_react handlers, then its `hurt` rules; anything else passes through
static void setstate_lr(uint32_t st, uint32_t lr) {
  uint64_t ctx[64] = {};
  reg(ctx, 3) = CTRL, reg(ctx, 4) = st, reg(ctx, 5) = 0;
  ctx[0x100 / 8] = lr;   // (gc::lr: the recompiled bctrl's ctx.lr)
  charhost_thunk_setstate(ctx, B);
}
static uint32_t last_stock_state(uint32_t stock) {   // (the state the last stock setState call got; 0: none)
  for (size_t i = g_calls.size(); i-- > 0;)
    if (g_calls[i].fn == stock) return (uint32_t)g_calls[i].a[1];
  return 0;
}
static uint32_t hit(uint32_t stock, int kind, uint32_t native, uint32_t from, uint32_t lr = 0x835BC7B8) {
  put(CTRL + 692, (uint32_t)kind), put(CTRL + 572, from), put(CTRL + 580, 0);
  g_calls.clear();
  setstate_lr(native, lr);
  return count_calls(stock) == 1 ? last_stock_state(stock) : 0xFFFFFFFF;
}
static void test_hurt_react() {
  const uint32_t word = IMG + 0x28E8 + 86 * 4, stock = IMG + 0x14690, RET = 0x835BC7B8;
  CHECK(get(IMG + 0x1C760 + 0x4C) == 0x816B0158 && get(IMG + 0x1C760 + 0x54) == 0x4E800421,
        "TryHurt+0x4C lwz r11,344(r11), +0x54 bctrl: its setState call returns to +0x58");
  const charhost::Template* simon = charhost::template_named("simon");
  const charhost::Template* soma = charhost::template_named("soma");
  CHECK(simon && simon->recomp_base == 0x835A0000 && soma && soma->recomp_base == 0x83090000, "recomp_base per template");
  CHECK(simon && chg::tryhurt_call(*simon, 0, RET) && chg::tryhurt_call(*simon, 0x83700000, 0x83700000 + 0x1C7B8) &&
            !chg::tryhurt_call(*simon, 0x83700000, RET + 4) && !chg::tryhurt_call(*simon, 0, 0x835BC79C),
        "tryhurt_call: the module's literal lr or the clone's, nothing else (not the exit call's 0x835BC79C)");
  CHECK(soma && chg::tryhurt_call(*soma, 0, 0x83090000 + 0x1B208) && chg::tryhurt_call(*soma, 0, 0x83090000 + 0x1B0E0) &&
            chg::tryhurt_call(*soma, 0x83700000, 0x83700000 + 0x1B208),
        "tryhurt_call: Soma's TU2 TryHurt (0x1B1B0) and its plain one (0x1B088)");
  world(true);
  std::string d = g_root + "\\behaviour\\hr";
  CreateDirectoryA(d.c_str(), nullptr);
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ndata characters\ncharacter hr 13 simon\n");
  std::string rules = "[{\"kind\": [5, 6], \"state\": \"stagger\"}, {\"native\": 27, \"from\": 1, \"state\": 28}, "
                      "{\"kind\": \"any\", \"from\": \"stagger\", \"state\": 29}]";
  write_text(d + "\\characters.json", "{\"hr\": {\"host\": \"simon\", \"states\": [\"stagger\"], \"hurt\": " + rules + "}}");
  write_text(d + "\\main.lua", "hod.state{id = \"stagger\"}\nhod.hurt_rule{kind = 13, state = 1}\n");
  CHECK(get(word) == stock, "setState word: stock before");
  load("hr");
  CHECK(has("behaviour: 1 of 1 mods loaded"), "hr loads (rules only)");
  CHECK(has("behaviour: character hr: 4 hurt rule(s) (kinds 0060 -> 37, native 27 from 1 -> 28, kinds 3FFE from 37 -> 29, "
            "kinds 2000 -> 1)"), "the load line: the data's three rules, then hod.hurt_rule's");
  CHECK(before() == 13 && get(word) == TH_SET, "hurt rules alone: the setState word -> the thunk");
  CHECK(has("setState rules: 0 held, hurt_react on, setState word 835A2A40 -> thunk 82100020"), "the install line");
  g_logtext.clear();
  CHECK(hit(stock, 5, 28, 1) == 37, "kind 5 from idle: the stagger script state (slot 37) in place of 28");
  CHECK(has("behaviour: seat 13: hurt_react: setState(28) from TryHurt (lr 835BC7B8 = module + 0x1C7B8), kind 5, from "
            "state 1 -> 37"), "the first TryHurt call: one line with its lr");
  g_logtext.clear();
  CHECK(hit(stock, 6, 28, 1) == 37 && !has("hurt_react:"), "kind 6: the same rule; the line once");
  CHECK(hit(stock, 5, 28, 1, 0x835B0000) == 28, "another lr (an ordinary setState): untouched");
  CHECK(hit(stock, 5, 31, 1) == 31, "death (31) from TryHurt's call: untouched");
  CHECK(hit(stock, 3, 27, 1) == 28, "native 27 from idle: rule 2 (28)");
  CHECK(hit(stock, 3, 27, 5) == 27, "native 27 from state 5: no rule matches, the native reaction");
  CHECK(hit(stock, 13, 29, 1) == 1, "kind 13: hod.hurt_rule's rule");
  CHECK(hit(stock, 9, 28, 37) == 29, "kind 9 in the stagger state: the any-kind rule from stagger");
  CHECK(hit(stock, 9, 28, 1) == 28, "kind 9 from idle: no rule, native");
  put(CTRL + 556, 0);
  CHECK(hit(stock, 5, 28, 1) == 28, "a remote copy: passes through (it takes the owner's state)");
  put(CTRL + 556, 1);
  bh::g_mods[0]->mod.off.store(true);
  CHECK(hit(stock, 5, 28, 1) == 28, "the mod off: the native reaction");
  put(word, stock);
  // the hurt_react handler: answers first; nil falls to the rules; a bad answer keeps the native reaction
  write_text(d + "\\main.lua",
             "hod.state{id = \"stagger\"}\n"
             "hod.on('hurt_react', function(p, kind, native, from)\n"
             "  hod.log('info', 'hr: kind=' .. kind .. ' native=' .. native .. ' from=' .. tostring(from))\n"
             "  if kind == 5 then return {state = 30} end\n"
             "  if kind == 7 then return nil end\n"
             "  if kind == 8 then return {state = 'nope'} end\n"
             "  if kind == 2 then return {state = 31} end\n"
             "  if kind == 11 then local ok, e = pcall(hod.hurt_rule, {kind = 1, state = 1}); hod.log('info', 'hr: late ' .. tostring(e)); return nil end\n"
             "  if kind == 12 then hod.set_state(p, 1) end\n"
             "  return {state = 'stagger'}\n"
             "end, {filter = {character = 'hr'}})\n");
  write_text(d + "\\characters.json", "{\"hr\": {\"host\": \"simon\", \"states\": [\"stagger\"], \"hurt\": " + rules + "}}");
  load("hr");
  CHECK(has("behaviour: 1 of 1 mods loaded"), "hr loads (a handler and rules)");
  CHECK(before() == 13 && get(word) == TH_SET, "the handler's mod: the word -> the thunk");
  {   // (the player's handle: the event system sees it in a frame)
    bh::GameScope s(B, B);
    bh::ev_frame_mark();
    bh::ev_before_update(1.0 / 60, ENT, 0);
  }
  g_logtext.clear();
  CHECK(hit(stock, 5, 28, 1) == 30 && has("hr: kind=5 native=28 from=1"), "the handler wins over the rules (30, not stagger)");
  CHECK(hit(stock, 7, 28, 37) == 29 && has("hr: kind=7 native=28 from=stagger"),
        "nil: the rules answer (any-kind from stagger); from is the script state's id");
  g_logtext.clear();
  CHECK(hit(stock, 8, 28, 1) == 28 && has("hurt_react: an answer that names none of character hr's states"),
        "an unknown state: the native reaction, logged");
  g_logtext.clear();
  CHECK(hit(stock, 8, 28, 1) == 28 && !has("hurt_react: an answer"), "logged once");
  CHECK(hit(stock, 2, 26, 1) == 26 && has("hurt_react: state 31 is death or not one of character hr's states"),
        "death as an answer: refused, the native reaction");
  CHECK(hit(stock, 4, 27, 1) == 37, "a script state's id");
  bh::g_mods[0]->mod.lock.owner.store(1);   // (another thread holds the mod's lock: busy)
  g_logtext.clear();
  CHECK(hit(stock, 5, 28, 1) == 37 && !has("hr: kind=") &&
            has("hurt_react: the mod was busy at a hit on character hr: its hurt rules answered"),
        "a busy lock: the rules answer that hit (stagger), logged");
  g_logtext.clear();
  CHECK(hit(stock, 5, 28, 1) == 37 && !has("was busy"), "busy again: logged once");
  bh::g_mods[0]->mod.lock.owner.store(0);
  g_logtext.clear();
  CHECK(hit(stock, 11, 30, 1) == 30 && has("hr: late hod.hurt_rule: only while the mod loads"),
        "hod.hurt_rule after the load raises");
  g_logtext.clear();
  CHECK(hit(stock, 12, 30, 1) == 30 && has("not inside hurt_react"), "hod.set_state inside hurt_react raises (the mod off)");
  put(word, stock);
  // refused at load
  const char* bad[] = {"[{\"kind\": 5, \"native\": 28, \"state\": 28}]", "[{\"kind\": 5, \"state\": 31}]",
                       "[{\"kind\": 5, \"state\": \"nope\"}]",       "[{\"kind\": 14, \"state\": 28}]",
                       "[{\"kind\": 5, \"state\": 38}]",             "[{\"native\": 25, \"state\": 28}]",
                       "[{\"kind\": 5, \"from\": \"nope\", \"state\": 28}]", "[{\"kind\": 5}]",
                       "[{\"kind\": 5, \"state\": 28, \"x\": 1}]",   "[{\"kind\": [], \"state\": 28}]"};
  write_text(d + "\\main.lua", "hod.state{id = \"stagger\"}\n");
  for (const char* r : bad) {
    write_text(d + "\\characters.json", std::string("{\"hr\": {\"host\": \"simon\", \"states\": [\"stagger\"], \"hurt\": ") + r + "}}");
    load("hr");
    CHECK(has("hurt rule") && !has("1 of 1 mods loaded"), r);
  }
  std::string nine = "[";
  for (int i = 0; i < 9; i++) nine += std::string(i ? ", " : "") + "{\"kind\": 5, \"state\": 28}";
  write_text(d + "\\characters.json", "{\"hr\": {\"host\": \"simon\", \"hurt\": " + nine + "]}}");
  load("hr");
  CHECK(has("\"hurt\" must be a list of at most 8 rules") && !has("1 of 1 mods loaded"), "nine rules: refused");
  write_text(d + "\\characters.json", "{\"hr\": {\"host\": \"simon\", \"states\": [\"stagger\"]}}");
  write_text(d + "\\main.lua", "hod.state{id = \"stagger\"}\nhod.hurt_rule{kind = 5, native = 28, state = 28}\n");
  load("hr");
  CHECK(has("hod.hurt_rule:") && !has("1 of 1 mods loaded"), "hod.hurt_rule with kind and native: raises");
  write_text(d + "\\main.lua", "hod.state{id = \"stagger\"}\nhod.hurt_rule{kind = 5, state = 'nobody'}\n");
  load("hr");
  CHECK(has("hurt rule 1: state 'nobody' is not one of its states") && !has("1 of 1 mods loaded"),
        "hod.hurt_rule naming an undeclared state: the load is refused once the scripts ran");
  std::string nd = g_root + "\\behaviour\\nohost";
  CreateDirectoryA(nd.c_str(), nullptr);
  write_text(nd + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(nd + "\\main.lua", "hod.on('hurt_react', function() end)\n");
  load("nohost");
  CHECK(has("hod.on('hurt_react'): this event is for a mod's host characters only") && !has("1 of 1 mods loaded"),
        "hod.on('hurt_react') without a host character raises");
}

// ---- the state record (H5 part 4): sent at a local enter, then a remote copy's display with or without it
struct SpawnEv {
  uint64_t a[8];
  double f1;
};
static std::vector<SpawnEv> g_spawn;
static bool bridge_call(void*, uint8_t*, bh::GameFn fn, const uint64_t* a, int n, const double* f1, uint64_t*, double*) {
  if (fn != bh::GF_SPAWN_EVENT || n != 8) return false;
  SpawnEv e;
  memcpy(e.a, a, sizeof e.a);
  e.f1 = f1 ? *f1 : 0;
  g_spawn.push_back(e);
  return true;
}
static void record(const SpawnEv& e, uint32_t r4_xor = 0) {
  uint64_t ctx[64] = {};
  charhost_record(ctx, B, ENT, (uint32_t)e.a[1] ^ r4_xor, (uint32_t)e.a[4], (uint32_t)e.a[5], (uint32_t)e.a[6], e.f1);
}
static void to_state(uint32_t st) {   // (PAMA's change on a remote copy, then the base update's dispatch)
  put(CTRL + 580, st);
  frame();
}
static void test_record() {
  world(true);
  std::string d = g_root + "\\behaviour\\rec";
  CreateDirectoryA(d.c_str(), nullptr);
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ndata motions\ncharacter r 13 simon\n");
  write_text(d + "\\main.lua",
             "hod.state{id = \"dash\", motion = \"dash\", enter = function(p, from) hod.play_motion(p, \"spin\") return 7, 200 end,\n"
             "  display = function(p, a, b) hod.log(\"info\", \"display \" .. tostring(a) .. \" \" .. tostring(b) ..\n"
             "    \" replay=\" .. tostring(hod.is_replay())) end}\n"
             "hod.on(\"character_spawn\", function(p) if p.is_local then\n"
             "  hod.after(1, function() hod.set_state(p, \"dash\") end) end end)\n");
  write_text(d + "\\motions.json", "{\"dash\": {\"anim\": 26}, \"spin\": {\"anim\": 30}}");
  bh::g_game.call = &bridge_call;
  g_spawn.clear();
  load("rec");
  CHECK(has("behaviour: 1 of 1 mods loaded"), "rec loads");
  for (int i = 0; i < 60 * 2 + 5 && get(CTRL + 572) != 37; i++) frame();
  CHECK(get(CTRL + 572) == 37 && get(CTRL + 584) == 194, "the local enter: dash, then enter's spin (194)");
  CHECK(g_spawn.size() == 1 && g_spawn[0].a[0] == ENT && g_spawn[0].a[4] == 7 && g_spawn[0].a[5] == 200 &&
            g_spawn[0].f1 == 195 && g_spawn[0].a[7] == 0,
        "the record goes out on the spawn event: the player, args 7/200, motion 194 + 1, r10 0");
  if (g_spawn.empty()) return;
  SpawnEv e = g_spawn[0];
  // a remote copy of the same character
  world(false);
  load("rec");
  before();
  frame();
  g_logtext.clear();
  to_state(37);   // (no record yet: the display waits)
  CHECK(get(CTRL + 572) == 37 && get(CTRL + 584) == 193 && !has("display"), "remote enter: the default motion, display waits");
  record(e);
  CHECK(has("display 7 200 replay=true") && get(CTRL + 584) == 194, "the record comes: display(p, 7, 200), motion 194");
  g_spawn.clear();
  to_state(1);
  g_logtext.clear();
  record(e);   // (the record first, then the state)
  CHECK(!has("display"), "a record before the state: kept");
  to_state(37);
  CHECK(has("display 7 200") && get(CTRL + 584) == 194, "then the enter: display at once with its args");
  CHECK(g_spawn.empty(), "a remote copy sends nothing");
  to_state(1);
  g_logtext.clear();
  to_state(37);   // (never a record: display after 6 updates, without args)
  for (int i = 0; i < 4; i++) frame();
  CHECK(!has("display"), "no record: still waiting after 5 updates");
  frame();
  CHECK(has("display nil nil replay=true") && get(CTRL + 584) == 193, "no record: display(p, nil, nil), the default motion");
  g_logtext.clear();
  record(e);
  CHECK(!has("display"), "a record after display ran: dropped, not run");
  to_state(1);
  g_logtext.clear();
  to_state(37);
  frame();
  to_state(1);   // (left before a record or the wait's end: no display)
  for (int i = 0; i < 8; i++) frame();
  CHECK(!has("display"), "left the state before its record: no display");
  g_logtext.clear();
  to_state(37);
  record(e, 0x10);   // (another layout tag)
  CHECK(!has("display 7") && has("another version"), "a record of another layout: not used, logged");
  bh::g_game.call = nullptr;
}

// v0.59 `mirror`: the owner's hod.mirror goes out as a new state record; a remote copy runs the state's update and
// exit as replays and reads the bytes with hod.mirrored
static void test_mirror() {
  world(true);
  std::string d = g_root + "\\behaviour\\mir";
  CreateDirectoryA(d.c_str(), nullptr);
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ndata motions\ncharacter r 13 simon\n");
  write_text(d + "\\main.lua",
             "local n = 0\n"
             "hod.state{id = \"dash\", motion = \"dash\", mirror = true, enter = function(p, from) n = 0 return 7, 200 end,\n"
             "  update = function(p, dt)\n"
             "    if hod.is_replay() then\n"
             "      local a, b = hod.mirrored(p)\n"
             "      hod.log(\"info\", \"mupd \" .. tostring(a) .. \" \" .. tostring(b) .. \" set=\" .. tostring(hod.mirror(p, 1, 1)))\n"
             "      return\n"
             "    end\n"
             "    n = n + 1\n"
             "    if n == 1 then local a, b = hod.mirrored(p) hod.log(\"info\", \"own0 \" .. tostring(a) .. \" \" .. tostring(b)) end\n"
             "    if n == 2 then hod.log(\"info\", \"set \" .. tostring(hod.mirror(p, 9))) end\n"
             "    if n == 3 then local a, b = hod.mirrored(p) hod.log(\"info\", \"own \" .. tostring(a) .. \" \" .. tostring(b)) end\n"
             "  end,\n"
             "  exit = function(p, to) hod.log(\"info\", \"exit replay=\" .. tostring(hod.is_replay())) end,\n"
             "  display = function(p, a, b) hod.log(\"info\", \"display \" .. tostring(a) .. \" \" .. tostring(b)) end}\n"
             "hod.state{id = \"dash2\", mirror = true, update = function(p, dt) end,\n"
             "  exit = function(p, to) hod.log(\"info\", \"exit2 replay=\" .. tostring(hod.is_replay())) end}\n"
             "hod.on(\"character_spawn\", function(p) if p.is_local then\n"
             "  hod.after(1, function() hod.set_state(p, \"dash\") end) end end)\n"
             "hod.on(\"after_update\", function(p) if p.is_local and not hod.mirrored(p) then\n"
             "  hod.log(\"info\", \"natset \" .. tostring(hod.mirror(p, 3, 3))) end end)\n");
  write_text(d + "\\motions.json", "{\"dash\": {\"anim\": 26}}");
  bh::g_game.call = &bridge_call;
  g_spawn.clear();
  load("mir");
  CHECK(has("behaviour: 1 of 1 mods loaded"), "mir loads");
  for (int i = 0; i < 60 * 2 + 5 && get(CTRL + 572) != 37; i++) frame();
  CHECK(get(CTRL + 572) == 37 && g_spawn.size() == 1 && g_spawn[0].a[4] == 7 && g_spawn[0].a[5] == 200,
        "the owner's enter: the record with enter's 7/200");
  CHECK(has("natset false"), "mirror: refused outside a mirror state");
  for (int i = 0; i < 4; i++) frame();
  CHECK(has("own0 7 200"), "the owner's mirrored: enter's bytes");
  CHECK(has("set true") && has("own 9 0"), "hod.mirror(p, 9): kept, b 0");
  CHECK(g_spawn.size() == 2 && g_spawn[1].a[1] == g_spawn[0].a[1] && g_spawn[1].a[4] == 9 && g_spawn[1].a[5] == 0,
        "the change goes out as a second record of the same slot");
  for (int i = 0; i < 3; i++) frame();
  CHECK(g_spawn.size() == 2, "nothing more while the bytes stay");
  if (g_spawn.size() < 2) return;
  SpawnEv e0 = g_spawn[0], e1 = g_spawn[1];
  // a remote copy
  world(false);
  load("mir");
  before();
  frame();
  g_logtext.clear();
  g_spawn.clear();
  to_state(37);   // (the update runs before the record: nothing mirrored yet)
  CHECK(has("mupd nil nil set=false"), "the copy's update runs as a replay before its record: nil, mirror refused");
  record(e0);
  CHECK(has("display 7 200"), "the record: display(p, 7, 200)");
  g_logtext.clear();
  frame();
  CHECK(has("mupd 7 200 set=false"), "the copy's update reads the enter record's bytes");
  record(e1);
  g_logtext.clear();
  frame();
  CHECK(has("mupd 9 0 set=false") && !has("display 9") && !has("display 7"),
        "an in-state record: new bytes, display not run again (its replays log as event display)");
  g_logtext.clear();
  to_state(38);   // (straight into another script state: the enter thunk sees the change, not the after-update)
  CHECK(has("exit replay=true") && g_logtext.find("exit replay") == g_logtext.rfind("exit replay"),
        "script state to script state: the old mirror state's exit runs once as a replay");
  g_logtext.clear();
  to_state(1);
  CHECK(has("exit2 replay=true") && !has("exit replay"), "then to a native state: the second state's exit, once");
  g_logtext.clear();
  to_state(37);
  record(e0);
  g_logtext.clear();
  to_state(1);
  CHECK(has("exit replay=true"), "the copy's exit runs once as a replay");
  CHECK(g_spawn.empty(), "a remote copy sends nothing");
  bh::g_game.call = nullptr;
}

// The mirror stream (v0.68, M3): a "stream" state sends the script's 16 bits every frame from its first hod.stream, a
// "buttons" state the held buttons; a remote copy takes one record a frame (late and duplicate ones dropped, a burst
// caught up, other slots' and forged ones refused) and runs the mod's input handlers as replays in a "buttons" state
static void stream_rec(const SpawnEv& e) { charhost_stream_record(B, ENT, (uint32_t)e.a[1], (uint32_t)e.a[4], (uint32_t)e.a[5], e.f1); }
static SpawnEv stream_mk(const SpawnEv& e, uint32_t seq, uint32_t word) {
  SpawnEv r = e;
  r.a[4] = seq & 0xFF, r.a[1] = word;
  return r;
}
static std::vector<SpawnEv> streams_of(int mode) {
  std::vector<SpawnEv> v;
  for (const SpawnEv& e : g_spawn)
    if (e.a[6] == 0 && e.a[7] == bh::kStreamTag && (int)((e.a[5] >> 4) & 3) == mode) v.push_back(e);
  return v;
}
static void test_stream() {
  world(true);
  std::string d = g_root + "\\behaviour\\strm";
  CreateDirectoryA(d.c_str(), nullptr);
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ndata motions\ncharacter r 13 simon\n");
  write_text(d + "\\main.lua",
             "local n = 0\n"
             "hod.state{id = \"aim\", motion = \"dash\", mirror = \"stream\", enter = function(p, from) n = 0 end,\n"
             "  update = function(p, dt)\n"
             "    if hod.is_replay() then\n"
             "      hod.log(\"info\", \"supd \" .. tostring(hod.streamed(p)) .. \" set=\" .. tostring(hod.stream(p, 1)))\n"
             "      return\n"
             "    end\n"
             "    n = n + 1\n"
             "    if n == 1 then hod.log(\"info\", \"own0 \" .. tostring(hod.streamed(p))) end\n"
             "    if n >= 2 then hod.stream(p, 1000 + n) end\n"
             "    if n == 3 then hod.log(\"info\", \"own \" .. tostring(hod.streamed(p))) end\n"
             "    if n == 6 then hod.set_state(p, \"guard\") end\n"
             "  end}\n"
             "hod.state{id = \"guard\", mirror = \"buttons\", update = function(p, dt)\n"
             "  local h, pr, rl = hod.streamed(p)\n"
             "  hod.log(\"info\", \"gupd \" .. tostring(h) .. \" \" .. tostring(pr) .. \" \" .. tostring(rl) .. \" rep=\" ..\n"
             "    tostring(hod.is_replay()) .. \" set=\" .. tostring(hod.stream(p, 5)))\n"
             "end}\n"
             "hod.on(\"character_spawn\", function(p) if p.is_local then\n"
             "  hod.after(1, function() hod.set_state(p, \"aim\") end) end end)\n"
             "hod.on(\"input\", function(p, held, pressed, released) if hod.is_replay() then\n"
             "  hod.log(\"info\", \"rinput \" .. held .. \" \" .. pressed .. \" \" .. released) end end)\n");
  write_text(d + "\\motions.json", "{\"dash\": {\"anim\": 26}}");
  bh::g_game.call = &bridge_call;
  g_spawn.clear();
  load("strm");
  CHECK(has("behaviour: 1 of 1 mods loaded"), "strm loads");
  const uint32_t tag = bh::net_mod_tag(bh::g_mods[0]->mod), layout = bh::g_mods[0]->mod.chars[0].layout;
  const double f1 = (double)((tag & 0x7FFF) | (layout & 0x1FF) << 15);
  for (int i = 0; i < 60 * 2 + 5 && get(CTRL + 572) != 37; i++) frame();
  CHECK(get(CTRL + 572) == 37, "the owner enters the stream state");
  for (int i = 0; i < 8 && get(CTRL + 572) == 37; i++) frame();
  std::vector<SpawnEv> s = streams_of(1);
  CHECK(has("own0 nil"), "stream: hod.streamed nil before the state's first hod.stream (and no record)");
  CHECK(has("own 1003"), "stream: the owner's hod.streamed is its last hod.stream");
  bool ok = s.size() == 5;
  for (size_t i = 0; ok && i < s.size(); i++)
    ok = s[i].a[0] == ENT && s[i].a[1] == 1002 + i && s[i].a[2] == 11 && s[i].a[3] == 1 && s[i].a[5] == (0 | 1 << 4) &&
         s[i].f1 == f1 && (i == 0 || s[i].a[4] == ((s[i - 1].a[4] + 1) & 0xFF));
  CHECK(ok, "stream: one record a frame from the first hod.stream (1002..1006), slot 0 | stream, the tag, seq + 1");
  CHECK(get(CTRL + 572) == 38, "the owner goes on to the buttons state");
  g_logtext.clear();
  bh::char_stream_input(ENT, 0x20);
  frame();
  bh::char_stream_input(ENT, 0x20);
  frame();
  bh::char_stream_input(ENT, 0);
  frame();
  std::vector<SpawnEv> g = streams_of(2);
  CHECK(has("gupd 32 32 0 rep=false set=false") && has("gupd 32 0 0 rep=false") && has("gupd 0 0 32 rep=false"),
        "buttons: the owner's hod.streamed is the held buttons and their edges; hod.stream refused");
  CHECK(g.size() >= 3 && g[g.size() - 3].a[1] == 0x20 && g[g.size() - 2].a[1] == 0x20 && g.back().a[1] == 0 &&
            g.back().a[5] == (1 | 2 << 4),
        "buttons: a record a frame with the held buttons, slot 1 | buttons");
  size_t before_n = g_spawn.size();
  {   // (a second update in the same engine frame sends nothing)
    bh::GameScope sc(B, B);
    bh::char_state(ENT, 0, 13, 1, 38, 0, 1.0 / 60);
  }
  CHECK(g_spawn.size() == before_n, "at most one record an engine frame");
  if (s.size() < 5 || g.size() < 3) return;
  // a remote copy
  world(false);
  load("strm");
  before();
  frame();
  g_logtext.clear();
  g_spawn.clear();
  to_state(37);
  CHECK(has("supd nil set=false"), "copy: before any record nil; hod.stream refused (a replay)");
  stream_rec(s[0]), stream_rec(s[1]);
  g_logtext.clear();
  frame();
  CHECK(has("supd 1002 ") && !has("supd 1003"), "copy: one record a frame (the oldest first)");
  g_logtext.clear();
  frame();
  CHECK(has("supd 1003 "), "copy: the next frame the next record");
  g_logtext.clear();
  frame();
  CHECK(has("supd 1003 "), "copy: no record this frame: the last word stays");
  stream_rec(s[1]);   // (a duplicate: dropped)
  stream_rec(s[3]);   // (s[2] lost: a gap)
  stream_rec(s[2]);   // (late: dropped)
  g_logtext.clear();
  frame();
  CHECK(has("supd 1005 "), "copy: a duplicate and a late record dropped, a gap skipped");
  g_logtext.clear();
  frame();
  CHECK(has("supd 1005 "), "copy: nothing left queued");
  uint32_t q = (uint32_t)s[3].a[4];
  for (uint32_t k = 1; k <= 6; k++) stream_rec(stream_mk(s[3], q + k, 2000 + k));   // (a burst of 6)
  g_logtext.clear();
  frame();
  CHECK(has("supd 2005 "), "copy: a burst past 4 waiting catches up to the newest 2");
  g_logtext.clear();
  frame();
  CHECK(has("supd 2006 "), "copy: then the newest");
  q += 6;
  SpawnEv forged = stream_mk(s[3], q + 1, 7777);
  forged.a[5] = 0 | 2 << 4;   // (slot 0 is a "stream" state: a "buttons" record for it is refused)
  stream_rec(forged);
  forged = stream_mk(s[3], q + 2, 7778);
  forged.f1 = f1 + 1;   // (another mod's tag)
  stream_rec(forged);
  stream_rec(stream_mk(g[0], q + 3, 0x40));   // (the buttons slot's record: kept, but not this state's)
  g_logtext.clear();
  frame();
  CHECK(has("supd 2006 ") && !has("7777") && !has("7778") && !has("supd 64"),
        "copy: a forged mode, another mod's tag and another slot's record never reach the state");
  // the buttons state: the mod's input handlers as replays
  g_logtext.clear();
  to_state(38);
  CHECK(has("gupd nil nil nil rep=true set=false") && !has("rinput"), "copy buttons: nil and no input replay before a record");
  stream_rec(stream_mk(g[0], q + 4, 0x20));
  g_logtext.clear();
  frame();
  CHECK(has("rinput 32 32 0") && has("gupd 32 32 0 rep=true set=false"),
        "copy buttons: input(p, held, pressed, released) runs as a replay before the update, which reads the same");
  stream_rec(stream_mk(g[0], q + 5, 0x20));
  stream_rec(stream_mk(g[0], q + 6, 0));
  g_logtext.clear();
  frame();
  CHECK(has("rinput 32 0 0"), "copy buttons: held on: no edge");
  g_logtext.clear();
  frame();
  CHECK(has("rinput 0 0 32") && has("gupd 0 0 32 rep=true"), "copy buttons: let go: released");
  g_logtext.clear();
  frame();
  CHECK(has("rinput 0 0 0"), "copy buttons: no record: the last held stays, no edges");
  CHECK(streams_of(1).empty() && streams_of(2).empty(), "a remote copy sends no stream record");
  bh::g_game.call = nullptr;
}

// The held record (Dana's request 7c): the owner sends (rule, held) on kind 11 / sub 1 with r9 0, a keep-alive every
// 0.5 s, held 0 at the let-go; a remote copy refuses the release while a held record is fresh and lets go once it is
// over 1 s old, at held 0, or never got one
static void held_rec(uint32_t r4, uint32_t held, uint32_t seq, uint32_t r10) {
  charhost_held_record(B, ENT, r4, held, seq, r10);
}
static void test_held_record() {
  const uint32_t word = IMG + 0x28E8 + 86 * 4, stock = IMG + 0x14690;
  std::string d = g_root + "\\behaviour\\hrec";
  CreateDirectoryA(d.c_str(), nullptr);
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ndata characters\ndata moves\ncharacter hrec 13 simon\n");
  write_text(d + "\\main.lua", "hod.state{id = \"dash\"}\n");
  write_text(d + "\\moves.json", "{\"whip_spin\": {\"action\": 191, \"anim\": 28, \"loop\": true}}");
  write_text(d + "\\characters.json",
             "{\"hrec\": {\"host\": \"simon\", \"motions\": \"moves\", \"held\": [{\"state\": 23, \"release\": 1, \"swing\": 187, "
             "\"motion\": \"whip_spin\", \"button\": \"whip\", \"phase\": {\"field\": \"attack_kind\", \"held\": 2, \"release\": 3}}]}}");
  // --- the owner
  world(true);
  put(word, stock);
  chg::g_ms_skew = 0;
  bh::g_game.call = &bridge_call;
  load("hrec");
  CHECK(has("behaviour: 1 of 1 mods loaded"), "hrec loads");
  const uint32_t tag = bh::net_mod_tag(bh::g_mods[0]->mod), r4 = (uint32_t)bh::g_mods[0]->mod.chars[0].layout << 4;
  CHECK(before() == 13 && get(word) == TH_SET, "hrec: the setState word -> the thunk");
  g_spawn.clear();
  put(CTRL + 572, 23), put(CTRL + 584, 187), put(CTRL + 580, 0), put(INP, 0x20);
  before();
  CHECK(g_spawn.size() == 1 && g_spawn[0].a[0] == ENT && g_spawn[0].a[1] == r4 && g_spawn[0].a[2] == 11 &&
            g_spawn[0].a[3] == 1 && g_spawn[0].a[4] == 1 && g_spawn[0].a[5] == 0 && g_spawn[0].a[6] == 0 &&
            g_spawn[0].a[7] == tag && (tag & 0x8000) && g_spawn[0].f1 == 0,
        "owner: in the rule's state with the button down: held 1 (rule 0 | layout, kind 11 / sub 1, r9 0, r10 the tag)");
  before();
  CHECK(g_spawn.size() == 1, "owner: no second record before the keep-alive is due");
  put(CTRL + 584, 191);   // (the spin started: still the hold)
  chg::g_ms_skew += 499;
  before();
  CHECK(g_spawn.size() == 1, "owner: 499 ms: nothing yet");
  chg::g_ms_skew += 1;
  before();
  CHECK(g_spawn.size() == 2 && g_spawn[1].a[4] == 1 && g_spawn[1].a[5] == 1, "owner: 500 ms: the keep-alive (held 1, seq 1)");
  put(INP, 0);
  before();
  CHECK(g_spawn.size() == 3 && g_spawn[2].a[4] == 0 && g_spawn[2].a[5] == 2 && get(CTRL + 580) == 1,
        "owner: let go: release requested and held 0 (seq 2)");
  before();
  CHECK(g_spawn.size() == 3, "owner: held 0 once");
  put(CTRL + 580, 0), put(CTRL + 572, 1), put(CTRL + 584, 187), put(INP, 0x20);
  before();
  CHECK(g_spawn.size() == 3, "owner: the button down in another state: nothing");
  put(CTRL + 572, 23), put(CTRL + 584, 100);
  before();
  CHECK(g_spawn.size() == 3, "owner: in the rule's state with another motion: nothing");
  // the pacing: 6 records a second (taps: held 1, held 0, ...)
  chg::g_ms_skew += 2000;
  g_spawn.clear();
  put(CTRL + 584, 187);
  for (int i = 0; i < 5; i++) {   // (held 1, 0, 1, 0, 1 at once)
    put(INP, i & 1 ? 0 : 0x20);
    before();
  }
  CHECK(g_spawn.size() == 5, "owner: five taps' records");
  chg::g_ms_skew += 500;
  before();
  CHECK(g_spawn.size() == 6 && g_spawn[5].a[4] == 1, "owner: the keep-alive, the sixth record in this second");
  put(INP, 0);
  before();
  before();
  CHECK(g_spawn.size() == 6, "owner: a seventh record in one second is refused (held 0 waits)");
  chg::g_ms_skew += 500;
  before();
  CHECK(g_spawn.size() == 7 && g_spawn[6].a[4] == 0, "owner: the refused held 0 goes out once the pacing allows");
  {   // (the owner's own record comes back through its own hook: ignored)
    held_rec(r4, 1, 50, tag);
    CHECK(chg::held_got(B, CTRL) < 0, "owner: its own record is not taken");
  }
  // --- a remote copy
  world(false);
  put(word, stock);
  chg::g_ms_skew = 0;
  load("hrec");
  CHECK(before() == 13 && get(word) == TH_SET, "copy: the setState word -> the thunk");
  g_spawn.clear();
  put(CTRL + 572, 23), put(CTRL + 584, 187), put(CTRL + 580, 0), put(CTRL + 608, 0), put(INP, 0);
  g_calls.clear();
  setstate(1);
  CHECK(count_calls(stock) == 1 && get(CTRL + 584) == 187, "copy, no record: the swing's release is the stock change");
  held_rec(r4, 1, 0, tag);
  CHECK(chg::held_got(B, CTRL) == 0, "copy: the held record is taken");
  g_calls.clear();
  setstate(1);
  CHECK(count_calls(stock) == 0 && get(CTRL + 580) == 0 && get(CTRL + 584) == 191 && get(CTRL + 608) == 2 &&
            count_calls(IMG + 0x1BEF8) == 1,
        "copy, held: the release refused, whip_spin starts through vt[5], phase 2");
  before();
  CHECK(get(CTRL + 580) == 0 && get(CTRL + 608) == 2, "copy, held: the update keeps the spin");
  chg::g_ms_skew += 600;
  held_rec(r4, 1, 1, tag);   // (the keep-alive)
  chg::g_ms_skew += 600;
  before();
  CHECK(get(CTRL + 580) == 0, "copy: 1.2 s in, the keep-alive 0.6 s old: still spinning");
  CHECK(g_spawn.empty(), "copy: sends nothing");
  chg::g_ms_skew += 401;
  before();
  CHECK(get(CTRL + 580) == 1 && get(CTRL + 608) == 3, "copy: the keep-alive lapses (over 1 s): release, phase 3");
  g_calls.clear();
  put(CTRL + 580, 0), put(CTRL + 584, 187);
  setstate(1);
  CHECK(count_calls(stock) == 1, "copy, a stale record: the stock change");
  // held 0 ends it at once; an older record after it is not taken
  put(CTRL + 580, 0), put(CTRL + 584, 191);
  held_rec(r4, 1, 2, tag);
  before();
  CHECK(get(CTRL + 580) == 0, "copy: held again");
  held_rec(r4, 0, 3, tag);
  held_rec(r4, 1, 2, tag);   // (reordered: the older held 1 comes last)
  before();
  CHECK(get(CTRL + 580) == 1 && chg::held_got(B, CTRL) < 0, "copy: held 0 releases; an older record after it is dropped");
  held_rec(r4, 1, 4, tag);
  CHECK(chg::held_got(B, CTRL) == 0, "copy: a newer record is taken");
  held_rec(r4, 0, 4, tag);
  CHECK(chg::held_got(B, CTRL) == 0, "copy: a repeated sequence number is dropped");
  held_rec(r4, 1, 4 + 200, tag);   // (seq 204: behind 4 by the u8 window)
  CHECK(chg::held_got(B, CTRL) == 0, "copy: a record behind in the u8 window is dropped");
  chg::g_ms_skew += 1001;
  held_rec(r4, 0, 1, tag);   // (the last one stale: any record is taken)
  CHECK(chg::held_got(B, CTRL) < 0, "copy: once the last record is stale, any sequence number is taken");
  chg::g_ms_skew += 1001;
  held_rec(r4 ^ 0x10, 1, 9, tag);
  CHECK(chg::held_got(B, CTRL) < 0, "copy: another layout tag: ignored");
  held_rec(r4, 1, 9, tag ^ 1);
  CHECK(chg::held_got(B, CTRL) < 0, "copy: another mod's tag: ignored");
  held_rec(r4 | 1, 1, 9, tag);
  CHECK(chg::held_got(B, CTRL) < 0, "copy: a rule it doesn't have: ignored");
  held_rec(r4, 1, 9, tag);
  put(CTRL + 572, 24), put(CTRL + 584, 191), put(CTRL + 580, 0);
  g_calls.clear();
  setstate(1);
  CHECK(count_calls(stock) == 1, "copy, held, but another state: the stock change");
  before();
  CHECK(get(CTRL + 580) == 0, "copy: out of the rule's state: the let-go leaves it alone");
  chg::g_ms_skew = 0;
  put(word, stock);
  bh::g_game.call = nullptr;
}

// menu_column {as_character} (bh_character_api.h char_menu_column, bh_character.h char_menu_as): the entry's base,
// per seat; refused shapes; off with the mod
static void test_menu_column() {
  world(true);
  std::string d = g_root + "\\behaviour\\mcol";
  CreateDirectoryA(d.c_str(), nullptr);
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ndata characters\ncharacter mc 13 simon\n");
  write_text(d + "\\main.lua", "\n");
  write_text(d + "\\characters.json", "{\"mc\": {\"host\": \"simon\", \"menu_column\": {\"as_character\": 1}}}");
  load("mcol");
  CHECK(has("behaviour: 1 of 1 mods loaded"), "menu_column: the mod loads");
  CHECK(bh::char_menu_as(13) == 1 && bh::char_menu_as(14) == 0 && bh::char_menu_as(1) == 0 &&
        bh::g_menucol_any.load(), "menu_column: seat 13 as Soma; other seats and base characters none");
  bh::LoadedMod* m = nullptr;
  CHECK(bh::char_of_seat(13, &m) && m, "menu_column: the seat's mod");
  if (m) {
    m->mod.off.store(true);
    CHECK(bh::char_menu_as(13) == 0, "menu_column: the mod off: none");
    m->mod.off.store(false);
  }
  const char* bad[] = {"{\"as_character\": 0}", "{\"as_character\": 12}", "{\"as_character\": 1.5}",
                       "{\"as_character\": \"1\"}", "{}", "{\"as_character\": 1, \"x\": 1}", "1"};
  for (const char* b : bad) {
    write_text(d + "\\characters.json", std::string("{\"mc\": {\"host\": \"simon\", \"menu_column\": ") + b + "}}");
    load("mcol");
    CHECK(has("\"menu_column\" must be {\"as_character\": a base character's number 1-11}") &&
          !has("1 of 1 mods loaded"), b);
  }
  write_text(d + "\\characters.json", "{\"mc\": {\"host\": \"simon\", \"menu_column\": {\"as_character\": 11}}}");
  load("mcol");
  CHECK(has("1 of 1 mods loaded") && bh::char_menu_as(13) == 11, "menu_column: base 11");
  write_text(d + "\\characters.json", "{\"mc\": {\"host\": \"simon\"}}");
  load("mcol");
  CHECK(has("1 of 1 mods loaded") && bh::char_menu_as(13) == 0, "menu_column: a reload without the key: none");
}

int main() {
  setvbuf(stdout, nullptr, _IONBF, 0);
  B = (uint8_t*)VirtualAlloc(nullptr, 0x100000000ull, MEM_RESERVE, PAGE_NOACCESS);
  if (!B) return 2;
  commit(ENT, 0x10000), commit(HEAP, 0x10000), commit(GHEAP, 0x10000), commit(IMG, 0x80000);
  std::string img = read_text("out\\simon_image.bin");
  if (img.size() != 0x80000) {
    printf("out\\simon_image.bin missing (make it with tools/charhost template.unpack)\n");
    return 2;
  }
  memcpy(B + IMG, img.data(), img.size());
  put(IMG + 0x11150, 0x3860000D);   // (the host build's id patch: li r3,13)
  put(IMG + 0x31330, FN_ALLOC);     // (the factory stores the allocator here)
  hub::g_svc = hub::Services{&fake_call, &fake_alloc};
  static const hub::ThunkSpec kSpecs[] = {{"behaviour", "char_enter", &charhost_thunk_enter},
                                          {"behaviour", "char_update", &charhost_thunk_update},
                                          {"behaviour", "char_exit", &charhost_thunk_exit},
                                          {"behaviour", "char_command", &charhost_thunk_command},
                                          {"behaviour", "char_setstate", &charhost_thunk_setstate},
                                          {"behaviour", "char_voice", &charhost_thunk_voice}};
  const uint32_t guests[] = {TH_ENTER, TH_UPDATE, TH_EXIT, TH_CMD, TH_SET, TH_VOICE};
  for (int i = 0; i < 6; i++) hub::g_thunks[i].spec = &kSpecs[i], hub::g_thunks[i].guest = guests[i];
  hub::g_nthunks = 6;
  bh::thread_init();
  bh::clock_calibrate();
  bh::handles_init(bh::g_handles, 1u << 16);
  bh::g_game = {};
  bh::g_game.field = &bridge_field;
  bh::g_game.strike = &bridge_strike;
  bh::g_game.host_rd = &behaviour_host_rd;
  bh::g_game.host_wr = &behaviour_host_wr;
  bh::g_game_base.store(B);
  bh::g_ready = true;
  char cwd[MAX_PATH];
  GetCurrentDirectoryA(MAX_PATH, cwd);
  g_root = std::string(cwd) + "\\out\\charhost_tmp";
  CreateDirectoryA(g_root.c_str(), nullptr);
  test_setup_and_smoke();
  test_base_template_tu2();
  test_attacking_state53();
  test_fail_closed();
  test_commands_native_off();
  test_native_command_into_slot();
  test_motions_voice();
  test_menu_column();
  test_motion_map();
  test_motion_map_two_players();
  test_voice_two_players();
  test_motion_end();
  test_held();
  test_hurt_react();
  test_record();
  test_mirror();
  test_stream();
  test_held_record();
  if (g_fail) printf("--- log\n%s", g_logtext.c_str());
  printf("%d passed, %d failed\n", g_pass, g_fail);
  return g_fail ? 1 : 0;
}
