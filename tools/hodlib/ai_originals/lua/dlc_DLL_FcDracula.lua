-- R. The Count (DLL_FcDracula): think 0x8BF12800 -> state machine 0x8BF129A8 (state +17604, jump table 0x8BF01DB8)
-- decisions 0x8BF148E8 (0.5 s pause), first form 0x8BF149B8, true form 0x8BF14C58; form +17624 (0/1/2)
-- Shown / hittable as his faders (0x8BF113E8): hide / show, and harmless on while he is not hittable (his one box both
-- hurts on touch and takes hits: ENEMY_AI.md "The body box"); the engine points his box at his head (part 2) in the
-- first form and at part 0 in the true form, and shows only his form's parts
-- His own states (`own state N`, 2026-12-08: his own code runs the state and the AI waits until it ends; section 8 of
-- AI_ENGINE_SHARED_RULES.md, docs/research/ai_copies/DLL_FcDracula_OWN_STATE.md): rise, hellfire, teleport, backdash,
-- transform, hops, leap, flame waves, charge and far spell. The engine refuses one it can't run now (his room
-- measure missing, a state of the other form; for the hops, leap and charge, which jump with the game's gravity
-- the engine turns on for them: not standing on his room's floor): then no time passed (t0) and the script copy
-- below it runs instead
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("DLL_FcDracula")
enemy.first = "measure"
-- its own values (me.<name>) and what they start as
enemy.values = {
  dash_p = 0, tp = 0, lx = 0, rx = 0, cols = 0, blink = false, pr = 0, c = 0, tx = 0, sx = 0, fdir = 0, last = 0,
  k = 0, i = 0,
}

local function div(a, b) return b ~= 0 and a / b or 0 end          -- (by 0: 0)
local function sign(x) return x > 0 and 1 or x < 0 and -1 or 0 end  -- 1, -1 or 0

enemy.states.measure = function(me)
  -- state 0: unseen until a player enters his room
  me:hide()
  me:harmless(true)
  me:walls(true)
  me:gravity(true)
  me:stop()
  me.dash_p = 4000                      -- his dash chance (of 10000); 8000 on Hard
  me.tp = 1.5                           -- his teleport glide; 1 s on Hard
  if me:hard_mode() then
    me.dash_p = 8000
    me.tp = 1
  end
  if me:has_player() and me:room("player") == me:room() then
    -- his own room measure (state 0: the columns his teleport, dash and transform need). The engine's run of it
    -- at his start gives up after 1 s, too short for a wide room (it probes 16 px a frame), so it runs here too
    me:own_state(0)
    -- his room's edges (his own state 0 measures them in 16 px columns), from his start point
    me.lx = me:room_left() - me:dx("home")
    me.rx = me:room_right() - me:dx("home")
    me.cols = math.max(1, math.floor((me.rx - me.lx) / 16))
    if me:room_right() - me:room_left() <= 0 then
      me.lx = 0 - 16
      me.rx = 16
      me.cols = 1
    end
    return "rise"
  end
end

enemy.states.rise = {
  on_enter = function(me)
    -- his state 1: his head rises 44 px over 3 s while his cape blinks in; ends in his first form (form 1)
    me:stop()
    local t0 = me:time_in_state()
    me:own_state(1)
    if me:time_in_state() - t0 >= 0.05 then
      me:wait(0.5)                      -- (the decision pause)
      return "hellfire"
    end
  end,
  each_frame = function(me)
    -- 0x8BF12EA0: his head rises 44 px at 14.67 px/s (3 s) while his cape blinks in for 1.5 s; shown, not hittable.
    -- The copy: the body blinks in for 1.5 s (his head is drawn risen), then stays 1.5 s
    me:stop()
    if me:time_in_state() >= 1.5 then
      me:show()
      me:wait(1.5)
      me:wait(0.5)                      -- (the decision pause)
      return "hellfire"
    end
    if me.blink then
      me:hide()
      me.blink = false
    else
      me:show()
      me.blink = true
    end
  end,
}

