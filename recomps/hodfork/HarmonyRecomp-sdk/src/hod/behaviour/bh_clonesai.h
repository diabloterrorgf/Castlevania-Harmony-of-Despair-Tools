// openhod: base clones' own AI, sprites, gravity and sounds in source (RECOMP_FORK_PLAN.md §9g, phase P2).
//
// One engine: the HoD proxy's own code (proxy/hodproxy/bcxclasses.h and bcx.h, synced byte-identical by
// tools/recompfork/sync_behaviour.py) on the host interface those headers name. The proxy routes a copy with settings
// (hodmods\baseclones.txt) to its code through a factory of its own and a copied vtable whose think (+112) and first
// update (+8) are thunks. OpenHoD copies no vtable and places no thunk: every copy keeps its class's factory and
// vtable (F4, clones.cpp), and each non-boss class's own think and first-update function is a source hook
// (clonesai_gen.inc, REX_HOOK_RAW in bh_host.cpp) that calls cai_wrap. cai_wrap runs the game's own function
// (__imp__sub_<address>) at once unless r3 is a live copy with settings (cai_factory, from F4's spawn_factory_done)
// of the class whose vtable slot that function is; then the proxy's body (bcx_think_in / bcx_vt8) with that __imp__
// as the class's original (g_bcx.o_think / o_vt8). A super call from another class's function, or a function several
// classes share as their first update (0x82347750), runs the original for anything but such a copy of a class whose
// slot it is.
//
// The host interface (bcx.h's header comment), as OpenHoD gives it:
//   PPCFunc             BcxPPCFunc, void (*)(void*, uint8_t*): the name is ReXGlue's own type in this TU, so it is
//                       renamed by a macro around the two headers only (the runtime's functions are called through
//                       it with the PPCContext as void*, as the hub's hub::Fn)
//   reg, ld32, st32, gok, logf, g_ep_path_step / has / anim: the includer's (bh_host.cpp: the same variables
//                       enemypaths.h sets in this TU; g_ep_ai_moved is bcx.h's own, which enemypaths.h sets too)
//   kCtxSaved           offsetof(PPCContext, f31) + 8: r3..r31, lr, ctr, xer, reserved, msr, cr0-7, fpscr, vscr, the
//                       last indirect target, thread_state, detour_frame and f0-f31. bcx_call saves and puts back
//                       these bytes raw: PPCContext is trivially copyable (checked), and thread_state / detour_frame
//                       get the values they held (a callee's detours are scoped: they are the same on its return; a
//                       ThreadStop unwinds through and restores nothing). The vector registers are not saved, as in
//                       the proxy (no guest function bcx calls keeps a value in them for its caller)
//   HOD_CTX_FPSCR       offsetof(PPCContext, fpscr), 4 bytes (checked): kept from the callee, as rex::ppc::Call
//   bcx_host_fn         the runtime's function of a guest address (cai_host_fn: TitleRuntime::FindFunction)
//   bcx_host_dir        the game folder with a trailing backslash (cai_host_dir)
//   bcx_host_class_of   the class of a live copy with settings: cai_factory's record (F4 saw the spawn make it from a
//                       clone name; its handle +4 and vtable unchanged since), else -1
// Guest calls: bcx.h's own bcx_call (a frame below r1 on the caller's register file, as the proxy and bh_guestcall.h).
// It does not set lr to rex::ppc::kHostReturnAddress (nothing in ReXGlue v0.14 reads it) and does not test the
// thread's stack limit, so cai_wrap runs the original instead (logged once) when r1 is within kCaiStackRoom of that
// limit (cai_room). The stage runs on the game's pool of 4 worker threads (sub_82608058), whose whole stack is 0x10000
// bytes: the room asked for is what one of our calls needs, never a share of a larger stack. Several copies' thinks run
// at the same time there.
// The includer also gives cai_stack_limit(void* ctx, uint8_t* base) (the running thread's, 0: not known) and cai_imp(uint32_t addr): the game's own function
// (__imp__) of a hooked address, null for another.
#pragma once

#include <array>
#include <atomic>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <memory>
#include <mutex>
#include <string>
#include <type_traits>
#include <unordered_map>
#include <vector>

#include <rex/ppc/context.h>

#include "../ports/fallshare.h"
#include "../ports/framestep.h"
// The 60 FPS frames of a copy's think (bcx.h: its AI's clock and limits, the Dead Warrior's fall as fs_deadwarrior.cpp has it)
#define BCX_HOST_FRAMES (&::hod::framestep::Frames)
// A copy whose AI writes its fall speed anew in this think (hover, velocity) with gravity on
#define BCX_HOST_FALL_ANEW (&::hod::fallshare::SayAnew)

