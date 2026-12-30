// What a walking copy's think costs (B-tools-copy-walkers-slow): the whole DLC engine (hodai_engine.cpp) over a fake guest
// memory whose heap is ONE large committed region, as the game's: a VirtualQuery there walks the region's pages, on a
// small one it looks cheap. Ten copies patrol a room with a wall at one end and a pit at the other. Built and run by
// cost_test.py. Counted, not timed, is what must stay away: a VirtualQuery in the thinks once a stage runs, and many reads.
#include <windows.h>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <thread>
#include <vector>
struct PPCReg { union { uint64_t u64; uint32_t u32; double f64; }; };
struct PPCContext { PPCReg r1, r3, r4, r5, r6, f1; uint32_t fpscr; };
#define REX_LOAD_U8(a) (base[uint32_t(a)])
#define REX_STORE_U8(a, v) (void)(base[uint32_t(a)] = uint8_t(v))
#define REX_LOAD_U32(a) _byteswap_ulong(*reinterpret_cast<uint32_t*>(base + uint32_t(a)))
#define REX_STORE_U32(a, v) (void)(*reinterpret_cast<uint32_t*>(base + uint32_t(a)) = _byteswap_ulong(uint32_t(v)))
static void guest_call(uint32_t fn, PPCContext& ctx, uint8_t* base);
#define REX_CALL_INDIRECT_FUNC(a) guest_call(uint32_t(a), ctx, base)
static double now_us() {
  static const double f = [] { LARGE_INTEGER q; QueryPerformanceFrequency(&q); return 1e6 / double(q.QuadPart); }();
  LARGE_INTEGER t;
  QueryPerformanceCounter(&t);
  return double(t.QuadPart) * f;
}
static std::atomic<long> g_vq{0}, g_cells{0};
static std::atomic<long long> g_vq_ns{0};
static SIZE_T counted_query(const void* p, MEMORY_BASIC_INFORMATION* m, SIZE_T n) {
  const double t = now_us();
  const SIZE_T r = VirtualQuery(p, m, n);
  g_vq_ns += (long long)((now_us() - t) * 1000);
  g_vq++;
  return r;
}
#define VirtualQuery counted_query
#include "hodai_engine.cpp"
#undef VirtualQuery
extern "C" void own_think(PPCContext& __restrict, uint8_t*) {}

