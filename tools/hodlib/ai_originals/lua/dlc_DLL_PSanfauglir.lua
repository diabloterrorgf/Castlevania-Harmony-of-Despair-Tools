-- Warg (DLL_PSanfauglir): its own AI, written down (docs/research/ai_copies/DLL_PSanfauglir.md). Think 0x88E11790,
-- state +17600: 1 idle 0x88E11B58, 2 prowl 0x88E11CB8, 3 attack 0x88E12098, 4 dying (its own).
-- Its sight 0x88E11920: a player in its room within the box (latched +17642 while they stay in its room).
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("DLL_PSanfauglir")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {seen = false, last1 = 0, last2 = 0, spd = 0, t = 0, dir = 0, v = 0, side = 0, lv = 0}

local function sign(x) return x > 0 and 1 or x < 0 and -1 or 0 end  -- 1, -1 or 0

enemy.states.start = function(me)
  me.seen = false
  me.last1 = 0
  me.last2 = 0
  me.spd = 29.97                        -- px/s; 35.964 on Hard
  if me:hard_mode() then
    me.spd = 35.964
  end
  return "idle"
end

enemy.states.idle = {                   -- state 1: stands, animation 1, 2-3 s
  on_enter = function(me)
    me:velocity(0, me:vy())
    me:play("stand")
    me.t = me:random(2, 3)
  end,
  each_frame = function(me)
    if not (me:has_player() and me:room("player") == me:room()) then
      me.seen = false
    end
    me:velocity(0, me:vy())
    if me:was_hit() then                -- a hit wakes it at once
      return "prowl"
    end
    if me:time_in_state() >= me.t then
      if me:has_player() and me:room("player") == me:room()
          and (me.seen or math.abs(me:dx("player")) <= 256 and math.abs(me:dy("player")) <= 80) then
        me.seen = true
        return "prowl"
      end
      return "idle"
    end
  end,
}

enemy.states.prowl = function(me)       -- state 2: first turns to the player (animation 9) when they are behind it
  me:velocity(0, me:vy())
  if me:has_player() and not me:facing_player() then
    me:play("turn")
    return "prowl_turn"
  end
  return "pace"
end

enemy.states.prowl_turn = function(me)
  me:velocity(0, me:vy())
  if me:animation_done() then
    me:turn()
    me:play("stand")
    return "pace"
  end
end

enemy.states.pace = {                   -- its way: toward its start beyond 200 px, else random, never three times the same
  on_enter = function(me)
    if math.abs(me:dx("home")) > 200 then
      me.dir = sign(me:dx("home"))
    else
      if me.last1 ~= 0 and me.last1 == me.last2 then
        me.dir = 0 - me.last1
      elseif me:chance(50) then
        me.dir = -1
      else
        me.dir = 1
      end
      me.last2 = me.last1
      me.last1 = me.dir
    end
    local pside = 1
    if me:dx("player") < 0 then
      pside = -1
    end
    me.t = me:random(2, 3)
    if me.dir == pside then
      me:play("walk")
      me.v = me.spd
    else                                -- backwards, still facing the player: animation 4 at half speed
      me:play("walk_back")
      me.v = me.spd / 2
    end
  end,
  each_frame = function(me)
    if not (me:has_player() and me:room("player") == me:room()) then
      me.seen = false
    end
    me:velocity(me.dir * me.v, me:vy())
    if not me:on_ground() then
      me:velocity(0, me:vy())
      return "prowl"
    end
    if me:has_player() and me:room("player") == me:room() and math.abs(me:dx("player")) <= 80
        and math.abs(me:dy("player")) <= 70 and me:dx("player") * me.dir >= 0 then
      return "pace_end"
    end
    if me:ledge_ahead() or me:time_in_state() >= me.t then
      return "pace_end"
    end
  end,
}

enemy.states.pace_end = function(me)    -- animation 1, 0.2 s (none on Hard)
  me:velocity(0, me:vy())
  me:play("stand")
  if not me:hard_mode() then
    me:wait(0.2)
  end
  return "attack"
end

enemy.states.attack = {                 -- state 3: a player in front within 80 px, else back to idle
  on_enter = function(me)
    me:velocity(0, me:vy())
    if not me:has_player() or not me:facing_player() or math.abs(me:dx("player")) >= 80 then
      return "idle"
    end
    me:play("wind_up")
    me:wait(1)
    me:play("wind_up_2")
    me:wait(1)
    me:play("lunge")
    me:wait(0.8)                        -- 1 - 12 frames: the lunge
    if me:dx("player") >= 0 then
      me.side = 1
    else
      me.side = -1
    end
    me.lv = 119.88
  end,
  each_frame = function(me)             -- 120 px/s ahead, slowing by 240 px/s each second
    me.lv = math.max(me.lv - 239.76 * me:frame_time(), 0)
    me:velocity(me.side * me.lv, me:vy())
    if me.lv <= 0 and me:animation_done() then
      return "idle"
    end
  end,
}
