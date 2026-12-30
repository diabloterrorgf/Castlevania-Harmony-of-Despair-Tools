-- (after lizardman.lua) At a middle distance it gathers itself with its hand on the sword, flickers, and shoots forward in one stroke
-- The flicker is your warning: jump as soon as it starts to move.
enemy.values.flickers = false

local come, slash, dash = enemy.states.come.each_frame, enemy.states.slash.each_frame, enemy.states.dash.each_frame

enemy.states.come.each_frame = function(me)
  local next = come(me)
  if next == "come" and away(me) < GATHERS_AT then return "gather" end
  if next == "run" then return "set_off" end
  return next
end

enemy.states.slash.each_frame = function(me)
  local next = slash(me)
  if next == "run" then return "set_off" end
  return next
end

enemy.states.dash.each_frame = function(me)          -- it doesn't wait after it
  if dash(me) == nil then return end
  me:face("player")
  return "come"
end

enemy.states.set_off = {
  on_enter = function(me)
    me:stop()
    show(me, "set_off")
  end,
  each_frame = function(me)
    if me:time_in_state() >= SET_OFF_FOR then return "run" end
  end,
}

enemy.states.gather = {
  on_enter = function(me)
    me:stop()
    show(me, "draw")
    me.flickers = false
  end,
  each_frame = function(me)
    local t = me:time_in_state()
    if t >= GATHER_FOR + FLICKERS_FOR then return "burst" end
    if t >= GATHER_FOR and not me.flickers then
      me.flickers = true
      show(me, "flicker")
    end
  end,
}

enemy.states.burst = {
  on_enter = function(me) show(me, "burst") end,
  each_frame = function(me)
    local t = me:time_in_state()
    go(me, clock(me) < BURST_GOES and BURST_SPEED * (1 - math.sin(math.pi / 2 * clock(me) / BURST_GOES)) or 0)
    if t < BURST_FOR then return end
    me:face("player")
    if away(me) < TOO_NEAR then return "retreat" end
    if away(me) < SLASHES_AT then return "draw" end
    if away(me) > RUNS_AT then return "set_off" end
    return "come"
  end,
}
