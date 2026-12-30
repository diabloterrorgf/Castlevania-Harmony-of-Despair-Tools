// openhod: the stage's cells a row at a time and the object table a block at a time (T-recomp-fork-cell-reads-by-row).
// features.h behaviour_game_cell_row with bh_cellrow.h's CellReader must answer as behaviour_game_cell does for each
// cell by itself: random stages, off the map on every side, no grid, no overlay, no stage, pages that are not there,
// the guest's address limits. behaviour_game_actors must list what the loop it replaces listed. The functions are the
// shipped ones, cut out of features.h (extract_fn.py), over the shipped hubcore.h.
//   test_cell_rows            the comparison
//   test_cell_rows --bench    also a phone's view both ways (off Windows: where each read asks the system)
#include <windows.h>   // (off Windows: platform/compat)
#if !defined(_WIN32)
#include <sys/mman.h>
#endif

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <random>
#include <vector>

#include "../behaviour/proxy/hodproxy/behaviour/bh_cellrow.h"
// what hubcore.h's hooks need and this test never runs
namespace hub {
struct Next {
  void operator()(void*, uint8_t*) const {}
};
}  // namespace hub
static void logf(const char*, ...) {}
static uint64_t& reg(void* c, int n) { return static_cast<uint64_t*>(c)[n]; }
#include "../behaviour/proxy/hodproxy/hubcore.h"

namespace bh {
enum SolidOp { SOLID_READ, SOLID_FILL, SOLID_CLEAR, SOLID_HELD, SOLID_ROOM };
enum Kind { K_NONE, K_PLAYER, K_ENEMY, K_ACTOR, K_SHOT };
}  // namespace bh
// the game's facts: a slot or a field is a word at a made-up place (gcfacts.h has the real ones)
constexpr uint32_t kSlots = 0x40000000, kWorld = 0x40000100, kHdr = 0x40000200, kEm = 0x40000300, kObjects = 0x40010000,
                   kGrid = 0x41000000, kLay = 0x42000000, kTable = 0x43000000;
static int g_stage = 1;
namespace gc {
enum class G { stage_world, entity_manager };
enum class F { stage_world_map, stage_world_cells, stage_world_overlay, map_header_width, map_header_height, entity_manager_table_begin, entity_manager_table_end };
static uint32_t rd(uint8_t* b, uint32_t a) { return hubcore::rd(b, a); }
static uint32_t global(uint8_t* b, G g) { return rd(b, kSlots + 4 * static_cast<uint32_t>(g)); }
static uint32_t get(uint8_t* b, F f, uint32_t obj) {
  static constexpr uint32_t kAt[] = {16, 20, 24, 0, 4, 0xAC, 0xB0};
  return rd(b, obj + kAt[static_cast<int>(f)]);
}
}  // namespace gc
static bool behaviour_game_stage_name(uint8_t*, char*, size_t) { return g_stage != 0; }
static bh::Kind behaviour_kind(uint8_t* b, uint32_t obj) {
  const uint32_t f = gc::rd(b, obj + 8);
  return f & 2 ? bh::K_PLAYER : f & 4 ? bh::K_ENEMY : f & 0x38 ? bh::K_SHOT : f & 1 ? bh::K_ACTOR : bh::K_NONE;
}
#include "test_cell_rows_cut.inc"

// the loop before (features.h up to e52c298a)
static int OldActors(uint8_t* b, int kind, uint32_t* out, int max, uint32_t* walked) {
  *walked = 0;
  if (!g_stage) return -1;
  uint32_t m = gc::global(b, gc::G::entity_manager);
  if (!m || !hubcore::block_ok(b, m, 0xB4)) return 0;
  uint32_t table = gc::get(b, gc::F::entity_manager_table_begin, m), end = gc::get(b, gc::F::entity_manager_table_end, m);
  if (!table || end < table || end - table > 65536 * 16 || end - table < 16) return 0;
  uint32_t n = (end - table) / 16, i = 0;
  int got = 0;
  for (; i < n && got < max; i++) {
    uint32_t e = table + i * 16;
    if (!(i & 255) && !hubcore::block_ok(b, e, (n - i) * 16 < 4096 ? (n - i) * 16 : 4096)) break;
    uint32_t h = gc::rd(b, e), o = gc::rd(b, e + 4);
    if (!h || h == 0xFFFFFFFFu || (h & 0xFFFF) != i || !o || !hubcore::block_ok(b, o, 12) || gc::rd(b, o + 4) != h) continue;
    if ((int)behaviour_kind(b, o) == kind) out[got++] = o;
  }
  *walked = i;
  return got;
}

static int g_pass, g_fail;
#define CHECK(c, ...) \
  ((c) ? (void)g_pass++ : (void)(g_fail++ < 20 && (std::printf("FAIL line %d: ", __LINE__), std::printf(__VA_ARGS__), std::printf("\n"))))
