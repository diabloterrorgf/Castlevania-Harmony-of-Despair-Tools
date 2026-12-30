-- Walks up to you step by step, lunges and stamps: stones fly up in front of it
-- It only looks where you are between two steps. After the stamp it stands still for a moment.
local enemy = hod.enemy("enemy")

enemy.values = {thrown = 0, clock = 0}
enemy.first = "walk"

local function how_far(me)                           -- in a straight line to your feet (you are seen at the middle of your body)
  local x, y = me:dx("player"), me:dy("player") + 20
  return math.sqrt(x * x + y * y)
end

enemy.states.walk = {
  on_enter = function(me)
    me:face("player")
    me:play("walk")
    me.clock = 0
  end,
  each_frame = function(me)
    me.clock = me.clock + me:frame_time()
    if me.clock >= STEP_FOR then                     -- the step is done: stamp, or look where you are and take the next
      me.clock = me.clock - STEP_FOR
      if me:facing_player() and how_far(me) <= REACH then return "stamp" end
      me:face("player")
    end
    if me.clock < GO_FOR and not me:wall_ahead() and not me:ledge_ahead() then me:walk_forward(WALK_SPEED) else me:stop() end
  end,
}

enemy.states.stamp = {
  on_enter = function(me)
    me:stop()
    me:play("stamp")
    me.thrown = 0
  end,
  each_frame = function(me)
    local t = me:time_in_state()
    if t >= LUNGE_FROM and t < LUNGE_TO and not me:wall_ahead() and not me:ledge_ahead() then me:walk_forward(LUNGE_SPEED) else me:stop() end
    if me.thrown < STONES and t >= STONES_AFTER then -- one stone each frame, each its own way
      me.thrown = me.thrown + 1
      local fast, rise = me:random(FAST_MIN, FAST_MAX), me:random(RISE_MIN, RISE_MAX)
      me:shoot("stone", {speed = math.sqrt(fast * fast + rise * rise), angle = math.deg(math.atan(rise, fast)), x = HOOF_X, y = 0})
    end
    if t >= STAMP_FOR + WAIT_FOR then return "rise" end
  end,
}

enemy.states.rise = function(me)
  me:play("rise")
  me:wait(RISE_FOR)
  return "walk"
end
