-- A man whom a plant grows over when you come near: then he walks after you and plants a small one now and then where he treads
-- He turns round slowly: jump over him and strike from behind. The small ones stay when he is beaten, so don't let him walk about for long.
local enemy = hod.enemy("enemy")

enemy.values = {side = -1, due = 0, laps = 0}
enemy.first = "man"

local function away(me)                              -- his back is to you
  return me:dx("player") * me.side < 0
end

local function blocked(me) return me:wall_ahead() or me:ledge_ahead() end

local function follows(me)                           -- are you near enough? He sees farther ahead than behind
  local x, y = me:dx("player") * me.side, me:dy("player") + 20
  return x <= SEES and x >= -SEES_BEHIND and y >= -SEES_UP and y <= SEES_DOWN
end

enemy.states.man = {
  on_enter = function(me)
    me:stop()
    me:face("player")
    if me:dx("player") ~= 0 then me.side = me:dx("player") > 0 and 1 or -1 end
    show(me, "man")
  end,
  each_frame = function(me)
    if me:was_hit() or math.abs(me:dx("player")) <= WAKES and math.abs(me:dy("player") + 20) <= WAKES_UP then return "overgrown" end
  end,
}

enemy.states.overgrown = {
  on_enter = function(me) show(me, "overgrown") end,
  each_frame = function(me)
    if me:time_in_state() >= GROWS_FOR then return "stand" end
  end,
}

enemy.states.stand = {
  on_enter = function(me)
    me:stop()
    me:face(me.side > 0 and "right" or "left")
    show(me, "stand")
  end,
  each_frame = function(me)
    if not follows(me) then return end
    if not blocked(me) then return "walk" end        -- (at a wall or an edge he stands, until you are behind him)
    if away(me) then return "turn" end
  end,
}

enemy.states.walk = {
  on_enter = function(me)
    me.due, me.laps = me:random(PLANTS_LEAST, PLANTS_MOST), 1
    show(me, "walk")
  end,
  each_frame = function(me)
    if blocked(me) then
      me:stop()
      return "stand"
    end
    me:walk_forward(WALK_SPEED)
    if me:time_in_state() >= me.due then
      me:let_go("une")
      me.due = me.due + me:random(PLANTS_LEAST, PLANTS_MOST)
    end
    if me:time_in_state() >= me.laps * LAP then      -- after each round of his steps he looks where you are
      me.laps = me.laps + 1
      if not follows(me) then return "stand" end
      if away(me) then return "turn" end
    end
  end,
}

enemy.states.turn = {
  on_enter = function(me)
    me:stop()
    show(me, "turn")
  end,
  each_frame = function(me)
    if me:time_in_state() < TURN_FOR then return end
    me.side = -me.side                               -- (he faces that way as he stands again)
    return "stand"
  end,
}
