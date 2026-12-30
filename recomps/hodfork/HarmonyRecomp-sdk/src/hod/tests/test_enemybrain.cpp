// The brain of script enemies (behaviour/bh_enemybrain.h): from openhod_enemies.json's "script" object to an enemy that
// walks. The whole behaviour engine, the brain, and a stand-in for the body (scriptenemy/brain.h's Body on plain numbers:
// a floor, two walls, a hole). Snort's own script (HoD Tools' test file) paces, notices, chases, bites, rests and goes
// home by the body's calls; mistakes in the data and in a script; hits, death of the script, enemies on several threads;
// the same random numbers on two PCs online. The states and calls themselves: HoD Tools' test_bh_enemyscript.cpp.
#include "gen_harness.h"

#include <atomic>
#include <cstdarg>
#include <map>
#include <memory>
#include <mutex>
#include <set>
#include <string>
#include <thread>
#include <utility>
#include <vector>

#include <algorithm>

#include <array>
#include <deque>
#include <functional>
#include <random>

#include "../../online/game/enemyblows.h"
#include "../../online/game/enemywords.h"
#include "enemybrain_env.h"

// ---- the stand-in body
namespace hod::scriptenemy {
struct Instance {
  uint64_t id = 0;
  std::shared_ptr<const Kind> kind;
  float x = 600, y = 100, home_x = 600, home_y = 100, vx = 0, vy = 0, hp = 50;
  float player = -1;   // below 0: none
  int facing = -1, anim = 0, anim_left = 0;
  bool gravity = true, walls = true, touch = true, attack_boxes = true, shown = true, killed = false, numbered = true;
  std::vector<int> played;
  std::string looks;   // what was asked of its looks and sounds
  int out = 0;         // let go
  struct Part {
    PartLook look;
    float full = 1, blow = 0, theirs = 0;   // blow: struck here since the last think
    bool hit = false, broke = false;
    int anim = -1;
  };
  std::vector<Part> parts;
  std::vector<Dealt> mine;
  float left(size_t i) const { return PartLeft(parts[i].full, mine[i].hp, parts[i].theirs); }
};
uint64_t Body::instance() const { return inst_.id; }
const Kind& Body::kind() const { return *inst_.kind; }
uint32_t Body::standin() const { return 0; }
uint32_t Body::handle() const { return 0x20000u + static_cast<uint32_t>(inst_.id); }
uint16_t Body::net_id() const { return inst_.numbered ? static_cast<uint16_t>(inst_.id % 1000) : 0xFFFF; }
float Body::x() const { return inst_.x; }
float Body::y() const { return inst_.y; }
float Body::home_x() const { return inst_.home_x; }
float Body::home_y() const { return inst_.home_y; }
float Body::vx() const { return inst_.vx; }
float Body::vy() const { return inst_.vy; }
void Body::SetVelocity(float vx, float vy) { inst_.vx = vx, inst_.vy = vy; }
void Body::SetPosition(float x, float y) { inst_.x = x, inst_.y = y; }
bool Body::HasTarget() const { return inst_.player >= 0; }
float Body::target_x() const { return inst_.player; }
float Body::target_y() const { return 90; }
int Body::room() const { return 3; }
int Body::home_room() const { return 4; }
int Body::target_room() const { return 5; }
int Body::facing() const { return inst_.facing; }
void Body::SetFacing(int dir) { inst_.facing = dir; }
float Body::hp() const { return inst_.hp; }
float Body::max_hp() const { return 50; }
void Body::SetHp(float hp) { inst_.hp = hp; }
bool Body::OnFloor() const { return inst_.y >= 100; }
bool Body::WallAhead(int dir) const { return dir < 0 ? inst_.x < 20 : inst_.x > 1180; }
int Body::FootSide() const { return 0; }
bool Body::LedgeAhead(int dir) const { return dir > 0 && inst_.x > 900 && inst_.x < 912; }
double Body::gravity_scale() const { return 1; }
bool Body::hard() const { return true; }
bool Body::InWater() const { return inst_.y > 200; }
bool Body::SeesTarget() const { return inst_.player >= 0 && inst_.player < 1000; }
bool Body::RoomEdges(float* left, float* right) const { return *left = 0, *right = 1200, true; }
uint32_t Body::Random() const { return 77; }
void Body::SetOffset(float x, float y) { inst_.looks += "offset " + std::to_string((int)x) + " " + std::to_string((int)y) + ";"; }
void Body::SetOpacity(double v) { inst_.looks += "opacity " + std::to_string((int)v) + ";"; }
void Body::SetRotation(double v) { inst_.looks += "turn " + std::to_string((int)v) + ";"; }
void Body::SetScale(double v) { inst_.looks += "scale " + std::to_string((int)v) + ";"; }
void Body::PlaySound(uint32_t v) { inst_.looks += "sound " + std::to_string(v) + ";"; }
void Body::PlayVoice(uint32_t v) { inst_.looks += "voice " + std::to_string(v) + ";"; }
void Body::Effect(uint32_t v, double x, double y) { inst_.looks += "effect " + std::to_string(v) + " " + std::to_string((int)x) + " " + std::to_string((int)y) + ";"; }
void Body::SetGravity(bool on) { inst_.gravity = on; }
bool Body::gravity() const { return inst_.gravity; }
void Body::SetWalls(bool on) { inst_.walls = on; }
bool Body::walls() const { return inst_.walls; }
void Body::SetTouch(bool on) { inst_.touch = on; }
bool Body::touch() const { return inst_.touch; }
void Body::SetAttackBoxes(bool on) { inst_.attack_boxes = on; }
void Body::Play(int anim) { inst_.anim = anim, inst_.anim_left = 20, inst_.played.push_back(anim); }
int Body::anim() const { return inst_.anim; }
int Body::anim_frame() const { return 7; }
bool Body::AnimDone() const { return inst_.anim_left <= 0; }
void Body::Show(bool visible) { inst_.shown = visible; }
void Body::Play(const Sound& s) { inst_.looks += "own " + std::to_string(s.own) + ";"; }
void Body::Shoot(size_t shot, double speed, double degrees, const float* at, double wait) {
  inst_.looks += "shot " + std::to_string(shot) + " " + std::to_string((int)std::lround(speed)) + " " + std::to_string((int)degrees) +
                 (at ? " from " + std::to_string((int)at[0]) + " " + std::to_string((int)at[1]) : "") +
                 (wait > 0 ? " after " + std::to_string((int)std::lround(wait * 1000)) : "") + ";";
}
bool Body::LetGo(size_t row, const float* at) {
  inst_.looks += "go " + std::to_string(row) + (at ? " from " + (std::isnan(at[0]) ? "-" : std::to_string((int)at[0])) + " " + (std::isnan(at[1]) ? "-" : std::to_string((int)at[1])) : "") + ";";
  return inst_.out < 1 && ++inst_.out;
}
int Body::LetGoAlive(size_t row) const { return row == 1 ? inst_.out : 0; }
void Body::ShootOfGame(uint32_t type, uint32_t id, uint32_t argument, float x, float y, float vx, float vy) {
  char t[128];
  snprintf(t, sizeof t, "game %u:%u %u at %g %g speed %.0f %.0f;", type, id, argument, x, y, vx, vy);
  inst_.looks += t;
}
void Body::AttackBox(float l, float t, float r, float b) {
  char s[96];
  snprintf(s, sizeof s, "box %g %g %g %g;", l, t, r, b);
  inst_.looks += s;
}
bool Body::PictureBox(uint32_t n, float box[4]) {
  for (int i = 0; i < 4; ++i) box[i] = static_cast<float>(i);
  return n == 1;
}
void Body::Kill() { inst_.killed = true; }
size_t Body::parts() const { return inst_.parts.size(); }
void Body::PartMove(size_t i, float x, float y, const double* degrees) {
  if (i >= inst_.parts.size()) return;
  PartLook& l = inst_.parts[i].look;
  l.x = x, l.y = y;
  if (degrees) l.turn = static_cast<float>(std::fmod(std::fmod(*degrees, 360) + 360, 360));
}
void Body::PartShow(size_t i, bool on) { if (i < inst_.parts.size()) inst_.parts[i].look.shown = on; }
void Body::PartOpacity(size_t i, double v) { if (i < inst_.parts.size()) inst_.parts[i].look.opacity = static_cast<float>(v); }
void Body::PartHarmless(size_t i, bool on) { if (i < inst_.parts.size()) inst_.parts[i].look.harmless = on; }
void Body::PartPlay(size_t i, int anim) { if (i < inst_.parts.size()) inst_.parts[i].look.anim = anim; }
void Body::PartMend(size_t i) {
  if (i < inst_.parts.size()) inst_.mine[i] = {++inst_.parts[i].look.round, 0}, inst_.parts[i].theirs = 0;
}
float Body::part_hp(size_t i) const { return i < inst_.parts.size() ? inst_.left(i) : 0; }
const PartLook* Body::part(size_t i) const { return i < inst_.parts.size() ? &inst_.parts[i].look : nullptr; }
bool Body::PartHit(size_t i) const { return i < inst_.parts.size() && inst_.parts[i].hit; }
bool Body::PartBroken(size_t i) const { return i < inst_.parts.size() && inst_.parts[i].broke; }
const std::vector<Dealt>& Body::PartsMine() {
  for (size_t i = 0; i < inst_.parts.size(); ++i) {
    auto& p = inst_.parts[i];
    const float was = inst_.left(i), off = std::min(std::exchange(p.blow, 0.f), was);
    inst_.mine[i].hp += off;
    p.hit = off > 0, p.broke = p.hit && !(inst_.left(i) > 0);
  }
  return inst_.mine;
}
void Body::PartsTheirs(const std::vector<float>& hp) {
  for (size_t i = 0; i < inst_.parts.size(); ++i) {
    auto& p = inst_.parts[i];
    const float was = inst_.left(i);
    p.theirs = hp[i];
    if (inst_.left(i) < was) p.hit = true, p.broke = p.broke || !(inst_.left(i) > 0);
  }
}
std::vector<PartLook> Body::PartsGive() const {
  std::vector<PartLook> out;
  for (const auto& p : inst_.parts) out.push_back(p.look);
  return out;
}
void Body::PartsTake(const std::vector<PartLook>& looks) {
  for (size_t i = 0; i < looks.size() && looks.size() == inst_.parts.size(); ++i) {
    if (looks[i].round != inst_.parts[i].look.round) inst_.mine[i] = {looks[i].round, 0}, inst_.parts[i].theirs = 0;
    inst_.parts[i].look = looks[i];
  }
}
}  // namespace hod::scriptenemy

