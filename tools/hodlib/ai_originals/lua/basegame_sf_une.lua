-- Une (sf_une): its own think, states 0-3 below (docs/research/ai_copies/sf_une.md). Its death is always its own
-- (both pictures fade out over 0.5 s).
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("sf_une")
enemy.first = "bud"

enemy.states.bud = function(me)         -- state 0: a bud; its touch box is off until it sprouts
  me:stop()
  me:harmless(true)
  -- its box: 128 px across, 64 px up or down; then the player in its room, or else no wall between them
  if me:has_player() and math.abs(me:dx("player")) < 128 and math.abs(me:dy("player")) < 64 then
    if me:room("player") == me:room() or me:sees_player() then
      return "sprout"
    end
  end
  if me:was_hit() then                  -- its hurt call sets its sprout flag: a blow wakes it too
    return "sprout"
  end
end

enemy.states.sprout = {                 -- state 1: its sound, the plant shown, animation 0, its touch on
  on_enter = function(me)
    me:sound("SE_EN_UNE_HAERU")
    me:harmless(false)
    me:play("sprout")
  end,
  each_frame = function(me)             -- state 2: when animation 0 ends, animation 1 (looped)
    if me:animation_done() then
      me:play("grown")
      return "grown"
    end
  end,
}

enemy.states.grown = function(me)       -- state 3: nothing more
  me:stop()
end
