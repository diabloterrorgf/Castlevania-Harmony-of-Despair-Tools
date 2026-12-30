-- Keeps its distance and shoots arrows: one from the shoulder, one from the knee
-- Jump the low one, duck the high one. It backs away when you come close, but not over an edge. Where it can't go it shoots both, first the low one.
local enemy = hod.enemy("enemy")

enemy.values = {way = 1, side = -1, gone = 0}
enemy.first = "choose"

local function away(me)
  return math.abs(me:dx("player"))
end

local function can_step(me, way)                     -- is there floor, and no wall, where it wants to go? (it can only look ahead)
  if way < 0 then me:turn() end
  local free = not me:wall_ahead() and not me:ledge_ahead()
  if way < 0 then me:turn() end
  return free
end

enemy.states.choose = function(me)
  me:stop()
  me:face("player")
  if me:dx("player") ~= 0 then me.side = me:dx("player") > 0 and 1 or -1 end     -- the way it looks: 1 right, -1 left
  me.way = away(me) <= TOO_NEAR and -1 or away(me) > TOO_FAR and 1 or 0
  if me.way ~= 0 then return can_step(me, me.way) and "step" or "shoot_both" end
  if me:chance(50) then return "shoot_high" end
  return "shoot_low"
end

enemy.states.step = {                                -- whole rounds of its steps, until the distance is right
  on_enter = function(me) show(me, "walk") end,
  each_frame = function(me)
    if not can_step(me, me.way) then return "choose" end
    me:velocity(me.side * me.way * WALK_SPEED, me:vy())          -- backwards too, its bow still on you
    if me:time_in_state() >= LAP then
      if me.way > 0 and away(me) <= GOOD or me.way < 0 and away(me) > GOOD then return "choose" end
      return "step"
    end
  end,
}

local function shoots(picture, lasts, arrows)        -- it draws its bow, lets its arrows go and draws the next one. arrows: {{when, how high}, ...}
  return {
    on_enter = function(me)
      me:stop()
      show(me, picture)
      me.gone = 0
    end,
    each_frame = function(me)
      local t = me:time_in_state()
      local arrow = arrows[me.gone + 1]
      if arrow and t >= arrow[1] then
        me.gone = me.gone + 1
        me:shoot("arrow", {speed = me:hard_mode() and ARROW_SPEED_HARD or ARROW_SPEED, angle = 0, x = ARROW_X, y = -arrow[2]})
      end
      if t >= lasts then return "choose" end
    end,
  }
end

enemy.states.shoot_high = shoots("high", HIGH_FOR, {{HIGH_AFTER, HIGH_Y}})
enemy.states.shoot_low = shoots("low", LOW_FOR, {{LOW_AFTER, LOW_Y}})
enemy.states.shoot_both = shoots("both", BOTH_FOR, {{BOTH_LOW_AFTER, LOW_Y}, {BOTH_HIGH_AFTER, HIGH_Y}})
