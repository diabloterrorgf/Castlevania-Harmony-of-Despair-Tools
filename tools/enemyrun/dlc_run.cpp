// hodenemy_dlc.exe FILE: the proof for copies of DLC enemies on the official module (T-em-script-enemies step 10). Each DLC enemy's
// old engine (hodai_engine.cpp, as it was built into a copy's own module: one object file for each of the 40) and the new one
// (hodai_dlc.h) run side by side in the same made-up game, the old on the bytecode, the new on the Lua made from it. Built and started
// by hodlib/dlcproof.py.
//
// Real: the module's image and the game's, so the words both engines check before a call are the game's. Made up: the object's
// memory, what the game's functions and the module's own answer, what the enemy's own code does to it, hits, death, revival, another
// enemy in its place, partners. HOD_DLC_MOVED=<hex>: the new engine's module lies that far from its own base (images "NAME+moved"), as when
// another module is there; everything has to be the same but its own addresses. After every frame the same calls with the same arguments, and the same memory everywhere but on the stack.
//
// FILE: the rows of `hodenemy_run.exe compare`, and in each case "dlc BASE MODE AREA GRAVITY TAG SOUNDS BOSS OLD, two boxes, BANK AT" (AREA: the 64 KB
// the old module had beside its image), and before all "image NAME ADDRESS PATH" for each image. "tape PATH" and "replay ..": tape.h.
#define main runner_main
#include "runner.cpp"
#undef main
#include "dlc_guest.h"
#include "../enemyai/hodai_dlc.h"

#if HOD_OLD_AI
#define HOD_DLC_OLD(n) extern "C" void dlc_old_##n(PPCContext& __restrict ctx, uint8_t* base);
#include "dlc_old.inc"
#undef HOD_DLC_OLD
using OldThink = void (*)(PPCContext& __restrict, uint8_t*);
static const std::pair<const char*, OldThink> kOld[] = {
#define HOD_DLC_OLD(n) {#n, &dlc_old_##n},
#include "dlc_old.inc"
#undef HOD_DLC_OLD
};
#endif

