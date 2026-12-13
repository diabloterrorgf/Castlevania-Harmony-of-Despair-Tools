// bcx.h: base clones with an AI, sprites, gravity or sounds of their own (hodproxy.cpp's bcx section; ENEMY_DLLS.md
// §7.5): the per-copy state, the settings reader (hodmods\baseclones.txt), the guest call
// frames, the AI's services (shots, effects, sight, own sounds, the Axe Knight's axes), the first-stage code checks,
// gravity, own sprites, the think and first-update bodies and the AI view. The HoD proxy is the host (hodproxy.cpp:
// its own factory and copied vtables with thunks route a copy's think and first update here). Moved out of
// hodproxy.cpp unchanged except for the host interface below.
//
// Host interface: the includer declares these before including this header (hodproxy.cpp's mapping in brackets).
//   using PPCFunc = void (*)(void* ctx, uint8_t* base);     a guest function (the runtime's own type)
//   uint64_t& reg(void* ctx, int n)                         guest register rn of a PPCContext
//   uint32_t ld32(uint8_t* base, uint32_t a), void st32(uint8_t* base, uint32_t a, uint32_t v)   big-endian guest words
//   bool gok(uint8_t* base, uint32_t a, uint32_t n, uint32_t align = 4)   guest memory the host may read
//   void logf(const char* fmt, ...)                         the log
//   uint32_t fnv1(const char*), int64_t tree_find(uint8_t*, uint32_t head, uint32_t h), kMgrGlobal
//                                                           the game's name hash, its class-map lookup, the enemy manager
//   size_t kCtxSaved                                        bytes of PPCContext a guest call saves and puts back (0x250)
//   HOD_CTX_F0 (ctxlayout.h)                                where f0 sits; HOD_CTX_FPSCR (default 0x144 below): the
//                                                           cached FP control word a guest call keeps
//   PPCFunc bcx_host_fn(uint32_t addr)                      the host function of a guest address, or null [g_get(g_disp, addr)]
//   const wchar_t* bcx_host_dir()                           the game folder with a trailing backslash [g_dir]
//   int bcx_host_class_of(uint8_t* base, uint32_t obj)      the base class index of a live copy object, or -1 [its obj+0 is
//                                                           g_bcx.copy[c], our copied vtable]
//   g_ep_path_step, g_ep_path_has, g_ep_path_anim           enemy patrol paths (enemypaths.h sets them; null: none)
//   kNumBase, bcx_base_name(int c)  (bcxclasses.h), uint32_t bcx_base_vtable(int c)   class c's vtable address
//   HOD_FEATURE_BEHAVIOUR builds: bhav:: and bh::g_frame_no (the behaviour engine) for the AI view
//   <windows.h> (VirtualQuery, Interlocked*, SEH in HOD_FEATURE_HUB builds), <memory>, <string>, <unordered_map>,
//   <vector>, <cmath>
// The host fills g_bcx's originals before any copy thinks: o_think[c] / o_vt8[c], class c's own think (vt+112) and first
// update (vt+8) [the live vtable's slots, at the first stage]; bcx_resolve_fns() at boot and bcx_first_checks(base) at
// the first ready stage. Proxy-only state (thunks, block, th_*, o_factory, copy, copy_slots) stays in Bcx unused by the
// code here. Then it calls bcx_read_settings / bcx_prune_enemies at each stage enter, bcx_think_in for a copy's think
// and bcx_vt8 for its first update.
#pragma once

#include <cstdint>
#include <cstring>

#include "../enemyai/hodai_exe.h"
#include "../enemyai/hodai_sound.h"
#include "bcxclasses.h"
#include "bcxkeep.h"
#include "ctxlayout.h"

#ifndef HOD_CTX_FPSCR
#define HOD_CTX_FPSCR 0x144   // (the cached FP control word: fpscr's word at 0x144 in both SDKs' PPCContext)
#endif


struct BcxCfg {
  uint32_t hash = 0;
  char name[17] = {};
  int cls = -1, mode = 0;
  bool sprites = false;
  float gravity = 1.0f;   // (its "gravity" line: the multiplier of the class's own gravity scale +232; 1 = none)
  char opd[24] = {};      // (its "opd" line: its folder's main sprite file under its own name; empty: p_<stem>.opd)
  int boss = -1;          // (its "poke <name> EC <00|01>" line: the boss byte written at our factory; -1: as its class)
  bool fall_done = false; // (its "poke <name> F3C1 01" line, Gergoth: his fall done from the start, no floor break)
  // (its "sound <name> <tag> <n>" line: its own sounds, bank VX_ENEMY_<tag> in its package, n cues; bcx_read_sound)
  char snd_tag[hodsnd::kTagMax + 1] = {};
  int snd_n = 0;
  char snd_path[128] = {};   // (this stage's bank path: "" not built yet)
  hodsnd::Bank snd_bank;
  std::unique_ptr<uint8_t[]> blob;
  std::unique_ptr<hodai::Program> prg;
};
struct BcxEnemy {
  uint32_t handle = 0, rec = 0;
  int cfg = -1;   // index into g_bcx.cfg; -1: no settings (the class's own, as data only)
  hodexe::Enemy ai;
  bool own_spr = false;   // its own sprites were made (bcx_own_sprite: obj+0x34 names its own .opd)
  // its own gravity (bcx_grav_*): the multiplier this think (0: none), the class's own +232 as its code last set it,
  // and the product last written (0: none)
  float g_mul = 0, g_own = 0, g_set = 0;
};
struct Bcx {
  bool thunks = false;          // the thunks were made at boot
  bool off = false;             // a check failed: clones stay data only this session
  bool tried = false;           // the copies were tried (first ready stage)
  uint32_t block = 0;           // the guest heap block of the copies
  uint32_t th_factory[kNumBase] = {}, th_think[kNumBase] = {}, th_vt8[kNumBase] = {};
  PPCFunc o_factory[kNumBase] = {}, o_think[kNumBase] = {}, o_vt8[kNumBase] = {};
  uint32_t copy[kNumBase] = {};   // guest address of class c's copied vtable (0: none)
  uint32_t copy_slots[kNumBase] = {};
  PPCFunc alloc = nullptr, str_make = nullptr, str_assign = nullptr, str_free = nullptr, spr_make = nullptr,
          vec_insert = nullptr, pkg_entry = nullptr, set_anim = nullptr, on_ground = nullptr,
          spr_load = nullptr;   // the sprite's load (vt+0x34 of kSpriteVtable = kFnSprLoad), resolved at the first stage
  PPCFunc online = nullptr;     // kFnNetOnline (hodexe::Services::online: the AI seeds' online test)
  PPCFunc wall_l = nullptr, wall_r = nullptr, floor_q = nullptr, shot_index = nullptr, shot_make = nullptr, cell = nullptr,
          floor_flag = nullptr;
  bool sprites_ok = false;      // the loader's strings, its call of the name and the sprite's load are as read
  bool axe_spr_ok = false;      // (bcx_axe_paths: the Axe Knight's thrown axe and its first update are as read)
  bool logged_axe[kNumBase] = {};
  bool probes_ok = false;       // the probe services call the queries the tools know (first stage)
  bool cells_ok = false;        // the cell type query and the wall loop's slope rules are the ones the tools know
  bool fall_ok = false;         // sub_823C2D80 takes the fall-through flag as sub_82243EA8 passes it (first stage)
  bool flip_ok = false;         // the sprite's flip store is the leaf the tools know (first stage)
  // turning with the game's own code (first stage, each fail closed): the flip read-back vt+0x74, the face helper,
  // each class's turn sites (kTurn), the two turn functions, the sprite place calls (place_ok), the axe knight's
  // preamble, the functions pros's turn calls (pros_ok) and the sprite's visibility store (show_ok)
  bool get_ok = false, face_ok = false, place_ok = false, axe_ok = false, frank_ok = false, dm_ok = false,
       pros_ok = false, show_ok = false;
  // format 2's services (first stage, each fail closed)
  PPCFunc sound = nullptr, spr_scale = nullptr, water = nullptr, sight = nullptr, fx_make = nullptr, fx_reg = nullptr,
          fx_pos = nullptr, fx_del = nullptr;
  PPCFunc snd_load = nullptr, snd_play = nullptr;   // (own sounds: sub_825912B8, sub_82239218, hodai_sound.h)
  bool snd_ok = false;
  bool voice_ok = false;   // (snd_ok and the sound table's address words: `voice "VX_NAME"`, Services::voice)
  bool sound_ok = false, scale_ok = false, water_ok = false, sight_ok = false, fx_ok = false, pic_ok = false,
       hard_ok = false;
  bool turn_ok[kNumBase] = {};
  PPCFunc own_fn[kNumBase] = {};    // (kOwnCheck: the class's own wall / ledge check when its words checked)
  uint8_t own_kind[kNumBase] = {};
  PPCFunc box_frame = nullptr, box_count = nullptr;   // (kOwnBox: the frame and its hitbox count, when checked)
  float air_g[kNumBase] = {};       // (kAirG: the gravity its think adds while airborne when its words checked; 0)
  float air_g2[kNumBase] = {};      // (kAirG add2: the gravity added again in one of its states; 0)
  float air_f[kNumBase] = {};       // (kAirG per_frame: px/s its think adds each airborne frame; 0)
  bool vy_keep_ok[kNumBase] = {};   // (kVyKeepHalfh: halfh's skid words checked)
  uint8_t start_wr[kNumBase] = {};  // (kStartWrite: its index + 1 when its words checked; 0 none or not checked yet)
  bool start_wr_logged[kNumBase] = {};
  bool start_tgt_logged[kNumBase] = {};   // (kStartWrite's `wait`: its first target logged)
  bool dm_sync_ok[kNumBase] = {};   // (kDmSync: its words and kDmShared checked, the latch and part step resolved)
  bool dm_sync_logged[kNumBase] = {};
  bool dm_look_ok = false;   // (kDmLook: the part's look reads as known)
  PPCFunc dm_latch = nullptr, dm_step = nullptr;   // (sub_82360348, sub_823CEEA0: ExeHost::dm_sync)
  bool wait_ok[kNumBase] = {};      // (kOwnWait: its wait mask's words checked)
  bool anim_keep = false;           // (SetAnimation's repeat rule as read: `anim` asks with force 0)
  bool air_tmr_ok[kNumBase] = {};   // (kAirTimer: its own timer turn in an air-noise state, when its words checked)
  bool atk_ok[kNumBase] = {};       // (kAttack: its `attack own` words checked, SetAnimation known: on for its clones)
  PPCFunc face_to = nullptr, spr_flip = nullptr, spr_pos = nullptr, spr_place = nullptr, frank_turn = nullptr,
          dm_turn = nullptr, handle_obj = nullptr, spr_off = nullptr, spr_show = nullptr;
  bool anim_ok = false, ground_ok = false;   // SetAnimation / the airborne query begin as the tools know (first stage)
  bool shots_ok = false;        // the DLC queue drain calls the shot functions the tools know (first stage)
  bool logged_shot[kNumBase] = {}, logged_noshot[kNumBase] = {}, logged_noroom[kNumBase] = {};
  std::vector<BcxCfg> cfg;
  uint64_t cfg_sig = 0;         // (the file as last read: re-parsed only when it changed)
  std::unordered_map<uint32_t, BcxEnemy> enemies;
  bool logged_factory[kNumBase] = {}, logged_think[kNumBase] = {}, logged_vt8[kNumBase] = {}, logged_draw[kNumBase] = {},
       logged_nograv[kNumBase] = {};
  // the "gravity scale" lines (bcx_grav_put): how many were written for the class (at most 3) and the class's own value
  // in the last one
  int logged_grav[kNumBase] = {};
  float logged_grav_own[kNumBase] = {};
  int says = 0;
};
static Bcx g_bcx;
// A guest call from inside a guest function of ours (think, first update, factory, the stage enter): a frame of its
// own below the caller's r1 (nothing below r1 is in use at a function's entry), with 0x300 bytes of our data at
// sp+0x100..sp+0x400 that the callee never touches (it writes only below sp). Every register is put back afterwards
// except the cached FP control word (as guest_insert). False when the stack has no room (nothing ran).
constexpr uint32_t kFrame = 0x400, kFrameData = 0x100;
#ifdef HOD_FEATURE_HUB
// (hub builds: the frame's pages touched under SEH instead of a VirtualQuery, which costs about 250 us on the game's
// guest stack: the features call the game tens of times a frame; the guest stack is plain committed memory)
__declspec(noinline) static void bcx_touch(const volatile uint8_t* p) { (void)*p; }
static bool bcx_probe(uint8_t* base, uint32_t a, uint32_t n) {
  __try {
    for (uint32_t o = 0; o < n; o += 0x1000) bcx_touch(base + a + o);
    bcx_touch(base + a + n - 1);
  } __except (EXCEPTION_EXECUTE_HANDLER) {
    return false;
  }
  return true;
}
#endif
static bool bcx_frame(void* ctx, uint8_t* base, uint32_t* sp) {
  uint32_t sp0 = (uint32_t)reg(ctx, 1);
  *sp = (sp0 - kFrame) & ~15u;
#ifdef HOD_FEATURE_HUB
  return sp0 >= 0x3000 && sp0 <= 0xFFFF0000u && bcx_probe(base, *sp - 0x2000, 0x2000 + kFrame);
#else
  return sp0 >= 0x3000 && gok(base, *sp - 0x2000, 0x2000 + kFrame, 16);
#endif
}
static bool bcx_call(void* ctx, uint8_t* base, PPCFunc fn, const uint64_t* args, int n, const double* f1, uint64_t* r3,
                     const double* f2 = nullptr, double* f1_out = nullptr, const uint8_t (*frame)[2] = nullptr,
                     int nframe = 0) {
  uint32_t sp;
  if (!fn || n > 8 || !bcx_frame(ctx, base, &sp)) return false;
  uint8_t save[kCtxSaved];
  memcpy(save, ctx, kCtxSaved);
  st32(base, sp, (uint32_t)reg(ctx, 1));   // back chain
#ifdef HOD_FEATURE_HUB
  memset(base + sp + 4, 0, 0xFC);   // (the callee's stack arguments read as 0: 8244CA98 reads sp+0x5C..+0x6C)
#endif
  for (int i = 0; i < nframe; i++)   // (stack bytes the callee reads: hub::call_ex; 8244BF10's reaction byte at sp+87)
    if (frame[i][0] >= 4) base[sp + frame[i][0]] = frame[i][1];
  reg(ctx, 1) = sp;
  for (int i = 0; i < n; i++) reg(ctx, 3 + i) = args[i];
  if (f1) memcpy((uint8_t*)ctx + HOD_CTX_F1, f1, 8);
  if (f2) memcpy((uint8_t*)ctx + HOD_CTX_F2, f2, 8);   // (f2: f0-f31 at 0x150, 8 bytes each)
  fn(ctx, base);
  if (r3) *r3 = reg(ctx, 3);
  if (f1_out) memcpy(f1_out, (uint8_t*)ctx + HOD_CTX_F1, 8);   // (a float result: f1)
  uint8_t fpcache[4];
  memcpy(fpcache, (uint8_t*)ctx + HOD_CTX_FPSCR, 4);
  memcpy(ctx, save, kCtxSaved);
  memcpy((uint8_t*)ctx + HOD_CTX_FPSCR, fpcache, 4);
  return true;
}
// bcx_call with `len` bytes of data in our frame data (sp+0x100.., above the callee's r1: the callee writes there
// only through the address it is given): arguments equal to hodexe::kArgData become that address; the data is copied
// in before and back out after the call (hodexe::CallDataFn)
static bool bcx_call_data(void* ctx, uint8_t* base, PPCFunc fn, const uint64_t* args, int n, const double* f1,
                          uint8_t* data, uint32_t len, uint64_t* r3) {
  uint32_t sp;
  if (!fn || n > 8 || len > hodexe::kCallDataMax || !bcx_frame(ctx, base, &sp)) return false;
  uint32_t d = sp + kFrameData;   // (bcx_call makes its frame at the same sp: this lies above it)
  uint64_t a[8];
  for (int i = 0; i < n; i++) a[i] = args[i] == hodexe::kArgData ? d : args[i];
  memcpy(base + d, data, len);
  if (!bcx_call(ctx, base, fn, a, n, f1, r3)) return false;
  memcpy(data, base + d, len);
  return true;
}
// The engine's readability check (hodexe::Services::ok), called a few dozen times a think: during one think (bcx_think
// turns it on) the last region VirtualQuery found committed and readable is kept, and a range inside it needs no new
// query. Dropped after anything that runs game code that may free memory (the class's own think, a shot's
// constructor) and when the think ends; within a think the engine itself only reads and calls read-only queries
struct BcxOkCache { bool on = false; const uint8_t *lo = nullptr, *hi = nullptr; };
// (a plain static, never thread_local: static TLS makes Windows call DllMain for every new thread, and the game
// makes threads with small stacks; the thinks all run on the one game thread)
static BcxOkCache t_okc;
static void bcx_ok_drop() { t_okc.lo = t_okc.hi = nullptr; }
static bool bcx_ok(uint8_t* base, uint32_t a, uint32_t n, uint32_t align) {
  if (!a || (a & (align - 1)) || uint64_t(a) + n > 0x100000000ull) return false;
  const uint8_t* p = base + a;
  if (t_okc.on && t_okc.lo && p >= t_okc.lo && p + n <= t_okc.hi) return true;
  MEMORY_BASIC_INFORMATION mbi;
  if (!VirtualQuery(p, &mbi, sizeof mbi) || mbi.State != MEM_COMMIT || (mbi.Protect & (PAGE_NOACCESS | PAGE_GUARD)))
    return false;
  const uint8_t* lo = (const uint8_t*)mbi.BaseAddress;
  const uint8_t* hi = lo + mbi.RegionSize;
  if (p + n > hi) return false;
  if (t_okc.on) { t_okc.lo = lo; t_okc.hi = hi; }
  return true;
}
static void bcx_say(uint32_t obj, const char* t) {
  if (g_bcx.says >= 200) return;   // (a "say" every frame must not fill the disk)
  if (++g_bcx.says == 200) logf("ai: more says are not logged");
  logf("ai %08X: %s", (unsigned)obj, t);
}
// The AI's "shoot": a full DLC shot made as a stand-in's queue drain sub_82252A68 makes one from a request
// (req+48 = 0): sub_82486AB0(type, id) (the registry index; -1: that DLC's shot DLL is not installed, nothing made),
// a 460-byte block of the game heap, sub_8248DB90(shot, owner handle, &request), which loads the shot DLL and
// preloads its own shots itself. The owner is the clone object (an exe enemy, as a stand-in is). The request sits in
// our frame data (the callee writes only below the frame); more stack is asked for than for the other calls (the
// constructor loads a module and calls into it). The VM's caps (hodai_vm.h: 3 a frame, 8 in 60 frames) apply before.
static bool bcx_shoot(void* ctx, uint8_t* base, uint32_t obj, const uint8_t* req) {
  if (!g_bcx.shots_ok || !g_bcx.shot_index || !g_bcx.shot_make || !g_bcx.alloc) return false;
  if (!gok(base, obj, hodexe::kObjRead)) return false;
  int c = bcx_host_class_of(base, obj);   // (its class, as the host knows its live copies: for the log only)
  // no room on the guest stack (for the frame, or the shot's kShotRoom): nothing fired this time, the next shoot
  // tries again (logged once per class; never taken for a shot that is not installed)
  auto no_room = [&]() {
    if (c >= 0 && !g_bcx.logged_noroom[c]) {
      g_bcx.logged_noroom[c] = true;
      logf("bcx: a %s clone's shot found no room on the guest stack: nothing fired that time (not logged again for %s)",
           bcx_base_name(c), bcx_base_name(c));
    }
    return false;
  };
  uint32_t sp;
  if (!bcx_frame(ctx, base, &sp) || !gok(base, sp - kShotRoom, kShotRoom, 16)) return no_room();
  uint32_t rq = sp + kFrameData;
  memcpy(base + rq, req, 60);
  uint32_t type = ld32(base, rq + 16), id = ld32(base, rq + 20);
  uint64_t ai[2] = {type, id}, r = 0;
  if (!bcx_call(ctx, base, g_bcx.shot_index, ai, 2, nullptr, &r)) return no_room();
  if (int32_t(uint32_t(r)) < 0) {
    if (c >= 0 && !g_bcx.logged_noshot[c]) {
      g_bcx.logged_noshot[c] = true;
      logf("bcx: a %s clone's shot %u:%u is not installed (its DLC): nothing fired (not logged again for %s)",
           bcx_base_name(c), (unsigned)type, (unsigned)id, bcx_base_name(c));
    }
    return false;
  }
  uint32_t heap = gok(base, kHeapHolder, 0x30) ? ld32(base, kHeapHolder + 0x2C) : 0;
  uint64_t aa[3] = {heap, kShotSize, 0}, shot = 0;
  if (!heap || !bcx_call(ctx, base, g_bcx.alloc, aa, 3, nullptr, &shot) || !shot || !gok(base, (uint32_t)shot, kShotSize))
    return false;
  uint64_t am[3] = {shot, ld32(base, obj + hodexe::kHandle), rq};
  bcx_call(ctx, base, g_bcx.shot_make, am, 3, nullptr, &r);   // (the same frame as above: it has room)
  bcx_ok_drop();   // (the constructor loads a module and runs its code: the engine's region cache starts again)
  if (c >= 0 && !g_bcx.logged_shot[c]) {
    g_bcx.logged_shot[c] = true;
    logf("bcx: a %s clone fired shot %u:%u (%08X; further %s shots are not logged)", bcx_base_name(c),
         (unsigned)type, (unsigned)id, (unsigned)shot, bcx_base_name(c));
  }
  return true;
}

