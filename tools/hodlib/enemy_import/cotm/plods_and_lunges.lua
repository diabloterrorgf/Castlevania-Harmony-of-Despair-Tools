-- Plods towards you and lunges when you are in reach
-- It is slow to turn: only every few seconds does it look where you are. Get behind it.
local enemy = hod.enemy("enemy")

enemy.values = {face_in = 0, look = 0}
enemy.first = "wake"

local function look_at_you(me)
  me:face("player")
  me.face_in = me:random(FACE_MIN, FACE_MAX)
end

local function go_on(me)                             -- one slow step; at a wall or an edge back, and a while longer until it looks for you
  local goes, turned = way_on(me)
  if turned then me.face_in = me.face_in + WALL_FACE end
  if goes then me:walk_forward(WALK_SPEED) end
end

local function in_reach(me)                          -- in front of it, and near (your feet are 20 pixels below your middle)
  return me:facing_player() and math.abs(me:dx("player")) <= REACH_X and math.abs(me:dy("player") + 20 + 16) <= REACH_Y      -- (it measures from 16 pixels higher)
end

enemy.states.wake = function(me)
  look_at_you(me)
  return "walk"
end

enemy.states.walk = {
  on_enter = function(me) me:play("walk") end,
  each_frame = function(me)
    go_on(me)
    me.look, me.face_in = me.look - me:frame_time(), me.face_in - me:frame_time()
    if me.look <= 0 then
      me.look = LOOK
      if in_reach(me) then return "lunge" end
    end
    if me.face_in <= 0 then look_at_you(me) end
  end,
}

enemy.states.lunge = {
  on_enter = function(me)
    me:stop()
    me:play("lunge")
  end,
  each_frame = function(me)
    local t = me:time_in_state()
    if t >= LUNGE_FROM and t < LUNGE_TO and not me:ledge_ahead() then me:walk_forward(LUNGE_SPEED) else me:stop() end
    if t >= ATTACK_FOR then return "walk" end
  end,
}
