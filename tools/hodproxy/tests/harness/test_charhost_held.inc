// Any number of held rules, online (T-recomp-fork-nolimit-held-rules): 300 rules of one character, the last one held by its
// owner, and what a second PC's copy does with the records. Part of test_charhost_fork.cpp.
struct HeldEntry { uint8_t b[20]; };   // (a spawn event as it travels: PASH's 20 bytes, big-endian)
static HeldEntry held_wire(const SpawnEv& e) {
  HeldEntry w{};
  auto p16 = [&](int at, uint64_t v) { w.b[at] = (uint8_t)(v >> 8), w.b[at + 1] = (uint8_t)v; };
  p16(0, e.a[1]), p16(2, e.a[6]), p16(4, e.a[7]);
  w.b[6] = (uint8_t)e.a[2], w.b[7] = (uint8_t)e.a[3], w.b[8] = (uint8_t)e.a[4], w.b[9] = (uint8_t)e.a[5];
  float f = (float)e.f1;
  uint32_t v;
  memcpy(&v, &f, 4);
  p16(12, v >> 16), p16(14, v & 0xFFFF);
  return w;
}
static void held_hear(const HeldEntry& w) {   // (features.h behaviour_cast's reading of it on the other PC)
  auto r16 = [&](int at) { return (uint32_t)w.b[at] << 8 | w.b[at + 1]; };
  uint32_t v = r16(12) << 16 | r16(14);
  float f;
  memcpy(&f, &v, 4);
  if (w.b[6] == 11 && w.b[7] == 1 && !r16(2) && (r16(4) & 0x8000)) charhost_held_record(B, ENT, r16(0), w.b[8], w.b[9], r16(4), f);
}
static void test_held_online() {
  // the record itself: every bit of the number and the tag comes back
  for (int k : {0, 1, 15, 16, 299, 0xFFFF, 0x10000, 0x0FFFFFFF, 0x10000000, 0x7FFFFFFF})
    for (uint16_t tag : {(uint16_t)0, (uint16_t)0xFFF, (uint16_t)0xA5A})
      for (bool on : {false, true}) {
        const bh::HeldWire w = bh::held_pack(k, on, tag);
        int got = -1;
        uint16_t t = 1;
        CHECK(w.r4 <= 0xFFFF && w.r7 <= 0xFF && (double)(float)w.f1 == w.f1 && bh::held_unpack(w.r4, w.r7, w.f1, &got, &t) &&
                  got == k && t == tag && (w.r7 & 1) == (on ? 1u : 0u), "held record: a rule's number and the tag come back");
      }
  const int kRules = 300, kLast = 299;
  const std::string d = g_root + "\\behaviour\\heldmany";
  CreateDirectoryA(d.c_str(), nullptr);
  write_text(d + "\\behaviour.txt", std::string("api 1\nlua main\ndata characters\ncharacter anna ") + UA + " simon\n");
  write_text(d + "\\main.lua", "\n");
  std::string rules;   // (60 for each of five states: rule 299 is state 24's, motions 118 -> 119)
  for (int i = 0; i < kRules; i++)
    rules += std::string(i ? ", " : "") + "{\"state\": " + std::to_string(20 + i / 60) + ", \"release\": 1, \"swing\": " +
             std::to_string(i % 60 * 2) + ", \"motion\": " + std::to_string(i % 60 * 2 + 1) + ", \"button\": \"whip\"}";
  write_text(d + "\\characters.json", "{\"anna\": {\"host\": \"simon\", \"held\": [" + rules + "]}}");
  const uint32_t stock = IMG + 0x14690, word = IMG + 0x28E8 + 86 * 4;
  auto fresh = [&](bool local, uint32_t handle) {   // (one PC's player object of anna, in a new stage)
    bh::ev_stage_end(), unload();
    bh::ev_stage_enter(), bh::ev_stage_start();
    g_bind[CTRL] = 288, obj_new(handle, true), put(CTRL + 556, local ? 1 : 0), put(word, stock);
    put(CTRL + 572, 1), put(CTRL + 580, 0), put(INP, 0);
    return before() == 288 && chg::held_on(B, 288, *bh::char_seat_template(288));
  };
  auto swing = [&](uint32_t motion) { put(CTRL + 572, 24), put(CTRL + 584, motion), put(CTRL + 580, 0); };
  auto lets_go = [&] { swing(118), g_calls.clear(), setstate(1); return count_calls(stock) == 1 && get(CTRL + 584) == 118; };
  auto goes_on = [&] { swing(118), g_calls.clear(), setstate(1); return count_calls(stock) == 0 && get(CTRL + 584) == 119; };
  chg::g_ms_skew = 0;
  bh::g_game.call = &bridge_call;
  load("heldmany");
  CHECK(has("behaviour: 1 of 1 mods loaded") && bh::char_held_declared(288) == kRules, "300 held rules: the mod loads");
  // --- the owner
  CHECK(fresh(true, 11), "owner: set up, the thunk in the setState word");
  g_spawn.clear();
  put(INP, 0x20);
  CHECK(goes_on(), "owner: the last rule goes on while its button is held");
  swing(118), before();
  CHECK(g_spawn.size() == 1, "owner: the hold is sent");
  put(CTRL + 584, 119), chg::g_ms_skew += 500, before();   // (the keep-alive: what a guest who joins now hears first)
  put(INP, 0), before();
  CHECK(g_spawn.size() == 3 && get(CTRL + 580) == 1, "owner: the keep-alive, then the let-go");
  if (g_spawn.size() != 3) return;
  const HeldEntry on = held_wire(g_spawn[0]), keep = held_wire(g_spawn[1]), off = held_wire(g_spawn[2]);
  // --- the other PC, there from the start
  CHECK(fresh(false, 12), "copy: set up");
  CHECK(lets_go(), "copy: no record yet: the native change");
  held_hear(on);
  CHECK(chg::held_got(B, CTRL) == kLast && goes_on(), "copy: rule 300 is the one that goes on");
  before();
  CHECK(get(CTRL + 580) == 0, "copy: its update keeps it");
  put(CTRL + 572, 23), put(CTRL + 584, 118), g_calls.clear(), setstate(1);
  CHECK(count_calls(stock) == 1, "copy: another state's rule with the same motions lets go");
  put(CTRL + 572, 24), put(CTRL + 584, 116), put(CTRL + 580, 0), g_calls.clear(), setstate(1);
  CHECK(count_calls(stock) == 1, "copy: another rule of the same state lets go");
  held_hear(off);
  swing(119), before();
  CHECK(chg::held_got(B, CTRL) < 0 && get(CTRL + 580) == 1, "copy: the let-go releases");
  // --- a guest who joins while it is held: a new object that heard nothing before the keep-alive
  CHECK(fresh(false, 13) && chg::held_got(B, CTRL) < 0 && lets_go(), "late join: nothing held yet");
  held_hear(keep);
  CHECK(chg::held_got(B, CTRL) == kLast && goes_on(), "late join: the next keep-alive holds rule 300 there too");
  // --- a player who left and came back (another object at the same place) starts without the old hold
  CHECK(fresh(false, 14) && chg::held_got(B, CTRL) < 0 && lets_go(), "rejoin: the old object's hold is gone");
  held_hear(keep);
  CHECK(chg::held_got(B, CTRL) == kLast, "rejoin: the next record counts");
  // --- damaged records: never taken, never an index
  CHECK(fresh(false, 15), "damaged: a new copy");
  auto refused = [&](HeldEntry w, const char* what) {
    held_hear(w);
    CHECK(chg::held_got(B, CTRL) < 0 && lets_go(), what);
  };
  HeldEntry w = keep;
  w.b[1] = (uint8_t)kRules, w.b[0] = kRules >> 8;
  refused(w, "damaged: the first number past the last rule");
  w = keep, w.b[0] = w.b[1] = 0xFF, refused(w, "damaged: rule 65,536");
  w = keep, w.b[8] |= 0x0E, refused(w, "damaged: the number's top bits");
  w = keep, w.b[8] |= 0x80, refused(w, "damaged: bits no record has");
  w = keep, w.b[12] = 0x7F, w.b[13] = 0xC0, refused(w, "damaged: not a number");
  w = keep, w.b[12] = 0xBF, w.b[13] = 0x80, w.b[14] = w.b[15] = 0, refused(w, "damaged: below 0");
  w = keep, w.b[12] = 0x7F, w.b[13] = 0x7F, refused(w, "damaged: far too large");
  w = keep, w.b[12] = 0x3F, w.b[13] = 0, w.b[14] = w.b[15] = 0, refused(w, "damaged: not whole");
  int taken = 0, unknown = 0;   // (every single changed byte: refused, or a rule there is)
  for (int at = 0; at < 20; at++)
    for (int x = 1; x < 256; x++) {
      w = keep, w.b[at] ^= (uint8_t)x;
      chg::g_ms_skew += 2000;   // (the last one is stale: any sequence number is taken)
      held_hear(w);
      const int k = chg::held_got(B, CTRL);
      unknown += k >= kRules || k < -1, taken += k >= 0;
      swing(118), before(), setstate(1);
    }
  CHECK(taken > 0 && !unknown, "damaged: any byte changed: no unknown rule is ever taken");
  chg::g_ms_skew += 2000;
  held_hear(keep);
  CHECK(chg::held_got(B, CTRL) == kLast, "damaged: a good record after them is taken");
  // the shapes the parser refuses, and several rules for one state
  auto one = [](int swing, int motion) {
    return "{\"state\": 23, \"release\": 1, \"swing\": " + std::to_string(swing) + ", \"motion\": " + std::to_string(motion) + ", \"button\": \"whip\"}";
  };
  const int pairs[][3] = {{187, 191, 0}, {187, 192, 0}, {188, 191, 0}, {191, 100, 0}, {100, 187, 0}, {188, 192, 1}};
  for (auto& p : pairs) {
    write_text(d + "\\characters.json", "{\"anna\": {\"host\": \"simon\", \"held\": [" + one(187, 191) + ", " + one(p[0], p[1]) + "]}}");
    load("heldmany");
    CHECK(p[2] ? has("1 of 1 mods loaded") : has("two held rules for state 23 with the same motion: 1 and 2"),
          "two rules for one state: only with motions of their own");
  }
  chg::g_ms_skew = 0;
  bh::g_game.call = nullptr;
}
