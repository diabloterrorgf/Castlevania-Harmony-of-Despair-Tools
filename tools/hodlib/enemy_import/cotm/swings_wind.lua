-- It swings its weapon, and a gust of wind stands before it for a moment.
enemy.states.attack = {
  on_enter = function(me)
    me:play("swing")
    me.made = 0
  end,
  each_frame = function(me)
    if me.made == 0 and me:time_in_state() >= SHOT_AFTER then
      me.made = 1
      me:shoot("wind", {speed = 0, x = 0, y = 0})
    end
    if me:time_in_state() >= ATTACK_FOR then return "march" end
  end,
}
