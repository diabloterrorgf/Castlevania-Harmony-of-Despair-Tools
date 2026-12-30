// bh_enemybrain.h: the brain of script enemies (OpenHoD; T-em-script-enemies, HoD Tools docs/research/
// SCRIPT_ENEMIES_PLAN.md): between their body (src/hod/scriptenemy/brain.h, the enemy in the game) and their script
// (proxy/hodproxy/behaviour/bh_enemyscript.h, Lua or WebAssembly states and the me: calls). Included by bh_host.cpp behind
// bh_engine.h; its test includes it the same way.
//
// One script a kind, read from the kind's package when the game first makes such an enemy. The "script" object of
// openhod_enemies.json:
//
//   "script": {"file": "scripts/snort.lua",            or .wasm
//              "sounds": ["squeal"], "shots": ["mud"],  (may be left out) the enemy's own that its script uses
//              "limits": {"shots_a_frame": 3, "shots_a_second": 8, "sounds_a_frame": 2, ...},   what one enemy may make
//              "debug": false}
//
// BodyHost carries the script's calls out on the body, as today's engine in an enemy's own module does (HoD Tools
// tools/enemyai/hodai_engine.cpp GameHost, "only my AI", an enemy with a box of its own; the same rules in PowerPC for the
// enemies made from scratch: hodlib/scratch/ailib.py): the movement each frame, jumps that rise as high as asked, walls,
// ledges and slopes by the game's rules (hodai_game.h), its own fall while walls are off, the leash, looks and senses.
// A call it can't carry out does nothing and says so once: an enemy that is no copy of one of the game's has no path of a
// level, no attacks, states or forms of an original.
//
// Online every PC runs every enemy; its owner decides its states (scriptenemy/wire.h, src/online/game/enemywords.h). A state
// that begins is a word: the state and the script's values (bh_enemyscript.h EnemyWord), the random number, how the enemy moves
// and looks. A PC that follows takes the owner's word before the next think and never begins a state by itself.
#pragma once

#include <algorithm>
#include <cmath>
#include <memory>
#include <mutex>
#include <string>
#include <unordered_map>
#include <utility>

#include "../scriptenemy/brain.h"
#include "../scriptenemy/wire.h"
#include "proxy/enemyai/hodai_game.h"
#include "proxy/hodproxy/behaviour/bh_enemyscript.h"

