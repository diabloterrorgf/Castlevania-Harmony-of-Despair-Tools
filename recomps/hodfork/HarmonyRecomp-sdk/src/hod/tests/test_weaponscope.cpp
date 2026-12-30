// The attack speed and weapon clip a script mod gives a player hold for that player's weapon only, also when two players'
// weapons are updated on two workers at once (features.h behaviour_weapon_scope, _rate, _clip_query: cut from there by
// cut_weapon_scope.py). Their old one scope for all threads was put back wrong when two crossed: the first player's speed stayed
// on the worker for every sprite it drew from then on.
#include <windows.h>

#include <atomic>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <functional>
#include <thread>

static int g_fail = 0;
#define EXPECT(c, ...) \
  do { if (!(c)) { std::printf("FAIL line %d: ", __LINE__); std::printf(__VA_ARGS__); std::printf("\n"); g_fail++; } } while (0)

struct Ctx { uint64_t r[8]; };
static uint64_t& reg(void* c, int i) { return static_cast<Ctx*>(c)->r[i]; }
namespace hub { using Next = std::function<void(void*, uint8_t*)>; }
namespace hubcore { static bool block_ok(uint8_t*, uint32_t a, uint32_t) { return a != 0; } }
namespace gc {
static uint32_t rd(uint8_t* b, uint32_t a) { return *reinterpret_cast<uint32_t*>(b + a); }
static float rdf(uint8_t* b, uint32_t a) { return *reinterpret_cast<float*>(b + a); }
static void wrf(uint8_t* b, uint32_t a, float v) { *reinterpret_cast<float*>(b + a) = v; }
static uint32_t entity_of(uint8_t*, uint32_t h) { return h; }
static uint32_t player_of(uint8_t*, uint32_t o) { return o; }
}  // namespace gc
#include "../behaviour/proxy/hodproxy/behaviour/bh_thread.h"
namespace bh {
static uint32_t move_bits(float f) { uint32_t u; std::memcpy(&u, &f, 4); return u; }
static int32_t wclip_for(uint32_t owner, uint32_t) { return owner == 0x300 ? 7 : -1; }
}  // namespace bh
static double behaviour_attack_k(uint32_t owner) { return owner == 0x300 ? 3 : 2; }
#include "weapon_scope.inc"

// Two players' weapon components at 0x100 and 0x180, weapons 0x200 / 0x240 (kind 1), owners 0x300 / 0x340; a sprite at 0x400+
static uint8_t g_mem[0x1000];
static void Put(uint32_t a, uint32_t v) { std::memcpy(g_mem + a, &v, 4); }

static float Rate(uint32_t sprite, uint64_t* anim) {   // the rate and animation the game's advance sees for a sprite
  gc::wrf(g_mem, sprite + 32, 1.0f);
  Ctx c{{0, 0, 0, sprite, *anim}};
  float seen = 0;
  behaviour_weapon_rate([&](void* x, uint8_t* b) { seen = gc::rdf(b, sprite + 32), *anim = reg(x, 4); }, &c, g_mem);
  return seen;
}

int main() {
  bh::thread_init();
  Put(0x100 + 72, 0x200), Put(0x200 + 0x2C, 0x300), Put(0x200 + 0x8C, 1);
  Put(0x180 + 72, 0x240), Put(0x240 + 0x2C, 0x340), Put(0x240 + 0x8C, 1);
  std::atomic<int> step{0};
  const auto wait = [&](int n) { while (step.load() < n) std::this_thread::yield(); };
  float a_in = 0, b_in = 0, a_after = 0, b_after = 0;
  uint64_t a_anim = 0, b_anim = 0, a_later = 0, b_later = 0;
  // A opens, B opens, A closes, B closes
  std::thread a([&] {
    Ctx c{{0, 0, 0, 0x100}};
    behaviour_weapon_scope([&](void*, uint8_t*) { step = 1, wait(2), a_in = Rate(0x400, &a_anim); }, &c, g_mem);
    step = 3, wait(4);
    a_after = Rate(0x440, &a_later);
  });
  std::thread b([&] {
    wait(1);
    Ctx c{{0, 0, 0, 0x180}};
    behaviour_weapon_scope([&](void*, uint8_t*) { b_in = Rate(0x480, &b_anim), step = 2, wait(3); }, &c, g_mem);
    b_after = Rate(0x4C0, &b_later);
    step = 4;
  });
  a.join(), b.join();
  EXPECT(a_in == 3 && a_anim == 7, "A's own weapon: rate %g (3), clip %llu (7)", a_in, a_anim);
  EXPECT(b_in == 2 && b_anim == 0, "B's own weapon: rate %g (2), clip %llu (its own, 0)", b_in, b_anim);
  EXPECT(a_after == 1 && a_later == 0, "another sprite on A's worker afterwards: rate %g (1), clip %llu (0)", a_after, a_later);
  EXPECT(b_after == 1 && b_later == 0, "another sprite on B's worker afterwards: rate %g (1), clip %llu (0)", b_after, b_later);
  if (g_fail) return std::printf("weapon scope: %d FAILED\n", g_fail), 1;
  std::printf("weapon scope: all passed\n");
  return 0;
}
