// openhod: patrol paths (engine kind enemy_paths) in source: the HoD proxy's enemypaths.h without the hub. The rules,
// the file, the class table and the log lines are the proxy's (paths_core.h holds the pure part); what changed:
// - the spawn's binding (PathBind) runs after the spawn sub_8224C478 returned, after the boss rules' recording (it
//   reads the boss byte +236 as the proxy's handler, which ran after boss-rules', did);
// - the integrate's velocity is an answer (PathIntegrate returns the float bits its copy-port's position step loads in
//   place of +128 / +132), not a write before the game's call and a restore after it: the class's own +128 / +132 are
//   never written (a rest_vy flyer's +132 gets 0, as landing would: the hub's restore to 0);
// - the class's own calls (face helper, set-anim, Glasya Labolas's room and sight tests) are direct calls of the
//   generated functions, each in a frame of its own below the caller's r1 with the whole context put back after it
//   (the integrate's copy-port calls PathIntegrate at its first instruction and goes on with r3, r7, f1, r1, lr, cr).
#include "levelrules.h"
#include "../guestaddr.h"
#include "paths_internal.h"
#include "../platform/platform.h"

#include <atomic>
#include <cmath>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <mutex>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

#include <rex/ppc/context.h>
#include <rex/ppc/recompiled_code.h>

#if !defined(HOD_PATHS_TEST)
#include <rex/logging/log_category.h>
#include <rex/ppc/call.h>

#include "../clonesai.h"
#include "../enemyruns.h"
#include "../scriptenemy/standins.h"
// The game's own functions the paths call (as every caller reaches them)
REX_EXTERN(sub_82242A88);  // the face helper (obj, &point)
REX_EXTERN(sub_8225CEC0);  // set-anim (sprite, anim, loop, force, r7; f1 start time)
REX_EXTERN(sub_82322E38);  // Glasya Labolas's room-ahead test (obj, 1)
REX_EXTERN(sub_82322610);  // Glasya Labolas's sight test (obj)
#else
// (test_paths.cpp: stand-ins for the game's functions, and the log)
PPCFunc* PathsTestFn(uint32_t guest);
void PathsTestLog(const char* line);
bool PathsTestCopy(uint32_t object, const char** base, int* mode);
bool PathsTestCopyMoves(uint32_t object);
bool PathsTestCopyFalls(uint32_t object);
#endif

