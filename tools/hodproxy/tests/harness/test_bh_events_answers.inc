// Lua/WASM parity stage 5 (user 2026-12-03), included by test_bh_events.cpp: the answered events through hod.answer
// (hurt, attack, mp_gain, mastery, input), draw_body's notice and net_on in WebAssembly (wasm_test/ansmod.c)
static void wa_call(LoadedMod* m, const char* fn, int32_t arg) {
  IM3Function f = nullptr;
  int32_t a = arg;
  const void* av[1] = {&a};
  wm_call(m->wasm[0], fn, 1, av, kWasmHandlerUnits, 200, &f);
}
static bool wa_load(const char* id) {
  std::string d = mod_dir(id);
  FILE* f = fopen("out\\ansmod.wasm", "rb");
  std::vector<uint8_t> w(65536);
  size_t n = f ? fread(w.data(), 1, w.size(), f) : 0;
  if (f) fclose(f);
  CHECK(n > 0, "wasm answers: out\\ansmod.wasm");
  write_file(d + "\\main.wasm", w.data(), n);
  write_text(d + "\\behaviour.txt", "api 1\nwasm main\n");
  return run(id) == 1;
}
static void test_wasm_answers() {
  CHECK(wa_load("wans"), "wasm answers: the mod loads (hurt, attack, mp_gain, mastery, input, draw_body, net_on)");
  LoadedMod* m = find("wans");
  if (!m || m->nwasm != 1 || m->mod.off.load()) {
    printf("%s", g_log.c_str());
    return;
  }
  CHECK(ev_draw_body_wanted(), "wasm draw_body: wanted at boot (the draw hooks go in)");
  ev_stage_enter(); ev_stage_start();
  ev_frame_mark();
  ev_player_update(1.0 / 60, 0x1000, 0);   // (player 0's handle)
  // hurt
  double amt;
  uint32_t bits;
  bool cancel;
  auto hurt = [&](int mode, double x, uint32_t b0) {
    wa_call(m, "set_mode", mode);
    amt = x, bits = b0, cancel = false;
    return ev_hurt(0x1000, K_PLAYER, 0, K_NONE, &amt, &bits, &cancel, nullptr, 0x1000);
  };
  hurt(0, 100, 0);
  CHECK(amt == 100 && !cancel && wi(m, "hurt_n") == 1 && wi(m, "hurt_amt") == 100 && wi(m, "hurt_by") != 0,
        "wasm hurt: no answer, the same amount; by the player");
  hurt(1, 100, 0);
  CHECK(amt == 50 && !cancel, "wasm hurt: answer(amount, half)");
  hurt(2, 100, 0);
  CHECK(cancel && amt == 100, "wasm hurt: answer(cancel, 1)");
  hurt(3, 9, 0x2000 | 0x100);
  CHECK(bits == 0x100, "wasm hurt: answer(strip_status, 0x2000)");
  hurt(4, 9, 0);
  CHECK(wi(m, "r_bad") == 0 && amt == 9, "wasm hurt: absorb from a mod that doesn't declare the target: 0, ignored");
  // attack, mp_gain, mastery
  uint32_t add = 0;
  double ak = 1;
  CHECK(ev_attack(0x1000, 0x8000, &add, &ak) && add == 0x100 && ak == 0.5 && wi(m, "att_n") == 1,
        "wasm attack: add_elements, scale (an out-of-range scale ignored)");
  double mp = 10;
  CHECK(ev_mp_gain(0x1000, 0, MPS_HEARTS, &mp) && mp == 20 && wi(m, "mp_src") == MPS_HEARTS, "wasm mp_gain: amount doubled");
  uint32_t sc = 7;
  CHECK(ev_subweapon_cost(0x1000, 0, 1552, &sc) && sc == 21 && wi(m, "sc_item") == 1552,
        "wasm subweapon_cost: answer(cost, 3 x) kept, a NaN answer ignored");
  int32_t pts = 7;
  CHECK(ev_mastery(0x1000, 1, 5, &pts) && pts == 12 && wi(m, "mas_kind") == 2, "wasm mastery: points + 5.7, floored");
  // input
  uint32_t h, pr, rl;
  bool c;
  auto in = [&](uint32_t held, uint32_t p0, uint32_t r0) {
    h = held, pr = p0, rl = r0, c = false;
    return ev_input(0x1000, 0, &h, &pr, &rl, &c);
  };
  CHECK(in(1, 1, 0) && c && h == 0 && pr == 0 && rl == 0, "wasm input: consume zeroes the masks");
  CHECK(in(2, 2, 0) && !c && h == 8 && pr == 8 && rl == 0, "wasm input: buttons replace held, edges from the last held");
  CHECK(in(4, 4, 0) && h == 16 && pr == 0 && rl == 8, "wasm input: pressed given (before buttons), released computed");
  CHECK(!in(32, 32, 0) && h == 32 && pr == 32, "wasm input: no answer, no change");
  // draw_body: a notice at the player's drain
  int32_t fr = 3, pal = 0;
  bool hide = false;
  ev_draw_body(0x1000, &fr, &pal, &hide);
  CHECK(wi(m, "body_n") == 0, "wasm draw_body: queued, not run in the draw");
  ev_frame_mark();
  ev_player_update(1.0 / 60, 0x1000, 0);
  CHECK(wi(m, "body_n") == 1 && wi(m, "body_f") == 3, "wasm draw_body: notified at the drain with the game's frame");
  // net_on: only this mod's tag, only that name
  ev_net_seen(0x1000, 42, net_mod_tag(m->mod), net_name_tag("ping", 4));
  ev_net_seen(0x1000, 7, net_mod_tag(m->mod) ^ 1, net_name_tag("other", 5));   // (another mod's message)
  frame(1.0 / 60);
  CHECK(wi(m, "ping_v") == 42 && wi(m, "ping_from") != 0 && wi(m, "other_v") == -1,
        "wasm net_on: the named handler gets (sender, value); another mod's tag is not delivered");
  ev_net_seen(0x1000, 5, net_mod_tag(m->mod), net_name_tag("other", 5));
  frame(1.0 / 60);
  CHECK(wi(m, "other_v") == 5 && wi(m, "ping_v") == 42, "wasm net_on: the other name's handler only");
  // a trap after an answer: nothing taken, the mod off
  hurt(5, 9, 0);
  CHECK(amt == 9 && m->mod.off.load(), "wasm hurt: a trap after answer(amount, 0) takes nothing; the mod off");
  ev_stage_end();
  // answer outside an answered handler traps
  CHECK(wa_load("wans2"), "wasm answers: a second copy loads");
  LoadedMod* m2 = find("wans2");
  if (m2) CHECK(wi(m2, "outside") == INT32_MIN && m2->mod.off.load() && logged("only inside a hurt"),
                "wasm answer outside a handler traps");
  reset();
}

