-- Fleaman (nirus): its own think, states 0-4 below (docs/research/ai_copies/nirus.md). Its hops: a table of 9 (x, y)
-- speeds in px/s, index 0-2 right, 3-5 straight up, 6-8 left, each small / medium / big:
-- (30, -100) (100, -300) (150, -450); its own gravity 1500 px/s each second, at most 700 px/s down.
-- Speeds in px/s (the script divides by 60).
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("nirus")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {vy0 = 0, up_only = false, half = 0, g = 0, vx0 = 0, i = 0, again = false, shown = 0}

local function sign(x) return x > 0 and 1 or x < 0 and -1 or 0 end  -- 1, -1 or 0

enemy.states.start = function(me)       -- state 0: by its placement's "Start"
  if me:setting("Start") == 1 then
    return "dormant"
  end
  if me:setting("Start") == 2 then
    me.vy0 = 0
    return "drop"
  end
  me.up_only = true
  return "pick"
end

enemy.states.dormant = function(me)     -- state 1: idle animations 7 and 6 by turns, until a player is in its box
  me:velocity(0, 0)
  if me:time_in_state() == 0 or math.floor(me:time_in_state() * 2) ~= me.half then
    me.half = math.floor(me:time_in_state() * 2)
    if me.half % 2 == 0 then
      me:play("idle")
    else
      me:play("idle_2")
    end
  end
  if me:was_hit() or me:has_player() and math.abs(me:dx("player")) < 200 and math.abs(me:dy("player")) < 200 then
    me.up_only = false
    return "pick"
  end
end

enemy.states.drop = function(me)        -- state 3: falls until it lands, then hops on the spot
  me.g = 0
  me.vx0 = 0
  me.up_only = true
  return "air"
end

enemy.states.pick = function(me)        -- at each landing (states 2 and 4): its next hop
  if me.up_only then                    -- state 2: straight up only; a player in its box (or a blow) starts the real hops
    if me:was_hit() or me:has_player() and math.abs(me:dx("player")) < 200 and math.abs(me:dy("player")) < 200 then
      me.up_only = false
    end
  end
  if me.up_only then
    me.i = me:random_int(3, 5)
  else
    me:sound("SE_EN_NOMI_JUMP")
    me.i = me:random_int(0, 8)
    if not me:hard_mode() and me:random_int(0, 2) == 0 then
      me.i = me:random_int(3, 5)        -- on Normal 1 in 3 straight up
    end
    if me:random_int(0, 2) == 0 then
      me:face("player")                 -- its body turns to the player's side, whichever way it hops
    end
  end
  me.again = false
  return "table"
end

enemy.states.table = function(me)       -- its table entry i -> its hop speeds
  local size = me.i % 3
  local side = math.floor(me.i / 3)     -- 0 right, 1 up, 2 left
  me.vx0 = 30
  me.vy0 = -100
  if size == 1 then
    me.vx0 = 100
    me.vy0 = -300
  end
  if size == 2 then
    me.vx0 = 150
    me.vy0 = -450
  end
  if side == 1 then
    me.vx0 = 0
  end
  if side == 2 then
    me.vx0 = 0 - me.vx0
  end
  if not me.up_only and not me.again then
    me.again = true
    if me:random_int(0, 39) == 0 then
      me.vx0 = 0 - me.vx0               -- 1 hop in 40 reversed
    end
    -- it never hops toward another room (the copy can tell only once it is outside its own): picked again
    if me.vx0 ~= 0 and me:room() ~= me:room("home") and sign(me.vx0) ~= sign(me:dx("home")) then
      if me.vx0 > 0 then
        me.i = me:random_int(3, 8)
      else
        me.i = me:random_int(0, 5)
      end
      return "table"
    end
  end
  me.g = 0
  return "air"
end

enemy.states.air = function(me)         -- its own gravity, at most 700 px/s; animation 8 rising, 10 falling fast, else 9
  if me:time_in_state() > 0 and me:on_ground() and me.vy0 + me.g >= 0 then
    me:velocity(0, 0)
    return "pick"
  end
  me.g = me.g + 1500 * me:frame_time()
  local v = math.min(700, me.vy0 + me.g)
  local a = 9
  if me.vy0 < -100 and v < 0 then
    a = 8
  end
  if me.vy0 < -100 and v > 20 then
    a = 10
  end
  if a ~= me.shown or me:time_in_state() == 0 then
    me.shown = a
    me:play(a)
  end
  me:velocity(me.vx0, v)
end
