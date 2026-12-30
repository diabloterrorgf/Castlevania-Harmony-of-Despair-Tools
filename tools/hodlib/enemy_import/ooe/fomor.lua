-- Sits cross-legged in the air and glides about above you; when he is close enough above you he stops and casts one spell
-- Hit him before the spell begins: he staggers off, fades away, and comes back beside you, a little above. Once he casts, nothing stops him.
local enemy = hod.enemy("enemy")

enemy.values = {to_x = 0, to_y = 0, x = 0, y = 0, clock = 0, step = 0, sent = 0}
enemy.first = "glide"

local function feet(me)                              -- how far your feet are below it (you are seen at the middle of your body)
  return me:dy("player") + 20
end

local function pick(me)                              -- a new place to be, somewhere above you
  me.to_x, me.to_y = me:random(-AROUND, AROUND), -(ABOVE + me:random(0, ABOVE_MORE))
  me.clock = 0
end

local function pull(speed, off, dt)                  -- faster towards its place, gently once it is near
  local more = (math.abs(off) > NEAR and PULL_FAR or PULL_NEAR) * dt
  speed = speed + (off > 0 and more or -more)
  return math.max(-TOP_SPEED, math.min(TOP_SPEED, speed))
end

local function glides(me)                            -- one frame of its flight. How far it is from its place
  local dt = me:frame_time()
  me:face("player")
  local x, y = me:dx("player") + me.to_x, feet(me) + me.to_y
  me.x, me.y = pull(me.x, x, dt), pull(me.y, y, dt)
  me:velocity(me.x, me.y)
  me.clock = me.clock + dt
  return math.sqrt(x * x + y * y)
end

local function runs_out(me)                          -- it drifts on, slower and slower
  local keeps = (1 - 1 / SLOWS) ^ (me:frame_time() * 60)
  me.x, me.y = me.x * keeps, me.y * keeps
  me:velocity(me.x, me.y)
end

-- Shows its pictures one after the other, by the state's own clock. true: the last one is over
local function shows(me, list)
  local t, n = me:time_in_state(), 1
  while n <= #list and t >= list[n][2] - 0.001 do
    t, n = t - list[n][2], n + 1
  end
  if n > #list then return true end
  if n ~= me.step then
    me.step = n
    show(me, list[n][1])
  end
  return false
end

enemy.states.glide = {
  on_enter = function(me)
    me:gravity(false)
    me:walls(false)
    show(me, "glide")
    me.x, me.y = 0, 0
    pick(me)
  end,
  each_frame = function(me)
    if me:was_hit() then return "staggers" end
    if not me:has_player() or math.abs(me:dx("player")) > 600 or math.abs(feet(me)) > 600 then return me:velocity(0, 0) end      -- nobody left to go for, or you got away: he hangs where he is
    local off = glides(me)
    local close = math.sqrt(me:dx("player") ^ 2 + feet(me) ^ 2) <= CASTS_AT or me.clock > GIVES_UP
    if close and feet(me) > CASTS_ABOVE and me:chance(50) then return "cast" end
    if off <= THERE or me.clock > GIVES_UP then pick(me) end
  end,
}
