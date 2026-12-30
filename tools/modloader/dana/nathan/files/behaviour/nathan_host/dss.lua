-- Nathan's DSS on the Simon character host (DSS_PLAN.md steps 2-8: the core, the modifiers/rules, the shots, Uranus,
-- the drawing, Card Swap and the menus, online). By Dana (danacrysalis), ported with permission: her CVHDmods Nathan, re-created in Lua from the compiled port
-- (tools/nathanmodule/src/nathan_dss_state.h DssState, nathan_dss_guest.h, nathan_progress_guest.h,
-- nathan_module.cpp sub_836D1FC8 / sub_836DBEF8 / the STR/INT/LCK getters, nathan_dss_combinations.h DssSpeedScope /
-- AdjustDssInput, tools/hodproxy/nathan.h E5/E13/X2/X3/E6). Numbers: the data file "dss" (dss.json, made by
-- make_hodmods.nathan_host_dss from the compiled port's constants); the ROM-made motion slots: the data file
-- "dss-art" (the cotm-nathan-art run's dss_art.json; without it no motion remaps and no cast pose). The cards, the
-- Hunter Whip and the Tackle are items of this mod, found by their ids (hod.item("mercury")); the game's own
-- sub-weapons by their names. No item, character or text has a number here.
--
-- The steps share the state kept in hod.vars(p).dss; each later step's section is at the end of the file, filled into
-- a table declared at the top (SHOTS, SUMMONS, DRAW, SWAP, NET), with the DSS table last.
--
-- Differences from the compiled port (the engine as built, 2026-12-01), each a small one:
--   * The swing is seen in after_update, when the whip motion (187-190) starts (README Q10: no swing event yet):
--     one update after Dana's swing-start hook. The MP is paid then.
--   * Modifiers scale the whole value: Venus' STR is not floored (Dana: floor(STR x percent / 100)); INT / LCK x 1.25
--     the same.
--   * Speed pairs are limits on the speed chain (DSS gaps 2: Pluto + Griffin at least 200 %, Jupiter + Cockatrice at
--     most 50 %), Dana's max(boots, +100) / min(boots, -50): exact on the Simon host, whose module never writes them.
--   * Pluto + Manticore's half sub-weapon cost is a refund of half of the MP the native update spent (as the compiled
--     port's X5), within the update and between updates, minus the Tackle's own price (state 37 entered).
local S = hod.data("dss")
local okart, ART = pcall(hod.data, "dss-art")
if not okart then ART = nil end
local NAME = "nathan"
local SHOTS = {}   -- (step 4, filled below the handlers: the projectile pool)
local SUMMONS = {}   -- (step 5, filled below the shots: Uranus' summon)
local DRAW = {}   -- (step 6, filled below the summon: the body's frame and palette, the layers)
local SWAP = {}   -- (step 7, filled below the drawing: Card Swap and the menus)
local NET = {}   -- (step 8, filled below Card Swap: online)
local BY_CHARACTER = {filter = {character = NAME}}

-- ---- data checks ---------------------------------------------------------------------------------------------------
local function list(t, n, lo, hi, what)
  assert(type(t) == "table" or type(t) == "userdata", "dss: " .. what .. " is not a list")   -- (hod.data: a view)
  for i = 1, n do
    local v = t[i]
    assert(type(v) == "number" and v >= lo and v <= hi, "dss: " .. what .. "[" .. i .. "] not in " .. lo .. ".." .. hi)
  end
  return t
end
local HZ = S.cotm_hz
assert(type(HZ) == "number" and HZ > 1 and HZ < 240, "dss: cotm_hz")
local PULSE, FADE = S.pulse_ticks / HZ, S.fade_ticks / HZ
local SUMMON = S.summon_ticks / HZ
local CAP = S.card_copy_cap
local COST = {}
for _, k in ipairs({"mercury", "mars", "diana", "apollo", "saturn", "uranus"}) do COST[k] = list(S.cost[k], 10, 0, 999, "cost." .. k) end
list(S.cost.crash, 7, 0, 999, "cost.crash")
for _, k in ipairs({"venus", "jupiter", "pluto", "neptune"}) do list(S.drain[k], 10, 0, 1e6, "drain." .. k) end
list(S.mercury_strength, 10, 0, 10, "mercury_strength")
list(S.mercury_elements, 10, 0, 0xFFFF, "mercury_elements")
list(S.venus_strength, 10, 0, 1000, "venus_strength")
list(S.venus_defense, 10, 0, 10, "venus_defense")
list(S.neptune_physical, 10, 0, 0xFFFF, "neptune_physical")
list(S.pair_menu_mp, 100, 0, 65535, "pair_menu_mp")

-- the motion slots from the art run (dss_art.json): mercury_slots[10][6] (motions 187-192), mars_slots[10][3],
-- cast_slot, cast_seconds
-- and, optional, base_slots {[motion id] = Simon's body slot} for the motions on slots 0-3 (the cast pose: at most
-- 16, motion_map's room) and walk_motions [ids] (Simon's motions on slot 1, Venus + Cockatrice's walking)
local CAST_SECONDS, WALK = 0, nil
if ART then
  if ART.walk_motions then
    WALK = {}
    for _, id in ipairs(ART.walk_motions) do WALK[id] = true end
  end
  for a = 1, 10 do list(ART.mercury_slots[a], 6, 0, 65535, "dss_art.mercury_slots") end
  for a = 1, 10 do list(ART.mars_slots[a], 3, 0, 65535, "dss_art.mars_slots") end
  assert(math.type(ART.cast_slot) == "integer", "dss_art: cast_slot")
  assert(type(ART.cast_seconds) == "number" and ART.cast_seconds >= 0 and ART.cast_seconds < 10, "dss_art: cast_seconds")
  CAST_SECONDS = ART.cast_seconds
else
  hod.log("warn", "dss: no dss-art data (the art run's motion slots): no DSS poses, casts take no time")
end

-- ---- the cards: this mod's items, by their ids --------------------------------------------------------------------
-- Actions as Dana's numbers (nathan_dss_state.h): 0 Mercury 1 Venus 2 Uranus 3 Jupiter 4 Pluto 6 Diana 7 Apollo
-- 8 Saturn 9 Mars 10 Neptune; 5 = no Action card. Attributes 0 Salamander .. 9 Black Dog; 10 = none.
local MERCURY, VENUS, URANUS, JUPITER, PLUTO, NONE, DIANA, APOLLO, SATURN, MARS, NEPTUNE = 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10
local ACTION_CARDS = {mercury = MERCURY, venus = VENUS, uranus = URANUS, jupiter = JUPITER, pluto = PLUTO,
                      diana = DIANA, apollo = APOLLO, saturn = SATURN, mars = MARS, neptune = NEPTUNE}
local ATTRIBUTE_CARDS = {"salamander", "serpent", "mandragora", "golem", "cockatrice", "manticore", "griffin",
                         "thunderbird", "unicorn", "black-dog"}
local ACTION_OF, ATTRIBUTE_OF, CARD_ID, ACTION_KEY = {}, {}, {}, {}
for key, a in pairs(ACTION_CARDS) do ACTION_KEY[a] = key end
local function card(key)
  local item = assert(hod.item(key), "no item named " .. key)
  CARD_ID[key] = item
  return item
end
for key, a in pairs(ACTION_CARDS) do ACTION_OF[card(key)] = a end
for i, key in ipairs(ATTRIBUTE_CARDS) do ATTRIBUTE_OF[card(key)] = i - 1 end
-- the pair menu MP rows (nathan_dss_data PAIR_MENU_MP): Mercury, Venus, Jupiter, Mars, Diana, Apollo, Neptune,
-- Saturn, Uranus, Pluto
local MENU_ROW = {[MERCURY] = 0, [VENUS] = 1, [JUPITER] = 2, [MARS] = 3, [DIANA] = 4, [APOLLO] = 5, [NEPTUNE] = 6,
                  [SATURN] = 7, [URANUS] = 8, [PLUTO] = 9}

-- ---- buttons (the input block's words, Dana's masks) and native states --------------------------------------------
local RB, Y, ATTACK, DIRS = 0x100, 0x40, 0x20, 0xF
local function frame_dt(dt) return (type(dt) == "number" and dt > 0 and dt <= 0.1) and dt or 1 / 60 end
local function timed(a) return a == VENUS or a == JUPITER or a == PLUTO or a == NEPTUNE end
local function whip_state(state, motion)   -- (WhipState: a whip in the ground attack states or a jump's)
  return state and motion and ((state >= 23 and state <= 25) or (state >= 11 and state <= 16))
         and motion >= 187 and motion <= 192
end
local function alive(p) local hp = p.hp return type(hp) == "number" and hp > 0 end
local function mp_of(p) local mp = p.mp return type(mp) == "number" and mp or 0 end

-- ---- DssState (nathan_dss_state.h) ----------------------------------------------------------------------------------
local function new_state()
  return {enabled = false, previous_rb = false, paid_swing = false, pulse = 0, cast = 0, fade = 0, attribute = 10,
          action = MERCURY, hold = 0, level = 1, cards = 0, base_time = nil, elapsed = 0, walk = 0, moving = false,
          last_x = nil, last_y = nil, invulnerable = 0, flash = 0, charge = 0, charging = false, last_held = 0,
          mp_mark = nil, held = 0, pressed = 0, pool = nil, special = 0, crash = false, swing_age = 0, swing_stage = 0,
          presses = 0}
end
local function direct(s) return s.action == APOLLO or (s.action == PLUTO and s.attribute == 0) end
local function cost(s)
  local a = s.attribute < 10 and s.attribute + 1 or 1
  local k = s.action == MARS and "mars" or s.action == URANUS and "uranus" or s.action == MERCURY and "mercury"
            or s.action == DIANA and "diana" or s.action == APOLLO and "apollo" or s.action == SATURN and "saturn"
  return k and COST[k][a] or 1
end
local function drain(s)   -- MP per second (16.16 per CotM frame x the upkeep scale)
  if s.attribute >= 10 then return 0 end
  local k = s.action == VENUS and "venus" or s.action == JUPITER and "jupiter" or s.action == PLUTO and "pluto"
            or s.action == NEPTUNE and "neptune"
  return k and S.drain[k][s.attribute + 1] / 65536 * HZ * S.upkeep_scale or 0
end
local function element(s) return S.mercury_elements[(s.attribute < 10 and s.attribute or 0) + 1] end
local function disable(s, flash)
  if s.enabled and flash ~= false then s.fade = FADE end
  s.enabled, s.paid_swing, s.cast, s.hold = false, false, 0, 0
end
local function select(s, attribute, action)
  if attribute ~= s.attribute or action ~= s.action then disable(s) end
  s.attribute, s.action = attribute < 10 and attribute or 10, action
end
-- s.Frame: the RB edge toggles, the MP gate, the cast timer
local function frame(s, rb, paired, live, mp, attacking, dt)
  s.cast = math.max(0, s.cast - dt)
  s.fade = math.max(0, s.fade - dt)
  if s.enabled and s.cast <= 0 then s.pulse = s.pulse + dt end
  local edge = rb and not s.previous_rb
  s.previous_rb = rb
  if not paired or not live then
    disable(s, live)
    if not live then s.fade = 0 end
    return
  end
  if direct(s) then
    if s.enabled and s.cast <= 0 then disable(s, false) end
    return
  end
  if s.action == URANUS then
    if s.enabled then
      s.pulse = s.pulse + dt
      if s.cast <= 0 then disable(s, false) end
    elseif edge and not attacking and mp >= cost(s) then
      s.enabled, s.pulse, s.cast, s.fade = true, 0, SUMMON, 0
    end
    return
  end
  if edge then
    if s.enabled then disable(s)
    elseif mp >= cost(s) then s.enabled, s.pulse, s.cast, s.fade = true, 0, CAST_SECONDS, 0 end
  end
  if not attacking then
    s.paid_swing = false
    if mp < (timed(s.action) and 0.000001 or cost(s)) then disable(s) end
  end
end
local function fire(s) return s.action == MERCURY and s.enabled and s.paid_swing end

-- ---- pair level and growth (nathan_dss_guest.h) ----------------------------------------------------------------------
local function growth(s, at_max) return 1 + (at_max - 1) * (s.level - 1) / (CAP - 1) end
local function pair_bonus(s, m) return m > 1 and 1 + (m - 1) * growth(s, S.bonus_at_max) or m end
local function pair_percent(s, pct) return pct > 100 and 100 + (pct - 100) * growth(s, S.bonus_at_max) or pct end
local function copies(p, id)
  local n = id and hod.owned(p, id)
  return math.min(CAP, type(n) == "number" and n or 0)
end

-- the pair as equipped: (action, attribute); a copy's is the one its owner announced (step 8), else its equipment
local function equipped(p)
  if not p.is_local then
    local n = hod.vars(p).net_dss
    if n then return n.action, n.attribute end
  end
  local a = ACTION_OF[hod.get(p, "equip.special") or 0]
  if not a then return NONE, 10 end
  local b = ATTRIBUTE_OF[hod.get(p, "equip.enchanted") or 0]
  return a, b or 10
end
local function active(p, s)   -- ActiveDss && Alive
  if not s.enabled or s.attribute >= 10 then return false end
  local a, b = equipped(p)
  return a == s.action and b == s.attribute and alive(p)
end
local function active_pair(p, s, action, attribute)
  return s.action == action and s.attribute == attribute and active(p, s)
end

-- ---- progress (nathan_progress_guest.h ProgressFrame): card count, playtime, walking, pair level ----------------------
local function card_bonus(s) return math.min(20, s.cards) * .02 end
local function time_bonus(s) return math.min(20, math.floor(math.max(0, (s.base_time or 0) + s.elapsed) / 360)) * .01 end
local function progress(p, s, dt, state, motion)
  if not p.is_local then return end   -- (a copy's cards and time are its owner's: step 8 announces its pair level)
  local x, y = p.x, p.y
  if not (x and y) then return end
  local held = s.held
  local moving = s.last_x and alive(p) and (held & 3) ~= 0 and (held & 3) ~= 3 and state and state >= 1 and state <= 16
                 and math.abs(x - s.last_x) > .01 and math.abs(x - s.last_x) < 16 and math.abs(y - s.last_y) < 16
  s.moving = moving and true or false
  -- (Dana: the motion plays body slot 1 in Simon's table, the walk; dss_art.walk_motions lists those motions when
  -- the art run gives them, else any ground move counts)
  local walking = s.moving and state <= 9 and (not WALK or WALK[motion] == true)
  s.last_x, s.last_y = x, y
  local saved = p.playtime
  if s.base_time == nil then s.base_time = type(saved) == "number" and saved or 0 end
  if alive(p) then s.elapsed = s.elapsed + dt end
  if type(saved) == "number" and saved > s.base_time + s.elapsed then s.base_time = saved - s.elapsed end
  local cards = 0
  for _, id in pairs(CARD_ID) do if copies(p, id) > 0 then cards = cards + 1 end end
  s.cards = cards
  local a, b = equipped(p)
  local ac = ACTION_KEY[a] and copies(p, CARD_ID[ACTION_KEY[a]]) or 0
  local bc = b < 10 and copies(p, CARD_ID[ATTRIBUTE_CARDS[b + 1]]) or 0
  s.level = math.max(1, math.min(CAP, (ac + bc) * .5))
  if walking and active_pair(p, s, VENUS, 4) then   -- Venus + Cockatrice: a mastery point a minute of walking
    s.walk = s.walk + dt
    while s.walk >= 60 do
      s.walk = s.walk - 60
      local seen = {}
      for _, slot in ipairs({"skill", "skill_2", "skill_3", "skill_4"}) do
        local item = hod.get(p, "equip." .. slot)
        if item and item.kind == "subweapon" and not seen[item] and (hod.owned(p, item) or 0) > 0 then
          seen[item] = true
          hod.add_mastery(p, item, 1)
        end
      end
    end
  end
end

-- ---- the motion table (Animations): 187-192 by attribute/pair, the cast pose; 193 (the Tackle) is motions.json's ----
local function wanted_map(s)
  if not ART then return nil end
  local m, any, n = {}, false, 0
  local a = (s.attribute < 10 and s.attribute or 0) + 1
  local function put(id, slot)   -- (motion_map holds 16 ids: a later id past them is left native)
    if m[id] == nil then
      if n >= 16 then return end
      n = n + 1
    end
    m[id] = slot any = true
  end
  if fire(s) then for k = 0, 5 do put(187 + k, ART.mercury_slots[a][k + 1]) end end
  if s.action == DIANA and s.attribute == 5 and s.enabled and s.paid_swing then
    for k = 0, 5 do put(187 + k, ART.mercury_slots[6][k + 1]) end
  end
  if s.action == MARS and s.enabled then
    if s.paid_swing then
      for id = 187, 190 do put(id, ART.mars_slots[a][(id == 188 and 1 or id == 189 and 2 or 0) + 1]) end
    end
    put(191, 0) put(192, 2)
  end
  if s.action ~= URANUS and s.cast > 0 then   -- (the cast pose: every motion on body slots 0-3 plays kCastSlot)
    for id, slot in pairs(m) do if slot <= 3 then m[id] = ART.cast_slot end end
    for id, slot in pairs(ART.base_slots or {}) do
      local k = tonumber(id)
      if slot <= 3 and (k < 187 or k > 192) then put(k, ART.cast_slot) end
    end
  end
  return any and m or nil
end
local function map_key(m)
  if not m then return "" end
  local keys = {}
  for id, slot in pairs(m) do keys[#keys + 1] = id * 65536 + slot end
  table.sort(keys)
  return table.concat(keys, ",")
end

-- ---- modifiers (the getters' hooks as declarative chains) -------------------------------------------------------------
local function modifiers(p, v)
  local m = v.mods
  if not m then
    m = {}
    for _, st in ipairs({"str", "int", "lck", "def", "atk", "speed"}) do m[st] = hod.modifier{player = p, stat = st} end
    m.hearts = hod.modifier{player = p, stat = "mp_gain", source = "hearts"}
    m.regen = hod.modifier{player = p, stat = "mp_regen", add = S.mp_regen_per_second - S.native_mp_regen}
    m.last = {}
    v.mods = m
  end
  return m
end
local function set_mod(m, stat, add, scale, at_least, at_most)
  local h = m[stat]
  local key = add .. "/" .. scale .. "/" .. tostring(at_least) .. "/" .. tostring(at_most)
  if h and m.last[stat] ~= key then
    m.last[stat] = key
    hod.set_modifier(h, {add = add, scale = scale, at_least = at_least or false, at_most = at_most or false})
  end
end
local function update_modifiers(p, v, s)
  local m = modifiers(p, v)
  local on = active(p, s)
  local a, b = s.action, s.attribute
  local str, int, lck, def, atk, hearts, fast, slow = 1, 1, 1, 1, 1, 1, false, false
  if on then
    if a == VENUS then
      str = pair_percent(s, S.venus_strength[b + 1]) / 100
      if b == 6 then int = pair_bonus(s, S.int_lck_bonus) end
      if b == 2 then lck = pair_bonus(s, S.int_lck_bonus) end
      if b == 5 then hearts = S.heart_mp_multiplier end
      def = pair_bonus(s, b == 3 and 1 + card_bonus(s) or S.venus_defense[b + 1])
      if b == 7 then atk = pair_bonus(s, 1 + card_bonus(s)) end
    elseif a == MERCURY then
      str = S.mercury_strength[b + 1] * growth(s, S.damage_at_max)
    elseif a == PLUTO then
      def = pair_bonus(s, b == 4 and 1 + time_bonus(s) or 1)
      if b == 7 then atk = pair_bonus(s, 1 + time_bonus(s)) end
      if b == 6 then fast = 100 + S.pluto_griffin_boots end   -- (speed in percent of stock: at least 200)
    elseif a == JUPITER and b == 4 then
      slow = 100 + S.jupiter_cockatrice_penalty   -- (at most 50)
    end
  end
  set_mod(m, "str", 0, str) set_mod(m, "int", 0, int) set_mod(m, "lck", 0, lck) set_mod(m, "def", 0, def)
  set_mod(m, "atk", 0, atk) set_mod(m, "speed", 0, 1, fast, slow) set_mod(m, "hearts", 0, hearts)
end

-- ---- per player ---------------------------------------------------------------------------------------------------
local function state_of(p)
  local v = hod.vars(p)
  local s = v.dss
  if not s then s = new_state() v.dss = s end
  return v, s
end

hod.on("character_spawn", function(p)
  local v = hod.vars(p)
  for k, h in pairs(v.mods or {}) do if k ~= "last" then hod.withdraw(h) end end
  v.dss, v.mods, v.map, v.clip = new_state(), nil, "", nil
  hod.motion_map(p, nil)
end, BY_CHARACTER)

-- input (this machine's player, before its native update): RB and Y belong to the DSS; nothing reaches the game while
-- a cast pose plays; Pluto + Black Dog's bone is a press, never a hold; Mars + Griffin's wind slash charges while
-- attack is held and fires on release (AdjustDssInput). (Card Swap's directions: step 7.)
hod.on("input", function(p, held, pressed, released)
  local v, s = state_of(p)
  s.held, s.pressed = held, pressed
  local casting = s.cast > 0 and (s.action == URANUS or (v.state and v.state >= 1 and v.state <= 9))
  local summon_on = s.action == URANUS and s.enabled and s.cast > 0   -- (no Card Swap during a summon)
  if not summon_on and SWAP.input(p, s, held) then   -- (Card Swap: Y held; the D-pad cycles the cards and never reaches the game)
    s.held, s.pressed, s.charging = 0, 0, false   -- (RB too: no toggle or cast while the cards show, as Dana's)
    if casting then return {buttons = 0, pressed = 0, released = 0} end
    return {buttons = held & ~(RB | Y | DIRS), pressed = pressed & ~(RB | Y | DIRS)}
  end
  if casting then return {buttons = 0, pressed = 0, released = 0} end
  local h, pr = held & ~(RB | Y), pressed & ~(RB | Y)
  if s.action == PLUTO and s.attribute == 9 and active(p, s) then h = (h & ~ATTACK) | (pr & ATTACK) end
  if s.action == PLUTO and s.attribute == 8 and active(p, s) then h, pr = h & ~ATTACK, pr & ~ATTACK end
  if s.action == MARS and s.attribute == 6 and s.enabled and alive(p) then
    if held & ATTACK ~= 0 then
      if not s.charging then s.charging, s.charge = true, 0 end
      h, pr = h & ~ATTACK, pr & ~ATTACK
    elseif s.charging then
      s.charging, s.slash_charge = false, s.charge   -- (latched for this slash)
      h, pr = h | ATTACK, pr | ATTACK
    end
  else
    s.charging = false
  end
  if h ~= held or pr ~= pressed then return {buttons = h, pressed = pr} end
end, BY_CHARACTER)

-- Pluto + Manticore: half of what the native update spent on a sub-weapon comes back ((cost + 1) / 2 as Dana's; the
-- +.25 keeps a cost read a little short by regeneration at its half). The Tackle's price (paid by the command
-- starter inside the update) is not a throw.
local function refund(p, s, spent)
  if spent >= .5 and spent <= 1000 and active_pair(p, s, PLUTO, 5) then
    local half = math.floor(spent / 2 + .25)   -- (a 1 MP throw gives 0 back: restore_mp takes only > 0)
    if half > 0 then hod.restore_mp(p, half) end
  end
end

hod.on("before_update", function(p, dt)
  local v, s = state_of(p)
  dt = frame_dt(dt)
  local state, motion = hod.get(p, "state"), hod.get(p, "motion")
  v.state = state
  local local_ = p.is_local
  if local_ and s.mp_mark then refund(p, s, s.mp_mark - mp_of(p)) end   -- (a throw made after the last update)
  local a, b = equipped(p)
  select(s, b, a)
  local summon_state = s.action ~= URANUS or (state and state >= 1 and state <= 16)
                       or (s.enabled and s.cast > 0)   -- (a summon under way isn't ended by an attack state)
  local was_enabled, was_action, was_attribute = s.enabled, s.action, s.attribute
  local rb = local_ and (s.held & RB) ~= 0
  local edge = rb and not s.previous_rb
  frame(s, rb, b < 10 and summon_state, alive(p), local_ and mp_of(p) or 1e9, whip_state(state, motion), dt)
  if not local_ then NET.follow(p, v, s, state, motion) end
  if local_ and s.enabled and timed(s.action) and not direct(s) then   -- DrainMana
    local want = drain(s) * dt
    local mp = mp_of(p)
    if want > 0 then
      if mp > want then hod.spend_mp(p, want) else
        if mp > 0 then hod.spend_mp(p, mp) end
        disable(s)
      end
    end
  end
  -- the direct casts, Apollo and Pluto + Salamander, on the RB edge; Saturn + Salamander's bat on an attack press
  if local_ and edge and b < 10 and alive(p) and direct(s) and not whip_state(state, motion) and state and state >= 1
     and state <= 16 then
    if SHOTS.direct_cast(p, s) then NET.cast(p, s) end
  end
  if local_ then SHOTS.saturn_shot(p, s, s.pressed, dt) end
  if s.charging then s.charge = math.min(3, s.charge + dt) end
  if fire(s) and (motion == 191 or motion == 192) then s.hold = s.hold + dt
  elseif s.action == SATURN and motion and motion >= 191 and whip_state(state, motion) then s.hold = s.hold + dt
  else s.hold = 0 end
  local started = s.enabled and (not was_enabled or was_action ~= s.action or was_attribute ~= s.attribute)
  if started and s.action == URANUS then
    if local_ then
      local c = math.min(cost(s), mp_of(p))
      if c > 0 then hod.spend_mp(p, c) end
    end
    SUMMONS.begin(p, s)
  end
  SUMMONS.update(p, s, dt)
  if started then DSS.sound(p, s.action == URANUS and S.sounds.summon or S.sounds.start) end
  local m = wanted_map(s)
  local key = map_key(m)
  if key ~= v.map then v.map = key hod.motion_map(p, m) end
  update_modifiers(p, v, s)
  s.invulnerable = math.max(0, s.invulnerable - dt)
  s.flash = math.max(0, s.flash - dt)
  if local_ then s.mp_before = mp_of(p) s.state_before = state end
end, BY_CHARACTER)

-- a whip swing starts (motions 187-190): Swing() pays the pair's MP, Mercury + Unicorn heals 1 % of max HP
local function swing(p, s)
  s.paid_swing = false
  if s.action ~= MERCURY and s.action ~= DIANA and s.action ~= MARS then return false end
  if not s.enabled then return false end
  if s.action == DIANA and SHOTS.on and SHOTS.count(s) >= 16 then return false end   -- (no room: no swing paid)
  local mp = mp_of(p)
  if s.attribute >= 10 or not alive(p) or mp < cost(s) then disable(s) return false end
  if not (s.action == DIANA and s.attribute == 7) then
    if not hod.spend_mp(p, cost(s)) then disable(s) return false end
  end
  s.paid_swing, s.hold = true, 0
  if s.action == MERCURY and s.attribute == 8 then
    local mx = p.hp_max
    if type(mx) == "number" and mx > 0 then
      local room = math.ceil(mx - (p.hp or mx))   -- (SummonHeal: ceil(min(asked, room)), nothing at full HP)
      local amount = math.ceil(math.min(math.max(1, math.floor(mx / 100)) * growth(s, S.healing_at_max), room))
      if amount > 0 then hod.heal(p, amount) end
    end
  end
  return true
end

hod.on("after_update", function(p, dt)
  local v, s = state_of(p)
  dt = frame_dt(dt)
  local state, motion = hod.get(p, "state"), hod.get(p, "motion")
  if p.is_local then
    if motion and motion >= 187 and motion <= 190 and motion ~= v.last_motion and whip_state(state, motion) then
      swing(p, s)
      if SHOTS.record_swing(p, s) then NET.bone(p) end   -- (the 1-in-16 big bone: the owner rolls, copies are told)
    end
    if s.mp_before then
      local spent = s.mp_before - mp_of(p)
      if state == 37 and s.state_before ~= 37 then spent = spent - S.tackle_mp end
      refund(p, s, spent)
    end
    s.mp_mark = mp_of(p)
    NET.announce(p, v, s, dt)
  elseif motion and motion >= 187 and motion <= 190 and motion ~= v.last_motion and whip_state(state, motion) then
    NET.swing(p, v, s)   -- (a copy: the native whip shows its owner's swing; no MP here)
  end
  v.last_motion = motion
  if not whip_state(state, motion) then s.paid_swing = false end
  progress(p, s, dt, state, motion)
  local m = wanted_map(s)   -- (a swing just paid changes the whip's poses for the next update)
  local key = map_key(m)
  if key ~= v.map then v.map = key hod.motion_map(p, m) end
  -- the whip's clip by attribute (E6): 2 + attribute x 3 + pose; Mars and Pluto + Black Dog swing the sword clip 32
  local clip
  local pluto9 = active_pair(p, s, PLUTO, 9)
  if alive(p) and ((fire(s) and active(p, s)) or (s.action == DIANA and s.attribute == 5 and active(p, s))
                   or (s.action == MARS and active(p, s)) or pluto9) then
    if s.action == MARS or pluto9 then clip = 32
    else clip = 2 + s.attribute * 3 + ((motion == 188 or motion == 192) and 1 or motion == 189 and 2 or 0) end
  end
  if clip ~= v.clip then   -- (the Hunter Whip's only)
    v.clip = clip
    if clip then hod.weapon_clip(p, clip, "hunter-whip") else hod.weapon_clip(p, nil) end
  end
  -- Jupiter + Griffin: the moving shield is up while walking (MovingShield)
  s.shield = active_pair(p, s, JUPITER, 6) and s.moving and (s.held & 3) ~= 0 and (s.held & 3) ~= 3
  -- step 4: the all-DSS frame (actors, Pluto's bone and shadow), then the pool; step 6: the drawing (the body's frame
  -- and palette, the layers in Dana's order, the pool, the shadow echo)
  if s.second then SHOTS.second_due(p, s, dt) end   -- (Pluto + Serpent: the throws the cast event queued)
  if p.is_local then   -- (Pluto + Unicorn: this machine's Nathan while the pair is on, for SHOTS.harmless_by)
    if active_pair(p, s, PLUTO, 8) then SHOTS.harmless_on = p elseif SHOTS.harmless_on == p then SHOTS.harmless_on = nil end
  end
  if SHOTS.on then
    SHOTS.all_dss_frame(p, s, dt, state, motion)
    SHOTS.update(p, s, dt, state, motion)
  end
  DRAW.frame(p, v, s, state, motion)
  if p.is_local then SWAP.menus(p, v) end
end, BY_CHARACTER)

-- the whip's own hit (E6/X4, RefreshWhip): a paid Mercury swing adds the pair's element. The game asks once, when the
-- swing starts, and after_update pays the MP only later in that frame: so a swing that is going to be paid counts, too
-- (the Tackle, state 37, never does). The held spin is the same hit going on (the held rules' "phase" keeps it): the
-- game doesn't ask again, so its element stays and its factor is given at each hit (SHOTS.spin_scale, "hurt" below).
-- Pluto + Unicorn: no whip while it is on (the input handler) and other hits at the minimum (it already refuses the
-- damage he takes).
hod.on("attack", function(p, hit)
  local v, s = state_of(p)
  if not alive(p) then return end
  local on = active(p, s)
  -- (cancel drops the hit on HoD Tools after 0.6.1; older tools ignore it, and scale = 0 leaves 1 damage)
  if on and s.action == PLUTO and s.attribute == 8 then return {cancel = true, scale = 0} end
  if on and s.action == MERCURY
     and (s.paid_swing or (hod.get(p, "state") ~= 37 and (not p.is_local or mp_of(p) >= cost(s)))) then
    local e = element(s)
    if e ~= 0 then return {add_elements = e} end
  end
end, BY_CHARACTER)

-- Pluto + Mandragora (E11): + mastery_bonus of each sub-weapon mastery award, the hundredths carried per sub-weapon
hod.on("mastery", function(p, e)
  local v, s = state_of(p)
  local item, points = e.item, e.points
  if e.kind ~= "subweapon" or not item or not active_pair(p, s, PLUTO, 2) or not (points > 0) then return end
  local carry = v.mastery_carry or {}
  v.mastery_carry = carry
  local scaled = points * math.floor(S.mastery_bonus * 100 + .5) + (carry[item] or 0)
  carry[item] = scaled % 100
  return points + scaled // 100
end, BY_CHARACTER)

-- incoming damage (E13), on the machine that owns the player
hod.on("hurt", function(target, source, amount, elements, status)
  local v = hod.vars(target)
  local s = v and v.dss
  if not s or not target.is_local or not (amount and amount >= 0) then return end
  local on = active(target, s) and s.cast <= 0
  local a, b = s.action, s.attribute
  if on then
    if (a == PLUTO and b == 8) or (a == JUPITER and b == 3 and s.invulnerable > 0) then return {cancel = true} end
    local out = {}
    if a == NEPTUNE then   -- every Neptune pair: half against its damage type
      local bits = (elements or 0) | (status or 0)
      local phys = S.neptune_physical[b + 1]
      if phys ~= 0 and bits & phys ~= 0 then amount = amount * S.neptune_resist
      elseif element(s) ~= 0 and bits & element(s) ~= 0 then
        amount = amount * S.neptune_resist
        if s.flash <= 0 then s.flash = S.neptune_flash_seconds end   -- (step 6 draws the flash)
      end
    end
    if a == JUPITER and b == 4 then out.strip_status = 0x8000 end
    if a == JUPITER and b == 7 then amount = amount * S.jupiter_half end
    if a == PLUTO and b == 9 then amount = S.pluto_kill_damage end
    if a == JUPITER and b == 3 and amount > 0 then s.invulnerable = S.jupiter_invulnerable_seconds end
    out.amount = amount
    if s.shield then s.shield_hits = (s.shield_hits or 0) + 1 return {cancel = true} end
    return out
  end
  if s.shield then return {cancel = true} end
end, BY_CHARACTER)

-- Pluto + Unicorn: his native sub-weapons' hits do nothing either. hurt's 6th argument `by` is the player behind the
-- source. The filter is every character: what is hit is an enemy, or another player, never this Nathan.
-- When `by` is nil the source may still be his: a shot's `owner`, or the player himself (SHOTS.harmless_by). Tried in
-- the game 2026-12-05: whip, sub-weapons, the Tackle, slide and dive kick deal no damage while the pair is on.
function SHOTS.harmless_by(source, by)
  if by then return by, "by" end
  local n = SHOTS.harmless_on
  if not source or not n then return nil end
  if source == n then return n, "self" end
  local ok, owner = pcall(hod.get, source, "owner")
  if ok and owner == n then return n, "owner" end
  return nil
end
-- The held spin (motions 191-192): the whip's hits x.25 (bug notes, 2026-11-26), Mercury + Griffin x.63 and Mercury +
-- Thunderbird x1 (was x.01, a bug). The whip's hit is the only one of his with both strike and pierce (0x40 | 0x80):
-- his DSS shots, the Tackle and the sub-weapons keep their damage while he spins.
function SHOTS.spin_scale(p, elements)
  if (elements or 0) & 0xC0 ~= 0xC0 then return 1 end
  local motion = hod.get(p, "motion")
  if motion ~= 191 and motion ~= 192 then return 1 end
  local v = hod.vars(p)
  local s = v and v.dss
  if s and s.action == MERCURY and active(p, s) then
    if s.attribute == 6 then return .63 elseif s.attribute == 7 then return 1 end
  end
  return .25
end
hod.on("hurt", function(target, source, amount, elements, status, by)
  local who = SHOTS.harmless_by(source, by)
  if not who or who == target then return end
  local v = hod.vars(who)
  local s = v and v.dss
  if not s then return end
  if active_pair(who, s, PLUTO, 8) then return {cancel = true} end
  local k = SHOTS.spin_scale(who, elements)
  if k ~= 1 and amount and amount > 0 then return {amount = math.max(1, math.floor(amount * k))} end
end, {filter = {character = "any"}})   -- (whoever is hit, not only a Nathan)

-- ---- step 4: the projectile pool (nathan_projectiles_guest.h, nathan_dss_combinations.h) ---------------------------
-- Dana's 16-slot pool as Lua tables in the DSS state (s.pool), moved in after_update; damage by hod.strike at the
-- projectile every `period` (this machine's player only); terrain by hod.wall / hod.floor_push; targets by
-- hod.nearest_enemy (Dana's 400 px); drawn from his body sprite (the art run appends the DSS frames to it). The art
-- tables are dss_art.json's "poses" and "all" (an older art run without them: no shots, one warning).
-- Differences from the compiled port (the engine as built), each a small one:
--   * Magic power's P is p.weapon_atk (8245D178: the weapon's ATK alone, as Dana's), p.atk where an engine has no such
--     field; melee power is exactly Dana's (p.atk x scale x PairDamage).
--   * "Struck an enemy" (DieOnHit, Sticky, Apollo + Serpent's burst) is hod.strike_touched polled at the next update;
--     a Sticky's enemy is the one nearest the shot then (the strike doesn't say which).
--   * A target point is the enemy shape's centre (nearest_enemy), not its position lifted 20 px.
--   * Each strike lives one period (at most .5 s) where Dana's colliders kept their 1 s life and per-shot wave key.
local POSES = ART and ART.poses
local ALL = ART and ART.all
local SHOTS_ON = POSES ~= nil and ALL ~= nil
if ART and not SHOTS_ON then hod.log("warn", "dss: dss-art has no shot art (an older art run): no DSS shots") end
local floor, max, min, abs, cos, sin, sqrt = math.floor, math.max, math.min, math.abs, math.cos, math.sin, math.sqrt
local TAU = 6.283185307
local SHOT, ARC, BLAST, ORBIT, FAMILIAR, PUFF, CRASH, CRASH_ORBIT, ROCK, HOMING, STICKY, FIELD, GROUND, ALL_FAMILIAR,
      ALL_ORBIT, SPAWNER = 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16
local DIE, LEFT, BAT_FIRE, CROSS, STICK = 1, 4, 8, 16, 32
local GRAVITY = 0xB0
local CRASH_ART = {"crash_knife", "crash_axe", "crash_holy", "crash_cross", "crash_rock", "crash_bible", "crash_javelin"}
local IS_CRASH_ART = {}
for _, k in ipairs(CRASH_ART) do IS_CRASH_ART[k] = true end
local LOOP_ONCE = {blast = true, bat_attack = true, impact = true}

-- art: a pose list name (dss_art.poses) or a shared sequence number (the kAllSequences index FxSequence gives)
local function pose_frame(list, age, loop)
  local n = #list
  local tick, total = floor(max(0, age) * HZ), 0
  for i = 1, n do total = total + list[i][2] end
  if loop ~= false and total > 0 then tick = tick % total end
  for i = 1, n do
    local pz = list[i]
    if tick < pz[2] then return pz[1] end
    tick = tick - pz[2]
  end
  return list[n][1]
end
local function pose_seconds(list)
  local t = 0
  for i = 1, #list do t = t + list[i][2] end
  return t / HZ
end
local function seq_frame(seq, age, loop)
  local sq = ALL.sequences[seq + 1]
  if not sq or sq[2] == 0 then return 0 end
  local tick = floor(max(0, age) * HZ)
  if loop ~= false and sq[3] > 0 then tick = tick % sq[3] end
  for n = 0, sq[2] - 1 do
    local pz = ALL.poses[sq[1] + n + 1]
    if tick < pz[2] then return pz[1] end
    tick = tick - pz[2]
  end
  return ALL.poses[sq[1] + sq[2]][1]
end
local function fx(resource, phase)   -- FxSequence: kAllFx[resource - 10][phase]
  if resource >= 10 and resource < 101 then return ALL.fx[resource - 10 + 1][min(phase or 0, 15) + 1] end
  return 0
end
local function art_frame(art, age)
  if type(art) == "number" then return seq_frame(art, age) end
  return pose_frame(POSES[art], age, not LOOP_ONCE[art])
end

-- the player's numbers this update
local function facing(p) return p.facing == -1 and -1 or 1 end
-- where the game draws his body: the position (+0x8D8), the origin of his sprite's frames (body, effect layers, Mars
-- weapons, cards) and of the Mars boxes measured from them. p.y is the body box's centre, ~20.5 px higher (the Simon
-- host's box runs -40..-1); feet_y is the box's bottom, the position - 1. (A proxy without feet_y: p.y + 20.5)
DRAW.origin_y = function(p)
  local f = p.feet_y
  if type(f) == "number" then return f + 1 end
  local y = p.y
  return y and y + 20.5
end
local function pair_damage(s) return growth(s, S.damage_at_max) end
local function pair_healing(s) return growth(s, S.healing_at_max) end
local function base_atk(p) local a = p.atk return (type(a) == "number" and a == a) and max(0, a) or 0 end
local function weapon_atk(p)   -- (8245D178, the weapon's ATK without STR's share; p.atk on an engine without it)
  local a = p.weapon_atk
  if type(a) == "number" and a == a then return max(0, a) end
  return base_atk(p)
end
local function magic(p, s, scale)   -- MagicPower: P + (P/64 + .25) x INT, P = ATK x scale x PairDamage
  local pw = weapon_atk(p) * scale * pair_damage(s)
  local int = p.int
  int = (type(int) == "number" and int == int) and max(0, int) or 0
  local v = pw + (pw / 64 + .25) * int
  if v ~= v or v == math.huge then return 1 end
  return max(1, floor(v))
end
local function melee(p, s, scale)   -- MeleePower: the whip's physical attack x scale x PairDamage
  local v = base_atk(p) * scale * pair_damage(s)
  if v ~= v or v == math.huge then return 1 end
  return max(1, floor(v))
end
local function heal(p, s, asked)   -- SummonHeal: x PairHealing, whole HP, at most the room left
  if not p.is_local or not alive(p) or not (asked > 0) then return end
  local mx = p.hp_max
  if type(mx) ~= "number" then return end
  local room = math.ceil(mx - (p.hp or mx))
  local amount = min(math.ceil(asked * pair_healing(s)), room)
  if amount > 0 then hod.heal(p, amount) end
end
local function spend(p, s, c)   -- SpendMp (a copy's casts were paid on its owner's machine)
  if not p.is_local then return true end
  if mp_of(p) < c then return false end
  return c <= 0 or hod.spend_mp(p, c)
end
local function strike(p, x, y, hw, hh, power, elements, life, key)   -- NativeHit (key: one hit an enemy for the strikes sharing it)
  if not p.is_local or not (x == x and y == y) or abs(x) > 1e7 or abs(y) > 1e7 then return nil end
  local t = {owner = p, x = x, y = y, hw = max(1, hw), hh = max(1, hh), power = min(1e6, max(1, power)),
             life = min(.5, max(.02, life or .12)), key = key}
  t["repeat"] = t.life
  if elements and elements ~= 0 then t.elements = elements & 0xFFE0 end
  return hod.strike(t)
end
-- a piercing shot hits each enemy once (bug notes, 2026-11-26): one targeted strike for each enemy under it that it
-- hasn't struck yet (enemy handles as keys, as black_dog_touched's); the last strike is the shot's, for strike_touched.
-- (A field of SHOTS, not a local: the main chunk is at Lua's 200-local limit.)
function SHOTS.strike_new_enemies(p, q, x, y, hw, hh)
  if not p.is_local or not (x == x and y == y) or abs(x) > 1e7 or abs(y) > 1e7 then return nil end
  hw, hh = min(4096, max(1, hw)), min(4096, max(1, hh))
  local boxes = hod.enemy_boxes{x = x, y = y, hw = hw, hh = hh}
  q.struck = q.struck or {}
  local last
  for _, b in ipairs(boxes or {}) do
    local e = b.enemy
    if e and not q.struck[e] then
      q.struck[e] = true
      local t = {owner = p, x = x, y = y, hw = hw, hh = hh, power = min(1e6, max(1, q.power)), life = .12, target = e}
      if q.element and q.element ~= 0 then t.elements = q.element & 0xFFE0 end
      last = hod.strike(t) or last
    end
  end
  return last
end

-- terrain (TerrainProbe / WallTerrain / SolidTerrain / SweepTerrain)
local function wall(x, y) return hod.wall(x, y) == true end
local function solid(x, y, floors)
  if wall(x, y) then return true end
  return floors ~= false and (hod.floor_push(x, y) or 0) ~= 0
end
local OX, OY = {0, -1, 1, 0, 0}, {0, 0, 0, -1, 1}
-- moves (oldx, oldy) toward (x, y) in 4 px steps with 5 probes; true (and the last free point) when terrain stops it.
-- leave = {age, cx, cy, falling}: a young shot spawned in terrain may move out of it toward his centre.
local function sweep(oldx, oldy, x, y, hw, hh, leave)
  local dx, dy = x - oldx, y - oldy
  local steps = max(1, math.ceil(max(abs(dx), abs(dy)) / 4))
  local down
  if leave and leave.falling ~= nil then down = leave.falling else down = dy > 0 end
  if leave and leave.age < .25 and dx * (leave.cx - oldx) + dy * (leave.cy - oldy) > 0 and solid(oldx, oldy, down) then
    return false, x, y
  end
  local deeper = {true, dx < 0, dx > 0, dy < 0, dy > 0}
  local use = {}
  for k = 1, 5 do use[k] = deeper[k] or not solid(oldx + OX[k] * hw, oldy + OY[k] * hh, down) end
  local sx, sy = oldx, oldy
  for n = 1, steps do
    local nx, ny = oldx + dx * n / steps, oldy + dy * n / steps
    for k = 1, 5 do
      if use[k] and solid(nx + OX[k] * hw, ny + OY[k] * hh, down) then return true, sx, sy end
    end
    sx, sy = nx, ny
  end
  return false, x, y
end

-- the pool
local function pool_of(s)
  local pool = s.pool
  if not pool then pool = {gen = 0} s.pool = pool end
  return pool
end
local function count(s)
  local n = 0
  for i = 1, 16 do if s.pool and s.pool[i] then n = n + 1 end end
  return n
end
local function room(s, required) return 16 - count(s) >= (required or 1) end
local function add(s, q)
  local pool = pool_of(s)
  for i = 1, 16 do
    if not pool[i] then
      pool.gen = (pool.gen % 65535) + 1
      q.gen = pool.gen
      q.age, q.life, q.next_hit, q.period = q.age or 0, q.life or 0, q.next_hit or 0, q.period or 0
      q.vx, q.vy, q.angle, q.flags = q.vx or 0, q.vy or 0, q.angle or 0, q.flags or 0
      q.hw, q.hh, q.power, q.element = q.hw or 10, q.hh or 10, q.power or 1, q.element or 0
      if q.vx < 0 then q.flags = q.flags | LEFT end
      pool[i] = q
      return q
    end
  end
end
local function owned_kind(s, kind, timing)
  for i = 1, 16 do
    local q = s.pool and s.pool[i]
    if q and q.kind == kind and (timing == nil or q.timing == timing) then return true end
  end
  return false
end
local function reset_pool(s) s.pool = nil end
-- FireShot / DssShot
local function fire_shot(x, y, dir, speed, power, element)
  return {kind = SHOT, x = x, y = y, vx = dir * speed, life = 1.6, period = 4 / HZ, power = power, element = element,
          hw = 10, hh = 10, art = "diana", flags = DIE}
end
local function dss_shot(x, y, vx, vy, resource, phase, power, element, life)
  return {kind = SHOT, x = x, y = y, vx = vx, vy = vy, life = life or 1.5, period = 4 / HZ, power = power,
          element = element, art = fx(resource, phase), hw = 8, hh = 8, flags = DIE}
end
local function puff(q)
  if type(q.art) == "string" and IS_CRASH_ART[q.art] then return false end
  q.kind, q.age, q.life, q.vx, q.vy, q.art, q.period = PUFF, 0, .33, 0, 0, "impact", 0
  q.flags = q.flags & LEFT
  return true
end
local function blast(q)
  q.kind, q.age, q.life, q.vx, q.vy, q.art = BLAST, 0, 20 / HZ, 0, 0, "blast"
  q.flags, q.period, q.next_hit, q.hw, q.hh = q.flags & LEFT, 1, 0, 16, 16
end

-- Item Crash (Pluto + Salamander): the B slot's sub-weapon family
-- (SHOTS.crash_families: a sub-weapon's item -> its family; the retro ones crash as what they are drawn after)
SHOTS.crash_families = {}
for name, family in pairs({knife = 0, axe = 1, ["holy-water"] = 2, cross = 3, ["ricochet-rock"] = 4, bible = 5,
                           javelin = 6, ["r-boomerang"] = 3, ["r-fire-bomb"] = 2, ["r-axe"] = 1, ["r-dagger"] = 0}) do
  local item = hod.item("game:subweapon/" .. name)   -- (nil: the DLC it comes with isn't installed)
  if item then SHOTS.crash_families[item] = family end
end
local function crash_family(item) return item and SHOTS.crash_families[item] or 7 end
local function begin_crash(p, s)
  local family = crash_family(hod.get(p, "equip.skill"))
  if family >= 7 or not room(s, 9) or owned_kind(s, CRASH) or not spend(p, s, S.cost.crash[family + 1]) then
    return false
  end
  add(s, {kind = CRASH, x = p.x, y = p.y, life = family == 0 and 2 or family == 2 and 2.5 or .05, family = family,
          power = magic(p, s, 1.5), vx = facing(p), hw = 1, hh = 1})
  return true
end
local function crash_wave(s, c)
  local f = c.family
  local rapid = f == 0 or f == 2
  if c.next_hit > c.age then return end
  if not rapid and c.next_hit > 0 then return end
  local wave = floor(c.angle)
  c.angle = c.angle + 1
  c.next_hit = c.age + (f == 0 and 4 / HZ or .3)
  local n = f == 0 and 1 or f == 2 and 3 or f == 3 and 3 or f == 5 and 4 or f == 6 and 5 or 8
  for i = 0, n - 1 do
    if not room(s) then break end
    local q = {kind = SHOT, life = 1.5, period = 4 / HZ, power = c.power, x = c.x, y = c.y - 26, vx = c.vx * 240,
               hw = 12, hh = 8, art = CRASH_ART[f + 1]}
    if f == 0 then q.vx, q.y, q.life, q.flags, q.hw, q.hh = c.vx * 8 * HZ, q.y + (wave % 3 - 1) * 6, .7, DIE, 17, 4
    elseif f == 1 then
      local a = i * TAU / n
      q.vx, q.vy, q.hw, q.hh = cos(a) * 150, sin(a) * 150, 14, 14
    elseif f == 2 then
      q.x, q.y, q.vx, q.vy, q.life, q.element, q.hw, q.hh = c.x - 100 + (i * 79 + wave * 29) % 200, c.y - 120, 0, 190,
                                                            .7, 0x800, 12, 14
    elseif f == 3 then
      q.x, q.y, q.vx, q.vy, q.life, q.flags, q.element, q.hw, q.hh = q.x + (i - 1) * 70, q.y - 20, 0, -55, 2, CROSS,
                                                                     0x800, 22, 22
    elseif f == 4 then
      local a = i * TAU / n
      q.kind, q.vx, q.vy, q.life, q.hw, q.hh = ROCK, cos(a) * 200, sin(a) * 200, 2.5, 12, 12
    elseif f == 5 then
      q.kind, q.vx, q.angle, q.life, q.element, q.hw, q.hh = CRASH_ORBIT, 70, i * TAU / n, 2.5, 0x800, 12, 12
    elseif f == 6 then
      q.y, q.vx, q.life, q.hw, q.hh = q.y + (i - 2) * 18, c.vx * 280, 1, 48, 6
    end
    add(s, q)
  end
end

-- the direct casts on the RB edge (DirectCast / CastOtherApollo)
local APOLLO_COUNT = {1, 1, 1, 5, 6, 1, 1, 1, 8, 1}
local function cast_other_apollo(p, s)
  local a = s.attribute
  if not room(s, APOLLO_COUNT[a + 1]) or not spend(p, s, cost(s)) then return false end
  local x, y, dir, power = p.x, p.y, facing(p), magic(p, s, 1)
  for i = 0, APOLLO_COUNT[a + 1] - 1 do
    local q = dss_shot(x + dir * 18, y - 26, dir * 120, 0, 50 + a, 0, power, element(s), 2)
    if a == 1 then q.kind, q.vx, q.vy, q.period, q.angle, q.timing, q.life = SPAWNER, dir * 65, -110, .2, 0, 1, 2
    elseif a == 2 then q.flags, q.vx, q.timing, q.life = 0, dir * 220, 2, 1.7
    elseif a == 3 then
      q.kind, q.x, q.y, q.vx, q.next_hit, q.period, q.life, q.power = FIELD, x + dir * (18 + 24 * i), y, 0, .15, 1, .7,
                                                                      power * 1.3
    elseif a == 4 then
      q.x, q.y, q.vx, q.vy, q.life, q.power = x - 100 + 40 * i, y - 140 - 12 * (i % 2), dir * 20, 240, 1, power * 1.3
    elseif a == 5 then q.kind, q.vx, q.life, q.period, q.power, q.flags = FIELD, 0, 4, .3, power * .25, 0
    elseif a == 6 then q.kind, q.timing, q.vx, q.period, q.life, q.power, q.flags = SPAWNER, 6, dir * 25, .3, 3, power * .5, 0
    elseif a == 7 then q.kind, q.life, q.power, q.flags, q.period = HOMING, 3, power * .6, STICK, .25
    elseif a == 8 then q.x, q.y, q.vx, q.vy, q.life, q.power = x - 100 + 28 * i, y - 140, dir * 50, 240, 1, power * 1.4
    elseif a == 9 then   -- (Black Dog: x1.5, sticks to the first enemy and hits it every .5 s; was x4, piercing)
      q.kind, q.vx, q.life, q.power, q.flags, q.period = HOMING, dir * 90, 4, power * 1.5, STICK, .5 end
    if S.pass_through.apollo[a + 1] then q.flags = q.flags & ~DIE end
    add(s, q)
  end
  if a == 7 then DSS.sound(p, 332) end
  if a == 8 then DSS.sound(p, 326) end
  if a == 9 then DSS.sound(p, 324) end
  s.cast, s.special, s.crash = pose_seconds(POSES.apollo_body), pose_seconds(POSES.apollo_body), false
  return true
end
local function direct_cast(p, s)
  if not SHOTS_ON or s.cast > 0 or not direct(s) or s.attribute >= 10 then return false end
  if s.action == PLUTO then
    if not begin_crash(p, s) then return false end
    s.cast, s.special, s.crash = .5, .5, true
  elseif s.attribute ~= 0 then
    if not cast_other_apollo(p, s) then return false end
  else
    if not room(s) or not spend(p, s, cost(s)) then return false end
    local dir = facing(p)
    add(s, {kind = ARC, x = p.x + dir * 16, y = p.y - 30, vx = dir * 2.5 * HZ, vy = -5 * HZ, life = 1.5,
            power = magic(p, s, 1.5), element = element(s), hw = 10, hh = 10, art = "bomb"})
    s.cast, s.special, s.crash = pose_seconds(POSES.apollo_body), pose_seconds(POSES.apollo_body), false
  end
  s.enabled, s.pulse, s.fade = true, 0, 0
  return true
end

-- the swing's melee and shots (UpdateSalamander / OtherMelee): Diana's shot and Mars' blade, 16 ticks into a swing
local function mars_pose(motion) return motion == 188 and 1 or motion == 189 and 2 or 0 end
local function mars_swing(p, s, state, motion)
  return motion and motion < 191 and s.action == MARS and s.paid_swing and active(p, s) and whip_state(state, motion)
end
local function other_melee(p, s, dt, motion)
  local a, dir, x, y = s.attribute, facing(p), p.x, p.y
  s.swing_age = s.swing_age + dt
  local stage = s.swing_stage
  if s.action == MARS then
    local threshold = a == 1 and 6 or a == 3 and 48 or a == 9 and 80 or 16
    local hits = a == 5 and 2 or a == 7 and 4 or 1
    if a == 6 and s.charging then s.swing_age, s.swing_stage = 0, 0 return end   -- (no blow while charging)
    if a == 7 then   -- (Thunderbird: the art holds after each punch until the next press is counted)
      s.art_age = min((s.art_age or 0) + dt, (16 + (max(1, s.presses) - 1) * 14 + 8) / HZ)
    end
    if a == 7 and stage > 0 and s.presses <= stage then return end
    local age = a == 7 and s.art_age or s.swing_age
    if stage >= hits or age < (threshold + stage * (a == 7 and 14 or 7)) / HZ then return end
    s.swing_stage = stage + 1
    local power = melee(p, s, S.mars_power[a + 1])
    if a == 9 then add(s, dss_shot(x + dir * 30, y - 26, dir * 6 * HZ, 0, 39, 0, power, element(s), 1)) return end
    local charge = a == 6 and 1 + min(3, s.slash_charge or s.charge) or 1
    local reach = a == 2 and 70 or a == 8 and 105 or a == 6 and 45 * charge or 40
    if not DRAW.mars_strike(p, s, motion, power * charge, element(s), stage % 4) then
      local hx, hy, hw, hh = DRAW.mars_hit_box(s, motion, x, DRAW.origin_y(p), dir)   -- (the weapon art's box)
      if not hx then
        hx, hy, hw, hh = x + dir * reach * .5, y - (mars_pose(motion) == 1 and 20 or 34), floor(reach * .5),
                         a == 8 and 28 or 24
      end
      strike(p, hx, hy, hw, hh, power * charge, element(s))
    end
    if a == 3 then strike(p, x, y - 4, 160, 8, power, 0) DSS.sound(p, 224) end
    if a == 4 then DSS.sound(p, 207) end
    return
  end
  if a == 7 or stage > 0 or s.swing_age < 16 / HZ then return end
  s.swing_stage = 1
  local n = (a == 1 or a == 2 or a == 4) and 3 or a == 9 and 8 or 1
  for i = 0, n - 1 do
    local vx, vy, phase = dir * 120, 0, 0
    if n == 3 then vy = (i - 1) * 45 end
    if a == 9 then local an = i * TAU / 8 vx, vy, phase = cos(an) * 110, sin(an) * 110, 2 end
    if a == 4 then vx, vy = dir * (70 + 35 * i), -(150 + 20 * i) end
    if a == 5 then vx, vy, phase = dir * 110, -150, 3 end
    local q = dss_shot(x + dir * 45, y - (mars_pose(motion) == 1 and 14 or 26), vx, vy, 40 + a, phase,
                       magic(p, s, 1), element(s), a == 1 and .65 or 1.5)   -- (Black Dog x1, was x2)
    if a == 2 then q.vx, q.vy, q.life = q.vx * .6, q.vy * .6, 2 end
    if a == 3 then q.kind, q.y, q.vx, q.life = GROUND, y - 4, dir * 130, 1.8 DSS.sound(p, 109) end
    if a == 4 then q.timing = GRAVITY end
    if a == 5 then q.timing, q.flags, q.period, q.power, q.life = GRAVITY, q.flags | STICK, 8 / HZ, q.power * .5, 3 end
    if a == 6 then q.vx, q.power = dir * 300, q.power * 2 end
    if a == 8 then q.kind, q.life, q.period, q.power = HOMING, 3, .2, q.power * .6 end
    if a == 9 then q.life = .45 end
    if S.pass_through.diana[a + 1] then q.flags = q.flags & ~DIE else q.flags = q.flags | DIE end
    add(s, q)
  end
end
local function swing_melee(p, s, dt, state, motion)
  s.special = max(0, (s.special or 0) - dt)
  local diana = s.action == DIANA and s.paid_swing and active(p, s) and whip_state(state, motion)
  local mars = mars_swing(p, s, state, motion)
  if s.attribute > 0 and (mars or diana) then other_melee(p, s, dt, motion) return end
  if not mars and not diana then return end
  s.swing_age = s.swing_age + dt
  if s.swing_age >= 16 / HZ and s.swing_stage == 0 then
    local dir, crouch = facing(p), mars_pose(motion) == 1
    s.swing_stage = 1
    if diana then
      local q = fire_shot(p.x + dir * 48, p.y - (crouch and 14 or 26), dir, 2 * HZ, magic(p, s, 1), element(s))
      if S.pass_through.diana[1] then q.flags = q.flags & ~DIE end
      add(s, q)
      return
    end
    if DRAW.mars_strike(p, s, motion, melee(p, s, 1.10), 0x100, 0) then return end
    local hx, hy, hw, hh = DRAW.mars_hit_box(s, motion, p.x, DRAW.origin_y(p), dir)   -- (the weapon art's box)
    if not hx then hx, hy, hw, hh = p.x + dir * 20, p.y - (crouch and 25 or 40), 40, 24 end
    strike(p, hx, hy, hw, hh, melee(p, s, 1.10), 0x100)
  end
end

-- a whip swing (Swing's projectile reset + RecordDssSwing): arms the Pluto shadow and the Skeleton's bone (one throw
-- in 16 is the big bone: the owner rolls; step 8 sends it)
local function record_swing(p, s, big)
  s.presses = 1
  if s.action == MARS or s.action == DIANA then s.swing_age, s.swing_stage, s.art_age = 0, 0, 0 end
  if active_pair(p, s, PLUTO, 3) then s.shadow_age, s.shadow_armed = 0, true end
  if not active_pair(p, s, PLUTO, 9) then return false end
  if big == nil then big = hod.rand_int(0, 15) == 0 end
  s.bone_age, s.bone, s.bone_thrown = 0, big and 2 or 1, false
  return big
end

-- the per-frame DSS actors (AllDssFrame, PlutoFrame)
local function ensure_actor(s, kind, attribute, art, x, y, power, elem, n)
  local have = 0
  for i = 1, 16 do
    local q = s.pool and s.pool[i]
    if q and q.kind == kind and q.timing == attribute then have = have + 1 end
  end
  for i = have, (n or 1) - 1 do
    add(s, {kind = kind, x = x, y = y, power = power, element = elem, timing = attribute, art = art,
            angle = TAU * i / (n or 1), hw = 12, hh = 12})
  end
end
local function pluto_frame(p, s, dt)
  local x, y, dir = p.x, p.y, facing(p)
  if active_pair(p, s, PLUTO, 9) then
    s.bone_age = (s.bone_age or 0) + dt
    if (s.bone or 0) ~= 0 and s.bone_age >= 15 / HZ then
      local big = s.bone == 2
      local q = dss_shot(x + dir * 16, y - 24, dir * 160, -115, 99, big and 5 or 2, big and 9999 or magic(p, s, 1), 0, 2)
      q.timing = GRAVITY
      if big then q.hw, q.hh, q.flags = 30, 14, q.flags & ~DIE end
      add(s, q)
      s.bone, s.bone_thrown = 0, true
    end
  else s.bone = 0 end
  if active_pair(p, s, PLUTO, 3) then   -- the shadow: a hit from where he stood 8 updates ago, 24 ticks after a swing
    local h = s.history or {}
    s.history = h
    table.insert(h, 1, {x, y})
    if #h > 9 then h[10] = nil end
    s.shadow_age = (s.shadow_age or 0) + dt
    if s.shadow_armed and s.shadow_age >= 24 / HZ then
      local d = h[min(#h, 9)]
      strike(p, d[1] + dir * 36, d[2] - 24, 36, 12, melee(p, s, 1), 0)
      s.shadow_armed = false
    end
  else s.shadow_armed, s.history = false, nil end
end
local function all_dss_frame(p, s, dt, state, motion)
  s.diana_cool = max(0, (s.diana_cool or 0) - dt)
  local x, y, a = p.x, p.y, s.attribute
  local on = active(p, s) and alive(p) and s.cast <= 0
  local held = s.held
  if on and s.action == MARS and a == 6 and s.charging and held & ATTACK ~= 0 then   -- the wind slash's charge cues
    local lv, before = min(3, floor(s.charge / .75)), s.charge - dt
    if before <= 1e-6 or lv ~= min(3, floor(max(0, before) / .75)) then DSS.sound(p, 208) end
  end
  if on and s.action == MARS and a == 7 and held & ATTACK ~= 0 and (s.prev_held or 0) & ATTACK == 0 then
    s.presses = min(4, (s.presses or 0) + 1)
  end
  if on and s.action == JUPITER and a ~= 0 then
    local power = magic(p, s, 1)
    if a == 1 then ensure_actor(s, ALL_ORBIT, a, fx(21), x, y - 26, power * .25, element(s), 4) end
    if a == 8 and p.is_local then hod.clear_enemy_shots(p, 32, 0, -26) end   -- the holy barrier (HolyBarrier)
    if a == 5 or a == 8 or a == 9 then
      ensure_actor(s, ALL_ORBIT, a, fx(20 + a), x, y - 26, power * (a == 9 and 1 or a == 5 and .25 or .6), element(s))   -- (Black Dog x1, was x2)
    end
    if a == 2 and held & 3 == 0 and s.last_x2 and abs(x - s.last_x2) < .01 and abs(y - s.last_y2) < .01 then
      s.still = (s.still or 0) + dt
      if s.still >= 1 then
        s.still = s.still - 1
        heal(p, s, max(1, floor((p.hp_max or 0) * .01)))
      end
    else s.still = 0 end
    if a == 9 and p.is_local then   -- Jupiter + Black Dog: 1 % of max HP a second, never below 1 HP (hod.drain_hp)
      s.hp_drain = (s.hp_drain or 0) + dt
      if s.hp_drain >= 1 then
        s.hp_drain = s.hp_drain - 1
        local mx = p.hp_max
        if type(mx) == "number" and mx > 0 then hod.drain_hp(p, min(1e6, max(1, mx * .01))) end
      end
    end
  end
  if on and s.action == SATURN and a ~= 0 then
    ensure_actor(s, ALL_FAMILIAR, a, fx(70 + a), x, y - 40, magic(p, s, 1) * .5, element(s))
  end
  if on and s.action == DIANA and a == 7 and whip_state(state, motion) and motion >= 191 and s.diana_cool <= 0
     and spend(p, s, cost(s)) then
    local q = dss_shot(x, y - 24, 0, 0, 47, 0, magic(p, s, 1), 0x400, .25)
    q.kind, q.flags, q.period = FIELD, 0, .2
    add(s, q)
    s.diana_cool = .25
  end
  pluto_frame(p, s, dt)
  s.prev_held, s.last_x2, s.last_y2 = held, x, y
end

-- Saturn + Salamander: the bat shoots when he attacks, each shot paid (SaturnShot)
local function saturn_shot(p, s, pressed, dt)
  s.bat_cool = max(0, (s.bat_cool or 0) - dt)
  if s.action ~= SATURN or not s.enabled or s.attribute ~= 0 or s.cast > 0 or s.bat_cool > 0 or pressed & ATTACK == 0 then
    return
  end
  for i = 1, 16 do
    local q = s.pool and s.pool[i]
    if q and q.kind == FAMILIAR then
      if room(s) and (not p.is_local or mp_of(p) >= cost(s)) then
        q.art, q.age, q.flags = "bat_attack", 0, q.flags | BAT_FIRE
        s.bat_cool = 32 / HZ
      end
      return
    end
  end
end

-- Pluto + Serpent: a second sub-weapon follows each one he throws. The game's cast event names the sub-weapon (its
-- item and level) and SHOTS.second_due makes it dss.json pluto_serpent_delay later as the game's own
-- object (hod.cast_skill: its own flight, spin, sound, damage and hits; no pose, no MP, no second cast event). Only his
-- own machine can make one (cast_skill is nil for a remote copy), so partners online don't see the second throw.
-- (The compiled port's trigger, an MP drop with button 0x10 held, never fired here: the Simon host's sub-weapon
-- button is 0x80; the first Lua version drew pool shots with stand-in flight, wrong for most sub-weapons.)
-- Every sub-weapon he can throw is copied, Cross, the retro and DLC ones too (user, 2026-12-04; Dana's compiled pair
-- left out Cross and anything past Item Crash's seven families).
local function second_subweapon(p, s, item, level)
  if not p.is_local or not alive(p) or not active_pair(p, s, PLUTO, 1) or not item then return end
  level = math.type(level) == "integer" and min(98, max(0, level)) or 0
  -- (his facing, 1 right / -1 left. The game's factory takes its facing word (0 right, 1 left); HoD Tools 0.7.3's proxy
  -- passed dir on as it was, so there the object always faces left; the fix is in the tools PR feat/saved-loadout-read.)
  local ok, h = pcall(hod.cast_skill, {player = p, item = item, level = level, dir = facing(p)})
  if not (ok and h) and not s.second_warned then
    s.second_warned = true
    hod.log("warn", "dss: Pluto + Serpent: the game made no " .. tostring(item.name or item.uuid) .. " (" .. tostring(h) .. ")")
  end
end

-- Saturn's familiars: the nearest enemy within 400 px with no terrain between it and the familiar (bug notes: they
-- flew through walls); at most 8 candidates are tried. The line is one hod.ray_cell call (HoD Tools 0.9.0: the first
-- solid or half-solid cell along it; one-way platforms don't block sight), a wall in the enemy's own last 8 px not
-- counted; an older proxy (or no stage answer) probes every 8 px of the line instead.
function SHOTS.saturn_target(x, y)
  local boxes = hod.enemy_boxes{x = x, y = y, hw = 400, hh = 400}
  local ray = rawget(hod, "ray_cell")
  local tried = 0
  for _, b in ipairs(boxes or {}) do
    if tried >= 8 then break end
    local ex, ey = (b.x0 + b.x1) * .5, (b.y0 + b.y1) * .5
    local dx, dy = ex - x, ey - y
    if b.enemy and dx * dx + dy * dy <= 400 * 400 then
      tried = tried + 1
      local len = sqrt(dx * dx + dy * dy)
      local cx, hx, hy
      if ray then
        local r1, _, _, r4, r5 = ray(x, y, ex, ey)
        cx, hx, hy = r1, r4, r5
      end
      local clear
      if cx == false then clear = true
      elseif cx ~= nil and hx and hy then
        local near = max(0, len - 8)
        clear = (hx - x) * (hx - x) + (hy - y) * (hy - y) >= near * near
      else
        local steps = max(1, math.ceil(len / 8))
        clear = true
        for i = 1, steps - 1 do
          if solid(x + dx * i / steps, y + dy * i / steps) then clear = false break end
        end
      end
      if clear then return b.enemy, ex, ey end
    end
  end
end
-- a projectile's own motion beyond the basic kinds (ExtendedMotion)
local function target_near(x, y)
  local e, ex, ey = hod.nearest_enemy(x, y, 400)
  return e, ex, ey
end
local function enemy_at(e, x, y)   -- (that enemy's box nearest the shot)
  local boxes = hod.enemy_boxes{x = x, y = y, hw = 0, hh = 0, enemy = e}
  local b = boxes and boxes[1]
  if b then return (b.x0 + b.x1) * .5, (b.y0 + b.y1) * .5 end
end
local function extended(p, s, q, dt, on, state, motion)
  local x, y, dir = p.x, p.y, facing(p)
  local k = q.kind
  if k == ALL_ORBIT then
    if not on or s.action ~= JUPITER or s.attribute ~= q.timing then return false end
    q.angle = q.angle + 7 * dt
    local r = q.timing == 1 and 28 or q.timing == 5 and 24 or 0
    q.x, q.y = x + cos(q.angle) * r, y - 26 + sin(q.angle) * r
    q.period = q.timing == 5 and .3 or .2
    return true
  end
  if k == STICKY then
    local tx, ty
    if q.target then tx, ty = enemy_at(q.target, q.x, q.y) end
    if tx then q.x, q.y = tx, ty else q.life = min(q.life, q.age + .2) end
    return true
  end
  if k == HOMING then
    local e, tx, ty = target_near(q.x, q.y)
    if e then
      local dx, dy = tx - q.x, ty - q.y
      local len = max(1, sqrt(dx * dx + dy * dy))
      local w = min(1, 6 * dt)
      q.vx, q.vy = q.vx + (dx / len * 140 - q.vx) * w, q.vy + (dy / len * 140 - q.vy) * w
    end
    q.x, q.y = q.x + q.vx * dt, q.y + q.vy * dt
    return true
  end
  if k == GROUND then   -- rides 4 px above the floor, climbs up to 8 px a frame (48 on its first), ends at a wall
    local nx, ny = q.x + q.vx * dt, q.y
    local climb = q.age - dt <= 0 and 48 or 8
    local n = 0
    while n < climb and solid(nx, ny + 3) do ny, n = ny - 1, n + 1 end
    if solid(nx, ny + 3) or solid(nx + (q.vx < 0 and -4 or 4), ny - 4, false) then return false end
    q.x, q.y = nx, ny
    n = 0
    while n < 8 and not solid(q.x, q.y + 4) do q.y, n = q.y + 1, n + 1 end
    return true
  end
  if k == SPAWNER then
    if q.timing == 1 then   -- Apollo + Serpent: bursts on its timer, on the first enemy it touches, or on terrain
      local x0, y0 = q.x, q.y
      q.vy = q.vy + 200 * dt
      local hit, sx, sy = sweep(x0, y0, q.x + q.vx * dt, q.y + q.vy * dt, 6, 6, {age = q.age, cx = x, cy = y - 26})
      q.x, q.y = sx, sy
      if hit then q.x, q.y, q.age = x0, y0, max(q.age, .75) end
      if q.age >= .75 then
        DSS.sound(p, 324, q.x, q.y)
        for i = 0, 7 do
          local an = i * TAU / 8
          add(s, dss_shot(q.x, q.y, cos(an) * 150, sin(an) * 150, 51, 3 + i % 3, q.power, 0x200, .8))
        end
        return false
      end
    elseif q.timing == 6 then
      q.x = q.x + q.vx * dt
      if q.angle <= q.age then
        q.angle = q.age + .4
        DSS.sound(p, 331, q.x, q.y)
        for i = 0, 3 do
          local an = i * TAU / 4
          add(s, dss_shot(q.x, q.y, cos(an) * 130, sin(an) * 130, 56, 2, q.power, 0, .7))
        end
      end
    end
    return true
  end
  if k == SHOT and q.timing == GRAVITY then q.vy = q.vy + 400 * dt end
  if k == SHOT and q.art == fx(52) then   -- Apollo + Mandragora's leaves
    q.angle = q.angle + dt
    if q.angle > .12 then
      q.angle = 0
      local leaf = dss_shot(q.x, q.y, 0, 20, 52, 1, q.power * .3, 0, .6)
      leaf.flags, leaf.period = 0, .2
      add(s, leaf)
    end
    return true
  end
  if k ~= ALL_FAMILIAR then return true end
  local a = q.timing
  if not on or s.action ~= SATURN or s.attribute ~= a then return false end
  local e, tx, ty = SHOTS.saturn_target(q.x, q.y)
  local spinning = whip_state(state, motion) and motion >= 191
  local auto = a == 1 or a == 3 or a == 5 or a == 7
  local attack = e and (a ~= 5 or (tx - x) * dir < 0)
                 and (auto or ((a == 6 or a == 8 or a == 9) and spinning) or (a ~= 6 and a ~= 8 and a ~= 9 and s.held & ATTACK ~= 0))
  q.period = 0
  if attack and q.angle <= q.age and spend(p, s, cost(s)) then
    q.angle, q.age, q.art = .65, 0, fx(70 + a, 1)
    if auto then q.vx, q.period = 1, .2
    else
      local dx, dy = tx - q.x, ty - q.y
      local len = max(1, sqrt(dx * dx + dy * dy))
      local shot = dss_shot(q.x, q.y, dx / len * 180, dy / len * 180, 70 + a, a == 9 and 9 or 2, q.power, element(s))
      if a == 9 then
        shot.power = shot.power * (1 + min(1.5, s.hold))   -- (up to x2.5, was x4)
        shot.art = fx(79, s.hold < .75 and 9 or s.hold < 1.5 and 4 or s.hold < 2.25 and 6 or 8)
      end
      if S.pass_through.saturn[a + 1] then shot.flags = shot.flags & ~DIE end
      add(s, shot)
    end
  end
  if q.age > .5 then q.art = fx(70 + a) end
  local gx, gy = x - dir * 28, y - 42
  if q.vx ~= 0 and q.age < .35 and e then
    gx, gy = tx, ty
    q.period = .2
  else q.vx = 0 end
  local blend = 1 - .94 ^ (dt * HZ)
  local nx, ny = q.x + (gx - q.x) * blend, q.y + (gy - q.y) * blend
  if q.vx ~= 0 then   -- (a lunge stops at terrain)
    local _, sx, sy = sweep(q.x, q.y, nx, ny, 6, 6)
    nx, ny = sx, sy
  end
  q.x, q.y = nx, ny
  q.flags = (q.flags & ~LEFT) | (dir < 0 and LEFT or 0)
  return true
end

local FAMILIAR_OFFSETS = {{-36, -36}, {-24, -48}, {-48, -24}, {-12, -12}, {-24, -36}, {-24, -12}, {-36, -48},
                          {-12, -24}, {-48, -48}, {-36, -12}, {-12, -36}, {-48, -12}, {-36, -24}, {-12, -48},
                          {-48, -36}, {-24, -24}}
local CUE = {}   -- (CotM's timed cues: Apollo + Manticore at 27 ticks, Black Dog's second at 11, Thunderbird's homing
                 -- shot every 30 while it lives)
-- one update of the pool (UpdateProjectiles)
local function update_pool(p, s, dt, state, motion)
  if not SHOTS_ON then return end
  swing_melee(p, s, dt, state, motion)
  if not alive(p) then reset_pool(s) return end
  local x, y, dir = p.x, p.y, facing(p)
  if not (x and y) then return end
  local on = active(p, s) and s.cast <= 0
  local shield = on and s.action == JUPITER and s.attribute == 0
  local familiar = on and s.action == SATURN and s.attribute == 0
  if shield and not owned_kind(s, ORBIT) then
    for i = 0, 1 do
      add(s, {kind = ORBIT, x = x, y = y - 26, period = 16 / HZ, power = magic(p, s, 1), angle = i * math.pi,
              element = element(s), hw = 8, hh = 8, art = "jupiter"})
    end
  end
  if familiar and not owned_kind(s, FAMILIAR) then add(s, {kind = FAMILIAR, x = x - dir * 26, y = y - 44, art = "bat"}) end
  local pool = pool_of(s)
  if not CUE[55] then CUE[55], CUE[59], CUE[57] = fx(55), fx(59), fx(57) end
  for i = 1, 16 do
    local q = pool[i]
    if q then
      local keep = true
      if (q.kind == ORBIT and not shield) or (q.kind == FAMILIAR and not familiar) then keep = false end
      if keep then
        q.age = q.age + dt
        local t0, t1 = (q.age - dt) * HZ, q.age * HZ
        if q.art == CUE[55] and t0 < 27 and t1 >= 27 then DSS.sound(p, 329, q.x, q.y) end
        if q.art == CUE[59] and t0 < 11 and t1 >= 11 then DSS.sound(p, 324, q.x, q.y) end
        if q.art == CUE[57] and q.age - dt > 0 and q.age < q.life and floor(t1 / 30) ~= floor(t0 / 30) then
          DSS.sound(p, 332, q.x, q.y)
        end
        local touched = q.strike and hod.strike_touched(q.strike)
        if touched then q.strike = nil end
        local handled = false
        if touched then
          if q.flags & STICK ~= 0 then   -- (MarkProjectileHit: a sticky shot holds on to the enemy it struck)
            q.kind, q.target = STICKY, (hod.nearest_enemy(q.x, q.y, 64))
            q.flags, q.vx, q.vy = q.flags & ~(DIE | STICK), 0, 0
          elseif q.kind == SPAWNER and q.timing == 1 then q.age = max(q.age, .75)
          elseif q.flags & DIE ~= 0 then
            if q.kind == ARC then blast(q) elseif not puff(q) then keep = false end
            handled = true
          end
        end
        if keep and not handled then
          local leave = {age = q.age, cx = x, cy = y - 26}
          if not extended(p, s, q, dt, on, state, motion) then keep = false
          else
            local k = q.kind
            if k == ARC then
              q.vy = min(8 * HZ, q.vy + .25 * HZ * HZ * dt)
              local hit
              hit, q.x, q.y = sweep(q.x, q.y, q.x + q.vx * dt, q.y + q.vy * dt, 6, 6, leave)
              if hit then blast(q) DSS.sound(p, 322, q.x, q.y) end
            elseif k == SHOT then
              local ox, oy = q.x, q.y
              q.x, q.y = q.x + q.vx * dt, q.y + q.vy * dt
              local raining = (q.art == fx(54) or q.art == fx(58)) and q.age < .5
              if not raining and (q.art == "diana" or q.art == "bat_fire" or q.flags & DIE ~= 0) then
                local hit, sx, sy = sweep(ox, oy, q.x, q.y, min(8, q.hw), min(6, q.hh), leave)
                if hit then
                  q.x, q.y = sx, sy
                  if not puff(q) then keep = false end
                end
              end
            elseif k == ORBIT then
              q.angle = q.angle + TAU / 256 * HZ * dt
              local tick = floor(q.age * HZ) % 512
              local r = 24 + (tick < 256 and tick or 512 - tick) / 16
              local blend = 1 - .875 ^ (dt * HZ)
              q.x = q.x + (x + cos(q.angle) * r - q.x) * blend
              q.y = q.y + (y - 26 + sin(q.angle) * r - q.y) * blend
            elseif k == FAMILIAR then
              if q.art == "bat_attack" and q.age >= 32 / HZ then q.art, q.age = "bat", 0 end
              q.flags = (q.flags & ~LEFT) | (dir < 0 and LEFT or 0)
              q.angle = q.angle + dt
              local o = FAMILIAR_OFFSETS[floor(q.angle * HZ / 64) % 16 + 1]
              local blend = 1 - (31 / 32) ^ (dt * HZ)
              q.x, q.y = q.x + (x + dir * o[1] - q.x) * blend, q.y + (y + o[2] - q.y) * blend
              if q.flags & BAT_FIRE ~= 0 and q.age >= 8 / HZ then
                q.flags = q.flags & ~BAT_FIRE
                if room(s) and spend(p, s, cost(s)) then
                  local shot = fire_shot(q.x, q.y, dir, 3 * HZ, magic(p, s, .5), element(s))
                  shot.art, shot.hw, shot.hh = "bat_fire", 7, 7
                  if S.pass_through.saturn[1] then shot.flags = shot.flags & ~DIE end
                  add(s, shot)
                end
              end
            elseif k == CRASH then crash_wave(s, q)
            elseif k == CRASH_ORBIT then
              q.angle = q.angle + 4 * dt
              q.x, q.y = x + cos(q.angle) * q.vx, y - 26 + sin(q.angle) * q.vx
            elseif k == ROCK then
              local hit, nx = sweep(q.x, q.y, q.x + q.vx * dt, q.y, 10, 10,
                                    {age = q.age, cx = x, cy = y - 26, falling = q.vy > 0})
              if hit then q.vx = -q.vx end
              q.x = nx
              local hit2, _, ny = sweep(q.x, q.y, q.x, q.y + q.vy * dt, 10, 10, leave)
              if hit2 then q.vy = -q.vy end
              q.y = ny
            end
          end
        end
        if keep and q.life > 0 and q.age >= q.life then
          if q.kind == ARC then blast(q) DSS.sound(p, 322, q.x, q.y) else keep = false end
        elseif keep and q.period > 0 then
          q.next_hit = q.next_hit - dt
          if q.next_hit <= 0 then
            q.next_hit = q.period
            local hx, hy, hw, hh = q.x, q.y, q.hw, q.hh
            local drawn = art_frame(q.art, q.age)
            if drawn >= ALL.first and drawn < ALL["end"] then
              local b = ALL.bounds[drawn - ALL.first + 1]
              local f = q.flags & LEFT ~= 0 and -1 or 1
              hx, hy = hx + (b[1] + b[3]) * .5 * f, hy + (b[2] + b[4]) * .5
              hw, hh = min(160, max(1, (b[3] - b[1]) // 2)), min(90, max(1, (b[4] - b[2]) // 2))
            end
            if (q.kind == SHOT or q.kind == HOMING or q.kind == GROUND) and q.flags & (DIE | STICK) == 0 then
              q.strike = SHOTS.strike_new_enemies(p, q, hx, hy, hw, hh)   -- (piercing: each enemy once)
            else
              q.strike = strike(p, hx, hy, hw, hh, q.power, q.element, q.period)
            end
          end
        end
      end
      if not keep then pool[i] = nil end
    end
  end
end

-- the pool drawn (frames of his body sprite; the rest of the DSS drawing is step 6)
local function scale_of(v) return (type(v) == "number" and v == v and abs(v) >= 1 / 64 and abs(v) <= 32) and abs(v) or 1 end
local function draw_pool(p, s)
  if not SHOTS_ON or not s.pool then return end
  local sprite = hod.body_sprite(p)
  if not sprite then return end
  for i = 1, 16 do
    local q = s.pool[i]
    if q and q.art and q.kind ~= CRASH then
      local f = art_frame(q.art, q.age)
      if f and f > 0 and q.x == q.x and q.y == q.y and abs(q.x) < 1e7 and abs(q.y) < 1e7 then
        local o = {flip = q.flags & LEFT ~= 0}
        if q.flags & CROSS ~= 0 then   -- (Item Crash's crosses: twice his scale)
          o.scale_x, o.scale_y = scale_of(p.scale_x) * 2, scale_of(p.scale_y) * 2
        end
        if not hod.draw(sprite, f, q.x, q.y, DRAW.fx(f, o)) then return end
      end
    end
  end
end

SHOTS.direct_cast, SHOTS.update, SHOTS.draw, SHOTS.record_swing = direct_cast, update_pool, draw_pool, record_swing
SHOTS.all_dss_frame, SHOTS.saturn_shot, SHOTS.second_subweapon = all_dss_frame, saturn_shot, second_subweapon
SHOTS.reset, SHOTS.count, SHOTS.on = reset_pool, count, SHOTS_ON
function SHOTS.second_due(p, s, dt)
  local l = s.second
  if not l then return end
  for i = #l, 1, -1 do
    local e = l[i]
    e.t = e.t - dt
    if e.t <= 0 then
      table.remove(l, i)
      second_subweapon(p, s, e.item, e.level)
    end
  end
  if #l == 0 then s.second = nil end
end
-- the throw itself stays native; a raised error would turn the mod off, so the handler runs under pcall
hod.on("cast", function(p, e)
  pcall(function()
    local s = hod.vars(p).dss   -- (only his players have DSS state)
    if s and p.is_local and e.item and active_pair(p, s, PLUTO, 1) then
      local l = s.second or {}
      s.second = l
      if #l < 4 then
        local d = S.pluto_serpent_delay
        l[#l + 1] = {t = (type(d) == "number" and d >= 0 and d <= 2) and d or .45, item = e.item, level = e.level}
      end
    end
  end)
  return "native"
end, {filter = {kind = "subweapon"}})

-- ---- step 5: Uranus' summon (nathan_uranus_guest.h BeginSummon / UpdateSummon / AnchorSummon, nathan.h's aura hit) ---
-- 448 ticks: hod.anchor holds him where the cast started (this machine's player); at 1 s the attribute's sound, and
-- Unicorn's heal (16 % of max HP x PairHealing for him, an ally strike 160 x 90 at y - 40 for the other players, made
-- on every machine as the spec asks); every other attribute strikes with the art run's particle timeline (dss_art.json
-- "summon": particles relative to where the cast started), power = magic x the attribute's row, its Mercury element.
-- Black Dog: an enemy a particle strikes gets an aura (8 at most) that strikes it once (magic x .22); each new enemy a
-- Black Dog strike meets heals him 1 % of max HP x PairHealing. The drawing (body, lift, effects, cores, auras) is
-- step 6's.
-- Differences from the compiled port (the engine as built), each a small one:
--   * A particle is one strike per tick at its box then (life 2 ticks); the game's 12-tick repeat window is shared by
--     the strike key (particle id % 4: hod.strike has keys 0-3; Dana's colliders, a hit-id byte of id % 32). Its
--     strikes share one list of enemies seen (one heal and one aura per enemy while the particle lives, as its one
--     collider's). An aura's strike has no key (its own repeat window, as Dana's hit-id 0xF0 + n).
--   * The enemy a Black Dog particle struck is found with hod.enemy_boxes over the strike's box (strike_touched
--     doesn't say which); its aura strikes where the enemy was then (Dana's followed it each update).
local SUMMON_ART = ART and ART.summon
if ART and not SUMMON_ART then hod.log("warn", "dss: dss-art has no summon tables (an older art run): Uranus strikes nothing") end
local URANUS_POWER = {1, 1, 1.12, 1.12, 1.10, .71, .84, 1.32, 0, .22}
local URANUS_SOUND = {350, 351, 352, 350, 350, 353, 353, 354, 352, 354}
local AURAS = 8
local function summoning(p, s) return s.action == URANUS and s.cast > 0 and active(p, s) and alive(p) end
local function summon_strike(p, x, y, hw, hh, power, elements, key, life)
  if not p.is_local or not (x == x and y == y) or abs(x) > 1e7 or abs(y) > 1e7 then return nil end
  local t = {owner = p, x = x, y = y, hw = max(1, hw), hh = max(1, hh), power = min(1e6, max(1, power)), key = key,
             life = life or 2 / HZ}
  t["repeat"] = 12 / HZ
  if elements and elements ~= 0 then t.elements = elements & 0xFFE0 end
  return hod.strike(t)
end
local function aura_pose(age)   -- ContactPose: 0-6, 7 = over
  local tick, aura = floor(max(0, age) * HZ), SUMMON_ART.aura
  for n = 1, 7 do
    if tick < aura[n][2] then return n - 1 end
    tick = tick - aura[n][2]
  end
  return 7
end
local function black_dog_heal(p, s)   -- (nathan.h: 1 % of max HP, at least 1, x PairHealing)
  local mx = p.hp_max
  if type(mx) == "number" and mx > 0 then heal(p, s, max(1, floor(mx * .01))) end
end
-- the enemies a touched Black Dog strike met: each new one heals him; a particle's gives it an aura (SummonContact)
local function black_dog_touched(p, s, sm, st)
  local boxes = hod.enemy_boxes{x = st.x, y = st.y, hw = st.hw, hh = st.hh}
  for _, box in ipairs(boxes or {}) do
    local e = box.enemy
    if e and not st.seen[e] then
      st.seen[e] = true
      black_dog_heal(p, s)
      if st.particle then
        local slot, known = nil, false
        for n = 1, AURAS do
          local c = sm.auras[n]
          if c and c.enemy == e and aura_pose(s.pulse - c.born) < 7 then known = true break end
          if not c or aura_pose(s.pulse - c.born) == 7 then slot = n end
        end
        if not known and slot then
          sm.auras[slot] = {enemy = e, x = (box.x0 + box.x1) * .5, y = (box.y0 + box.y1) * .5 - 20, born = s.pulse,
                            pending = true}
        end
      end
    end
  end
end
local function begin_summon(p, s)
  local x, y = p.x, p.y
  s.summon = {x = x, y = y, done = 0, last = nil, strikes = {}, auras = {}, seen = {}}
  if p.is_local and x and y then hod.anchor(p, x, y, SUMMON) end
end
local function update_summon(p, s, dt)
  local sm = s.summon
  if not sm then return end
  if not summoning(p, s) then   -- (over: a summon cut short lets him go at once)
    if p.is_local and s.pulse < SUMMON - 1 / HZ then hod.anchor(p, nil) end
    s.summon = nil
    return
  end
  if not (sm.x and sm.y) then return end
  local a, pulse = s.attribute, s.pulse
  local due = pulse < 1 and 0 or min(4, floor(pulse))
  while sm.done < due do
    if sm.done == 0 then
      DSS.sound(p, URANUS_SOUND[a + 1])
      local mx = p.hp_max
      if a == 8 and type(mx) == "number" and mx > 0 then
        local amount = floor(mx * .16)
        heal(p, s, amount)
        local allies = math.ceil(amount * pair_healing(s))
        if allies > 0 then
          hod.strike{owner = p, x = sm.x, y = sm.y - 40, hw = 160, hh = 90, power = -min(1e6, allies), team = "ally"}
        end
      end
    end
    sm.done = sm.done + 1
  end
  if a == 8 or not SUMMON_ART then return end
  if a == 9 then
    local keep = {}
    for _, st in ipairs(sm.strikes) do
      if hod.strike_touched(st.h) then black_dog_touched(p, s, sm, st) end
      st.age = st.age + dt
      if st.age < st.life + 2 / HZ then keep[#keep + 1] = st end
    end
    sm.strikes = keep
    for n = 1, AURAS do   -- a new aura strikes its enemy once (its pose's bounds, for the rest of the aura)
      local c = sm.auras[n]
      local pose = c and aura_pose(pulse - c.born) or 7
      if c and pose < 7 and c.pending then
        c.pending = false
        local b = SUMMON_ART.aura_bounds[pose + 1]
        local left = 0
        for k = 1, 7 do left = left + SUMMON_ART.aura[k][2] end
        local life = min(.5, max(.02, left / HZ - (pulse - c.born)))
        local x, y = c.x + (b[1] + b[3]) * .5, c.y + (b[2] + b[4] - 2) * .5
        local hw, hh = max(1, (b[3] - b[1]) * .5), max(1, (b[4] - b[2]) * .5)
        local h = summon_strike(p, x, y, hw, hh, magic(p, s, .22), S.mercury_elements[10], nil, life)   -- (own repeat)
        if h then sm.strikes[#sm.strikes + 1] = {h = h, x = x, y = y, hw = hw, hh = hh, age = 0, life = life, seen = {}} end
      elseif c and pose >= 7 then sm.auras[n] = nil end
    end
  end
  local now = min(SUMMON_ART.effect_frames - 1, floor(max(0, pulse) * HZ))
  if sm.last == now then return end   -- (this visible tick only: no catch-up strikes after a stall)
  sm.last = now
  local tick = SUMMON_ART.ticks[a + 1][now + 1]
  local count = tick and tick[2] or 0
  local power, elem = magic(p, s, URANUS_POWER[a + 1]), S.mercury_elements[a + 1]
  -- the whole view too (Dana's bug notes: the summon's area was too small): this machine's camera, else 640 x 360
  -- round him; dss.json summon_view_power x the pair's power, each enemy once in 12 ticks (strike key 4)
  local vp = tonumber(S.summon_view_power) or 0
  if vp > 0 then
    local x0, y0, x1, y1
    if hod.camera then x0, y0, x1, y1 = hod.camera() end
    if not (x0 and y1) then x0, y0, x1, y1 = (p.x or sm.x) - 320, (p.y or sm.y) - 180, (p.x or sm.x) + 320, (p.y or sm.y) + 180 end
    local hw, hh = min(4096, (x1 - x0) * .5), min(4096, (y1 - y0) * .5)
    summon_strike(p, (x0 + x1) * .5, (y0 + y1) * .5, hw, hh, power * vp, elem, 4)
  end
  local live = {}
  for n = 0, count - 1 do
    local q = SUMMON_ART.particles[tick[1] + n + 1]
    if q then
      live[q[1]] = true
      local x, y, hw, hh = sm.x + (q[2] + q[4]) * .5, sm.y + (q[3] + q[5]) * .5, (q[4] - q[2]) * .5, (q[5] - q[3]) * .5
      local h = summon_strike(p, x, y, hw, hh, power, elem, q[1] % 4)
      if h and a == 9 then   -- (one particle's strikes share its enemies seen: one heal and aura per enemy, as its collider)
        local seen = sm.seen[q[1]] or {}
        sm.seen[q[1]] = seen
        sm.strikes[#sm.strikes + 1] = {h = h, x = x, y = y, hw = max(1, hw), hh = max(1, hh), age = 0, life = 2 / HZ,
                                       seen = seen, particle = true}
      end
    end
  end
  for id in pairs(sm.seen) do if not live[id] then sm.seen[id] = nil end end   -- (a particle that ended: a new collider)
end
SUMMONS.begin, SUMMONS.update, SUMMONS.summoning, SUMMONS.aura_pose = begin_summon, update_summon, summoning, aura_pose

-- ---- step 6: drawing (nathan.h E3 frame_draw: the body's frame and palette, then the layers) ---------------------
-- The body: hod.body_override maps the frame the game is about to draw (p.body.frame, the anim's) to the DSS frame
-- (the Apollo / Item Crash cast bodies, Mars' swing bodies, the Mars + Griffin charge, the Skeleton's frames) and sets
-- the palette row (his costume 8 on the costume rows; the gold pulse / white fade rows on tintable frames: row + gold
-- or white + level - 1, DSS.level). The summon's floating body is hidden and drawn here 60 px up (eased).
-- The layers (hod.draw on his body sprite, in Dana's order): the Unicorn beam behind him; the body frame's effect
-- layer; the summon core (scaled 256 / sx); the summon effect or the moving shield; Mars' weapon effect; the Neptune
-- flash; Black Dog's auras; the pool (step 4); Pluto + Golem's shadow echo (hod.body_history(p, 8)); the Card Swap
-- cards are step 7's. Art: dss_art.json "body" (base frames' tint flags and effect layers, the body rows, palettes,
-- shield / wind frames) and "summon" (step 5). An older art run without "body": no DSS drawing beyond the pool.
-- Differences from the compiled port (the engine as built), each a small one:
--   * Palettes (8bffaa9): an effect frame (the shared DSS art below the body range) is drawn with p_wpf0's palette
--     (palette_of, Dana's EffectPalette), the summon body with his costume's row, the shadow echo with row 1, the rest
--     with row 0 (Dana's layer sprite); an engine without palettes draws them all with row 0 (one warning).
--   * A body frame mapped into the effect range (Pluto + Black Dog's Skeleton) draws with p_wpf0's palette at row 0
--     (hod.body_override palette_of, Dana's transformed body); until p_wpf0 is loaded that draw shows the game's own
--     frame and palette, as Dana's. An engine without it: those frames keep his palette row (one warning).
--   * The frame map is set after his update from p.body.frame; a frame the game changes between the update and the
--     draw shows unmapped for that draw (Dana remapped inside the draw).
do   -- (step 6's locals in a scope of their own: the chunk's 200-local limit)
local BODY = ART and ART.body
local DRAW_ON = SHOTS_ON and SUMMON_ART ~= nil and BODY ~= nil
if SHOTS_ON and SUMMON_ART and not BODY then hod.log("warn", "dss: dss-art has no body tables (an older art run): no DSS drawing") end
local TINT = {}
if DRAW_ON then
  for _, f in ipairs(BODY.tintable) do TINT[f] = true end
  for _, f in ipairs(BODY.salamander) do TINT[f] = true end
end
local MARS_ROWS = {91, 94, 97, 100, 103, 106, 109, 115, 118, 121}
local STAGE = 0
if DRAW_ON then hod.on("stage_start", function() STAGE = STAGE + 1 end) end
-- the invisible weapon's resource, Dana's effect palette (p_wpf0 of the art run): the Hunter Whip's first sprite, under
-- the name the Mod Loader gave its file. The game loads it itself with the whip, and palette_of finds it by that name
-- (until it is loaded the palette_of layers are skipped and the Skeleton's frames draw with the body's own palette).
local FX_PALETTE = hod.data("assets").sprites["hunter-whip"].name
-- a draw's options for frame f: the effect palette on the shared DSS effect frames
local PAL = nil   -- (whether this engine's hod.draw takes palettes: probed once with an invisible draw)
local BPAL = nil   -- (false: this engine's hod.body_override takes no palette_of, found at its first use)
local function with_palette(f, o, row)
  o = o or {}
  if PAL then
    if f >= ALL.first and f < BODY.all_body_first then o.palette_of = FX_PALETTE end
    if row then o.palette = row end
  end
  return o
end
local function probe(sprite, frame, x, y)
  if PAL ~= nil then return end
  PAL = pcall(hod.draw, sprite, frame, x, y, {opacity = 0, palette = 0}) == true
  if not PAL then hod.log("warn", "dss: hod.draw takes no palette on this engine: the DSS layers draw with row 0") end
end
DRAW.fx = function(f, o) if DRAW_ON then return with_palette(f, o) end return o end
local function tintable(f) return TINT[f] == true or (f >= BODY.all_body_first and f < BODY.all_end) end
local function palette_shade(s, f)   -- palette_offset: the pulse's row offset on a tintable frame, else 0
  local lv = DSS.level(s)
  if lv > 0 and tintable(f) then return (s.fade > 0 and BODY.white or BODY.gold) + lv - 1 end
  return 0
end
local function summon_body(s)
  if s.pulse < .5 then return pose_frame(SUMMON_ART.enter, s.pulse, false) end
  if s.cast < .5 then return pose_frame(SUMMON_ART.exit, .5 - s.cast, false) end
  return pose_frame(SUMMON_ART.float, s.pulse - .5, true)
end
local function summon_lift(s)
  local u = max(0, min(1, min(s.pulse, s.cast) / .5))
  return 60 * u * u * (3 - 2 * u)
end
local function body_row(row) local r = BODY.rows[row + 1] return r and r[1] or 0 end
local function mars_body_frame(p, s, c, state, motion)
  local special = s.special or 0
  if special > 0 and alive(p) and active(p, s) and s.action == (s.crash and PLUTO or APOLLO) then
    if s.crash then return pose_frame(POSES.crash_body, .5 - special, false) end
    return pose_frame(POSES.apollo_body, pose_seconds(POSES.apollo_body) - special, false)
  end
  if s.action == MARS and s.attribute == 6 and s.charging then return seq_frame(body_row(112 - 94), 0, false) end
  if not (mars_swing(p, s, state, motion) and alive(p)) then return c end
  local age, pose = (s.attribute == 7 and s.art_age) or s.swing_age, mars_pose(motion)
  if s.attribute > 0 then return seq_frame(body_row(MARS_ROWS[s.attribute + 1] + pose - 94), age, false) end
  return pose_frame(POSES["mars_body" .. pose], age, false)
end
local function mars_effect_frame(s, motion)
  local age, pose, a = (s.attribute == 7 and s.art_age) or s.swing_age, mars_pose(motion), s.attribute
  if a == 6 then
    local ch = s.charging and s.charge or (s.slash_charge or s.charge)
    local lv = min(3, ch > 0 and floor(min(ch / .75, 3)) or 0)
    if s.charging then return BODY.wind_charge[lv + 1] end
    local tk = floor(max(0, age) * HZ)
    local phase = tk < 14 and 0 or tk < 20 and 1 or tk < 28 and 2 or 3
    return BODY.wind[(pose == 1 and 2 or pose == 2 and 1 or 0) + 1][lv + 1][phase + 1]
  end
  if a > 0 and a < 10 then
    local phase = a == 9 and (pose == 1 and 3 or pose == 2 and 2 or 1) or (pose == 1 and 2 or pose == 2 and 1 or 0)
    return seq_frame(fx(30 + a, phase), age, false)
  end
  return pose_frame(POSES["mars_fire" .. pose], age, false)
end
local function skeleton_frame(p, s, ordinary, state, motion)
  if not active_pair(p, s, PLUTO, 9) or s.cast > 0 then return ordinary end
  if whip_state(state, motion) then return seq_frame(fx(99, motion == 188 and 4 or 1), s.bone_age or 0, false) end
  if state and state >= 11 and state <= 16 then return seq_frame(fx(99), 0) end
  return seq_frame(fx(99), (s.prev_held or 0) & 3 ~= 0 and s.pulse or 0)
end
local function summon_effect(s)
  local n = SUMMON_ART.effect_frames
  if s.pulse < 0 or s.attribute >= 10 or s.pulse >= n / HZ then return 0 end
  return SUMMON_ART.effects[s.attribute + 1] + min(n - 1, floor(s.pulse * HZ))
end
local function same(a, b)   -- (two body overrides alike: no new call)
  if a == nil or b == nil then return a == b end
  if a.hide ~= b.hide or a.palette ~= b.palette or a.from ~= b.from or a.to ~= b.to or a.palette_of ~= b.palette_of then
    return false
  end
  return true
end
-- the body's frame and palette (the record the draw path reads), the summon's body, the layers before the pool
local function draw_frame(p, v, s, state, motion)
  if not DRAW_ON then SHOTS.draw(p, s) return end
  local x, y = p.x, DRAW.origin_y(p)   -- (his frames' origin, where the game draws the body: not p.y, the box's centre)
  local sprite = hod.body_sprite(p)
  local body = p.body
  local c = body and body.frame
  -- (if the game keeps the frame it drew, a mapped draw reads back as the map's target: the anim's frame is the source)
  local last = v.body
  if c and last and last.to == c and last.from then c = last.from end
  local sm = s.summon
  local summon = SUMMONS.summoning(p, s) and sm and sm.x ~= nil
  local frame = c
  if summon then frame = summon_body(s)
  elseif c then frame = skeleton_frame(p, s, mars_body_frame(p, s, c, state, motion), state, motion) end
  local want
  if summon then want = {hide = true}
  else
    local native = v.palette or 0   -- (the draw_body notification's row: his costume)
    local row = native == 7 and BODY.costume or native
    local shade = frame and palette_shade(s, frame) or 0
    if row ~= native or shade > 0 then want = {palette = min(255, row + shade)} end
    if c and frame and frame ~= c then
      want = want or {}
      want.from, want.to = c, frame
      if BPAL ~= false and frame >= ALL.first and frame < BODY.all_body_first then   -- (Dana's transformed body: row 0)
        want.palette_of, want.palette = FX_PALETTE, nil
      end
    end
  end
  if not same(want, v.body) or v.body_stage ~= STAGE then   -- (the engine drops the overrides at each stage start)
    v.body, v.body_stage = want, STAGE
    local ok
    if want then
      local o = {hide = want.hide or nil, palette = want.palette, palette_of = want.palette_of,
                 frame_map = want.from and {[want.from] = want.to} or nil}
      local called, r = true, nil
      if o.palette_of then called, r = pcall(hod.body_override, p, o) else r = hod.body_override(p, o) end
      if not called then
        BPAL = false
        hod.log("warn", "dss: hod.body_override takes no palette_of on this engine: the Skeleton's body frames keep his palette row")
        o.palette_of = nil
        r = hod.body_override(p, o)
      end
      ok = r
    else ok = hod.body_override(p) end
    if not ok then v.body_stage = nil end   -- (a full table: again next update)
  end
  if not (sprite and x and y) then return end
  local flip = facing(p) < 0
  local a = s.attribute
  if summon and a == 8 and s.pulse >= .35 and s.pulse < 5.2 then   -- the Unicorn beam behind him
    local alpha = max(0, min(1, min((s.pulse - .35) / .55, (5.2 - s.pulse) / .5)))
    hod.draw(sprite, SUMMON_ART.beam, x, y, {relative = "before_body", opacity = alpha * .65, blend = "add"})
  end
  probe(sprite, frame or 0, x, y)
  if summon then   -- (his own palette row: costume 8's rows for row 7)
    local native = v.palette or 0
    hod.draw(sprite, frame, x, y - summon_lift(s),
             with_palette(frame, {relative = "before_body", flip = flip}, native == 7 and BODY.costume or native))
  end
  local ef = frame and frame < BODY.base_frames and BODY.effects[frame + 1] or 0
  if ef and ef > 0 then hod.draw(sprite, ef, x, y, with_palette(ef, {flip = flip})) end   -- the body frame's effect layer
  if summon and a < 10 then   -- the summon's core
    local core = SUMMON_ART.cores[a + 1][min(SUMMON_ART.effect_frames - 1, floor(max(0, s.pulse) * HZ)) + 1]
    if core and core[1] ~= 0 and core[4] ~= 0 and core[5] ~= 0 then
      local sx, sy = scale_of(p.scale_x) * 256 / abs(core[4]), scale_of(p.scale_y) * 256 / abs(core[5])
      hod.draw(sprite, core[1], sm.x + core[2], sm.y + core[3],
               {opacity = SUMMON_ART.opacity, scale_x = max(1 / 64, min(64, sx)), scale_y = max(1 / 64, min(64, sy))})
    end
  end
  local f = summon and summon_effect(s) or (s.shield and BODY.shield[floor(max(0, s.pulse) * 20) % 3 + 1]) or 0
  if f and f > 0 then hod.draw(sprite, f, x, y, with_palette(f, {opacity = summon and SUMMON_ART.opacity or nil})) end
  if (mars_swing(p, s, state, motion) and alive(p)) or (s.action == MARS and a == 6 and s.charging) then
    local mf = mars_effect_frame(s, motion)
    if mf and mf > 0 then hod.draw(sprite, mf, x, y, with_palette(mf, {flip = flip})) end
  end
  if s.flash > 0 then   -- the Neptune flash
    local nf = pose_frame(POSES.neptune_fire, S.neptune_flash_seconds - s.flash)
    hod.draw(sprite, nf, x, y, with_palette(nf, {flip = flip}))
  end
  if summon and a == 9 then   -- Black Dog's auras on the enemies it touched
    for n = 1, AURAS do
      local au = sm.auras[n]
      local pose = au and aura_pose(s.pulse - au.born) or 7
      if pose < 7 then
        local dx, dy = au.x - sm.x, au.y - sm.y
        if dx >= -160 and dx <= 160 and dy >= -180 and dy <= 12 then
          hod.draw(sprite, SUMMON_ART.aura[pose + 1][1], au.x, au.y, {opacity = SUMMON_ART.opacity})
        end
      end
    end
  end
  SHOTS.draw(p, s)
  if active_pair(p, s, PLUTO, 3) then   -- Pluto + Golem's shadow echo, 8 updates behind
    local hx, hy, hf, hface = hod.body_history(p, 8)
    if hf and hx and hy and hf < BODY.all_end then
      hy = hy + (y - p.y)   -- (the history keeps p.y, the box's centre: to the frames' origin, as above)
      hod.draw(sprite, hf, hx, hy, with_palette(hf, {flip = hface == -1}, 1))   -- (Dana's layer sprite, row 1)
    end
  end
  SWAP.draw(p, s, sprite, x, y)
end
DRAW.frame = draw_frame
-- a Mars hit's box: the weapon art drawn now (its frame's bounds, as the pool's shots use), so the blow lands where
-- the hammer / blade is (bug notes: Golem hit in front while the hammer was behind); nil: the fixed box
DRAW.mars_hit_box = function(s, motion, x, y, dir)
  if not DRAW_ON or not ALL or not ALL.bounds then return nil end
  local f = mars_effect_frame(s, motion)
  if type(f) ~= "number" or f < ALL.first or f >= ALL["end"] then return nil end
  local b = ALL.bounds[f - ALL.first + 1]
  if not b or b[3] - b[1] < 2 or b[4] - b[2] < 2 then return nil end
  return x + (b[1] + b[3]) * .5 * dir, y + (b[2] + b[4]) * .5, max(1, (b[3] - b[1]) // 2), max(1, (b[4] - b[2]) // 2)
end
-- a Mars blow as the boxes fitted to the weapon art drawn now (dss.json mars_boxes, made by nathan_hitboxes.py from
-- the art's pixels: the bounds above are a box round his body for the plain Mars weapon). One key for the blow, so an
-- enemy under two of its boxes is hit once; the next blow of a several-hit pair takes the next key. false: no table
-- for that frame (the caller strikes its one box)
DRAW.mars_strike = function(p, s, motion, power, elements, key)
  local boxes = DRAW_ON and S.mars_boxes
  local f = boxes and mars_effect_frame(s, motion)
  local list = type(f) == "number" and boxes[tostring(f)]
  if not list or not list[1] then return false end
  local dir, i, oy = facing(p), 1, DRAW.origin_y(p)
  if not oy then return false end
  while list[i] do
    local b = list[i]
    strike(p, p.x + (b[1] + b[3] * .5) * dir, oy + b[2] + b[4] * .5, b[3] * .5, b[4] * .5, power, elements, nil, key)
    i = i + 1
  end
  return true
end
if DRAW_ON then   -- (the draw path tells which row his costume draws with; the override's palette builds on it)
  hod.on("draw_body", function(p, frame, palette)
    if type(palette) == "number" then hod.vars(p).palette = palette end
  end, BY_CHARACTER)
end
end

-- ---- step 7: Card Swap and the menus (nathan_card_swap_guest.h, nathan.h E7 / E8 / E9) ----------------------------
-- Card Swap: Y held (alive) shows both equipped cards over him (half his scale, render list 6, depth 60000); a D-pad
-- press cycles the owned cards of a class through hod.equip: left / right the Action card (slot 12), up / down the
-- Attribute card (13), in item order, wrapping (Dana's CycleCard; a card not in the list: the first or the last).
-- Menus (this machine's): each Attribute card's footer "LV. n  MP n" (the pair with the equipped Action card: the pair
-- level from both cards' copies, the pair menu MP; Pluto + Salamander: the B sub-weapon's Item Crash cost) through
-- hod.menu_footer; each Attribute card's description (the pair's text, "pair.<action>.<attribute>" of the manifest's
-- text_keys) through hod.item_text; the Martial Arts page's Tackle row "345" + the attack glyph through hod.menu_text.
-- Differences from the compiled port (the engine as built), each a small one:
--   * The Card Swap in his Y slot does nothing by itself: the character's native_off "weapon_y" frees the button.
--   * The rows follow his updates, the equip event (the equip menu, paused too) and, in the menus, the save.
do   -- (step 7's locals in a scope of their own)
-- the cards in the order Card Swap goes through them (the order of the lists in the menus)
local ACTION_ORDER = {"mercury", "venus", "jupiter", "mars", "diana", "apollo", "neptune", "saturn", "uranus", "pluto"}
local ACTION_LIST, ATTRIBUTE_LIST, ART_INDEX = {}, {}, {}
for i, key in ipairs(ACTION_ORDER) do ACTION_LIST[i] = CARD_ID[key] end
for i, key in ipairs(ATTRIBUTE_CARDS) do ATTRIBUTE_LIST[i] = CARD_ID[key] end
-- the CotM pictures (dss_art body.card_first): ten Action cards in Dana's order, then ten Attribute cards
for i, key in ipairs(ACTION_ORDER) do
  ART_INDEX[CARD_ID[key]] = 2 * (i - 1)
end
for i, key in ipairs(ATTRIBUTE_CARDS) do ART_INDEX[CARD_ID[key]] = 20 + 2 * (i - 1) + 1 end
local CARD_LIST, CARD_DEPTH = 6, 60000
local BODY_CARDS = SHOTS_ON and ART.body and math.type(ART.body.card_first) == "integer" and ART.body.card_first or nil
hod.menu_text("tackle", "345{attack}")   -- (the input row under its name on the Martial Arts page)
local function cycle(p, list, current, direction)   -- CycleCard: the owned cards of the class, in item order
  local cards = {}
  for _, id in ipairs(list) do if copies(p, id) > 0 then cards[#cards + 1] = id end end
  if #cards == 0 then return current end
  for i, id in ipairs(cards) do
    if id == current then return cards[(i - 1 + direction) % #cards + 1] end
  end
  return direction > 0 and cards[1] or cards[#cards]
end
-- the input: true while the swap shows (Y held, alive); a D-pad press cycles a card
local function swap_input(p, s, held)
  local show = held & Y ~= 0 and alive(p)
  s.swapping = show
  local dirs = show and held & DIRS or 0
  local edge = dirs & ~(s.swap_dirs or 0)
  s.swap_dirs = dirs
  if not show or edge == 0 then return show end
  local horizontal = dirs & 3 == 3 and 0 or (edge & 2 ~= 0 and 1 or 0) - (edge & 1 ~= 0 and 1 or 0)
  local vertical = dirs & 12 == 12 and 0 or (edge & 8 ~= 0 and 1 or 0) - (edge & 4 ~= 0 and 1 or 0)
  if horizontal ~= 0 then
    local now = hod.get(p, "equip.special")
    local id = cycle(p, ACTION_LIST, now, horizontal)
    if id ~= now then hod.equip(p, "special", id) end
  end
  if vertical ~= 0 then
    local now = hod.get(p, "equip.enchanted")
    local id = cycle(p, ATTRIBUTE_LIST, now, vertical)
    if id ~= now then hod.equip(p, "enchanted", id) end
  end
  return show
end
-- the menus' rows for the equipped Action card (retained: set when they change)
-- m: a loadout {action = the Action card or nil, b = the B slot's item or nil, n = {[card] = copies}}
function SWAP.rows(m)
  local a = ACTION_OF[m.action or 0]
  local row = a and MENU_ROW[a]   -- (0 Mercury .. 9 Pluto)
  local family = row == 9 and crash_family(m.b) or 7
  local n = m.n
  local ac = row and math.min(CAP, n[m.action] or 0) or 0
  local key = tostring(row) .. "/" .. ac .. "/" .. family
  for _, id in ipairs(ATTRIBUTE_LIST) do key = key .. "/" .. (n[id] or 0) end
  if key == SWAP.menu_key then return end
  SWAP.menu_key = key
  for c, id in ipairs(ATTRIBUTE_LIST) do
    if row then
      local lv = math.floor(math.max(1, math.min(CAP, (ac + math.min(CAP, n[id] or 0)) * .5)))
      local mp = S.pair_menu_mp[row * 10 + c]
      if row == 9 and c == 1 then mp = family < 7 and S.cost.crash[family + 1] or 0 end
      hod.menu_footer(id, lv, mp ~= 0 and mp or nil)
      hod.item_text(id, hod.text("pair." .. ACTION_ORDER[row + 1] .. "." .. ATTRIBUTE_CARDS[c]))
    else
      hod.menu_footer(id, nil, nil)
      hod.item_text(id, nil)
    end
  end
end
-- his loadout and card counts as this machine's save holds them: for the menus, where no screen hands over a player
function SWAP.from_save()
  local m = {action = hod.saved_equip(NAME, "special"), b = hod.saved_equip(NAME, "skill"), n = {}}
  for _, id in ipairs(ATTRIBUTE_LIST) do m.n[id] = hod.owned(nil, id) or 0 end
  for _, id in ipairs(ACTION_LIST) do m.n[id] = hod.owned(nil, id) or 0 end
  SWAP.rows(m)
end
-- his player's rows. changed: the equip event's {slot, item}, which the slot may not hold yet
local function menus(p, v, changed)
  local function worn(slot)
    if changed and changed.slot == slot then return changed.item end
    return hod.get(p, "equip." .. slot)
  end
  local m = {action = worn("special"), b = worn("skill"), n = {}}
  for _, id in ipairs(ATTRIBUTE_LIST) do m.n[id] = copies(p, id) end
  for _, id in ipairs(ACTION_LIST) do m.n[id] = copies(p, id) end
  SWAP.rows(m)   -- (the rows are this machine's, whoever set them last)
end
-- both equipped cards over him while the swap shows
local function draw_cards(p, s, sprite, x, y)
  if not s.swapping or not alive(p) or not BODY_CARDS then return end
  local o = {scale_x = scale_of(p.scale_x) * .5, scale_y = scale_of(p.scale_y) * .5, list = CARD_LIST, depth = CARD_DEPTH}
  for _, slot in ipairs({"special", "enchanted"}) do
    local n = ART_INDEX[hod.get(p, "equip." .. slot) or 0]
    if n then hod.draw(sprite, BODY_CARDS + n, x, y, o) end
  end
end
SWAP.input, SWAP.menus, SWAP.draw = swap_input, menus, draw_cards
-- the equip menu changes cards while no update runs (paused): its equip event refreshes the rows at once, from the
-- item the event names (the game may not have written the slot yet: read back, the rows kept the old Action card's
-- texts until the next update, after the menu closed)
hod.on("equip", function(p, e)
  if p and p.is_local and (e.slot == "skill" or e.slot == "special" or e.slot == "enchanted") then
    menus(p, hod.vars(p), e)
  end
end, BY_CHARACTER)
-- the menus' own frame (the equipment screens before a stage too, where no update of his runs): his loadout as the
-- save holds it, as the compiled port's description and footer hooks read it
hod.on("menu", function(e)
  local ok, err = pcall(SWAP.from_save)
  if not ok and not SWAP.menu_error then
    SWAP.menu_error = true
    hod.log("warn", "dss: menu handler: " .. tostring(err))
  end
end)
-- (up to version 13 the last loadout was kept in the mod's store for older engines, as item numbers of that start)
hod.on("store", function()
  if hod.store.get("menu_loadout") ~= nil then hod.store.set("menu_loadout", nil) end
end)
end

-- ---- step 8: online (nathan_module.cpp Announce / the E1 replay, by the engine's hod.net) --------------------------
-- The owner sends, best effort (hod.net: 16-bit values, 4 a second per player):
--   "dss"  on a change and every 2 s (Dana's resend): bit 0 on, bits 1-4 the action, 5-8 the attribute, 9-13 the pair
--          level x 2; a copy's pair, level and on / off come from it (its own cards and time are its owner's);
--   "cast" a direct cast (Apollo, Item Crash): action | attribute << 4; the copy casts the same (no MP, no strikes);
--   "bone" the big bone (1 in 16 Skeleton swings, the owner's roll).
-- A copy turns on on the announced edge (Uranus: only then, so a late copy doesn't start a summon midway), off on its
-- falling edge or a resend that says off; swings are not sent: the copy sees the native whip motion and derives the
-- swing (paid, its shots and melee drawn, Pluto's bone and shadow). MP, heals, strikes and the save stay the owner's.
-- Differences from the compiled port (the engine as built), each a small one:
--   * A copy draws no Card Swap cards and no Saturn + Salamander bat shots (their buttons are the owner's alone).
--   * The big bone's message can arrive after the copy threw a small one (it then shows small).
do   -- (step 8's locals in a scope of their own)
local RESEND = 2
local function pack(s)
  local lv = math.max(2, math.min(2 * CAP, math.floor(s.level * 2 + .5)))
  local on = s.enabled and not direct(s)   -- (a direct pair's cast pose is told by "cast": AnnounceFrame's rule)
  return (on and 1 or 0) | (s.action & 15) << 1 | ((s.attribute < 10 and s.attribute or 10) & 15) << 5 | lv << 9
end
local function announce(p, v, s, dt)
  if v.net_cast_out and not alive(p) then v.net_cast_out = nil end
  if v.net_cast_out and hod.net.send(p, "cast", v.net_cast_out) then v.net_cast_out = nil end   -- (a cast refused: again)
  v.net_timer = (v.net_timer or 0) - dt
  local value = pack(s)
  if value ~= v.net_sent or v.net_timer <= 0 then
    if hod.net.send(p, "dss", value) then v.net_sent, v.net_timer = value, RESEND end
  end
end
local function cast(p, s)
  local value = s.action | s.attribute << 4
  if not hod.net.send(p, "cast", value) then hod.vars(p).net_cast_out = value end
end
local function bone(p) hod.net.send(p, "bone", 1) end
-- a copy, before its update: the announced pair, level and on / off; a pending direct cast
local function follow(p, v, s, state, motion)
  local n = v.net_dss
  if not n then return end
  s.level = n.level
  local rose = n.enabled and not v.net_was
  v.net_was = n.enabled   -- (kept across a direct pair too: the next edge is a real one)
  local c = v.net_cast
  v.net_cast = nil   -- (a cast heard while the pair isn't direct is dropped)
  if direct(s) then
    if c and c == (s.action | s.attribute << 4) and alive(p) and state and state >= 1 and state <= 16
       and not whip_state(state, motion) then
      SHOTS.direct_cast(p, s)
    end
    return
  end
  if n.enabled and not s.enabled and alive(p) and s.attribute < 10 and (rose or s.action ~= URANUS) then
    s.enabled, s.pulse, s.fade = true, 0, 0
    s.cast = s.action == URANUS and SUMMON or CAST_SECONDS
  elseif not n.enabled and s.enabled then
    disable(s)
  end
end
-- a copy's swing: paid without MP when the pair is on, then the pool's swing bookkeeping (the bone as announced)
local function copy_swing(p, v, s)
  if s.enabled and (s.action == MERCURY or s.action == DIANA or s.action == MARS) and active(p, s) then
    s.paid_swing, s.hold = true, 0
  end
  local big = v.net_bone == true
  v.net_bone = nil
  SHOTS.record_swing(p, s, big)
end
local function valid(sender, value, hi)
  return sender and not sender.is_local and math.type(value) == "integer" and value >= 0 and value <= hi
end
hod.net.on("dss", function(sender, value)
  if not valid(sender, value, 0x3FFF) then return end
  local a, b, lv = (value >> 1) & 15, (value >> 5) & 15, (value >> 9) & 31
  if a > 10 or b > 10 or lv < 2 or lv > 2 * CAP then return end
  local v = hod.vars(sender)
  if v.net_dss == nil then v.net_was = value & 1 == 1 end   -- (the first word heard is no edge: a late copy)
  v.net_dss = {enabled = value & 1 == 1, action = a, attribute = b, level = lv / 2}
end)
hod.net.on("cast", function(sender, value)
  if not valid(sender, value, 0xFF) or (value & 15) > 10 or (value >> 4) > 9 then return end
  hod.vars(sender).net_cast = value
end)
hod.net.on("bone", function(sender, value)
  if not valid(sender, value, 1) then return end
  local v = hod.vars(sender)
  local s = v.dss
  if s and s.bone == 1 then s.bone = 2
  elseif not (s and s.bone_thrown and (s.bone_age or 1) < .5) then v.net_bone = true end   -- (late for a bone just thrown)
end)
NET.announce, NET.cast, NET.bone, NET.follow, NET.swing = announce, cast, bone, follow, copy_swing
end

-- ---- what steps 4-8 build on ---------------------------------------------------------------------------------------
DSS = {
  S = S, ART = ART, state_of = state_of, active = active, active_pair = active_pair, cost = cost, element = element,
  growth = growth, pair_bonus = pair_bonus, fire = fire, direct = direct, disable = disable, equipped = equipped,
  whip_state = whip_state, alive = alive, mp_of = mp_of, card_id = CARD_ID, menu_row = MENU_ROW,
  actions = {MERCURY = MERCURY, VENUS = VENUS, URANUS = URANUS, JUPITER = JUPITER, PLUTO = PLUTO, NONE = NONE,
             DIANA = DIANA, APOLLO = APOLLO, SATURN = SATURN, MARS = MARS, NEPTUNE = NEPTUNE},
  level = function(s)   -- the palette pulse level (DssState::Level; step 6 tints with it)
    if s.action == URANUS then return 0 end
    if s.fade > 0 then return math.ceil(s.fade / FADE * (ART and ART.white_levels or 16)) end
    if not s.enabled or s.cast > 0 then return 0 end
    local ph = (s.pulse % PULSE) / PULSE
    return math.floor((ph < .5 and ph * 2 or (1 - ph) * 2) * (ART and ART.gold_levels or 64) + .5)
  end,
  sound = function(p, id, x, y)   -- (x, y: a shot's own place; left out: at Nathan)
    if not x then x, y = p.x, p.y end
    if id and x and y then hod.sound(string.format("VX_NAT_S%03d", id), x, y) end
  end,
  shots = SHOTS,
  -- pure helpers for the offline checks
  test = {new_state = new_state, frame = frame, select = select, drain = drain, timed = timed,
          wanted_map = wanted_map, swing = swing, update_modifiers = update_modifiers},
}