enemy.states.hellfire = {
  on_enter = function(me)
    -- 0x8BF13348: shown and hittable, cape anim 3; at its frame 4, 0.3 s, a fan of 5 fireballs 50..15 degrees down,
    -- 700..500 px/s; 1.5 s; then his head turns unhittable and 0.5 s later the cast ends
    if me:hp_percent() <= 60 then
      return "transform"
    end
    me:stop()
    me:show()
    me:harmless(false)
    -- his state 4 (17 fireballs on Hard, else 1; his 60% check cuts it short)
    local t0 = me:time_in_state()
    me:own_state(4)
    if me:time_in_state() - t0 >= 0.05 then
      me:harmless(true)
      me:wait(0.5)                      -- (the decision pause)
      return "teleport"
    end
    me:play("cast")
  end,
  each_frame = function(me)
    if me:hp_percent() <= 60 then
      return "transform"                -- (a transform cuts the cast short)
    end
    -- (from its second frame: the first can still show the frame of the animation before)
    if me:animation_frame() == 4 and me:time_in_state() > 0.05 or me:time_in_state() > 3 then
      me:wait(0.3)
      -- (from 8 px behind him and 32 px up: 0x8BF13348)
      me:shoot("dracula fire", {speed = 702, angle = -50, x = -8, y = -32})
      me:shoot("dracula fire", {speed = 648, angle = -41, x = -8, y = -32})
      me:shoot("dracula fire", {speed = 600, angle = -32, x = -8, y = -32})
      me:wait(0.02)
      me:shoot("dracula fire", {speed = 552, angle = -24, x = -8, y = -32})
      me:shoot("dracula fire", {speed = 498, angle = -15, x = -8, y = -32})
      me:wait(1.5)
      me:harmless(true)
      me:wait(0.5)
      me:wait(0.5)                      -- (the decision pause)
      return "teleport"
    end
  end,
}

enemy.states.teleport = {
  on_enter = function(me)
    -- 0x8BF12F50: hides at once, glides unseen to a random column of his room in 1.5 s, blinks in for 1 s
    if me:hp_percent() <= 60 then
      return "transform"
    end
    -- his state 2 (his own column pick and landing turn), then with the player behind him and 4 columns (64 px) of
    -- room behind him: 40% a backdash (80% on Hard)
    me:harmless(true)
    me:stop()
    local t0 = me:time_in_state()
    me:own_state(2)
    if me:time_in_state() - t0 >= 0.05 then
      me:harmless(false)
      me:wait(0.5)                      -- (the decision pause)
      if not me:facing_player() and me:random_int(0, 9999) < me.dash_p
          and (me:dx("player") < 0 and 0 - me:room_left() >= 64 or me:dx("player") >= 0
          and me:room_right() >= 64) then
        return "dash"
      end
      return "hellfire"
    end
    -- (the decision 0x8BF149B8: column c = RandInt(-2, N + 2) clamped to 0..N-1, so the edge columns come more often;
    -- x(c) = left + 16 c, kept 16 px inside his room's edges (0x8BF13260, 0x8BF130D4); and where the player is now,
    -- from his start point, for his landing turn)
    me.pr = me:dx("player") - me:dx("home")
    me.c = math.max(0, math.min(me.cols - 1, me:random_int(0 - 2, me.cols + 2 - 1)))
    me.tx = math.max(me.lx + 16, math.min(me.rx - 16, me.lx + 16 * me.c))
    me:hide()
    me:harmless(true)
    me:stop()
    -- (his own glide is a speed (x(c) - x) / 1.5 s, then x = x(c); the copy steps its position by the same amount each
    -- frame and lands on x(c) exactly)
    me.sx = div(me.tx + me:dx("home"), me.tp * 60)
  end,
  each_frame = function(me)
    if me:time_in_state() >= me.tp then
      me:teleport(me.tx + me:dx("home"), 0)
      return "appear"
    end
    me:teleport(me.sx, 0)
  end,
}

