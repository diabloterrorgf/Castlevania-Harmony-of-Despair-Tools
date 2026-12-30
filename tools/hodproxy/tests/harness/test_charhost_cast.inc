// test_charhost_cast.inc: charhost_cast.h offline (T-charmods-mix-mechanics option 2; included by test_charhost_fork.cpp).
// Simon's frame with cast groups: Soma's module as the game loads it (the plain code and the title update's), Alucard's with
// another allocator word, Charlotte's not installed. The six functions of the host's own 23 / 25 are called through the routes, as the
// game's calls reach them (openhod_charport_answer); what each runs is a recorder at that address.
static const uint32_t SOMA = 0x83090000, ALU = 0x83000000, SHANOA = 0x83240000, OBJ25 = 0x10005240, TAB = 0x10009000, REC = 0x10009100,
                      TH_CE = 0x82100040, TH_CU = 0x82100048, TH_CX = 0x82100050;
static const uint32_t H23 = IMG + 0x2D68, H25 = IMG + 0x2D98;   // (Simon's vtables of 23 / 25)
#define CGROUP(from, g) "{\"from\": \"" from "\", \"group\": \"" g "\"}"
static const char* UC = "0a6c1c2e-5a0b-4f0e-9a39-6f4b7f0a7c11";
static const char* UD = "0a6c1c2e-5a0b-4f0e-9a39-6f4b7f0a7c12";
static const char* UE = "0a6c1c2e-5a0b-4f0e-9a39-6f4b7f0a7c13";
static const int RC = 301, RD = 302, RE = 303;

struct Ran { uint32_t fn, r3, f20, f36, f40; };
static std::vector<Ran> g_ran;
static uint32_t g_leave;         // what the function that runs leaves in its object's +20 and +36 (0: nothing)
static uint32_t g_nest_fn;       // (step 4: this function enters 23 again, with class g_nest_cls, before it leaves its own)
static uint32_t g_nest_cls;
static void state_word(int st, int w);
static void cast_recorder(void* c, uint8_t*) {
  const uint32_t fn = (uint32_t)*(uint64_t*)((uint8_t*)c + 0x108), o = (uint32_t)reg(c, 3);
  g_ran.push_back({fn, o, get(o + 20), get(o + 36), get(o + 40)});
  if (g_nest_fn && fn == g_nest_fn) {
    const uint32_t keep = g_leave;
    g_nest_fn = 0, g_leave = 0x500, put(CTRL + 316, g_nest_cls);
    state_word(23, 0);
    g_leave = keep;
  }
  if (g_leave) put(o + 20, g_leave), put(o + 36, g_leave + 1);
}
// The game's call of function fn with r3: the table's entry, or what the route says when our answer is there
static void game_calls(uint32_t fn, uint32_t r3) {
  uint64_t ctx[64] = {};
  reg(ctx, 3) = r3;
  *(uint64_t*)((uint8_t*)ctx + 0x108) = fn;
  void* f = t_find(fn);
  if (f == &g_ans) f = bhports::pick(B, fn, r3);
  if (f) reinterpret_cast<hub::Fn>(f)(ctx, B);
}
static void state_word(int st, int w) {   // (word w of the object in state st's slot)
  const uint32_t o = get(CTRL + 92 + 4 * (uint32_t)st);
  game_calls(get(get(o) + 4 * (uint32_t)w), o);
}
static uint32_t g_load_fail;     // (loader calls that gave nothing)
static bool cast_fake(void* x, uint8_t* b, uint32_t fn, const uint64_t* a, int n, uint64_t* r3, const double* f1, double* f1_out) {
  if (fn == chg::kLoadImage) {
    const bool soma = !strcmp((const char*)B + (uint32_t)a[0], "soma"), alu = !strcmp((const char*)B + (uint32_t)a[0], "alucard"),
               sha = !strcmp((const char*)B + (uint32_t)a[0], "shanoa");
    g_load_fail += !soma && !alu && !sha;
    if (r3) *r3 = soma ? 0x5001 : alu ? 0x5002 : sha ? 0x5003 : 0;
    return true;
  }
  const auto ctor_of = [&](uint32_t img, int d) {
    const uint32_t plain = chg::kTemplates[d].ctor.rva;
    uint32_t tu2 = 0;
    for (const auto& t : chg::kBaseTu2)
      if (t.tmpl == d) tu2 = t.ctor.rva;
    return fn == img + plain || fn == img + tu2;
  };
  if (ctor_of(SOMA, chg::template_index("soma")) || ctor_of(ALU, chg::template_index("alucard")) ||
      ctor_of(SHANOA, chg::template_index("shanoa"))) {
    const uint32_t o = (uint32_t)a[0], ctrl = (uint32_t)a[1];
    g_calls.push_back({fn, {o, ctrl}});
    put(o, 0x1234), put(o + 4, ctrl), put(o + 8, get(ctrl + 88)), put(o + 12, get(ctrl + 704)), putf(o + 16, 0);
    return true;
  }
  return fake_call(x, b, fn, a, n, r3, f1, f1_out);
}
static int cast_run_of_uuid(const char* u) { return !strcmp(u, UC) ? RC : !strcmp(u, UD) ? RD : !strcmp(u, UE) ? RE : run_of_uuid(u); }
static bool cast_known(int r) { return r == RC || r == RD || r == RE || char_known(r); }
static int routes_on(uint32_t lo, uint32_t hi) {
  int n = 0;
  bhports::route_where([&](bhports::Route& r) { const uint32_t f = r.fn.load(); n += f >= lo && f < hi && r.alt.load(); return false; });
  return n;
}
static bool cast_routed(uint32_t vt) {
  int n = 0;
  for (int w = 0; w < 3; w++) n += routes_on(get(vt + 4 * w), get(vt + 4 * w) + 1);
  return n == 3;
}
static void cast_world(uint32_t handle) {
  obj_new(handle, true);
  for (uint32_t o : {OBJ23, OBJ25}) memset(B + o, 0, 0x40);
  put(OBJ23, H23), put(OBJ23 + 4, CTRL), put(OBJ23 + 8, BODY);
  put(CTRL + 92 + 4 * 25, OBJ25), put(OBJ25, H25), put(OBJ25 + 4, CTRL), put(OBJ25 + 8, BODY);
  put(CTRL + 608, 6);
}
static void new_stage() { bh::ev_stage_end(), bh::ev_stage_enter(), bh::g_level_enter.store(-1), bh::ev_stage_start(); }
static const chg::HostPlayer* rec_of(uint32_t ctrl) {
  for (auto& p : chg::g_hp)
    if (p.entity && p.ctrl == ctrl) return &p;
  return nullptr;
}
static void image_in(const char* file, uint32_t at, uint32_t alloc_rva, uint32_t alloc) {
  std::string s = read_text(std::string("out\\") + file);
  CHECK(s.size() >= 0x50000 && s.size() <= 0x90000, "the donor's image (make_images.py)");
  memcpy(B + at, s.data(), s.size());
  put(at + alloc_rva, alloc);
}

