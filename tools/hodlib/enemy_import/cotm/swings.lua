-- It swings its weapon; that is all of its attack.
enemy.states.attack = {
  on_enter = function(me) me:play("swing") end,
  each_frame = function(me)
    if me:time_in_state() >= ATTACK_FOR then return "march" end
  end,
}