namespace bh {

// What the brain asks the game for (bh_host.cpp; a test: its own)
struct EnemyBrainEnv {
  void (*log)(const char* line) = nullptr;
  bool (*read)(uint32_t package, const std::string& path, std::string* out) = nullptr;
  int (*sound_id)(const char* name) = nullptr;
  // hodai::SeedNet, and online the host's stage seed
  int (*net)(uint8_t* base, uint32_t* stage) = nullptr;
  const hodai::SeedSwitch* seeds = nullptr;
  ::hod::scriptenemy::Wire* wire = nullptr;   // online; null: every enemy is this PC's
  int (*role)() = nullptr;   // hod.is_host without a script mod: 0 offline, 1 the host, 2 a guest (bh_net.h). Any thread
};

// "limits" (null: none) into the guards. "" or what is wrong with it
static std::string enemy_limits_read(const ::hod::json::Value* l, EnemyGuards* guards) {
  using ::hod::json::Value;
  if (!l) return "";
  if (!l->IsObject()) return "\"limits\" must be an object";
  for (const auto& [key, v] : l->fields) {
    int EnemyGuards::*at = nullptr;
    for (const auto& g : kEnemyGuardKeys)
      if (key == g.key) at = g.at;
    if (!at) return "\"limits\" has no \"" + key + "\"";
    if (v.type != Value::Type::Number || v.number != std::floor(v.number) || v.number < 0 || v.number > 1e9)
      return "\"limits\": " + key + " must be a whole number, 0 or more";
    guards->*at = (int)v.number;
  }
  return "";
}
// The kind's "script" object into a definition (all but the code). "" or what is wrong with it
static std::string enemy_script_read(const ::hod::scriptenemy::Kind& k, EnemyScriptDef* d, std::string* file) {
  using ::hod::json::Value;
  d->id = k.id;
  for (const auto& a : k.anims) d->anims.push_back(a.name);
  d->sounds = k.sounds;
  for (const auto& s : k.shots) d->shots.push_back(s.name);
  for (const auto& r : k.lets_go) d->lets_go.push_back(r.name);
  for (const auto& p : k.parts) d->parts.push_back({p.name, p.count});
  if (!k.script.IsObject()) return "\"script\" must be an object";
  *file = k.script.Str("file");
  const auto ends = [&](const char* e) { return file->size() > strlen(e) && !_stricmp(file->c_str() + file->size() - strlen(e), e); };
  d->wasm = ends(".wasm");
  if (!d->wasm && !ends(".lua")) return "\"file\" must name a .lua or .wasm file of the package";
  d->debug = k.script.Bool("debug", false);
  // (a script may list the ones it uses; they are the enemy's own, from its data)
  for (const auto& [key, have] : {std::pair{"sounds", &d->sounds}, std::pair{"shots", &d->shots}}) {
    const Value* v = k.script.Get(key);
    if (!v) continue;
    if (!v->IsArray()) return std::string("\"") + key + "\" must be a list of names";
    for (const Value& n : v->items) {
      if (!n.IsString()) return std::string("\"") + key + "\" must be a list of names";
      if (std::find(have->begin(), have->end(), n.text) == have->end()) return std::string("\"") + key + "\": the enemy has no \"" + n.text + "\"";
    }
  }
  return enemy_limits_read(k.script.Get("limits"), &d->guards);
}

// One enemy's settings, kept from think to think
struct BodyMoves {
  int move = -1;        // hodlib/enemyai.MOVES, 8: velocity; -1: the script never said
  double speed = 0;     // px a 1/60 s, as the Host gets it
  double vx = 0, vy = 0;
  bool fresh = false;   // the script said that velocity in this think
  bool driven = false;  // the speed it has now is one its script said
  bool walled = false;  // its walls were on in the last think too: the game has asked its floor since
  double leash = 0;
  int gravity = -1;     // what the script said last; -1: nothing, as its kind has it
  double jumped = 0;    // a jump of this think, its height: worked out again with the speed the move ends with
  hodgame::JumpCache jump;
  double fall_t = 0;    // how long it has been falling by itself (walls off: the game's gravity is off then)
  double attack_left = 0;                 // seconds its body still hurts for `attack`
  bool harmless = false, bites = false;   // what the script said; an attack hurts all the same, until `harmless` again
  uint32_t rng = 1;
  // its looks as the script set them last (the body can only be told)
  float offset_x = 0, offset_y = 0;
  double opacity = 100, rotation = 0, scale = 1;
  bool shown = true;
};

// A word's bytes, little-endian: i32 state, u32 random number, u8 flags, i8 facing, i8 move, i8 gravity as the script said it,
// i16 animation, 8 f32 (speed, vx, vy, leash, attack_left, offset x and y, scale), 2 f32 (opacity, rotation), with kWordParts its parts
// (u32 how many, then each: u32 round, i16 animation, u8 1 shown 2 harmless, 4 f32 x, y, turn, opacity), then the values
struct BodyWord {
  EnemyWord script;
  BodyMoves moves;      // (what goes over of them)
  int facing = -1, anim = 0;
  bool walls = false, falls = false;
  std::vector<::hod::scriptenemy::PartLook> parts;
};
constexpr size_t kBodyWordHead = 54, kBodyWordPart = 23;
enum : uint8_t { kWordValuesHere = 1, kWordHarmless = 2, kWordShown = 4, kWordWalls = 8, kWordFalls = 16, kWordParts = 32, kWordFlags = 63 };

static std::vector<uint8_t> enemy_word_pack(const BodyWord& w) {
  std::vector<uint8_t> out;
  const auto put = [&](const auto& v) {
    uint8_t b[sizeof v];
    memcpy(b, &v, sizeof v);
    out.insert(out.end(), b, b + sizeof v);
  };
  const BodyMoves& m = w.moves;
  put(w.script.state), put(m.rng);
  put((uint8_t)((w.script.has_values ? kWordValuesHere : 0) | (m.harmless ? kWordHarmless : 0) | (m.shown ? kWordShown : 0) | (w.walls ? kWordWalls : 0) |
                (w.falls ? kWordFalls : 0) | (w.parts.empty() ? 0 : kWordParts)));
  put((int8_t)w.facing), put((int8_t)m.move), put((int8_t)m.gravity), put((int16_t)w.anim);
  for (const double v : {m.speed, m.vx, m.vy, m.leash, m.attack_left, (double)m.offset_x, (double)m.offset_y, m.scale, m.opacity, m.rotation}) {
    const float f = (float)v;
    put(std::isfinite(f) ? f : 0.f);
  }
  if (!w.parts.empty()) put((uint32_t)w.parts.size());
  for (const auto& p : w.parts) {
    put(p.round), put((int16_t)p.anim), put((uint8_t)((p.shown ? 1 : 0) | (p.harmless ? 2 : 0)));
    for (const float v : {p.x, p.y, p.turn, p.opacity}) put(v);
  }
  out.insert(out.end(), w.script.values.begin(), w.script.values.end());
  return out;
}
static bool enemy_word_read(const std::vector<uint8_t>& in, BodyWord* w) {
  if (in.size() < kBodyWordHead) return false;
  const uint8_t* p = in.data();
  const auto get = [&](auto* v) { memcpy(v, p, sizeof *v), p += sizeof *v; };
  BodyMoves& m = w->moves;
  uint8_t flags = 0;
  int8_t facing = 0, move = 0, gravity = 0;
  int16_t anim = 0;
  float f[10];
  get(&w->script.state), get(&m.rng), get(&flags), get(&facing), get(&move), get(&gravity), get(&anim);
  for (float& v : f) {
    get(&v);
    if (!std::isfinite(v)) return false;
  }
  if ((flags & ~kWordFlags) || (facing != 1 && facing != -1) || move < -1 || move > 8 || gravity < -1 || gravity > 1 || anim < 0) return false;
  w->script.has_values = flags & kWordValuesHere;
  m.harmless = flags & kWordHarmless, m.shown = flags & kWordShown, w->walls = flags & kWordWalls, w->falls = flags & kWordFalls;
  w->facing = facing, m.move = move, m.gravity = gravity, w->anim = anim;
  m.speed = f[0], m.vx = f[1], m.vy = f[2], m.leash = f[3], m.attack_left = f[4], m.offset_x = f[5], m.offset_y = f[6], m.scale = f[7], m.opacity = f[8],
  m.rotation = f[9];
  if (flags & kWordParts) {
    const auto left = [&] { return (size_t)(in.data() + in.size() - p); };
    uint32_t n = 0;
    if (left() < sizeof n) return false;
    get(&n);
    if (!n || n > left() / kBodyWordPart) return false;
    w->parts.resize(n);
    for (auto& part : w->parts) {
      uint8_t looks = 0;
      int16_t shows = 0;
      get(&part.round), get(&shows), get(&looks);
      if (looks > 3 || shows < -1) return false;
      part.anim = shows, part.shown = looks & 1, part.harmless = looks & 2;
      for (float* v : {&part.x, &part.y, &part.turn, &part.opacity}) {
        get(v);
        if (!std::isfinite(*v)) return false;
      }
      if (std::fabs(part.x) > 4096 || std::fabs(part.y) > 4096 || !(part.turn >= 0 && part.turn <= 360) || !(part.opacity >= 0 && part.opacity <= 100)) return false;
    }
  }
  w->script.values.assign(p, in.data() + in.size());
  return w->script.has_values || w->script.values.empty();
}

struct BodyHost : hodai::Host {
  ::hod::scriptenemy::Body& b;
  BodyMoves& m;
  EnemyScript& es;
  std::atomic<uint64_t>& said;   // (the kind's: a bit per call that does nothing)
  double dt;
  BodyHost(::hod::scriptenemy::Body& body, BodyMoves& moves, EnemyScript& script, std::atomic<uint64_t>& s, double t)
      : b(body), m(moves), es(script), said(s), dt(t) {}

