-- Hops about and strikes with its long tongue: straight ahead, from the air right at you, or whirling as it leaps
-- Keep to its back. When it lifts its arms, a ring of signs burns around it for two seconds: get away from it then.
local enemy = hod.enemy("enemy")

enemy.values = {side = -1, rise = 0, plan = "", rest = 0, around = false, late = 0, down = 0, step = 0, spin = 0, out = 0}
enemy.first = "wait"

local function looks(me)                              -- keeps the way it looks: 1 right, -1 left
  local x = me:dx("player")
  if x ~= 0 then me.side = me:facing_player() == (x > 0) and 1 or -1 end
end

local function away(me)
  return math.abs(me:dx("player"))
end

local function picture(me, name)                      -- shows it, if it isn't there already
  if me.step ~= name then
    me.step = name
    show(me, name)
  end
end

local function flies(me, ahead, pull)                 -- one frame in the air. true: it is down again
  me.rise = me.rise - (pull or FALLS) * me:frame_time()
  if me.rise < 0 and me:time_in_state() > 0.1 and me:on_ground() then
    me.late = 5 * me:frame_time()                     -- it is down for longer than it knows
    return true
  end
  if me:dy("home") < -LOST then me:teleport_home() end                   -- it fell out of the level
  me:velocity(me:wall_ahead() and ahead > 0 and 0 or me.side * ahead, -me.rise)
end

local function licks(me, down, long)                  -- its tongue hurts all along. down: how steep, in degrees
  if down == 0 then return me:attack_box(0, -THICK, long, THICK) end
  local x, y, half = math.cos(math.rad(down)), math.sin(math.rad(down)), THICK + long / 48
  for i = 1, 8 do                                     -- (the game takes eight boxes a frame)
    local at = long * i / 8
    me:attack_box(at * x - half, at * y - half, at * x + half, at * y + half)
  end
end

local ROOT, ARC, GROWS, BENDS = 5, 6, 84, 1.875       -- its tongue as it whirls, an arc of a circle: pixels from its middle to where it begins, how long it is at first and how much longer it gets; degrees it bends a pixel at the most

