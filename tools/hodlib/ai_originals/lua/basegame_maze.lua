-- Aliorumnas (maze): its own AI, written down (docs/research/ai_copies/maze.md). Its think 0x82332338; state
-- obj+0xF470, sub-state obj+0xF494. It flies (no collision of its own). Its animations play on its SECOND sprite, which
-- `anim` can't reach: left out. No `velocity` here: its own code moves it, and its wind-up must reach its point.
-- Its death is always its own (a sound and its voice, its parts fading out).
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("maze")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {p1 = 0, p2 = 0, p3 = 0}

local function randint(me, a, b)   -- a whole number from a up to b, never b
  return b > a and math.floor(me:random(a, b)) or math.floor(a)
end

enemy.states.start = function(me)       -- state 0: a random phase for its float wave, then state 1
  me.p1 = me:setting("Special 1")       -- its three parts, as its placement gives them ("Special 1 / 2 / 3")
  me.p2 = me:setting("Special 2")
  me.p3 = me:setting("Special 3")
  return "float"
end

-- state 1: floats round its anchor in a wave: its own code does that beside this script
enemy.states.float = function(me)
  if me:every(1) then                   -- at each cycle's end of its animation it faces a player in its room within 200 px
    if me:has_player() and me:distance("player") < 200 and me:room("player") == me:room() then
      me:face("player")
    end
  end
  -- each frame RandInt(0, 80) == 0, with a player in front within 200 px and in its room: an attack, its part picked
  -- at random among those it still has (0x82334698; none: it casts)
  if me:has_player() and me:distance("player") < 200 and me:facing_player() and me:room("player") == me:room()
      and me:random_int(0, 79) == 0 then
    local part = 0
    local left = me.p1 + me.p2 + me.p3
    if left > 0 then
      local k = randint(me, 0, left)
      if me.p1 ~= 0 then
        if k == 0 then
          part = 1
        end
        k = k - 1
      end
      if me.p2 ~= 0 and part == 0 then
        if k == 0 then
          part = 2
        end
        k = k - 1
      end
      if me.p3 ~= 0 and part == 0 then
        part = 3
      end
    end
    if part == 1 then
      me:own_attack(1)                  -- sends its part 1 (its own code places, shows and sends it; refused once it has sent it)
      me.p1 = 0
    elseif part == 2 then
      me:own_attack(2)
      me.p2 = 0
    elseif part == 3 then
      me:own_attack(3)
      me.p3 = 0
    else
      me:own_attack(4)                  -- its cast: faces the player, animations 1, 2, 3 on its own body
    end
    return "attack_wait"
  end
end

enemy.states.attack_wait = function(me)  -- its own code runs the attack (its wind-up, sending, casting); about 3.5 s
  me:wait(3.5)
  return "float"
end