static uint8_t* g_base;
static bool Commit(uint32_t a, uint32_t n) {
#if defined(_WIN32)
  return VirtualAlloc(g_base + a, n, MEM_COMMIT, PAGE_READWRITE) != nullptr;
#else
  return mprotect(g_base + a, n, PROT_READ | PROT_WRITE) == 0;
#endif
}
static void Hide(uint32_t a, bool hide) {   // (a page)
#if defined(_WIN32)
  DWORD old;
  VirtualProtect(g_base + a, 0x1000, hide ? PAGE_NOACCESS : PAGE_READWRITE, &old);
#else
  mprotect(g_base + a, 0x1000, hide ? PROT_NONE : PROT_READ | PROT_WRITE);
#endif
}
static void W32(uint32_t a, uint32_t v) {
  v = __builtin_bswap32(v);
  std::memcpy(g_base + a, &v, 4);
}
static void Stage(uint32_t w, uint32_t h, uint32_t grid = kGrid, uint32_t lay = kLay) {
  W32(kSlots, kWorld), W32(kWorld + 16, kHdr), W32(kWorld + 20, grid), W32(kWorld + 24, lay), W32(kHdr, w), W32(kHdr + 4, h);
}
static int Alone(int op, int32_t x, int32_t y) {
  uint32_t stamp = 0;
  return behaviour_game_cell(g_base, op, x, y, &stamp);
}
static void CompareRow(const char* what, int op, int32_t x, int32_t y, int32_t n) {
  std::vector<uint8_t> out(static_cast<size_t>(n) + 2, 0xEE);
  const int r = behaviour_game_cell_row(g_base, op, x, y, n, out.data() + 1);
  CHECK(out[0] == 0xEE && out[static_cast<size_t>(n) + 1] == 0xEE, "%s: written outside", what);
  int bad = 0;
  for (int32_t i = 0; i < n; i++) {
    const int one = Alone(op, x + i, y);
    bad += r < 0 ? one >= 0 || out[static_cast<size_t>(i) + 1] != 0xEE : one != out[static_cast<size_t>(i) + 1];
  }
  CHECK(!bad, "%s: op %d from (%d, %d), %d cells: %d differ", what, op, x, y, n, bad);
}
static void Compare(const char* what, std::mt19937& rng, int32_t w, int32_t h, int rounds) {
  const auto in = [&rng](int32_t lo, int32_t hi) { return lo + static_cast<int32_t>(rng() % static_cast<uint32_t>(hi - lo + 1)); };
  for (int r = 0; r < rounds; r++) {
    const int op = r & 1 ? bh::SOLID_ROOM : bh::SOLID_READ;
    CompareRow(what, op, in(-300, w + 40), in(-2, h + 1), in(1, 600));
    // the reader: a walk that turns, as a ray's and a room's
    bh::CellReader read(&behaviour_game_cell, &behaviour_game_cell_row, g_base, op, 1 << in(0, 8));
    int32_t x = in(-20, w + 20), y = in(-5, h + 5);
    int bad = 0;
    for (int k = 0; k < 200; k++) {
      bad += read(x, y) != Alone(op, x, y);
      if (rng() % 3) x += in(-1, 1);
      else if (rng() % 4) y += in(-1, 1);
      else x += in(-70, 70);
    }
    CHECK(!bad, "%s: the reader, op %d, step %d: %d of 200 differ", what, op, read.step, bad);
  }
}
static int CompareActors(const char* what) {
  int most = 0;
  for (int kind = 0; kind <= 5; kind++)
    for (int max : {1, 7, 96, 5000}) {
      std::vector<uint32_t> a(5000, 0), c(5000, 0);
      uint32_t wa = 9, wc = 9;
      const int na = behaviour_game_actors(g_base, kind, a.data(), max, &wa), nc = OldActors(g_base, kind, c.data(), max, &wc);
      CHECK(na == nc && wa == wc && a == c, "%s: kind %d, at most %d: %d of %u rows, before %d of %u", what, kind, max, na, wa, nc, wc);
      if (na > most) most = na;
    }
  return most;
}

