-- Sits until you come near, then swoops past you in a deep curve and hangs in the air on the other side
-- Strike it while it hangs there. Before the next swoop it may fly up or down to the height of your head.
local enemy = hod.enemy("enemy")

enemy.values = {to_x = 0, to_y = 0, dip = 0, lasts = 1, at_x = 0, at_y = 0, x = 0, y = 0}
enemy.first = "sit"

local function slow(me, by)                          -- it loses speed until it all but stands
  local left = by ^ (me:frame_time() * 60)
  me.x, me.y = me.x * left, me.y * left
  return math.abs(me.x) < STILL and math.abs(me.y) < STILL
end

local function alone(me)                             -- nobody within about a screen of it: then it hangs still, and comes no farther through the walls
  if math.abs(me:dx("player")) <= 384 and math.abs(me:dy("player") + 20) <= 240 and me:distance("player") < 1000 then return false end
  me:velocity(0, 0)
  return true
end

local function choose(me)                            -- where the next swoop goes: past you, near the floor you stand on
  me.to_x = me:random(SWOOP_LEAST, SWOOP_MOST) * (me:dx("player") < 0 and -1 or 1)
  me.to_y = me:dy("player") + 20 - me:random(0, ENDS_UP)
  me.dip, me.lasts = me:random(DIP_LEAST, DIP_MOST), me:random(LASTS_LEAST, LASTS_MOST)
  return "swoop"
end

enemy.states.sit = {
  on_enter = function(me)
    me:gravity(false)
    me:walls(false)
    show(me, "sit")
    me:face("player")
  end,
  each_frame = function(me)
    if math.abs(me:dx("player")) <= (me:hard_mode() and SEES_HARD or SEES) and math.abs(me:dy("player") + 20) <= SEES_HIGH then return choose(me) end
  end,
}

enemy.states.swoop = {
  on_enter = function(me)
    show(me, "glide")
    me:sound("SAR_EN_BCROW_VOICE")
    me:sound("SAR_EN_BCROW_FLY")
    me.at_x, me.at_y = 0, 0
  end,
  each_frame = function(me)
    local dt, way = me:frame_time(), math.min(1, me:time_in_state() / me.lasts)
    local x, y = me.to_x * way, me.to_y * way + me.dip * math.sin(way * math.pi)
    me:velocity((x - me.at_x) / dt, (y - me.at_y) / dt)
    if way < 1 then me.x, me.y = (x - me.at_x) / dt, (y - me.at_y) / dt end     -- (the speed it still has at the end)
    me.at_x, me.at_y = x, y
    if way >= 1 then return "slow_down" end
  end,
}

enemy.states.slow_down = {
  on_enter = function(me)
    me:face("player")
    show(me, "fly")
    me:sound("SAR_EN_BCROW_FLY")
  end,
  each_frame = function(me)
    local still = slow(me, SLOWS)
    me:velocity(me.x, me.y)
    if still and me:time_in_state() >= SLOW_LEAST then return "hang" end
  end,
}

enemy.states.hang = {
  on_enter = function(me) end,
  each_frame = function(me)
    if alone(me) then return end
    me:face("player")
    me:velocity(0, HANG * math.sin(2 * math.pi * me:time_in_state() / HANG_LAP))
    if me:time_in_state() < HANG_LEAST or not me:chance(GOES * me:frame_time() * 60) then return end
    if me:chance(50) then return choose(me) end
    local up, x = me:dy("player") + 20 - ABOVE, me:dx("player")       -- to the height of your head, or nearer to you
    if math.abs(up) > ABOVE then
      me.to_x, me.to_y = 0, up
    elseif math.abs(x) > NEAR then
      me.to_x, me.to_y = x + (x > 0 and 1 or -1) * BESIDE, 0
    else
      return choose(me)
    end
    return "move"
  end,
}

enemy.states.move = {
  on_enter = function(me)
    me:sound("SAR_EN_BCROW_FLY")
    me.x = me.to_x == 0 and 0 or me.to_x > 0 and MOVE_SPEED or -MOVE_SPEED
    me.y = me.to_y == 0 and 0 or me.to_y > 0 and MOVE_SPEED or -MOVE_SPEED
  end,
  each_frame = function(me)
    local there = me:time_in_state() * MOVE_SPEED >= math.abs(me.to_x + me.to_y)
    if there then me:face("player") end
    if there and slow(me, MOVE_SLOWS) then return "hang" end
    me:velocity(me.x, me.y)
  end,
}
