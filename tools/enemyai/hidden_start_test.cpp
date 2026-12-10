// ClassInfo::hidden_start (hodai_exe.h, AI_ENGINE_SHARED_RULES.md §4): in mode 2 the show_at_start show and the
// touch damage (+168) are held back until a player is in its room or the AI uses show / hide / opacity. Built and run
// by hidden_start_test.py. A fake guest memory: a 4 x 4 cell stage, room 1 left of x 32, room 2 right of it.
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cmath>
#include <vector>
#include "hodai_exe.h"

static std::vector<uint8_t> mem(0x20000);
static void fn_cell(void*, uint8_t*) {}
static bool ok_fn(uint8_t*, uint32_t a, uint32_t n, uint32_t) { return a + n <= mem.size(); }
static void show_stub(void*, uint8_t*) {}   // (stands in for the sprite's vt+0x20: stb r4,0xC(r3))
static bool call_fn(void*, uint8_t*, hodexe::GuestFn fn, const uint64_t* a, int n, const double*, uint64_t* r3) {
  if (fn != show_stub || n < 2) return false;
  mem[uint32_t(a[0]) + hodexe::kSprVisible] = uint8_t(a[1]);
  if (r3) *r3 = 0;
  return true;
}

static int fails = 0;
static void expect(const char* what, double got, double want) {
  if (!(std::fabs(got - want) < 1e-9)) { std::printf("FAIL %s: %g, want %g\n", what, got, want); fails++; }
}

