// The Shield Rod as a behaviour mod (tools/hodproxy/behaviour/proof/proof-shield-rod; SHIELD_ROD_BEHAVIOUR_PLAN.md part
// I), included by test_bh_game.cpp after test_bh_game_shield.inc (its mocks: g_cues, g_strikes_made, g_guard_ok,
// g_near_enemy). The mod runs on the real data: the Mod Loader's shield-rod.dat (out\sr_loader, made by the
// recipes from the disc; never in the repo) copied in as spells.bin, the rod numbered by an "items" file (item 211,
// weapon 160, as the loader gives it). Player 0 (0x1000) is this machine's at (100, 200) facing right, player 1
// (0x2000) a remote copy at (300, 200); INT 7 and 9.

static const char kSrDat[] = "out\\sr_loader\\features\\shield-rod\\shield-rod.dat";
static bool srmod_install() {
  if (GetFileAttributesA(kSrDat) == INVALID_FILE_ATTRIBUTES) {   // (made from the disc, never in the repo: a clean clone skips)
    printf("SKIPPED srmod: no %s (the Mod Loader's data made from the game disc; make_shield_rod.py makes it)\n", kSrDat);
    return false;
  }
  std::string src = "..\\..\\..\\..\\tools\\hodproxy\\behaviour\\proof\\proof-shield-rod", d = mod_dir("proof-shield-rod");
  write_text(d + "\\items.json",
             "{\"shield-rod\": {\"kind\": \"weapon\", \"type\": 1, \"index\": 160, \"id\": 211, \"cast\": 1}}\n");
  for (const char* f : {"behaviour.txt", "main.lua", "settings.json"}) {
    std::string t = read_text(src + "\\" + f);
    CHECK(!t.empty(), "srmod: proof file read");
    write_text(d + "\\" + f, t);
  }
  bool ok = CopyFileA(kSrDat, (d + "\\spells.bin").c_str(), FALSE) != 0;
  CHECK(ok, "srmod: the Mod Loader's shield-rod.dat copied in as spells.bin (out\\sr_loader)");
  return ok;
}
// player 0 guards with the shield in slot `shield` and presses the rod's button (the other slot)
static void srmod_press(int shield) {
  uint32_t guard = shield ? 0x40 : 0x20, rod = shield ? 0x20 : 0x40;
  g_p[0].held = guard;
  frame();
  g_p[0].held = guard | rod;
  frame();   // (the cast: after this frame's effects, as the compiled driver)
  g_p[0].held = guard;
}
static double srmod_stat(uint8_t stat, uint32_t guest, int32_t weapon = -1) {
  double v = 10;
  ev_modifiers(stat, obj_find(guest), -1, &v, weapon);
  return v;
}
static bool srmod_cue(const char* prefix) {
  for (auto& c : g_cues)
    if (!strncmp(c.c_str(), prefix, strlen(prefix))) return true;
  return false;
}
// a fresh stage (the mod's state, the strikes and the players' handles go), the equipment set again
static void srmod_stage(uint32_t shield_item) {
  ev_stage_end();
  ev_stage_enter(); ev_stage_start();
  g_p[0].hp = 100, g_p[0].mp = 50, g_p[0].held = 0, g_p[1].mp = 50;
  g_p[0].equip[0] = shield_item, g_p[0].equip[1] = 211;
  frame();
  g_calls.clear();
  g_cues.clear();
  g_strikes_made.clear();
}

