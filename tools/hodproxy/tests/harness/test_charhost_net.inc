// A scripted character's values of any kind, online (T-recomp-fork-nolimit-net-values): its owner's two enter values, its
// hod.mirror and hod.stream values, and what a second PC's copy hears, also when a value comes after its record, when it is
// damaged and when the mod's version differs. Part of test_charhost_fork.cpp.
static std::map<uint32_t, bh::NvBytes> g_nv_sent;   // the owner's values by their numbers, as they reach the other PC
static bool g_nv_here = true, g_nv_same = true, g_nv_room = true;
static int g_nv_waiting = 0;
static int g_nv_missing = 0;   // (so many players miss what is sent)
static uint32_t g_nv_back = 0;  // (how often one of them came back)
static uint64_t g_nv_layout = 0;
static uint32_t g_nv_handle = 100;
static void nv_frame() {   // (test_charhost.cpp's frame; the script states' objects are claimed ones here)
  auto run = [](void (*fn)(void*, uint8_t*), uint32_t obj) {
    uint64_t ctx[64] = {};
    reg(ctx, 3) = obj;
    fn(ctx, B);
  };
  int seat = before();
  {
    bh::GameScope s(B, B);
    bh::ev_frame_mark();
    bh::ev_before_update(1.0 / 60, ENT, 0);
  }
  const uint32_t next = get(CTRL + 580);
  if (next) put(CTRL + 576, get(CTRL + 572)), put(CTRL + 572, next), put(CTRL + 580, 0), put(CTRL + 560, 0);
  const uint32_t obj = get(CTRL + 92 + 4 * get(CTRL + 572));
  bhports::Claim c;
  if (obj && get(CTRL + 572) >= 37 && bhports::claim_find(obj, &c)) {
    if (!get(CTRL + 560)) run(&charhost_thunk_enter, obj), put(CTRL + 560, 1);
    run(&charhost_thunk_update, obj);
  }
  {
    bh::GameScope s(B, B);
    bh::ev_player_update(1.0 / 60, ENT, 0, 100.f);
  }
  if (seat >= 0) after(seat);
}
static void nv_state(uint32_t st) { put(CTRL + 580, st), nv_frame(); }
static void nv_pc(bool local) {   // (one PC's player object of anna, in a new stage, its mod loaded anew)
  load("netv");
  bh::ev_stage_end(), unload();
  bh::ev_stage_enter(), bh::ev_stage_start();
  g_bind[CTRL] = 288, obj_new(++g_nv_handle, true), put(CTRL + 556, local ? 1 : 0), put(ENT + 0x930, local ? 1 : 0);
}
static void test_net_values() {
  bh::g_net_value_send = [](uint32_t, uint32_t n, const uint8_t* b, size_t len) {
    if (g_nv_room) g_nv_sent[n] = bh::NvBytes(b, b + len);
    return g_nv_room ? g_nv_missing : -1;
  };
  bh::g_net_value_get = [](uint32_t, uint32_t n) {
    auto i = g_nv_sent.find(n);
    return g_nv_here && i != g_nv_sent.end() ? bh::nv_got(i->second) : nullptr;
  };
  bh::g_net_same_layout = [](uint32_t, uint32_t, uint64_t layout) { return g_nv_layout = layout, g_nv_same; };
  bh::g_net_waiting = [](uint32_t) { return g_nv_waiting; };
  bh::g_net_back = [](uint32_t) { return g_nv_back; };
  std::string d = g_root + "\\behaviour\\netv";
  CreateDirectoryA(d.c_str(), nullptr);
  write_text(d + "\\behaviour.txt", std::string("api 1\nlua main\ndata motions\ncharacter r ") + UA + " simon\n");
  write_text(d + "\\motions.json", "{\"dash\": {\"anim\": 26}}");
  write_text(d + "\\main.lua",
             "local function show(v)\n"
             "  if type(v) ~= \"table\" then return math.type(v) == \"float\" and string.format(\"%.3f\", v) or tostring(v) end\n"
             "  local k = {}\n"
             "  for i in pairs(v) do k[#k + 1] = i end\n"
             "  table.sort(k, function(a, b) return tostring(a) < tostring(b) end)\n"
             "  for i, x in ipairs(k) do k[i] = tostring(x) .. \"=\" .. show(v[x]) end\n"
             "  return \"{\" .. table.concat(k, \",\") .. \"}\"\n"
             "end\n"
             "local n = 0\n"
             "hod.state{id = \"aim\", motion = \"dash\", mirror = \"stream\",\n"
             "  enter = function(p) n = 0 return {hp = 70000, at = {1.5, -2.25}, on = true}, \"Zoë\" end,\n"
             "  update = function(p, dt)\n"
             "    if hod.is_replay() then\n"
             "      local a, b = hod.mirrored(p)\n"
             "      hod.log(\"info\", \"copy \" .. show(hod.streamed(p)) .. \" m \" .. show(a) .. \" \" .. show(b)) return end\n"
             "    n = n + 1\n"
             "    if n == 1 then hod.stream(p, 7) elseif n < 6 then hod.stream(p, 0.125) else hod.stream(p, {n = n, t = \"x\"}) end\n"
             "    if n == 3 then R = hod.mirror(p, -1, 1e300) end\n"
             "    if n == 4 then hod.log(\"info\", \"own \" .. show(hod.streamed(p)) .. \" \" .. tostring(R)) end\n"
             "    if n == 8 then hod.set_state(p, 1) end\n"
             "  end,\n"
             "  display = function(p, a, b) hod.log(\"info\", \"display \" .. show(a) .. \" \" .. show(b)) end}\n"
             "hod.on(\"display\", function(p, s, a, b) hod.log(\"info\", \"event \" .. s .. \" \" .. show(a) .. \" \" .. show(b)) end)\n"
             "hod.on(\"character_spawn\", function(p) if p.is_local then\n"
             "  hod.after(1, function() hod.set_state(p, \"aim\") end) end end)\n");
  bh::g_game.call = &bridge_call;
  g_spawn.clear(), g_nv_sent.clear();
  nv_pc(true);
  CHECK(has("behaviour: 1 of 1 mods loaded"), "net values: the mod loads");
  for (int i = 0; i < 60 * 2 + 5 && get(CTRL + 572) != 37; i++) nv_frame();
  for (int i = 0; i < 12 && get(CTRL + 572) == 37; i++) nv_frame();
  CHECK(has("own 0.125 true"), "owner: hod.streamed is its last hod.stream, a fraction");
  std::vector<SpawnEv> states, streams;
  for (const SpawnEv& e : g_spawn) (e.a[7] == bh::kStreamTag ? streams : states).push_back(e);
  CHECK(states.size() == 2 && states[0].f1 >= 65536 && states[1].f1 >= 65536 && states[0].f1 < 16777216, "owner: two state records that name their values");
  CHECK(streams.size() == 8 && !(streams[0].a[5] & 0x40) && streams[0].a[1] == 7 && (streams[1].a[5] & 0x40), "owner: a stream record a frame; a small number is in it");
  CHECK(streams.size() == 8 && streams[1].a[1] == streams[4].a[1] && streams[5].a[1] != streams[6].a[1] && g_nv_sent.size() == 6,
        "owner: a value that stays the same goes over once");
  if (states.size() != 2 || streams.size() != 8) return;
  {   // (the same values again: under one number for a second, then they go over anew: a player may have come since)
    bh::GameScope sc(B, B);
    auto send = [&] {
      CHECK(bh::char_record_send(bh::g_mods[0], bh::g_mods[0]->mod.chars[0], ENT, 0, bh::nv_num(0.5), bh::nv_num(7.5)), "owner: a record by hand");
      return g_spawn.back().a[4] | g_spawn.back().a[5] << 8;
    };
    const std::map<uint32_t, bh::NvBytes> before_n = g_nv_sent;
    const auto first = send();
    CHECK(send() == first && g_nv_sent.size() == before_n.size() + 1, "owner: the same values at once: one number");
    Sleep(1100);
    CHECK(send() != first && g_nv_sent.size() == before_n.size() + 2, "owner: later they go again");
    g_nv_sent = before_n;
  }
  // --- the second PC
  auto copy = [&] {
    nv_pc(false);
    before();
    nv_frame();
    g_logtext.clear();
  };
  const char* kFirst = "{at={1=1.500,2=-2.250},hp=70000,on=true} Zoë";
  copy();
  record(states[0]);
  CHECK(!has(": display "), "copy: a record ahead of the state is kept");
  nv_state(37);
  CHECK(has((std::string("display ") + kFirst).c_str()) && has((std::string("event aim ") + kFirst).c_str()), "copy: display gets the table and the text, the event too");
  CHECK(g_nv_layout == bh::g_mods[0]->mod.chars[0].layout_full && g_nv_layout > 0xFFFFFFFFu, "copy: the version's whole hash is asked for");
  const char* kStream[8] = {"7", "0.125", "0.125", "0.125", "0.125", "{n=6,t=x}", "{n=7,t=x}", "{n=8,t=x}"};
  for (int i = 0; i < 8; i++) {
    stream_rec(streams[i]);
    if (i == 3) record(states[1]);
    g_logtext.clear();
    nv_frame();
    const std::string want = std::string("copy ") + kStream[i] + " m " + (i < 3 ? kFirst : "-1 1000000000000000052504760255204420248704468581108159154915854115111802457988908195786371375080447854045104243243097600.000");
    CHECK(i < 3 ? has(want.c_str()) : has((std::string("copy ") + kStream[i] + " m -1 10000").c_str()), "copy: every frame's stream value, and the mirror values");
  }
  // --- the values come after the record
  copy();
  g_nv_here = false;
  nv_state(37);
  record(states[0]);
  nv_frame();
  CHECK(!has(": display "), "copy: the record waits for its values");
  g_nv_here = true;
  nv_frame();
  CHECK(has((std::string("display ") + kFirst).c_str()), "copy: they come, display runs with them");
  g_logtext.clear();
  nv_frame(), nv_frame();
  CHECK(!has(": display "), "copy: once");
  g_nv_here = false;
  const uint32_t q = (uint32_t)streams[7].a[4];
  stream_rec(stream_mk(streams[0], q + 1, 7)), stream_rec(stream_mk(streams[1], q + 2, (uint32_t)streams[1].a[1]));
  nv_frame();
  g_logtext.clear();
  nv_frame();
  CHECK(has("copy 7 "), "copy: a stream value that isn't here: the last one stays");
  g_nv_here = true;
  // --- mirror values that change faster than they arrive: each comes three frames after its record
  copy();
  nv_state(37);
  {
    std::map<uint32_t, bh::NvBytes> all;
    std::vector<SpawnEv> recs;
    for (uint32_t i = 0; i < 12; i++) {
      bh::NvBytes d;
      bh::nv_pack(d, bh::nv_num(i + 0.5)), bh::nv_pack(d, bh::nv_int(i));
      all[40000 + i] = d;
      SpawnEv e = states[0];
      e.a[4] = (40000 + i) & 0xFF, e.a[5] = (40000 + i) >> 8;
      recs.push_back(e);
    }
    std::map<std::string, int> shown;
    for (uint32_t i = 0; i < 18; i++) {
      if (i >= 3 && i - 3 < 12) g_nv_sent[40000 + i - 3] = all[40000 + i - 3];
      if (i < 12) record(recs[i]);
      g_logtext.clear();
      nv_frame();
      for (int k = 0; k < 12; k++)
        if (has((" m " + std::to_string(k) + ".500 ").c_str())) shown[std::to_string(k)] = 1;
    }
    CHECK(shown.size() >= 3 && shown.count("11"), "copy: values late by three frames each: some show on the way, and the last one");
    for (auto& [n, b] : all) g_nv_sent.erase(n);
  }
  // --- the first late one never comes: the newer one behind it isn't kept waiting
  copy();
  nv_state(37);
  {
    SpawnEv gone = states[0], good = states[0];
    gone.a[4] = 41000 & 0xFF, gone.a[5] = 41000 >> 8;
    g_nv_here = false;
    record(gone), record(good);
    nv_frame();
    g_nv_here = true, g_logtext.clear();
    nv_frame();
    CHECK(has((std::string("display ") + kFirst).c_str()), "copy: a record whose values never come doesn't hold up the next");
    g_logtext.clear();
    for (int i = 0; i < 4; i++) nv_frame();
    CHECK(!has(": display "), "copy: and it shows once");
  }
  // --- never here: display without values, as for a lost record
  copy();
  g_nv_here = false;
  nv_state(37);
  record(states[0]);
  for (int i = 0; i < 20; i++) nv_frame();
  CHECK(!has(": display "), "copy: values on the way: display waits longer than for a lost record");
  Sleep(1100);
  for (int i = 0; i < 8; i++) nv_frame();
  CHECK(has("display nil nil"), "copy: values that never come: display without them");
  g_nv_here = true;
  // --- a large value that stays the same, and mirror values said again every frame: kept once, sent once
  const size_t kept = bh::nv_store().m.size();
  copy();
  nv_state(37);
  for (uint32_t i = 0; i < 300; i++) stream_rec(stream_mk(streams[7], (uint32_t)streams[7].a[4] + 10 + i, (uint32_t)streams[7].a[1])), nv_frame();
  CHECK(has("copy {n=8,t=x}") && bh::nv_store().m.size() <= kept + 2, "copy: 300 frames of one value: one entry");
  // --- another version of the mod
  copy();
  g_nv_same = false;
  nv_state(37);
  record(states[0]), stream_rec(streams[0]);
  nv_frame();
  CHECK(!has(": display ") && has("another version") && !has("copy 7"), "copy: another version of the mod: nothing of it is used");
  g_nv_same = true;
  // --- the owner's link is behind, or the game's packet is full: the mirror values go when there is room
  for (int why = 0; why < 2; why++) {
    g_spawn.clear();
    nv_pc(true);
    (why ? (void)(g_nv_waiting = bh::kNetRoom) : (void)(g_nv_room = false));
    for (int i = 0; i < 60 * 2 + 5 && get(CTRL + 572) != 37; i++) nv_frame();
    nv_frame();
    CHECK(states.size() && std::none_of(g_spawn.begin(), g_spawn.end(), [](const SpawnEv& e) { return e.a[7] != bh::kStreamTag; }), "owner: no room, no state record");
    g_nv_waiting = 0, g_nv_room = true;
    nv_frame();
    CHECK(std::count_if(g_spawn.begin(), g_spawn.end(), [](const SpawnEv& e) { return e.a[7] != bh::kStreamTag; }) == 1, "owner: with room again it goes");
  }
  // --- two players' links stay behind and miss the mirror values, which don't change any more: they go again when one of them hears
  // the mod again, and once more for the other
  {
    g_spawn.clear();
    nv_pc(true);
    g_nv_missing = 2;
    for (int i = 0; i < 60 * 2 + 5 && get(CTRL + 572) != 37; i++) nv_frame();
    auto records = [] { return std::count_if(g_spawn.begin(), g_spawn.end(), [](const SpawnEv& e) { return e.a[7] != bh::kStreamTag; }); };
    auto last = [] {
      uint32_t n = 0;
      for (const SpawnEv& e : g_spawn)
        if (e.a[7] != bh::kStreamTag) n = (uint32_t)(e.a[4] | e.a[5] << 8);
      return n;
    };
    for (int i = 0; i < 4 && records() < 2; i++) nv_frame();   // (the state lasts 8 frames)
    nv_frame();
    const auto before = records();
    const uint32_t number = last();
    CHECK(before == 2, "owner: values that some miss go once while nothing changes");
    g_nv_back++, nv_frame();   // (and another one misses it now: as many as before)
    CHECK(records() == before + 1 && last() != number && g_nv_sent[last()] == g_nv_sent[number], "owner: one of them is back: the values go again, under a new number");
    nv_frame();
    CHECK(records() == before + 1, "owner: ... once");
    g_nv_missing = 0, g_nv_back++;
    nv_frame();
    CHECK(get(CTRL + 572) == 37 && records() == before + 2, "owner: ... and once for the other");
  }
  // --- damaged
  const std::map<uint32_t, bh::NvBytes> good = g_nv_sent;
  uint32_t rng = 1;
  auto rnd = [&] { return rng = rng * 1103515245 + 12345, rng >> 16 & 0x7FFF; };
  int refused = 0, shown = 0;
  for (int k = 0; k < 300; k++) {
    copy();
    g_nv_sent = good;
    for (auto& [n, b] : g_nv_sent)
      for (int c = 1 + rnd() % 3; c; c--) {
        if (b.size() > 1 && rnd() % 3 == 0) b.resize(rnd() % b.size());
        else if (!b.empty()) b[rnd() % b.size()] = (uint8_t)rnd();
      }
    nv_state(37);
    record(states[0]);
    has(": display ") ? ++shown : ++refused;
    CHECK(!bh::g_mods[0]->mod.off.load(), "copy: a damaged value never stops the mod");
  }
  CHECK(refused > 100 && shown > 0, "copy: damaged values: refused, or other values, never a crash");
  g_nv_sent = good;
  bh::g_net_value_send = nullptr, bh::g_net_value_get = nullptr, bh::g_net_same_layout = nullptr, bh::g_net_waiting = nullptr, bh::g_net_back = nullptr;
  bh::g_game.call = nullptr;
}
