-- Swims to and fro and rests now and then; it takes no notice of you
-- To turn round it needs five seconds: swim past it then. It turns only at walls and where the water ends.
local enemy = hod.enemy("enemy")

enemy.values = {side = -1, speed = 0, pause = 0, wet = false}
enemy.first = "arrive"

local function glides(me)                             -- it loses its speed
  me.speed = me.speed * SLOWS ^ (60 * me:frame_time())
  me:velocity(me.side * me.speed, 0)
end

enemy.states.arrive = function(me)
  me:gravity(false)
  me.wet = me:in_water()
  me:face("player")
  me.side = me:dx("player") > 0 and 1 or -1           -- the way it looks: 1 right, -1 left
  me.pause = me:random(FIRST, FIRST + FIRST_MORE)
  return "rest"
end

enemy.states.rest = {
  on_enter = function(me) show(me, "rest") end,
  each_frame = function(me)
    glides(me)
    if me:time_in_state() < me.pause then return end
    me.speed, me.pause = 0, me:random(SWIMS, SWIMS + SWIMS_MORE)
    return "swim"
  end,
}

enemy.states.swim = {
  on_enter = function(me) show(me, "swim") end,
  each_frame = function(me)
    if me:wall_ahead() or me.wet and not me:in_water() and me.side * me:dx("home") < 0 then return "turn" end      -- not out of the water
    me.speed = math.min(SWIM_SPEED, me.speed + PULL * me:frame_time())
    me:velocity(me.side * me.speed, 0)
    if me:time_in_state() < me.pause then return end
    me.pause = me:random(RESTS, RESTS + RESTS_MORE)
    return "rest"
  end,
}

enemy.states.turn = {
  on_enter = function(me) show(me, "turn") end,
  each_frame = function(me)
    glides(me)
    if me:time_in_state() < TURNS_FOR then return end
    me:turn()
    me.side, me.speed = -me.side, 0
    me.pause = me:random(SWIMS, SWIMS + SWIMS_MORE)
    show(me, "swim")
    return "swim"
  end,
}
