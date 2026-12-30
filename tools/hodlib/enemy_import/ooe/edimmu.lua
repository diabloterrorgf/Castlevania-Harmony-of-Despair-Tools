-- A sea serpent that swims through the air in long loops, always round you, right through the walls; one put into water stays under its surface
-- It darts off fast and gets slower until it darts again: hit its head then. Its body follows where its head just was, so don't step into its trail.
local enemy = hod.enemy("enemy")

enemy.values = {way = 0, clock = 0, top_speed = 0, lasts = 1, aside = 0, swims = false, wet = false, top = -100000}
enemy.first = "swim"

local SINKS = 30                                     -- pixels a second: how fast it goes back under
local DART_SHORT, DART_LONG = 0.7, 2.6               -- seconds from one dart to the next
local ENDS_AT = 0.32                                 -- the part of its speed that is left then
local TURNS, TURNS_HARD = 37, 58                     -- degrees a second: how fast it turns to you
local WAVE_LAP = 1.5                                 -- seconds: once left and right on its way

local BODY = {}                                      -- its pieces from the head to the tail. The game draws a later part over an earlier one: so its tail is the first of its data, its head the last
for shade = 1, 6 do                                  -- (darker and smaller to the tail)
  for n = 3, 1, -1 do BODY[#BODY + 1] = {"piece_" .. shade, n} end
end
BODY[#BODY + 1] = {"tail", 1}
local TURNS_SEEN = 240                               -- degrees a second: faster than it ever turns by itself. When another PC says all at once that it swims another way, it comes round to it
local EVERY = PIECE_EVERY / 8                        -- seconds between two places it remembers

local function appears(me)                           -- (on every PC: me.trail is each one's own)
  me.trail = {{at = 0, x = 0, y = 0, way = 0}}       -- where its head was and how it was turned, the newest last
  me.now = {at = 0, x = 0, y = 0, vx = 0, vy = 0, way = 0}    -- how long and how far it has swum
end

local function shows(me)                             -- at every dart: the word of another PC may be from before they were there, and hides them here
  me:opacity(0)                                      -- the head you see is a part, in front of the body; this one behind it all has the boxes, and is seen when it dies
  for _, p in ipairs(BODY) do me:part_show(p[1], p[2], true) end
  me:part_show("head", 1, true)
end

-- Each piece lies where the head was a while ago, turned as the head was there. By its own way, not by its place: when the game moves it
-- (online, to where another PC has it) the whole body goes along
local function swims_on(me, dt, vx, vy, way)
  local trail, now = me.trail, me.now
  if now.at > 0 then
    local most, off = TURNS_SEEN * dt, (way - now.way + 180) % 360 - 180
    way = now.way + math.max(-most, math.min(most, off))
  end
  now.at, now.x, now.y = now.at + dt, now.x + now.vx * dt, now.y + now.vy * dt
  now.vx, now.vy, now.way = vx, vy, way
  me:part_move("head", 1, 0, 0, way)
  local newer, i = now, #trail
  for n, p in ipairs(BODY) do
    local at = now.at - n * PIECE_EVERY
    while i > 1 and trail[i].at > at do newer, i = trail[i], i - 1 end
    local older = trail[i]
    local part = math.max(0, math.min(1, (at - older.at) / math.max(newer.at - older.at, 0.001)))
    local turn = (newer.way - older.way + 180) % 360 - 180
    me:part_move(p[1], p[2], older.x + (newer.x - older.x) * part - now.x, older.y + (newer.y - older.y) * part - now.y, older.way + turn * part)
  end
  if now.at - trail[#trail].at > EVERY - 0.001 then trail[#trail + 1] = {at = now.at, x = now.x, y = now.y, way = way} end
  while #trail > 2 and trail[2].at < now.at - (#BODY + 1) * PIECE_EVERY do table.remove(trail, 1) end
end

local function under(me, down)                       -- in water it goes no higher than the surface: its speed down
  local high = me:dy("home")
  if not me.wet then return down end
  if me:in_water() then me.top = math.max(me.top, high)
  elseif high >= me.top then return math.max(down, SINKS) end
  return down
end

local function glides(me)                            -- a frame between two darts: on as before
  swims_on(me, me:frame_time(), me.now.vx, me.now.vy, me.now.way)
end

enemy.states.swim = {                                -- one dart: off fast, slower and slower, and the next one (each begins anew, so every PC has it at the same place again)
  on_enter = function(me)
    me:gravity(false)
    me:walls(false)
    me:face("right")                                 -- it is turned, never mirrored
    shows(me)
    if me.trail then glides(me) else appears(me) end
    if not me.swims then
      me.swims, me.wet = true, me:in_water()
      show(me, "swim")
    end
    me.top_speed = me:random(me:hard_mode() and DART_LEAST_HARD or DART_LEAST, DART_MOST)
    me.lasts = me:random(DART_SHORT, DART_LONG)
    me.aside = me:random(-ASIDE, ASIDE)              -- where beside you it aims
  end,
  each_frame = function(me)
    local dt, over = me:frame_time(), me:time_in_state() / me.lasts
    if over >= 1 then
      glides(me)
      return "swim"
    end
    local out = me.wet and not me:in_water()         -- (out at the side of its pool: back to it)
    local you = me:has_player() and not out and "player" or "home"                              -- (nobody left alive: round its own place)
    if math.abs(me:dx(you)) > 600 or math.abs(me:dy(you)) > 600 then you = "home" end      -- (or you are gone, to another part of the stage)
    local to = math.deg(math.atan(me:dy(you) + 20 - ABOVE, me:dx(you) + me.aside))
    local most = (me:hard_mode() and TURNS_HARD or TURNS) * dt
    local off = (to - me.way + 180) % 360 - 180
    me.way = me.way + math.max(-most, math.min(most, off))
    me.clock = (me.clock + dt) % WAVE_LAP
    local way = me.way + WINDS * math.sin(2 * math.pi * me.clock / WAVE_LAP)
    local speed = me.top_speed * (ENDS_AT + (1 - ENDS_AT) * (1 - over) ^ 2)
    turned(me, way)
    local ahead = speed * math.cos(math.rad(way))
    if out and ahead * me:dx("home") < 0 then ahead = 0 end
    local down = under(me, speed * math.sin(math.rad(way)))
    me:velocity(ahead, down)
    swims_on(me, dt, ahead, down, way)
  end,
}
