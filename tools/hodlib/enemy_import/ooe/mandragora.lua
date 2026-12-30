-- A root in the ground: when you are near it pulls itself out and screams
-- Its scream reaches far, but it takes three seconds to come. Strike it as soon as its leaves are out, or be away from it by then.
local enemy = hod.enemy("enemy")

enemy.values = {step = 0, screamed = false}
enemy.first = "asleep"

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

enemy.states.asleep = {
  on_enter = function(me)
    me:stop()
    me:show()
    show(me, "asleep")
    me:face("player")
  end,
  each_frame = function(me)
    if math.abs(me:dx("player")) <= WAKES and math.abs(me:dy("player") + 20) <= WAKES_UP then return "awake" end
  end,
}

enemy.states.awake = {
  on_enter = function(me) me.step = 0 end,
  each_frame = function(me)
    if shows(me, {{"sprout", SPROUTS_FOR}, {"leaves", WAITS_FOR}, {"climb", CLIMBS_FOR}, {"breathe", BREATHES_FOR}, {"mouth", MOUTH_FOR}}) then return "gone" end
  end,
}

enemy.states.gone = {                                 -- it screams and slips back into the ground, and there it can't be hit
  on_enter = function(me)
    me:sound("SAR_EN_MANDRA_OUT")
    me:shoot("scream", {speed = 0, y = -SCREAM_UP})
    me:shoot("scream 1", {speed = 0, y = -SCREAM_UP})
    me:hide()
  end,
  each_frame = function(me)
    if me:time_in_state() >= COMES_BACK then return "asleep" end
  end,
}
