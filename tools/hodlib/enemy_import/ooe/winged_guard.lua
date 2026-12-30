-- Flies straight across, rising and sinking in long waves
-- It never aims at you: step out of its wave. Once it is far past you it turns round and comes back at your height.
local enemy = hod.enemy("enemy")

enemy.values = {side = -1, speed = 0, bend = 0, wave = 0, clock = 0, climbs = 0, off = 0, back = 0}
enemy.first = "fly"

local function look(me)                               -- turns to you, and keeps which way that is: 1 right, -1 left
  local x = me:dx("player")
  me:face("player")
  if x ~= 0 then me.side = x > 0 and 1 or -1 end
end

local function comes_back(me)                        -- how fast it climbs or sinks to your height after it turned round, gently, for a second or more
  if me.off == 0 then return 0 end
  local lasts = math.max(1, math.abs(me.off) / 160)
  me.back = me.back + me:frame_time()
  if me.back < lasts then return me.off / lasts * (1 - math.cos(2 * math.pi * me.back / lasts)) end
  me.off = 0
  return 0
end

enemy.states.fly = {
  on_enter = function(me)
    me:gravity(false)
    me:walls(false)
    show(me, "fly")
    look(me)
    me.speed = (FLY_SPEED + me:random(-FLY_VARIES, FLY_VARIES)) * (me:hard_mode() and 1.5 or 1)
    me.bend = BEND + me:random(-BEND_VARIES, BEND_VARIES)
    me.wave = WAVE + me:random(-WAVE_VARIES, WAVE_VARIES)
    me.clock, me.climbs = me.wave / 2, 0             -- it starts at the lowest point of its wave
  end,
  each_frame = function(me)
    local dt = me:frame_time()
    me.climbs = me.climbs + me.bend * dt             -- above 0: upwards
    me:velocity(me.side * me.speed, comes_back(me) - me.climbs)
    me.clock = me.clock + dt
    if me.clock >= me.wave then me.clock, me.bend = 0, -me.bend end
    if math.abs(me:dx("player")) > FAR_PAST and not me:facing_player() then
      me.off, me.back = me:dy("player") + 20, 0
      return "fly"
    end
  end,
}