// class c's part of the turning services: its own turn code when its sites were checked, its turn function, the axe
// knight's sprite place calls (hodai_exe.h ExeHost::turn_to / axe_sync)
static void bcx_turn_services(hodexe::Services& s, int c) {
  const TurnClass* t = bcx_turn(c);
  s.turn_ok = t && g_bcx.turn_ok[c];
  if (s.turn_ok && t->fn == kFnFrankTurn && g_bcx.frank_ok) s.turn_fn = g_bcx.frank_turn;
  if (s.turn_ok && t->fn == kFnDmTurn && g_bcx.dm_ok) s.turn_fn = g_bcx.dm_turn;
  if (g_bcx.dm_sync_ok[c]) {   // (the demons' part: kDmSync checked; else nothing of dm_sync / dm_request)
    s.dm_ok = true;
    s.dm_look = g_bcx.dm_look_ok;
    s.dm_latch = g_bcx.dm_latch;
    s.dm_step = g_bcx.dm_step;
  }
  // (the axe knight's preamble: its words and the place calls; maze's: its words, in its kTurn sites, and the place
  // calls. Without them nothing of the preamble is done, its side factor included)
  if (s.turn_ok && (((t->flags & TF_AXE) && g_bcx.axe_ok) || ((t->flags & TF_MAZE) && g_bcx.place_ok))) {
    s.sync_ok = true;
    s.spr_pos = g_bcx.spr_pos;
    s.spr_place = g_bcx.spr_place;
  }
  if (s.turn_ok && (t->extra & CI::EXTRA_PROS)) {   // (its turn_ok includes pros_ok)
    s.handle_obj = g_bcx.handle_obj;
    s.spr_off = g_bcx.spr_off;
  }
  // (its own wall / ledge check, for ExeHost::note_own: only with its own turn code in use, as walk_side; the gravity
  // its think adds while airborne, for a jump beside its own AI)
  if (s.turn_ok && c >= 0 && c < kNumBase && g_bcx.own_fn[c]) {
    s.own_check = g_bcx.own_fn[c];
    s.own_kind = g_bcx.own_kind[c];
    s.box_frame = g_bcx.box_frame;   // (fm68's and evil's: a frame with no hitbox, no check)
    s.box_count = g_bcx.box_count;
  }
  if (c >= 0 && c < kNumBase) {
    s.air_g = g_bcx.air_g[c];
    s.air_f = g_bcx.air_f[c];
    s.air_g2 = g_bcx.air_g2[c];
    if (g_bcx.vy_keep_ok[c]) s.vy_keep_off = 0xF3A4, s.vy_keep_states = 1u << 2;   // (halfh only: its skid, state 2)
    for (const AirClass& ac : kAirG)
      if (ac.add2_off && !strcmp(ac.name, bcx_base_name(c))) { s.air_g2_off = ac.add2_off; s.air_g2_st = ac.add2_st; }
  }
  // (beside its own AI: its states that wait on its own animation, kOwnWait, when its words checked)
  if (c >= 0 && c < kNumBase && g_bcx.wait_ok[c])
    if (const OwnWaitClass* w = bcx_own_wait(c)) s.own_wait = &w->w;
  // (its own timer turns on airborne thinks of its air-noise states: kAirTimer, when its words checked)
  if (c >= 0 && c < kNumBase && g_bcx.air_tmr_ok[c])
    for (const AirTimerClass& at : kAirTimer)
      if (!strcmp(at.name, bcx_base_name(c)) && s.air_tmr_n < hodexe::kAirTimers) s.air_tmr[s.air_tmr_n++] = at.t;
  // (`attack own`: its kAttack entry when its words checked at the first stage; else it does nothing on this class)
  if (c >= 0 && c < kNumBase && g_bcx.atk_ok[c])
    if (const AttackClass* ac = bcx_attack(c)) {
      s.own_atk = ac->atk;
      s.own_atk_n = ac->n;
    }
}
// `attack own` (kAttack), checked at the first stage, each class fail closed: its live vtable's slot +108 holds its
// vt+108, every site word is as read, and SetAnimation is the one the tools know when one of its attacks plays an
// animation (anim_ok, checked before). Any mismatch or unreadable word: off for that class only, logged once
template <typename CodeIs>
static void bcx_check_attacks(CodeIs code_is) {
  for (const AttackClass& ac : kAttack) {
    int c = bcx_class(ac.name);
    if (c < 0) continue;
    bool ok = ac.n >= 1 && ac.n <= hodexe::kMaxOwnAttacks && code_is(bcx_base_vtable(c) + 108, ac.vt108);
    for (const TurnSite& st : ac.site)
      if (st.at) ok = ok && code_is(st.at, st.word);
    for (int k = 0; k < ac.n && k < hodexe::kMaxOwnAttacks; k++)
      if (ac.atk[k].anim[0] >= 0 || ac.atk[k].anim[1] >= 0) ok = ok && g_bcx.anim_ok;
    g_bcx.atk_ok[c] = ok;
    if (!ok) logf("bcx: %s's own attack is not as the tools know it (or its code can't be read): attack own does nothing on its clones", ac.name);
  }
}
// kOwnWait, checked at the first stage, each class fail closed: every site word as read; any mismatch or unreadable
// word: its mask off for that class only (its `anim` / `attack N` play in every state), logged once
template <typename CodeIs>
static void bcx_check_waits(CodeIs code_is) {
  for (const OwnWaitClass& ow : kOwnWait) {
    int c = bcx_class(ow.name);
    if (c < 0) continue;
    bool ok = ow.w.state_off != 0;
    for (const TurnSite& st : ow.site)
      if (st.at) ok = ok && code_is(st.at, st.word);
    g_bcx.wait_ok[c] = ok;
    if (!ok) logf("bcx: %s's own animation waits are not as the tools know them (or its code can't be read): beside its own AI its clones play anim / attack N in every state", ow.name);
  }
}
// format 2's `effect N`: the game's particle, as the Axe Knight's dust makes it (its vt+0xB0 sub_822F5180), with
// animation n of data/opd/common/p_com00.opd at (x, y): its params (+0 position, +8 0.5 (the dust's 0.2..0.8), +0xC
// 0.25 (0.1..0.4), +0x10 0.8 (0.6..1.0), +0x14 the colour (white), +0x18 0.0 (the dust's 16..24 rise), +0x1C n)
static bool bcx_effect(void* ctx, uint8_t* base, int anim, double x, double y) {
  if (!g_bcx.fx_ok || !g_bcx.alloc || !std::isfinite(x) || !std::isfinite(y)) return false;
  uint32_t sp;
  if (!bcx_frame(ctx, base, &sp)) return false;
  uint32_t d = sp + kFrameData;   // (params 0x20 bytes, the position at +0x20, the handle at +0x28)
  hodexe::stf(base, d, float(x));
  hodexe::stf(base, d + 4, float(y));
  hodexe::stf(base, d + 8, 0.5f);
  hodexe::stf(base, d + 0xC, 0.25f);
  hodexe::stf(base, d + 0x10, 0.8f);
  st32(base, d + 0x14, 0xFFFFFFFFu);
  hodexe::stf(base, d + 0x18, 0.0f);
  st32(base, d + 0x1C, uint32_t(anim));
  hodexe::stf(base, d + 0x20, float(x));
  hodexe::stf(base, d + 0x24, float(y));
  st32(base, d + 0x28, 0xFFFFFFFFu);
  uint32_t heap = gok(base, kHeapHolder, 0x34) ? ld32(base, kHeapHolder + 0x30) : 0;
  uint64_t aa[3] = {heap, kFxSize, 0}, o = 0, r = 0;
  if (!heap || !bcx_call(ctx, base, g_bcx.alloc, aa, 3, nullptr, &o) || !o || !gok(base, uint32_t(o), kFxSize)) return false;
  const double life = 65535.0;   // (the dust's f1, 0x821DF724)
  uint64_t am[2] = {o, d};
  bcx_call(ctx, base, g_bcx.fx_make, am, 2, &life, &r);
  bcx_ok_drop();
  uint64_t ap[2] = {o, d + 0x20};
  bcx_call(ctx, base, g_bcx.fx_pos, ap, 2, nullptr, &r);
  uint64_t ar[2] = {d + 0x28, o};
  bcx_call(ctx, base, g_bcx.fx_reg, ar, 2, nullptr, &r);
  if (ld32(base, d + 0x28) == 0xFFFFFFFFu) {   // (not registered: deleted, as the dust's code does)
    uint64_t ad[2] = {o, 1};
    bcx_call(ctx, base, g_bcx.fx_del, ad, 2, nullptr, &r);
  }
  bcx_ok_drop();
  return true;
}
// format 2's `sees_player`: the game's line test from a to b (sub_8224E890: f1 the distance to what it hit, 0.0 clear)
static bool bcx_sight(void* ctx, uint8_t* base, double ax, double ay, double bx, double by, bool* clear) {
  if (!g_bcx.sight_ok || !std::isfinite(ax) || !std::isfinite(ay) || !std::isfinite(bx) || !std::isfinite(by)) return false;
  uint32_t sp;
  if (!bcx_frame(ctx, base, &sp)) return false;
  uint32_t d = sp + kFrameData;
  hodexe::stf(base, d, float(ax));
  hodexe::stf(base, d + 4, float(ay));
  hodexe::stf(base, d + 8, float(bx));
  hodexe::stf(base, d + 0xC, float(by));
  uint64_t a[2] = {d, d + 8}, r = 0;
  double f = 1.0;
  if (!bcx_call(ctx, base, g_bcx.sight, a, 2, nullptr, &r, nullptr, &f)) return false;
  *clear = f == 0.0;
  return true;
}