#include "proxy/enemyai/hodai_exe.h"
#include "proxy/enemyai/hodai_sound.h"
#include "proxy/hodproxy/bcxkeep.h"
#include "proxy/hodproxy/ctxlayout.h"

// ---- the classes (gen_clonesai.py: the proxy's kBaseClasses, clones.cpp's order)
struct CaiClass {
  const char* name;
  uint32_t factory, vtable, think, vt8;
  bool boss;   // (data only: never hooked)
};
static constexpr CaiClass kCaiClasses[] = {
#define HOD_CAI_CLASS(n, f, v, t, e, b) {n, f, v, t, e, (b) != 0},
#include "clonesai_gen.inc"
#undef HOD_CAI_CLASS
};
constexpr int kNumBase = static_cast<int>(sizeof kCaiClasses / sizeof kCaiClasses[0]);
static const char* bcx_base_name(int c) { return kCaiClasses[c].name; }
[[maybe_unused]] static uint32_t bcx_base_vtable(int c) { return kCaiClasses[c].vtable; }

// ---- the rest of the host interface
using BcxPPCFunc = void (*)(void* ctx, uint8_t* base);
static BcxPPCFunc cai_host_fn(uint32_t addr);   // (the includer's)
static const wchar_t* cai_host_dir();           // (the includer's)
static uint32_t cai_stack_limit(void* ctx, uint8_t* base);   // (the includer's)
static BcxPPCFunc cai_imp(uint32_t addr);       // (the includer's)
static BcxPPCFunc bcx_host_fn(uint32_t addr) { return cai_host_fn(addr); }
static const wchar_t* bcx_host_dir() { return cai_host_dir(); }
static int bcx_host_class_of(uint8_t* base, uint32_t obj);   // (below)

constexpr uint32_t kMgrGlobal = 0x8291D8F4;
static uint32_t fnv1(const char* s) {   // the game's name hash (sub_825BFF28)
  uint32_t h = 0x811C9DC5u;
  for (; *s; s++) h = (h * 0x01000193u) ^ (uint8_t)*s;
  return h;
}
// lower_bound of `h` in the tree whose head is `head`: the node holding key h, 0 when there is none, -1 when the tree
// does not look like one (as hodproxy.cpp's)
[[maybe_unused]] static int64_t tree_find(uint8_t* base, uint32_t head, uint32_t h) {
  if (!gok(base, head, 0x18) || !base[head + 0x15]) return -1;
  uint32_t best = head, node = ld32(base, head + 4);
  for (int depth = 0;; depth++) {
    if (depth > 64 || !gok(base, node, 0x18)) return -1;
    if (base[node + 0x15]) break;
    if (ld32(base, node + 0xC) < h) {
      node = ld32(base, node + 8);
    } else {
      best = node;
      node = ld32(base, node + 0);
    }
  }
  return best != head && ld32(base, best + 0xC) == h ? int64_t(best) : 0;
}

// The register file a guest call saves and puts back (see above)
static_assert(std::is_trivially_copyable_v<PPCContext>, "bcx_call saves and restores PPCContext's bytes");
constexpr size_t kCtxSaved = offsetof(PPCContext, f31) + 8;
static_assert(offsetof(PPCContext, f0) == HOD_CTX_F0, "ctxlayout.h: HOD_CTX_F0 is f0");
static_assert(kCtxSaved >= HOD_CTX_F0 + 32 * 8, "kCtxSaved covers f0..f31");
static_assert(kCtxSaved <= sizeof(PPCContext) && offsetof(PPCContext, fpscr) + 4 <= kCtxSaved, "inside the context");
static_assert(sizeof(PPCFPSCRRegister) == 4, "bcx.h keeps 4 bytes of the FP control word");
#define HOD_CTX_FPSCR offsetof(PPCContext, fpscr)

#define PPCFunc BcxPPCFunc
#include "proxy/hodproxy/bcxclasses.h"
#include "proxy/hodproxy/bcx.h"
#undef PPCFunc

// ---- OpenHoD's routing (game thread: the stage events, the spawn's factory, the thinks; the copies under a lock)
struct CaiCopy {
  uint32_t handle;
  int cls;
  int mode = 0;   // (its settings': 0 its class's AI, 1 beside a script, 2 the script alone)
};
struct CaiState {
  std::atomic<bool> live{false};   // ready and at least one routed copy: the hooks' one load
  bool booted = false, ready = false, off = false;
  int classes = 0;                 // classes whose think and first update are the ones the tools know
  std::mutex mu;
  std::unordered_map<uint32_t, CaiCopy> copies;   // object -> its class (under mu)
  uint64_t routed = 0, ran_think = 0, ran_vt8 = 0;
  std::atomic<bool> logged_room{false};
};
static CaiState g_cai;
// The guest stack a call of ours needs below r1: its frame (at most 15 bytes lower for the alignment) and the most any
// of them asks for below it, the shot's kShotRoom (the others: the 0x2000 of bcx_frame). A think starts with about 0xFAB0
constexpr uint32_t kCaiStackRoom = kFrame + kShotRoom + 0x10;
static_assert(kShotRoom >= 0x2000, "bcx_frame's own room below the frame");
static bool cai_room(uint32_t limit, uint32_t r1) { return !limit || r1 <= limit || r1 - limit > kCaiStackRoom; }

