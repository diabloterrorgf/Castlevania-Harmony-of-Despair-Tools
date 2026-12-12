// hodmod_test.exe: the offline runner of `hodtools test` (spec v0.20 F; Behaviour API follow-up B part 6). The real
// behaviour engine (tools/hodproxy/behaviour, the headers the HoD proxy is built from, with their own Lua and wasm3)
// against a mock game: no game, no proxy DLL, no compiled mod code (the mod's Lua and WebAssembly run as in the game).
// hodlib/modtest.py writes the mod's folder as the Mod Loader writes it at Start and a plain script of the tests; this
// runs each test on a fresh load of the mod and prints what happened, one line each; modtest.py compares that with
// the tests' expectations and reports. usage: hodmod_test.exe <script file>
//
// Script lines (one test after another):
//   root <folder>            the HOD_FEATURE_DATA folder (behaviour\<id>\ inside) for the next tests
//   test <name>              a new test: the mod loaded fresh (HOD_BEHAVIOUR = mod), the mock reset
//   mod <id>
//   field <name> <n|b|i|nil> <value>   a mock field of the test player (catalogue player fields, the module template's
//                            fields, the host character's fields, and the mock's own: floor_push, wall_left,
//                            wall_right, ceiling_push, atk, int, status.0-2, mastery.N (hod.mastery's points of
//                            skill index N, any character, default 0), owned.T.I (hod.owned of item kind T index I,
//                            over the fake inventory)): set before the next step
//   step <k> <event> [key=value ...]   events: stage_start, stage_end, update (dt, repeat), input (held, pressed,
//                            released), hurt (amount, elements, status), spawn (a host character's spawn), state
//                            (phase 0 enter / 1 update / 2 exit, base, other)
//   end                      the test's end: stage_end, then the report
// Output lines: "test <name>", "loaded <0|1>", "step <k> answer <json>", "step <k> call <text>", "step <k> log <line>",
// "step <k> off", "end log <line>", "end stats <json>" (hod.debug.stats of the test: bh_debugx.h), "done <ms>". The
// mock: one player (guest 0x1000, player 1, this machine's), its fields from the field lines (defaults below), every
// game call, strike, sound, music, MP and host field write logged as a call with the mock's plain answer. A mod
// message (hod.net.send: the spawn event, kind 11 / sub 1) comes back as the game sends it to every machine, the
// sender's own too: the next update delivers it (net handlers, hod.debug.net's lines). hod.debug.hooks finds no
// module in memory ("unchecked").
#define NOMINMAX
#include <windows.h>
#include <cmath>
#include <cstdio>
#include <map>
#include <string>
#include <vector>
#include "../hodproxy/behaviour/bh_thread.h"
#include "../hodproxy/behaviour/bh_engine.h"

using namespace bh;

static const uint32_t kGuest = 0x1000;
static uint8_t g_fake_base[16];
static int g_ctx_tag;
struct Val {
  double v;
  int ty;   // 0 number, 1 boolean, 2 integer
};
static std::map<std::string, Val> g_f;   // the test player's fields
static std::vector<std::string> g_lines;   // the engine's log lines since the last report
static std::vector<std::string> g_calls;   // the mock's calls since the last report
static SRWLOCK g_lk = SRWLOCK_INIT;

static void sink(const char* line) {
  AcquireSRWLockExclusive(&g_lk);
  g_lines.push_back(line);
  ReleaseSRWLockExclusive(&g_lk);
}
static void call_note(const char* fmt, ...) {
  char b[256];
  va_list ap;
  va_start(ap, fmt);
  vsnprintf(b, sizeof b, fmt, ap);
  va_end(ap);
  AcquireSRWLockExclusive(&g_lk);
  g_calls.push_back(b);
  ReleaseSRWLockExclusive(&g_lk);
}
static bool fget(const std::string& n, double* out, int* ty = nullptr) {
  auto it = g_f.find(n);
  if (it == g_f.end()) return false;
  *out = it->second.v;
  if (ty) *ty = it->second.ty;
  return true;
}
static double fnum(const char* n, double def) {
  double v = def;
  fget(n, &v);
  return v;
}
static void fset(const std::string& n, double v, int ty) { g_f[n] = {v, ty}; }
static void fields_reset() {
  g_f.clear();
  fset("hp", 100, 0), fset("hp_max", 100, 0), fset("mp", 50, 0), fset("mp_max", 50, 0), fset("is_local", 1, 1), fset("alive", 1, 1);
  fset("index", 0, 2), fset("x", 100, 0), fset("y", 200, 0), fset("feet_x", 100, 0), fset("feet_y", 222, 0);
  fset("facing", 1, 2), fset("scale_x", 1, 0), fset("scale_y", 1, 0), fset("guard", 0, 2), fset("held", 0, 2);
  fset("character", 1, 2), fset("playtime", 0, 2);
}

