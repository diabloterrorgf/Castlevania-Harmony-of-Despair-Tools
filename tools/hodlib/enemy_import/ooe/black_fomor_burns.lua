-- His flame burns on through all he does
enemy.values.chose, enemy.values.kept = "", 0       -- the state he meant to leave, and how long the flame had been out as it began
for name, state in pairs(enemy.states) do
  local begins, frame = state.on_enter, state.each_frame
  state.each_frame = function(me)
    if me.chose == name then me.lit = me.kept end    -- (online the PC that looks on waits for the other's word; none came, so this state goes on)
    me.chose = ""
    burns(me)
    local to = frame(me)
    if to and me.burns and to ~= "sends" then
      me.chose, me.kept = name, me.lit
      me.lit = me.lit + me:time_in_state()
    end
    return to
  end
  if begins then
    state.on_enter = function(me)
      begins(me)
      burns(me)                                      -- (he may have come back somewhere else)
      if me.burns then me.lit = me.lit + me:frame_time() end                     -- (each_frame counts from 0 again: this frame would be lost)
    end
  end
end
