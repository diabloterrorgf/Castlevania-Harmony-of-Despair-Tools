-- Axe Knight (axe_am): its own AI, written down (docs/research/ai_copies/axe_am.md). Its think's states 0-4 below; its
-- three axe throws are its own code (attack own 1 / 2 / 3), so their animations and axes are exactly its own. Speeds in
-- px/s as its code keeps them (/ 60 for velocity). On the ground it walks at its walk speed; in the air it keeps its
-- sideways speed and falls 500 px/s^2 faster than the game's gravity alone. Its death is always its own (animation 5, a
-- sound, a fade).
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("axe_am")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {side = 0, shield = 0, goal = 0, tt = 0, ct = 0, ux = 0, cycles = 0, lt = 0, loops = 0}

local function sign(x) return x > 0 and 1 or x < 0 and -1 or 0 end  -- 1, -1 or 0

enemy.states.start = {                  -- state 0: gravity on, its side from the way it faces
  on_enter = function(me)
    me:gravity(true)
    me:walls(true)
    me.side = sign(me:dx("player"))
    if me.side == 0 then
      me.side = 1
    end
    if not me:facing_player() then
      me.side = -me.side
    end
    -- the level editor's "No shield": only without it the charge and the lunge
    me.shield = 1 - me:setting("No shield")
    me.goal = me:random_int(2, 4)       -- walk cycles before it attacks (2-4; 1-3 on Hard)
    if me:hard_mode() then
      me.goal = me:random_int(1, 3)
    end
    me.tt = 0
    me.ct = 0
    me:play("walk")
  end,
  each_frame = function(me)             -- state 1: stomps forward at 30 px/s, standing still on its stomp frames
    me.tt = me.tt + me:frame_time()     -- its turn timer
    -- its walk animation's clock in 1/60 s ticks (inner +0x14, 0..67 a cycle, not its key frame number, which is only 0-3
    -- here); stomps on ticks 0-16 and 33-48
    local f = math.floor(me.ct * 60)
    me.ct = me.ct + me:frame_time()
    local spd = 30
    if f >= 0 and f <= 16 or f >= 33 and f <= 48 then
      spd = 0
    end
    if me.tt > 5 and spd <= 0.1 then    -- every 5 s it turns round at a stomp pause
      me.side = -me.side
      me.tt = me.tt - 5
    elseif me:wall_ahead() or me:ledge_ahead() then  -- (its own check: a wall within 15 px, or no floor just ahead)
      me.side = -me.side
      me.tt = me.tt - 5
    end
    if me:animation_done() then
      me.ct = 0
    end
    if me:on_ground() then
      me:velocity(me.side * spd, 0)
    else
      me:velocity(me:vx(), me:vy() + 500 * me:frame_time())
    end
    if spd > 0 then                     -- it faces the way it walks
      if me.side > 0 then
        me:face("right")
      else
        me:face("left")
      end
    end
    if me:has_player() and me:room("player") == me:room() and me:facing_player() and math.abs(me:dx("player")) <= 200
        and me:dy("player") >= -100 and me:dy("player") <= 224 then
      me.ux = me.side                   -- (it goes on its way until its first cycle's end)
      me.cycles = 0
      return "approach"
    end
  end,
}

