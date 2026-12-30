-- Appears when you come near, unfolds, and drifts slowly at your head. After a while she stops and screams
-- Near her it hurts for two seconds then: strike her down before it, or keep your distance.
local enemy = hod.enemy("enemy")

enemy.values = {x = 0, y = 0, at_x = 0, at_y = 0, clock = 0, rest = 0, turning = false, step = 0, flames = 0}
enemy.first = "unseen"

local function hard(me, normal, on_hard)
  return me:hard_mode() and on_hard or normal
end

local function sway(me, wide, high)                   -- where she hangs: a small figure of eight around her place
  local dt, turn = me:frame_time(), 2 * math.pi / SWAY_LAP
  me.clock = me.clock + dt
  local x, y = wide * math.sin(turn * me.clock), high * math.cos(2 * turn * me.clock)
  me:velocity((x - me.at_x) / dt, (y - me.at_y) / dt)
  me.at_x, me.at_y = x, y
end

local function alone(me)                             -- nobody within about a screen of it: then it hangs still, and comes no farther through the walls
  if math.abs(me:dx("player")) <= 384 and math.abs(me:dy("player") + 20) <= 240 and me:distance("player") < 1000 then return false end
  me:velocity(0, 0)
  return true
end

enemy.states.unseen = {
  on_enter = function(me)
    me:gravity(false)
    me:walls(false)
    show(me, "wait")
    me:face("player")
    me:hide()
  end,
  each_frame = function(me)
    sway(me, SWAY_X, SWAY_Y)
    if math.sqrt(me:dx("player") ^ 2 + (me:dy("player") + 20 - CHEST) ^ 2) <= hard(me, NEAR, NEAR_HARD) then return "appear" end
  end,
}

enemy.states.appear = {
  on_enter = function(me)
    me:opacity(0)
    me:show()
    me:sound(APPEARS)
  end,
  each_frame = function(me)
    sway(me, SWAY_X, SWAY_Y)
    me:opacity(100 * math.min(1, me:time_in_state() / hard(me, FADE_FOR, FADE_HARD)))
    if me:time_in_state() >= hard(me, FADE_FOR, FADE_HARD) then
      me:opacity(100)
      return "settle"
    end
  end,
}

enemy.states.settle = {                               -- her swaying dies down
  on_enter = function(me) end,
  each_frame = function(me)
    local left = 1 - me:time_in_state() / hard(me, SETTLE_FOR, SETTLE_HARD)
    if left <= 0 then return "unfold" end
    sway(me, SWAY_X * left, SWAY_Y * left)
  end,
}

enemy.states.unfold = {
  on_enter = function(me)
    me:stop()
    show(me, "unfold")
  end,
  each_frame = function(me)
    if me:time_in_state() >= hard(me, UNFOLD_FOR, UNFOLD_FOR / 2) then return "drift" end
  end,
}

enemy.states.drift = {
  on_enter = function(me)
    show(me, "fly")
    me.x, me.y, me.turning = 0, 0, false
    me.rest = me:random(hard(me, REST_LEAST, REST_LEAST_HARD), hard(me, REST_MOST, REST_MOST_HARD))
  end,
  each_frame = function(me)
    if alone(me) then return end
    local dt, x, y = me:frame_time(), me:dx("player"), me:dy("player") + 20 - HEAD
    local far = math.sqrt(x * x + y * y)
    if far > 0 then me.x, me.y = me.x + x / far * PULL * dt, me.y + y / far * PULL * dt end
    local fast = math.sqrt(me.x ^ 2 + me.y ^ 2)
    if fast > FLY_SPEED then me.x, me.y = me.x / fast * FLY_SPEED, me.y / fast * FLY_SPEED end
    me:velocity(me.x, me.y)
    if me.turning then                                -- she takes her time to turn round
      if me:time_in_state() - me.clock < TURN_FOR then return end
      me.turning = false
      show(me, "fly")
      me:turn()
    elseif not me:facing_player() then
      me.turning, me.clock = true, me:time_in_state()
      show(me, "turn")
    elseif far > SCREAMS_FROM and far < hard(me, SCREAMS_AT, SCREAMS_AT_HARD) then
      me.rest = me.rest - dt
      if me.rest <= 0 then return "scream" end
    end
  end,
}

enemy.states.scream = {                               -- she draws breath, screams, and calms down: by one clock, so no frame is lost
  on_enter = function(me)
    me:stop()
    show(me, "breathe")
    me.step, me.flames = 1, 0
  end,
  each_frame = function(me)
    local t = me:time_in_state() + 0.001
    if me.step == 1 and t >= BREATHE_FOR then
      me.step = 2
      show(me, "cry")
      if CRY ~= "" then me:sound(CRY) end
      if RING ~= "" then me:shoot(RING, {speed = 0, angle = 0, x = 0, y = 0}) end   -- the rings around her
    elseif me.step == 2 and t >= BREATHE_FOR + SCREAM_FOR then
      me.step = 3
      show(me, "calm")
    elseif t >= BREATHE_FOR + SCREAM_FOR + CALM_FOR then
      return "drift"
    end
    if FLAME ~= "" and me.step == 2 and t >= BREATHE_FOR + me.flames * FLAME_EACH then        -- flames light up around her, then they fly
      me.flames = me.flames + 1
      me:sound(FLAME_SOUND)
      local way, far = math.rad(me:random(0, 360)), me:random(FLAME_NEAR, FLAME_FAR)
      local x, y = me:random(-FLAME_ASIDE, FLAME_ASIDE), me:random(0, FLAME_UP)           -- (one that flies behind her looks the other way: its tail trails it)
      me:shoot_later(x < 0 and FLAME .. " back" or FLAME, FLAME_AFTER, {speed = math.sqrt(x * x + y * y), angle = math.deg(math.atan(y, x)), x = far * math.cos(way), y = far * math.sin(way) - FLAME_HIGHER})
    end
  end,
}
