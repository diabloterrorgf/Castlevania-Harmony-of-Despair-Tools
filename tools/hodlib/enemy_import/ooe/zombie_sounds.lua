
-- Its sounds: one as it begins to climb out, one as it begins to sink
do
  local rise, sink = enemy.states.rise.on_enter, enemy.states.sink.on_enter
  enemy.states.rise.on_enter = function(me)
    rise(me)
    if me.waits_over ~= false then me:sound("SAR_EN_ZONBI_APPER") end       -- (not while it still waits for a player)
  end
  enemy.states.sink.on_enter = function(me)
    sink(me)
    me:sound("SAR_EN_ZONBI_FADE")
  end
end