  static constexpr double kNoPlayer = 1000000, kAttackTime = 0.6, kMaxSpeed = 3000;
  bool has_box() const { return b.kind().has_box; }
  // it moves up and down too: when the script said "no gravity", or its kind has none and the script said nothing
  bool flying() const { return m.gravity == 0 || !has_box() || (m.gravity < 0 && (!b.kind().gravity || b.kind().hangs)); }
  void touch() {
    const bool hurts = !m.harmless || m.bites;
    b.SetTouch(b.kind().touch && hurts);
    b.SetAttackBoxes(hurts);
  }
  void offset(float x, float y) { b.SetOffset(m.offset_x = x, m.offset_y = y); }
  // Into a word, and as a word says
  void give(BodyWord* w) const { w->moves = m, w->facing = b.facing(), w->anim = b.anim(), w->walls = b.walls(), w->falls = b.gravity(), w->parts = b.PartsGive(); }
  void take(const BodyWord& w) {
    const BodyMoves was = std::exchange(m, w.moves);
    m.jump = was.jump;   // (worked out from numbers only)
    m.driven = was.driven, m.walled = was.walled;
    m.bites = m.attack_left > 0;
    if (has_box()) b.SetGravity(w.falls), b.SetWalls(w.walls);
    b.SetFacing(w.facing);
    if (b.anim() != w.anim) b.Play(w.anim);
    if (m.offset_x != was.offset_x || m.offset_y != was.offset_y) b.SetOffset(m.offset_x, m.offset_y);
    if (m.opacity != was.opacity) b.SetOpacity(m.opacity);
    if (m.rotation != was.rotation) b.SetRotation(m.rotation);
    if (m.scale != was.scale) b.SetScale(m.scale);
    if (m.shown != was.shown) b.Show(m.shown);
    b.PartsTake(w.parts);
    touch();
  }
  void missing(int bit, const char* call, const char* why = "does nothing yet in this version of OpenHoD") {
    if (said.fetch_or(1ull << bit) & (1ull << bit)) return;
    mod_log(*es.mod, "me:%s %s", call, why);
  }
  static size_t part(double n) { return n >= 0 && n < 4e9 ? (size_t)n : SIZE_MAX; }
  void original(int bit, const char* call) { missing(bit, call, "does nothing: this enemy is no copy of one of the game's"); }
  void velocity(double vx, double vy) {
    const auto fit = [](double v) { return (float)(std::isfinite(v) ? std::fmax(-kMaxSpeed, std::fmin(kMaxSpeed, v)) : 0); };
    b.SetVelocity(fit(vx), fit(vy));
  }
  double jump_speed(double height, double vx) {
    return m.jump.speed(height, b.gravity_scale(), std::isfinite(vx) ? std::fabs(vx) : 0);
  }

