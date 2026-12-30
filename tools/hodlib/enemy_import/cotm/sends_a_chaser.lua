-- It swings its weapon and sends out something that stops in the air, waits, and then comes after you.
enemy.states.attack = {
  on_enter = function(me)
    me:play("swing")
    me.made = 0
  end,
  each_frame = function(me)
    if me.made == 0 and me:time_in_state() >= SHOT_AFTER then
      me.made = 1
      me:shoot(CHASER, {speed = SHOT_SPEED, angle = SHOT_ANGLE, x = HAND_X, y = HAND_Y})
    end
    if me:time_in_state() >= ATTACK_FOR then return "march" end
  end,
}
