-- Gaibon (DLL_PSgaibon): its own AI, written down (docs/research/ai_copies/DLL_PSgaibon.md). Think 0x88D91850,
-- state +17600: 1 idle 0x88D91B28, 2 chase 0x88D91BF8, 3 attack 0x88D91F78, 4 rage 0x88D922C8, 5 dying 0x88D923B8
-- (its own death); sub-state +17604. It flies (no gravity) and homes on a point beside and above the player.
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("DLL_PSgaibon")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {
  picked = false, rage = false, look = 0, top = 0, off = 0, heading = 0, spd = 0, turn_t = 0, side = 0, shots = 0,
  u = 0,
}

local function sign(x) return x > 0 and 1 or x < 0 and -1 or 0 end  -- 1, -1 or 0
local function angle(y, x) return (x ~= 0 or y ~= 0) and math.deg(math.atan(y, x)) or 0 end

enemy.states.start = function(me)
  me:gravity(false)
  me.picked = false
  me.rage = false
  me.look = 1                           -- its sight check period (0.5 s on Hard) and its top speed, px/s
  me.top = 77.922
  if me:hard_mode() then
    me.look = 0.5
    me.top = 89.91
  end
  return "idle"
end

enemy.states.idle = {                   -- state 1: still; every `look` s it checks for a player
  on_enter = function(me)
    me:velocity(0, 0)
    me:play("hover")
  end,
  each_frame = function(me)
    if me:was_hit() then
      if not me.rage and me:hp_percent() < 50 then
        return "rage_roar"
      end
      me.picked = true
      return "chase"
    end
    if me:time_in_state() >= me.look then
      -- 0x88D91A80: same room, |dx| <= 100, |dy| <= 200 (then it keeps to that player)
      if me.picked or me:room("player") == me:room() and math.abs(me:dx("player")) <= 100
          and math.abs(me:dy("player")) <= 200 then
        me.picked = true
        return "chase"
      end
      return "idle"
    end
  end,
}

enemy.states.rage_roar = function(me)   -- state 4: once, the first hit below half HP: animation 7, its roar, 1 s
  me:velocity(0, 0)
  me.rage = true
  me:play("roar")
  me:sound("SE_EN_UNI_CRYOUT4")
  me:wait(1)
  return "idle"
end

enemy.states.chase = {                  -- state 2, sub 0: its target is 50 px to its own side of the player and 50 px above
  on_enter = function(me)
    if me:dx("player") > 0 then
      me.off = -50
    else
      me.off = 50
    end
    if me:dx("player") + me.off > 0 then
      me.heading = 0
    else
      me.heading = 180
    end
    me.spd = 0
    me.turn_t = 0
    me:velocity(0, 0)
  end,
  each_frame = function(me)             -- sub 1: speeds up 60 px/s each second to its top speed, turning 0.05 rad a frame
    if me:was_hit() and not me.rage and me:hp_percent() < 50 then
      return "rage_roar"
    end
    local tx = me:dx("player") + me.off
    local ty = me:dy("player") - 50
    if me:room("player") ~= me:room() or math.abs(me:dx("player")) > 100 or math.abs(me:dy("player")) > 200
        or math.sqrt(tx * tx + ty * ty) <= 20 or me:time_in_state() > 3 then
      return "chase_stop"
    end
    me.spd = math.min(me.spd + 59.94 * me:frame_time(), me.top)
    if tx * tx + ty * ty >= 1e-05 then
      local want = angle(ty, tx)
      local dd = want - me.heading
      if dd > 180 then
        dd = dd - 360
      end
      if dd < -180 then
        dd = dd + 360
      end
      if math.abs(dd) < 2.865 then      -- 0.05 rad
        me.heading = want
      else
        me.heading = me.heading + 2.865 * sign(dd)
      end
      if me.heading > 180 then
        me.heading = me.heading - 360
      end
      if me.heading < -180 then
        me.heading = me.heading + 360
      end
    end
    me:velocity(math.cos(math.rad(me.heading)) * me.spd, math.sin(math.rad(me.heading)) * me.spd)
    me.turn_t = me.turn_t + me:frame_time()  -- it turns its body to its flight at most every 0.3 s
    if me.turn_t > 0.3 then
      me.turn_t = 0
      if math.cos(math.rad(me.heading)) < 0 then
        me:face("left")
      else
        me:face("right")
      end
    end
  end,
}

enemy.states.chase_stop = function(me)  -- sub 2: brakes 180 px/s each second along its heading
  me.spd = me.spd - 179.82 * me:frame_time()
  if me.spd <= 0 then
    me:velocity(0, 0)
    return "attack"
  end
  me:velocity(math.cos(math.rad(me.heading)) * me.spd, math.sin(math.rad(me.heading)) * me.spd)
end

enemy.states.attack = {                 -- state 3: within 200 px a burst of shots while it drifts back and up
  on_enter = function(me)
    me:velocity(0, 0)
    if me:distance("player") > 200 then
      return "idle"
    end
    me:play("shoot")
    me:face("player")
    if me:dx("player") >= 0 then
      me.side = 1
    else
      me.side = -1
    end
    me.shots = 0
    me.u = 29.97
  end,
  each_frame = function(me)
    if me.u > 0 then
      me:velocity(-me.side * me.u, -me.u)
      me.u = me.u - 29.97 * me:frame_time()
    else
      me:velocity(0, 0)
    end
    if not me.rage then
      if me:every(0.3) then
        if me.shots < 5 then
          me.shots = me.shots + 1
          -- its own shot (type 11, id 3) from 20 px ahead and 10 px below (its burst table 0x88DB1204):
          me:shoot("gaibon fire", {x = 20, y = 10})
        end
      end
    else
      if me:every(0.08) then
        if me.shots < 10 then
          me.shots = me.shots + 1
          -- enraged: from 10 px ahead:
          me:shoot("gaibon fire", {x = 10, y = 0})
        end
      end
    end
    if me:time_in_state() >= 2.5 then
      me:play("hover")
      me:velocity(0, 0)
      return "idle"
    end
  end,
}
