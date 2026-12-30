-- Astarte (asyu): her own AI, written down (docs/research/ai_copies/asyu.md). Her think runs one state function at a
-- time (+0xF420); its idle, wake, intro, ready/pick, pause, turn and walk are the states below. Her charm, her whirlwind
-- and her back leap are her own code (attack own 1 / 2 / 3: their objects, the player she holds, her afterimages); her
-- sleeve swipe is written out. Her death is always her own (a voice, her body breaking up, a wall-break sound, a 3 s
-- fade). Her voices and sounds are asked for by name, so the script plays none. Animation numbers are her first
-- picture's; her second picture plays the next number with it.
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("asyu")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {last = 0, from_idle = false, far = false, behind = false, walking = false, atk = 0, walked = 0}

local function sign(x) return x > 0 and 1 or x < 0 and -1 or 0 end  -- 1, -1 or 0

enemy.states.start = {                  -- her start (0x82262378 / 0x82262450): waits for her two extra parts, then idles
  on_enter = function(me)
    me:velocity(0, 0)
    me.last = 0                         -- her last attack (+0xF430)
    me.from_idle = false
  end,
  -- 0x822624B8 (online state 0): animation 6 until her target is in the room of the floor under her (game-tested: no floor
  -- there, or another room's, and she never wakes)
  each_frame = function(me)
    me:play("wait")
    me:velocity(0, 0)
    if me:has_player() and me:room("player") == me:room() then
      me.from_idle = true
      return "pause"                    -- (1 s still, her idle picture kept, then the intro)
    end
  end,
}

enemy.states.intro = function(me)       -- 0x822625D0 (state 1): animation 8; the boss music starts (the game's own call)
  me:play("intro")
  me:velocity(0, 0)
  me:wait(1.05)
  return "ready"
end

enemy.states.ready = function(me)       -- 0x822626C8 (state 2): animation 10; picks at once while her target is in her room
  me:play("stand")
  me:velocity(0, 0)
  if not me:has_player() or me:room("player") ~= me:room() then
    return
  end
  me.far = false
  me.behind = not me:facing_player()
  me.walking = false
  -- her charm: 30 %, never twice in a row (she needs a player she can
  if me.last ~= 6 and me:random_int(0, 99) < 30 then
    me.atk = 6                          -- charm in her room: not held, not changed into something else)
  else
    local r = me:random_int(0, 2)
    if r == 0 then
      me.atk = 9                        -- whirlwind...
      if me.last == 9 then
        me.atk = 8                      -- ...or the sleeve swipe after a whirlwind
      end
    elseif r == 1 then
      me.atk = 8                        -- sleeve swipe...
      if me.last == 8 then
        me.atk = 7                      -- ...or the back leap
      end
    else
      me.atk = 7                        -- back leap...
      if me.last == 7 then
        me.atk = 9                      -- ...or the whirlwind
      end
    end
    local reach = 50                    -- she walks first when the player is farther across than this
    if me.atk == 8 then
      reach = 40
    end
    if me.atk == 9 then
      reach = 180
    end
    me.far = math.abs(me:dx("player")) > reach
  end
  me.last = me.atk
  return "pause"
end

-- 0x82262798 (state 3): stands 1 s (animation 10, or her idle picture before the intro)
enemy.states.pause = function(me)
  if not me.from_idle then
    me:play("stand")
  end
  me:velocity(0, 0)
  me:wait(1)
  if me.from_idle then
    me.from_idle = false
    return "intro"
  end
  if me.behind then
    return "turn"
  end
  if me.far then
    return "walk"
  end
  return "attack"
end

enemy.states.turn = function(me)        -- 0x82262A30 (state 5): animation 14 for 0.56 s, then she faces the other way
  me:play("turn")
  me:velocity(0, 0)
  me:wait(0.56)
  me:play("stand")
  me:turn()
  me.behind = false
  if me.walking or me.far then
    return "walk"
  end
  return "attack"
end

-- 0x82262878 (state 4): animation 12, 64 px/s ahead for 0.5-1.5 s (rolled on each entry)
enemy.states.walk = function(me)
  me:play("walk")
  if not me.walking then                -- (its timer starts again unless she comes back from a turn)
    me.walked = 0
  end
  me.walking = true
  local length = me:random(0.5, 1.5)
  while me.walked < length do
    local ahead = 1
    if me:has_player() and not me:facing_player() then
      ahead = -1
    end
    me:velocity(sign(me:dx("player")) * ahead * 64, 0)
    -- her 16 px probe ahead: a wall or no floor turns her, and she walks on
    if me:wall_ahead() or me:ledge_ahead() then
      me:velocity(0, 0)
      return "turn"
    end
    me.walked = me.walked + me:frame_time()
    me:wait(0)
  end
  me:velocity(0, 0)
  me.walking = false
  me.far = false
  return "attack"
end

enemy.states.attack = function(me)
  if me.atk == 6 then
    return "charm"
  end
  if me.atk == 7 then
    return "leap"
  end
  if me.atk == 8 then
    return "sleeve"
  end
  return "whirlwind"
end

enemy.states.charm = function(me)       -- state 6 (0x82262B50...): her own charm: the kiss, its heart, the hold
  me:velocity(0, 0)
  me:own_attack(1)
  me:wait(5.7)                          -- (5.7 s when the heart misses; a caught player adds her laugh and her follow-up)
  return "ready"
end

enemy.states.leap = function(me)        -- state 7 (0x82263F08...): her own back leap with her afterimages
  me:velocity(0, 0)
  me:own_attack(3)
  me:wait(3.2)
  return "ready"
end

enemy.states.whirlwind = function(me)   -- state 9 (0x82264BE0...): her own whirlwind, 60 px ahead of her
  me:velocity(0, 0)
  me:own_attack(2)
  me:wait(1.5)
  return "ready"
end

enemy.states.sleeve = function(me)      -- state 8 (0x82264850...): her sleeve swipe, a lunge that brakes from 160 px/s
  me:velocity(0, 0)
  me:play("swipe_wind_up")              -- wind-up 0.67 s
  me:wait(0.67)
  me:attack("swipe")                    -- the swipe (its frames' own hit boxes)
  me:wait(0.36)
  local ahead = 1
  if me:has_player() and not me:facing_player() then
    ahead = -1
  end
  local side = sign(me:dx("player")) * ahead
  if side == 0 then
    side = 1
  end
  local s = 160                         -- 160 px/s, braking 320 px/s each second: 0.5 s, 40 px
  while s > 0 do
    me:velocity(side * s, 0)
    s = s - 320 * me:frame_time()
    me:wait(0)
  end
  me:velocity(0, 0)
  me:play("swipe_recover")              -- recovers 0.47 s
  me:wait(0.47)
  return "ready"
end
