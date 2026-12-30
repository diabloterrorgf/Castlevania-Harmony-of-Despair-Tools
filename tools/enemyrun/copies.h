// copies.h: the proof for copies of base-game enemies (T-em-script-enemies step 9), part of runner.cpp:
//
//   hodenemy_run.exe copies FILE    the rows of `compare`, and "copy CLASS MODE" (1 beside its own AI, 2 instead of it) in each
//                                   case: the copy's whole engine (hodai_exe.h with the class's own data, bcxclasses.h) runs twice
//                                   in the same made-up game, once on the bytecode and once on the Lua.
//
// Made up: the object's memory, its sprites, the answers of the game's functions, what its class's own code does to it before
// and between, hits, death and revival. After every frame all of its memory has to be the same, every call of the game with its
// arguments, the random numbers, the clock and what the engine keeps for it.
#pragma once

#include <memory>

#ifndef REX_PHYSICAL_OFFSET_IN_CODE
#define REX_PHYSICAL_OFFSET_IN_CODE 0   // (hodai_sound.h: no guest here)
#endif
#include "../enemyai/hodai_exe.h"

static const char* const kCopyClasses[] = {
#define HOD_CAI_CLASS(n, f, v, t, e, b) n,
#include "clonesai_gen.inc"
#undef HOD_CAI_CLASS
};
constexpr int kNumBase = (int)(sizeof kCopyClasses / sizeof kCopyClasses[0]);
static const char* bcx_base_name(int c) { return kCopyClasses[c]; }
#include "../hodproxy/bcxclasses.h"