// The casts mod's characters: cara with four cast groups, dora with none, ella with Shanoa's glyphs and Magnes (its 37 and 38
// borrowed), Soma's souls (left out with souls false), action_53's redirect and a hurt rule
static std::string cast_chars(bool souls, bool hurt = true) {
  return std::string("{\"cara\": {\"host\": \"simon\", \"mechanics\": [") + CGROUP("charlotte", "spells") + ", " + CGROUP("soma", "souls") +
         ", " + CGROUP("simon", "subweapons") + ", " + CGROUP("alucard", "dark_magic") + "]}, \"dora\": {\"host\": \"simon\"}, " +
         "\"ella\": {\"host\": \"simon\", \"borrow\": [{\"name\": \"pull\", \"from\": \"shanoa\", \"state\": 37}, " +
         "{\"name\": \"pulled\", \"from\": \"shanoa\", \"state\": 38}], \"mechanics\": [" + CGROUP("shanoa", "glyphs") + ", " +
         CGROUP("shanoa", "magnes") + (souls ? ", " CGROUP("soma", "souls") : "") +
         "], \"native_off\": [\"action_53\"]" + (hurt ? ", \"hurt\": [{\"kind\": \"any\", \"state\": 29}]" : "") + "}}";
}
static void test_casts_step4();
static void test_casts() {
  const int dsoma = chg::template_index("soma"), dalu = chg::template_index("alucard");
  commit(SOMA, 0x80000), commit(ALU, 0x90000), commit(SHANOA, 0x90000), commit(gc::kGlobalFacts[(int)gc::G::char_table].addr, 4);
  const auto* sm = chg::borrow_module("soma");
  CHECK(sm->image_base == SOMA && chg::borrow_module("alucard")->image_base == ALU, "the donors' places");
  image_in("soma_image.bin", SOMA, chg::kTemplates[dsoma].alloc_word_rva, FN_ALLOC);
  image_in("alucard_tu2_image.bin", ALU, chg::kTemplates[dalu].alloc_word_rva, FN_ALLOC + 8);
  image_in("shanoa_tu2_image.bin", SHANOA, chg::kTemplates[chg::template_index("shanoa")].alloc_word_rva, FN_ALLOC);
  // the character table: records for Soma, Alucard and Shanoa, and one for Charlotte whose module the loader doesn't have
  put(gc::kGlobalFacts[(int)gc::G::char_table].addr, TAB), put(TAB + 4, REC), put(TAB + 8, REC + 4 * chg::kCharRecBytes);
  const char* nm[4] = {"soma", "alucard", "charlotte", "shanoa"};
  for (int i = 0; i < 4; i++) {
    const uint32_t r = REC + (uint32_t)i * chg::kCharRecBytes;
    put(r, (uint32_t)chg::kTemplates[chg::template_index(nm[i])].base_id), strcpy((char*)B + r + 5, nm[i]);
  }
  hub::g_svc.call = &cast_fake;
  bhfork::g_run_of_uuid = &cast_run_of_uuid, bhfork::g_char_known = &cast_known;
  const std::string d = g_root + "\\behaviour\\casts";
  CreateDirectoryA(d.c_str(), nullptr);
  write_text(d + "\\behaviour.txt", std::string("api 1\nlua main\ndata characters\ncharacter cara ") + UC + " simon\ncharacter dora " +
                                        UD + " simon\ncharacter ella " + UE + " simon\n");
  write_text(d + "\\main.lua", "");
  write_text(d + "\\characters.json", cast_chars(true));
  unload();   // (fresh rows: the module's functions are the recorder's)
  for (uint32_t vt : {H23, H25})
    for (int w = 0; w < 3; w++) t_set(get(vt + 4 * w), (void*)&cast_recorder);
  for (int st : {23, 25})
    for (int w = 0; w < 3; w++) t_set(get(SOMA + chg::borrow_state(*sm, st)->vtable_rva + 4 * w), (void*)&cast_recorder);
  load("casts");
  CHECK(!has("needs") && bh::g_nmods == 1, "casts: a cast group needs no \"borrow\"");

  // 1. a character with no cast group: nothing of the router
  new_stage(), g_bind[CTRL] = RD, cast_world(1), g_logtext.clear(), g_calls.clear();
  uint8_t img0[0x8000];
  memcpy(img0, B + IMG, sizeof img0);
  const uint32_t gh = g_gheap;
  CHECK(before() == RD && rec_of(CTRL) && !rec_of(CTRL)->cast.any(), "no cast group: set up, no donor");
  CHECK(charhost_cast_ask(B, CTRL, 2, 0, 3, false) == -1 && charhost_cast_ask(B, CTRL + 64, 2, 0, 3, false) == -1,
        "no cast group: entry 112 has the module's own rules");
  CHECK(!cast_routed(H23) && !routes_on(get(H25), get(H25) + 1) && !has("behaviour: casts:") && g_gheap == gh && !g_load_fail,
        "no cast group: none of the six functions is answered, no module loaded, no guest memory, no line");
  g_ran.clear(), put(CTRL + 608, 2), put(CTRL + 316, 2);
  for (int w = 0; w < 3; w++) state_word(23, w), state_word(25, w);
  CHECK(g_ran.size() == 6 && g_ran[0].fn == get(H23) && g_ran[0].r3 == OBJ23 && g_ran[5].fn == get(H25 + 8) && g_ran[5].r3 == OBJ25 &&
            t_find(get(H23)) == (void*)&cast_recorder,
        "no cast group: its 23 / 25 run as they are, with no answer of ours in the table");

  // 2. the set-up with cast groups
  new_stage(), g_bind[CTRL] = RC, cast_world(2), g_logtext.clear(), g_calls.clear();
  CHECK(before() == RC, "casts: set up");
  const chg::HostPlayer* hp = rec_of(CTRL);
  CHECK(hp && hp->cast.any(), "casts: donors");
  if (!hp) return;
  const castroute::Donor sd = hp->cast.d[1];
  CHECK(has("seat 301: soma souls on (item class 3)") && has("charlotte spells off: the game's loader did not load 'charlotte'") &&
            has("simon subweapons off: the character's own module casts them") && has("alucard dark_magic off: its allocator"),
        "casts: a line per group, each refusal with its reason");
  CHECK(sd.cls == 3 && !hp->cast.d[0].cls && !hp->cast.d[2].cls && !hp->cast.d[3].cls, "casts: the donor at its group's index, the others off");
  CHECK(cast_routed(H23) && cast_routed(H25) && !memcmp(img0, B + IMG, sizeof img0), "casts: six functions answered, no vtable word written");
  for (int p = 0; p < 2; p++) {
    const auto* bs = chg::borrow_state(*sm, castroute::kStateOf[p]);
    const uint32_t o = sd.obj[p];
    CHECK(o && sd.vt[p] == SOMA + bs->vtable_rva && get(o) == sd.vt[p] && get(o + 4) == CTRL && get(o + 8) == BODY && get(o + 12) == INP &&
              get(o + 44) == CTRL && get(o + 20) == 0 && get(CTRL + 92 + 4 * (uint32_t)castroute::kStateOf[p]) == (p ? OBJ25 : OBJ23),
          "casts: the donor's object as its module makes it, the slot still the host's own");
  }
  CHECK(sd.obj[1] == sd.obj[0] + 64 && hub::block("behaviour-charhost-cast", 1, nullptr, B) <= sd.obj[0], "casts: both in the engine's block");
  CHECK(!count_calls(FN_ALLOC + 8) && count_calls(SOMA + chg::kTemplates[dsoma].ctor.rva) == 2, "casts: nothing from the game's heap");

  // 3. who runs
  const uint32_t S23 = sd.vt[0], S25 = sd.vt[1];
  const auto cast = [](uint32_t kind, uint32_t cls) { put(CTRL + 608, kind), put(CTRL + 316, cls), g_ran.clear(), g_logtext.clear(); };
  const auto ran = [](uint32_t vt, int w, uint32_t o) { return g_ran.size() == 1 && g_ran[0].fn == get(vt + 4 * (uint32_t)w) && g_ran[0].r3 == o; };
  // (an air cast that lands: the game calls 23's update with no enter; the first ground enter still has its line)
  put(CTRL + 572, 15), cast(4, 3), g_leave = 0x40, state_word(25, 0), g_leave = 0;
  CHECK(has("seat 301: soma's air cast runs: class 3 index 0, kind 4, state 15"), "the first air cast's line");
  put(CTRL + 572, 23), put(OBJ23 + 20, 0x41), put(OBJ23 + 36, 0x99), g_ran.clear(), g_logtext.clear(), state_word(23, 1);
  CHECK(ran(S23, 1, sd.obj[0]) && g_ran[0].f20 == 0x41 && g_ran[0].f36 == 0x41 && !has("cast runs"),
        "a landing: his 23 goes on from the air object's fields, not the old ones of 23");
  put(sd.obj[0] + 8, BODY + 4), cast(2, 3), state_word(23, 0);
  CHECK(ran(H23, 0, OBJ23) && rec_of(CTRL)->cast.on == -1, "a donor object of another entity: the host's own cast");
  put(sd.obj[0] + 8, BODY), cast(1, 3), state_word(23, 0);
  CHECK(ran(H23, 0, OBJ23), "kind 1, a weapon swing: the host's own");
  put(CTRL + 572, 23);
  cast(2, 3), put(OBJ23 + 20, 7), put(OBJ23 + 40, 0x55), g_leave = 0x100;
  state_word(23, 0);
  CHECK(ran(S23, 0, sd.obj[0]) && g_ran[0].f20 == 7 && g_ran[0].f40 == 0x55, "a soul: Soma's enter, with its own r3 and ctr and the host object's fields");
  CHECK(get(OBJ23 + 20) == 0x100 && get(OBJ23 + 36) == 0x101 && get(OBJ23 + 40) == 0x55 && get(OBJ23) == H23 && get(OBJ23 + 4) == CTRL,
        "what it left is in the host's object, whose head stays");
  CHECK(has("seat 301: soma's ground cast runs: class 3 index 0, kind 2, state 23"), "the first cast's line");
  cast(6, 5), state_word(23, 1);
  CHECK(ran(S23, 1, sd.obj[0]) && !has("cast runs"), "its update stays Soma's whatever the request is now");
  g_ran.clear(), state_word(23, 2);
  CHECK(ran(S23, 2, sd.obj[0]), "its exit too");
  cast(3, 3), state_word(23, 0);
  CHECK(ran(S23, 0, sd.obj[0]) && !has("cast runs"), "one line per donor and place");
  cast(2, 2), put(OBJ23 + 20, 9), state_word(23, 0);
  CHECK(ran(H23, 0, OBJ23) && g_ran[0].f20 == 9, "another class: the host's own enter on its own object");
  g_ran.clear(), state_word(23, 1);
  CHECK(ran(H23, 1, OBJ23), "and its update");
  cast(0, 3), state_word(23, 0);
  CHECK(ran(H23, 0, OBJ23), "a weapon swing: the host's own");
  for (uint32_t cls : {4u, 5u}) {   // (Alucard's and Charlotte's: off)
    cast(2, cls), state_word(23, 0);
    CHECK(ran(H23, 0, OBJ23), "a group that is off: the host's own");
  }
  put(CTRL + 572, 15), cast(5, 3), state_word(25, 0);
  CHECK(ran(S25, 0, sd.obj[1]) && !has("cast runs"), "in the air: his 25 object");
  g_ran.clear(), state_word(25, 1), state_word(25, 2);
  CHECK(g_ran.size() == 2 && g_ran[0].fn == get(S25 + 4) && g_ran[1].fn == get(S25 + 8) && g_ran[1].r3 == sd.obj[1], "the air cast's update and exit");
  g_leave = 0;

  // entry 112's question (kinds 2-5)
  const auto asked = [](uint32_t kind, uint32_t index, uint32_t cls, bool air) { return charhost_cast_ask(B, CTRL, kind, index, cls, air); };
  CHECK(asked(2, 0, 3, false) == 1 && asked(5, 28, 3, true) == 1, "asked: a soul, on the ground and in the air: the donor's");
  CHECK(asked(2, 0, 5, false) == 0 && asked(3, 1, 4, true) == 0, "asked: a class whose group is off: refused, nothing paid");
  CHECK(asked(2, 0, 2, false) == -1 && asked(2, 0, 6, false) == -1, "asked: the host's own class, and one of no group: the module's own rules");
  CHECK(asked(0, 0, 3, false) == -1 && asked(1, 0, 3, false) == -1 && asked(6, 0, 3, false) == -1 && asked(2, 0, 0, false) == -1,
        "asked: weapon kinds, no kind, no class: the module's own rules");
  for (const auto& g : chg::kGroups)
    if (g.start == chg::GroupStart::casts)
      for (uint32_t i = 0; i < 32; i++) {
        const bool spell = !strcmp(g.donor, "charlotte"), dark = !strcmp(g.donor, "alucard"), beast = !strcmp(g.donor, "maria");
        const bool air_ok = spell ? i != 1 && i != 3 && i != 17 : dark ? i == 1 || i == 3 : beast ? i != 4 : true;
        const castroute::Donor there{g.cast_class, {}, {}};
        if (castroute::ask(there, g.air_only, g.air, g.nair, i, true) != (air_ok ? 1 : 0) ||
            castroute::ask(there, g.air_only, g.air, g.nair, i, false) != 1 || castroute::ask({}, g.air_only, g.air, g.nair, i, false) != 0)
          CHECK(false, "asked: a donor's own rule for the air");
      }

  // 4. other players on this image: a ctrl that isn't the engine's, and an object that is in no slot
  g_bind.erase(CTRL), cast(2, 3), state_word(23, 0);
  CHECK(ran(H23, 0, OBJ23), "a player who is no mod character: the module's own code");
  g_bind[CTRL] = RC;
  memcpy(B + OBJ23 + 0x80, B + OBJ23, 0x40), g_ran.clear(), game_calls(get(H23), OBJ23 + 0x80);
  CHECK(ran(H23, 0, OBJ23 + 0x80), "an object that is in neither slot: the module's own code");

  // 5. the player object goes away; the next one at its addresses is set up again
  cast(2, 3), state_word(23, 0);
  CHECK(ran(S23, 0, sd.obj[0]), "(a cast runs)");
  charhost_player_gone(CTRL + 4), g_ran.clear(), state_word(23, 1);
  CHECK(ran(S23, 1, sd.obj[0]), "another ctrl goes away: nothing changes");
  charhost_player_gone(0), charhost_player_gone(CTRL), g_ran.clear(), state_word(23, 1);
  CHECK(ran(H23, 1, OBJ23) && !rec_of(CTRL)->cast.any(), "its ctrl goes away: no donor any more");
  cast(2, 3), state_word(23, 0);
  CHECK(ran(H23, 0, OBJ23), "nor at the next enter");
  cast_world(3), g_logtext.clear(), g_calls.clear();
  CHECK(before() == RC && rec_of(CTRL)->cast.d[1].cls == 3 && has("soma souls on") && rec_of(CTRL)->cast.on == -1, "the next player object: donors again");
  CHECK(rec_of(CTRL)->cast.d[1].obj[0] == sd.obj[0], "in the same memory, nothing new taken");
  cast(2, 3), state_word(23, 0);
  CHECK(ran(S23, 0, sd.obj[0]) && has("cast runs"), "and it casts");
  for (int i = 0; i < 50; i++) before();
  CHECK(rec_of(CTRL)->cast.on == 1, "updates without a set-up leave the running cast alone");

  // 6. the next stage: the host's module at its place again with new rows, the character without casts first
  new_stage(), unload();
  for (uint32_t vt : {H23, H25})
    for (int w = 0; w < 3; w++) t_set(get(vt + 4 * w), (void*)&cast_recorder);
  g_bind[CTRL] = RD, cast_world(4), before();
  cast(2, 3), state_word(23, 0);
  CHECK(ran(H23, 0, OBJ23) && !cast_routed(H23), "after the module's unload: a character without casts, no route");
  new_stage(), g_bind[CTRL] = RC, cast_world(5), before();
  cast(2, 3), state_word(23, 0);
  CHECK(ran(S23, 0, sd.obj[0]) && cast_routed(H23), "a character with casts: routed again");
  new_stage(), g_bind[CTRL] = RD, cast_world(6), before();
  cast(2, 3), state_word(23, 0), state_word(25, 1);
  CHECK(g_ran.size() == 2 && g_ran[0].fn == get(H23) && g_ran[0].r3 == OBJ23 && g_ran[1].fn == get(H25 + 4) && g_ran[1].r3 == OBJ25,
        "a character without casts on an image whose functions are answered: the host's own code on its own object");

  // 7. the host's 23 isn't its module's: no route, groups off
  new_stage(), unload(), g_bind[CTRL] = RC, cast_world(7), put(OBJ23, H25), g_logtext.clear();
  before();
  CHECK(has("soma souls off: host simon's state 23 object has vtable") && !rec_of(CTRL)->cast.any(), "a foreign object in slot 23: groups off");

  // 8. the title update's code of the donor: its constructor is found at its new place
  chg::g_donor[dsoma] = {};
  image_in("soma_tu2_image.bin", SOMA, chg::kTemplates[dsoma].alloc_word_rva, FN_ALLOC);
  unload(), new_stage(), cast_world(8), g_logtext.clear(), g_calls.clear();
  for (uint32_t vt : {H23, H25})
    for (int w = 0; w < 3; w++) t_set(get(vt + 4 * w), (void*)&cast_recorder);
  before();
  CHECK(has("soma souls on") && has("TU2 code") && count_calls(SOMA + chg::kBaseTu2[0].ctor.rva) == 2 && !strcmp(chg::kTemplates[chg::kBaseTu2[0].tmpl].name, "soma"),
        "Soma with the title update: built by its own constructor");
  test_casts_step4();
}

