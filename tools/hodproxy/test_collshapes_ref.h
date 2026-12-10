// test_collshapes_ref.h: the reference for the golden test (test_collshapes.cpp only, never built into the proxy).
// A frozen copy of collshapes.h's ports as they were before the engine kind collision_shapes (K2, spec v0.28): the
// six blocks 0x11-0x16 hard-coded (part_of / cell_standin) behind `ext`. The table-driven ports with Enhanced Level
// Editor Features' six markup entries allocated to 0x11-0x16 must answer bit for bit as these do (plan §4.1).
// Taken from git 315c991:tools/hodproxy/collshapes.h lines 49-506, namespace renamed; do not edit.
#pragma once
#include "collshapes.h"
namespace collshapes_ref {

using Fn = void (*)(void* ctx, uint8_t* base);

struct Callees {       // the game's own functions the ports call (host pointers from the dispatcher)
  Fn findobj = nullptr;  // sub_823C3F30: the collision object at a point
  Fn circ = nullptr;     // sub_823C44D0: wall depth in a circle shape
  Fn quad = nullptr;     // sub_823C4708: depth in a quad shape
};
inline Callees g_call;

// A diagnostic only (hodproxy.cpp sets it when HOD_COLLSHAPES_TRACE=1 too; never during the self-check): each time a
// port meets one of the six codes, what it gave and the guest address it was called from (lr).
using TraceFn = void (*)(const char* what, uint32_t code, uint64_t x, uint64_t y, int64_t result, uint64_t lr);
inline TraceFn g_trace = nullptr;

constexpr uint32_t kStageVar = 0x8291D918;   // Stage* g_stage
constexpr uint32_t kZeroVec = 0x8291DF80;    // the "other shape" result vector (zeros in the image)
constexpr uint32_t kHalfVec = 0x821F88C0;    // {0.5, 0.5, 0.5, 0.5}: the circle's Newton step
constexpr uint32_t kFlush = 0x8040;          // MXCSR FTZ | DAZ (the SDK's FPSCRRegister::FlushMask)

// ---- the six blocks: solid part x0..x1, y0..y1 (exclusive ends) in the 16x16 cell
struct Part { int x0, x1, y0, y1; };
inline bool ext_code(uint32_t c) { return c >= 0x11 && c <= 0x16; }
inline Part part_of(uint32_t c) {
  static const Part k[6] = {{0, 8, 0, 16}, {8, 16, 0, 16}, {0, 8, 0, 8}, {8, 16, 0, 8}, {0, 8, 8, 16}, {8, 16, 8, 16}};
  return k[c - 0x11];
}

// ---- the PPC context (both SDKs: r3, r0, r1, r2, r4 ... r31, then lr; Wrexxial's fpscr.csr at 0x144)
inline uint64_t& R(void* c, int n) {
  int i = n == 3 ? 0 : n == 0 ? 1 : n == 1 ? 2 : n == 2 ? 3 : n;
  return ((uint64_t*)c)[i];
}
inline uint64_t& LR(void* c) { return *(uint64_t*)((uint8_t*)c + 0x100); }
inline uint32_t& CSR(void* c) { return *(uint32_t*)((uint8_t*)c + 0x144); }
inline void flush_on_uncond(void* c) { CSR(c) |= kFlush; _mm_setcsr(CSR(c)); }
inline void flush_off_uncond(void* c) { CSR(c) &= ~kFlush; _mm_setcsr(CSR(c)); }
inline void flush_off(void* c) {
  if (CSR(c) & kFlush) { CSR(c) &= ~kFlush; _mm_setcsr(CSR(c)); }
}

// ---- guest memory (big-endian; the SDK's 0x1000 host offset above 0xE0000000)
inline volatile uint8_t* GA(uint8_t* b, uint32_t a) { return (volatile uint8_t*)(b + a + (a >= 0xE0000000u ? 0x1000u : 0u)); }
inline uint32_t L32(uint8_t* b, uint32_t a) { return _byteswap_ulong(*(volatile uint32_t*)GA(b, a)); }
inline uint32_t L16(uint8_t* b, uint32_t a) { return _byteswap_ushort(*(volatile uint16_t*)GA(b, a)); }
inline uint32_t L8(uint8_t* b, uint32_t a) { return *GA(b, a); }
inline void S32(uint8_t* b, uint32_t a, uint32_t v) { *(volatile uint32_t*)GA(b, a) = _byteswap_ulong(v); }
inline float LF(uint8_t* b, uint32_t a) { uint32_t u = L32(b, a); float f; memcpy(&f, &u, 4); return f; }
inline void SF(uint8_t* b, uint32_t a, float f) { uint32_t u; memcpy(&u, &f, 4); S32(b, a, u); }

// (keeps a value's computation on its side of an MXCSR change: the flush mode decides denormal results)
inline void pin(__m128& v) { __asm__ volatile("" : "+x"(v)); }
inline void pin(float& v) { __asm__ volatile("" : "+x"(v)); }
inline __m128 V(float f) { return _mm_set1_ps(f); }   // (every op below is lane-wise: lane 0 is the one read back)
inline float F(__m128 v) { return _mm_cvtss_f32(v); }

// int -> float as the game: extsw, fcfid, frsp
inline float to_f(uint64_t r) { return (float)(double)(int64_t)(int32_t)(uint32_t)r; }
// fctiwz of a float read back with lfs, then lwz of its low word (as the game reads it: a u32, zero-extended)
inline uint32_t fctiwz_word(float res) {
  double f = (double)res;
  int64_t v = std::isnan(f) ? int64_t(0x80000000U) : (f > double(INT_MAX)) ? INT_MAX : _mm_cvttsd_si32(_mm_load_sd(&f));
  return (uint32_t)v;
}

// ---- sub_823C31D8, the cell read: the low byte of the u16 cell (off-map / no array: 3) unless the override byte is
// non-zero. (floor(v / 16) for the cell, as srawi + addze on v - 15 for negative v)
inline int32_t cell_div(uint64_t v) {
  int32_t t = (int32_t)(uint32_t)v < 0 ? (int32_t)((uint32_t)v - 15u) : (int32_t)(uint32_t)v;
  return t / 16;
}
inline uint32_t cell_raw(uint8_t* b, uint32_t s, uint64_t x, uint64_t y) {
  int32_t cx = cell_div(x), cy = cell_div(y);
  uint32_t mainv = 3, ov = 0;
  uint32_t cells = L32(b, s + 20);
  if (cells) {
    uint32_t h = L32(b, s + 16), w = L16(b, h + 4);
    if (cx >= 0 && cx < (int32_t)w && cy >= 0 && cy < (int32_t)L16(b, h + 6))
      mainv = L16(b, (((uint32_t)w * (uint32_t)cy + (uint32_t)cx) << 1) + cells);
  }
  uint32_t lay = L32(b, s + 24);
  if (lay) {
    uint32_t h = L32(b, s + 16), w = L16(b, h + 4);
    if (cx >= 0 && cx < (int32_t)w && cy >= 0 && cy < (int32_t)L16(b, h + 6))
      ov = L8(b, (uint32_t)w * (uint32_t)cy + lay + (uint32_t)cx);
  }
  return (ov & 0xFF) ? (ov & 0xFF) : (mainv & 0xFF);
}
// What the cell read gives every other caller for one of the six codes, for the point (x, y) asked: callers that
// classify the cell themselves (the player's ground and step checks, sub_82454AA8 / sub_82456150 ...) assume the
// code fills the cell, so a fixed 0x03 made them stand players on a bottom quarter's cell top and stop them at a
// left-part shape's cell edge (found in game 2026-11-22). Outside the part's columns: 0x00 (empty there). In them:
// halves 0x03; bottom quarters 0x33 in rows 8..15 (the stock bottom half: stand on row 8), 0x00 above; top quarters
// 0x03 in all 16 rows. (The player's walk asks the cell read at its feet rows, rows 8 and 15 of the floor-row cell
// (seen in the trace, 2026-11-22), never rows 0..7, so a top quarter answered only there, as 0x23, was walked
// through, as stock 0x23 is; answered as a full column it blocks the walk, and standing on it is unchanged: the
// cell top is the quarter's top.) Never the raw code (0x14-0x16 carry the hazard bit 0x04).
// (B-editor-floating-quarter, 2026-12-08: the top quarter's rows 8..15 read 0x03 only to the walk check, lr
// 0x82455F74, when its body's top row ytop (r27 there) is at or above the quarter's row 7; 0x00 to everyone else.)
inline uint32_t cell_standin(uint32_t code, uint64_t x, uint64_t y, uint64_t lr = 0, uint64_t ytop = ~0ull) {
  Part p = part_of(code);
  int xx = (int)((uint32_t)x & 15), yy = (int)((uint32_t)y & 15);
  if (xx < p.x0 || xx >= p.x1) return 0x00;
  if (p.y1 - p.y0 == 16) return 0x03;                // (halves)
  if (p.y0 == 0)                                     // (top quarters: their whole column to the walk check alone)
    return yy < 8 || ((uint32_t)lr == 0x82455F74u && (int32_t)(uint32_t)ytop <= cell_div(y) * 16 + 7) ? 0x03 : 0x00;
  return yy >= p.y0 ? 0x33 : 0x00;                   // (bottom quarters)
}

inline void cell(void* c, uint8_t* b, bool ext) {
  uint32_t v = cell_raw(b, (uint32_t)R(c, 3), R(c, 4), R(c, 5));
  if (ext && ext_code(v)) {   // (everyone but the probes: a stock stand-in for the point asked)
    uint32_t s = cell_standin(v, R(c, 4), R(c, 5), LR(c), R(c, 27));
    if (g_trace) g_trace("cell read", v, R(c, 4), R(c, 5), s, LR(c));
    v = s;
  }
  R(c, 3) = v;
}

// ---- common parts of the probes
struct Frame {   // the game's stwu r1,-size(r1) around the calls; lr and r1 back at the end
  void* c;
  uint64_t r1, lr;
  uint32_t fr;
  Frame(void* ctx, uint8_t* b, uint32_t size) : c(ctx), r1(R(ctx, 1)), lr(LR(ctx)) {
    fr = (uint32_t)r1 - size;
    S32(b, fr, (uint32_t)r1);
    R(c, 1) = (r1 & ~0xFFFFFFFFull) | fr;   // (stwu writes the low word only)
  }
  void done(uint64_t r3) {
    R(c, 3) = r3;
    R(c, 1) = r1;
    R(c, 12) = (uint32_t)lr;   // (__restgprlr: lwz r12 from the save slot, mtlr r12)
    LR(c) = (uint32_t)lr;
  }
};

inline uint32_t find_obj(void* c, uint8_t* b, uint32_t stage, uint64_t x, uint64_t y, uint32_t mask, uint64_t pass,
                         uint32_t ret) {
  R(c, 3) = stage;
  R(c, 4) = x;
  R(c, 5) = y;
  R(c, 6) = mask;
  R(c, 7) = 0;
  R(c, 8) = pass;
  LR(c) = ret;
  g_call.findobj(c, b);
  return (uint32_t)R(c, 3);   // (mr. tests the low word; the object is used as a u32)
}

inline void call_shape(void* c, uint8_t* b, Fn f, uint32_t dir, uint32_t res, uint32_t pt, uint32_t shape, uint32_t ret) {
  R(c, 3) = dir;
  R(c, 4) = res;
  R(c, 5) = pt;
  R(c, 6) = shape;
  LR(c) = ret;
  f(c, b);
}

// the walls' platform depth (2468: dir 3, max edge - x; 2720: dir 2, x - min edge), as the u32 word fctiwz gives
inline uint32_t wall_obj(void* c, uint8_t* b, uint32_t fr, uint32_t o, uint64_t x, uint64_t y, bool left) {
  uint32_t shape = L32(b, o + 8);
  flush_off(c);
  float fy = to_f(y), fx = to_f(x);
  SF(b, fr + 80, fx);   // pt = {x, y, x, x} at r1+80
  SF(b, fr + 84, fy);
  SF(b, fr + 88, fx);
  SF(b, fr + 92, fx);
  int32_t type = (int32_t)L32(b, shape + 4);
  float res;
  if (type == 1) {
    flush_off(c);
    float s8 = LF(b, shape + 8), s16 = LF(b, shape + 16);
    flush_on_uncond(c);
    __m128 a = V(s8), e = V(s16), px = V(fx);
    pin(a);
    pin(e);
    pin(px);
    __m128 r = left ? _mm_sub_ps(_mm_max_ps(a, e), px) : _mm_sub_ps(px, _mm_min_ps(a, e));
    pin(r);
    res = F(r);
  } else if (type == 2 || type == 3) {
    call_shape(c, b, type == 2 ? g_call.circ : g_call.quad, left ? 3 : 2, fr + 96, fr + 80, shape,
               left ? (type == 2 ? 0x823C257C : 0x823C2568) : (type == 2 ? 0x823C2834 : 0x823C2820));
    res = LF(b, fr + 96);
  } else {
    res = LF(b, kZeroVec);
  }
  flush_off(c);
  pin(res);   // (lfs and fctiwz after the flush mode is off: a denormal result is not read as zero)
  return fctiwz_word(res);
}

// the floor's / ceiling's platform depth d (floor: y - top, ceiling: bottom - y), as the u32 word fctiwz gives
inline uint32_t vert_obj(void* c, uint8_t* b, uint32_t fr, uint32_t o, uint64_t x, uint64_t y, bool floor) {
  uint32_t shape = L32(b, o + 8);
  flush_off(c);
  float fy = to_f(y), fx = to_f(x);
  SF(b, fr + 84, fy);   // pt at r1+80: {x, y} (the rest of it is whatever the frame held, as in the game)
  SF(b, fr + 80, fx);
  int32_t type = (int32_t)L32(b, shape + 4);
  float res;
  if (type == 1) {
    flush_off(c);
    float s20 = LF(b, shape + 20), s12 = LF(b, shape + 12);
    flush_on_uncond(c);
    __m128 a = V(s12), e = V(s20), py = V(fy);
    pin(a);
    pin(e);
    pin(py);
    __m128 r = floor ? _mm_sub_ps(py, _mm_min_ps(a, e)) : _mm_sub_ps(_mm_max_ps(a, e), py);
    pin(r);
    res = F(r);
  } else if (type == 2) {   // circle: r^2 - (cx - x)^2, its square root as the game's vrsqrtefp + one Newton step
    flush_off(c);
    float cxv = LF(b, shape + 8);
    float rr = LF(b, (shape + 16) & ~0xFu);   // (lvx: the aligned vector at shape + 16, its first element)
    flush_on_uncond(c);
    __m128 v61 = V(rr);
    pin(v61);
    v61 = _mm_mul_ps(v61, v61);
    pin(v61);
    float half = LF(b, kHalfVec);
    flush_off_uncond(c);
    float cyv = LF(b, shape + 12);
    flush_on_uncond(c);
    __m128 v62 = V(fx), v59 = V(fy), v58 = V(cyv), v60 = V(cxv), v8 = V(half), zero = _mm_setzero_ps();
    pin(v62);
    pin(v59);
    pin(v58);
    pin(v60);
    pin(v8);
    pin(v61);
    v62 = _mm_sub_ps(v60, v62);
    v62 = _mm_mul_ps(v62, v62);
    v59 = _mm_sub_ps(v58, v59);
    v62 = _mm_sub_ps(v61, v62);
    __m128 v0 = _mm_div_ps(_mm_set1_ps(1), _mm_sqrt_ps(v62));
    __m128 v13 = v62;
    __m128 v12 = _mm_mul_ps(v62, v8);
    __m128 v9 = _mm_cmpeq_ps(v62, zero);
    __m128 v11 = _mm_cmpeq_ps(v62, zero);
    __m128 v10 = _mm_mul_ps(v0, v0);
    __m128 v7 = _mm_cmpeq_ps(v0, zero);
    v8 = _mm_xor_ps(_mm_sub_ps(_mm_mul_ps(v12, v10), v8), _mm_castsi128_ps(_mm_set1_epi32(int(0x80000000))));
    v10 = _mm_or_ps(_mm_andnot_ps(v7, v9), _mm_and_ps(v7, v7));
    v12 = _mm_add_ps(_mm_mul_ps(v0, v8), v0);
    v10 = _mm_or_ps(_mm_andnot_ps(v10, v12), _mm_and_ps(v10, v0));
    v12 = _mm_cmpeq_ps(v10, zero);
    v0 = _mm_mul_ps(v62, v10);
    v10 = _mm_or_ps(_mm_andnot_ps(v12, v11), _mm_and_ps(v12, v12));
    v12 = _mm_or_ps(_mm_andnot_ps(v10, v0), _mm_and_ps(v10, v13));
    __m128 r = floor ? _mm_sub_ps(v12, v59) : _mm_add_ps(v12, v59);
    pin(r);
    res = F(r);
  } else if (type == 3) {
    call_shape(c, b, g_call.quad, floor ? 0 : 1, fr + 192, fr + 80, shape, floor ? 0x823C2EA4 : 0x823C2AE8);
    res = LF(b, fr + 192);
  } else {
    res = LF(b, kZeroVec);
  }
  flush_off(c);
  pin(res);   // (lfs and fctiwz after the flush mode is off: a denormal result is not read as zero)
  return fctiwz_word(res);
}

// a plain cell's kind: 0 full, 1 top half (0x20), 2 bottom half (0x30); bit 0x04 (or slope bits) makes it full
inline int kind_of(uint32_t c) { return (c & 0xC4) ? 0 : !(c & 0x20) ? 0 : (c & 0x10) ? 2 : 1; }

// ---- sub_823C2D80, the floor probe
inline void floor_probe(void* c, uint8_t* b, bool ext) {
  uint64_t x = R(c, 3), y = R(c, 4), out = R(c, 5), pass = R(c, 6);
  uint32_t stage = L32(b, kStageVar);
  Frame f(c, b, 416);
  uint64_t acc = 0, step = 0;
  if ((uint32_t)out) S32(b, (uint32_t)out, 0);
  for (;;) {
    uint32_t o = find_obj(c, b, stage, x, y, 1, pass, 0x823C2DE4);
    if (o) {
      step = ~0ull - (uint64_t)vert_obj(c, b, f.fr, o, x, y, true);   // (subfic r11,r11,-1)
    } else {
      uint32_t cc = stage ? cell_raw(b, stage, x, y) : 0;
      if (ext && ext_code(cc)) {   // a half / quarter block: solid in its part only
        Part p = part_of(cc);
        int xx = (int)((uint32_t)x & 15), yy = (int)((uint32_t)y & 15);
        bool out_ = xx < p.x0 || xx >= p.x1 || yy < p.y0 || yy >= p.y1;
        if (g_trace) g_trace("floor", cc, x, y, out_ ? (int64_t)acc : (int64_t)(acc + (p.y0 - 1 - yy)), f.lr);
        if (out_) return f.done(acc);
        step = (uint64_t)(int64_t)(p.y0 - 1 - yy);   // (to the row above the part's top; the climb goes on)
      } else {
        if (!(cc & 1)) return f.done(acc);
        if ((pass & 0xFF) && !(cc & 2)) return f.done(acc);
        if (cc == 0xFF) {
          step = ~0ull - ((uint32_t)y & 15);
        } else {
          uint32_t slope = cc & 0xC0;
          if (slope && !(cc & 2)) {   // floor slope: rows >= h solid, lands on h - 1; returns
            uint64_t r9 = (cc >> 2) & 0xC;
            uint64_t r10 = (cc & 4) ? 15 - x : x;
            uint32_t sh = (cc >> 6) - 1;
            r10 &= 0xF;
            uint64_t r8 = (uint32_t)y & 0xF;
            uint64_t r11 = (uint64_t)(int64_t)((int32_t)(uint32_t)r10 >> sh);
            r11 = r11 + r9 - r8 + acc - 1;
            uint64_t ca = (uint32_t)r11 != 0;               // addic r10,r11,-1
            uint64_t r9b = ((uint32_t)r11 >> 31) & 1;
            uint64_t r10b = ~r9b + ca;                      // subfze
            return f.done(r10b & r11);
          }
          int kind = kind_of(cc);
          if (slope) return f.done(acc);   // (a ceiling slope: not a floor)
          uint64_t st = ~0ull - ((uint32_t)y & 15);
          if (kind == 2) {
            if ((int32_t)(uint32_t)st > -8) return f.done(acc);
            return f.done(st + acc + 8);
          }
          if (kind == 1 && (int32_t)(uint32_t)st < -8) return f.done(acc);
          step = st;
        }
      }
    }
    acc += step;
    y += step;
    if ((uint32_t)out && o) S32(b, (uint32_t)out, o);
    if ((int32_t)(uint32_t)acc < -16) return f.done(acc);
  }
}

// ---- sub_823C29C8, the ceiling probe
inline void ceil_probe(void* c, uint8_t* b, bool ext) {
  uint64_t x = R(c, 3), y = R(c, 4), out = R(c, 5);
  uint32_t stage = L32(b, kStageVar);
  Frame f(c, b, 416);
  uint64_t acc = 0, step = 0;
  if ((uint32_t)out) S32(b, (uint32_t)out, 0);
  for (;;) {
    uint32_t o = find_obj(c, b, stage, x, y, 2, 0, 0x823C2A28);
    if (o) {
      step = (uint64_t)vert_obj(c, b, f.fr, o, x, y, false) + 1;
    } else {
      uint32_t cc = stage ? cell_raw(b, stage, x, y) : 0;
      if (ext && ext_code(cc)) {
        Part p = part_of(cc);
        int xx = (int)((uint32_t)x & 15), yy = (int)((uint32_t)y & 15);
        bool out_ = xx < p.x0 || xx >= p.x1 || yy < p.y0 || yy >= p.y1;
        if (g_trace) g_trace("ceiling", cc, x, y, out_ ? (int64_t)acc : (int64_t)(acc + (p.y1 - yy)), f.lr);
        if (out_) return f.done(acc);
        step = (uint64_t)(int64_t)(p.y1 - yy);   // (to the row below the part's bottom; the walk goes on)
      } else {
        if (!(cc & 2)) return f.done(acc);
        if (cc == 0xFF) {
          step = 16 - (uint64_t)((uint32_t)y & 15);
        } else if (cc & 0xC0) {   // ceiling slope: rows <= h solid, lands on h + 1; returns
          uint64_t r9 = (cc >> 2) & 0xC;
          uint64_t r10 = (cc & 4) ? 15 - x : x;
          uint32_t sh = (cc >> 6) - 1;
          r10 &= 0xF;
          uint64_t r8 = (uint32_t)y & 0xF;
          uint64_t r11 = (uint64_t)(int64_t)((int32_t)(uint32_t)r10 >> sh);
          r11 = r11 + r9 - r8 + acc + 1;
          uint64_t r10b = (((uint32_t)r11 >> 31) & 1) - 1ull;
          return f.done(r10b & r11);
        } else {
          int kind = kind_of(cc);
          uint64_t st = 16 - (uint64_t)((uint32_t)y & 15);
          if (kind == 1) {
            if ((int32_t)(uint32_t)st < 8) return f.done(0);
            return f.done(st + acc - 8);
          }
          if (kind == 2) {
            if ((int32_t)(uint32_t)st > 8) return f.done(0);
            return f.done(st + acc);
          }
          step = st;
        }
      }
    }
    acc += step;
    y += step;
    if ((uint32_t)out && o) S32(b, (uint32_t)out, o);
    if ((int32_t)(uint32_t)acc > 16) return f.done(acc);
  }
}

// ---- sub_823C2468 (left: push right) and sub_823C2720 (right: push left), the wall probes
inline void wall_probe(void* c, uint8_t* b, bool ext, bool left) {
  uint64_t x = R(c, 3), y = R(c, 4), out = R(c, 5), slopes = R(c, 6);
  uint32_t stage = L32(b, kStageVar);
  Frame f(c, b, 176);
  uint64_t r27 = 0;
  uint32_t o = find_obj(c, b, stage, x, y, 2, 0, left ? 0x823C24AC : 0x823C2764);
  uint64_t xx = (uint32_t)x & 15, yy = (uint32_t)y & 15;
  if (o) {
    uint32_t w = wall_obj(c, b, f.fr, o, x, y, left);
    r27 = left ? (uint64_t)w : ~0ull - (uint64_t)w;
  } else {
    uint32_t cc = stage ? cell_raw(b, stage, x, y) : 0;
    if (ext && ext_code(cc)) {   // the point's own row inside the part (the rows 4 and 8 px above: the absolute check below)
      Part p = part_of(cc);
      int ix = (int)xx, iy = (int)yy;
      bool in = ix >= p.x0 && ix < p.x1 && iy >= p.y0 && iy < p.y1;
      r27 = !in ? 0 : left ? (uint64_t)(int64_t)(p.x1 - ix) : (uint64_t)(int64_t)(p.x0 - 1 - ix);
      if (g_trace) g_trace(left ? "left wall" : "right wall", cc, x, y, (int64_t)r27, f.lr);
    } else if (cc & 2) {
      uint64_t edge = left ? 16 - xx : ~0ull - xx;
      if (cc == 0xFF) {
        r27 = edge;
      } else if (!(cc & 0xC0)) {
        int kind = kind_of(cc);
        r27 = edge;
        if (yy <= 8 ? kind == 2 : kind == 1) r27 = 0;
      } else if ((slopes & 0xFF) && (left ? (cc & 4) != 0 : (cc & 4) == 0)) {
        uint32_t off = (cc >> 2) & 0xC, sh = (cc >> 6) - 1;
        if ((int32_t)off > (int32_t)yy) {
          r27 = edge;
        } else if (left) {
          uint64_t r7 = (uint64_t)(16u << sh);
          uint64_t r10 = r7 - (uint64_t)(off << sh);
          uint64_t r9 = (uint64_t)((uint32_t)yy << sh);
          uint64_t r11 = r10 + xx - 16;
          uint64_t r10b = r7 - r9 - 1;
          if (!((int32_t)(uint32_t)r11 > (int32_t)(uint32_t)r10b)) r27 = (uint32_t)(r10b - r11 + 1) & 0xF;
        } else {
          uint64_t r10 = (uint64_t)(off << sh) + xx;
          uint64_t r11 = (uint64_t)((uint32_t)yy << sh);
          if (!((int32_t)(uint32_t)r10 < (int32_t)(uint32_t)r11)) r27 = (uint64_t)(-(int64_t)((uint32_t)(r10 - r11 + 1) & 0xF));
        }
      }
    }
    // The rows 4 and 8 px above the point, read from whichever cell they fall in (callers sample body points 16 px
    // apart: tested rows s-8, s-4, s, s+8, ... leave at most 7 rows untested, so no 8-row quarter is missed; never
    // below the point, so a body's lowest point does not reach into the block it stands on): they count only where
    // they land in one of the six codes' solid part (x inside), so stock codes are unchanged.
    if (ext && stage && r27 == 0) {
      for (int64_t dy : {-4, -8}) {
        uint64_t y2 = y + (uint64_t)dy;
        uint32_t c2 = cell_raw(b, stage, x, y2);
        if (!ext_code(c2)) continue;
        Part p = part_of(c2);
        int ix = (int)xx, iy = (int)((uint32_t)y2 & 15);
        if (ix < p.x0 || ix >= p.x1 || iy < p.y0 || iy >= p.y1) {   // (traced too: a call next to a block)
          if (g_trace)
            g_trace(dy == -4 ? (left ? "left wall (row 4 px away, outside its part)" : "right wall (row 4 px away, outside its part)")
                             : (left ? "left wall (row 8 px away, outside its part)" : "right wall (row 8 px away, outside its part)"),
                    c2, x, y2, 0, f.lr);
          continue;
        }
        r27 = left ? (uint64_t)(int64_t)(p.x1 - ix) : (uint64_t)(int64_t)(p.x0 - 1 - ix);
        if (g_trace)
          g_trace(dy == -4 ? (left ? "left wall (row 4 px away)" : "right wall (row 4 px away)")
                           : (left ? "left wall (row 8 px away)" : "right wall (row 8 px away)"),
                  c2, x, y2, (int64_t)r27, f.lr);
        break;
      }
    }
  }
  if ((uint32_t)out) S32(b, (uint32_t)out, o);
  f.done(r27);
}

}  // namespace collshapes_ref
