// Stages started again in one run of the game (B-tools-copy-invisible-after-restart): the module's library, this engine with
// it, stays loaded and keeps its variables, while the game writes the module's image anew. The whole DLC engine
// (hodai_engine.cpp) over a fake guest memory, as harmless_test.cpp. Built and run by restart_test.py.
#include <windows.h>
#include <atomic>
#include <thread>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
struct PPCReg { union { uint64_t u64; uint32_t u32; double f64; }; };
struct PPCContext { PPCReg r1, r3, r4, r5, r6, f1; uint32_t fpscr; };
#define REX_LOAD_U8(a) (base[uint32_t(a)])
#define REX_STORE_U8(a, v) (void)(base[uint32_t(a)] = uint8_t(v))
#define REX_LOAD_U32(a) _byteswap_ulong(*reinterpret_cast<uint32_t*>(base + uint32_t(a)))
#define REX_STORE_U32(a, v) (void)(*reinterpret_cast<uint32_t*>(base + uint32_t(a)) = _byteswap_ulong(uint32_t(v)))
static int g_loads = 0;   // (how often the game was asked to load a sound bank)
#define REX_CALL_INDIRECT_FUNC(a) (void)(g_loads += uint32_t(a) == hodsnd::kLoad)   // (no function of the game is here: the engine makes the stores itself)
#include "hodai_engine.cpp"
// two workers: how often one think ran while another was in it; and a think inside a think (g_inner: that enemy, once)
static std::atomic<int> g_in{0}, g_side_by_side{0};
static bool g_slow = false;
static uint32_t g_inner = 0;
static void busy(PPCContext& ctx, uint8_t* base) {
  if (g_inner) {
    PPCContext c = ctx;
    c.r3.u64 = g_inner;
    g_inner = 0;
    HODAI_THINK(c, base);
  }
  if (!g_slow) return;
  if (g_in.fetch_add(1)) g_side_by_side++;
  for (int i = 0; i < 200; i++) YieldProcessor();
  g_in.fetch_sub(1);
}
#ifdef HODAI_ROOM_X
static uint32_t g_word;   // (the first room word as the enemy's own think finds it)
extern "C" void own_think(PPCContext& __restrict ctx, uint8_t* base) {
  busy(ctx, base);
  g_word = REX_LOAD_U32(HODAI_ROOM_X_IMAGE + kRoomX[HODAI_ROOM_X].rva[0]);
}
#else
extern "C" void own_think(PPCContext& __restrict ctx, uint8_t* base) { busy(ctx, base); }
#endif

static int fails = 0, checks = 0;
static void expect(const char* what, uint32_t got, uint32_t want) {
  checks++;
  if (got == want) return;
  std::printf("FAIL %s: %X, want %X\n", what, got, want);
  fails++;
}
static uint8_t* base;
static void commit(uint32_t at, uint32_t n) { VirtualAlloc(base + at, n, MEM_COMMIT, PAGE_READWRITE); }
static void f32(uint32_t a, float v) {
  uint32_t u;
  memcpy(&u, &v, 4);
  REX_STORE_U32(a, u);
}
constexpr uint32_t A = 0x40010000, B = 0x40018000, kParts = 0x4800, kFlags = 0x40000009;

