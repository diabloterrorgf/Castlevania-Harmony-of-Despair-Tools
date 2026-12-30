-- A big fruit that circles above you, faster and slower. Suddenly it opens and jumps at your head
-- It aims when its mouth is open: step aside as it jumps. If it catches you it chews and hurts until you walk away: a blow alone doesn't free you.
local enemy = hod.enemy("enemy")

enemy.values = {x = 0, y = 0, clock = 0, busy = 0, turning = 0, to_x = 0, to_y = 0, at_x = 0, at_y = 0}
enemy.first = "start"

local function go(me, x, y)                           -- to this place, counted from where the state began
  local dt = me:frame_time()
  me:velocity((x - me.at_x) / dt, (y - me.at_y) / dt)
  me.at_x, me.at_y = x, y
end

local function alone(me)                             -- nobody within about a screen of it: then it hangs still, and comes no farther through the walls
  if math.abs(me:dx("player")) <= 384 and math.abs(me:dy("player") + 20) <= 240 and me:distance("player") < 1000 then return false end
  me:velocity(0, 0)
  return true
end

enemy.states.start = {
  on_enter = function(me)
    me.clock = me:random(0, FIRST)                    -- each one is somewhere else on its round, its arms too
    arms(me)                                          -- (it has them while it waits for you, too)
  end,
  each_frame = function() return "circle" end,
}

enemy.states.circle = {
  on_enter = function(me)
    me:gravity(false)
    me:walls(false)
    show(me, "fly")
    me.x, me.y, me.busy, me.turning = 0, 0, 0, 0
  end,
  each_frame = function(me)
    arms(me)
    if alone(me) then return end
    local dt, turn = me:frame_time(), 2 * math.pi * me.clock
    local x = me:dx("player") + RING_X * math.cos(turn / RING_LAP)
    local y = me:dy("player") + 20 - ABOVE + RING_Y * math.sin(turn / RING_LAP)
    local far = math.max(1, math.sqrt(x * x + y * y))
    me.x, me.y = me.x + x / far * PULL * dt, me.y + y / far * PULL * dt
    local most = SLOWEST + PULSE * (1 + math.sin(turn / PULSE_LAP))
    local fast = math.sqrt(me.x ^ 2 + me.y ^ 2)
    if fast > most then me.x, me.y = me.x / fast * most, me.y / fast * most end
    me:velocity(me.x, me.y)
    if me:every(LEAVES_EACH) then me:sound("SAR_EN_NOMIN_ARM") end      -- its leaves rustle
    me.clock, me.busy = me.clock + dt, me.busy - dt
    if me.busy <= 0 and me:chance(BLINKS * dt * 60) then me.busy = BLINK_FOR end        -- (while it blinks it doesn't bite)
    if me.turning > 0 then
      me.turning = me.turning - dt
      if me.turning <= 0 then
        me:face("player")
        show(me, "fly")
      end
    elseif not me:facing_player() then
      me.turning = TURN_FOR
      show(me, "turn")
    elseif me.busy <= 0 and math.sqrt(me:dx("player") ^ 2 + (me:dy("player") + 20) ^ 2) < (me:hard_mode() and BITES_AT_HARD or BITES_AT)
        and me:chance((me:hard_mode() and BITES_HARD or BITES) * dt * 60) then
      return "open"
    end
  end,
}

enemy.states.open = {
  on_enter = function(me)
    show(me, "open")
    me:sound("SAR_EN_NOMIN_WASA")
    me.busy = 0
  end,
  each_frame = function(me)
    local dt, t = me:frame_time(), me:time_in_state()
    me.clock = me.clock + dt
    arms(me, function(n)                              -- its arms go limp, the hands last; then it lifts them to jump
      if me.busy > 0 then return ARM_UP * math.sin(math.pi / 2 * math.min(1, (t - me.busy) / WINDS_UP)) end
      return arm_waved(me, n, t) * (0.883 + 0.0078 * (n - 2)) ^ (t * 60)
    end)
    if me.busy == 0 then                              -- it slows down first
      me.x, me.y = me.x * SLOWS ^ (dt * 60), me.y * SLOWS ^ (dt * 60)
      me:velocity(me.x, me.y)
      if me:time_in_state() >= OPEN_LEAST and me.x ^ 2 + me.y ^ 2 < STILL ^ 2 then me.busy = me:time_in_state() end
      return
    end
    me:stop()
    if me:time_in_state() - me.busy >= WINDS_UP then return "jump" end
  end,
}

enemy.states.jump = {
  on_enter = function(me)
    show(me, "gape")
    me.to_x, me.to_y = me:dx("player"), me:dy("player") + 20 - HEAD
    me.at_x, me.at_y = 0, 0
  end,
  each_frame = function(me)
    local way = me:time_in_state() / JUMP_FOR
    me.clock = me.clock + me:frame_time()
    arms(me, function() return ARM_UP * (1 + math.cos(2 * math.pi * math.min(1, way))) / 2 end)        -- (down and up again)
    go(me, me.to_x * math.sin(way * math.pi / 2), me.to_y * way - JUMP_UP * math.sin(way * math.pi))
    if me:dx("player") ^ 2 + (me:dy("player") + 20 - HEAD) ^ 2 < CATCHES ^ 2 then return "chew" end
    if way >= 1 then return "circle" end
  end,
}

enemy.states.chew = {
  on_enter = function(me)
    show(me, "chew")
    me:sound("SAR_EN_NOMIN_CATCH")
    me.to_x, me.to_y = me:dx("player"), me:dy("player") + 20 - HEAD
    me.at_x, me.at_y = 0, 0
  end,
  each_frame = function(me)
    local t = me:time_in_state()
    me.clock = me.clock + me:frame_time()
    arms(me, function() return ARM_UP * math.sin(math.pi / 4 * math.min(1, 2 * t / SEIZE_FOR - 1)) end)      -- (they close around you)
    if t >= SEIZE_FOR and me:every(CHEWS_EACH) then me:sound("SAR_EN_NOMIN_ABSORB") end
    if t < SEIZE_FOR then
      go(me, me.to_x * t / SEIZE_FOR, me.to_y * t / SEIZE_FOR)
    elseif t < SEIZE_FOR + HOLDS_FOR then
      go(me, me.to_x, me.to_y)
    else
      local turn = 2 * math.pi * (t - SEIZE_FOR - HOLDS_FOR) / CHEW_LAP
      go(me, me.to_x - CHEW_X * math.sin(turn), me.to_y - CHEW_Y * math.sin(2 * turn))
    end
    if t >= SEIZE_FOR + HOLDS_FOR + CHEW_FOR or math.abs(me:dx("player")) > LETS_GO then return "circle" end      -- (a blow doesn't free you, as in its own game)
  end,
}
