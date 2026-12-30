-- Walks up and down
-- The simplest enemy: it walks, and turns around at walls and ledges.
local enemy = hod.enemy("enemy")

enemy.states.walk = function(me)
  me:patrol(40)                 -- 40 pixels a second
  -- me:play("walk") would play its animation "walk": once, when a state begins (see "Notices you and chases")
end