static void test_srmod() {
  players_reset();
  g_stage = true;
  g_nbanks.store(0);
  g_cues.clear();
  g_strikes_made.clear();
  g_strike_made = 1;
  g_guard_ok = false;
  g_near_enemy = 0;
  if (!srmod_install()) return;
  CHECK(run("proof-shield-rod") == 1, "srmod: the mod loads with the real data");
  LoadedMod* m = find("proof-shield-rod");
  if (!m || !m->lua) return (void)printf("%s", g_log.c_str());
  CHECK(has("shield-rod: rod item 211 (weapon 160); 139640 quads, 29650 ticks, 158 children, 241 sounds"),
        "srmod: spells.bin parsed and checked (every table, the rod from the items file)");
  CHECK(g_nbanks.load() == 1 && !strcmp(g_banks[0].xsb, "D:\\data\\sound\\SE_SHIELDROD.xsb"), "srmod: its sound bank");
  CHECK(g_nsprites.load() == 12, "srmod: the 12 shield sprites the data uses");
  for (int i = 0; i < g_nsprites.load(); i++) sprite_set_state(i, true, 256), sprite_set_ready(i, true);
  ev_stage_enter(); ev_stage_start();
  g_p[0].equip[0] = 152, g_p[0].equip[1] = 211;   // (the Knight Shield in slot 0, the rod in slot 1)
  frame();
  CHECK(srmod_stat(MS_ATK, 0x1000, 160) == 15 && srmod_stat(MS_ATK, 0x1000) == 10 && srmod_stat(MS_ATK, 0x2000, 160) == 10,
        "srmod: the rod's +5 ATK on its own weapon while the other hand holds a shield");

  // --- a cast: guard (X) + the rod's button (Y): MP, the announce, the timeline's first sound
#ifdef HOD_FORK_HOST   // (a message of its own, not the game's player event)
  static std::vector<NvBytes> sent;
  static uint32_t sent_tag;
  static std::string sent_name;
  sent.clear();
  const auto send_before = g_net_data_send;
  g_net_data_send = [](uint32_t tag, const char* name, size_t n, const uint8_t* b, size_t len) {
    sent.push_back(NvBytes(b, b + len)), sent_tag = tag, sent_name.assign(name, n);
    return 0;
  };
#else
  uint32_t tag_a = 0, tag_b = 0;
#endif
  g_calls.clear();
  g_cues.clear();
  srmod_press(0);
  CHECK(g_p[0].mp == 40 && has("cast the Knight Shield spell for 10 MP (40 left)"), "srmod: the cast pays its 10 MP");
#ifdef HOD_FORK_HOST
  g_net_data_send = send_before;
  CHECK(sent.size() == 1 && !count(GF_SPAWN_EVENT), "srmod: the cast is announced (hod.net.send: one message)");
#else
  bool announce = count(GF_SPAWN_EVENT) == 1;
  for (auto& c : g_calls)
    if (c.fn == GF_SPAWN_EVENT) {
      announce = announce && c.n == 8 && c.a[0] == 0x1000 && c.a[1] == 152 && c.a[2] == 11 && c.a[3] == 1;
      tag_a = (uint32_t)c.a[6], tag_b = (uint32_t)c.a[7];
    }
  CHECK(announce, "srmod: the cast is announced (hod.net.send: the spawn event, the shield's item)");
#endif
  frame();
  CHECK(srmod_cue("SE_SR_0641@"), "srmod: the spell's first sound (SE_SR_%04X of the data's id)");
  int n = 2;   // (frames since the cast frame's start: tick t runs at the frame after the cast + t)
  for (; n < 170; n++) frame();
  CHECK(srmod_stat(MS_ATK, 0x1000) == 30 && srmod_stat(MS_ATK, 0x1000, 160) == 35, "srmod: the Knight buff: ATK +20");
  CHECK(srmod_stat(MS_ATK, 0x2000) == 30, "srmod: shared with a player within 320 x 240 px");
  collect(0);
  bool notice = false, art = false;
  for (auto& x : g_drawn) {
    notice = notice || (x.c.kind == 0 && x.c.frame == 66);   // (the Knight row's ATK notice)
    art = art || x.c.kind == 1;
  }
  CHECK(notice && art, "srmod: the notice and the spell's quads are drawn");
  for (; n < 163 + 4080; n++) frame();
  CHECK(srmod_stat(MS_ATK, 0x1000) == 30, "srmod: the buff still on just before buff_frames");
  for (; n < 163 + 4100; n++) frame();
  CHECK(srmod_stat(MS_ATK, 0x1000) == 10 && srmod_stat(MS_ATK, 0x1000, 160) == 15, "srmod: the buff ends after buff_frames");
  // the replay of a remote cast (its announce, as this machine gets it): no MP; its buff reaches player 0 too
#ifdef HOD_FORK_HOST
  CHECK(!sent.empty() && ev_net_data(0x2000, sent_tag, sent_name.c_str(), sent_name.size(), NvBytes(sent[0])), "srmod: the message is taken on the other PC");
#else
  ev_net_seen(0x2000, 152, tag_a & 0xFFFF, tag_b & 0xFFFF);
#endif
  frame();
  CHECK(has("online player 1 cast the Knight Shield spell") && g_p[1].mp == 50, "srmod: a remote cast replays without MP");
  for (int i = 0; i < 170; i++) frame();
  CHECK(srmod_stat(MS_ATK, 0x2000) == 30 && srmod_stat(MS_ATK, 0x1000) == 30, "srmod: the replayed buff (caster and near)");
  for (int i = 0; i < 40; i++) frame();   // (the replayed visual over: the next cast may start)

  // --- too little MP: refused (its sound), nothing spent, nothing announced
  g_calls.clear();
  g_cues.clear();
  g_p[0].mp = 5;
  srmod_press(0);
  CHECK(g_p[0].mp == 5 && srmod_cue("SE_SYS_GET_MAGICITEM@") && count(GF_SPAWN_EVENT) == 0 &&
            has("Knight Shield spell: 10 MP needed, 5 left"),
        "srmod: short MP refuses (the refused sound, no spend)");

  // --- the Leather Shield: DEF +20
  srmod_stage(154);
  srmod_press(0);
  CHECK(g_p[0].mp == 40, "srmod: Leather pays 10 MP");
  for (int i = 0; i < 170; i++) frame();
  CHECK(srmod_stat(MS_DEF, 0x1000) == 30 && srmod_stat(MS_ATK, 0x1000) == 10, "srmod: the Leather buff: DEF +20");

  // --- the Iron Shield: its blades strike at the magic rule P + (P/64 + 0.25) x INT
  srmod_stage(151);
  srmod_press(0);
  for (int i = 0; i < 130; i++) frame();
  double iron = std::floor(40 + (40 / 64.0 + 0.25) * 7);   // (46)
  bool ok = !g_strikes_made.empty();
  for (auto& r : g_strikes_made)
    ok = ok && r.owner == 0x1000 && r.power == (float)iron && r.key == 1 && std::fabs(r.repeat - (12 / 60.0f - 1e-6f)) < 1e-5 &&
         !r.regions && r.hw >= 1 && r.hh >= 1;
  CHECK(ok, "srmod: Iron's strikes: power 46 (40 at INT 7), its repeat key and window");
  CHECK(count(GF_INT_TOTAL, 0x1000) > 0, "srmod: INT by the game's getter (p.int)");

  // --- the Dark Shield: the close view's area, by regions; then its 32 spirits
  srmod_stage(149);
  srmod_press(0);
  for (int i = 0; i < 85; i++) frame();
  bool area = false;
  for (auto& r : g_strikes_made)
    area = area || (r.regions && r.key == 0 && r.power == 35 && r.hw == 264 && r.hh == 220 && r.x == 263.5f && r.y == 220);
  CHECK(area, "srmod: Dark's area: 854 x 480 around the caster, clipped to the stage, power 35, region strikes");
  for (int i = 0; i < 300; i++) frame();
  CHECK(!m->mod.off.load() && !has("instruction budget") && !has("CPU time"), "srmod: Dark's timeline within the budgets");

  // --- Medusa (homing on the nearest enemy), Fire, Skull, the Axe Knight: the mod stays on through their timelines
  g_near_enemy = 0x9100;
  srmod_stage(153);
  srmod_press(0);
  for (int i = 0; i < 660; i++) frame();
  bool medusa = false;
  for (auto& r : g_strikes_made) medusa = medusa || (r.elements == 0x8000 && r.power == std::floor(25 + (25 / 64.0 + .25) * 7));
  CHECK(medusa, "srmod: Medusa's beams strike (stone)");
  g_near_enemy = 0;
  srmod_stage(150);
  srmod_press(0);
  for (int i = 0; i < 420; i++) frame();
  bool fire = false;
  for (auto& r : g_strikes_made) fire = fire || (r.elements == 0x100 && r.regions);
  CHECK(fire, "srmod: Fire's flames strike (fire, by regions)");
  srmod_stage(147);
  srmod_press(0);
  for (int i = 0; i < 300; i++) frame();
  CHECK(!g_strikes_made.empty(), "srmod: Skull strikes");
  srmod_stage(148);
  srmod_press(0);
  for (int i = 0; i < 400; i++) frame();
  CHECK(!g_strikes_made.empty() && srmod_cue("SE_SR_064B@") && srmod_cue("SE_SR_0634@"),
        "srmod: the Axe Knight walks (its steps) and swings");
  CHECK(!m->mod.off.load() && !has("instruction budget") && !has("CPU time"), "srmod: the timelines within the budgets");

  // --- the Alucard Shield: the leech (guard box strikes, MP drain, a contact heals and gives MP, invulnerability)
  srmod_stage(143);
  g_guard_ok = true;
  g_p[0].guard = 0;
  srmod_press(0);
  CHECK(g_p[0].mp == 30, "srmod: the Alucard Shield pays 20 MP");
  for (int i = 0; i < 200; i++) frame();
  const StrikeReq* leech = nullptr;
  for (auto& r : g_strikes_made)
    if (r.key == 2) leech = &r;
  CHECK(leech && leech->x == 110 && leech->y == 180 && leech->hw == 20 && leech->hh == 30 &&
            leech->power == std::floor(30 + (30 / 64.0 + .25) * 7) && std::fabs(leech->repeat - 0.1f) < 1e-6,
        "srmod: the leech strikes the guard box (power 35 by leech_power)");
  CHECK(g_p[0].mp < 30 && g_p[0].mp > 20, "srmod: guarding with it drains MP");
  if (leech) {
    uint32_t packed = leech->packed;
    g_calls.clear();
    ev_obj_hit(0x1000, K_PLAYER, 0x9200, K_ENEMY, 5, 0, packed);
    frame();
    frame();
    CHECK(healed(0x1000) == 8 && count(GF_RECOVER, 0x1000) == 1 && count(GF_HEARTS, 0x1000) == 1,
          "srmod: a contact that took HP heals 8 and gives 1 MP");
    double amount = 12;
    uint32_t bits = 0;
    bool cancel = false;
    CHECK(ev_hurt(0x1000, K_PLAYER, 0, K_NONE, &amount, &bits, &cancel) && cancel, "srmod: then invulnerable");
  }
  g_guard_ok = false;
  g_p[0].guard = -1;
  CHECK(!m->mod.off.load(), "srmod: still on");
  if (g_fail) printf("%s", g_log.c_str());
  for (size_t at = 0; (at = g_log.find("proof-shield-rod: budget peak", at)) != std::string::npos; at++)
    printf("%s\n", g_log.substr(at, g_log.find('\n', at) - at).c_str());
  ev_stage_end();
  g_nbanks.store(0);
}
