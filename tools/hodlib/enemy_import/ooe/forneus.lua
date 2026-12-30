-- Drifts after you like a jellyfish: one strong push every second and a half, then it glides and turns slowly. Two long tentacles trail behind it
-- It can't turn quickly: let it come, slip past it and strike from behind before its next push.
local enemy = hod.enemy("enemy")

enemy.values = {way = 0, to = 0, speed = 0, pause = 0, off_x = 0, off_y = 0, step = 0}
enemy.first = "arrive"

local function to_you(me)                             -- the way to a place beside you, above your feet (degrees, 0 right, 90 down)
  return math.deg(math.atan(me:dy("player") + 20 + me.off_y, me:dx("player") + me.off_x))
end

local PIECES, FROM, PIECE = 4, 8, 18                  -- a tentacle in four pieces; what lies above them is hidden by its fringe (pixels, along the tentacle)
local BENDS, APART = 16, 5                            -- it bends in so many places, so many pixels apart
local BEHIND, BESIDE_IT = 14, 8                       -- pixels from its middle: where the two of them grow
local LOOKS = 5                                       -- ticks: so often it notes how its body points. A turn needs twice as long from one place to the next
local OPENS, OPENS_LAP = 22.5, 256                    -- degrees, ticks: the two swing apart and together
local SEE_THROUGH = 78                                -- percent: its body and its tentacles, not the balls
local LIGHTS, LIGHT_FAR, LIGHT = {3.5, 11.5}, 2, 54   -- the light round a ball: where the ball was so many ticks ago; pixels past the ball's top; percent

local GLOWS = 64                                      -- ticks: its balls and their lights brighten and darken once in it

local function piece(n) return (n > PIECES and "right_" or "left_") .. (n - 1) % PIECES + 1 end

local function shows(me)                              -- whenever a state begins: what another PC told may be from before they were there
  me:opacity(SEE_THROUGH)
  for n = 1, 2 * PIECES do
    me:part_show("tentacle", n, true)
    if n % PIECES > 0 then me:part_play("tentacle", n, piece(n)) end                -- (the last piece has the ball: it starts with its light, below,
    me:part_opacity("tentacle", n, n % PIECES > 0 and SEE_THROUGH or 100)           -- and its picture is see-through where it has to be)
  end
  for n = 1, 2 * #LIGHTS do
    me:part_show("light", n, true)
    me:part_opacity("light", n, LIGHT)
  end
end

local SPRAYS, SPRAY_FOR, SPRAY_EACH = 3, 30, 4        -- drops fly off it at every blow and stay where it was struck: so many sprays at once, ticks, ticks a picture

local function drips(me, vx, vy)                      -- each PC for itself, as it is told of the blow (they are only looks); all is said anew in every frame
  local all, ticks = me.sprays or {}, 60 * me:frame_time()
  me.sprays = all
  for n = 1, SPRAYS do
    local one = all[n]
    if one then one.age, one.x, one.y = one.age + ticks, one.x - vx * ticks / 60, one.y - vy * ticks / 60 end
  end
  local last = all[me.sprayed or 0]
  if me:was_hit() and not (last and last.age < 4) then                             -- (one blow, one spray)
    local n = (me.sprayed or 0) % SPRAYS + 1
    me.blows = (me.blows or 0) + 1
    local way, far = me.blows * 137.5 + me.way, 4 + me.blows * 5 % 9
    me.sprayed, all[n] = n, {age = 0, x = far * math.cos(math.rad(way)), y = far * math.sin(math.rad(way)), turn = me.blows * 97 % 360}
  end
  for n = 1, SPRAYS do
    local one = all[n]
    local seen = one ~= nil and one.age < SPRAY_FOR
    if seen then
      me:part_play("drops", n, "drops_" .. 1 + math.floor((one.age + 1) / SPRAY_EACH))
      me:part_move("drops", n, one.x, one.y, one.turn)
      me:part_opacity("drops", n, 100)
    end
    me:part_show("drops", n, seen)
  end
end