static std::atomic<long> g_reads{0};
#ifdef COST_READS   // (an engine before the mend has no such reads)
static ReadOwn g_real_read;
static int __stdcall counted_read(void* p, const void* a, void* b, unsigned long long n, unsigned long long* got) {
  g_reads++;
  return g_real_read(p, a, b, n, got);
}
#endif
constexpr uint32_t kHeap = 0x40000000, kExe = 0x82000000, kExeBytes = 0xA00000, kStacks = 0x70000000;
constexpr uint32_t kStage = kHeap + 0x20000, kHdr = kHeap + 0x20100, kMap = kHeap + 0x1000000, kEnemies = kHeap + 0x100000;
constexpr int kW = 400, kH = 100, kFloorRow = 15, kWall = 5, kPit = 45, kCopies = 10;
static uint8_t* base;
static int solid_cell(int cx, int cy) {   // (the room: a floor, a wall to the left, a pit to the right)
  if (cx < 0 || cy < 0 || cx >= kW || cy >= kH) return 3;
  return cx <= kWall || (cy >= kFloorRow && cx != kPit && cx != kPit + 1) ? 3 : 0;
}
static bool solid(int32_t x, int32_t y) { return solid_cell(x >> 4, y >> 4) != 0; }
static void guest_call(uint32_t fn, PPCContext& ctx, uint8_t* base) {
  if (fn == kExeCell) {   // (sub_823C31D8's reads, from the guest's memory: a map wrongly taken as readable ends the test)
    g_cells++;
    const uint32_t st = ctx.r3.u32, l1 = REX_LOAD_U32(st + 20), l2 = REX_LOAD_U32(st + 24), hdr = REX_LOAD_U32(st + 16);
    const int cx = ctx.r4.u32 / 16, cy = ctx.r5.u32 / 16, w = int(REX_LOAD_U32(hdr + 4) >> 16);
    const uint32_t at = uint32_t(cy * w + cx), over = l2 ? REX_LOAD_U8(l2 + at) : 0;
    ctx.r3.u64 = over ? over : REX_LOAD_U8(l1 + at * 2 + 1);
    return;
  }
  const int32_t x = int32_t(ctx.r3.u32), y = int32_t(ctx.r4.u32);
  if (fn == kExeWallL || fn == kExeWallR) ctx.r3.u64 = solid(x, y);
  if (fn == kExeFloor) ctx.r3.u64 = uint32_t(solid(x, y) ? -((y & 15) + 1) : 0);
}
static void f32(uint32_t a, float v) {
  uint32_t u;
  memcpy(&u, &v, 4);
  REX_STORE_U32(a, u);
}
static void commit(uint32_t at, size_t n) {
  if (!VirtualAlloc(base + at, n, MEM_COMMIT, PAGE_READWRITE)) std::printf("no memory\n"), std::exit(2);
}
static void write_map() {
  for (int y = 0; y < kH; y++)
    for (int x = 0; x < kW; x++) {
      REX_STORE_U8(kMap + (y * kW + x) * 2, 1);
      REX_STORE_U8(kMap + (y * kW + x) * 2 + 1, solid_cell(x, y));
      REX_STORE_U8(kMap + 0x20000 + y * kW + x, 0);
    }
}
static uint32_t at(int i) { return kEnemies + uint32_t(i) * 0x8000; }
static void spawn(uint32_t obj, uint32_t handle, float x) {
  constexpr uint32_t kParts = 0x4800;
  memset(base + obj, 0, 0x5000);
  REX_STORE_U32(obj + 696, obj + kParts);
  REX_STORE_U32(obj + 700, obj + kParts + 2 * 132);
  for (int i = 0; i < 2; i++) REX_STORE_U32(obj + kParts + i * 132 + 48, 2);
  REX_STORE_U32(obj + 17404, handle);
  f32(obj + 164, x);
  f32(obj + 168, kFloorRow * 16);
  f32(obj + 156, 300);
  f32(obj + 160, 220);
  f32(obj + 488, 4);
  f32(obj + 492, 4);
  REX_STORE_U8(obj + 543, 1);
  REX_STORE_U8(obj + 544, 1);
  REX_STORE_U8(obj + 545, 1);
  REX_STORE_U8(obj + 553, 1);
}
static float g_lo = 1e9f, g_hi = -1e9f;
static void think(int i, int worker) {
  PPCContext c{};
  c.r1.u64 = kStacks + 0x8000 + worker * 0x10000;
  c.r3.u64 = at(i);
  c.f1.f64 = 1.0 / 60;
  HODAI_THINK(c, base);
}
static void moved(int i) {   // (the game moves the body)
  const float x = ld_f32(base, at(i) + 164) + ld_f32(base, at(i) + 172) / 60;
  f32(at(i) + 164, x);
  g_lo = x < g_lo ? x : g_lo;
  g_hi = x > g_hi ? x : g_hi;
}
static void frame() {
  for (int i = 0; i < kCopies; i++) think(i, 0), moved(i);
}

