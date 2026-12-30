-- A head on a pillar that stays where it is and spits straight ahead
-- It opens its mouth long before it spits. It hardly ever turns round: get behind it. Several can be put on one another, 24 pixels apart.
local enemy = hod.enemy("enemy")

enemy.values = {step = 0, spat = false}
enemy.first = "watch"

enemy.states.watch = {                                -- once its picture has gone round it may do something at any moment
  on_enter = function(me)
    me:gravity(false)
    me:hover()
    show(me, "watch")
  end,
  each_frame = function(me)
    if me:time_in_state() < WATCHES_FOR then return end
    local ticks = 60 * me:frame_time()
    if not me:facing_player() and me:chance(TURNS * ticks) then return "turn" end
    local hard, y = me:hard_mode(), me:dy("player") + 20
    if me:chance((hard and SPITS_HARD or SPITS) * ticks) and math.abs(me:dx("player")) <= (hard and SEES_HARD or SEES) and y >= -SEES_UP and y <= SEES_DOWN then return "spit" end
  end,
}

enemy.states.turn = {
  on_enter = function(me) show(me, "turn") end,
  each_frame = function(me)
    if me:time_in_state() < TURNS_FOR then return end
    me:turn()
    show(me, "watch")
    return "watch"
  end,
}

local function spits(me)
  me.spat = true
  me:shoot("spit", {speed = me:hard_mode() and SPIT_SPEED + SPIT_MORE or SPIT_SPEED, x = SPIT_X, y = -SPIT_Y})
end

enemy.states.spit = {
  on_enter = function(me)
    me.spat = false
    show(me, "gulp")
  end,
  each_frame = function(me)
    local t = me:time_in_state()
    if t >= SPIT_FOR then return "close" end
    if not me.spat and t >= SPITS_AFTER then spits(me) end
  end,
}

enemy.states.close = {
  on_enter = function(me)
    show(me, "close")
    if not me.spat then spits(me) end                 -- (the Bone Pillar spits just as it begins to close its mouth)
  end,
  each_frame = function(me)
    if me:time_in_state() >= CLOSES_FOR then return "watch" end
  end,
}