static void cai_set_live_locked() {
  g_cai.live.store(g_cai.ready && !g_cai.off && !g_cai.copies.empty(), std::memory_order_release);
}

static void cai_off(const char* why) {
  {
    std::lock_guard<std::mutex> lk(g_cai.mu);
    g_cai.off = true;
    g_cai.copies.clear();
    cai_set_live_locked();
  }
  logf("bcx: base clones' own settings off (%s): they run as their bases", why);
}

// Once, before the first stage: the exe functions bcx's code calls, and each class's originals (the __imp__ of its
// think and first update; never the runtime's function there, which is our own hook)
static void cai_boot() {
  if (g_cai.booted) return;
  g_cai.booted = true;
  bcx_resolve_fns();
  if (!g_bcx.alloc) return cai_off("the game's allocator is not a function here");
  int n = 0;
  for (int c = 0; c < kNumBase; c++) {
    if (kCaiClasses[c].boss) continue;
    g_bcx.o_think[c] = cai_imp(kCaiClasses[c].think);
    g_bcx.o_vt8[c] = cai_imp(kCaiClasses[c].vt8);
    if (!g_bcx.o_think[c] || !g_bcx.o_vt8[c]) {
      g_bcx.o_think[c] = g_bcx.o_vt8[c] = nullptr;
      logf("bcx: class %s: its think or first update has no source hook here: data only", kCaiClasses[c].name);
      continue;
    }
    n++;
  }
  logf("bcx: clone AI in source: %d classes' think and first update hooked", n);
}

// The first stage (the proxy's bcx_make_copies, without copies): each class's live vtable slots must hold the
// functions hooked for it (else that class's copies stay data only), then bcx.h's code checks of what it calls
static void cai_first_stage(uint8_t* base) {
  int n = 0;
  for (int c = 0; c < kNumBase; c++) {
    const CaiClass& k = kCaiClasses[c];
    if (k.boss || !g_bcx.o_think[c]) continue;
    const bool ok = gok(base, k.vtable + 8, 4) && gok(base, k.vtable + 112, 4) && ld32(base, k.vtable + 8) == k.vt8 &&
                    ld32(base, k.vtable + 112) == k.think;
    if (!ok) {
      g_bcx.o_think[c] = g_bcx.o_vt8[c] = nullptr;
      logf("bcx: class %s: its vtable's think or first update is not the one the tools know: data only", k.name);
      continue;
    }
    n++;
  }
  g_cai.classes = n;
  bcx_first_checks(base);
  g_cai.ready = true;
}

// Each stage enter: boot and the first stage once, then the settings (again only when the file changed) and the
// clone entries whose objects are gone (as the proxy's base_clones_sync)
static void cai_stage_enter(uint8_t* base) {
  cai_boot();
  if (g_cai.off || !base) return;
  if (!g_cai.ready) cai_first_stage(base);
  bcx_read_settings(base);
  bcx_prune_enemies(base);   // (not all: a clone object alive across the stage entry keeps its AI state)
}
// Each stage leave: the copies belong to the stage (as F4's registry)
static void cai_stage_leave() {
  std::lock_guard<std::mutex> lk(g_cai.mu);
  g_cai.copies.clear();
  cai_set_live_locked();
}

// Whether the settings were read by bcx (then F4 keeps only the clone lines it took: one reader decides)
static bool cai_reading() { return g_cai.ready && !g_cai.off; }