local function curls(me)                              -- the same as in its pictures (enemyimport_dragon.py): it hurts all along the arc, on Hard too
  local out = math.sin(math.pi * math.min(31 / 32, me.spin / SPINS / LICKS_FOR))      -- (by its turn, not by this state's time: where another PC decides, the state is older than the picture. 31: the last of its 32 pictures)
  local turn, bend, long = math.rad(me.spin), math.rad(BENDS) * math.max(out, 0.01), ARC + GROWS * out
  local function at(far)
    return ROOT * math.cos(turn) + (math.sin(turn) - math.sin(turn - bend * far)) / bend, ROOT * math.sin(turn) + (math.cos(turn - bend * far) - math.cos(turn)) / bend
  end
  local pieces = math.ceil(long / 13)                 -- (seven at the most: the game takes eight boxes a frame)
  for i = 1, pieces do
    local x, y = at(long * (i - 1) / pieces)
    local u, v = at(long * i / pieces)
    me:attack_box(math.min(x, u) - THICK, math.min(y, v) - THICK, math.max(x, u) + THICK, math.max(y, v) + THICK)
  end
end

local function by_mode(me, name)                      -- on Hard its straight tongue is longer, in its pictures too
  return me:hard_mode() and name .. "_hard" or name
end

local function tongue(me, long)                       -- how far it is out: there and back again. By a time of its own, which starts with its picture: where another PC decides, the state is older than that
  me.out = me.out + me:frame_time()
  return long * (me:hard_mode() and 1.5 or 1) * math.sin(math.pi * math.min(1, me.out / LICKS_FOR))
end

local function next_move(me)                          -- what it does next, by how far off you are
  local far, dice = away(me), me:random(0, 100)
  if far < VERY_NEAR and dice < LICKS then return "lick" end
  if far < VERY_NEAR and dice < LICKS + CRIES then return "cry" end
  if far >= VERY_NEAR and far < NEAR and dice < SPRINGS then return "spring" end
  return far > FAR and "whirl" or "hop"
end

enemy.states.wait = {
  on_enter = function(me)
    me:stop()
    me:face("player")
    show(me, "still")
  end,
  each_frame = function(me)
    if me:was_hit() or away(me) <= WAKES and math.abs(me:dy("player") + 20) <= WAKES_UP then return "hop" end
  end,
}

enemy.states.hop = {
  on_enter = function(me)
    looks(me)
    me:gravity(false)
    turned(me, 0)
    me.rise, me.around = HOP_UP, false
    picture(me, "crouched")
  end,
  each_frame = function(me)
    if me:wall_ahead() and not me.around then         -- (once a hop: between two walls it goes up and down on the spot)
      me.around = true
      me:turn()
      me.side = -me.side
    end
    if flies(me, HOP_AHEAD) then return "stand" end
    if me:time_in_state() > 0.03 then picture(me, me.rise > SLOW and "up" or me.rise > -SLOW and "top" or "down") end
  end,
}

enemy.states.stand = {                                -- down again: it strikes at once, or gets its breath back before it goes on
  on_enter = function(me)
    me:gravity(true)
    turned(me, 0)
    me:stop()
    looks(me)
    me.plan = next_move(me)
    me.rest = LANDS_FOR
    if me.plan == "hop" or me.plan == "whirl" then me.rest = me:random(LANDS_FOR, RESTS_MOST) end
    picture(me, "landed")
    me:sound("SAR_EN_CHUPA_LAND")
  end,
  each_frame = function(me)
    local t = me:time_in_state() + me.late
    if t < LANDS_FOR then return end
    picture(me, "still")
    if not me:facing_player() and me.plan ~= "lick" and me.plan ~= "spring" then return "turn" end      -- (those two turn to you by themselves)
    if t >= me.rest then return me.plan end
  end,
}

enemy.states.turn = {
  on_enter = function(me)
    me:stop()
    picture(me, "turn")
  end,
  each_frame = function(me)
    if me:time_in_state() < TURNS_FOR then return end
    me:turn()
    looks(me)
    picture(me, "still")
    return next_move(me)
  end,
}

enemy.states.lick = {                                 -- its tongue shoots out straight ahead
  on_enter = function(me)
    me:face("player")
    looks(me)
    picture(me, "still")
  end,
  each_frame = function(me)
    if me:time_in_state() >= READY_FOR then return "licks" end
  end,
}

enemy.states.licks = {
  on_enter = function(me)
    me.late, me.out = 3 * me:frame_time(), 0
    picture(me, by_mode(me, "lick"))
    me:sound("SAR_EN_CHUPA_BERO")
  end,
  each_frame = function(me)
    licks(me, 0, tongue(me, SHORT))
    if me.out >= LICKS_FOR then return "stand" end
  end,
}

local function gathers(next)                          -- it lifts its arms, then leaps
  return {
    on_enter = function(me)
      me:stop()
      me:face("player")
      looks(me)
      picture(me, "gather")
    end,
    each_frame = function(me)
      if me:time_in_state() >= GATHERS_FOR then return next .. "_up" end
    end,
  }
end

enemy.states.spring = gathers("spring")

enemy.states.spring_up = {                            -- straight up; near the top it leans towards you
  on_enter = function(me)
    me:gravity(false)
    me.rise, me.down = SPRING_UP, nil
    picture(me, "spring")
  end,
  each_frame = function(me)
    if flies(me, 0) then return "stand" end
    local left = me.rise / FALLS                      -- until it is at the top
    if left <= LEANS_FOR then
      if not me.down then
        me.down = math.deg(math.atan(me:dy("player"), math.max(1, me.side * me:dx("player"))))
        picture(me, "lean")
      end
      turned(me, me.side * me.down * math.sin(math.pi / 2 * math.min(1, 1 - left / LEANS_FOR)))
    end
    if left <= 0 then return "spring_lick" end
  end,
}

enemy.states.spring_lick = {
  on_enter = function(me)
    me.out = 0
    me:velocity(0, 0)
    turned(me, me.side * me.down)
    picture(me, by_mode(me, "long_lick"))
    me:sound("SAR_EN_CHUPA_BERO")
  end,
  each_frame = function(me)
    me:velocity(0, 0)
    licks(me, me.down, tongue(me, LONG))
    if me.out >= HANGS_FOR then return "spring_down" end
  end,
}

enemy.states.spring_down = {                          -- backwards
  on_enter = function(me)
    me.rise = DOWN_UP
    flies(me, -DOWN_BACK)
    picture(me, "lean")
  end,
  each_frame = function(me)
    if flies(me, -DOWN_BACK) then return "stand" end
    local t = math.min(1, me:time_in_state() / LEANS_FOR)
    turned(me, me.side * me.down * (1 - math.sin(t * math.pi / 2)))
    if t >= 1 then picture(me, "down") end
  end,
}

enemy.states.whirl = gathers("whirl")

enemy.states.whirl_up = {
  on_enter = function(me)
    me:gravity(false)
    me.rise = WHIRL_UP
    picture(me, "spring")
  end,
  each_frame = function(me)
    if flies(me, WHIRL_AHEAD) then return "stand" end
    if me.rise <= WHIRLS_AT then return "whirls" end
  end,
}

enemy.states.whirls = {                               -- over and over, its tongue out and curled behind it
  on_enter = function(me)
    me.spin = 0
    flies(me, WHIRL_AHEAD)
    picture(me, "whirl")
  end,
  each_frame = function(me)
    me.spin = me.spin + SPINS * me:frame_time()
    if flies(me, WHIRL_AHEAD) then return "stand" end
    turned(me, me.side * me.spin)
    curls(me)
    if me:time_in_state() >= LICKS_FOR then return "whirl_down" end
  end,
}

enemy.states.whirl_down = {
  on_enter = function(me)
    flies(me, 0)                                      -- (a frame less ahead: it lands late, and must not pass you)
    turned(me, 0)
    picture(me, "down")
  end,
  each_frame = function(me)
    if flies(me, WHIRL_AHEAD) then return "stand" end
  end,
}

enemy.states.cry = {
  on_enter = function(me)
    me:stop()
    picture(me, "cry")
  end,
  each_frame = function(me)
    if me:time_in_state() >= CRIES_FOR then return "burn" end
  end,
}

enemy.states.burn = {
  on_enter = function(me)
    me.late = 0
    picture(me, "burn")
    me:shoot("signs", {speed = 0})
  end,
  each_frame = function(me)
    if me:time_in_state() >= BURNS_FOR then return "stand" end
  end,
}