static bool bcx_own_sound(void* ctx, uint8_t* base, uint32_t obj, int n, double x, double y);   // (below)
static hodexe::Services bcx_services() {
  hodexe::Services s;
  s.call = [](void* ctx, uint8_t* base, hodexe::GuestFn fn, const uint64_t* a, int n, const double* f1, uint64_t* r3) {
    return bcx_call(ctx, base, fn, a, n, f1, r3);
  };
  s.ok = bcx_ok;
  if (g_bcx.anim_ok) s.set_anim = g_bcx.set_anim;       // (else anim / attack play nothing)
  s.anim_keep = g_bcx.anim_ok && g_bcx.anim_keep;      // (else `anim` is forced, as before round 55)
  if (g_bcx.ground_ok) s.on_ground = g_bcx.on_ground;   // (else on_ground reads 0: no ledge, no jump)
  if (g_bcx.probes_ok) {   // (else wall_ahead / ledge_ahead read 0, +277 aside, and patrol does not turn, as before)
    s.wall_left = g_bcx.wall_l;
    s.wall_right = g_bcx.wall_r;
    s.floor_q = g_bcx.floor_q;
    if (g_bcx.cells_ok) {   // (else the probes use the fallback rules for slopes: hodai_exe.h)
      s.cell = g_bcx.cell;
      s.stage_var = kStageVar;
    }
    if (g_bcx.fall_ok) {   // (else a clone falling through platforms is probed as one that stands on them)
      s.floor_flag = g_bcx.floor_flag;
      s.stage_var = kStageVar;
    }
  }
  s.sprite_flip = g_bcx.flip_ok;   // (else turning leaves the drawn flip as the class set it)
  s.call_data = [](void* ctx, uint8_t* base, hodexe::GuestFn fn, const uint64_t* a, int n, const double* f1,
                   uint8_t* data, uint32_t len, uint64_t* r3) { return bcx_call_data(ctx, base, fn, a, n, f1, data, len, r3); };
  if (g_bcx.flip_ok) s.spr_flip = g_bcx.spr_flip;   // (turning: hodai_exe.h ExeHost::turn_to; the per-class part is
  s.spr_get = g_bcx.flip_ok && g_bcx.get_ok;        //  bcx_turn_services)
  if (g_bcx.face_ok && g_bcx.flip_ok) s.face_to = g_bcx.face_to;   // (it flips through vt+0x70 itself)
  if (g_bcx.shots_ok) s.shoot = bcx_shoot;
  s.say = bcx_say;
  s.path_step = g_ep_path_step;   // (enemy patrol paths: `move path`, null without a path file)
  s.path_has = g_ep_path_has;
  s.path_anim = g_ep_path_anim;
  s.online = g_bcx.online;   // (the AI seeds: null is taken as online, the shared seed)
  if (g_bcx.show_ok) s.spr_show = g_bcx.spr_show;   // (else the zombie's body is not shown at a mode-2 start)
  // format 2 (else each does nothing / answers 0)
  if (g_bcx.sound_ok) s.sound = g_bcx.sound;
  if (g_bcx.scale_ok) s.scale = g_bcx.spr_scale;
  if (g_bcx.water_ok) s.water = g_bcx.water;
  s.pic_ok = g_bcx.pic_ok;
  if (g_bcx.hard_ok) s.hard_var = kHardVar;
  if (g_bcx.fx_ok) s.effect = bcx_effect;
  if (g_bcx.sight_ok) s.sight = bcx_sight;
  if (g_bcx.snd_ok) s.own_sound = bcx_own_sound;
  if (g_bcx.voice_ok) s.voice = g_bcx.snd_play;   // (sub_82239218 with a sound-table entry: hodai_exe.h EXT 49)
  s.call2 = [](void* ctx, uint8_t* base, hodexe::GuestFn fn, const uint64_t* a, int n, double f1, double f2, uint64_t* r3) {
    return bcx_call(ctx, base, fn, a, n, &f1, r3, &f2);
  };
  return s;
}

// a C string of guest memory (at most n - 1 characters, all of them in `allowed`), or false
static bool bcx_cstr(uint8_t* base, uint32_t a, char* out, size_t n, const char* allowed_extra) {
  if (!gok(base, a, 1, 1)) return false;
  for (size_t i = 0; i < n; i++) {
    if (!gok(base, a + (uint32_t)i, 1, 1)) return false;
    char ch = (char)base[a + i];
    if (!ch) {
      out[i] = 0;
      return i > 0;
    }
    bool ok = (ch >= 'a' && ch <= 'z') || (ch >= 'A' && ch <= 'Z') || (ch >= '0' && ch <= '9') || strchr(allowed_extra, ch);
    if (!ok || i == n - 1) return false;
    out[i] = ch;
  }
  return false;
}

// the clone settings of the record name `name` (index into g_bcx.cfg, or -1)
static int bcx_cfg_of(const char* name) {
  uint32_t h = fnv1(name);
  for (size_t i = 0; i < g_bcx.cfg.size(); i++)
    if (g_bcx.cfg[i].hash == h && !strcmp(g_bcx.cfg[i].name, name)) return (int)i;
  return -1;
}

// The AI state of clone objects, by object address. Whether a stage entry ends every enemy is not known (nothing read
// shows it either way; an owed game test: a second stage in one session), so a stage entry does not clear it all: an
// entry goes when a new object is made at its address (bcx_factory: every object that reaches our think was made
// there, so a new object never inherits an old state), and at a stage entry when its object no longer holds the
// handle and record it had (bcx_prune_enemies; bcx_enemy starts it again then too). New settings clear all
// (bcx_read_settings: the indices change), and so does a table past 4096 entries once its dead ones are gone
// (bcx_enemy); before either forgets a live clone, bcx_forget_enemies puts its own gravity back (bcx_grav_release).
//
// A clone's own gravity when its entry is forgotten (G1 review): the entry holds the class's own +232 (g_own) and the
// product written (g_set); a fresh entry takes whatever +232 holds as the class's own, so a live clone whose entry went
// while +232 held the product would multiply it again (k x k). So the class's own value goes back into the object
// first: only on a live clone (its object readable, still the handle and record of the entry) whose +232 still holds
// the product bit for bit (anything else was written by someone else, and is its own already). A dead entry is never
// written (its address may hold another object now).
static bool bcx_entry_live(uint8_t* base, uint32_t obj, const BcxEnemy& e) {
  return gok(base, obj, hodexe::kObjRead) && ld32(base, obj + hodexe::kHandle) == e.handle &&
         ld32(base, obj + hodexe::kRecord) == e.rec;
}
static void bcx_grav_release(uint8_t* base, uint32_t obj, const BcxEnemy& e) {
  if (e.g_set == 0 || !bcx_entry_live(base, obj, e) || !gok(base, obj + hodexe::kGravityK, 4)) return;
  float cur = hodexe::ldf(base, obj + hodexe::kGravityK);
  if (!memcmp(&cur, &e.g_set, 4)) hodexe::stf(base, obj + hodexe::kGravityK, e.g_own);
}
static void bcx_forget_enemies(uint8_t* base) {
  for (auto& kv : g_bcx.enemies) bcx_grav_release(base, kv.first, kv.second);
  g_bcx.enemies.clear();
}
static void bcx_prune_enemies(uint8_t* base) {
  for (auto it = g_bcx.enemies.begin(); it != g_bcx.enemies.end();) {
    it = bcx_entry_live(base, it->first, it->second) ? std::next(it) : g_bcx.enemies.erase(it);
  }
}

// the object's entry (its settings found once by its record's name, again when its handle or record changed)
static BcxEnemy* bcx_enemy(int c, uint32_t obj, uint8_t* base) {
  if (!gok(base, obj, hodexe::kObjRead)) return nullptr;
  uint32_t handle = ld32(base, obj + hodexe::kHandle), rec = ld32(base, obj + hodexe::kRecord);
  auto it = g_bcx.enemies.find(obj);
  if (it != g_bcx.enemies.end() && it->second.handle == handle && it->second.rec == rec) return &it->second;
  if (g_bcx.enemies.size() > 4096) {   // (never grows without end: the dead ones first, all only if that is not enough)
    bcx_prune_enemies(base);
    if (g_bcx.enemies.size() > 4096) bcx_forget_enemies(base);
  }
  BcxEnemy& e = g_bcx.enemies[obj];
  e = BcxEnemy();
  e.handle = handle;
  e.rec = rec;
  char name[17] = {};
  if (rec && gok(base, rec, 0x60)) {
    memcpy(name, base + rec + 0x50, 16);
    if (strnlen(name, 17) < 17) e.cfg = bcx_cfg_of(name);
  }
  if (e.cfg >= 0 && g_bcx.cfg[e.cfg].cls != c) e.cfg = -1;   // (another class's settings: never)
  return &e;
}

// A clone's own gravity (docs/research/ENEMY_AI.md 4.9): "gravity <name> <k>", after that clone's line, k written as
// the tools write it (hodlib/enemyproxy.base_clone_settings: "%.2f", customenemies.GRAVITY_MIN..GRAVITY_MAX): 1 digit,
// a point, 1 or 2 digits, 0.25 <= k <= 3. Refused (logged; the clone keeps the class's gravity): another shape or
// value, no clone line of that name before it, a second one, a class without collision of its own (the game's gravity
// never acts on it: kNoCollision). A proxy from before these lines refuses the line alone ("unknown"), not the clone.
static void bcx_read_gravity(const std::string& line, int lineno) {
  size_t a = 8, b = line.find(' ', a);
  if (b == std::string::npos || b == a || b - a > 16 || line.find(' ', b + 1) != std::string::npos) {
    logf("bcx: line %d refused: not 'gravity <name> <k>'", lineno);
    return;
  }
  char name[17] = {};
  memcpy(name, line.data() + a, b - a);
  const std::string k = line.substr(b + 1);
  bool shape = (k.size() == 3 || k.size() == 4) && k[0] >= '0' && k[0] <= '9' && k[1] == '.';
  for (size_t i = 2; shape && i < k.size(); i++) shape = k[i] >= '0' && k[i] <= '9';
  int hundredths = shape ? (k[0] - '0') * 100 + (k[2] - '0') * 10 + (k.size() == 4 ? k[3] - '0' : 0) : -1;
  int i = bcx_cfg_of(name);
  if (hundredths < 25 || hundredths > 300) {
    logf("bcx: line %d refused: %s: its gravity is not 0.25 to 3", lineno, name);
  } else if (i < 0) {
    logf("bcx: line %d refused: %s: no clone line before its gravity", lineno, name);
  } else if (g_bcx.cfg[i].gravity != 1.0f) {
    logf("bcx: line %d refused: %s: a second gravity", lineno, name);
  } else if (bcx_data_only(g_bcx.cfg[i].cls)) {
    logf("bcx: line %d refused: %s: a copy of %s is data only (no gravity of its own)", lineno, name,
         bcx_base_name(g_bcx.cfg[i].cls));
  } else if (!bcx_info(g_bcx.cfg[i].cls).collides) {
    logf("bcx: line %d refused: %s: %s has no collision of its own (the game's gravity never acts on it)", lineno, name,
         bcx_base_name(g_bcx.cfg[i].cls));
  } else {
    g_bcx.cfg[i].gravity = float(hundredths) / 100.0f;
    if (g_bcx.cfg[i].mode || g_bcx.cfg[i].sprites) logf("bcx: %s: gravity x%.2f", name, g_bcx.cfg[i].gravity);
  }
}

// A clone's own sprite file name (docs/research/ENEMY_DLLS.md "Per-copy sprite sets"): "opd <name> <file>", after that
// clone's line. The game keys every loaded file by its bare name (sub_825B5568 hashes only the text after the last
// '/'), so a copy whose folder kept the stock names would share the stock enemy's sprites, whichever loaded first; the
// tools (hodlib/customenemies.rename_copy_sprites) give the copy's files names of the same length that nothing else
// uses, and this line names its main .opd. Refused (logged; the clone asks for p_<stem>.opd, which a folder the
// tools renamed no longer has: game-tested 2026-11-16 with a proxy from before these lines, it draws with the stock
// set when a stock one of its class is in the stage, and is invisible when it is alone; the tools always put the
// current proxy in place, so only a hand-swapped dxgi.dll meets this):
// another shape
// (lower-case letters, digits and '_', one ".opd" at the end, 5 to 23 characters, never "_arc", which sub_823D2280
// treats apart), no clone line of that name before it, a clone without sprites, a second one. A proxy from before
// these lines refuses the line alone ("unknown"), not the clone.
// A clone's boss settings (hodlib/customenemies.BASE_GAME_BOSSES, enemyproxy.base_clone_settings): "poke <name> <hex
// offset> <hex byte>", after that clone's line; only these, each once (anything else is refused, logged):
//  * EC 00 on a base-game boss (fafni puppet last brau death): a mini-boss. The spawn 0x8224C478 makes the first enemy
//    whose +0xEC is set the stage's boss (manager +652, read at 0x8224C87C, after the factory returns; nothing in
//    between writes it): no intro, no stage clear, several per stage.
//  * EC 01 on any other class: the stage's boss when it is the first; on its death (+466) our think sets +467, which
//    the stage clear 0x825950B0 reads on the tracked boss (as the exe bosses' own defeat code does).
//  * F3C1 01 on fafni: "fall done" (his constructor 0x8228E608 stores 0): no stomp through his tower, no 50 % HP clamp.
static void bcx_read_poke(const std::string& line, int lineno) {
  char name[17] = {}, off[8] = {}, val[4] = {};
  size_t a = 5, b = line.find(' ', a), c2 = b == std::string::npos ? b : line.find(' ', b + 1);
  if (b == std::string::npos || c2 == std::string::npos || b == a || b - a > 16 || c2 - b - 1 == 0 || c2 - b - 1 > 6 ||
      line.size() - c2 - 1 != 2) {
    logf("bcx: line %d refused: not 'poke <name> <offset> <byte>'", lineno);
    return;
  }
  memcpy(name, line.data() + a, b - a);
  memcpy(off, line.data() + b + 1, c2 - b - 1);
  memcpy(val, line.data() + c2 + 1, 2);
  int i = bcx_cfg_of(name);
  if (i < 0) {
    logf("bcx: line %d refused: %s: no clone line before its poke", lineno, name);
    return;
  }
  BcxCfg& cf = g_bcx.cfg[i];
  const bool boss_class = bcx_data_only(cf.cls), fafni = !strcmp(bcx_base_name(cf.cls), "fafni");
  if (!strcmp(off, "EC") && ((!strcmp(val, "00") && boss_class) || (!strcmp(val, "01") && !boss_class))) {
    if (cf.boss >= 0) {
      logf("bcx: line %d refused: %s: a second boss poke", lineno, name);
      return;
    }
    cf.boss = val[1] - '0';
  } else if (!strcmp(off, "F3C1") && !strcmp(val, "01") && fafni) {
    if (cf.fall_done) {
      logf("bcx: line %d refused: %s: a second fall poke", lineno, name);
      return;
    }
    cf.fall_done = true;
  } else {
    logf("bcx: line %d refused: %s: poke %s %s is not allowed on %s", lineno, name, off, val, bcx_base_name(cf.cls));
  }
}

static void bcx_read_opd(const std::string& line, int lineno) {
  size_t a = 4, b = line.find(' ', a);
  if (b == std::string::npos || b == a || b - a > 16 || line.find(' ', b + 1) != std::string::npos) {
    logf("bcx: line %d refused: not 'opd <name> <file>'", lineno);
    return;
  }
  char name[17] = {};
  memcpy(name, line.data() + a, b - a);
  const std::string f = line.substr(b + 1);
  bool shape = f.size() >= 5 && f.size() < sizeof(BcxCfg::opd) && f.compare(f.size() - 4, 4, ".opd") == 0 &&
               f.find("_arc") == std::string::npos;
  for (size_t i = 0; shape && i + 4 < f.size(); i++)
    shape = (f[i] >= 'a' && f[i] <= 'z') || (f[i] >= '0' && f[i] <= '9') || f[i] == '_';
  int i = bcx_cfg_of(name);
  if (!shape) {
    logf("bcx: line %d refused: %s: not a sprite file name the tools write", lineno, name);
  } else if (i < 0) {
    logf("bcx: line %d refused: %s: no clone line before its opd", lineno, name);
  } else if (!g_bcx.cfg[i].sprites) {
    logf("bcx: line %d refused: %s: an opd without sprites of its own", lineno, name);
  } else if (g_bcx.cfg[i].opd[0]) {
    logf("bcx: line %d refused: %s: a second opd", lineno, name);
  } else {
    memcpy(g_bcx.cfg[i].opd, f.data(), f.size());
    g_bcx.cfg[i].opd[f.size()] = 0;
  }
}

