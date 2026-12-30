-- Walks up to you, steps in and slashes, then waits for its next chance
-- After a slash it stands still: hit it then. It slashes again at once if you stay close. At a wall or an edge it walks off for a while.
local enemy = hod.enemy("enemy")

enemy.values = {pause = 0, shut = false}
enemy.first = "watch"

local function close(me)
  return math.abs(me:dx("player")) < SLASHES_AT
end

enemy.states.watch = {
  on_enter = function(me)
    me:stop()
    show(me, "stand")
    me.pause = me:random(WATCH_LEAST, WATCH_MOST)
  end,
  each_frame = function(me)
    me:face("player")
    if close(me) then return "slash" end
    if me:time_in_state() >= me.pause then return "come" end
  end,
}

enemy.states.come = {
  on_enter = function(me) show(me, "walk") end,
  each_frame = function(me)
    me:face("player")
    if close(me) then return "slash" end
    if me:wall_ahead() or me:ledge_ahead() then
      me:stop()                                      -- (on another PC of an online game it would walk on until the news is there)
      return "walk_off"
    end
    me:walk_forward(WALK_SPEED)
  end,
}

enemy.states.walk_off = {
  on_enter = function(me)
    me:turn()
    show(me, "walk")
    me.shut = false
    me.pause = me:random(OFF_LEAST, OFF_MOST)
  end,
  each_frame = function(me)
    if way_on(me) then me:walk_forward(WALK_SPEED)
    elseif not me.shut then                          -- no way at all, as on a single block: it stands
      me.shut = true
      show(me, "stand")
    end
    if me:time_in_state() >= me.pause then return "come" end
  end,
}

enemy.states.slash = {
  on_enter = function(me) show(me, "slash") end,
  each_frame = function(me)                          -- it steps in while it lifts its sword, never over an edge
    if me:time_in_state() < STEPS_IN and not me:wall_ahead() and not me:ledge_ahead() then me:walk_forward(WALK_SPEED) else me:stop() end
    if me:time_in_state() >= SLASH_FOR then return "watch" end
  end,
}
