// OpenHoD offline test for base clones' own AI in source (RECOMP_FORK_PLAN.md §9g P2; behaviour/bh_clonesai.h on the
// proxy's synced bcx.h). No game needed: a fake guest (4 GB reserved, pages committed where the test writes).
//   - the host interface's constants: kCtxSaved covers f0..f31 of ReXGlue v0.14's PPCContext, HOD_CTX_FPSCR is fpscr,
//     the class table is clones.cpp's (names, factories, vtables, bosses) and every non-boss class's think and first
//     update have a hook of their role;
//   - the settings: bcx's reader on a baseclones.txt (clone, gravity, opd, sound, poke, dlcopd lines; the refusals),
//     what it keeps (Accepts, ep_copy_mode) and F4's reader kept to the same clone lines (Settings::KeepOnly);
//   - the wrapper's dispatch: the game's own function for an object that is no routed copy, a function that is not
//     its class's slot (another class's think, a shared first update of another class), a copy whose handle changed,
//     no stack room, not live; the proxy's body (bcx_think_in / bcx_vt8 with the __imp__ as the class's original) for
//     a routed copy of the class whose slot it is, the shared first update 0x82347750 included.
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <string>
#include <utility>
#include <vector>

#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>

#include <rex/ppc/context.h>

#include "../clones.h"

#define HOD_CTX_F0 0x160
#define HOD_FEATURE_HUB 1   // (as bh_host.cpp: the checks touch the pages)

static std::string g_log;
static void logf(const char* fmt, ...) {
  char buf[2048];
  va_list a;
  va_start(a, fmt);
  vsnprintf(buf, sizeof buf, fmt, a);
  va_end(a);
  g_log += buf;
  g_log += '\n';
}
static uint64_t& reg(void* ctx, int n) {
  int i = n == 3 ? 0 : n == 0 ? 1 : n == 1 ? 2 : n == 2 ? 3 : n;
  return ((uint64_t*)ctx)[i];
}
static uint32_t ld32(uint8_t* base, uint32_t a) { return _byteswap_ulong(*(uint32_t*)(base + a)); }
static void st32(uint8_t* base, uint32_t a, uint32_t v) { *(uint32_t*)(base + a) = _byteswap_ulong(v); }
static bool gok(uint8_t* base, uint32_t a, uint32_t n, uint32_t align = 4) {
  if (!a || (a & (align - 1)) || uint64_t(a) + n > 0x100000000ull) return false;
  MEMORY_BASIC_INFORMATION mbi;
  const uint8_t* p = base + a;
  if (!VirtualQuery(p, &mbi, sizeof mbi) || mbi.State != MEM_COMMIT || (mbi.Protect & (PAGE_NOACCESS | PAGE_GUARD)))
    return false;
  return p + n <= (const uint8_t*)mbi.BaseAddress + mbi.RegionSize;
}
static int (*g_ep_path_step)(uint8_t* b, uint32_t obj, double speed, bool fly, double* vx, double* vy) = nullptr;
static int (*g_ep_path_has)(uint8_t* b, uint32_t obj) = nullptr;
static int (*g_ep_path_anim)(uint8_t* b, uint32_t obj, int k) = nullptr;

#include "../behaviour/bh_clonesai.h"

// ---- the fake host
static wchar_t g_dir[MAX_PATH];
static uint32_t g_limit = 0;   // (the fake thread's stack limit; 0: not known)
static std::vector<uint32_t> g_calls;   // (the game functions run, by guest address)
static void host_any(void*, uint8_t*) {}
static BcxPPCFunc cai_host_fn(uint32_t) { return &host_any; }
static const wchar_t* cai_host_dir() { return g_dir; }
static uint32_t cai_stack_limit(void*, uint8_t*) { return g_limit; }

static const uint32_t kHookAddr[] = {
#define HOD_CAI_HOOK(addr, role) 0x##addr##u,
#define HOD_CAI_HOOK_PORT(addr, role) 0x##addr##u,
#include "../behaviour/clonesai_gen.inc"
#undef HOD_CAI_HOOK
#undef HOD_CAI_HOOK_PORT
};
static const int kHookRole[] = {
#define HOD_CAI_HOOK(addr, role) role,
#define HOD_CAI_HOOK_PORT(addr, role) role,
#include "../behaviour/clonesai_gen.inc"
#undef HOD_CAI_HOOK
#undef HOD_CAI_HOOK_PORT
};
constexpr size_t kHooks = sizeof kHookAddr / sizeof kHookAddr[0];
template <size_t I> static void imp(void*, uint8_t*) { g_calls.push_back(kHookAddr[I]); }
template <size_t... I> static constexpr std::array<BcxPPCFunc, sizeof...(I)> imps(std::index_sequence<I...>) {
  return {&imp<I>...};
}
static const std::array<BcxPPCFunc, kHooks> kImps = imps(std::make_index_sequence<kHooks>{});
static BcxPPCFunc cai_imp(uint32_t addr) {
  for (size_t i = 0; i < kHooks; i++)
    if (kHookAddr[i] == addr) return kImps[i];
  return nullptr;
}

