-- Shuffles about, keeps its distance and throws something at you
-- It shows its face to you, but walks to and fro as it likes. Now and then it looks whether you are near enough, and throws.
local enemy = hod.enemy("enemy")

enemy.values = {side = -1, steps = 0, look = 0, face_in = 0, was = 1000000, thrown = false}

local function your_feet(me)                         -- how far below it your feet are (you are seen at the middle of your body)
  return me:dy("player") + 20
end

local function edge_there(me)                        -- does the floor end where it goes? (it can only look ahead, and may walk backwards)
  local backwards = me:facing_player() ~= (me:dx("player") * me.side > 0)
  if backwards then me:turn() end
  local edge = me:ledge_ahead()
  if backwards then me:turn() end
  return edge
end

local function shuffle(me)                          -- one frame of walking; it needn't face the way it goes
  local near = math.abs(me:dx("player")) <= KEEP_AWAY
  local closer = me:dx("player") * me.side > 0
  me.steps = me.steps - me:frame_time()
  if me.steps <= 0 then                              -- turns round: long steps to where it wants to be, short ones otherwise
    me.side = -me.side
    if closer == near then me.steps = me:random(STEPS_LONG_MIN, STEPS_LONG_MAX)
    else me.steps = me:random(STEPS_SHORT_MIN, STEPS_SHORT_MAX) end
  end
  local at = me:dx("home")                           -- it hasn't moved: a wall
  if math.abs(at - me.was) < WALK_SPEED * me:frame_time() / 4 then me.side = -me.side end
  me.was = at
  local speed = WALK_SPEED
  if edge_there(me) then
    me.side = -me.side
    if edge_there(me) then speed, me.was = 0, 1000000 end      -- (on a single block: no way to go, so it stands)
  end
  me:velocity(me.side * speed, me:vy())
end

enemy.first = "wake"

enemy.states.wake = function(me)                    -- its first steps go towards you, and it looks for you at once
  me:face("player")
  me.side = me:dx("player") > 0 and 1 or -1
  me.face_in, me.steps = me:random(FACE_MIN, FACE_MAX), STEPS_FIRST
  return "walk"
end

enemy.states.walk = {
  on_enter = function(me)
    me:play("walk")
    me.was = 1000000
  end,
  each_frame = function(me)
    me.face_in = me.face_in - me:frame_time()
    if me.face_in <= 0 then
      me:face("player")
      me.face_in = me:random(FACE_MIN, FACE_MAX)
    end
    shuffle(me)
    me.look = me.look - me:frame_time()
    if me.look <= 0 then
      me.look = me:random(LOOK_MIN, LOOK_MAX)
      if math.abs(me:dx("player")) <= SEES_X and math.abs(your_feet(me)) <= SEES_Y then return "throw" end
      me.look = me.look * LOOK_AGAIN
    end
  end,
}