// an enemy as the R. Zombie's own Init and activation leave it: part 0 hidden, its touch box off
static void spawn(uint32_t obj, uint32_t handle) {
  memset(base + obj, 0, 0x5000);
  REX_STORE_U32(obj + 696, obj + kParts);
  REX_STORE_U32(obj + 700, obj + kParts + 2 * 132);
  for (int i = 0; i < 2; i++) {
    REX_STORE_U8(obj + kParts + i * 132 + 41, i);
    REX_STORE_U32(obj + kParts + i * 132 + 48, 2);
  }
  REX_STORE_U8(obj + 17480, 1);
  REX_STORE_U32(obj + 17404, handle);
  REX_STORE_U32(obj + 476, kFlags);
  f32(obj + 164, 88); f32(obj + 168, 735);
  f32(obj + 156, 300); f32(obj + 160, 720);
  f32(obj + 488, 4); f32(obj + 492, 4);
  REX_STORE_U8(obj + 543, 1); REX_STORE_U8(obj + 544, 1); REX_STORE_U8(obj + 545, 1);
  REX_STORE_U8(obj + 553, 1);
}
static void think(uint32_t obj, int n = 1, uint32_t stack = 0x40070000) {
  while (n--) {
    PPCContext c{};
    c.r1.u64 = stack;
    c.r3.u64 = obj;
    c.f1.f64 = 1.0 / 60;
    HODAI_THINK(c, base);
  }
}
static bool shown(uint32_t obj) { return REX_LOAD_U8(obj + kParts + 41) && !REX_LOAD_U8(obj + 17480); }
static bool harmless(uint32_t obj) { return !(REX_LOAD_U32(obj + 476) & 7); }

static uint8_t g_blob[0x8000];
static uint32_t g_n;
// the module's image written anew from its file, as the game's load of it does
static void load_module(int mode) {
  uint8_t* a = base + HODAI_AI_AREA;
  unsigned long old;
  VirtualProtect(a, 0x10000, PAGE_READWRITE, &old);
  memset(a, 0, 0x10000);
  memcpy(a, "HAIM", 4);
  a[4] = uint8_t(mode);
  REX_STORE_U32(HODAI_AI_AREA + 8, g_n);
  memcpy(a + 12, g_blob, g_n);
#ifdef HODAI_ROOM_X   // (its listed pages are read only after each load)
  uint8_t* page = base + HODAI_ROOM_X_IMAGE + 0x1000;
  VirtualProtect(page, 0x1000, PAGE_READWRITE, &old);
  const RoomXKind& k = kRoomX[HODAI_ROOM_X];
  for (int i = 0; i < k.n; i++) f32(HODAI_ROOM_X_IMAGE + k.rva[i], k.stock[i]);
  VirtualProtect(page, 0x1000, PAGE_READONLY, &old);
#endif
}