static int g_fail, g_pass;
#define CHECK(c, ...)                         \
  do {                                        \
    if (c) {                                  \
      g_pass++;                               \
    } else {                                  \
      g_fail++;                               \
      printf("FAIL (line %d): ", __LINE__);   \
      printf(__VA_ARGS__);                    \
      printf("\n");                           \
    }                                         \
  } while (0)
static bool has(const std::string& s, const char* what) { return s.find(what) != std::string::npos; }

// ---- the fake guest
static uint8_t* g_base;
static void commit(uint32_t a, uint32_t n) {
  if (!VirtualAlloc(g_base + (a & ~0xFFFu), ((a & 0xFFFu) + n + 0xFFF) & ~0xFFFu, MEM_COMMIT, PAGE_READWRITE)) {
    printf("commit %08X failed\n", a);
    exit(2);
  }
}
static int cls(const char* n) {
  for (int c = 0; c < kNumBase; c++)
    if (!strcmp(kCaiClasses[c].name, n)) return c;
  return -1;
}
static size_t hook_index(uint32_t addr) {
  for (size_t i = 0; i < kHooks; i++)
    if (kHookAddr[i] == addr) return i;
  return kHooks;
}

static void test_constants() {
  CHECK(kCtxSaved == offsetof(PPCContext, f31) + 8 && kCtxSaved == 0x260, "kCtxSaved %zx", kCtxSaved);
  CHECK(HOD_CTX_FPSCR == 0x144 && HOD_CTX_F1 == offsetof(PPCContext, f1) && HOD_CTX_F2 == offsetof(PPCContext, f2),
        "fpscr / f1 / f2 offsets");
  CHECK(kNumBase == hod::clones::kNumBase, "classes %d / %d", kNumBase, hod::clones::kNumBase);
  int nb = 0;
  for (int c = 0; c < kNumBase && c < hod::clones::kNumBase; c++) {
    const auto& f4 = hod::clones::kBaseClasses[c];
    const CaiClass& k = kCaiClasses[c];
    CHECK(!strcmp(f4.name, k.name) && f4.factory == k.factory && f4.vtable == k.vtable, "class %d %s", c, k.name);
    CHECK(hod::clones::IsBossClass(c) == k.boss, "boss flag of %s", k.name);
    if (k.boss) continue;
    nb++;
    const size_t t = hook_index(k.think), e = hook_index(k.vt8);
    CHECK(t < kHooks && kHookRole[t] == 0, "%s's think hooked as a think", k.name);
    CHECK(e < kHooks && kHookRole[e] == 1, "%s's first update hooked as one", k.name);
  }
  CHECK(nb == 43 && kHooks == 78, "%d classes, %zu hooks", nb, kHooks);
  for (int c = 0; c < kNumBase; c++)
    if (kCaiClasses[c].boss) CHECK(hook_index(kCaiClasses[c].think) == kHooks, "boss %s not hooked", kCaiClasses[c].name);
}

static std::filesystem::path g_tmp;   // (the fake game folder, removed at the end)
static const char* kProg = "484149310101000000000000080042F000000E020D";   // (enemyai: "move away player 120")
static std::string g_text;