  double sensor(int id) override {
    const double x = b.x(), y = b.y(), hx = b.home_x(), hy = b.home_y();
    const bool t = b.HasTarget();
    const double tx = t ? b.target_x() : x, ty = t ? b.target_y() : y;
    switch (id) {
      case 0: return t ? std::hypot(tx - x, ty - y) : kNoPlayer;
      case 1: return std::hypot(hx - x, hy - y);
      case 2: return tx - x;
      case 3: return hx - x;
      case 4: return ty - y;
      case 5: return hy - y;
      case 6: return t && (tx - x) * b.facing() > 0;
      case 7: return b.OnFloor();
      case 8: return b.WallAhead(b.facing());
      case 9: return b.LedgeAhead(b.facing());
      case 10: return b.hp();
      case 11: return b.max_hp() > 0 ? 100.0 * b.hp() / b.max_hp() : 0;
      case 13: return b.AnimDone();
      case 14: return t;
      default: return 0;
    }
  }
  void move(int mode, double speed) override { m.move = mode, m.speed = speed; }
  void gravity(bool on) override {   // (without a box the game pulls nothing down)
    m.gravity = on;
    if (has_box()) b.SetGravity(on);
  }
  void walls(bool on) override { b.SetWalls(on); }
  void leash(double range) override { m.leash = range > 0 ? range : 0; }
  void face(int to) override {
    if (to == 1 || to == 2) return b.SetFacing(to == 1 ? -1 : 1);
    if (!b.HasTarget()) return;
    const int side = b.target_x() > b.x() ? 1 : -1;
    b.SetFacing(to == 0 ? side : -side);
  }
  void turn() override { b.SetFacing(-b.facing()); }
  void jump(double height) override {   // (from the floor only; not a number: none)
    if (!(height > 0) || !has_box() || !b.OnFloor()) return;
    if (m.gravity < 0 && !b.gravity()) gravity(true);   // (what goes up comes down, unless the script said otherwise)
    m.jumped = std::fmin(height, hodgame::kJumpMax);
    velocity(b.vx(), -jump_speed(m.jumped, b.vx()));
  }
  void anim(int n) override { b.Play(n); }
  void attack(int n) override {   // its animation, and for a moment its body hurts as its kind's does, harmless or not
    if (n < 0 || (size_t)n >= b.kind().anims.size()) return;
    b.Play(n);
    m.bites = true, m.attack_left = kAttackTime;
    touch();
  }
  void end_attack() {
    m.bites = false, m.attack_left = 0;
    touch();
  }
  void shoot(const char* key, double speed, double degrees) override {   // speed: pixels a 1/60 s
    double ox = 0, oy = 0;
    const bool from = hodai::shot_from(key, ox, oy);
    const float at[2] = {(float)ox, (float)oy};
    if (!strncmp(key, "own:", 4)) {
      const std::string name(key + 4, strcspn(key + 4, "~@"));
      const char* later = strchr(key, '~');   // (seconds it hangs in the air first: me:shoot_later)
      const double wait = later ? std::strtod(later + 1, nullptr) : 0;
      const auto& shots = b.kind().shots;
      for (size_t i = 0; i < shots.size(); ++i)
        if (shots[i].name == name) return b.Shoot(i, speed * hodai::kFps, degrees, from ? at : nullptr, wait);
      return;
    }
    // a shot of the game: from the front edge of its body at half its height, as today's engine (GameHost::shoot)
    int type = 0, id = 0;
    if (sscanf(key, "%d:%d", &type, &id) != 2) return;
    if (!from) {
      const auto& box = b.kind().box;
      const hodgame::Points p = has_box() ? hodgame::box_points(box.l, box.t, box.r, box.b) : hodgame::box_points(-8, -8, 8, 8);
      double lo = p.wy[0], hi = p.wy[0];
      for (uint32_t i = 0; i < p.nw; ++i) ox = std::fmax(ox, p.wx[i]), lo = std::fmin(lo, p.wy[i]), hi = std::fmax(hi, p.wy[i]);
      oy = (lo + hi) / 2;
    }
    const int dir = b.facing();
    const bool over = hodai::shot_at_target(key) && b.HasTarget();
    const double turn = degrees * hodai::kDeg, s = speed * hodai::kFps;
    const auto fit = [](double v) { return (float)(std::isfinite(v) ? std::clamp(v, -kMaxSpeed, kMaxSpeed) : 0); };
    b.ShootOfGame((uint32_t)type, (uint32_t)id, hodai::shot_arg(type, id, key, hodai::shot_deg(dir, degrees), b.hard()),
                  (float)(over ? b.target_x() + (from ? ox : 0) : b.x() + dir * ox), (float)(b.y() + oy), fit(dir * s * std::cos(turn)),
                  fit(-s * std::sin(turn)));
  }
  void spawn(const char*, double, double) override {}
  void say(const char* text) override { mod_log(*es.mod, "says: %s", text); }
  double random01() override {   // (the LCG of today's AI engines, so a seed gives the same enemy)
    m.rng = m.rng * 1103515245u + 12345u;
    return (m.rng & 0x7FFFFFFFu) / 2147483648.0;
  }
  void time_in_state(double) override {}
  void attack_own(int) override { original(3, "own_attack"); }
  double ext(int id, const double* a, int n) override {
    const auto arg = [&](int i) { return i < n && std::isfinite(a[i]) ? a[i] : 0; };
    bool given = true;   // every number the call got is one
    for (int i = 0; i < n; ++i) given = given && std::isfinite(a[i]);
    float left = 0, right = 0;
    switch (id) {
      case 0: return b.vx() / hodai::kFps;
      case 1: return b.vy() / hodai::kFps;
      case 2: return dt;
      case 3: return b.hard();
      case 4: return 0;   // (hit: the script side's own, from the body's Hurt)
      case 5: return b.InWater();
      case 6: return arg(0) == 1 ? b.target_room() : arg(0) == 2 ? b.home_room() : b.room();
      case 8: return b.SeesTarget();
      case 9: return 0;   // (a path is given to the game's enemies only)
      case 10: return b.anim_frame();
      case 11: return b.RoomEdges(&left, &right) ? left - b.x() : 0;
      case 12: return b.RoomEdges(&left, &right) ? right - b.x() : 0;
      case 13: return 0;
      case 32: return m.move = 8, m.vx = arg(0), m.vy = arg(1), m.fresh = true, 0;
      case 33: return given ? offset((float)arg(0), (float)arg(1)) : void(), 0;
      case 34: return given ? b.SetOpacity(m.opacity = arg(0)) : void(), 0;
      case 35: return given ? b.SetRotation(m.rotation = arg(0)) : void(), 0;
      case 36: return given ? b.SetScale(m.scale = arg(0)) : void(), 0;
      case 37: return b.Show(m.shown = arg(0) != 0), 0;
      case 38:
        if (given && arg(0) >= 0 && arg(0) < 0x10000) b.PlaySound((uint32_t)arg(0));
        return 0;
      case 39:
        if (given && arg(0) >= 0 && arg(0) < 256) b.Effect((uint32_t)arg(0), std::clamp(arg(1), -8192.0, 8192.0), std::clamp(arg(2), -8192.0, 8192.0));
        return 0;
      case 40:
        if (given && std::fabs(arg(0)) < 8192 && std::fabs(arg(1)) < 8192) b.SetPosition((float)(b.x() + arg(0)), (float)(b.y() + arg(1)));
        return 0;
      case 41:
        if (m.harmless == (arg(0) != 0)) return 0;   // (a script may say it every frame, also during an attack)
        m.harmless = !m.harmless;
        if (m.harmless) m.bites = false;
        return touch(), 0;
      case 42: return b.max_hp() > 0 ? b.SetHp(b.max_hp()) : void(), 0;
      case 43: {
        ::hod::scriptenemy::Sound own;
        if (given && arg(0) >= 0 && arg(0) < 1e6) own.own = (int)arg(0);
        return b.Play(own), 0;
      }
      case 44: return original(16, "follow_path"), 0;
      case 45: return original(17, "form"), 0;
      case 46:   // (left and right: ahead of it)
        if (given) b.AttackBox((float)(b.x() + b.facing() * arg(0)), (float)(b.y() + arg(1)), (float)(b.x() + b.facing() * arg(2)), (float)(b.y() + arg(3)));
        return 0;
      case 47: {
        float box[4];
        if (given && arg(0) >= 0 && arg(0) < 256 && arg(0) == std::floor(arg(0)) && b.PictureBox((uint32_t)arg(0), box))
          b.AttackBox(b.x() + box[0], b.y() + box[1], b.x() + box[2], b.y() + box[3]);
        return 0;
      }
      case 48: return original(19, "own_state"), 0;
      case 50: {   // (let_go)
        const float at[2] = {(float)(n > 1 ? a[1] : NAN), (float)(n > 2 ? a[2] : NAN)};   // (one left out: as its data says)
        return arg(0) >= 0 && b.LetGo((size_t)arg(0), std::isfinite(at[0]) || std::isfinite(at[1]) ? at : nullptr);
      }
      case 51: return arg(0) >= 0 ? b.LetGoAlive((size_t)arg(0)) : 0;
      // its parts, by their place among all of them
      case 52: {
        const double turn = n > 3 ? a[3] : NAN;   // (left out: as it is)
        if (n > 2 && std::isfinite(a[1]) && std::isfinite(a[2])) b.PartMove(part(arg(0)), (float)a[1], (float)a[2], std::isfinite(turn) ? &turn : nullptr);
        return 0;
      }
      case 53: return b.PartShow(part(arg(0)), arg(1) != 0), 0;
      case 54: return given ? b.PartOpacity(part(arg(0)), arg(1)) : void(), 0;
      case 55: return b.PartHarmless(part(arg(0)), arg(1) != 0), 0;
      case 56: return b.PartMend(part(arg(0))), 0;
      case 57: return b.PartPlay(part(arg(0)), (int)arg(1)), 0;
      case 58: return b.part_hp(part(arg(0)));
      case 59: case 60: case 61: {
        const auto* p = b.part(part(arg(0)));
        return !p ? 0 : id == 59 ? p->x : id == 60 ? p->y : p->turn;
      }
      case 62: return b.PartHit(part(arg(0)));
      case 63: return b.PartBroken(part(arg(0)));
      case 64: {   // (the first one's place, how many)
        int left = 0;
        for (size_t i = part(arg(0)), end = i + (size_t)std::fmax(arg(1), 0); i < end && i < b.parts(); ++i) left += b.part_hp(i) > 0;
        return left;
      }
      case 49:
        if (given && arg(0) >= 0) b.PlayVoice((uint32_t)std::fmin(arg(0), 1e9));
        return 0;
      default: return 0;
    }
  }