// 9. Step 4 (CAST_ROUTER_PLAN.md 3.4, 3.5): Shanoa's glyphs with Magnes on Simon's frame (her title update's image), her and
// Soma's TryHurt for hurt_react, states forced during a cast, an enter inside a donor's update, a mod changed after the set-up
static void test_casts_step4() {
  const int dsha = chg::template_index("shanoa");
  const auto* shm = chg::borrow_module("shanoa");
  int tu2 = -1;
  for (int k = 0; k < chg::kNumBaseTu2; k++)
    if (chg::kBaseTu2[k].tmpl == dsha) tu2 = k;
  CHECK(shm && shm->image_base == SHANOA && tu2 >= 0, "Shanoa's place and title update");
  if (!shm || tu2 < 0) return;
  unload(), new_stage(), g_bind[CTRL] = RE, cast_world(9), g_logtext.clear(), g_calls.clear();
  for (uint32_t vt : {H23, H25})
    for (int w = 0; w < 3; w++) t_set(get(vt + 4 * w), (void*)&cast_recorder);
  for (int st : {23, 25, 37, 38})   // (her code in the function table: 37 and 38 are Magnes' borrowed moves)
    for (int w = 0; w < 3; w++) t_set(get(SHANOA + chg::borrow_state(*shm, st)->vtable_rva + 4 * w), (void*)&cast_recorder);
  const auto* sm = chg::borrow_module("soma");
  for (int st : {23, 25})   // (Soma's title update's code since section 8)
    for (int w = 0; w < 3; w++) t_set(get(SOMA + chg::borrow_state(*sm, st)->vtable_rva + 4 * w), (void*)&cast_recorder);
  CHECK(before() == RE, "ella: set up");
  const chg::HostPlayer* hp = rec_of(CTRL);
  CHECK(hp, "ella: a record");
  if (!hp) return;
  const castroute::Donor gd = hp->cast.d[0], sd = hp->cast.d[2];
  int pull = 0;   // (the host state Magnes' 37 got: its borrow's line)
  const size_t at = g_logtext.find("shanoa state 37 in slot ");
  if (at != std::string::npos) pull = atoi(g_logtext.c_str() + at + strlen("shanoa state 37 in slot "));
  CHECK(pull >= 37 && pull <= 52 && has("shanoa glyphs on (item class 6)") && has("soma souls on (item class 3)"), "ella: glyphs and souls on, 37 borrowed");
  CHECK(gd.cls == 6 && gd.base == SHANOA && gd.hurt_ret == SHANOA + chg::kBaseTu2[tu2].tryhurt.rva + 0x58 && gd.nremap == 1 &&
            gd.remap[0].from == 37 && gd.remap[0].to == pull,
        "glyphs: her image, her TryHurt's return, her 37 -> the slot Magnes got (one remap for both places)");
  CHECK(charhost_has_group(RE, "shanoa", "glyphs") && charhost_has_group(RE, "soma", "souls") && !charhost_has_group(RE, "alucard", "dark_magic") &&
            charhost_has_group(RC, "alucard", "dark_magic") && !charhost_has_group(RD, "alucard", "dark_magic") &&
            !charhost_has_group(RE, "shanoa", nullptr) && !charhost_has_group(9999, "alucard", "dark_magic"),
        "the groups a character has (the held Hellfire's level asks for dark_magic)");
  CHECK(sd.cls == 3 && sd.base == SOMA && sd.hurt_ret == SOMA + chg::kBaseTu2[0].tryhurt.rva + 0x58 && !sd.nremap, "souls: no remap");
  char line[96];
  snprintf(line, sizeof line, "shanoa's setState(37) asks for state %d", pull);
  CHECK(has(line) && has("casts: seat 303: 1 remap(s) through the setState thunk") && has("hurt_react on"),
        "the set-up's lines; the setState thunk installed");
  const uint32_t stock = chg::g_seat[bh::seat_ix(RE)].setstate_stock;
  CHECK(stock == IMG + 0x14690, "the setState word's stock function");
  const auto ask = [&](uint32_t st, uint32_t lr, uint32_t cur) {
    put(CTRL + 572, cur), put(CTRL + 580, 0), put(CTRL + 692, 0), g_calls.clear();
    setstate_lr(st, lr);
    return count_calls(stock) == 1 ? last_stock_state(stock) : count_calls(stock) ? 0xFFFFFFFF : 0;
  };
  // the return-address remap and "already there" (3.5)
  g_logtext.clear();
  CHECK(ask(37, SHANOA + 0x11D80, 23) == (uint32_t)pull, "her glyph's setState(37) in 23: the slot Magnes got");
  snprintf(line, sizeof line, "a donor's setState(37) in state 23 asks for %d (logged once)", pull);
  CHECK(has(line), "its line");
  CHECK(ask(37, SHANOA + 0x11D80, 15) == (uint32_t)pull && ask(37, SHANOA + 0x8FFFC, 16) == (uint32_t)pull, "in the air too, from anywhere in her image");
  CHECK(ask(37, SHANOA + 0x11D80, (uint32_t)pull) == 0, "already in that slot: dropped (no restart of the pull)");
  CHECK(ask(37, IMG + 0x11D80, 23) == 37 && ask(37, IMG + 0x11D80, (uint32_t)pull) == 37, "the host's own 37: untouched");
  CHECK(ask(37, SOMA + 0x11D80, 23) == 37, "another donor's code (souls: no remap): untouched");
  CHECK(ask(38, SHANOA + 0x11D80, 23) == 38 && ask(37, SHANOA + 0x90000, 23) == 37 && ask(37, SHANOA - 4, 23) == 37,
        "a state she has no remap for, or an address outside her image: untouched");
  put(CTRL + 556, 0);
  CHECK(ask(37, SHANOA + 0x11D80, 23) == (uint32_t)pull, "a remote copy: the same (its donor code asks the same)");
  put(CTRL + 556, 1);
  // her TryHurt and Soma's for hurt_react (3.4: hurt in the donor's update on the ground)
  const auto hurt = [&](uint32_t lr) {
    put(CTRL + 572, 23), put(CTRL + 580, 0), put(CTRL + 692, 3), g_calls.clear();
    setstate_lr(27, lr);
    return count_calls(stock) == 1 ? last_stock_state(stock) : 0xFFFFFFFF;
  };
  g_logtext.clear();
  CHECK(hurt(gd.hurt_ret) == 29 && has("hurt_react: setState(27) from TryHurt (lr 8325A848 = a cast donor's TryHurt + 0x58)"),
        "her TryHurt's call: the mod's reaction, one line naming it");
  CHECK(hurt(sd.hurt_ret) == 29 && hurt(0x835BC7B8) == 29, "Soma's TryHurt, and the host's own: the same");
  CHECK(get(CTRL + 692) == 0, "the hit is answered: its kind is taken");
  CHECK(hurt(gd.hurt_ret + 4) == 27 && hurt(SHANOA + chg::kTemplates[dsha].tryhurt.rva + 0x58) == 27,
        "another address in her image, her plain code's TryHurt (her image is the title update's): the native reaction");
  put(CTRL + 556, 0);
  CHECK(hurt(gd.hurt_ret) == 27, "a remote copy: passes through");
  put(CTRL + 556, 1), put(CTRL + 692, 0);

  // states forced during a cast (3.4): the running state's reset (word 4) first
  const uint32_t reset23 = get(H23 + 16), OBJ16 = 0x10005400, VT16 = 0x10005480, RESET16 = 0x82300010;
  memset(B + OBJ16, 0, 0xC0), put(OBJ16, VT16), put(OBJ16 + 4, CTRL), put(VT16 + 16, RESET16), put(CTRL + 92 + 4 * 16, OBJ16);
  uint64_t cx[64] = {};
  const auto forced = [&](uint32_t cur, uint32_t kind, uint32_t next) {
    put(CTRL + 572, cur), put(CTRL + 608, kind), put(CTRL + 580, next), g_calls.clear();
    bh::char_forced_mark(ENT);   // (what hod.set_state does)
    charhost_forced(cx, B, ENT);
    return count_calls(reset23) * 10 + count_calls(RESET16);
  };
  g_logtext.clear();
  CHECK(forced(23, 3, 1) == 10 && get(CTRL + 580) == 1, "a script's state in a ground cast: 23's reset, the state kept");
  CHECK(has("state 1 forced during a cast (kind 3): state 23's reset first"), "its line");
  g_calls.clear(), charhost_forced(cx, B, ENT);
  CHECK(!count_calls(reset23), "the mark is taken: once");
  CHECK(forced(16, 4, 1) == 1, "in an air cast: the air state's reset (its own word 4)");
  CHECK(forced(23, 6, 1) == 0 && forced(23, 0, 1) == 0 && forced(1, 1, 37) == 0, "no cast (kind 6), a weapon swing: none");
  CHECK(forced(23, 3, 23) == 0 && forced(23, 3, 0) == 0, "no change of state asked: none");
  put(CTRL + 572, 23), put(CTRL + 608, 3), put(CTRL + 580, 1), g_calls.clear(), charhost_forced(cx, B, ENT);
  CHECK(!count_calls(reset23), "no script's mark: none (the game's own changes reset themselves)");
  put(CTRL + 572, 23), put(CTRL + 608, 3), put(CTRL + 580, 53), g_calls.clear();
  before();
  CHECK(get(CTRL + 580) == 1 && count_calls(reset23) == 1, "native_off action_53's redirect in a cast: 23's reset, then idle");
  put(CTRL + 572, 23), put(CTRL + 608, 6), put(CTRL + 580, 53), g_calls.clear();
  before();
  CHECK(get(CTRL + 580) == 1 && !count_calls(reset23), "the redirect without a cast: no reset");
  put(CTRL + 608, 6), put(CTRL + 580, 0), put(CTRL + 572, 1);

  // an enter inside a donor's update (the outer call's end must not copy its old fields over the new cast's)
  const auto cast = [](uint32_t kind, uint32_t cls) { put(CTRL + 608, kind), put(CTRL + 316, cls), g_ran.clear(), g_logtext.clear(); };
  put(CTRL + 572, 23), cast(2, 3), state_word(23, 0);
  CHECK(g_ran.size() == 1 && g_ran[0].fn == get(sd.vt[0]) && rec_of(CTRL)->cast.on == 2, "(Soma's soul runs)");
  g_nest_fn = get(sd.vt[0] + 4), g_nest_cls = 2, g_leave = 0x100, g_ran.clear();
  state_word(23, 1);
  g_leave = 0;
  CHECK(g_ran.size() == 2 && g_ran[1].fn == get(H23) && g_ran[1].r3 == OBJ23 && rec_of(CTRL)->cast.on == -1,
        "inside Soma's update the host's 23 is entered again for class 2: the host's own enter");
  CHECK(get(OBJ23 + 20) == 0x500 && get(OBJ23 + 36) == 0x501, "the host's object keeps what the inner enter left, not Soma's old fields");
  g_ran.clear(), cast(2, 3), state_word(23, 0), g_leave = 0x100, state_word(23, 1), g_leave = 0;
  CHECK(get(OBJ23 + 20) == 0x100 && get(OBJ23 + 36) == 0x101, "without a nested enter: the donor's fields come back as before");

  // the mod changed after the set-up (no set-up since): entry 112 and the router agree, the host casts its own
  static chg::HostPlayer keep[chg::kMaxHostPlayers];   // (static: the seats are many)
  static chg::SeatClone seats[bh::kHostSeats];
  memcpy((void*)keep, (const void*)chg::g_hp, sizeof keep), memcpy((void*)seats, (const void*)chg::g_seat, sizeof seats);
  write_text(g_root + "\\behaviour\\casts\\characters.json", cast_chars(false));
  load("casts");
  memcpy((void*)chg::g_hp, (const void*)keep, sizeof keep), memcpy((void*)chg::g_seat, (const void*)seats, sizeof seats);
  CHECK(rec_of(CTRL) && rec_of(CTRL)->cast.d[2].cls == 3 && charhost_cast_ask(B, CTRL, 2, 0, 3, false) == -1,
        "(souls gone from the data; the record still has its donor; entry 112: the module's own rules)");
  cast(2, 3), state_word(23, 0);
  CHECK(g_ran.size() == 1 && g_ran[0].fn == get(H23) && g_ran[0].r3 == OBJ23 && rec_of(CTRL)->cast.on == -1 &&
            has("class 3's cast group is no longer the character's: its own cast"),
        "the enter: the host's own, one line");
  g_ran.clear(), state_word(23, 1);
  CHECK(g_ran.size() == 1 && g_ran[0].fn == get(H23 + 4), "and its update");
  cast(2, 6), state_word(23, 0);
  CHECK(g_ran.size() == 1 && g_ran[0].fn == get(gd.vt[0]) && g_ran[0].r3 == gd.obj[0], "a group still there (glyphs): her enter");
  write_text(g_root + "\\behaviour\\casts\\characters.json", cast_chars(true));

  // a character without cast groups: no reset of its own states
  load("casts");
  new_stage(), g_bind[CTRL] = RD, cast_world(10), before();
  CHECK(rec_of(CTRL) && !rec_of(CTRL)->cast.any(), "(dora: no donors)");
  CHECK(forced(23, 3, 1) == 0, "dora: a script's state in her own cast: no reset (as before)");

  // the glyphs' remap alone (no hurt rule, no held rule, no borrowed move's remap): the setState thunk still goes in
  write_text(g_root + "\\behaviour\\casts\\characters.json", cast_chars(true, false));
  load("casts");
  unload(), new_stage(), g_bind[CTRL] = RE, cast_world(11);
  for (uint32_t vt : {H23, H25})
    for (int w = 0; w < 3; w++) t_set(get(vt + 4 * w), (void*)&cast_recorder);
  g_logtext.clear();
  CHECK(before() == RE && has("setState rules: 0 held, hurt_react off, setState word") &&
            has("casts: seat 303: 1 remap(s) through the setState thunk"),
        "a cast group's remap alone installs the setState thunk");
  CHECK(chg::g_seat[bh::seat_ix(RE)].setstate_stock == stock && ask(37, SHANOA + 0x11D80, 23) == (uint32_t)pull &&
            ask(37, SHANOA + 0x11D80, (uint32_t)pull) == 0 && ask(37, IMG + 0x11D80, 23) == 37,
        "and it remaps, drops, leaves the host's own");
  write_text(g_root + "\\behaviour\\casts\\characters.json", cast_chars(true));
}
