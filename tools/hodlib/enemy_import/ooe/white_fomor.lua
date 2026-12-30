local TAIL = 5

enemy.states.cast = {
  on_enter = function(me) me.step, me.sent = 0, 0 end,
  each_frame = function(me)
    local t = me:time_in_state()
    if t < RAISES_FOR then runs_out(me) else me:velocity(0, 0) end
    if me.sent == 0 and t >= RAISES_FOR + SIGN_FOR + SPELL_AFTER then
      me.sent = 1
      local right = me:facing_player() == (me:dx("player") > 0)                -- (which way it curves is fixed to the screen, so there are two)
      local side = right and "right" or "left"
      local flight = {speed = SPELL_SPEED, angle = SPELL_ANGLE, x = SPELL_X, y = -SPELL_Y}
      me:shoot("spell " .. side, flight)
      for n = 1, TAIL do                         -- (its tail: paler and paler lights that hurt nobody and fly the same way a moment later)
        me:shoot_later("tail " .. n .. " " .. side, (3 * n - 2) / 60, flight)
      end
      me:sound(SPELL_SOUND)
    end
    if shows(me, {{"raise", RAISES_FOR}, {"draw", SIGN_FOR}, {"send", SENDS_FOR}, {"lower", LOWERS_FOR}}) then return "glide" end
  end,
}
