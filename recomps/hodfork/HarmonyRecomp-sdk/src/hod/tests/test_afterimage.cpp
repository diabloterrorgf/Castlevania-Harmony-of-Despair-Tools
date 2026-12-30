// openhod: a player's after-image and the game's other copies of his body show the picture the body had (features.h
// behaviour_after_image, B-fork-after-image-ignores-body-override; behaviour_copy_draw, B-fork-body-copies-ignore-body-override). The game's own after-image (gen/after_image.inc: its draw 82234738, the steps'
// draw 82233DE8, a new step 822341C8 / 82234A20) runs on fake guest memory, once a frame beside the body's draw, and every
// sprite draw goes through the engine's hook (behaviour_frame_draw), as in the game. The test sees what is drawn: frame,
// palette row, resource, colour. Without the hook ("plain") the after-image shows the game's own frame: the fault.
#include "gen_harness.h"

#include <algorithm>
#include <atomic>
#include <functional>
#include <iterator>
#include <map>
#include <utility>
#include <vector>

using gen_harness::GuestMem;
using gen_harness::NewContext;

extern "C" {
REX_FUNC(sub_823D2648);
REX_FUNC(sub_823D2DF8);
REX_FUNC(sub_823D4098);
REX_FUNC(sub_825FC4B0);
REX_FUNC(sub_823D46C8);
REX_FUNC(sub_823D4EF8);
REX_FUNC(sub_823D2520);
REX_FUNC(sub_822D2870);
REX_FUNC(sub_8225CEC0);
REX_FUNC(sub_82250AD8);
REX_FUNC(sub_82449F80);
REX_FUNC(sub_8244A350);
REX_FUNC(sub_8245CD58);
REX_FUNC(sub_825C01B8) { (void)ctx, (void)base; }
REX_FUNC(sub_822269F0) { (void)ctx, (void)base; }
REX_FUNC(sub_82226B70) { (void)ctx, (void)base; }
REX_FUNC(sub_82227048) { (void)ctx, (void)base; }
REX_FUNC(sub_82227110) { (void)ctx, (void)base; }
REX_FUNC(sub_82371AF8) { (void)ctx, (void)base; }
}
// The callee-saved registers, kept beside the guest stack (the same r1 in and out)
static std::map<std::pair<u32, int>, std::vector<u64>> g_saved;
static PPCRegister* const* Gprs(PPCContext& c) {
  static thread_local PPCRegister* r[10];
  PPCRegister* const now[] = {&c.r22, &c.r23, &c.r24, &c.r25, &c.r26, &c.r27, &c.r28, &c.r29, &c.r30, &c.r31};
  std::copy(std::begin(now), std::end(now), r);
  return r;
}
static PPCRegister* const* Fprs(PPCContext& c) {
  static thread_local PPCRegister* r[10];
  PPCRegister* const now[] = {&c.f22, &c.f23, &c.f24, &c.f25, &c.f26, &c.f27, &c.f28, &c.f29, &c.f30, &c.f31};
  std::copy(std::begin(now), std::end(now), r);
  return r;
}
static void Save(PPCRegister* const* r, int from, u32 at, int kind) {
  auto& v = g_saved[{at, kind}];
  v.clear();
  for (int i = from - 22; i < 10; ++i) v.push_back(r[i]->u64);
}
static void Restore(PPCRegister* const* r, int from, u32 at, int kind) {
  const auto& v = g_saved.at({at, kind});
  for (int i = from - 22; i < 10; ++i) r[i]->u64 = v[i - (from - 22)];
}
extern "C" {
#define GPRLR(n) \
  REX_FUNC(__savegprlr_##n) { (void)base; Save(Gprs(ctx), n, ctx.r1.u32, 0); } \
  REX_FUNC(__restgprlr_##n) { (void)base; Restore(Gprs(ctx), n, ctx.r1.u32, 0); }
GPRLR(22)
GPRLR(26)
GPRLR(27)
GPRLR(28)
GPRLR(29)
REX_FUNC(__savefpr_26) { (void)base; Save(Fprs(ctx), 26, ctx.r12.u32, 1); }
REX_FUNC(__restfpr_26) { (void)base; Restore(Fprs(ctx), 26, ctx.r12.u32, 1); }
REX_FUNC(__savefpr_22) { (void)base; Save(Fprs(ctx), 22, ctx.r12.u32, 1); }
REX_FUNC(__restfpr_22) { (void)base; Restore(Fprs(ctx), 22, ctx.r12.u32, 1); }
}
#include "gen/after_image.inc"
#include "gen/body_copies.inc"

// ---- what the cut functions of features.h call
namespace hub {
struct Next;
typedef void Fn(const Next&, void*, uint8_t*);
struct Next {
  PPCFunc* f;
  void operator()(void* c, uint8_t* b) const { f(*static_cast<PPCContext*>(c), b); }
};
static uint32_t block(const char*, uint32_t, void*, uint8_t*) { return 1; }
static uint32_t g_local = 0x101;   // 8245CCE8's answer: this PC's player
static bool call(void*, uint8_t*, uint32_t fn, const uint64_t*, int, uint64_t* r3) {
  *r3 = g_local;
  return fn == 0x8245CCE8;
}
}  // namespace hub
namespace gc {
constexpr uint32_t kResourceManager = 0x40000F00;
static uint32_t rd(uint8_t* base, uint32_t a) { return REX_LOAD_U32(a); }
static void wr(uint8_t* base, uint32_t a, uint32_t v) { REX_STORE_U32(a, v); }
static uint32_t number(uint8_t* b, uint32_t p) { return rd(b, p + 4); }
static uint32_t entity_of(uint8_t*, uint32_t h) { return h == 0x101 ? 0x40005000 : h == 0x102 ? 0x40008000 : h == 0x103 ? 0x40003000 : 0; }
static bool is_player(uint8_t*, uint32_t o) { return o == 0x40005000 || o == 0x40008000; }
}  // namespace gc
namespace hubcore {
static bool block_ok(uint8_t*, uint32_t a, uint32_t) { return a != 0; }
static uint8_t rd8(uint8_t* b, uint32_t a) { return b[a]; }
static void wr8(uint8_t* b, uint32_t a, uint8_t v) { b[a] = v; }
static uint16_t rd16(uint8_t* base, uint32_t a) { return REX_LOAD_U16(a); }
static void wr16(uint8_t* base, uint32_t a, uint16_t v) { REX_STORE_U16(a, v); }
}  // namespace hubcore
static uint64_t& reg(void* c, int n) {
  PPCContext& x = *static_cast<PPCContext*>(c);
  switch (n) {
    case 1: return x.r1.u64;
    case 3: return x.r3.u64;
    case 4: return x.r4.u64;
    case 8: return x.r8.u64;
    case 9: return x.r9.u64;
    case 27: return x.r27.u64;
  }
  std::printf("FAIL: register %d\n", n);
  std::abort();
}
struct Rule {   // hod.body_override of one player: a frame map, a row, another resource's palette, hide, a tint
  std::map<int, int> map;
  int row = -1;
  uint32_t pal_of = 0, tint = 0xFFFFFF;
  bool hide = false, on = false;
};
namespace bh {
enum Kind : uint8_t { K_NONE = 0, K_PLAYER = 1 };
static const int kMaxPlayers = 16;
enum { EV_DRAW_BODY };
static std::map<uint32_t, uint64_t> g_handles;   // player object -> handle
static std::map<uint64_t, Rule> g_rules;
static uint64_t obj_find(uint32_t guest, Kind* k) {
  const auto it = g_handles.find(guest);
  *k = it == g_handles.end() ? K_NONE : K_PLAYER;
  return it == g_handles.end() ? 0 : it->second;
}
static bool ev_wants(int) {   // (a rule of any player is on)
  return std::any_of(g_rules.begin(), g_rules.end(), [](const auto& r) { return r.second.on; });
}
static int owner_of_number(int32_t n) { return n; }
static bool ev_body_override(uint64_t h, int32_t* frame, int32_t* pal, bool* hide, uint32_t* pal_of, uint32_t* tint) {
  const Rule& r = g_rules[h];
  if (!r.on) return false;
  const auto it = r.map.find(*frame);
  if (it != r.map.end()) {
    *frame = it->second;
    if (r.pal_of) *pal_of = r.pal_of, *pal = 0;
  }
  if (r.row >= 0) *pal = r.row;
  *hide = r.hide, *tint = r.tint;
  return true;
}
static bool ev_draw_body(uint32_t guest, int32_t* frame, int32_t* pal, bool* hide, uint32_t* pal_of, uint32_t* tint) {
  Kind k;
  const uint64_t h = obj_find(guest, &k);
  return h && ev_body_override(h, frame, pal, hide, pal_of, tint);
}
struct BodyPalPick { int32_t frame, row; bool use_copy; };
#include "test_afterimage_bh.inc"
#include "test_afterimage_bh2.inc"
}  // namespace bh
#include "../behaviour/proxy/hodproxy/behaviour/bh_afterimage.h"
struct BehaviourBody {
  std::atomic<DWORD> tid;
  uint32_t sprite, player;
  bool trail;
};
static BehaviourBody g_bh_body_scope[16];
struct BehaviourArtPass {
  void* c;
  uint8_t* b;
  uint32_t sprite;
  int a;
  uint32_t* res;
  int n;
  struct {} x, y;
};
static SRWLOCK g_bh_art_lk = SRWLOCK_INIT;
static const DWORD g_bh_art_wait = 0;
static const uint32_t kBhPalBlock = 0;
static std::vector<uint32_t> g_bh_art_res(1);
namespace srwwait {
static bool srw_for(SRWLOCK* l, bool, DWORD, const char*) { return AcquireSRWLockExclusive(l), true; }
}  // namespace srwwait
constexpr u32 kOtherPalette = 0xABCD1234, kCopy = 0x4000E000;
static bool g_loaded = true;   // the palette_of resource is there
static int g_refused = 0, g_unloaded = 0;
static uint32_t behaviour_pal_of(BehaviourArtPass&, uint32_t, uint32_t h) { return g_loaded && h == kOtherPalette ? 1 : 0; }
static uint32_t behaviour_pal_res(void*, uint8_t*, uint32_t, uint32_t, uint32_t, uint32_t) { return kCopy; }
static void behaviour_body_refused(const char*, int32_t, uint32_t) { ++g_refused; }
static void behaviour_body_unloaded(int32_t) { ++g_unloaded; }
static bool behaviour_fill_of(uint32_t, uint32_t*) { return false; }
static void behaviour_fill_draw(const hub::Next& next, void* c, uint8_t* b, uint32_t, uint32_t) { next(c, b); }
enum BehaviourCopyKind { kCopyFlash, kCopyMirror, kCopyGlow, kCopyMoment, kCopyPainting, kCopyMist };
struct BehaviourCopy {
  BehaviourCopy* next;
  DWORD tid;
  BehaviourCopyKind kind;
  uint32_t player, stem;
  uint64_t h;
  bool seen = false;
  bh::BodyShown first = {};
};
static SRWLOCK g_bh_copy_lk = SRWLOCK_INIT;
static BehaviourCopy* g_bh_copy_first;
static std::atomic<int> g_bh_copy_n{0};
#include "test_afterimage_cut.inc"
template <BehaviourCopyKind K>
#include "test_afterimage_copy.inc"

namespace {

constexpr u32 kSprite = 0x40001000, kRes = 0x40002000, kTrail = 0x40003000, kVt = 0x40004000, kPlayer = 0x40005000,
              kSprite2 = 0x40006000, kTrail2 = 0x40007000, kPlayer2 = 0x40008000, kKey = 0x40009000, kHeap = 0x41000000,
              kStack = 0x4FFF0000, kFn = 0x50000000;
constexpr int kFrames = 100, kStand = 7, kWalk = 8, kLie = 42, kEmpty = 90;

struct Drawn {
  u32 sprite, res, color;
  int frame, row;
  bool operator==(const Drawn&) const = default;
};
std::vector<Drawn> g_drawn;
u32 g_heap = kHeap;
int g_frame = kStand;   // what the body's motion shows now
int g_clip = kStand;    // and at the draw before, which the after-image's component copied (823D2DF8)
bool g_hook = true;
std::function<void()> g_halfway;   // what another worker does between the start of a copy's draw and its first sprite draw
void Halfway() {
  if (const auto f = std::exchange(g_halfway, nullptr)) f();
}

constexpr u32 kPacket = 0x42000000, kObj = 0x4000A000, kList = 0x4000B000, kCopySprite = 0x4000C000, kCtrl = 0x4000D000,
              kStem = 0x5CA1AB1E;
extern "C" REX_FUNC(f_draw) {   // 823D2648 itself (its packet: r3, and where r9 points)
  if (ctx.r9.u32) REX_STORE_U32(ctx.r9.u32, kPacket);
  const u32 s = ctx.r3.u32;
  g_drawn.push_back({s, REX_LOAD_U32(s + 12), ctx.r8.u32, static_cast<int>(ctx.r4.u32), REX_LOAD_U8(s + 0x55)});
  ctx.r3.u64 = kPacket;
}
extern "C" REX_FUNC(f_sheet) {   // 823D46C8 itself: the cells' packet, in the ninth argument's colour (the mist takes their alpha down)
  REX_STORE_U32(ctx.r9.u32, kPacket);
  const u32 color = REX_LOAD_U32(ctx.r1.u32 + 84);
  for (u32 i = 0; i < 1024; ++i) REX_STORE_U32(kPacket + 40 * i + 28, color);
  ctx.r8.u64 = color;
  f_draw(ctx, base);
}
extern "C" REX_FUNC(f_zero) { (void)base; ctx.r3.u64 = 0; }
// The draws of the copies whose own code is not run here, as far as the body goes: the same sprite, frame and calls
extern "C" REX_FUNC(f_mirror) {   // 823AEBF8 (823AF284 to 823AF4A8)
  const u32 o = ctx.r3.u32;
  if (static_cast<i32>(REX_LOAD_U32(o + 408)) < 0) return;
  ctx.r4.u64 = REX_LOAD_U32(o + 412) & 0xFFFF, ctx.r3.u64 = kCopySprite, ctx.r8.u64 = 0xFFFFFF80, ctx.r9.u64 = 0;
  sub_823D2648(ctx, base);
  EXPECT(ctx.r3.u32 != 0, "the mirror got no packet: the game would crash");
}
extern "C" REX_FUNC(f_painting) {   // 823AC9F8 (823AD2F4)
  const u32 o = ctx.r3.u32;
  ctx.r4.u64 = REX_LOAD_U16(o + 252), ctx.r3.u64 = REX_LOAD_U32(o + 248), ctx.r8.u64 = 0xFFFFFFFF, ctx.r9.u64 = 0;
  sub_823D2648(ctx, base);
}
extern "C" REX_FUNC(f_moment) {   // 82536130: the parts of the list by their vt+20 8225C920, the third the body as a sheet of one cell
  const u32 out = ctx.r1.u32 - 0x100, frame = std::exchange(g_frame, kStand);
  REX_STORE_U32(out, 0);
  REX_STORE_U32(ctx.r1.u32 + 92, 0xA4A4FF80);
  ctx.r3.u64 = kCopySprite, ctx.r9.u64 = out;
  sub_823D4EF8(ctx, base);
  g_frame = frame;
  if (const u32 packet = REX_LOAD_U32(out)) REX_STORE_U32(packet, 1);   // (it moves the corners)
}
extern "C" REX_FUNC(f_alive) { (void)base; ctx.r3.u64 = 1; }
PPCFunc* ResolveFake(u32 g) { return g == kFn ? &f_alive : g == kFn + 4 ? &f_zero : nullptr; }

struct Body {
  u32 player, sprite, trail;
  int number;
};
const Body kSoma{kPlayer, kSprite, kTrail, 0}, kOther{kPlayer2, kSprite2, kTrail2, 1};

struct World {
  GuestMem m;
  float t = 1;
  World() {
    for (u32 a : {0x40000000u, kSprite, kRes, kTrail, kVt, kPlayer, kSprite2, kTrail2, kPlayer2, kKey, kCopy, 0x82102000u, 0x82103000u,
                  0x828F5000u, kObj, kList, kCopySprite, kCtrl, 0x821DF000u, 0x821E0000u, 0x821C4000u})
      m.Map(a, 0x1000);
    m.Map(kPacket, 0x10000);
    m.Map(kHeap, 0x100000);
    m.Map(kStack - 0x4000, 0x8000);
    F(0x82102FDC, 1), F(0x82102FDC + 232, 0), F(0x82102FDC + 1968, kEps), F(0x82102FDC + 2140, kSame);
    m.W32(gc::kResourceManager, 1);
    m.W32(kVt + 4, kFn);
    m.W32(kRes + 0x38, kRes + 0x100);   // the body's frames: count, entries (kEmpty has no part)
    m.W8(kRes + 0x101, kFrames);
    m.W32(kRes + 0x44, kRes + 0x200);
    for (u32 f = 0; f < kFrames; ++f) m.W32(kRes + 0x200 + 4 * f, kRes + (f == kEmpty ? 0x500 : 0x400));
    m.W8(kRes + 0x400 + 42, 1);
    for (const Body& p : {kSoma, kOther}) {
      m.W32(p.player + 4, p.number);
      m.W32(p.player + 0x2C, p.sprite);
      m.W32(p.sprite + 8, kStem), m.W32(p.sprite + 12, kRes);
      m.W8(p.sprite + 0x55, 1);   // the costume's row
      Trail(p);
    }
    g_saved.clear(), g_drawn.clear(), bh::g_rules.clear();
    g_heap = kHeap, g_frame = g_clip = kStand, g_hook = true, g_loaded = true, g_refused = g_unloaded = 0;
    bh::g_handles = {{kPlayer, 0x100}, {kPlayer2, 0x101}};
    for (auto& p : bh::g_body_shown) p = {};
    bh::g_body_pinned.clear(), hub::g_local = 0x101;
    gen_harness::g_resolve = &ResolveFake;
  }
  static constexpr float kEps = 1e-5f, kSame = 0.5f, kLife = 0.5f;
  void F(u32 a, float f) {
    u32 v;
    std::memcpy(&v, &f, 4);
    m.W32(a, v);
  }
  // The trail object as 82464C90 leaves it: a step lives kLife, no two are drawn closer than 0.03 s
  void Trail(const Body& p) {
    const u32 o = p.trail, end = o + 0x800;
    m.W32(o + 60, kVt);
    F(o + 8, 1), F(o + 40, 0);
    F(o + 60 + 8, kLife), F(o + 60 + 12, 1), F(o + 60 + 16, 0.03f);
    m.W32(o + 80, 0x0000FF00);
    m.W8(o + 84, 1), m.W8(o + 86, 1);
    m.W32(o + 92, end), m.W32(end, end), m.W32(end + 4, end);
    m.W32(o + 100, p.sprite);
    m.W32(o + 104, 0xFFFFFF80);
    F(o + 116, 0);
    m.W32(o + 120, 0x00010000);   // the row the component copied from the player
  }
  float RF(u32 a) const {
    const u32 v = m.R32(a);
    float f;
    std::memcpy(&f, &v, 4);
    return f;
  }
  // One frame, 0.05 s after the last: steps past their life go, the after-image's draw, the body's draw
  std::vector<Drawn> steps, body;
  void Frame(const Body& p = kSoma, float dt = 0.05f) {
    t += dt;
    const u32 end = p.trail + 0x800;
    for (u32 old = m.R32(end); old != end && RF(m.R32(old + 8)) < t - kLife; old = m.R32(end)) {
      m.W32(end, m.R32(old)), m.W32(m.R32(old) + 4, end);
    }
    F(p.trail + 4, t), F(p.trail + 64, t);
    F(p.trail + 16, t * 100), F(p.trail + 20, 50);
    g_drawn.clear();
    PPCContext c = NewContext(kStack);
    c.r3.u64 = p.trail;
    if (g_hook) behaviour_after_image({&gen_sub_82234738}, &c, m.base());
    else gen_sub_82234738(c, m.base());
    steps = std::exchange(g_drawn, {});
    DrawBody(p);
    body = std::exchange(g_drawn, {});
    g_clip = g_frame;
  }
  void DrawBody(const Body& p = kSoma) {
    BehaviourBody& s = g_bh_body_scope[0];   // (behaviour_owner_draw's scope: only while a rule is on)
    s.tid = GetCurrentThreadId(), s.sprite = bh::ev_wants(bh::EV_DRAW_BODY) ? p.sprite : 0, s.player = p.player, s.trail = false;
    PPCContext c = NewContext(kStack);
    c.r3.u64 = p.sprite, c.r4.u64 = g_frame, c.r8.u64 = 0xFFFFFFFF;
    sub_823D2648(c, m.base());
    s.sprite = 0, s.tid = 0;
  }
  void Frames(int n, const Body& p = kSoma) {
    for (int i = 0; i < n; ++i) Frame(p);
  }
};

// Every step drawn has this frame, row and resource
void All(const std::vector<Drawn>& d, int frame, int row, u32 res, const char* what) {
  EXPECT(d.size() >= 5, "%s: only %zu steps drawn", what, d.size());
  for (const Drawn& x : d)
    EXPECT(x.frame == frame && x.row == row && x.res == res, "%s: a step shows frame %d row %d of %08X, want %d, %d, %08X", what,
           x.frame, x.row, x.res, frame, row, res);
}
Rule& On(u64 h, Rule r) {
  r.on = true;
  return bh::g_rules[h] = r;
}

}  // namespace

extern "C" {
REX_FUNC(sub_823D2648) { Halfway(), behaviour_frame_draw({&f_draw}, &ctx, base); }
REX_FUNC(sub_823D46C8) { Halfway(), behaviour_sheet_draw({&f_sheet}, &ctx, base); }
REX_FUNC(sub_823D4EF8) {   // the sprite's clip as a sheet: the frame of now, the colour (at +92 of its caller's frame) handed on
  const u32 color = REX_LOAD_U32(ctx.r1.u32 + 92), sp = ctx.r1.u32;
  ctx.r1.u64 = sp - 192;
  REX_STORE_U32(ctx.r1.u32 + 84, color);
  ctx.r4.u64 = g_frame;
  sub_823D46C8(ctx, base);
  ctx.r1.u64 = sp;
}
REX_FUNC(sub_823D2520) { (void)base; ctx.r3.u64 = 0; }   // (loaded)
REX_FUNC(sub_822D2870) { (void)ctx, (void)base; }
REX_FUNC(sub_8225CEC0) { (void)ctx, (void)base; }
REX_FUNC(sub_82250AD8) { (void)ctx, (void)base; }
REX_FUNC(sub_82449F80) { (void)base; ctx.r3.u64 = 0; }
REX_FUNC(sub_8244A350) { (void)base; ctx.f1.f64 = 0; }
REX_FUNC(sub_8245CD58) { ctx.r3.u64 = gc::entity_of(base, ctx.r3.u32); }
REX_FUNC(sub_823D2DF8) {
  REX_STORE_U16(kKey, static_cast<u16>(g_clip));
  ctx.r3.u64 = kKey;
}
REX_FUNC(sub_823D4098) { (void)base; ctx.r3.u64 = g_clip; }
REX_FUNC(sub_825FC4B0) {   // (what the block held before stays in it: the game doesn't clear it)
  std::memset(base + g_heap, 0xCD, ctx.r4.u32);
  ctx.r3.u64 = std::exchange(g_heap, g_heap + 64);
}
}

// ---- the copies
struct Copy {
  const char* name;
  BehaviourCopyKind kind;
  PPCFunc* game;       // its draw
  hub::Fn* hook;       // behaviour_copy_draw
  bool tinted;         // false: a silhouette in a colour of its own
};
const Copy kCopies[] = {
    {"the flash", kCopyFlash, &gen_sub_8222D398, &behaviour_copy_draw<kCopyFlash>, false},
    {"the mirror", kCopyMirror, &f_mirror, &behaviour_copy_draw<kCopyMirror>, true},
    {"the glow", kCopyGlow, &gen_sub_8251DC10, &behaviour_copy_draw<kCopyGlow>, false},
    {"the kept moment", kCopyMoment, &f_moment, &behaviour_copy_draw<kCopyMoment>, true},
    {"the painting", kCopyPainting, &f_painting, &behaviour_copy_draw<kCopyPainting>, true},
    {"the mist", kCopyMist, &gen_sub_82468C80, &behaviour_copy_draw<kCopyMist>, true},
};
// The copy's object, of the player with this handle, as its own update leaves it
void Object(World& w, const Copy& c, u32 handle = 0x101) {
  GuestMem& m = w.m;
  const Body& p = handle == 0x101 ? kSoma : kOther;
  std::memset(m.At(kObj), 0, 0x1000), std::memset(m.At(kList), 0, 0x1000), std::memset(m.At(kCopySprite), 0, 0x1000);
  m.W32(kCopySprite + 8, kStem), m.W32(kCopySprite + 12, kRes), m.W8(kCopySprite + 0x55, 1);
  hub::g_local = handle;
  switch (c.kind) {
    case kCopyFlash: m.W32(kObj + 108, kCopySprite), m.W32(kObj + 112, handle), m.W32(kObj + 148, kStand); break;
    case kCopyMirror: m.W32(kObj + 408, 0), m.W32(kObj + 412, kStand); break;
    case kCopyGlow:
      m.W8(kObj + 388, 1), m.W32(kObj + 392, 2), m.W32(kObj + 396, kCopySprite), m.W32(kObj + 400, kStand);
      m.W32(kObj + 164, handle), m.W32(kObj + 416, kList), m.W32(kList, kList + 0x100), m.W32(kList + 0x100, kList);
      break;
    case kCopyMoment: {
      m.W32(kObj + 164, handle), m.W32(kObj + 436, 2), m.W32(kObj + 216, kList);
      for (u32 i = 0; i < 3; ++i) m.W32(kList + 4 * i, kList + 0x100 * (i + 1)), m.W32(kList + 0x100 * (i + 1), kVt);
      for (u32 i = 0; i < 3; ++i) m.W32(kList + 0x100 * (i + 1) + 4, i == 2 ? kCopySprite : kList + 0x800);
      for (u32 e : {32, 108, 112, 236}) m.W32(kVt + e, kFn);
      PPCContext x = NewContext(kStack);
      m.W32(kList + 0x700 + 4, 277);   // the message
      x.r3.u64 = kObj, x.r4.u64 = kList + 0x700;
      behaviour_copy_moment({&gen_sub_82535F20}, &x, m.base());
      EXPECT(m.R32(kObj + 436) == 3, "the moment was not kept");
      break;
    }
    case kCopyPainting: m.W32(kObj + 256, handle), m.W32(kObj + 248, p.sprite), m.W32(kObj + 252, kStand << 16); break;
    case kCopyMist:
      m.W32(kObj, kVt), m.W32(kVt + 28, kFn), m.W32(kObj + 4, p.player), m.W32(kObj + 8, p.sprite);
      m.W32(kObj + 56, kPacket + 0xC000), m.W32(kObj + 60, kPacket + 0xC000);   // (17 x 17 points, all in place)
      m.W32(kObj + 80, kList), w.F(kList, 0.5f);
      m.W32(p.player + 2340, kCtrl), m.W32(kCtrl, kCtrl + 0x100), m.W32(kCtrl + 0x100 + 952, kFn + 4);
      w.F(0x82103BC8 - 1084, 1e-5f), w.F(0x82103BC8 - 2820, -1), w.F(0x82103BC8 - 3052, 0), w.F(0x82103BC8 + 368, 0.2f);
      break;
  }
}
std::vector<Drawn> Draw(World& w, const Copy& c, bool hook = true) {
  g_drawn.clear();
  std::memset(w.m.At(kPacket), 0, 0xA000), w.m.W32(kPacket + 40 * 1024 + 28, 0xCDCDCDCD);
  PPCContext x = NewContext(kStack);
  x.r3.u64 = kObj;
  if (hook) c.hook({c.game}, &x, w.m.base());
  else c.game(x, w.m.base());
  EXPECT(g_bh_copy_n == 0 && !g_bh_copy_first, "%s: a scope stays open", c.name);
  return std::exchange(g_drawn, {});
}
void Is(const std::vector<Drawn>& d, int frame, int row, u32 res, const char* copy, const char* what) {
  EXPECT(!d.empty(), "%s, %s: nothing is drawn", copy, what);
  for (const Drawn& x : d)
    EXPECT(x.frame == frame && x.row == row && x.res == res, "%s, %s: frame %d row %d of %08X, want %d, %d, %08X", copy, what, x.frame,
           x.row, x.res, frame, row, res);
}
void Copies() {
  for (const Copy& c : kCopies) {
    {   // the fault: the game's own frame while the body lies
      World w;
      On(0x100, {{{kStand, kLie}}});
      w.Frames(3);
      Object(w, c);
      Is(Draw(w, c, false), kStand, 1, kRes, c.name, "plain");
      Is(Draw(w, c), kLie, 1, kRes, c.name, "a frame map");
      On(0x100, {{{kStand, kLie}}, 3, kOtherPalette});
      w.Frames(3);
      Object(w, c);
      Is(Draw(w, c), kLie, 3, kCopy, c.name, "palette_of");
      EXPECT(w.m.R32(kCopySprite + 12) == kRes && w.m.R8(kCopySprite + 0x55) == 1 && w.m.R32(kSprite + 12) == kRes &&
                 w.m.R8(kSprite + 0x55) == 1, "%s: a sprite isn't as it was", c.name);
      On(0x100, {.row = 9});
      w.Frames(3);
      Object(w, c);
      Is(Draw(w, c), kStand, 9, kRes, c.name, "a row");
      bh::g_rules.clear();   // (nothing of it stays)
      w.Frames(1);
      Object(w, c);
      Is(Draw(w, c), kStand, 1, kRes, c.name, "the rule gone");
    }
    {   // a tint: the body's, but not on a silhouette
      World w;
      w.Frames(3);
      Object(w, c);
      const auto was = Draw(w, c);
      const u32 cell = w.m.R32(kPacket + 40 * 777 + 28);
      On(0x100, {.tint = 0xFF0080});
      w.Frames(3);
      Object(w, c);
      const auto got = Draw(w, c);
      EXPECT(!was.empty() && was.size() == got.size(), "%s, a tint: %zu draws, %zu without", c.name, got.size(), was.size());
      if (c.kind == kCopyMist) {
        for (u32 i : {0u, 777u, 1023u}) {
          const u32 v = w.m.R32(kPacket + 40 * i + 28);
          EXPECT(v == bh::body_tint_apply(cell, 0xFF0080) && (cell >> 8) == 0xFFFFFF,
                 "the mist's cell %u: %08X, %08X without a tint", i, v, cell);
        }
        EXPECT(w.m.R32(kPacket + 40 * 1024 + 28) == 0xCDCDCDCD, "the mist: written past its cells");
      }
      {
        for (size_t i = 0; i < std::min(was.size(), got.size()); ++i)
          EXPECT(got[i].color == (c.tinted ? bh::body_tint_apply(was[i].color, 0xFF0080) : was[i].color), "%s, a tint: %08X from %08X",
                 c.name, got[i].color, was[i].color);
      }
    }
    {   // hidden: not drawn, and the game's code takes it (no packet)
      World w;
      On(0x100, {.hide = true});
      w.Frames(3);
      Object(w, c);
      EXPECT(Draw(w, c).empty(), "%s: drawn while the body is hidden", c.name);
      if (c.kind == kCopyMirror) EXPECT(w.m.R32(kObj + 408) == 0, "the mirror's +408 stays changed");
    }
    {   // hidden by the body's draw on another worker after the copy's draw began (B-fork-mirror-crash-hidden-body): where the
        // game's code uses the packet without asking, the copy keeps its picture this once; the next time it is gone
      World w;
      On(0x100, {{{kStand, kLie}}});
      w.Frames(3);
      Object(w, c);
      g_halfway = [&] { On(0x100, {.hide = true}), w.DrawBody(); };
      const auto d = Draw(w, c);
      EXPECT(!std::exchange(g_halfway, nullptr), "%s: no sprite draw in it", c.name);
      if (c.kind == kCopyFlash || c.kind == kCopyPainting) EXPECT(d.empty(), "%s: drawn though he was hidden before", c.name);
      else Is(d, c.kind == kCopyMist ? kStand : kLie, 1, kRes, c.name, "hidden halfway");
      Object(w, c);
      EXPECT(Draw(w, c).empty(), "%s: drawn again after he was hidden", c.name);
    }
    {   // the other player's rule, the same character file; an object of no player; another file (the skeleton's form)
      World w;
      On(0x101, {{{kStand, kLie}}});
      w.Frames(3), w.Frames(3, kOther);
      Object(w, c);
      Is(Draw(w, c), kStand, 1, kRes, c.name, "the player without a rule");
      Object(w, c, 0x102);
      Is(Draw(w, c), kLie, 1, kRes, c.name, "the other player");
      w.m.W32(kCopySprite + 8, 1);
      w.m.W32(kSprite2 + 8, c.kind == kCopyPainting || c.kind == kCopyMist ? kStem : 2);
      if (c.kind != kCopyPainting && c.kind != kCopyMist) Is(Draw(w, c), kStand, 1, kRes, c.name, "another file");
      if (c.kind == kCopyFlash) {
        w.m.W32(kCopySprite + 8, kStem), w.m.W32(kObj + 112, 0x103);
        Is(Draw(w, c), kStand, 1, kRes, c.name, "an enemy's");
      }
    }
  }
  for (const Copy& c : kCopies) {   // a mod that changes no colours leaves the copy's own row (the flash's is 0, the body's 1)
    if (c.kind == kCopyPainting || c.kind == kCopyMist) continue;   // (the body's own sprite)
    World w;
    On(0x100, {{{kStand, kLie}}});
    w.Frames(3);
    Object(w, c);
    w.m.W8(kCopySprite + 0x55, 0);
    Is(Draw(w, c), kLie, 0, kRes, c.name, "a row of its own");
  }
  {   // the kept moment stays what it was, whatever the mods say later
    const Copy& c = kCopies[3];
    World w;
    On(0x100, {{{kStand, kLie}}});
    w.Frames(3);
    Object(w, c);
    bh::g_rules.clear();
    w.Frames(6);
    Is(Draw(w, c), kLie, 1, kRes, c.name, "after the rule");
    Object(w, c);
    On(0x100, {{{kStand, kLie}}});
    w.Frames(6);
    Is(Draw(w, c), kStand, 1, kRes, c.name, "from before the rule");
  }
}

int main() {
  Copies();
  {   // the fault: the game's own after-image stands while the body lies
    World w;
    g_hook = false;
    On(0x100, {{{kStand, kLie}}});
    w.Frames(12);
    EXPECT(w.body.size() == 1 && w.body[0].frame == kLie, "the body doesn't lie");
    All(w.steps, kStand, 1, kRes, "plain");
  }
  {   // no rule: every draw as the game's own, colours too
    World a;
    g_hook = false;
    a.Frames(12);
    World c;
    c.Frames(12);
    EXPECT(a.steps.size() >= 5 && c.steps == a.steps, "without a rule the after-image changed");
  }
  std::vector<Drawn> plain;
  {
    World w;
    w.Frames(12);
    plain = w.steps;
    On(0x100, {{{kStand, kLie}}});   // from here on he lies: the older steps stand, as his body did
    w.Frames(5);
    int lie = 0, stand = 0;
    bool order = true;
    for (const Drawn& x : w.steps) {   // (newest first)
      if (x.frame == kLie) ++lie, order &= stand == 0;
      else if (x.frame == kStand) ++stand;
    }
    EXPECT(lie >= 2 && stand >= 5 && order && size_t(lie + stand) == w.steps.size(), "lying down: %d lie, %d stand", lie, stand);
    w.Frames(25);
    All(w.steps, kLie, 1, kRes, "a frame map");
    bh::g_rules.clear();   // up again
    w.Frames(4);
    EXPECT(w.steps.front().frame == kStand && w.steps.back().frame == kLie, "getting up: newest %d, oldest %d",
           w.steps.front().frame, w.steps.back().frame);
  }
  {   // a map with only the frame of the moment (the step names the draw before)
    World w;
    for (int i = 0; i < 40; ++i) {
      g_frame = i % 2 ? kStand : kWalk;
      On(0x100, {{{g_frame, kLie}}});
      w.Frame();
    }
    All(w.steps, kLie, 1, kRes, "a map per frame");
  }
  {   // a row: the after-image has it, the body keeps the game's own underneath
    World w;
    On(0x100, {.row = 9});
    w.Frames(30);
    All(w.steps, kStand, 9, kRes, "a row");
    EXPECT(w.body[0].row == 9 && w.m.R8(kSprite + 0x55) == 1, "the sprite's own row is now %d", w.m.R8(kSprite + 0x55));
    bh::g_rules.clear();
    w.Frame();
    EXPECT(w.body[0].row == 1, "the row stayed on the body: %d", w.body[0].row);
  }
  {   // a tint, as on the body: per channel, the alpha kept
    World w;
    On(0x100, {.tint = 0xFF0080});
    w.Frames(30);
    EXPECT(w.steps.size() == plain.size(), "a tint: %zu steps, %zu without", w.steps.size(), plain.size());
    for (size_t i = 0; i < std::min(w.steps.size(), plain.size()); ++i) {
      const u32 got = w.steps[i].color, was = plain[i].color;
      EXPECT((got >> 24) == (was >> 24) && ((got >> 16) & 0xFF) == 0 && (got & 0xFF) == (was & 0xFF) &&
                 std::abs(int((got >> 8) & 0xFF) - int(((was >> 8) & 0xFF) * 128 / 255)) <= 1,
             "a tint: %08X from %08X", got, was);
    }
  }
  {   // hidden: no step is drawn for that time
    World w;
    On(0x100, {.hide = true});
    w.Frames(30);
    EXPECT(w.body.empty() && w.steps.empty(), "hidden, but %zu steps are drawn", w.steps.size());
    bh::g_rules.clear();
    w.Frames(4);
    EXPECT(!w.steps.empty() && w.steps.size() <= 4, "seen again: %zu steps", w.steps.size());
  }
  {   // another resource's palette; until it is loaded the frame in the body's own colours, as the body
    World w;
    On(0x100, {{{kStand, kLie}}, 3, kOtherPalette});
    w.Frames(30);
    All(w.steps, kLie, 3, kCopy, "palette_of");
    EXPECT(w.m.R32(kSprite + 12) == kRes && w.m.R8(kSprite + 0x55) == 1, "palette_of: the sprite isn't as it was");
    g_loaded = false;
    w.Frame();
    All(w.steps, kLie, 1, kRes, "palette_of, not loaded");
    EXPECT(g_unloaded > 0 && w.body[0].res == kRes, "palette_of, not loaded: the body");
  }
  {   // values the body can't show: the game's own, as on the body
    World w;
    On(0x100, {{{kStand, kFrames + 5}}});
    w.Frames(30);
    All(w.steps, kStand, 1, kRes, "a frame past the body's");
    On(0x100, {{{kStand, kEmpty}}, 300});
    w.Frames(30);
    All(w.steps, kStand, 1, kRes, "an empty frame, a row past 255");
    EXPECT(g_refused > 0, "nothing was refused");
  }
  std::vector<Drawn> never;
  {
    World w;
    w.Frames(24);
    never = w.steps;
  }
  for (int kind = 0; kind < 4; ++kind) {   // the last rule goes: nothing of it stays for the same frame
    World w;
    On(0x100, kind == 0 ? Rule{{{kStand, kLie}}} : kind == 1 ? Rule{.row = 9} : kind == 2 ? Rule{.hide = true}
                                                             : Rule{{{kStand, kLie}}, 3, kOtherPalette, 0xFF0080});
    w.Frames(12);
    bh::g_rules.clear();
    w.Frames(12);
    EXPECT(w.steps == never, "rule %d is gone, but the after-image still shows it", kind);
  }
  {   // two players: each his own (online: the other PC has the same rule on its copy of the player)
    World w;
    On(0x101, {{{kStand, kLie}}, 5});
    for (int i = 0; i < 30; ++i) {
      w.Frame(kSoma);
      if (i == 29) All(w.steps, kStand, 1, kRes, "the player without a rule");
      w.Frame(kOther, 0);   // (the same moment)
    }
    All(w.steps, kLie, 5, kRes, "the other player");
  }
  {   // a trail of another sprite (an enemy's) is left alone, whatever its blocks held
    World w;
    On(0x100, {{{kStand, kLie}}, 9});
    w.Frames(5);
    w.m.W32(kTrail2 + 100, kSprite2);
    bh::g_handles.erase(kPlayer2);
    w.Frames(30, kOther);
    All(w.steps, kStand, 1, kRes, "no player's sprite");
  }
  std::printf("after-image and copies: %d failed\n", g_fail);
  return g_fail ? 1 : 0;
}
