// Tests of the lock-free declared tables (bh_rules.h, bh_rules_api.h; item 7): claims (load, rows, stage, withdraw,
// off mods, chain order, MP cost, handlers notified), damage rules, attack rules (swings), modifiers, body overrides,
// the snapshots' pending publish, Lua and WASM. Run from tools\hodproxy\tests\harness (opens out\rulemod.wasm, writes
// out\rules_tmp).
#include <windows.h>
#include <cstdio>
#include <string>
#include <vector>
#include "../../../../tools/hodproxy/behaviour/bh_thread.h"
#include "../../../../tools/hodproxy/behaviour/bh_engine.h"

using namespace bh;
static int g_fail = 0, g_ok = 0;
#define CHECK(c, what)                                \
  do {                                                \
    if (c) {                                          \
      g_ok++;                                         \
    } else {                                          \
      g_fail++;                                       \
      printf("FAIL %s (line %d)\n", what, __LINE__); \
    }                                                 \
  } while (0)

static std::string g_log;
static void sink(const char* line) {
  g_log += line;
  g_log += "\n";
}
static std::string g_root;
static void write_file(const std::string& path, const void* d, size_t n) {
  FILE* f = fopen(path.c_str(), "wb");
  if (!f) {
    printf("cannot write %s\n", path.c_str());
    exit(2);
  }
  fwrite(d, 1, n, f);
  fclose(f);
}
static void write_text(const std::string& path, const std::string& s) { write_file(path, s.data(), s.size()); }
static std::string mod_dir(const char* id) {
  std::string d = g_root + "\\behaviour\\" + id;
  CreateDirectoryA((g_root + "\\behaviour").c_str(), nullptr);
  CreateDirectoryA(d.c_str(), nullptr);
  return d;
}
static void reset() {
  for (int i = 0; i < g_nmods; i++) loaded_free(g_mods[i]);
  g_nmods = 0;
  g_log.clear();
  g_frame_no = 0;
  g_frame_done = 0;
  g_tick_acc = 0;
}
static int run(const char* list) {
  reset();
  SetEnvironmentVariableA("HOD_BEHAVIOUR", list);
  SetEnvironmentVariableA("HOD_FEATURE_DATA", g_root.c_str());
  return load_mods(1, sink);
}
static LoadedMod* find(const char* id) {
  for (int i = 0; i < g_nmods; i++)
    if (!strcmp(g_mods[i]->mod.id, id)) return g_mods[i];
  return nullptr;
}
static lua_Integer gint(LoadedMod* m, const char* name) {
  lua_getglobal(m->lua->L, name);
  lua_Integer v = lua_tointeger(m->lua->L, -1);
  lua_pop(m->lua->L, 1);
  return v;
}
static std::string gstr(LoadedMod* m, const char* name) {
  lua_getglobal(m->lua->L, name);
  std::string v = lua_type(m->lua->L, -1) == LUA_TSTRING ? lua_tostring(m->lua->L, -1) : "";
  lua_pop(m->lua->L, 1);
  return v;
}
static bool gtrue(LoadedMod* m, const char* name) {
  lua_getglobal(m->lua->L, name);
  bool v = lua_toboolean(m->lua->L, -1);
  lua_pop(m->lua->L, 1);
  return v;
}
static void ldo(LoadedMod* m, const char* code) {
  if (luaL_dostring(m->lua->L, code)) {
    printf("lua: %s\n", lua_tostring(m->lua->L, -1));
    lua_pop(m->lua->L, 1);
  }
}
static int32_t wi(LoadedMod* m, const char* fn) {
  IM3Function f = nullptr;
  if (wm_call(m->wasm[0], fn, 0, nullptr, kWasmHandlerUnits, 200, &f) != WCALL_OK) return INT32_MIN;
  int32_t r = 0;
  const void* rv[1] = {&r};
  if (m3_GetRetCount(f) == 1) wm_get_results(m->wasm[0], f, 1, rv);
  return r;
}
// A rule made from inside player 0's own update: todo = function(p) ... end, then its before_update runs it
static void todo(LoadedMod* m, const char* body) {
  std::string code = std::string("todo = function(p) ") + body + " end";
  ldo(m, code.c_str());
  ev_before_update(1.0 / 60, 0x1000, 0);
}
static void drain_p0() {
  ev_frame_mark();
  ev_player_update(1.0 / 60, 0x1000, 0);
}

// --- the snapshot publish that has to wait (v0.9) ------------------------------------------------------------------------
static void test_pending() {
  ModRules* r = new ModRules;
  rules_init(*r);
  Claim c = {};
  c.kind = 1, c.index = 1, c.result = CR_HANDLED;
  snap_room(r->claims, r->claims.n + 1), r->claims.r[r->claims.n++] = c;
  rules_publish(*r, RT_CLAIM);
  SnapRead<ClaimSnap> rd;
  const ClaimSnap* held = snap_read_begin(r->t_claims, rd);
  CHECK(held && held->n == 1, "pending: a reader holds the first snapshot");
  snap_room(r->claims, r->claims.n + 1), r->claims.r[r->claims.n++] = c;
  rules_publish(*r, RT_CLAIM);   // (the first is retired, still read)
  snap_room(r->claims, r->claims.n + 1), r->claims.r[r->claims.n++] = c;
  rules_publish(*r, RT_CLAIM);   // (can't go out: pending)
  CHECK(r->needs_flush.load() && r->t_claims.pending && r->t_claims.cur.load()->n == 2,
        "pending: a publish behind a held snapshot waits (needs_flush)");
  CHECK(held->n == 1, "pending: the held snapshot is unchanged");
  snap_read_end(rd);
  rules_flush(*r);
  CHECK(!r->needs_flush.load() && r->t_claims.cur.load()->n == 3 && !r->t_claims.pending, "pending: flushed at a drain");
  CHECK(g_rules_live[RT_CLAIM].load() == 3, "live count follows the table");
  rules_free(*r);
  CHECK(g_rules_live[RT_CLAIM].load() == 0 && !r->t_claims.cur.load(), "free: the tables go");
  delete r;
}

static const char kLuaB[] = "x = 1\n";
static const char kLuaA[] = R"(
  casts, pre, bodies, hurts = 0, 0, 0, 0
  hod.on('cast', function(p, k, i, l) casts = casts + 1 return 'refuse' end)
  hod.on('cast_preload', function() pre = pre + 1 end)
  hod.on('draw_body', function(p, f, pal) bodies = bodies + 1 last_f = f end)
  hod.on('hurt', function(t, s, a) hurts = hurts + 1 end)
  hod.on('before_update', function(p)
    P = P or p
    if todo then local f = todo todo = nil f(p) end
  end)
  c1 = hod.claim_skill{kind = 6, index = 5, mp_cost = 3}
  c1b = hod.claim_skill{kind = 6, index = 5, mp_cost = 3}
  same = c1 == c1b
  c2 = hod.claim_skill{kind = 6, index = 9, result = 'native', order = -1}
  c3 = hod.claim_skill{kind = 6, index = 30, result = 'native', order = -1}
  c4 = hod.claim_skill{kind = 6, index = 30, result = 'refuse', player = nil, order = 5}
  ok1, e_char = pcall(hod.claim_skill, {kind = 1, index = 1, character = 2})
  ok2, e_stat = pcall(hod.modifier, {stat = 'con'})
  ok3, e_row = pcall(hod.claim_skill, {kind = 6, index = 7})
  ok4, e_key = pcall(hod.damage_rule, {target = 1, cancel = true, bogus = 1})
  ok5, e_absorb = pcall(hod.damage_rule, {flag = 1})
)";

