-- Fidgets around its own place and gives off a spark when you are near
-- Its short steps always go back to where it was put. The spark stands around its body: keep away while it charges.
local enemy = hod.enemy("enemy")

enemy.values = {side = -1, steps = 0, look = 0, face_in = 0, sparked = false, since = 9, stands = 0}
enemy.first = "wake"

local function sees_you(me)                          -- it only looks now and then, sooner again after it missed you
  me.look = me.look - me:frame_time()
  if me.look > 0 then return false end
  local seen = math.abs(me:dx("player")) <= SEES_X and math.abs(me:dy("player") + 20) <= SEES_Y      -- (your feet: 20 below your middle)
  me.look = me:random(LOOK_MIN, LOOK_MAX) * (seen and 1 or LOOK_AGAIN)
  return seen
end

local function back_home(me)
  me.side = me:dx("home") < 0 and -1 or 1
end

local function edge_there(me)                        -- does the floor end where it goes? (it can only look ahead, and may walk backwards)
  local backwards = me:facing_player() ~= (me:dx("player") * me.side > 0)
  if backwards then me:turn() end
  local edge = me:ledge_ahead()
  if backwards then me:turn() end
  return edge
end

local function fidget(me)                            -- one frame of its short steps; it needn't face the way it goes
  me.steps, me.face_in = me.steps - me:frame_time(), me.face_in - me:frame_time()
  if me.steps <= 0 then
    back_home(me)
    me.steps = me:random(STEPS_MIN, STEPS_MAX)
  end
  me.since, me.stands = me.since + me:frame_time(), me.stands - me:frame_time()
  local speed = me.stands > 0 and 0 or WALK_SPEED
  if speed > 0 and edge_there(me) then
    me.side = -me.side
    if me.since < 0.5 or edge_there(me) then         -- (on a single block or a stair one block deep: no way to go, so it stands for a while)
      speed, me.stands = 0, 1
    end
    me.since = 0
  end
  me:velocity(me.side * speed, me:vy())
  if me.face_in <= 0 then
    me.face_in = me:random(FACE_MIN, FACE_MAX)
    me:face("player")
  end
end

enemy.states.wake = function(me)                    -- its first steps go towards you, and it looks for you at once
  me:face("player")
  me.side = me:dx("player") > 0 and 1 or -1
  me.face_in, me.steps = me:random(FACE_MIN, FACE_MAX), STEPS_FIRST
  return "walk"
end

enemy.states.walk = {
  on_enter = function(me) me:play("walk") end,
  each_frame = function(me)
    fidget(me)
    if sees_you(me) then return "charge" end
  end,
}

enemy.states.charge = {
  on_enter = function(me)
    me:stop()
    me:play("charge")
    me.sparked = false
  end,
  each_frame = function(me)
    if not me.sparked and me:time_in_state() >= SPARK_AFTER then
      me.sparked = true
      me:shoot("bolt", {speed = 0, x = 0, y = 0})
    end
    if me:time_in_state() >= CHARGE_FOR then
      back_home(me)
      return "walk"
    end
  end,
}
