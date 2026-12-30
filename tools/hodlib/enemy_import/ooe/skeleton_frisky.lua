-- Prances up to you and leaps right over you, turning over in the air, then comes back the same way
-- It leaps when you are three steps away: walk under it, or hit it when it lands.
local enemy = hod.enemy("enemy")

enemy.values = {side = -1, rise = 0, step = 0}
enemy.first = "prance"

local function gone_past(me)
  return not me:facing_player()
end

enemy.states.prance = {
  on_enter = function(me)
    me:face("player")
    show(me, "prance")
  end,
  each_frame = function(me)
    if gone_past(me) then return "turn" end
    if math.abs(me:dx("player")) < LEAPS_AT or me:ledge_ahead() then return "crouch" end
    if me:wall_ahead() then me:stop() else me:walk_forward(PRANCE_SPEED) end
  end,
}

enemy.states.turn = {
  on_enter = function(me)
    me:stop()
    show(me, "turn")
  end,
  each_frame = function(me)
    if me:time_in_state() >= TURN_FOR then return "prance" end
  end,
}

enemy.states.crouch = {
  on_enter = function(me)
    me:stop()
    show(me, "bend")
    me.side = me:facing_player() == (me:dx("player") > 0) and 1 or -1            -- the way it looks: 1 right, -1 left
  end,
  each_frame = function(me)
    if me:time_in_state() >= BEND_FOR then return "leap" end
  end,
}

enemy.states.leap = {
  on_enter = function(me)
    me:gravity(false)                                -- it falls as in its own game
    show(me, "curl")
    me.rise = LEAP_RISE
  end,
  each_frame = function(me)
    me.rise = me.rise - FALL * me:frame_time()
    me:velocity(me.side * LEAP_SPEED, -me.rise)
    turned(me, me.side * TILTS * me:time_in_state())
    if me.rise < 0 and me:on_ground() then
      me:stop()                                      -- (online it may be a while before the other PC hears of it: it doesn't slide on)
      return "land"
    end
  end,
}

enemy.states.land = {
  on_enter = function(me)
    me:gravity(true)
    turned(me, 0)
    me:stop()
    show(me, "bend")
  end,
  each_frame = function(me)
    if me:time_in_state() < BEND_FOR then return end
    if gone_past(me) then return "turn" end
    return "prance"
  end,
}
