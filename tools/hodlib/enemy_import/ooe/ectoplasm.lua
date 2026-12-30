-- A cloud of ghost light: one kind only circles around its place, the other floats after you in wide curves
-- It can't turn quickly: let it come, step past it and strike it from behind.
local enemy = hod.enemy("enemy")

enemy.values = {x = 0, y = 0, to_x = 0, to_y = 0, left = 0, way = 0, at_x = 0, at_y = 0, looks = 0}
enemy.first = "start"

local function nearer(v, to, most)                    -- a speed that comes nearer to the one it wants
  return v + math.max(-most, math.min(most, to - v))
end

local function alone(me)                             -- nobody in this part of the stage: then it hangs still (it may float far off by itself, so farther than others)
  if math.abs(me:dx("player")) <= 1000 and math.abs(me:dy("player") + 20) <= 400 and me:distance("player") < 100000 then return false end
  me:velocity(0, 0)
  return true
end

enemy.states.start = {
  on_enter = function(me)
    me:gravity(false)
    me:walls(false)
    if me.looks == 0 then me.looks = me:chance(50) and 1 or 2 end      -- there are two of different colours
    show(me, me.looks == 1 and "float" or "float_2")
  end,
  each_frame = function(me)
    if KIND ~= "" then return KIND end                -- ("circle" or "float": always this one)
    return me:chance(50) and "circle" or "float"
  end,
}

enemy.states.circle = {
  on_enter = function(me)
    me:teleport(CIRCLE_X, 0)
    me.way, me.at_x, me.at_y = 0, CIRCLE_X, 0
  end,
  each_frame = function(me)
    local dt = me:frame_time()
    me.way = me.way + me:random(TURN_LEAST, TURN_MOST) * (me:hard_mode() and HARD_TURNS or 1) * dt
    local x, y = CIRCLE_X * math.cos(math.rad(me.way)), CIRCLE_Y * math.sin(math.rad(me.way))
    me:velocity((x - me.at_x) / dt, (y - me.at_y) / dt)
    me.at_x, me.at_y = x, y
  end,
}

enemy.states.float = {
  on_enter = function(me)
    me.x, me.y = 0, 0                                -- first it floats off to anywhere in the room
    me.to_x = me:random(math.min(0, me:room_left() + FROM_WALL), math.max(0, me:room_right() - FROM_WALL))
    me.to_y = me:random(-FIRST_HIGH, FIRST_HIGH)
    me.left = me:random(ROAMS_LEAST, ROAMS_LEAST + ROAMS_MORE)
  end,
  each_frame = function(me)
    if alone(me) then return end
    local dt = me:frame_time()
    me.left = me.left - dt
    if me.left <= 0 then                              -- now and then it picks another place, on you or just beside you
      me.to_x = me:dx("player") + me:random(-BESIDE, BESIDE)
      me.to_y = me:dy("player") + 20 - me:random(0, ABOVE)
      me.left = me:random(THINKS_LEAST, THINKS_LEAST + THINKS_MORE)
    end
    local way = math.atan(me.to_y, me.to_x)
    local fast, turns = FLY_SPEED, PULL
    if me:hard_mode() then fast, turns = FLY_HARD, PULL_HARD end
    me.x = nearer(me.x, math.cos(way) * fast, turns * dt)
    me.y = nearer(me.y, math.sin(way) * fast, turns * dt)
    me:velocity(me.x, me.y)
    me.to_x, me.to_y = me.to_x - me.x * dt, me.to_y - me.y * dt
  end,
}
