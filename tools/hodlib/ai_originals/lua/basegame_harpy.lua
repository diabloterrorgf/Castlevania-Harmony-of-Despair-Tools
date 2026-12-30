-- Harpy (harpy): its own AI, written down (docs/research/ai_copies/harpy.md). Its think sub_822D3590, state +0xF3A4
-- (0 start, 1 idle, 2 hover, 3 kick, 4 throw, 5 feathers, 6 dying), sub-state +0xF3A8. No collision of its own: it
-- flies through everything. Its flight: it sinks (90 px/s each second, at most 100 px/s) and flaps once a wing beat:
-- 70 px/s to the side it heads, and 60 px/s up when it is below its band. Its feathers are its own (attack own 1: its
-- own approach, wait and volley) and so is its throw (attack own 2). Its death is always its own (it falls, fades and sheds
-- feathers).
-- carrying: its own value (+0xF3D8, set by its activation, not a level-editor setting): 1 while it carries something
-- to throw; it then flies with animations 2 / 3 and throws instead of kicking.
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("harpy")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {dir = 0, v_x = 0, v_y = 0, rx = 0, ct = 0, ry = 0, side = 0, snd = false}

local function div(a, b) return b ~= 0 and a / b or 0 end          -- (by 0: 0)
local function sign(x) return x > 0 and 1 or x < 0 and -1 or 0 end  -- 1, -1 or 0

enemy.states.start = function(me)
  me.dir = 1
  if me:chance(50) then
    me.dir = -1
  end
  me.v_x = 0
  me.v_y = 0
  me.rx = 80 + me:random(-20, 20)       -- its turn-back distance from its spawn point
  me.ct = 0                             -- its flying animation's clock (s)
  me.ry = me:random(-20, 20)            -- its height band round its spawn height
  me:play("fly")
  return "idle"
end

enemy.states.idle = function(me)        -- state 1 (0x822D4DA0): flutters round its spawn point
  -- past its stretch (or out of its room): heads back
  if me:dx("home") < 0 - me.rx or me:room() ~= me:room("home") then
    me.dir = -1
    if me:dx("home") > 0 then
      me.dir = 1
    end
  elseif me:dx("home") > me.rx then
    me.dir = 1
  end
  -- wing beat on ticks 19-21 of its flying animation's clock (inner +0x14 in 1/60 s ticks, 0x822D48B0..0x822D48CC;
  -- not its key frame number, which is only 0-4 here): once a cycle (44 ticks)
  local f = math.floor(me.ct * 60)
  me.ct = me.ct + me:frame_time()
  if me:animation_done() or me.ct * 60 >= 44 then
    me.ct = 0
  end
  if f >= 19 and f <= 21 then
    me.v_x = 70 * me.dir
    if me:dy("home") < me.ry then       -- below its band: up
      me.v_y = -60
    end
    me.rx = 80 + me:random(-20, 20)
    me.ry = me:random(-20, 20)
  end
  if me.v_y < 100 then
    me.v_y = me.v_y + 90 * me:frame_time()
  end
  me:velocity(me.v_x, me.v_y)
  if me.v_x < 0 then
    me:face("left")
  elseif me.v_x > 0 then
    me:face("right")
  end
  -- 0x822D5474: a player inside a box 150 px across and 100 px up or down, in its room
  if me:has_player() and math.abs(me:dx("player")) < 150 and math.abs(me:dy("player")) < 100
      and me:room("player") == me:room() then
    return "hover"
  end
end

