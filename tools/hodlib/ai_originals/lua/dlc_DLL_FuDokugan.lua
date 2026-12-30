-- Decapiclops (DLL_FuDokugan): its own AI, written down (docs/research/ai_copies/DLL_FuDokugan.md). Think 0x89191B68,
-- state +17600: 0 setup 0x89191D20, 1/2 wait 0x89192C68, 3 appear 0x891921A8, 4 fly 0x89192378, 5 sweep 0x89192668,
-- 6 death 0x891928E8 (its own), 7 move to a point 0x89192B88; heads and absorb 0x89193C10 every frame.
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("DLL_FuDokugan")
enemy.first = "setup"
-- its own values (me.<name>) and what they start as
enemy.values = {
  heads = 0, spd = 0, pause = 0, gap = 0, fast = 0, myroom = 0, edge = false, side = 0, ph = 0, look = 0,
  armed = false,
}

local function sign(x) return x > 0 and 1 or x < 0 and -1 or 0 end  -- 1, -1 or 0
local function angle(y, x) return (x ~= 0 or y ~= 0) and math.deg(math.atan(y, x)) or 0 end

enemy.states.setup = {                  -- state 0: no physics: its position is a base point plus its bob
  on_enter = function(me)
    me:gravity(false)
    me:walls(false)
    me.heads = 0                        -- its partners' heads absorbed (the game tells it: no sensor, set by hand)
    me.spd = 1                          -- 60 px/s; 80 on Hard
    me.pause = 1.5                      -- its start pause; 1.0 s on Hard
    me.gap = 0.4                        -- the sweep's shots; 0.3 s on Hard
    me.fast = 1.5                       -- the sweep's speed, 90 px/s; 130 on Hard
    if me:hard_mode() then
      me.spd = 80 / 60
      me.pause = 1
      me.gap = 0.3
      me.fast = 130 / 60
    end
    me.myroom = me:room()
    me.edge = false
    me.side = sign(me:dx("player"))     -- its facing as the engine has it (1 right, -1 left): its eye shot's aim uses it
    if not me:facing_player() then
      me.side = 0 - me.side
    end
    if me.side == 0 then
      me.side = 1
      me:face("right")
    end
  end,
  each_frame = function(me)             -- states 1/2: still until a player is in its room
    me:velocity(0, 0)
    if me:has_player() and me:room("player") == me:room() then
      return "start_fly"
    end
  end,
}

enemy.states.start_fly = function(me)
  me:velocity(0, 0)
  if me:time_in_state() >= me.pause then
    me.ph = 0
    me:play("look")                     -- its looking animation (looping), as its fly state's entry sets it
    me.look = 0
    me.armed = false
    return "fly"
  end
end

enemy.states.fly = function(me)         -- state 4: across its room, bobbing 36 px on a 1.5 s sine; turns at the room's edges
  me.ph = me.ph + me:frame_time()
  me:velocity(me.side * me.spd * 60, 36 * 6.2832 / 1.5 * math.cos(math.rad(me.ph * 240)))
  if me:room() ~= me.myroom or me:wall_ahead() then
    if not me.edge then
      me.edge = true
      me.side = 0 - me.side
      me:turn()
    end
  else
    me.edge = false
  end
  if me:animation_done() then           -- (its looking animation loops)
    me:play("look")
  end
  if me:animation_frame() == 4 then     -- frame 4: it picks its target (0x89192F60 -> 0x89193558)
    me.armed = true
  end
  if me:animation_frame() == 5 then     -- its look frame: after 0.7 s on it, the eye shot (0x89192448 -> 0x89193788)
    me.look = me.look + me:frame_time()
    if me.look >= 0.7 and me.armed then
      me.armed = false
      -- its eye shot (type 0, id 86, mode 1: flies at 170 px/s the way it is sent) from its eye (10 px ahead,
      -- 16 px down), aimed at its target player (the original picks a random player)
      me:shoot("dokugan eye", {speed = 60, angle = angle(16 - me:dy("player"), me:dx("player") * me.side - 10), x = 10, y = 16})
    end
  else
    me.look = 0
  end
  if me.heads >= 2 and me:time_in_state() >= 15 then
    return "sweep"
  end
end

enemy.states.sweep = function(me)       -- state 5: a 1.5 s warning flying on, 0.5 s still, 1 s rise
  me.ph = me.ph + me:frame_time()
  me:velocity(me.side * me.spd * 60, 36 * 6.2832 / 1.5 * math.cos(math.rad(me.ph * 240)))
  if me:time_in_state() >= 1.5 then
    return "sweep_rise"
  end
end

enemy.states.sweep_rise = function(me)
  me:velocity(0, 0)
  if me:time_in_state() >= 1.5 then
    return "sweep_go"
  end
end

enemy.states.sweep_go = function(me)    -- 8 s across at 90 px/s, a shot straight down every 0.4 s
  me:velocity(me.side * me.fast * 60, 0)
  if me:room() ~= me.myroom or me:wall_ahead() then
    if not me.edge then
      me.edge = true
      me.side = 0 - me.side
      me:turn()
    end
  else
    me.edge = false
  end
  if me:every(me.gap) then
    me:shoot("dokugan bomb", {speed = 40, angle = -90, x = 10, y = 16})  -- (mode 4: starts 40 px/s down, then falls)
    local t = false
  end
  if me:time_in_state() >= 8 then
    me.ph = 0
    me:play("look")
    me.look = 0
    me.armed = false
    return "fly"
  end
end
