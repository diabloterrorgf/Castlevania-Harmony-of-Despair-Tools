// colview.h: the debug view's game side (HITBOX_OVERLAY_DESIGN.md §2; the Lua calls are behaviour/bh_debugview.h).
// Included by features.h inside its behaviour block, after behaviour_target_shape (it uses reg / lr_of / gc / hubcore).
// Generic: it copies what the game's collision requests are, for any mod or tool that asks (hod.collision_boxes); it
// knows nothing of what a script draws. Two hook rows inside the collision lock (hubcore's, order 90), both at order
// 96, installed only when a mod's Lua names collision_boxes or its WASM imports it (bh::g_wants_colview):
//   823C4C40 (r3 shape, r4 flags, r5 the list byte, r6 source, r7 owner): a registration, after the game's own (a
//     refused one, r3 -1 on return, is left out).
//   823C5098 (r5 the querying request: +4 flags, +8 the byte, +12 the shape, +16 source, +20 owner): a query, before
//     the game's walk (the attacker's shape as it asks).
// Each copies the shape's geometry (no game call: gc::shape_bounds and the shape's own words) into bh_colview.h's table,
// and only while a script asked within the last 0.5 s (bhcv::armed): otherwise one atomic load per call.
#pragma once

// The request owner's side: 1 player, 2 enemy, 0 other (the owner's game object +8: 0x2 a player, 0x4 an enemy; the
// source's when the owner handle is 0)
static uint8_t colview_owner(uint8_t* b, uint32_t owner, uint32_t source) {
  uint32_t o = gc::entity_of(b, owner ? owner : source);
  if (!o) return 0;
  uint32_t f = gc::rd(b, o + 8);
  return (f & 2) ? 1 : (f & 4) ? 2 : 0;
}
// (hod.hurtbox's touch boxes) the source's hit class and the attacker behind it: a mod's strike collider (source the
// strike's handle, its object our collider) names its owner player (+0x194, checked against its handle +0xA4); else the
// owner's object when that is a player or an enemy, else the source's [unchecked: a player's main weapon record is
// registered with the player as owner (r7); a remote player's attacks are registered on this machine too]
static void colview_attacker(uint8_t* b, uint32_t source, uint32_t owner, bhcv::Rec* r) {
  uint32_t so = source ? gc::entity_of(b, source) : 0;
  if (so && behaviour_strike_ours(b, so)) {
    uint32_t p = gc::entity_of(b, gc::rd(b, so + 0xA4));
    r->cls = bhcv::kClsStrike;
    if (p && p == gc::rd(b, so + 0x194) && gc::is_player(b, p)) r->who = p, r->who_kind = 1;
    return;
  }
  r->cls = (uint8_t)behaviour_hit_class(b, source);
  uint32_t oo = owner ? gc::entity_of(b, owner) : 0;
  uint32_t w = oo && (gc::rd(b, oo + 8) & 6) ? oo : so;
  uint32_t f = w ? gc::rd(b, w + 8) : 0;
  if (f & 2) r->who = w, r->who_kind = 1;
  else if (f & 4) r->who = w, r->who_kind = 2;
}
static void colview_take(uint8_t* b, uint32_t shape, uint32_t flags, uint8_t list, uint32_t source, uint32_t owner,
                         bool query) {
  float bd[6];
  int kind = gc::shape_bounds(b, shape, bd);
  if (!kind) return;
  bhcv::Rec r = {};
  r.kind = (uint8_t)kind, r.query = query ? 1 : 0, r.list = list, r.flags = flags, r.shape = shape;
  r.owner = colview_owner(b, owner, source);
  r.src = source, r.own = owner;
  colview_attacker(b, source, owner, &r);
  r.bx0 = bd[0], r.by0 = bd[1], r.bx1 = bd[2], r.by1 = bd[3];
  if (kind == 1) {
    r.v[0] = bd[0], r.v[1] = bd[1], r.v[2] = bd[2], r.v[3] = bd[3];
  } else if (kind == 2) {
    r.v[0] = bd[4], r.v[1] = bd[5], r.v[2] = (bd[2] - bd[0]) * .5f;
  } else {
    for (uint32_t i = 0; i < 8; i++) r.v[i] = gc::rdf(b, shape + 8 + 4 * i);
  }
  bhcv::record(bh::g_frame_no.load(std::memory_order_relaxed), r);
}
// 823C4C40 inside the collision lock (order 96)
static void colview_shape(const hub::Next& next, void* c, uint8_t* b) {
  if (!bhcv::armed(GetTickCount64())) return next(c, b);
  uint32_t shape = (uint32_t)reg(c, 3), flags = (uint32_t)reg(c, 4), source = (uint32_t)reg(c, 6), owner = (uint32_t)reg(c, 7);
  uint8_t list = (uint8_t)reg(c, 5);
  next(c, b);
  if ((uint32_t)reg(c, 3) == 0xFFFFFFFFu) return;
  colview_take(b, shape, flags, list, source, owner, false);
}
// 823C5098 inside the collision lock (order 96): the querying request r5
static void colview_query(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t req = (uint32_t)reg(c, 5);
  if (!bh::ts()->looking && bhcv::armed(GetTickCount64()) && hubcore::guest_object(req) && hubcore::block_ok(b, req, 24)) {
    uint32_t shape = gc::rd(b, req + 12);
    colview_take(b, shape, gc::rd(b, req + 4), hubcore::rd8(b, req + 8), gc::rd(b, req + 16), gc::rd(b, req + 20), true);
  }
  next(c, b);
}
static bool colview_when() { return bh::g_wants_colview.load(); }

// hod.cell_mask's bridge (bh::g_cell_mask): the collision_shapes shape of cell (cx, cy) in the stage's published table
// (collshapes.h, read only): its rows from Shape::mode (1 on a body pixel), kind and water. 1 a shape, 0 a stock cell
// or no table, -1 no stage map
static int colview_cell_mask(uint8_t* b, int32_t cx, int32_t cy, uint16_t rows[16], int* kind, int* water) {
  uint32_t s = collshapes::L32(b, collshapes::kStageVar);
  if (s < 0x10000) return -1;
  if (cx < 0 || cy < 0 || cx > 0xFFFF || cy > 0xFFFF) return 0;
  const collshapes::Table* t = collshapes::g_table;
  uint32_t code = 0;
  const collshapes::Shape* sh = collshapes::shape_cell(t, b, s, (uint64_t)cx * 16, (uint64_t)cy * 16, &code);
  if (!sh) return 0;
  for (int y = 0; y < 16; y++) {
    uint16_t m = 0;
    for (int x = 0; x < 16; x++)
      if (sh->mode[y * 16 + x] == 1) m |= (uint16_t)(1u << x);
    rows[y] = m;
  }
  *kind = sh->kind, *water = sh->water;
  return 1;
}
static const bool kColviewBridge = (bh::g_cell_mask = &colview_cell_mask, true);
