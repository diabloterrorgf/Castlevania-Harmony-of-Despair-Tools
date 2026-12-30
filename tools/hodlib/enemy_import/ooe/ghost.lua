-- A horse's skull that drifts past you in soft waves and turns round when it is well past
-- At the end of a wave it may stop, light up for a second and a half and shoot at you like an arrow: leave its line then.
local enemy = hod.enemy("enemy")

enemy.values = {side = -1, speed = 0, high = 0, lap = 1, clock = 0, turning = false, since = 0, way = 0, at_y = 0, x = 0, y = 0, flies = false}
enemy.first = "drift"

local function wave(me)                               -- up and down around the height it was at
  local dt = me:frame_time()
  me.clock = me.clock + dt
  local y = me.high * math.sin(2 * math.pi * me.clock / me.lap)
  me.y = (y - me.at_y) / dt
  me.at_y = y
end

local function alone(me)                             -- nobody within about a screen of it: then it hangs still, and comes no farther through the walls
  if math.abs(me:dx("player")) <= 384 and math.abs(me:dy("player") + 20) <= 240 and me:distance("player") < 1000 then return false end
  me:velocity(0, 0)
  return true
end

enemy.states.drift = {
  on_enter = function(me)
    me:gravity(false)
    me:walls(false)
    show(me, "drift")
    if not me.flies then                              -- (as long as it waits at its place)
      me:face("player")
      me.side = me:dx("player") > 0 and 1 or -1
    end
    me.speed = me:random(DRIFT_LEAST, DRIFT_MOST)
    me.high, me.lap = me:random(WAVE_LEAST, WAVE_MOST), me:random(LAP_LEAST, LAP_MOST)
    me.clock, me.at_y, me.turning = 0, 0, false
  end,
  each_frame = function(me)
    me.flies = true
    if alone(me) then return end
    wave(me)
    me.x = me.side * me.speed
    if me.turning then                                -- it slows down, and flies back the other way
      me.since = me.since + me:frame_time()
      me.x = me.x * math.cos(math.pi * math.min(1, me.since / TURN_FOR))
      if me.since >= TURN_FOR then
        me.turning = false
        me:turn()
        me.side = -me.side
        show(me, "drift")
      end
    elseif me:dx("player") * me.side < -PAST_YOU then
      me.turning, me.since = true, 0
      show(me, "turn")
    elseif me.clock >= me.lap then
      me.clock = me.clock - me.lap
      if me:facing_player() then return "aim" end
    end
    me:velocity(me.x, me.y)
  end,
}

enemy.states.aim = {
  on_enter = function(me)
    local x, y = me:dx("player") * me.side, me:dy("player") + 20 - HEAD
    local most = me:hard_mode() and STEEP_HARD or STEEP
    me.way = math.max(-most, math.min(most, math.deg(math.atan(y, math.max(1, x)))))
    show(me, "light_up")
    me.turning = false
  end,
  each_frame = function(me)
    local t = me:time_in_state()
    local left = math.max(0, 1 - t / STOPS_FOR)       -- it stops softly
    me:velocity(me.x * left, me.y * left)
    if t >= LIGHT_FOR and not me.turning then
      me.turning = true
      show(me, "lit")
    end
    if t >= LIGHT_FOR + LIT_FOR then return "dart" end
  end,
}

enemy.states.dart = {
  on_enter = function(me)
    show(me, "dart")
    me:sound("SAR_EN_UMANK_ATK")
  end,
  each_frame = function(me)
    local speed = DART_SPEED * math.max(0, 1 - me:time_in_state() / DART_FOR)
    me:velocity(me.side * speed * math.cos(math.rad(me.way)), speed * math.sin(math.rad(me.way)))
    if me:time_in_state() >= DART_FOR + RESTS_FOR then return "drift" end
  end,
}

-- Its flame streams behind it when it darts
local COPIES = {states = {dart = 1}, pictures = {dart = "flame"}, solid = 26, weak = 6}