namespace copies {

using namespace hodexe;
constexpr uint32_t kObj = 0x10000, kObjBytes = 0x14000, kArena = 0x30000, kStage = 0x2000, kStageAt = 0x1000, kHard = 0x1010, kSprAt = 0x4000;
constexpr int kFns = 40;

struct World {
  std::vector<uint8_t> mem = std::vector<uint8_t>(kArena);
  Rng r{1};
  std::string calls;
  bool ground = true, wall[2] = {}, ledge = false, water = false, sight = true, path = false;
  uint8_t* b() { return mem.data(); }
  void add(const char* fmt, ...) {
    char t[512];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(t, sizeof t, fmt, ap);
    va_end(ap);
    calls += t;
  }
};
static World* g_w;

template <int I>
static void fn(void*, uint8_t*) {}
template <int... I>
static GuestFn fn_at(int i, std::integer_sequence<int, I...>) {
  static const GuestFn all[] = {&fn<I>...};
  return all[i];
}
static GuestFn fn_of(int i) { return fn_at(i, std::make_integer_sequence<int, kFns>{}); }
static int index_of(GuestFn f) {
  for (int i = 0; i < kFns; i++)
    if (fn_of(i) == f) return i;
  return -1;
}
enum Fn { SET_ANIM, ON_GROUND, WALL_L, WALL_R, FLOOR, CELL, FLOOR_FLAG, SPR_FLIP, FACE_TO, TURN_FN, SPR_POS, SPR_PLACE, SPR_SHOW, DM_LATCH, DM_STEP, HANDLE, SPR_OFF,
          OWN_CHECK, BOX_FRAME, BOX_COUNT, SOUND, SCALE, WATER, VOICE, ONLINE };

static bool ok_fn(uint8_t*, uint32_t a, uint32_t n, uint32_t align) { return a >= 0x1000 && !(a & (align - 1)) && (uint64_t)a + n <= kArena; }
static bool answer(GuestFn f, const uint64_t* a, int n, const double* f1, const double* f2, uint64_t* r3) {
  World& w = *g_w;
  const int i = index_of(f);
  uint64_t out = 0;
  switch (i) {
    case ON_GROUND: out = w.ground; break;
    case WALL_L: out = w.wall[0] ? 3 : 0; break;
    case WALL_R: out = (uint64_t)(int64_t)(w.wall[1] ? -3 : 0); break;
    case FLOOR: case FLOOR_FLAG: out = w.ledge ? 0 : (uint64_t)(int64_t)-6; break;
    case OWN_CHECK: out = w.wall[0] || w.wall[1]; break;
    case BOX_COUNT: out = 1; break;
    case WATER: out = w.water; break;
    case SPR_FLIP: st32(w.b(), (uint32_t)a[0] + kSprFlip, (uint32_t)a[1]); break;
    case SPR_SHOW: w.b()[(uint32_t)a[0] + kSprVisible] = (uint8_t)a[1]; break;
    case SET_ANIM: st32(w.b(), (uint32_t)a[0] + kSpriteAnim, (uint32_t)a[1]), w.b()[(uint32_t)a[0] + kSpritePlaying] = 1; break;
  }
  if (i == SOUND) {   // (by name: two numbers can have one)
    const size_t k = (size_t)a[0];
    w.add(" sound %s", k < g_sound_names.size() ? g_sound_names[k].c_str() : "?");
  } else {
    w.add(" %d(", i);
    for (int k = 0; k < n; k++) w.add("%llx ", (unsigned long long)a[k]);
    if (f1) w.add("%.9g ", *f1);
    if (f2) w.add("%.9g ", *f2);
    w.add(")");
  }
  if (r3) *r3 = out;
  return true;
}
static Services services(int c) {
  Services s;
  s.call = [](void*, uint8_t*, GuestFn f, const uint64_t* a, int n, const double* f1, uint64_t* r3) { return answer(f, a, n, f1, nullptr, r3); };
  s.call_data = [](void*, uint8_t*, GuestFn f, const uint64_t* a, int n, const double* f1, uint8_t* data, uint32_t len, uint64_t* r3) {
    for (uint32_t k = 0; k < len; k++) g_w->add("%02x", data[k]);
    return answer(f, a, n, f1, nullptr, r3);
  };
  s.call2 = [](void*, uint8_t*, GuestFn f, const uint64_t* a, int n, double f1, double f2, uint64_t* r3) { return answer(f, a, n, &f1, &f2, r3); };
  s.ok = ok_fn;
  s.set_anim = fn_of(SET_ANIM), s.on_ground = fn_of(ON_GROUND), s.wall_left = fn_of(WALL_L), s.wall_right = fn_of(WALL_R), s.floor_q = fn_of(FLOOR), s.cell = fn_of(CELL);
  s.floor_flag = fn_of(FLOOR_FLAG), s.stage_var = kStageAt, s.sprite_flip = true, s.spr_flip = fn_of(SPR_FLIP), s.spr_get = true, s.face_to = fn_of(FACE_TO);
  s.turn_ok = true, s.turn_fn = fn_of(TURN_FN), s.sync_ok = true, s.spr_pos = fn_of(SPR_POS), s.spr_place = fn_of(SPR_PLACE), s.spr_show = fn_of(SPR_SHOW);
  s.handle_obj = fn_of(HANDLE), s.spr_off = fn_of(SPR_OFF);
  s.sound = fn_of(SOUND), s.scale = fn_of(SCALE), s.water = fn_of(WATER), s.pic_ok = true, s.hard_var = kHard, s.anim_keep = true, s.online = fn_of(ONLINE);
  s.shoot = [](void*, uint8_t*, uint32_t, const uint8_t* q) {
    g_w->add(" shot ");
    for (int k = 0; k < 60; k++) g_w->add("%02x", q[k]);
    return true;
  };
  s.say = [](uint32_t, const char* t) {   // (the old bytecode kept ASCII, 63 letters)
    std::string x;
    for (const char* p = t; *p; p++)
      if (((unsigned char)*p & 0xC0) != 0x80) x += (unsigned char)*p < 0x80 ? *p : '?';
    g_w->add(" say %s", x.substr(0, 63).c_str());
  };
  s.effect = [](void*, uint8_t*, int a, double x, double y) { return g_w->add(" effect %d %.9g %.9g", a, x, y), true; };
  s.sight = [](void*, uint8_t*, double, double, double, double, double* wall) { return *wall = g_w->sight ? 0.0 : 1.0, true; };
  s.own_sound = [](void*, uint8_t*, uint32_t, int n, double, double) { return g_w->add(" own_sound %d", n), true; };
  s.path_step = [](uint8_t*, uint32_t, double speed, bool, double* vx, double* vy) { return *vx = speed, *vy = speed / 2, g_w->path ? 1 : -1; };
  s.path_has = [](uint8_t*, uint32_t) { return (int)g_w->path; };
  for (const auto& ac : ::kAttack)
    if (!strcmp(ac.name, bcx_base_name(c))) s.own_atk = ac.atk, s.own_atk_n = (uint8_t)ac.n;
  return s;
}

// The object as its class's activation leaves it
static void place(World& w, uint32_t seed, int c) {
  uint8_t* b = w.b();
  Rng& r = w.r = Rng{seed * 2654435761u + 77};
  st32(b, kStageAt, kStage), b[kHard] = (uint8_t)r.upto(2);
  for (uint32_t a = kObj + 0x300; a < kObj + kObjBytes; a++) b[a] = (uint8_t)(r.upto(4) ? 0 : r.upto(3));   // (its class's own fields)
  st32(b, kObj + kHandle, 0x10000 + seed);
  stf(b, kObj + kPosX, 600), stf(b, kObj + kPosY, 300), stf(b, kObj + kSpawnX, 600), stf(b, kObj + kSpawnY, 300);
  stf(b, kObj + kHp, 100), stf(b, kObj + kHpMax, 100), stf(b, kObj + hodexe::kAttack, 12), stf(b, kObj + kGravityK, 1);
  stf(b, kObj + 120, r.upto(2) ? 1.f : -1.f);
  b[kObj + kActivated] = 0;
  b[kObj + kGravityOn] = 1, b[kObj + kCollide] = bcx_info(c).collides;
  // two lists of sprites, each sprite with an inner object
  for (int l = 0; l < 2; l++) {
    const uint32_t list = kSprAt + 0x100 * (uint32_t)l, at = kObj + (l ? 244u : 260u);
    st32(b, at + 4, list), st32(b, at + 8, list + 16), st32(b, at + 12, list + 16);
    for (uint32_t k = 0; k < 4; k++) {
      const uint32_t s = kSprAt + 0x1000 + 0x400 * (k + 4 * (uint32_t)l);
      st32(b, list + 4 * k, s), st32(b, s, 0x3000), st32(b, s + 4, s + 0x200);
      b[s + kSprVisible] = 1;
    }
  }
}
// What happens to it in a frame besides its AI
static void live(World& w, int f) {
  uint8_t* b = w.b();
  Rng& r = w.r;
  b[kObj + kActivated] = f >= 3;
  if (r.chance(0.05)) w.ground = !w.ground;
  if (r.chance(0.2)) w.ground = true;
  b[kObj + 294] = !w.ground;
  for (bool* p : {&w.wall[0], &w.wall[1], &w.ledge, &w.water, &w.path})
    if (r.chance(*p ? 0.15 : 0.04)) *p = !*p;
  if (r.chance(0.05)) w.sight = !w.sight;
  if (r.chance(0.04)) stf(b, kObj + kTgtX, r.chance(0.15) ? 0.f : (float)(600 + (r.unit() * 2 - 1) * 300)), stf(b, kObj + kTgtY, ldf(b, kObj + kTgtX) == 0 ? 0.f : (float)(300 + (r.unit() * 2 - 1) * 90));
  if (r.chance(0.02)) stf(b, kObj + kHp, (float)(1 + r.upto(100)));
  const bool dying = b[kObj + kDying];
  if (r.chance(dying ? 0.1 : 0.002)) b[kObj + kDying] = !dying;
  for (uint32_t k = 0; k < 8; k++)
    if (r.chance(0.1)) b[kSprAt + 0x1000 + 0x400 * k + kSpritePlaying] = 0;
  for (const auto& [p, v] : {std::pair{kPosX, kVelX}, std::pair{kPosY, kVelY}}) {
    const float x = ldf(b, kObj + p) + ldf(b, kObj + v) / 60;
    stf(b, kObj + p, std::isfinite(x) && x > 50 && x < 3000 ? x : 600.f);
  }
}
// Its class's own think: turns it, moves it, goes from state to state
static void own_think(World& w, int c) {
  uint8_t* b = w.b();
  Rng& r = w.r;
  const ClassInfo& ci = bcx_info(c);
  w.add(" own");
  if (r.chance(0.1)) stf(b, kObj + 120, -ldf(b, kObj + 120));
  if (r.chance(0.1)) stf(b, kObj + kVelX, (float)((r.unit() * 2 - 1) * 200));
  if (r.chance(0.1)) stf(b, kObj + kVelY, (float)((r.unit() * 2 - 1) * 200));
  if (ci.state_off && r.chance(0.05)) st32(b, kObj + ci.state_off, (uint32_t)r.upto(8));
  for (uint32_t k = 0; k < 4; k++)
    if (r.chance(0.03)) st32(b, kSprAt + 0x1000 + 0x400 * k + kSprFlip, (uint32_t)r.upto(2) * 2);
}

struct LuaAi final : hodexe::Script {   // (as OpenHoD's bh_clonescript.h)
  EnemyScript* es;
  uint64_t next = 1;
  bool dead = false, skipped = false;
  explicit LuaAi(EnemyScript* e) : es(e) {}
  std::shared_ptr<void> born() override {
    return std::shared_ptr<uint64_t>(new uint64_t(next++), [e = es](uint64_t* p) { enemy_script_gone(e, *p), delete p; });
  }
  bool step(void*, uint8_t*, void* life, hodai::Host& h, bool hit, double dt, double* time, double* entered) override {
    const uint64_t id = *(uint64_t*)life;
    if (hit) enemy_script_hurt(es, id);
    EnemyTurn turn;
    turn.time = time, turn.entered = entered;
    const EnemyThink t = enemy_script_think(es, id, h, dt, &turn);
    skipped |= t == EnemyThink::SKIPPED;
    return !(dead |= t == EnemyThink::DEAD);
  }
  void pass(void* life, double dt) override { enemy_script_pass(es, *(uint64_t*)life, dt); }
};

static std::string kept(const hodexe::Enemy& e) {   // (a move's speed: the engine takes it without its sign)
  char t[600];
  snprintf(t, sizeof t, "move %d %.9g home %.17g leash %.9g in %.17g g%d w%d rng %u pdir %d hold %d at %.17g side %d away %d at %.17g jump %.9g atk %d %d vel %.9g %.9g harm %d hid %d time %.17g entered %.17g frame %u",
           e.move, fl(std::fabs(e.speed)), e.home_x, fl(e.leash), e.time_in_state, e.gravity, e.walls, e.rng, e.pdir, e.hold, e.hold_at, e.side, e.own_away, e.own_at, fl(e.jumped), e.atk_on, e.atk_idx,
           fl(e.vel_x), fl(e.vel_y), e.harmless, e.hid, e.vm.time, e.vm.entered, e.vm.frame);
  return t;
}
// A speed the script works out is a 32-bit number on its way to the engine, the old one's was not (bh_enemyscript.h: so a written
// number is the same in both): the object's speed, and its place with it, can be a step of a float apart. No more than that,
// and the next frame begins alike again. False: they differ
static bool settle(World* w, size_t* rounded) {
  bool any = false;
  for (const uint32_t at : {kPosX, kPosY, kVelX, kVelY, kPrevX, kPrevY}) {
    const float a = ldf(w[0].b(), kObj + at), b = ldf(w[1].b(), kObj + at);
    if (a == b) {   // (0 and -0)
      memcpy(w[1].b() + kObj + at, w[0].b() + kObj + at, 4);
      continue;
    }
    if (!(std::fabs((double)a - b) <= 2.4e-7 * std::fmax(std::fabs(a), std::fabs(b)))) return false;
    memcpy(w[1].b() + kObj + at, w[0].b() + kObj + at, 4), any = true;
  }
  *rounded += any;
  return true;
}
constexpr uint32_t kRounded[] = {kPosX, kPosY, kVelX, kVelY, kPrevX, kPrevY};
struct Six {   // (those six before a think: a tape has the ones the old engine changed)
  uint32_t v[6];
  explicit Six(World& w) {
    for (int i = 0; i < 6; i++) v[i] = ld32(w.b(), kObj + kRounded[i]);
  }
};
#if HOD_OLD_AI
static std::string life(int c, int mode, const hodai::Program& prg, EnemyScript* es, uint32_t seed, int frames, std::set<int>* seen, size_t* acted, size_t* rounded, Tape* tape) {
  Sum sum;
  World w[2];
  hodexe::Enemy e[2];
  LuaAi lua(es);
  const ClassInfo& ci = bcx_info(c);
  Services sv[2] = {services(c), services(c)};
  sv[1].script = &lua;
  static const hodai::Program none;
  for (World& x : w) place(x, seed, c);
  Six before(w[0]);
  for (int f = 0; f < frames; f++) {
    budget_new_frame();
    for (int k = 0; k < 2; k++) {
      g_w = &w[k];
      w[k].calls.clear();
      live(w[k], f);
      if (!k) before = Six(w[0]);
      hodexe::think(nullptr, w[k].b(), kObj, 1.0 / 60, mode, k ? none : prg, e[k], sv[k], ci, [&] { own_think(w[k], c); });
    }
    const Six after(w[0]);
    if (e[0].started) seen->insert(e[0].vm.state);
    *acted += w[0].calls != " own" && !w[0].calls.empty();
    std::string bad;
    char t[200];
    if (lua.dead || lua.skipped) bad = std::string(lua.dead ? "the script is off: " : "the script found no room: ") + g_log;
    else if (w[0].calls != w[1].calls) bad = "calls\n  old" + w[0].calls + "\n  new" + w[1].calls;
    else if (kept(e[0]) != kept(e[1])) bad = "kept\n  old " + kept(e[0]) + "\n  new " + kept(e[1]);
    else if (w[0].mem != w[1].mem && !(settle(w, rounded) && w[0].mem == w[1].mem))
      for (uint32_t a = 0; a < kArena && bad.empty(); a++)
        if (w[0].mem[a] != w[1].mem[a]) snprintf(t, sizeof t, "memory at %X (object + %X): %02X, new %02X", a, a - kObj, w[0].mem[a], w[1].mem[a]), bad = t;
    if (!bad.empty()) {
      snprintf(t, sizeof t, "seed %u, frame %d, old state %d: ", seed, f, e[0].vm.state);
      return t + bad;
    }
    if (!tape->on) continue;
    tape->text(w[0].calls);
    uint64_t changed = 0;
    for (int i = 0; i < 6; i++) changed |= (uint64_t)(after.v[i] != before.v[i]) << i;
    tape->num(changed);
    for (int i = 0; i < 6; i++)
      if (changed >> i & 1) tape->raw(after.v[i]);
    sum.add(kept(e[0])), sum.add(w[0].mem.data(), w[0].mem.size());
    if (f % Tape::kHashEvery == Tape::kHashEvery - 1 || f == frames - 1) tape->raw((uint32_t)sum.h);
  }
  return "";
}
#endif
// The same life of a copy with its AI in Lua alone, against a tape
static std::string replay(int c, int mode, EnemyScript* es, uint32_t seed, int frames, Tape* tape) {
  World w;
  hodexe::Enemy e;
  LuaAi lua(es);
  Services sv = services(c);
  sv.script = &lua;
  static const hodai::Program none;
  Sum sum;
  g_w = &w;
  place(w, seed, c);
  for (int f = 0; f < frames; f++) {
    budget_new_frame();
    w.calls.clear();
    live(w, f);
    Six old(w);
    hodexe::think(nullptr, w.b(), kObj, 1.0 / 60, mode, none, e, sv, bcx_info(c), [&] { own_think(w, c); });
    char t[200];
    snprintf(t, sizeof t, "seed %u, frame %d: ", seed, f);
    const std::string calls = tape->text();
    const uint64_t changed = tape->num();
    for (int i = 0; i < 6; i++)
      if (changed >> i & 1) old.v[i] = tape->raw<uint32_t>();
    const bool last = f % Tape::kHashEvery == Tape::kHashEvery - 1 || f == frames - 1;
    const uint32_t want = last ? tape->raw<uint32_t>() : 0;
    if (tape->bad) return t + std::string("the tape ends or is damaged");
    if (lua.dead || lua.skipped) return t + std::string(lua.dead ? "the script is off: " : "the script found no room: ") + g_log;
    if (calls != w.calls) return t + std::string("calls\n  old") + calls + "\n  new" + w.calls;
    for (int i = 0; i < 6; i++) {
      float a;
      memcpy(&a, &old.v[i], 4);
      const float b = ldf(w.b(), kObj + kRounded[i]);
      if (a != b && !(std::fabs((double)a - b) <= 2.4e-7 * std::fmax(std::fabs(a), std::fabs(b)))) {
        const std::string at = t;
        snprintf(t, sizeof t, "object + %X: %.9g, new %.9g", kRounded[i], a, b);
        return at + t;
      }
      st32(w.b(), kObj + kRounded[i], old.v[i]);
    }
    sum.add(kept(e)), sum.add(w.mem.data(), w.mem.size());
    if (last && want != (uint32_t)sum.h) return t + std::string("its memory or what the engine keeps, in one of the last ") + std::to_string(Tape::kHashEvery) + " frames\n  now " + kept(e);
  }
  return "";
}

static int run(const std::string& path) {
  Case c;
  std::string tape_to;
  int failed = 0, cases = 0, cls = -1, mode = 0;
  size_t frames = 0;
  g_seed.set("7");   // (both sides draw the same)
  for (const auto& r : read_rows(path)) {
    if (r[0] == "soundnames") read_sounds(r[1]);
    else if (r[0] == "case") c = Case(), c.name = r[1], cls = -1, tape_to.clear();
    else if (r[0] == "tape") tape_to = r[1];
    else if (r[0] == "hai") {
      if (!read_file(r[1], &c.hai)) return fprintf(stderr, "can't read %s\n", r[1].c_str()), 2;
    } else if (r[0] == "copy") {
      for (int k = 0; k < kNumBase; k++)
        if (r[1] == kCopyClasses[k]) cls = k;
      mode = atoi(r[2].c_str());
    } else if (r[0] == "state" || r[0] == "value" || r[0] == "ownshot") {
    } else if (r[0] == "replay") {
      cases++;
      g_log.clear();
      Tape tape;
      std::string bad = cls < 0 ? "no such class" : read_tape(r[4], &tape);
      auto es = enemy_script_load(c.def, keep_log);
      if (bad.empty() && !es->error.empty()) bad = es->error;
      const int seeds = atoi(r[1].c_str()), n = atoi(r[2].c_str());
      for (int s = 1; s <= seeds && bad.empty(); s++) bad = replay(cls, mode, es.get(), (uint32_t)s, n, &tape), frames += (size_t)n;
      if (bad.empty()) bad = tape_end(r, tape);
      failed += !bad.empty();
      printf("%s\t%s\t%s\n", bad.empty() ? "same" : "DIFFERENT", c.name.c_str(), bad.c_str());
      fflush(stdout);
#if HOD_OLD_AI
    } else if (r[0] == "run") {
      cases++;
      g_log.clear();
      hodai::Program prg;
      std::string bad;
      std::set<int> seen;
      size_t acted = 0, rounded = 0;
      if (cls < 0) bad = "no such class";
      else if (!prg.load((const uint8_t*)c.hai.data(), (uint32_t)c.hai.size())) bad = "its bytecode does not load";
      auto es = enemy_script_load(c.def, keep_log);
      if (bad.empty() && !es->error.empty()) bad = es->error;
      Tape tape;
      tape.on = !tape_to.empty();
      const int seeds = atoi(r[1].c_str()), n = atoi(r[2].c_str());
      for (int s = 1; s <= seeds && bad.empty(); s++) bad = life(cls, mode, prg, es.get(), (uint32_t)s, n, &seen, &acted, &rounded, &tape), frames += (size_t)n;
      if (bad.empty() && tape.on && !write_file(tape_to, tape.data)) bad = "can't write its tape";
      failed += !bad.empty();
      printf("%s\t%s\t%zu of %d states\t%zu frames with calls, %zu with a speed rounded\t%s\n", bad.empty() ? "same" : "DIFFERENT", c.name.c_str(), seen.size(), prg.nstates, acted, rounded, bad.c_str());
      fflush(stdout);
#endif
    } else if (!def_row(r, &c.def)) return fprintf(stderr, "unknown row %s\n", r[0].c_str()), 2;
  }
  printf("%d scripts, %d different, %zu frames\n", cases, failed, frames);
  return failed ? 1 : 0;
}

}  // namespace copies