namespace dlc {

using hodlc::Base;
constexpr uint32_t kObj = 0x40000000, kObjBytes = 17904, kStand = 0x40010000, kStandBytes = 0x10000, kParts = 0x40020000, kParts2 = 0x40021000,
                   kBoxes = 0x40022000, kHeap = 0x40100000, kHeapBytes = 0x40000, kMgr = 0x40040000, kTable = 0x40041000, kStage = 0x40060000,
                   kHdr = 0x40061000, kCells = 0x40062000, kLayer = 0x40068000, kSndMgr = 0x40070000, kSb = 0x40071000, kWb = 0x40075000, kStack = 0x30000000, kStackTop = 0x3000E000,
                   kPal = 0x40080000;   // (partners: an object and a stand-in each, 0x20000 apart)
constexpr int kWide = 120, kHigh = 40, kPartN = 5, kPart2N = 6;
constexpr uint32_t kSlots[2] = {0x86000000, 0x86100000};
constexpr uint32_t kOldArea = 0x8A000000;   // (dlcproof.py AREA: no DLC enemy's image is there; behind its own image a partner's can be)

struct Image {
  uint32_t at = 0;
  std::string bytes;
};
static std::map<std::string, Image> g_images;

struct World {
  uint8_t* b = nullptr;
  Rng r{1};
  std::string calls;
  const Base* base = nullptr;
  uint32_t vt = 0, bump = 0;
  uint32_t moved = 0;   // how far from its own base its module lies (the new engine's only)
  bool wall[2] = {}, ledge = false, water = false, sight = true;
  std::vector<std::pair<uint32_t, uint32_t>> commits;
  uint32_t u32(uint32_t a) const { return dlc_ld32(b + a); }
  void s32(uint32_t a, uint32_t v) { dlc_st32(b + a, v); }
  float f(uint32_t a) const {
    const uint32_t v = u32(a);
    float x;
    memcpy(&x, &v, 4);
    return x;
  }
  void sf(uint32_t a, float x) {
    uint32_t v;
    memcpy(&v, &x, 4), s32(a, v);
  }
  void commit(uint32_t a, uint32_t n) {
    if (!VirtualAlloc(b + a, n, MEM_COMMIT, PAGE_READWRITE)) fprintf(stderr, "no memory\n"), exit(2);
  }
  void put(const Image& i, uint32_t at) { commit(at, (uint32_t)i.bytes.size()), memcpy(b + at, i.bytes.data(), i.bytes.size()); }
  void add(const char* fmt, ...) {
    char t[512];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(t, sizeof t, fmt, ap);
    va_end(ap);
    calls += t;
  }
};
static World g_w[2];
static const Image& own_image(const World& w) { return g_images[std::string(w.base->name) + (w.moved ? "+moved" : "")]; }
static World& world(const uint8_t* b) { return g_w[0].b == b ? g_w[0] : g_w[1]; }

static uint32_t vtable_of(const Base& b, const World& w) {   // (the words of its image whose slot 7 is its think)
  const uint32_t image = b.image + w.moved;
  for (uint32_t a = image + 0x400; a < image + 0x10000; a += 4)
    if (w.u32(a + 28) == b.think + w.moved && w.u32(a) - image < 0x40000 && w.u32(a + 300) - image < 0x40000) return a;
  return 0;
}

// A leap or flight of its own, for trips() below: in that state and step it gives itself a speed once and then only reads it back
struct Trip {
  uint32_t state_off = 0, state = 0, step_off = 0, step = 0;
  bool begun = false;
};
static const Trip* g_trip = nullptr;
static bool g_right = false;   // (for leashed() below: its own think turns it to the right and goes there, every frame)
// The enemy's own think: what it shows, how it goes, what its state fields say
static void own_think(World& w, uint32_t obj) {
  Rng& r = w.r;
  w.add(" own");
  for (int i = 0; i < kPartN; i++) {
    const uint32_t p = kParts + 132 * i;
    if (r.chance(0.03)) w.s32(p, r.upto(12));
    if (r.chance(0.03)) w.s32(p + 48, r.upto(2) * 2);
    if (r.chance(0.02)) w.b[p + 41] = (uint8_t)r.upto(2);
  }
  if (r.chance(0.1)) w.sf(obj + 172, (float)((r.unit() * 2 - 1) * 200));
  if (r.chance(0.1)) w.sf(obj + 176, (float)((r.unit() * 2 - 1) * 200));
  if (r.chance(0.02)) w.b[obj + 553] = (uint8_t)r.upto(2);
  if (r.chance(0.02)) w.s32(obj + 476, r.upto(3) ? 0x40000009 : 0x40000008);
  for (uint32_t o = 17600; o < kObjBytes - 4; o += 4)
    if (r.chance(0.02)) switch (r.upto(4)) {
        case 0: w.sf(obj + o, (float)((r.unit() * 2 - 1) * 500)); break;
        case 1: w.s32(obj + o, 0); break;
        case 2: w.b[obj + o + r.upto(4)] = (uint8_t)r.upto(2); break;
        default: w.s32(obj + o, r.upto(12));
      }
  if (w.base->fuma >= 0 && r.chance(0.02)) w.s32(obj + 17600, 0), w.s32(obj + 17604, 2 + 2 * r.upto(2));
  if (w.base->partner >= 0 && r.chance(0.03)) w.s32(obj + 17600, 7), w.b[obj + 17616] = 1, w.s32(obj + 17692, r.upto(2) ? 0xFFFFFFFFu : 0);
}

static float floats_at(World& w, uint32_t a) { return w.f(a); }
static void call(PPCContext& ctx, World& w, uint32_t fn) {
  const uint32_t a = ctx.r3.u32, b4 = ctx.r4.u32, c = ctx.r5.u32, d = ctx.r6.u32;
  const float f1 = (float)ctx.f1.f64;
  uint64_t out = 0;
  double fout = 1e9;
  const uint32_t called = fn;
  if (fn - (w.base->image + w.moved) < hodlc::kImageBytes) fn -= w.moved;
  const auto lib = [&](int k) { return w.vt && w.u32(w.vt + hodlc::kLibSlots[k].off) == called; };
  const auto part = [&](uint32_t list, uint32_t i) { return w.u32(a + list) + i * 132; };
  if (fn == w.base->think && g_trip) {
    w.s32(a + g_trip->state_off, g_trip->state);
    if (g_trip->step_off) w.s32(a + g_trip->step_off, g_trip->step);
    if (!g_trip->begun) w.sf(a + 172, 90), w.sf(a + 176, -300);
  } else if (fn == w.base->think && g_right) {
    w.sf(a + 172, 25);
    for (const auto& row : hodgame::kDlcTrips)
      if (row.kind == w.base->own_trips) w.s32(a + row.state_off, 31);   // (in no leap of its own)
    if (w.base->turn) w.sf(a + w.base->turn_side, 1.f);
    for (int i = 0; i < kPartN; i++) w.s32(part(696, i) + 48, w.base->flip_right);
  } else if (fn == w.base->think) own_think(w, a);
  else if (lib(hodlc::L_OFF689)) w.b[a + 689] = (uint8_t)b4;
  else if (lib(hodlc::L_POS)) w.sf(a + 164, floats_at(w, b4)), w.sf(a + 168, floats_at(w, c));
  else if (lib(hodlc::L_VEL)) w.sf(a + 172, floats_at(w, b4)), w.sf(a + 176, floats_at(w, c));
  else if (lib(hodlc::L_GRAV)) w.b[a + 553] = (uint8_t)b4;
  else if (lib(hodlc::L_FLIP)) w.s32(part(696, b4) + 48, c);
  else if (lib(hodlc::L_VIS)) w.b[part(696, b4) + 41] = (uint8_t)c;
  else if (lib(hodlc::L_SCALE)) w.sf(part(696, b4) + 56, f1), w.sf(part(696, b4) + 60, f1);
  else if (lib(hodlc::L_ANIM)) {
    const uint32_t p = part(696, b4);
    w.sf(p + 84, f1), w.s32(p, c), w.b[p + 43] = (uint8_t)d, w.b[p + 40] = 0, w.b[p + 28] = 1;
  } else if (lib(hodlc::L_CELL)) w.b[a + 628] = (uint8_t)b4;
  else if (lib(hodlc::L_S178)) w.b[part(696, b4) + 104] = w.b[part(696, b4) + 105] = 0xFF;
  else if (lib(hodlc::L_S228)) out = w.u32(part(696, b4));
  else if (lib(hodlc::L_S212)) w.s32(part(712, b4) + 48, c);
  else if (lib(hodlc::L_LINK)) w.s32(a + 17532, b4);
  else if (fn && fn == w.base->turn) {
    const bool right = w.base->turn_kind == 2 ? b4 != 0 : f1 > 0;
    w.sf(a + w.base->turn_side, right ? 1.f : -1.f);
    for (int i = 0; i < w.base->turn_parts; i++) w.s32(part(696, i) + 48, right ? w.base->flip_right : w.base->flip_left);
    w.add(" turn %u %u %g", b4, c, f1);
  } else if (fn && fn == w.base->push_fx) {
    w.add(" push ");
    for (int i = 0; i < 60; i++) w.add("%02x", w.b[b4 + i]);
  } else switch (fn) {
      case 0x8225B080: out = w.wall[0] ? 3 : 0, w.add(" wl %d %d", a, b4); break;
      case 0x8225B0C8: out = (uint64_t)(int64_t)(w.wall[1] ? -3 : 0), w.add(" wr %d %d", a, b4); break;
      case 0x8225B150: out = w.ledge ? 0 : (uint64_t)(int64_t)-6, w.add(" fl %d %d", a, b4); break;
      case 0x823C31D8: out = (uint64_t)w.r.upto(5) < 2 ? w.r.upto(4) : 0, w.add(" cell %d %d", b4, c); break;
      case 0x823C2340: out = w.water, w.add(" water %d %d", a, b4); break;
      case 0x82250AD8: w.add(" sound %s %d %d", a < g_sound_names.size() ? g_sound_names[a].c_str() : "?", b4, c); break;
      case 0x82239218: w.add(" play %s %d %d %u", (const char*)w.b + a, b4, c, d); break;
      case 0x825912B8: w.add(" load %s", (const char*)w.b + a); break;
      case 0x8224E890: fout = w.sight ? 0.0 : 40.0, w.add(" sight %.9g %.9g %.9g %.9g", w.f(a), w.f(a + 4), w.f(b4), w.f(b4 + 4)); break;
      case 0x82441500: case 0x825FC4B0: {
        const uint32_t n = fn == 0x82441500 ? a : b4;
        out = kHeap + w.bump, w.bump = (w.bump + n + 15) & ~15u;
        if (w.bump > kHeapBytes - 0x1000) w.bump = 0x1000;
        w.add(" alloc %u", n);
        break;
      }
      case 0x825C0818: out = w.r.next(), w.add(" rand"); break;
      case 0x8225ABA0:
        w.add(" named %.9g %.9g %u", w.f(b4), w.f(b4 + 4), c);
        for (int i = 0; i < 2 && !out; i++)
          if (w.u32(kPal + 0x20000 * i + 56) == a && w.r.chance(0.5)) out = 1, w.s32(d, w.u32(kPal + 0x20000 * i + 17404));
        break;
      default: out = w.r.upto(2), w.add(" %08X(%x %x %x %x %.9g)", fn, a, b4, c, d, f1);
    }
  // (what a call leaves behind in the registers it may use)
  for (DlcReg* g : {&ctx.r4, &ctx.r5, &ctx.r6, &ctx.r7, &ctx.r8, &ctx.r9, &ctx.r10, &ctx.r11, &ctx.r12}) g->u64 = 0xDEADBEEF;
  ctx.r3.u64 = out, ctx.f1.f64 = fout;
}

struct How {
  int old = -1, mode = 0, sounds = 0, boss = -1, bank_at = 200;
  float gravity = 0, scale = 1;
  std::string area, tag;
  hodlc::Box box{}, walk{};
};

static void place(World& w, uint32_t seed, const How& how) {
  const uint8_t seen = w.b[kOldArea + 5];   // (its lives follow each other without a load of its image, as when the traces were made; a load: restart_test.cpp)
  for (const auto& [a, n] : w.commits) memset(w.b + a, 0, n);
  const Base& b = *w.base;
  const Image& own = own_image(w);
  memcpy(w.b + b.image + w.moved, own.bytes.data(), own.bytes.size());
  memcpy(w.b + kOldArea, how.area.data(), how.area.size());
  w.b[kOldArea + 5] = seen;
  memcpy(w.b + 0x82000000, g_images["exe"].bytes.data(), g_images["exe"].bytes.size());
  Rng& r = w.r = Rng{seed * 2654435761u + 77};
  w.bump = 0, w.wall[0] = w.wall[1] = w.ledge = w.water = false, w.sight = true;
  const uint32_t o = kObj, handle = 0x50000 + 7 + (seed % 64) * 0x400000;   // (another enemy in its place gets the next 0x10000: never the next life's)
  for (uint32_t a = 17600; a < kObjBytes; a++) w.b[o + a] = (uint8_t)(r.upto(6) ? 0 : r.upto(3));
  w.s32(o, w.vt), w.s32(o + 56, b.image + w.moved + 0x500), w.s32(o + 17404, handle), w.s32(o + 17392, 0x825C0818), w.s32(o + 17524, 0x8225ABA0), w.s32(o + 17532, 0xFFFFFFFFu), w.s32(o + 17596, 0xFFFFFFFFu);
  w.b[o + 17432] = (uint8_t)r.upto(2), w.b[o + 17480] = (uint8_t)r.upto(2), w.b[o + 560] = (uint8_t)r.upto(2), w.b[o + 17418] = (uint8_t)(r.upto(4) == 0);
  w.sf(o + 164, 640), w.sf(o + 168, 320), w.sf(o + 156, 760), w.sf(o + 160, 320), w.sf(o + 488, 100), w.sf(o + 492, 100), w.sf(o + 496, 12), w.sf(o + 480, 6);
  w.s32(o + 476, b.touch_flags ? 0x40000008 : 0x40000009), w.b[o + 553] = 1;
  if (b.base_box == 688)
    for (int k = 0; k < 4; k++) w.s32(o + 668 + 4 * k, (uint32_t)(&b.walk.l)[k]);
  const int parts = r.upto(8) == 0 ? r.upto(kPartN) : kPartN;
  w.s32(o + 696, kParts), w.s32(o + 700, kParts + 132 * parts), w.s32(o + 704, kParts + 132 * kPartN);
  w.s32(o + 712, kParts2), w.s32(o + 716, kParts2 + 132 * (r.upto(4) ? kPart2N : 0)), w.s32(o + 720, kParts2 + 132 * kPart2N);
  for (int l = 0; l < 2; l++)
    for (int i = 0; i < (l ? kPart2N : kPartN); i++) {
      const uint32_t p = (l ? kParts2 : kParts) + 132 * i, q = kBoxes + 0x100 * (i + l * kPartN);
      w.s32(p + 12, 0xFFFFFFFFu), w.b[p + 41] = (uint8_t)(i == 0 || r.upto(2)), w.sf(p + 56, 1), w.sf(p + 60, 1), w.sf(p + 16, 0.5f);
      w.s32(p + 112, q), w.s32(p + 116, q + 16 * r.upto(3)), w.s32(p + 120, q + 32);
      for (int k = 0; k < 8; k++) w.sf(q + 4 * k, (float)((k % 4 < 2 ? -1 : 1) * (4 + r.upto(20))));
    }
  // its stand-in, the table of handles, and two others
  const auto stand = [&](uint32_t st, uint32_t obj, uint32_t h) {
    w.s32(st, 0x821E1960), w.s32(st + 4, h), w.s32(st + 8, 4), w.s32(st + 62424, obj), w.sf(st + 232, 1), w.b[st + 464] = 1;
    memcpy(w.b + st + 0xF3B4 + 4, "DLC20:", 7), w.s32(st + 0xF3B4 + 0x14, 6), w.s32(st + 0xF3B4 + 0x18, 15);
    w.s32(kTable + (h & 0xFFFF) * 16, h), w.s32(kTable + (h & 0xFFFF) * 16 + 4, st);
  };
  w.s32(0x8291D9F0, kMgr), w.s32(kMgr + 0xAC, kTable), w.s32(kMgr + 0xB0, kTable + 0x1000 * 16);
  stand(kStand, o, handle);
  for (int i = 0; i < 2; i++) {
    if (r.upto(3) == 0) continue;
    const uint32_t p = kPal + 0x20000 * i, h = 0x90000 + 40 + i;
    stand(p + 0x10000, p, h);
    w.s32(p + 17404, h), w.sf(p + 164, (float)(200 + r.upto(900))), w.sf(p + 168, (float)(100 + r.upto(400))), w.b[p + 545] = (uint8_t)(1 + r.upto(2));
    const char* who = b.partner >= 0 ? b.partner_name : b.fuma >= 0 ? (const char*[]){"DLL_FuKyokotsu", "DLL_FuRyukibi", "DLL_FuDokugan"}[r.upto(3)] : nullptr;
    if (!who) continue;
    const Image& pi = g_images[who];
    const Base& pb = hodlc::kBases[hodlc::base_index(who)];
    const bool copy = b.fuma < 0 || r.upto(2);   // (its official one, or a copy: moved to a slot as the old way did)
    const uint32_t at = copy ? kSlots[i] : pb.image;
    w.put(pi, at);
    const size_t n = pi.bytes.find(std::string(who) + '\0');
    w.s32(p + 56, at + (uint32_t)n);
  }
  // the stage
  if (r.upto(12)) w.s32(0x8291D918, kStage);
  else w.s32(0x8291D918, 0);
  w.s32(kStage + 0x10, kHdr), w.s32(kStage + 0x14, kCells), w.s32(kStage + 0x18, r.upto(2) ? kLayer : 0);
  w.b[kHdr + 5] = kWide, w.b[kHdr + 7] = kHigh;
  for (int i = 0; i < kWide * kHigh; i++) w.b[kCells + 2 * i] = (uint8_t)(1 + (i % kWide) / 45);
  w.s32(hodsnd::kStageMgr, kSndMgr), w.s32(kSndMgr + 8, 0x1000), w.sf(kSndMgr + 0x50, 1);
  w.s32(hodsnd::kSbPtr, kSb), w.s32(hodsnd::kSbCap, 8), w.s32(hodsnd::kWbPtr, kWb), w.s32(hodsnd::kWbCap, 8);
  w.s32(hodsnd::kLive, 0);
  for (uint32_t j = 0; j < hodsnd::kJobsN; j++) w.s32(hodsnd::kJobs + j * hodsnd::kJob, 0xFFFFFFFFu);
  w.s32(0x828F5778 + 0x30, kHeap);
}

// What happens to it in a frame besides its AI. True: another enemy took its place
static bool live(World& w, int f, bool own_state, int bank_at) {
  Rng& r = w.r;
  const uint32_t o = kObj;
  // (the game takes what it was asked for)
  for (uint32_t v : {456u, 396u}) w.s32(o + v + 8, w.u32(o + v + 4));
  if (w.u32(o + 716) && r.chance(0.02)) w.s32(o + 17596, r.upto(2) ? 5 : 0xFFFFFFFFu);
  w.b[o + 688] = w.b[o + 689] = 0;
  for (bool* p : {&w.wall[0], &w.wall[1], &w.ledge, &w.water})
    if (r.chance(*p ? 0.15 : 0.04)) *p = !*p;
  if (r.chance(0.05)) w.sight = !w.sight;
  if (r.chance(0.1)) w.b[o + 67] = (uint8_t)(r.upto(4) == 0);
  for (uint32_t a : {600u, 608u, 612u})
    if (r.chance(0.1)) w.s32(o + a, r.upto(3) ? 0 : 5);
  if (w.b[o + 629]) w.b[o + 628] = (uint8_t)(r.upto(3) ? 0 : r.upto(4));
  if (r.chance(0.03)) w.b[o + 544] = (uint8_t)r.upto(3);
  if (r.chance(0.1)) w.b[o + 544] = w.b[o + 545] = 1;
  if (r.chance(0.02)) w.b[o + 545] = (uint8_t)r.upto(3);
  if (r.chance(0.04)) {
    const bool none = r.chance(0.15);
    w.sf(o + 156, none ? 0.f : (float)(640 + (r.unit() * 2 - 1) * 300)), w.sf(o + 160, none ? 0.f : (float)(320 + (r.unit() * 2 - 1) * 90));
  }
  if (r.chance(0.02)) w.sf(o + 488, (float)(1 + r.upto(100)));
  if (r.chance(0.01)) w.sf(kStand + 232, 0.5f + (float)r.unit());
  if (r.chance(0.01)) w.b[o + 553] = (uint8_t)r.upto(2);
  const bool dying = w.b[o + 64];
  if (r.chance(dying ? 0.1 : 0.002)) w.b[o + 64] = !dying;
  for (int i = 0; i < kPartN; i++) {
    if (r.chance(0.1)) w.b[kParts + 132 * i + 40] = 1;
    if (r.chance(0.1)) w.s32(kParts + 132 * i + 8, r.upto(12));
  }
  if (own_state && r.chance(0.02)) w.s32(o + 17748, 20), w.s32(o + 17740, 400), w.s32(o + 17744, 720), w.s32(o + 17736, 320), w.s32(o + 17624, r.upto(3));
  w.sf(kSndMgr + 0x50, f % 900 == 899 ? 0.f : w.f(kSndMgr + 0x50) + 1.f / 60);   // (another stage)
  if (f == bank_at || f % 300 == 200) {   // (its bank is there)
    const std::string p = std::string("DLC20:\\data\\sound\\VX_ENEMY_TAG1");
    memcpy(w.b + kSb, (p + ".xsb").c_str(), p.size() + 5), memcpy(w.b + kWb, (p + ".xwb").c_str(), p.size() + 5);
    w.s32(kSb + 0x100, 1), w.s32(kWb + 0x100, 1);
  }
  for (const auto& [p, v] : {std::pair{164u, 172u}, std::pair{168u, 176u}}) {
    const float x = w.f(o + p) + w.f(o + v) / 60;
    w.sf(o + p, std::isfinite(x) && x > 50 && x < (p == 164 ? 1850 : 600) ? x : (p == 164 ? 640.f : 320.f));
  }
  if (!r.chance(0.0015)) return false;
  const uint32_t h = w.u32(o + 17404), h2 = h + 0x10000;
  w.s32(o + 17404, h2), w.s32(kStand + 4, h2), w.s32(kTable + (h & 0xFFFF) * 16, h2);
  w.b[o + 64] = 0, w.sf(kStand + 232, 1);
  return true;
}

static bool region(uint8_t* base, uint32_t a, uint32_t, uint32_t* lo, uint64_t* hi) {
  MEMORY_BASIC_INFORMATION m;
  if (!VirtualQuery(base + a, &m, sizeof m) || m.State != MEM_COMMIT || (m.Protect & (PAGE_NOACCESS | PAGE_GUARD))) return false;
  *lo = (uint32_t)((uint8_t*)m.BaseAddress - base), *hi = (uint64_t)*lo + m.RegionSize;
  return true;
}
static const Base* base_of(uint8_t* base, uint32_t obj) {
  const char* n = (const char*)base + dlc_ld32(base + obj + 56);
  if (obj == kObj) return world(base).base;
  const int i = dlc_ld32(base + obj + 56) ? hodlc::base_index(n) : -1;
  return i < 0 ? nullptr : &hodlc::kBases[i];
}
static bool is_copy(uint8_t* base, uint32_t obj) { return dlc_ld32(base + obj + 56) - 0x86000000u < 0x2000000u; }
static const hodlc::Env kEnv = {&region, [](uint8_t*, uint32_t, uint32_t) { return true; }, &base_of, &is_copy, [](bool) {}};

// How far apart two worked out numbers may be, of their size: a float's last bit is 1.2e-7, and a script that reads its speed and sets
// it again adds such steps up. A wrong choice of either engine is far outside
constexpr double kApart = 1e-6;
// The same calls: in a PushEffect request its place and speed (four floats) may be a step of a float apart, as below
static bool same_calls(const std::string& a, const std::string& b, size_t* rounded) {
  if (a == b) return true;
  if (a.size() != b.size()) return false;
  std::string x = a, y = b;
  for (size_t p = 0; (p = x.find(" push ", p)) != std::string::npos; p += 6) {
    if (y.compare(p, 6, " push ") || p + 38 > x.size()) return false;
    for (size_t w = p + 6; w < p + 38; w += 8) {
      const uint32_t u = (uint32_t)strtoul(x.substr(w, 8).c_str(), nullptr, 16), v = (uint32_t)strtoul(y.substr(w, 8).c_str(), nullptr, 16);
      if (u == v) continue;
      float f, g;
      memcpy(&f, &u, 4), memcpy(&g, &v, 4);
      if (!(std::fabs((double)f - g) <= kApart * std::fmax(std::fabs(f), std::fabs(g)))) return false;
      x.replace(w, 8, 8, '0'), y.replace(w, 8, 8, '0');
    }
  }
  ++*rounded;
  return x == y;
}

// A speed the script works out can be a step of a float apart (copies.h settle)
static bool settle(size_t* rounded) {
  bool any = false;
  for (const uint32_t at : {164u, 168u, 172u, 176u}) {
    const float a = g_w[0].f(kObj + at), b = g_w[1].f(kObj + at);
    if (a != b) {
      if (!(std::fabs((double)a - b) <= kApart * std::fmax(std::fabs(a), std::fabs(b)))) return false;
      any = true;
    }
    g_w[1].s32(kObj + at, g_w[0].u32(kObj + at));
  }
  for (uint32_t at = kHeap; at < kHeap + kHeapBytes; at += 4) {   // (and where a shot or an effect it asked for goes, in the request)
    if (g_w[0].u32(at) == g_w[1].u32(at)) continue;
    const float a = g_w[0].f(at), b = g_w[1].f(at);
    if (!(std::fabs(a) > 1e-3f && std::fabs((double)a - b) <= kApart * std::fmax(std::fabs(a), std::fabs(b)))) return false;
    any = true;
    g_w[1].s32(at, g_w[0].u32(at));
  }
  *rounded += any;
  return true;
}

// The words that may be a rounding apart, before a think: its place and speed, and the requests on the heap
struct Loose {
  static constexpr uint32_t kFour[4] = {164, 168, 172, 176};
  uint32_t four[4];
  std::string heap;
  void take(World& w) {
    for (int i = 0; i < 4; i++) four[i] = w.u32(kObj + kFour[i]);
    heap.assign((const char*)w.b + kHeap, kHeapBytes);
  }
};
static bool big(const World& w, uint32_t a) { return a >= 0x80000000u && a != w.base->image + w.moved; }
// Everything both engines leave the same, in a hash: as life() compares it, but the old module's own area
static void sum_up(Sum* s, World& w, bool all) {
  static std::string image;
  for (uint32_t at : {0u, 56u}) w.s32(kObj + at, w.u32(kObj + at) - w.moved);
  for (const auto& [a, n] : w.commits) {
    if (a == kStack || a == kOldArea || (big(w, a) && !all)) continue;   // (kOldArea: replay() looks at it)
    if (a == w.base->image + w.moved && w.moved) {   // (a module elsewhere: as it would be at its own base)
      const std::string &was = g_images[w.base->name].bytes, &is = own_image(w).bytes;
      image.assign((const char*)w.b + a, n);
      for (uint32_t x = 0; x < was.size() && x < n; x++)
        if (image[x] == is[x]) image[x] = was[x];
        else if (image[x] == was[x]) image[x] = (char)~was[x];   // (written, where the old one wrote nothing)
      s->add(image);
    } else s->add(w.b + a, n);
  }
  for (uint32_t at : {0u, 56u}) w.s32(kObj + at, w.u32(kObj + at) + w.moved);
}
static bool sums_all(int f, int frames) { return f % 60 == 59 || f == frames - 1; }   // (the big images: every second)

#if HOD_OLD_AI
static void to_tape(Tape* t, Sum* sum, const Loose& before, World& w, int f, int frames) {
  t->text(w.calls);
  uint64_t changed = 0;
  for (int i = 0; i < 4; i++) changed |= (uint64_t)(w.u32(kObj + Loose::kFour[i]) != before.four[i]) << i;
  std::vector<uint32_t> words;
  if (memcmp(w.b + kHeap, before.heap.data(), kHeapBytes))
    for (uint32_t x = 0; x < kHeapBytes; x += 4)
      if (memcmp(w.b + kHeap + x, before.heap.data() + x, 4)) words.push_back(x);
  t->num(changed | words.size() << 4);
  for (int i = 0; i < 4; i++)
    if (changed >> i & 1) t->raw(w.u32(kObj + Loose::kFour[i]));
  for (size_t i = 0; i < words.size(); i++) t->num((words[i] - (i ? words[i - 1] : 0)) / 4), t->raw(w.u32(kHeap + words[i]));
  sum_up(sum, w, sums_all(f, frames));
  if (f % Tape::kHashEvery == Tape::kHashEvery - 1 || f == frames - 1) t->raw((uint32_t)sum->h);
}
#endif
// One life of the new engine alone, against a tape
static std::string replay(const How& how, EnemyScript* es, hodlc::Sounds& snd, uint32_t seed, int frames, Tape* tape) {
  World& w = g_w[1];
  copies::LuaAi lua(es);
  hodlc::Setup setup;
  setup.mode = how.mode, setup.script = how.mode ? &lua : nullptr, setup.gravity = how.gravity, setup.boss = how.boss, setup.box = how.box, setup.walk = how.walk, setup.sounds = &snd;
  std::unique_ptr<hodlc::State> st;
  const auto fresh = [&] {
    st = std::make_unique<hodlc::State>();
    st->vt = w.vt;
    if (!hodlc::moved_by(w.b, *w.base, st->vt, &st->moved)) st->vt = 0;
    snprintf(st->mount, sizeof st->mount, "DLC20");
  };
  fresh();
  place(w, seed, how);
  Sum sum;
  Loose old;
  size_t rounded = 0;
  for (int f = 0; f < frames; f++) {
    budget_new_frame();
    w.calls.clear();
    if (live(w, f, w.base->own_state == 1, how.bank_at)) fresh();
    old.take(w);
    PPCContext ctx;
    ctx.r1.u64 = kStackTop, ctx.r3.u64 = kObj, ctx.f1.f64 = 1.0 / 60;
    hodlc::think(ctx, w.b, *w.base, setup, *st, kEnv);
    char t[200];
    snprintf(t, sizeof t, "seed %u, frame %d: ", seed, f);
    const std::string at = t, calls = tape->text();
    const uint64_t changed = tape->num();
    for (int i = 0; i < 4; i++)
      if (changed >> i & 1) old.four[i] = tape->raw<uint32_t>();
    uint64_t x = 0;
    for (uint64_t k = changed >> 4; k && !tape->bad; k--) {
      const uint64_t by = tape->num();
      const uint32_t v = tape->raw<uint32_t>();
      if (by >= kHeapBytes / 4 || (x += by * 4) >= kHeapBytes) return at + "the tape is damaged";
      dlc_st32((uint8_t*)old.heap.data() + x, v);
    }
    const bool last = f % Tape::kHashEvery == Tape::kHashEvery - 1 || f == frames - 1;
    const uint32_t want = last ? tape->raw<uint32_t>() : 0;
    if (tape->bad) return at + "the tape ends or is damaged";
    if (lua.dead || lua.skipped) return at + (lua.dead ? "the script is off: " : "the script found no room: ") + g_log;
    if (!same_calls(calls, w.calls, &rounded)) return at + "calls\n  old" + calls + "\n  new" + w.calls;
    const auto close = [&](uint32_t a, uint32_t v, bool request) {
      if (w.u32(a) == v) return true;
      float p;
      memcpy(&p, &v, 4);
      const float q = w.f(a);
      if (!(p == q || ((!request || std::fabs(p) > 1e-3f) && std::fabs((double)p - q) <= kApart * std::fmax(std::fabs(p), std::fabs(q))))) {
        snprintf(t, sizeof t, "memory at %08X (object + %d): %08X (%.9g), new %08X (%.9g)", a, (int)(a - kObj), v, p, w.u32(a), q);
        return false;
      }
      w.s32(a, v);
      return true;
    };
    for (int i = 0; i < 4; i++)
      if (!close(kObj + Loose::kFour[i], old.four[i], false)) return at + t;
    if (memcmp(w.b + kHeap, old.heap.data(), kHeapBytes))
      for (uint32_t k = 0; k < kHeapBytes; k += 4)
        if (!close(kHeap + k, dlc_ld32((const uint8_t*)old.heap.data() + k), true)) return at + t;
    if (sums_all(f, frames))
      for (uint32_t k = 0; k < 0x10000; k += 4)
        if (w.u32(kOldArea + k)) return at + "it writes where the old module had its AI";
    sum_up(&sum, w, sums_all(f, frames));
    if (last && want != (uint32_t)sum.h) return at + "the game's memory, in one of the last " + std::to_string(Tape::kHashEvery) + " frames";
  }
  return "";
}

#if HOD_OLD_AI
static std::string life(const How& how, EnemyScript* es, hodlc::Sounds& snd, uint32_t seed, int frames, size_t* acted, size_t* rounded, Tape* tape) {
  Sum sum;
  Loose before;
  copies::LuaAi lua(es);
  hodlc::Setup setup;
  setup.mode = how.mode, setup.script = how.mode ? &lua : nullptr, setup.gravity = how.gravity, setup.boss = how.boss, setup.box = how.box, setup.walk = how.walk, setup.sounds = &snd;
  std::unique_ptr<hodlc::State> st;
  const auto fresh = [&] {
    st = std::make_unique<hodlc::State>();
    st->vt = g_w[1].vt;
    if (!hodlc::moved_by(g_w[1].b, *g_w[1].base, st->vt, &st->moved)) st->vt = 0;
    snprintf(st->mount, sizeof st->mount, "DLC20");
  };
  fresh();
  for (World& w : g_w) place(w, seed, how);
  for (int f = 0; f < frames; f++) {
    budget_new_frame();
    for (int k = 0; k < 2; k++) {
      World& w = g_w[k];
      w.calls.clear();
      if (live(w, f, w.base->own_state == 1, how.bank_at) && k) fresh();
      if (!k && tape->on) before.take(w);
      PPCContext ctx;
      ctx.r1.u64 = kStackTop, ctx.r3.u64 = kObj, ctx.f1.f64 = 1.0 / 60;
      if (k) hodlc::think(ctx, w.b, *w.base, setup, *st, kEnv);
      else kOld[how.old].second(ctx, w.b);
    }
    const auto& c = g_w[0].calls;
    *acted += c != " own" && !c.empty();
    std::string bad;
    char t[200];
    if (lua.dead || lua.skipped) bad = std::string(lua.dead ? "the script is off: " : "the script found no room: ") + g_log;
    else if (!same_calls(c, g_w[1].calls, rounded)) bad = "calls\n  old" + c + "\n  new" + g_w[1].calls;
    else {
      const auto addresses = [](uint32_t by) {   // (the object's two words with an address in its module)
        for (uint32_t at : {0u, 56u}) g_w[1].s32(kObj + at, g_w[1].u32(kObj + at) + by);
      };
      addresses(0 - g_w[1].moved);
      for (int pass = 0; pass < 2; pass++) {
        bad.clear();
        for (const auto& [a, n] : g_w[0].commits) {
          // (the game's image and those of others are big: a difference in them stays, so every second is enough)
          if (a >= 0x80000000u && a != g_w[0].base->image && f % 60 != 59 && f != frames - 1) continue;
          if (a == g_w[0].base->image && g_w[1].moved) {   // (each module as it was, or changed in the same way)
            const std::string &was = own_image(g_w[0]).bytes, &is = own_image(g_w[1]).bytes;
            for (uint32_t x = 0; x < was.size() && bad.empty(); x++) {
              const char u = (char)g_w[0].b[a + x], v = (char)g_w[1].b[a + g_w[1].moved + x];
              if (u == was[x] ? v != is[x] : u != v) snprintf(t, sizeof t, "the module's image at + %X", x), bad = t;
            }
            continue;
          }
          if (a == kStack || !memcmp(g_w[0].b + a, g_w[1].b + a, n)) continue;
          for (uint32_t x = a; x < a + n && bad.empty(); x++)
            if (g_w[0].b[x] != g_w[1].b[x] && x != kOldArea + 5)   // (+5: the old engine's mark in its own area, image_new)
              snprintf(t, sizeof t, "memory at %08X (object + %d): %08X, new %08X", x, (int)(x - kObj), g_w[0].u32(x & ~3u), g_w[1].u32(x & ~3u)), bad = t;
        }
        if (bad.empty() || pass || !settle(rounded)) break;
      }
      addresses(g_w[1].moved);
    }
    if (!bad.empty()) return snprintf(t, sizeof t, "seed %u, frame %d: ", seed, f), t + bad;
    if (tape->on) to_tape(tape, &sum, before, g_w[0], f, frames);
  }
  return "";
}
#endif

static void old_think(const How& how, PPCContext& ctx, uint8_t* b) {
#if HOD_OLD_AI
  kOld[how.old].second(ctx, b);
#endif
}

// Beside its own AI, under a script that moves it for good (its first line `velocity 1, 0`): in every state of its own that ends only where
// it gets to (hodai_game.h kDlcTrips) its own speed stays, or only up and down; a jump that needs the game's gravity has it and
// comes down; and in another state the script's speed counts. In both engines
static std::string trips(const How& how, EnemyScript* es, hodlc::Sounds& snd) {
  const Base& b = *g_w[0].base;
  char t[300];
  int seen = 0;
  uint32_t seed = 100;
  for (const auto& row : hodgame::kDlcTrips) {
    if (row.kind != b.own_trips) continue;
    for (uint32_t state = 0; state < 32; state++)
      for (uint32_t step = 0; step < (row.step_off ? 8u : 1u); step++) {
        // (another row of the same enemy can have the state)
        bool in = false, rise = false, pull = false;
        for (const auto& o : hodgame::kDlcTrips)
          if (o.kind == row.kind && (o.states >> state & 1) && (!o.step_off || (o.steps >> step & 1))) in = true, rise = o.vertical, pull = o.gravity >> step & 1;
        seen += in;
        for (int k = 0; k < 2; k++) {
          World& w = g_w[k];
          if (seed++; !k && !HOD_OLD_AI) continue;
          for (World& x : g_w) place(x, seed - 1, how);
          copies::LuaAi lua(es);
          hodlc::Setup setup;
          setup.mode = 1, setup.script = &lua, setup.gravity = how.gravity, setup.boss = -1, setup.box = how.box, setup.walk = how.walk, setup.sounds = &snd;
          hodlc::State st;
          st.vt = w.vt, snprintf(st.mount, sizeof st.mount, "DLC20");
          if (!hodlc::moved_by(w.b, b, w.vt, &st.moved)) return "its module isn't known";
          w.b[kObj + 64] = 0, w.b[kObj + 553] = 0, w.b[kObj + 67] = 1, w.sf(kObj + 164, 640), w.sf(kObj + 168, 320), w.sf(kObj + 172, 0), w.sf(kObj + 176, 0);
          Trip trip{row.state_off, state, row.step_off, step};
          g_trip = &trip;
          for (int f = 0; f < 60; f++) {
            budget_new_frame();
            PPCContext ctx;
            ctx.r1.u64 = kStackTop, ctx.r3.u64 = kObj, ctx.f1.f64 = 1.0 / 60;
            if (k) hodlc::think(ctx, w.b, b, setup, st, kEnv);
            else old_think(how, ctx, w.b);
            trip.begun = true;
            if (w.b[kObj + 553]) w.sf(kObj + 176, w.f(kObj + 176) + 10);   // (the game's gravity, 600 px/s a second)
          }
          g_trip = nullptr;
          const float vx = w.f(kObj + 172), vy = w.f(kObj + 176), up = pull ? 300.f : -300.f;
          const bool good = in ? vx == (rise ? 60.f : 90.f) && std::fabs(vy - up) <= 20 : vx == 60.f && vy > -20;
          if (!good) return snprintf(t, sizeof t, "%s engine, state %u step %u: speed %g, %g after a second", k ? "new" : "old", state, step, vx, vy), t;
        }
      }
  }
  return seen ? "" : "no such state";
}

// Its script alone or beside its own AI (which turns it to the right every frame), `leash 60` and a move, on a floor without end, at 30, 60 and 120 FPS (T-em-patrol-turns-at-leash). A patrol walks up
// and down between both ends of the leash; with a wall behind it all the time it stands at the end and doesn't turn to and fro;
// a chase of a player far away stops at the end. In both engines
static std::string leashed(const How& how, EnemyScript* es, hodlc::Sounds& snd, bool patrol) {
  const Base& b = *g_w[0].base;
  char t[300];
  for (const int fps : {30, 60, 120})
    for (const bool wall : {false, true})
      for (int k = 0; k < 2; k++) {
        if (!k && !HOD_OLD_AI) continue;
        World& w = g_w[k];
        for (World& x : g_w) place(x, 5, how);
        copies::LuaAi lua(es);
        hodlc::Setup setup;
        setup.mode = how.mode, setup.script = &lua, setup.gravity = how.gravity, setup.boss = -1, setup.box = how.box, setup.walk = how.walk, setup.sounds = &snd;
        hodlc::State st;
        st.vt = w.vt, snprintf(st.mount, sizeof st.mount, "DLC20");
        g_right = true, memset(w.b + kObj + 17600, 0, kObjBytes - 17600);
        w.s32(0x8291D918, kStage), w.wall[0] = wall && patrol;
        w.b[kObj + 64] = 0, w.b[kObj + 67] = 0, w.sf(kObj + 156, 1500), w.sf(kObj + 164, 640), w.sf(kObj + 168, 320), w.sf(kObj + 172, 0), w.sf(kObj + 176, 0);
        float lo = 0, hi = 0, last = 0;
        int turns = 0, still = 0;
        for (int f = 0; f < fps * 12; f++) {
          budget_new_frame();
          PPCContext ctx;
          ctx.r1.u64 = kStackTop, ctx.r3.u64 = kObj, ctx.f1.f64 = 1.0 / fps;
          w.b[kObj + 688] = w.b[kObj + 689] = 0, w.s32(kObj + 608, wall && patrol ? 5 : 0), w.s32(kObj + 612, 0), w.s32(kObj + 600, 5);
          if (k) hodlc::think(ctx, w.b, b, setup, st, kEnv);
          else old_think(how, ctx, w.b);
          const float v = w.f(kObj + 172), x = w.f(kObj + 164) + v / fps, off = x - 640;
          w.sf(kObj + 164, x), w.sf(kObj + 168, 320);
          lo = std::fmin(lo, off), hi = std::fmax(hi, off), still = v ? 0 : still + 1;
          if (v) turns += v * last < 0, last = v;
        }
        g_right = false;
        const bool in = lo >= -60.01f && hi <= 60.01f;
        const bool good = in && (patrol && !wall ? lo < -56 && hi > 56 && turns >= 3 && turns <= 12 : hi > 56 && still > fps * 2 && turns <= 1);
        if (!good) return snprintf(t, sizeof t, "%s engine, %d FPS%s: from %g to %g, %d turns, still for %d frames", k ? "new" : "old", fps, wall ? ", a wall behind it" : "", lo, hi, turns, still), t;
      }
  return "";
}
static int run(const std::string& path) {
  for (World& w : g_w) w.b = (uint8_t*)VirtualAlloc(nullptr, 1ull << 32, MEM_RESERVE, PAGE_READWRITE);
  if (const char* by = getenv("HOD_DLC_MOVED")) g_w[1].moved = (uint32_t)strtoul(by, nullptr, 16);
  Case c;
  How how;
  std::string tape_to;
  int failed = 0, cases = 0;
  size_t frames = 0;
  const Base* b = nullptr;
  hodlc::g_seed.set("7"), _putenv("HOD_AI_SEED=7"), SetEnvironmentVariableA("HOD_AI_SEED", "7");
  for (const auto& r : read_rows(path)) {
    if (r[0] == "soundnames") read_sounds(r[1]);
    else if (r[0] == "image") {
      Image& i = g_images[r[1]];
      i.at = (uint32_t)strtoul(r[2].c_str(), nullptr, 16);
      if (!read_file(r[3], &i.bytes)) return fprintf(stderr, "can't read %s\n", r[3].c_str()), 2;
      i.bytes.resize((i.bytes.size() + 0xFFFF) & ~(size_t)0xFFFF);
    } else if (r[0] == "case") c = Case(), c.name = r[1], how = How(), b = nullptr, tape_to.clear();
    else if (r[0] == "tape") tape_to = r[1];
    else if (r[0] == "dlc") {
      const int i = hodlc::base_index(r[1].c_str());
      b = i < 0 ? nullptr : &hodlc::kBases[i];
#if HOD_OLD_AI
      for (int k = 0; k < (int)(sizeof kOld / sizeof kOld[0]); k++)
        if (kOld[k].first == r[8]) how.old = k;
#endif
      how.mode = atoi(r[2].c_str());
      if (r[3] != "-" && !read_file(r[3], &how.area)) return fprintf(stderr, "can't read %s\n", r[3].c_str()), 2;
      how.gravity = (float)atof(r[4].c_str()), how.tag = r[5] == "-" ? "" : r[5], how.sounds = atoi(r[6].c_str()), how.boss = atoi(r[7].c_str());
      int* v = &how.box.l;
      for (int k = 0; k < 4; k++) v[k] = atoi(r[9 + k].c_str()), (&how.walk.l)[k] = atoi(r[13 + k].c_str());
      how.bank_at = atoi(r[17].c_str());
    } else if (r[0] == "state" || r[0] == "value" || r[0] == "ownshot" || r[0] == "hai") {
    } else if ((r[0] == "run" && HOD_OLD_AI) || r[0] == "replay" || r[0] == "trips" || r[0] == "paces" || r[0] == "stays") {
      cases++;
      g_log.clear();
      std::string bad;
      size_t acted = 0, rounded = 0;
      if (!b || (how.old < 0 && r[0] != "replay" && HOD_OLD_AI)) bad = "no such enemy";
      Tape tape;
      tape.on = r[0] == "run" && !tape_to.empty();
      if (bad.empty() && r[0] == "replay") bad = read_tape(r[4], &tape);
      auto es = enemy_script_load(c.def, keep_log);
      if (bad.empty() && how.mode && !es->error.empty()) bad = es->error;
      if (bad.empty())
        for (World& w : g_w) {
          for (const auto& [a, n] : w.commits) VirtualFree(w.b + a, n, MEM_DECOMMIT);
          w.commits = {{kObj, 0x8000}, {kStand, kStandBytes}, {kParts, 0x10000}, {kMgr, 0x20000}, {kStage, 0x10000}, {kSndMgr, 0x10000}, {kPal, 0x40000}, {kHeap, kHeapBytes}, {kStack, 0x10000},
                       {b->image + w.moved, 0x80000}, {kOldArea, 0x10000}, {0x82000000, (uint32_t)g_images["exe"].bytes.size()}, {kSlots[0], 0x90000}, {kSlots[1], 0x90000}};
          if (b->fuma >= 0)
            for (const Base& o : hodlc::kBases)
              if (o.fuma >= 0 && &o != b) w.commits.push_back({o.image, 0x80000});
          for (const auto& [a, n] : w.commits) w.commit(a, n);
          w.base = b;
          memcpy(w.b + b->image + w.moved, own_image(w).bytes.data(), own_image(w).bytes.size());
          w.vt = vtable_of(*b, w);
          if (!w.vt) bad = "its vtable is not found";
        }
      hodlc::Sounds snd;   // (one for all its lives, as the old module's variables)
      snd.count = how.sounds;
      snprintf(snd.tag, sizeof snd.tag, "%s", how.tag.c_str());
      if (r[0] == "trips" && bad.empty()) bad = trips(how, es.get(), snd);
      if ((r[0] == "paces" || r[0] == "stays") && bad.empty()) bad = leashed(how, es.get(), snd, r[0] == "paces");
      const int seeds = r[0] != "run" && r[0] != "replay" ? 0 : atoi(r[1].c_str()), n = atoi(r[2].c_str());
      for (int s = 1; s <= seeds && bad.empty(); s++, frames += (size_t)n) {
        if (r[0] == "replay") bad = replay(how, es.get(), snd, (uint32_t)s, n, &tape);
#if HOD_OLD_AI
        else bad = life(how, es.get(), snd, (uint32_t)s, n, &acted, &rounded, &tape);
#endif
      }
      if (bad.empty() && r[0] == "replay") bad = tape_end(r, tape);
      if (bad.empty() && tape.on && !write_file(tape_to, tape.data)) bad = "can't write its tape";
      failed += !bad.empty();
      printf("%s\t%s\t%zu frames with calls, %zu with a speed rounded\t%s\n", bad.empty() ? "same" : "DIFFERENT", c.name.c_str(), acted, rounded, bad.c_str());
      fflush(stdout);
    } else if (!def_row(r, &c.def)) return fprintf(stderr, "unknown row %s\n", r[0].c_str()), 2;
  }
  printf("%d scripts, %d different, %zu frames\n", cases, failed, frames);
  return failed ? 1 : 0;
}

}  // namespace dlc

void dlc_call(PPCContext& ctx, uint8_t* base, uint32_t fn) { dlc::call(ctx, dlc::world(base), fn); }
extern "C" void dlc_own_think(PPCContext& __restrict ctx, uint8_t* base) { dlc::call(ctx, dlc::world(base), dlc::world(base).base->think); }

int main(int argc, char** argv) {
  if (argc != 2) return fprintf(stderr, "hodenemy_dlc.exe FILE\n"), 2;
  if (!enemy_engine_ready()) return fprintf(stderr, "the engine did not start\n"), 2;
  return dlc::run(argv[1]);
}
