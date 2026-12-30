-- A jellyfish: pumps itself to your height, tips over and darts at you
-- Before it darts it leans over for almost half a second: get above or below it then. Once it is near you it straightens up again.
local enemy = hod.enemy("enemy")

enemy.values = {side = -1, off_x = 0, off_y = 0, push = 1, clock = 0, dart = 0, pump = 0, x = 0, y = 0, wet = false, dry = 0}
enemy.first = "appear"

local function swims(me, x, y)                        -- its body glows and fades all the time
  me.clock = me.clock + me:frame_time()
  me:opacity(100 * (GLOW + GLOW_VARIES * math.sin(2 * math.pi * me.clock / GLOW_FOR)) / GLOW_MOST)
  me.dry = me.wet and not me:in_water() and me.dry + me:frame_time() or 0
  if me.dry > 0 then                                  -- never out of the water it was placed in
    y = math.max(y, PUMP_SPEED / 2)
    if me.dry > 0.25 then x = me:dx("home") > 0 and PUMP_SPEED / 2 or -PUMP_SPEED / 2 end       -- (beside the water: back to it)
  end
  me:velocity(x, y)
end

local function left(me, time)                         -- what is left of a push after this long: all at first, none at its end
  return math.max(0, 1 - (me:time_in_state() - me:frame_time()) / time)
end

local function starts(me)                             -- keeps where a push begins
  me.x, me.y = me:dx("home"), me:dy("home")
end

local function stuck(me)                              -- did the last push hardly move it? then a wall or the floor is in its way
  return math.abs(me:dx("home") - me.x) + math.abs(me:dy("home") - me.y) < 4
end

local function height(me)                             -- how far below it the height is that it wants
  return me:dy("player") + 20 + me.off_y
end

local function lean(me)                               -- how far it leans while it darts: its top the way it goes
  return me.side * math.deg(math.atan(DART_AHEAD, DART_UP))
end

enemy.states.appear = {
  on_enter = function(me)
    me:gravity(false)
    me.wet = me:in_water()
    show(me, "appear")
    me.off_x, me.off_y = me:random(-BESIDE, BESIDE), me:random(-OFF_LEVEL, OFF_LEVEL)     -- each aims a bit beside you
    me.push, me.dart = me:random(PUSH_LEAST, PUSH_MOST), DART_FOR + me:random(0, DART_MORE)
  end,
  each_frame = function(me)
    swims(me, 0, 0)
    if me:time_in_state() >= APPEAR_FOR then return "pump" end
  end,
}

enemy.states.pump = {                                 -- one push up or down, that dies away; it trembles a little
  on_enter = function(me)
    turned(me, 0)
    show(me, "pump")
    starts(me)
    me.pump = height(me) < 0 and -PUMP_SPEED or PUMP_SPEED
  end,
  each_frame = function(me)
    swims(me, me:random(-TREMBLE, TREMBLE), me.pump * left(me, PUMP_FOR) + me:random(-TREMBLE, TREMBLE))
    if me:time_in_state() < PUMP_FOR then return end
    if math.abs(height(me)) < SAME_HEIGHT or stuck(me) then return "lean" end
    return "pump"
  end,
}

enemy.states.lean = {
  on_enter = function(me)
    show(me, "pump")
    me.side = me:dx("player") + me.off_x > 0 and 1 or -1       -- 1 right, -1 left
  end,
  each_frame = function(me)
    swims(me, 0, 0)
    turned(me, lean(me) * math.sin(math.pi / 2 * math.min(1, me:time_in_state() / PUMP_FOR)))
    if me:time_in_state() >= PUMP_FOR then return "dart" end
  end,
}

enemy.states.dart = {
  on_enter = function(me)
    starts(me)
    turned(me, lean(me))
    show(me, "dart")
  end,
  each_frame = function(me)
    local speed = me.push * left(me, me.dart)
    swims(me, me.side * DART_AHEAD * speed, -DART_UP * speed)
    if me:time_in_state() < me.dart then return end
    if me.side * (me:dx("player") + me.off_x) > GO_ON and not stuck(me) then return "dart" end      -- still far from you: once more
    return "straighten"
  end,
}

enemy.states.straighten = {
  on_enter = function(me) show(me, "pump") end,
  each_frame = function(me)
    swims(me, 0, 0)
    turned(me, lean(me) * (1 - math.min(1, me:time_in_state() / PUMP_FOR)))
    if me:time_in_state() >= PUMP_FOR then return "pump" end
  end,
}