int main(int argc, char** argv) {
#if defined(_WIN32)
  g_base = static_cast<uint8_t*>(VirtualAlloc(nullptr, 0x100000000ull, MEM_RESERVE, PAGE_READWRITE));
#else
  void* at = mmap(nullptr, 0x100000000ull, PROT_NONE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE, -1, 0);
  g_base = at == MAP_FAILED ? nullptr : static_cast<uint8_t*>(at);
#endif
  if (!g_base || !Commit(kSlots, 0x200000) || !Commit(kGrid, 0x40000) || !Commit(kLay, 0x20000) || !Commit(kTable, 0x20000) || !Commit(0xFFFF0000u, 0x10000))
    return std::printf("no memory for the guest image\n"), 1;
  std::mt19937 rng(20261229);
  for (uint32_t i = 0; i < 0x40000; i++) g_base[kGrid + i] = static_cast<uint8_t>(rng());
  for (uint32_t i = 0; i < 0x20000; i++) g_base[kLay + i] = static_cast<uint8_t>(rng() % 4 ? 0 : rng());

  Stage(400, 100), Compare("a stage", rng, 400, 100, 600);
  Stage(7, 3), Compare("a small stage", rng, 7, 3, 200);
  Stage(400, 100, 0), Compare("no grid", rng, 400, 100, 60);
  Stage(400, 100, kGrid, 0), Compare("no overlay", rng, 400, 100, 60);
  Stage(400, 100, kGrid + 1), Compare("a grid at an odd place", rng, 400, 100, 60);
  Stage(0, 0), Compare("an empty map", rng, 40, 10, 40);
  Stage(400, 0x80000001u), Compare("a height past the numbers", rng, 400, 100, 40);
  Stage(400, 100, 0x50000000), Compare("a grid that is not there", rng, 400, 100, 40);
  Stage(400, 100, kGrid, 0x7EFFFF80u), Compare("an overlay into the register windows", rng, 400, 100, 40);
  Stage(400, 100, 0xFFFFF000u), Compare("a grid over the end", rng, 400, 100, 60);
  Stage(400, 100), W32(kWorld + 16, 0), Compare("no header", rng, 400, 100, 40);
  Stage(400, 100), W32(kSlots, 0), Compare("no stage", rng, 400, 100, 40);
  Stage(400, 100);
  Hide(kGrid + 0x3000, true), Hide(kLay + 0x2000, true);
  Compare("a page of it not there", rng, 400, 100, 400);
  Hide(kGrid + 0x3000, false), Hide(kLay + 0x2000, false);
  Stage(400, 100);
  {   // (a host without the row read: each cell by itself)
    bh::CellReader read(&behaviour_game_cell, nullptr, g_base, bh::SOLID_READ, 32);
    int bad = 0;
    for (int32_t x = -5; x < 405; x++) bad += read(x, 50) != Alone(bh::SOLID_READ, x, 50);
    CHECK(!bad, "without the row read: %d differ", bad);
  }

  const auto table = [&](uint32_t rows) {
    W32(kSlots + 4, kEm), W32(kEm + 0xAC, kTable), W32(kEm + 0xB0, kTable + 16 * rows);
    for (uint32_t i = 0; i < rows; i++) {
      const uint32_t h = rng() % 5 ? 0x00030000u | i : rng() % 2 ? 0 : rng(), o = kObjects + i * 0x40;
      W32(kTable + 16 * i, rng() % 3 ? h : 0), W32(kTable + 16 * i + 4, rng() % 9 ? o : rng());
      W32(o + 4, rng() % 9 ? h : rng()), W32(o + 8, 1u << (rng() % 7));
    }
  };
  for (uint32_t rows : {4096u, 1000u, 65u, 64u, 63u, 1u}) {
    table(rows);
    const int most = CompareActors("the object table");
    CHECK(rows < 4096 || most > 100, "hardly any object was found (%d)", most);
  }
  table(4096);
  for (uint32_t page : {0x0000u, 0x5000u}) Hide(kTable + page, true), CompareActors("a page of the table not there"), Hide(kTable + page, false);
  W32(kEm + 0xB0, kTable + 16 * 300 + 8), CompareActors("half a row at the end");
  W32(kEm + 0xB0, kTable), CompareActors("an empty table");
  table(4096), Hide(kObjects + 0x3000, true), CompareActors("objects that are not there"), Hide(kObjects + 0x3000, false);
  g_stage = 0, CompareActors("no stage"), g_stage = 1;
  std::printf("test_cell_rows: %d checks passed, %d failed\n", g_pass, g_fail);

  if (argc > 1 && !std::strcmp(argv[1], "--bench")) {   // a phone's view: 101 x 46 cells, codes and rooms; the enemies
    using Clock = std::chrono::steady_clock;
    double best[4] = {1e9, 1e9, 1e9, 1e9};
    int sum = 0;
    for (int r = 0; r < 20; r++)
      for (int way = 0; way < 4; way++) {
        const auto t = Clock::now();
        if (way < 2) {
          for (int op : {static_cast<int>(bh::SOLID_READ), static_cast<int>(bh::SOLID_ROOM)}) {
            bh::CellReader read(&behaviour_game_cell, way ? &behaviour_game_cell_row : nullptr, g_base, op, bh::CellReader::kMost);
            for (int32_t y = 20; y < 66; y++)
              for (int32_t x = 90; x < 191; x++) sum += read(x, y);
          }
        } else {
          uint32_t out[64], walked;
          sum += way == 3 ? behaviour_game_actors(g_base, bh::K_ENEMY, out, 64, &walked) : OldActors(g_base, bh::K_ENEMY, out, 64, &walked);
        }
        best[way] = (std::min)(best[way], std::chrono::duration<double, std::milli>(Clock::now() - t).count());
      }
    std::printf("bench: a view's cells and rooms: before %.3f ms, now %.3f ms; the enemies: before %.3f ms, now %.3f ms (%d)\n", best[0], best[1], best[2], best[3], sum & 1);
  }
  return g_fail ? 1 : 0;
}
