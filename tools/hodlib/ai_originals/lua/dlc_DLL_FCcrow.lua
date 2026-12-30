-- R. Raven (DLL_FCcrow): its own AI, written down (docs/research/ai_copies/DLL_FCcrow.md). Think 0x884917C0, state
-- +17600: 0 perch, 1 watch 0x88491988, 2 glide 0x88491AD8, 3 dash 0x88491CE8, 4 dying (its own); no collision.
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("DLL_FCcrow")
enemy.first = "perch"
-- its own values (me.<name>) and what they start as
enemy.values = {ww = 0, t = 0, side = 0, wx = 0, ax = 0, wy = 0, ay = 0, acc = 0, dt_end = 0}

local function div(a, b) return b ~= 0 and a / b or 0 end          -- (by 0: 0)

enemy.states.perch = function(me)       -- state 0
  me:gravity(false)
  me:walls(false)
  me:velocity(0, 0)
  if me:was_hit() or me:has_player() and me:room("player") == me:room() and math.abs(me:dx("player")) < 128
      and math.abs(me:dy("player")) < 80 then
    me.ww = 1.5                         -- its wait between moves: 1.5 s, 0.8 on Hard
    if me:hard_mode() then
      me.ww = 0.8
    end
    me.t = me.ww                        -- from the perch its timer starts full: it acts at once
    me:play("hover")
    return "watch_go"
  end
end

enemy.states.watch = function(me)       -- state 1 (after a glide or a dash: its timer starts at 0)
  me.t = 0
  me:play("hover")
  return "watch_go"
end

enemy.states.watch_go = function(me)
  me:velocity(0, 0)
  me:face("player")
  me.t = me.t + me:frame_time()
  if me.t >= me.ww then
    -- 0x88492000: close = same room, |dx| < 80, |dy| < 48; then RandInt(0, 100) < 70 dashes
    if me:has_player() and me:room("player") == me:room() and math.abs(me:dx("player")) < 80
        and math.abs(me:dy("player")) < 48 and me:random_int(0, 99) < 70 then
      return "dash"
    end
    return "glide"
  end
end

enemy.states.glide = {                  -- state 2: to a spot near the player in ww seconds
  on_enter = function(me)
    me:face("player")
    me.side = 1
    if me:dx("player") < 0 then
      me.side = -1
    end
    local gx = me:dx("player") - me.side * me:random(16, 48)
    local gy = me:dy("player") + me:random(-16, 32)
    gx = math.min(math.max(gx, -64), 64)  -- at most 64 px per axis
    gy = math.min(math.max(gy, -64), 64)
    me.wx = 0                           -- across: from a standstill, speeding up
    me.ax = div(2 * gx, me.ww * me.ww)
    me.wy = div(2 * gy, me.ww)          -- up or down: slowing to a stop
    me.ay = 0 - div(me.wy, me.ww)
    me.t = 0
  end,
  each_frame = function(me)
    me.t = me.t + me:frame_time()
    if me.t < me.ww then
      me.wx = me.wx + me.ax * me:frame_time()
      me.wy = me.wy + me.ay * me:frame_time()
      me:velocity(me.wx, me.wy)
    else
      me:velocity(0, 0)
      return "watch"
    end
  end,
}

enemy.states.dash = {                   -- state 3: straight ahead, speeding up, 96-144 px
  on_enter = function(me)
    me:face("player")
    me.side = 1
    if me:dx("player") < 0 then
      me.side = -1
    end
    me.acc = 120
    if me:hard_mode() then
      me.acc = 160
    end
    me.dt_end = math.sqrt(div(2 * me:random(96, 144), me.acc))
    me.wx = 0
    me.t = 0
  end,
  each_frame = function(me)
    me.t = me.t + me:frame_time()
    if me.t < me.dt_end then
      me.wx = me.wx + me.side * me.acc * me:frame_time()
      me:velocity(me.wx, 0)
    else
      me:velocity(0, 0)
      return "watch"
    end
  end,
}
