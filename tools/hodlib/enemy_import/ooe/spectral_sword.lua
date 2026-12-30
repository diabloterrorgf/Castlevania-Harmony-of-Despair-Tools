-- A great green sword that hangs over you with sixteen swords around it and four shields between it and you
-- Only the great sword itself counts. Any blow knocks one of the small swords away; the shields take many, but once gone they stay gone. When few swords are left it stops and calls new ones: that is your moment.
local enemy = hod.enemy("enemy")

enemy.values = {t = 0, t0 = 0, hx = 0, hy = 0, mx = 0, my = 0, turned = 0, wx = 0, wy = 0, n = 0, half = 0, a1 = 0, a2 = 0, a3 = 0, a4 = 0, left = 20, seen = false}
enemy.first = "waits"

local EACH, SHIELDS = 8, 4
local LOOSE = {outer = {"away 0", "away 90", "away 180", "away 270"}, inner = {"small 0", "small 120", "small 240"}, shield = {"shield off"}}

local function ticks(me) return me:time_in_state() * 60 + 1.01 end   -- (the frame it began in counts)
local function place(kind, i) return 22.5 * (kind == "outer" and 2 * (i - 1) or 2 * i - 1) end   -- one of sixteen, every other one an outer sword
local function round(degrees, wide) return wide * math.cos(math.rad(degrees)), wide * math.sin(math.rad(degrees)) end
local function toward(from, to, part) return from + ((to - from + 180) % 360 - 180) * part end   -- the shorter way round
local function part_of(me, a_tick) return 1 - (1 - a_tick) ^ (me:frame_time() * 60) end          -- so much of the way in this frame

local function each(what)                            -- every small sword
  for i = 1, EACH do what("outer", i) end
  for i = 1, EACH do what("inner", i) end
end

-- Where a sword hangs in the still ring: grown so far out of the middle (0 to 1)
local function in_ring(me, kind, i, grown)
  local a = place(kind, i)
  local x, y = round(a + 90, (kind == "outer" and OUTER_RING or INNER_RING) * math.sin(math.rad(90 * grown)))
  me:part_move(kind, i, x, y, a)
  me:part_opacity(kind, i, 100 * grown)
  me:part_harmless(kind, i, grown < 1)
  me:part_show(kind, i, true)
end

-- They follow it a little late: what it moved since the last frame, they lag behind
local function where(me, kind, i) return me:part_x(kind, i) - me.mx, me:part_y(kind, i) - me.my, me:part_turn(kind, i) end

local function orbit(me, kind, i)
  local x, y, turn = where(me, kind, i)
  local gx, gy, lean, near
  if kind == "outer" then
    local p = math.rad(place(kind, i) + me.t * OUTER_TURNS)
    gx, gy = math.cos(p) * WIDE + math.sin(p) * ASLANT, -(math.sin(p) + math.cos(p)) * FLAT
    lean, near = 180 + LEANS * math.sin(p), OUTER_FOLLOWS
  else
    local p = place(kind, i) - me.t * INNER_TURNS
    gx, gy = round(p, INNER_WIDE)
    lean, near = p - 90, INNER_FOLLOWS
  end
  near = part_of(me, near)
  me:part_move(kind, i, x + (gx - x) * near, y + (gy - y) * near, toward(turn, lean, part_of(me, TURNS_AS_FAST)))
end

local function closes(me, kind, i)                   -- back into the still ring
  local x, y, turn = where(me, kind, i)
  local a = place(kind, i)
  local gx, gy = round(a + 90, kind == "outer" and OUTER_RING or INNER_RING)
  local near = part_of(me, CLOSES_AS_FAST)
  me:part_move(kind, i, x + (gx - x) * near, y + (gy - y) * near, toward(turn, a, part_of(me, TURNS_AS_FAST)))
end

local function feet(me) return me:dx("player"), me:dy("player") + 20 end

local function shields(me)
  if not me.seen then                                -- they fade in first
    local since = me.t - SHIELDS_AT
    if since < 0 then return end
    for i = 1, SHIELDS do
      local x, y = round(me["a" .. i], SHIELD_RING)
      me:part_move("shield", i, x, y, 0)
      me:part_opacity("shield", i, 100 * math.min(1, since / SHIELDS_FADE))
      me:part_show("shield", i, true)
    end
    me.seen = since >= SHIELDS_FADE
    return
  end
  local px, py = feet(me)
  local at = math.deg(math.atan(py, px)) + FIRST_SHIELD
  for i = 1, SHIELDS do
    local a = toward(me["a" .. i], at + (i - 1) * NEXT_SHIELD, part_of(me, SHIELDS_FOLLOW))
    me["a" .. i] = a % 360
    local x, y = round(a, SHIELD_RING)
    me:part_move("shield", i, x, y + SHIELDS_BOB * math.sin(math.rad((me.t - SHIELDS_AT - SHIELDS_FADE) * BOBS)), 0)
  end