  // The movement setting for this frame, after the script ran (GameHost::apply). holding: its state is over here, but the PC that
  // decides hasn't said the next one yet (EnemyTurn). It goes on with its last order, and its script can't ask for the edge meanwhile
  void apply(bool holding = false) {
    if (m.attack_left > 0 && (m.attack_left -= dt) <= 0) end_attack();
    const double jumped = m.jumped;
    m.jumped = 0;
    // On its feet no velocity of an earlier think pushes it down. (The game clears a fall only in the frame in which it ends: a state
    // that ends there gives its last velocity once more, and `stop` leaves the fall to the game. It would stand pressed into its floor
    // for good, its shots too low, and go through a thin one)
    const bool stands = std::exchange(m.walled, b.walls()) && b.walls() && b.OnFloor(), fresh = std::exchange(m.fresh, false);
    const bool driven = std::exchange(m.driven, m.move == 8);
    // without walls the game doesn't pull it down either: by the game's rule here, not on the frame of a jump
    const bool fall = has_box() && !b.walls() && (m.gravity == 1 || (m.gravity < 0 && b.gravity()));
    if (!fall || jumped > 0) m.fall_t = 0;
    if (m.move < 0) {
      if (fall && !(jumped > 0)) velocity(b.vx(), hodgame::fall(b.vy(), b.gravity_scale(), dt, &m.fall_t));
      return;
    }
    const double sp = std::isfinite(m.speed) ? std::fmin(std::fabs(m.speed), hodgame::kStepCap / hodai::kFps) : 0, s = sp * hodai::kFps;
    const double x = b.x(), y = b.y();
    double vx = b.vx(), vy = b.vy();
    const bool t = b.HasTarget(), fly = flying();
    if (stands && driven && !fly && vy > 0) vy = 0;
    int dir = b.facing();
    const auto toward = [&](double gx, double gy, bool vertical) {
      const double dx = gx - x, dy = gy - y, d = vertical ? std::hypot(dx, dy) : std::fabs(dx);
      if (d < sp + 1) {
        vx = 0;
        if (vertical) vy = 0;
        return;
      }
      vx = s * dx / d;
      if (vertical) vy = s * dy / d;
      if (std::fabs(dx) > 1) b.SetFacing(dx > 0 ? 1 : -1);
    };
    switch (m.move) {
      case 0:
        vx = 0;
        if (fly) vy = 0;
        break;
      case 1: t ? toward(b.target_x(), b.target_y(), false) : void(vx = 0); break;
      case 2: t ? toward(2 * x - b.target_x(), y, false) : void(vx = 0); break;
      case 3: vx = dir * s; break;
      case 4: toward(b.home_x(), b.home_y(), fly); break;
      case 5: {   // (turns at walls, at its leash's end and, walking, at ledges)
        const auto blocked = [&](int d) { return b.WallAhead(d) || (!fly && b.LedgeAhead(d)); };
        // (at the leash's end with a wall or ledge right behind it: it stands, the leash below)
        // (no way to go, with a ledge on one side at least, as on a stair one cell wide: it stands, else it would turn every frame.
        // Hanging over an edge by an outer foot, it goes to that foot's side first: hodgame::foot_side)
        const bool at = blocked(dir);
        bool shut = at && blocked(-dir) && !fly && (b.LedgeAhead(dir) || b.LedgeAhead(-dir));
        const int was = dir;
        if (shut) {
          if (const int foot = b.FootSide(); foot && !b.WallAhead(foot)) dir = foot, shut = false;
        } else if (at || (hodgame::leash_turn(x, b.home_x(), m.leash, dir * s * dt) && !blocked(-dir))) {
          dir = -dir;
        }
        if (dir != was) b.SetFacing(dir);
        vx = shut ? 0 : dir * s;
        break;
      }
      case 6:
        if (t) {
          toward(b.target_x(), b.target_y(), fly);
        } else {
          vx = 0;
          if (fly) vy = 0;
        }
        break;
      case 7: vx = vy = 0; break;
      case 8:
        vx = m.vx * hodai::kFps, vy = m.vy * hodai::kFps;
        if (stands && !fresh && vy > 0) vy = 0;
        break;
    }
    if (hodgame::past_leash(x, b.home_x(), m.leash, vx * dt)) vx = 0;
    if (holding && vx != 0 && vy >= 0 && !fly && !(jumped > 0) && b.OnFloor() && b.LedgeAhead(vx > 0 ? 1 : -1)) vx = 0;   // (else it falls on this PC alone)
    if (jumped > 0)
      vy = -jump_speed(jumped, vx);
    else if (fall)
      vy = hodgame::fall(vy, b.gravity_scale(), dt, &m.fall_t);
    velocity(vx, vy);
  }
};

class EnemyBrain final : public ::hod::scriptenemy::Brain {
 public:
  explicit EnemyBrain(EnemyBrainEnv env) : env_(env) {
    if (env.role) g_net_role_fn.store(env.role, std::memory_order_release);
  }