static void test_rules() {
  char cwd[MAX_PATH];
  GetCurrentDirectoryA(MAX_PATH, cwd);
  g_root = std::string(cwd) + "\\out\\rules_tmp";
  CreateDirectoryA(g_root.c_str(), nullptr);
  std::string b = mod_dir("rb"), a = mod_dir("ra"), w = mod_dir("rw"), d = mod_dir("rd");
  write_text(b + "\\behaviour.txt", "api 1\nrow 6 7\nrow 6 8 native\nlua main\n");
  write_text(b + "\\main.lua", kLuaB);
  write_text(a + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(a + "\\main.lua", kLuaA);
  write_text(d + "\\behaviour.txt", "api 1\nrow 6 7\nlua main\n");   // (rb's row again: refused)
  write_text(d + "\\main.lua", kLuaB);
  FILE* f = fopen("out\\rulemod.wasm", "rb");
  std::vector<uint8_t> wb(65536);
  size_t n = f ? fread(wb.data(), 1, wb.size(), f) : 0;
  if (f) fclose(f);
  CHECK(n > 0, "rules: out\\rulemod.wasm");
  write_file(w + "\\rw.wasm", wb.data(), n);
  write_text(w + "\\behaviour.txt", "api 1\nwasm rw\n");
  CHECK(run("rb,ra,rw,rd") == 3, "rules: three mods load, the one repeating another's row doesn't");
  CHECK(g_log.find("row 6/7 is also another mod's added row") != std::string::npos, "rows: a row of two mods refused");
  LoadedMod* mb = find("rb");
  LoadedMod* ma = find("ra");
  LoadedMod* mw = find("rw");
  if (!mb || !ma || !mw || !ma->lua || mw->nwasm != 1) return;
  CHECK(gtrue(ma, "same"), "claim: the same (kind, index) gives the same handle");
  CHECK(gstr(ma, "e_char").find("character needs one of this mod's host characters") != std::string::npos,
        "claim: character in a mod with no host characters raises (v0.47)");
  CHECK(gstr(ma, "e_stat").find("stat 'con' is not in this engine build") != std::string::npos,
        "modifier: a later stat says so");
  CHECK(gstr(ma, "e_row").find("another mod's added row") != std::string::npos, "claim: another mod's row refused");
  CHECK(gstr(ma, "e_key").find("unknown option 'bogus'") != std::string::npos &&
            gstr(ma, "e_absorb").find("'flag' is dropped") != std::string::npos,
        "damage_rule: unknown and later options");
  CHECK(ev_wants(EV_CAST) && ev_draw_body_wanted() && mw->mod.rules.wants_body,
        "wants: claims answer casts; the WASM body_override import installs the draw hooks");

  ev_stage_start();
  ev_frame_mark();
  ev_player_update(1.0 / 60, 0x1000, 0);   // (player 0's handle)
  // claims
  float mp = -1;
  uint8_t r = ev_cast(0x1000, 0, 6, 5, 1, &mp);
  CHECK(r == CAST_HANDLED && mp == 3 && gint(ma, "casts") == 0, "claim: handled, its MP cost, the handler not run");
  drain_p0();
  CHECK(gint(ma, "casts") == 0, "claim: a cast that costs MP isn't notified before the hook's MP check");
  ev_cast_paid(0x1000, 0, 6, 5, 1, true);
  drain_p0();
  CHECK(gint(ma, "casts") == 1, "claim: the cast handler notified at the player's drain once paid");
  CHECK(ev_cast(0x1000, 0, 6, 7, 1, &mp) == CAST_REFUSE && mp == 0, "row: an added row refuses with no script");
  CHECK(ev_cast(0x1000, 0, 6, 8, 1, &mp) == CAST_NATIVE && gint(ma, "casts") == 1, "row: a native row stays native");
  CHECK(ev_cast(0x1000, 0, 6, 9, 1) == CAST_NATIVE && gint(ma, "casts") == 1,
        "claim: a native claim is final too (the handler only notified)");
  CHECK(ev_cast(0x1000, 0, 6, 30, 1) == CAST_REFUSE, "claim: the first non-native in chain order decides");
  CHECK(ev_cast(0x1000, 0, 2, 5, 1) == CAST_REFUSE && gint(ma, "casts") == 2, "claim: no claim, the chain answers");
  CHECK(wi(mw, "claim") != 0 && ev_cast(0x1000, 0, 6, 20, 1) == CAST_REFUSE, "claim (WASM): refuse at hod_init");
  CHECK(ev_cast_preload(0x1000, 0, 6, 5) && !ev_cast_preload(0x1000, 0, 6, 8) && gint(ma, "pre") == 0,
        "preload: the claims answer it, the handler notified later");
  drain_p0();
  CHECK(gint(ma, "pre") == 2 && gint(ma, "casts") == 4,
        "preload/cast: notifications delivered (claimed casts that go ahead: 2; refused ones: none)");

  // stage changes of a load claim come back at stage_end; a stage claim goes
  todo(ma, "hod.claim_skill{kind = 6, index = 5, result = 'refuse'} cs = hod.claim_skill{kind = 6, index = 40}");
  CHECK(ev_cast(0x1000, 0, 6, 5, 1) == CAST_REFUSE && ev_cast(0x1000, 0, 6, 40, 1) == CAST_HANDLED,
        "claim: changed and made in the stage");

  // damage rules (player 0 only)
  todo(ma, "R1 = hod.damage_rule{target = p, scale = 0.5, when = {elements = {'fire'}}}"
           " R2 = hod.damage_rule{target = p, cancel = true, order = -5, when = {status = {'poison'}}}"
           " R3 = hod.damage_rule{target = p, strip_status = {'curse'}}"
           " R5 = hod.damage_rule{target = p, set = 1, seconds = 1/60, when = {elements = {'holy'}}}");
  double amt = 100;
  uint32_t bits = 0x100;
  bool cancel = false;
  CHECK(ev_hurt(0x1000, K_PLAYER, 0, K_NONE, &amt, &bits, &cancel) && amt == 50 && !cancel && gint(ma, "hurts") == 1,
        "damage: scaled by its element, the hurt chain still runs");
  amt = 100, bits = 0x4100, cancel = false;
  CHECK(ev_hurt(0x1000, K_PLAYER, 0, K_NONE, &amt, &bits, &cancel) && cancel && gint(ma, "hurts") == 1,
        "damage: cancel (by status, order first) stops the rest and the chain");
  amt = 100, bits = 0x2020, cancel = false;
  ev_hurt(0x1000, K_PLAYER, 0, K_NONE, &amt, &bits, &cancel);
  CHECK(bits == 0x20 && amt == 100, "damage: strip_status");
  ldo(ma, "U2 = hod.rule_uses(R2) U1 = hod.rule_uses(R1) Ux = hod.rule_uses(c1)");
  CHECK(gint(ma, "U2") == 1 && gint(ma, "U1") == 1 && !gtrue(ma, "Ux"), "damage: rule_uses counts");
  Sleep(40);
  amt = 100, bits = 0x800, cancel = false;
  ev_hurt(0x1000, K_PLAYER, 0, K_NONE, &amt, &bits, &cancel);
  CHECK(amt == 100, "damage: a timed rule expires");
  amt = 100, bits = 0x100, cancel = false;
  ev_hurt(0x2000, K_PLAYER, 0, K_NONE, &amt, &bits, &cancel);
  CHECK(amt == 100, "damage: another player isn't the target");
  ldo(ma, "W1 = hod.withdraw(R1) W1b = hod.withdraw(R1)");
  amt = 100, bits = 0x100, cancel = false;
  ev_hurt(0x1000, K_PLAYER, 0, K_NONE, &amt, &bits, &cancel);
  CHECK(gtrue(ma, "W1") && !gtrue(ma, "W1b") && amt == 100, "damage: withdrawn (once)");

  // after_hit_seconds (v0.47): only within that time after the target's last hit that took HP (ev_note_hurt)
  todo(ma, "RH = hod.damage_rule{target = p, cancel = true, after_hit_seconds = 0.06}");
  amt = 100, bits = 0, cancel = false;
  ev_hurt(0x1000, K_PLAYER, 0, K_NONE, &amt, &bits, &cancel);
  CHECK(!cancel && amt == 100, "after_hit: no hit that took HP known yet: the rule doesn't apply");
  ev_note_hurt(0x1000, K_PLAYER);
  amt = 100, bits = 0, cancel = false;
  CHECK(ev_hurt(0x1000, K_PLAYER, 0, K_NONE, &amt, &bits, &cancel) && cancel, "after_hit: inside the window: applies");
  ev_note_hurt(0x2000, K_PLAYER);   // (another player's hit stamps only that player)
  Sleep(100);
  amt = 100, bits = 0, cancel = false;
  ev_hurt(0x1000, K_PLAYER, 0, K_NONE, &amt, &bits, &cancel);
  CHECK(!cancel && amt == 100, "after_hit: after the window: doesn't apply");
  ev_note_hurt(0x1000, K_PLAYER);
  amt = 100, bits = 0, cancel = false;
  CHECK(ev_hurt(0x1000, K_PLAYER, 0, K_NONE, &amt, &bits, &cancel) && cancel, "after_hit: a new hit opens it again");
  todo(ma, "WRH = hod.withdraw(RH) "
           "e_ah1 = select(2, pcall(hod.damage_rule, {target = p, cancel = true, after_hit_seconds = 0})) "
           "e_ah2 = select(2, pcall(hod.damage_rule, {target = p, cancel = true, after_hit_seconds = 61}))");
  CHECK(gtrue(ma, "WRH") && gstr(ma, "e_ah1").find("after_hit_seconds must be a number") != std::string::npos &&
            gstr(ma, "e_ah2").find("after_hit_seconds must be a number") != std::string::npos,
        "after_hit: 1/60-60 s, else raises");

  // absorb (v0.47): stops the chain as cancel does, the hit heals by the amount reached (earlier rules first)
  todo(ma, "RS = hod.damage_rule{target = p, scale = 0.5, order = 1} RA = hod.damage_rule{target = p, absorb = true, order = 2}"
           " RN = hod.damage_rule{target = p, set = 999, order = 3}");
  {
    int h0 = (int)gint(ma, "hurts");
    bool rabs = false;
    amt = 100, bits = 0x2000, cancel = false;
    CHECK(ev_hurt(0x1000, K_PLAYER, 0, K_NONE, &amt, &bits, &cancel, nullptr, 0, &rabs) && rabs && !cancel && amt == 50 &&
              gint(ma, "hurts") == h0,
          "absorb: the scaled amount, later rules and the hurt chain don't run");
    amt = 100, bits = 0, cancel = false;
    CHECK(ev_hurt(0x1000, K_PLAYER, 0, K_NONE, &amt, &bits, &cancel) && cancel, "absorb: a caller that can't heal gets a cancel");
    // (follow-up 2026-12-06: an absorb after a set = 0 or scale = 0 rule reaches nothing: a cancel, never a heal of 0)
    todo(ma, "R0 = hod.damage_rule{target = p, set = 0, order = 0}");
    rabs = true, amt = 100, bits = 0, cancel = false;
    CHECK(ev_hurt(0x1000, K_PLAYER, 0, K_NONE, &amt, &bits, &cancel, nullptr, 0, &rabs) && !rabs && cancel,
          "absorb: after set = 0 the hit is cancelled, not absorbed (no heal of 0)");
    todo(ma, "hod.withdraw(R0) R0 = hod.damage_rule{target = p, scale = 0, order = 0}");
    rabs = true, amt = 100, bits = 0, cancel = false;
    CHECK(ev_hurt(0x1000, K_PLAYER, 0, K_NONE, &amt, &bits, &cancel, nullptr, 0, &rabs) && !rabs && cancel,
          "absorb: after scale = 0 the same");
    todo(ma, "hod.withdraw(R0) hod.withdraw(RS) hod.withdraw(RA) hod.withdraw(RN) "
             "e_ab1 = select(2, pcall(hod.damage_rule, {target = p, absorb = true, cancel = true})) "
             "e_ab2 = select(2, pcall(hod.damage_rule, {target = p, absorb = false})) "
             "e_ab3 = select(2, pcall(hod.damage_rule, {target = p, absorb = true, heals = true}))");
    CHECK(gstr(ma, "e_ab1").find("one of cancel, scale, set and absorb") != std::string::npos &&
              gstr(ma, "e_ab2").find("absorb is true or left out") != std::string::npos &&
              gstr(ma, "e_ab3").find("absorb is for damage only") != std::string::npos,
          "absorb: refusals");
  }
  // heals (v0.47): heals that reach the damage hook (ev_heal_rules); "only" leaves damage alone, true does both
  todo(ma, "RH1 = hod.damage_rule{target = p, heals = 'only', scale = 0.5}");
  {
    double hv = 40;
    bool hc = false;
    CHECK(ev_heal_rules(0x1000, &hv, &hc) && hv == 20 && !hc, "heals only: a heal of 40 gives 20");
    amt = 100, bits = 0, cancel = false;
    ev_hurt(0x1000, K_PLAYER, 0, K_NONE, &amt, &bits, &cancel);
    CHECK(amt == 100, "heals only: damage untouched");
    hv = 40;
    CHECK(!ev_heal_rules(0x2000, &hv, &hc) && hv == 40, "heals: another player's heal untouched");
    todo(ma, "hod.withdraw(RH1) RH2 = hod.damage_rule{target = p, heals = true, set = 5}");
    hv = 40, amt = 100, bits = 0, cancel = false;
    ev_hurt(0x1000, K_PLAYER, 0, K_NONE, &amt, &bits, &cancel);
    CHECK(ev_heal_rules(0x1000, &hv, &hc) && hv == 5 && amt == 5, "heals true: set acts on damage and heals");
    todo(ma, "hod.withdraw(RH2) RH3 = hod.damage_rule{target = p, heals = 'only', cancel = true}"
             " RH4 = hod.damage_rule{target = p, scale = 3}");
    hv = 40;
    CHECK(ev_heal_rules(0x1000, &hv, &hc) && hc, "heals: cancel refuses the heal");
    ldo(ma, "hod.withdraw(RH3)");
    hv = 40;
    CHECK(!ev_heal_rules(0x1000, &hv, &hc) && hv == 40 && !hc, "heals: a damage-only rule leaves heals alone");
    todo(ma, "hod.withdraw(RH4) "
             "e_h1 = select(2, pcall(hod.damage_rule, {target = p, heals = 'yes', cancel = true})) "
             "e_h2 = select(2, pcall(hod.damage_rule, {target = p, heals = true, cancel = true, when = {elements = {'fire'}}})) "
             "e_h3 = select(2, pcall(hod.damage_rule, {target = p, heals = 'only', strip_status = {'curse'}}))");
    CHECK(gstr(ma, "e_h1").find("heals is true, false or \"only\"") != std::string::npos &&
              gstr(ma, "e_h2").find("when and strip_status are for damage only") != std::string::npos &&
              gstr(ma, "e_h3").find("when and strip_status are for damage only") != std::string::npos,
          "heals: refusals");
  }

  // attack rules: a swing is a new weapon object
  todo(ma, "A1 = hod.attack_rule{player = p, add_elements = {'holy'}, hits = 1}");
  uint32_t add = 0;
  CHECK(ev_attack(0x1000, 0x7000, &add) && (add & 0x800), "attack: the first swing covered");
  add = 0;
  CHECK(ev_attack(0x1000, 0x7000, &add) && (add & 0x800), "attack: the whole swing");
  add = 0;
  ev_attack(0x1000, 0x7100, &add);
  CHECK(!(add & 0x800), "attack: hits = 1, the next swing isn't");
  ldo(ma, "UA = hod.rule_uses(A1)");
  CHECK(gint(ma, "UA") == 1, "attack: swings counted");
  // scale (v0.47): the covered swings' damage factor; rules multiply, each with its own swings
  todo(ma, "A2 = hod.attack_rule{player = p, scale = 2, hits = 2} A3 = hod.attack_rule{player = p, scale = 1.5}");
  {
    double k = 0;
    add = 0;
    CHECK(ev_attack(0x1000, 0x7A00, &add, &k) && k == 3 && !(add & 0x800), "attack scale: two rules multiply (2 x 1.5)");
    CHECK(ev_attack(0x1000, 0x7A00, &add, &k) && k == 3, "attack scale: the whole swing");
    ev_attack(0x1000, 0x7B00, &add, &k);
    CHECK(k == 3, "attack scale: the second swing");
    ev_attack(0x1000, 0x7C00, &add, &k);
    CHECK(k == 1.5, "attack scale: hits = 2 used up, the other rule still covers");
    ldo(ma, "WA2 = hod.withdraw(A2) WA3 = hod.withdraw(A3) UA2 = hod.rule_uses(A2)");
    ev_attack(0x1000, 0x7D00, &add, &k);
    CHECK(gtrue(ma, "WA2") && gtrue(ma, "WA3") && k == 1, "attack scale: withdrawn");
    todo(ma, "e_as1 = select(2, pcall(hod.attack_rule, {player = p, scale = 1001})) "
             "e_as2 = select(2, pcall(hod.attack_rule, {player = p})) "
             "e_as3 = select(2, pcall(hod.attack_rule, {player = p, weapon = 3}))");
    todo(ma, "e_as4 = select(2, pcall(hod.attack_rule, {player = p, scale = 2, swing_motions = {1}}))");
    CHECK(gstr(ma, "e_as1").find("scale must be a number") != std::string::npos &&
              gstr(ma, "e_as2").find("add_elements (names or bits) or scale is required") != std::string::npos &&
              gstr(ma, "e_as3").find("'weapon' is dropped (v0.47): make the rule on equip") != std::string::npos &&
              gstr(ma, "e_as4").find("'swing_motions' is dropped") != std::string::npos,
          "attack scale: 0-1000; add_elements or scale required");
  }

  // modifiers (mp_gain)
  todo(ma, "M1 = hod.modifier{stat = 'mp_gain', player = p, scale = 2, add = 1, source = 'hit'}");
  double mpv = 5;
  CHECK(ev_mp_gain(0x1000, 0, MPS_HIT, &mpv) && mpv == 11, "modifier: scale then add");
  mpv = 5;
  CHECK(!ev_mp_gain(0x1000, 0, MPS_CURSE, &mpv) && mpv == 5, "modifier: its source only");
  ldo(ma, "S1 = hod.set_modifier(M1, {add = 0})");
  mpv = 5;
  ev_mp_gain(0x1000, 0, MPS_HIT, &mpv);
  CHECK(gtrue(ma, "S1") && mpv == 10, "modifier: set_modifier");

  // speed and jump (bh_move.h: the chain on percent of stock; the field arithmetic)
  todo(ma, "MS = hod.modifier{stat = 'speed', player = p, scale = 1.5} MJ = hod.modifier{stat = 'jump', player = p, add = 25}");
  Kind pk = K_NONE;
  uint64_t ph = obj_find(0x1000, &pk);
  double sv = 100, jv = 100;
  CHECK(ph && ev_modifiers(MS_SPEED, ph, -1, &sv) && sv == 150 && ev_modifiers(MS_JUMP, ph, -1, &jv) && jv == 125,
        "speed/jump: the chains (scale 1.5 -> 150 %, add 25 -> 125 %)");
  CHECK(move_speed_field(0, 150) == 50 && move_speed_field(10, 150) == 40 && move_speed_field(0, -5) == -100 &&
            move_speed_field(0, 5000) == 900,
        "speed: +388 = v - 100 - +392, v clamped 0-1000");
  CHECK(move_jump_k(125) == 1.25 && move_jump_k(-1) == 0 && move_jump_k(900) == 4, "jump: k = v / 100, clamped 0-4");
  float nvy = 0, dy = 0;
  CHECK(move_jump_takeoff(0, -290, -290, 580, 1.0 / 60, 1.25, &nvy, &dy) && nvy == (float)(-290 * 1.25) && dy == 0,
        "jump: vy = the field exactly -> k x field");
  float stepped = (float)(-290 + 580 / 60.0);
  CHECK(move_jump_takeoff(0, stepped, -290, 580, 1.0 / 60, 1.25, &nvy, &dy) &&
            std::fabs(nvy - (-362.5 + 580 / 60.0)) < 1e-3 && std::fabs(dy - (-72.5 / 60)) < 1e-3,
        "jump: field + one gravity step -> k x field + the step, y moved by (k - 1) x field x dt");
  CHECK(!move_jump_takeoff(-290, -290, -290, 580, 1.0 / 60, 1.25, &nvy, &dy) &&
            !move_jump_takeoff(0, -200, -290, 580, 1.0 / 60, 1.25, &nvy, &dy) &&
            !move_jump_takeoff(0, -290, -290, 580, 1.0 / 60, 1, &nvy, &dy) &&
            !move_jump_takeoff(0, 0, 0, 580, 1.0 / 60, 1.25, &nvy, &dy),
        "jump: no take-off when vy didn't change, doesn't match, k is 1 or the field isn't upward");
  // air_jumps (spec "Equipment moves: air_jumps"): the chain from the native count, rounded, held at 0..aj_max; the
  // counter over the air-jump state's enters (Simon's template: state 12, take-offs 11/15, resets 17/18)
  todo(ma, "MAJ = hod.modifier{stat = 'air_jumps', player = p, add = 1}");
  double ajv = 1;
  CHECK(ev_modifiers(MS_AIR_JUMPS, ph, -1, &ajv) && ajv == 2 && move_air_jumps_n(ajv, 3) == 2 &&
            move_air_jumps_n(2.6, 3) == 3 && move_air_jumps_n(9, 3) == 3 && move_air_jumps_n(-1, 3) == 0 &&
            move_air_jumps_n(0.4, 3) == 0,
        "air_jumps: native 1 + 1 = 2; rounded, held at 0-3");
  {
    const int to[2] = {11, 15}, rs[2] = {17, 18};
    int cnt = 0;
    int w1 = move_air_jumps_step(11, 2, 12, to, rs, &cnt), w2 = move_air_jumps_step(12, 2, 12, to, rs, &cnt),
        w3 = move_air_jumps_step(13, 2, 12, to, rs, &cnt), w4 = move_air_jumps_step(12, 2, 12, to, rs, &cnt);
    CHECK(w1 == -1 && w2 == 0 && w3 == -1 && w4 == -1 && cnt == 2,
          "air_jumps 2: the first air jump frees the byte again, the second leaves the game's 1");
    int w5 = move_air_jumps_step(17, 2, 12, to, rs, &cnt);
    CHECK(w5 == -1 && cnt == 0, "air_jumps: a landing resets the count");
    // a landing that skips states 17/18 (forward landing 21, air-attack landing, hurt landing, leaving water): the
    // ground (mode 0/1) or water gives the count back, as the game clears the byte
    cnt = 0;
    move_air_jumps_step(12, 2, 12, to, rs, &cnt), move_air_jumps_step(12, 2, 12, to, rs, &cnt);
    CHECK(cnt == 2, "air_jumps: both air jumps counted");
    move_air_jumps_ground(3, false, &cnt);
    CHECK(cnt == 2, "air_jumps: falling (mode 3) keeps the count");
    move_air_jumps_ground(2, false, &cnt);
    CHECK(cnt == 2, "air_jumps: rising (mode 2) keeps the count");
    move_air_jumps_ground(0, false, &cnt);
    int g1 = move_air_jumps_step(12, 2, 12, to, rs, &cnt);
    CHECK(cnt == 1 && g1 == 0, "air_jumps: a landing into state 21 (ground mode) gives the air jumps back");
    move_air_jumps_ground(3, true, &cnt);
    CHECK(cnt == 0, "air_jumps: water gives the count back");
    cnt = 0;
    int z1 = move_air_jumps_step(11, 0, 12, to, rs, &cnt), z2 = move_air_jumps_step(15, 0, 12, to, rs, &cnt),
        z3 = move_air_jumps_step(12, 0, 12, to, rs, &cnt);
    CHECK(z1 == 1 && z2 == 1 && z3 == -1, "air_jumps 0: both take-offs set the byte (no air jump), none written after");
    cnt = 0;
    int t1 = move_air_jumps_step(12, 3, 12, to, rs, &cnt), t2 = move_air_jumps_step(12, 3, 12, to, rs, &cnt),
        t3 = move_air_jumps_step(12, 3, 12, to, rs, &cnt);
    CHECK(t1 == 0 && t2 == 0 && t3 == -1, "air_jumps 3: re-entering the air-jump state counts each time");
  }
  // backdash and kick (the same spec section): percent chains; backdash writes body+400 like speed's +388, kick's k
  todo(ma, "MBD = hod.modifier{stat = 'backdash', player = p, scale = 1.5} MK = hod.modifier{stat = 'kick', player = p, add = 50}");
  double bdv = 100, kkv = 100;
  CHECK(ev_modifiers(MS_BACKDASH, ph, -1, &bdv) && bdv == 150 && move_backdash_field(bdv) == 50 &&
            move_backdash_field(-20) == -100 && move_backdash_field(5000) == 900,
        "backdash: 150 % -> +400 = 50, held at 0-1000 %");
  CHECK(ev_modifiers(MS_KICK, ph, -1, &kkv) && kkv == 150 && move_kick_k(kkv) == 1.5 && move_kick_k(0) == 0.1 &&
            move_kick_k(900) == 4,
        "kick: k = percent / 100, held at 0.1-4");
  {   // (the fall cap, FAIL EM7: 675 entered, the game's step leaves 480 -> 675 again; the bounce and k < 1 left alone)
    float o = 0;
    CHECK(move_kick_follow(675.0f, 480.0f, &o) && o == 675.0f, "kick: the cap's 480 back to the kick's 675");
    CHECK(!move_kick_follow(675.0f, 675.0f, &o) && !move_kick_follow(225.0f, 225.0f, &o) &&
              !move_kick_follow(675.0f, -300.0f, &o) && !move_kick_follow(675.0f, 0.0f, &o) &&
              !move_kick_follow(675.0f, 700.0f, &o) && !move_kick_follow(675.0f, NAN, &o) &&
              !move_kick_follow(NAN, 480.0f, &o),
          "kick: kept, slower kicks, the bounce, 0, faster, NaN: nothing written");
  }
  // can_kick and air_backdash: the module's own answer (0/1) and a count from 0
  todo(ma, "MCK = hod.modifier{stat = 'can_kick', player = p, add = 1} MAB = hod.modifier{stat = 'air_backdash', player = p, add = 1}");
  double ckv = 0, ckn = 1, abv = 0;
  CHECK(ev_modifiers(MS_CAN_KICK, ph, -1, &ckv) && ckv == 1 && move_can_kick(ckv) && ev_modifiers(MS_CAN_KICK, ph, -1, &ckn) &&
            ckn == 2 && move_can_kick(ckn) && !move_can_kick(0.4) && move_can_kick(0.5) && !move_can_kick(std::nan("")),
        "can_kick: Charlotte's 0 + 1 lets her kick (a kicker's 1 + 1 too); 0.5 or more");
  todo(ma, "hod.withdraw(MCK) MCK = hod.modifier{stat = 'can_kick', player = p, scale = 0}");
  ckn = 1;
  CHECK(ev_modifiers(MS_CAN_KICK, ph, -1, &ckn) && ckn == 0 && !move_can_kick(ckn), "can_kick: scale 0 stops a kicker");
  CHECK(ev_modifiers(MS_AIR_BACKDASH, ph, -1, &abv) && abv == 1 && move_air_jumps_n(abv, 3) == 1,
        "air_backdash: from 0, add 1 = one per jump");
  {
    float vx = 0, ax = 0;
    bool r0 = move_air_backdash_v(100, 0, 0, &vx, &ax);
    CHECK(r0 && vx == -300 && ax == 900, "air_backdash: facing 0: vx -3 x base, ax 9 x base (the ground backdash's)");
    bool r1 = move_air_backdash_v(100, 50, 1, &vx, &ax);
    CHECK(r1 && vx == 450 && ax == -1350, "air_backdash: facing 1 negated; body+400 50 % gives 1.5 x base");
    CHECK(!move_air_backdash_v(100, 0, 2, &vx, &ax) && !move_air_backdash_v(0, 0, 0, &vx, &ax) &&
              !move_air_backdash_v(100, -200, 0, &vx, &ax),
          "air_backdash: no push for a facing above 1 or a base of 0");
    int used = 0;
    bool s1 = move_air_backdash_step(false, true, 1, &used), s2 = move_air_backdash_step(false, true, 1, &used),
         s3 = move_air_backdash_step(true, false, 1, &used), s4 = move_air_backdash_step(false, true, 1, &used),
         s5 = move_air_backdash_step(false, false, 1, &used);
    CHECK(s1 && !s2 && !s3 && s4 && !s5 && used == 1,
          "air_backdash 1: one per time in the air, given back on the ground; no press, no push");
    used = 0;
    CHECK(!move_air_backdash_step(false, true, 0, &used) && !move_air_backdash_step(true, true, 3, &used),
          "air_backdash: none at 0; a press on the ground is the game's own backdash");
    volatile uint32_t md[4] = {0, 1, 2, 3};   // (FAIL EM13: rising 2 in 11/14, falling 3 in 16; the kick 22 is 3 too)
    CHECK(move_air_backdash_air(md[2], 11) && move_air_backdash_air(md[2], 14) && move_air_backdash_air(md[3], 16) &&
              !move_air_backdash_air(md[3], 22) && !move_air_backdash_air(md[0], 16) && !move_air_backdash_air(md[1], 1),
          "air_backdash: rising and falling count, the dive kick and the ground don't");
  }
  // equipment abilities (2026-12-04, bh_ability.h): ability.<name or id>, the chain from 0, by 8245E2B0's rule
  todo(ma, "AT = hod.modifier{stat = 'ability.thief_ring', player = p, add = 1} "
           "AM = hod.modifier{stat = 'ability.12', player = p, add = 1} "
           "AS = hod.modifier{stat = 'ability.spiked_boots', player = p, add = 50}");
  {
    double gv[kAbilities] = {};
    uint64_t gm = ev_ability_grants(ph, gv);
    CHECK(gm == ((1ull << 14) | (1ull << 12) | (1ull << 3)) && gv[14] == 1 && gv[12] == 1 && gv[3] == 50,
          "ability: Thief Ring, Master Ring (by id) and Spiked Boots granted to p");
    CHECK(ev_ability_grants(0x5000, gv) == 0, "ability: none for another player");
    uint64_t sg = ability_signature(gv, gm);
    CHECK(sg != 0 && ability_signature(gv, 0) == 0, "ability: a signature, 0 when nothing is granted");
    double tv = 0;
    CHECK(ev_modifiers(MS_ABILITY, ph, 14, &tv) && tv == 1 && (tv = 0, !ev_modifiers(MS_ABILITY, ph, 13, &tv)),
          "ability: the source is the id");
  }
  ldo(ma, "e_ab1 = select(2, pcall(hod.modifier, {stat = 'ability.thief_rings', player = p, add = 1})) "
          "e_ab2 = select(2, pcall(hod.modifier, {stat = 'ability.44', player = p, add = 1})) "
          "e_ab3 = select(2, pcall(hod.modifier, {stat = 'ability.0', player = p, add = 1})) "
          "e_ab4 = select(2, pcall(hod.modifier, {stat = 'ability.14', source = 'hit', add = 1}))");
  CHECK(gstr(ma, "e_ab1").find("not an ability") != std::string::npos &&
            gstr(ma, "e_ab2").find("not an ability") != std::string::npos &&
            gstr(ma, "e_ab3").find("not an ability") != std::string::npos &&
            gstr(ma, "e_ab4").find("mp_gain only") != std::string::npos,
        "ability: an unknown name, 44, 0 and a source raise");
  todo(ma, "hod.withdraw(AT) hod.withdraw(AM) hod.withdraw(AS)");
  {
    double gv[kAbilities] = {};
    CHECK(ev_ability_grants(ph, gv) == 0, "ability: withdrawn, nothing granted");
  }
  {   // the rules (8245E2B0 from 8245EA94): offsets, counts, max / min, signs, the day/night stones
    AbilitySlot t = ability_slot(14), b = ability_slot(3), w = ability_slot(1), h = ability_slot(30), m = ability_slot(6);
    CHECK(t.rule == AR_COUNT && t.at == 44 + 56 && b.rule == AR_ADD && b.at == 56 && w.rule == AR_MAX && w.at == 28 &&
              h.rule == AR_MIN && h.at == 32 && h.sign == -1 && m.rule == AR_ADD && m.at == 4 &&
              ability_slot(24).rule == AR_DAYNIGHT && ability_slot(0).rule == AR_NONE && ability_slot(44).rule == AR_NONE &&
              ability_slot(36).at == 40 && ability_slot(2).at == 36 && ability_slot(9).at == 8 && ability_slot(27).sign == -1,
          "ability: slots as 8245E2B0 adds a worn row");
    float o = 0;
    CHECK(ability_apply(t, 1, 1, &o) && o == 2 && ability_apply(t, 2.7, 0, &o) && o == 2 && ability_apply(t, 9, 1, &o) &&
              o == 10 && ability_apply(t, 1, 6, &o) && o == 7 && ability_apply(t, 30000, 6, &o) && o == 30006 &&
              !ability_apply(t, 0.5, 0, &o),
          "ability: a count adds floor(n), any number of them");
    CHECK(ability_apply(b, 50, 50, &o) && o == 100 && ability_apply(b, 500, 0, &o) && o == 500 &&
              ability_apply(b, 1, 127, &o) && o == 128 && ability_apply(b, 1000, 0, &o) && o == 1000 && ability_apply(b, 30000, 127, &o) &&
              o == 30127 && ability_apply(ability_slot(27), -30000, -20, &o) && o == -30020 && !ability_apply(b, -5, 0, &o) &&
              !ability_apply(b, NAN, 0, &o) && !ability_apply(b, 5, NAN, &o),
          "ability: a value adds, whatever its size; the wrong sign and NaN skip");
    CHECK(ability_apply(w, 60, 50, &o) && o == 60 && !ability_apply(w, 20, 50, &o) && ability_apply(h, -30, -20, &o) &&
              o == -30 && !ability_apply(h, 20, 0, &o) && ability_apply(w, 1000, 50, &o) && o == 1000 && ability_apply(h, -1000, -20, &o) &&
              o == -1000,
          "ability: run speed the highest, Heavy Armor's slowdown the lowest (negative only)");
    double dv = 0;
    CHECK(ability_daynight_value(2, &dv) && dv == 2 && ability_daynight_value(1000, &dv) && dv == 1000 && !ability_daynight_value(0, &dv) && !ability_apply(ability_slot(24), 2, 0, &o),
          "ability: a stone's value goes to 8245ECE8");
    CHECK(ability_count_answer(1, 1, 2) == 2 && ability_count_answer(2, 1, 2) == 2 && ability_count_answer(0, 5, 2) == 2 &&
              ability_count_answer(0, 0.5, 2) == 0 && ability_count_answer(1, 2, -1) == 3 && ability_count_answer(1, 1000, -1) == 1001 && ability_count_answer(1, 1e9, -1) == 1000000 && ability_count_answer(0, NAN, -1) == 0,
          "ability: the chest counters keep the game's cap of 2; the heart counters have none");
    CHECK(ability_parse("ability.thief_ring") == 14 && ability_parse("ability.43") == 43 && ability_parse("ability.44") == -1 &&
              ability_parse("ability.0") == -1 && ability_parse("ability.007") == -1 && ability_parse("str") == 0 &&
              ability_parse("ability.") == -1,
          "ability: names and ids");
  }
  ldo(ma, "e_ck = select(2, pcall(hod.modifier, {stat = 'can_kicks'}))");
  CHECK(gstr(ma, "e_ck").find("unknown stat") != std::string::npos, "an unknown stat name still raises");
  ldo(ma, "e_aj = select(2, pcall(hod.modifier, {stat = 'air_jumps', source = 'hit'}))");
  CHECK(gstr(ma, "e_aj").find("mp_gain only") != std::string::npos, "air_jumps: no source");
  todo(ma, "MA = hod.modifier{stat = 'attack_speed', player = p, scale = 3}");
  double av = 100;
  CHECK(ev_modifiers(MS_ATTACK_SPEED, ph, -1, &av) && av == 300 && move_attack_k(av) == 2 && move_attack_k(10) == 0.5 &&
            move_attack_k(150) == 1.5,
        "attack_speed: the chain in percent, k clamped 0.5-2 (v0.26)");
  // at_least / at_most (DSS gaps 2): after the modifier's own scale and add, in chain order
  todo(ma, "ML = hod.modifier{stat = 'speed', player = p, at_least = 200}");
  sv = 100;
  CHECK(ev_modifiers(MS_SPEED, ph, -1, &sv) && sv == 200, "speed at_least 200: 100 x 1.5 = 150 -> 200 (Pluto + Griffin)");
  sv = 200;
  CHECK(ev_modifiers(MS_SPEED, ph, -1, &sv) && sv == 300, "speed at_least 200: 300 stays");
  ldo(ma, "SL = hod.set_modifier(ML, {at_least = false, at_most = 50})");
  sv = 100;
  CHECK(gtrue(ma, "SL") && ev_modifiers(MS_SPEED, ph, -1, &sv) && sv == 50, "set_modifier: at_least cleared, at_most 50");
  sv = 20;
  CHECK(ev_modifiers(MS_SPEED, ph, -1, &sv) && sv == 30, "speed at_most 50: 30 stays");
  ldo(ma, "e_lim = select(2, pcall(hod.modifier, {stat = 'speed', at_least = 5, at_most = 1})) "
          "e_lim2 = select(2, pcall(hod.modifier, {stat = 'speed', at_most = 'x'})) "
          "e_lim3 = select(2, pcall(hod.modifier, {stat = 'speed', at_least = false})) "
          "WL = hod.withdraw(ML)");
  CHECK(gstr(ma, "e_lim").find("above at_most") != std::string::npos &&
            gstr(ma, "e_lim2").find("at_most must be a number") != std::string::npos &&
            gstr(ma, "e_lim3").find("at_least must be a number") != std::string::npos && gtrue(ma, "WL"),
        "at_least / at_most: refusals (above, not a number, false only in set_modifier)");
  // round (v0.47): after the modifier's value x scale + add, before its at_least / at_most
  todo(ma, "MRD = hod.modifier{stat = 'lck', player = p, add = 0.4, round = 'floor'}");
  {
    double lv = 3;
    CHECK(ev_modifiers(MS_LCK, ph, -1, &lv) && lv == 3, "round floor: 3.4 -> 3");
    lv = -3.8;
    CHECK(ev_modifiers(MS_LCK, ph, -1, &lv) && lv == -4, "round floor: -3.4 -> -4");
    ldo(ma, "SR1 = hod.set_modifier(MRD, {round = 'ceil'})");
    lv = 3;
    CHECK(gtrue(ma, "SR1") && ev_modifiers(MS_LCK, ph, -1, &lv) && lv == 4, "round ceil (set_modifier): 3.4 -> 4");
    ldo(ma, "SR2 = hod.set_modifier(MRD, {round = 'nearest'})");
    lv = 3, ev_modifiers(MS_LCK, ph, -1, &lv);
    double lv2 = -3.8, lv3 = 2.1;
    ev_modifiers(MS_LCK, ph, -1, &lv2), ev_modifiers(MS_LCK, ph, -1, &lv3);
    CHECK(gtrue(ma, "SR2") && lv == 3 && lv2 == -3 && lv3 == 3, "round nearest: 3.4 -> 3, -3.4 -> -3, 2.5 -> 3 (half away)");
    lv = -2.9;
    ev_modifiers(MS_LCK, ph, -1, &lv);
    CHECK(lv == -3, "round nearest: -2.5 -> -3 (half away from zero)");
    ldo(ma, "SR3 = hod.set_modifier(MRD, {add = 0.6, round = 'ceil', at_most = 3.5})");
    lv = 3;
    CHECK(gtrue(ma, "SR3") && ev_modifiers(MS_LCK, ph, -1, &lv) && lv == 3.5, "round before at_most: 3.6 -> 4 -> 3.5");
    ldo(ma, "SR4 = hod.set_modifier(MRD, {round = 'none', at_most = false})");
    lv = 3;
    CHECK(gtrue(ma, "SR4") && ev_modifiers(MS_LCK, ph, -1, &lv) && std::fabs(lv - 3.6) < 1e-12, "round none: 3.6 stays");
    ldo(ma, "WRD = hod.withdraw(MRD) "
            "e_rd1 = select(2, pcall(hod.modifier, {stat = 'lck', round = 'up'})) "
            "e_rd2 = select(2, pcall(hod.set_modifier, MRD, {round = 1})) "
            "e_part = select(2, pcall(hod.modifier, {stat = 'lck', part = 2}))");
    CHECK(gtrue(ma, "WRD") && gstr(ma, "e_rd1").find("round must be") != std::string::npos &&
              gstr(ma, "e_rd2").find("round must be") != std::string::npos &&
              gstr(ma, "e_part").find("'part' was removed (v0.3 A)") != std::string::npos,
          "round: a bad mode raises; part says it was removed");
  }
  ldo(ma, "e_spd = select(2, pcall(hod.modifier, {stat = 'speed', source = 'hit'}))");
  CHECK(gstr(ma, "e_spd").find("source is for mp_gain only") != std::string::npos, "speed: no source");

  // mp_regen (K7 C4 prep): the chain from the field's base, and the record rules (bh_move.h regen_commit)
  todo(ma, "MR = hod.modifier{stat = 'mp_regen', player = p, add = 1}");
  double rv = 1;
  CHECK(ev_modifiers(MS_MP_REGEN, ph, -1, &rv) && rv == 2, "mp_regen: Simon's 1.0 + 1 = Dana's 2.0");
  ldo(ma, "e_rg = select(2, pcall(hod.modifier, {stat = 'mp_gain', source = 'regen'})) "
          "e_rs = select(2, pcall(hod.modifier, {stat = 'mp_regen', source = 'hit'})) "
          "c_src = hod.mp_sources.curse r_src = hod.mp_sources.regen");
  CHECK(gstr(ma, "e_rg").find("\"regen\" is gone") != std::string::npos &&
            gstr(ma, "e_rs").find("source is for mp_gain only") != std::string::npos && gint(ma, "c_src") == 2 &&
            !gtrue(ma, "r_src"),
        "mp_regen: source 'regen' refused with the reason, curse is code 2, no source on mp_regen");
  ldo(ma, "hod.withdraw(MR)");
  {
    RegenTable t = {};
    auto live_all = [](uint32_t o, uint32_t) { return o != 0; };
    float out = -1;
    float base = regen_base(regen_find(t, 0x500), 1.0f);
    CHECK(base == 1.0f && regen_commit(t, 0x500, 0x1000, 1.0f, base, true, 2.0, live_all, &out) && out == 2.0f && t.n == 1,
          "regen: a modifier applies -> 2.0 written, one record");
    base = regen_base(regen_find(t, 0x500), 2.0f);
    out = -1;
    CHECK(base == 1.0f && !regen_commit(t, 0x500, 0x1000, 2.0f, base, true, 2.0, live_all, &out) && out == -1,
          "regen: the field still ours -> base 1.0 kept, nothing new to write (never compounds)");
    base = regen_base(regen_find(t, 0x500), 1.5f);   // (the game wrote 1.5: a new init or equipment)
    CHECK(base == 1.5f && regen_commit(t, 0x500, 0x1000, 1.5f, base, true, base + 1, live_all, &out) && out == 2.5f,
          "regen: a value the game wrote is the new base");
    base = regen_base(regen_find(t, 0x500), 2.5f);
    CHECK(regen_commit(t, 0x500, 0x1000, 2.5f, base, false, base, live_all, &out) && out == 1.5f && t.n == 0 &&
              !regen_find(t, 0x500),
          "regen: none applies -> the base back, the record freed");
    regen_commit(t, 0x500, 0x1000, 1.0f, 1.0f, true, 2.0, live_all, &out);
    out = -1;
    CHECK(!regen_commit(t, 0x500, 0x1000, 1.25f, 1.25f, false, 1.25, live_all, &out) && out == -1 && t.n == 0,
          "regen: the game's own value in the field is never overwritten by the restore");
    CHECK(regen_commit(t, 0x600, 0x1100, 1.0f, 1.0f, true, -5, live_all, &out) && out == 0 &&
              regen_commit(t, 0x600, 0x1100, 0.0f, 1.0f, true, 1e9, live_all, &out) && out == (float)kRegenMax,
          "regen: the result held at 0-10000");
    // a new stage: its player comes at the same address, with the old held value as its own by chance
    regen_stage(t, 1);
    regen_commit(t, 0x500, 0x1000, 1.0f, 1.0f, true, 2.0, live_all, &out);
    regen_stage(t, 1);
    CHECK(t.n == 1 && regen_base(regen_find(t, 0x500), 2.0f) == 1.0f, "regen: the record stays within its stage");
    regen_stage(t, 2);
    out = -1;
    CHECK(t.n == 0 && regen_base(regen_find(t, 0x500), 2.0f) == 2.0f &&
              !regen_commit(t, 0x500, 0x1000, 2.0f, 2.0f, false, 2.0, live_all, &out) && out == -1,
          "regen: another stage's record is dropped, nothing goes back");
    RegenTable f = {};
    for (uint32_t i = 0; i < (uint32_t)kRegenHolds; i++) regen_commit(f, 0x1000 + i * 16, 0x9000 + i, 1, 1, true, 2, live_all, &out);
    out = -1;
    CHECK(f.n == kRegenHolds && !regen_commit(f, 0x8000, 0x9999, 1, 1, true, 2, live_all, &out) && out == -1,
          "regen: a full table of live players -> the new player is left alone");
    auto gone_first = [](uint32_t o, uint32_t) { return o != 0x9000; };
    CHECK(regen_commit(f, 0x8000, 0x9999, 1, 1, true, 2, gone_first, &out) && out == 2 && f.n == kRegenHolds &&
              !regen_find(f, 0x1000) && regen_find(f, 0x8000),
          "regen: a gone player's record is reused");
  }

  // gravity (v0.34): the modifier stat (Lua), its k, and the held value with the regen table (clamp 145-1740)
  todo(ma, "MG = hod.modifier{stat = 'gravity', player = p, scale = 0.5} "
           "e_gs = select(2, pcall(hod.modifier, {stat = 'gravity', source = 'hit'})) "
           "e_gw = select(2, pcall(hod.modifier, {stat = 'gravity', weapon = 1})) "
           "e_gp = select(2, pcall(hod.modifier, {stat = 'gravity', part = 1}))");
  {
    double gv = 100;
    CHECK(ev_modifiers(MS_GRAVITY, ph, -1, &gv) && gv == 50, "gravity: hod.modifier{stat = 'gravity'} accepted, 100 -> 50");
    CHECK(gstr(ma, "e_gs").find("source is for mp_gain only") != std::string::npos &&
              gstr(ma, "e_gw").find("weapon is for atk only") != std::string::npos && !gstr(ma, "e_gp").empty(),
          "gravity: source, weapon and part refused");
    CHECK(move_gravity_k(100) == 1 && move_gravity_k(50) == 0.5 && move_gravity_k(0) == 0.25 && move_gravity_k(1000) == 3 &&
              move_gravity_k(NAN) == 1 && move_gravity_k(-20) == 0.25,
          "gravity: k = percent / 100 within 0.25-3, NaN -> 1");
    CHECK(grav_value(580, 0.5) == 290 && grav_value(580, 3) == 1740 && grav_value(580, 0.25) == 145 &&
              grav_value(100, 1) == 145 && grav_value(2000, 1) == 1740,
          "gravity: held value base x k within 145-1740");
    RegenTable t = {};
    auto live_all = [](uint32_t o, uint32_t) { return o != 0; };
    float out = -1, cur = 580;
    float base = regen_base(regen_find(t, 0x700), cur);
    CHECK(regen_commit(t, 0x700, 0x1000, cur, base, true, base * move_gravity_k(50), live_all, &out, grav_clamp) &&
              out == 290 && t.n == 1,
          "gravity hold: 0.5 of 580 -> 290 written");
    cur = 290;
    base = regen_base(regen_find(t, 0x700), cur);
    out = -1;
    CHECK(base == 580 && !regen_commit(t, 0x700, 0x1000, cur, base, true, base * move_gravity_k(50), live_all, &out, grav_clamp) &&
              out == -1,
          "gravity hold: the field still ours -> base 580, nothing new (never compounds)");
    cur = 1160;   // (a host's move.gravity_scale write of 2x while held)
    base = regen_base(regen_find(t, 0x700), cur);
    CHECK(base == 1160 && regen_commit(t, 0x700, 0x1000, cur, base, true, base * move_gravity_k(50), live_all, &out, grav_clamp) &&
              out == 580,
          "gravity hold: a host write while held is the new base (1160 -> 580)");
    cur = 580;
    base = regen_base(regen_find(t, 0x700), cur);   // (580 is ours again: base stays 1160)
    CHECK(base == 1160 && regen_commit(t, 0x700, 0x1000, cur, base, false, 100, live_all, &out, grav_clamp) && out == 1160 &&
              t.n == 0,
          "gravity hold: removed -> 1160 back, the record freed");
    cur = 580;   // (the game's entry-10 init writes 580 while held at 290)
    regen_commit(t, 0x700, 0x1000, cur, 580, true, 290, live_all, &out, grav_clamp);
    cur = 313.6f;
    base = regen_base(regen_find(t, 0x700), cur);
    out = -1;
    CHECK(base == 313.6f && regen_commit(t, 0x700, 0x1000, cur, base, true, base * 0.5, live_all, &out, grav_clamp) &&
              out == grav_clamp(313.6f * 0.5),
          "gravity hold: a value the game wrote becomes the new base, no compounding");
    CHECK(regen_commit(t, 0x701, 0x1001, 580, 580, true, 580 * 9.0, live_all, &out, grav_clamp) && out == 1740,
          "gravity hold: clamped to 1740");
    // the body+348 rule (features.h behaviour_gravity): written only when it holds exactly the old field's bits
    float old = 580, b348 = 580, nv = 290;
    if (move_bits(b348) == move_bits(old)) b348 = nv;
    float g0 = 0;
    if (move_bits(g0) == move_bits(old)) g0 = nv;
    CHECK(b348 == 290 && g0 == 0, "gravity: body+348 follows when it held the old value, a 0 is left alone");
  }
  ldo(ma, "hod.withdraw(MG)");

  // subweapon_cost (v0.35): the modifier stat, its `item` key and the event's rounding
  todo(ma, "MS1 = hod.modifier{stat = 'subweapon_cost', player = p, scale = 0.5} "
           "MS2 = hod.modifier{stat = 'subweapon_cost', player = p, item = 1552, add = -10, order = 5} "
           "e_si = select(2, pcall(hod.modifier, {stat = 'atk', item = 1552})) "
           "e_sb = select(2, pcall(hod.modifier, {stat = 'subweapon_cost', item = 1552, weapon = 3})) "
           "e_s0 = select(2, pcall(hod.modifier, {stat = 'subweapon_cost', item = 0})) "
           "e_ss = select(2, pcall(hod.modifier, {stat = 'subweapon_cost', source = 'hit'}))");
  {
    uint32_t c = 3;
    CHECK(ev_subweapon_cost(0x1000, 0, 1551, &c) && c == 2, "subweapon_cost: scale 0.5 on 3 -> 1.5 -> 2 (half rounds up)");
    c = 40;
    CHECK(ev_subweapon_cost(0x1000, 0, 1551, &c) && c == 20, "subweapon_cost: an item-filtered modifier misses other items (40 -> 20)");
    c = 40;
    CHECK(ev_subweapon_cost(0x1000, 0, 1552, &c) && c == 10, "subweapon_cost: the item filter hits: 40 x 0.5 = 20, then the item modifier (order 5) adds -10 -> 10");
    CHECK(gstr(ma, "e_si").find("item is for subweapon_cost only") != std::string::npos &&
              gstr(ma, "e_sb").find("weapon is for atk only") != std::string::npos && !gstr(ma, "e_s0").empty() &&
              gstr(ma, "e_ss").find("source is for mp_gain only") != std::string::npos,
          "subweapon_cost: item on another stat, with weapon, or 0 is refused; source is refused");
    ldo(ma, "hod.set_modifier(MS2, {add = -1000})");
    c = 40;
    CHECK(ev_subweapon_cost(0x1000, 0, 1552, &c) && c == 0, "subweapon_cost: below 0 the cost is 0 (free)");
    ldo(ma, "hod.set_modifier(MS2, {add = 0, scale = 4000})");
    c = 40;
    CHECK(ev_subweapon_cost(0x1000, 0, 1552, &c) && c == 65535, "subweapon_cost: above 65535 the cost is 65535");
    ldo(ma, "hod.withdraw(MS1) hod.withdraw(MS2)");
    c = 40;
    CHECK(!ev_subweapon_cost(0x1000, 0, 1552, &c) && c == 40, "subweapon_cost: no modifier, no handler: unchanged");
  }

  // body overrides (Lua first in load order wins over the WASM one)
  todo(ma, "B1 = hod.body_override(p, {frame_map = {[3] = 9}, palette = 2})");
  int32_t fr = 3, pal = 0;
  bool hide = false;
  CHECK(ev_draw_body(0x1000, &fr, &pal, &hide) && fr == 9 && pal == 2 && !hide && gint(ma, "bodies") == 0,
        "body: frame map and palette, the handler not run");
  drain_p0();
  CHECK(gint(ma, "bodies") == 1 && gint(ma, "last_f") == 3, "body: draw_body notified with the game's frame");
  todo(ma, "hod.body_override(p)");
  fr = 4, pal = 0;
  CHECK(ev_draw_body(0x1000, &fr, &pal, &hide) && fr == 11 && pal == 5, "body: cleared, the WASM mod's override shows");
  // palette_of (DSS step 6): only on a frame frame_map names, row 0 there unless palette is set
  const uint32_t wpf0 = draw_name_hash("p_wpf0", 6);
  todo(ma, "B2 = hod.body_override(p, {frame_map = {[3] = 9}, palette_of = 'p_wpf0'})");
  uint32_t po = 7;
  fr = 3, pal = 4;
  CHECK(ev_draw_body(0x1000, &fr, &pal, &hide, &po) && fr == 9 && pal == 0 && po == wpf0 && gtrue(ma, "B2"),
        "body palette_of: a mapped frame gets it, row 0");
  fr = 6, pal = 4, po = 7;
  CHECK(ev_draw_body(0x1000, &fr, &pal, &hide, &po) && fr == 6 && pal == 4 && po == 0,
        "body palette_of: another frame keeps the game's palette");
  todo(ma, "B3 = hod.body_override(p, {frame_map = {[3] = 9}, palette = 2, palette_of = 'p_wpf0'})");
  fr = 3, pal = 4, po = 7;
  CHECK(ev_draw_body(0x1000, &fr, &pal, &hide, &po) && fr == 9 && pal == 2 && po == wpf0, "body palette_of: with a palette row");
  fr = 6, pal = 4, po = 7;
  CHECK(ev_draw_body(0x1000, &fr, &pal, &hide, &po) && fr == 6 && pal == 2 && po == 0,
        "body palette_of: the row still on other frames, no palette_of");
  {   // (the proxy's frame draw with those: features.h behaviour_frame_draw through body_pal_pick)
    BodyPalPick k = body_pal_pick(9, 2, 4, true);
    CHECK(k.use_copy && k.frame == 9 && k.row == 2, "body palette_of loaded: the mapped frame with its palette, the row");
    k = body_pal_pick(9, 2, 4, false);
    CHECK(!k.use_copy && k.frame == 9 && k.row == 4,
          "body palette_of not loaded yet: the mapped frame still drawn, the body's own palette and the game's row");
    k = body_pal_pick(9, 300, 4, true);
    CHECK(k.use_copy && k.frame == 9 && k.row == 0, "body palette_of loaded, a row past 255: row 0");
    DrawPalPick dk = draw_pal_pick(7, true);   // (the mods' sprites pass: features.h behaviour_art_one)
    CHECK(dk.use_copy && dk.row == 7, "draw palette_of loaded: that palette, the draw's row");
    dk = draw_pal_pick(7, false);
    CHECK(!dk.use_copy && dk.row == -1, "draw palette_of not loaded yet: still drawn, the sprite's own palette, row 0");
    dk = draw_pal_pick(-1, true);
    CHECK(dk.use_copy && dk.row == -1, "draw palette_of loaded, no row: row 0");
    dk = draw_pal_pick(300, false);
    CHECK(!dk.use_copy && dk.row == -1, "draw palette_of not loaded, a row past 255: row 0");
  }
  todo(ma, "B4 = hod.body_override(p, {palette = 3, palette_of = 'p_wpf0'})");
  fr = 3, pal = 4, po = 7;
  CHECK(ev_draw_body(0x1000, &fr, &pal, &hide, &po) && fr == 3 && pal == 3 && po == 0,
        "body palette_of: no frame_map, no palette_of");
  todo(ma, "EB1 = select(2, pcall(hod.body_override, p, {frame_map = {[3] = 9}, palette_of = 'p wpf0'})) "
           "EB2 = select(2, pcall(hod.body_override, p, {palette_of = 5}))");
  CHECK(gstr(ma, "EB1").find("palette_of is a resource name") != std::string::npos &&
            gstr(ma, "EB2").find("palette_of is a resource name") != std::string::npos,
        "body palette_of: a bad name raises");
  // tint (equipment effects 2026-12-03): one colour, or a loop the engine blends; 823D2648's r8 multiplied
  {
    BodyOverride t{};
    uint32_t c[3] = {};
    CHECK(body_tint_at(t, c, 12345) == 0xFFFFFF, "tint: none is white");
    t.ntint = 1, c[0] = 0x80FF00;
    CHECK(body_tint_at(t, c, 0) == 0x80FF00 && body_tint_at(t, c, 99999) == 0x80FF00, "tint: one colour at any time");
    t.ntint = 2, c[0] = 0xFF0000, c[1] = 0x0000FF, t.tint_ms = 1000;
    CHECK(body_tint_at(t, c, 0) == 0xFF0000 && body_tint_at(t, c, 500) == 0x0000FF && body_tint_at(t, c, 1000) == 0xFF0000,
          "tint: two colours, each at its own share of the loop, then back");
    CHECK(body_tint_at(t, c, 250) == 0x7F007F && body_tint_at(t, c, 750) == 0x7F007F, "tint: blended halfway each way");
    t.ntint = 3, c[2] = 0x00FF00, t.tint_ms = 3000;
    CHECK(body_tint_at(t, c, 1000) == 0x0000FF && body_tint_at(t, c, 2000) == 0x00FF00 && body_tint_at(t, c, 3500) == 0x7F007F,
          "tint: three colours in order, the last back to the first, the loop repeats");
    CHECK(body_tint_apply(0xFFFFFFFF, 0xFF0000) == 0xFF0000FF && body_tint_apply(0x80808040, 0x80FF00) == 0x40800040 &&
              body_tint_apply(0x12345678, 0xFFFFFF) == 0x12345678 && body_tint_apply(0xFFFFFF00, 0) == 0x00000000,
          "tint: r8 times the tint per channel (rounded), the game's alpha kept, white changes nothing");
  }
  todo(ma, "T1 = hod.body_override(p, {tint = 0x00FF00})");
  uint32_t tn = 7;
  fr = 6, pal = 4, po = 7;
  CHECK(ev_draw_body(0x1000, &fr, &pal, &hide, &po, &tn) && fr == 6 && pal == 4 && po == 0 && tn == 0x00FF00 &&
            !hide && gtrue(ma, "T1"),
        "tint: one colour, the frame and palette the game's");
  tn = 7;
  CHECK(ev_draw_body(0x1000, &fr, &pal, &hide) && fr == 6, "tint: a draw that doesn't ask for it");
  todo(ma, "T2 = hod.body_override(p, {frame_map = {[3] = 9}, tint = {0xFF0000, 0x0000FF, period = 2}})");
  fr = 3, pal = 4, tn = 7;
  CHECK(ev_draw_body(0x1000, &fr, &pal, &hide, nullptr, &tn) && fr == 9 && gtrue(ma, "T2") && tn != 7 &&
            (tn & 0x00FF00) == 0,
        "tint: a loop with a frame map, a red-blue blend now");
  {   // (the record: the colours and the loop's length)
    const BodyOverride* got = nullptr;
    const uint32_t* c = nullptr;
    rules_read(ma->mod.rules.t_body, [&](const BodySnap* s) {
      for (int k = 0; k < s->n; k++)
        if (s->r[k].ntint) got = &s->r[k], c = s->w + s->r[k].words + 2 * s->r[k].nmap;   // (the mod has one override: player 0's)
      if (got) {
        CHECK(got->ntint == 2 && c[0] == 0xFF0000 && c[1] == 0x0000FF && got->tint_ms == 2000,
              "tint: the record holds the colours and 2000 ms");
      }
    });
    CHECK(got != nullptr, "tint: the record is there");
  }
  todo(ma, "T3 = hod.body_override(p, {tint = {0x123456}})");
  fr = 6, tn = 7;
  CHECK(ev_draw_body(0x1000, &fr, &pal, &hide, nullptr, &tn) && tn == 0x123456, "tint: a table of one colour");
  todo(ma, "ET1 = select(2, pcall(hod.body_override, p, {tint = 0x1000000})) "
           "ET2 = select(2, pcall(hod.body_override, p, {tint = {}})) "
           "ET3 = select(2, pcall(hod.body_override, p, {tint = {1, 2, 3, 4, 5, 6, 7, 8, 9}})) "
           "ET4 = select(2, pcall(hod.body_override, p, {tint = {1, 2, period = 0}})) "
           "ET5 = select(2, pcall(hod.body_override, p, {tint = {1, 2, speed = 1}})) "
           "ET6 = select(2, pcall(hod.body_override, p, {tint = 'red'})) "
           "ET7 = select(2, pcall(hod.body_override, p, {tint = {1, 2.5}})) "
           "ET8 = select(2, pcall(hod.body_override, p, {tint = {1, nil, 3}}))");
  CHECK(gstr(ma, "ET1").find("tint is a colour") != std::string::npos &&
            gstr(ma, "ET2").find("tint is {colour") != std::string::npos &&
            gstr(ma, "ET3").find("tint is {colour") != std::string::npos &&
            gstr(ma, "ET4").find("period must be a number") != std::string::npos &&
            gstr(ma, "ET5").find("tint is {colour") != std::string::npos &&
            gstr(ma, "ET6").find("tint is a colour") != std::string::npos &&
            gstr(ma, "ET7").find("tint is {colour") != std::string::npos &&
            gstr(ma, "ET8").find("tint is {colour") != std::string::npos,
        "tint: a bad colour, count, period or key raises");
  fr = 6, tn = 7;
  CHECK(ev_draw_body(0x1000, &fr, &pal, &hide, nullptr, &tn) && tn == 0x123456, "tint: a raised call changed nothing");
  todo(ma, "hod.body_override(p)");

  // WASM rules (made in its before_update for player 0)
  CHECK(wi(mw, "rule") != 0 && wi(mw, "mod") != 0 && wi(mw, "atk") != 0 && wi(mw, "body") == 1,
        "wasm: rules made for a player");
  fr = 4, pal = 1, po = 7;
  CHECK(wi(mw, "body_pal") == 1 && ev_draw_body(0x1000, &fr, &pal, &hide, &po) && fr == 11 && pal == 0 && po == wpf0,
        "wasm: body_override_palette, palette_of on the mapped frame");
  fr = 4, pal = 1, po = 7;
  CHECK(wi(mw, "body_nopal") == 1 && ev_draw_body(0x1000, &fr, &pal, &hide, &po) && fr == 11 && pal == 5 && po == 0,
        "wasm: body_override_palette, len 0 = no palette_of");
  {
    uint32_t tn = 7;
    fr = 4, pal = 1, po = 7;
    CHECK(wi(mw, "body_tint") == 1 && ev_draw_body(0x1000, &fr, &pal, &hide, &po, &tn) && fr == 11 && pal == 5 &&
              po == 0 && tn != 7 && (tn & 0x0000FF) == 0,
          "wasm: body_override_tint, a red-green loop");
    fr = 4, tn = 7;
    CHECK(wi(mw, "body_notint") == 1 && ev_draw_body(0x1000, &fr, &pal, &hide, &po, &tn) && fr == 11 && tn == 0xFFFFFF,
          "wasm: body_override_tint, 0 colours = no tint");
  }
  amt = 100, bits = 0x400, cancel = false;
  ev_hurt(0x1000, K_PLAYER, 0, K_NONE, &amt, &bits, &cancel);
  CHECK(amt == 25 && wi(mw, "uses") == 1, "wasm: damage rule and its count");
  mpv = 1;
  ev_mp_gain(0x1000, 0, MPS_ITEM, &mpv);
  CHECK(mpv == 101, "wasm: modifier");
  CHECK(wi(mw, "set_mod") == 1, "wasm: set_modifier");
  mpv = 1;
  ev_mp_gain(0x1000, 0, MPS_ITEM, &mpv);
  CHECK(mpv == 51, "wasm: set_modifier applied");
  mpv = 1;
  CHECK(wi(mw, "lim_mod") == 1 && ev_mp_gain(0x1000, 0, MPS_ITEM, &mpv) && mpv == 70, "wasm: modifier_limits at_least 70");
  mpv = 1;
  CHECK(wi(mw, "unlim_mod") == 1 && ev_mp_gain(0x1000, 0, MPS_ITEM, &mpv) && mpv == 51, "wasm: modifier_limits NaN clears");
  add = 0;
  ev_attack(0x1000, 0x7200, &add);
  CHECK(add & 0x1000, "wasm: attack rule");
  {
    double gv[kAbilities] = {};
    CHECK(wi(mw, "ability") != 0 && (ev_ability_grants(ph, gv) >> 14 & 1) && gv[14] == 1, "wasm: modifier stat 16 = an ability (Thief Ring)");
    double gr = 100;
    CHECK(wi(mw, "grav") != 0 && ev_modifiers(MS_GRAVITY, ph, -1, &gr) && gr == 50,
          "wasm: modifier stat 17 = gravity (accepted, 50 from 100)");
  }
  {   // (v0.47: attack_rule_ex's scale, modifier_round, claim_skill_character; the traps below, a trap stops the module)
    double k = 0;
    add = 0;
    CHECK(wi(mw, "atk_ex") != 0 && ev_attack(0x1000, 0x7E00, &add, &k) && k == 2.5 && (add & 0x1000),
          "wasm: attack_rule_ex scale 2.5 (no elements)");
    double gr = 100;
    CHECK(wi(mw, "grav_round") == 1 && ev_modifiers(MS_DEF, ph, -1, &gr) && gr == 50, "wasm: modifier_round");
    gr = 101;
    CHECK(ev_modifiers(MS_DEF, ph, -1, &gr) && gr == 51, "wasm: modifier_round ceil (50.5 -> 51)");
    CHECK(wi(mw, "claim_char_none") == 1, "wasm: claim_skill_character len 0 clears");
    double hv = 40;
    bool hc = false;
    CHECK(wi(mw, "heal_rule") != 0 && ev_heal_rules(0x1000, &hv, &hc) && hv == 10, "wasm: damage_rule_ex heals only, scale 0.25");
    bool rabs = false;
    amt = 100, bits = 0x200, cancel = false;   // (ice: the absorb rule's element)
    CHECK(wi(mw, "absorb_rule") != 0 && ev_hurt(0x1000, K_PLAYER, 0, K_NONE, &amt, &bits, &cancel, nullptr, 0, &rabs) &&
              rabs && !cancel && amt == 100,
          "wasm: damage_rule_ex absorb (ice)");
  }
  CHECK(wi(mw, "drop_rule") == 1 && wi(mw, "drop_rule") == 0 && wi(mw, "bad_player") == 0,
        "wasm: withdraw once; a stale player gives 0");
  CHECK(wi(mw, "grav_src") == INT32_MIN, "wasm: gravity with a source is refused (trap)");
  CHECK(wi(mw, "sc") != 0 && wi(mw, "sc_src") == INT32_MIN && wi(mw, "grav_18") == INT32_MIN,
        "wasm: modifier stat 18 = subweapon_cost (accepted; source 0 traps); stat 19 is refused (trap)");
  mw->mod.off.store(false);   // (the traps above failed it closed)
  {   // (source = the item id for subweapon_cost, as Lua's item)
    uint32_t c51 = 40, c52 = 40, c52b = 40;
    CHECK(wi(mw, "sc_item") != 0, "wasm: subweapon_cost modifier with an item (source 1552)");
    ev_subweapon_cost(0x1000, 0, 1551, &c51);
    ev_subweapon_cost(0x1000, 0, 1552, &c52);
    CHECK(c51 == 40 && c52 == 30, "wasm: subweapon_cost item 1552 only: 40 - 10 = 30, item 1551 unchanged");
    CHECK(wi(mw, "sc_item_drop") == 1, "wasm: the item modifier withdrawn");
    ev_subweapon_cost(0x1000, 0, 1552, &c52b);
    CHECK(c52b == 40, "wasm: withdrawn: item 1552 back to 40");
    CHECK(wi(mw, "sc_item_bad") == INT32_MIN, "wasm: subweapon_cost with source 65536 traps");
    mw->mod.off.store(false);
  }
  {   // (parity 2b: WASM atk with source = a weapon index, as Lua's weapon)
    double w12 = 100, w13 = 100, wany = 100;
    CHECK(wi(mw, "atk_weapon") != 0, "wasm: atk modifier with a weapon index (source 12)");
    ev_modifiers(MS_ATK, ph, -1, &w12, 12);
    ev_modifiers(MS_ATK, ph, -1, &w13, 13);
    ev_modifiers(MS_ATK, ph, -1, &wany);
    CHECK(w12 == w13 + 10 && w13 == wany, "wasm: atk + 10 for weapon 12 only (not 13, not a weaponless read)");
    CHECK(wi(mw, "atk_weapon_drop") == 1, "wasm: the weapon modifier withdrawn");
    CHECK(wi(mw, "atk_any") == 1, "wasm: atk with source -1 still accepted (any weapon)");
    CHECK(wi(mw, "atk_weapon_bad") == INT32_MIN, "wasm: atk with source 65536 traps");
    mw->mod.off.store(false);
  }

  // stage end: stage rules and claims go, the load claim comes back
  ev_stage_end();
  CHECK(ma->mod.rules.damage.n == 0 && ma->mod.rules.attack.n == 0 && ma->mod.rules.mods.n == 0 &&
            ma->mod.rules.body.n == 0 && mw->mod.rules.body.n == 0,
        "stage: stage rules and body overrides dropped");
  bool c5 = false, c40 = false;
  for (int i = 0; i < ma->mod.rules.claims.n; i++) {
    const Claim& c = ma->mod.rules.claims.r[i];
    if (c.index == 5) c5 = c.result == CR_HANDLED && !c.changed;
    if (c.index == 40) c40 = true;
  }
  CHECK(c5 && !c40, "stage: the load claim restored, the stage claim gone");
  CHECK(g_rules_live[RT_DAMAGE].load() == 0 && g_rules_live[RT_BODY].load() == 0, "stage: live counts back to 0");

  // withdraw a game-row claim; off mods: an added row keeps its default, the rest go
  ev_stage_start();
  ev_frame_mark();
  ev_player_update(1.0 / 60, 0x1000, 0);
  ldo(ma, "WC = hod.withdraw(c2)");
  CHECK(gtrue(ma, "WC") && ev_cast(0x1000, 0, 6, 9, 1) == CAST_REFUSE, "withdraw: the game row's claim gone (the chain)");
  ma->mod.off.store(true);
  CHECK(ev_cast(0x1000, 0, 6, 5, 1) == CAST_NATIVE, "off: a game-row claim stops at once");
  mb->mod.off.store(true);
  CHECK(ev_cast(0x1000, 0, 6, 7, 1) == CAST_REFUSE && ev_cast(0x1000, 0, 6, 8, 1) == CAST_NATIVE,
        "off: added rows answer their default");
  ev_stage_end();
  reset();
  CHECK(g_rules_live[RT_CLAIM].load() == 0, "reset: no claims left");
}

// v0.23 B: a mod with `character` lines has its claims reach only players whose character id is one of its seats
static int g_char_id = -1;
static bool fake_field(uint8_t*, uint32_t, int f, double* out) {
  if (f != PF_CHARACTER || g_char_id < 0) return false;
  return *out = g_char_id, true;
}
static void test_scope() {
  std::string h = mod_dir("rh"), x = mod_dir("rx");
  write_text(h + "\\behaviour.txt", "api 1\ncharacter hero 13 simon\ncharacter heroine 14 simon\nrow 6 60\nlua main\n");
  write_text(h + "\\main.lua", "c = hod.claim_skill{kind = 6, index = 61, result = 'refuse'}\n"
                               "c2 = hod.claim_skill{kind = 6, index = 62, result = 'refuse', character = 'heroine'}\n"
                               "c3 = hod.claim_skill{kind = 6, index = 62, result = 'refuse'}\n"
                               "e1 = select(2, pcall(hod.claim_skill, {kind = 6, index = 62, character = 'nobody'}))\n"
                               "e2 = select(2, pcall(hod.claim_skill, {kind = 6, index = 60, character = 'hero'}))\n"
                               "hod.withdraw(c3)\n");
  write_text(x + "\\behaviour.txt", "api 1\ncharacter other 13 simon\nlua main\n");   // (rh's seat again: refused)
  write_text(x + "\\main.lua", "\n");
  static uint8_t mem[16];
  g_game = GameBridge{};
  g_game.field = &fake_field;
  g_game_base.store(mem);
  CHECK(run("rh,rx") == 1 && g_log.find("seat 13 is also another mod's character") != std::string::npos,
        "scope: a seat of two mods refused");
  LoadedMod* mh = find("rh");
  if (!mh) return;
  CHECK(mh->mod.char_seats == ((1u << 13) | (1u << 14)) && mh->mod.nchars == 2, "scope: the mod's seats");
  CHECK(gstr(mh, "e1").find("must be the name of one of this mod's host characters") != std::string::npos &&
            gstr(mh, "e2").find("an added row answers for every player") != std::string::npos,
        "claim character: an unknown name or an added row raises");
  ev_stage_start();
  ev_frame_mark();
  ev_player_update(1.0 / 60, 0x1000, 0);
  g_char_id = 13;
  CHECK(ev_cast(0x1000, 0, 6, 61, 1) == CAST_REFUSE && ev_cast(0x1000, 0, 6, 60, 1) == CAST_REFUSE,
        "scope: the seat's player: the claim and the added row answer");
  g_char_id = 10;
  CHECK(ev_cast(0x1000, 0, 6, 61, 1) == CAST_NATIVE && ev_cast(0x1000, 0, 6, 60, 1) == CAST_REFUSE,
        "scope: another character's player: the mod's claims don't reach it, its added row answers its default");
  g_char_id = -1;
  CHECK(ev_cast(0x1000, 0, 6, 61, 1) == CAST_NATIVE && ev_cast(0x1000, 0, 6, 60, 1) == CAST_REFUSE,
        "scope: an id that can't be read: no claim (fail closed), the added row's default");
  // claim_skill's character (v0.47): only that host character's seat, of two on one mod
  g_char_id = 14;
  CHECK(ev_cast(0x1000, 0, 6, 62, 1) == CAST_REFUSE, "claim character: heroine's seat: refused");
  g_char_id = 13;
  CHECK(ev_cast(0x1000, 0, 6, 62, 1) == CAST_NATIVE, "claim character: hero's seat (same mod): native");
  g_char_id = -1;
  CHECK(ev_cast(0x1000, 0, 6, 62, 1) == CAST_NATIVE, "claim character: an unreadable id: no claim");
  ev_stage_end();
  reset();
  g_game = GameBridge{};
  g_game_base.store(nullptr);
}

// damage_rule on the mod's own enemy (v0.47): made from a hurt handler (the handle the event gives); its hits only
static int fake_enemy_decl(uint8_t*, uint32_t standin) { return standin == 0x40001000 ? 0 : -1; }
static void test_enemy_target() {
  std::string a = mod_dir("ren"), b = mod_dir("ren2");
  write_text(a + "\\behaviour.txt", "api 1\nenemy foe 87600000 beside\nlua main\n");
  write_text(a + "\\main.lua",
             "hod.on('hurt', function(t)\n"
             "  if R and T0 and t ~= T0 and not e_stale then\n"   // (T0 gone: a stale target answers nil)
             "    local ok, v = pcall(hod.damage_rule, {target = T0, cancel = true})\n"
             "    e_stale = ok and v == nil and 'nil' or tostring(v)\n"
             "  end\n"
             "  if R or t == nil then return end\n"
             "  T0 = t\n"
             "  e_abs = select(2, pcall(hod.damage_rule, {target = t, absorb = true}))\n"
             "  e_heals = select(2, pcall(hod.damage_rule, {target = t, scale = 2, heals = true}))\n"
             "  e_strip = select(2, pcall(hod.damage_rule, {target = t, strip_status = {'curse'}}))\n"
             "  R = hod.damage_rule{target = t, cancel = true}\n"
             "end)\n");
  write_text(b + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(b + "\\main.lua", "hod.on('hurt', function(t)\n"
                               "  e_other = e_other or select(2, pcall(hod.damage_rule, {target = t, cancel = true}))\n"
                               "end)\n");
  static uint8_t mem[16];
  g_game = GameBridge{};
  g_game.enemy_decl = &fake_enemy_decl;
  g_game_base.store(mem);
  CHECK(run("ren,ren2") == 2 && g_nenemy_decls == 1, "enemy target: both mods load, one enemy line");
  LoadedMod* ma = find("ren");
  LoadedMod* mb = find("ren2");
  if (!ma || !mb) return;
  ev_stage_start();
  double amt;
  uint32_t bits;
  bool cancel, absorb;
  auto hurt = [&](uint32_t g) {
    amt = 10, bits = 0, cancel = false, absorb = false;
    return ev_hurt(g, K_ENEMY, 0, K_NONE, &amt, &bits, &cancel, &absorb);
  };
  hurt(0x40001000);
  CHECK(!cancel && amt == 10, "enemy target: the first hit makes the rule and lands");
  CHECK(gstr(ma, "e_abs").find("absorb on an enemy") != std::string::npos &&
            gstr(ma, "e_heals").find("are for players") != std::string::npos &&
            gstr(ma, "e_strip").find("are for players") != std::string::npos,
        "enemy target: absorb, heals and strip_status raise");
  CHECK(gstr(mb, "e_other").find("only your own enemies") != std::string::npos, "enemy target: another mod's enemy raises");
  hurt(0x40001000);
  CHECK(cancel, "enemy target: the rule cancels the enemy's next hit");
  {   // (the enemy goes: its handle is stale)
    uint64_t h = obj_forget(0x40001000);
    if (h) handle_release(g_handles, h, now_ms());
    CHECK(h != 0, "enemy target: the enemy's handle is forgotten");
  }
  hurt(0x40002000);
  CHECK(!cancel && amt == 10, "enemy target: not an undeclared enemy's");
  CHECK(gstr(ma, "e_stale") == "nil", "enemy target: a stale (gone) enemy gives nil, as WASM's 0 (no raise)");
  ev_stage_end();
  reset();
  g_game = GameBridge{};
  g_game_base.store(nullptr);
}
// The v0.47 WASM traps, each in a fresh load of the rules module (a trap turns the mod off for the rest of the start)
static void test_wasm_traps() {
  static const struct {
    const char* fn;
    const char* msg;
  } kTraps[] = {{"atk_ex_bad", "hod.attack_rule_ex: a player, element bits or a scale"},
                {"round_bad", "hod.modifier_round: mode"},
                {"claim_char_bad", "hod.claim_skill_character: not one of this mod's host characters"},
                {"absorb_heals_bad", "hod.damage_rule_ex: a target, op 0-4"}};
  for (const auto& t : kTraps) {
    if (run("rw") != 1) {
      CHECK(false, "traps: the rules module loads");
      continue;
    }
    LoadedMod* mw = find("rw");
    ev_stage_start();
    ev_frame_mark();
    ev_player_update(1.0 / 60, 0x1000, 0);
    ev_before_update(1.0 / 60, 0x1000, 0);   // (its before_update keeps player 0's handle)
    CHECK(mw && wi(mw, "rule") != 0, "traps: the module made its rules first");
    CHECK(mw && wi(mw, t.fn) == INT32_MIN && g_log.find(t.msg) != std::string::npos, t.fn);
    ev_stage_end();
  }
  reset();
}

int main() {
  setvbuf(stdout, nullptr, _IONBF, 0);
  thread_init();
  clock_calibrate();
  handles_init(g_handles, 1u << 16);
  test_pending();
  test_rules();
  test_scope();
  test_enemy_target();
  test_wasm_traps();
  printf("%d ok, %d failed\n", g_ok, g_fail);
  return g_fail ? 1 : 0;
}