namespace hod::levelrules {

namespace {

using namespace paths;

__attribute__((format(printf, 1, 2))) void Log(const char* f, ...) {
  char line[1024];
  va_list a;
  va_start(a, f);
  std::vsnprintf(line, sizeof line, f, a);
  va_end(a);
#if defined(HOD_PATHS_TEST)
  PathsTestLog(line);
#else
  REXLOG_INFO("openhod: {}", static_cast<const char*>(line));   // (bh_host.cpp logf)
#endif
}
void LogLine(const char* line) { Log("%s", line); }
bool DlcCopyMoves(uint32_t object) {
#if defined(HOD_PATHS_TEST)
  return PathsTestCopyMoves(object);
#else
  return ::hod::scriptenemy::DlcCopyMoves(object);
#endif
}
bool DlcCopyFalls(uint32_t object) {
#if defined(HOD_PATHS_TEST)
  return PathsTestCopyFalls(object);
#else
  return ::hod::scriptenemy::DlcCopyFalls(object);
#endif
}
std::string ModuleOf(const char* record) {
#if defined(HOD_PATHS_TEST)
  return !strcmp(record, "DLL_Anything") ? "DLL_FCSKL" : record;
#else
  return ::hod::enemyruns::ModuleOf(record);
#endif
}
bool DlcCopyOf(uint32_t object, uint32_t think, const char** base, uint32_t* own, int* mode) {
#if defined(HOD_PATHS_TEST)
  (void)think, (void)own;
  return PathsTestCopy(object, base, mode);
#else
  return ::hod::scriptenemy::DlcCopy(object, think, base, own, mode);
#endif
}

PPCFunc* GameFn(uint32_t guest) {
#if defined(HOD_PATHS_TEST)
  return PathsTestFn(guest);
#else
  switch (guest) {
    case kFnFaceTo: return sub_82242A88;
    case kFnSetAnim: return sub_8225CEC0;
    case 0x82322E38: return sub_82322E38;
    case 0x82322610: return sub_82322610;
  }
  return nullptr;
#endif
}

// ---- guest memory (big-endian), read and written under a fault guard as the proxy's hubcore.h: an address the
// game has not committed reads as 0 and is not written
// (the first 64 KB and the GPU / XMA register windows 0x7F000000-0x7FFFFFFF are never touched)
bool OffLimits(uint32_t a, uint32_t n) {
  uint64_t end = (uint64_t)a + n;
  return a < 0x10000u || end > 0x100000000ull || (end > 0x7F000000ull && a < 0x80000000u);
}
uint32_t Rd(uint8_t* b, uint32_t a) {
  uint32_t v = 0;
  return !OffLimits(a, 4) && platform::GuardedCopy(&v, ::hod::GuestAt(b, a), 4) ? __builtin_bswap32(v) : 0;
}
uint16_t Rd16(uint8_t* b, uint32_t a) {
  uint16_t v = 0;
  return !OffLimits(a, 2) && platform::GuardedCopy(&v, ::hod::GuestAt(b, a), 2) ? __builtin_bswap16(v) : 0;
}
uint8_t Rd8(uint8_t* b, uint32_t a) {
  uint8_t v = 0;
  return !OffLimits(a, 1) && platform::GuardedCopy(&v, ::hod::GuestAt(b, a), 1) ? v : 0;
}
void Wr(uint8_t* b, uint32_t a, uint32_t v) {
  v = __builtin_bswap32(v);
  if (!OffLimits(a, 4)) platform::GuardedCopy(::hod::GuestAt(b, a), &v, 4);
}
void Wr8(uint8_t* b, uint32_t a, uint8_t v) {
  if (!OffLimits(a, 1)) platform::GuardedCopy(::hod::GuestAt(b, a), &v, 1);
}
uint32_t Bits(float f) {
  uint32_t u;
  std::memcpy(&u, &f, 4);
  return u;
}
float Rdf(uint8_t* b, uint32_t a) {
  const uint32_t u = Rd(b, a);
  float f;
  std::memcpy(&f, &u, 4);
  return f;
}
void Wrf(uint8_t* b, uint32_t a, float f) { Wr(b, a, Bits(f)); }
bool Readable4(uint8_t* b, uint32_t a) {
  uint32_t v;
  return !OffLimits(a, 4) && platform::GuardedCopy(&v, ::hod::GuestAt(b, a), 4);
}
// n bytes (at most 4096) readable from a: first and last 4 bytes probed (hubcore.h block_ok)
bool BlockOk(uint8_t* b, uint32_t a, uint32_t n) {
  return n >= 4 && n <= 4096 && !OffLimits(a, n) && Readable4(b, a) && Readable4(b, a + n - 4);
}
// handle -> object (the entity manager's table: gamecore.h entity_of)
uint32_t EntityOf(uint8_t* b, uint32_t handle) {
  uint32_t m = Rd(b, kEntityManager);
  if (!m || !handle) return 0;
  uint32_t table = Rd(b, m + 0xAC), end = Rd(b, m + 0xB0), off = (handle & 0xFFFF) << 4;
  if (!table || end < table || end - table > 65536 * 16 || end - table < 16 || off > end - table - 16) return 0;
  return Rd(b, table + off) == handle ? Rd(b, table + off + 4) : 0;
}

// ---- a call of one of the game's functions from inside the integrate (or the spawn's binding): a frame of its own
// below the caller's r1 (nothing below r1 is in use at a function's first instruction), with up to 0x100 bytes of our
// data at sp+0x100 that the callee only reaches through the address it is given (kArgData). Every register is put back
// afterwards except the FP status (as rex::ppc::Call and bosscopy_game.cpp GameGuest::Call: the callee's rounding /
// flush state is what the host now runs with). False when the function is missing or the stack has no room.
constexpr uint64_t kArgData = ~0ull;
constexpr uint32_t kFrame = 0x400, kFrameData = 0x100;
bool Writable(uint8_t* base, uint32_t a, uint32_t n) {  // (several a think of an enemy on a path: no VirtualQuery)
  return platform::GuestReadable(::hod::GuestAt(base, a), a, n);
}
bool CallGame(PPCContext& ctx, uint8_t* base, uint32_t fn, const uint64_t* args, int n, uint64_t* r3 = nullptr,
              const double* f1 = nullptr, const void* data = nullptr, uint32_t len = 0) {
  PPCFunc* p = GameFn(fn);
  if (!p || n < 0 || n > 8 || len > 0x100) return false;
  const uint32_t sp0 = ctx.r1.u32;
  const uint32_t sp = (sp0 - kFrame) & ~15u;
  if (sp0 < 0x3000 || sp0 > 0xFFFF0000u || !Writable(base, sp - 0x2000, 0x2000 + kFrame)) return false;
#if !defined(HOD_PATHS_TEST)
  // (the thread's own stack limit, as the SDK's frames test it: a call that would cross it does not run)
  const uint32_t limit = rex::ppc::GetStackLimit(ctx, base);
  if (limit && sp0 > limit && sp - 0x2000 <= limit) return false;
  constexpr uint32_t kReturn = rex::ppc::kHostReturnAddress;
#else
  constexpr uint32_t kReturn = 0xBCBCBCBC;
#endif
  const uint32_t d = sp + kFrameData;
  if (len) std::memcpy(base + d, data, len);
  const PPCContext saved = ctx;
  const uint32_t chain = __builtin_bswap32(sp0);
  std::memcpy(base + sp, &chain, 4);  // (back chain)
  ctx.r1.u64 = sp;
  ctx.lr = kReturn;
  PPCRegister* const regs[8] = {&ctx.r3, &ctx.r4, &ctx.r5, &ctx.r6, &ctx.r7, &ctx.r8, &ctx.r9, &ctx.r10};
  for (int i = 0; i < n; i++) regs[i]->u64 = args[i] == kArgData ? d : args[i];
  if (f1) ctx.f1.f64 = *f1;
  p(ctx, base);
  if (r3) *r3 = ctx.r3.u64;
  const PPCFPSCRRegister fpscr = ctx.fpscr;
  ctx = saved;
  ctx.fpscr = fpscr;
  return true;
}

// ---- the table and the records (the proxy's statics)
Tables g_t;
// The records, under g_lock. Only PathBind adds or moves one, so a Rec& or an index is good until g_lock is let go: look
// the object up again (FindRec) after a call of the game
std::vector<Rec> g_rec;
std::unordered_map<uint32_t, int> g_rec_of;  // (the object -> its record)
std::atomic<int> g_nrec{0};                  // (g_rec's size, read without the lock first: 0 -> the stock answer)
size_t g_sweep_at = 1;                       // (so many records: the freed objects' go first)
char g_stage[32];
bool g_loaded, g_ok;
std::mutex g_boot_lock, g_lock;
std::atomic<bool> g_logged_rec, g_logged_class, g_logged_move, g_logged_wake, g_logged_face, g_logged_ai,
    g_logged_boss, g_logged_step, g_logged_hop, g_logged_lost;
bool Once(std::atomic<bool>& f) { return !f.exchange(true); }

// HOD_FEATURES names id (comma-separated, spaces and tabs trimmed: hub.h named)
bool Named(const char* id) {
  const std::string features = platform::Env("HOD_FEATURES");
  if (features.empty() || features.size() >= 4096 || !id) return false;
  size_t len = strlen(id);
  for (const char* p = features.c_str(); *p;) {
    while (*p == ' ' || *p == '\t') p++;
    const char* e = p;
    while (*e && *e != ',') e++;
    const char* t = e;
    while (t > p && (t[-1] == ' ' || t[-1] == '\t')) t--;
    if ((size_t)(t - p) == len && !memcmp(p, id, len)) return true;
    p = *e ? e + 1 : e;
  }
  return false;
}
// <HOD_FEATURE_DATA>\kinds\enemy_paths.txt into out (hub.h kind_text): 1 read, 0 not there, -1 unreadable
int KindText(std::string& out) {
  switch (platform::ReadWholeFile(platform::KindFile("enemy_paths.txt"), kindrows::kMaxFileBytes, &out, platform::Share::kAnyone)) {
    case platform::FileRead::kOk: return 1;
    case platform::FileRead::kMissing: return 0;
    default: return -1;
  }
}

// the running stage's name (bossrules.h: the stage list's running entry)
void StageName(uint8_t* b, char* out, size_t n) {
  out[0] = 0;
  uint32_t mgr = Rd(b, kStageList);
  if (mgr < 0x10000 || !BlockOk(b, mgr, 0xD4)) return;
  uint32_t idx = Rd(b, mgr + 12), lo = Rd(b, mgr + 0xCC), hi = Rd(b, mgr + 0xD0);
  if (lo < 0x10000 || hi < lo || idx >= (hi - lo) / 4) return;
  uint32_t e = Rd(b, lo + 4 * idx), s = e >= 0x10000 && BlockOk(b, e, 0x14) ? Rd(b, e + 0x10) : 0;
  size_t i = 0;
  for (; s >= 0x10000 && i + 1 < n && Rd8(b, s + (uint32_t)i); i++) out[i] = (char)Rd8(b, s + (uint32_t)i);
  out[i] = 0;
}
// a DLC enemy's module object (0 when it isn't readable)
uint32_t DllOf(uint8_t* b, uint32_t obj) {
  uint32_t d = Rd(b, obj + kDllObj);
  return d >= 0x10000 && BlockOk(b, d, 0x400) && BlockOk(b, d + kDllState, 0x80) ? d : 0;
}
// The DLC enemy an Enemy Maker copy is made from, when that one's own AI runs it, alone or beside a script (*script); else null. A copy with other colours only
// runs its base's module under a record name of its own: any name with a "runs" line (enemyruns.h), else the base's in other letters
// (DLL_fcskl). Every other one is known by its object (scriptenemy/dlccopy.h)
const char* CopiedFrom(uint8_t* b, uint32_t obj, const char* nm, int* script = nullptr) {  // (script: 1 beside its base's AI, 2 alone)
  const uint32_t d = Rd(b, obj) == kStandIn ? DllOf(b, obj) : 0, table = d ? Rd(b, d) : 0;
  const char* base = nullptr;
  uint32_t own = 0;
  int mode = 0;
  if (table && DlcCopyOf(d, Rd(b, table + 28), &base, &own, &mode)) {   // (+28: its think)
    if (script) *script = mode;
    return base;
  }
  const std::string module = d ? ModuleOf(nm) : std::string();
  for (int i = 0; d && i < kNumClasses; i++)
    if (kClasses[i].dll && same_letters(kClasses[i].name, module.c_str()) && strcmp(kClasses[i].name, nm)) return kClasses[i].name;
  return nullptr;
}
// the class of an object: its vtable the class's own; a DLC enemy by its placed name, a copy of one by its base's. (The
// proxy's Enemy Maker copies with settings have copied vtables, ep_copy_vtable; OpenHoD's keep their class's, clonesai.h)
int ClassOf(uint8_t* b, uint32_t obj, const char* nm) {
  uint32_t vt = Rd(b, obj);
  if (vt == kStandIn) {
    if (!DllOf(b, obj)) return -1;
    if (const char* base = CopiedFrom(b, obj, nm)) nm = base;
    for (int i = 0; i < kNumClasses; i++)
      if (kClasses[i].dll && !strcmp(kClasses[i].name, nm)) return i;
    return -1;
  }
  for (int i = 0; i < kNumClasses; i++) {
    if (kClasses[i].dll) continue;
    if (kClasses[i].vtable == vt) return i;
  }
  return -1;
}
// the live record of obj (-1: none, or a freed object's: the address reused), under g_lock
int FindRec(uint8_t* b, uint32_t obj) {
  const auto i = g_rec_of.find(obj);
  return i != g_rec_of.end() && EntityOf(b, g_rec[i->second].handle) == obj ? i->second : -1;
}
void ClearRecs() {  // (under g_lock)
  g_rec.clear(), g_rec_of.clear();
  g_sweep_at = 1;
  g_nrec.store(0);
}
// a record for obj, under g_lock: its own of before (the address reused), else a new one. The freed objects' records go
// when the list has doubled since they last went: it holds at most twice the live ones
Rec& NewRec(uint8_t* b, uint32_t obj) {
  const auto i = g_rec_of.find(obj);
  if (i != g_rec_of.end()) return g_rec[i->second] = Rec{};
  if (g_rec.size() >= g_sweep_at) {
    size_t n = 0;
    g_rec_of.clear();
    for (const Rec& r : g_rec)
      if (EntityOf(b, r.handle) == r.obj) {
        const Rec keep = r;
        g_rec_of[keep.obj] = static_cast<int>(n);
        g_rec[n++] = keep;
      }
    g_rec.resize(n);
    g_sweep_at = n ? 2 * n : 1;
  }
  g_rec_of[obj] = static_cast<int>(g_rec.size());
  g_rec.push_back(Rec{});
  g_nrec.store(static_cast<int>(g_rec.size()));
  return g_rec.back();
}

// ---- the class's own calls and turns
void Play(PPCContext& ctx, uint8_t* b, uint32_t obj, int anim) {  // (the first sprite of +260, the class's own call)
  if (anim < 0) return;
  uint32_t lo = Rd(b, obj + 264), hi = Rd(b, obj + 268);
  if (lo < 0x10000 || hi <= lo || hi - lo > 64 * 4) return;
  uint32_t spr = Rd(b, lo);
  if (spr < 0x10000 || !BlockOk(b, spr, 0x50) || Rd16(b, spr + 8) == (uint16_t)anim) return;
  const uint64_t a[5] = {spr, (uint64_t)anim, 1, 0, 1};
  const double t = 0.0;
  CallGame(ctx, b, kFnSetAnim, a, 5, nullptr, &t);
}
void Face(PPCContext& ctx, uint8_t* b, uint32_t obj, float tx, float ty) {
  // (the helper turns +260's first sprite through its vt+0x70: only a sprite whose vt+0x70 is the leaf the tools know)
  uint32_t lo = Rd(b, obj + 264), hi = Rd(b, obj + 268), spr = lo >= 0x10000 && hi > lo ? Rd(b, lo) : 0;
  uint32_t vt = spr >= 0x10000 ? Rd(b, spr) : 0;
  if (!vt || Rd(b, vt + 0x70) != kFnSpriteFlipLeaf) {
    if (Once(g_logged_face)) Log("enemy-paths: a sprite is not as read: that enemy is not turned");
    return;
  }
  uint8_t pt[8];  // (the point, as the guest reads it: two big-endian floats in the call's frame)
  const uint32_t x = __builtin_bswap32(Bits(tx)), y = __builtin_bswap32(Bits(ty));
  std::memcpy(pt, &x, 4), std::memcpy(pt + 4, &y, 4);
  const uint64_t a[2] = {obj, kArgData};
  CallGame(ctx, b, kFnFaceTo, a, 2, nullptr, nullptr, pt, sizeof pt);
}
// sprite i of +260 when its flip may be set (its vt+0x70 the flip leaf); 0: not
uint32_t FlipSprite(uint8_t* b, uint32_t obj, uint32_t i) {
  uint32_t lo = Rd(b, obj + 264), hi = Rd(b, obj + 268);
  if (lo < 0x10000 || hi <= lo || (hi - lo) % 4 || (hi - lo) / 4 > 64 || hi - lo < 4 * (i + 1)) return 0;
  uint32_t p = Rd(b, lo + 4 * i);
  if (p < 0x10000 || !BlockOk(b, p, 0x34)) return 0;
  uint32_t vt = Rd(b, p);
  return vt >= 0x10000 && BlockOk(b, vt + 0x70, 4) && Rd(b, vt + 0x70) == kFnSpriteFlipLeaf ? p : 0;
}
bool FlipsRight(uint8_t* b, uint32_t obj, const Class& c) {
  uint32_t p = FlipSprite(b, obj, 0);
  return p ? Rd(b, p + 0x30) == c.flip_r : true;
}
void FlipsFace(uint8_t* b, uint32_t obj, const Class& c, bool right) {
  uint32_t f = right ? c.flip_r : c.flip_l;
  bool any = false;
  for (uint32_t i = 0; i < 8; i++)
    if (c.flips_a >> i & 1)
      if (uint32_t p = FlipSprite(b, obj, i)) Wr(b, p + 0x30, f), any = true;
  if (any && c.xs_off && BlockOk(b, obj + c.xs_off, 4)) Wr(b, obj + c.xs_off, f);
  if (!any && Once(g_logged_face)) Log("enemy-paths: a sprite is not as read: that enemy is not turned");
}
// a DLC enemy's parts (begin, count; at most 16)
int DllParts(uint8_t* b, uint32_t d, uint32_t* first) {
  uint32_t lo = Rd(b, d + 696), hi = Rd(b, d + 700);
  if (lo < 0x10000 || hi <= lo || (hi - lo) % 132 || (hi - lo) / 132 > 16 || !BlockOk(b, lo, hi - lo)) return 0;
  return *first = lo, (int)((hi - lo) / 132);
}
bool DllRight(uint8_t* b, uint32_t d, const Class& c) {
  if (c.side_off) return Rdf(b, d + c.side_off) > 0.f;
  uint32_t p;
  return DllParts(b, d, &p) ? Rd(b, p + 48) == c.flip_r : true;
}
void DllFace(uint8_t* b, uint32_t d, const Class& c, bool right) {
  uint32_t p;
  int n = DllParts(b, d, &p);
  for (int i = 0; i < n; i++) Wr(b, p + 132 * i + 48, right ? c.flip_r : c.flip_l);
  if (c.side_off) Wrf(b, d + c.side_off, right ? 1.f : -1.f);
  if (c.probe_x || c.probe_y) {
    Wrf(b, d + 568, static_cast<float>(right ? c.probe_x : -c.probe_x)), Wrf(b, d + 572, static_cast<float>(c.probe_y));
    Wr8(b, d + 616, 1);
  }
  if (c.part_s178 && n) Wr8(b, p + 104, 0xFF), Wr8(b, p + 105, 0xFF);
}
// Its walk and stand pictures now
struct Pics {
  int walk, stand;
};
Pics PicsOf(uint8_t* b, uint32_t d, const Class& c) {
  return c.alt_off && !Rd8(b, d + c.alt_off) ? Pics{c.alt_walk, c.alt_stand} : Pics{c.walk_anim, c.stand_anim};
}
// Its own walk (velocity at `at`) goes the way it faces: turned by the path, it would set out backwards when that lets go
void WalkTurned(uint8_t* b, uint32_t at, bool right) {
  const float v = Rdf(b, at);
  if (std::isfinite(v) && v != 0.f && (v > 0.f) != right) Wrf(b, at, -v);
}
// part 0's animation, as the library's SetAnim stores it (looped, speed 1)
void DllPlay(uint8_t* b, uint32_t d, int anim) {
  uint32_t p;
  if (anim < 0 || !DllParts(b, d, &p) || Rd(b, p) == (uint32_t)anim) return;
  Wrf(b, p + 84, 0.f);  // (from its start)
  Wr(b, p, (uint32_t)anim);
  Wr8(b, p + 43, 1);
  Wr8(b, p + 40, 0);
  Wr8(b, p + 28, 1);
}

// The same picture as it was, where its think has just asked for another one: that request is taken back, so it doesn't restart
void DllKeep(uint8_t* b, uint32_t d, int anim) {
  uint32_t p;
  if (anim < 0 || !DllParts(b, d, &p) || Rd(b, p) == (uint32_t)anim) return;
  Wr(b, p, (uint32_t)anim);
  Wr8(b, p + 43, 1);
  Wr8(b, p + 28, 0);
}

bool LoadText(const std::string& text) {
  char why[200];
  g_ok = false;
  ClearRecs();
  g_stage[0] = 0;
  if (!parse(text, g_t, why, sizeof why, &LogLine)) {
    Log("kinds: enemy_paths off (enemy_paths.txt %s)", why);
    return false;
  }
  Log("kinds: enemy_paths on (%zu placements on %zu paths)", g_t.rows.size(), g_t.paths.size());
  return g_ok = true;
}

}  // namespace

// ---- boot and the stage
bool PathsBoot() {
  g_boot_lock.lock();
  if (!g_loaded) {
    g_loaded = true;
    if (Named("enemy-paths")) {  // (the hub's Spec::when: a feature not named is not booted, and says nothing)
      std::string text;
      int r = KindText(text);
      if (r == 0) Log("kinds: enemy_paths off (no enemy_paths.txt)");
      else if (r < 0) Log("kinds: enemy_paths off (enemy_paths.txt can't be read)");
      else LoadText(text);
    }
  }
  bool ok = g_ok;
  g_boot_lock.unlock();
  return ok;
}
bool PathsOn() { return g_ok; }

void PathsStageEnter(uint8_t* /*base*/) {
  if (!g_ok) return;
  g_lock.lock();
  ClearRecs();
  g_stage[0] = 0;
  g_lock.unlock();
}

// ---- the spawn (sub_8224C478 returned handle; name, x, y its r3, r4, r5): a placement matching a row of the running
// stage (this difficulty) is recorded, when its class is one a path may move
void PathBind(PPCContext& /*ctx*/, uint8_t* b, uint32_t np, int32_t x, int32_t y, uint32_t h) {
  if (!h || !g_ok) return;
  char nm[17] = {};
  for (int i = 0; i < 16 && np >= 0x10000; i++) {
    nm[i] = (char)Rd8(b, np + (uint32_t)i);
    if (!nm[i]) break;
  }
  char st[32];
  StageName(b, st, sizeof st);
  if (!st[0]) return;
  int diff = Rd8(b, kDifficulty);
  g_lock.lock();
  if (strcmp(st, g_stage)) {  // (another stage: the records of the one before go)
    snprintf(g_stage, sizeof g_stage, "%s", st);
    ClearRecs();
  }
  int hit = -1;
  uint32_t obj = 0;
  const char* copied = nullptr;  // (a copy of a DLC enemy: its row is "<that enemy>.*", its own record name says nothing)
  bool looked = false;
  int script = 0;
  for (uint32_t i : g_t.rows_of.Of(st)) {
    const Row& r = g_t.rows[i];
    if (r.px != x || r.py != y || (r.diff >= 0 && r.diff != diff)) continue;
    if (!looked) obj = EntityOf(b, h), copied = obj ? CopiedFrom(b, obj, nm, &script) : nullptr, looked = true;
    if (copied ? copy_row_of(r.name, copied) || !strcmp(r.name, "*") : name_match(r.name, nm)) {
      hit = static_cast<int>(i);
      break;
    }
  }
  if (hit < 0) obj = 0;
  int cls = obj ? ClassOf(b, obj, nm) : -1;
  if (cls >= 0 && !row_class_is(g_t.rows[hit].name, cls)) cls = -1;  // (a ".*" row: only its own class's copies)
  bool boss = obj && Rd8(b, obj + 0xEC);  // (made a boss, the boss byte: its room, intro and music)
  if (boss) cls = -1;
  if (cls >= 0 && kClasses[cls].dll && kClasses[cls].gate_off && Rd8(b, Rd(b, obj + kDllObj) + kClasses[cls].gate_off))
    cls = -1;  // (a form a path doesn't take: the Phantom Bat's Giant)
  // AI-only (PathStep): a copy whose AI replaces its class's, a copy with an AI on a class the hook has no row for, or
  // a scripted enemy's "*" row; never a boss. (An Enemy Maker copy's AI mode: base clones' own AI in source,
  // clonesai.h; the offline test has none)
#if defined(HOD_PATHS_TEST)
  const int mode = -1;
#else
  const int mode = obj ? ::hod::clonesai::CopyMode(nm) : -1;
#endif
  bool ai = obj && !boss &&
            ((cls >= 0 && (mode == 2 || script == 2)) || (cls < 0 && (mode >= 1 || script >= 1 || (hit >= 0 && !strcmp(g_t.rows[hit].name, "*")))));
  if (hit >= 0 && (cls >= 0 || ai)) {
    const Path& p = g_t.paths[g_t.rows[hit].path];
    Rec& rc = NewRec(b, obj);
    rc.handle = h, rc.obj = obj, rc.cls = cls, rc.path = g_t.rows[hit].path, rc.dir = 1, rc.best = 1e30f, rc.ai = ai;
    rc.dt = kFrameDt, rc.scripted = script == 1 && !ai;
    rc.dll = Rd(b, obj) == kStandIn ? DllOf(b, obj) : 0;
    // (it sets out for the point nearest its spawn; an AI-only one by x and y, its kind not known here. The object's
    // position floats are still 0 at the spawn's end: the spawn's own point then, as lr_mem.h EnemyPoint)
    float bx = Rdf(b, obj + 88), by = Rdf(b, obj + 92), bd = 1e30f;
    if (bx == 0.f && by == 0.f) bx = static_cast<float>(x), by = static_cast<float>(y);
    for (int i = 0; i < p.n; i++) {
      bool fy = ai || kClasses[cls].flyer;
      float d = (p.x[i] - bx) * (p.x[i] - bx) + (fy ? (p.y[i] - by) * (p.y[i] - by) : 0.f);
      if (d < bd) bd = d, rc.wp = i;
    }
  }
  g_lock.unlock();
  if (boss && Once(g_logged_boss))
    Log("enemy-paths: %s: placement %s (%d, %d) is a boss (its boss byte): left alone", st, nm, (int)x, (int)y);
  else if (hit >= 0 && cls < 0 && !ai && Once(g_logged_class))
    Log("enemy-paths: %s: placement %s (%d, %d) has a path, but its class can't be moved along one: left alone", st,
        nm, (int)x, (int)y);
  if (hit >= 0 && (cls >= 0 || ai) && Once(g_logged_rec))
    Log("enemy-paths: %s: placement %s (%d, %d) recorded on path %d (%s)", st, nm, (int)x, (int)y,
        g_t.paths[g_t.rows[hit].path].id, ai ? "its own AI or script moves it" : kClasses[cls].name);
}

// ---- the integrate (sub_82241F10 at its first instruction: r3 the object, f1 dt): a recorded object whose class is
// idle moves by the path's velocity; every other object by its own +128 / +132
PathVel PathIntegrate(PPCContext& ctx, uint8_t* b, uint32_t obj, double dt) {
  // (the stock answer, loaded as the game's code loads it; read last, after any of the class's own calls)
  auto stock = [&]() { return PathVel{Rd(b, obj + 128), Rd(b, obj + 132)}; };
  if (!g_ok || !g_nrec.load()) return stock();  // (nothing recorded)
  g_lock.lock();
  int s = FindRec(b, obj);
  if (s < 0) {  // (not ours, or freed and the address reused)
    g_lock.unlock();
    return stock();
  }
  Rec& r = g_rec[s];
  r.dt = frame_dt(dt);  // (every frame, AI-only ones too: PathStep's timers run on it)
  r.on_path = false;    // (set again below when the path moves it)
  r.stepped = false;
  if (r.ai) {
    g_lock.unlock();
    return stock();
  }
  const Class& c = kClasses[r.cls];
  const Path& p = g_t.paths[r.path];
  uint32_t dm = c.dll ? DllOf(b, obj) : 0;
  if (c.dll && (!dm || (c.gate_off && Rd8(b, dm + c.gate_off)))) {  // (its module object gone, or a form a path
    // doesn't take set after its spawn: not steered)
    g_lock.unlock();
    return stock();
  }
  uint32_t state = Rd(b, (c.dll ? dm : obj) + c.state_off);
  bool alive = !Rd8(b, obj + 466);
  // (a fall on its way is no wake: the path's velocity goes on, its own code shows the fall and ends it)
  const bool falls = c.fall_state && state == c.fall_state && r.seen_idle && !r.woke && !r.done && !r.ai_moved;
  bool idle_state = c.fn_idle ? state == c.fn_idle : falls || (state < 32 && (c.idle >> state & 1));
  bool idle = alive && !(c.flag_off && Rd8(b, obj + c.flag_off)) && !(c.aware_off && Rd8(b, dm + c.aware_off)) && idle_state;
  // (not active yet, before the stage starts: it can't move, and the record stands still too. Its stuck timer would send it
  // to another point, a different one on each PC online)
  if (!Rd8(b, obj + 279)) {
    r.seen_idle = r.seen_idle || idle;
    g_lock.unlock();
    return stock();
  }
  if (c.dll && c.hop_state) {
    r.hop_way = 0;
    r.hop_secs += r.dt, r.rest += r.dt;
    if (r.hopping && c.hit_off && Rd8(b, dm + c.hit_off)) r.hop_hit = true;
  }
  if (c.hop_state && r.hopping) {
    if (alive && state == c.hop_state) {  // (its own hop, started for the path: the game's code runs it)
      if (c.dll && !r.ai_moved) r.on_path = true, r.mvx = r.mvy = 0.f;
      g_lock.unlock();
      return stock();
    }
    r.hopping = false;  // (the hop is over: how far it went, for the next arrival)
    r.rest = 0.f;
    if (!c.dll) {
      float len = fabsf(Rdf(b, obj + 88) - r.hop_x0);
      if (idle && std::isfinite(len) && len > 4.f && len < 400.f) r.hop_len = r.hop_len > 0.f ? (r.hop_len + len) / 2 : len;
    }
  }
  if (!idle && !r.seen_idle) {  // (a class's one-frame start state, e.g. the Minotaur's 0: not a wake)
    g_lock.unlock();
    return stock();
  }
  if (!idle) {
    bool first = !r.woke;
    r.woke = true;
    r.owed = 0.f;
    r.walking = false;  // (its own wake plays its own animation: nothing is put back)
    r.pic = 0;
    // (a class with its own sight test, awake for good by its flag: lost for kLoseSecs with Resume on -> the flag
    // cleared between its moves, so it is idle again and back on its path)
    bool watch = alive && c.fn_sight && c.flag_off && p.resume && !r.done && !r.ai_moved;
    const uint32_t handle = r.handle;
    g_lock.unlock();
    if (first && Once(g_logged_wake))
      Log("enemy-paths: a %s left its idle state (%u): the game's own AI has it now", c.name, (unsigned)state);
    if (watch) {
      const uint64_t a[1] = {obj};
      uint64_t seen = 1;
      bool ok = CallGame(ctx, b, c.fn_sight, a, 1, &seen);
      bool cleared = false;
      g_lock.lock();
      int s2 = EntityOf(b, handle) == obj ? FindRec(b, obj) : -1;
      if (s2 >= 0 && ok) {
        Rec& q = g_rec[s2];
        q.lost = (seen & 0xFF) ? 0.f : q.lost + q.dt;
        if (q.lost >= kLoseSecs - 1e-4f && idle_state && Rd8(b, obj + c.flag_off)) {
          Wr8(b, obj + c.flag_off, 0);
          q.lost = 0, cleared = true;
        }
      }
      g_lock.unlock();
      if (cleared && Once(g_logged_lost))
        Log("enemy-paths: a %s lost the player for %d s: back to its path", c.name, (int)kLoseSecs);
    }
    return stock();
  }
  r.seen_idle = true;
  if (r.done && c.own_walk && !r.woke) {  // (its path is over: it stands there, where its own walk would take it away)
    r.walking = false;
    r.on_path = r.stepped = true, r.mvx = r.mvy = r.step_vx = 0.f;
    g_lock.unlock();
    return PathVel{0, c.flyer ? 0 : Rd(b, obj + 132)};
  }
  if (r.done || r.ai_moved || (r.woke && (!p.resume || c.no_resume))) {
    // (a path walked once that ended at an obstacle: it was still walking)
    const bool stand = r.done && r.walking && !r.ai_moved && !r.woke;
    r.walking = r.walking && !stand;
    g_lock.unlock();
    if (stand && c.dll) DllPlay(b, dm, PicsOf(b, dm, c).stand);
    else if (stand) Play(ctx, b, obj, c.stand_anim);
    return stock();
  }
  if (r.woke) r.woke = false, r.best = 1e30f, r.stuck = 0, r.tries = 0, r.lost = 0;  // (idle again: back on the path)
  if (c.hop_state) {  // (no velocity: its own hop, started at its idle loop's end as its own idle starts one)
    float hx = Rdf(b, obj + 88), hy = Rdf(b, obj + 92), hvx, hvy, htx, hty;
    if (!std::isfinite(hx) || !std::isfinite(hy)) {
      g_lock.unlock();
      return stock();
    }
    int k = step(r, p, hx, hy, false, p.speed, &hvx, &hvy, &htx, &hty, c.dll ? kHopNear : hop_arrive(r), false);
    if (c.dll) {  // (begun after its think: PathAfterThink)
      r.on_path = true, r.mvx = r.mvy = 0.f;
      const float d = fabsf(htx - hx);
      if (k == 1 && hop_rested(r, p) && hop_tried(r, p, d, true)) {
        r.hop_way = htx > hx ? 1 : -1, r.hop_part = hop_part(d, c.hop_px);
        r.hop_len = r.hop_part * c.hop_px;
      }
      g_lock.unlock();
      return stock();
    }
    uint32_t lo = Rd(b, obj + 264), spr = lo >= 0x10000 ? Rd(b, lo) : 0;
    bool loop_end = spr >= 0x10000 && BlockOk(b, spr, 0x50) && !Rd8(b, spr + 74);
    const uint32_t handle = r.handle;
    g_lock.unlock();
    if (k == 1 && loop_end) {
      // (facing away: turned now and the hop waits for the next loop's end, since its side and its room test read
      // the sprite's flip as its next think finds it)
      if (fabsf(htx - hx) > 1.f && (htx > hx) != (Rdf(b, obj + 120) > 0.f)) {
        Face(ctx, b, obj, htx, hy);
      } else {
        const uint64_t a[2] = {obj, 1};
        uint64_t room = 0;
        bool ok = CallGame(ctx, b, c.fn_room, a, 2, &room);
        bool go = false;
        g_lock.lock();
        int s2 = EntityOf(b, handle) == obj ? FindRec(b, obj) : -1;
        if (s2 >= 0 && ok && hop_tried(g_rec[s2], p, fabsf(htx - hx), (room & 0xFF) != 0)) {
          Rec& q = g_rec[s2];
          Wr(b, obj + c.state_off, c.hop_state);
          Wr(b, obj + c.step_off, 0);
          q.hopping = true, q.hop_x0 = hx, go = true;
        }
        g_lock.unlock();
        if (go && Once(g_logged_hop)) Log("enemy-paths: a %s hops along its path (its own hop)", c.name);
      }
    }
    return stock();
  }
  float x = Rdf(b, obj + 88), y = Rdf(b, obj + 92), vx, vy, tx, ty;
  int k = step(r, p, x, y, c.flyer, p.speed, &vx, &vy, &tx, &ty, arrive_at(r, p.speed));
  bool moving = k == 1, turn = false;
  r.on_path = !r.done, r.mvx = vx, r.mvy = vy;
  if (moving) {  // (online: a copy behind or ahead of its owner's makes that up)
    const float f = catch_up(r, p.speed);
    vx *= f, vy *= f;
  }
  int anim = -1;
  const Pics pics = c.dll ? PicsOf(b, dm, c) : Pics{c.walk_anim, c.stand_anim};
  if (moving) {
    // (turned only when it faces away: +120 > 0 is facing right, as the face helper writes it; a DLC enemy by its own,
    // a flips class by its first sprite's flip)
    bool right = c.dll ? DllRight(b, dm, c) : c.flips_a ? FlipsRight(b, obj, c) : Rdf(b, obj + 120) > 0.f;
    bool can = c.dll ? c.part_turn : c.flips_a ? true : c.face;
    turn = can && fabsf(tx - x) > 1.f && (tx > x) != right;
    if (fabsf(tx - x) > 1.f) r.side = tx > x ? 1 : -1;
    if (!r.walking) anim = pics.walk, r.walking = true;
  } else {
    anim = r.walking ? pics.stand : -1, r.walking = false;
  }
  if (falls) turn = false, anim = -1, r.walking = false;   // (its walk picture again once it has landed)
  const uint32_t handle = r.handle;
  const int wp = r.wp, npts = p.n;
  r.stepped = !c.flyer, r.step_vx = vx;
  g_lock.unlock();
  if (c.dll) {
    if (turn) WalkTurned(b, obj + 128, tx > x);   // (the turn itself after its think: PathAfterThink)
    DllPlay(b, dm, anim);
  } else {
    if (turn) {
      if (c.flips_a) FlipsFace(b, obj, c, tx > x);
      else Face(ctx, b, obj, tx, c.flyer ? ty : y);
    }
    Play(ctx, b, obj, anim);
  }
  // (the path's velocity for this step: x always, y for a flyer; a walker's vy is its own. A rest_vy flyer rests as if
  // landed: its own vy 0, which the collision after the step sees, as the proxy's restore to 0 left it)
  PathVel pv{Bits(vx), c.flyer ? Bits(vy) : Rd(b, obj + 132)};
  if (c.flyer && c.rest_vy && EntityOf(b, handle) == obj) Wr(b, obj + 132, 0);
  if (moving && Once(g_logged_move)) Log("enemy-paths: a %s walks its path (to point %d of %d)", c.name, wp + 1, npts);
  return pv;
}

// ---- after a DLC enemy's think, before the game takes over what its module says (sub_822555B8: r3 the stand-in): one that
// walks and turns by itself while idle is turned back the way its path goes, so that nothing of it is drawn or kept. And its
// walk picture again, where its think put the standing one in its place (as it begins its idle state)
// A DLC hopper after its think: a hop for the path begins (hop_way), and one that has landed sits again instead of going on to its
// fight, where it looks for a player itself. (g_lock held; plain writes)
void DllHop(uint8_t* b, uint32_t obj, Rec& r) {
  const Class& c = kClasses[r.cls];
  const uint32_t d = DllOf(b, obj), state = d ? Rd(b, d + c.state_off) : 32;
  const int way = std::exchange(r.hop_way, static_cast<int8_t>(0));
  if (r.ai_moved || state >= 32 || Rd8(b, obj + 466)) return;
  if (r.hopping) {
    if (state == c.hop_state && r.hop_part > 0.f && Rd8(b, d + c.step_off))   // (its entry has just set its speed)
      Wrf(b, d + 172, Rdf(b, d + 172) * std::exchange(r.hop_part, 0.f));
    if (state != c.land_state || r.hop_hit) return;
    Wr(b, d + c.state_off, 0), Wr8(b, d + c.step_off, 0), Wrf(b, d + 172, 0.f);
    if (c.keep_off) Wr8(b, d + c.keep_off, 0);
    if (c.after_off) Wr8(b, d + c.after_off, 0);
    return;
  }
  if (!way || !(c.idle >> state & 1)) return;  // (or it has just noticed someone)
  uint32_t part;
  if (!DllParts(b, d, &part)) return;
  DllFace(b, d, c, way > 0);
  Wr(b, d + c.state_off, c.hop_state);
  if (c.hop_anim >= 0) {
    Wrf(b, d + 172, static_cast<float>(way * c.hop_vx) * std::exchange(r.hop_part, 0.f)), Wrf(b, d + 176, c.hop_vy);
    Wr(b, part, static_cast<uint32_t>(c.hop_anim)), Wrf(b, part + 84, 0.f);
    Wr8(b, part + 43, 0), Wr8(b, part + 40, 0), Wr8(b, part + 28, 1);
    Wr8(b, d + 553, 0);
  } else if (c.keep_off) {
    Wr8(b, d + c.keep_off, 1);
  }
  Wr8(b, d + c.step_off, c.hop_anim >= 0);  // (its entry done, or still to do)
  r.hopping = true, r.hop_hit = false, r.hop_x0 = Rdf(b, obj + 88), r.hop_secs = 0.f;
  if (Once(g_logged_hop)) Log("enemy-paths: a %s hops along its path (its own hop)", c.name);
}
void PathAfterThink(uint8_t* b, uint32_t obj) {
  if (!g_ok || !g_nrec.load()) return;
  int cls = -1, side = 0;
  bool walking = false, taken = false;
  {
    std::lock_guard<std::mutex> l(g_lock);
    const int s = FindRec(b, obj);
    if (s < 0 || g_rec[s].ai || g_rec[s].cls < 0 || !kClasses[g_rec[s].cls].dll) return;
    Rec& r = g_rec[s];
    if (r.scripted && !r.ai_moved && DlcCopyMoves(DllOf(b, obj))) r.ai_moved = taken = true, r.on_path = r.stepped = false;
    // (its fight is written without the game's gravity: off once it is awake and on the floor. Here, before the game takes over
    // what its module says: at any other time the next push would write the old value back. A copy's script that turned the
    // gravity on says so once: it stays on then)
    if (r.grounded) {
      const Class& g = kClasses[r.cls];
      const uint32_t d = DllOf(b, obj), state = d ? Rd(b, d + g.state_off) : 32;
      const bool led = r.on_path && state < 32 && (g.idle >> state & 1) && !(g.aware_off && Rd8(b, d + g.aware_off));
      if (d && !led && !Rd8(b, d + 67)) {
        if (!(r.scripted && DlcCopyFalls(d))) Wr8(b, d + 553, 0);
        r.grounded = false;
      }
    }
    if (!taken && kClasses[r.cls].hop_state) {
      DllHop(b, obj, r);
      return;
    }
    if (!taken && !r.on_path) return;
    cls = r.cls, side = r.side, walking = r.walking;
  }
  if (taken) {
    if (Once(g_logged_ai)) Log("enemy-paths: an Enemy Maker copy's AI moved it: its AI has it now, the path lets go");
    return;
  }
  const Class& c = kClasses[cls];
  const uint32_t d = DllOf(b, obj), state = d ? Rd(b, d + c.state_off) : 32;
  if (state >= 32 || !(c.idle >> state & 1) || (c.aware_off && Rd8(b, d + c.aware_off)) || Rd8(b, obj + 466)) return;  // (it has just noticed someone)
  const Pics pics = PicsOf(b, d, c);
  uint32_t part;
  if (c.keep_pic) {
    const int pic = walking ? pics.walk : pics.stand;
    std::unique_lock<std::mutex> l(g_lock);
    const int s = FindRec(b, obj);
    const bool same = s >= 0 && g_rec[s].pic == pic + 1;
    if (s >= 0) g_rec[s].pic = static_cast<int16_t>(pic + 1);
    l.unlock();
    same ? DllKeep(b, d, pic) : DllPlay(b, d, pic);
  }
  else if (walking && pics.walk >= 0 && DllParts(b, d, &part) && Rd(b, part) == (uint32_t)pics.stand) DllPlay(b, d, pics.walk);
  if (c.home) Wr8(b, d + 543, Rd8(b, d + 545));
  if (c.start_off) Wr(b, d + c.start_off, Rd(b, obj + 88));
  if (c.start_y_off) Wr(b, d + c.start_y_off, Rd(b, obj + 92));
  if (c.heights_off) Wr(b, d + c.heights_off, Rd(b, obj + 92)), Wr(b, d + c.heights_off + 4, Rd(b, obj + 92));
  if (c.ground && !Rd8(b, d + 553)) {
    Wr8(b, d + 553, 1);
    std::lock_guard<std::mutex> l(g_lock);
    if (const int s = FindRec(b, obj); s >= 0) g_rec[s].grounded = true;
  }
  if (!side) return;
  // (its turn, here and in every frame: before each think the game writes its sprite's flip over the parts' +48, so the one the
  // position step wrote is gone by now and only the side is left. What stands here after the think, the sprite takes over)
  if (c.part_turn && DllParts(b, d, &part) &&
      (DllRight(b, d, c) != (side > 0) || Rd(b, part + 48) != (side > 0 ? c.flip_r : c.flip_l)))
    DllFace(b, d, c, side > 0);
  if (!c.own_walk) return;
  WalkTurned(b, d + 172, side > 0);
}
// ---- after a base-game walker's think, before its collision: one that turns by itself while idle (the Axe Knight every 5 s and at what
// it takes for a wall or a ledge) looks and walks the path's way again
void PathFaces(PPCContext& ctx, uint8_t* b, uint32_t obj) {
  if (!g_ok || !g_nrec.load()) return;
  int cls = -1, side = 0;
  {
    std::lock_guard<std::mutex> l(g_lock);
    const int s = FindRec(b, obj);
    if (s < 0 || !g_rec[s].on_path || g_rec[s].cls < 0) return;
    cls = g_rec[s].cls, side = g_rec[s].side;
  }
  const Class& c = kClasses[cls];
  if (!side || c.dll || c.flyer || !c.face) return;
  const uint32_t state = Rd(b, obj + c.state_off);
  if (state >= 32 || !(c.idle >> state & 1) || (c.flag_off && Rd8(b, obj + c.flag_off)) || Rd8(b, obj + 466)) return;  // (it has just noticed someone)
  const bool right = side > 0;
  if (c.walk_side) Wrf(b, obj + c.walk_side, right ? 1.f : -1.f), WalkTurned(b, obj + 128, right);
  const uint32_t sprite = FlipSprite(b, obj, 0);
  if ((Rdf(b, obj + 120) > 0.f) != right || (sprite && Rd(b, sprite + 0x30) != (right ? 2u : 0u)))
    Face(ctx, b, obj, Rdf(b, obj + 88) + (right ? 16.f : -16.f), Rdf(b, obj + 92));
}
// ---- around the collision (sub_82243EA8: r3 the object): it looks for walls on the side +128 points to and follows a slope
// by it, so a walker on a path needs the velocity it was just moved by there. The class's own is put back after it
bool PathCollides(uint8_t* b, uint32_t obj, uint32_t* own) {
  if (!g_ok || !g_nrec.load()) return false;
  float vx = 0.f;
  {
    std::lock_guard<std::mutex> l(g_lock);
    const int s = FindRec(b, obj);
    if (s < 0 || !g_rec[s].stepped) return false;
    vx = g_rec[s].step_vx;
  }
  *own = Rd(b, obj + 128);
  Wrf(b, obj + 128, vx);
  return true;
}
void PathCollided(uint8_t* b, uint32_t obj, uint32_t own) { Wr(b, obj + 128, own); }

// ---- online's asks
bool PathMotion(uint32_t obj, uint32_t handle, PathMove* out) {
  if (!g_ok || !g_nrec.load()) return false;
  std::lock_guard<std::mutex> l(g_lock);
  const auto i = g_rec_of.find(obj);
  if (i == g_rec_of.end() || g_rec[i->second].handle != handle) return false;
  const Rec& r = g_rec[i->second];
  if (!r.on_path || r.ai || r.ai_moved || r.cls < 0) return false;
  out->vx = r.mvx, out->vy = r.mvy;
  out->flyer = kClasses[r.cls].flyer;
  out->hops = kClasses[r.cls].hop_state != 0;
  out->speed = g_t.paths[r.path].speed;
  out->made_up = r.made_up, out->owed = r.owed;
  return true;
}
void PathCatchUp(uint32_t obj, uint32_t handle, float px) {
  if (!g_nrec.load() || !std::isfinite(px)) return;
  std::lock_guard<std::mutex> l(g_lock);
  const auto i = g_rec_of.find(obj);
  if (i != g_rec_of.end() && g_rec[i->second].handle == handle) g_rec[i->second].owed = px;
}

int PathTurn(uint32_t obj, uint32_t handle, float x, float y, float vx, float vy) {
  if (!g_nrec.load() || !std::isfinite(x) || !std::isfinite(y) || !std::isfinite(vx) || !std::isfinite(vy)) return 0;
  std::lock_guard<std::mutex> l(g_lock);
  const auto i = g_rec_of.find(obj);
  if (i == g_rec_of.end() || g_rec[i->second].handle != handle) return 0;
  Rec& r = g_rec[i->second];
  if (!r.on_path || r.ai || r.ai_moved || r.cls < 0) return 0;
  return turn_to(r, g_t.paths[r.path], kClasses[r.cls].flyer, x, y, vx, vy);
}
bool PathPull(uint32_t obj, uint32_t handle, float x, float y, float cap, float* dx, float* dy) {
  if (!g_nrec.load() || !std::isfinite(x) || !std::isfinite(y)) return false;
  std::lock_guard<std::mutex> l(g_lock);
  const auto i = g_rec_of.find(obj);
  if (i == g_rec_of.end() || g_rec[i->second].handle != handle) return false;
  Rec& r = g_rec[i->second];
  const float v = std::hypot(r.mvx, r.mvy);
  if (r.ai || r.ai_moved || r.cls < 0 || !(v > 0.f)) return false;  // (v 0: it waits at a point)
  const Path& p = g_t.paths[r.path];
  const float d = std::hypot(p.x[r.wp] - x, kClasses[r.cls].flyer ? p.y[r.wp] - y : 0.f);
  const float part = pull(r, p.speed, d, cap);
  if (!(part > 0.f)) return false;
  *dx = r.mvx / v * part, *dy = r.mvy / v * part;
  return true;
}

// ---- the behaviour host's asks (the proxy's path_step / path_has / path_anim / note_ai_moved)
void PathAiMoved(uint32_t obj) {
  if (!g_nrec.load()) return;
  bool first = false;
  g_lock.lock();
  const auto i = g_rec_of.find(obj);
  if (i != g_rec_of.end() && !g_rec[i->second].ai_moved) g_rec[i->second].ai_moved = true, first = true;
  g_lock.unlock();
  if (first && Once(g_logged_ai)) Log("enemy-paths: an Enemy Maker copy's AI moved it: its AI has it now, the path lets go");
}
int PathStep(uint8_t* b, uint32_t obj, double speed, bool fly, double* vx, double* vy) {
  *vx = *vy = 0;
  if (!g_nrec.load()) return -1;
  g_lock.lock();
  int s = FindRec(b, obj);
  if (s < 0) {
    g_lock.unlock();
    return -1;
  }
  Rec& r = g_rec[s];
  const Path& p = g_t.paths[r.path];
  float x = Rdf(b, obj + 88), y = Rdf(b, obj + 92), fvx = 0.f, fvy = 0.f, tx, ty;
  float sp = speed > 0 && speed <= 4800 ? (float)speed : p.speed;
  int k = std::isfinite(x) && std::isfinite(y) ? step(r, p, x, y, fly, sp, &fvx, &fvy, &tx, &ty) : 0;
  const int wp = r.wp, npts = p.n;
  g_lock.unlock();
  if (k == 1) *vx = fvx, *vy = fvy;
  if (k == 1 && Once(g_logged_step))
    Log("enemy-paths: an enemy's own AI or script walks its path (to point %d of %d)", wp + 1, npts);
  return k;
}
int PathHas(uint8_t* b, uint32_t obj) {
  if (!g_nrec.load()) return 0;
  g_lock.lock();
  int s = FindRec(b, obj);
  g_lock.unlock();
  return s >= 0 ? 1 : 0;
}
// The enemy a DLC enemy's module object belongs to, when it is on a path (0: none)
uint32_t OfModule(uint8_t* b, uint32_t module) {
  if (!module || !g_nrec.load()) return 0;
  std::lock_guard<std::mutex> l(g_lock);
  for (const Rec& r : g_rec)
    if (r.dll == module && EntityOf(b, r.handle) == r.obj && DllOf(b, r.obj) == module) return r.obj;
  return 0;
}
int DllPathStep(uint8_t* b, uint32_t module, double speed, bool fly, double* vx, double* vy) {
  *vx = *vy = 0;
  const uint32_t obj = OfModule(b, module);
  return obj ? PathStep(b, obj, speed, fly, vx, vy) : -1;
}
int DllPathHas(uint8_t* b, uint32_t module) { return OfModule(b, module) != 0; }
// (its class's walk while it moves and shows its stand, and the other way round, as PathAnim)
int DllPathAnim(uint8_t* b, uint32_t module, int k) {
  const uint32_t obj = k < 0 ? 0 : OfModule(b, module);
  if (!obj) return -1;
  g_lock.lock();
  const int s = FindRec(b, obj), cls = s >= 0 ? g_rec[s].cls : -1;
  g_lock.unlock();
  uint32_t part;
  if (cls < 0 || !kClasses[cls].dll || !DllParts(b, module, &part)) return -1;
  const Pics pics = PicsOf(b, module, kClasses[cls]);
  if (pics.walk < 0 || pics.stand < 0 || pics.walk == pics.stand) return -1;
  const int shown = static_cast<int>(Rd(b, part));
  return k == 1 ? (shown == pics.stand ? pics.walk : -1) : (shown == pics.walk ? pics.stand : -1);
}
int PathAnim(uint8_t* b, uint32_t obj, int k) {
  if (k < 0 || !g_nrec.load()) return -1;
  g_lock.lock();
  int s = FindRec(b, obj), cls = s >= 0 ? g_rec[s].cls : -1;
  bool ai = s >= 0 && g_rec[s].ai;
  g_lock.unlock();
  if (cls < 0) return -1;
  const Class& c = kClasses[cls];
  if (c.dll || c.hop_state || c.walk_anim < 0 || c.stand_anim < 0 || c.walk_anim == c.stand_anim) return -1;
  if (!ai) {  // (an "extend" copy: its own think runs; only in its idle state)
    uint32_t st = Rd(b, obj + c.state_off);
    if (!(c.fn_idle ? st == c.fn_idle : st < 32 && (c.idle >> st & 1))) return -1;
  }
  uint32_t lo = Rd(b, obj + 264), hi = Rd(b, obj + 268);
  if (lo < 0x10000 || hi <= lo || hi - lo > 64 * 4) return -1;
  uint32_t spr = Rd(b, lo);
  if (spr < 0x10000 || !BlockOk(b, spr, 0x50)) return -1;
  int cur = Rd16(b, spr + 8);
  if (k == 1) return cur == c.stand_anim ? c.walk_anim : -1;
  return cur == c.walk_anim ? c.stand_anim : -1;
}

#if defined(HOD_PATHS_TEST)
bool PathsLoadForTest(const std::string& text) { return LoadText(text); }
void PathsResetBootForTest() { g_loaded = g_ok = false, ClearRecs(), g_stage[0] = 0; }
int PathsRecCountForTest() { return g_nrec.load(); }
paths::Rec& PathsRecForTest(int i) { return g_rec[i]; }
#endif

}  // namespace hod::levelrules