  void Prepare(std::shared_ptr<const ::hod::scriptenemy::Kind> kind) override { Script(*kind, kind); }
  void Start(::hod::scriptenemy::Body& body) override {
    auto e = std::make_shared<Enemy>();
    e->script = Script(body.kind(), nullptr);
    uint32_t stage = 0;
    const int net = env_.net ? env_.net(body.base(), &stage) : hodai::SEED_OFFLINE;
    // (online by its number there, which every PC has; its entity handle differs)
    e->moves.rng = (env_.seeds ? *env_.seeds : fallback_).seed(
        net == hodai::SEED_OFFLINE ? body.handle() : body.net_id(), net == hodai::SEED_OFFLINE ? body.Random() : 0, net, stage);
    std::lock_guard<std::mutex> g(mu_);
    enemies_[body.instance()] = std::move(e);
  }
  void Think(::hod::scriptenemy::Body& body, float dt) override {
    const std::shared_ptr<Enemy> e = Find(body.instance());
    if (!e) return;
    EnemyScript* es = e->script->es.get();
    GameScope scope(&body.ctx(), body.base());   // (hod.wall and the other reads; the game's functions the Host calls)
    const double t = dt > 0 && dt < 1 ? dt : 1.0 / hodai::kFps;
    BodyHost host(body, e->moves, *es, e->script->said, t);
    EnemyTurn turn;
    turn.holding = e->holding;
    if (body.parts()) {   // (before the owner's word: it may begin another round)
      const auto& mine = body.PartsMine();
      if (env_.wire && body.net_id() != kNoNet) body.PartsTheirs(env_.wire->Blows(body.net_id(), body.instance(), mine));
    }
    // The other PCs' players' blows. The game has taken them off its HP by now (sub_82241300 does that first, then the enemy thinks). A think
    // tells the script of one: those that came together, or with one of this PC's, each in a think of its own
    if (env_.wire && body.net_id() != kNoNet) e->struck = std::min(e->struck + env_.wire->Struck(body.net_id()), kStruckMost);
    if (e->struck > 0 && !e->felt) --e->struck, enemy_script_hurt(es, body.instance());
    e->felt = false;
    if (env_.wire) turn.follow = Listen(*e, body, host);
    if (enemy_script_think(es, body.instance(), host, t, &turn) == EnemyThink::DEAD) return body.Kill();
    e->holding = turn.holding;
    if (turn.began) e->untold = e->moved = true;
    if (e->untold) Say(*e, body, host, false);
    host.apply(turn.follow && e->holding);
  }
  void Hurt(::hod::scriptenemy::Body& body) override {
    if (const std::shared_ptr<Enemy> e = Find(body.instance())) e->felt = true, enemy_script_hurt(e->script->es.get(), body.instance());
  }
  void Died(::hod::scriptenemy::Body&) override {}
  void Gone(uint64_t instance) override {
    std::shared_ptr<Enemy> e;
    {
      std::lock_guard<std::mutex> g(mu_);
      const auto it = enemies_.find(instance);
      if (it == enemies_.end()) return;
      e = std::move(it->second);
      enemies_.erase(it);
    }
    if (env_.wire && e->net != kNoNet) env_.wire->End(e->net, instance);
    enemy_script_gone(e->script->es.get(), instance);
  }
  // (tests, debug views)
  std::string StateOf(uint64_t instance) {
    const std::shared_ptr<Enemy> e = Find(instance);
    return e ? enemy_script_state(e->script->es.get(), instance) : "";
  }