// A copy's own sounds (hodlib/enemyproxy._sound_line): "sound <name> <tag> <n>", after its clone line, the tag as
// hodsnd::tag_ok (hodlib/enemysounds.copy_tag), n 1..16. Refused (logged; the copy plays no sounds of its own): another
// shape, no clone line of that name before it, a second one. A proxy from before it refuses the line alone.
static void bcx_read_sound(const std::string& line, int lineno) {
  size_t a = 6, b = line.find(' ', a), c2 = b == std::string::npos ? b : line.find(' ', b + 1);
  if (b == std::string::npos || c2 == std::string::npos || b == a || b - a > 16 || c2 - b - 1 == 0 ||
      c2 - b - 1 > hodsnd::kTagMax || line.size() - c2 - 1 == 0 || line.size() - c2 - 1 > 2 ||
      line.find(' ', c2 + 1) != std::string::npos) {
    logf("bcx: line %d refused: not 'sound <name> <tag> <n>'", lineno);
    return;
  }
  char name[17] = {}, tag[hodsnd::kTagMax + 1] = {};
  memcpy(name, line.data() + a, b - a);
  memcpy(tag, line.data() + b + 1, c2 - b - 1);
  const std::string ns = line.substr(c2 + 1);
  int n = 0;
  for (char ch : ns) n = ch >= '0' && ch <= '9' ? n * 10 + (ch - '0') : -100;
  int i = bcx_cfg_of(name);
  if (!hodsnd::tag_ok(tag) || n < 1 || n > hodsnd::kMaxSounds) {
    logf("bcx: line %d refused: %s: not a sound tag and count the tools write", lineno, name);
  } else if (i < 0) {
    logf("bcx: line %d refused: %s: no clone line before its sound line", lineno, name);
  } else if (g_bcx.cfg[i].snd_n) {
    logf("bcx: line %d refused: %s: a second sound line", lineno, name);
  } else {
    memcpy(g_bcx.cfg[i].snd_tag, tag, sizeof tag);
    g_bcx.cfg[i].snd_n = n;
  }
}

// The settings file, checked line by line. Returns false (and keeps nothing) when the file as a whole is unusable.
static void bcx_read_settings(uint8_t* base) {
  std::wstring path = std::wstring(bcx_host_dir()) + L"hodmods\\baseclones.txt";
  FILE* f = _wfopen(path.c_str(), L"rb");
  std::string data;
  if (f) {
    static char buf[1 << 16];   // (static, not on the stack: only the stage enter on the game thread reads the file)
    size_t n;
    while ((n = fread(buf, 1, sizeof buf, f)) > 0 && data.size() < (8u << 20)) data.append(buf, n);
    fclose(f);
  }
  uint64_t sig = 1469598103934665603ull;
  for (unsigned char ch : data) sig = (sig ^ ch) * 1099511628211ull;
  sig ^= f ? 1 : 0;
  if (sig == g_bcx.cfg_sig) return;
  g_bcx.cfg_sig = sig;
  g_bcx.cfg.clear();
  bcx_forget_enemies(base);   // (the live clones' own gravity back first: a fresh entry takes +232 as the class's own)
  if (!f) {
    logf("bcx: no hodmods\\baseclones.txt (base clones are data only)");
    return;
  }
  if (data.size() >= (8u << 20)) {
    logf("bcx: hodmods\\baseclones.txt is too large: refused");
    return;
  }
  bool engine_ok = false;
  size_t pos = 0;
  int lineno = 0;
  while (pos < data.size()) {
    size_t e = data.find('\n', pos);
    if (e == std::string::npos) e = data.size();
    std::string line = data.substr(pos, e - pos);
    pos = e + 1;
    lineno++;
    while (!line.empty() && (line.back() == '\r' || line.back() == ' ')) line.pop_back();
    if (line.empty() || line[0] == '#') continue;
    if (!line.compare(0, 7, "engine ")) {
      engine_ok = line == "engine " + std::to_string(hodexe::kEngine);
      if (!engine_ok) logf("bcx: the settings are for another AI engine (%s, this proxy: %d): refused (sync the tools)", line.c_str() + 7, hodexe::kEngine);
      continue;
    }
    if (!line.compare(0, 8, "gravity ")) {   // gravity <name> <k>: after its clone line (bcx_read_gravity)
      if (!engine_ok) logf("bcx: line %d refused: no matching engine line before it", lineno);
      else bcx_read_gravity(line, lineno);
      continue;
    }
    if (!line.compare(0, 4, "opd ")) {   // opd <name> <file>: after its clone line (bcx_read_opd)
      if (!engine_ok) logf("bcx: line %d refused: no matching engine line before it", lineno);
      else bcx_read_opd(line, lineno);
      continue;
    }
    if (!line.compare(0, 6, "sound ")) {   // sound <name> <tag> <n>: after its clone line (bcx_read_sound)
      if (!engine_ok) logf("bcx: line %d refused: no matching engine line before it", lineno);
      else bcx_read_sound(line, lineno);
      continue;
    }
    if (!line.compare(0, 7, "dlcopd ")) continue;   // (a recoloured DLC variant's sprite names: ds_read's)
    if (!line.compare(0, 5, "poke ")) {   // poke <name> <offset> <byte>: after its clone line (bcx_read_poke)
      if (!engine_ok) logf("bcx: line %d refused: no matching engine line before it", lineno);
      else bcx_read_poke(line, lineno);
      continue;
    }
    if (line.compare(0, 6, "clone ")) {
      logf("bcx: line %d refused: unknown", lineno);
      continue;
    }
    if (!engine_ok) {
      logf("bcx: line %d refused: no matching engine line before it", lineno);
      continue;
    }
    // clone <name> <mode> <sprites> <hex|->
    char name[32] = {}, mode[4] = {}, spr[4] = {};
    size_t a = 6, b = line.find(' ', a);
    auto field = [&](char* out, size_t cap) {
      if (b == std::string::npos || b - a == 0 || b - a >= cap) return false;
      memcpy(out, line.data() + a, b - a);
      a = b + 1;
      b = line.find(' ', a);
      return true;
    };
    if (!field(name, sizeof name) || !field(mode, sizeof mode) || !field(spr, sizeof spr) || b != std::string::npos) {
      logf("bcx: line %d refused: not 'clone <name> <mode> <sprites> <program>'", lineno);
      continue;
    }
    std::string hex = line.substr(a);
    // the name's shape (as base_clones_sync and hodlib/customenemies.basegame_name): <class>.<2 digits><digit>
    size_t nl = strlen(name);
    const char* dot = strrchr(name, '.');
    bool shape = nl <= 16 && dot && dot != name && dot - name <= 6 && nl - (dot - name) == 4;
    for (int i = 1; shape && i <= 3; i++) shape = dot[i] >= '0' && dot[i] <= '9';
    char cls[8] = {};
    if (shape) memcpy(cls, name, dot - name);
    int c = shape ? bcx_class(cls) : -1;
    if (c < 0) {
      logf("bcx: line %d refused: %.20s is not a base clone's name", lineno, name);
      continue;
    }
    BcxCfg cf;
    cf.hash = fnv1(name);
    memcpy(cf.name, name, nl);
    cf.cls = c;
    cf.mode = !strcmp(mode, "0") ? 0 : !strcmp(mode, "1") ? 1 : !strcmp(mode, "2") ? 2 : -1;
    cf.sprites = !strcmp(spr, "1");
    if (cf.mode < 0 || (!cf.sprites && strcmp(spr, "0"))) {
      logf("bcx: line %d refused: %s: bad mode or sprites flag", lineno, name);
      continue;
    }
    if (cf.mode == 2 && !bcx_replace(c)) {
      logf("bcx: line %d refused: %s: \"only my AI\" is not available for %s", lineno, name, cls);
      continue;
    }
    if (cf.sprites && !bcx_sprite_class(c)) {
      logf("bcx: line %d refused: %s: own sprites are not available for %s", lineno, name, cls);
      continue;
    }
    if (cf.mode && bcx_data_only(c)) {
      logf("bcx: line %d refused: %s: a copy of %s is data only (no AI of its own)", lineno, name, cls);
      continue;
    }
    if (cf.mode) {
      if (hex == "-" || hex.size() % 2 || hex.size() > 2 * 0xFFF4 || hex.size() < 24) {
        logf("bcx: line %d refused: %s: its program is missing or of a bad size", lineno, name);
        continue;
      }
      size_t len = hex.size() / 2;
      cf.blob.reset(new uint8_t[len]);
      bool hexok = true;
      for (size_t i = 0; i < len && hexok; i++) {
        int v = 0;
        for (int k = 0; k < 2; k++) {
          char ch = hex[2 * i + k];
          int d = ch >= '0' && ch <= '9' ? ch - '0' : ch >= 'a' && ch <= 'f' ? ch - 'a' + 10 : ch >= 'A' && ch <= 'F' ? ch - 'A' + 10 : -1;
          if (d < 0) hexok = false;
          v = v * 16 + d;
        }
        cf.blob[i] = (uint8_t)v;
      }
      cf.prg.reset(new hodai::Program());
      if (!hexok || !cf.prg->load(cf.blob.get(), (uint32_t)len)) {
        logf("bcx: line %d refused: %s: its program is damaged", lineno, name);
        continue;
      }
    } else if (hex != "-") {
      logf("bcx: line %d refused: %s: a program without a mode", lineno, name);
      continue;
    }
    // (nothing of its own: data only, unless a gravity line follows: kept until the end of the file, then dropped
    // without one)
    if (bcx_cfg_of(name) >= 0) {
      logf("bcx: line %d refused: %s twice", lineno, name);
      continue;
    }
    if (g_bcx.cfg.size() >= kMaxClones) {
      logf("bcx: line %d refused: more than %zu clones", lineno, kMaxClones);
      break;
    }
    if (cf.mode || cf.sprites)
      logf("bcx: %s: %s%s", name, cf.mode == 1 ? "AI beside its own" : cf.mode == 2 ? "only its AI" : "no AI",
           cf.sprites ? ", own sprites" : "");
    g_bcx.cfg.push_back(std::move(cf));
  }
  // the clones with nothing of their own (no AI, sprites, gravity, boss poke, sounds; bcxkeep.h): data only, as before
  // gravity lines existed
  for (size_t i = 0; i < g_bcx.cfg.size();) {
    const BcxCfg& cf = g_bcx.cfg[i];
    // (a Dracula copy is always kept: its net ids, bcx_factory)
    if (bcxkeep::kept(cf, !strcmp(bcx_base_name(cf.cls), "x1dr00"))) {
      if (!cf.mode && !cf.sprites && cf.gravity != 1.0f) logf("bcx: %s: no AI, gravity x%.2f", cf.name, cf.gravity);
      if (cf.snd_n) logf("bcx: %s: own sounds VX_ENEMY_%s (%d)%s", cf.name, cf.snd_tag, cf.snd_n,
                         cf.mode ? "" : " (no AI: its bank loads, nothing plays its cues)");
      if (cf.boss >= 0 || cf.fall_done)
        logf("bcx: %s:%s%s", cf.name, cf.boss == 0 ? " a mini-boss" : cf.boss == 1 ? " a boss" : "",
             cf.fall_done ? " (keeps the floor)" : "");
      if (cf.sprites) logf("bcx: %s: sprite file %s", cf.name, cf.opd[0] ? cf.opd : "p_<stem>.opd (shared with the stock enemy)");
      i++;
    } else {
      g_bcx.cfg.erase(g_bcx.cfg.begin() + (ptrdiff_t)i);
    }
  }
}

// A clone's own gravity (BcxCfg::gravity, its "gravity" line; ENEMY_AI.md 4.9), through the game's own gravity scale
// +232, which sub_82243EA8 (the collision, after the think) multiplies both gravity terms by: on the clone object only
// (our think runs only for objects made with the copied vtable), +232 = the class's own value x the user's.
// - bcx_grav_start, at the start of each think: the class's own value is what +232 holds when it is not the product
//   written last (the base constructor's 1.0, pros's first update x0.5 (vt+8, 0x82342F7C), ent's first update; before the first
//   write, whatever it holds); then the product.
// - bcx_grav_own / bcx_grav_after, around the class's own think (mode 0 and mode 1): its own value back before it runs,
//   so its code reads and writes its own (cyupa's first state sets 0.7, 0x822FE254); whatever it holds afterwards is
//   the class's own, and the product goes in again before the collision. So the AI's jump solver (hodai_exe.h
//   gravity_k reads +232) and the engine's walls-off gravity work with the scale the game applies.
// - the same around the class's first update (bcx_vt8) once a product was written (the game calls it before the first
//   think, so normally nothing to do there).
// - when the entry is forgotten (new settings, a full table: bcx_forget_enemies), the class's own value goes back into
//   the live clone first, so a fresh entry never takes the product as the class's own (bcx_grav_release).
// Fail closed: +232 unreadable, or a value or product not believable (hodgame::gravity_k's range: finite, 0 < k <=
// kGravityKMax), is left alone. Known limit: a class whose code outside its think and first update multiplies +232
// (none known) would multiply the product. (Not inlined: bcx_think's frame stays within the 4 KB the proxy's
// guest-thread functions keep to.)
static bool bcx_grav_ok(float k) { return std::isfinite(k) && k > 0 && k <= float(hodgame::kGravityKMax); }
// The log line says what applies: the class's own value is only known once its own code has had a say (its first think
// can set it: cyupa's 0.7), so the first write of a clone (from bcx_grav_start, before that think; settled = false) is
// not logged; the one after its own think is, or the next think's when its own think did not run. A class whose own value
// changes later gets a line again (up to 3 lines a class).
static __declspec(noinline) bool bcx_grav_put(int c, uint8_t* base, uint32_t obj, BcxEnemy& e, bool settled) {
  const float g = e.g_mul;
  settled = settled || e.g_set != 0;
  float want = e.g_own * g;
  if (!bcx_grav_ok(want)) {
    if (!g_bcx.logged_nograv[c]) {
      g_bcx.logged_nograv[c] = true;
      logf("bcx: %s's gravity scale %g x %.2f is out of range: left as its own", bcx_base_name(c), e.g_own, g);
    }
    e.g_set = 0;
    return false;
  }
  hodexe::stf(base, obj + hodexe::kGravityK, want);
  e.g_set = want;
  if (settled && g_bcx.logged_grav[c] < 3 &&
      (!g_bcx.logged_grav[c] || memcmp(&g_bcx.logged_grav_own[c], &e.g_own, 4))) {
    g_bcx.logged_grav[c]++;
    g_bcx.logged_grav_own[c] = e.g_own;
    logf("bcx: a %s clone's gravity scale: %g (x%.2f of its own %g; logged again only if its own value changes)",
         bcx_base_name(c), want, g, e.g_own);
  }
  return true;
}
static __declspec(noinline) void bcx_grav_start(int c, uint8_t* base, uint32_t obj, BcxEnemy& e) {
  if (!gok(base, obj + hodexe::kGravityK, 4)) return;
  float cur = hodexe::ldf(base, obj + hodexe::kGravityK);
  if (!bcx_grav_ok(cur)) {
    e.g_set = 0;
    return;
  }
  if (e.g_set == 0 || memcmp(&cur, &e.g_set, 4)) e.g_own = cur;   // (someone else wrote it: the class's own now)
  bcx_grav_put(c, base, obj, e, false);
}
static __declspec(noinline) void bcx_grav_own(uint8_t* base, uint32_t obj, BcxEnemy& e) {
  if (e.g_set != 0 && gok(base, obj + hodexe::kGravityK, 4)) hodexe::stf(base, obj + hodexe::kGravityK, e.g_own);
}
static __declspec(noinline) void bcx_grav_after(int c, uint8_t* base, uint32_t obj, BcxEnemy& e) {
  if (e.g_set == 0 || !gok(base, obj + hodexe::kGravityK, 4)) return;
  float cur = hodexe::ldf(base, obj + hodexe::kGravityK);
  if (!bcx_grav_ok(cur)) {
    e.g_set = 0;
    return;
  }
  e.g_own = cur;   // (its own value went in before its think: what it holds now is the class's)
  bcx_grav_put(c, base, obj, e, true);
}

