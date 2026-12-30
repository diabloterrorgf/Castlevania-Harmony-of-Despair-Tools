-- Rises from the ground, staggers straight ahead, and sinks into the ground again
-- It never turns while it walks: get behind it. While it climbs out it is an easy target. It comes up again near where it went down.
local enemy = hod.enemy("enemy")

enemy.values = {laps = 0, lap = 0}
enemy.first = "rise"

enemy.states.rise = {
  on_enter = function(me)
    me:stop()
    me:show()
    me:face("player")
    show(me, "rises")
    me.laps = me:random_int(LAPS, LAPS + LAPS_MORE - 1)
  end,
  each_frame = function(me)
    if me:time_in_state() >= RISES_FOR then return "stagger" end
  end,
}

enemy.states.stagger = {                              -- one step after the other, each fast in its middle
  on_enter = function(me)
    show(me, "stagger")
    me.laps = me.laps - 1
  end,
  each_frame = function(me)
    if me:wall_ahead() or me:ledge_ahead() then
      me:stop()
      return "sink"
    end
    local quick = me:hard_mode() and 2 or 1
    local t = me:time_in_state() * quick
    local part = t < STEP_FOR and t / STEP_FOR or math.min(1, (t - STEP_FOR) / SMALL_STEP_FOR)      -- a long step, then a short one
    me:walk_forward(math.max(0, quick * STAGGER_SPEED * math.sin(math.pi * part)))
    if t >= LAP then return me.laps > 0 and "stagger" or "sink" end
  end,
}

enemy.states.sink = {
  on_enter = function(me)
    me:stop()
    show(me, "sink")
  end,
  each_frame = function(me)
    if me:time_in_state() >= RISES_FOR then return "under" end
  end,
}

enemy.states.under = {
  on_enter = function(me) me:hide() end,
  each_frame = function(me)
    if me:time_in_state() >= COMES_BACK then return "rise" end
  end,
}
