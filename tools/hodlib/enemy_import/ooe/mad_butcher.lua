-- Laughs at you, then runs at you and slides in with its blades out: one stroke down, one stroke up
-- It can't stop once it slides: jump over it and hit it from behind. When it has lost you it stands and looks about.
local enemy = hod.enemy("enemy")

enemy.values = {stepped = false, laughs = 0}
enemy.first = "lurk"

local function sees(me, ahead, up, down, behind)     -- are you in this box before it? (measured to your feet)
  local x, y = math.abs(me:dx("player")), me:dy("player") + 20
  if not me:facing_player() then x = -x end
  return x <= ahead and x >= -(behind or 0) and y >= -up and y <= down
end

enemy.states.lurk = {
  on_enter = function(me)
    me:stop()
    show(me, "lurk")
  end,
  each_frame = function(me)
    if me:was_hit() or sees(me, WAKES, WAKES_UP, WAKES_UP, WAKES) then return "laugh" end
  end,
}

enemy.states.laugh = {
  on_enter = function(me)
    me:face("player")
    show(me, "laugh")
    me.laughs = 1
  end,
  each_frame = function(me)
    if me:time_in_state() < LAUGH_FOR * me.laughs then return end
    if me.laughs >= LAUGHS then return "run" end
    me.laughs = me.laughs + 1
    show(me, "laugh")
  end,
}

enemy.states.run = {
  on_enter = function(me)
    show(me, "run")
    me.stepped = false
  end,
  each_frame = function(me)
    local late = me:time_in_state() % LAP >= STEP_FOR - 0.001
    if late and not me.stepped then me:face("player") end        -- at the second step of each round it looks where you are
    me.stepped = late
    if way_on(me) then me:walk_forward(RUN_SPEED) end
    local tired = me:time_in_state() > RUNS_FOR and me:chance(STOPS * me:frame_time() * 60)
    if tired or not sees(me, SEES, SEES_UP, SEES_DOWN, SEES_BEHIND) then return "look" end
    if sees(me, STRIKES, STRIKES_UP, STRIKES_DOWN) then return "slide" end
  end,
}

enemy.states.look = {                                -- if you are not there it looks the other way
  on_enter = function(me)
    me:stop()
    show(me, "look")
  end,
  each_frame = function(me)
    if me:time_in_state() < LOOKS_FOR then return end
    if sees(me, SEES, SEES_UP, SEES_UP) then return "run" end
    me:turn()
    return "look"
  end,
}

enemy.states.slide = {
  on_enter = function(me) show(me, "slide") end,
  each_frame = function(me)
    local speed = RUN_SPEED * SLIDE_KEEPS ^ ((me:time_in_state() - me:frame_time()) * 60)
    if me:wall_ahead() or me:ledge_ahead() then me:stop() else me:walk_forward(speed) end
    if speed < SLIDES_TO then return "strike" end
  end,
}

enemy.states.strike = {
  on_enter = function(me)
    me:stop()
    show(me, "strike")
  end,
  each_frame = function(me)
    if me:time_in_state() >= STRIKE_FOR then return "run" end
  end,
}