-- state 2: walks toward a point 100 px short of the player, re-aimed every walk cycle
enemy.states.approach = function(me)
  local f = math.floor(me.ct * 60)      -- (its walk animation's clock, as in walk)
  me.ct = me.ct + me:frame_time()
  local aim_x = me:dx("player") + 100   -- (the point on its own side of the player)
  if me:dx("player") > 0 then
    aim_x = me:dx("player") - 100
  end
  local aim_y = me:dy("player")
  local spd = 30
  if me:animation_done() then           -- at each walk cycle's end: faces the player, aims at the point, counts the cycle
    me.ct = 0
    me:face("player")
    me.cycles = me.cycles + 1
    local d = math.sqrt(aim_x * aim_x + aim_y * aim_y)
    me.ux = 0
    if d > 0 then
      me.ux = aim_x / d
    end
    if me.cycles >= me.goal then
      me.cycles = 0
      me.goal = me:random_int(2, 4)
      if me:hard_mode() then
        me.goal = me:random_int(1, 3)
      end
      return "choose"
    end
  end
  if f >= 0 and f <= 16 or f >= 33 and f <= 48 then
    spd = 0
  end
  if me:wall_ahead() or me:ledge_ahead() then  -- (its own check stops it)
    me.ux = 0
  end
  if not me:on_ground() then
    me:velocity(me:vx(), me:vy() + 500 * me:frame_time())
  elseif math.abs(aim_x) > 10 then
    me:velocity(me.ux * spd, 0)
  else
    me:velocity(0, 0)                   -- (at the point: it stops at its next cycle's end)
    if me:animation_done() then
      me.ux = 0
    end
  end
end

enemy.states.choose = function(me)      -- state 3, sub-state 0: stops, rolls 0-4 every frame until the roll's box holds
  me:velocity(0, me:vy())
  local r = me:random_int(0, 4)
  local near = me:has_player() and me:room("player") == me:room() and me:facing_player() and math.abs(me:dx("player")) <= 200 and me:dy("player") >= -50 and me:dy("player") <= 20
  local wide = me:has_player() and me:room("player") == me:room() and me:facing_player() and math.abs(me:dx("player")) <= 200 and me:dy("player") >= -100 and me:dy("player") <= 224
  local close = me:has_player() and me:room("player") == me:room() and me:facing_player() and math.abs(me:dx("player")) <= 30 and me:dy("player") >= -50 and me:dy("player") <= 20
  if r == 0 and near then
    me:own_attack(1)                    -- its first throw: animation 1, the axe at frame 43, straight and low
    return "throw_end"
  elseif r == 1 and near then
    me:own_attack(2)                    -- its straight throw: animation 2, the axe at frame 20
    return "throw_end"
  elseif r == 2 and wide then
    me:own_attack(3)                    -- its lob: animation 2, the axe at frame 20, up in an arc
    return "throw_end"
  elseif r == 3 and me.shield == 0 and near then
    me:face("player")
    return "charge"
  elseif r == 4 and me.shield == 0 and close then
    me:face("player")
    me.side = sign(me:dx("player"))
    me:play("lunge")
    me.lt = 0
    return "lunge"
  end
  me:face("player")
end

enemy.states.throw_end = function(me)   -- sub-states 1-3: back to approaching when the throw's animation ends
  if me:animation_done() and me:time_in_state() > 0.1 then
    return "recover"
  end
end

enemy.states.charge = {                 -- state 4, sub-states 0-1: stops, aims at the player, winds up (animation 8, 3 cycles)
  on_enter = function(me)
    me:velocity(0, me:vy())
    local d = me:distance("player")
    me.ux = 0
    if d > 0 then
      me.ux = me:dx("player") / d
    end
    me:play("wind_up")
    me.loops = 0
  end,
  each_frame = function(me)
    me:velocity(0, me:vy())
    if me:animation_done() then
      me.loops = me.loops + 1
    end
    if me.loops > 2 then
      me:play("lunge")
      me.ct = 0
      return "dash"
    end
  end,
}

-- state 4, sub-state 2: dashes at 210 px/s less 4 px/s every frame, dust every 3 frames
enemy.states.dash = function(me)
  local f = math.floor(me.ct * 60)
  me.ct = me.ct + me:frame_time()
  if f % 3 == 2 and f > 5 then
    me:effect(2)
  end
  me:velocity(me.ux * (210 - 4 * f), me:vy())
  if me:wall_ahead() or me:ledge_ahead() then  -- (its own check: it slides to a stop)
    return "dash_stop"
  end
  if me:animation_done() then
    return "recover"
  end
end

enemy.states.dash_stop = function(me)   -- state 4, sub-state 3: its speed x 0.95 every frame
  me:velocity(me:vx() * 0.95, me:vy())
  if me:animation_done() then
    return "recover"
  end
end

-- state 3, sub-state 5: animation 4 and a slide of 30 px/s slowing by 10 px/s each second
enemy.states.lunge = function(me)
  me.lt = me.lt + me:frame_time()
  me:velocity(me.side * math.max(0, 30 - 10 * me.lt), me:vy())
  if me:wall_ahead() or me:ledge_ahead() or me:animation_done() then
    return "recover"
  end
end

enemy.states.recover = function(me)     -- back to state 2 with animation 0
  me:play("walk")
  me.ct = 0
  me.cycles = 0
  return "approach"
end