end

-- Stars hang in the air where a sword drops; a row of them is one part, shown once from top to bottom while the sword goes by
local ROWS, STARS_LAST, STARS_CUT = 4, 24, 8         -- (a row is gone before its turn comes again; ticks: how long a star is seen, and how fast they go when the sword is struck)

local function stars_begin(me, i, x, y)
  local row = (i - 1) % ROWS + 1
  me.rows = me.rows or {}                            -- (each PC's own)
  me.rows[row] = {at = me.t, sword = i}
  me:part_move("stars", row, x, y, 0)
  me:part_opacity("stars", row, 100)
  me:part_play("stars", row, i % 2 == 1 and "stars_1" or "stars_2")
  me:part_show("stars", row, true)
end

local function stars_go(me)
  for row, r in pairs(me.rows or {}) do
    local since = me.t - r.at
    if not r.cut and since < FALLS_FOR and me:part_hp("inner", r.sword) <= 0 then r.cut = me.t end
    local left = r.cut and 1 - (me.t - r.cut) / STARS_CUT or 1
    if since < 0 or since >= FALLS_FOR + STARS_LAST or left <= 0 then
      me:part_show("stars", row, false)
      me.rows[row] = nil
    else
      me:part_move("stars", row, me:part_x("stars", row) - me.mx, me:part_y("stars", row) - me.my)
      me:part_opacity("stars", row, 100 * left)
    end
  end
end

-- One that was knocked off falls down, turning, and leaves blue flames in the air. Those are a shot of their own that keeps to the sword's way without falling with it
local function losses(me)
  local left = me:parts_left("outer") + me:parts_left("inner") + me:parts_left("shield")
  local fewer = left < me.left                       -- (asked for each one only when some are gone)
  me.left = left
  local broke, held = false, false                   -- (many at one stroke are heard as one)
  for _, kind in ipairs(fewer and {"outer", "inner", "shield"} or {}) do
    local looks = LOOSE[kind]
    for i = 1, kind == "shield" and SHIELDS or EACH do
      if me:part_was_broken(kind, i) then
        local side = me:dx("player") > 0 and -1 or 1
        local vx, vy = side * (0.06 + 0.02 * (i % 8)), -0.12 * (i % 8)
        local look = looks[1 + math.floor(me:part_turn(kind, i) / 360 * #looks + 0.5) % #looks]
        me:shoot(look, {speed = 60 * math.sqrt(vx * vx + vy * vy), angle = math.deg(math.atan(-vy, -vx)), x = -me:part_x(kind, i), y = me:part_y(kind, i)})
        if kind ~= "shield" then
          vy = vy + 0.42                             -- (the way of the middle one of the eight is in the pictures)
          me:shoot(kind == "outer" and "flames" or "small flames", {speed = 60 * math.sqrt(vx * vx + vy * vy), angle = math.deg(math.atan(-vy, -vx)), x = -me:part_x(kind, i), y = me:part_y(kind, i)})
        end
        broke = true
      end
    end
  end
  for i = 1, SHIELDS do
    if me:part_was_hit("shield", i) and not me:part_was_broken("shield", i) then held = true end
  end
  if broke then me:sound("SAR_EN_LSWRD_SOUT") end
  if held then me:sound("SAR_EN_LSWRD_REF") end
end

local function goes_on(me)                           -- in every frame, before anything else
  me.t = me.t0 + ticks(me)                           -- (by the state's own clock: the same on every PC, however late one hears of the state)
  local hx, hy = me:dx("home"), me:dy("home")
  me.mx, me.my = me.hx - hx, me.hy - hy
  me.hx, me.hy = hx, hy
  losses(me)
  stars_go(me)
end

local function leaves(me, state)                     -- into another state
  me.t0 = me.t
  return state
end

local function still(me) me:velocity(0, 0) end

local function attack(me)
  if me:chance(WHEELS) then return leaves(me, "wheel") end
  return leaves(me, me:chance(STABS) and "stab" or "drop")
end

enemy.states.waits = {                               -- until you are near
  on_enter = function(me)
    me:gravity(false)
    me:play("hangs")
    me:walls(false)
    me:face("left")
    me:hide()                                        -- (nobody can hit it then either)
    me.hx, me.hy = me:dx("home"), me:dy("home")
    still(me)
  end,
  each_frame = function(me)
    if me:has_player() and me:distance("player") < SEES then return "appears" end
  end,
}

enemy.states.appears = {
  on_enter = function(me)
    me:show()
    local px, py = feet(me)
    for i = 1, SHIELDS do me["a" .. i] = (math.deg(math.atan(py, px)) + FIRST_SHIELD + (i - 1) * NEXT_SHIELD) % 360 end
    me:sound("SAR_EN_LSWRD_APPER")
  end,
  each_frame = function(me)
    goes_on(me)
    shields(me)
    local t = ticks(me)
    each(function(kind, i)
      local since = kind == "outer" and t or t - INNER_LATER
      if since >= 0 then in_ring(me, kind, i, math.min(1, since / GROWS_FOR)) end
    end)
    if t >= STARTS_AT then return leaves(me, "hover") end
  end,
}

enemy.states.hover = {
  on_enter = function(me)
    each(function(kind, i)
      me:part_opacity(kind, i, 100)
      me:part_harmless(kind, i, false)
      me:part_show(kind, i, true)
    end)
  end,
  each_frame = function(me)
    goes_on(me)
    shields(me)
    each(function(kind, i) orbit(me, kind, i) end)
    if not me:has_player() then return still(me) end
    local px, py = feet(me)
    local a = math.rad(me.t * SWAYS)
    local vx, vy = (px + HOVER_WIDE * math.cos(a)) * HOVERS_AS_FAST, (py - ABOVE + HOVER_HIGH * math.sin(2 * a)) * HOVERS_AS_FAST
    local fast = math.sqrt(vx * vx + vy * vy)
    if fast > 1 then vx, vy = vx / fast, vy / fast end
    me:velocity(vx * HOVER_SPEED, vy * HOVER_SPEED)
    if ticks(me) <= HOVERS_FOR then return end
    still(me)
    if me:parts_left("outer") + me:parts_left("inner") <= FEW then return leaves(me, "calls") end
    return attack(me)
  end,
}

enemy.states.wheel = {                               -- all of them spin around it, and it flies at you
  on_enter = function(me)
    me.turned, me.wx, me.wy, me.half = 0, 0, 0, -1
    me:sound("SAR_EN_LSWRD_APPER")
  end,
  each_frame = function(me)
    goes_on(me)
    shields(me)
    local t = ticks(me)
    if t < WHEEL_CLOSES then
      each(function(kind, i) closes(me, kind, i) end)
      return
    end
    local n = me:frame_time() * 60
    local long = WHEEL_FOR - WHEEL_CLOSES
    local done = math.pi * math.min(1, (t - WHEEL_CLOSES) / long)
    local hard = math.sin(done)                      -- faster and faster, then slower again
    me.turned = WHEEL_TURNS * long / math.pi * (1 - math.cos(done))   -- (all it has turned by then)
    each(function(kind, i)
      local a = place(kind, i) + (kind == "outer" and me.turned or -me.turned)
      local x, y = round(a + 90, kind == "outer" and OUTER_RING or INNER_RING)
      me:part_move(kind, i, x, y, a)
    end)
    if math.floor(me.turned / 180) > me.half then
      me.half = math.floor(me.turned / 180)
      me:sound("SAR_EN_LSWRD_ATK")
    end
    if me:has_player() then
      local px, py = feet(me)
      py = py - WHEEL_ABOVE
      local far = math.max(1, math.sqrt(px * px + py * py))
      me.wx, me.wy = me.wx + px / far * WHEEL_PULL * hard * n, me.wy + py / far * WHEEL_PULL * hard * n
      local fast = math.sqrt(me.wx * me.wx + me.wy * me.wy)
      if fast > WHEEL_MOST then me.wx, me.wy = me.wx / fast * WHEEL_MOST, me.wy / fast * WHEEL_MOST end
    end
    me:velocity(me.wx * 60, me.wy * 60)
    if t >= WHEEL_FOR then return leaves(me, "hover") end
  end,
}

enemy.states.stab = {                                -- the outer ones fly at you, one after another, and come back
  on_enter = function(me)
    me.n, me.half = 0, 0
    me.fly = {}                                      -- (each PC's own: where they started)
  end,
  each_frame = function(me)
    goes_on(me)
    still(me)
    shields(me)
    local t = ticks(me)
    while me.n < EACH and t >= (me.half + 1) * STAB_EVERY do   -- the turns go to those that are left
      me.n = me.n + 1
      local i = me.n
      if me:part_hp("outer", i) > 0 then
        local px, py = feet(me)
        local x, y = me:part_x("outer", i), me:part_y("outer", i)
        local dx, dy = px - x, py - STAB_ABOVE - y
        local far = math.sqrt(dx * dx + dy * dy)
        if far > STAB_REACH then dx, dy = dx / far * STAB_REACH, dy / far * STAB_REACH end
        me.fly[i] = {at = t, x = x, y = y, dx = dx, dy = dy, turn = me:part_turn("outer", i), way = dx > 0 and 1 or -1}
        me.half = me.half + 1
        me:sound("SAR_EN_LSWRD_SWD1")
      end
    end
    for i = 1, EACH do
      local f = me.fly[i]
      if f and t - f.at < STAB_FOR then
        local s = math.sin(math.pi / 2 * (t - f.at) / STAB_FOR)   -- all the way out; then it drifts back
        me:part_move("outer", i, f.x + f.dx * s, f.y + f.dy * s, f.turn + f.way * STAB_TURNS * (t - f.at))
      else
        orbit(me, "outer", i)
      end
      orbit(me, "inner", i)
    end
    if me.n >= EACH and t >= me.half * STAB_EVERY + STAB_RESTS then return leaves(me, "hover") end
  end,
}

enemy.states.drop = {                                -- the inner ones line up over you and fall
  on_enter = function(me)
    me.n = 0
    me.from = {}
    local px, py = feet(me)
    for i = 1, EACH do
      me.from[i] = {x = me:part_x("inner", i), y = me:part_y("inner", i), turn = me:part_turn("inner", i), gx = px - LINE_LEFT + LINE_FIRST + (i - 1) * LINE_NEXT, gy = py - LINE_ABOVE}
    end
  end,
  each_frame = function(me)
    goes_on(me)
    still(me)
    shields(me)
    local t = ticks(me)
    for i = 1, EACH do
      orbit(me, "outer", i)
      local f, falls = me.from[i], LINE_FOR + (2 * i - 1) * DROP_EVERY
      if t < falls then
        local s = math.sin(math.rad(90 * math.min(1, t / LINE_FOR)))
        me:part_move("inner", i, f.x + (f.gx - f.x) * s, f.y + (f.gy - f.y) * s, toward(f.turn, 0, s))
      elseif t < falls + FALLS_FOR then
        if me.n < i then
          me.n = i
          if me:part_hp("inner", i) > 0 then
            me:sound("SAR_EN_LSWRD_SWD2")
            if t - falls < STARS_CUT then stars_begin(me, i, f.gx, f.gy) end   -- (not when this PC heard of it late)
          end
        end
        me:part_move("inner", i, f.gx, f.gy + (t - falls) * DROP_SPEED, 0)
      else
        in_ring(me, "inner", i, math.min(1, (t - falls - FALLS_FOR) / GROWS_FOR))
      end
    end
    if t >= LINE_FOR + (2 * EACH - 1) * DROP_EVERY + FALLS_FOR + DROP_RESTS then return leaves(me, "hover") end
  end,
}

enemy.states.calls = {                               -- few are left: it calls new ones
  on_enter = function(me)
    me.n = 0
    me.new = {outer = {}, inner = {}}
    me:sound("SAR_EN_LSWRD_APPER")
  end,
  each_frame = function(me)
    goes_on(me)
    still(me)
    shields(me)
    local t = ticks(me)
    for n, kind in ipairs({"outer", "inner"}) do
      local at = CALLS_FOR + (n - 1) * SECOND_CALL
      if t >= at and me.n < n then
        me.n = n
        for i = 1, EACH do
          me.new[kind][i] = me:part_hp(kind, i) <= 0
          me:part_mend(kind, i)
        end
        if n == 1 then me:sound("SAR_EN_LSWRD_APPER") end
      end
      for i = 1, EACH do
        if me.new[kind][i] then in_ring(me, kind, i, math.min(1, (t - at) / GROWS_FOR))
        else closes(me, kind, i) end
      end
    end
    if t >= CALLS_FOR + SECOND_CALL + CALLED_RESTS then
      each(function(kind, i) me:part_harmless(kind, i, false) me:part_opacity(kind, i, 100) end)
      return attack(me)
    end
  end,
}
