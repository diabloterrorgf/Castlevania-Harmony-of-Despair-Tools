-- Looks like a treasure chest until you stand at it; then it runs at you on its little legs
-- It is fast but clumsy: jump over it when it comes, and strike while it brakes behind you. Every second blow makes it stumble.
local enemy = hod.enemy("enemy")

enemy.values = {speed = 0, blows = 0}
enemy.first = "chest"

local function runs(me)
  if me:wall_ahead() or me:ledge_ahead() then me:stop() else me:walk_forward(me.speed) end
end

local function stumbles(me)                           -- at every second blow
  if not me:was_hit() then return false end
  me.blows = me.blows + 1
  if me.blows < STUMBLES_AT then return false end
  me.blows = 0
  return true
end

enemy.states.chest = {
  on_enter = function(me)
    me:stop()
    show(me, "chest")
  end,
  each_frame = function(me)
    if me:was_hit() or math.abs(me:dx("player")) <= OPENS_AT and math.abs(me:dy("player") + 20) <= OPENS_AT then return "open" end
  end,
}

enemy.states.open = {
  on_enter = function(me) show(me, "open") end,
  each_frame = function(me)
    if me:time_in_state() >= OPENS_FOR then return "run" end
  end,
}

enemy.states.run = {                                  -- right past you
  on_enter = function(me)
    me:face("player")
    show(me, "run")
    me.speed = RUN_SPEED
  end,
  each_frame = function(me)
    if stumbles(me) then return "stumble" end
    runs(me)
    if not me:facing_player() then return "brake" end
  end,
}

enemy.states.brake = {
  each_frame = function(me)
    if stumbles(me) then return "stumble" end
    me.speed = me.speed * SLOWS ^ (60 * me:frame_time())
    runs(me)
    if me.speed < STANDS then return "run" end
  end,
}

enemy.states.stumble = {
  on_enter = function(me) show(me, "stumble") end,
  each_frame = function(me)
    if stumbles(me) then return "stumble" end
    me.speed = me.speed * STUMBLE_SLOWS ^ (60 * me:frame_time())
    runs(me)
    if me:time_in_state() >= STUMBLES_FOR then return "run" end
  end,
}
