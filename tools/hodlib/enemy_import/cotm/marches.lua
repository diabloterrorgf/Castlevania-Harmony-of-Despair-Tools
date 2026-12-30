-- Marches towards you with heavy steps, stops at each footfall, and attacks after a few
-- It comes from any distance, but it never leaves its floor. While it stands on a foot it looks where you are now.
local enemy = hod.enemy("enemy")

enemy.values = {side = -1, made = 0, throws = 0}
enemy.first = "march"

local function look_for_you(me)
  me.side = me:dx("player") < 0 and -1 or 1
end

enemy.states.march = {
  on_enter = function(me)
    look_for_you(me)
    me:play("walk")
  end,
  each_frame = function(me)
    local beat = MARCH_STAND + MARCH_GO
    local t = me:time_in_state() - MARCH_FIRST       -- from the first footfall on
    if t >= (MARCH_STEPS - 1) * beat then
      me:stop()
      return "attack"
    elseif t >= 0 and t % beat < MARCH_STAND then
      me:stop()
      look_for_you(me)
    else
      me:face(me.side < 0 and "left" or "right")
      if me:wall_ahead() or me:ledge_ahead() then me:stop() else me:walk_forward(WALK_SPEED) end      -- (at a wall or an edge it marches on the spot)
    end
  end,
}
