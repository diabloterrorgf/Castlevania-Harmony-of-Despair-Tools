-- Shuffles along in small slow steps and hurls a great rock at the place where you stand
-- The rock flies in an arc and lands where you were: just walk on. It turns round slowly, so get behind it.
local enemy = hod.enemy("enemy")

enemy.values = {thrown = false}
enemy.first = "choose"

enemy.states.choose = function(me)
  me:stop()
  if not me:facing_player() then return "turn" end
  local y = me:dy("player") + 20
  if math.abs(me:dx("player")) <= SEES and y >= -SEES and y <= SEES and me:chance(me:hard_mode() and 75 or 50) then return "throw" end
  return "shuffle"
end

enemy.states.shuffle = {
  on_enter = function(me) show(me, "shuffle") end,
  each_frame = function(me)                          -- slower and slower until it stands
    local t = me:time_in_state()
    if t >= SHUFFLE_FOR then return "choose" end
    if me:wall_ahead() or me:ledge_ahead() then me:stop() else me:walk_forward(SHUFFLE_SPEED * math.cos(math.pi / 2 * math.min(1, t / SLOWS_FOR))) end
  end,
}

enemy.states.turn = {
  on_enter = function(me) show(me, "turn") end,
  each_frame = function(me)
    if me:time_in_state() < TURN_FOR then return end
    me:turn()
    show(me, "shuffle")                              -- (or its last picture of turning would be seen the other way round)
    return "choose"
  end,
}

enemy.states.throw = {
  on_enter = function(me)
    show(me, "throw")
    me.thrown = false
  end,
  each_frame = function(me)
    if me:time_in_state() >= ROCK_AFTER and not me.thrown then
      me.thrown = true
      local ahead, up = math.abs(me:dx("player")) / ROCK_THERE, ROCK_RISE        -- it is there after that long, however far you are
      if not me:facing_player() then ahead = -ahead end
      me:shoot(ROCK, {speed = math.sqrt(ahead * ahead + up * up), angle = math.deg(math.atan(up, ahead)), x = -ROCK_X, y = -ROCK_Y})
    end
    if me:time_in_state() >= THROW_FOR + THROW_RESTS then return "choose" end
  end,
}