// A copy's own sounds (its "sound" line; hodai_sound.h): its bank "<drive>:\\data\\sound\\VX_ENEMY_<tag>" asked for
// once a stage from its package's drive (as bcx_own_sprite finds it: its record name's package entry, else the package
// in its name), by the first of its copies to think with room for the call; own_sound N plays cue VX_<tag>_S<NN> at
// its position once both its banks are in the game's lists (sub_82239218, force 0). Fail closed throughout.
static auto bcx_snd_game(uint8_t* base) {
  auto ok = [base](uint32_t a, uint32_t n) { return gok(base, a, n, 1); };
  return hodsnd::Game<decltype(ok)>{base, ok};
}
static bool bcx_drive(void* ctx, uint8_t* base, const BcxCfg& cf, char* drive, size_t n) {
  uint32_t mgr = ld32(base, kMgrGlobal);
  if (!gok(base, kMgrGlobal, 4) || !gok(base, mgr, 0x80)) return false;
  int64_t node = tree_find(base, ld32(base, mgr + 0x60), cf.hash);
  const char* dot = strrchr(cf.name, '.');
  if (!dot || !dot[1] || !dot[2]) return false;
  uint32_t pkg = node > 0 ? ld32(base, (uint32_t)node + 0x10) : (uint32_t)((dot[1] - '0') * 10 + (dot[2] - '0'));
  uint32_t table = gok(base, kPkgTable, 4) ? ld32(base, kPkgTable) : 0;
  uint64_t r = 0, a2[2] = {table, pkg};
  return table && g_bcx.pkg_entry && bcx_call(ctx, base, g_bcx.pkg_entry, a2, 2, nullptr, &r) &&
         bcx_cstr(base, (uint32_t)r, drive, n, "");
}
static void bcx_snd_think(void* ctx, uint8_t* base, BcxCfg& cf) {
  auto g = bcx_snd_game(base);
  uint32_t m = 0;
  float el = 0;
  if (g.stage_running(&m, &el) && (m != cf.snd_bank.mgr || el < cf.snd_bank.elapsed)) cf.snd_path[0] = 0;
  if (!cf.snd_path[0]) {
    char drive[16];
    if (!bcx_drive(ctx, base, cf, drive, sizeof drive) ||
        !hodsnd::bank_path(cf.snd_path, sizeof cf.snd_path, drive, cf.snd_tag)) {
      cf.snd_path[0] = 0;
      return;
    }
  }
  bool was_ready = cf.snd_bank.ready;
  bool ask = hodsnd::want_load(cf.snd_bank, g, cf.snd_path);
  if (cf.snd_bank.ready && !was_ready) logf("bcx: %s: its own sounds' bank is ready", cf.name);
  if (!ask) return;
  uint32_t sp;
  if (!bcx_frame(ctx, base, &sp)) {
    cf.snd_bank.tried = false;   // (no room this think: the next one asks)
    return;
  }
  uint32_t d = sp + kFrameData;
  memcpy(base + d, cf.snd_path, strlen(cf.snd_path) + 1);
  uint64_t a[1] = {d}, r = 0;
  if (!bcx_call(ctx, base, g_bcx.snd_load, a, 1, nullptr, &r)) {
    cf.snd_bank.tried = false;
    return;
  }
  logf("bcx: %s: its own sounds' bank asked for (%s)", cf.name, cf.snd_path);
}
static bool bcx_own_sound(void* ctx, uint8_t* base, uint32_t obj, int n, double x, double y) {
  auto it = g_bcx.enemies.find(obj);
  if (!g_bcx.snd_ok || it == g_bcx.enemies.end() || it->second.cfg < 0 || it->second.cfg >= (int)g_bcx.cfg.size())
    return false;
  const BcxCfg& cf = g_bcx.cfg[it->second.cfg];
  char cue[48];
  if (!cf.snd_n || n < 0 || n >= cf.snd_n || !cf.snd_bank.ready || !std::isfinite(x) || !std::isfinite(y) ||
      std::fabs(x) > 1e6 || std::fabs(y) > 1e6 || !hodsnd::cue_name(cue, sizeof cue, cf.snd_tag, n))
    return false;
  uint32_t sp;
  if (!bcx_frame(ctx, base, &sp)) return false;
  uint32_t d = sp + kFrameData;
  memcpy(base + d, cue, strlen(cue) + 1);
  uint64_t a[4] = {d, uint64_t(int64_t(x)), uint64_t(int64_t(y)), 0}, r = 0;
  bool ok = bcx_call(ctx, base, g_bcx.snd_play, a, 4, nullptr, &r);
  static int logged = 0;   // (the first few plays, with the game's answer: a handle, or -1 refused / no free slot)
  if (logged < 8) {
    logged++;
    logf("bcx: %s: own sound %d (%s) played: %08X", cf.name, n, cue, ok ? (unsigned)r : 0xFFFFFFFFu);
  }
  return ok;
}

// An Axe Knight copy with its own sprites: the axes it throws draw from its own .opd too. The class's think makes
// each axe as its own object (sub_822F6DE0) whose shot base names +0x12C after the class's constant name (the stock
// folder) and whose first update loads +0x12C; so after each call of the class's own think, the axes this copy owns
// (the handle table 0x8291D9F0 +0xAC: vtable 0x821EA310, +0xA4 its handle, +0x192 set) whose first update has not run
// (+0x14 = 0, the object manager's test 0x825BF74C) and whose +0x12C still names the stock file get the copy's own
// path, obj+0x34 as bcx_own_sprite set it, with the exe's string assign. The cache key is the bare file name, so the
// knight and its axes share the copy's parsed .opd. Fail closed: any read that does not check leaves the axe stock.
static void bcx_axe_paths(void* ctx, uint8_t* base, int c, uint32_t obj, const BcxEnemy* e, const BcxCfg* cf) {
  if (!e || !e->own_spr || !cf || !g_bcx.axe_spr_ok || strcmp(bcx_base_name(c), "axe_am")) return;
  auto text = [&](uint32_t str, char* out, size_t n) {   // a std::string's text (0x1C bytes: +4 buf, +0x14 len, +0x18 cap)
    if (!bcx_ok(base, str, 0x1C, 4)) return false;
    uint32_t len = ld32(base, str + 0x14), p = ld32(base, str + 0x18) >= 0x10 ? ld32(base, str + 4) : str + 4;
    if (len >= n || !bcx_ok(base, p, len + 1, 1)) return false;
    memcpy(out, base + p, len);
    out[len] = 0;
    return strnlen(out, n) == len;
  };
  char own[160], cur[160];
  if (!text(obj + 0x34, own, sizeof own) || !strstr(own, ":data/opd/enemy/")) return;
  uint32_t mgr = ld32(base, 0x8291D9F0);
  if (!bcx_ok(base, mgr, 0xB4, 4)) return;
  uint32_t table = ld32(base, mgr + 0xAC), end = ld32(base, mgr + 0xB0), handle = ld32(base, obj + hodexe::kHandle);
  if (!table || !handle || end <= table || end - table > 65536u * 16 || (end - table) % 16 || !bcx_ok(base, table, end - table, 4))
    return;
  const bool was_on = t_okc.on;
  t_okc.on = true;   // (one region for the heap's objects: the scan's checks cost no query each)
  for (uint32_t at = table; at < end; at += 16) {
    uint32_t axe = ld32(base, at + 4);
    if (!axe || (axe & 3) || axe < 0x10000 || !bcx_ok(base, axe, 0x1B4, 4)) continue;
    if (ld32(base, axe) != 0x821EA310u || ld32(base, axe + 0xA4) != handle || base[axe + 0x14] || !base[axe + 0x192]) continue;
    if (ld32(base, at) != ld32(base, axe + hodexe::kHandle)) continue;   // (a live entry: the object's own handle)
    if (!text(axe + 0x12C, cur, sizeof cur) || !strcmp(cur, own)) continue;   // (already ours)
    if (strcmp(cur, "data/opd/enemy/axe_am/p_axe_am.opd")) {
      static volatile LONG odd;   // (its own axe, but not the path the tools know: left as it is; the game test reads this)
      if (InterlockedIncrement(&odd) <= 4) logf("bcx: an axe of %s names another path: left as it is", cf->name);
      continue;
    }
    uint64_t as[4] = {axe + 0x12C, obj + 0x34, 0, 0xFFFFFFFFull}, r = 0;
    bool done = bcx_call(ctx, base, g_bcx.str_assign, as, 4, nullptr, &r);
    bcx_ok_drop();   // (the assign may have freed the old buffer)
    if (done && !g_bcx.logged_axe[c]) {
      g_bcx.logged_axe[c] = true;
      logf("bcx: axe of %s draws from %s (further axes are not logged)", cf->name, own);
    }
  }
  t_okc.on = was_on;
  if (!was_on) bcx_ok_drop();
}

// (enemy patrol paths, hub builds: enemypaths.h sets it while it has recorded objects; an "extend" AI's first move
// hands its enemy back to that AI for good)
static void (*g_ep_ai_moved)(uint32_t obj) = nullptr;
static float bcx_ldf(uint8_t* base, uint32_t a) {
  uint32_t v = ld32(base, a);
  float f;
  memcpy(&f, &v, 4);
  return f;
}
// The AI view's record of a base clone the AI engine thought for (hodexe::Services::view, filled this think): what its
// senses read, as labelled shapes (src 1): "TARGET" (+96 / +100), the sight ray to it ("SIGHT" clear, "NO SIGHT"
// blocked) when the AI asked, each side's wall and ledge probe it asked ("WALL" / "NO WALL", "LEDGE" / "NO LEDGE" at
// the point asked) and patrol's side ("PATROL", a 24 px line). Nothing the AI did not ask this think
static void bcx_ai_view(uint8_t* base, uint32_t obj, int c, const hodexe::Senses& s) {
#ifdef HOD_FEATURE_BEHAVIOUR
  if (!s.filled) return;
  bhav::Rec v = {};
  v.obj = obj;
  v.src = 1;
  v.handle = gok(base, obj + hodexe::kHandle, 4) ? ld32(base, obj + hodexe::kHandle) : 0;
  strncpy(v.who, bcx_base_name(c), sizeof v.who - 1);
  v.x = (float)s.x, v.y = (float)s.y;
  if (s.target) {
    bhav::add(v, "TARGET", 2, (float)s.tx, (float)s.ty);
    if (s.sight >= 0) bhav::add(v, s.sight ? "SIGHT" : "NO SIGHT", 3, v.x, v.y, (float)s.tx, (float)s.ty);
  }
  for (int i = 0; i < 2; i++) {
    if (s.wall[i] >= 0) bhav::add(v, s.wall[i] ? "WALL" : "NO WALL", 2, (float)s.wp[i][0], (float)s.wp[i][1]);
    if (s.ledge[i] >= 0) bhav::add(v, s.ledge[i] ? "LEDGE" : "NO LEDGE", 2, (float)s.lp[i][0], (float)s.lp[i][1]);
  }
  if (s.pdir) bhav::add(v, "PATROL", 3, v.x, v.y, v.x + 24.0f * (s.pdir > 0 ? 1 : -1), v.y);
  bhav::record(bh::g_frame_no.load(std::memory_order_relaxed), v);
#else
  (void)base, (void)obj, (void)c, (void)s;
#endif
}
// "only my AI": kStartWrite's state for class c, written while the field still holds `from` (before each mode-2 think,
// so before the next vt+0x6C). False: c has a kStartWrite entry whose words are off or not checked (its mode-2 copy then
// runs its own AI); true otherwise (written, not needed, or the field not readable: nothing written)
static bool bcx_start_write(int c, uint8_t* base, uint32_t obj) {
  const uint8_t k = g_bcx.start_wr[c];
  if (!k) {
    for (const StartWrite& sw : kStartWrite)
      if (!strcmp(sw.name, bcx_base_name(c))) {
        if (!g_bcx.start_wr_logged[c]) {
          g_bcx.start_wr_logged[c] = true;
          logf("bcx: %s: \"only my AI\" refused (its start state's words were not checked as known): its own AI runs",
               bcx_base_name(c));
        }
        return false;
      }
    return true;
  }
  const StartWrite& sw = kStartWrite[k - 1];
  if (!gok(base, obj + sw.off, 4)) return true;
  const uint32_t s = ld32(base, obj + sw.off);
  if (sw.wait) {   // (`wait` until its target +96/+100 is filled: see kStartWrite)
    if (s != sw.from && s != sw.wait && s != sw.to) return true;
    const bool tgt = gok(base, obj + 96, 8) && (bcx_ldf(base, obj + 96) != 0 || bcx_ldf(base, obj + 100) != 0);
    const uint32_t want = tgt ? sw.to : sw.wait;
    if (s == want) return true;
    st32(base, obj + sw.off, want);
    if (want == sw.to && !g_bcx.start_tgt_logged[c]) {   // (its first target, once: the log below has its first write)
      g_bcx.start_tgt_logged[c] = true;
      logf("bcx: %s object %08X: only my AI: a target (%.0f, %.0f): its state +0x%X %u -> %u (kStartWrite)", sw.name,
           (unsigned)obj, bcx_ldf(base, obj + 96), bcx_ldf(base, obj + 100), (unsigned)sw.off, (unsigned)s,
           (unsigned)sw.to);
    }
  } else {
    if (s != sw.from) return true;
    st32(base, obj + sw.off, sw.to);
  }
  if (!g_bcx.start_wr_logged[c]) {
    g_bcx.start_wr_logged[c] = true;
    logf("bcx: %s object %08X: only my AI: its state +0x%X %u -> %u (kStartWrite)", sw.name, (unsigned)obj,
         (unsigned)sw.off, (unsigned)s, (unsigned)ld32(base, obj + sw.off));
  }
  return true;
}

// "only my AI" for a TF_DM class (the demons): false when its kDmSync words were off or not checked (its mode-2 copy
// then runs its own AI, logged once: without dm_sync its part would never be placed, stepped or posed)
static bool bcx_dm_ok(int c) {
  const TurnClass* t = bcx_turn(c);
  if (!t || !(t->flags & TF_DM) || g_bcx.dm_sync_ok[c]) return true;
  if (!g_bcx.dm_sync_logged[c]) {
    g_bcx.dm_sync_logged[c] = true;
    logf("bcx: %s: \"only my AI\" refused (its part's think words were not checked as known): its own AI runs",
         bcx_base_name(c));
  }
  return false;
}