 private:
  static constexpr int kStruckMost = 8;   // (more at once: a PC that was away for a moment, or one that floods)
  struct KindScript {
    std::once_flag once;
    std::shared_ptr<const ::hod::scriptenemy::Kind> kind;   // (so its address stays this kind's)
    std::unique_ptr<EnemyScript> es;                         // never null once loaded
    std::atomic<uint64_t> said{0};
    std::atomic<bool> bad_word{false};
  };
  struct Enemy {
    KindScript* script = nullptr;
    BodyMoves moves;   // (one enemy's calls never overlap)
    // online
    uint16_t net = kNoNet;
    uint32_t word = ::hod::scriptenemy::kFirstWord;   // the number of the word it is in
    bool first_told = false, untold = false;          // its first state is said; one that began isn't yet
    bool holding = false;                             // its next state waits for the word (EnemyTurn)
    bool moved = false;                               // it is in another state than its life's first (its number may come later)
    int refused = 0;                                  // thinks in which the word that came could not be taken
    int struck = 0;                                   // the other PCs' players' blows its script hasn't been told of yet
    bool felt = false;                                // one of this PC's since its last think (the script hears of it in the next)
  };

  // Before a think: what the PC that decides said. True: this PC follows
  bool Listen(Enemy& e, ::hod::scriptenemy::Body& body, BodyHost& host) {
    EnemyScript* es = e.script->es.get();
    if (!es->mod) return false;   // (its script didn't load: it dies now)
    if (const uint16_t net = body.net_id(); net != e.net) {
      if (e.net != kNoNet) env_.wire->End(e.net, body.instance());
      e.net = net, e.first_told = false;
    }
    if (e.net == kNoNet) return false;
    const ::hod::scriptenemy::Heard h = env_.wire->Ask(e.net, body.instance(), es->version, e.word);
    if (h.news) {
      BodyWord w;
      const bool good = enemy_word_read(h.body, &w);
      w.script.age = h.age;
      if (good && enemy_script_take(es, body.instance(), w.script)) {
        w.moves.attack_left = std::fmax(0, w.moves.attack_left - h.age);
        host.take(w);
        env_.wire->Took(e.net, body.instance(), h.id);
        e.word = h.id, e.refused = 0, e.first_told = e.moved = true, e.untold = false;
      } else if (!good || ++e.refused >= kRefusals) {   // (busy: the next think; else it is none of this script's)
        e.word = h.id, e.refused = 0;
        if (!e.script->bad_word.exchange(true)) mod_log(*es->mod, "a state from another player could not be taken: it goes on in its own");
      }
    }
    if (!e.first_told && !e.untold) Say(e, body, host, !e.moved);
    return h.follow;
  }
  // The state it is in, to the others (or kept, in case this PC decides later). first: the one its life begins with
  void Say(Enemy& e, ::hod::scriptenemy::Body& body, BodyHost& host, bool first) {
    if (!env_.wire || e.net == kNoNet) return void(e.untold = false);
    BodyWord w;
    if (!enemy_script_give(e.script->es.get(), body.instance(), &w.script)) return;   // (busy: after the next think)
    host.give(&w);
    e.word = env_.wire->Tell(e.net, body.instance(), first, w.script.age, enemy_word_pack(w));
    e.first_told = true, e.untold = false;
  }

