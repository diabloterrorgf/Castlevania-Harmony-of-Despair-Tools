// bh_gamefacts.h: base-game addresses and small game helpers the engine shares with the ports (audit A1, 2026-12-01:
// moved here unchanged from shieldrod.h): the short-lived collider (heap, method table, alloc/init/submit), the stage
// manager and its size, the player list, the guard shape, sound and bank functions, the audio queue, the probes.
// Base-game facts only (HarmonyRecomp v0.6.0; the hub rows' fingerprints pin the functions).
#pragma once

#include "../gamecore.h"

namespace gc {

using hubcore::rd16;

constexpr uint32_t kColliderHeap = 0x828F57A4,
                   kAudioQueue = 0x82930B10, kColliderVtable = 0x821EA0F0, kGuardShapeVtable = 0x821E10C0,
                   kGuardShapeCaller = 0x8244B5B4;
constexpr uint32_t kColliderBytes = 832, kColliderTable = 512;   // (the game's short-lived collider: size, method table)
constexpr uint32_t kFnSoundAt = 0x82239218, kFnBankQueue = 0x82590680, kFnBankKick = 0x82590878,
                   kFnColliderAlloc = 0x825FC4B0, kFnColliderInit = 0x82481D60, kFnColliderSubmit = 0x82484180,
                   kFnFloorPush = 0x823C2D80, kFnWallLeft = 0x823C2468, kFnWallRight = 0x823C2720,
                   kFnIntTotal = 0x824526D0, kFnSpawnEvent = 0x8244CA98, kFnResolve = 0x823C4E00, kFnGame = 0x82223348,
                   kFnHearts = 0x8244E3C8, kFnSlotFree = 0x825F4170;

static uint32_t call1(void* ctx, uint8_t* b, uint32_t fn, uint32_t a) {
  uint64_t args[1] = {a}, r3 = 0;
  return hub::call(ctx, b, fn, args, 1, &r3) ? (uint32_t)r3 : 0;
}
static bool stage_size(uint8_t* b, float* w, float* h) {
  uint32_t m = global(b, G::stage_world), map = m >= 0x10000 ? get(b, F::stage_world_map, m) : 0;
  if (map < 0x10000) return false;
  *w = get(b, F::map_header_width, map) * 16.0f, *h = get(b, F::map_header_height, map) * 16.0f;
  return true;
}
static bool in_stage(uint8_t* b, float x, float y) {
  float w, h;
  return stage_size(b, &w, &h) && x >= 0 && y >= 0 && x < w && y < h;
}
// (the game's short-lived collider, as Nathan's summons: submitted to the attack lists)
static void submit_area(void* ctx, uint8_t* b, uint32_t hit) {
  uint64_t args[2] = {hit, hit + 0x1A0};
  hub::call(ctx, b, kFnColliderSubmit, args, 2);
  if (rd(b, hit + 0xAC) != 0xFFFFFFFFu) wr(b, hit + 0x18C, 1);
}
// A collision shape's bounds as 823C4C40 receives it (familiars.h hurt_bounds, moved here 2026-12-01 for Familiars G3):
// +4 the kind; 1 a rect (two corners +8..+20), 2 a circle (radius +8, centre +16/+20), 3 a quad (four world vertices
// +8..+36). out = x0, y0, x1, y1, centre x, centre y. 0: not a shape this reads (or a value not finite)
static int shape_bounds(uint8_t* b, uint32_t shape, float out[6]) {
  if (!hubcore::guest_object(shape) || !hubcore::block_ok(b, shape, 40)) return 0;
  int kind = (int)rd(b, shape + 4);
  float x0 = 0, y0 = 0, x1 = 0, y1 = 0, cx = 0, cy = 0;
  if (kind == 1) {
    float ax = rdf(b, shape + 8), ay = rdf(b, shape + 12), bx = rdf(b, shape + 16), by = rdf(b, shape + 20);
    x0 = (std::min)(ax, bx), x1 = (std::max)(ax, bx), y0 = (std::min)(ay, by), y1 = (std::max)(ay, by);
    cx = (ax + bx) * .5f, cy = (ay + by) * .5f;
  } else if (kind == 2) {
    float r = rdf(b, shape + 8);
    cx = rdf(b, shape + 16), cy = rdf(b, shape + 20);
    if (!(r > 0)) return 0;
    x0 = cx - r, x1 = cx + r, y0 = cy - r, y1 = cy + r;
  } else if (kind == 3) {
    for (uint32_t i = 0; i < 4; i++) {
      float x = rdf(b, shape + 8 + 8 * i), y = rdf(b, shape + 12 + 8 * i);
      if (!std::isfinite(x) || !std::isfinite(y)) return 0;
      x0 = i ? (std::min)(x0, x) : x, y0 = i ? (std::min)(y0, y) : y;
      x1 = i ? (std::max)(x1, x) : x, y1 = i ? (std::max)(y1, y) : y;
      cx += x * .25f, cy += y * .25f;
    }
  } else {
    return 0;
  }
  float v[6] = {x0, y0, x1, y1, cx, cy};
  for (int i = 0; i < 6; i++)
    if (!std::isfinite(v[i])) return 0;
  if (!std::isfinite(x1 - x0) || !std::isfinite(y1 - y0)) return 0;
  for (int i = 0; i < 6; i++) out[i] = v[i];
  return kind;
}
// The game object (82223348's function-static: 82933588, constructed once its guard word's bit 0 is set) without a
// call; 0 before that. save(b): the save model in it (game + 0x1018; gcfacts.h's save_* rows: the inventory one byte an
// item id below 0x208B, copies << 4: 82224B48), 0 before the game object is built
static uint32_t game_object(uint8_t* b) {
  uint32_t g = global(b, G::game_data);
  return g && (get(b, F::game_guard, g) & 1) ? g : 0;
}
static uint32_t save(uint8_t* b) { return game_object(b) ? global(b, G::save) : 0; }

}  // namespace gc
