-- Offline checks of dss.lua (DSS_PLAN.md steps 2-3) in the behaviour engine's own Lua (run.cmd), against a mock of
-- the calls it makes (the built engine's names: hod.modifier / set_modifier / withdraw, motion_map, weapon_clip,
-- spend_mp / restore_mp / heal, owned, add_mastery, the input / attack / hurt events). The numbers checked are the
-- compiled port's (nathan_dss_state.h, nathan_module.cpp, nathan.h E13 / X2 / X3), frame by frame. arg[1] = the
-- proof-nathan-host folder.
local DIR = (arg and arg[1] or "..") .. "/"
local passed, failed = 0, 0
local function check(ok, what)
  if ok then passed = passed + 1 print("ok    " .. what) else failed = failed + 1 print("FAIL  " .. what) end
end
local function near(a, b, eps) return type(a) == "number" and math.abs(a - b) < (eps or 1e-6) end

-- ---- a small JSON reader (the subset dss.json uses) ----------------------------------------------------------------
local function json(text)
  local i = 1
  local function ws() i = text:find("[^ \t\r\n]", i) or #text + 1 end
  local value
  function value()
    ws()
    local c = text:sub(i, i)
    if c == "{" or c == "[" then
      local t, close, obj = {}, c == "{" and "}" or "]", c == "{"
      i = i + 1 ws()
      if text:sub(i, i) == close then i = i + 1 return t end
      while true do
        if obj then
          ws() local k = value() ws()
          assert(text:sub(i, i) == ":") i = i + 1
          t[k] = value()
        else t[#t + 1] = value() end
        ws()
        local d = text:sub(i, i) i = i + 1
        if d == close then return t end
        assert(d == ",", "json: , expected at " .. i)
      end
    elseif c == '"' then
      local j = text:find('"', i + 1, true)
      local s = text:sub(i + 1, j - 1) i = j + 1
      return s
    elseif text:sub(i, i + 3) == "true" then i = i + 4 return true
    elseif text:sub(i, i + 4) == "false" then i = i + 5 return false
    else
      local s, e = text:find("^-?%d+%.?%d*[eE]?[-+]?%d*", i)
      local n = text:sub(s, e) i = e + 1
      return math.tointeger(tonumber(n)) or tonumber(n)
    end
  end
  return value()
end

-- ---- the cards as the loader numbers them (souls 90-110 at Dana's item ids) ---------------------------------------
local ITEMS = {mercury = {id = 0x6CD}}
local ATTR = {"salamander", "serpent", "mandragora", "golem", "cockatrice", "manticore", "griffin", "thunderbird",
              "unicorn", "black-dog"}
for i, k in ipairs(ATTR) do ITEMS[k] = {id = 0x6CE + i - 1} end
for i, k in ipairs({"venus", "jupiter", "mars", "diana", "apollo", "neptune", "saturn", "uranus", "pluto"}) do
  ITEMS[k] = {id = 0x6D9 + i - 1}
end
local ART = {cast_slot = 35, cast_seconds = 0.5, mercury_slots = {}, mars_slots = {}, base_slots = {["1"] = 0, ["2"] = 1},
             walk_motions = {2}}
for a = 1, 10 do
  ART.mercury_slots[a] = {}
  for k = 1, 6 do ART.mercury_slots[a][k] = 100 + a * 10 + k end
  ART.mars_slots[a] = {200 + a, 210 + a, 220 + a}
end
-- the shot art (dss_art.json "poses" / "all"): two-frame lists, every effect resource on sequence 1 (frames 5641-5642)
ART.poses = {}
for _, k in ipairs({"diana", "jupiter", "bomb", "blast", "bat", "bat_attack", "bat_fire", "impact", "crash_knife",
                    "crash_axe", "crash_holy", "crash_cross", "crash_rock", "crash_bible", "crash_javelin"}) do
  ART.poses[k] = {{5500, 5}, {5501, 5}}
end
ART.poses.apollo_body = {{5533, 4}, {5534, 4}, {5535, 4}, {5536, 6}, {5537, 4}}   -- (22 ticks)
for _, k in ipairs({"neptune_fire", "mars_body0", "mars_body1", "mars_body2", "mars_fire0", "mars_fire1", "mars_fire2"}) do
  ART.poses[k] = {{5510, 5}, {5511, 5}}
end
ART.poses.crash_body = {{5538, 1}}
ART.all = {poses = {{5641, 4}, {5642, 4}}, sequences = {{0, 0, 0}, {0, 2, 8}}, fx = {}, first = 5641, ["end"] = 5643,
           bounds = {{-8, -12, 8, 4}, {-8, -12, 8, 4}}}
for r = 1, 91 do ART.all.fx[r] = {} for k = 1, 16 do ART.all.fx[r][k] = 1 end end
-- the summon tables (dss_art.json "summon"): each attribute's ticks 0-99 hold one particle (id tick // 3 % 3, a 20 x 10 box
-- 40 px ahead and 30 up), none after
ART.summon = {enter = {{607, 7}}, float = {{611, 5}}, exit = {{615, 10}}, effects = {}, effect_frames = 448, beam = 5108,
              opacity = .75, aura = {{5109, 2}, {5110, 2}, {5111, 2}, {5112, 2}, {5113, 4}, {5114, 3}, {5115, 7}},
              aura_bounds = {}, cores = {}, particles = {}, ticks = {}}
for k = 1, 7 do ART.summon.aura_bounds[k] = {-16, -23, 16, 9} end
-- the body tables (dss_art.json "body"): frames 2 and 10 tintable, frame 10's effect layer 4000
ART.body = {base_frames = 600, tintable = {2, 10}, effects = {}, salamander = {5533, 5534, 5535, 5536, 5537, 5538},
            all_body_first = 5700, all_end = 5800, gold = 16, white = 80, costume = 96, rows = {},
            shield = {5600, 5601, 5602}, wind = {}, wind_charge = {5660, 5661, 5662, 5663}, card_first = 5900}
for f = 1, 600 do ART.body.effects[f] = 0 end
ART.body.effects[11] = 4000
for r = 1, 130 do ART.body.rows[r] = {1} end
for i = 1, 3 do ART.body.wind[i] = {} for j = 1, 4 do ART.body.wind[i][j] = {5650, 5651, 5652, 5653} end end
for k = 0, 99 do ART.summon.particles[k + 1] = {k // 3 % 3, 30, -35, 50, -25} end
for a = 1, 10 do
  ART.summon.effects[a] = 619 + (a - 1) * 449
  ART.summon.ticks[a], ART.summon.cores[a] = {}, {}
  for k = 0, 447 do
    ART.summon.ticks[a][k + 1] = k < 100 and {k, 1} or {0, 0}
    ART.summon.cores[a][k + 1] = {0, 0, 0, 256, 256}
  end
end
local NO_SHOT_ART = false
local NO_TEXT = false
local NO_PALETTE = false
local NO_BODY_PAL = false   -- (an engine whose hod.body_override takes no palette_of: it raises on the key)

-- ---- the mock ----------------------------------------------------------------------------------------------------
local function mock(with_art)
  local M = {events = {}, logs = {}, mods = {}, maps = {}, clips = {}, heals = {}, restored = {}, sounds = {},
             mastery = {}, withdrawn = 0}
  local art = with_art and ART or nil
  if art and NO_SHOT_ART then
    art = {}
    for k, v in pairs(ART) do if k ~= "poses" and k ~= "all" then art[k] = v end end
  end
  local data = {dss = json(assert(read_file(DIR .. "dss.json"), "dss.json")), items = ITEMS, ["dss-art"] = art,
                commands = json(assert(read_file(DIR .. "commands.json"), "commands.json")),
                ["dss-text"] = not NO_TEXT and {package = 17, text_bank = 0x44000000} or nil}
  M.strikes, M.draws, M.floor_y, M.touch, M.enemy, M.roll, M.anchors = {}, {}, 1e9, false, nil, 5, {}
  local hod, vars = {}, {}
  function hod.data(n) return assert(data[n], "hod.data: no data " .. n) end
  function hod.log(level, s) M.logs[#M.logs + 1] = s end
  function hod.on(ev, fn, opts) M.events[ev] = fn M.filters = M.filters or {} M.filters[ev] = opts end
  function hod.vars(h) vars[h] = vars[h] or {} return vars[h] end
  function hod.get(p, k) return p.fields[k] end
  function hod.character(p) return p.character end
  function hod.owned(p, id) return p.owned[id] or 0 end
  function hod.spend_mp(p, mp)
    assert(mp > 0 and mp <= 1e6, "spend_mp range")
    if not p.is_local or p.mp < mp then return false end
    p.mp = p.mp - mp return true
  end
  function hod.restore_mp(p, mp) assert(mp > 0 and mp <= 1e6, "restore_mp range") M.restored[#M.restored + 1] = mp p.mp = p.mp + mp return true end
  function hod.heal(p, hp) assert(hp > 0 and hp <= 1e6) M.heals[#M.heals + 1] = hp return true end
  function hod.add_mastery(p, kind, index, points) M.mastery[#M.mastery + 1] = {kind, index, points} return true end
  local STATS = {str = 1, int = 1, lck = 1, def = 1, atk = 1, speed = 1, mp_gain = 1, mp_regen = 1}
  function hod.modifier(t)
    assert(STATS[t.stat], "modifier stat " .. tostring(t.stat))
    assert(t.source == nil or (t.stat == "mp_gain" and t.source == "hearts"), "modifier source")
    local h = {stat = t.stat, add = t.add or 0, scale = t.scale or 1, at_least = t.at_least, at_most = t.at_most}
    M.mods[#M.mods + 1] = h
    return h
  end
  function hod.set_modifier(h, t)
    h.add, h.scale = t.add or 0, t.scale or 1
    if t.at_least ~= nil then h.at_least = t.at_least or nil end
    if t.at_most ~= nil then h.at_most = t.at_most or nil end
    return true
  end
  function hod.withdraw(h) M.withdrawn = M.withdrawn + 1 return true end
  function hod.motion_map(p, m)
    local n = 0
    for _ in pairs(m or {}) do n = n + 1 end
    assert(n <= 16, "motion_map: at most 16")
    M.maps[#M.maps + 1] = m or false
    return true
  end
  M.clip_rows = {}
  function hod.weapon_clip(p, c, w) M.clips[#M.clips + 1] = c or false M.clip_rows[#M.clip_rows + 1] = w or false return true end
  M.equips, M.footers, M.texts, M.menu = {}, {}, {}, {}
  function hod.equip(p, slot, item)
    assert(math.type(slot) == "integer" and slot >= 0 and slot <= 14 and math.type(item) == "integer" and item >= 0 and item <= 8330)
    M.equips[#M.equips + 1] = {slot, item}
    p.fields["equip." .. slot] = item
    return p.is_local
  end
  function hod.menu_footer(item, lv, mp)
    assert(math.type(item) == "integer" and (lv == nil or (lv >= 0 and lv <= 99999)) and (mp == nil or (mp >= 0 and mp <= 99999)))
    M.footers[item] = {lv, mp}
    return true
  end
  function hod.item_text(item, id)
    assert(math.type(item) == "integer" and (id == nil or (math.type(id) == "integer" and id >= 0 and id <= 0xFFFFFFFE)))
    M.texts[item] = id or false
    return true
  end
  function hod.menu_text(slot, text) M.menu[slot] = text return true end
  M.sent, M.net_on = {}, {}
  hod.net = {}
  function hod.net.send(p, name, value)
    assert(type(name) == "string" and name:match("^[a-z0-9_-]+$") and math.type(value) == "integer" and value >= 0
           and value <= 65535, "net.send")
    if not p.is_local then return false end
    M.sent[#M.sent + 1] = {name, value}
    return true
  end
  function hod.net.on(name, fn) M.net_on[name] = fn end
  function hod.sound(cue, x, y) M.sounds[#M.sounds + 1] = cue return true end
  local STRIKE_KEYS = {owner = 1, x = 1, y = 1, hw = 1, hh = 1, power = 1, elements = 1, ["repeat"] = 1, key = 1, life = 1,
                       team = 1}
  function hod.strike(t)
    for k in pairs(t) do assert(STRIKE_KEYS[k], "strike field " .. k) end
    local life = t.life or .12
    if t.team == "ally" then assert(t.power < 0 and t.power >= -1e6 and t.elements == nil, "ally strike")
    else assert(t.team == nil and t.power > 0 and t.power <= 1e6, "strike power") end
    assert(t.hw >= 1 and t.hh >= 1 and life >= .01 and life <= .5, "strike ranges")
    assert(t.key == nil or (math.type(t.key) == "integer" and t.key >= 0 and t.key <= 127), "strike key")
    assert(t.elements == nil or (t.elements & 0x1F) == 0, "strike elements")
    local h = {t = t}
    M.strikes[#M.strikes + 1] = h
    return h
  end
  function hod.strike_touched(h) return M.touch end
  function hod.nearest_enemy(x, y, r) if M.enemy then return M.enemy, M.enemy.x, M.enemy.y end end
  function hod.enemy_boxes(t)
    local e = M.enemy
    return e and {{enemy = e, x0 = e.x - 4, y0 = e.y - 4, x1 = e.x + 4, y1 = e.y + 4}} or {}
  end
  function hod.wall(x, y) return false end
  function hod.floor_push(x, y) return y >= M.floor_y and -1 or 0 end
  function hod.body_sprite(p) return 77 end
  M.sprites = {}
  function hod.sprite(path, o) assert(o == nil, "hod.sprite options") M.sprites[#M.sprites + 1] = path return 1 end
  local DRAW_KEYS = {relative = 1, flip = 1, opacity = 1, scale_x = 1, scale_y = 1, tint = 1, blend = 1, list = 1, depth = 1,
                     palette = not NO_PALETTE or nil, palette_of = not NO_PALETTE or nil}
  function hod.draw(sprite, f, x, y, o)
    for k in pairs(o or {}) do assert(DRAW_KEYS[k], "draw option " .. k) end   -- (palette: not in this engine build)
    assert(math.type(f) == "integer" and f >= 0 and f <= 65535, "draw frame")
    M.draws[#M.draws + 1] = {f, x, y, o or {}}
    return true
  end
  M.overrides = {}
  function hod.body_override(p, t)
    for k in pairs(t or {}) do
      assert(k == "frame_map" or k == "palette" or k == "hide" or (k == "palette_of" and not NO_BODY_PAL), "body_override " .. k)
    end
    assert(t == nil or t.palette_of == nil or t.palette_of == "p_wpf0", "body_override palette_of")
    assert(t == nil or t.palette == nil or (math.type(t.palette) == "integer" and t.palette >= 0 and t.palette <= 255))
    M.overrides[#M.overrides + 1] = t or false
    return true
  end
  M.history = nil
  function hod.body_history(p, n) if M.history then return table.unpack(M.history) end end
  function hod.rand_int(a, b) return M.roll end
  M.drained, M.cleared = {}, {}
  function hod.drain_hp(p, hp) assert(hp >= 0 and hp <= 1e6) M.drained[#M.drained + 1] = hp return p.is_local end
  function hod.clear_enemy_shots(p, r, dx, dy) M.cleared[#M.cleared + 1] = {r, dx, dy} return p.is_local end
  function hod.anchor(p, x, y, sec) M.anchors[#M.anchors + 1] = {x, y, sec} return p.is_local end
  local env = setmetatable({hod = hod}, {__index = _G})
  local fn = assert(load_file(DIR .. "dss.lua", "=dss.lua", env))   -- (over 64 KB: not through a Lua string)
  M.ok, M.err = pcall(fn)
  M.env = env
  return M
end
local function mod_of(M, stat)
  for _, h in ipairs(M.mods) do if h.stat == stat then return h end end
end

local function player(action, attribute, t)
  local p = {x = 100, y = 200, hp = 100, hp_max = 250, mp = 50, is_local = true, playtime = 0, owned = {},
             character = "nathan", atk = 20, int = 10, facing = 1,
             fields = {state = 1, motion = 2, ["equip.12"] = action and ITEMS[action].id or 0,
                       ["equip.13"] = attribute and ITEMS[attribute].id or 0}}
  for k, v in pairs(t or {}) do p[k] = v end
  for _, k in ipairs({action, attribute}) do if k then p.owned[ITEMS[k].id] = p.owned[ITEMS[k].id] or 1 end end
  return p
end
local DT = 1 / 60
local function step(M, p, held, pressed)
  held = held or 0
  local r = M.events.input(p, held, pressed or held, 0)
  M.events.before_update(p, DT)
  M.events.after_update(p, DT)
  return r
end

-- ---- loading -----------------------------------------------------------------------------------------------------
local M = mock(true)
check(M.ok, "dss.lua loads (" .. tostring(M.err) .. ")")
for _, ev in ipairs({"character_spawn", "before_update", "after_update", "input", "attack", "hurt", "mastery", "equip"}) do
  check(M.events[ev] and M.filters[ev].filter.character == "nathan", "handler " .. ev .. " with the character filter")
end
local D = M.env.DSS
check(D and D.card_id.mercury == 0x6CD and D.card_id.pluto == 0x6E1, "cards from the loader's items")
local S = D.S
check(S.cost.mercury[1] == 2 and S.cost.uranus[1] == 40 and S.cost.crash[1] == 10,
      "costs: Dana's ROM costs x .25, rounded up (Mercury 2, Uranus 40, Item Crash 10)")

-- ---- Mercury + Salamander --------------------------------------------------------------------------------------
local p = player("mercury", "salamander")
M.events.character_spawn(p)
step(M, p)
local _, s = D.state_of(p)
check(s.action == 0 and s.attribute == 0 and not s.enabled, "Mercury + Salamander equipped, off")
local r = step(M, p, 0x100 | 0x20)
check(r and r.buttons == 0x20, "RB never reaches the game (attack does)")
check(s.enabled and near(s.cast, 0.5), "RB edge: on, the cast pose (dss_art.cast_seconds) running")
r = step(M, p, 0x100)
check(r and r.buttons == 0 and r.pressed == 0, "while the cast pose plays nothing reaches the game")
check(s.enabled, "holding RB is no second edge")
for _ = 1, 40 do step(M, p) end
check(s.cast == 0 and s.pulse > 0, "the cast ends, the gold pulse runs")
local str = mod_of(M, "str")
check(near(str.scale, 1.05), "Mercury STR x 1.05 x PairDamage (level 1)")
check(near(mod_of(M, "mp_regen").add, 1), "MP regen +1/s (Dana's 2.0 on Simon's 1.0)")
-- a swing: motion 187 in state 23
p.fields.state, p.fields.motion = 23, 187
local mp0 = p.mp
step(M, p, 0x20)
check(near(p.mp, mp0 - 2), "a swing pays Mercury + Salamander's 2 MP")
check(D.fire(s), "the swing is paid: the pair fires")
local last = M.maps[#M.maps]
check(last and last[187] == 111 and last[192] == 116, "paid swing: motions 187-192 play the pair's slots")
check(M.clips[#M.clips] == 2, "the whip's clip 2 + attribute x 3 + pose (0)")
local add = M.events.attack(p, {})
check(add and add.add_elements == 0x100, "the whip's hit gets the fire bit 0x100")
step(M, p, 0x20)
check(near(p.mp, mp0 - 2), "the same swing is paid once")
p.fields.state, p.fields.motion = 1, 2
step(M, p)
check(not D.fire(s) and M.maps[#M.maps] == false, "swing over: unpaid, the motions back to native")
step(M, p, 0x100)
check(not s.enabled and near(s.fade, 32 / S.cotm_hz - 0, 1e-3) or near(s.fade, 32 / S.cotm_hz - DT, 1e-3),
      "a second RB edge: off, the white fade (32 ticks)")
check(near(str.scale, 1), "off: STR back to x1")

-- ---- Venus + Black Dog: the timed drain, STR / DEF -----------------------------------------------------------------
M = mock(true) D = M.env.DSS
p = player("venus", "black-dog", {mp = 10})
M.events.character_spawn(p)
step(M, p) step(M, p, 0x100)
_, s = D.state_of(p)
check(s.enabled, "Venus + Black Dog on")
local per = 8736 / 65536 * 59.72750057 * .25
check(near(D.test.drain(s), per, 1e-9), "drain 8736 (16.16 per CotM frame) x .25 = " .. string.format("%.4f", per) .. " MP/s")
check(near(mod_of(M, "str").scale, 1.41) and near(mod_of(M, "def").scale, .5), "Venus + Black Dog: STR x1.41, DEF x.5")
local before = p.mp
step(M, p)
check(near(before - p.mp, per * DT, 1e-9), "one update drains MP/s x dt")
p.mp = 0.00001
step(M, p)
check(not s.enabled, "out of MP: off")

-- ---- pair level 9: the bonus part grows ---------------------------------------------------------------------------
M = mock(true) D = M.env.DSS
p = player("venus", "salamander")
p.owned[ITEMS.venus.id], p.owned[ITEMS.salamander.id] = 9, 9
M.events.character_spawn(p)
step(M, p) step(M, p, 0x100) step(M, p)
_, s = D.state_of(p)
check(s.level == 9, "pair level = the average of the two cards' copies (9)")
check(near(mod_of(M, "str").scale, 1.24), "Venus + Salamander STR 112 % -> 100 + 12 x 2 at level 9")

-- ---- Uranus: the summon's cost at its start ------------------------------------------------------------------------
M = mock(true) D = M.env.DSS
p = player("uranus", "salamander", {mp = 60})
M.events.character_spawn(p)
step(M, p) step(M, p, 0x100)
_, s = D.state_of(p)
check(s.enabled and near(p.mp, 20) and near(s.cast, 448 / 59.72750057, 1e-4),
      "Uranus + Salamander: 40 MP at the start, 448 ticks")
check(M.sounds[#M.sounds] == "VX_NAT_S349", "the summon sound 349")

-- ---- step 4's engine calls (1b874c5): weapon_atk, drain_hp, clear_enemy_shots --------------------------------------
local function turn_on(m, q, n)
  m.events.character_spawn(q)
  step(m, q) step(m, q, 0x100)
  for _ = 1, n or 0 do step(m, q) end
  local _, st = m.env.DSS.state_of(q)
  return st
end
M = mock(true) D = M.env.DSS
p = player("apollo", "salamander", {mp = 50, weapon_atk = 12})
s = turn_on(M, p)
local bm
for i = 1, 16 do if s.pool and s.pool[i] then bm = s.pool[i] end end
check(bm and bm.power == 23, "magic power from p.weapon_atk: 18 + (18/64 + .25) x 10 = 23")
M = mock(true) D = M.env.DSS
p = player("jupiter", "black-dog", {mp = 50})
s = turn_on(M, p, 160)
check(#M.drained == 2 and near(M.drained[1], 2.5), "Jupiter + Black Dog: 1 % of 250 HP a second (drain_hp)")
M = mock(true) D = M.env.DSS
p = player("jupiter", "unicorn", {mp = 50})
s = turn_on(M, p, 40)
local cl = M.cleared[#M.cleared]
check(cl and cl[1] == 32 and cl[2] == 0 and cl[3] == -26, "Jupiter + Unicorn: the holy barrier clears enemy shots within 32 px")
M = mock(true) D = M.env.DSS
p = player("uranus", "salamander", {mp = 60})
M.events.character_spawn(p)
step(M, p) step(M, p, 0x100)
_, s = D.state_of(p)

-- ---- step 5: Uranus' summon ----------------------------------------------------------------------------------------
local function strikes_since(m, n0, f)
  local out = {}
  for i = n0 + 1, #m.strikes do if not f or f(m.strikes[i].t) then out[#out + 1] = m.strikes[i].t end end
  return out
end
check(M.anchors[1] and M.anchors[1][1] == 100 and M.anchors[1][2] == 200 and near(M.anchors[1][3], 448 / 59.72750057, 1e-4),
      "Uranus: the start anchors him where he stands for the 448 ticks")
local ust = M.strikes[#M.strikes]
check(ust and near(ust.t.x, 140) and near(ust.t.y, 170) and ust.t.hw == 10 and ust.t.hh == 5 and ust.t.power == 25
      and ust.t.elements == 0x100 and ust.t.key == 0 and near(ust.t["repeat"], 12 / 59.72750057, 1e-6),
      "the first tick's particle strikes at its box, power 20 + (20/64 + .25) x 10 = 25, fire, key id % 4, repeat 12 ticks")
local nu = #M.strikes
for _ = 1, 58 do step(M, p) end
check(#M.strikes - nu == 57 and M.sounds[#M.sounds] ~= "VX_NAT_S350", "one strike per CotM tick (60 Hz updates skip one); no sound before 1 s")
step(M, p) step(M, p) step(M, p)
check(M.sounds[#M.sounds] == "VX_NAT_S350", "at 1 s the attribute's sound (350)")
for _ = 1, 60 do step(M, p) end
nu = #M.strikes
step(M, p)
check(#M.strikes == nu, "past the timeline's particles: no strikes")
for _ = 1, 340 do step(M, p) end
check(not s.enabled and s.summon == nil and #M.anchors == 1, "448 ticks: over; the anchor ran out by itself")
-- cut short: the card taken off lets him go
M = mock(true) D = M.env.DSS
p = player("uranus", "golem", {mp = 60})
M.events.character_spawn(p)
step(M, p) step(M, p, 0x100)
_, s = D.state_of(p)
check(s.summon ~= nil and M.strikes[#M.strikes].t.power == 28, "Uranus + Golem: power x 1.12 (28), no element")
p.fields["equip.13"] = 0
step(M, p)
check(s.summon == nil and #M.anchors == 2 and M.anchors[2][1] == nil, "cut short: the anchor released at once")
-- Unicorn: at 1 s, 16 % of max HP for him and an ally strike
M = mock(true) D = M.env.DSS
p = player("uranus", "unicorn", {mp = 60})
M.events.character_spawn(p)
step(M, p) step(M, p, 0x100)
nu = #M.strikes
for _ = 1, 61 do step(M, p) end
local ally = strikes_since(M, nu, function(t) return t.team == "ally" end)
check(#strikes_since(M, nu) == 1 and #ally == 1 and ally[1].power == -40 and ally[1].hw == 160 and ally[1].hh == 90
      and near(ally[1].y, 160), "Uranus + Unicorn: no particles; at 1 s one ally strike -40 (160 x 90 at y - 40)")
check(M.heals[#M.heals] == 40 and M.sounds[#M.sounds] == "VX_NAT_S352", "and 16 % of 250 = 40 HP for him, sound 352")
-- Black Dog: a touched particle gives the enemy an aura (one strike, magic x .22) and heals him 1 %
M = mock(true) D = M.env.DSS
p = player("uranus", "black-dog", {mp = 60})
M.events.character_spawn(p)
step(M, p) step(M, p, 0x100)
_, s = D.state_of(p)
M.enemy, M.touch = {x = 140, y = 175}, true
nu = #M.strikes
step(M, p)
M.touch = false
local aura = strikes_since(M, nu, function(t) return t.hh == 16 end)
check(#aura == 1 and aura[1].power == 7 and aura[1].elements == 0x1000 and near(aura[1].y, 175 - 20 - 8, 1e-6),
      "Black Dog: the enemy struck gets an aura strike, magic x .22 = 7, its element, 20 px up")
check(M.heals[#M.heals] == 2, "each new enemy struck heals 1 % of 250 (2)")
local heals = #M.heals
step(M, p) step(M, p)
check(#strikes_since(M, nu, function(t) return t.hh == 16 end) == 1, "the aura strikes once")
check(#M.heals == heals, "untouched strikes heal nothing")
-- one particle (its id over three ticks) heals once per enemy however many of its strikes touch; the next id again
M = mock(true) D = M.env.DSS
p = player("uranus", "black-dog", {mp = 60})
M.events.character_spawn(p)
step(M, p) step(M, p, 0x100)
M.enemy, M.touch = {x = 140, y = 175}, true
heals = #M.heals
step(M, p) step(M, p) step(M, p)
check(#M.heals == heals + 2, "Black Dog: one particle's strikes touching the same enemy heal once (and its aura once)")
step(M, p) step(M, p)
check(#M.heals == heals + 3, "the next particle (a new id) heals again; the enemy's aura is not renewed")
M.touch = false

-- ---- step 6: drawing ------------------------------------------------------------------------------------------------
local function last_draw(m, f) for i = #m.draws, 1, -1 do if m.draws[i][1] == f then return m.draws[i] end end end
local function last_override(m) return m.overrides[#m.overrides] end
-- the pulse on a tintable frame: the gold rows; frame 10's effect layer
M = mock(true) D = M.env.DSS
p = player("mercury", "salamander", {mp = 50, body = {frame = 10}})
s = turn_on(M, p, 70)
local ov = last_override(M)
check(ov and ov.palette and ov.palette >= 16 and ov.palette < 16 + 64 and ov.frame_map == nil,
      "Mercury on, frame 10 (tintable): the gold pulse rows (16 + level - 1)")
check(last_draw(M, 4000) ~= nil, "frame 10's effect layer drawn over him")
p.body.frame = 3
step(M, p)
check(last_override(M) == false, "frame 3 (not tintable): the override cleared")
M.events.draw_body(p, 3, 7)
step(M, p)
ov = last_override(M)
check(ov and ov.palette == 96, "his costume 8 (row 7): the costume rows (96)")
-- the white fade when he turns it off
p.body.frame = 10
M.events.draw_body(p, 10, 0)
step(M, p, 0x100)
ov = last_override(M)
check(ov and ov.palette and ov.palette >= 80 and ov.palette < 96, "off: the white fade rows (80 + level - 1)")
-- Uranus: the body hidden, the floating body drawn behind (60 px up when risen)
M = mock(true) D = M.env.DSS
p = player("uranus", "salamander", {mp = 60, body = {frame = 10}})
s = turn_on(M, p, 60)
check(last_override(M) and last_override(M).hide == true, "Uranus: his body hidden while summoning")
local fb = last_draw(M, 611)
check(fb and near(fb[3], 140, 1e-6) and fb[4].relative == "before_body", "the floating body (kSummonFloat) drawn 60 px up")
for _ = 1, 400 do step(M, p) end
check(last_override(M) == false or not last_override(M).hide, "the summon over: the body shown again")
-- Apollo: the cast body through the frame map
M = mock(true) D = M.env.DSS
p = player("apollo", "salamander", {mp = 50, body = {frame = 10}})
s = turn_on(M, p)
ov = last_override(M)
check(ov and ov.frame_map and ov.frame_map[10] and ov.frame_map[10] >= 5533 and ov.frame_map[10] <= 5537,
      "Apollo: the cast body mapped over the frame the game draws")
p.body.frame = ov.frame_map[10]   -- (if the game keeps the frame it drew: the map's target reads back)
step(M, p)
ov = last_override(M)
check(ov and ov.frame_map and ov.frame_map[10] ~= nil, "a mapped frame read back: still mapped from the anim's frame")
local n_ov = #M.overrides
step(M, p)
M.events.stage_start()
step(M, p)
check(#M.overrides > n_ov, "a new stage: the override sent again (the engine dropped it)")
-- Pluto + Golem: the shadow echo from the body history
M = mock(true) D = M.env.DSS
p = player("pluto", "golem", {mp = 50, body = {frame = 10}})
M.history = {90, 200, 12, -1}
s = turn_on(M, p, 5)
local echo = last_draw(M, 12)
check(echo and echo[2] == 90 and echo[4].flip == true and echo[4].palette == 1, "Pluto + Golem: the echo 8 updates back, palette row 1")
M = mock(true) D = M.env.DSS
p = player("apollo", "golem", {mp = 50, body = {frame = 10}})
s = turn_on(M, p)
local fxd = last_draw(M, 5641) or last_draw(M, 5642)
check(fxd and fxd[4].palette_of == "p_wpf0" and fxd[4].palette == nil,
      "Apollo + Golem's fields (shared effect frames) drawn with p_wpf0's palette")
check(#M.sprites == 1 and M.sprites[1] == "data/opd/weapon/wp/p_wpf0.opd",
      "p_wpf0 (the effect palette's resource) loaded as a mod sprite at load")
-- Pluto + Black Dog: drawn as the Skeleton (fx 99's sequence over the anim's frame); Mars + Serpent's swing effect
M = mock(true) D = M.env.DSS
p = player("pluto", "black-dog", {mp = 50, body = {frame = 10}})
s = turn_on(M, p, 40)
ov = last_override(M)
check(ov and ov.frame_map and (ov.frame_map[10] == 5641 or ov.frame_map[10] == 5642), "Pluto + Black Dog: the Skeleton's frames")
check(ov and ov.palette_of == "p_wpf0" and ov.palette == nil, "Pluto + Black Dog: the Skeleton's frames with p_wpf0's palette, row 0")
NO_BODY_PAL = true
M = mock(true) D = M.env.DSS
p = player("pluto", "black-dog", {mp = 50, body = {frame = 10}})
s = turn_on(M, p, 40)
ov = last_override(M)
local nbw = 0
for _, l in ipairs(M.logs) do if l:find("takes no palette_of", 1, true) then nbw = nbw + 1 end end
check(ov and ov.frame_map and ov.palette_of == nil and nbw == 1,
      "no body_override palette_of on the engine: one warning, the Skeleton's frames still mapped")
NO_BODY_PAL = false
M = mock(true) D = M.env.DSS
p = player("mars", "serpent", {mp = 50, body = {frame = 10}})
s = turn_on(M, p, 40)
p.fields.state, p.fields.motion = 23, 187
step(M, p, 0x20) step(M, p)
local me = last_draw(M, 5641) or last_draw(M, 5642)
check(me and me[4].palette_of == "p_wpf0", "Mars + Serpent: the swing's effect layer (fx 31) with the effect palette")
-- an engine without draw palettes: one warning, the layers drawn without them
NO_PALETTE = true
M = mock(true) D = M.env.DSS
p = player("pluto", "golem", {mp = 50, body = {frame = 10}})
M.history = {90, 200, 12, -1}
s = turn_on(M, p, 5)
echo = last_draw(M, 12)
check(echo and echo[4].palette == nil and #M.logs == 1, "no draw palettes on the engine: one warning, row 0")
NO_PALETTE = false
-- Neptune: the flash after a resisted hit
M = mock(true) D = M.env.DSS
p = player("neptune", "salamander", {mp = 50, body = {frame = 10}})
s = turn_on(M, p, 40)
M.events.hurt(p, nil, 30, 0x100, 0)
step(M, p)
check(last_draw(M, 5510) ~= nil or last_draw(M, 5511) ~= nil, "Neptune: the flash drawn after a resisted hit")

-- an older art run without the body tables: one warning, the pool still drawn, no override
local saved_body = ART.body
ART.body = nil
M = mock(true) D = M.env.DSS
check(M.ok and #M.logs == 1 and M.events.draw_body == nil, "dss_art without body tables: one warning, no draw_body handler")
p = player("apollo", "salamander", {mp = 50, body = {frame = 10}})
s = turn_on(M, p)
check(#M.overrides == 0 and #M.draws > 0, "no body tables: no body override, the pool drawn")
ART.body = saved_body

-- ---- step 7: Card Swap and the menus ---------------------------------------------------------------------------------
M = mock(true) D = M.env.DSS
check(M.menu["martial.11"] == "345{attack}", "the Martial Arts page's Tackle row (art 11 from commands.json)")
p = player("mercury", "salamander", {mp = 50, body = {frame = 10}})
p.owned[ITEMS.venus.id], p.owned[ITEMS.diana.id], p.owned[ITEMS.serpent.id] = 1, 1, 1
s = turn_on(M, p, 1)
local fo = M.footers[ITEMS.salamander.id]
check(fo and fo[1] == 1 and fo[2] == 2 and M.texts[ITEMS.salamander.id] == 0x440E0014,
      "footer LV. 1 MP 2 for Mercury + Salamander; its description the pair's text")
check(M.texts[ITEMS.serpent.id] == 0x440E0014 + 1 and M.footers[ITEMS.serpent.id][2] == 1, "Serpent: pair text + 1, MP 1")
r = M.events.input(p, 0x40, 0x40, 0)
M.events.before_update(p, DT) M.events.after_update(p, DT)
check(r and r.buttons == 0 and #M.equips == 0, "Y held: the swap shows, nothing equipped yet")
check(last_draw(M, 5900) and last_draw(M, 5921) and last_draw(M, 5900)[4].list == 6 and last_draw(M, 5900)[4].depth == 60000,
      "both cards drawn over him (Mercury 5900, Salamander 5921: list 6, depth 60000)")
r = M.events.input(p, 0x40 | 2, 2, 0)
M.events.before_update(p, DT) M.events.after_update(p, DT)
check(r and r.buttons & 0xF == 0 and M.equips[1] and M.equips[1][1] == 12 and M.equips[1][2] == ITEMS.venus.id,
      "Y + right: the next owned Action card (Venus); the D-pad never reaches the game")
M.events.input(p, 0x40, 0, 0) M.events.before_update(p, DT) M.events.after_update(p, DT)
M.events.input(p, 0x40 | 1, 1, 0) M.events.before_update(p, DT) M.events.after_update(p, DT)
M.events.input(p, 0x40, 0, 0) M.events.before_update(p, DT) M.events.after_update(p, DT)
M.events.input(p, 0x40 | 1, 1, 0) M.events.before_update(p, DT) M.events.after_update(p, DT)
check(M.equips[3] and M.equips[3][2] == ITEMS.diana.id, "Y + left twice from Venus: Mercury, then Diana (wraps)")
M.events.input(p, 0x40 | 8, 8, 0) M.events.before_update(p, DT) M.events.after_update(p, DT)
check(M.equips[4] and M.equips[4][1] == 13 and M.equips[4][2] == ITEMS.serpent.id, "Y + down: the next Attribute card (Serpent)")
local was_on = s.enabled
M.events.input(p, 0x40 | 0x100, 0x100, 0) M.events.before_update(p, DT) M.events.after_update(p, DT)
check(s.enabled == was_on, "RB while the cards show: no toggle")
M.events.input(p, 0x40, 0, 0) M.events.before_update(p, DT) M.events.after_update(p, DT)
fo = M.footers[ITEMS.salamander.id]
check(fo and fo[2] == S.pair_menu_mp[41] and M.texts[ITEMS.salamander.id] == 0x440E0014 + 40,
      "Diana equipped: the footers and texts follow (row 4)")
-- the equip menu (no update running): the equip event refreshes the rows
p.fields["equip.12"] = ITEMS.mercury.id
M.events.equip(p, 12, ITEMS.mercury.id)
check(M.footers[ITEMS.salamander.id][2] == 2 and M.texts[ITEMS.salamander.id] == 0x440E0014,
      "the equip event (paused equip menu): the rows follow at once")
-- Pluto + Salamander's footer: the B sub-weapon's Item Crash cost
M = mock(true) D = M.env.DSS
p = player("pluto", "salamander", {mp = 50})
p.fields["equip.8"] = 0x60F
s = turn_on(M, p, 1)
check(M.footers[ITEMS.salamander.id][2] == S.cost.crash[1], "Pluto + Salamander: MP = the knife's Item Crash cost")
-- the whip's clip only on its row 0x91
M = mock(true) D = M.env.DSS
p = player("mercury", "salamander", {mp = 50})
s = turn_on(M, p, 40)
p.fields.state, p.fields.motion = 23, 187
step(M, p, 0x20)
check(M.clips[#M.clips] == 2 and M.clip_rows[#M.clip_rows] == 0x91, "the whip's clip for weapon row 0x91 only")
-- no dss-text: one warning, footers but no texts
NO_TEXT = true
M = mock(true) D = M.env.DSS
check(M.ok and #M.logs == 1, "no dss-text data: one warning")
p = player("mercury", "salamander", {mp = 50})
s = turn_on(M, p, 1)
check(M.footers[ITEMS.salamander.id] ~= nil and next(M.texts) == nil, "no dss-text: footers set, descriptions left alone")
NO_TEXT = false

-- ---- step 8: online ---------------------------------------------------------------------------------------------------
local function sent(m, name)
  local out = {}
  for _, e in ipairs(m.sent) do if e[1] == name then out[#out + 1] = e[2] end end
  return out
end
local function copy_of(action, attribute)   -- (another machine's Nathan: its equipment can't be read here)
  local q = player(nil, nil, {is_local = false, mp = 50, body = {frame = 10}})
  q.owned = {}
  return q
end
M = mock(true) D = M.env.DSS
p = player("mercury", "salamander", {mp = 50})
s = turn_on(M, p, 1)
local ds = sent(M, "dss")
check(ds[#ds] == 1 | 0 << 1 | 0 << 5 | 2 << 9, "the owner announces on + Mercury + Salamander + level 1 (\"dss\")")
local nds = #ds
for _ = 1, 60 do step(M, p) end
check(#sent(M, "dss") == nds, "no change: nothing sent within 2 s")
for _ = 1, 70 do step(M, p) end
check(#sent(M, "dss") == nds + 1, "every 2 s the state is sent again")
-- a copy follows: on at the announced edge, a swing derived from the native whip without MP
local q = copy_of()
M.events.character_spawn(q)
M.net_on.dss(q, 0 | 0 << 1 | 0 << 5 | 2 << 9)
step(M, q)
local _, qs = D.state_of(q)
check(not qs.enabled and qs.action == 0 and qs.attribute == 0, "a copy: the announced pair (off)")
M.net_on.dss(q, 1 | 0 << 1 | 0 << 5 | 6 << 9)
step(M, q)
check(qs.enabled and qs.level == 3, "the announced edge turns the copy on, at the announced level (3)")
for _ = 1, 40 do step(M, q) end
q.fields.state, q.fields.motion = 23, 187
step(M, q)
check(qs.paid_swing and q.mp == 50 and M.maps[#M.maps] and M.maps[#M.maps][187] == 111,
      "the copy's swing: paid without MP, the pair's whip poses")
M.net_on.dss(q, 0 | 0 << 1 | 0 << 5 | 6 << 9)
q.fields.state, q.fields.motion = 1, 2
step(M, q)
check(not qs.enabled, "announced off: the copy turns off")
-- a copy's direct cast: Apollo's bomb, no MP, no strikes
M = mock(true) D = M.env.DSS
q = copy_of()
M.events.character_spawn(q)
M.net_on.dss(q, 0 | 7 << 1 | 0 << 5 | 2 << 9)
step(M, q)
M.net_on.cast(q, 7)
local n_strikes = #M.strikes
step(M, q)
_, qs = D.state_of(q)
local bombs = 0
for i = 1, 16 do if qs.pool and qs.pool[i] and qs.pool[i].kind == 2 then bombs = bombs + 1 end end
check(bombs == 1 and q.mp == 50 and #M.strikes == n_strikes, "a copy casts the announced Apollo bomb (no MP, no strikes)")
-- the owner's cast is announced
p = player("apollo", "salamander", {mp = 50})
s = turn_on(M, p)
local cs = sent(M, "cast")
check(cs[#cs] == 7, "the owner's direct cast is announced (\"cast\" 7)")
local dd = sent(M, "dss")
check(dd[#dd] & 1 == 0, "a direct pair announces off (its cast pose is told by \"cast\")")
-- Uranus: a late copy doesn't start the summon midway; a new edge does
M = mock(true) D = M.env.DSS
q = copy_of()
M.events.character_spawn(q)
M.net_on.dss(q, 1 | 2 << 1 | 0 << 5 | 2 << 9)
step(M, q)
_, qs = D.state_of(q)
check(not qs.enabled and qs.summon == nil, "Uranus: the first word heard (on) starts no summon on a late copy")
M.net_on.dss(q, 0 | 2 << 1 | 0 << 5 | 2 << 9) step(M, q)
M.net_on.dss(q, 1 | 2 << 1 | 0 << 5 | 2 << 9) step(M, q)
check(qs.enabled and qs.summon ~= nil and #M.anchors == 0, "a new edge: the copy summons (no anchor: its owner's machine holds him)")
-- Venus on, then Apollo (direct: announced off), then Uranus on: the copy still sees the edge
M = mock(true) D = M.env.DSS
q = copy_of()
M.events.character_spawn(q)
M.net_on.dss(q, 1 | 1 << 1 | 0 << 5 | 2 << 9) step(M, q)
M.net_on.dss(q, 0 | 7 << 1 | 0 << 5 | 2 << 9) step(M, q)
M.net_on.dss(q, 1 | 2 << 1 | 0 << 5 | 2 << 9) step(M, q)
_, qs = D.state_of(q)
check(qs.summon ~= nil, "Venus on, Apollo (off), Uranus on: the copy summons")
-- the big bone: the owner rolls and tells; the copy throws it big
M = mock(true) D = M.env.DSS
p = player("pluto", "black-dog", {mp = 50})
s = turn_on(M, p, 60)
M.roll = 0
p.fields.state, p.fields.motion = 23, 187
step(M, p, 0x20)
check(#sent(M, "bone") == 1, "a big bone rolled: \"bone\" sent")
q = copy_of()
M.events.character_spawn(q)
M.net_on.dss(q, 1 | 4 << 1 | 9 << 5 | 2 << 9)
step(M, q)
M.net_on.bone(q, 1)
q.fields.state, q.fields.motion = 23, 187
step(M, q)
_, qs = D.state_of(q)
check(qs.bone == 2, "the copy's swing throws the announced big bone")
for _ = 1, 20 do step(M, q) end
M.net_on.bone(q, 1)
q.fields.motion = 188
step(M, q)
check(qs.bone == 1 or qs.bone == 0, "a bone message late for a bone just thrown: the next swing's is small")
check(M.net_on.dss(q, 0xFFFF) == nil and qs.action == 4, "an out-of-range word is ignored")

-- ---- incoming damage ------------------------------------------------------------------------------------------------
local function hurt_case(action, attribute, amount, elements)
  local m = mock(true)
  local q = player(action, attribute, {mp = 50})
  m.events.character_spawn(q)
  step(m, q) step(m, q, 0x100)
  for _ = 1, 40 do step(m, q) end
  return m, q, m.events.hurt(q, nil, amount, elements or 0, 0)
end
local _, _, h = hurt_case("pluto", "unicorn", 30)
check(h and h.cancel, "Pluto + Unicorn (8): no damage")
_, _, h = hurt_case("neptune", "salamander", 30, 0x100)
check(h and near(h.amount, 15), "Neptune + Salamander: fire x.5")
_, _, h = hurt_case("neptune", "mandragora", 30, 0x20)
check(h and near(h.amount, 15), "Neptune + Mandragora: slash x.5")
_, _, h = hurt_case("neptune", "salamander", 30, 0x200)
check(h and near(h.amount, 30), "Neptune + Salamander: ice untouched")
_, _, h = hurt_case("jupiter", "thunderbird", 30)
check(h and near(h.amount, 15), "Jupiter + Thunderbird (7): x.5")
_, _, h = hurt_case("pluto", "black-dog", 30)
check(h and h.amount == 1000000, "Pluto + Black Dog (9): any hit kills")
local mj, qj
mj, qj, h = hurt_case("jupiter", "golem", 30)
check(h and near(h.amount, 30), "Jupiter + Golem (3): the first hit lands")
h = mj.events.hurt(qj, nil, 30, 0, 0)
check(h and h.cancel, "Jupiter + Golem: 4 s without damage after a hit")
_, _, h = hurt_case("jupiter", "cockatrice", 30)
check(h and h.strip_status == 0x8000, "Jupiter + Cockatrice (4): the stone/poison bit stripped")

-- ---- DSS gaps 2: speed limits, the held spin's scale, Pluto + Mandragora's mastery --------------------------------
local function on_pair(action, attribute)
  local m = mock(true)
  local q = player(action, attribute, {mp = 50})
  m.events.character_spawn(q)
  step(m, q) step(m, q, 0x100)
  for _ = 1, 40 do step(m, q) end
  return m, q
end
local mm, qq = on_pair("pluto", "griffin")
local sp = mod_of(mm, "speed")
check(sp.at_least == 200 and sp.at_most == nil and sp.add == 0, "Pluto + Griffin: speed at least 200 %")
step(mm, qq, 0x100) step(mm, qq)
check(sp.at_least == nil, "off: the limit cleared")
mm, qq = on_pair("jupiter", "cockatrice")
sp = mod_of(mm, "speed")
check(sp.at_most == 50 and sp.at_least == nil, "Jupiter + Cockatrice: speed at most 50 %")
mm, qq = on_pair("mercury", "griffin")
qq.fields.state, qq.fields.motion = 23, 187
step(mm, qq, 0x20)
qq.fields.motion = 191
step(mm, qq, 0x20) step(mm, qq, 0x20)
local ar = mm.events.attack(qq, {})
check(ar and ar.scale == .63 and ar.add_elements == nil, "Mercury + Griffin: the held spin hits x.63 (Griffin has no element)")
mm, qq = on_pair("mercury", "thunderbird")
qq.fields.state, qq.fields.motion = 23, 187
step(mm, qq, 0x20)
ar = mm.events.attack(qq, {})
check(ar and ar.scale == nil and ar.add_elements == 0x400, "Mercury + Thunderbird swing: element, no scale")
qq.fields.motion = 191
step(mm, qq, 0x20) step(mm, qq, 0x20)
ar = mm.events.attack(qq, {})
check(ar and ar.scale == .01, "Mercury + Thunderbird held spin: x.01")
mm, qq = on_pair("pluto", "mandragora")
local got = {}
for i = 1, 5 do got[i] = mm.events.mastery(qq, 2, 3, 2) end
check(got[1] == 2 and got[2] == 2 and got[3] == 3 and got[4] == 2 and got[5] == 3, "Pluto + Mandragora: +20 % of 2 points, the fifths carried")
check(mm.events.mastery(qq, 6, 3, 10) == nil, "Pluto + Mandragora: glyph mastery unchanged")
check(mm.events.mastery(qq, 2, 4, 10) == 12, "another sub-weapon: its own carry")
mm, qq = on_pair("pluto", "salamander")
check(mm.events.mastery(qq, 2, 3, 10) == nil, "another pair: no bonus")

-- ---- Pluto + Manticore: half a sub-weapon's MP back ------------------------------------------------------------------
M = mock(true) D = M.env.DSS
p = player("pluto", "manticore", {mp = 50})
M.events.character_spawn(p)
step(M, p) step(M, p, 0x100)
for _ = 1, 40 do step(M, p) end
M.events.input(p, 0, 0, 0)
M.events.before_update(p, DT)
p.mp = p.mp - 10   -- (the native update throws a 10 MP sub-weapon)
M.events.after_update(p, DT)
check(M.restored[#M.restored] == 5, "Pluto + Manticore: 10 MP thrown, 5 back")

-- ---- step 4: the shots ------------------------------------------------------------------------------------------
local function pool(st)
  local out = {}
  for i = 1, 16 do if st.pool and st.pool[i] then out[#out + 1] = st.pool[i] end end
  return out
end
local function kinds(st, k) local n = 0 for _, q in ipairs(pool(st)) do if q.kind == k then n = n + 1 end end return n end
local function on(m, q, n)
  m.events.character_spawn(q)
  step(m, q) step(m, q, 0x100)
  for _ = 1, n or 0 do step(m, q) end
  local _, st = m.env.DSS.state_of(q)
  return st
end
-- Apollo + Salamander: the RB edge throws the bomb (a direct cast), it falls, bursts on the floor
M = mock(true) D = M.env.DSS
p = player("apollo", "salamander", {mp = 50})
s = on(M, p)
check(kinds(s, 2) == 1 and near(p.mp, 50 - S.cost.apollo[1]), "Apollo + Salamander: RB throws one bomb, pays its MP")
check(s.enabled and near(s.cast, 22 / S.cotm_hz, 1e-3), "the cast lasts the Apollo body's 22 ticks")
local bomb = pool(s)[1]
step(M, p) step(M, p, 0x100)
check(kinds(s, 2) == 1, "a second RB edge during the cast throws nothing")
check(bomb.vx > 0 and bomb.vy < 0 and bomb.power == 37, "the bomb flies forward and up; power 30 + (30/64 + .25) x 10 = 37")
M.floor_y = 230
for _ = 1, 60 do step(M, p) if kinds(s, 3) > 0 then break end end
check(kinds(s, 3) == 1 and M.sounds[#M.sounds] == "VX_NAT_S322", "the bomb bursts on the floor (sound 322)")
local n0 = #M.strikes
check(n0 > 0 and M.strikes[n0].t.hw == 16, "the blast strikes (16 x 16: its frames have no shared bounds)")
check(#M.draws > 0 and M.draws[#M.draws][1] >= 5500, "the pool is drawn from his body sprite")
step(M, p) step(M, p, 0x100)
check(kinds(s, 2) == 1, "after the cast another RB edge throws again (no armed state)")

-- Apollo + Golem: five fields
M = mock(true) D = M.env.DSS
p = player("apollo", "golem", {mp = 50})
s = on(M, p)
check(kinds(s, 12) == 5, "Apollo + Golem: five fields")

-- Diana + Salamander: a paid swing throws the fire 16 ticks in; a touched shot puffs
M = mock(true) D = M.env.DSS
p = player("diana", "salamander", {mp = 50})
s = on(M, p, 60)
p.fields.state, p.fields.motion = 23, 187
local mp1 = p.mp
step(M, p, 0x20)
check(near(p.mp, mp1 - S.cost.diana[1]) and s.paid_swing, "Diana + Salamander: the swing pays " .. S.cost.diana[1] .. " MP")
for _ = 1, 16 do step(M, p) end
check(kinds(s, 1) == 1 and pool(s)[1].art == "diana", "16 ticks in: the fire shot")
n0 = #M.strikes
for _ = 1, 5 do step(M, p) end
check(#M.strikes > n0, "the shot strikes every 4 ticks")
M.touch = true
step(M, p)
check(kinds(s, 6) == 1, "a shot that struck an enemy puffs")
M.touch = false

-- Mars + Salamander: the blade's hit 16 ticks into a paid swing
M = mock(true) D = M.env.DSS
p = player("mars", "salamander", {mp = 50})
s = on(M, p, 60)
p.fields.state, p.fields.motion = 23, 187
step(M, p, 0x20)
n0 = #M.strikes
for _ = 1, 17 do step(M, p) end
local st = M.strikes[#M.strikes]
check(#M.strikes == n0 + 1 and st and st.t.elements == 0x100 and near(st.t.x, 120) and st.t.power == 22,
      "Mars + Salamander: one fire hit at x + 20, power 20 x 1.10 = 22")

-- Jupiter + Salamander: two orbiting shields while on
M = mock(true) D = M.env.DSS
p = player("jupiter", "salamander", {mp = 50})
s = on(M, p, 60)
check(kinds(s, 4) == 2, "Jupiter + Salamander: two orbits")
step(M, p, 0x100) step(M, p)
check(kinds(s, 4) == 0, "off: the orbits go")

-- Saturn + Salamander: the bat; an attack press makes it fire (paid)
M = mock(true) D = M.env.DSS
p = player("saturn", "salamander", {mp = 50})
s = on(M, p, 60)
check(kinds(s, 5) == 1, "Saturn + Salamander: the bat")
local mp2 = p.mp
step(M, p, 0x20)
for _ = 1, 9 do step(M, p) end
check(kinds(s, 1) == 1 and near(p.mp, mp2 - S.cost.saturn[1], 1e-6), "an attack press: the bat's shot, " .. S.cost.saturn[1] .. " MP")

-- Pluto + Salamander: Item Crash with the knife in the B slot
M = mock(true) D = M.env.DSS
p = player("pluto", "salamander", {mp = 50})
p.fields["equip.8"] = 0x60F
s = on(M, p)
check(kinds(s, 7) == 1 and near(p.mp, 50 - S.cost.crash[1]), "Pluto + Salamander: Item Crash (knife), " .. S.cost.crash[1] .. " MP")
for _ = 1, 10 do step(M, p) end
check(kinds(s, 1) >= 2, "the knife crash throws knives")

-- Pluto + Black Dog: a swing throws the bone 15 ticks later
M = mock(true) D = M.env.DSS
p = player("pluto", "black-dog", {mp = 50})
s = on(M, p, 60)
p.fields.state, p.fields.motion = 23, 187
step(M, p, 0x20)
for _ = 1, 16 do step(M, p) end
check(kinds(s, 1) == 1 and pool(s)[1].timing == 0xB0 and pool(s)[1].power == 25, "Pluto + Black Dog: the bone (gravity)")
M.roll = 0
p.fields.motion = 188
step(M, p, 0x20)
for _ = 1, 16 do step(M, p) end
local big
for _, q in ipairs(pool(s)) do if q.power == 9999 then big = q end end
check(big and big.flags & 1 == 0, "a roll of 0: the big bone (9999, through enemies)")
p.hp = 0
step(M, p)
check(#pool(s) == 0, "dead: the pool is empty")

-- an older art run without the shot art: loads with a warning, no shots
NO_SHOT_ART = true
M = mock(true) D = M.env.DSS
check(M.ok and #M.logs == 1 and not D.shots.on, "dss_art without shot art: one warning, no shots")
p = player("apollo", "salamander", {mp = 50})
s = on(M, p)
check(#pool(s) == 0, "no shot art: the RB edge throws nothing")
p = player("pluto", "serpent", {mp = 50})
s = on(M, p, 60)
M.events.input(p, 0x10, 0x10, 0)
M.events.before_update(p, DT)
p.mp = p.mp - 10   -- (a thrown sub-weapon)
local okthrow = pcall(M.events.after_update, p, DT)
check(okthrow and #pool(s) == 0, "no shot art: a Pluto + Serpent throw makes no second one and no error")
NO_SHOT_ART = false

-- no direct cast during a whip attack (states 23-25) or outside states 1-16
M = mock(true) D = M.env.DSS
p = player("apollo", "salamander", {mp = 50})
M.events.character_spawn(p)
step(M, p)
p.fields.state, p.fields.motion = 23, 187
step(M, p, 0x100)
_, s = D.state_of(p)
check(#pool(s) == 0 and near(p.mp, 50), "Apollo: RB during a whip attack casts nothing, costs nothing")
p.fields.state, p.fields.motion = 37, 193
step(M, p) step(M, p, 0x100)
check(#pool(s) == 0, "Apollo: RB in the Tackle (state 37) casts nothing")

-- ---- no art run: loads, no poses ----------------------------------------------------------------------------------
M = mock(false)
check(M.ok and #M.logs == 1, "without dss_art: loads with one warning (" .. tostring(M.logs[1]) .. ")")

print(string.format("%d passed, %d failed", passed, failed))
if failed > 0 then error("failed") end