static void bcx_think_in(int c, void* ctx, uint8_t* base, uint32_t obj) {
  // (a Dracula copy's later forms are adopted from its controller's update, dra_ctl_vt14: the controller never thinks.
  // The two hooks below never run for a Dracula copy either, and it needs neither: x1dr00 is data only, so its only boss
  // poke is EC 00 (a mini-boss, never +467; the stock update ends the stage on DRA3's death), and the tools give no boss
  // copy own sounds (customenemies.py: "not bosses"). B-proxy-dra-ctl-think-hooks, 2026-12-08)
  BcxEnemy* e = bcx_enemy(c, obj, base);
  const BcxCfg* cf = e && e->cfg >= 0 ? &g_bcx.cfg[e->cfg] : nullptr;
  if (cf && cf->snd_n && g_bcx.snd_ok) bcx_snd_think(ctx, base, g_bcx.cfg[e->cfg]);   // (its own sounds' bank)
  // made a boss (bcx_read_poke): its defeat, as the exe bosses' own code does: +467 once it is dying (+466)
  if (cf && cf->boss == 1 && gok(base, obj + 466, 2, 1) && base[obj + 466] && !base[obj + 467]) {
    base[obj + 467] = 1;
    logf("bcx: %s object %08X defeated (+467 set)", cf->name, (unsigned)obj);
  }
  // Gergoth that keeps the floor: "fall done" kept set (our factory sets it after his constructor 0x8228E608, its only
  // writer of 0; a second guard, should another path clear it)
  if (cf && cf->fall_done && gok(base, obj + 0xF3C1, 1, 1) && !base[obj + 0xF3C1]) base[obj + 0xF3C1] = 1;
  if (cf) e->g_mul = cf->gravity != 1.0f && bcx_info(c).collides ? cf->gravity : 0.0f;
  if (cf && e->g_mul != 0) bcx_grav_start(c, base, obj, *e);
  if (!cf || !cf->mode) {
    if (!cf || e->g_mul == 0) {
      g_bcx.o_think[c](ctx, base);
      return bcx_axe_paths(ctx, base, c, obj, e, cf);   // (no settings: e->own_spr is false, nothing done)
    }
    bcx_grav_own(base, obj, *e);
    g_bcx.o_think[c](ctx, base);
    bcx_ok_drop();   // (its own code may have freed memory: the check below reads again)
    bcx_grav_after(c, base, obj, *e);
    bcx_axe_paths(ctx, base, c, obj, e, cf);
    return;
  }
  if (cf->mode == 2 && (!bcx_dm_ok(c) || !bcx_start_write(c, base, obj))) {   // (its words not as known: its own AI)
    if (e->g_mul != 0) bcx_grav_own(base, obj, *e);
    g_bcx.o_think[c](ctx, base);
    bcx_ok_drop();
    if (e->g_mul != 0) bcx_grav_after(c, base, obj, *e);
    return bcx_axe_paths(ctx, base, c, obj, e, cf);
  }
  if (!g_bcx.logged_think[c]) {
    g_bcx.logged_think[c] = true;
    logf("bcx: %s's AI runs (%s, mode %d)", cf->name, bcx_base_name(c), cf->mode);
  }
  double dt;
  memcpy(&dt, (uint8_t*)ctx + HOD_CTX_F1, 8);
  uint8_t save[kCtxSaved];
  memcpy(save, ctx, kCtxSaved);
  auto own = [&]() {
    if (e->g_mul != 0) bcx_grav_own(base, obj, *e);
    g_bcx.o_think[c](ctx, base);
    bcx_ok_drop();   // (its own code may have freed memory)
    if (e->g_mul != 0) bcx_grav_after(c, base, obj, *e);
    uint8_t fpcache[4];
    memcpy(fpcache, (uint8_t*)ctx + HOD_CTX_FPSCR, 4);
    memcpy(ctx, save, kCtxSaved);
    memcpy((uint8_t*)ctx + HOD_CTX_FPSCR, fpcache, 4);
    bcx_axe_paths(ctx, base, c, obj, e, cf);   // (the axes this call threw: before their first update)
  };
  hodexe::Services sv = bcx_services();
  bcx_turn_services(sv, c);
  bcx_ok_drop();
  hodexe::Senses view;   // (the AI view: only while a script asks, bhav::armed)
#ifdef HOD_FEATURE_BEHAVIOUR
  if (bhav::armed(GetTickCount64())) sv.view = &view;
#endif
  t_okc.on = true;   // (the region cache for this think's checks)
  hodexe::think(ctx, base, obj, dt, cf->mode, *cf->prg, e->ai, sv, bcx_info(c), own);
  t_okc.on = false;
  if (sv.view) bcx_ai_view(base, obj, c, view);
  if (g_ep_ai_moved && e->ai.move >= 0) g_ep_ai_moved(obj);
  bcx_ok_drop();
  uint8_t fpcache[4];
  memcpy(fpcache, (uint8_t*)ctx + HOD_CTX_FPSCR, 4);
  memcpy(ctx, save, kCtxSaved);
  memcpy((uint8_t*)ctx + HOD_CTX_FPSCR, fpcache, 4);
}

// The clone's own main sprite, as sub_82242170 makes the class's (same exe functions, our path):
// "<drive>:data/opd/enemy/<name with _ for .>/p_<stem>.opd" (or that folder's file its "opd" line names: bcx_read_opd;
// the class's extra parts, sub_82242600 / sub_82242C88, load the same obj+0x34 path), the drive of the clone's package (its record name's +92
// entry, else the package in its name), the stem the class's constant name at obj+0x30 (the opd's own file names).
// All or nothing: when the sprite can't be made, loaded (no readable inner object at +4 afterwards) or listed,
// obj+0x34 gets its text from before back and nothing is listed, so the class draws its stock look, never half of
// our folder (its extra parts load from obj+0x34).
static bool bcx_own_sprite(void* ctx, uint8_t* base, uint32_t obj, const BcxCfg& cf) {
  uint32_t sp;
  if (!g_bcx.spr_load || !bcx_frame(ctx, base, &sp)) return false;
  char stem[16], drive[16];
  if (!bcx_cstr(base, ld32(base, obj + 0x30), stem, sizeof stem, "_")) return false;
  uint32_t mgr = ld32(base, kMgrGlobal);
  if (!gok(base, mgr, 0x80)) return false;
  int64_t node = tree_find(base, ld32(base, mgr + 0x60), cf.hash);
  const char* dot = strrchr(cf.name, '.');
  uint32_t pkg = node > 0 ? ld32(base, (uint32_t)node + 0x10) : (uint32_t)((dot[1] - '0') * 10 + (dot[2] - '0'));
  uint32_t table = ld32(base, kPkgTable);
  uint64_t r = 0;
  uint64_t a2[2] = {table, pkg};
  if (!table || !bcx_call(ctx, base, g_bcx.pkg_entry, a2, 2, nullptr, &r) || !bcx_cstr(base, (uint32_t)r, drive, sizeof drive, ""))
    return false;
  char folder[17] = {};
  memcpy(folder, cf.name, strlen(cf.name));
  folder[dot - cf.name] = '_';
  char path[160];
  // (its "opd" line: the file under the copy's own name, so the game's bare-name key is its own; else as before)
  int n = cf.opd[0] ? snprintf(path, sizeof path, "%s:data/opd/enemy/%s/%s", drive, folder, cf.opd)
                    : snprintf(path, sizeof path, "%s:data/opd/enemy/%s/p_%s.opd", drive, folder, stem);
  if (n <= 0 || n >= (int)sizeof path) return false;
  // obj+0x34 as it was (a std::string: its text, put back when this fails midway); not readable: no own sprite
  uint32_t s34 = obj + 0x34;
  if (!gok(base, s34, 0x1C)) return false;
  uint32_t old_len = ld32(base, s34 + 0x14), old_ptr = ld32(base, s34 + 0x18) >= 0x10 ? ld32(base, s34 + 4) : s34 + 4;
  if (old_len >= 0x100 || (old_len && !gok(base, old_ptr, old_len, 1))) return false;
  // our data in the frame: the temporary std::string at +0x100 (0x1C bytes), the sprite pointer at +0x120, the path at
  // +0x140 (up to 160 bytes), a second temporary std::string at +0x1E0, obj+0x34's old text at +0x200 (up to 0x100)
  uint32_t tmp = sp + kFrameData, slot = sp + kFrameData + 0x20, cpath = sp + kFrameData + 0x40,
           tmp2 = sp + kFrameData + 0xE0, cold = sp + kFrameData + 0x100;
  memcpy(base + cpath, path, n + 1);
  memmove(base + cold, base + old_ptr, old_len);
  base[cold + old_len] = 0;
  uint64_t a[4] = {tmp, cpath};
  if (!bcx_call(ctx, base, g_bcx.str_make, a, 2, nullptr, &r)) return false;
  uint64_t af[3] = {tmp, 1, 0};
  uint64_t as[4] = {s34, tmp, 0, 0xFFFFFFFFull};
  bcx_call(ctx, base, g_bcx.str_assign, as, 4, nullptr, &r);
  auto undo = [&]() {   // obj+0x34 back to its old text; the temporary freed
    uint64_t m2[2] = {tmp2, cold}, r2 = 0;
    if (bcx_call(ctx, base, g_bcx.str_make, m2, 2, nullptr, &r2)) {
      uint64_t as2[4] = {s34, tmp2, 0, 0xFFFFFFFFull}, af2[3] = {tmp2, 1, 0};
      bcx_call(ctx, base, g_bcx.str_assign, as2, 4, nullptr, &r2);
      bcx_call(ctx, base, g_bcx.str_free, af2, 3, nullptr, &r2);
    }
    bcx_call(ctx, base, g_bcx.str_free, af, 3, nullptr, &r);
    return false;
  };
  uint64_t aa[3] = {gok(base, kHeapHolder, 0x30) ? ld32(base, kHeapHolder + 0x2C) : 0, 0x54, 0};
  uint64_t spr = 0;
  bool made = aa[0] && bcx_call(ctx, base, g_bcx.alloc, aa, 3, nullptr, &spr) && spr && gok(base, (uint32_t)spr, 0x54);
  if (made) {
    uint64_t am[1] = {spr};
    made = bcx_call(ctx, base, g_bcx.spr_make, am, 1, nullptr, &spr) && spr && gok(base, (uint32_t)spr, 0x54) &&
           ld32(base, (uint32_t)spr) == kSpriteVtable;
  }
  if (!made) return undo();
  // its load (vt+0x34 = sub_8225BF80, resolved at the first stage) with the path as obj+0x34 holds it now
  uint32_t ptr = ld32(base, s34 + 0x18) >= 0x10 ? ld32(base, s34 + 4) : s34 + 4;
  uint64_t al[3] = {spr, ptr, 0};
  if (!bcx_call(ctx, base, g_bcx.spr_load, al, 3, nullptr, &r)) return undo();
  uint32_t inner = ld32(base, (uint32_t)spr + 4);   // (what a loaded sprite has: the opd's data)
  if (!inner || !gok(base, inner, hodexe::kInnerMin, 4)) return undo();
  // into the sprite list at +0x104 (push_back, or the exe's insert when full)
  uint32_t v = obj + 0x104, beg = ld32(base, v + 4), end = ld32(base, v + 8), cap = ld32(base, v + 0xC);
  if (beg && end >= beg && cap > end && gok(base, end, 4)) {
    st32(base, end, (uint32_t)spr);
    st32(base, v + 8, end + 4);
  } else {
    st32(base, slot, (uint32_t)spr);
    uint64_t ai[3] = {v, end, slot};
    if (!bcx_call(ctx, base, g_bcx.vec_insert, ai, 3, nullptr, &r)) return undo();
  }
  base[obj + 0x119] = 1;
  bcx_call(ctx, base, g_bcx.str_free, af, 3, nullptr, &r);
  if (!g_bcx.logged_draw[cf.cls]) {   // (once per class: every spawned clone would fill the log)
    g_bcx.logged_draw[cf.cls] = true;
    logf("bcx: %s draws from %s (further %s clones are not logged)", cf.name, path, bcx_base_name(cf.cls));
  }
  return true;
}

static void bcx_vt8_body(int c, void* ctx, uint8_t* base, uint32_t obj, BcxEnemy* e) {
  const BcxCfg* cf = e && e->cfg >= 0 ? &g_bcx.cfg[e->cfg] : nullptr;
  if (!cf || !cf->sprites || !g_bcx.sprites_ok || !bcx_sprite_class(c)) return g_bcx.o_vt8[c](ctx, base);
  uint8_t save[kCtxSaved];
  memcpy(save, ctx, kCtxSaved);
  uint32_t name = ld32(base, obj + 0x30);
  uint8_t b17 = base[obj + 0x17];
  if (e) e->own_spr = false;
  if (!bcx_own_sprite(ctx, base, obj, *cf)) {
    if (!g_bcx.logged_vt8[c]) {
      g_bcx.logged_vt8[c] = true;
      logf("bcx: %s: its own sprites could not be made: drawn as %s", cf->name, bcx_base_name(c));
    }
    return g_bcx.o_vt8[c](ctx, base);
  }
  if (e) e->own_spr = true;
  // the class's own first update with "no name": sub_82240B88 skips its main load (and marks +0x17, put back), the
  // extra parts load from obj+0x34, our path
  st32(base, obj + 0x30, 0);
  g_bcx.o_vt8[c](ctx, base);
  st32(base, obj + 0x30, name);
  base[obj + 0x17] = b17;
  uint8_t fpcache[4];
  memcpy(fpcache, (uint8_t*)ctx + HOD_CTX_FPSCR, 4);
  memcpy(ctx, save, kCtxSaved);
  memcpy((uint8_t*)ctx + HOD_CTX_FPSCR, fpcache, 4);
}
// The class's first update (vt+8; Persephone's multiplies +232 by 0.5, 0x82342F7C). The game calls it once, before the
// object's first think (G1 review, read in the binary: the object manager's step handler sub_825BF680 calls vt+8 on
// each object whose +0x14 is still 0 (0x825BF74C..0x825BF76C), on scheduler channel +0x20 (registered at
// 0x825BE184..0x825BE1A4); the think, vt+0x1C -> sub_822417E0 -> vt+0x70 at 0x82241978, runs from the object's handler
// sub_825BD7D0 on channel +0x24 (registered at 0x825BF308..0x825BF328); and the scheduler's setup sub_825C2280 orders
// channel +0x20 before +0x24, 0x825C2598..0x825C25B4). So our think finds her 0.5 already there. Should a first update
// ever run after a think wrote the product (g_set set), the class's own value goes back around it as around its think
// (bcx_grav_own / bcx_grav_after), so she still gets 0.5 x k, never 0.5 x k x k.
static void bcx_vt8(int c, void* ctx, uint8_t* base) {
  uint32_t obj = (uint32_t)reg(ctx, 3);
  BcxEnemy* e = bcx_enemy(c, obj, base);
  const bool grav = e && e->g_mul != 0 && e->g_set != 0;
  if (grav) bcx_grav_own(base, obj, *e);
  bcx_vt8_body(c, ctx, base, obj, e);
  if (grav) {
    bcx_ok_drop();   // (its own code may have freed memory: the check below reads again)
    bcx_grav_after(c, base, obj, *e);
  }
}

