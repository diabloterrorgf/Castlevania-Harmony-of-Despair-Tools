-- Scuttles past you, spins round and comes back
-- It never stops. Hit it while it spins, or jump over it. At a wall or an edge it runs back a stretch before it looks for you again.
local enemy = hod.enemy("enemy")

enemy.values = {off = 0}
enemy.first = "run"

local function run(me)
  me.off = math.max(0, me.off - me:frame_time())
  if me:wall_ahead() or me:ledge_ahead() then me.off = 2 end          -- (seconds in which it doesn't spin round: you may stand beyond)
  if way_on(me) then me:walk_forward(me:hard_mode() and RUN_SPEED * 1.5 or RUN_SPEED) end
end

enemy.states.run = {
  on_enter = function(me) show(me, "run") end,
  each_frame = function(me)
    run(me)
    local x = math.abs(me:dx("player"))
    if me.off == 0 and x > PAST_YOU and x > math.abs(me:dy("player") + 20) and not me:facing_player() then return "spin" end     -- not while you are high above it
  end,
}

enemy.states.spin = {                                -- it already runs the other way while it spins
  on_enter = function(me)
    me:turn()
    show(me, "spin")
  end,
  each_frame = function(me)
    run(me)
    if me:time_in_state() >= SPIN_FOR then return "run" end
  end,
}
