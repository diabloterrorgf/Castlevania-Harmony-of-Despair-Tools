-- Walks near its home, comes for you and strikes
-- Far away it goes to and fro. When you are near it turns to you; right in front of it, it strikes with its weapon.
local enemy = hod.enemy("enemy")

enemy.values = {watch = 0, face_in = 0, rest = 0, hunting = false}
enemy.first = "wake"

local function is_near(me, across, up)               -- your feet are 20 pixels below the point where it sees you
  return math.abs(me:dx("player")) <= across and math.abs(me:dy("player") + 20) <= up
end

local function new_watch(me)
  me.watch = me:random(WATCH_MIN, WATCH_MAX)
end

local function walk_on(me)                           -- one frame of walking. true: it couldn't go on and turned back
  me.watch, me.rest = me.watch - me:frame_time(), me.rest - me:frame_time()
  local goes, turned = way_on(me)
  if turned then new_watch(me) end
  if goes then me:walk_forward(WALK_SPEED) end
  return turned
end

local function go_home(me)                           -- you are out of sight
  me:face(me:dx("home") > 0 and "right" or "left")
  return "wander"
end

enemy.states.wake = function(me)                     -- it looks your way, but it takes a while until it comes for you
  me:face("player")
  me:play("walk")
  me.face_in = me:random(FACE_MIN, FACE_MAX)
  new_watch(me)
  return "wander"
end

enemy.states.wander = {                              -- to and fro; now and then it looks for you
  on_enter = function(me) me.hunting = false end,
  each_frame = function(me)
    walk_on(me)
    local touches = me.rest <= 0 and is_near(me, STRIKE_X, STRIKE_Y)
    if touches and me:facing_player() then return "strike" end
    if touches or me.watch <= 0 then
      new_watch(me)
      if touches or is_near(me, SEES_X, SEES_Y) then return "hunt" end
      go_home(me)
    end
  end,
}

enemy.states.hunt = {                                -- after you; at a wall it forgets you for a while
  on_enter = function(me) me.hunting = true end,
  each_frame = function(me)
    if walk_on(me) then return "wander" end
    if me.rest <= 0 and is_near(me, STRIKE_X, STRIKE_Y) and me:facing_player() then return "strike" end
    if me.watch <= 0 then
      new_watch(me)
      if not is_near(me, SEES_X, SEES_Y) then return go_home(me) end
    end
    me.face_in = me.face_in - me:frame_time()
    if me.face_in <= 0 then
      me.face_in = me:random(FACE_MIN, FACE_MAX)
      me:face("player")
    end
  end,
}

enemy.states.strike = {
  on_enter = function(me)
    me:stop()
    me:play("strike")
  end,
  each_frame = function(me)
    if me:animation_done() then
      me.rest = REST
      me:play("walk")
      return me.hunting and "hunt" or "wander"
    end
  end,
}