// Turning with the game's own code (hodai_exe.h ExeHost::turn_to), checked at the first stage, each part fail closed:
// - the flip read-back: the sprite vtable's vt+0x74 holds sub_8223F9C8 (lwz r3,0x30(r3); blr)
// - the face helper sub_82242A88: lwz r11,0x10C(r3) / lwz r10,0x108(r3) (its +260 list), the vt+0x70 load
//   0x82242BBC and std r11,0x78(r31) 0x82242C70 (+120/+124), and the constants it compares with (+-1e-5); without it
//   every turn writes +120 alone (the last resort, nothing drawn differently)
// - each class's sites (kTurn); a class whose sites differ is turned with the face helper
// - frank's sub_82316D90 and the dm classes' sub_8234EEB8: their +260 / +244 loads, the field stores, the constants
//   (0.0 compared, 1.0 / -1.0 stored at 0x82102FDC / 0x821030C8); else their flips alone
// - the sprite place calls (place_ok): sub_822400E0's validity call (0x82240108), sub_82271ED0's call of
//   sub_82240070 (0x82271F8C) and the sprite vtable's vt+0x38 sub_8223F8C8 (its two stores); the axe knight's and
//   maze's preambles need them (else nothing of those preambles is done)
// - the axe knight's preamble (0x822F3324 vt+0x74, 0x822F333C its side +0xF3F0, 0x822F34A0 +0xF3E8, 0x822F34AC
//   +0xF3B8, 0x822F3580 bl sub_82271ED0, 0x822F35A8 vt+0x70; the constants 1.0 / -1.0 / 10.0 it reads)
// - pros's turn (pros_ok, part of its turn_ok; its own words are its kTurn sites): the angles 10.0 / -10.0 it reads
//   (lfs f31,0xA3C(r26) / lfs f31,0x123C(r7)) with li r28,0 / li r28,2, the vectors -1 / 1 / 0 (0x821F8A50 /
//   0x821F8AB0 / 0x821F8AD0) it builds +0x127E8 from; sub_82281500 (stfs f2 / f1 into its point, mr r5,r6, li r6,0,
//   bl sub_82240070) and sub_82240070's index check (bl sub_82240C18) and vt+0x38 call; sub_82232BA0's manager load
//   and result; the object its activation builds (bl sub_82250A78 0x823432E8, li r11,0x10 / stw r11,0x70(r30),
//   addi r10,r10,0x281C) and sub_82250A78's vtable stores (0x821E1A18 at +0, 0x821E1A54 at +0x3C)
// - the sprite's visibility store sub_8225BF70 (stb r4,0xC(r3); blr: show_ok)
// - a class whose turn writes a side field as +-1.0: the constants 1.0 / -1.0 / 0.0; maze: 3.0 (0x821BE748)
template <typename CodeIs>
static void bcx_check_turns(CodeIs code_is) {
  auto f32 = [&](uint32_t a, uint32_t bits) { return code_is(a, bits); };
  g_bcx.get_ok = code_is(kSpriteVtable + 0x74, kFnSprGetFlip) && code_is(kFnSprGetFlip, 0x80630030u) &&
                 code_is(kFnSprGetFlip + 4, 0x4E800020u);
  bool consts = f32(0x82102FDC, 0x3F800000u) && f32(0x821030C4, 0) && f32(0x821030C8, 0xBF800000u);
  g_bcx.face_ok = g_bcx.face_to && code_is(kFnFaceTo + 0x10, 0x8163010Cu) && code_is(kFnFaceTo + 0x18, 0x81430108u) &&
                  code_is(0x82242BBC, kLwzVt70) && code_is(0x82242C70, 0xF97F0078u) &&
                  f32(0x8210378C, 0x3727C5ACu) && f32(0x821DFAF4, 0xB727C5ACu);
  if (!g_bcx.face_ok) logf("bcx: the face helper is not the one the tools know (or its code can't be read): turning writes +120 only");
  g_bcx.frank_ok = g_bcx.frank_turn && consts && code_is(kFnFrankTurn + 0x1C, 0x3BCB2FDCu) &&
                   code_is(kFnFrankTurn + 0x20, 0x81630108u) && code_is(kFnFrankTurn + 0x64, 0x817F00F8u) &&
                   code_is(kFnFrankTurn + 0xD0, 0x616BF3F0u) && code_is(kFnFrankTurn + 0xD4, 0x7C1F5D2Eu);
  g_bcx.dm_ok = g_bcx.dm_turn && consts && code_is(kFnDmTurn + 0x1C, 0x3BCB2FDCu) && code_is(kFnDmTurn + 0x20, 0x81630108u) &&
                code_is(kFnDmTurn + 0x48, 0x817F00F8u) && code_is(kFnDmTurn + 0x70, 0x616BF3A8u) &&
                code_is(kFnDmTurn + 0x78, 0x6148F3C0u) && code_is(kFnDmTurn + 0x84, 0x912B0028u) &&
                code_is(kFnDmTurn + 0xE4, 0x914B0010u) && code_is(kFnDmTurn + 0xE8, 0x7C1F452Eu);
  g_bcx.place_ok = g_bcx.spr_pos && g_bcx.spr_place && code_is(kFnSprPos + 0x28, bl_word(kFnSprPos + 0x28, 0x82240C18)) &&
                   code_is(0x82271F8C, bl_word(0x82271F8C, kFnSprOffSet)) && code_is(kSpriteVtable + 0x38, hodexe::kFnSprOffBox) &&
                   code_is(0x8223F8C8, 0x81640000u) && code_is(0x8223F8CC, 0x91630010u);
  g_bcx.axe_ok = g_bcx.place_ok && consts && f32(0x82103B00, 0x41200000u) &&
                 code_is(0x822F3324, 0x816B0074u) && code_is(0x822F333C, 0x3B5AF3F0u) && code_is(0x822F34A0, 0x3A52F3E8u) &&
                 code_is(0x822F34AC, 0x617DF3B8u) && code_is(0x822F3580, bl_word(0x822F3580, kFnSprPlace)) &&
                 code_is(0x822F35A8, kLwzVt70);
  g_bcx.pros_ok = g_bcx.handle_obj && g_bcx.spr_off && consts && f32(0x82103B00, 0x41200000u) &&
                  f32(0x821C123C, 0xC1200000u) && f32(0x821F8A50, 0xBF800000u) && f32(0x821F8AB0, 0x3F800000u) &&
                  f32(0x821F8AD0, 0) && code_is(0x823466C8, 0xC3FA0A3Cu) && code_is(0x82346724, 0xC3E7123Cu) &&
                  code_is(0x823466D8, 0x3B800000u) && code_is(0x82346714, 0x3B800002u) &&
                  code_is(kFnSprOff + 0x14, 0xD0410060u) && code_is(kFnSprOff + 0x2C, 0x7CC53378u) &&
                  code_is(kFnSprOff + 0x34, 0x38C00000u) && code_is(kFnSprOff + 0x38, 0xD0210050u) &&
                  code_is(kFnSprOff + 0x68, bl_word(kFnSprOff + 0x68, kFnSprOffSet)) &&
                  code_is(kFnSprOffSet + 0x24, bl_word(kFnSprOffSet + 0x24, 0x82240C18)) && code_is(kFnSprOffSet + 0x5C, 0x816B0038u) &&
                  code_is(kFnHandleObj + 0x14, 0x816BD8F0u) && code_is(kFnHandleObj + 0xC8, 0x7FE3FB78u) &&
                  code_is(0x823432E8, bl_word(0x823432E8, kFnProsPart)) && code_is(0x82343300, 0x39600010u) &&
                  code_is(0x82343308, 0x917E0070u) && code_is(0x8234331C, 0x394A281Cu) &&
                  code_is(kFnProsPart + 0x28, 0x39291A18u) && code_is(kFnProsPart + 0x2C, 0x39081A54u) &&
                  code_is(kFnProsPart + 0x38, 0x913F0000u) && code_is(kFnProsPart + 0x3C, 0x911F003Cu);
  g_bcx.show_ok = g_bcx.spr_show && code_is(kFnSprShow, 0x9883000Cu) && code_is(kFnSprShow + 4, 0x4E800020u);
  int bad = 0;
  for (int c = 0; c < kNumBase; c++) {
    const TurnClass* t = bcx_turn(c);
    if (!t) continue;
    bool ok = t->kind == CI::TURN_FACE ? g_bcx.face_ok : true;
    for (const TurnSite& st : t->site) {
      if (!st.at) continue;
      ok = ok && code_is(st.at, st.word ? st.word : bl_word(st.at, t->fn));
    }
    for (const CI::Side& sd : t->side)
      if (sd.kind == CI::SIDE_F32) ok = ok && consts;
    if (t->extra & CI::EXTRA_PROS) ok = ok && g_bcx.pros_ok;
    if (t->flags & TF_MAZE) ok = ok && consts && f32(0x821BE748, 0x40400000u);
    g_bcx.turn_ok[c] = ok;
    if (!ok) {
      bad++;
      logf("bcx: %s's own turn code is not as the tools know it (or can't be read): its clones turn with the face helper", t->name);
    }
  }
  (void)bad;
  bool pos_ok = true;   // (each class's own wall / ledge check: the sprite position words, then its own)
  for (const TurnSite& st : kOwnPos) pos_ok = pos_ok && code_is(st.at, st.word);
  bool box_ok = true;   // (the frame's hitbox count, for the checks that read a box: fm68's, evil's)
  for (const TurnSite& st : kOwnBox) box_ok = box_ok && code_is(st.at, st.word);
  g_bcx.box_frame = box_ok ? bcx_host_fn(kFnBoxFrame) : nullptr;
  g_bcx.box_count = box_ok ? bcx_host_fn(kFnBoxCount) : nullptr;
  box_ok = box_ok && g_bcx.box_frame && g_bcx.box_count;
  for (const OwnCheck& oc : kOwnCheck) {
    int c = bcx_class(oc.name);
    if (c < 0) continue;
    bool ok = pos_ok && (oc.kind == hodexe::OWN_AXE || box_ok);
    for (size_t k = 0; k < oc.n; k++) ok = ok && code_is(oc.site[k].at, oc.site[k].word);
    g_bcx.own_fn[c] = ok ? bcx_host_fn(oc.fn) : nullptr;
    g_bcx.own_kind[c] = g_bcx.own_fn[c] ? oc.kind : uint8_t(hodexe::OWN_NONE);
    if (!g_bcx.own_fn[c])
      logf("bcx: %s's own wall / ledge check is not as the tools know it: its own turns are seen with the engine's probes", oc.name);
  }
  for (const AirClass& ac : kAirG) {   // (the gravity its think adds while airborne: its words, then the constant)
    int c = bcx_class(ac.name);
    if (c < 0) continue;
    bool ok = f32(ac.at, ac.bits);
    for (const TurnSite& st : ac.site) ok = ok && (!st.at || code_is(st.at, st.word));
    float g;
    memcpy(&g, &ac.bits, 4);
    if (ac.per_frame) g_bcx.air_f[c] = ok && g > 0 && g <= float(hodgame::kAirFMax) ? g : 0.0f;
    else g_bcx.air_g[c] = ok && g > 0 && g <= float(hodgame::kAirGMax) ? g : 0.0f;
    g_bcx.air_g2[c] = ok && ac.add2_off ? g_bcx.air_g[c] : 0.0f;   // (the same constant again: f30 at 0x822F3C68)
    if (!ok) logf("bcx: %s's airborne gravity is not as the tools know it: its jumps beside its own AI are solved without it", ac.name);
  }
  if (int c = bcx_class("halfh"); c >= 0) {   // (halfh's skid writes vy: kVyKeepHalfh's words)
    bool ok = true;
    for (const TurnSite& st : kVyKeepHalfh) ok = ok && code_is(st.at, st.word);
    g_bcx.vy_keep_ok[c] = ok;
    if (!ok) logf("bcx: halfh's skid is not as the tools know it: its AI jumps are not kept through the skid");
  }
  for (size_t i = 0; i < sizeof kStartWrite / sizeof kStartWrite[0]; i++) {   // ("only my AI"'s start state: its words)
    const StartWrite& sw = kStartWrite[i];
    int c = bcx_class(sw.name);
    if (c < 0) continue;
    bool ok = true;
    for (const TurnSite& st : sw.site) ok = ok && (!st.at || code_is(st.at, st.word));
    g_bcx.start_wr[c] = ok ? uint8_t(i + 1) : 0;
    if (!ok) logf("bcx: %s's start state is not as the tools know it: its \"only my AI\" copies run its own AI", sw.name);
  }
  bool dm_shared = g_bcx.dm_latch && g_bcx.dm_step;   // (the demons' part: kDmSync, kDmShared)
  for (const TurnSite& st : kDmShared) dm_shared = dm_shared && code_is(st.at, st.word);
  g_bcx.dm_look_ok = dm_shared;
  for (const TurnSite& st : kDmLook) g_bcx.dm_look_ok = g_bcx.dm_look_ok && code_is(st.at, st.word);
  if (dm_shared && !g_bcx.dm_look_ok) logf("bcx: the demons' part look code is not as the tools know it: opacity / scale / rotate leave their part alone");
  for (const DmClass& dc : kDmSync) {
    int c = bcx_class(dc.name);
    if (c < 0) continue;
    bool ok = dm_shared;
    for (const TurnSite& st : dc.site) ok = ok && code_is(st.at, st.word);
    g_bcx.dm_sync_ok[c] = ok;
    if (!ok) logf("bcx: %s's part code is not as the tools know it: its \"only my AI\" copies run its own AI", dc.name);
  }
  for (const AirTimerClass& at : kAirTimer) {   // (its own timer turn in an air-noise state: its words)
    int c = bcx_class(at.name);
    if (c < 0) continue;
    bool ok = true;
    for (const TurnSite& st : at.site) ok = ok && (!st.at || code_is(st.at, st.word));
    g_bcx.air_tmr_ok[c] = ok;
    if (!ok) logf("bcx: %s's own walk timer is not as the tools know it: a timer turn in the air is turned back on landing", at.name);
  }
}

// at boot (the proxy's bcx_boot, before any guest thread): the exe functions bcx's code calls (null where the host
// has none; each is checked again where it is used)
static void bcx_resolve_fns() {
  g_bcx.alloc = bcx_host_fn(kFnAlloc);
  g_bcx.str_make = bcx_host_fn(kFnStrMake);
  g_bcx.str_assign = bcx_host_fn(kFnStrAssign);
  g_bcx.str_free = bcx_host_fn(kFnStrFree);
  g_bcx.spr_make = bcx_host_fn(kFnSprMake);
  g_bcx.vec_insert = bcx_host_fn(kFnVecInsert);
  g_bcx.pkg_entry = bcx_host_fn(kFnPkgEntry);
  g_bcx.set_anim = bcx_host_fn(kFnSetAnim);
  g_bcx.on_ground = bcx_host_fn(kFnOnGround);
  g_bcx.online = bcx_host_fn(kFnNetOnline);
  g_bcx.wall_l = bcx_host_fn(kFnWallL);
  g_bcx.wall_r = bcx_host_fn(kFnWallR);
  g_bcx.floor_q = bcx_host_fn(kFnFloor);
  g_bcx.cell = bcx_host_fn(kFnCell);
  g_bcx.floor_flag = bcx_host_fn(kFnFloorQ);
  g_bcx.face_to = bcx_host_fn(kFnFaceTo);
  g_bcx.spr_flip = bcx_host_fn(kFnSprFlip);
  g_bcx.spr_pos = bcx_host_fn(kFnSprPos);
  g_bcx.spr_place = bcx_host_fn(kFnSprPlace);
  g_bcx.frank_turn = bcx_host_fn(kFnFrankTurn);
  g_bcx.dm_turn = bcx_host_fn(kFnDmTurn);
  g_bcx.dm_latch = bcx_host_fn(kFnDmLatch);
  g_bcx.dm_step = bcx_host_fn(kFnDmStep);
  g_bcx.handle_obj = bcx_host_fn(kFnHandleObj);
  g_bcx.spr_off = bcx_host_fn(kFnSprOff);
  g_bcx.spr_show = bcx_host_fn(kFnSprShow);
  g_bcx.shot_index = bcx_host_fn(kFnShotIndex);
  g_bcx.shot_make = bcx_host_fn(kFnShotMake);
  g_bcx.sound = bcx_host_fn(kFnSound);
  g_bcx.snd_load = bcx_host_fn(hodsnd::kLoad);
  g_bcx.snd_play = bcx_host_fn(hodsnd::kPlay);
  g_bcx.spr_scale = bcx_host_fn(kFnSprScale);
  g_bcx.water = bcx_host_fn(kFnWater);
  g_bcx.sight = bcx_host_fn(kFnSight);
  g_bcx.fx_make = bcx_host_fn(kFnFxMake);
  g_bcx.fx_reg = bcx_host_fn(kFnFxReg);
}