// The spawn made obj from the clone name of hash `hash` with class cls's factory (F4's registry saw it: its vtable is
// the class's). A copy with settings (the proxy's bcx_want: a clone line bcx kept) of a hooked class is routed.
static bool cai_factory(uint8_t* base, uint32_t obj, uint32_t hash, int cls) {
  if (!g_cai.ready || g_cai.off || !obj) return false;
  {
    std::lock_guard<std::mutex> lk(g_cai.mu);
    if (g_cai.copies.erase(obj)) cai_set_live_locked();   // (a new object at an old one's address)
  }
  if (cls < 0 || cls >= kNumBase || kCaiClasses[cls].boss || !g_bcx.o_think[cls]) return false;
  int ci = -1;
  for (size_t i = 0; i < g_bcx.cfg.size() && ci < 0; i++)
    if (g_bcx.cfg[i].hash == hash && g_bcx.cfg[i].cls == cls) ci = (int)i;
  if (ci < 0 || !gok(base, obj, hodexe::kObjRead) || ld32(base, obj) != kCaiClasses[cls].vtable) return false;
  bcx_enemy_new(obj);   // (a new object: never the AI state of one that had this address before)
  {
    std::lock_guard<std::mutex> lk(g_cai.mu);
    g_cai.copies[obj] = {ld32(base, obj + hodexe::kHandle), cls, g_bcx.cfg[ci].mode};
    g_cai.routed++;
    cai_set_live_locked();
  }
  if (!g_bcx.logged_factory[cls]) {
    g_bcx.logged_factory[cls] = true;
    logf("bcx: %s object %08X (%s): its own settings run in source", g_bcx.cfg[ci].name, (unsigned)obj,
         kCaiClasses[cls].name);
  }
  return true;
}

static int bcx_host_class_of(uint8_t* base, uint32_t obj) {
  std::lock_guard<std::mutex> lk(g_cai.mu);
  auto it = g_cai.copies.find(obj);
  if (it == g_cai.copies.end()) return -1;
  const CaiClass& k = kCaiClasses[it->second.cls];
  if (!bcx_gok(base, obj, 8) || ld32(base, obj) != k.vtable || ld32(base, obj + hodexe::kHandle) != it->second.handle) {
    g_cai.copies.erase(it);   // (gone: freed, or the heap gave the address to another object)
    cai_set_live_locked();
    return -1;
  }
  return it->second.cls;
}

// clonesai::IsRouted / RoutedMode (desync_game.cpp's KindOf: how a routed copy is eased online): a live copy whose
// own settings run in source. Not live: false at one load, without the lock.
static bool cai_is_routed(uint8_t* base, uint32_t obj) {
  return base && obj && g_cai.live.load(std::memory_order_acquire) && bcx_host_class_of(base, obj) >= 0;
}
static int cai_routed_mode(uint8_t* base, uint32_t obj) {
  if (!cai_is_routed(base, obj)) return -1;
  std::lock_guard<std::mutex> lk(g_cai.mu);
  const auto it = g_cai.copies.find(obj);
  return it == g_cai.copies.end() ? -1 : it->second.mode;
}

// enemypaths.h (ENEMYPATHS_HOST): copies keep their class's vtable, so it finds their class by it
static uint32_t ep_copy_vtable(const char*) { return 0; }
// An Enemy Maker copy's AI mode by its installed record name: 0 none, 1 beside its own AI, 2 instead of it; -1 not a
// copy with settings (as hodproxy.cpp's)
static int ep_copy_mode(const char* name) {
  if (!cai_reading()) return -1;
  int i = bcx_cfg_of(name);
  // (a class made data only at the first stage, its vtable slots not the table's, runs no AI: no mode either)
  return i >= 0 && g_bcx.o_think[g_bcx.cfg[i].cls] ? g_bcx.cfg[i].mode : -1;
}

// A source hook's body: role 0 the think (vt+112), 1 the first update (vt+8) of the function at `addr`; `orig` its
// __imp__. The game's own function unless r3 is a routed copy of a class whose slot `addr` is.
static void cai_wrap(int role, uint32_t addr, void* ctx, uint8_t* base, BcxPPCFunc orig) {
  if (!g_cai.live.load(std::memory_order_acquire)) return orig(ctx, base);
  const uint32_t obj = (uint32_t)reg(ctx, 3);
  const int c = bcx_host_class_of(base, obj);
  if (c < 0) return orig(ctx, base);
  const CaiClass& k = kCaiClasses[c];
  const BcxPPCFunc own = role ? g_bcx.o_vt8[c] : g_bcx.o_think[c];
  if ((role ? k.vt8 : k.think) != addr || own != orig) return orig(ctx, base);
  if (const uint32_t limit = cai_stack_limit(ctx, base), r1 = (uint32_t)reg(ctx, 1); !cai_room(limit, r1)) {
    if (!g_cai.logged_room.exchange(true))
      logf("bcx: %s object %08X: no stack room (r1 %08X, limit %08X): its class's own code runs", k.name, (unsigned)obj,
           (unsigned)r1, (unsigned)limit);
    return orig(ctx, base);
  }
  if (role) {
    g_cai.ran_vt8++;
    bcx_vt8(c, ctx, base);
  } else {
    g_cai.ran_think++;
    bcx_think_in(c, ctx, base, obj);
  }
}