enemy.states.appear = {
  on_enter = function(me)
    me:stop()
    -- 0x8BF14FA8: within 4 columns of his room's left edge he faces right, of its right edge left, else toward where
    -- the player was at the decision
    if me.c < 4 then
      me.fdir = 1
    elseif me.c >= me.cols - 4 then
      me.fdir = -1
    elseif me.pr + me:dx("home") >= 0 then
      me.fdir = 1
    else
      me.fdir = -1
    end
    if me.fdir == 1 then
      me:face("right")
    else
      me:face("left")
    end
    me:play("appear")
    me.blink = false
  end,
  each_frame = function(me)
    -- the 1 s blink-in (not hittable), then shown and hittable
    if me:time_in_state() >= 1 then
      me:show()
      me:harmless(false)
      me:wait(0.5)                      -- (the decision pause)
      -- with the player behind him and 4 columns of room behind him: 40% a backdash (80% on Hard)
      if me:dx("player") * me.fdir < 0 and (me.fdir == 1 and me.c >= 4 or me.fdir == -1 and me.c < me.cols - 4)
          and me:random_int(0, 9999) < me.dash_p then
        return "dash"
      end
      return "hellfire"
    end
    if me.blink then
      me:hide()
      me.blink = false
    else
      me:show()
      me.blink = true
    end
  end,
}

enemy.states.dash = {
  on_enter = function(me)
    -- 0x8BF131B0: a backdash, 400 px/s without turning, to his room's edge column behind him (column 0 facing right,
    -- N - 1 facing left: 16 px inside the edge, 0x8BF13260); then 1 s
    me:stop()
    local t0 = me:time_in_state()
    me:own_state(3)
    if me:time_in_state() - t0 >= 0.05 then
      me:wait(0.5)                      -- (the decision pause)
      return "hellfire"
    end
    me.tx = me.lx + 16
    if me.fdir == -1 then
      me.tx = math.min(me.rx - 16, me.lx + 16 * (me.cols - 1))
    end
  end,
  each_frame = function(me)
    -- (by position steps as the glide, 6.67 px a frame, landing on the column exactly)
    local rest = me.tx + me:dx("home")
    if math.abs(rest) <= 6.67 then
      me:teleport(rest, 0)
      return "dash_end"
    end
    if me:time_in_state() > 5 then
      return "dash_end"                 -- (a whole room of about 1900 px takes under 5 s)
    end
    me:teleport(sign(rest) * 6.67, 0)
  end,
}

enemy.states.dash_end = function(me)
  me:stop()
  me:wait(1)
  me:wait(0.5)                          -- (the decision pause)
  return "hellfire"
end

enemy.states.transform = {
  on_enter = function(me)
    -- 0x8BF135B8 at 60% HP: shown and not hittable for 1.5 s (his head flies off), then the true form (part 0) blinks
    -- in with anim 5 and is hittable; its first action is the flame waves
    me:stop()
    me:show()
    me:harmless(true)
    -- his state 5 (his head flies around his room, then his true form, form 2)
    local t0 = me:time_in_state()
    me:own_state(5)
    if me:time_in_state() - t0 >= 0.05 then
      me:harmless(false)
      me.last = 8
      me:wait(0.5)
      return "waves"
    end
    me:wait(1.5)
    me:form(2)
    me:play("stand")
    me.blink = false
  end,
  each_frame = function(me)
    if me:time_in_state() >= 1 then
      me:show()
      me:harmless(false)
      me.last = 8
      me:wait(0.5)
      return "waves"
    end
    if me.blink then
      me:hide()
      me.blink = false
    else
      me:show()
      me.blink = true
    end
  end,
}

enemy.states.decide = function(me)
  -- 0x8BF14C58 after the 0.5 s pause (the room-space test for the charge is taken as passed)
  me:stop()
  me:wait(0.5)
  if me:has_player() and me:room("player") ~= me:room() then
    -- his state 10: his far spell at the player outside his room (none in the script: the pick below instead)
    local t0 = me:time_in_state()
    me:own_state(10)
    if me:time_in_state() - t0 >= 0.05 then
      return "decide"
    end
  end
  me:face("player")
  local r = me:random_int(0, 9999)
  local nxt = 0
  if me.last == 9 then
    nxt = 7
  elseif me.last == 8 and r < 4000 then
    nxt = 9
  elseif (me.last == 6 or me.last == 7) and r < 4000 then
    nxt = 9
  elseif (me.last == 6 or me.last == 7) and r < 6400 then
    nxt = 8
  end
  if nxt == 0 then
    if me:random_int(0, 9999) < math.min(9500, 2000 + math.abs(me:dx("player")) * 15.625) then
      nxt = 7
    else
      nxt = 6
    end
    if nxt == me.last then
      nxt = 8
    end
  end
  me.last = nxt
  if nxt == 6 then
    return "hops"
  end
  if nxt == 7 then
    return "leap"
  end
  if nxt == 8 then
    return "waves"
  end
  return "charge"