static void test_settings() {
  // the game folder: %TEMP%\openhod_test_f5ai_<pid>\ with hodmods\baseclones.txt
  wchar_t tmp[MAX_PATH];
  GetTempPathW(MAX_PATH, tmp);
  const std::filesystem::path dir = std::filesystem::path(tmp) / (L"openhod_test_f5ai_" + std::to_wstring(GetCurrentProcessId()));
  g_tmp = dir;
  std::filesystem::create_directories(dir / "hodmods");
  wcsncpy_s(g_dir, (dir.wstring() + L"\\").c_str(), _TRUNCATE);
  g_text = std::string("# tools\r\nengine 3\r\n") +
           "clone zombi.010 2 0 " + kProg + "\n" +          // only its AI
           "clone zombi.011 1 0 " + kProg + "\n" +          // beside its own, with gravity
           "gravity zombi.011 1.50\n" +
           "clone evil.012 0 0 -\npoke evil.012 EC 01\n" +   // no AI: a boss (kept)
           "clone zombi.013 0 0 -\n" +                       // nothing of its own: dropped
           "clone zombi.014 1 0 ZZZZZZZZZZZZZZZZZZZZZZZZ\npoke zombi.014 EC 01\n" +   // a damaged program: refused
           "clone fafni.015 1 0 " + kProg + "\n" +          // a boss: data only, no AI
           "clone fafni.016 0 0 -\npoke fafni.016 EC 00\npoke fafni.016 F3C1 01\n" +
           "sound zombi.010 ZOMB_A 2\n" +
           "dlcopd bone.021 x y z\n" +
           "opd zombi.010 p_zomb.opd\n" +                    // no sprites of its own: refused
           "what now\n";
  std::ofstream(dir / "hodmods" / "baseclones.txt", std::ios::binary) << g_text;

  // every hooked class's vtable slots as the tools know them, except imp's think
  for (int c = 0; c < kNumBase; c++) {
    const CaiClass& k = kCaiClasses[c];
    commit(k.vtable, 0x200);
    st32(g_base, k.vtable + 8, k.vt8);
    st32(g_base, k.vtable + 112, k.think);
  }
  st32(g_base, kCaiClasses[cls("imp")].vtable + 112, 0x82000000);
  cai_stage_enter(g_base);
  CHECK(g_cai.booted && g_cai.ready && !g_cai.off && g_cai.classes == 42, "ready, %d classes", g_cai.classes);
  CHECK(has(g_log, "clone AI in source: 43 classes") && has(g_log, "class imp: its vtable's think"), "boot log");
  CHECK(cai_reading(), "reading");
  auto taken = [](const char* n) { return bcx_cfg_of(n) >= 0; };
  CHECK(taken("zombi.010") && taken("zombi.011") && taken("evil.012") && taken("fafni.016"), "kept");
  CHECK(!taken("zombi.013") && !taken("zombi.014") && !taken("fafni.015"), "dropped or refused");
  CHECK(ep_copy_mode("zombi.010") == 2 && ep_copy_mode("zombi.011") == 1 && ep_copy_mode("evil.012") == 0 &&
            ep_copy_mode("zombi.013") == -1 && ep_copy_mode("nobody.000") == -1,
        "ep_copy_mode");
  CHECK(ep_copy_vtable("zombi") == 0, "copies keep their class's vtable");
  const BcxCfg& z11 = g_bcx.cfg[bcx_cfg_of("zombi.011")];
  CHECK(z11.gravity == 1.5f && z11.mode == 1 && z11.prg, "zombi.011 gravity x1.5, a program");
  const BcxCfg& z10 = g_bcx.cfg[bcx_cfg_of("zombi.010")];
  CHECK(z10.snd_n == 2 && !strcmp(z10.snd_tag, "ZOMB_A") && !z10.opd[0], "zombi.010 sounds, no opd");
  const BcxCfg& e12 = g_bcx.cfg[bcx_cfg_of("evil.012")];
  CHECK(e12.boss == 1 && e12.mode == 0, "evil.012 a boss");
  CHECK(has(g_log, "its program is damaged") && has(g_log, "zombi.014: no clone line before its poke") &&
            has(g_log, "fafni.015: a copy of fafni is data only") && has(g_log, "an opd without sprites") &&
            has(g_log, "refused: unknown") && !has(g_log, "dlcopd"),
        "bcx's refusals");
  // F4's reader of the same text, kept to the clone lines bcx took (clones_game.cpp ReadSettings)
  auto f4 = hod::clones::ParseSettings(g_text);
  CHECK(f4.Find(hod::clones::Fnv1("zombi.014")) && f4.Find(hod::clones::Fnv1("zombi.014"))->boss == 1,
        "F4 alone would take zombi.014's poke");
  f4.KeepOnly([](const std::string& n) { return bcx_cfg_of(n.c_str()) >= 0; });
  CHECK(!f4.Find(hod::clones::Fnv1("zombi.014")) && !f4.Find(hod::clones::Fnv1("zombi.013")), "F4 kept to bcx's lines");
  const auto* e = f4.Find(hod::clones::Fnv1("evil.012"));
  const auto* f = f4.Find(hod::clones::Fnv1("fafni.016"));
  CHECK(e && e->boss == 1 && f && f->boss == 0 && f->fall_done, "F4's pokes agree with bcx's");
  bool same = true;
  for (const auto& s : f4.items) {
    const int i = bcx_cfg_of(s.name.c_str());
    same = same && i >= 0 && g_bcx.cfg[i].boss == s.boss && g_bcx.cfg[i].fall_done == s.fall_done &&
           g_bcx.cfg[i].mode == s.mode && g_bcx.cfg[i].cls == s.cls;
  }
  CHECK(same && f4.items.size() == g_bcx.cfg.size(), "F4 and bcx: the same clones, modes and pokes (%zu / %zu)",
        f4.items.size(), g_bcx.cfg.size());
  bool logged = false;
  for (const auto& l : f4.log) logged = logged || has(l, "zombi.014: its clone line was not taken");
  CHECK(logged, "F4 logs the dropped poke");
  // the same file again: not read again (no new lines)
  const size_t n = g_log.size();
  cai_stage_enter(g_base);
  CHECK(g_log.size() == n, "read only when it changed");
}