local function hangs(me)                              -- its tentacles: the farther out, the longer ago it was that its body pointed so. Each PC works them out for itself; they are only looks
  local base, now = me.way + 180, me.now
  if now and math.abs((base - now.way + 180) % 360 - 180) > 90 then now = nil end    -- (so far round at once only another PC's word turns it: they hang straight behind it again, not across it)
  if not now then
    now = {age = 0, x = 0, y = 0, vx = 0, vy = 0, way = base, noted = 0, ways = {}, opens = {}}   -- (ways, opens: every note so far, added up)
    for n = -3 * BENDS - 1, 0 do now.ways[n], now.opens[n] = n * base, 0 end       -- (it always swam that way)
    me.now, me.lights = now, {}
  end
  drips(me, now.vx, now.vy)
  local ticks, ways, opens = 60 * me:frame_time(), now.ways, now.opens
  now.age, now.x, now.y = now.age + ticks, now.x + now.vx * ticks / 60, now.y + now.vy * ticks / 60
  if math.floor(now.age / GLOWS) ~= now.glows then   -- (a ball and its light start together, over and over)
    now.glows = math.floor(now.age / GLOWS)
    for side = 1, 2 do me:part_play("tentacle", side * PIECES, piece(side * PIECES)) end
    for n = 1, 2 * #LIGHTS do me:part_play("light", n, "light") end
  end
  now.way = now.way + (base - now.way + 180) % 360 - 180
  local open = OPENS * math.sin(2 * math.pi * now.age / OPENS_LAP)
  while now.age >= (now.noted + 1) * LOOKS do
    local n = now.noted + 1
    now.noted, ways[n], opens[n] = n, ways[n - 1] + now.way, opens[n - 1] + open
    ways[n - 3 * BENDS - 2], opens[n - 3 * BENDS - 2] = nil, nil
  end
  local n, part = now.noted, now.age / LOOKS - now.noted
  local function was(sums, i)                         -- place i: the middle of its notes from i to 3 * i ago
    local from, to = sums[n - i] - sums[n - 3 * i - 1], sums[n + 1 - i] - sums[n - 3 * i]
    return (from + (to - from) * part) / (2 * i + 1)
  end
  local bends, spreads = {[0] = now.way}, {[0] = open}
  for i = 1, BENDS - 1 do bends[i], spreads[i] = was(ways, i), was(opens, i) end
  local ends = {at = now.age}
  for side = 1, 2 do
    local way, aside = side == 1 and 1 or -1, math.rad(me.way + 90)
    local x = math.cos(math.rad(base)) * BEHIND - way * math.cos(aside) * BESIDE_IT
    local y = math.sin(math.rad(base)) * BEHIND - way * math.sin(aside) * BESIDE_IT
    local along, piece, from_x, from_y, to = 0, 0, 0, 0, 0
    for i = 0, BENDS - 1 do
      to = math.rad(bends[i] + way * spreads[i])
      local dx, dy = math.cos(to), math.sin(to)
      while piece <= PIECES and FROM + piece * PIECE <= along + APART do
        local rest = FROM + piece * PIECE - along
        local at_x, at_y = x + dx * rest, y + dy * rest
        if piece > 0 then
          local number = (side - 1) * PIECES + piece
          me:part_move("tentacle", number, (from_x + at_x) / 2, (from_y + at_y) / 2, math.deg(math.atan(at_y - from_y, at_x - from_x)))
        end
        piece, from_x, from_y = piece + 1, at_x, at_y
      end
      along, x, y = along + APART, x + dx * APART, y + dy * APART
    end
    ends[side] = {now.x + x + LIGHT_FAR * math.cos(to), now.y + y + LIGHT_FAR * math.sin(to)}
  end
  local been = me.lights
  been[#been + 1] = ends
  while #been > 2 and been[2].at <= now.age - LIGHTS[#LIGHTS] do table.remove(been, 1) end
  for k, ago in ipairs(LIGHTS) do
    local i = #been
    while i > 1 and been[i].at > now.age - ago do i = i - 1 end
    local a, b = been[i], been[math.min(i + 1, #been)]
    local part = math.max(0, math.min(1, (now.age - ago - a.at) / math.max(b.at - a.at, 0.001)))
    for side = 1, 2 do
      local x, y = a[side][1] + (b[side][1] - a[side][1]) * part, a[side][2] + (b[side][2] - a[side][2]) * part
      me:part_move("light", (k - 1) * 2 + side, x - now.x, y - now.y, 0)
    end
  end
end

local function glides(me)
  turned(me, me.way + 90)                              -- its picture has its top up
  local x, y = math.cos(math.rad(me.way)) * me.speed, math.sin(math.rad(me.way)) * me.speed
  me:velocity(x, y)
  hangs(me)
  me.now.vx, me.now.vy = x, y
end

enemy.states.arrive = {
  on_enter = function(me)
    me:gravity(false)
    show(me, "swim")
    me.off_x = me:random(-BESIDE, BESIDE)
    me.off_y = me:random(-ABOVE_VARIES, ABOVE_VARIES) - ABOVE
    me.way = math.deg(math.atan(me:dy("player") + 20, me:dx("player")))
    me.to = me.way
    me.pause = me:random(0, FIRST_MOST)               -- so that several don't push all at once
    me.now = nil                                      -- (it turns to you at once here: they hang straight behind it)
    shows(me)
    glides(me)
  end,
  each_frame = function(me)
    hangs(me)
    if me:time_in_state() >= me.pause then return "swim" end
  end,
}

enemy.states.swim = {                                 -- one lap: it spreads out and turns, pushes, glides, and looks where you are
  on_enter = function(me)
    show(me, "swim")
    shows(me)
    hangs(me)
    me.step = 0
  end,
  each_frame = function(me)
    local t, ticks = me:time_in_state(), 60 * me:frame_time()
    if me.step == 0 and t >= PUSHES_AT then me.step, me.speed = 1, PUSH_SPEED end
    if me.step == 1 and t >= AIMS_AT then me.step, me.to = 2, to_you(me) end
    if me.step ~= 1 then
      local off = (me.to - me.way + 180) % 360 - 180
      me.way = me.way + off * (1 - (1 - 1 / TURNS) ^ ticks)
    end
    glides(me)
    if me.step == 1 then me.speed = me.speed * SLOWS ^ ticks end
    if t >= LAP then return "swim" end
  end,
}
