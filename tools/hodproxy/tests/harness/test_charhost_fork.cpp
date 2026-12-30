// charhost_before in its OpenHoD form (HOD_FORK_HOST: claims and routes, characters by UUID) on test_charhost.cpp's fake guest space:
// a mod character at the addresses of the one before it is set up, once (B-fork-host-setup-skipped-same-address).
// Then the cast groups' game half (test_charhost_cast.inc). Needs the images make_images.py writes.
// Built by build_charhost_fork.cmd against a fork checkout's headers.
#define HOD_SUITE_char 1
#include <cstdint>
#include <map>
#include <mutex>
#include "bh_itemext.h"
#include "bh_charports.h"
#include "bh_charuuid.h"
#define HOD_CTX_F0 0x160   // (as bh_host.cpp; ctr sits at 0x108)
#define main harness_main
#include "test_charhost.cpp"
#undef main
#include "fork_stubs.inc"
namespace gc {
static uint32_t at_(F f, uint32_t o, uint32_t x) { return o + kFieldFacts[(int)f].at + x; }
uint32_t fork_fact_global(uint8_t* b, G g) { const GlobalFact& x = kGlobalFacts[(int)g]; return x.slot ? rd(b, x.addr) : x.addr; }
uint32_t fork_fact_get(uint8_t* b, F f, uint32_t obj, uint32_t extra) {
  uint32_t a = at_(f, obj, extra);
  switch (kFieldFacts[(int)f].type) {
    case FactType::U8: return hubcore::rd8(b, a);
    case FactType::U16: return hubcore::rd16(b, a);
    default: return rd(b, a);
  }
}
float fork_fact_getf(uint8_t* b, F f, uint32_t obj, uint32_t extra) { return rdf(b, at_(f, obj, extra)); }
bool fork_fact_setf(uint8_t* b, F f, uint32_t obj, float v) { wrf(b, at_(f, obj, 0), v); return true; }
bool fork_fact_set(uint8_t* b, F f, uint32_t obj, uint32_t extra, uint32_t v) {
  if (kFieldFacts[(int)f].type == FactType::U8) hubcore::wr8(b, at_(f, obj, extra), (uint8_t)v); else wr(b, at_(f, obj, extra), v);
  return true;
}
uint32_t fork_fact_addr(uint8_t*, F f, uint32_t obj) { return obj ? at_(f, obj, 0) : 0; }
uint32_t fork_entity_of(uint8_t*, uint32_t) { return 0; }
}
// the function table
static std::map<uint32_t, void*> g_tab;
static std::mutex g_tab_mu;
static char g_ans;
static char g_code[65536];
static void* t_find(uint32_t fn) {
  std::lock_guard<std::mutex> l(g_tab_mu);
  auto i = g_tab.find(fn);
  if (i != g_tab.end()) return i->second;
  if (fn >= IMG && fn < IMG + 0x80000) return &g_code[(fn - IMG) >> 3];
  return nullptr;
}
static bool t_set(uint32_t fn, void* f) { std::lock_guard<std::mutex> l(g_tab_mu); g_tab[fn] = f; return true; }
static std::map<uint32_t, int> g_bind;
static const char* UA = "4d276faa-12b9-598f-af02-2df831828bec";
static const char* UB = "c3d2167a-21f5-56b0-97e1-bd9dfd7ee6e3";
static int run_of_uuid(const char* u) { return !strcmp(u, UA) ? 288 : !strcmp(u, UB) ? 291 : -1; }
static int run_of_ctrl(uint32_t c) { auto i = g_bind.find(c); return i == g_bind.end() ? -1 : i->second; }
static uint32_t run_gen() { return 1; }
static bool char_known(int r) { return r == 288 || r == 291; }
static void unload() {   // the module's unload: its routes go, its table rows are new
  bhports::forget(IMG, IMG + 0x80000);
  std::lock_guard<std::mutex> l(g_tab_mu);
  for (auto i = g_tab.begin(); i != g_tab.end();) i = i->first >= IMG && i->first < IMG + 0x80000 ? g_tab.erase(i) : std::next(i);
}
static void obj_new(uint32_t handle, bool clear_slots) {
  uint32_t keep[16];
  for (int s = 37; s <= 52; s++) keep[s - 37] = get(CTRL + 92 + 4 * s);
  world(true);
  for (int s = 38; s <= 52; s++) put(CTRL + 92 + 4 * s, clear_slots ? 0 : keep[s - 37]);
  put(ENT + 4, handle);
}
static int nlog(const char* s) { return count_of(s); }
#include "test_charhost_cast.inc"
#include "test_charhost_held.inc"
#include "test_charhost_net.inc"
int main() {
  setvbuf(stdout, nullptr, _IONBF, 0);
  B = (uint8_t*)VirtualAlloc(nullptr, 0x100000000ull, MEM_RESERVE, PAGE_NOACCESS);
  commit(ENT, 0x10000), commit(HEAP, 0x40000), commit(GHEAP, 0x10000), commit(IMG, 0x80000);
  std::string img = read_text("out\\simon_image.bin");
  memcpy(B + IMG, img.data(), img.size());
  put(IMG + 0x31330, FN_ALLOC);
  hub::g_svc = hub::Services{&fake_call, &fake_alloc, &mech_call_ex};
  static const hub::ThunkSpec kSpecs[] = {{"behaviour", "char_enter", &charhost_thunk_enter},
                                          {"behaviour", "char_update", &charhost_thunk_update},
                                          {"behaviour", "char_exit", &charhost_thunk_exit},
                                          {"behaviour", "char_command", &charhost_thunk_command},
                                          {"behaviour", "char_setstate", &charhost_thunk_setstate},
                                          {"behaviour", "char_voice", &charhost_thunk_voice},
                                          {"behaviour", "char_borrow_enter", &charhost_thunk_borrow_enter},
                                          {"behaviour", "char_borrow_exit", &charhost_thunk_borrow_exit},
                                          {"behaviour", "char_cast_enter", &charhost_thunk_cast_enter},
                                          {"behaviour", "char_cast_update", &charhost_thunk_cast_update},
                                          {"behaviour", "char_cast_exit", &charhost_thunk_cast_exit}};
  const uint32_t guests[] = {TH_ENTER, TH_UPDATE, TH_EXIT, TH_CMD, TH_SET, TH_VOICE, TH_BENTER, TH_BEXIT, TH_CE, TH_CU, TH_CX};
  for (int i = 0; i < 11; i++) hub::g_thunks[i].spec = &kSpecs[i], hub::g_thunks[i].guest = guests[i], g_tab[guests[i]] = (void*)kSpecs[i].fn;
  hub::g_nthunks = 11;
  bhports::g_find = &t_find, bhports::g_set = &t_set, bhports::g_answer = &g_ans;
  bhports::g_on_forget = &chg::fork_words_forget;
  bhfork::g_run_of_uuid = &run_of_uuid, bhfork::g_run_of_ctrl = &run_of_ctrl, bhfork::g_run_generation = &run_gen, bhfork::g_char_known = &char_known;
  bh::thread_init(), bh::clock_calibrate(), bh::handles_init(bh::g_handles, 1u << 16);
  bh::g_game = {}, bh::g_game.field = &bridge_field, bh::g_game.strike = &bridge_strike;
  bh::g_game.host_rd = &behaviour_host_rd, bh::g_game.host_wr = &behaviour_host_wr;
  bh::g_game_base.store(B), bh::g_ready = true;
  char cwd[MAX_PATH];
  GetCurrentDirectoryA(MAX_PATH, cwd);
  g_root = std::string(cwd) + "\\out\\charhost_fork_tmp";
  CreateDirectoryA(g_root.c_str(), nullptr), CreateDirectoryA((g_root + "\\behaviour").c_str(), nullptr);
  std::string d = g_root + "\\behaviour\\ident";
  CreateDirectoryA(d.c_str(), nullptr);
  write_text(d + "\\behaviour.txt", std::string("api 1\nlua main\ncharacter anna ") + UA + " simon\ncharacter bert " + UB + " simon\n");
  write_text(d + "\\main.lua",
             "for _, c in ipairs({\"anna\", \"bert\"}) do hod.state{id=\"st\" .. c, character=c, enter=function(p) hod.log(\"info\",\"ident: enter \" .. c) end, update=function(p) hod.log(\"info\",\"ident: update\") hod.set_state(p, 1) end} end\n"
             "hod.on(\"character_spawn\", function(p) hod.log(\"info\", \"ident: spawn \" .. tostring(p.character)) end)\n"
             "hod.on(\"state_enter\", function(p, s) hod.log(\"info\", \"ident: state \" .. tostring(s)) end)\n");
  load("ident");
  auto claimed = [](int seat) {
    int n = 0;
    for (int s = 37; s <= 52; s++) { bhports::Claim c; uint32_t o = get(CTRL + 92 + 4 * s); n += o && bhports::claim_find(o, &c) && c.seat == seat && c.ctrl == CTRL && c.state == s; }
    return n;
  };
#define STEP(name) g_logtext.clear()
  auto setups = [] { return nlog(") set up for player"); };
  auto spawns = [] { return nlog("ident: spawn"); };
  // stage 1: anna
  bh::ev_stage_enter(), bh::g_level_enter.store(-1), bh::ev_stage_start();
  g_bind[CTRL] = 288, obj_new(1, true), g_logtext.clear();
  CHECK(before() == 288 && claimed(288) == 16 && spawns() == 1 && setups() == 1, "stage 1 anna");
  for (int i = 0; i < 100; i++) before();
  CHECK(spawns() == 1 && setups() == 1, "once in 100 updates");
  STEP("stage 1");
  // stage 2: bert, same addresses, first time, module unloaded and loaded again
  bh::ev_stage_end(), unload(), g_bind.erase(CTRL);
  bh::ev_stage_enter(), bh::ev_stage_start();
  g_bind[CTRL] = 291, obj_new(1, true), g_logtext.clear();
  int r = before();
  CHECK(r == 291 && claimed(291) == 16 && spawns() == 1 && setups() == 1, "stage 2 bert first time, same entity+ctrl+handle");
  for (int i = 0; i < 100; i++) before();
  CHECK(spawns() == 1 && setups() == 1, "once in 100 updates");
  STEP("stage 2");
  // stage 3: bert again, same addresses, slot words not cleared (objects still there, claims still stand)
  bh::ev_stage_end(), unload();
  bh::ev_stage_enter(), bh::ev_stage_start();
  obj_new(1, false), g_logtext.clear();
  CHECK(before() == 291 && claimed(291) == 16 && spawns() == 1 && setups() == 1, "stage 3 bert again, slots still claimed");
  for (int i = 0; i < 100; i++) before();
  CHECK(spawns() == 1 && setups() == 1, "once in 100 updates");
  STEP("stage 3");
  // after the stage's end
  bh::ev_stage_end(), g_logtext.clear();
  for (int i = 0; i < 100; i++) before();
  CHECK(spawns() == 0 && setups() == 0, "updates after the stage's end: none");
  STEP("after end");
  // same stage, live ctrl, set up again by hand with its claims alive: what make_slots does
  bh::ev_stage_enter(), bh::ev_stage_start(), obj_new(1, true), g_logtext.clear(), g_calls.clear();
  before();
  for (auto& p : chg::g_hp) if (p.entity == ENT) p.who.handle = 77;   // (forces a second set-up on the live object)
  g_calls.clear();
  before();
  CHECK(count_calls(FN_ALLOC) == 0 && claimed(291) == 16, "a second set-up on live claimed slots makes nothing new");
  STEP("second set-up");
  // routes lost in mid-stage: a module registered again
  { std::lock_guard<std::mutex> l(g_tab_mu); for (auto i = g_tab.begin(); i != g_tab.end();) i = i->first >= IMG && i->first < IMG + 0x80000 ? g_tab.erase(i) : std::next(i); }
  for (int i = 0; i < 100; i++) before();
  CHECK(setups() <= 1, "routes lost in mid-stage: no set-up every update");
  STEP("table reset");
  test_casts();
  test_held_online();
  test_net_values();
  if (g_fail) printf("--- log\n%s", g_logtext.c_str());
  printf("%d passed, %d failed\n", g_pass, g_fail);
  return g_fail != 0;
}
