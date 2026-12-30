-- Flies, dives at you, flies back up
-- It hangs in the air, dives when you come near, and returns to its place.
local enemy = hod.enemy("enemy")

enemy.first = "hang"

enemy.states.hang = {
  on_enter = function(me)               -- once, when this state begins
    me:gravity(false)                   -- it does not fall
    me:hover()
  end,
  each_frame = function(me)             -- then again and again
    me:face("player")
    if me:distance("player") < 180 and me:time_in_state() > 1 then
      return "dive"
    end
  end,
}

enemy.states.dive = function(me)
  me:fly_toward("player", 150)
  if me:time_in_state() > 1.2 or me:distance("player") < 20 then
    return "back"
  end
end

enemy.states.back = function(me)
  me:go_home(90)
  if me:distance("home") < 8 then
    return "hang"
  end
end
