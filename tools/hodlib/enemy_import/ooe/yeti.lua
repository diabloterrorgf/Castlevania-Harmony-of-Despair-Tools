-- A shy one: strolls about, and as soon as it sees you it jumps away and is gone
-- It stands there startled for half a second: hit it then. After a while it is back at its place.
local enemy = hod.enemy("enemy")

enemy.values = {rise = 0, back = false}
enemy.first = "stroll"

enemy.states.stroll = {
  on_enter = function(me)
    if me.back then
      me.back = false
      me:teleport_home()
    end
    me:gravity(true)
    me:walls(true)
    me:show()
    me:opacity(100)
    me:scale(1)
    me:harmless(false)
    me:face("player")
    show(me, "stroll")
  end,
  each_frame = function(me)
    if me:was_hit() or math.abs(me:dx("player")) <= SEES and math.abs(me:dy("player") + 20) <= SEES_UP then return "startled" end
    me:patrol(STROLL_SPEED)
  end,
}

enemy.states.startled = {
  on_enter = function(me)
    me:stop()
    show(me, "startled")
    me:sound("SAR_EN_YETI_EX")
  end,
  each_frame = function(me)
    if me:time_in_state() >= STARES_FOR then return "crouch" end
  end,
}

enemy.states.crouch = {
  on_enter = function(me) show(me, "crouch") end,
  each_frame = function(me)
    if me:time_in_state() >= CROUCHES_FOR then return "leap" end
  end,
}

enemy.states.leap = {                                 -- into the distance: it gets smaller and fainter
  on_enter = function(me)
    show(me, "leap")
    me:gravity(false)
    me:walls(false)
    me:harmless(true)
    me.rise = LEAPS_UP
  end,
  each_frame = function(me)
    local t = me:time_in_state()
    me.rise = me.rise - FALLS * me:frame_time()
    me:velocity(0, -me.rise)
    me:scale(1 - SHRINKS * t)
    me:opacity(100 * math.max(0, 1 - t / FADES_FOR))
    if t >= FADES_FOR then return "gone" end
  end,
}

enemy.states.gone = {
  on_enter = function(me)
    me:hide()
    me:velocity(0, 0)
  end,
  each_frame = function(me)
    if me:time_in_state() < COMES_BACK then return end
    me.back = true
    return "stroll"
  end,
}
