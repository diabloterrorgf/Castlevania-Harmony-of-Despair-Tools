-- Marches at you without a pause
-- It looks where you are only when it has finished its few steps, so it goes on past you before it turns round.
local enemy = hod.enemy("enemy")

enemy.values = {steps = 0}
enemy.first = "march"

enemy.states.march = {
  on_enter = function(me)
    me:face("player")
    show(me, "march")
    me.steps = 0
  end,
  each_frame = function(me)
    if me:wall_ahead() or me:ledge_ahead() then me:stop() else me:walk_forward(MARCH_SPEED) end
    if me.steps < 2 and me:time_in_state() >= (me.steps == 0 and STEP_1 or STEP_2) then      -- its feet clank
      me.steps = me.steps + 1
      me:sound("SAR_EN_AMT26_DM")
    end
    if me:time_in_state() >= STEPS_FOR then return "march" end
  end,
}