  KindScript* Script(const ::hod::scriptenemy::Kind& k, std::shared_ptr<const ::hod::scriptenemy::Kind> keep) {
    KindScript* s;
    {
      std::lock_guard<std::mutex> g(mu_);
      std::unique_ptr<KindScript>& p = scripts_[&k];
      if (!p) p = std::make_unique<KindScript>();
      s = p.get();
    }
    std::call_once(s->once, [&] {   // (another enemy of the kind on another thread waits here for it)
      s->kind = std::move(keep);
      EnemyScriptDef d;
      std::string file, why = enemy_script_read(k, &d, &file);
      if (why.empty() && (!env_.read || !env_.read(k.package, file, &d.code))) why = "its script " + file + " is not in the package";
      if (why.empty() && d.code.size() > (d.wasm ? kWasmMaxBytes : kEnemyLuaMaxBytes)) why = file + " is too big (Lua 1 MB, WebAssembly 4 MB)";
      d.sound_id = env_.sound_id;
      if (!why.empty()) {   // (no code runs: its enemies die at their first think, so nothing waits for them)
        s->es = std::make_unique<EnemyScript>();
        s->es->error = why;
        if (env_.log) env_.log(("enemy " + k.id + ": its script does not run: " + why).c_str());
        return;
      }
      s->es = enemy_script_load(std::move(d), env_.log);
      if (s->es->error.empty() && env_.log) env_.log(("enemy " + k.id + ": script " + file + " ready").c_str());
    });
    return s;
  }
  std::shared_ptr<Enemy> Find(uint64_t instance) {
    std::lock_guard<std::mutex> g(mu_);
    const auto it = enemies_.find(instance);
    return it == enemies_.end() ? nullptr : it->second;
  }

  static constexpr uint16_t kNoNet = 0xFFFF;
  static constexpr int kRefusals = 60;
  static constexpr size_t kEnemyLuaMaxBytes = 1u << 20;   // (as a mod's Lua script)
  EnemyBrainEnv env_;
  hodai::SeedSwitch fallback_;
  std::mutex mu_;
  std::unordered_map<const ::hod::scriptenemy::Kind*, std::unique_ptr<KindScript>> scripts_;
  std::unordered_map<uint64_t, std::shared_ptr<Enemy>> enemies_;
};

}  // namespace bh
