// OpenHoD offline test (T-recomp-fork-charhost-vtable-ports): the behaviour engine's host-character words as source
// answers (behaviour/bh_charports.h, used by the vendored charhost.h's HOD_FORK_HOST blocks). No game needed.
//   - a route on a module function: the table gets the one answer, the engine's calls (ours) pick the thunk, every
//     other call the function's own code; the engine's own guest call (unwrap) gets the code, never the answer;
//   - off again ("the word holds its stock function"): every call runs the code, the answer stays in the table;
//   - a module registered again puts its function back: routed() says so and route() takes the new original;
//   - another source answer already there (modules_game's voice cue) runs under ours, and unwraps back to it;
//   - a second thunk on one function is refused; an address with no recompiled function is refused;
//   - claims: the state objects the engine made or took stand while their ctrl's slot holds them, the object holds the
//     ctrl and the ctrl's character is the claim's seat; a set-up's sweep drops the rest; the list's limit;
//   - a ctrl vtable word whose function another word of the vtable holds is counted (charhost refuses to route it).
#include <cstdint>
#include <cstdio>
#include <map>

#include "../behaviour/bh_charports.h"

static int g_fail, g_pass;
#define CHECK(c, what)                               \
  do {                                               \
    if (c) {                                         \
      g_pass++;                                      \
    } else {                                         \
      g_fail++;                                      \
      printf("FAIL %s (line %d)\n", what, __LINE__); \
    }                                                \
  } while (0)

// The function table (guest address -> host function) and stand-in host functions (only their addresses matter).
static std::map<uint32_t, void*> g_table;
static int g_sets;
static char kStock[1], kStock2[1], kThunkA[1], kThunkB[1], kAnswer[1], kOtherAnswer[1];
static void* find(uint32_t fn) {
  auto it = g_table.find(fn);
  return it == g_table.end() ? nullptr : it->second;
}
static bool set(uint32_t fn, void* f) {
  if (!g_table.count(fn)) return false;
  g_table[fn] = f, g_sets++;
  return true;
}
static uint32_t g_ours_r3 = 0x1000;   // (the engine's ctrl in these checks)
static bool ours(uint8_t*, uint32_t r3, uint32_t) { return r3 == g_ours_r3; }

// Guest memory for the claims: word address -> value; the ctrl -> character map.
static std::map<uint32_t, uint32_t> g_mem;
static std::map<uint32_t, int> g_chr;
static uint32_t rd(uint8_t*, uint32_t a, bool* ok) {
  auto it = g_mem.find(a);
  *ok = it != g_mem.end();
  return *ok ? it->second : 0;
}
static int character(uint8_t*, uint32_t ctrl) {
  auto it = g_chr.find(ctrl);
  return it == g_chr.end() ? -1 : it->second;
}
static const uint32_t kStatesAt = 0x100;

