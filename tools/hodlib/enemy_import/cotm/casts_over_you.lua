-- Its place is high above you. What it casts hangs in the air for a moment; it is let go all at once, when the cast is over.
local HALF_A_FRAME = 1 / 120                         -- (so that a wait of so many frames ends in the frame meant)
local spells                                         -- what it can cast: function(me, which one of it, seconds until it is let go)
local let_go                                         -- and what else happens then, if anything

spot = function(me) return me:dx("player"), your_feet(me) + SPOT_Y end

enemy.states.cast = function(me)
  me:velocity(0, 0)
  me:play("cast")
  me:wait(CAST_FIRST - HALF_A_FRAME)
  for k = 1, CAST_COUNT do
    spells[me.spell](me, k, (CAST_COUNT - k) * CAST_EACH + CAST_REST)
    me:wait((k < CAST_COUNT and CAST_EACH or CAST_REST) - HALF_A_FRAME)
  end
  if let_go then let_go(me) end
  me:play("let_go")
  me:wait(LET_GO_FOR)
  me.spell = me:random_int(1, #spells)
  return "hover"
end

