-- The two small balls of lightning on the spikes at the Bugbear's sides: only to be seen, and there as long as it makes the one at its tail
enemy.values.lit = false

sparks = function(me, on)
  if on == me.lit then return end
  me.lit = on
  for i = 1, 2 do
    if on then
      me:part_move("spark", i, i == 1 and -SPIKE_X or SPIKE_X, -SPIKE_UP)
      me:part_play("spark", i, "spark")
    end
    me:part_show("spark", i, on)
  end
end
