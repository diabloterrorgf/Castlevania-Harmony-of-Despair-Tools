// test_charmech.inc: charhost_mech.h offline (T-charmods-mix-mechanics; included by test_charhost.cpp). A Simon host in
// seat 13 with borrowed groups; the ctrl entries and the exe functions the triggers call are stubs that record.
static const uint32_t MF = 0x82200000;   // (stub of ctrl vtable entry e: MF + 4e)
struct MechWorld {
  bool held, hurt, entry142, caps265;
  double mp;
  uint32_t cost;                 // what the exe's item cost gives
  uint32_t set_state;            // the last setState (0: none)
  double paid;                   // the last entry 37's f1
  uint32_t cost_set[4];          // entry 139's r4-r7
  int resets, component, taken;  // component: -1 no call, 0 off, 1 on; taken: entry 138's r4 (-1: none)
  double tx, ty;
  uint32_t asked_type, asked_index;
};
static MechWorld g_mw;
static bool mech_fake(uint32_t fn, const uint64_t* args, int n, uint64_t* ret, const double* f1, double* f1_out) {
  if (fn == 0x823CA298) {
    g_mw.asked_type = (uint32_t)args[0], g_mw.asked_index = (uint32_t)args[1];
    return *ret = 0xABCD0000u | g_mw.cost, true;   // (a u16: the high half is noise)
  }
  if (fn == 0x82464870) return g_mw.component = (int)args[2], true;
  if (fn == MF + 0x1000) return g_mw.resets++, true;   // (the running state's word 4)
  if (fn < MF || fn >= MF + 4 * 300) return false;
  switch ((fn - MF) / 4) {
    case 36: *f1_out = g_mw.mp; return true;
    case 37: g_mw.paid = f1 ? *f1 : 0; return true;
    case 39: *ret = 0xFF00 | g_mw.hurt; return true;   // (a yes / no answer is the low byte)
    case 42: *ret = 0xFF00 | g_mw.held; return true;
    case 86: g_mw.set_state = (uint32_t)args[1], put((uint32_t)args[0] + 580, (uint32_t)args[1]); return true;
    case 139:
      for (int i = 0; i < 4; i++) g_mw.cost_set[i] = i + 1 < n ? (uint32_t)args[i + 1] : 0xDEAD;
      put((uint32_t)args[0] + 764, (uint32_t)args[3]);
      return true;
    case 142: *ret = g_mw.entry142; return true;
    case 164: putf((uint32_t)args[1], -10), putf((uint32_t)args[2], -20), putf((uint32_t)args[3], 10), putf((uint32_t)args[4], 0);
      return true;
    case 265: *ret = g_mw.caps265; return true;
  }
  return true;
}
static bool mech_call_ex(void*, uint8_t*, uint32_t fn, const uint64_t* args, int, uint64_t*, const double* f1, const double* f2,
                         const hub::FrameByte*, int) {
  if (fn != MF + 4 * 138) return false;
  g_mw.taken = (int)args[1], g_mw.tx = *f1, g_mw.ty = *f2;
  return true;
}
static void mech_load(const char* borrow, const char* mech, const char* more = "", const char* host = "simon") {
  std::string d = g_root + "\\behaviour\\mech";
  CreateDirectoryA(d.c_str(), nullptr);
  write_text(d + "\\behaviour.txt", std::string("api 1\nlua main\ndata characters\ncharacter b 13 ") + host + "\n");
  write_text(d + "\\main.lua", "");
  write_text(d + "\\characters.json", std::string("{\"b\": {\"host\": \"") + host + "\", \"borrow\": [" + borrow + "], \"mechanics\": [" +
                                          mech + "]" + more + "}}");
  load("mech");
}
// The groups' set-up with the borrows in `filled` in their slots, put in the player's record
static void mech_up(uint32_t filled) {
  chg::g_hp[0] = chg::HostPlayer{};
  chg::g_hp[0].entity = ENT, chg::g_hp[0].ctrl = CTRL, chg::g_hp[0].seat = 13;
  g_logtext.clear();
  chg::mech_setup(13, *bh::char_seat_template(13), filled, chg::g_hp[0].mech);
}
// One look at the triggers in state st (next: one already asked for); the state it started, 0 for none
static uint32_t mech_go(int st, uint32_t held, uint32_t pressed, int next = 0) {
  uint64_t ctx[64] = {};
  g_mw.set_state = 0, g_mw.paid = 0, g_mw.resets = 0, g_mw.component = -1, g_mw.taken = -1;
  put(CTRL + 572, (uint32_t)st), put(CTRL + 580, (uint32_t)next);
  chg::mech_triggers(ctx, B, ENT, CTRL, held, pressed);
  return g_mw.set_state;
}
#define MOVE(n, from, st) "{\"name\": \"" n "\", \"from\": \"" from "\", \"state\": " #st "}"
#define GROUP(from, g) "{\"from\": \"" from "\", \"group\": \"" g "\"}"
static const uint32_t S15 = 1u << 15, S14 = 1u << 14, S13 = 1u << 13;   // (Simon's slots 15, 14, 13 = states 52, 51, 50)