int main() {
  using bhports::Result;
  CHECK(bhports::route(0x83000100, kThunkA, &ours) == Result::kNoTable, "no resolvers yet: refused");
  bhports::g_find = &find, bhports::g_set = &set, bhports::g_answer = kAnswer;

  // a module function routed
  const uint32_t fn = 0x836C1F00, fn2 = 0x836C2000, fn3 = 0x836C2100;
  g_table[fn] = kStock, g_table[fn2] = kOtherAnswer, g_table[fn3] = kStock2;
  CHECK(bhports::route(fn, kThunkA, &ours) == Result::kOk, "route: ok");
  CHECK(g_table[fn] == kAnswer, "...the table holds the answer");
  CHECK(bhports::routed(fn, kThunkA) && !bhports::routed(fn, kThunkB), "...routed to the thunk it named");
  CHECK(bhports::pick(nullptr, fn, 0x1000) == kThunkA, "the engine's call picks the thunk");
  CHECK(bhports::pick(nullptr, fn, 0x2000) == kStock, "any other call runs the module's code");
  CHECK(bhports::unwrap(fn, kAnswer) == kStock, "the engine's own guest call (bh_get) gets the code, not the answer");
  CHECK(bhports::unwrap(fn, kStock2) == kStock2, "unwrap leaves any other function alone");
  CHECK(bhports::pick(nullptr, 0x836C9990, 0x1000) == nullptr, "an address with no route: nothing to run (logged)");

  // the same again: nothing changes; another thunk: refused
  int sets = g_sets;
  CHECK(bhports::route(fn, kThunkA, &ours) == Result::kOk && g_sets == sets, "routing again: ok, no new set");
  CHECK(bhports::route(fn, kThunkB, &ours) == Result::kOtherAlt, "a second thunk on one function: refused");
  CHECK(bhports::pick(nullptr, fn, 0x1000) == kThunkA, "...the first stays");

  // off: every call runs the code; the answer stays in the table (SetFunction is never reverted)
  bhports::unroute(fn);
  CHECK(!bhports::routed(fn, kThunkA), "off: not routed");
  CHECK(bhports::pick(nullptr, fn, 0x1000) == kStock && g_table[fn] == kAnswer, "...the engine's call runs the code too");
  CHECK(bhports::route(fn, kThunkB, &ours) == Result::kOk && bhports::pick(nullptr, fn, 0x1000) == kThunkB,
        "off, another thunk may take it");
  bhports::unroute(fn);
  CHECK(bhports::route(fn, kThunkA, &ours) == Result::kOk, "on again");

  // the module registered again: its own function back in the table
  g_table[fn] = kStock2;
  CHECK(!bhports::routed(fn, kThunkA), "the table lost the answer: not routed (charhost then routes again)");
  CHECK(bhports::route(fn, kThunkA, &ours) == Result::kOk && g_table[fn] == kAnswer, "routed again");
  CHECK(bhports::pick(nullptr, fn, 0x2000) == kStock2, "...over what the table held now");

  // another source answer already there (modules_game's voice cue): it runs under ours
  CHECK(bhports::route(fn2, kThunkA, &ours) == Result::kOk, "route over another answer: ok");
  CHECK(bhports::pick(nullptr, fn2, 0x2000) == kOtherAnswer, "...other calls run that answer");
  CHECK(bhports::unwrap(fn2, find(fn2)) == kOtherAnswer, "...modules_game unwraps ours back to its answer");
  g_table[fn2] = kOtherAnswer;   // (modules_game installs over ours at a reload)
  CHECK(!bhports::routed(fn2, kThunkA) && bhports::route(fn2, kThunkA, &ours) == Result::kOk &&
            bhports::pick(nullptr, fn2, 0x2000) == kOtherAnswer,
        "...and ours goes back over it, never over itself");

  CHECK(bhports::route(0x836CFFF0, kThunkA, &ours) == Result::kNoFunction, "no recompiled function: refused");
  CHECK(bhports::route(fn3, nullptr, &ours) == Result::kNoTable, "no thunk host function: refused");

  // ctrl vtable words: one function per word
  const uint32_t words[5] = {0x10, 0x20, 0x10, 0x30, 0x40};
  CHECK(bhports::vtable_uses(words, 5, 0x10) == 2 && bhports::vtable_uses(words, 5, 0x30) == 1,
        "the words holding a function are counted");

  // claims
  const uint32_t ctrl = 0x40001000, obj = 0x40002000, obj2 = 0x40002100;
  g_chr[ctrl] = 12;
  g_mem[obj + 4] = ctrl, g_mem[ctrl + kStatesAt + 4 * 37] = obj;
  g_mem[obj2 + 4] = ctrl, g_mem[ctrl + kStatesAt + 4 * 38] = obj2;
  CHECK(bhports::claim_add({obj, ctrl, 12, 37, -1, 0}) && bhports::claim_add({obj2, ctrl, 12, 38, 0, 0x83800000}),
        "two claims");
  bhports::Claim c{};
  CHECK(bhports::claim_find(obj2, &c) && c.borrow == 0 && c.dvt == 0x83800000 && c.state == 38, "found as added");
  CHECK(bhports::claim_live(c, nullptr, kStatesAt, &rd, &character), "it stands");
  g_chr[ctrl] = 13;
  CHECK(!bhports::claim_live(c, nullptr, kStatesAt, &rd, &character), "the ctrl's character is another seat now: not");
  g_chr[ctrl] = 12;
  g_mem[ctrl + kStatesAt + 4 * 38] = 0;
  CHECK(!bhports::claim_live(c, nullptr, kStatesAt, &rd, &character), "the slot no longer holds it: not");
  CHECK(bhports::claim_sweep(nullptr, kStatesAt, &rd, &character) == 1 && !bhports::claim_find(obj2, &c) &&
            bhports::claim_find(obj, &c),
        "the sweep drops only the claim that no longer stands");
  CHECK(bhports::claim_add({obj, ctrl, 12, 39, -1, 0}) && bhports::claim_find(obj, &c) && c.state == 39,
        "a claim on the same object is renewed, not doubled");
  CHECK(bhports::claim_drop_ctrl(ctrl) == 1 && !bhports::claim_find(obj, &c), "a ctrl's claims dropped");
  CHECK(!bhports::claim_drop(obj), "nothing left to drop");
  int added = 0;
  while (bhports::claim_add({0x50000000u + 0x40u * (uint32_t)added, ctrl, 12, 37, -1, 0})) added++;
  CHECK(added == bhports::kMaxClaims, "the list holds kMaxClaims claims, then refuses");
  CHECK(bhports::claim_sweep(nullptr, kStatesAt, &rd, &character) == bhports::kMaxClaims &&
            bhports::claim_add({obj, ctrl, 12, 37, -1, 0}),
        "a sweep frees the gone ones (none of them sits in a slot)");

  // the route table (B-fork-charports-route-table-full): a long session routes many distinct functions (11 slot bases
  // x ~8 words + donors, more than charhost's 256 live words over reloads); the old 128 slots ran out
  const int had = bhports::g_nroutes.load(), many = 3000;   // (12 host images x 11 bases x 14 words: 1848)
  int routed_n = 0;
  for (int i = 0; i < many; i++) {
    const uint32_t f = 0x84000000u + 0x10u * static_cast<uint32_t>(i);
    g_table[f] = kStock;
    if (bhports::route(f, kThunkA, &ours) == Result::kOk) routed_n++;
  }
  CHECK(routed_n == many && bhports::g_nroutes.load() == had + many, "every distinct function is routed, however many");
  CHECK(bhports::pick(nullptr, 0x84000000u, 0x1000) == kThunkA &&
            bhports::pick(nullptr, 0x84000000u + 0x10u * 300u, 0x2000) == kStock &&
            bhports::pick(nullptr, 0x84000000u + 0x10u * (many - 1u), 0x1000) == kThunkA,
        "...early and late routes still answer");
  CHECK(bhports::pick(nullptr, fn, 0x2000) == kStock2, "...the first routes too");
  bhports::unroute(0x84000000u);
  CHECK(bhports::route(0x84000000u, kThunkA, &ours) == Result::kOk && bhports::g_nroutes.load() == had + many,
        "a function already in the table keeps its slot");

  // forget: a player module is about to be unloaded. Its functions get their own code back, its slots are free again
  {
    const uint32_t lo = 0x84000000u, hi = 0x84000000u + 0x10u * 8u;
    bhports::unroute(lo + 0x10);                 // (a route that is off goes too)
    g_table[lo + 0x20] = kOtherAnswer;           // (the table lost our answer there: what is there stays)
    const int slots = bhports::g_nroutes.load();
    static uint32_t s_told[2];
    bhports::g_on_forget = [](uint32_t a, uint32_t b) { s_told[0] = a, s_told[1] = b; };
    CHECK(bhports::forget(lo, hi) == 8, "forget: every route in the module's range");
    CHECK(s_told[0] == lo && s_told[1] == hi, "...and charhost is told, for its word records");
    CHECK(g_table[lo] == kStock && g_table[lo + 0x10] == kStock, "...the table has the module's own code again");
    CHECK(g_table[lo + 0x20] == kOtherAnswer, "...but not where something else lies over ours");
    CHECK(!bhports::routed(lo, kThunkA) && bhports::pick(nullptr, lo, 0x1000) == nullptr, "...no route is left");
    CHECK(g_table[hi] == kAnswer && bhports::routed(hi, kThunkA), "...the function after the range keeps its route");
    CHECK(bhports::forget(lo, hi) == 0, "...a second time: nothing");
    // another module at the same addresses: another thunk, its own original
    g_table[lo] = kStock2;
    CHECK(bhports::route(lo, kThunkB, &ours) == Result::kOk && bhports::pick(nullptr, lo, 0x1000) == kThunkB &&
              bhports::pick(nullptr, lo, 0x2000) == kStock2,
          "the next module there: another thunk, its own code under it");
    // the same module elsewhere, again and again: the table never fills
    bool all = true;
    for (uint32_t k = 0; k < 3000; k++) {
      const uint32_t f = 0x40000000u + 0x10000u * k;
      g_table[f] = kStock;
      all = all && bhports::route(f, kThunkA, &ours) == Result::kOk && bhports::forget(f, f + 0x10000u) == 1;
    }
    CHECK(all && bhports::g_nroutes.load() == slots, "3000 loads at 3000 addresses: freed slots are used again");
  }

  printf("charports: %d passed, %d failed\n", g_pass, g_fail);
  return g_fail ? 1 : 0;
}