// The catalogue's name of a player field id (kPlayerFields, "equip.N")
static std::string pf_name(int field) {
  if (field >= PF_EQUIP0 && field < PF_EQUIP0 + 15) return "equip." + std::to_string(field - PF_EQUIP0);
  for (const auto& f : kPlayerFields)
    if (f.field == field) return f.name;
  return "";
}
// The name of a host field (obj, off): the first template field there, else "obj<o>+<off>"
static std::string host_name(int obj, uint32_t off) {
  if (obj == charhost::FO_BODY && off == 336) return "velocity.x";
  if (obj == charhost::FO_BODY && off == 340) return "velocity.y";
  for (int i = 0; i < charhost::kNumTemplates; i++)
    for (int k = 0; k < charhost::kTemplates[i].nfields; k++)
      if (charhost::kTemplates[i].fields[k].obj == obj && charhost::kTemplates[i].fields[k].off == off)
        return charhost::kTemplates[i].fields[k].name;
  return "obj" + std::to_string(obj) + "+" + std::to_string(off);
}

static const char* const kFnNames[GF_COUNT] = {"recover", "add_mastery", "skill_power", "int_total", "hearts",
                                               "floor_push", "wall_left", "wall_right", "spawn_event", "ceiling_push",
                                               "item_row", "weapon_atk", "has_status", "cure_status", "equip",
                                               "weapon_base_atk", "drain_hp", "clear_shots", "martial", "modify_item", "hurt_self",
                                               "str_total", "def_total", "lck_total", "con_total", "mnd_total"};
