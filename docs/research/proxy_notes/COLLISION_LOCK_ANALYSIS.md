# The collision lock: deadlock analysis (2026-11-30)

**Update 2026-12-06: resolved.** The Shield Rod cycle below is gone: `33dcef45` made the collision lock's wait bounded and `27107d27` removed Shield Rod's port (`shieldrod.h`). Re-checked at HEAD in `work/collision_lock_1206/FINDINGS.md` (no deadlock possible); `KNOWN_BUGS.md` lists it as resolved. The text below is the November analysis, kept as written.

**Result: not deadlock-free. One concrete deadlock is in the code now: Shield Rod.** Its state lock is taken
both outside the collision lock (the spell driver holds it while it submits colliders) and inside it (the
incoming-damage, DEF and enemy-HP hooks run inside the game's collision callbacks). Two workers can each hold one
and wait for the other. The game's own locks and the other features showed no cycle, but that is not a proof: about
400 virtual-call sites and the module DLLs' code were not resolved. Fix brief for the proxy session: §6. Static
analysis of current main (2c5937b) and the v0.6.0 recomp output; nothing was run.

## 1. The lock

- `hubcore::g_collision` (`tools/hodproxy/hubcore.h`): a recursive lock over an SRW lock, keyed on
  `GetCurrentThreadId`. **Blocking, no timeout.**
- Only `hubcore::collision_locked` takes it, as a chain handler at order 90 on two functions:
  - `823C4C40` shape registration;
  - `823C5098` collision-list query.
- Five features put it on (`features.h` kSpecs), and the hub chains it once: behaviour (`behaviour_lock_when`),
  shield-rod, familiars, collision-guard (on whenever a mod module is registered), nathan-dss.
- On 823C4C40, handlers with order below 90 run outside the lock: behaviour guard box (10), shield-rod
  `guard_shape` (10). Handlers above 90 run inside it: behaviour `target_shape` (95), shield-rod `target_shape`
  (95), familiars `hurt_shape` (96). Inside the lock they take only leaf locks (`g_bh_target_lk`, the familiars'
  seen-lock) and call the shape's own centre getter.
- `bh::ThreadState::collision_lock` and `game_cs` (`behaviour/bh_thread.h`) are **never incremented** anywhere. So
  `wait_budget_ms` (`bh_modlock.h`) never drops to try-only under the collision lock or a game critical section, as
  spec v0.6 A / v0.9 intends. Mod-lock waits stay bounded (0.25 ms / 2 ms / 50 ms per update), so this is a stall
  risk, not a deadlock. It should still be fixed or the comment corrected (§6.3).

## 2. What the game runs under the lock

From the recomp output (`recomps/wrexxial/HarmonyRecomp/generated/default`, call graph built by script).

**823C5098 (query).** It builds a local candidate list from the shared lists and filters each candidate with
823C4EC8 and 823C5528. On the **first** hit it looks up the entities by handle (manager `0x8291D9F0` +0xAC):
- the request's owner gets `vtable+0x28(owner, 1, result)`;
- the hit entry's owner gets `vtable+0x28(owner, 2, result)` (unless result+12 is set).

Then it leaves the loop and frees its local list. **It does not read the shared lists again after a callback.**
Its direct callees take only the CRT heap and allocator locks, which are leaves.

**The +0x28 callback.** Every entity vtable in the default image (218 found) has one of two functions here:
- `825BD770`, the base entity: it calls `vtable+0x2C(e, ev, res)`, then `vtable+0x30(e, ev, res)`;
- `82484788`, the collider base: it filters first, then calls the same +0x2C and +0x30.

The +0x2C/+0x30 methods that matter:
- player `8244B258` (player vtable 0x821E9230): on an odd event it calls **8244BF10 incoming damage** with the
  query's result record. Incoming damage reaches 82452198 → **82451AA8 physical DEF**, 822300F0 LCK and
  8244E3C8 MP gain.
- enemy `82247978` (31 vtables): it calls **82246DF0 enemy HP**, which reaches 8245F478 damage scale and
  825BDD98 object insert (via 825C09A8/825C0B48).
- collider `82484918` (26 vtables): the contact callback (nathan::contact). Via 82490CF0 it reaches 8245D008
  mastery and 823D4098 clip query.

So incoming damage, DEF, LCK, MP gain, enemy HP, damage scale, object insert, mastery, clip query, contact and the
request filter all run **inside** the collision lock. That is the hooked set (direct calls only, a lower bound).

**Game critical sections taken under the lock.** The callbacks' direct closure has 487 functions. They enter
about 25 critical sections, all the game's "lockable" wrapper (a 28-byte CS followed by an enabled byte):
82377E78 (+172), 825BEAE8/825BD588 (+136), 825A1AC8 (+8), 825A6xxx (+48), 82232xxx (+76), 823CCCE0 family,
825C4490/825C4928, 82223E70/82223F68/82224060 (+19292..19364 of a manager), 825B5568, 825B7BF8. Each is a short
container operation: allocation, list insert or remove, refcount. None calls back into entity code that registers
shapes (§3).

## 3. Locks held while the collision lock is requested

**Game.** Using direct calls over the whole graph (267 functions can reach 823C4C40/823C5098), only one function
enters a critical section and then reaches the collision functions:
- **82388720, the chandelier gimmick's update** (vtable 0x821E5E60, `data/gimmick/chand/p_chand0.opd`). It
  enters its own wrapper `this+0xB0` (enabled by `this+0xCC`). Then, for each player handle in its list
  (+0xD4..+0xD8), it calls 823C5098 at 0x82388B94. That wrapper (+0xB0/+0xCC) belongs to the gimmick base. Other
  gimmick methods take it: 82372518 (called from slot +0x40 of 12 gimmicks: bell, shutter, candle, cellController,
  chandelier, cloud, enemySwitch, fire, rock, switch, gear, puppet), 82607A10..82607B48, and the gear, fire and
  puppet updates.
  - **Deadlock needs:** a thread holding the collision lock (in a player or enemy hit callback) that enters a
    gimmick's +0xB0 lock, for example by calling a gimmick's +0x40.
  - **What was found:** in the callbacks' direct closure no function takes +0xB0. The two +0x40 virtual calls there
    (82441B00, 82233740) go to a global singleton, not a gimmick. **No path found, but not excluded:** see §5.
- **About 70 functions make a virtual call while holding a critical section.** Most are slot 0 with r4 = 1 (a
  deleting destructor) or container callbacks. The 825Dxxxx/825Exxxx family is a +204 lock in another subsystem
  (sound or UI). None is an entity update loop, so none registers shapes under its lock as far as could be seen.

**Proxy.**
- **Shield Rod `g_lock` (RLock, blocking). This is the cycle (§4).**
- Familiars `g_lock` (RLock): `frame` (player update) holds it while it makes and resolves colliders, so it waits
  for the collision lock. Its handlers that run under the collision lock (`landed` from enemy HP, `spawn_event`)
  use `try_lock` (Dana's F3 rule, `DANA_HANDBACK.md`). So familiars cannot close a cycle.
- Behaviour engine, Nathan, glyphs and the card icon: no blocking lock is both held across a collision request and
  taken under the collision lock (§4b).

## 4. The concrete deadlock: Shield Rod

Thread A (a worker running Alucard's update, Shield Rod spell or Alucard Shield leech active):
1. 82450658 guard start → `shieldrod::guard_start` → `frame(owner)` takes **`shieldrod::g_lock`**
   (`shieldrod.h` `frame`, `hubcore::Guard g(g_lock)`) and holds it for the whole driver.
2. `update_effects` / the leech step → `hit()` → `submit_area` → `hub::call(82484180)` collider submit
   → **823C4C40** → `collision_locked` → waits for **g_collision**.

Thread B (another worker, at the same moment), any of:
- (B1) a player's hurt query → 823C5098 **holds g_collision** → 825BD770 → 8244B258 (event 1) → 8244BF10 →
  `shieldrod::incoming` → `hubcore::Guard g(g_lock)` → **waits for A**. This needs two players (or a player hit
  on a worker other than Alucard's).
- (B2) an enemy hit by a Shield Rod area: 823C5098 → 825BD770 → 82247978 → 82246DF0 → `shieldrod::enemy_hp` →
  `recover()` → `Guard g(g_lock)` → **waits for A**. **This happens in single player** whenever the Alucard
  Shield leech's area takes HP from an enemy whose update runs on another worker.
- (B3) incoming damage → 82451AA8 physical DEF → `shieldrod::defense` → `buff_bonus` → `Guard g(g_lock)`, the
  same as B1.

A holds `g_lock` and waits for `g_collision`; B holds `g_collision` and waits for `g_lock`. Both locks block
forever, so the game hangs (no crash). The thread census (`RESEARCH_BEHAVIOUR_FACTS.md`, 2026-11-25) saw player
updates, enemy HP and shape registration each on 4 workers, so A and B on different workers is the normal case.
The window is short (A must be inside a submit while B is inside a hit callback), but a leech fight submits every
few frames for seconds. **Expect it rarely, at random, in long Shield Rod sessions.** Dana's core has the same
structure, so it is likely latent there too.

Conditions: the `shield-rod` feature on, and an Alucard casting (Shield Rod spells, the Knight) or holding the
Alucard Shield leech. Games without Shield Rod are not affected by this cycle.

## 4b. Behaviour engine, Nathan, glyphs, card icon: no cycle

A site-by-site scan covered every lock in `behaviour/*.h`, `features.h`, `nathan.h`, `cardicon.h`, `glyphs.h`,
`collshapes.h`, `hub.h` and `hodproxy.cpp`.

- **Leaf locks only, never held across game code:** the deferred queue, handles, objects and the object queue,
  rules, snapshots, strikes, guard/target/hurt/MP/handled/body tables, `g_bh_enemy_lk`, Nathan's `g_heal_lock`,
  every `g_set_lock`, glyphs' `g_lock`, and `g_log_lock`. Where game code follows (enemy and shot thinks, strikes,
  enemy shots), the lock is released first.
- **Try-locks held across game code:** `g_bh_bank_lk` and `g_global_lk`. They never wait.
- **Mod locks:** held across Lua/WASM handlers (which may call the game), but every wait is bounded or try-only.
- **Blocking locks held across game code:** only the art locks, `g_bh_art_lk` then `a.lock` (`behaviour_art_keep`,
  `behaviour_art_pass`, `glyphs::art_keep`, the refectio/arma owner draws). They are taken in the player update
  and the owner draw, never under the collision lock. Their game calls (823D2520 sprite lookup, 823D2648 sprite
  draw, 82486F58 resource load) do not reach 823C4C40/823C5098 by direct calls.

So under the collision lock these features take only leaf, try or bounded locks, and they cannot close a cycle.
`behaviour_target_shape` (order 95) calls the shape's centre getter inside the lock, like shield-rod's: geometry
only.

The hooks that do run under the collision lock and still never wait unbounded:
- `behaviour_player_hurt`: mod lock, `WAIT_HIT`;
- `behaviour_enemy_hp`: `g_bh_hurt_lk`, a leaf;
- `behaviour_damage_scale`, `behaviour_mp_gain`: mod lock, bounded;
- `behaviour_obj_insert`: `g_objq_lk`, a leaf;
- the stat totals: snapshots, no lock;
- Nathan's `incoming`, `physical_defense`, `contact` and `mastery`: `g_heal_lock` (a leaf) or no lock.

## 5. What is not proven (the residual)

- **Virtual calls.** The closure under the lock has 394 unresolved virtual-call sites in 91 functions (shape
  methods, weapon/skill objects at +1332, player components). Any of them could reach a gimmick's +0xB0 lock
  (chandelier cycle) or another feature's blocking lock.
- **Module code.** The DLC enemy modules, Nathan's player module and the CotM shot modules have their own vtables
  (not in the default image), and their +0x2C/+0x30 callbacks run under the lock too.
- **Mod handlers (Lua/WASM)** that run in hooks under the lock (player hurt, enemy HP, object insert) take mod
  locks only with bounded waits, so they cannot hold the lock forever. But see §1: the waits are not try-only as
  the spec says.

The only general guarantee is to make waiting on the collision lock bounded (§6.2).

## 6. Fix brief (for the HoD proxy session; this session does not edit `tools/hodproxy`)

### 6.1 Required: Shield Rod never blocks on `g_lock` inside the collision lock

Add to `hubcore.h` (next to `try_lock`) a bounded acquire:

```cpp
// the lock if this thread gets it within ms (or already holds it): false when another thread kept it that long
// (spins, then yields; for a handler that may run inside the collision lock and must never wait unbounded)
static bool lock_for(RLock& k, double ms) {
  if (try_lock(k)) return true;
  LARGE_INTEGER f, t0, t;
  QueryPerformanceFrequency(&f);
  QueryPerformanceCounter(&t0);
  const LONGLONG end = t0.QuadPart + (LONGLONG)(ms * f.QuadPart / 1000.0);
  for (int spin = 0;; spin++) {
    if (try_lock(k)) return true;
    QueryPerformanceCounter(&t);
    if (t.QuadPart >= end) return false;
    if (spin < 64) YieldProcessor(); else SwitchToThread();
  }
}
```

In `shieldrod.h`, use it (with `hubcore::unlock(g_lock)` on success) at the sites the collision callbacks reach,
with `kHookWaitMs = 0.5`:
- `incoming` (8244BF10): if not taken, no cancel and no halving for this hit (log the first 8, as `request_guard`
  does).
- `buff_bonus`, through `defense` (82451AA8): if not taken, bonus 0 for this read.
  `buff_bonus` also serves `attack_value`, `int_total` and `status_summary`. Those are not under the lock, but the
  same bounded wait is harmless there.
- `recover` (from `enemy_hp`, 82246DF0): if not taken, return before writing +0x198. That hit heals nothing and the
  next contact can heal.
- `observe_guard` (823C4C40 order 10: outside the lock unless the registration is nested in a callback): if not
  taken, skip this rectangle.

The exact edits (`shieldrod.h`):

```cpp
static constexpr double kHookWaitMs = 0.5;   // (inside 823C5098's callbacks: never an unbounded wait, see
                                             //  docs/research/proxy_notes/COLLISION_LOCK_ANALYSIS.md)
static void busy_note(const char* where) {
  static volatile LONG n;
  if (InterlockedIncrement(&n) <= 8) logf("shield-rod: state lock busy in %s: this read skipped", where);
}
static float buff_bonus(uint8_t* b, uint32_t owner, Buff k) {
  if (!hubcore::lock_for(g_lock, kHookWaitMs)) return busy_note("buff_bonus"), 0.0f;
  const State* s = find(b, owner, false);
  float v = s && s->buff[k] ? g_cfg.buff_amount : 0.0f;
  hubcore::unlock(g_lock);
  return v;
}
// in incoming(): replace the block's `hubcore::Guard g(g_lock);` scope with
    if (hubcore::lock_for(g_lock, kHookWaitMs)) {
      const State* s = find(b, owner, false);
      if (s && s->invulnerable) cancel = true;
      else if (s && (...same resistance test...)) f1(ctx) *= .5;
      hubcore::unlock(g_lock);
    } else {
      busy_note("incoming");
    }
// in recover(): replace `hubcore::Guard g(g_lock);` scope's opening with
  {
    if (!hubcore::lock_for(g_lock, kHookWaitMs)) return busy_note("recover");
    struct Unlock { ~Unlock() { hubcore::unlock(g_lock); } } u;   // (the early returns inside keep unlocking)
    ...unchanged body...
  }
// in observe_guard(): `hubcore::Guard g(g_lock);` ->
  if (!hubcore::lock_for(g_lock, kHookWaitMs)) return;
  struct Unlock { ~Unlock() { hubcore::unlock(g_lock); } } u;
// (the resistance block near line 1314 is in status_summary, a menu path outside the collision lock: no change)
```

Leave `frame`, `draw`, `replay`, `hit`'s state read and the collider thunks blocking. They run in the owner update,
the draw and the collider phases, never inside 823C5098's callbacks (direct-call check). `hit()` re-enters `g_lock`
on A's own thread, which is fine because the lock is recursive.

0.5 ms is far longer than `frame`'s normal hold (microseconds without a spell, well under a millisecond with
one), so a real hit almost never loses its buff. A deadlock turns into one 0.5 ms wait and one hit without the
Shield Rod effect.

### 6.2 Recommended: a bounded wait on the collision lock itself (the safety net)

This covers what §5 could not prove (the chandelier, module callbacks, virtual paths). In `collision_locked`:

```cpp
static RLock g_collision_fallback = {SRWLOCK_INIT, 0, 0};   // serialises the threads that gave up waiting
static void collision_locked(const hub::Next& next, void* ctx, uint8_t* b) {
  if (lock_for(g_collision, 20.0)) {
    next(ctx, b);
    unlock(g_collision);
    return;
  }
  // held for 20 ms: the holder is stuck in a collision callback (the list walk itself takes microseconds) and
  // 823C5098 does not read the shared lists again after a callback, so going on without it is safe from that
  // holder; the fallback lock keeps the threads that gave up from racing each other
  static volatile LONG n;
  if (InterlockedIncrement(&n) <= 8)
    logf("hubcore: the collision lock was held 20 ms by thread %lu (this thread %lu); going on without it",
         (unsigned long)g_collision.owner, (unsigned long)GetCurrentThreadId());
  Guard g(g_collision_fallback);
  next(ctx, b);
}
```

Caveats:
- `lock_for` (from 6.1) must be defined above `collision_locked`.
- The fallback brings back the original race only during such a stall, and only against nested registrations by
  the stuck holder.
- A nested 823C4C40/823C5098 call on a thread that gave up waits again (another 20 ms). That only happens in an
  actual stall.
- The log line is also the runtime detector: a "held 20 ms" line in a game log is a near-deadlock, with both
  thread ids.

### 6.3 Small: the behaviour engine's "try-only under the collision lock" rule

`ThreadState::collision_lock` and `game_cs` are never counted. Either:
- count `collision_lock` in `collision_locked` (`++bh::ts()->collision_lock` around `next`, behaviour builds
  only), or
- correct the comments in `bh_modlock.h` / `bh_thread.h` and the spec text (v0.6 A, v0.9).

Counting is preferred: a mod-lock wait inside the collision lock then becomes try-only, as specified. Without it, a
hook under the lock can wait up to 2 ms per mod lock while every other worker that wants the collision lock waits
behind it.

## 7. Method, for re-checking

- Call graph: every `DEFINE_REX_FUNC` in `generated/default/*.cpp`, with direct `sub_X(ctx, base)` and `__imp__`
  calls, `lwarx` use and `REX_CALL_INDIRECT_FUNC` sites.
- Vtables: runs of code pointers in `work/re/default_image.bin` (base 0x82000000) whose slot 0 reaches the base
  entity destructor 825BD700 within 6 calls, filtered against the .pdata pairs (function, 0x4000xxxx).
- Critical-section sites: `bl 0x82872dfc` (RtlEnterCriticalSection) / `0x82872dec` (Leave), with the register
  setup before each one.
- Scripts are not kept (scratchpad). Each step is a short Python pass over the generated files.

## 8. Test (after 6.1/6.2 land; game-test runner, with the user's OK)

Shield Rod on, Alucard with the Alucard Shield leech (or Medusa/Knight spells) against a room of enemies for about
10 minutes, ideally two players. **Pass:** no hang. Grep the proxy log for the 6.1 "not taken" lines and the 6.2
"held 20 ms" line. A count above zero for 6.1 shows the cycle was being hit. A 6.2 line means a path this analysis
did not find (report it with the thread id and lr).