// an exe object of class c at obj, made from the clone name `name` (its record +192 names it), handle h
static void make_obj(uint32_t obj, int c, const char* name, uint32_t h) {
  commit(obj, 0x400);
  memset(g_base + obj, 0, 0x400);
  st32(g_base, obj, kCaiClasses[c].vtable);
  st32(g_base, obj + hodexe::kHandle, h);
  const uint32_t rec = obj + 0x300;
  st32(g_base, obj + hodexe::kRecord, rec);
  strncpy((char*)g_base + rec + 0x50, name, 16);
}

static void test_dispatch() {
  const int zombi = cls("zombi"), evil = cls("evil"), imp_c = cls("imp"), fafni = cls("fafni"), sakyu = cls("sakyu");
  commit(0x30000000, 0x20000);   // (the guest stack)
  PPCContext ctx{};
  ctx.r1.u64 = 0x30018000;
  const uint32_t A = 0x40000000, B = 0x40001000, C = 0x40002000, D = 0x40003000, E = 0x40004000;
  make_obj(A, zombi, "zombi.010", 0xA1);   // a copy with only its AI
  make_obj(B, zombi, "zombi", 0xB1);       // a stock zombie
  make_obj(C, evil, "evil.012", 0xC1);     // a copy without AI (a boss poke): the class's own code under ours
  make_obj(D, imp_c, "imp.017", 0xD1);     // a class whose vtable did not check
  make_obj(E, fafni, "fafni.016", 0xE1);   // a boss copy: data only
  CHECK(!g_cai.live.load(), "not live before a copy");
  CHECK(cai_factory(g_base, A, fnv1("zombi.010"), zombi), "zombi.010 routed");
  CHECK(!cai_factory(g_base, B, fnv1("zombi"), zombi), "a stock name: not routed");
  CHECK(cai_factory(g_base, C, fnv1("evil.012"), evil), "evil.012 routed");
  CHECK(!cai_factory(g_base, D, fnv1("imp.017"), imp_c), "a class that did not check: data only");
  CHECK(!cai_factory(g_base, E, fnv1("fafni.016"), fafni), "a boss: data only");
  CHECK(!cai_factory(g_base, B, fnv1("zombi.011"), evil), "another class's settings: never");
  CHECK(g_cai.live.load() && g_cai.copies.size() == 2, "live, 2 copies");
  CHECK(bcx_host_class_of(g_base, A) == zombi && bcx_host_class_of(g_base, B) == -1 && bcx_host_class_of(g_base, C) == evil,
        "bcx_host_class_of");
  CHECK(cai_is_routed(g_base, A) && cai_is_routed(g_base, C) && !cai_is_routed(g_base, B) && !cai_is_routed(g_base, D) &&
            !cai_is_routed(g_base, E) && !cai_is_routed(nullptr, A) && !cai_is_routed(g_base, 0),
        "cai_is_routed (KindOf's routed copies)");
  CHECK(cai_routed_mode(g_base, A) == g_bcx.cfg[bcx_cfg_of("zombi.010")].mode && cai_routed_mode(g_base, C) == g_bcx.cfg[bcx_cfg_of("evil.012")].mode &&
            cai_routed_mode(g_base, B) == -1,
        "cai_routed_mode: its settings' mode");

  auto run = [&](int role, uint32_t addr, uint32_t obj) {
    g_calls.clear();
    reg(&ctx, 3) = obj;
    cai_wrap(role, addr, &ctx, g_base, cai_imp(addr));
  };
  const CaiClass& kz = kCaiClasses[zombi];
  const CaiClass& ke = kCaiClasses[evil];
  const CaiClass& ks = kCaiClasses[sakyu];
  uint64_t t0 = g_cai.ran_think, v0 = g_cai.ran_vt8;
  run(0, kz.think, B);
  CHECK(g_calls == std::vector<uint32_t>{kz.think} && g_cai.ran_think == t0, "a stock zombie: its own think");
  run(0, ke.think, A);
  CHECK(g_calls == std::vector<uint32_t>{ke.think} && g_cai.ran_think == t0, "another class's think: the original");
  run(0, kz.think, A);
  CHECK(g_cai.ran_think == t0 + 1, "the copy's think: ours");
  CHECK(has(g_log, "zombi.010's AI runs (zombi, mode 2)") || has(g_log, "\"only my AI\" refused"), "the AI ran: %s",
        g_log.c_str() + (g_log.size() > 400 ? g_log.size() - 400 : 0));
  run(0, ke.think, C);
  CHECK(g_calls == std::vector<uint32_t>{ke.think} && g_cai.ran_think == t0 + 2,
        "evil.012's think: ours, the class's own think inside (__imp__)");
  // the shared first update 0x82347750 (evil's slot, sakyu's own)
  CHECK(ke.vt8 == 0x82347750 && ks.vt8 == 0x82347750, "a shared first update");
  run(1, 0x82347750, C);
  CHECK(g_calls == std::vector<uint32_t>{0x82347750u} && g_cai.ran_vt8 == v0 + 1, "evil.012's first update: ours");
  run(1, 0x82347750, A);
  CHECK(g_calls == std::vector<uint32_t>{0x82347750u} && g_cai.ran_vt8 == v0 + 1, "a zombi copy there: the original");
  run(1, kz.vt8, A);
  CHECK(g_calls == std::vector<uint32_t>{kz.vt8} && g_cai.ran_vt8 == v0 + 2, "zombi.010's first update: ours");
  // the game's worker threads have 0x10000 bytes of stack in all: a think near its top must be ours
  g_limit = 0x30018000 + 0xC00 - 0x10000;
  run(0, kz.think, A);
  CHECK(g_cai.ran_think == t0 + 3 && !has(g_log, "no stack room"), "a worker thread's stack: ours");
  g_limit = 0x30018000 - kCaiStackRoom - 1;
  run(0, kz.think, A);
  CHECK(g_cai.ran_think == t0 + 4, "just enough stack room: ours");
  t0 += 2;
  g_limit = 0x30018000 - kCaiStackRoom;
  run(0, kz.think, A);
  CHECK(has(g_log, "no stack room"), "no stack room: logged");
  CHECK(g_calls == std::vector<uint32_t>{kz.think} && g_cai.ran_think == t0 + 2, "no stack room: the original");
  g_limit = 0;
  st32(g_base, C + hodexe::kHandle, 0xC2);   // (another object at C's address, not made by the spawn)
  run(0, ke.think, C);
  CHECK(g_calls == std::vector<uint32_t>{ke.think} && g_cai.ran_think == t0 + 2 && g_cai.copies.size() == 1,
        "a changed handle: forgotten, the original");
  CHECK(cai_is_routed(g_base, A) && !cai_is_routed(g_base, C), "cai_is_routed: a changed handle is no copy");
  cai_stage_leave();
  CHECK(!g_cai.live.load() && g_cai.copies.empty() && !cai_is_routed(g_base, A), "stage leave: not live");
  run(0, kz.think, A);
  CHECK(g_calls == std::vector<uint32_t>{kz.think} && g_cai.ran_think == t0 + 2, "after the stage: the original");
  cai_off("a test");
  CHECK(!cai_factory(g_base, A, fnv1("zombi.010"), zombi) && !cai_reading() && ep_copy_mode("zombi.010") == -1,
        "off: nothing routed");
}

int main() {
  g_base = (uint8_t*)VirtualAlloc(nullptr, 1ull << 32, MEM_RESERVE, PAGE_READWRITE);
  if (!g_base) return 2;
  test_constants();
  test_settings();
  test_dispatch();
  std::error_code ec;
  if (!g_tmp.empty()) std::filesystem::remove_all(g_tmp, ec);
  printf("test_f5ai: %d passed, %d failed\n", g_pass, g_fail);
  if (g_fail) printf("--- log\n%s", g_log.c_str());
  return g_fail ? 1 : 0;
}
