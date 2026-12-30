// OpenHoD: the behaviour engine's fact reads (behaviour/bh_model.cpp), offline. The fast route (guest base at hand) must
// answer exactly as the model over FastGuestMem does (UseModelForTest takes that route): every field and object, good,
// odd and unreadable addresses, values outside a field's limits, names turned off, broken entity tables.
//   test_bh_model.exe            the comparison
//   test_bh_model.exe --bench    also the time of both routes, in one process
#include <windows.h>

#include <chrono>
#include <cstdio>
#include <cstring>
#include <random>

#include "../api/model/model.h"
#include "../api/model/model_game.h"
#include "../behaviour/bh_model.h"
#include "../behaviour/proxy/hodproxy/gcfacts.h"
#include "../items/items_inv.h"

namespace model = hod::api::model;
namespace gc {
uint32_t fork_fact_get(uint8_t* b, F f, uint32_t obj, uint32_t extra);
float fork_fact_getf(uint8_t* b, F f, uint32_t obj, uint32_t extra);
uint32_t fork_entity_of(uint8_t* b, uint32_t handle);
}  // namespace gc

namespace {
uint8_t* g_base;
uint8_t* Base() { return g_base; }
model::FastGuestMem g_mem(&Base);
model::Model g_live(&g_mem), g_old(&g_mem);
int g_fail, g_pass;
#define CHECK(c, ...) \
  ((c) ? (void)g_pass++ : (void)(g_fail++ < 20 && (std::printf("FAIL line %d: ", __LINE__), std::printf(__VA_ARGS__), std::printf("\n"))))

void W32(uint32_t a, uint32_t v) {
  v = _byteswap_ulong(v);
  std::memcpy(g_base + a, &v, 4);
}
struct OldRoute {
  OldRoute() { hod::behaviour::UseModelForTest(&g_old); }
  ~OldRoute() { hod::behaviour::UseModelForTest(nullptr); }
};
}  // namespace

// the live model of the running game (model_game.cpp) and the extension items' store are not in this test
namespace hod::api::model {
const Model& LiveFast() { return g_live; }
}
namespace hod::items::inv {
uint8_t Get(uint32_t, uint32_t id) { return static_cast<uint8_t>(id * 7); }
}

constexpr uint32_t kHeap = 0x40000000, kHeapBytes = 0x100000, kMgr = kHeap + 0x100, kTable = kHeap + 0x1000;

static void CompareFields(std::mt19937& rng, int rounds) {
  for (int r = 0; r < rounds; r++) {
    for (int k = 0; k < gc::kFieldFactCount; k++) {
      const auto f = static_cast<gc::F>(k);
      uint32_t obj = kHeap + rng() % kHeapBytes, extra = 0;
      switch (rng() % 16) {
        case 0: obj = 0; break;
        case 1: obj = rng(); break;                                     // (mostly memory that is not there)
        case 2: obj = kHeap + kHeapBytes - rng() % 0x1000; break;       // (over the end)
        case 3: obj = 0x7EFFFF00u + rng() % 0x200; break;               // (into the register windows)
        case 4: obj = 0xFFFFFF00u + rng() % 0x100; break;               // (past 4 GB)
        case 5: extra = rng() % 64; break;
        case 6: extra = rng() % 5000; break;
        default: obj &= ~3u;
      }
      const uint32_t u = gc::fork_fact_get(g_base, f, obj, extra);
      const float x = gc::fork_fact_getf(g_base, f, obj, extra);
      uint32_t u2;
      float x2;
      {
        OldRoute old;
        u2 = gc::fork_fact_get(g_base, f, obj, extra);
        x2 = gc::fork_fact_getf(g_base, f, obj, extra);
      }
      CHECK(u == u2, "field %d obj %08X extra %u: %08X, before %08X", k, obj, extra, u, u2);
      CHECK(!std::memcmp(&x, &x2, 4), "field %d obj %08X extra %u: %g, before %g", k, obj, extra, x, x2);
    }
  }
}

static int CompareEntities(std::mt19937& rng, int n) {
  int found = 0;
  for (int i = 0; i < n; i++) {
    const uint32_t slot = rng() % 1100, h = (rng() % 4 ? 0x00010000u : rng() << 16) | slot;
    const uint32_t a = gc::fork_entity_of(g_base, h);
    OldRoute old;
    const uint32_t b = gc::fork_entity_of(g_base, h);
    CHECK(a == b, "handle %08X: %08X, before %08X", h, a, b);
    found += a != 0;
  }
  return found;
}

