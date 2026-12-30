-- Paces to and fro before you with its long sword, vaults over you, or springs back and comes down on you with a cut
-- Run away and it comes after you. When it has landed from a leap it stands for a moment: strike then, but it answers each hit.
local enemy = hod.enemy("enemy")

enemy.values = {side = -1, rise = 0, level = false, looks = 0, cut = false, before = 0, earlier = 0, clock = 0, moved = 0, still = 0}
enemy.first = "pace"

local function side(me)                              -- the way it looks: 1 right, -1 left
  return me:facing_player() == (me:dx("player") > 0) and 1 or -1
end

local function watches(me)                           -- now and then it turns to you; and it notices when you once stood as high as it does
  me.looks = me.looks + me:frame_time()
  if me.looks > LOOKS_EACH then
    me.looks = 0
    me:face("player")
  end
  if math.abs(me:dy("player") + 20 - FEET) < SAME_HEIGHT then me.level = true end
end

local function answers(me)                           -- hit it, and it strikes back
  if not me:was_hit() or math.abs(me:dx("player")) > ANSWERS_AT then return end
  if me:chance(33) then return "spring_back" end
  if me:chance(50) then return "hop_back" end
  return "lunge"
end

local function go(me, speed)                         -- (it looks where it goes, or walks backwards below 0; never over an edge)
  if speed < 0 then me:turn() end
  local free = not me:wall_ahead() and not me:ledge_ahead()
  if speed < 0 then me:turn() end
  me:velocity(free and side(me) * speed or 0, me:vy())
end

enemy.states.pace = {
  on_enter = function(me)
    me:gravity(true)                                 -- (online the leap may end here before its own state has seen the floor)
    show(me, "pace")
    me.looks = LOOKS_EACH
  end,
  each_frame = function(me)
    watches(me)
    go(me, PACE_SPEED)
    local answer = answers(me)
    if answer then return answer end
    if me:time_in_state() < PACE_FOR then return end
    if me.level and me:chance(50) then return "spring_back" end
    return "pace_back"
  end,
}

enemy.states.pace_back = {
  on_enter = function(me) show(me, "pace_back") end,
  each_frame = function(me)
    watches(me)
    go(me, -PACE_SPEED)
    local answer = answers(me)
    if answer then return answer end
    if me:time_in_state() < PACE_BACK_FOR then return end
    if me.level and me:chance(50) then return "vault" end
    return "pace"
  end,
}

enemy.states.guard = {                               -- stands and sees what you do: after you when you run, a leap when you come
  on_enter = function(me)
    me:stop()
    show(me, "guard")
    me.looks, me.moved, me.still, me.clock = LOOKS_EACH, 0, 0, 0
    me.before = math.abs(me:dx("player"))
    me.earlier = me.before
  end,
  each_frame = function(me)
    watches(me)
    local answer = answers(me)
    if answer then return answer end
    local x = math.abs(me:dx("player"))
    local way = x - me.earlier                       -- since an eighth to a quarter of a second (farther: above 0); not since the last frame: online your place is new only every 64 ms
    me.clock = me.clock + me:frame_time()
    if me.clock >= 0.125 then me.earlier, me.before, me.clock = me.before, x, 0 end
    if math.abs(way) < 2 then
      me.moved, me.still = 0, me.still + me:frame_time()
      if me.still < GUARDS_FOR then return end
      if me:chance(50) then return "vault" end
      return "pace"
    end
    me.moved, me.still = me.moved + me:frame_time(), 0
    if way > 0 and me.moved >= CHASES_AFTER then return "chase" end
    if way < 0 and me.moved >= LEAPS_AFTER then return "vault" end
  end,
}

enemy.states.chase = {
  on_enter = function(me)
    show(me, "chase")
    me.before = me:dx("player")
  end,
  each_frame = function(me)
    if not me:facing_player() or me:wall_ahead() or me:ledge_ahead() then return "guard" end
    if math.abs(me:dx("player")) <= CUTS_AT then return "cut_low" end
    if me:time_in_state() > GUARDS_FOR and math.abs(me:dx("player")) < math.abs(me.before) - CUTS_AT then return "guard" end
    go(me, CHASE_SPEED)
  end,
}

local function rises(me, speed, rise, picture)       -- off the ground, falling as in its own game
  me.side = side(me)
  me:gravity(false)
  me.rise, me.cut, me.still = rise, false, speed
  show(me, picture)
end

local function lands(me)                             -- flies on; true when it is down again
  me.rise = me.rise - FALL * me:frame_time()
  if me.rise < 0 and me:on_ground() then
    me:gravity(true)
    me:stop()
    return true
  end
  me:velocity(me.side * me.still, -me.rise)
  return false
end

enemy.states.vault = {
  on_enter = function(me) rises(me, VAULT_SPEED, VAULT_RISE, "curl") end,
  each_frame = function(me)
    if lands(me) then return "land" end
    if me.rise <= CUT_RISE and not me.cut then
      me.cut = true
      show(me, "cut")
    end
  end,
}

enemy.states.land = {
  on_enter = function(me)
    me:gravity(true)
    me:stop()
    show(me, "land")
  end,
  each_frame = function(me)
    if me:time_in_state() >= LAND_FOR then return "guard" end
  end,
}

enemy.states.spring_back = {
  on_enter = function(me) rises(me, -SPRING_SPEED, SPRING_RISE, "curl") end,
  each_frame = function(me)
    if lands(me) then return "leap_in" end
  end,
}

enemy.states.leap_in = {
  on_enter = function(me) rises(me, LEAP_SPEED, LEAP_RISE, "leap") end,
  each_frame = function(me)
    if lands(me) then return "pace" end
    if me.rise <= CUT_RISE and not me.cut then
      me.cut = true
      show(me, "cut")
    end
  end,
}

enemy.states.hop_back = {
  on_enter = function(me) rises(me, -HOP_SPEED, SPRING_RISE, "curl") end,
  each_frame = function(me)
    if lands(me) then return "cut_after_hop" end
  end,
}

local function slide(speed, slows, picture)          -- a cut while it slides, slower and slower
  return {
    on_enter = function(me)
      me:gravity(true)
      me:stop()
      show(me, picture)
    end,
    each_frame = function(me)
      local now = speed - slows * me:time_in_state()
      if now <= 0 then return "guard" end
      go(me, now)
    end,
  }
end

enemy.states.cut_low = slide(CUT_LOW_SPEED, CUT_LOW_SLOWS, "cut_low")
enemy.states.cut_after_hop = slide(CUT_HOP_SPEED, CUT_HOP_SLOWS, "cut_low")
enemy.states.lunge = {
  on_enter = function(me)
    me:stop()
    show(me, "lunge")
  end,
  each_frame = function(me)
    local t = me:time_in_state() - LUNGE_AFTER
    if t < 0 then return end
    if LUNGE_SPEED - LUNGE_SLOWS * t <= 0 then return "guard" end
    go(me, LUNGE_SPEED - LUNGE_SLOWS * t)
  end,
}