// at the first ready stage (the proxy's bcx_make_copies, before its copies): the code checks of everything bcx's code
// calls or reads, each part fail closed (a mismatch turns only that part off)
static void bcx_first_checks(uint8_t* base) {
  // the sprite loader as read: its four strings, and sub_82240B88 passing obj+0x30 to it
  static const struct { uint32_t a; const char* s; } kStr[] = {
      {0x821DDF14, "data/opd/"}, {0x821E131C, "enemy/"}, {0x821E1324, "/p_"}, {0x821E1328, ".opd"}};
  bool strs = true;
  for (auto& k : kStr) strs = strs && gok(base, k.a, (uint32_t)strlen(k.s) + 1, 1) && !memcmp(base + k.a, k.s, strlen(k.s) + 1);
  bool code = !gok(base, kFnLoadMain + 0x10, 8) ||   // (the code where the guest image can be read: lwz r4,0x30(r3); mr r31,r3)
              (ld32(base, kFnLoadMain + 0x10) == 0x80830030 && ld32(base, kFnLoadMain + 0x14) == 0x7C7F1B78);
  // (the sprite's load: the slot vt+0x34 of the sprite vtable holds the function the tools know, and it is one here)
  bool slot = gok(base, kSpriteVtable, 0x38) && ld32(base, kSpriteVtable + 0x34) == kFnSprLoad;
  g_bcx.spr_load = slot ? bcx_host_fn(kFnSprLoad) : nullptr;
  g_bcx.sprites_ok = strs && code && g_bcx.str_make && g_bcx.str_assign && g_bcx.str_free && g_bcx.spr_make &&
                     g_bcx.vec_insert && g_bcx.pkg_entry && g_bcx.spr_load;
  if (!g_bcx.sprites_ok) logf("bcx: the sprite loader is not the one the tools know: own sprites off");
  {   // the Axe Knight's thrown axe (bcx_axe_paths; docs/research/ai_copies/axe_am.md "Its thrown axe"): its think's
      // throw calls sub_822F6DE0; the axe's constructor names it "axe_am" (0x821E1758) on the shot base, which builds
      // +0x12C's path (sub_82484C30); its vtable's first update (vt+8 0x824990F0) loads +0x12C (li r4,0x1F; bl
      // 0x824838C8) when +0x192 is set, else the fixed ub01 (0x821EA2EC); the object manager runs vt+8 once while +0x14 is 0
    auto ok_word = [&](uint32_t a, uint32_t w) { return gok(base, a, 4) && ld32(base, a) == w; };
    g_bcx.axe_spr_ok = g_bcx.sprites_ok && ok_word(0x822F32B8, bl_word(0x822F32B8, 0x822F6DE0)) &&
                       ok_word(0x82498EB8, 0x3D60821Eu) && ok_word(0x82498EC8, 0x388B1758u) &&
                       ok_word(0x82498EDC, bl_word(0x82498EDC, 0x82481D60)) && ok_word(0x82498EF0, 0x3929A310u) &&
                       ok_word(0x82498F00, 0x913F0000u) && ok_word(0x821EA318, 0x824990F0u) &&
                       ok_word(0x82499150, 0x897F0192u) && ok_word(0x82499160, 0x41820020u) &&
                       ok_word(0x82499164, 0x3880001Fu) && ok_word(0x8249916C, bl_word(0x8249916C, 0x824838C8)) &&
                       ok_word(0x82499180, 0x3D60821Fu) && ok_word(0x82499188, 0x388BA2ECu) &&
                       ok_word(0x82482060, bl_word(0x82482060, 0x82484C30)) && ok_word(0x825BF74C, 0x89630014u) &&
                       ok_word(0x825BF754, 0x4082001Cu) && ok_word(0x821E1758, 0x6178655Fu);   // ("axe_")
    if (g_bcx.sprites_ok && !g_bcx.axe_spr_ok)
      logf("bcx: the Axe Knight's thrown axe is not as the tools know it: copies' axes draw in the stock colours");
  }
  // the AI's probes: each service calls the query the tools know, after the stage pointer's load (where the guest
  // image can be read); and the shot path: the DLC queue drain's calls of the index, the heap (460 bytes) and the full
  // shot's constructor. A mismatch turns only that part off (wall_ahead / ledge_ahead read 0; shoot does nothing).
  // Fail closed: a code word that can't be read turns the part off too (these call into the game on every think;
  // phase 1's checks above, the loader's and the map insert's, keep passing where the image can't be read: shipped
  // and tested in the game that way, and each has other gates before anything is written)
  auto code_is = [&](uint32_t pc, uint32_t word) { return gok(base, pc, 4) && ld32(base, pc) == word; };
  const uint32_t kStageLoad = 0x814AD918;   // lwz r10,-0x26e8(r10): the stage pointer 0x8291D918
  g_bcx.probes_ok = g_bcx.wall_l && g_bcx.wall_r && g_bcx.floor_q &&
                    code_is(kFnWallL + 0x18, kStageLoad) && code_is(kFnWallL + 0x28, bl_word(kFnWallL + 0x28, 0x823C2468)) &&
                    code_is(kFnWallR + 0x18, kStageLoad) && code_is(kFnWallR + 0x28, bl_word(kFnWallR + 0x28, 0x823C2720)) &&
                    code_is(kFnFloor + 0x14, kStageLoad) && code_is(kFnFloor + 0x28, bl_word(kFnFloor + 0x28, 0x823C2D80));
  if (!g_bcx.probes_ok) logf("bcx: the collision probes are not the ones the tools know (or their code can't be read): wall_ahead / ledge_ahead read 0");
  // the cell type query: the stage pointer's high half in the left probe service (lis r10,0x8292 at +0xC: with the
  // load checked above, kStageVar), its head (std r31,-8(r1); lwz r6,20(r3); cmplwi cr6,r6,0), the wall loop of sub_82243EA8
  // calling it and the two slope sets at the places read (0x82244348 / 0x822443CC, 0x82244360 / 0x82244380), and
  // the sets' first words (clrlwi r11,r3,24; cmplwi cr6,r11,0x41 / 0x43)
  g_bcx.cells_ok = g_bcx.probes_ok && g_bcx.cell && code_is(kFnWallL + 0xC, 0x3D408292u) && code_is(kFnCell, 0xFBE1FFF8u) && code_is(kFnCell + 4, 0x80C30014u) &&
                   code_is(kFnCell + 8, 0x2B060000u) && code_is(0x82244348, bl_word(0x82244348, kFnCell)) &&
                   code_is(0x822443CC, bl_word(0x822443CC, kFnCell)) && code_is(0x82244360, bl_word(0x82244360, kFnSlopeA)) &&
                   code_is(0x82244380, bl_word(0x82244380, kFnSlopeB)) && code_is(kFnSlopeA, 0x546B063Eu) &&
                   code_is(kFnSlopeA + 4, 0x2B0B0041u) && code_is(kFnSlopeB, 0x546B063Eu) && code_is(kFnSlopeB + 4, 0x2B0B0043u);
  if (g_bcx.probes_ok && !g_bcx.cells_ok)
    logf("bcx: the cell type query is not the one the tools know (or its code can't be read): slopes use the fallback rules");
  // the floor query with the fall-through flag: its head keeps r6 (mr r25,r6 at +0x1C) and loads the stage pointer
  // itself (lwz r27,-0x26E8(r11) at +0x20), and sub_82243EA8 calls it with li r6,1 for an object with +300 set
  // (0x8224408C / 0x82244090; the feet loop's call at 0x82244A30)
  g_bcx.fall_ok = g_bcx.probes_ok && g_bcx.floor_flag && code_is(kFnFloorQ + 0x1C, 0x7CD93378u) &&
                  code_is(kFnFloorQ + 0x20, 0x836BD918u) && code_is(0x8224408C, 0x38C00001u) &&
                  code_is(0x82244090, bl_word(0x82244090, kFnFloorQ)) && code_is(0x82244A30, bl_word(0x82244A30, kFnFloorQ));
  if (g_bcx.probes_ok && !g_bcx.fall_ok)
    logf("bcx: the floor query's fall-through flag is not as the tools know it (or its code can't be read): clones that fall through platforms are probed as standing on them");
  // the sprite's flip store (stw r4,0x30(r3); blr) and the sprite vtable's slot vt+0x70 holding it
  g_bcx.flip_ok = code_is(kFnSprFlip, 0x90830030u) && code_is(kFnSprFlip + 4, 0x4E800020u) &&
                  code_is(kSpriteVtable + 0x70, kFnSprFlip);
  if (!g_bcx.flip_ok) logf("bcx: the sprite's flip store is not the one the tools know (or its code can't be read): turning does not mirror the drawn sprite");
  bcx_check_turns(code_is);
  // format 2: the picture's stores (vt+0x20 visible, vt+0x38 offset, vt+0x8C colour stw r4,0x38(r3), vt+0x64 rotation
  // stfs f1,0x28(r3) / stfs f1,0x38(r11)), the scale (vt+0x50, its first words), the sound's head (extsw r11,r4 /
  // extsw r10,r5), IsWaterAt's stage load and its collider call, the line test's head (lfs f0,0(r3) / lfs f13,4(r3)),
  // the dust's particle calls (0x822F5384 / 0x822F53BC), the particle's vtable store in its constructor (addi r11,r11,0x8C8
  // with lis r11,0x821E at +0x20) and that vtable's slots, the game state's address in sub_82223348 (lis r11,0x8293 /
  // addi r31,r11,0x3588)
  g_bcx.pic_ok = g_bcx.show_ok && code_is(kSpriteVtable + 0x20, kFnSprShow) && code_is(kSpriteVtable + 0x38, hodexe::kFnSprOffBox) &&
                 code_is(0x8223F8C8, 0x81640000u) && code_is(0x8223F8CC, 0x91630010u) &&
                 code_is(kSpriteVtable + 0x8C, 0x8225C498u) && code_is(0x8225C498, 0x90830038u) && code_is(0x8225C49C, 0x4E800020u) &&
                 code_is(kSpriteVtable + 0x64, 0x8225C238u) && code_is(0x8225C238, 0x81630004u) &&
                 code_is(0x8225C23C, 0xD0230028u) && code_is(0x8225C240, 0xD02B0038u) && code_is(0x8225C244, 0x4E800020u);
  g_bcx.scale_ok = g_bcx.spr_scale && code_is(kSpriteVtable + 0x50, kFnSprScale) && code_is(kFnSprScale, 0x3961FFE0u) &&
                   code_is(kFnSprScale + 4, 0xD021FFE0u);
  g_bcx.sound_ok = g_bcx.sound && code_is(kFnSound + 0xC, 0x7C8B07B4u) && code_is(kFnSound + 0x10, 0x7CAA07B4u);
  g_bcx.snd_ok = g_bcx.snd_load && g_bcx.snd_play && hodsnd::code_ok(code_is);
  if (!g_bcx.snd_ok) logf("bcx: the game's bank load / cue play are not as the tools know them: no own sounds");
  g_bcx.voice_ok = g_bcx.snd_ok && hodsnd::table_ok(code_is);   // (`voice "VX_NAME"`: the sound table's entry by name)
  g_bcx.water_ok = g_bcx.water && code_is(kFnWater + 0x20, 0x83EBD918u) && code_is(kFnWater + 0x34, bl_word(kFnWater + 0x34, 0x823C3F30));
  g_bcx.sight_ok = g_bcx.sight && code_is(kFnSight + 0xC, 0xC0030000u) && code_is(kFnSight + 0x14, 0xC1A30004u);
  g_bcx.hard_ok = code_is(0x82223358, 0x3D008294u) && code_is(0x8222335C, 0x3D608293u) && code_is(0x82223360, 0x3BEB3588u) &&
                  gok(base, kHardVar, 1);
  if (g_bcx.fx_make && g_bcx.fx_reg && code_is(0x822F5384, bl_word(0x822F5384, kFnFxMake)) &&
      code_is(0x822F53BC, bl_word(0x822F53BC, kFnFxReg)) && code_is(0x822F5340, 0x38800090u) &&
      code_is(kFnFxMake + 0x20, 0x3D60821Eu) && code_is(kFnFxMake + 0x28, 0x396B08C8u) && gok(base, kFxVtable, 0x1C)) {
    uint32_t pos = ld32(base, kFxVtable + 0x18), del = ld32(base, kFxVtable);
    if (pos >= kCodeLo && pos < kCodeHi && del >= kCodeLo && del < kCodeHi) {
      g_bcx.fx_pos = bcx_host_fn(pos);
      g_bcx.fx_del = bcx_host_fn(del);
    }
    g_bcx.fx_ok = g_bcx.fx_pos && g_bcx.fx_del;
  }
  logf("bcx: format 2: picture %d, scale %d, sound %d, water %d, sight %d, effect %d, hard %d", g_bcx.pic_ok,
       g_bcx.scale_ok, g_bcx.sound_ok, g_bcx.water_ok, g_bcx.sight_ok, g_bcx.fx_ok, g_bcx.hard_ok);
  // SetAnimation (lhz r10,8(r3); clrlwi r11,r4,16; fmr f13,f1; cmplw cr6,r10,r11) and the airborne query
  // sub_82240348 (clrlwi. r11,r5,24 at +0x10; lbz r3,0x126(r3) at +0x24)
  g_bcx.anim_ok = g_bcx.set_anim && code_is(kFnSetAnim, 0xA1430008u) && code_is(kFnSetAnim + 4, 0x548B043Eu) &&
                  code_is(kFnSetAnim + 8, 0xFDA00890u) && code_is(kFnSetAnim + 12, 0x7F0A5840u);
  if (!g_bcx.anim_ok) logf("bcx: SetAnimation is not the one the tools know (or its code can't be read): anim / attack play nothing");
  bcx_check_attacks(code_is);   // (after anim_ok: an attack that plays an animation needs it)
  // its repeat rule: the same animation with force 0 (clrlwi. r11,r6,24; bne) returns while it loops (+0x48) or its
  // first run is not over (+0x49), 0x8225CED0..0x8225CEF0
  g_bcx.anim_keep = g_bcx.anim_ok && code_is(kFnSetAnim + 0x10, 0x409A0024u) && code_is(kFnSetAnim + 0x14, 0x54CB063Fu) &&
                    code_is(kFnSetAnim + 0x18, 0x4082001Cu) && code_is(kFnSetAnim + 0x1C, 0x89630048u) &&
                    code_is(kFnSetAnim + 0x24, 0x4C820020u) && code_is(kFnSetAnim + 0x28, 0x89630049u) &&
                    code_is(kFnSetAnim + 0x30, 0x4C820020u);
  if (!g_bcx.anim_keep) logf("bcx: SetAnimation's repeat rule is not the one the tools know: anim restarts the animation it is playing");
  bcx_check_waits(code_is);
  g_bcx.ground_ok = g_bcx.on_ground && code_is(kFnOnGround + 0x10, 0x54AB063Fu) && code_is(kFnOnGround + 0x24, 0x88630126u);
  if (!g_bcx.ground_ok) logf("bcx: the airborne query is not the one the tools know (or its code can't be read): on_ground reads 0");
  g_bcx.shots_ok = g_bcx.shot_index && g_bcx.shot_make && g_bcx.alloc &&
                   code_is(0x82252C7C, bl_word(0x82252C7C, kFnShotIndex)) && code_is(0x82252C90, 0x38800000u | kShotSize) &&
                   code_is(0x82252C94, bl_word(0x82252C94, kFnAlloc)) && code_is(0x82252CA8, bl_word(0x82252CA8, kFnShotMake));
  if (!g_bcx.shots_ok) logf("bcx: the shot path is not the one the tools know (or its code can't be read): shoot does nothing");
}
