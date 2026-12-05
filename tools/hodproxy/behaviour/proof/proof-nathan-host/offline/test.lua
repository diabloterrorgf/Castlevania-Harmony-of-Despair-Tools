-- Offline smoke of proof-nathan-host and its smoke mod (CHARACTER_HOST_DESIGN.md H6), in the behaviour engine's own
-- Lua (run.cmd). A mock of the hod calls the two scripts use (v0.23 names for H5's, the built engine's for the rest:
-- hod.strike's keys and ranges as bh_strike.h checks them) records what they do; the checks below follow Dana's
-- compiled Tackle (nathan_tackle_guest.h) and FrameSounds (nathan_audio_guest.h) frame by frame.
-- arg[1] = the proof-nathan-host folder.
local DIR = (arg and arg[1] or "..") .. "/"
local passed, failed = 0, 0
local function check(ok, what)
  if ok then passed = passed + 1 print("ok    " .. what) else failed = failed + 1 print("FAIL  " .. what) end
end

-- ---- a small JSON reader (objects, arrays, strings without escapes but \", numbers, true/false/null) ------------
local function json(text)
  local i = 1
  local function ws() i = text:find("[^ \t\r\n]", i) or #text + 1 end
  local value
  local function str()
    local j, out = i + 1, {}
    while true do
      local c = text:sub(j, j)
      if c == '"' then break end
      if c == "\\" then j = j + 1 c = text:sub(j, j) end
      assert(c ~= "", "json: open string")
      out[#out + 1] = c
      j = j + 1
    end
    i = j + 1
    return table.concat(out)
  end
  function value()
    ws()
    local c = text:sub(i, i)
    if c == "{" then
      local t = {}
      i = i + 1 ws()
      if text:sub(i, i) == "}" then i = i + 1 return t end
      while true do
        ws() local k = str() ws()
        assert(text:sub(i, i) == ":", "json: ':' expected") i = i + 1
        t[k] = value() ws()
        local d = text:sub(i, i) i = i + 1
        if d == "}" then return t end
        assert(d == ",", "json: ',' expected")
      end
    elseif c == "[" then
      local t = {}
      i = i + 1 ws()
      if text:sub(i, i) == "]" then i = i + 1 return t end
      while true do
        t[#t + 1] = value() ws()
        local d = text:sub(i, i) i = i + 1
        if d == "]" then return t end
        assert(d == ",", "json: ',' expected")
      end
    elseif c == '"' then return str()
    elseif text:sub(i, i + 3) == "true" then i = i + 4 return true
    elseif text:sub(i, i + 4) == "false" then i = i + 5 return false
    elseif text:sub(i, i + 3) == "null" then i = i + 4 return nil
    else
      local s, e = text:find("^-?%d+%.?%d*[eE]?[-+]?%d*", i)
      assert(s, "json: bad value at " .. i)
      i = e + 1
      return math.tointeger(tonumber(text:sub(s, e))) or tonumber(text:sub(s, e))
    end
  end
  local v = value() ws()
  assert(i > #text, "json: trailing text")
  return v
end

-- ---- the mock engine ----------------------------------------------------------------------------------------------
local function mock(dir, character)
  local M = {states = {}, order = {}, events = {}, sounds = {}, strikes = {}, logs = {}, next_state = {},
             motions_played = {}, sets = {}, timers = {}, muted = {}}
  local lines = read_file(dir .. "behaviour.txt") or ""
  local data = {}
  for name in lines:gmatch("data (%S+)") do data[name] = json(assert(read_file(dir .. name .. ".json"), name)) end
  M.character_line = lines:match("character (%S+ %d+ %S+)")
  local vars = setmetatable({}, {__mode = nil})
  local hod = {}
  function hod.data(n) return assert(data[n], "hod.data: no data " .. n) end
  function hod.log(level, s) M.logs[#M.logs + 1] = s end   -- (hod.log(level, ...): the engine's form)
  function hod.state(o)
    assert(type(o.id) == "string" and not M.states[o.id], "hod.state: id")
    for k in pairs(o) do
      assert(({id = 1, enter = 1, update = 1, exit = 1, display = 1, motion = 1, cancel = 1})[k], "hod.state: key " .. k)
    end
    assert(#M.order < 16, "hod.state: more than the template's 16 slots")
    if o.motion then assert(data.motions and data.motions[o.motion], "hod.state: unknown motion " .. o.motion) end
    M.states[o.id] = o
    M.order[#M.order + 1] = o.id
    return true
  end
  function hod.on(ev, fn, opts) M.events[#M.events + 1] = {ev = ev, fn = fn, opts = opts} end
  function hod.vars(h) vars[h] = vars[h] or {} return vars[h] end
  function hod.get(p, f) if f == "velocity.x" then return p.vx end return p.fields[f] end
  function hod.set(p, f, v)
    assert(f == "velocity.x" or f == "velocity.y", "hod.set: field " .. f)
    assert(type(v) == "number" and v == v and v >= -3000 and v <= 3000, "hod.set: velocity out of range")
    p.vx = v
    M.sets[#M.sets + 1] = v
  end
  function hod.grounded(p) return p.grounded end
  function hod.character(p) return p.character end
  function hod.set_state(p, s)
    assert(type(s) == "number" or M.states[s], "hod.set_state: unknown state " .. tostring(s))
    M.next_state[#M.next_state + 1] = s
  end
  function hod.play_motion(p, name)
    assert(data.motions and data.motions[name] and data.motions[name].anim, "hod.play_motion: " .. tostring(name))
    M.motions_played[#M.motions_played + 1] = name
  end
  function hod.mute_native_voice(p, on) M.muted[#M.muted + 1] = on end
  function hod.sound(cue, x, y)
    assert(type(cue) == "string" and cue:match("^[A-Za-z0-9_]+$") and #cue <= 63, "hod.sound: cue")
    M.sounds[#M.sounds + 1] = cue
    return true
  end
  local KEYS = {owner = 1, x = 1, y = 1, hw = 1, hh = 1, power = 1, elements = 1, ["repeat"] = 1, key = 1, life = 1,
                regions = 1}
  function hod.strike(t)
    for k in pairs(t) do assert(KEYS[k], "hod.strike: unknown field " .. k) end
    assert(t.owner, "hod.strike: owner")
    assert(t.hw >= 1 and t.hw <= 4096 and t.hh >= 1 and t.hh <= 4096, "hod.strike: half sizes")
    assert(t.power > 0 and t.power <= 1e6, "hod.strike: power")
    assert(t.life == nil or (t.life >= 0.01 and t.life <= 0.5), "hod.strike: life")
    assert(t["repeat"] == nil or (t["repeat"] >= 0 and t["repeat"] <= 2), "hod.strike: repeat")
    assert(t.key == nil or (t.key >= 0 and t.key <= 127 and t.key == math.floor(t.key)), "hod.strike: key")
    M.strikes[#M.strikes + 1] = t
    return {}
  end
  function hod.after(s, fn) M.timers[#M.timers + 1] = {after = s, fn = fn} return {} end
  function hod.every(s, fn) M.timers[#M.timers + 1] = {every = s, fn = fn} return {} end
  M.hod = hod
  M.data = data
  return M
end

local function load_mod(dir)
  local M = mock(dir)
  local src = assert(read_file(dir .. "main.lua"), "main.lua")
  local env = setmetatable({hod = M.hod}, {__index = _G})
  local fn = assert(load(src, "=" .. dir .. "main.lua", "t", env))
  local ok, err = pcall(fn)
  return M, ok, err
end

local function player(t)
  local p = {x = 100, y = 200, facing = 1, hp = 100, hp_max = 100, alive = true, is_local = true, atk = 50,
             grounded = true, vx = 0, character = "nathan", fields = {state = 1, motion = 2, walk_base = 90, seat = 13}}
  for k, v in pairs(t or {}) do p[k] = v end
  return p
end
local function near(a, b) return type(a) == "number" and math.abs(a - b) < 1e-3 end

-- ---- Nathan: loading -------------------------------------------------------------------------------------------
local M, ok, err = load_mod(DIR)
check(ok, "nathan: main.lua loads (" .. tostring(err) .. ")")
check(M.character_line == "nathan 13 simon", "nathan: behaviour.txt's character line (the loader's form)")
check(M.order[1] == "tackle" and #M.order == 1, "nathan: one script state, 'tackle' first (slot 37, the command's state)")
local st = M.states.tackle
check(st and st.enter and st.update and st.exit and st.display and st.motion == "tackle",
      "nathan: the tackle state has enter, update, exit, display and its motion")
local cmd = M.data.commands and M.data.commands.martial_query
check(cmd and #cmd == 1 and cmd[1].command == 0 and cmd[1].art == 11 and cmd[1].type == 10,
      "nathan: the command table answers command 0 with Martial Art 11, type 10 (Dana's row)")
local mo = M.data.motions
check(mo.tackle.anim == 26 and mo.whip_spin.action == 191 and mo.whip_spin.anim == 28 and
      mo.whip_spin_crouch.action == 192 and mo.whip_spin_crouch.anim == 29,
      "nathan: motions: tackle -> body slot 26, held spins 191/192 -> 28/29 (Dana's Animations, no DSS)")
local evs = {}
for _, e in ipairs(M.events) do
  evs[e.ev] = e
  check(e.opts and e.opts.filter and e.opts.filter.character == "nathan", "nathan: " .. e.ev .. " has the character filter")
end
check(evs.character_spawn and evs.after_update, "nathan: character_spawn and after_update handlers")

-- ---- Nathan: the Tackle frame by frame -----------------------------------------------------------------------------
local T = M.data.settings.tackle
local function run_tackle(p, frames)
  M.sounds, M.strikes, M.next_state, M.motions_played, M.sets = {}, {}, {}, {}, {}
  st.enter(p, 1)
  local trace = {}
  for f = 1, frames do
    st.update(p, 1 / 60)
    trace[f] = p.vx
    if #M.next_state > 0 then return trace, f end
  end
  return trace, nil
end
local p = player()
local trace, ended = run_tackle(p, 200)
check(#M.motions_played == 0 and M.sounds[1] == "VX_NAT_S105",
      "tackle: enter plays cue 105 (its motion is the state's own, written by the engine before enter)")
local W, D, walk = T.windup_seconds, T.dash_seconds, 90
local wf = 0
for f = 1, #trace do if f / 60 < W - 1e-9 then wf = f end end
check(trace[1] == 0 and trace[wf] == 0, "tackle: no speed in the windup (" .. wf .. " frames)")
check(near(trace[wf + 1], walk * T.speed_walks), "tackle: the dash at 4 walks (" .. tostring(trace[wf + 1]) .. " px/s)")
local dash = 0
for f = 1, #trace do if near(trace[f], walk * T.speed_walks) then dash = dash + 1 end end
check(dash == 21 or dash == 22, "tackle: the dash lasts 0.35 s (" .. dash .. " frames)")
check(#M.strikes == dash, "tackle: one attack area a dash frame (" .. #M.strikes .. ")")
local s1 = M.strikes[1]
check(s1 and s1.power == math.floor(50 * T.power) and s1.x == 100 + T.hit_ahead and s1.y == 200 - T.hit_up and
      s1.hw == 18 and s1.hh == 22 and s1.key == 0 and s1["repeat"] == 1.0,
      "tackle: the area: power floor(atk x 1.75), 14 px ahead, 24 up, 18 x 22 half sizes, one key")
local brake = trace[wf + dash + 1]
check(brake and near(brake, walk * T.speed_walks - T.brake_walks * walk / 60), "tackle: brakes at 6 walks/s")
local last = trace[#trace - 1]
check(last and math.abs(last) <= T.brake_walks * walk / 60 + 1e-6, "tackle: the brake has (nearly) stopped him at the end (" .. tostring(last) .. ")")
check(ended and math.abs(ended / 60 - T.seconds) < 1.5 / 60 and M.next_state[1] == 1 and p.vx == 0,
      "tackle: ends at its 1.083 s to idle (frame " .. tostring(ended) .. ")")
st.exit(p, 1)
check(p.vx == 0 and M.hod.vars(p).tackle == nil, "tackle: exit stops him and clears its state")
local q = player({facing = -1, x = 300})
trace = run_tackle(q, 200)
check(near(trace[wf + 1], -walk * T.speed_walks) and M.strikes[1].x == 300 - T.hit_ahead, "tackle: facing left: dash and area to the left")
local r = player({grounded = false})
M.next_state = {}
st.enter(r, 1) st.update(r, 1 / 60)
check(M.next_state[1] == nil, "tackle: off a ledge is the engine's (the no-floor check before update, Q1), not the script's")
local w = player()
w.atk = nil
local nlogs = #M.logs
trace = run_tackle(w, 200)
check(#M.strikes == 0 and #M.logs == nlogs + 1, "tackle: no attack value -> no area, one log line")
trace = run_tackle(w, 200)
check(#M.logs == nlogs + 1, "tackle: ...logged once")
local sw = player({fields = {state = 1, motion = 2, seat = 13}})
trace = run_tackle(sw, 200)
check(near(trace[wf + 1], T.speed_walks * M.data.settings.walk_base_default), "tackle: no walk_base field -> the native 90")
M.sounds = {}
st.display(player(), {})
check(M.sounds[1] == "VX_NAT_S105", "tackle: display (remote copy) plays the cue")

-- ---- Nathan: base voice edges -------------------------------------------------------------------------------------
local au = player()
evs.character_spawn.fn(au)
check(M.muted[1] == true, "voice: spawn mutes Simon's native voice")
local after = evs.after_update.fn
local function step(state, motion, hp)
  au.fields.state, au.fields.motion = state, motion
  if hp then au.hp = hp end
  M.sounds = {}
  after(au, 1 / 60)
  return table.concat(M.sounds, ",")
end
step(1, 2)
check(step(11, 28) == "VX_NAT_S101", "voice: take-off 101")
check(step(12, 32) == "VX_NAT_S102", "voice: air jump 102")
check(step(15, 32) == "", "voice: falling: nothing")
check(step(1, 2) == "VX_NAT_S103", "voice: landing 103")
check(step(1, 2, 90) == "VX_NAT_S421" and step(1, 2, 80) == "VX_NAT_S422", "voice: hurt 421, then 422")
check(step(6, 42) == "VX_NAT_S105", "voice: back dash (motion 42, body slot 24) 105")
check(step(23, 187) == "VX_NAT_S418" and step(1, 2) == "" and step(23, 188) == "" and step(1, 2) == "" and
      step(23, 187) == "" and step(1, 2) == "" and step(23, 189) == "VX_NAT_S419", "voice: a grunt every 3rd swing (418, 419)")
local spins = 0
for f = 1, 60 do if step(23, 191) == "VX_NAT_S108" then spins = spins + 1 end end
check(spins >= 7 and spins <= 8, "voice: held spin 108 every 8 CotM ticks (" .. spins .. " a second)")
check(step(1, 2, 0) == "VX_NAT_S106", "voice: death 106")
check(step(1, 2, 0) == "", "voice: ...once")

-- ---- the smoke mod -----------------------------------------------------------------------------------------------
local SM, sok, serr = load_mod(DIR .. "smoke/")
check(sok, "smoke: main.lua loads (" .. tostring(serr) .. ")")
check(SM.character_line == "smoke 13 simon" and SM.order[1] == "push", "smoke: its character line and one state")
local sp = player({character = "smoke"})
SM.events[1].fn(sp)
check(#SM.logs == 1 and SM.logs[1]:find("character=smoke seat=13 walk_base=90 atk=50 grounded=true", 1, true),
      "smoke: the spawn line (" .. tostring(SM.logs[1]) .. ")")
check(#SM.timers == 1 and SM.timers[1].after == 2, "smoke: a 2 s timer")
SM.timers[1].fn()
check(#SM.timers == 2 and SM.timers[2].every == 4, "smoke: then every 4 s")
SM.timers[2].fn()
check(SM.next_state[1] == "push", "smoke: idle and grounded -> push")
local ps = SM.states.push
ps.enter(sp, 1)
local n = 0
repeat ps.update(sp, 1 / 60) n = n + 1 until #SM.next_state > 1 or n > 100
check(SM.next_state[2] == 1 and n == 30 and sp.vx == 0, "smoke: 0.5 s at 120 px/s, then idle (" .. n .. " frames)")
check(#SM.strikes == 1, "smoke: one strike")
ps.exit(sp, 1)
local joined = table.concat(SM.logs, "|")
check(joined:find("enter from=1", 1, true) and joined:find("update n=1 vx=120", 1, true) and
      joined:find("strike ok", 1, true) and joined:find("exit to=1", 1, true), "smoke: enter, update, strike and exit lines")

print(string.format("%d passed, %d failed", passed, failed))
if failed > 0 then error("failed") end