// hod.modify_item's fake inventory: a count per item id (0 at each test's start), the game's clamps (0..9) applied at
// the drain; hod.owned reads it (an id, or a type and index the mod declared in its `items` data)
static std::map<int, int> g_inv;
static LoadedMod* g_mod;
static bool mock_call(void*, uint8_t*, GameFn fn, const uint64_t* a, int n, const double* f1, uint64_t* r3,
                      double* f1_out) {
  char args[160] = "";
  size_t k = 0;
  for (int i = 0; i < n && k + 24 < sizeof args; i++)
    k += (size_t)snprintf(args + k, sizeof args - k, " %lld", (long long)(int64_t)a[i]);
  if (f1) snprintf(args + k, sizeof args - k, " f1=%g", *f1);
  call_note("call %s%s", fn < GF_COUNT ? kFnNames[fn] : "?", args);
  switch (fn) {
    case GF_SPAWN_EVENT:   // (a mod message: the game's spawn-event hook sees it on this machine too)
      if (n >= 8 && a[2] == 11 && a[3] == 1) ev_net_seen((uint32_t)a[0], (uint32_t)a[1], (uint32_t)a[6], (uint32_t)a[7]);
      return true;
    case GF_RECOVER: fset("hp", fnum("hp", 0) + (f1 ? *f1 : 0), 0); return true;
    case GF_HEARTS: fset("mp", fnum("mp", 0) + (f1 ? *f1 : 0), 0); return true;
    case GF_DRAIN_HP: fset("hp", std::fmax(1, fnum("hp", 0) - (f1 ? *f1 : 0)), 0); return true;
    case GF_HURT_SELF: {   // (the game's damage, roughly: whole HP; at least 1 left unless lethal; no DEF here)
      double hp = fnum("hp", 0), left = hp - std::floor(f1 ? *f1 : 0);
      if (n < 2 || !((uint32_t)a[1] & kHurtLethal)) left = std::fmax(left, std::fmin(hp, 1));
      fset("hp", left, 0);
      if (r3) *r3 = 0;
      return true;
    }
    case GF_FLOOR_PUSH: return r3 && (*r3 = (uint32_t)(int32_t)fnum("floor_push", 0), true);
    case GF_CEILING_PUSH: return r3 && (*r3 = (uint32_t)(int32_t)fnum("ceiling_push", 0), true);
    case GF_WALL_LEFT: return r3 && (*r3 = (uint32_t)(int32_t)fnum("wall_left", 0), true);
    case GF_WALL_RIGHT: return r3 && (*r3 = (uint32_t)(int32_t)fnum("wall_right", 0), true);
    case GF_ITEM_ROW: return r3 && (*r3 = 1, true);
    case GF_WEAPON_ATK: case GF_WEAPON_BASE_ATK: return f1_out && (*f1_out = fnum("atk", 50), true);
    case GF_INT_TOTAL: return f1_out && (*f1_out = fnum("int", 20), true);
    case GF_STR_TOTAL: return f1_out && (*f1_out = fnum("str", 20), true);   // (v0.55 stat getters)
    case GF_DEF_TOTAL: return f1_out && (*f1_out = fnum("def", 20), true);
    case GF_LCK_TOTAL: return f1_out && (*f1_out = fnum("lck", 20), true);
    case GF_CON_TOTAL: return f1_out && (*f1_out = fnum("con", 20), true);   // (v0.60)
    case GF_MND_TOTAL: return f1_out && (*f1_out = fnum("mnd", 20), true);
    case GF_SKILL_POWER: return f1_out && (*f1_out = fnum("skill_power", 100), true);
    case GF_HAS_STATUS: return r3 && (*r3 = n > 1 ? (uint32_t)fnum(("status." + std::to_string(a[1])).c_str(), 0) : 0, true);
    case GF_EQUIP: return r3 && (*r3 = 1, true);
    case GF_MODIFY_ITEM: {
      if (n < 4) return false;
      int id = (int)a[2], change = (int32_t)(uint32_t)a[3], have = g_inv[id];
      int now = change > 0 ? (std::min)(9, have + change) : (std::max)(0, have + change);
      g_inv[id] = now;
      call_note("modify_item %d %+d -> %d", id, now - have, now);
      return r3 && (*r3 = now != have, true);
    }
    default: if (r3) *r3 = 0; return true;
  }
}
static int mock_owned(uint8_t*, int type, int index) {
  double v = 0;
  if (type >= 1 && fget("owned." + std::to_string(type) + "." + std::to_string(index), &v)) return (int)v;
  if (type == -1) return index >= 1 && index <= 0x208A ? g_inv[index] : -1;
  for (int i = 0; g_mod && i < g_mod->mod.ngrants; i++)
    if (g_mod->mod.grants[i].type == type && g_mod->mod.grants[i].index == index) return g_inv[g_mod->mod.grants[i].id];
  return type >= 1 && type <= 15 && index >= 0 ? 0 : -1;
}
// hod.mastery (v0.69): the field mastery.<index> for every character (one fake save), 0 when not set; no word past 49
static int64_t mock_saved_mastery(uint8_t*, int character, int index) {
  double v = 0;
  if (character < 1 || character > 16 || index < 0 || index >= 50) return -1;
  return fget("mastery." + std::to_string(index), &v) && v >= 0 ? (int64_t)v : 0;
}
static bool mock_field(uint8_t*, uint32_t g, int field, double* out) {
  if (g != kGuest) return false;
  std::string n = pf_name(field);
  return !n.empty() && fget(n, out);
}
static bool mock_tmpl(uint8_t*, uint32_t g, const char* name, size_t n, double* out, int* type) {
  if (g != kGuest) return false;
  int ty = 0;
  if (!fget(std::string(name, n), out, &ty)) return false;
  *type = ty;
  return true;
}
static bool mock_set_mp(uint8_t*, uint32_t g, double mp) {
  call_note("set mp=%g", mp);
  return g == kGuest && (fset("mp", mp, 0), true);
}
static int mock_players(uint8_t*, uint32_t* out, int max) { return max > 0 ? (out[0] = kGuest, 1) : 0; }
static bool mock_stage(uint8_t*, double* w, double* h) {
  *w = fnum("stage_w", 2048), *h = fnum("stage_h", 1024);
  return true;
}
static int mock_sound(void*, uint8_t*, const char* cue, double, double) { return call_note("sound %s", cue), 1; }
static int mock_music(void*, uint8_t*, const char* cue) { return call_note("music %s", cue), 1; }
static int mock_strike(void*, uint8_t*, const StrikeReq& r) {
  call_note("strike power=%g x=%g y=%g hw=%d hh=%d elements=%u", r.power, r.x, r.y, r.hw, r.hh, r.elements);
  return 1;
}
static bool mock_host_rd(uint8_t*, uint32_t g, int obj, uint32_t off, int, double* out) {
  return g == kGuest && fget(host_name(obj, off), out);
}
static bool mock_host_wr(uint8_t*, uint32_t g, int obj, uint32_t off, int, double v) {
  if (g != kGuest) return false;
  std::string n = host_name(obj, off);
  call_note("set %s=%g", n.c_str(), v);
  int ty = 0;
  double old = 0;
  fget(n, &old, &ty);
  fset(n, v, ty);
  return true;
}

