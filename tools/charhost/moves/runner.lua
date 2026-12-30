-- HoD Tools move library: the runner (tools/charhost/moves/runner.lua; plan CHARACTER_PARTS_LATER_STEPS.md §3).
-- The character builder (charbuild.py through movelib.py) writes one script from this file: the chosen moves'
-- move.lua bodies go where the MOVES line is, the character's local name in CHAR (written out, so that a check can read
-- whom the handlers are for: hodlib/apiboth.py), and the data file "moves" holds the settings:
--   {"idle": n, "fall": n,
--    "moves": [{"id", "params": {...}, "trigger": name, "motions": {move's name: motion name in the motions data}}]}
-- The runner declares each move's script states in order (so every machine maps them to the same slots), runs one
-- input dispatcher for all triggers (one move per read, the trigger's buttons consumed so the native code never sees
-- that press), and chains the moves' hurt answers and spawn / after_update hooks. Host characters only.
local CFG = hod.data("moves")
assert(CFG ~= nil and CFG.moves ~= nil, "moves: the data file \"moves\" is missing")
local CHAR = "@@CHARACTER@@"
local BY = {filter = {character = CHAR}}
local IDLE, FALL = CFG.idle or 1, CFG.fall or 15

-- Pad bits of the input words (FIELD_CATALOGUE.md; 0x200 the backdash press, spec "Equipment moves 2")
local B = {left = 0x1, right = 0x2, up = 0x4, down = 0x8, jump = 0x10, x = 0x20, y = 0x40, b = 0x80, rb = 0x100,
           backdash = 0x200}

-- stand, walk, turn, backdash, crouch (1-9), landing (17, 18), held Up (33: the door / up pose on every host)
local function ground_state(s) return s ~= nil and ((s >= 1 and s <= 9) or s == 17 or s == 18 or s == 33) end
local function air_state(s) return s ~= nil and s >= 11 and s <= 16 end       -- jump, double jump, rise, fall
local function hurt_state(s) return s ~= nil and s >= 26 and s <= 30 end      -- the hurt reactions (TryHurt)
local QUEUE_LIFE = 2.0   -- (s: a move queued in a hurt state is dropped when the knockback outlasts this)
local function frame_dt(dt) return (type(dt) == "number" and dt > 0 and dt <= 0.1) and dt or 1 / 60 end

-- The helpers a move gets (M). A move file is `return function(M) ... return {...} end`.
local function helpers(entry)
  local M = {params = entry.params or {}, B = B, IDLE = IDLE, FALL = FALL, ground_state = ground_state,
             air_state = air_state, dt = frame_dt}
  function M.motion(name) return (entry.motions or {})[name] end
  function M.facing(p) return p.facing == -1 and -1 or 1 end
  function M.vx(p, v) hod.set(p, "velocity.x", math.max(-3000, math.min(3000, v))) end
  function M.vy(p, v) hod.set(p, "velocity.y", math.max(-3000, math.min(3000, v))) end
  function M.get_vx(p) local v = hod.get(p, "velocity.x") return type(v) == "number" and v or 0 end
  function M.get_vy(p) local v = hod.get(p, "velocity.y") return type(v) == "number" and v or 0 end
  function M.walk(p)   -- the native walk speed in px/s (body+316, 90 at init)
    local w = hod.get(p, "walk_base")
    return (type(w) == "number" and w > 0) and w or 90
  end
  function M.power(p, scale)   -- the weapon's attack value x scale, floored, at least 1; nil without a weapon value
    local atk = p.atk
    if type(atk) ~= "number" or scale <= 0 then return nil end
    return math.max(1, math.floor(atk * scale))
  end
  function M.feet_y(p)   -- the bottom of the body box (p.y is the box's middle)
    local f = p.feet_y
    return type(f) == "number" and f or p.y
  end
  -- one attack box ahead of the player for this frame. o: ahead (px), up (px above the box's middle, or above the
  -- feet with feet = true), hw, hh, power (nil: no hit), repeat, key (0-127: strikes with one key share a target's repeat window)
  function M.hit(p, dir, o)
    if not o.power then return end
    local y0 = o.feet and M.feet_y(p) or p.y
    hod.strike{owner = p, x = p.x + dir * o.ahead, y = y0 - o.up, hw = o.hw, hh = o.hh, power = o.power, key = o.key or 0,
               ["repeat"] = o["repeat"] or 0.5, life = 2 / 60}
  end
  function M.landed(p, vy)   -- on the floor: the game's own flag, or the floor's push-out just under the feet
    if vy ~= nil and vy < 0 then return false end
    if hod.grounded(p) then return true end
    local x, y = p.feet_x or p.x, M.feet_y(p)
    if type(x) ~= "number" or type(y) ~= "number" then return false end
    local push = hod.floor_push(x, y + 1)
    return type(push) == "number" and push < 0
  end
  return M
end

-- The triggers (one per move; the builder refuses two moves with one trigger). test(p, s, held, pressed, v) -> true
-- when the press starts the move; consume: the bits taken from that read. s = the native state.
local function forward(p) return p.facing == -1 and B.left or B.right end
local TRIGGERS = {
  ["tap2-forward"] = {consume = 0, test = function(p, s, held, pressed, v, now)   -- forward twice within 0.25 s
    if not ground_state(s) then return false end
    local f = forward(p)
    if pressed & f == 0 then return false end
    local last = v.tap_t
    v.tap_t = now
    if last and v.tap_dir == f and now - last <= 0.25 then v.tap_t = nil return true end
    v.tap_dir = f
    return false
  end},
  ["down-jump"] = {consume = B.jump, dir = B.down, test = function(p, s, held, pressed)   -- Down held + Jump, on the ground
    return ground_state(s) and held & B.down ~= 0 and pressed & B.jump ~= 0
  end},
  ["up-x"] = {consume = B.x, dir = B.up, test = function(p, s, held, pressed)   -- Up held + X, on the ground
    return ground_state(s) and held & B.up ~= 0 and pressed & B.x ~= 0
  end},
  ["down-x-air"] = {consume = B.x, dir = B.down, test = function(p, s, held, pressed)   -- Down held + X, in the air
    return air_state(s) and held & B.down ~= 0 and pressed & B.x ~= 0
  end},
  ["rb"] = {consume = B.rb, test = function(p, s, held, pressed)   -- RB, on the ground
    return ground_state(s) and pressed & B.rb ~= 0
  end},
  ["x-after-hurt"] = {consume = B.x, test = function(p, s, held, pressed, v, now)   -- X soon after a hit
    return (ground_state(s) or air_state(s) or hurt_state(s) or s == 19 or s == 20) and pressed & B.x ~= 0 and
           v.hurt_t ~= nil and
           now - v.hurt_t <= (v.counter_window or 1.0)
  end},
  ["backdash"] = {consume = 0, test = function() return false end},   -- the native backdash (modifier moves)
}

local LIB = {}
-- (the builder puts each chosen move here as LIB["<id>"] = function(M) ... end)
--@@MOVES@@

-- Build the moves in the data file's order and declare their states (slots in declaration order)
local MOVES = {}
for i, entry in ipairs(CFG.moves) do
  local make = LIB[entry.id]
  assert(make, "moves: move '" .. tostring(entry.id) .. "' is not in this script")
  local mv = make(helpers(entry))
  mv.id, mv.trigger = entry.id, entry.trigger and TRIGGERS[entry.trigger]
  assert(entry.trigger == nil or mv.trigger, "moves: unknown trigger '" .. tostring(entry.trigger) .. "'")
  for _, st in ipairs(mv.states or {}) do
    hod.state{id = st.id, motion = st.motion, air = st.air or nil, enter = st.enter, update = st.update,
              exit = st.exit, display = st.display, mirror = st.mirror}
  end
  MOVES[i] = mv
end

hod.on("character_spawn", function(p)
  local v = hod.vars(p)
  v.t, v.tap_t, v.hurt_t, v.back, v.queued = 0, nil, nil, nil, nil   -- (v.t: this player's seconds of play, the triggers' clock)
  for _, mv in ipairs(MOVES) do if mv.spawn then mv.spawn(p, v) end end
end, BY)

hod.on("input", function(p, held, pressed, released)
  local s = hod.get(p, "state")
  local v = hod.vars(p)
  local now = v.t or 0
  -- (the last two reads: a combo's button may come a read before its direction, the game's D-pad is a frame behind)
  local back = v.back
  v.back = {{s = s, pressed = pressed, t = now}, back and back[1] or nil}
  -- (a move's own input hook first: it may change the words, e.g. a re-press. A hook's answer ends the read, unless
  -- it says go_on: then its words are the read's from there on and the next hooks and the triggers still run)
  local narrowed = false
  for _, mv in ipairs(MOVES) do
    if mv.input then
      local r = mv.input(p, s, held, pressed, v)
      if r then
        if not r.go_on then return r end
        held, pressed, narrowed = r.buttons or held, r.pressed or pressed, true
      end
    end
  end
  for _, mv in ipairs(MOVES) do
    local t = mv.trigger
    local ok = t and t.test(p, s, held, pressed, v, now)
    if not ok and t and t.dir and pressed & t.dir ~= 0 and back and s ~= nil and s < 26 then   -- (the direction now, the button just before)
      for i = 1, 2 do
        local r = back[i]
        if r and now - r.t >= 0 and now - r.t <= 0.051 and r.pressed & t.consume ~= 0 and t.test(p, r.s, held, r.pressed, v, now) then
          ok = true
          break
        end
      end
    end
    if ok then
      v.back = nil
      local target = mv.start and mv.start(p, v) or (mv.states and mv.states[1] and mv.states[1].id)
      if target and hod.set_state(p, target) then
        if t.consume ~= 0 then
          return {buttons = held & ~t.consume, pressed = pressed & ~t.consume}
        end
        break
      end
      -- (in a hurt state the engine refuses hod.set_state: the game's state update would send the player straight
      -- back into the knockback. A move that may start there, the counter, waits for the knockback to end:
      -- after_update starts it on the first frame out of the hurt states, its press consumed now)
      if target and hurt_state(s) then
        v.queued = {target = target, t = now}
        if t.consume ~= 0 then
          return {buttons = held & ~t.consume, pressed = pressed & ~t.consume}
        end
        break
      end
    end
  end
  if narrowed then return {buttons = held, pressed = pressed} end
end, BY)

hod.on("after_update", function(p, dt)
  local v = hod.vars(p)
  v.t = (v.t or 0) + frame_dt(dt)
  local q = v.queued
  if q then   -- (a move pressed during the knockback: start it once the game has left the hurt states)
    local s = hod.get(p, "state")
    if v.t - q.t > QUEUE_LIFE then
      v.queued = nil
    elseif not hurt_state(s) then
      v.queued = nil
      if ground_state(s) or air_state(s) or s == 19 or s == 20 then hod.set_state(p, q.target) end
    end
  end
  for _, mv in ipairs(MOVES) do if mv.after_update then mv.after_update(p, v, dt) end end
end, BY)

hod.on("hurt", function(target, source, amount, elements, status, by)
  local v = hod.vars(target)
  local answer
  for _, mv in ipairs(MOVES) do
    if mv.hurt and not answer then answer = mv.hurt(target, v, amount) end
  end
  if not answer then v.hurt_t = v.t or 0 end   -- (a hit that lands opens the counter window)
  return answer
end, BY)