int main(int argc, char** argv) {   // the compiled script: "harmless on" once 0.5 s have gone by
  std::FILE* f = argc > 1 ? std::fopen(argv[1], "rb") : nullptr;
  if (!f) return 3;
  g_n = uint32_t(std::fread(g_blob, 1, sizeof g_blob, f));
  std::fclose(f);
  base = static_cast<uint8_t*>(VirtualAlloc(nullptr, 0x100000000ull, MEM_RESERVE, PAGE_NOACCESS));
  for (uint32_t at : {uint32_t(HODAI_AI_AREA), 0x82250000u, 0x825B0000u, 0x82910000u}) commit(at, 0x10000);
  commit(0x40010000, 0x70000);
#ifdef HODAI_ROOM_X
  commit(HODAI_ROOM_X_IMAGE, 0x10000);
#endif

  load_module(2);
  spawn(A, 2);
  think(A);
  expect("stage 1: shown and hittable at once", shown(A), 1);
  think(A, 60);
  expect("stage 1: its AI went on to its second state", harmless(A), 1);

  for (int k = 2; k < 6; k++) {   // the same address, the same handle, the same AI
    load_module(2);
    spawn(A, 2);
    think(A);
    expect("a stage started again: shown and hittable at once", shown(A), 1);
    expect("a stage started again: its AI begins anew", harmless(A), 0);
    expect("a stage started again: nothing of the old one's attack flags", REX_LOAD_U32(A + 476), kFlags);
    think(A, 60);
    expect("a stage started again: its AI goes on as in the first", harmless(A), 1);
  }

  // one made during play: the image stays (a load only counts it), and the one there goes on
  spawn(B, 3);
  think(B);
  think(A);
  expect("made during play: shown", shown(B), 1);
  expect("made during play: its AI begins", harmless(B), 0);
  expect("made during play: the one there goes on", harmless(A), 1);
  expect("made during play: the one there isn't shown or started again", shown(A), 1);
  think(A, 60);
  think(B, 60);
  expect("made during play: it goes on by its own time", harmless(B), 1);

  // the next stage has two, on the last stage's addresses changed round
  load_module(2);
  spawn(B, 2);
  spawn(A, 3);
  think(B);
  think(A);
  expect("the next stage: the first is shown", shown(B), 1);
  expect("the next stage: the second is shown", shown(A), 1);
  expect("the next stage: both begin anew", harmless(A) || harmless(B), 0);
  think(B, 60);   // (the second's first think is not a new image: the first keeps its state)
  think(A);
  expect("the next stage: the first is forgotten only once", harmless(B), 1);

  load_module(1);   // beside its own AI: that begins anew too
  spawn(A, 2);
  think(A, 60);
  expect("beside its own AI: second state", harmless(A), 1);
  load_module(1);
  spawn(A, 2);
  think(A);
  expect("beside its own AI, started again: its AI begins anew", harmless(A), 0);

  // the game's workers run thinks side by side: every stage's first thinks at the same moment, eight copies each
  constexpr int kEach = 8;
  const auto at = [](int worker, int i) { return 0x40010000u + uint32_t(worker * kEach + i) * 0x5000u; };
  for (const int mode : {2, 1}) {
    g_slow = mode == 1;
    std::atomic<int> go{0}, done{0};
    const int rounds = mode == 1 ? 300 : 3000;
    int hidden = 0;
    const auto work = [&](int worker) {
      for (int r = 1; r <= rounds; r++) {
        while (go.load() < r) YieldProcessor();
        for (int i = 0; i < kEach; i++) think(at(worker, i), 1, 0x40070000 - worker * 0x4000);
        done++;
      }
    };
    std::thread one(work, 0), two(work, 1);
    for (int r = 1; r <= rounds; r++) {
      load_module(mode);
      for (int i = 0; i < 2 * kEach; i++) spawn(at(0, i), uint32_t(10 + i));
      done = 0;
      go = r;
      while (done.load() < 2) YieldProcessor();
      for (int i = 0; i < 2 * kEach && mode == 2; i++) hidden += !shown(at(0, i));
    }
    one.join();
    two.join();
    expect("two workers: every copy is shown at each start", hidden, 0);
    expect("two workers: one copy thinks at a time", g_side_by_side, 0);
    g_slow = false;
  }
  load_module(1);
  spawn(A, 2);
  spawn(B, 3);
  g_inner = B;
  think(A);
  expect("a think inside a think goes through", g_inner, 0);
  expect("the lock is free again", g_think_owner != nullptr || g_think_depth, 0);

  // a copy with sounds of its own: its bank is asked for once in every stage, also when the stage manager is at the same
  // address and the copy is first made later in the stage than the last one ended (the game unloads the banks itself)
  commit(0x82900000, 0x10000);
  {
    constexpr uint32_t kTable = 0x40060000, kMgr = 0x40060100, kSb = 0x40060200, kWb = 0x40060400, kEntries = 0x40061000,
                       kStandIn = 0x40020000;
    memset(base + 0x40010000, 0, 0x68000);
    g_handle_fn = 1;   // (the game's code for these, taken as known)
    g_snd.code = 1;
    REX_STORE_U32(kExeHandleTable, kTable);
    REX_STORE_U32(kTable + kHandleTableAt, kEntries);
    REX_STORE_U32(kTable + kHandleTableAt + 4, kEntries + 16 * 16);
    REX_STORE_U32(kEntries + 5 * 16, 5);
    REX_STORE_U32(kEntries + 5 * 16 + 4, kStandIn);
    REX_STORE_U32(kStandIn, kStandInVt);
    REX_STORE_U32(kStandIn + 4, 5);
    REX_STORE_U32(kStandIn + 8, 4);
    REX_STORE_U32(kStandIn + kStandInDll, A);
    memcpy(base + kStandIn + kStandInMount + 4, "mount:", 6);
    REX_STORE_U32(kStandIn + kStandInMount + 0x14, 6);
    for (uint32_t j = 0; j < hodsnd::kJobsN; j++) REX_STORE_U32(hodsnd::kJobs + j * hodsnd::kJob, 0xFFFFFFFFu);
    REX_STORE_U32(hodsnd::kStageMgr, kMgr);
    REX_STORE_U32(kMgr + hodsnd::kMgrFlags, hodsnd::kStageRunning);
    REX_STORE_U32(hodsnd::kSbCap, 1);
    REX_STORE_U32(hodsnd::kWbCap, 1);
    REX_STORE_U32(hodsnd::kSbPtr, kSb);
    REX_STORE_U32(hodsnd::kWbPtr, kWb);
    for (int stage = 1; stage <= 3; stage++) {
      load_module(2);
      uint8_t* r = base + HODAI_AI_AREA + kAiAreaSize - kGravSize - kSoundsSize;
      memcpy(r, "HAIS\1\0\0\0Bark", 12);
      memset(base + kSb, 0, 0x400);   // (no bank is loaded at a stage's start)
      spawn(A, 5);
      f32(kMgr + hodsnd::kMgrElapsed, 20.0f * stage);
      g_loads = 0;
      think(A);
      expect("sounds of its own: the bank is asked for in every stage", g_loads, 1);
      strcpy(reinterpret_cast<char*>(base + kSb), "mount:\\data\\sound\\VX_ENEMY_Bark.xsb");
      strcpy(reinterpret_cast<char*>(base + kWb), "mount:\\data\\sound\\VX_ENEMY_Bark.xwb");
      REX_STORE_U32(kSb + hodsnd::kEntryHandle, 1);
      REX_STORE_U32(kWb + hodsnd::kEntryHandle, 1);
      think(A, 5);
      expect("sounds of its own: loaded once a stage", g_loads, 1);
      expect("sounds of its own: known as loaded", g_snd.bank.ready, 1);
      if (stage == 2) {   // (its library's image written anew within the stage: the bank is there, nothing is asked)
        load_module(2);
        memcpy(r, "HAIS\1\0\0\0Bark", 12);
        think(A, 5);
        expect("sounds of its own: not loaded twice in a stage", g_loads, 1);
        expect("sounds of its own: still known as loaded", g_snd.bank.ready, 1);
      }
    }
    memset(base + 0x40010000, 0, 0x68000);
    g_handle_fn = 0;
  }

  // an image that can't be written: the engine writes nothing there and goes on as it did
  load_module(2);
  unsigned long old;
  VirtualProtect(base + HODAI_AI_AREA, 0x10000, PAGE_READONLY, &old);
  spawn(B, 9);
  think(B);
  expect("an image that can't be written: shown", shown(B), 1);
  think(B, 60);
  expect("an image that can't be written: its AI goes on", harmless(B), 1);

#ifdef HODAI_ROOM_X   // (Ryukotsuki outside his stock room: his room words are written in every stage, on fresh read-only pages)
  constexpr uint32_t kStage = 0x40060000, kHdr = 0x40060100, kCells = 0x40061000;
  REX_STORE_U32(kExeStageVar, kStage);
  REX_STORE_U32(kStage + 0x10, kHdr);
  REX_STORE_U32(kStage + 0x14, kCells);
  REX_STORE_U32(kHdr + 4, 60 << 16 | 50);
  for (uint32_t i = 0; i < 60 * 50; i++) REX_STORE_U8(kCells + i * 2, 1);
  for (int stage = 0; stage < 3; stage++) {
    load_module(1);
    spawn(A, 2);
    g_word = 0;
    think(A);
    float v;
    memcpy(&v, &g_word, 4);
    expect("his room words follow his room in every stage", v > 0 && v < 960, 1);
  }
#endif
  if (!fails) std::printf("restart_test: all %d checks passed\n", checks);
  return fails != 0;
}
