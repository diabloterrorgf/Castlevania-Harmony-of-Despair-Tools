// hit_filter game check (WASM_LOADTIME_COMPILE.md §18.1): two hit_filter pure functions for the dev-only test mods
// make_hitfilter_test.py builds. (i32 attacker 0-7, i32 target 0-7, i32 how 0-3) -> 1 keep, 0 no hit.
// Classes: 0 none, 1 stage object, 2 player, 3 enemy, 4 player sub-weapon, 5 enemy shot, 6 player main weapon, 7 other.
//   noshot: enemy shots don't hit players (5 on 2)
//   nosub:  sub-weapons don't hit enemies (4 on 3)
// Pure profile: no imports, no memory growth, MVP.

__attribute__((export_name("noshot"))) int noshot(int attacker, int target, int how) {
  return !(attacker == 5 && target == 2) + how * 0;
}

__attribute__((export_name("nosub"))) int nosub(int attacker, int target, int how) {
  return !(attacker == 4 && target == 3) + how * 0;
}
