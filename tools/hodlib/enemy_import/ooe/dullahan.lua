-- Lurches forward two steps at a time, and swings its flail when you stand close before it
-- It swings only every second time, but the lunge is long: jump over it, or keep a step more away.
local enemy = hod.enemy("enemy")

enemy.values = {away = 0}
enemy.first = "choose"

local function steps(me, from, lasts)                -- how fast it goes in a step that began then: quick at first, then none
  local t = me:time_in_state() - from + 0.001
  if t < 0 or t > lasts then return 0 end
  return STEP_SPEED * math.cos(math.pi / 2 * t / lasts)
end

local function go(me, speed)
  if me:wall_ahead() or me:ledge_ahead() then me.away = TURNS_BACK end             -- (it goes off for a while, or it would turn to you and back again and again)
  local free = way_on(me)
  if speed <= 1 or not free then me:stop() else me:walk_forward(speed) end
end

local function room_behind(me)                       -- is there floor, and no wall, behind it? (it can only look ahead)
  me:turn()
  local free = not me:wall_ahead() and not me:ledge_ahead()
  me:turn()
  return free
end

enemy.states.choose = function(me)
  me:stop()
  if me.away > 0 then me.away = me.away - 1 else me:face("player") end
  if me:facing_player() and math.abs(me:dx("player")) <= SWINGS_AT and math.abs(me:dy("player") + 20) <= SWINGS_AT and me:chance(50) then return "swing" end
  return "walk"
end

enemy.states.walk = {
  on_enter = function(me) show(me, "walk") end,
  each_frame = function(me)
    go(me, math.max(steps(me, STEP_1, STEP_1_FOR), steps(me, STEP_2, STEP_2_FOR)))
    if me:time_in_state() >= WALK_FOR then return "choose" end
  end,
}

enemy.states.swing = {
  on_enter = function(me) show(me, "swing") end,
  each_frame = function(me)
    local t = me:time_in_state() + 0.001
    if t >= LUNGE_AT and t < LUNGE_TO and not me:wall_ahead() and not me:ledge_ahead() then me:walk_forward(LUNGE_SPEED * LUNGE_KEEPS ^ ((t - LUNGE_AT) * 60))
    elseif t >= BACK_AT and t < BACK_AT + me:frame_time() and room_behind(me) then me:velocity((me:facing_player() == (me:dx("player") > 0) and -1 or 1) * LUNGE_SPEED, me:vy())
    else me:stop() end
    if t >= SWORD_AT and t < SWORD_TO then me:attack_box(44, -13, 66, SWORD_LOW) end   -- (a little lower than its picture: it hits the smallest too)
    if t >= SWING_FOR then return "choose" end
  end,
}