int main(int argc, char** argv) {   // the AI, the heap's size in MB, "time" to time it instead of the checks
  std::FILE* f = argc > 3 ? std::fopen(argv[1], "rb") : nullptr;
  if (!f) return 3;
  const size_t heap = size_t(std::atoi(argv[2])) << 20;
  const bool timing = !strcmp(argv[3], "time");
  base = static_cast<uint8_t*>(VirtualAlloc(nullptr, 0x100000000ull, MEM_RESERVE, PAGE_NOACCESS));
  commit(kHeap, heap);
  commit(kExe, kExeBytes);
  commit(kStacks, 0x100000);
  commit(HODAI_AI_AREA & 0xFFF00000u, 0x100000);
  for (size_t o = 0; o < heap; o += 0x1000) base[kHeap + o] = 1;   // (in use: its pages are there)
  for (size_t o = 0; o < kExeBytes; o += 0x1000) base[kExe + o] = 1;
  memcpy(base + HODAI_AI_AREA, "HAIM\2\0\0\0", 8);
  const uint32_t n = uint32_t(std::fread(base + HODAI_AI_AREA + 12, 1, 0x8000, f));
  std::fclose(f);
  REX_STORE_U32(HODAI_AI_AREA + 8, n);
  g_exe_queries = 2;   // (the map's queries, taken as known)
  REX_STORE_U32(kExeStageVar, kStage);
  REX_STORE_U32(kStage + 0x10, kHdr);
  REX_STORE_U32(kStage + 0x14, kMap);
  REX_STORE_U32(kStage + 0x18, kMap + 0x20000);
  REX_STORE_U32(kHdr + 4, kW << 16 | kH);
  write_map();
  for (int i = 0; i < kCopies; i++) spawn(at(i), uint32_t(2 + i), 200.0f + 40 * i);
  for (int k = 0; k < 60; k++) frame();   // (their start: once a stage)
  g_vq = 0, g_vq_ns = 0, g_cells = 0;

  if (timing) {
    constexpr int kFrames = 300;
    double t = now_us();
    for (int k = 0; k < kFrames; k++) frame();
    const double serial = (now_us() - t) / kFrames / 1000;
    const double each = double(g_vq) / (kFrames * kCopies), us = g_vq ? double(g_vq_ns) / 1000 / g_vq : 0;
    std::atomic<int> go{0}, done{0};   // four workers, as the game's: a frame's copies shared out
    std::vector<std::thread> workers;
    for (int w = 0; w < 4; w++)
      workers.emplace_back([&, w] {
        for (int r = 1; r <= kFrames; r++) {
          while (go.load() < r) YieldProcessor();
          for (int i = w; i < kCopies; i += 4) think(i, w);
          done++;
        }
      });
    t = now_us();
    for (int r = 1; r <= kFrames; r++) {
      done = 0;
      go = r;
      while (done.load() < 4) YieldProcessor();
    }
    const double four = (now_us() - t) / kFrames / 1000;
    for (auto& w : workers) w.join();
    const long shared = g_vq - long(each * kFrames * kCopies + 0.5);
    if (g_read.open) std::printf("(the workers left the remembered regions open: %d)\n", g_read.open);
    std::printf("heap %4d MB: %.1f VirtualQuery a think, %.1f us each; ten copies %.3f ms a frame one after the other, %.3f ms on four workers (%.1f a think)\n",
                int(heap >> 20), each, us, serial, four, double(shared) / (kFrames * kCopies));
    return 0;
  }
#ifdef COST_READS
  g_real_read = read_own();
  if (g_real_read) g_read_own = (long long)&counted_read;
#endif
  int fails = 0, checks = 0;
  const auto expect = [&](const char* what, bool ok) {
    checks++;
    if (!ok) std::printf("FAIL %s\n", what), fails++;
  };
  for (int k = 0; k < 3000; k++) frame();
  const double reads = double(g_reads) / (3000 * kCopies);
  std::printf("%ld VirtualQuery in %d thinks, %.1f reads a think, walked x %.0f to %.0f\n", g_vq.load(), 3000 * kCopies, reads, g_lo, g_hi);
  expect("few reads a think (never the whole map)", reads > 0 && reads < 30);
  expect("no VirtualQuery in a running stage's thinks", g_vq == 0);
  expect("the map's cells were asked", g_cells > 0);
  expect("they turn at the wall, near it", g_lo > (kWall + 1) * 16 && g_lo < (kWall + 1) * 16 + 24);
  expect("they turn at the pit, near it", g_hi < kPit * 16 && g_hi > kPit * 16 - 24);

  // a map whose memory was given back while the stage still names it: nothing of it is read, in the very next think
  for (uint32_t give : {kMap + 0x20000, kMap}) {
    VirtualFree(base + give, 0x20000, MEM_DECOMMIT);
    g_cells = 0;
    frame();
    expect("a map given back: its cells aren't asked", g_cells == 0);
    commit(give, 0x20000);
    write_map();
    frame();
    expect("a map there again: its cells are asked", g_cells > 0);
  }
  uint32_t old = REX_LOAD_U32(kExeStageVar);   // (a stage pointer to memory that is not there; none)
  for (uint32_t st : {0x90000000u, 0u}) {
    REX_STORE_U32(kExeStageVar, st);
    g_cells = 0;
    frame();
    expect("no stage to read: no cells asked", g_cells == 0);
  }
  REX_STORE_U32(kExeStageVar, old);
  expect("memory not there is not readable", !readable(base, 0x90000000u, 4) && !readable(base, 0, 4));
  expect("... nor what ends past the region", !readable(base, uint32_t(kHeap + heap - 2), 4) && readable(base, uint32_t(kHeap + heap - 4), 4));
  if (!fails) std::printf("cost_test: all %d checks passed\n", checks);
  return fails != 0;
}
