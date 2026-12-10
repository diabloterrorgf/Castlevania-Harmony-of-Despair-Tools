// ClassInfo::dm_sync (hodai_exe.h ExeHost::dm_sync / dm_request / dm_done / dm_show; thdm_MODE2.md "Build"): the
// demons' jointed part in mode 2. Built and run by dm_sync_test.py. A fake guest memory: the object, its part
// (+0xF3A8), the part's data (its animation count) and +260's first sprite; the latch and the part step are stubs
// that count their calls.
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cmath>
#include <vector>
#include "hodai_exe.h"

static std::vector<uint8_t> mem(0x40000);
static bool ok_fn(uint8_t*, uint32_t a, uint32_t n, uint32_t) { return a + n <= mem.size(); }
static void latch_stub(void*, uint8_t*) {}
static void step_stub(void*, uint8_t*) {}
static void show_stub(void*, uint8_t*) {}
static void anim_stub(void*, uint8_t*) {}
static int n_latch = 0, n_step = 0, n_anim = 0, last_anim = -1;
static double last_dt = 0;
static uint32_t last_step_arg = 0, last_latch_arg = 0;
static bool call_fn(void*, uint8_t*, hodexe::GuestFn fn, const uint64_t* a, int n, const double* f1, uint64_t* r3) {
  if (r3) *r3 = 0;
  if (fn == latch_stub) { n_latch++; last_latch_arg = uint32_t(a[0]); return true; }
  if (fn == step_stub) { n_step++; last_step_arg = uint32_t(a[0]); last_dt = f1 ? *f1 : -1; return true; }
  if (fn == show_stub && n >= 2) { mem[uint32_t(a[0]) + hodexe::kSprVisible] = uint8_t(a[1]); return true; }
  if (fn == anim_stub) { n_anim++; last_anim = int(a[1]); return true; }
  return false;
}

static int fails = 0;
static void expect(const char* what, double got, double want) {
  if (!(std::fabs(got - want) < 1e-6)) { std::printf("FAIL %s: %g, want %g\n", what, got, want); fails++; }
}

