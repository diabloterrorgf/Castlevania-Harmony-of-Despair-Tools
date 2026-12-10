// savelog.h: log-only hooks on the game's save code (MOD_SAVE_DATA_DESIGN.md §8b.9 checks 1-2; T-api-save-hook-log).
// Dev builds with -DHOD_SAVE_LOG=1 only (work/save_hook_log_1207/build_proxy.cmd); never in a shipped proxy (tools/bin).
// Nothing is changed in the game: every hook logs and passes the call on. Every line starts "savelog:".
//   - 824172F8 (the menu book update, the game thread): its thread id, logged once ("menu thread").
//   - 8259E7B8(mgr, op, arg) (a save job queued): op, arg, LR, three callers up the stack, thread id and whether it is
//     the menu thread. op 2 = write the save (check 2: the LR / callers name the page that committed).
//   - 8259CC08 (op 2's run method, the write) and 8259CF98 (op 3's, the load): entry and return, each with the save
//     manager's +0xE8 (the cached XCONTENT_DATA: 0 = no save known) and +0x20 (the last job's Win32 result), the LR
//     (the job pool's dispatcher: both vtable methods reached through it, R8-e), the thread id and whether it is the
//     menu thread (expected: no, a pool worker).
// The callers are read by the Xbox 360 frame convention (the prologue saves LR at back chain - 8; [r1] is the back
// chain); a frame without a saved LR reads as a wrong or 0 address, so they are hints, the LR is the fact.
#pragma once

#include <atomic>

#include "gamecore.h"
#include "hubcore.h"

namespace savelog {

constexpr uint32_t kSaveMgr = 0x82931EB8;   // (+0x20 the last job's result, +0xE8 the cached XCONTENT_DATA)
static std::atomic<unsigned long> g_menu_tid{0};

static const char* where() {
  const unsigned long m = g_menu_tid.load(std::memory_order_relaxed);
  if (!m) return "menu thread not seen yet";
  return m == GetCurrentThreadId() ? "menu thread" : "not the menu thread";
}
static bool code(uint32_t a) { return a >= 0x82000000u && a < 0x83000000u; }
// Three return addresses above the hooked function's caller (0 when the chain leaves the stack or the code range)
static void callers(uint8_t* b, void* c, uint32_t out[3]) {
  uint32_t sp = (uint32_t)gc::r(c, 1);
  for (int i = 0; i < 3; i++) {
    uint32_t back = sp ? hubcore::rd(b, sp) : 0;
    uint32_t ra = back > 8 ? hubcore::rd(b, back - 8) : 0;
    out[i] = code(ra) ? ra : 0;
    if (!back || back <= sp || back - sp > 0x100000) {   // (the stack grows down: each back chain is higher)
      for (int k = i + 1; k < 3; k++) out[k] = 0;
      return;
    }
    sp = back;
  }
}

// 824172F8: the menu book update (the game thread that runs the pages asking for saves)
static void menu_update(const hub::Next& next, void* c, uint8_t* b) {
  unsigned long expected = 0;
  if (g_menu_tid.compare_exchange_strong(expected, GetCurrentThreadId()))
    logf("savelog: menu thread %lu (the menu book update 824172F8)", GetCurrentThreadId());
  next(c, b);
}
// 8259E7B8(mgr, op, arg): a save job queued
static void request(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t up[3];
  callers(b, c, up);
  logf("savelog: request op %u arg %08X lr %08X callers %08X %08X %08X thread %lu (%s) e8 %08X r20 %08X",
       (unsigned)gc::r(c, 4), (unsigned)gc::r(c, 5), (unsigned)gc::lr(c), up[0], up[1], up[2], GetCurrentThreadId(),
       where(), hubcore::rd(b, kSaveMgr + 0xE8), hubcore::rd(b, kSaveMgr + 0x20));
  next(c, b);
}
static void job(const char* what, const hub::Next& next, void* c, uint8_t* b) {
  const uint32_t lr = (uint32_t)gc::lr(c);
  logf("savelog: %s enter lr %08X thread %lu (%s) e8 %08X r20 %08X", what, lr, GetCurrentThreadId(), where(),
       hubcore::rd(b, kSaveMgr + 0xE8), hubcore::rd(b, kSaveMgr + 0x20));
  next(c, b);
  logf("savelog: %s return thread %lu e8 %08X r20 %08X", what, GetCurrentThreadId(), hubcore::rd(b, kSaveMgr + 0xE8),
       hubcore::rd(b, kSaveMgr + 0x20));
}
// 8259CC08: op 2's run method (the write); 8259CF98: op 3's (the load)
static void write_job(const hub::Next& next, void* c, uint8_t* b) { job("write", next, c, b); }
static void load_job(const hub::Next& next, void* c, uint8_t* b) { job("load", next, c, b); }
static bool on() {
  static std::atomic<int> said{0};
  if (!said.exchange(1)) logf("savelog: on (dev build: log-only save hooks, T-api-save-hook-log)");
  return true;
}

}  // namespace savelog
