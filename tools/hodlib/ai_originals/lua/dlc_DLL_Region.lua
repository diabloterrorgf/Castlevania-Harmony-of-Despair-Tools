-- Legion (DLL_Region): its own AI, written down (docs/research/ai_copies/DLL_Region.md). Think 0x8BF12548; bodies
-- 0x8BF144B0; attack cycle 0x8BF12D78 (+17756), attack +17760: 0 spin 0x8BF139D0, 1 laser ring 0x8BF13BC8, 2/3 laser
-- 0x8BF13F90, 4 fire stream 0x8BF13DC0, 5 bodies 0x8BF140F0; its death is its own.
-- Its 9 shell pieces (bit mask +17604, 511 = all) are its own: no sensor for them, so side_open stays 0 (the piece
-- toward the player is broken) and all_gone (all 9 broken) becomes 1 only below half HP, when it sheds every piece.
-- It bobs all the time (5 px/s up and down, 45 degrees a second); every state below keeps the bob going.
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("DLL_Region")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {
  side_open = false, all_gone = false, w = 0, alt = 0, phase = 0, hit_t = 0, body_t = 0, pair = 0, period = 0, a = 0,
  k = 0,
}

enemy.states.start = {
  on_enter = function(me)
    me:gravity(false)
    me:walls(false)
    me.side_open = false
    me.all_gone = false
    me.w = 5000
    me.alt = 0
    me.phase = 0
    me.hit_t = 0
    me.body_t = 0
    me.pair = 0
    me.period = 0.6                     -- its bodies' period (0.4 s on Hard)
    if me:hard_mode() then
      me.period = 0.4
    end
  end,
  each_frame = function(me)             -- before anyone is in its room: only the bodies
    me.phase = me.phase + 45 * me:frame_time()
    me:velocity(0, 5 * math.sin(math.rad(me.phase)))
    if me:was_hit() or me:room("player") == me:room() then
      return "engage"
    end
    me.body_t = me.body_t + me:frame_time()
    if me.body_t >= me.period then
      me.body_t = 0
      me:shoot("legion body", {speed = 0, angle = 0})
    end
  end,
}

enemy.states.engage = function(me)      -- 3 s between attacks (2 s with all pieces gone), the bodies meanwhile
  me.phase = me.phase + 45 * me:frame_time()
  me:velocity(0, 5 * math.sin(math.rad(me.phase)))
  me:face("player")
  if me:was_hit() then                  -- bodies twice as often for 1.5 s after a hit
    me.hit_t = 1.5
  end
  me.hit_t = me.hit_t - me:frame_time()
  if me:hp_percent() < 50 then          -- below half HP it sheds all 9 pieces at once (its core part broken)
    me.all_gone = true
  end
  if not me.all_gone then
    me.body_t = me.body_t + me:frame_time()
    if me.hit_t > 0 and me.body_t >= me.period / 2 or me.body_t >= me.period then
      me.body_t = 0
      me:shoot("legion body", {speed = 0, angle = 0})
    end
  end
  if me:time_in_state() >= 3 or me.all_gone and me:time_in_state() >= 2 then
    return "pick"
  end
end

enemy.states.pick = {                   -- the octant the player is in, as a shot angle (0x8BF13908)
  on_enter = function(me)
    me.a = 0
    if me:dy("player") < 0 - math.abs(me:dx("player")) * 0.414 then
      me.a = 45
    end
    if me:dy("player") < 0 - math.abs(me:dx("player")) * 2.414 then
      me.a = 90
    end
    if me:dy("player") > math.abs(me:dx("player")) * 0.414 then
      me.a = -45
    end
    if me:dy("player") > math.abs(me:dx("player")) * 2.414 then
      me.a = -90
    end
    me:face("player")
    me.k = 0
    if me.all_gone then
      return "pick_all"
    end
    if not me.side_open then
      return "body_attack"
    end
    me.alt = 1 - me.alt
    if me.alt == 1 then
      return "laser"
    end
  end,
  each_frame = function(me)             -- 1 s, then 2 s of fire every 0.05 s (here at most 8 a second) with its sound every 0.2 s
    me.phase = me.phase + 45 * me:frame_time()
    me:velocity(0, 5 * math.sin(math.rad(me.phase)))
    if me:time_in_state() >= 1 then
      if me:every(0.125) then
        -- (its fire starts at the piece toward the player, 10 px out along the angle, and its bodies at a random
        -- point of its ring: no `from` can say those)
        me:shoot("legion fire", {speed = 280.2, angle = me.a})
      end
      if me:every(0.2) then
        me:sound("SE_EN_ARUTIBA_FIRE_BLAST")
      end
    end
    if me:time_in_state() >= 3 then
      return "engage"
    end
  end,
}