static void reset_engine() {
  for (int i = 0; i < g_nmods; i++) loaded_free(g_mods[i]);
  g_nmods = 0;
  g_frame_no = 0;
  g_frame_done = 0;
  g_tick_acc = 0;
  reload_reset();
}
static void flush(const char* head, const char* modid) {
  AcquireSRWLockExclusive(&g_lk);
  std::vector<std::string> lines, calls;
  lines.swap(g_lines);
  calls.swap(g_calls);
  ReleaseSRWLockExclusive(&g_lk);
  size_t ml = strlen(modid);
  for (auto& c : calls) printf("%s call %s\n", head, c.c_str());
  for (auto& l : lines) {
    bool mine = l.size() > ml + 1 && !l.compare(0, ml, modid) && l[ml] == ':';
    printf("%s %s %s\n", head, mine ? "log" : "proxy", l.c_str());
  }
}

static std::map<std::string, std::string> kv(const std::vector<std::string>& tok, size_t from) {
  std::map<std::string, std::string> m;
  for (size_t i = from; i < tok.size(); i++) {
    size_t e = tok[i].find('=');
    if (e != std::string::npos) m[tok[i].substr(0, e)] = tok[i].substr(e + 1);
  }
  return m;
}
static double num(const std::map<std::string, std::string>& m, const char* k, double def) {
  auto it = m.find(k);
  return it == m.end() ? def : atof(it->second.c_str());
}