int main() {
  using namespace hodexe;
  uint8_t* base = mem.data();
  const uint32_t obj = 0x1000, part = 0x20000, data = 0x21000, lst = 0x22000, spr = 0x22100, vt = 0x22200;
  Services sv;
  sv.ok = ok_fn;
  sv.call = call_fn;
  sv.dm_ok = true;
  sv.dm_look = true;
  sv.dm_latch = latch_stub;
  sv.dm_step = step_stub;
  sv.spr_show = show_stub;
  sv.set_anim = anim_stub;
  ClassInfo ci;
  ci.collides = false;
  ci.flyer = true;
  ci.dm_sync = true;
  const int8_t loops[16] = {1, 1, 1, 0, 0, -1, 1, 0, 1, 0, 0, -1, -1, -1, -1, -1};
  memcpy(ci.loop, loops, sizeof loops);
  // the object: its position, the bob, its part; +260's first sprite (vt+0x38 the offset store, vt+0x20 the show)
  stf(base, obj + kPosX, 100.3f);
  stf(base, obj + kPosY, 200.7f);
  stf(base, obj + kDmBob, 2.0f);
  stf(base, obj + kDmBob + 4, 3.0f);
  st32(base, obj + kDmPart, part);
  st32(base, part + kDmLoad, 3);
  st32(base, part + kDmData, data);
  base[data + kDmDataCount] = 11;
  st32(base, obj + kSprites + 4, lst);
  st32(base, obj + kSprites + 8, lst + 4);
  st32(base, lst, spr);
  st32(base, spr, vt);
  st32(base, spr + 4, 0x23000);
  st32(base, vt + 0x38, kFnSprOffBox);
  st32(base, vt + 0x20, kFnSprShow);
  base[obj + kActivated] = 1;

  {   // fail closed: no dm_ok, mode 1, part not loaded, no part: nothing
    Enemy e;
    Services s2 = sv;
    s2.dm_ok = false;
    ExeHost h(nullptr, base, obj, e, s2, ci);
    expect("no dm_ok: no part", h.dm_part_obj(), 0);
    expect("no dm_ok: request refused", h.dm_request(1, -1, true), 0);
    ExeHost h1(nullptr, base, obj, e, sv, ci, MODE_EXTEND);
    expect("mode 1: no part", h1.dm_part_obj(), 0);
    n_anim = 0;
    h1.anim(2);
    expect("mode 1: anim plays on the sprite", n_anim, 1);
    expect("mode 1: no request", ld32(base, part + kDmFlags) & 4, 0);
    st32(base, part + kDmLoad, 2);
    ExeHost h2(nullptr, base, obj, e, sv, ci);
    expect("not loaded: no part", h2.dm_part_obj(), 0);
    n_step = 0;
    h2.dm_sync();
    expect("not loaded: no step", n_step, 0);
    st32(base, part + kDmLoad, 3);
    ExeHost h3(nullptr, base, obj, e, sv, ci);
    expect("loaded: the part", h3.dm_part_obj(), part);
  }
  {   // dm_sync: placement, offset, latch only while shown and alive, the step with dt
    Enemy e;
    ExeHost h(nullptr, base, obj, e, sv, ci);
    h.dt = 1.0 / 30;
    n_latch = n_step = 0;
    base[part + kDmShown] = 0;
    h.dm_sync();
    expect("int x", int32_t(ld32(base, part + kDmIntX)), 102);    // 100.3 + 2 + 0.5
    expect("int y", int32_t(ld32(base, part + kDmIntX + 4)), 164);   // 200.7 - 40 + 3 + 0.5
    expect("float x", ldf(base, part + kDmPosX), 102);
    expect("float y", ldf(base, part + kDmPosX + 4), 164);
    expect("sprite offset x", ldf(base, spr + kSprOffX), 2);
    expect("sprite offset y", ldf(base, spr + kSprOffX + 4), 3 - 5 - 40);
    expect("hidden: no latch", n_latch, 0);
    expect("hidden: stepped", n_step, 1);
    expect("step's part", last_step_arg, part);
    expect("step's dt", last_dt, 1.0 / 30);
    base[part + kDmShown] = 1;
    h.dm_sync();
    expect("shown: latch", n_latch, 1);
    expect("latch's obj", last_latch_arg, obj);
    base[obj + kDying] = 1;
    h.dm_sync();
    expect("dying: no latch", n_latch, 1);
    expect("dying: still stepped", n_step, 3);
    base[obj + kDying] = 0;
    stf(base, obj + kDmBob, NAN);
    h.dm_sync();
    expect("bad bob: 0", int32_t(ld32(base, part + kDmIntX)), 100);
    stf(base, obj + kDmBob, 2.0f);
  }
  {   // dm_request: the count, the request form, the loop rule, force 0's no-restart, +260[0] beside
    Enemy e;
    ExeHost h(nullptr, base, obj, e, sv, ci);
    st32(base, part + kDmFlags, 0x100);
    st32(base, part + kDmStep, 0xF);
    expect("n >= count refused", h.dm_request(11, -1, true), 0);
    expect("refused: nothing written", ld32(base, part + kDmFlags), 0x100);
    n_anim = 0;
    expect("anim 4", h.dm_request(4, -1, true), 1);
    expect("req anim", ld32(base, part + kDmReq), 4);
    expect("req key", ld32(base, part + kDmReq + 4), 0);
    expect("req once (its loop 0)", ld32(base, part + kDmReq + 8), 0);
    expect("req snap", base[part + kDmReq + 0xC], 0);
    expect("pending bit", ld32(base, part + kDmFlags), 0x104);
    expect("step bits cleared", ld32(base, part + kDmStep), 0x1);
    expect("dive: +260[0] anim 1", last_anim, 1);
    expect("dive: one sprite call", n_anim, 1);
    expect("pending same n, not forced: kept", h.dm_request(4, -1, false), 1);
    expect("kept: still one sprite call", n_anim, 1);
    expect("anim 2 looped", h.dm_request(2, -1, false), 1);
    expect("req loop 2", ld32(base, part + kDmReq + 8), 2);
    expect("anim 2: no sprite call", n_anim, 1);
    // applied (the step took it: pending clear, +0x54 2, +0x50 loop): not restarted while it runs
    st32(base, part + kDmFlags, 0x100);
    st32(base, part + kDmApplied, 2);
    st32(base, part + kDmApFlags, 2);
    st32(base, part + kDmReq, 77);
    expect("applied looped, not forced: kept", h.dm_request(2, -1, false), 1);
    expect("kept: no request written", ld32(base, part + kDmReq), 77);
    st32(base, part + kDmApFlags, 0);
    st32(base, part + kDmStep, 2);
    expect("applied once, ended: replayed", h.dm_request(2, -1, false), 1);
    expect("replayed: request", ld32(base, part + kDmReq), 2);
    st32(base, part + kDmFlags, 0x100);
    st32(base, part + kDmStep, 0);
    st32(base, part + kDmReq, 77);
    expect("forced: written", h.dm_request(2, -1, true), 1);
    expect("forced: request", ld32(base, part + kDmReq), 2);
    h.dm_request(0, -1, true);
    expect("hover: +260[0] anim 0", last_anim, 0);
    h.attack(3);
    expect("attack 3: request", ld32(base, part + kDmReq), 3);
    expect("attack: once", ld32(base, part + kDmReq + 8), 0);
    h.anim(8);
    expect("anim 8 (mode 2): request", ld32(base, part + kDmReq), 8);
    expect("anim 8: looped", ld32(base, part + kDmReq + 8), 2);
  }
  {   // dm_done: pending 0; looped: wrapped; once: ended
    Enemy e;
    ExeHost h(nullptr, base, obj, e, sv, ci);
    st32(base, part + kDmFlags, 4);
    expect("pending: not done", h.dm_done(), 0);
    st32(base, part + kDmFlags, 0);
    st32(base, part + kDmApFlags, 2);
    st32(base, part + kDmStep, 2);
    expect("looped, ended bit only: not done", h.dm_done(), 0);
    st32(base, part + kDmStep, 4);
    expect("looped, wrapped: done", h.dm_done(), 1);
    st32(base, part + kDmApFlags, 0);
    expect("once, wrapped only: not done", h.dm_done(), 0);
    st32(base, part + kDmStep, 2);
    expect("once, ended: done", h.dm_done(), 1);
    expect("anim_done follows the part", h.anim_done(), 1);
  }
  {   // shows: show0 sets the part's byte, ext 37 shows / hides it; not loaded: show0 false (asked again)
    Enemy e;
    ExeHost h(nullptr, base, obj, e, sv, ci);
    base[part + kDmShown] = 0;
    base[spr + kSprVisible] = 0;
    expect("show0", h.show0(), 1);
    expect("show0: sprite shown", base[spr + kSprVisible], 1);
    expect("show0: part shown", base[part + kDmShown], 1);
    const double zero = 0.0, one = 1.0;
    h.ext(37, &zero, 1);
    expect("hide: part hidden", base[part + kDmShown], 0);
    h.ext(37, &one, 1);
    expect("show: part shown", base[part + kDmShown], 1);
    st32(base, part + kDmLoad, 1);
    base[part + kDmShown] = 0;
    ExeHost h2(nullptr, base, obj, e, sv, ci);
    expect("show0, part not loaded: false", h2.show0(), 0);
    expect("not loaded: byte untouched", base[part + kDmShown], 0);
    st32(base, part + kDmLoad, 3);
  }
  {   // looks (T-em-ai-dm-part-looks): offset in the placement, opacity on every joint's alpha, scale, rotate, anim_frame
    const uint32_t vec = 0x24000, jt = 0x24100;
    base[data + kDmDataJoints] = 3;
    st32(base, part + kDmJoints, vec);
    for (uint32_t i = 0; i < 3; i++) {
      st32(base, vec + 4 * i, jt + 0x40 * i);
      st32(base, jt + 0x40 * i + kDmJointColor, 0x11223355u + i);
    }
    stf(base, part + kDmScale, 1.0f);
    stf(base, part + kDmScale + 4, 1.0f);
    st16(base, part + kDmAngle, 0);
    Enemy e;
    ExeHost h(nullptr, base, obj, e, sv, ci);
    const double off[2] = {10.0, -4.0}, half = 50.0, two = 2.0, deg = 90.0, big = 400.0;
    h.ext(33, off, 2);
    h.ext(34, &half, 1);
    h.ext(36, &two, 1);
    h.ext(35, &deg, 1);
    expect("nothing before dm_sync: alpha", base[jt + kDmJointColor + 3], 0x55);
    h.dm_sync();
    expect("offset: int x", int32_t(ld32(base, part + kDmIntX)), 112);    // 100.3 + 2 + 10 + 0.5
    expect("offset: int y", int32_t(ld32(base, part + kDmIntX + 4)), 160);   // 200.7 - 40 + 3 - 4 + 0.5
    expect("offset: float x", ldf(base, part + kDmPosX), 112);
    expect("offset: sprite x", ldf(base, spr + kSprOffX), 12);
    expect("offset: sprite y", ldf(base, spr + kSprOffX + 4), 3 - 5 - 40 - 4);
    for (uint32_t i = 0; i < 3; i++) {
      expect("opacity: joint alpha", base[jt + 0x40 * i + kDmJointColor + 3], 127);   // 50 * 2.55 + 0.5 (127.4999.. in doubles, as the sprites)
      expect("opacity: rgb kept", ld32(base, jt + 0x40 * i + kDmJointColor) >> 8, 0x112233);
    }
    expect("scale x", ldf(base, part + kDmScale), 2);
    expect("scale y", ldf(base, part + kDmScale + 4), 2);
    expect("rotate 90: u16", ld16(base, part + kDmAngle), 0xC000);   // -90 deg
    h.ext(35, &big, 1);
    h.dm_sync();
    expect("rotate 400: as 40", ld16(base, part + kDmAngle), uint16_t(-std::lround(40.0 * 65536 / 360)));
    // anim_frame: the part's key while below its count
    st32(base, part + kDmKey, 2);
    st32(base, part + kDmKeyCount, 5);
    expect("anim_frame: key", h.ext(10, nullptr, 0), 2);
    st32(base, part + kDmKey, 5);
    expect("anim_frame: key out of range: 0", h.ext(10, nullptr, 0), 0);
    // no dm_look, each gate on its own: (a) the actions store nothing (dm_sync with dm_look then writes nothing),
    // (b) dm_sync writes nothing of looks an Enemy already holds; anim_frame answers as for any class; offset placed
    Services s2 = sv;
    s2.dm_look = false;
    Enemy e2;
    ExeHost h2(nullptr, base, obj, e2, s2, ci);
    const double q = 20.0, one = 1.0, off2[2] = {-3.0, 0.0};
    stf(base, part + kDmScale, 1.0f);
    h2.ext(34, &q, 1);
    h2.ext(36, &two, 1);
    h2.ext(35, &one, 1);
    h2.ext(33, off2, 2);
    expect("no dm_look (a): no alpha stored", e2.dm_alpha, -1);
    expect("no dm_look (a): no scale stored", e2.dm_scale, -1);
    expect("no dm_look (a): no angle stored", e2.dm_rot_set, 0);
    ExeHost h2a(nullptr, base, obj, e2, sv, ci);
    h2a.dm_sync();
    expect("no dm_look (a): alpha kept", base[jt + kDmJointColor + 3], 127);
    expect("no dm_look (a): scale kept", ldf(base, part + kDmScale), 1);
    expect("no dm_look (a): angle kept", ld16(base, part + kDmAngle), uint16_t(-std::lround(40.0 * 65536 / 360)));
    expect("no dm_look: offset placed", int32_t(ld32(base, part + kDmIntX)), 99);   // 100.3 + 2 - 3 + 0.5
    Enemy e2b = e;   // (b): the looks set above (alpha 127, scale 2, angle 40), dm_sync without dm_look
    stf(base, part + kDmScale, 1.0f);
    base[jt + kDmJointColor + 3] = 0x55;
    st16(base, part + kDmAngle, 7);
    ExeHost h2b(nullptr, base, obj, e2b, s2, ci);
    h2b.dm_sync();
    expect("no dm_look (b): alpha untouched", base[jt + kDmJointColor + 3], 0x55);
    expect("no dm_look (b): scale untouched", ldf(base, part + kDmScale), 1);
    expect("no dm_look (b): angle untouched", ld16(base, part + kDmAngle), 7);
    st32(base, part + kDmKey, 2);
    expect("no dm_look: anim_frame not the part's key", h2b.ext(10, nullptr, 0), 0);
    base[jt + kDmJointColor + 3] = 127;
    // bad joint data: a joint pointer out of memory, a vector out of memory: nothing written there, no crash
    st32(base, vec + 4, 0xFFFFFF00u);
    h.dm_sync();
    expect("bad joint 1: joint 0 still written", base[jt + kDmJointColor + 3], 127);
    st32(base, part + kDmJoints, 0xFFFFFFF0u);
    base[jt + kDmJointColor + 3] = 0x55;
    h.dm_sync();
    expect("bad vector: nothing written", base[jt + kDmJointColor + 3], 0x55);
    st32(base, part + kDmJoints, vec);
    st32(base, vec + 4, jt + 0x40);
    base[jt + kDmJointColor + 3] = 127;
    // a write before the part loads: kept and applied once it loads
    Enemy e3;
    st32(base, part + kDmLoad, 2);
    ExeHost h3(nullptr, base, obj, e3, sv, ci);
    const double zero = 0.0;
    h3.ext(34, &zero, 1);
    h3.dm_sync();
    expect("not loaded: alpha untouched", base[jt + kDmJointColor + 3], 127);
    st32(base, part + kDmLoad, 3);
    h3.dm_sync();
    expect("loaded later: alpha 0", base[jt + kDmJointColor + 3], 0);
    base[data + kDmDataJoints] = 0;
  }
  {   // think(): mode 2 runs dm_sync after the AI's step (one part step a think); mode 1 does not
    const uint8_t blob[] = {72, 65, 73, 49, 1, 1, 0, 0, 0, 0, 0, 0, 7, 0, 66, 200, 0, 0, 11, 13};   // wait 100
    hodai::Program prg;
    if (!prg.load(blob, sizeof blob)) { std::printf("FAIL program\n"); return 1; }
    auto own = [&]() {};
    Enemy e;
    n_step = 0;
    think(nullptr, base, obj, 1.0 / 60, MODE_REPLACE, prg, e, sv, ci, own);
    expect("mode 2 think: one step", n_step, 1);
    Enemy e1;
    think(nullptr, base, obj, 1.0 / 60, MODE_EXTEND, prg, e1, sv, ci, own);
    expect("mode 1 think: no step", n_step, 1);
  }
  std::printf(fails ? "%d failed\n" : "dm_sync: all passed\n", fails);
  return fails ? 1 : 0;
}