namespace {

namespace se = hod::scriptenemy;
std::map<std::string, std::string> g_files;
int g_net = hodai::SEED_OFFLINE;
uint32_t g_stage_seed = 0;
std::atomic<int> g_reads{0};

bh::EnemyBrainEnv Env() {
  bh::EnemyBrainEnv e;
  e.log = &log_line;
  e.read = [](uint32_t package, const std::string& path, std::string* out) {
    g_reads++;
    const auto it = g_files.find(path);
    return package == 20 && it != g_files.end() ? (*out = it->second, true) : false;
  };
  e.sound_id = [](const char* n) { return strcmp(n, "SE_EN_ZOMBI_COME") ? -1 : 74; };
  e.net = [](uint8_t*, uint32_t* stage) { return *stage = g_stage_seed, g_net; };
  return e;
}
std::shared_ptr<const se::Kind> MakeKind(const std::string& script) {
  auto k = std::make_shared<se::Kind>();
  k->parts.resize(2), k->parts[0].name = "sword", k->parts[0].count = 16, k->parts[1].name = "shield", k->parts[1].count = 4, k->parts[1].hp = 30, k->part_count = 20;
  k->id = "snort", k->package = 20, k->has_script = true, k->has_box = k->gravity = true, k->box = {-10, -30, 10, 1};
  k->shots.resize(2), k->shots[0].name = "spit", k->shots[1].name = "mud", k->sounds = {"squeal", "thud"}, k->lets_go.resize(2), k->lets_go[0].name = "imp", k->lets_go[1].name = "owl";
  for (const char* a : {"stand", "walk", "alert", "run", "bite"}) k->anims.push_back({a, true});
  std::string error;
  EXPECT(hod::json::Parse(script, &k->script, &error), "the test's own JSON: %s", error.c_str());
  return k;
}
bool Logged(const char* s) {
  std::lock_guard<std::mutex> g(g_log_mu);
  return g_log.find(s) != std::string::npos;
}

PPCContext g_ctx{};
struct Sim {
  bh::EnemyBrain& brain;
  se::Instance in;
  bool started = false;
  Sim(bh::EnemyBrain& b, std::shared_ptr<const se::Kind> k, uint64_t id, float x = 600) : brain(b) {
    in.id = id, in.kind = std::move(k), in.x = in.home_x = x;
    for (const auto& row : in.kind->parts)
      for (int i = 0; i < row.count; ++i) in.parts.emplace_back().full = row.hp;
    in.mine.resize(in.parts.size());
    brain.Prepare(in.kind);
  }
  int fps = 60;
  void Frame(int n = 1) {
    for (; n-- > 0 && !in.killed;) {
      se::Body body(g_ctx, nullptr, 0, in);
      if (!started) started = true, brain.Start(body);
      brain.Think(body, 1.0f / fps);
      in.x += in.vx / fps, in.y += in.vy / fps;
      if (in.anim_left > 0) in.anim_left--;
    }
  }
  void Hurt() {
    se::Body body(g_ctx, nullptr, 0, in);
    brain.Hurt(body);
  }
  std::string State() { return brain.StateOf(in.id); }
};
std::string One(const std::string& body) { return "local it = hod.enemy('snort')\nfunction it.states.s(me)\n" + body + "\nend\n"; }
const char* const kFile = R"({"file": "scripts/snort.lua"})";

void SnortLives(const std::string& snort) {
  g_files["scripts/snort.lua"] = snort;
  bh::EnemyBrain brain(Env());
  Sim s(brain, MakeKind(kFile), 1);
  s.Frame(400);
  EXPECT(s.State() == "patrol" && s.in.played == std::vector<int>{1}, "no player: it paces (%s)", s.State().c_str());
  EXPECT(std::fabs(s.in.x - 600) <= 98 && s.in.x != 600, "around its spot: %g", s.in.x);
  EXPECT(std::fabs(std::fabs(s.in.vx) - 36) < 0.01f, "36 pixels a second: %g", s.in.vx);
  s.in.player = s.in.x + 150;
  s.Frame();
  EXPECT(s.State() == "notice", "it notices: %s", s.State().c_str());
  s.Frame(2);
  EXPECT(s.in.vx == 0 && s.in.facing == 1 && s.in.anim == 2, "stands, faces the player, squeals");
  s.Frame(33);
  EXPECT(s.State() == "chase" && std::fabs(s.in.vx - 96) < 0.01f, "chases at 96: %s %g", s.State().c_str(), s.in.vx);
  s.Frame(90);
  EXPECT(s.State() == "bite" && s.in.anim == 4, "bites: %s", s.State().c_str());
  s.in.player = 1150;
  s.Frame(40 + 61);
  EXPECT(s.State() == "home" || s.State() == "patrol" || s.State() == "decide", "gives up: %s", s.State().c_str());
  s.in.player = -1;
  s.Frame(400);
  EXPECT(s.State() == "patrol" && std::fabs(s.in.x - 600) < 100, "back home: %s %g", s.State().c_str(), s.in.x);
  EXPECT(g_reads == 1, "the script is read once");
  s.brain.Gone(1);
  EXPECT(s.State().empty(), "gone");
}

void BodyCalls() {
  struct Row {
    const char* code;
    bool (*ok)(const se::Instance&);
    const char* what;
  };
  static const Row kRows[] = {
      {"me:gravity(false) me:fly_toward('player', 60)", [](const se::Instance& i) { return !i.gravity && i.vx > 50 && i.vy < 0; }, "flies at the player"},
      {"me:walk_away('player', 60)", [](const se::Instance& i) { return i.vx < -50 && i.facing == -1; }, "walks away"},
      {"me:velocity(30, -20)", [](const se::Instance& i) { return i.vx == 30 && i.vy == -20 && i.facing == -1; }, "a velocity doesn't turn it"},
      {"me:walk_toward('player', 60) me:leash(3)", [](const se::Instance& i) { return i.x > 600.5f && i.x < 603.1f; }, "the leash holds"},
      {"me:patrol(90000)", [](const se::Instance& i) { return std::fabs(i.vx) > 200 && std::fabs(i.vx) < 480; }, "no faster than the game's step"},
      {"if not me.done then me.done = true me:teleport(10, -5) end", [](const se::Instance& i) { return i.x == 610 && i.y == 95; }, "teleports"},
      {"me:harmless(true) me:hide() me:walls(false)", [](const se::Instance& i) { return !i.touch && !i.shown && !i.walls; }, "harmless, hidden, no walls"},
      {"if not me.done then me.done = true me:opacity(50) me:rotate(90) me:scale(2) me:offset(3, -4) me:sound('SE_EN_ZOMBI_COME') end",
       [](const se::Instance& i) { return i.looks == "opacity 50;turn 90;scale 2;offset 3 -4;sound 74;"; }, "looks and a sound of the game"},
      {"if me:hard_mode() and not me:in_water() and me:sees_player() and me:room_left() == -600 and me:room_right() == 600 then me:face('right') end",
       [](const se::Instance& i) { return i.facing == 1; }, "hard mode, water, sight, the room's edges"},
      {"if not me.done then me.done = true me:jump(40) end", [](const se::Instance& i) { return i.vy < -150 && i.vy > -300; }, "jumps"},
      {"me:walls(false) me:gravity(true) me:stop()", [](const se::Instance& i) { return i.vy > 150 && i.vx == 0; }, "without walls it falls by itself"},
      {"me:harmless(true) if not me.done then me.done = true me:attack('bite') end", [](const se::Instance& i) { return i.touch; }, "an attack hurts, harmless or not"},
      {"if not me.done then me.done = true me:face('right') me:shoot('mud', {speed = 180, angle = 20}) me:shoot('spit', {speed = 60, x = 5, y = -9}) me:sound('thud') end",
       [](const se::Instance& i) { return i.looks == "shot 1 180 20;shot 0 60 0 from 5 -9;own 1;"; }, "its own shots and sounds"},
      {"if not me.done then me.done = true me:face('right') me:shoot_later('mud', 1.25, {speed = 180, angle = 20}) me:shoot_later('spit', 0.5, {x = 5, y = -9}) "
       "me:shoot_later('mud', 0) end",
       [](const se::Instance& i) { return i.looks == "shot 1 180 20 after 1250;shot 0 0 0 from 5 -9 after 500;shot 1 0 0;"; }, "shots that hang in the air first"},
      {"if not me.done then me.done = true local _, why = pcall(function() me:shoot_later('bone', 1) end) hod.log('info', why) end", [](const se::Instance&) { return Logged("only one of its own shots can wait"); }, "a shot of the game can't"},
      {"if not me.done then me.done = true hod.log('info', 'far: ' .. tostring(me:shoot('mud', {x = 513})) .. tostring(me:shoot('mud', {y = -600})) .. "
       "tostring(me:shoot_later('mud', 1, {x = -1e9})) .. tostring(me:shoot('mud', {x = 512, y = -512}))) end",
       [](const se::Instance& i) { return i.looks == "shot 1 0 0 from 512 -512;" && Logged("far: falsefalsefalsetrue") && Logged("a shot starts at most 512 pixels from its enemy"); },
       "a shot that would start too far away is left out; the script goes on"},
      {"if not me.done then me.done = true local _, why = pcall(function() me:shoot_later('mud', 61) end) hod.log('info', why) end", [](const se::Instance&) { return Logged("it waits 0 to 60 seconds"); }, "nor for longer than a minute"},
      {"if not me.done then me.done = true hod.log('info', 'a ' .. tostring(me:let_go('owl')) .. ' ' .. me:let_go_alive('owl') .. ' ' .. tostring(me:let_go('owl', {x = 7})) .. ' ' .. "
       "me:let_go_alive('imp')) me:let_go('imp', {y = -9}) end",
       [](const se::Instance& i) { return i.looks == "go 1;go 1 from 7 -;go 0 from - -9;" && Logged("a true 1.0 false 0.0"); }, "it lets others go"},
      {"if not me.done then me.done = true local _, why = pcall(function() me:let_go('owk') end) hod.log('info', why) end", [](const se::Instance&) { return Logged("this enemy lets no \"owk\" go; did you mean \"owl\""); }, "only what its data names"},
      {"if not me.done then me.done = true me:attack_box(8, -22, 48, -16) me:attack_box_of_frame(1) me:attack_box_of_frame(2) end",
       [](const se::Instance& i) { return i.looks == "box 592 78 552 84;box 600 101 602 103;"; }, "attack boxes, ahead of it"},
      {"if not me.done then me.done = true me:face('right') me:shoot('bone', {speed = 120}) end",
       [](const se::Instance& i) { return i.looks == "game 8:24 1 at 610 89 speed 120 -0;"; }, "a shot of the game"},
      {"me:follow_path() me:own_attack(1)", [](const se::Instance&) { return Logged("me:follow_path does nothing: this enemy is no copy"); }, "what it can't do is said"},
      {"if not me.done then me.done = true me:part_move('sword', 16, 5, -6, -90) me:part_show('sword', 16, true) me:part_opacity('shield', 1, 40) me:part_harmless('shield', 2, true) "
       "me:part_play('shield', 4, 'bite') me:part_move('shield', 5, 1, 1) me:part_move('sword', 0, 1, 1) else me:part_move('sword', 16, 7, -6) end",
       [](const se::Instance& i) {
         const auto &p = i.parts[15].look, &q = i.parts[0].look;
         return p.x == 7 && p.y == -6 && p.turn == 270 && p.shown && !q.shown && q.x == 0 && i.parts[16].look.opacity == 40 && i.parts[17].look.harmless && i.parts[19].look.anim == 4;
       }, "its parts are placed; numbers it hasn't do nothing"},
      {"if not me.done then me.done = true me:part_move('shield', 2, 5, -6, 370) me:part_mend('shield', 2) hod.log('info', 'b ' .. me:part_x('shield', 2) .. ' ' .. me:part_y('shield', 2) .. ' ' .. "
       "me:part_turn('shield', 2) .. ' ' .. me:part_hp('shield', 2) .. ' ' .. me:part_hp('shield', 9) .. ' ' .. me:parts_left('sword') .. ' ' .. me:parts_left('shield') .. ' ' .. "
       "tostring(me:part_was_hit('shield', 2)) .. tostring(me:part_was_broken('shield', 2))) end",
       [](const se::Instance& i) { return i.parts[17].look.round == 1 && Logged("b 5.0 -6.0 10.0 30.0 0.0 16.0 4.0 falsefalse"); }, "and asked about"},
      {"if not me.done then me.done = true local _, why = pcall(function() me:part_hp('swrd', 1) end) hod.log('info', why) end", [](const se::Instance&) { return Logged("this enemy has no part \"swrd\"; did you mean \"sword\""); }, "only what its data names"},
      {"me:heal()", [](const se::Instance& i) { return i.hp == 50; }, "heals"},
      {"me:face('away')", [](const se::Instance& i) { return i.facing == -1; }, "faces away"},
      {"if me:room() == 3 and me:room('home') == 4 and me:room('player') == 5 and me:animation_frame() == 7 and me:hp_percent() == 40 then me:face('right') end",
       [](const se::Instance& i) { return i.facing == 1; }, "rooms, picture, HP"},
      {"if me:was_hit() then me:turn() end",
       [](const se::Instance& i) { return i.facing == 1; }, "a hit is told once"},
  };
  uint64_t id = 100;
  for (const Row& r : kRows) {
    g_files["scripts/snort.lua"] = One(r.code);
    bh::EnemyBrain brain(Env());
    Sim s(brain, MakeKind(kFile), ++id);
    s.in.hp = 20, s.in.player = 800;
    s.Frame(2);
    s.Hurt();
    s.Frame(20);
    EXPECT(!s.in.killed && r.ok(s.in), "%s: %s x %g y %g v %g %g facing %d\n%s", r.what, s.in.looks.c_str(), s.in.x, s.in.y, s.in.vx, s.in.vy, s.in.facing, g_log.c_str());
  }
}

// me:patrol turns round at the end of me:leash as at a wall; every other move stops there (T-em-patrol-turns-at-leash)
void Leashed() {
  struct Row {
    const char* code;
    float x, lo, hi;   // where it starts (its home: 600), how far it then gets
    bool paces;
  };
  // (the walls here are at 20 and 1180)
  static const Row kRows[] = {
      {"me:leash(60) me:patrol(40)", 600, 540, 660, true},
      {"me:leash(60) me:patrol(40)", 900, 540, 660, true},   // (chased far off: back into its range, then up and down in it)
      {"me:leash(60) me:walk_forward(40)", 600, 540, 600, false},
      {"me:leash(60) me:walk_toward('player', 40)", 600, 600, 660, false},
      {"me:leash(0.2) me:patrol(40)", 600, 600, 600, false},   // (no room for a step: it stands)
  };
  uint64_t id = 500;
  for (const Row& r : kRows)
    for (const int fps : {30, 60, 120}) {
      g_files["scripts/snort.lua"] = One(r.code);
      bh::EnemyBrain brain(Env());
      Sim s(brain, MakeKind(kFile), ++id);
      s.fps = fps, s.in.x = r.x, s.in.player = 1100;
      s.Frame(10 * fps);
      float lo = s.in.x, hi = s.in.x;
      int turns = 0;
      for (int f = 0; f < 12 * fps; ++f) {
        const int side = s.in.facing;
        s.Frame();
        turns += s.in.facing != side;
        lo = std::min(lo, s.in.x), hi = std::max(hi, s.in.x);
      }
      const bool ok = r.paces ? lo >= r.lo - 0.01f && lo < r.lo + 2 && hi <= r.hi + 0.01f && hi > r.hi - 2 && turns >= 3
                              : lo == hi && turns == 0 && lo >= r.lo - 0.01f && hi <= r.hi + 0.01f;
      EXPECT(ok, "%s from %g at %d FPS: %g to %g, %d turns", r.code, r.x, fps, lo, hi, turns);
    }
  // a wall right behind it at the end of its leash: it stands, and doesn't turn to and fro
  g_files["scripts/snort.lua"] = One("me:leash(0.8) me:patrol(40)");
  bh::EnemyBrain brain(Env());
  Sim s(brain, MakeKind(kFile), ++id, 19.0f);
  s.in.facing = 1;
  s.Frame(30);
  const float x = s.in.x;
  s.Frame();
  EXPECT(s.in.facing == 1 && s.in.vx == 0 && s.in.x == x, "a wall behind it: facing %d, speed %g", s.in.facing, s.in.vx);
}

// When its body hurts: an attack hurts for 0.6 s, harmless or not; what was said last counts. h / H: harmless on / off, a: an
// attack, a digit: that many tenths of a second; then + or -: it hurts or not
void Touching() {
  for (const char* const way : {"+", "h-", "hH+", "a+", "a9+", "h1a+", "h1a3+", "h1a9-", "ah-", "ah9-", "ah3H+", "ah3H9+", "a3h3H1+", "haH+", "haH9+",
                                "h1a1H1+", "h1a1H9+", "h1a3a5+", "h1a9H+", "hh-", "hhH+", "h1aH1h-", "h1aH1h9-", "h1ah+", "h1ah9-"}) {
    std::string code;
    for (const char* c = way; c[1]; ++c)
      code += *c == 'h' ? "me:harmless(true) " : *c == 'H' ? "me:harmless(false) " : *c == 'a' ? "me:attack('bite') " : std::string("me:wait(0.") + *c + ") ";
    g_files["scripts/snort.lua"] = One(code + "me.ended = true while true do me:wait(0) end");
    for (const bool hurts : {true, false}) {
      bh::EnemyBrain brain(Env());
      const auto kind = MakeKind(kFile);
      const_cast<se::Kind&>(*kind).touch = hurts;
      Sim s(brain, kind, 1);
      s.in.touch = hurts;
      int frames = 1;
      for (const char* c = way; *c; ++c) frames += *c >= '1' && *c <= '9' ? (*c - '0') * 6 + 1 : 0;
      s.Frame(frames);
      EXPECT(s.in.attack_boxes == (way[strlen(way) - 1] == '+'), "%s: its pictures' attack boxes: %d", way, s.in.attack_boxes);
      EXPECT(!s.in.killed && s.in.touch == (hurts && way[strlen(way) - 1] == '+'), "%s (%s): %d\n%s", way, hurts ? "a kind that hurts" : "one that doesn't",
             s.in.touch, g_log.c_str());
    }
  }
}

// A kind with a box and without gravity flies until its script says otherwise
void Flyer() {
  for (const bool gravity : {false, true}) {
    g_files["scripts/snort.lua"] = One("me:fly_toward('player', 60) me:wait(0.5) me:velocity(0, -60) me:wait(0.2) me:stop() while true do me:wait(0) end");
    bh::EnemyBrain brain(Env());
    const auto kind = MakeKind(kFile);
    const_cast<se::Kind&>(*kind).gravity = gravity;
    Sim s(brain, kind, 1);
    s.in.gravity = gravity, s.in.y = 400, s.in.player = 800;
    s.Frame(20);
    EXPECT((s.in.vy < -10) == !gravity, "gravity %d: toward the player, up too: %g", gravity, s.in.vy);
    s.Frame(40);
    EXPECT((s.in.vy == 0) == !gravity, "gravity %d: it stops, in the air too: %g", gravity, s.in.vy);
  }
}

// A fall by the script's own velocity ends: the game clears its speed in that frame alone. The state that ends there gives its last
// velocity once more (the next one begins a think later), and `stop` leaves the fall to the game: neither pushes it into the floor
void Lands() {
  static const struct { const char *fall, *stand; } kRows[] = {
      {"if me:on_ground() then return 'stand' end me:gravity(false) me:velocity(60, 390)", "me:gravity(true) me:stop()"},
      {"me:gravity(false) me:velocity(60, 390) if me:on_ground() then return 'stand' end", "me:gravity(true) me:stop()"},   // (said again as it ends)
      {"if me:on_ground() then return 'stand' end me:gravity(false) me:velocity(60, 390)", "me:gravity(true) me:walk_forward(60)"}};
  for (const auto& row : kRows) {
    g_files["scripts/lands.lua"] = std::string("local it = hod.enemy('snort')\nit.first = 'fall'\nfunction it.states.fall(me) ") + row.fall +
                                   " end\nit.states.stand = {on_enter = function(me) " + row.stand + " end}\n";
    bh::EnemyBrain brain(Env());
    Sim s(brain, MakeKind(R"({"file": "scripts/lands.lua"})"), 910);
    s.in.y = 80;
    int down = 0;
    for (int n = 0; n < 30; ++n) {
      const bool stood = s.in.y >= 100;
      s.Frame();
      if (s.in.y < 100) {
        EXPECT(!down, "%s: it stays down", row.fall);
        continue;
      }
      if (!stood) s.in.vy = 0;   // (the game, in the frame in which it comes down)
      s.in.y = 100;
      if (++down > 3) EXPECT(s.in.vy == 0, "%s | %s: %d frames after it came down it is pushed into the floor at %g px/s", row.fall, row.stand, down, s.in.vy);
    }
    EXPECT(down > 20 && s.State() == "stand", "%s: it came down", row.fall);
    // over an edge the velocity said once goes on: only its feet stop it
    g_files["scripts/lands2.lua"] = "local it = hod.enemy('snort')\nit.states.s = {on_enter = function(me) me:gravity(false) me:velocity(30, 60) end, each_frame = function() end}\n";
    bh::EnemyBrain brain2(Env());
    Sim f(brain2, MakeKind(R"({"file": "scripts/lands2.lua"})"), 911);
    f.in.y = 50, f.Frame(3);
    EXPECT(f.in.vy == 60, "in the air its velocity holds: %g", f.in.vy);
    f.in.y = 100, f.Frame(2);
    EXPECT(f.in.vy == 0 && f.in.vx == 30, "on the floor it goes on along it: %g %g", f.in.vx, f.in.vy);
    f.in.y = 50, f.Frame();
    EXPECT(f.in.vy == 60, "off the floor it goes down again: %g", f.in.vy);
  }
}

void Mistakes() {
  struct Row {
    const char* json;
    const char* code;
    const char* log;
  };
  const std::string good = One("");
  const Row rows[] = {
      {"5", good.c_str(), "enemy snort: its script does not run: \"script\" must be an object"},
      {"{}", good.c_str(), "\"file\" must name a .lua or .wasm file of the package"},
      {R"({"file": "snort.txt"})", good.c_str(), "\"file\" must name a .lua or .wasm file"},
      {R"({"file": "other.lua"})", good.c_str(), "its script other.lua is not in the package"},
      {R"({"file": "scripts/snort.lua", "limits": {"shot_a_frame": 3}})", good.c_str(), "\"limits\" has no \"shot_a_frame\""},
      {R"({"file": "scripts/snort.lua", "limits": {"shots_a_frame": -3}})", good.c_str(), "shots_a_frame must be a whole number, 0 or more"},
      {R"({"file": "scripts/snort.lua", "sounds": "x"})", good.c_str(), "\"sounds\" must be a list of names"},
      {R"({"file": "scripts/snort.lua", "shots": ["bubble"]})", good.c_str(), "\"shots\": the enemy has no \"bubble\""},
      {kFile, "local x = = 1", "enemy snort: its script does not run: snort:1: unexpected symbol near '='"},
      {kFile, "local it = hod.enemy('snort')\nfunction it.states.s(me)\n  me:jmp()\nend", "enemy snort: state \"s\": snort:3: attempt to call a nil value (method 'jmp'); did you mean me:jump?"},
  };
  uint64_t id = 200;
  for (const Row& r : rows) {
    g_files["scripts/snort.lua"] = r.code;
    g_log.clear();
    bh::EnemyBrain brain(Env());
    const auto k = MakeKind(r.json);
    Sim a(brain, k, ++id), b(brain, k, ++id);
    a.Frame(3), b.Frame(3);
    EXPECT(a.in.killed && b.in.killed, "%s: its enemies die their normal death", r.log);
    EXPECT(Logged(r.log), "%s\n  got: %s", r.log, g_log.c_str());
  }
  // raised limits reach the script
  g_files["scripts/snort.lua"] = One("me.n = 0 for i = 1, 9 do if me:shoot('mud') then me.n = me.n + 1 end end if me.n == 7 then me:hide() end");
  bh::EnemyBrain brain(Env());
  Sim s(brain, MakeKind(R"({"file": "scripts/snort.lua", "shots": ["mud"], "limits": {"shots_a_frame": 7, "shots_a_second": 100}})"), ++id);
  s.Frame();
  EXPECT(!s.in.shown, "seven shots a frame, as its data says: %s", g_log.c_str());
  // attack boxes: 8 a frame, more when its data says so
  for (const int most : {8, 30}) {
    g_files["scripts/snort.lua"] = One("for i = 1, 5000 do me:attack_box(0, -20, 30, 0) end");
    g_log.clear();
    bh::EnemyBrain brain2(Env());
    Sim t(brain2, MakeKind(most == 8 ? kFile : R"({"file": "scripts/snort.lua", "limits": {"attack_boxes_a_frame": 30}})"), ++id);
    t.Frame();
    EXPECT(std::count(t.in.looks.begin(), t.in.looks.end(), ';') == most && Logged("attack_boxes left out"), "%d attack boxes a frame: %s", most, g_log.c_str());
    t.in.looks.clear(), t.Frame();
    EXPECT(std::count(t.in.looks.begin(), t.in.looks.end(), ';') == most, "again in the next frame");
  }
}

std::string Draws(uint64_t id, uint32_t stage_seed, int net) {
  g_net = net, g_stage_seed = stage_seed;
  g_files["scripts/snort.lua"] = One("hod.log('info', 'drew', me:random_int(1, 1000000))");
  g_log.clear();
  bh::EnemyBrain brain(Env());
  Sim s(brain, MakeKind(kFile), id);
  s.Frame(5);
  std::string out;
  for (size_t at = 0; (at = g_log.find("drew\t", at)) != std::string::npos; at += 5) out += g_log.substr(at + 5, g_log.find('\n', at) - at - 5) + " ";
  g_net = hodai::SEED_OFFLINE;
  return out;
}
void Chance() {
  // (two PCs: the same online number, 7, under different instances and handles)
  const std::string a = Draws(1007, 99, hodai::SEED_ONLINE), b = Draws(5007, 99, hodai::SEED_ONLINE);
  EXPECT(!a.empty() && a == b, "online both PCs draw the same: %s / %s", a.c_str(), b.c_str());
  EXPECT(Draws(1008, 99, hodai::SEED_ONLINE) != a, "another enemy draws others");
  EXPECT(Draws(1007, 98, hodai::SEED_ONLINE) != a, "another stage too");
}

// ---- online: PCs that run the same enemies, each with its own brain, and what the owners say (online/game/enemywords.h)
struct NetWire final : se::Wire {
  online::game::enemywords::Words words;
  online::game::enemyblows::Blows blows;
  uint32_t now = 0;
  std::vector<float> Blows(uint16_t n, uint64_t i, const std::vector<se::Dealt>& mine) override { return blows.Count(n, i, mine); }
  explicit NetWire(uint32_t salt) : words(salt) {}
  se::Heard Ask(uint16_t n, uint64_t i, uint32_t script, uint32_t have) override { return words.Ask(n, i, script, have, now); }
  void Took(uint16_t n, uint64_t i, uint32_t id) override { words.Took(n, i, id); }
  uint32_t Tell(uint16_t n, uint64_t i, bool first, double age, std::vector<uint8_t> body) override { return words.Tell(n, i, first, age, std::move(body), now); }
  void End(uint16_t n, uint64_t i) override { words.End(n, i); }
  int struck = 0;
  int Struck(uint16_t) override { return std::exchange(struck, 0); }
};
uint32_t g_this_pc = 0, g_host_pc = 0;   // (whose brain runs; the room's host, 0: offline)
struct NetPc {
  uint32_t addr;
  NetWire wire;
  std::unique_ptr<bh::EnemyBrain> brain;
  std::unique_ptr<Sim> sim;
  std::deque<std::pair<int, std::pair<uint32_t, std::vector<uint8_t>>>> in;
  int start = 0;
  std::vector<std::string> states;   // in their order
  int shots = 0;
  explicit NetPc(uint32_t a) : addr(a), wire(a * 1001) {
    bh::EnemyBrainEnv e = Env();
    e.wire = &wire;
    e.role = [] { return !g_host_pc ? 0 : g_host_pc == g_this_pc ? 1 : 2; };
    brain = std::make_unique<bh::EnemyBrain>(e);
  }
};
struct NetWorld {
  std::vector<std::unique_ptr<NetPc>> pcs;
  int now = 0, delay = 6;
  uint32_t owner = 1;
  uint16_t epoch = 0;
  bool broken = false, fresh = true;
  uint32_t added = 0;
  bool uneven = false;
  size_t bytes = 0;
  void Leave(size_t i) {   // it is gone, and the others are told (chsync's roster hook)
    const uint32_t gone = pcs[i]->addr;
    pcs.erase(pcs.begin() + static_cast<ptrdiff_t>(i));
    for (auto& p : pcs) p->wire.words.Forget(gone), p->wire.blows.Forget(gone);
  }
  NetPc& Add(const std::shared_ptr<const se::Kind>& kind) {
    const auto n = ++added;
    pcs.push_back(std::make_unique<NetPc>(n));
    NetPc& p = *pcs.back();
    p.start = now;
    p.sim = std::make_unique<Sim>(*p.brain, kind, n * 1000 + 7);   // (online number 7 on each)
    return p;
  }
  void Frame(int n = 1) {
    for (; n > 0; --n) {
      ++now;
      for (auto& p : pcs) {
        auto& w = p->wire.words;
        p->wire.now = static_cast<uint32_t>(now - p->start);
        while (!p->in.empty() && p->in.front().first <= now) {
          const auto [from, d] = p->in.front().second;
          p->in.pop_front();
          if (broken) continue;
          const auto ms = static_cast<uint64_t>(now) * 16;
          EXPECT(d[1] == online::game::enemyblows::kKindBlows ? p->wire.blows.Packet(from, d.data(), d.size(), ms) : w.Packet(from, d.data(), d.size(), ms), "a packet is refused");
        }
        w.Update(55, p->addr, p->wire.now, {{7, 0, epoch, owner, fresh}});
        std::vector<uint32_t> others;
        for (auto& o : pcs)
          if (o != p) others.push_back(o->addr), w.Clock(o->addr, true, p->start - o->start);
        const auto send = [&](uint32_t to, const std::vector<uint8_t>& d) {
          for (auto& o : pcs)
            if (o->addr == to) {   // (uneven: each link its own delay; what comes on one link stays in its order)
              o->in.push_back({now + delay + (uneven ? static_cast<int>((p->addr * 5 + to * 3) % 7) : 0), {p->addr, d}}), bytes += d.size();
              std::stable_sort(o->in.begin(), o->in.end(), [](const auto& a, const auto& b) { return a.first < b.first; });
            }
          return true;
        };
        w.Flush(others, static_cast<uint64_t>(now) * 16, send);
        p->wire.blows.Update(55, {{7, uint8_t{0}}});
        p->wire.blows.Flush(others, static_cast<uint64_t>(now) * 16, send);
        const std::string was = p->sim->State();
        p->sim->in.looks.clear();
        g_stage_seed = p->addr * 7919;   // (each PC would choose otherwise by itself: only the words keep them together)
        g_this_pc = p->addr;
        p->sim->Frame();
        const std::string is = p->sim->State();
        if (is != was || p->states.empty()) p->states.push_back(is);
        p->shots += p->sim->in.looks.find("shot") != std::string::npos;
      }
    }
  }
};
// me:was_hit online: each blow of either player reaches the script of the PC that decides once; poison and healing are none. The game: a
// message of another PC comes in, its damage goes off the HP, the enemy thinks; then this PC's player strikes (Hurt, its HP down already)
void OthersBlow() {
  g_net = hodai::SEED_ONLINE, g_stage_seed = 99;
  g_files["scripts/snort.lua"] =
      "local it = hod.enemy('snort')\nit.first = 'look'\n"
      "it.states.look = {each_frame = function(me) if me:was_hit() then return 'struck' end end}\n"
      "it.states.struck = {each_frame = function(me) if me:time_in_state() > 0.5 then return 'look' end end}\n";
  auto kind = MakeKind(kFile);
  const auto count = [](const NetPc& p) { return std::count(p.states.begin(), p.states.end(), "struck"); };
  {
    NetWorld w;
    NetPc &a = w.Add(kind), &b = w.Add(kind);   // (a decides)
    const auto theirs = [](NetPc& p, float hp) { ++p.wire.struck, p.sim->in.hp -= hp; };
    w.Frame(60);
    for (int k = 1; k <= 3; ++k) {
      b.sim->in.hp -= 5, b.sim->Hurt();
      w.Frame(w.delay);
      EXPECT(count(a) == k - 1, "blow %d: told before it came", k);
      theirs(a, 5);
      w.Frame(1);
      EXPECT(a.sim->State() == "struck", "blow %d: the PC that decides goes into %s", k, a.sim->State().c_str());
      w.Frame(90);
      EXPECT(count(a) == k && count(b) == k && a.sim->State() == "look" && b.sim->State() == "look", "blow %d: struck %d and %d times", k, (int)count(a), (int)count(b));
    }
    a.sim->in.hp -= 1, b.sim->in.hp -= 1;   // (poison)
    w.Frame(40);
    a.sim->in.hp += 3;                      // (healed)
    w.Frame(40);
    EXPECT(count(a) == 3 && count(b) == 3, "what is no blow is told: %d, %d", (int)count(a), (int)count(b));
    a.sim->Hurt();                          // (this PC's player strikes, and it takes no HP: a shield, or it can't be hurt)
    w.Frame(90);
    EXPECT(count(a) == 4 && count(b) == 4, "a blow of its own player that takes nothing: %d, %d", (int)count(a), (int)count(b));
    w.owner = 2, ++w.epoch;                 // (the other one decides now)
    w.Frame(40);
    a.sim->in.hp -= 5, a.sim->Hurt(), theirs(b, 5);
    w.Frame(90);
    EXPECT(count(a) == 5 && count(b) == 5, "after a hand-off: %d, %d", (int)count(a), (int)count(b));
  }
  // blows close together, counted by the script: none is lost, none counts twice
  // (each script: how many blows until 'struck')
  const auto until = [&](int blows, const std::function<void(NetWorld&, NetPc&)>& strike, const char* what) {
    for (const int want : {blows, blows + 1}) {
      std::string& lua = g_files["scripts/snort.lua"];
      lua = "local it = hod.enemy('snort')\nit.first = 'look'\n"
            "it.states.look = {each_frame = function(me) me.n = (me.n or 0) + (me:was_hit() and 1 or 0) if me.n >= " + std::to_string(want) + " then return 'struck' end end}\n"
            "it.states.struck = {each_frame = function(me) end}\n";
      kind = MakeKind(kFile);
      NetWorld w;
      NetPc& a = w.Add(kind);
      w.Add(kind);
      w.Frame(60);
      strike(w, a);
      w.Frame(60);
      EXPECT((a.sim->State() == "struck") == (want == blows), "%s: %s %d blows", what, want == blows ? "fewer than" : "more than", blows);
    }
  };
  const auto mine = [](NetPc& p) { p.sim->in.hp -= 5, p.sim->Hurt(); };
  const auto theirs = [](NetPc& p, int n = 1) { p.wire.struck += n, p.sim->in.hp -= 5.f * static_cast<float>(n); };
  until(1, [&](NetWorld&, NetPc& a) { mine(a); }, "one of its own player's");
  until(1, [&](NetWorld&, NetPc& a) { theirs(a); }, "one of the other's");
  until(2, [&](NetWorld&, NetPc& a) { mine(a), theirs(a); }, "both players', in one frame");
  until(2, [&](NetWorld& w, NetPc& a) { mine(a), w.Frame(1), theirs(a); }, "its own player's, the other's a frame later");
  until(2, [&](NetWorld& w, NetPc& a) { theirs(a), w.Frame(1), mine(a); }, "the other's, its own player's a frame later");
  until(3, [&](NetWorld& w, NetPc& a) { theirs(a), w.Frame(1), theirs(a), w.Frame(1), theirs(a); }, "a fast weapon of the other's");
  until(3, [&](NetWorld&, NetPc& a) { theirs(a, 3); }, "three messages in one frame");
  until(4, [&](NetWorld& w, NetPc& a) { theirs(a, 2), mine(a), w.Frame(1), mine(a); }, "all at once");
  until(2, [&](NetWorld& w, NetPc& a) { theirs(a), w.Frame(2), a.sim->in.hp -= 1, w.Frame(2), a.sim->in.hp += 9, w.Frame(1), theirs(a); }, "poison and healing between them");
}
void Online() {
  g_net = hodai::SEED_ONLINE, g_stage_seed = 99;
  g_files["scripts/snort.lua"] =
      "local it = hod.enemy('snort')\nit.first = 'look'\nit.values = {n = 0}\n"
      "it.states.look = {on_enter = function(me) me:play('stand') me:stop() end, each_frame = function(me)\n"
      "  if me:time_in_state() > 0.4 then me.n = me.n + 1 if me:chance(40) then return 'shoot' end return 'ghost' end end}\n"
      "function it.states.shoot(me) me:face('player') me:play('bite') me:wait(0.3) me:shoot('mud', {speed = 60, angle = me:random(0, 40)}) me:wait(0.5)\n"
      "  if me:chance(50) then return 'run' end return 'look' end\n"
      "it.states.run = {on_enter = function(me) me:play('run') me:harmless(true) end, each_frame = function(me)\n"
      "  me:walk_toward('player', 60) if me:time_in_state() > 0.8 then me:harmless(false) return 'look' end end}\n"
      "function it.states.ghost(me) me:opacity(10 + me.n % 80) me:scale(1.5) me:walls(false) me:gravity(false) me:hide() me:wait(0.4) me:show()\n"
      "  me:walls(true) me:gravity(true) me:scale(1) return 'look' end\n";
  const auto kind = MakeKind(kFile);
  const auto same = [](NetPc& a, NetPc& b) {
    const se::Instance &x = a.sim->in, &y = b.sim->in;
    return a.sim->State() == b.sim->State() && x.anim == y.anim && x.walls == y.walls && x.gravity == y.gravity && x.touch == y.touch && x.shown == y.shown;
  };
  for (const int delay : {1, 6, 18}) {
    g_log.clear();
    NetWorld w;
    w.delay = delay;
    NetPc &a = w.Add(kind), &b = w.Add(kind);
    a.sim->in.player = b.sim->in.player = 900;
    int apart = 0, most = 0;
    for (int f = 0; f < 3600; ++f) {
      w.Frame();
      apart = same(a, b) ? 0 : apart + 1, most = std::max(most, apart);
    }
    const size_t n = std::min(a.states.size(), b.states.size());
    EXPECT(n > 50 && a.states.size() - n <= 1 && b.states.size() == n && std::equal(b.states.begin(), b.states.end(), a.states.begin()),
           "%d frames late: the same states in the same order (%zu, %zu)", delay, a.states.size(), b.states.size());
    EXPECT(most <= delay + 3, "%d frames late: apart for %d", delay, most);
    EXPECT(a.shots > 10 && std::abs(a.shots - b.shots) <= 1, "%d late: shots %d, %d", delay, a.shots, b.shots);
    // the other PC takes over, and gives it back
    for (int k = 0; k < 6; ++k) {
      w.owner = w.owner == 1 ? 2 : 1, ++w.epoch;
      apart = most = 0;
      for (int f = 0; f < 200 + 17 * k; ++f) {
        w.Frame();
        apart = same(a, b) ? 0 : apart + 1;
        if (f > 60) most = std::max(most, apart);
      }
      EXPECT(most <= delay + 3, "%d late, hand-off %d: apart for %d", delay, k, most);
    }
    // one that joins late starts in the state it is in, with its values
    NetPc& c = w.Add(kind);
    c.sim->in.player = 900;
    w.Frame(2 * delay + 60);
    apart = most = 0;
    for (int f = 0; f < 600; ++f) {
      w.Frame();
      apart = same(a, c) && same(b, c) ? 0 : apart + 1, most = std::max(most, apart);
    }
    EXPECT(most <= 2 * delay + 3, "%d late, joined: apart for %d", delay, most);
    EXPECT(!Logged("could not be taken") && !a.sim->in.killed && !b.sim->in.killed && !c.sim->in.killed, "%s", g_log.c_str());
  }
  {   // an enemy with 20 bodies: every PC moves them, blows are told, and all PCs have the same ones left
    const std::string before = g_files["scripts/snort.lua"];
    g_files["scripts/snort.lua"] =
        "local it = hod.enemy('snort')\nit.first = 'hang'\nit.values = {n = 0}\n"
        "local function ring(me, fast)\n  local t = me:time_in_state() * fast + me.n * 40\n"
        "  for i = 1, 16 do local a = t + i * 22.5 me:part_move('sword', i, 40 * math.cos(math.rad(a)), 40 * math.sin(math.rad(a)), a) me:part_show('sword', i, true) end\n"
        "  for i = 1, 4 do me:part_move('shield', i, 60, i * 20, 0) me:part_show('shield', i, true) end\nend\n"
        "it.states.hang = function(me) ring(me, 90) if me:time_in_state() > 1.5 then me.n = me.n + 1 if me:parts_left('sword') <= 8 then return 'mend' end\n"
        "  if me:chance(50) then return 'spin' end return 'hang' end end\n"
        "it.states.spin = function(me) ring(me, 700) if me:time_in_state() > 2 then return 'hang' end end\n"
        "it.states.mend = {on_enter = function(me) for i = 1, 8 do me:part_mend('sword', i) end end, each_frame = function(me) ring(me, 0)\n"
        "  if me:time_in_state() > 0.3 and not me.half then me.half = true for i = 9, 16 do me:part_mend('sword', i) end end\n"
        "  if me:time_in_state() > 1 then me.half = false return 'hang' end end}\n";
    static constexpr float kBlows[] = {1, 2, 3, 4, 0.3f, 0.7f, 4.05f, 7.3f, 6.6599998f};   // (most are no number a float keeps exactly)
    for (const int delay : {2, 7, 15}) {
      g_log.clear();
      NetWorld w;
      w.delay = delay;
      for (int i = 0; i < 4; ++i) w.Add(kind);
      std::mt19937 dice(static_cast<uint32_t>(delay));
      std::vector<std::array<std::pair<uint32_t, float>, 20>> seen(4);
      for (auto& one : seen) one.fill({0, 1e9f});
      int blows = 0, mended = 0, back = 0, differ = 0, quiet = 0, looked = 0;
      for (int f = 0; f < 60 * 240; ++f) {
        const bool fight = f / 120 % 3 != 2;   // (4 seconds of blows, 2 without)
        for (auto& p : w.pcs)
          if (fight && dice() % 30 == 0) {   // (his weapon goes through some of them)
            for (size_t i = dice() % 20, k = 0; k < 1 + dice() % 3; ++k, i = (i + 1) % 20)
              if (p->sim->in.parts[i].look.shown && p->sim->in.left(i) > 0) p->sim->in.parts[i].blow = kBlows[dice() % std::size(kBlows)], ++blows;
          }
        if (f % 2000 == 1999) w.owner = 1 + dice() % 4, ++w.epoch;
        w.Frame();
        quiet = fight ? 0 : quiet + 1;
        for (size_t n = 0; n < 4; ++n)
          for (size_t i = 0; i < 20; ++i) {   // in one round a part only loses HP
            const auto& in = w.pcs[n]->sim->in;
            auto& [round, hp] = seen[n][i];
            if (in.parts[i].look.round != round) round = in.parts[i].look.round, hp = 1e9f, mended += !n;
            back += in.left(i) > hp + 1e-4f, hp = in.left(i);
          }
        const std::string state = w.pcs[0]->sim->State();
        const bool together = std::all_of(w.pcs.begin(), w.pcs.end(), [&](auto& p) { return p->sim->State() == state; });
        if (quiet > 3 * delay + 6 && together && state != "mend") ++looked;
        if (quiet > 3 * delay + 6 && together && state != "mend")
          for (size_t n = 1; n < 4; ++n)
            for (size_t i = 0; i < 20; ++i) {
              const auto &x = w.pcs[0]->sim->in, &y = w.pcs[n]->sim->in;
              differ += (x.left(i) > 0) != (y.left(i) > 0) || std::fabs(x.left(i) - y.left(i)) > 1e-3f || x.parts[i].look.round != y.parts[i].look.round;
            }
      }
      // (4 PCs send to 3 others each)
      const double second = static_cast<double>(w.bytes) / 240 / 12;
      std::printf("parts, %d frames late: %d blows, mended %d times, %.0f bytes a second to one PC\n", delay, blows, mended, second);
      EXPECT(blows > 500 && mended > 100, "it was a fight: %d blows, %d mended", blows, mended);
      EXPECT(back == 0, "%d late: a part got HP back %d times", delay, back);
      EXPECT(differ == 0 && looked > 1000, "%d late: %d times other HP on another PC in %d frames", delay, differ, looked);
      EXPECT(second < 1500, "%d late: %.0f bytes a second", delay, second);
      EXPECT(!Logged("could not be taken") && !w.pcs[1]->sim->in.killed, "%s", g_log.c_str());
    }
    // the places: every PC works them out itself. No state here comes back as itself, so a new one is always another name
    g_files["scripts/snort.lua"] =
        "local it = hod.enemy('snort')\nit.first = 'hang'\nit.values = {a = 0, v = 0}\n"
        "local function ring(me, fast)\n  local a = me.a + me:time_in_state() * fast\n  for i = 1, 16 do local d = a + i * 22.5\n"
        "    local x, y = me:part_x('sword', i), me:part_y('sword', i)\n"                    // (they come after the ring, as the Spectral Sword's: each place hangs on the one before)
        "    me:part_move('sword', i, x + (40 * math.cos(math.rad(d)) - x) / 8, y + (40 * math.sin(math.rad(d)) - y) / 8, d) me:part_show('sword', i, true) end\n"
        "  for i = 1, 4 do me:part_show('shield', i, true)\n"                               // (they only drift: where they are is where they ever were, so it has to come with the word)
        "    me:part_move('shield', i, me:part_x('shield', i) + me.v * i * me:frame_time(), me:part_y('shield', i) - me.v * me:frame_time()) end\n  return a\nend\n"
        "local function state(fast, long, nexts) return function(me) local a = ring(me, fast) if me:time_in_state() > long then me.a = a % 360 me.v = me:random(-25, 25)\n"
        "  if me:parts_left('sword') <= 8 and nexts[3] then return nexts[3] end return nexts[me:chance(50) and 1 or 2] end end end\n"
        "it.states.hang = state(90, 1.5, {'spin', 'rest', 'mend'})\nit.states.rest = state(-60, 1, {'spin', 'hang', 'mend'})\nit.states.spin = state(300, 2, {'hang', 'rest'})\n"
        "it.states.mend = {on_enter = function(me) for i = 1, 16 do me:part_mend('sword', i) end end, each_frame = state(0, 1, {'hang', 'rest'})}\n";
    const auto fight = [](NetWorld& w, std::mt19937& dice, int frames, bool blows) {
      for (int f = 0; f < frames; ++f) {
        for (auto& p : w.pcs)
          if (blows && dice() % 40 == 0)
            for (size_t i = dice() % 20, k = 0; k < 3; ++k, i = (i + 1) % 20)
              if (p->sim->in.parts[i].look.shown && p->sim->in.left(i) > 0) p->sim->in.parts[i].blow = 1;
        w.Frame();
      }
    };
    // In `frames` without a blow: how far a sword is from the same one of the first PC while all have been in one state for a while, and
    // how often one has other parts left
    struct Apart {
      double most = 0, drifts = 0;   // the swords, whose places hang on the state's time; the shields, which only drift
      int other = 0, looked = 0;
    };
    const auto look = [](NetWorld& w, int frames) {
      Apart out;
      std::string state;
      int since = 0;
      for (int f = 0; f < frames; ++f) {
        w.Frame();
        const std::string now = w.pcs[0]->sim->State();
        const bool together = std::all_of(w.pcs.begin(), w.pcs.end(), [&](auto& p) { return p->sim->State() == now; });
        since = together && now == state ? since + 1 : 0, state = now;
        if (since < 20) continue;
        ++out.looked;
        for (size_t n = 1; n < w.pcs.size(); ++n)
          for (size_t i = 0; i < 20; ++i) {
            const auto &x = w.pcs[0]->sim->in, &y = w.pcs[n]->sim->in;
            double& far_off = i < 16 ? out.most : out.drifts;
            far_off = std::max(far_off, std::hypot(double{x.parts[i].look.x} - y.parts[i].look.x, double{x.parts[i].look.y} - y.parts[i].look.y));
            out.other += x.left(i) != y.left(i) || x.parts[i].look.round != y.parts[i].look.round || x.parts[i].look.shown != y.parts[i].look.shown;
          }
      }
      return out;
    };
    const auto agree = [&](NetWorld& w, const char* when) {
      const Apart a = look(w, 900);
      std::printf("parts, %s: places at most %.2f pixels apart (those that only drift: %.2f), other parts left %d times in %d frames\n", when, a.most, a.drifts, a.other, a.looked);
      EXPECT(a.looked > 200 && a.other == 0, "%s: other parts left %d times in %d frames", when, a.other, a.looked);
      EXPECT(a.most < 5, "%s: %.2f pixels apart", when, a.most);   // (the ring's fastest: 3.5 pixels a frame)
      // (a word says where they were when the state began and comes late: they stay that much behind, 100 pixels a second at most, and no more: the next word starts from the owner's places again)
      EXPECT(a.drifts > 0 && a.drifts < 5 + 100.0 * (w.delay + 7) / 60, "%s: those that drift %.2f pixels apart", when, a.drifts);
    };
    for (const int delay : {2, 9}) {
      std::mt19937 dice(static_cast<uint32_t>(delay) + 50);
      {
        NetWorld w;
        w.delay = delay;
        w.uneven = true;
        for (int i = 0; i < 3; ++i) w.Add(kind);
        fight(w, dice, 1500, true), fight(w, dice, 60, false);
        agree(w, "after a fight");
        // one comes into the stage later: what is broken is broken there too, in the right rounds
        fight(w, dice, 700, true);
        w.Add(kind);
        fight(w, dice, 200, false);
        agree(w, "one joined late");
        // nothing arrives for four seconds of blows, and what was on the way is lost. Then nobody strikes: only telling it again helps
        fight(w, dice, 300, true);
        w.broken = true, fight(w, dice, 240, true), w.broken = false;
        fight(w, dice, 1200, false);
        for (const auto& p : w.pcs) EXPECT(p->wire.blows.Stats().lost >= 1, "PC %u saw its link lose something", p->addr);
        agree(w, "after a lost link");
        // the host, who owns it, leaves in the middle of the blows: the next one owns it, and what he broke stays broken
        fight(w, dice, 300, true);
        std::vector<uint32_t> rounds;
        std::vector<bool> gone;
        const auto& his = w.pcs[0]->sim->in;
        for (int f = 0; f < 600 && !(his.left(0) > 0 && std::count_if(his.mine.begin(), his.mine.end(), [](const auto& d) { return d.hp > 0; }) >= 3); ++f) fight(w, dice, 1, true);
        fight(w, dice, 2 * delay + 16, false);
        for (size_t i = 0; i < 20; ++i) rounds.push_back(his.parts[i].look.round), gone.push_back(!(his.left(i) > 0));
        w.Leave(0), w.owner = 2, ++w.epoch;
        fight(w, dice, 2, false);
        int back = 0;
        for (auto& p : w.pcs)
          for (size_t i = 0; i < 20; ++i) back += gone[i] && p->sim->in.parts[i].look.round == rounds[i] && p->sim->in.left(i) > 0;
        EXPECT(std::count(gone.begin(), gone.end(), true) > 0 && back == 0, "the host left: %d parts came back", back);
        fight(w, dice, 200, false);
        agree(w, "the host left");
        fight(w, dice, 900, true), fight(w, dice, 200, false);
        agree(w, "and a fight without him");
      }
      {   // two players at one moment, and a blow on its way while the owner makes them whole: the order the news comes in doesn't matter
        NetWorld w;
        w.delay = delay, w.uneven = true;
        for (int i = 0; i < 3; ++i) w.Add(kind);
        fight(w, dice, 100, false);
        const auto strike = [&](size_t pc, std::initializer_list<size_t> parts) { for (const size_t i : parts) w.pcs[pc]->sim->in.parts[i].blow = 1; };
        strike(0, {0, 1, 2, 3, 17}), strike(1, {2, 3, 4, 5, 17}), strike(2, {5, 6, 7, 0, 17});   // (the same shield by all three)
        fight(w, dice, 3 * delay + 20, false);
        for (auto& p : w.pcs) {
          int left = 0;
          for (size_t i = 0; i < 16; ++i) left += p->sim->in.left(i) > 0;
          EXPECT(left == 8 && p->sim->in.left(17) == 27, "three players at once: %d swords left, the shield has %g", left, p->sim->in.left(17));
        }
        for (int f = 0; f < 900 && w.pcs[0]->sim->State() != "mend"; ++f) {
          if (w.pcs[0]->sim->in.parts[8].look.round == 0 && f % 5 == 0) strike(2, {8 + static_cast<size_t>(f / 5 % 8)});   // (the guest goes on striking up to the very moment)
          w.Frame();
        }
        EXPECT(w.pcs[0]->sim->State() == "mend", "it makes new ones");
        fight(w, dice, 3 * delay + 80, false);
        for (auto& p : w.pcs)
          for (size_t i = 0; i < 16; ++i) EXPECT(p->sim->in.left(i) == 1 && p->sim->in.parts[i].look.round == w.pcs[0]->sim->in.parts[i].look.round, "sword %zu is whole on every PC", i);
        agree(w, "made anew while blows were on their way");
      }
    }
    g_files["scripts/snort.lua"] = before;
  }
  {   // two to four PCs' blows on one part, each adding them up in its own order: broken on all of them or on none
    std::mt19937 dice(7);
    std::uniform_real_distribution<float> blow(0.3f, 40);
    int broken = 0, apart = 0, crumbs = 0;
    for (int n = 0; n < 200000; ++n) {
      const float full = n % 3 ? 100.f : 30.f;
      const int pcs = 2 + n % 3;
      std::array<float, 4> dealt{};
      const auto left = [&](int pc) {
        float theirs = 0;
        for (int o = 0; o < pcs; ++o) theirs += o == pc ? 0 : dealt[static_cast<size_t>(o)];
        crumbs += full - dealt[static_cast<size_t>(pc)] - theirs > 0 && !(se::PartLeft(full, dealt[static_cast<size_t>(pc)], theirs) > 0);
        return se::PartLeft(full, dealt[static_cast<size_t>(pc)], theirs);
      };
      for (int k = 0; k < 400 && left(0) > 0; ++k) {
        const int pc = static_cast<int>(dice() % static_cast<uint32_t>(pcs));
        dealt[static_cast<size_t>(pc)] += std::min(blow(dice) * 0.9f, left(pc));
      }
      int gone = 0;
      for (int pc = 0; pc < pcs; ++pc) gone += !(left(pc) > 0);
      broken += gone == pcs, apart += gone != 0 && gone != pcs;
    }
    EXPECT(broken == 200000 && apart == 0 && crumbs > 1000, "%d broken on every PC, %d not on all, %d crumbs", broken, apart, crumbs);
  }
  {   // the link breaks for a while: no state is chosen here, and it goes on together afterwards
    NetWorld w;
    NetPc &a = w.Add(kind), &b = w.Add(kind);
    a.sim->in.player = b.sim->in.player = 900;
    w.Frame(300);
    w.broken = true, w.Frame(200);
    w.broken = false, w.Frame(1100);
    int apart = 0, most = 0;
    for (int f = 0; f < 600; ++f) w.Frame(), apart = same(a, b) ? 0 : apart + 1, most = std::max(most, apart);
    EXPECT(most <= 9, "after a break: apart for %d", most);
  }
  {   // the owner's copy sleeps: each goes its own way (and so the test above says something)
    NetWorld w;
    w.fresh = false;
    NetPc &a = w.Add(kind), &b = w.Add(kind);
    a.sim->in.player = b.sim->in.player = 900;
    int apart = 0;
    for (int f = 0; f < 1200; ++f) w.Frame(), apart += !same(a, b);
    EXPECT(apart > 200, "without the owner they differ: %d frames", apart);
    w.fresh = true, w.Frame(120), apart = 0;
    for (int f = 0; f < 600; ++f) w.Frame(), apart += !same(a, b);
    EXPECT(apart < 200, "and it brings them together again: %d", apart);
  }
  {   // its online number comes when it is in a later state already: that one is said, not taken for the first
    NetWorld w;
    NetPc &a = w.Add(kind), &b = w.Add(kind);
    a.sim->in.player = b.sim->in.player = 900;
    a.sim->in.numbered = b.sim->in.numbered = false;
    for (int f = 0; f < 600 && !(a.sim->State() == "shoot" && b.sim->State() == "ghost"); ++f) w.Frame();
    EXPECT(a.sim->State() == "shoot" && b.sim->State() == "ghost", "in two states: %s, %s", a.sim->State().c_str(), b.sim->State().c_str());
    a.sim->in.numbered = b.sim->in.numbered = true;
    w.Frame(2 * w.delay + 4);
    EXPECT(same(a, b), "together as soon as the word is here: %s, %s", a.sim->State().c_str(), b.sim->State().c_str());
  }
  // at an edge (912; it is asked for from 900 on) its script chooses the next state without a stop: the other PC, which waits for the word,
  // doesn't walk off it. One that means to walk off does so on both, also when its state changes just there
  // (60: the wait for the word is over before it comes, and the script chooses again)
  for (const int delay : {1, 6, 18, 40, 60})
    for (const bool stays : {true, false}) {
      g_files["scripts/snort.lua"] = std::string("local it = hod.enemy('snort')\nit.first = 'walk'\n"
          "function it.states.walk(me) while true do ") + (stays ? "if me:ledge_ahead() then return 'back' end" : "if me:ledge_ahead() then return 'on' end") +
          " me:face('right') me:walk_forward(96) me:wait(0) end end\n"
          "it.states.back = {on_enter = function(me) me:face('left') end, each_frame = function(me) me:walk_forward(96) if me:time_in_state() > 0.5 then return 'walk' end end}\n"
          "it.states.on = {each_frame = function(me) me:walk_forward(96) if me:time_in_state() > 5 then return 'walk' end end}\n";
      NetWorld w;
      w.delay = delay;
      NetPc &a = w.Add(kind), &b = w.Add(kind);
      a.sim->in.x = b.sim->in.x = 860;
      float far_a = 0, far_b = 0;
      for (int f = 0; f < (stays ? 1800 : 240); ++f) w.Frame(), far_a = std::max(far_a, a.sim->in.x), far_b = std::max(far_b, b.sim->in.x);
      EXPECT(stays ? a.states.size() > 20 && (delay > 45 || b.states.size() + 1 >= a.states.size()) && far_a < 912 && far_b < 912 : far_a > 1000 && far_b > 1000,
             "%d frames late, %s: at most %g, %g (%zu, %zu states)", delay, stays ? "it stays on its platform on both" : "it walks off on both", far_a, far_b, a.states.size(), b.states.size());
    }
  {   // a script of one state: its first word starts nothing again
    g_files["scripts/snort.lua"] = One("me:play('bite') me:shoot('mud') while true do me:wait(0) end");
    NetWorld w;
    NetPc &a = w.Add(kind), &b = w.Add(kind);
    w.Frame(300);
    EXPECT(a.shots == 1 && b.shots == 1 && b.sim->in.played.size() == 1, "one state: shots %d, %d", a.shots, b.shots);
  }
  {   // hod.is_host on PCs without any script mod: no hook of the mods' ever asked for the role (bh_net.h g_net_role)
    g_files["scripts/snort.lua"] = One("while true do me:opacity(hod.is_host() and 70 or 30) me:wait(0) end");
    EXPECT(!bh::g_nmods && !bh::g_net_role.load(), "no mod, no role");
    NetWorld w;
    NetPc &a = w.Add(kind), &b = w.Add(kind);
    const auto says = [&](NetPc& p, const char* what) { return p.sim->in.looks.find(what) != std::string::npos; };
    g_host_pc = 1, w.Frame(20);
    EXPECT(says(a, "opacity 70") && says(b, "opacity 30"), "the first is the host: %s / %s", a.sim->in.looks.c_str(), b.sim->in.looks.c_str());
    w.owner = 2, w.epoch = 1, w.Frame(20);
    EXPECT(says(a, "opacity 70") && says(b, "opacity 30"), "whoever owns the enemy");
    g_host_pc = 2, w.Frame(20);
    EXPECT(says(a, "opacity 30") && says(b, "opacity 70"), "the host left: the other one is");
    g_host_pc = 0, w.Frame(20);
    EXPECT(says(a, "opacity 70") && says(b, "opacity 70"), "offline: each");
    bh::g_net_role.store(2), g_host_pc = 1, w.Frame(20);
    EXPECT(says(a, "opacity 30"), "with a script mod its hooks' answer counts, as before");
    bh::g_net_role.store(0), g_host_pc = 0;
  }
  {   // words nobody sends: every length, any byte
    bh::BodyWord x, y;
    x.script.has_values = true, x.script.values = {1, 2, 3}, x.moves.rng = 77, x.moves.speed = 2.5, x.moves.leash = 90, x.moves.offset_y = -4, x.moves.scale = 2;
    x.moves.gravity = -1, x.moves.move = 8, x.anim = 4, x.facing = 1, x.walls = true;
    const auto bytes = bh::enemy_word_pack(x);
    {   // with parts
      auto z = x;
      z.parts.resize(3), z.parts[1] = {9, 4, true, true, -7.5f, 12, 270, 40};
      const auto more = bh::enemy_word_pack(z);
      bh::BodyWord got;
      EXPECT(more.size() == bytes.size() + 4 + 3 * bh::kBodyWordPart && bh::enemy_word_read(more, &got) && got.parts.size() == 3 && got.script.values == x.script.values && got.parts[1].round == 9 &&
                 got.parts[1].anim == 4 && got.parts[1].shown && got.parts[1].harmless && got.parts[1].x == -7.5f && got.parts[1].turn == 270 && got.parts[1].opacity == 40 && got.parts[0].anim == -1 && !got.parts[2].shown,
             "parts come over whole");
      for (size_t n = 0; n < bh::kBodyWordHead + 4 + 3 * bh::kBodyWordPart; ++n) EXPECT(!bh::enemy_word_read({more.begin(), more.begin() + static_cast<ptrdiff_t>(n)}, &got), "parts cut at %zu", n);
      for (const auto& [at, v] : {std::pair<size_t, uint8_t>{0, 0}, {3, 0x7F}, {4 + 6, 4}, {4 + 5, 0x80}, {4 + 7 + 3, 0x7F}, {4 + 15 + 3, 0xC0}}) {
        auto bad = more;
        bad[bh::kBodyWordHead + at] = v;
        if (!at) bad[bh::kBodyWordHead] = bad[bh::kBodyWordHead + 1] = 0;
        EXPECT(!bh::enemy_word_read(bad, &got) || at == 4 + 15 + 3, "a bad byte %zu of the parts", at);
      }
    }
    EXPECT(bytes.size() == bh::kBodyWordHead + 3 && bh::enemy_word_read(bytes, &y) && y.script.values == x.script.values && y.moves.rng == 77 && y.moves.speed == 2.5 &&
               y.moves.leash == 90 && y.moves.offset_y == -4 && y.moves.scale == 2 && y.moves.gravity == -1 && y.moves.move == 8 && y.anim == 4 && y.facing == 1 &&
               y.walls && !y.falls && y.moves.shown && !y.moves.harmless, "a word comes over whole");
    for (size_t n = 0; n < bh::kBodyWordHead; ++n) EXPECT(!bh::enemy_word_read({bytes.begin(), bytes.begin() + static_cast<ptrdiff_t>(n)}, &y), "cut at %zu", n);
    for (const auto& [at, v] : {std::pair<size_t, uint8_t>{8, 0xFF}, {9, 0}, {10, 9}, {11, 2}, {13, 0x80}, {17, 0x7F}}) {
      auto bad = bytes;
      bad[at] = v;
      if (at == 17) bad[16] = 0x80;
      EXPECT(!bh::enemy_word_read(bad, &y), "byte %zu", at);
    }
  }
  g_net = hodai::SEED_OFFLINE;
}

void Threads(const std::string& snort) {
  g_files["scripts/snort.lua"] = snort;
  g_reads = 0;
  bh::EnemyBrain brain(Env());
  const auto k = MakeKind(kFile);
  std::vector<std::unique_ptr<Sim>> all(64);
  std::vector<std::thread> t;
  for (int n = 0; n < 8; n++)
    t.emplace_back([&, n] {
      for (int i = n * 8; i < n * 8 + 8; i++) all[static_cast<size_t>(i)] = std::make_unique<Sim>(brain, k, 1000 + i, 100.0f + 15 * i);
      for (int f = 0; f < 600; f++)
        for (int i = n * 8; i < n * 8 + 8; i++) {
          Sim& s = *all[static_cast<size_t>(i)];
          s.in.player = f % 200 < 100 ? s.in.x + 100 : -1;
          s.Frame();
        }
      for (int i = n * 8; i < n * 8 + 8; i++) brain.Gone(1000 + i);
    });
  for (auto& x : t) x.join();
  bool dead = false;
  for (const auto& s : all) dead |= s->in.killed;
  EXPECT(!dead && g_reads == 1, "64 enemies on 8 threads, one script: %s", g_log.c_str());
}

std::string ReadAll(const char* path) {
  std::string s;
  if (FILE* f = fopen(path, "rb")) {
    char b[4096];
    for (size_t n; (n = fread(b, 1, sizeof b, f)) > 0;) s.append(b, n);
    fclose(f);
  }
  return s;
}

}  // namespace

// test_enemybrain SNORT.lua
int main(int argc, char** argv) {
  const std::string snort = ReadAll(argc > 1 ? argv[1] : "snort.lua");
  EXPECT(!snort.empty(), "Snort's script is given");
  SnortLives(snort);
  BodyCalls();
  Leashed();
  Touching();
  Flyer();
  Lands();
  Mistakes();
  Chance();
  OthersBlow();
  Online();
  Threads(snort);
  if (g_fail) return std::printf("%d FAILED\n", g_fail), 1;
  std::printf("the brain of script enemies: all passed\n");
  return 0;
}