int main() {
  using namespace hodexe;
  uint8_t* base = mem.data();
  const uint32_t obj = 0x1000, var = 0x8000, st = 0x8100, hdr = 0x8200, l1 = 0x8300;
  st32(base, var, st);
  st32(base, st + 0x10, hdr);
  st32(base, st + 0x14, l1);
  base[hdr + 5] = 4;   // (width 4, height 4: big-endian u16 at +4 / +6)
  base[hdr + 7] = 4;
  for (int cy = 0; cy < 4; cy++)
    for (int cx = 0; cx < 4; cx++) base[l1 + 2 * (cy * 4 + cx)] = cx < 2 ? 1 : 2;   // (the room: the high byte)
  Services sv;
  sv.ok = ok_fn;
  sv.call = call_fn;
  sv.cell = fn_cell;
  sv.stage_var = var;
  ClassInfo ci;
  ci.collides = false;
  ci.flyer = true;
  ci.show_at_start = true;
  ci.hidden_start = true;
  const uint8_t blob[] = {72, 65, 73, 49, 1, 1, 0, 0, 0, 0, 0, 0, 7, 0, 66, 200, 0, 0, 11, 13};   // state a: wait 100
  hodai::Program prg;
  if (!prg.load(blob, sizeof blob)) { std::printf("FAIL program\n"); return 1; }
  auto own = [&]() {};
  auto target = [&](float x, float y) { stf(base, obj + kTgtX, x); stf(base, obj + kTgtY, y); };
  auto think1 = [&](Enemy& e, const ClassInfo& c) { think(nullptr, base, obj, 1.0 / 60, MODE_REPLACE, prg, e, sv, c, own); };
  auto atk = [&]() { return double(ldf(base, obj + kAttack)); };
  stf(base, obj + kPosX, 8.0f);
  stf(base, obj + kPosY, 8.0f);
  base[obj + kActivated] = 1;
  const double one = 1.0;
  const double zero = 0.0;

  {   // held at the start; a player in another room keeps it held; one in its room ends it
    Enemy e;
    stf(base, obj + kAttack, 5.0f);
    target(40, 8);
    think1(e, ci);
    expect("held at the start", e.held, 1);
    expect("no touch damage while held", atk(), 0);
    expect("its value kept", e.attack_kept, 5);
    think1(e, ci);
    expect("player in room 2: still held", e.held, 1);
    target(0, 0);
    think1(e, ci);
    expect("no target: still held", e.held, 1);
    target(20, 8);
    think1(e, ci);
    expect("player in its room: released", e.held, 0);
    expect("touch damage back", atk(), 5);
  }
  {   // the AI's show while held: released, its look the AI's (the engine's show no longer comes)
    Enemy e;
    stf(base, obj + kAttack, 5.0f);
    target(40, 8);
    think1(e, ci);
    ExeHost h(nullptr, base, obj, e, sv, ci);
    h.ext(37, &one, 1);
    expect("show: released", e.held, 0);
    expect("show: shown (the AI's look)", e.shown, 1);
    expect("show: touch damage back", atk(), 5);
  }
  {   // hide and opacity release it too
    Enemy e;
    stf(base, obj + kAttack, 5.0f);
    target(40, 8);
    think1(e, ci);
    ExeHost h(nullptr, base, obj, e, sv, ci);
    h.ext(37, &zero, 1);
    expect("hide: released", e.held, 0);
    expect("hide: touch damage back", atk(), 5);
    Enemy e2;
    think1(e2, ci);
    ExeHost h2(nullptr, base, obj, e2, sv, ci);
    const double half = 50.0;
    h2.ext(34, &half, 1);
    expect("opacity: released", e2.held, 0);
    expect("opacity: shown", e2.shown, 1);
  }
  {   // harmless during the hold: kept 0 after it, back once harmless is off
    Enemy e;
    stf(base, obj + kAttack, 5.0f);
    target(40, 8);
    think1(e, ci);
    {
      ExeHost h(nullptr, base, obj, e, sv, ci);
      h.ext(41, &one, 1);
    }
    expect("harmless while held: 0", atk(), 0);
    expect("harmless while held: value kept", e.attack_kept, 5);
    target(20, 8);
    think1(e, ci);
    expect("released, harmless on: still 0", atk(), 0);
    {
      ExeHost h(nullptr, base, obj, e, sv, ci);
      h.ext(41, &zero, 1);
    }
    expect("harmless off: back", atk(), 5);
    Enemy e2;   // harmless off while still held: stays 0 until the release
    target(40, 8);
    think1(e2, ci);
    {
      ExeHost h(nullptr, base, obj, e2, sv, ci);
      h.ext(41, &one, 1);
      h.ext(41, &zero, 1);
    }
    expect("harmless on / off while held: 0", atk(), 0);
    target(20, 8);
    think1(e2, ci);
    expect("then released: back", atk(), 5);
  }
  {   // dying while held: its value back (for a revive), the hold over
    Enemy e;
    stf(base, obj + kAttack, 5.0f);
    target(40, 8);
    think1(e, ci);
    base[obj + kDying] = 1;
    think1(e, ci);
    expect("dying: value back", atk(), 5);
    expect("dying: not held", e.held, 0);
    base[obj + kDying] = 0;
    think1(e, ci);
    expect("revived: held again", e.held, 1);
    expect("revived: no touch damage", atk(), 0);
    target(20, 8);
    think1(e, ci);
  }
  {   // a class without the flag (or without show_at_start): never held
    ClassInfo c2 = ci;
    c2.hidden_start = false;
    Enemy e;
    stf(base, obj + kAttack, 5.0f);
    target(40, 8);
    think1(e, c2);
    expect("no flag: not held", e.held, 0);
    expect("no flag: touch damage", atk(), 5);
    ClassInfo c3 = ci;
    c3.show_at_start = false;
    Enemy e3;
    think1(e3, c3);
    expect("no show_at_start: not held", e3.held, 0);
  }
  {   // the imp (docs/research/ai_copies/imp.md "Only my AI"): its activation leaves sprite 0 hidden ("Idle" 0 / 2) or
      // already shown ("Idle" 1); the hold changes neither, and the release shows it
    const uint32_t lst = 0x9000, spr = 0x9100, vt = 0x9200;
    st32(base, obj + kSprites + 4, lst);
    st32(base, obj + kSprites + 8, lst + 4);
    st32(base, lst, spr);
    st32(base, spr, vt);
    st32(base, spr + 4, 0xA000);   // (its inner object: sprite0 wants one)
    st32(base, vt + 0x20, kFnSprShow);
    sv.spr_show = show_stub;
    for (int idle1 = 0; idle1 < 2; idle1++) {
      base[spr + kSprVisible] = uint8_t(idle1);
      Enemy e;
      stf(base, obj + kAttack, 5.0f);
      target(40, 8);
      think1(e, ci);
      expect(idle1 ? "imp Idle 1: still shown while held" : "imp Idle 0: still hidden while held",
             base[spr + kSprVisible], idle1);
      expect("imp: no touch damage while held", atk(), 0);
      target(20, 8);
      think1(e, ci);
      expect("imp: shown once a player is in its room", base[spr + kSprVisible], 1);
      expect("imp: the engine's show done", e.shown, 1);
      expect("imp: touch damage back", atk(), 5);
    }
    sv.spr_show = nullptr;
    st32(base, obj + kSprites + 4, 0);
    st32(base, obj + kSprites + 8, 0);
  }
  std::printf(fails ? "%d failed\n" : "hidden_start: all passed\n", fails);
  return fails ? 1 : 0;
}
