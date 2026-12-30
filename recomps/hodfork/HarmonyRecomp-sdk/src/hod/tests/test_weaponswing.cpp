// openhod: attack_speed and the weapon swing (features.h behaviour_swing_rate on 8246FEB0;
// B-fork-attack-speed-whip-never-hits). The game's own swing functions (gen/weapon_swing.inc: start 824702F0, update
// 8246FEB0, stop 82470278) run on fake guest memory, frame by frame as in the game: the update, the body (its motion
// k x faster by the body hook), the draw that moves the swing's sprite. With the body faster and the swing not, no
// frame with a hit box is ever shown; with the hook every speed of the range hits, at the time the speed asks for.
// And hod.weapon_clip on the same swing (behaviour_swing_clip, B-fork-weapon-clip-shield-only): there the sprite is the
// game's own code too (gen/weapon_clip.inc: the holder's start, its two draws, the sprite's advance and its frame for the
// time, 823D4098), so the test sees which frames of the weapon's art are drawn and, for the holder's animation as the hit
// box code 824844B8 asks it, which frame's boxes hit.
#include "gen_harness.h"

#include <algorithm>
#include <atomic>
#include <cmath>

extern "C" {
REX_FUNC(sub_8225CEC0);
REX_FUNC(sub_824527F0);
REX_FUNC(sub_8246C700);
REX_FUNC(sub_824704F8);
REX_FUNC(sub_8225CC08);
REX_FUNC(sub_8225CA18);
REX_FUNC(sub_823D3038);
REX_FUNC(sub_823D4098);
REX_FUNC(sub_823D1F10);
REX_FUNC(sub_823D3330);
REX_FUNC(sub_823D2DF8);
REX_FUNC(sub_823D1660);
REX_FUNC(sub_823D5008);
REX_FUNC(sub_823D5A80);
REX_FUNC(sub_825C01B8);
}
static PPCRegister& Gpr(PPCContext& c, int i) {   // r22-r31
  PPCRegister* const r[] = {&c.r22, &c.r23, &c.r24, &c.r25, &c.r26, &c.r27, &c.r28, &c.r29, &c.r30, &c.r31};
  return *r[i - 22];
}
static void SaveGprs(PPCContext& ctx, uint8_t* base, int from) {   // (where the game's own puts them)
  for (int i = from; i < 32; ++i) REX_STORE_U64(ctx.r1.u32 - 8 * (33 - i), Gpr(ctx, i).u64);
}
static void RestoreGprs(PPCContext& ctx, uint8_t* base, int from) {
  for (int i = from; i < 32; ++i) Gpr(ctx, i).u64 = REX_LOAD_U64(ctx.r1.u32 - 8 * (33 - i));
}
extern "C" {
#define GPRLR(n) \
  REX_FUNC(__savegprlr_##n) { SaveGprs(ctx, base, n); } \
  REX_FUNC(__restgprlr_##n) { RestoreGprs(ctx, base, n); }
GPRLR(22)
GPRLR(26)
GPRLR(27)
GPRLR(28)
#undef GPRLR
}
#include "gen/weapon_swing.inc"
#include "gen/weapon_clip.inc"

using gen_harness::GuestMem;
using gen_harness::NewContext;

// ---- what behaviour_swing_rate and behaviour_attacking (cut from features.h) call
static double g_k = 1;   // the chain's answer
namespace hub {
struct Next {
  PPCFunc* f = &gen_sub_8246FEB0;
  void operator()(void* c, uint8_t* b) const { f(*static_cast<PPCContext*>(c), b); }
};
}  // namespace hub
namespace gc {
static uint32_t rd(uint8_t* base, uint32_t a) { return REX_LOAD_U32(a); }
static float rdf(uint8_t* base, uint32_t a) {
  const uint32_t v = REX_LOAD_U32(a);
  float f;
  std::memcpy(&f, &v, 4);
  return f;
}
static void wrf(uint8_t* base, uint32_t a, float f) {
  uint32_t v;
  std::memcpy(&v, &f, 4);
  REX_STORE_U32(a, v);
}
static void wr(uint8_t* base, uint32_t a, uint32_t v) { REX_STORE_U32(a, v); }
static double& f1(void* c) { return static_cast<PPCContext*>(c)->f1.f64; }
constexpr uint32_t kOwner = 0x40010000, kCtrl = 0x40020000, kOwnerHandle = 0x00010003;
static uint32_t entity_of(uint8_t*, uint32_t h) { return h == kOwnerHandle ? kOwner : 0; }
static uint32_t player_of(uint8_t* b, uint32_t o) { return o ? rd(b, o + 2340) : 0; }
}  // namespace gc
namespace hubcore {
static bool block_ok(uint8_t*, uint32_t a, uint32_t) { return a != 0; }
static uint8_t rd8(uint8_t* b, uint32_t a) { return b[a]; }
static uint16_t rd16(uint8_t* base, uint32_t a) { return REX_LOAD_U16(a); }
static void wr16(uint8_t* base, uint32_t a, uint16_t v) { REX_STORE_U16(a, v); }
}  // namespace hubcore
namespace charhost {
struct Template {};
static int action_state(const Template&) { return 53; }
}  // namespace charhost
namespace bh {
enum { RT_MODIFIER = 0 };
static std::atomic<int> g_rules_live[1]{1};
static std::atomic<bool> g_wants_wclip{false};
static int32_t g_clip = -1, g_clip_row = -1;   // bh_weaponclip.h's one entry, for kOwner (row -1: any)
static int32_t wclip_for(uint32_t guest, uint32_t row) {
  return guest == gc::kOwner && (g_clip_row < 0 || (uint32_t)g_clip_row == row) ? g_clip : -1;
}
static uint32_t move_bits(float f) {
  uint32_t u;
  std::memcpy(&u, &f, 4);
  return u;
}
}  // namespace bh
static uint64_t reg(void* c, int) { return static_cast<PPCContext*>(c)->r3.u64; }
static double behaviour_attack_k(uint32_t entity) { return entity == gc::kOwner ? g_k : 1; }
static const ::charhost::Template* behaviour_tmpl_quiet(uint8_t*, uint32_t) { return nullptr; }
#include "test_weaponswing_cut.inc"

namespace {

constexpr u32 kSwing = 0x40000000, kSprites = 0x40001000, kHolder = 0x40002000, kSprite = 0x40003000,
              kSwingVt = 0x40004000, kHolderVt = 0x40005000, kCtrlVt = 0x40006000, kTable = 0x40008000,
              kManager = 0x40009000, kBody = 0x4000A000, kStack = 0x4FFF0000;
constexpr u32 kFn = 0x50000000;   // guest addresses of the fakes
constexpr double kTicks = 59.94;  // the sprite clock (823D3330)
#define CHECK(c, ...)                       \
  do {                                      \
    if (!(c)) {                             \
      ++g_fail;                             \
      std::printf("FAIL %s: ", #c);         \
      std::printf(__VA_ARGS__);             \
      std::printf("\n");                    \
    }                                       \
  } while (0)

enum Fake : u32 { kSetRate = 1, kNop, kState612, kHold, kRate, kStopAt, kAlpha, kHasBit, kStop };
extern "C" {
REX_FUNC(f_set_rate) { gc::wrf(base, kSprite + 32, static_cast<float>(ctx.f1.f64)); }
REX_FUNC(f_nop) { (void)base; ctx.r3.u64 = 0; ctx.f1.f64 = 0; }
REX_FUNC(f_state) { ctx.r3.u64 = REX_LOAD_U32(ctx.r3.u32 + 612); }
REX_FUNC(f_hold) { (void)base; ctx.r3.u64 = 0; }
REX_FUNC(f_rate) { ctx.f1.f64 = gc::rdf(base, ctx.r3.u32 + 496); }     // entry 230 of all twelve modules
REX_FUNC(f_stop_at) { ctx.f1.f64 = gc::rdf(base, ctx.r3.u32 + 500); }  // entry 231
REX_FUNC(f_alpha) { (void)base; ctx.f1.f64 = 1; }
}
PPCFunc* ResolveFake(u32 g) {
  switch (g - kFn) {
    case kSetRate: return &f_set_rate;
    case kNop: return &f_nop;
    case kState612: return &f_state;
    case kHold: return &f_hold;
    case kRate: return &f_rate;
    case kStopAt: return &f_stop_at;
    case kAlpha: return &f_alpha;
    case kHasBit: return &f_hold;
    case kStop: return &gen_sub_82470278;
  }
  return nullptr;
}

bool g_art = false;                      // the sprite is the game's own code, on Art()'s resource
double g_dt = 1 / 60.0;
int g_drawn = -1, g_asked = -1, g_box = -1;
constexpr u32 kRes = 0x4000B000, kRes2 = 0x4000C000;

// The weapon's art: animation a has the frames 10 a + 0, 1, 2 for 5, 7 and 9 ticks (the whip's), each with one box
constexpr int kAnims = 6;
void Art(GuestMem& m) {
  for (u32 a : {kRes, kRes2, 0x821D4000u, 0x821DF000u}) m.Map(a, 0x1000);
  u8* b = m.base();
  gc::wrf(b, 0x82103000 + 0xC8, -1.0f);            // 823D3038's "the sprite's own time"
  gc::wrf(b, 0x821D4848, static_cast<float>(1 / kTicks));
  gc::wrf(b, 0x821DF7F4, static_cast<float>(kTicks));
  m.W32(kSprite + 12, kRes);
  m.W32(kRes + 56, kRes + 0x100);   // frames: count, then their records
  m.W32(kRes + 68, kRes + 0x200);
  b[kRes + 0x101] = 10 * kAnims;
  for (u32 f = 0; f < 10 * kAnims; ++f) m.W32(kRes + 0x200 + 4 * f, kRes + 0x400);
  b[kRes + 0x400 + 42] = 1;         // one part, one box
  m.W32(kRes + 60, kRes + 0x104);   // animations: count, records, keys, lengths
  b[kRes + 0x105] = kAnims;
  m.W32(kRes + 80, kRes + 0x110);
  m.W32(kRes + 84, kRes + 0x130);
  m.W32(kRes + 88, kRes + 0x150);
  for (u32 a = 0; a < kAnims; ++a) {
    m.W32(kRes + 0x110 + 4 * a, kRes + 0x500);
    m.W32(kRes + 0x130 + 4 * a, kRes2 + 0x100 * a);
    m.W32(kRes + 0x150 + 4 * a, 21);
    for (u32 i = 0; i < 3; ++i) {
      b[kRes2 + 0x100 * a + 21 * i + 1] = static_cast<u8>(10 * a + i);
      b[kRes2 + 0x100 * a + 21 * i + 3] = static_cast<u8>(5 + 2 * i);
    }
  }
  b[kRes + 0x500 + 34] = 3;
}

struct Weapon {
  const char* name;
  double delay;            // seconds the swing waits (ctrl entry 126)
  int hit_from, hit_to;    // ticks with a hit box on
  int body;                // the body motion's ticks: the attack state ends with it
};
struct Result {
  int hits = 0;            // drawn frames with a hit box
  double first = -1;       // seconds from the attack to the first one
  bool stopped = false;
};

void Setup(GuestMem& m, const Weapon& w) {
  for (u32 a : {kSwing, kSprites, kHolder, kSprite, kSwingVt, kHolderVt, kCtrlVt, kCtrlVt + 0x1000, kTable, kManager, kBody}) m.Map(a, 0x1000);
  m.Map(gc::kOwner, 0x1000);
  m.Map(gc::kCtrl, 0x1000);
  m.Map(kStack - 0x4000, 0x8000);
  m.Map(0x82102000, 0x2000);   // constants
  m.Map(0x821DD000, 0x1000);
  m.Map(0x8291D000, 0x1000);
  u8* b = m.base();
  gc::wrf(b, 0x82100000 + 12252, 1.0f);
  gc::wrf(b, 0x821E0000 - 8400, 255.0f);
  m.W32(0x82920000 - 9744, kManager);
  m.W32(kManager + 172, kTable);
  const u32 slot = kTable + ((gc::kOwnerHandle << 4) & 0xFFFF0);
  m.W32(slot, gc::kOwnerHandle);
  m.W32(slot + 4, gc::kOwner);
  for (u32 i = 0; i < 0x400; i += 4) m.W32(kHolderVt + i, kFn + kNop), m.W32(kSwingVt + i, kFn + kNop);
  for (u32 i = 0; i < 0x480; i += 4) m.W32(kCtrlVt + i, kFn + kNop);
  m.W32(kHolderVt + 236, kFn + kSetRate);
  m.W32(kSwingVt + 152, kFn + kStop);
  m.W32(kCtrlVt + 972, kFn + kState612);
  m.W32(kCtrlVt + 1048, kFn + kHold);
  m.W32(kCtrlVt + 920, kFn + kRate);
  m.W32(kCtrlVt + 924, kFn + kStopAt);
  m.W32(kCtrlVt + 404, kFn + kAlpha);
  m.W32(kCtrlVt + 1060, kFn + kHasBit);
  m.W32(gc::kOwner + 44, kBody);
  m.W32(gc::kOwner + 2340, gc::kCtrl);
  m.W32(gc::kCtrl, kCtrlVt);
  gc::wrf(b, gc::kCtrl + 496, 1.0f);
  gc::wrf(b, gc::kCtrl + 500, -1.0f);
  m.W32(gc::kCtrl + 608, 0);   // an X attack
  m.W32(gc::kCtrl + 612, 1);
  m.W32(kSwing, kSwingVt);
  m.W32(kSwing + 216, kSprites);
  m.W32(kSwing + 220, kSprites + 4);
  m.W32(kSprites, kHolder);
  m.W32(kHolder, kHolderVt);
  m.W32(kHolder + 4, kSprite);
  m.W8(kHolder + 74, 1);       // (its animation runs)
  m.W32(kSwing + 392, gc::kOwnerHandle);
  m.W32(kSwing + 396, 1);      // ready
  gc::wrf(b, kSwing + 376, static_cast<float>(w.delay));   // 82450FA8 just before the start
}

// One attack, from the swing's start until it stops. hook: the update goes through behaviour_swing_rate
Result Attack(const Weapon& w, double k, bool hook, double fps, GuestMem& m) {
  Setup(m, w);
  u8* b = m.base();
  g_k = k;
  PPCContext c = NewContext(kStack);
  c.r3.u64 = kSwing;
  c.r4.u64 = 0;
  gen_sub_824702F0(c, b);
  CHECK(m.R32(kSwing + 396) == 2, "%s: the swing did not start", w.name);
  Result r;
  const double dt = 1 / fps;
  double body = 0, time = 0;
  for (int i = 0; i < 1000 && m.R32(kSwing + 396) == 2; ++i) {
    PPCContext u = NewContext(kStack);
    u.r3.u64 = kSwing;
    u.f1.f64 = dt;
    if (hook)
      behaviour_swing_rate(hub::Next{}, &u, b);
    else
      gen_sub_8246FEB0(u, b);
    CHECK(gc::rdf(b, gc::kCtrl + 496) == 1.0f, "%s k %g: ctrl+496 not put back", w.name, k);
    if (m.R32(kSwing + 396) != 2) break;
    time += dt * gc::rdf(b, kSprite + 32);
    const int t = static_cast<int>(time * kTicks);
    if (t >= w.hit_from && t < w.hit_to && ++r.hits == 1) r.first = (i + 1) * dt;
    body += dt * k * kTicks;
    if (body >= w.body) m.W32(gc::kCtrl + 612, 0);   // the attack state ends with the body's motion
  }
  r.stopped = m.R32(kSwing + 396) != 2;
  return r;
}

// One swing on the real art. at(frame): what the mod sets before the frame. Every frame drawn and asked for boxes
struct Shown {
  std::vector<int> drawn, asked, box;
  bool stopped = false;
};
template <class F>
Shown Swing(GuestMem& m, u32 variant, u32 base_anim, bool hook, F at) {
  const Weapon w = {"clip", 0, 0, 21, 1000};
  Setup(m, w);
  Art(m);
  g_art = true;
  u8* b = m.base();
  m.W8(kHolder + 12, 1);                 // shown
  m.W32(kSwing + 364, variant);
  m.W32(kSwing + 388, 0x91);
  b[kSwing + 405] = static_cast<u8>(base_anim);
  gc::wrf(b, kSwing + 384, -1);
  Shown r;
  at(-1);
  PPCContext c = NewContext(kStack);
  c.r3.u64 = kSwing;
  c.r4.u64 = 0;
  if (hook) behaviour_swing_start(hub::Next{&gen_sub_824702F0}, &c, b);
  else gen_sub_824702F0(c, b);
  for (int i = 0; i < 60 && m.R32(kSwing + 396) == 2; ++i) {
    PPCContext d = NewContext(kStack);   // the draw, then the next frame's update and hit box query
    d.r3.u64 = kHolder;
    g_drawn = -1;
    gen_sub_8225CC08(d, b);
    r.drawn.push_back(g_drawn);
    at(i);
    PPCContext u = NewContext(kStack);
    u.r3.u64 = kSwing;
    u.f1.f64 = g_dt;
    if (hook) behaviour_swing_rate(hub::Next{}, &u, b);
    else gen_sub_8246FEB0(u, b);
    if (m.R32(kSwing + 396) != 2) break;
    PPCContext q = NewContext(kStack);
    q.r3.u64 = kHolder;
    g_asked = g_box = -1;
    gen_sub_8225CA18(q, b);
    r.asked.push_back(g_asked);
    r.box.push_back(g_box);
  }
  r.stopped = m.R32(kSwing + 396) != 2;
  g_art = false;
  return r;
}
// Every frame of the list is one of animation a's
bool Only(const std::vector<int>& v, int a, size_t from = 0, size_t to = 1000) {
  for (size_t i = from; i < v.size() && i < to; ++i)
    if (v[i] / 10 != a || v[i] < 0) return false;
  return v.size() > from;
}
void Clips() {
  const auto none = [](int) {};
  const auto clip = [](int32_t c, int32_t row) { bh::g_clip = c, bh::g_clip_row = row; };
  g_k = 1;
  bh::g_wants_wclip = false;
  GuestMem mn;
  const Shown native = Swing(mn, 0, 0, false, none);
  CHECK(Only(native.drawn, 0) && Only(native.box, 0) && native.stopped && native.drawn.back() == 2, "the native swing");
  bh::g_wants_wclip = true;
  {   // no clip set: nothing changes
    GuestMem m;
    const Shown r = Swing(m, 0, 0, true, none);
    CHECK(r.drawn == native.drawn && r.box == native.box && GuestMem::FirstDiff(m, mn, kSwing, 0x4000) == 0, "no clip changes the swing");
  }
  clip(4, 0x91);
  {   // the fault: without the hooks a set clip does nothing
    GuestMem m;
    const Shown r = Swing(m, 0, 0, false, none);
    CHECK(r.drawn == native.drawn, "the fault is not reproduced");
  }
  for (u32 variant : {0u, 1u, 2u, 3u})   // (Alucard's air swings are 2-5, Fuma's crouch 2)
    for (u32 base_anim : {0u, 1u}) {   // from its first frame, picture and hit boxes, for as long as the native one
      GuestMem m;
      const Shown r = Swing(m, variant, base_anim, true, none);
      CHECK(Only(r.drawn, 4) && Only(r.box, 4) && r.stopped, "clip 4 for variant %u, first animation %u", variant, base_anim);
      CHECK(r.drawn.size() == native.drawn.size(), "clip 4 lasts %zu frames, not %zu", r.drawn.size(), native.drawn.size());
    }
  {   // twice as fast with the clip
    GuestMem m;
    g_k = 2;
    const Shown r = Swing(m, 0, 0, true, none);
    g_k = 1;
    CHECK(Only(r.drawn, 4) && Only(r.box, 4) && r.drawn.size() < native.drawn.size() * 6 / 10, "clip 4 at 2x: %zu frames", r.drawn.size());
  }
  clip(4, 0x92);
  {
    GuestMem m;
    CHECK(Swing(m, 0, 0, true, none).drawn == native.drawn, "another weapon's clip");
  }
  {   // and in another pose its own animation
    GuestMem m;
    const Shown r = Swing(m, 3, 1, true, none);
    CHECK(Only(r.drawn, 4) && r.drawn == [&] { clip(-1, -1); GuestMem n; return Swing(n, 3, 1, false, none).drawn; }(), "variant 3 without a clip");
  }
  clip(-1, -1);
  {   // set at frame 8 and off again at 14: the swing goes on at its time
    GuestMem m;
    const Shown r = Swing(m, 0, 0, true, [&](int i) { if (i == 8) clip(4, -1); if (i == 14) clip(-1, -1); });
    CHECK(Only(r.drawn, 0, 0, 9) && Only(r.drawn, 4, 9, 15) && Only(r.drawn, 0, 15), "a clip set and cleared in a swing");
    CHECK(r.drawn.size() == native.drawn.size(), "it lasts %zu frames, not %zu", r.drawn.size(), native.drawn.size());
    for (size_t i = 0; i < r.drawn.size() && i < native.drawn.size(); ++i)
      CHECK(r.drawn[i] % 10 == native.drawn[i], "frame %zu shows part %d, not %d", i, r.drawn[i] % 10, native.drawn[i]);
  }
  clip(60000, -1);
  {   // past the art's animations: nothing is drawn and the swing is over
    GuestMem m;
    const Shown r = Swing(m, 0, 0, true, none);
    CHECK(r.stopped && r.drawn.size() == 1 && r.drawn[0] == -1, "a clip the art does not have: %zu frames", r.drawn.size());
  }
  clip(-1, -1);
  bh::g_wants_wclip = false;
}

// attack_speed and the first frame a motion holds (entity+84, set by 82449C30 and counted down in plain time)
float g_set_hold = -1;   // what the fake 82449C30 sets it to (-1: no new motion)
REX_FUNC(f_body_rate) {
  if (g_set_hold >= 0) gc::wrf(base, gc::kOwner + 84, g_set_hold);
  gc::wrf(base, kBody + 32, gc::rdf(base, gc::kOwner + 84) > 0 ? 0.0f : 1.0f);
  (void)ctx;
}
void Holds() {
  GuestMem m;
  Setup(m, {"hold", 0, 0, 1, 1});
  u8* b = m.base();
  const auto draw = [&](double k, float set) {
    g_k = k, g_set_hold = set;
    PPCContext c = NewContext(kStack);
    c.r3.u64 = gc::kOwner;
    behaviour_body_rate(hub::Next{&f_body_rate}, &c, b);
    return gc::rdf(b, gc::kOwner + 84);
  };
  CHECK(draw(2, 0.7f) == 0.35f && gc::rdf(b, kBody + 32) == 0, "a hold of 0.7 s at 2x: %g", gc::rdf(b, gc::kOwner + 84));
  CHECK(draw(2, -1) == 0.35f, "a hold that runs is cut again: %g", gc::rdf(b, gc::kOwner + 84));
  CHECK(draw(0.5, 0.2f) == 0.4f, "a hold of 0.2 s at half speed: %g", gc::rdf(b, gc::kOwner + 84));
  CHECK(draw(2, 0) == 0 && gc::rdf(b, kBody + 32) == 2, "no hold at 2x: rate %g", gc::rdf(b, kBody + 32));
  CHECK(draw(1, 0.7f) == 0.7f, "a hold at normal speed");
  m.W32(gc::kCtrl + 608, 6);
  CHECK(draw(2, 0.6f) == 0.6f && draw(2, -1) == 0.6f, "a hold while not attacking");
  m.W32(gc::kCtrl + 608, 0);
  CHECK(draw(2, -1) == 0.3f && draw(2, -1) == 0.3f, "he attacks in that hold: %g", gc::rdf(b, gc::kOwner + 84));
  const auto attack = [&](bool on) { m.W32(gc::kCtrl + 608, on ? 0 : 6); };
  attack(false);
  draw(2, 0.6f), draw(2, 0.4f);   // another motion before he attacks
  attack(true);
  CHECK(draw(2, -1) == 0.2f, "the later motion's hold: %g", gc::rdf(b, gc::kOwner + 84));
  attack(false);
  draw(2, 0.6f), draw(2, 0);      // over before he attacks
  attack(true);
  gc::wrf(b, gc::kOwner + 84, 0.5f);
  CHECK(draw(2, -1) == 0.5f, "a hold that is over is still due: %g", gc::rdf(b, gc::kOwner + 84));
  attack(false);
  draw(2, 0.6f);
  for (int i = 0; i < 20; ++i) CHECK(draw(2, -1) == 0.6f, "a hold without an attack");
}

}  // namespace

// ---- the copies' other callees
extern "C" {
REX_FUNC(sub_8225CEC0) {   // play: from the start
  if (g_art) gen_sub_8225CEC0(ctx, base);
  else gc::wrf(base, kSprite + 104, 0);
}
REX_FUNC(sub_823D3038) { gen_sub_823D3038(ctx, base); }
REX_FUNC(sub_823D4098) { gen_sub_823D4098(ctx, base); }
REX_FUNC(sub_823D1F10) { gen_sub_823D1F10(ctx, base); }
REX_FUNC(sub_823D3330) { gen_sub_823D3330(ctx, base); }
REX_FUNC(sub_823D2DF8) { gen_sub_823D2DF8(ctx, base); }
REX_FUNC(sub_823D1660) { gen_sub_823D1660(ctx, base); }
REX_FUNC(sub_823D5008) { (void)base; g_drawn = ctx.r4.s32; }   // draws one part of frame r4
REX_FUNC(sub_823D5A80) {                                       // one part of animation r4, in the frame for the time
  g_asked = static_cast<int>(ctx.r4.u32);
  PPCContext c = ctx;
  gen_sub_823D4098(c, base);
  g_box = c.r3.s32;
}
REX_FUNC(sub_825C01B8) { (void)base; ctx.f1.f64 = g_dt; }
REX_FUNC(sub_824527F0) { (void)ctx; (void)base; }
REX_FUNC(sub_8246C700) { (void)base; ctx.r3.u64 = 10; }
REX_FUNC(sub_824704F8) { (void)base; ctx.r3.u64 = 1; }                   // has the sprite
}

int main() {
  gen_harness::g_resolve = &ResolveFake;
  // Hit frames of the game's own art; the whip: p_wpaa.opd, 21 ticks, hit box from tick 5, out at tick 12 of the
  // attack (runs attack_speed_re_20261222-*), body motion about 21 ticks (over after 10-11 at 2 x)
  const Weapon weapons[] = {
      {"whip", 7 / kTicks, 5, 21, 21}, {"late swing (p_wpa4)", 0, 15, 35, 35}, {"from the first tick (p_wpad)", 0, 0, 15, 15}};
  {
    GuestMem m;
    const Result r = Attack(weapons[0], 2, false, 60, m);
    CHECK(r.hits == 0 && r.stopped, "the fault is not reproduced: %d hit frames", r.hits);
  }
  for (const Weapon& w : weapons)
    for (double fps : {60.0, 120.0}) {
      GuestMem m1;
      const Result one = Attack(w, 1, false, fps, m1);
      CHECK(one.hits > 0 && one.stopped, "%s: no hit at normal speed", w.name);
      for (double k : {0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0}) {
        GuestMem m;
        const Result r = Attack(w, k, true, fps, m);
        CHECK(r.hits > 0 && r.stopped, "%s k %g at %g: %d hit frames", w.name, k, fps, r.hits);
        CHECK(std::fabs(r.first - one.first / k) <= 2 / fps, "%s k %g at %g: first hit at %g s, wanted %g", w.name, k, fps,
              r.first, one.first / k);
        CHECK(std::fabs(r.hits - one.hits / k) <= 3, "%s k %g at %g: %d hit frames, wanted about %g", w.name, k, fps, r.hits,
              one.hits / k);
        if (k == 1) CHECK(GuestMem::FirstDiff(m, m1, kSwing, 0x1000) == 0 && r.hits == one.hits, "%s: speed 1 changes the swing", w.name);
      }
    }
  {   // not attacking (kind 6, not busy), or the rules off: the game's own update, whatever the chain says
    for (int off = 0; off < 2; ++off) {
      GuestMem m;
      Setup(m, weapons[2]);
      u8* b = m.base();
      m.W32(kSwing + 396, 2);
      g_k = 2;
      if (off) bh::g_rules_live[0] = 0; else m.W32(gc::kCtrl + 608, 6);
      PPCContext u = NewContext(kStack);
      u.r3.u64 = kSwing;
      u.f1.f64 = 1 / 60.0;
      behaviour_swing_rate(hub::Next{}, &u, b);
      CHECK(gc::rdf(b, kSprite + 32) == 1.0f, "rate %g without an attack or rules", gc::rdf(b, kSprite + 32));
      bh::g_rules_live[0] = 1;
    }
  }
  Clips();
  Holds();
  std::printf(g_fail ? "weapon swing: %d FAILED\n" : "weapon swing: OK\n", g_fail);
  return g_fail != 0;
}