end

enemy.states.hops = function(me)
  -- 0x8BF13888: pattern k = rand % 5 of table 0x8BF01D2C: F, B, FF, BB, FBF
  me.k = me:random_int(0, 4)
  -- his state 6 (the same pattern k; it needs the game's gravity, which the engine turns on for it)
  local t0 = me:time_in_state()
  me:own_state(6, me.k)
  if me:time_in_state() - t0 >= 0.05 then
    return "decide"
  end
  me.i = 0
  return "hop"
end

enemy.states.hop = {
  on_enter = function(me)
    local n = 1
    if me.k >= 2 then
      n = 2
    end
    if me.k >= 4 then
      n = 3
    end
    if me.i >= n then
      return "decide"
    end
    local back = false
    if me.k >= 1 and me.k < 2 then
      back = true
    end
    if me.k >= 3 and me.k < 4 then
      back = true
    end
    if me.k >= 4 and me.i == 1 then
      back = true
    end
    if back then
      me:walk_away("player", 49.8)
    else
      me:walk_forward(79.8)
    end
    me:jump(33)
    me:wait(0.1)
  end,
  each_frame = function(me)
    if me:wall_ahead() then
      me:turn()
    end
    if me:on_ground() then
      me:stop()
      me:wait(0.2)
      me.i = me.i + 1
      return "hop"
    end
  end,
}

enemy.states.leap = {
  on_enter = function(me)
    -- 0x8BF13B78: crouch (anim 6), leap 120 px/s forward, 300 up; land (anim 8), 0.4 s
    me:stop()
    -- his state 7
    local t0 = me:time_in_state()
    me:own_state(7)
    if me:time_in_state() - t0 >= 0.05 then
      return "decide"
    end
    me:play("crouch")
  end,
  each_frame = function(me)
    if me:animation_done() then
      me:walk_forward(120)
      me:jump(75)
      me:wait(0.1)
      return "leap_air"
    end
  end,
}

enemy.states.leap_air = function(me)
  if me:wall_ahead() then
    me:turn()
  end
  if me:on_ground() then
    me:stop()
    me:play("land")
    me:wait(0.4)
    return "decide"
  end
end

enemy.states.waves = {
  on_enter = function(me)
    -- 0x8BF13F30 + emitter 0x8BF15558 / 0x8BF125B8: cast (anim 9), 1.5 s, then 3 waves 120 degrees apart every 0.2 s for 3 s
    me:stop()
    -- his state 8 (ends once his wave emitter is done)
    local t0 = me:time_in_state()
    me:own_state(8)
    if me:time_in_state() - t0 >= 0.05 then
      return "decide"
    end
    me:play("cast_waves")
  end,
  each_frame = function(me)
    if me:animation_done() then
      me:wait(1.5)
      return "waves_fire"
    end
  end,
}

enemy.states.waves_fire = function(me)
  if me:every(0.4) then
    -- (from 8 px ahead and 44 px up, where he cast them: 0x8BF13F30)
    me:shoot("dracula wave", {speed = 498, angle = 0, x = 8, y = -44})
    me:shoot("dracula wave", {speed = 498, angle = 120, x = 8, y = -44})
    me:shoot("dracula wave", {speed = 498, angle = -120, x = 8, y = -44})
  end
  if me:time_in_state() >= 3 then
    me:wait(0.5)
    return "decide"
  end
end

enemy.states.charge = {
  on_enter = function(me)
    -- 0x8BF14100: hop back, then gravity off and a flat flight at the far wall (800 px/s: the game caps 480)
    -- his state 9
    local t0 = me:time_in_state()
    me:own_state(9)
    if me:time_in_state() - t0 >= 0.05 then
      return "decide"
    end
    me:walk_away("player", 120)
    me:jump(19)
    me:wait(0.4)
    me:face("player")
    me:stop()
    me:gravity(false)
  end,
  each_frame = function(me)
    me:walk_forward(480)
    if me:wall_ahead() or me:time_in_state() > 3 then
      me:stop()
      me:gravity(true)
      return "charge_land"
    end
  end,
}

enemy.states.charge_land = function(me)
  if me:on_ground() then
    me:wait(0.5)
    return "decide"
  end
end