int main(int argc, char** argv) {
  setvbuf(stdout, nullptr, _IOFBF, 1 << 16);
  if (argc < 2) {
    printf("usage: hodmod_test.exe <script file>\n");
    return 2;
  }
  FILE* f = fopen(argv[1], "rb");
  if (!f) {
    printf("error cannot read %s\n", argv[1]);
    return 2;
  }
  std::vector<std::string> script;
  char buf[4096];
  while (fgets(buf, sizeof buf, f)) {
    size_t n = strlen(buf);
    while (n && (buf[n - 1] == '\n' || buf[n - 1] == '\r')) buf[--n] = 0;
    script.push_back(buf);
  }
  fclose(f);
  thread_init();
  clock_calibrate();
  handles_init(g_handles, 1u << 16);
  g_game = {};
  g_game.call = &mock_call;
  g_game.field = &mock_field;
  g_game.owned = &mock_owned;
  g_game.saved_mastery = &mock_saved_mastery;
  g_game.player_tmpl = &mock_tmpl;
  g_game.set_mp = &mock_set_mp;
  g_game.players = &mock_players;
  g_game.stage_size = &mock_stage;
  g_game.sound = &mock_sound;
  g_game.music = &mock_music;
  g_game.strike = &mock_strike;
  g_game.host_rd = &mock_host_rd;
  g_game.host_wr = &mock_host_wr;
  std::string root, modid, name;
  LoadedMod* m = nullptr;
  bool in_test = false, said_off = false;
  int64_t t0 = 0;
  for (const std::string& line : script) {
    std::vector<std::string> tok;
    for (size_t i = 0; i < line.size();) {
      size_t j = line.find(' ', i);
      if (j == std::string::npos) j = line.size();
      if (j > i) tok.push_back(line.substr(i, j - i));
      i = j + 1;
    }
    if (tok.empty()) continue;
    const std::string& w = tok[0];
    std::string rest = line.size() > w.size() + 1 ? line.substr(w.size() + 1) : "";
    if (w == "root") {
      root = rest;
    } else if (w == "mod") {
      modid = rest;
    } else if (w == "test") {
      name = rest;
      reset_engine();
      fields_reset();
      g_inv.clear(), g_mod = nullptr;
      AcquireSRWLockExclusive(&g_lk);
      g_lines.clear(), g_calls.clear();
      ReleaseSRWLockExclusive(&g_lk);
      SetEnvironmentVariableA("HOD_BEHAVIOUR", modid.c_str());
      SetEnvironmentVariableA("HOD_FEATURE_DATA", root.c_str());
      t0 = qpc_now();
      printf("test %s\n", name.c_str());
      load_mods(1, sink);
      m = nullptr;
      for (int i = 0; i < g_nmods; i++)
        if (!strcmp(g_mods[i]->mod.id, modid.c_str())) m = g_mods[i];
      g_mod = m;
      bool on = m && !m->mod.off.load();
      printf("loaded %d\n", on ? 1 : 0);
      flush("load", modid.c_str());
      in_test = on, said_off = false;
    } else if (w == "field" && tok.size() >= 4 && in_test) {
      if (tok[2] == "nil") g_f.erase(tok[1]);
      else fset(tok[1], atof(tok[3].c_str()), tok[2] == "b" ? 1 : tok[2] == "i" ? 2 : 0);
    } else if (w == "step" && tok.size() >= 3 && in_test) {
      std::string head = "step " + tok[1];
      const std::string& ev = tok[2];
      auto a = kv(tok, 3);
      GameScope scope(&g_ctx_tag, g_fake_base);
      if (ev == "stage_start") {
        ev_stage_start();
      } else if (ev == "stage_end") {
        ev_stage_end();
      } else if (ev == "update") {
        int n = (int)num(a, "repeat", 1);
        double dt = num(a, "dt", 1.0 / 60);
        for (int i = 0; i < n && !m->mod.off.load(); i++) {
          ev_frame_mark();
          ev_before_update(dt, kGuest, 0);
          ev_player_update(dt, kGuest, 0, (float)fnum("hp", NAN));
        }
      } else if (ev == "input") {
        uint32_t held = (uint32_t)num(a, "held", 0), pressed = (uint32_t)num(a, "pressed", held),
                 released = (uint32_t)num(a, "released", 0);
        bool consume = false;
        ev_input(kGuest, 0, &held, &pressed, &released, &consume);
        fset("held", held, 2);
        printf("%s answer {\"held\": %u, \"pressed\": %u, \"released\": %u, \"consume\": %s}\n", head.c_str(), held,
               pressed, released, consume ? "true" : "false");
      } else if (ev == "hurt") {
        double amount = num(a, "amount", 10);
        uint32_t bits = (uint32_t)num(a, "elements", 0) | (uint32_t)num(a, "status", 0);
        bool cancel = false;
        ev_hurt(kGuest, K_PLAYER, 0, K_NONE, &amount, &bits, &cancel);
        printf("%s answer {\"amount\": %.17g, \"cancel\": %s}\n", head.c_str(), amount, cancel ? "true" : "false");
      } else if (ev == "spawn") {
        char_spawn(kGuest, 0, (int)fnum("character", 1));
      } else if (ev == "state") {
        CharRun r = char_state(kGuest, 0, (int)fnum("character", 1), (int)num(a, "phase", 1), (int)num(a, "base", 0),
                               (int)num(a, "other", 0), num(a, "dt", 1.0 / 60));
        (void)r;
      } else {
        printf("%s error unknown event %s\n", head.c_str(), ev.c_str());
      }
      flush(head.c_str(), modid.c_str());
      std::string fj = "{";
      for (auto& kvp : g_f) {
        char v[48];
        if (kvp.second.ty == 1) snprintf(v, sizeof v, "%s", kvp.second.v != 0 ? "true" : "false");
        else if (kvp.second.ty == 2) snprintf(v, sizeof v, "%lld", (long long)kvp.second.v);
        else if (std::isfinite(kvp.second.v)) snprintf(v, sizeof v, "%.17g", kvp.second.v);
        else snprintf(v, sizeof v, "null");
        fj += (fj.size() > 1 ? ", \"" : "\"") + kvp.first + "\": " + v;
      }
      printf("%s fields %s}\n", head.c_str(), fj.c_str());
      if (m->mod.off.load() && !said_off) {
        said_off = true;
        printf("%s off\n", head.c_str());
      }
    } else if (w == "end" && in_test) {
      {
        GameScope scope(&g_ctx_tag, g_fake_base);
        ev_stage_end();
      }
      flush("end", modid.c_str());
      {
        static char sj[kDxStatsJsonMax + 1];
        DxJson j = {sj, sizeof sj, 0};
        sj[0] = 0;
        dx_stats_json(m->mod, j, kDxStatsJsonMax);
        printf("end stats %s\n", sj);
      }
      if (m->mod.off.load() && !said_off) printf("end off\n");
      printf("done %.1f\n", qpc_to_ms(qpc_now() - t0));
      in_test = false;
    } else if (w == "end") {
      printf("done 0\n");
    }
  }
  reset_engine();
  fflush(stdout);
  return 0;
}
