-- Drifts about near its home
-- It picks a point near its home, floats there in a soft curve and picks the next. It doesn't care about you.
local enemy = hod.enemy("enemy")

enemy.values = {to_x = 0, to_y = 0, angle = 0, speed = 0}
enemy.first = "drift"

local function pick(me)
  me.to_x, me.to_y = me:random(-ROAM, ROAM), me:random(-ROAM, ROAM)      -- from its home
end

-- Could it still reach the point at this speed? Not when the point lies inside the circle it flies while turning.
local function reaches(me, x, y, off, speed)
  local round = speed / math.rad(TURN_SPEED)                               -- how wide it turns
  local side = off < 0 and -1 or 1
  local a = math.rad(me.angle)
  local across, down = x + math.sin(a) * round * side, y - math.cos(a) * round * side     -- from the circle's middle to the point
  return across * across + down * down >= round * round
end

enemy.states.drift = {
  on_enter = function(me)
    me:gravity(false)
    me:walls(false)
    me:play("drift")
    me.angle = me:random(-180, 180)
    pick(me)
  end,
  each_frame = function(me)
    local x, y = me:dx("home") + me.to_x, me:dy("home") + me.to_y         -- how far the point is
    if math.abs(x) <= ARRIVED and math.abs(y) <= ARRIVED then pick(me) end
    local dt = me:frame_time()
    local off = (math.deg(math.atan(y, x)) - me.angle + 180) % 360 - 180   -- turns towards it, a little each frame
    local most = TURN_SPEED * dt
    local faster, slower = math.min(TOP_SPEED, me.speed + SPEED_UP * dt), math.max(0, me.speed - SPEED_UP * dt)
    if math.abs(off) <= most or reaches(me, x, y, off, faster) then me.speed = faster
    elseif not reaches(me, x, y, off, me.speed) then me.speed = slower end
    me.angle = me.angle + math.max(-most, math.min(most, off))
    me:velocity(math.cos(math.rad(me.angle)) * me.speed, math.sin(math.rad(me.angle)) * me.speed)
  end,
}