static void test_mechanics() {
  world(true);
  // a vtable of stubs for the ctrl; every state object's word 4 is the reset stub
  const uint32_t VT = 0x10006000, SVT = VT + 4 * 300, OBJ = SVT + 0x40, LIST = OBJ + 0x20;
  for (int e = 0; e < 300; e++) put(VT + 4 * e, MF + 4 * e);
  put(VT + 4 * 144, IMG + 0x11150);   // (the id stub: seat 13)
  put(SVT + 16, MF + 0x1000), put(OBJ, SVT), put(OBJ + 4, CTRL);
  const uint32_t stock_vt = get(CTRL);
  put(CTRL, VT);
  for (int s = 1; s < 54; s++) put(CTRL + 92 + 4 * s, OBJ);
  g_mw = MechWorld{};
  g_mw.mp = 100, g_mw.cost = 30;
  B[CTRL + 596] = 1, put(CTRL + 692, 0);

  // ---- press: Charlotte's charge
  const char* charge = MOVE("c1", "charlotte", 37) ", " MOVE("c2", "charlotte", 38) ", " MOVE("c3", "charlotte", 39);
  mech_load(charge, GROUP("charlotte", "charge"));
  CHECK(has("behaviour: 1 of 1 mods loaded"), "charge: the mod loads");
  mech_up(S15 | S14 | S13);
  chg::MechRun& r = chg::g_hp[0].mech[0];
  CHECK(r.group1 && r.to[0] == 52 && r.to[1] == 51 && r.to[2] == 50 && has("charlotte charge on"),
        "charge: its three targets are the host slots of donor 37-39");
  CHECK(mech_go(1, 0, 0x100) == 52 && g_mw.resets == 1 && g_mw.paid == -30, "pressed on the ground: reset, setState, MP paid");
  CHECK(g_mw.asked_type == 15 && g_mw.asked_index == 1 && g_mw.cost_set[0] == 15 && g_mw.cost_set[1] == 1 &&
            g_mw.cost_set[2] == 30 && g_mw.cost_set[3] == 0 && get(CTRL + 764) == 30,
        "its cost: the exe's for item (15, 1), set through entry 139");
  CHECK(mech_go(7, 0, 0x100) == 51 && mech_go(11, 0, 0x100) == 50, "crouching: 38's slot; in the air: 39's");
  CHECK(!mech_go(1, 0x100, 0) && !mech_go(1, 0x80, 0x80), "held only, or another button: nothing");
  CHECK(!mech_go(10, 0, 0x100) && !mech_go(23, 0, 0x100) && !mech_go(52, 0, 0x100), "from a state the donor doesn't: nothing");
  CHECK(mech_go(10, 0, 0x100, 1) == 52 && !mech_go(1, 0, 0x100, 23), "a next state asked for already counts as the state");
  g_mw.mp = 29;
  CHECK(!mech_go(1, 0, 0x100) && g_mw.resets == 0, "too little MP: nothing, no reset");
  g_mw.mp = 30;
  CHECK(mech_go(1, 0, 0x100) == 52, "exactly its cost: enough");
  g_mw.held = true;
  CHECK(!mech_go(1, 0, 0x100), "entry 42 says yes: nothing");
  g_mw.held = false, g_mw.hurt = true;
  CHECK(!mech_go(1, 0, 0x100), "entry 39 says yes: nothing");
  g_mw.hurt = false, put(CTRL + 692, 3);
  CHECK(!mech_go(1, 0, 0x100), "a hit taken (ctrl+692): nothing");
  put(CTRL + 692, 0), B[CTRL + 596] = 0;
  CHECK(!mech_go(1, 0, 0x100) && !mech_go(11, 0, 0x100) && mech_go(7, 0, 0x100) == 51,
        "ctrl+596 clear: not on the ground or in the air; crouching doesn't look at it");
  B[CTRL + 596] = 1;
  mech_up(S15 | S14);
  CHECK(!chg::g_hp[0].mech[0].group1 && has("charlotte charge off: charlotte state 39 is in no slot") && !mech_go(1, 0, 0x100),
        "a borrow refused at the set-up: the group is off, one line says why");
  // the capability bits and the state Charlotte's landing writes itself
  uint32_t on = 0, off = 0;
  charhost_caps(13, &on, &off);
  CHECK(on == 0x10 && off == 0, "caps: charge needs 0x10");
  charhost_caps(14, &on, &off);
  CHECK(!on && !off, "caps: a seat with no character has none");
  // Soma's own guardians: a group like any other in OpenHoD (his state 39 keeps its code: the slots' objects are claims)
  mech_load("", "", "", "soma");
  charhost_caps(13, &on, &off);
#ifdef HOD_FORK_HOST
  CHECK(!on && !off && !bh::char_off_groups(13) && !bh::char_off_groups(13, false), "Soma's template: his guardians stay on");
#else
  CHECK(!on && off == 0x80 && bh::char_off_groups(13) == 1 && bh::char_off_groups(13, false) == 1, "Soma's template outside OpenHoD: his guardians are always off");
#endif
  mech_load("", "", ", \"native_off\": [\"guardian\"]", "soma");
  charhost_caps(13, &on, &off);
  CHECK(!on && off == 0x80 && bh::char_off_groups(13, false) == 1, "... unless the mod turns them off");

  mech_load(MOVE("c1", "charlotte", 37) ", " MOVE("c2", "charlotte", 38) ", {\"name\": \"c3\", \"from\": \"charlotte\", "
            "\"state\": 39, \"remap\": {\"37\": \"c1\"}}", GROUP("charlotte", "charge") ", " GROUP("julius", "whip_alt"));
  charhost_caps(13, &on, &off);
  CHECK(on == 0x210 && !off, "caps: two groups' bits together");
  put(CTRL + 572, 50);
  CHECK(charhost_written_state(B, CTRL, 37) == 52, "her landing's written 37, from 39's slot: the slot of her 37");
  put(CTRL + 572, 1);
  CHECK(charhost_written_state(B, CTRL, 37) == 37 && charhost_written_state(B, 0, 37) == 37, "elsewhere: as written");

  // ---- press with an entry that must agree, one target for every place: Alucard's mist
  mech_load(MOVE("m1", "alucard", 37) ", " MOVE("m2", "alucard", 38), GROUP("alucard", "mist"));
  mech_up(S15 | S14);
  CHECK(!mech_go(1, 0, 0x100), "mist: entry 142 says no: nothing");
  g_mw.entry142 = true;
  CHECK(mech_go(1, 0, 0x100) == 52 && g_mw.asked_index == 0 && mech_go(11, 0, 0x100) == 52 && mech_go(22, 0, 0x100) == 52,
        "mist: from the ground and the air, item (15, 0)");
  // ---- press with no known cost: Maria's beasts
  mech_load(MOVE("b1", "maria", 38) ", " MOVE("b2", "maria", 39), GROUP("maria", "beasts"));
  mech_up(S15 | S14);
  put(CTRL + 764, 77), g_mw.mp = 0;
  CHECK(mech_go(1, 0, 0x100) == 52 && g_mw.paid == 0 && get(CTRL + 764) == 77 && mech_go(11, 0, 0x100) == 51,
        "beasts: no cost known, none paid or set");

  // ---- magnet: Shanoa's Magnes
  mech_load(MOVE("g1", "shanoa", 37) ", " MOVE("g2", "shanoa", 38), GROUP("shanoa", "magnes"));
  mech_up(S15 | S14);
  put(ENT + 2528, LIST);
  putf(BODY + 328, 100), putf(BODY + 332, 200);   // (the anchor, entry 164's box: its middle is 10 above the body)
  put(CTRL + 532, 5), putf(CTRL + 536, 140), putf(CTRL + 540, 190);
  CHECK(mech_go(1, 0x100, 0) == 52 && g_mw.component == 1 && g_mw.taken == 5 && g_mw.tx == 140 && g_mw.ty == 190 && !g_mw.resets,
        "magnes: held near a point: its effect on, the point taken, 37's slot entered without a reset");
  CHECK(chg::g_hp[0].mech[0].component_on, "magnes: the effect is remembered");
  CHECK(!mech_go(1, 0, 0) && g_mw.component == 0 && !chg::g_hp[0].mech[0].component_on, "magnes: let go: the effect off");
  CHECK(!mech_go(1, 0, 0) && g_mw.component == -1, "magnes: not held, effect off already: no call");
  putf(CTRL + 536, 165);
  CHECK(!mech_go(1, 0x100, 0) && g_mw.component == 1 && g_mw.taken == -1 && get(CTRL + 544) == 0xFFFFFFFFu,
        "magnes: 65 away: the effect only");
  putf(CTRL + 536, 164);
  CHECK(mech_go(1, 0x100, 0) == 52, "magnes: 64 away is near enough");
  putf(CTRL + 536, -1);
  CHECK(!mech_go(1, 0x100, 0), "magnes: no point in range (a negative place)");
  putf(CTRL + 536, 140);
  CHECK(!mech_go(1, 0x100, 0, 2), "magnes: a state already asked for: nothing (entry 241)");
  CHECK(mech_go(51, 0x100, 0) == 52 && !mech_go(38, 0x100, 0) && mech_go(23, 0x100, 0) == 52,
        "magnes: from the donor's own 38 in its host slot, not from the host's own 38; from 23 too, as her attacks do");
  g_mw.hurt = true;
  CHECK(!mech_go(1, 0x100, 0), "magnes: entry 39 says yes: nothing");
  g_mw.hurt = false;

  // ---- guardian: Soma's poses
  mech_load(MOVE("p1", "soma", 38) ", " MOVE("p2", "soma", 39), GROUP("soma", "guardian"));
  mech_up(S15 | S14);
  put(CTRL + 756, 6), put(CTRL + 760, 36), put(CTRL + 764, 60), putf(CTRL + 564, 0.5f), put(CTRL + 308, 0), g_mw.mp = 30;
  CHECK(mech_go(1, 0x100, 0) == 51 && g_mw.resets == 1 && g_mw.paid == -30, "guardian: soul 36 on the ground: 39's slot, its cost for the frame");
  put(CTRL + 308, 2);
  CHECK(!mech_go(11, 0x100, 0), "guardian: soul 36 in the air: no pose");
  put(CTRL + 760, 47);
  CHECK(mech_go(11, 0x100, 0) == 52 && g_mw.resets == 0, "guardian: soul 47 in the air: 38's slot, no reset");
  put(CTRL + 604, 0), put(CTRL + 608, 6);
  CHECK(mech_go(11, 0x100, 0) == 52 && g_mw.resets == 1, "guardian: soul 47, an attack asked for but not begun: the reset first");
  put(CTRL + 608, 0);
  CHECK(mech_go(11, 0x100, 0) == 52 && g_mw.resets == 0, "guardian: soul 47, the attack has begun: no reset");
  put(CTRL + 604, 6), put(CTRL + 608, 6), put(CTRL + 760, 67);
  CHECK(mech_go(11, 0x100, 0) == 52 && g_mw.resets == 0, "guardian: soul 67 in the air: 38's slot too, no reset");
  put(CTRL + 604, 2);
  CHECK(mech_go(11, 0x100, 0) == 52 && g_mw.resets == 1, "guardian: soul 67, an attack asked for but not begun: the reset first");
  put(CTRL + 308, 0);
  CHECK(!mech_go(1, 0x100, 0), "guardian: soul 67 on the ground: no pose");
  put(CTRL + 308, 2), put(CTRL + 604, 6), put(CTRL + 760, 47);
  put(CTRL + 764, 1), g_mw.mp = 0.75;
  CHECK(!mech_go(11, 0x100, 0), "guardian: at least 1 MP is needed");
  g_mw.mp = 30, put(CTRL + 756, 3);
  CHECK(!mech_go(11, 0x100, 0), "guardian: no soul in the slot: nothing");
  put(CTRL + 756, 6), put(CTRL + 760, 12);
  CHECK(!mech_go(11, 0x100, 0), "guardian: a soul without a pose: nothing");
  put(CTRL + 760, 47);
  CHECK(!mech_go(11, 0, 0x100), "guardian: pressed but not held: nothing");

  // ---- command: weapon skills and martial arts (no trigger here: OpenHoD's command step asks for the rows)
  g_mw.mp = 100, g_mw.held = g_mw.hurt = false;
  mech_load(MOVE("a1", "jonathan", 40) ", " MOVE("a2", "alucard", 39) ", " MOVE("a3", "maria", 37),
            GROUP("jonathan", "jonathan_uppercut") ", " GROUP("maria", "guardian_knuckle") ", " GROUP("alucard", "alucard_skills"));
  CHECK(has("behaviour: 1 of 1 mods loaded"), "commands: the mod loads");
  mech_up(S15 | S14 | S13);
  charcmd::Row row[8] = {};
  CHECK(charhost_commands(B, CTRL, row, 8) == 3 && charhost_commands(B, CTRL, row, 2) == 2 && charhost_commands(B, CTRL + 4, row, 8) == 0 &&
            charhost_commands(B, 0, row, 8) == 0, "commands: three rows for this ctrl, none for another");
  charhost_commands(B, CTRL, row, 8);
  CHECK(row[0].kind == 10 && row[0].art == 0 && row[0].to == 52 && row[0].input[0] == 0x40 && row[0].input[1] == 4 &&
            row[0].input[2] == 8 && row[0].input[3] == 0, "commands: Jonathan's Uppercut, down up Y, into the slot of his 40");
  CHECK(row[1].kind == 10 && row[1].art == 3 && row[1].to == 50 && row[1].input[4] == 4 && row[1].input[5] == 0,
        "commands: Guardian Knuckle is art 3, five tokens, the slot of Maria's 37");
  CHECK(row[2].kind == 9 && row[2].to == 51 && row[2].skills == 0x1FFFFC0 && row[2].input[0] == 0x60 && row[2].input[2] == 0xA,
        "commands: Alucard's weapon skills 6-24, X or Y");
  charhost_caps(13, &on, &off);
  CHECK(on == 1 && !off, "commands: the bit that lets the exe's command step run");
  CHECK(!mech_go(1, 0x160, 0x160), "commands: no button of ours starts one");
  mech_up(S15 | S13);
  CHECK(charhost_commands(B, CTRL, row, 8) == 2 && row[0].to == 52 && row[1].to == 50 && has("alucard alucard_skills off"),
        "commands: a borrow refused at the set-up: its row is gone, the others stay");
  // the same player and ctrl addresses, given to the game's own Soma in the next stage: the old record is still there
  const uint32_t idw = get(VT + 4 * 144), other = SVT + 0x20;
  put(other, 0x38600001), put(other + 4, 0x4E800020), put(VT + 4 * 144, other);   // (li r3,1; blr)
  CHECK(chg::character_id(B, CTRL) == 1 && charhost_commands(B, CTRL, row, 8) == 0, "commands: an official character at an old player's addresses: none");
  put(VT + 4 * 144, idw);
  CHECK(charhost_commands(B, CTRL, row, 8) == 2, "commands: its own character again: its rows");
  bh::g_mods[0]->mod.off.store(true);
  CHECK(charhost_commands(B, CTRL, row, 8) == 0, "commands: the mod fell: none, as no other group starts then");
  mech_load(MOVE("a1", "jonathan", 40) ", " MOVE("a2", "richter", 41), GROUP("jonathan", "jonathan_uppercut") ", " GROUP("richter", "richter_uppercut"));
  CHECK(has("jonathan jonathan_uppercut and richter richter_uppercut can't be on one character"), "commands: two arts typed the same are refused");
  mech_load(MOVE("m1", "alucard", 37) ", " MOVE("m2", "alucard", 38), GROUP("alucard", "mist"));
  mech_up(S15 | S14);
  CHECK(charhost_commands(B, CTRL, row, 8) == 0, "commands: none for a character whose groups have no typed input");

  // ---- the update's own path: the donors can't load here, so the groups are off; nothing else changes
  world(true);
  mech_load(charge, GROUP("charlotte", "charge"));
  put(CTRL, stock_vt);
  CHECK(before() == 13 && has("charlotte charge off"), "charhost_before: a set-up without the donor's module: the group is off");
  put(INP + 4, 0x100), put(CTRL + 580, 0);
  before();
  CHECK(get(CTRL + 580) == 0 && get(INP + 4) == 0x100, "and its button does nothing");
}
#undef MOVE
#undef GROUP