int main(int argc, char** argv) {
  g_base = static_cast<uint8_t*>(VirtualAlloc(nullptr, 0x100000000ull, MEM_RESERVE, PAGE_READWRITE));
  const uint32_t slot = model::Info(model::Global::entity_manager).addr;
  if (!g_base || !VirtualAlloc(g_base + kHeap, kHeapBytes, MEM_COMMIT, PAGE_READWRITE) ||
      !VirtualAlloc(g_base + (slot & ~0xFFFu), 0x1000, MEM_COMMIT, PAGE_READWRITE))
    return std::printf("no memory for the guest image\n"), 1;
  std::mt19937 rng(20261222);
  // words of every sort: small numbers, floats, guest pointers, noise
  for (uint32_t a = kHeap; a < kHeap + kHeapBytes; a += 4) {
    const float x = static_cast<float>(static_cast<int>(rng() % 200000) - 100000) / 16;
    uint32_t v = rng();
    switch (rng() % 5) {
      case 0: v %= 300; break;
      case 1: std::memcpy(&v, &x, 4); break;
      case 2: v = kHeap + v % kHeapBytes; break;
      case 3: v = 0; break;
    }
    W32(a, v);
  }
  CompareFields(rng, 400);

  const auto table = [&](uint32_t entries) {
    W32(slot, kMgr), W32(kMgr + 0xAC, kTable), W32(kMgr + 0xB0, kTable + 16 * entries);
    for (uint32_t i = 0; i < 1100; i++) W32(kTable + 16 * i, i % 7 ? 0x00010000u | i : 0), W32(kTable + 16 * i + 4, kHeap + 0x8000 + i * 0x40);
  };
  table(1000);
  CHECK(CompareEntities(rng, 20000) > 5000, "hardly any handle was found");
  CHECK(gc::fork_entity_of(g_base, 0) == 0, "handle 0");
  for (uint32_t bad : {0u, 1u, 0xFFFFu, 0xFFFF0000u, 0xFFFFFFFFu, 0x50000000u, 0x7F000000u}) {
    table(1000), W32(slot, bad), CompareEntities(rng, 300);
    table(1000), W32(kMgr + 0xAC, bad), CompareEntities(rng, 300);
    table(1000), W32(kMgr + 0xB0, bad), CompareEntities(rng, 300);
    table(1000), W32(kTable + 16 * 5 + 4, bad), CompareEntities(rng, 3000);
  }
  table(1000), W32(kMgr + 0xB0, kTable + 16 * 1000 + 8), CompareEntities(rng, 300);   // (no whole entry)
  table(0), CompareEntities(rng, 300);
  table(1000);

  // names the boot check turned off: both routes read nothing through them
  model::Model::Env env;
  env.build = "tu2";
  env.function_exists = [](uint32_t fn) { return fn % 3 != 0; };
  g_live.Check(env);
  const int on = g_live.FieldsOn();
  g_old = g_live;
  CHECK(on > 0 && on < model::kFieldCount, "the check turned off %d fields", model::kFieldCount - on);
  CompareFields(rng, 100);
  CompareEntities(rng, 1000);
  g_live.Reset(), g_old.Reset();
  std::printf("test_bh_model: %d checks passed, %d failed\n", g_pass, g_fail);

  if (argc > 1 && !std::strcmp(argv[1], "--bench")) {
    // what one registered collision shape asks (features.h behaviour_target_shape): two handles, four facts
    const auto shapes = [](int n) {
      uint32_t sum = 0;
      for (int i = 0; i < n; i++) {
        const uint32_t h = 0x00010000u | (i % 999 / 7 * 7 + 1), o = gc::fork_entity_of(g_base, h);
        sum += o + gc::fork_entity_of(g_base, h);
        for (int k = 0; k < 3; k++) sum += gc::fork_fact_get(g_base, gc::F::entity_kind, o, 0);
        sum += static_cast<uint32_t>(gc::fork_fact_getf(g_base, gc::F::enemy_x, o, 0));
      }
      return sum;
    };
    using Clock = std::chrono::steady_clock;
    double best[2] = {1e9, 1e9};
    uint32_t sums[2] = {};
    for (int r = 0; r < 40; r++)
      for (int old = 0; old < 2; old++) {
        if (old) hod::behaviour::UseModelForTest(&g_old);
        const auto t = Clock::now();
        sums[old] = shapes(34000);
        best[old] = (std::min)(best[old], std::chrono::duration<double, std::milli>(Clock::now() - t).count());
        hod::behaviour::UseModelForTest(nullptr);
      }
    std::printf("bench: 34000 shapes: before %.2f ms, now %.2f ms (%s)\n", best[1], best[0], sums[0] == sums[1] ? "same" : "DIFFERENT");
  }
  return g_fail ? 1 : 0;
}