-- 0x8BF12F98: below 50 % HP (any HP on Hard) the spin by its weight, else ring / laser
enemy.states.pick_all = function(me)
  if me:hp_percent() < 50 or me:hard_mode() then
    if me:random_int(0, 9999) < me.w then
      me.w = math.max(0, me.w - 1000)
      return "spin"
    end
    me.w = math.min(10000, me.w + 1000)
  end
  if me:random_int(0, 29999) < 20000 then
    return "ring"
  end
  return "laser"
end

enemy.states.body_attack = function(me)  -- 2 s, a body every 0.6 s from the piece facing the player (3 in all)
  me.phase = me.phase + 45 * me:frame_time()
  me:velocity(0, 5 * math.sin(math.rad(me.phase)))
  if me:time_in_state() >= 0.6 * (me.k + 1) and me.k < 3 then
    me.k = me.k + 1
    me:shoot("legion body", {speed = 0, angle = me.a})
  end
  if me:time_in_state() >= 2 then
    return "engage"
  end
end

enemy.states.laser = function(me)       -- 1 s, its laser, 1.5 s
  me.phase = me.phase + 45 * me:frame_time()
  me:velocity(0, 5 * math.sin(math.rad(me.phase)))
  if me:time_in_state() >= 1 and me.k == 0 then
    me.k = 1
    me:shoot("legion laser", {speed = 0, angle = me.a, x = 0, y = 0})  -- (lasers start at its position)
  end
  if me:time_in_state() >= 2.5 then
    return "engage"
  end
end

enemy.states.ring = function(me)        -- a laser from each of the 8 octants in turn, every 0.5 s
  me.phase = me.phase + 45 * me:frame_time()
  me:velocity(0, 5 * math.sin(math.rad(me.phase)))
  if me:time_in_state() >= 0.5 * (me.k + 1) then
    me:shoot("legion laser", {speed = 0, angle = -90 - 45 * me.k, x = 0, y = 0})
    me.k = me.k + 1
  end
  if me.k >= 8 then
    return "engage"
  end
end

-- 1 s, then 4-way fire while it turns up to 30 degrees a second for 4.5 s and back 4.5 s
enemy.states.spin = function(me)
  me.phase = me.phase + 45 * me:frame_time()
  me:velocity(0, 5 * math.sin(math.rad(me.phase)))
  if me:time_in_state() >= 1 then
    local t = me:time_in_state() - 1
    local spin_a
    if t < 4.5 then
      spin_a = 30 * t                   -- (up to 135 degrees, then back)
    else
      spin_a = 135 - 30 * (t - 4.5)
    end
    if me:every(0.25) then              -- (its 4 ways two at a time: at most 8 shots a second)
      me.pair = 1 - me.pair
      me:shoot("legion fire", {speed = 280.2, angle = spin_a + 45 * me.alt + 90 * me.pair})
      me:shoot("legion fire", {speed = 280.2, angle = spin_a + 45 * me.alt + 90 * me.pair + 180})
    end
    if me:every(0.2) then
      me:sound("SE_EN_ARUTIBA_FIRE_BLAST")
    end
  end
  if me:time_in_state() >= 10 then
    me.alt = 1 - me.alt
    return "engage"
  end
end