enemy.states.hover = function(me)       -- state 2: the same flight round the player: within 100 px of them, 30-40 px above
  if not me:has_player() then
    return "idle"
  end
  if me:dx("player") > 100 then
    me.dir = 1
  elseif me:dx("player") < -100 then
    me.dir = -1
  end
  -- wing beat on ticks 19-21 of its flying animation's clock (inner +0x14 in 1/60 s ticks, 0x822D48B0..0x822D48CC;
  -- not its key frame number, which is only 0-4 here): once a cycle (44 ticks)
  local f = math.floor(me.ct * 60)
  me.ct = me.ct + me:frame_time()
  if me:animation_done() or me.ct * 60 >= 44 then
    me.ct = 0
  end
  if f >= 19 and f <= 21 then
    me.v_x = 70 * me.dir
    if me:dy("player") < me:random(30, 40) then
      me.v_y = -60
    end
  end
  if me:animation_done() then           -- the end of a wing beat
    -- 1 chance in 5, with a player in the box: one of three at random; a pick it can't use waits a beat
    if math.abs(me:dx("player")) < 150 and math.abs(me:dy("player")) < 100 and me:room("player") == me:room()
        and me:random_int(0, 4) == 0 then
      local pick = me:random_int(0, 2)
      if pick == 0 and me:setting("carrying") == 0 then
        me.side = sign(me:dx("player"))
        return "kick_fly"
      elseif pick == 1 and me:setting("carrying") ~= 0 then
        me:velocity(0, 0)
        me:own_attack(2)                -- its throw: its own approach to 70 px, wind-up and spin, the load thrown
        return "throw"
      elseif pick == 2 then
        me:velocity(0, 0)
        me:own_attack(1)                -- its feathers: its own approach to 100 px, 2 s facing, three feathers
        return "feathers"
      end
    end
  end
  if me.v_y < 100 then
    me.v_y = me.v_y + 90 * me:frame_time()
  end
  me:velocity(me.v_x, me.v_y)
  if me.v_x < 0 then
    me:face("left")
  elseif me.v_x > 0 then
    me:face("right")
  end
end

enemy.states.kick_fly = {               -- state 3 (0x822D4564 / 0x822D4408): flies at 100 px/s to a point 30 px to the
  on_enter = function(me)
    me:play("approach")                 -- player's side, until within 5 px or 1.5 s
  end,
  each_frame = function(me)
    if not me:has_player() then
      return "hover"
    end
    local ox = me:dx("player") - me.side * 30
    local oy = me:dy("player")
    local d = math.sqrt(ox * ox + oy * oy)
    if d < 5 or me:time_in_state() > 1.5 then
      return "kick_aim"
    end
    me:velocity(div(ox, d) * 100, div(oy, d) * 100)
  end,
}

enemy.states.kick_aim = {
  on_enter = function(me)
    me:velocity(0, 0)                   -- stops, faces its target
    me:face("player")
    me:wait(0.5)                        -- sub-state 2 (0x822D43A4)
    me:attack("kick")                   -- 0x822D43FC: animation 5, its kick (its clock from 0)
    me.snd = false
  end,
  each_frame = function(me)             -- sub-state 3 (0x822D420C): pushes on 30 px/s for 0.8 s; its kick sound once, when
    me:velocity(me.side * 30, 0)        -- the kick animation's clock (inner +0x14, 1/60 s ticks) passes 25 (0x822D4230)
    if not me.snd and me:time_in_state() * 60 > 25 then
      me:sound("SE_EN_HARPIE_KICK")     -- (0x40)
      me.snd = true
    end
    if me:time_in_state() >= 0.8 then
      me.v_x = 0
      me.v_y = 0
      me:play("fly")
      me.ct = 0
      return "hover"
    end
  end,
}

enemy.states.feathers = function(me)    -- its own state 5 runs (its own moves and animations); back to the flight after
  me:wait(3.1)                          -- (its own attack lasts about 184 frames)
  me.v_x = 0
  me.v_y = 0
  me:play("fly")
  me.ct = 0
  return "hover"
end

enemy.states.throw = function(me)       -- its own state 4 runs (its own moves and animations); back to the flight after
  me:wait(4.2)                          -- (its own throw lasts about 250 frames)
  me.v_x = 0
  me.v_y = 0
  me:play("fly")
  me.ct = 0
  return "hover"
end
