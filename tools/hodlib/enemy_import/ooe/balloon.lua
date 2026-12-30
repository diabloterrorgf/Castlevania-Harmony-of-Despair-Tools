-- A glowing red bulb on thin legs that floats slowly to a place above your head
-- Once a second it blows out a glowing seed that flies off and stays in the air: tiny, but it hurts, so don't let it blow for long. A blow throws it back and shakes five of them out of it.
local enemy = hod.enemy("enemy")

enemy.values = {x = 0, y = 0, clock = 0, bob = 0, high = 0, hurt = 0, blows = 0, push_x = 0, push_y = 0}
enemy.first = "float"

local function alone(me)                             -- nobody within about a screen of it: then it hangs still, and comes no farther through the walls
  if math.abs(me:dx("player")) <= 384 and math.abs(me:dy("player") + 20) <= 240 and me:distance("player") < 1000 then return false end
  me:velocity(0, 0)
  return true
end

enemy.states.float = {
  on_enter = function(me)
    me:gravity(false)
    me:walls(false)
    show(me, "float")
    me.clock, me.high, me.blows = me:random(0, FIRST), BOB, BLOWS_EACH
  end,
  each_frame = function(me)
    local dt = me:frame_time()
    if me:was_hit() then                              -- thrown away from you, slower and slower, and it loses seeds
      local x, y = me:dx("player"), me:dy("player")
      local far = math.max(1, math.sqrt(x * x + y * y))
      me.push_x, me.push_y = -x / far * PUSHED, -y / far * PUSHED
      me.hurt, me.high, me.blows = HURT_FOR, 0, 0
    end
    if me.hurt <= 0 and alone(me) then return end
    me.clock = me.clock + dt
    if me.hurt > 0 then
      me.hurt = me.hurt - dt
      local left = math.max(0, me.hurt / HURT_FOR)
      me.x, me.y = me.push_x * left, me.push_y * left
      if me.hurt <= 0 then me.blows = BLOWS_EACH end
    else
      local way = math.sin(2 * math.pi * me.clock / SWING_LAP) * SWING      -- it swings from one side of you to the other
      local x = me:dx("player") + ABOVE * math.sin(math.rad(way))
      local y = me:dy("player") + 20 - HEAD - ABOVE * math.cos(math.rad(way))
      local far = math.max(1, math.sqrt(x * x + y * y))
      me.x, me.y = me.x + x / far * PULL * dt, me.y + y / far * PULL * dt
      me.high = math.min(BOB, me.high + BOB_GROWS * dt)
    end
    local fast = math.sqrt(me.x ^ 2 + me.y ^ 2)
    if fast > FLY_SPEED then me.x, me.y = me.x / fast * FLY_SPEED, me.y / fast * FLY_SPEED end
    me.blows = me.blows - dt
    if me.blows <= 0 then                             -- any way but down
      me.blows = me.blows + (me.hurt > 0 and BLOWS_HURT or BLOWS_EACH)
      me:shoot("shot210504", {speed = me:random(BLOWN_LEAST, BLOWN_MOST), angle = me:random(0, 180), x = 0, y = 0})
    end
    local bob = me.high * math.sin(2 * math.pi * me.clock / BOB_LAP)
    me:velocity(me.x, me.y + (bob - me.bob) / dt)
    me.bob = bob
  end,
}
