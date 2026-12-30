-- A wandering flame: it drifts at you in snake lines, and when you are near it takes aim and rushes
-- It turns to you only for a second before the rush. After that it flies straight on: step out of its line.
local enemy = hod.enemy("enemy")

enemy.values = {way = 0, right = true, speed = 0, sway = 0, swell = 0, back = false, rises = 0, rise_from = 0}
enemy.first = "drift"

local function comes_back(me)                          -- how fast it climbs or sinks to your height after it turned round, beside its flight; 0 when it is there
  if me.rises == 0 then return 0 end
  local step = math.max(-BACK_SPEED, math.min(BACK_SPEED, me.rise_from)) * me:frame_time()
  if math.abs(step) >= math.abs(me.rises) then step = me.rises end
  me.rises = me.rises - step
  return step / me:frame_time()
end

local PIECES = 15                                    -- its tail of flame, piece by piece. The game draws a later part over an earlier one: so the last is the one at its body
local BURNS_FOR = 88 / 60                            -- seconds: so long it is seen where it has flown, weaker and weaker
local WEAKER = 0.91                                  -- what is lost of it by then
local PIECE, PIECE_LONG = 120 / PIECES, 270 / PIECES -- pixels: how long a piece is in its short pictures and in its long ones
local TILTS = 360                                    -- degrees a second: how fast its body comes round to another way

local function trails(me, dt)                        -- the tail lies where it has just been. By its own way, not by its place: when the game moves it (online, to where another PC has it) the tail goes along
  local now = me.now
  if not now then                                    -- (on every PC: these are each one's own)
    now = {at = 0, x = 0, y = 0, vx = 0, vy = 0}
    me.now, me.trail = now, {{at = 0, x = 0, y = 0}}
  end
  now.at, now.x, now.y = now.at + dt, now.x + now.vx * dt, now.y + now.vy * dt
  local trail, newer, i = me.trail, now, #me.trail
  local x, y = now.x, now.y
  for n = 1, PIECES do
    local at = now.at - n * BURNS_FOR / PIECES
    while i > 1 and trail[i].at > at do newer, i = trail[i], i - 1 end
    local older = trail[i]
    local part = math.max(0, math.min(1, (at - older.at) / math.max(newer.at - older.at, 0.001)))
    local to_x, to_y = older.x + (newer.x - older.x) * part, older.y + (newer.y - older.y) * part
    local long = math.sqrt((to_x - x) ^ 2 + (to_y - y) ^ 2)
    local size, reach = "tail", PIECE
    if long > PIECE then size, reach = "long", PIECE_LONG end
    local back = to_x < x                            -- (flown to the right: other pictures, so its upper edge stays the upper one)
    local turn = back and math.atan(y - to_y, x - to_x) or math.atan(to_y - y, to_x - x)
    local solid = 1 - WEAKER * (n - 0.5) / PIECES
    solid = long < 0.2 and 0 or 1 - (1 - solid) ^ math.min(1, long / reach)      -- (where pieces lie over each other each is weaker)
    local number = PIECES + 1 - n
    me:part_play("tail", number, size .. (back and "_r_" or "_") .. n)
    me:part_move("tail", number, (x + to_x) / 2 - now.x, (y + to_y) / 2 - now.y, math.deg(turn))
    me:part_opacity("tail", number, solid * 100)
    me:part_show("tail", number, true)               -- (in every frame: the word of another PC may be from before it was there, and hides it here)
    x, y = to_x, to_y
  end
  if now.at - trail[#trail].at > BURNS_FOR / PIECES / 3 - 0.001 then trail[#trail + 1] = {at = now.at, x = now.x, y = now.y} end
  while #trail > 2 and trail[2].at < now.at - BURNS_FOR do table.remove(trail, 1) end
end

local function points(me, x, y)                      -- its whole body points the way it flies, up and down to your height too; it comes round to it, it doesn't snap
  local to = math.deg(math.atan(y, x)) + (me.right and 0 or 180)
  local tilt = me.tilt or to                          -- (there before the first drift has begun)
  local most, off = TILTS * me:frame_time(), (to - tilt + 180) % 360 - 180
  me.tilt = tilt + math.max(-most, math.min(most, off))
  turned(me, me.tilt)
end

local function fly(me)
  local x, y = math.cos(me.way) * me.speed, math.sin(me.way) * me.speed + comes_back(me)
  points(me, x, y)
  me:velocity(x, y)
  trails(me, me:frame_time())
  me.now.vx, me.now.vy = x, y
end

local function near(me)
  local x, y = math.abs(me:dx("player")), math.abs(me:dy("player") + 20)
  return x <= NEAR_X and y <= NEAR_Y
end

enemy.states.drift = {
  on_enter = function(me)
    me:gravity(false)
    me:walls(false)
    show(me, "burn")
    me:face("player")
    me.right = me:dx("player") > 0
    me.way = me.right and 0 or math.pi
    me.tilt = 0                                       -- (in the same frame in which it turns round)
    turned(me, 0)
    trails(me, me:frame_time())
    me.speed, me.sway, me.swell = DRIFT_SPEED, 0, 0
    me.rises = me.back and me:dy("player") + 20 or 0  -- (come back from far past you: to your height, bit by bit)
    me.rise_from, me.back = me.rises, false
  end,
  each_frame = function(me)
    local dt = me:frame_time()
    fly(me)
    me.speed = me.speed + math.sin(me.swell) * SWELLS * dt         -- faster and slower
    me.swell = me.swell + 2 * math.pi / SWELL_LAP * dt
    me.way = me.way + math.cos(me.sway) * math.rad(SWAYS) * dt     -- up and down
    me.sway = me.sway + 2 * math.pi / SWAY_LAP * dt
    if near(me) then return "aim" end
    if math.abs(me:dx("player")) > FAR_PAST and not me:facing_player() then
      me.back = true
      return "drift"
    end
  end,
}

enemy.states.aim = {
  on_enter = function(me)
    show(me, "aim")
    me.rises = 0
    trails(me, me:frame_time())
  end,
  each_frame = function(me)
    local dt = me:frame_time()
    me.speed = me.speed * AIM_SLOWS ^ (dt * 60)
    local off = math.atan(me:dy("player") + 20 - BODY, me:dx("player")) - me.way
    off = (off + math.pi) % (2 * math.pi) - math.pi
    local most = math.rad(AIM_TURNS) * dt
    me.way = me.way + math.max(-most, math.min(most, off))
    fly(me)
    if me:time_in_state() >= AIM_FOR then return "rush" end
  end,
}

enemy.states.rush = {
  on_enter = function(me)
    show(me, "burn")
    me.right = math.cos(me.way) > 0
    me:face(me.right and "right" or "left")
    me.tilt = math.deg(me.way) + (me.right and 0 or 180)
    turned(me, me.tilt)
    trails(me, me:frame_time())
    if me:chance(33) then me:sound(string.format("STRM_EN_ELMO_V%02d", me:random_int(2, 4))) end
  end,
  each_frame = function(me)
    me.speed = math.min(RUSH_SPEED, me.speed + RUSH_FASTER * me:frame_time())
    fly(me)
    if math.abs(me:dx("player")) > FAR_PAST or math.abs(me:dy("player")) > FAR_PAST then
      me.back = true
      return "drift"
    end
  end,
}
