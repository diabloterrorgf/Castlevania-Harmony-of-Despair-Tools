-- It jumps forward and strikes the ground: rocks break out, one after the other, away from it.
-- They need its floor: none at a wall or an edge right before it, and one at the most while something stands between you and it.
enemy.states.attack = {
  on_enter = function(me)
    me:play("swing")
    me.made = 0
  end,
  each_frame = function(me)
    local t = me:time_in_state()
    local dash = t - DASH_AFTER
    local speed = dash >= 0 and not me:ledge_ahead() and math.max(0, DASH_SPEED - DASH_SLOWER * math.floor(dash * 60) / 60) or 0
    me:velocity(me.side * speed, me:vy())
    if t >= SHOT_AFTER + me.made * ROCK_EVERY and me.made < 8 then
      local ahead = ROCK_AHEAD + me.made * ROCK_GAP
      local room = me.side < 0 and -me:room_left() or me:room_right()
      if room == 0 then room = ahead + 1 end         -- (this place of the level belongs to no room)
      local ends = me:wall_ahead() or me:ledge_ahead() or me.made > 0 and not me:sees_player()
      if ahead < room and not ends then
        me:shoot(me.made == 0 and "rock" or "rock 1", {speed = 0, x = ahead, y = 0})
        me.made = me.made + 1
      else
        me.made = 8                                  -- its floor or the room ends: no more
      end
    end
    if t >= ATTACK_FOR then return "march" end
  end,
}
