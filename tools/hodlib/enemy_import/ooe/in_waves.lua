-- Flies straight across the room in waves, up and down
-- It never aims at you: let it pass over you or under you, or strike it down. Once it is far past you it turns round and comes back at your height.
local enemy = hod.enemy("enemy")

enemy.values = {side = -1, speed = 0, bend = 0, wave = 0, clock = 0, climbs = 0, up = true, back = false, rises = 0, rise_from = 0}
enemy.first = "fly"

local function look(me)                               -- turns to you, and keeps which way that is: 1 right, -1 left
  local x = me:dx("player")
  me:face("player")
  if x ~= 0 then me.side = x > 0 and 1 or -1 end
end

local function comes_back(me)                          -- how fast it climbs or sinks to your height after it turned round, beside its flight; 0 when it is there
  if me.rises == 0 then return 0 end
  local step = math.max(-BACK_SPEED, math.min(BACK_SPEED, me.rise_from)) * me:frame_time()
  if math.abs(step) >= math.abs(me.rises) then step = me.rises end
  me.rises = me.rises - step
  return step / me:frame_time()
end

enemy.states.fly = {
  on_enter = function(me)
    me:gravity(false)
    me:walls(false)
    show(me, RISING)
    look(me)
    me.speed = FLY_SPEED + me:random(-FLY_VARIES, FLY_VARIES)
    me.bend = BEND + me:random(-BEND_VARIES, BEND_VARIES)
    me.wave = WAVE + me:random(-WAVE_VARIES, WAVE_VARIES)
    me.clock, me.climbs, me.up = me.wave / 2, 0, true             -- it starts at the lowest point of its wave
    me.rises = me.back and me:dy("player") + 20 or 0  -- (come back from far past you: to your height, bit by bit)
    me.rise_from, me.back = me.rises, false
  end,
  each_frame = function(me)
    local dt = me:frame_time()
    me.climbs = me.climbs + me.bend * dt             -- above 0: upwards
    me:velocity(me.side * me.speed, comes_back(me) - me.climbs)
    if RISING ~= SINKING and me.up ~= (me.climbs >= 0) then
      me.up = not me.up
      show(me, me.up and RISING or SINKING)
    end
    me.clock = me.clock + dt
    if me.clock >= me.wave then me.clock, me.bend = 0, -me.bend end
    if math.abs(me:dx("player")) > FAR_PAST and not me:facing_player() then
      me.back = true
      return "fly"
    end
  end,
}