// The in-game WASM proof mod (proof-wasm-parity/wasm-parity) loads with all its handlers on the mocks
static void test_wasm_parity_proof() {
  FILE* f = fopen("..\\..\\..\\..\\tools\\hodproxy\\behaviour\\proof\\proof-wasm-parity\\wasm-parity\\main.wasm", "rb");
  std::vector<uint8_t> w(1 << 17);
  size_t n = f ? fread(w.data(), 1, w.size(), f) : 0;
  if (f) fclose(f);
  CHECK(n > 0, "proof wasm-parity: main.wasm built (proof-wasm-parity\\build.cmd)");
  if (!n) return;
  std::string d = mod_dir("wasm-parity");
  write_file(d + "\\main.wasm", w.data(), n);
  write_text(d + "\\behaviour.txt", "api 1\nwasm main\n");
  CHECK(run("wasm-parity") == 1 && logged("wasm-parity: loaded, handlers registered=1"),
        "proof wasm-parity: loads, 11 handlers");
  LoadedMod* m = find("wasm-parity");
  if (!m || m->mod.off.load()) {
    printf("%s", g_log.c_str());
    return;
  }
  ev_stage_enter(); ev_stage_start();
  ev_obj_spawn(0x3000, K_ENEMY);
  frame(1.0 / 60);
  double amt = 10;
  uint32_t bits = 0;
  bool cancel = false;
  ev_hurt(0x1000, K_PLAYER, 0x3000, K_ENEMY, &amt, &bits, &cancel);
  CHECK(logged("wasm-parity: frame handlers run") && logged("wasm-parity: spawn kind=2") && amt == 10 && !m->mod.off.load(),
        "proof wasm-parity: frame, spawn and a neutral hurt answer on the mocks");
  ev_stage_end();
  reset();
}
