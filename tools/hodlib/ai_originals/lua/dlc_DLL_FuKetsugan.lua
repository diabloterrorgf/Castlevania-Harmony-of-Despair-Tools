-- Peepilliary (DLL_FuKetsugan): its own AI, written down (docs/research/ai_copies/DLL_FuKetsugan.md). Think 0x89091750,
-- state +17600: 0 start, 1 idle 0x89091890, 2 follow 0x89091B00, 3 attack 0x89091FE8, 4 return 0x890922D8.
-- Its eye's wobble (part 0's offset lerped to a random point 8 px away every 0.4 s) runs in idle, follow and return.
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("DLL_FuKetsugan")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {spd = 0, w = 0, ox = 0, ox0 = 0, oy = 0, oy0 = 0, tx = 0, ty = 0, lost = 0, at = 0}

enemy.states.start = function(me)       -- state 0: home, no gravity, through walls
  me:gravity(false)
  me:walls(false)
  me:stop()
  me.spd = 50
  if me:hard_mode() then
    me.spd = 80
  end
  me.w = 0.4
  return "idle"
end

enemy.states.idle = function(me)        -- state 1: its spot test 0x89092A10
  me:stop()
  me.w = me.w + me:frame_time()
  if me.w >= 0.4 then
    me.w = 0
    me.ox0 = me.ox
    me.oy0 = me.oy
    local a = me:random(0, 360)
    me.tx = math.cos(math.rad(a)) * 8
    me.ty = math.sin(math.rad(a)) * 8
    if me.ox0 * me.tx > 0 and me.oy0 * me.ty > 0 then
      me.ty = 0 - me.ty
    end
  end
  local f = math.min(me.w / 0.4, 1)
  me.ox = me.ox0 + (me.tx - me.ox0) * f
  me.oy = me.oy0 + (me.ty - me.oy0) * f
  me:offset(me.ox, me.oy)
  if me:has_player() and me:room("player") == me:room("home") and math.abs(me:dx("player")) < 128
      and math.abs(me:dy("player")) < 128 then
    me.lost = 0
    me.at = 0
    me.w = 0.4
    return "follow"
  end
end

-- state 2: aims at 80 px above the player every 0.4 s (with the wobble's new point)
enemy.states.follow = function(me)
  me.w = me.w + me:frame_time()
  if me.w >= 0.4 then
    me.w = 0
    me.ox0 = me.ox
    me.oy0 = me.oy
    local a = me:random(0, 360)
    me.tx = math.cos(math.rad(a)) * 8
    me.ty = math.sin(math.rad(a)) * 8
    if me.ox0 * me.tx > 0 and me.oy0 * me.ty > 0 then
      me.ty = 0 - me.ty
    end
    local ax = me:dx("player")
    local ay = me:dy("player") - 80
    local d = math.sqrt(ax * ax + ay * ay)
    if d > 0 then
      ax = ax / d
      ay = ay / d
    end
    me:velocity((ax + me:random(-0.3, 0.3)) * me.spd, (ay + me:random(-0.3, 0.3)) * me.spd)
  end
  local f = math.min(me.w / 0.4, 1)
  me.ox = me.ox0 + (me.tx - me.ox0) * f
  me.oy = me.oy0 + (me.ty - me.oy0) * f
  me:offset(me.ox, me.oy)
  if me:room("player") ~= me:room("home") then
    me.lost = me.lost + me:frame_time()
    if me.lost > 2 then
      me.w = 0.4
      return "go_home"
    end
  else
    me.lost = 0
    if me.at < 3 then
      me.at = me.at + me:frame_time()
    elseif math.abs(me:dx("player")) < 32 and me:dy("player") > 0 and me:dy("player") < 112 then
      return "attack"
    end
  end
end

enemy.states.attack = {                 -- state 3: its attack animation, then its after-animation
  on_enter = function(me)
    me:velocity(0, 0)
    me:play("attack")
  end,
  each_frame = function(me)             -- (both animations hurt through the second box of each frame, 0x8909210C)
    me:attack_box_of_frame(1)
    if me:animation_done() then
      me:play("recover")
      return "recover"
    end
  end,
}

enemy.states.recover = function(me)
  me:attack_box_of_frame(1)
  if me:animation_done() then
    me.lost = 0
    me.at = 0
    me.w = 0.4
    return "follow"
  end
end

enemy.states.go_home = function(me)     -- state 4: back home at the same speed and wobble, then idle
  me.w = me.w + me:frame_time()
  if me.w >= 0.4 then
    me.w = 0
    me.ox0 = me.ox
    me.oy0 = me.oy
    local a = me:random(0, 360)
    me.tx = math.cos(math.rad(a)) * 8
    me.ty = math.sin(math.rad(a)) * 8
    if me.ox0 * me.tx > 0 and me.oy0 * me.ty > 0 then
      me.ty = 0 - me.ty
    end
    local ax = me:dx("home")
    local ay = me:dy("home")
    local d = math.sqrt(ax * ax + ay * ay)
    if d > 0 then
      ax = ax / d
      ay = ay / d
    end
    me:velocity((ax + me:random(-0.3, 0.3)) * me.spd, (ay + me:random(-0.3, 0.3)) * me.spd)
  end
  local f = math.min(me.w / 0.4, 1)
  me.ox = me.ox0 + (me.tx - me.ox0) * f
  me.oy = me.oy0 + (me.ty - me.oy0) * f
  me:offset(me.ox, me.oy)
  if me:distance("home") < me.spd / 60 + 1 then
    me:velocity(0, 0)
    me:teleport_home()
    return "idle"
  end
end
