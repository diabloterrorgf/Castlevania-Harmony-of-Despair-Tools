-- Turns its back and walks off when you come near, then throws its axe, high or low, and the axe comes back
-- Duck the high one, jump the low one, and mind it on its way home. Between two throws it stands still for a moment.
local enemy = hod.enemy("enemy")

enemy.values = {speed = 0, high = false, flies_high = false, bows = false, thrown = false, axe = 0, clock = 0, from_x = 0, side = -1}
enemy.first = "ready"

local function away(me)
  return math.abs(me:dx("player"))
end

local function throw(me, x, speed, leg, down, angle) -- x: ahead of where it let go; leg: which part of the way; down, angle: how much lower it is by then, and which way it goes
  local here = me.from_x + me:dx("home")             -- (from where it stands now: it may have walked on)
  local y = me.flies_high and -HIGH_Y or -LOW_Y
  local look = me:facing_player() == (me:dx("player") > 0) and 1 or -1
  local ahead = (here + x * me.side) * look
  if math.abs(ahead) > 500 then                      -- somebody has thrown the knight far away meanwhile: a shot can't start there
    me.axe = 0
    return
  end
  speed = speed * me.side * look
  me:shoot((me.flies_high and "axe" or "axe 1") .. leg, {speed = speed, angle = speed < 0 and -(angle or 0) or angle or 0, x = ahead, y = y + (down or 0)})
end

local function axe(me)                               -- the axe on its way: straight out, slower until it stands, and home again
  if me.axe == 0 then return end
  me.clock = me.clock + me:frame_time()
  local far, down = OUT + AXE_SPEED * SLOW_FOR / 2, me.bows and (me.flies_high and BOWS or -BOWS) or 0           -- (in a bow: the high one comes home lower, the low one higher)
  if me.axe == 1 and me.clock >= OUT_FOR then
    me.axe = 2
    throw(me, OUT, AXE_SPEED, me.bows and " bow" or " slow", 0, -math.deg(math.atan(0.7 * down, far - OUT)))
  elseif me.axe == 2 and me.clock >= OUT_FOR + SLOW_FOR + (me.bows and 0 or HANGS_FOR) then
    me.axe = 0
    throw(me, far, -AXE_SPEED, " home", 0.7 * down, -math.deg(math.atan(0.3 * down, far)))
  end
end

local function next_move(me)
  if away(me) > WALKS_AT and away(me) <= THROWS_AT and math.abs(me:dy("player") + 20) <= SAME_HEIGHT then return "throw" end
  return "walk"
end

enemy.states.ready = function(me)
  if me:chance(50) then return "walk" end
  return "throw"
end

enemy.states.walk = {                                -- to you when you are far, from you when you are near
  on_enter = function(me)
    me:face("player")
    me.speed = me:random(COMES, COMES + VARIES)
    if away(me) <= WALKS_AT and math.abs(me:dy("player") + 20) <= SAME_HEIGHT then
      me:turn()
      if me:wall_ahead() or me:ledge_ahead() then me:turn()
      else me.speed = me:random(GOES, GOES + VARIES) end
    end
    show(me, "walk")
  end,
  each_frame = function(me)
    axe(me)
    local t = me:time_in_state() + 0.001
    if (t < STEP_1 or t >= STEP_2 and t < STEP_3 or t >= STEP_4) and not me:wall_ahead() and not me:ledge_ahead() then me:walk_forward(me.speed) else me:stop() end
    if t >= WALK_FOR then return "throw" end
  end,
}

enemy.states.throw = {
  on_enter = function(me)
    me:stop()
    me:face("player")
    me.high, me.thrown = me:chance(50), false
    show(me, me.high and "throw_high" or "throw_low")
  end,
  each_frame = function(me)
    axe(me)
    local t = me:time_in_state()
    if t >= (me.high and HIGH_AFTER or LOW_AFTER) and not me.thrown then
      me.thrown, me.axe, me.clock, me.flies_high = true, 1, 0, me.high
      me.bows = me:hard_mode() and me:chance(50)
      me.side = me:facing_player() == (me:dx("player") > 0) and 1 or -1
      me.from_x = me.side * (me.high and HIGH_X or LOW_X) - me:dx("home")
      throw(me, 0, AXE_SPEED, "")
    end
    if t >= (me.high and HIGH_FOR or LOW_FOR) then return "stand" end
  end,
}

enemy.states.stand = {
  on_enter = function(me) show(me, "stand") end,
  each_frame = function(me)
    axe(me)
    if me:time_in_state() >= STAND_FOR then return next_move(me) end
  end,
}
