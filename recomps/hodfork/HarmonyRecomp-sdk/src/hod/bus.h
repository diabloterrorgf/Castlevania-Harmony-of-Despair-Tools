// OpenHoD: the mod host's event bus (HoD Map Editor docs/research/RECOMP_FORK_PLAN.md §4.1, §5.1).
//
// Each declared hook (src/hod/hooks.toml) raises its event here. Subscribers are the fork's own generic features
// (phases F3-F7: the file layer, engine capacity, the behaviour engine...), never one mod's compiled logic.
//
// The rules every hook follows, so no feature has to get them right on its own:
//   - No subscriber, no effect: a hook with an empty chain is one acquire load and a branch (Armed), and its
//     registers are never touched. With no Mod Loader inputs the mod host subscribes nothing, so the game is stock.
//   - Ordered chains: a hook's handlers run lowest order first; equal orders run in subscription order. A handler
//     may consume the call (Result::kConsume) only on a skippable hook: the rest of the chain and the game's own
//     function are skipped (the generated code returns). On any other hook a consume is ignored and logged once.
//   - Gates: a handler's gate (optional) is checked before its lock, on the calling thread, with nothing held. It
//     must only read the call's registers or its own atomics, and must never call Unsubscribe or raise a hook.
//   - Locks: game functions run on 4 or more guest threads at once. Every owner (one feature or one mod's engine
//     state) has one recursive lock, and its handlers run under it, so an owner never sees two of its own handlers
//     at once (the same thread may re-enter, e.g. a handler that calls a game function which raises another hook).
//     The bus holds at most one owner lock while a handler runs and none between handlers, and it waits for a
//     lock at most kOwnerWaitMs: a cycle (thread 1 in A waiting for B while thread 2 in B waits for A) can't hang
//     the game. The handler that waited too long is skipped for that call and counted (Stats::busy_skips). An
//     owner's handler must not wait unbounded for any other lock while holding game state.
//   - Changing chains: Subscribe and Unsubscribe may run at any time, from any thread. A chain is never changed
//     in place: a new one replaces it (release store), and replaced chains are kept until the process ends, so a
//     thread still walking an old chain is safe. Unsubscribe(owner) also waits until no handler of that owner is
//     running, and later calls skip it, so its state can be freed once Unsubscribe returns.
//   - Exceptions: a handler that throws has its owner switched off (every handler of it) and logged. rex::ThreadStop is
//     no such fault: the runtime throws it through whatever a guest thread runs to end the thread (the title exits), so
//     it goes on through the bus and the owner stays on (the SDK's "Restart" launches the title again in this process).
//
// Threading of the counters: every Stats field is a relaxed atomic, for the log and tests only.
#pragma once

#include <atomic>
#include <cstdint>
#include <string>

#include <rex/ppc/context.h>

#include "hooks_gen.h"

namespace hod::bus {

inline constexpr int kMaxRegs = 8;
inline constexpr int kOwnerWaitMs = 20;

// One raise of a hook: the guest registers the hook declares, in hooks.toml order (kHooks[id].regs names them).
struct HookCall {
  HookId id;
  PPCRegister* const* regs;
  int reg_count;

  PPCRegister& reg(int i) const { return *regs[i]; }
};

enum class Result { kContinue, kConsume };

using Handler = Result (*)(HookCall& call, void* user);
using Gate = bool (*)(const HookCall& call, void* user);

struct Owner;  // one feature or one mod's engine state: registered once, never freed

struct OwnerStats {
  uint64_t calls;       // handler runs
  uint64_t busy_skips;  // handler runs skipped because the owner's lock stayed busy for kOwnerWaitMs
  bool enabled;
};

struct HookStats {
  uint64_t raised;      // raises with a non-empty chain
  uint64_t overlapped;  // raises that began while another raise of the same hook was in flight (not counted while every
                        // subscriber has a gate: those hooks run for every enemy, on several threads at once)
  uint64_t consumed;
};

struct Chain;  // an immutable, ordered list of handlers (bus.cpp)

// The chains, one per hook; nullptr = no subscriber. Read by Armed on every hooked call.
extern std::atomic<const Chain*> g_chains[kHookCount == 0 ? 1 : kHookCount];

// Whether the hook has any subscriber. The generated hook functions call this first.
inline bool Armed(HookId id) {
  return g_chains[static_cast<int>(id)].load(std::memory_order_acquire) != nullptr;
}

// Runs the hook's chain. Returns true when a handler consumed the call (only on a skippable hook).
bool Raise(HookId id, PPCRegister* const* regs, int reg_count);

// An owner by name: the same name gives the same owner. Never freed.
Owner* RegisterOwner(const std::string& name);

// Adds a handler to a hook's chain. False (and nothing changed) for a bad id or a null handler.
bool Subscribe(HookId id, Owner* owner, int order, Handler handler, void* user = nullptr, Gate gate = nullptr);

// Takes every handler of the owner out of every chain and waits until none of its gates or handlers runs any more; a
// thread still walking an older chain skips them. The owner may subscribe again afterwards. Called from one of the
// owner's own handlers it can't wait for itself: the handlers are out of the chains (the running one finishes) and
// it returns false.
bool Unsubscribe(Owner* owner);

// Switches an owner back on after one of its handlers threw.
void Enable(Owner* owner);

// Runs fn(user) under the owner's lock, as one of its handlers would run (recursive on the same thread; the wait is
// bounded by kOwnerWaitMs). False, and fn not run, when the lock stayed busy (counted as a busy skip) or the owner is
// off. For a feature's own calls outside a hook that must not meet its handlers (the game API's synchronous read).
bool RunAsOwner(Owner* owner, void (*fn)(void* user), void* user);

// How many hooks have at least one subscriber.
int ArmedCount();

OwnerStats StatsOf(const Owner* owner);
HookStats StatsOf(HookId id);
const std::string& NameOf(const Owner* owner);

// Where the bus writes its few log lines (a consume ignored, an owner switched off). The mod host sets the game
// log; nullptr (the default) drops them.
void SetLog(void (*log)(const char* line));

// Test only: every chain emptied (as Unsubscribe of every owner, without the wait), every owner on again and every
// counter cleared (owners stay registered).
void ResetForTest();

}  // namespace hod::bus
