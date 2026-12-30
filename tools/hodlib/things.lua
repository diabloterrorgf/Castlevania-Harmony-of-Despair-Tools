-- A level's own things: picked up, thrown, and their explosions. HoD Tools writes this for each start (hodlib/things.py);
-- the numbers come from the Enemy Maker. Every PC of a room runs it: each player's own PC lifts and throws for it, the PC a
-- thing belongs to (its thrower's) hurts the enemies, and each PC hurts its own player. A dead player hurts nobody: then
-- that PC asks a living player's.
--[[THE LEVEL'S THINGS]]
local DOWN, USE, ITEM = 0x8, 0x400, 0x800    -- the use button opens chests and mirrors, too
local WEAPONS = 0x20 | 0x40 | 0x80 | 0x100   -- weapons and skills: not with something in the hands
local REACH = 24                             -- how near a thing must be, pixels from the player's box
local THROW_X, THROW_Y = 420, -160
local GAMES_HIT = 15                         -- the blow of one of the game's own things
local TOUCHED = {landed = true, wall = true, hit = true}
local SOON = 120                             -- updates: so long after its flight a thing's end counts as the flight's

local near                -- the thing this PC's player can pick up now
local hands               -- what this script put into its hands (a mod's grab is the mod's)
local lifting = 0         -- ... and until when the game may still be about to do so (it takes a lift up an update later)
local flying = {}         -- what this script threw and has not ended yet
local flew = {}           -- what was thrown and not lifted again, on every PC
local ended = {}          -- how the flight ended that breaks a thing, and when, on every PC
local asked = {}          -- ... and this PC had it broken: its thrower's
local blasts = {}         -- the explosions since the last update
local strikes = {}        -- what this PC's explosions strike with -> the thing
local favours = {}        -- explosions a living player's PC is to strike for: this PC's player is dead
local frame, key = 0, 0
local games, games_at = nil, 0   -- the game's own thing in reach, and when to look again (it goes through all candles)

local function thing(e)
  local i = e and hod.enemy_info(e)
  if i and i.object then return THINGS[i.record], i end
end

-- One line an event in the log, the same words on every PC
local function called(e)
  local t, i = thing(e)
  if t then return string.format('#%s "%s"', i.number or "?", t.name) end
  return "one of the game's"
end
local function say(what, e, p)
  local t, at = thing(e), ""
  if t and e.x and e.y then at = string.format(" at %d, %d", e.x // 1, e.y // 1) end
  hod.log("info", string.format("things: %s %s%s%s, frame %d", what, called(e), at, p and " by player " .. tostring(p.index) or "", frame))
end

hod.on("stage_start", function()
  near, hands, flying, flew, ended, asked, blasts, strikes, favours, frame = nil, nil, {}, {}, {}, {}, {}, {}, {}, 0
  lifting = 0
  games, games_at = nil, 0
  local n = 0
  for _ in pairs(THINGS) do n = n + 1 end
  hod.log("info", string.format("things: %d kinds in this level, picking up is %s", n, PICK_UP and "on" or "off"))
end)

local function lift(p, e)
  -- over the head: the thing's place is the middle of its bottom edge
  hands = e                               -- (before the call: its event may come at once)
  if not hod.grab(p, e, {x = 0, y = p.box_top - p.feet_y, time = 30}) then hands = nil return false end
  lifting = frame + 10
  return true
end

local function look(p)
  near = nil
  local e, state = hod.held(p)
  if state == "held" and e == hands then lifting = frame + 10 end   -- (its end may be told an update later, too)
  if not PICK_UP or not p.alive or state == "held" then return end
  -- (only so long: the end of a grab may come without its thing, and then `hands` stays)
  if hands and frame < lifting then return end
  local at, found = {x = p.x, y = p.y, hw = (p.box_right - p.box_left) / 2 + REACH, hh = (p.box_bottom - p.box_top) / 2 + 4}
  for _, b in ipairs(hod.enemy_boxes(at) or {}) do
    local t, i = thing(b.enemy)
    if t and t.lift and i.grabbable then found = b.enemy break end
  end
  if not found and hod.things then          -- the game's own: candles, urns, clocks (an OpenHoD that can)
    if frame >= games_at then
      games, games_at = nil, frame + 6
      for _, c in ipairs(hod.things(at)) do
        if c.grabbable then games = c.thing break end
      end
    end
    found = games
  end
  -- (a chest's or a mirror's hint stands there: the button is theirs)
  if found and hod.pick_up_hint(p) == "shown" then near = found end
end

hod.on("input", function(p, held, pressed)
  local e, state = hod.held(p)
  if state == "held" and e == hands then
    if (pressed & USE) ~= 0 and (held & ITEM) == 0 then
      local t = thing(e)
      if (held & DOWN) ~= 0 and t then
        hod.release(p)
      elseif hod.throw(p, {vx = THROW_X * p.facing, vy = THROW_Y, through = false, target_damage = t and t.hit or GAMES_HIT}) then
        flying[e], hands = true, nil      -- (one of the game's breaks wherever it is put: it is thrown either way)
      end
    end
    return {buttons = held & ~(WEAPONS | USE), pressed = pressed & ~(WEAPONS | USE)}
  end
  if state ~= "held" and near and (pressed & USE) ~= 0 and (held & ITEM) == 0 and lift(p, near) then
    near = nil
    return {buttons = held & ~USE, pressed = pressed & ~USE}
  end
end)

hod.on("grabbed", function(p, e) if e then ended[e], asked[e], flew[e] = nil, nil, nil say("lifted", e, p) end end)
hod.on("thrown", function(p, e) if e then flew[e] = true say("thrown", e, p) end end)
hod.on("throw_land", function(p, e, surface) if e then say("landed (" .. surface .. ")", e, p) end end)

hod.on("grab_end", function(p, e, reason)
  if not e then return end
  local t = thing(e)
  -- (a fall of three seconds is no landing, but it has flown long enough)
  if t and t.breaks and (TOUCHED[reason] or reason == "time" and flew[e]) then ended[e] = {why = reason, at = frame} end
  say((reason == "released" and "put down" or TOUCHED[reason] and "stopped (" .. reason .. ")" or "dropped (" .. reason .. ")"), e, p)
  if not p.is_local then return end
  local threw, held = flying[e], e == hands
  flying[e] = nil
  if held then hands = nil end
  if not t then return end                -- (one of the game's: it breaks whatever ended it)
  if threw then
    if ended[e] then                      -- (whatever breaks it now, this PC strikes for it)
      asked[e] = true
      hod.break_thing(e)
    end
  elseif held and reason == "time" then   -- (nobody has to put it down after half a minute)
    lift(p, e)
  else                                    -- (a mod's own throw: nobody asks for its end)
    ended[e] = nil
  end
end)
-- A thrower who has left: nobody had it broken, so after a while its flight counts no more
hod.on("after_update", function(p)
  if not p.is_local then return end
  for e, how in pairs(ended) do
    if frame - how.at > SOON then ended[e] = nil end
  end
end)

-- Whatever broke it, it ends here, on every PC.
hod.on("death", function(e)
  local t = thing(e)
  if not t then return end
  say("broke (" .. (ended[e] and ended[e].why or "a blow") .. ")", e)
  -- One PC strikes the enemies: the one that had it broken; after a blow the one it belongs to (that may change right after a throw)
  local mine = asked[e] or not ended[e] and hod.owns(e) ~= false
  ended[e], asked[e] = nil, nil
  if t.blast and e.x and e.y then
    local record = hod.enemy_info(e).record
    blasts[#blasts + 1] = {x = e.x, y = e.y + t.mid, b = t.blast, who = called(e), mine = mine, record = record}
  end
end, {filter = {kind = "enemy"}})

hod.on("hit", function(_, target, lost, _, strike)
  local who = strike and strikes[strike]
  if not who then return end
  local i = hod.enemy_info(target)
  hod.log("info", string.format("things: the blast of %s hurt enemy #%s by %d, frame %d", who, i and i.number or "?", lost // 1, frame))
end)

-- What the enemies feel of a blast. Only a living player's strike counts, on that player's own PC.
local function strike(p, at)
  local size = at.b.size
  key = key % 40 + 1                      -- (a key each: two explosions at once both count)
  local s = hod.strike{owner = p, x = at.x, y = at.y, hw = size, hh = size, power = at.b.enemies, elements = hod.elements.fire,
                       key = 60 + key, ["repeat"] = 1, life = 0.1}
  if s then strikes[s] = at.who end
end

-- The living player with the lowest number is asked, one player only: the blast counts once
local function ask(p, at)
  local other
  for _, q in ipairs(hod.players()) do
    if not q.is_local and q.alive and (not other or q.index < other.index) then other = q end
  end
  if not other then return true end       -- (nobody lives: nobody can)
  if not hod.net.send(p, "blast", {to = other.index, x = at.x // 1, y = at.y // 1, record = at.record, who = at.who}) then return false end
  hod.log("info", string.format("things: player %s strikes for the blast of %s, frame %d", tostring(other.index), at.who, frame))
  return true
end

local function place(v) return math.type(v) and v > -1e5 and v < 1e5 end   -- (a number in a level: no text, no endless one)
hod.net.on("blast", function(sender, v)
  if sender.is_local or type(v) ~= "table" or type(v.record) ~= "string" then return end
  local t = THINGS[v.record]
  if t and t.blast and place(v.x) and place(v.y) and math.type(v.to) then
    favours[#favours + 1] = {to = v.to, x = v.x, y = v.y, b = t.blast, who = tostring(v.who):sub(1, 60), at = frame}
  end
end)

local function do_favours(p)
  local now = favours
  favours = {}
  for _, at in ipairs(now) do
    if at.to then
      if at.to == p.index and p.alive and at.b.enemies > 0 then strike(p, at) end
    elseif frame - at.at < 30 and not ask(p, at) then   -- (the link was busy: again at the next update)
      favours[#favours + 1] = at
    end
  end
end

hod.on("after_update", function(p)
  if not p.is_local then return end
  frame = frame + 1
  look(p)
  if #favours > 0 then do_favours(p) end
  if #blasts == 0 then return end
  local now = blasts
  blasts = {}
  for _, at in ipairs(now) do
    local b = at.b
    hod.log("info", string.format("things: blast of %s at %d, %d, frame %d", at.who, at.x // 1, at.y // 1, frame))
    if at.mine and b.enemies > 0 then
      if p.alive then strike(p, at)
      elseif not ask(p, at) then
        at.at = frame
        favours[#favours + 1] = at
      end
    end
    if p.alive and b.players > 0 and p.box_left <= at.x + b.size and p.box_right >= at.x - b.size and
        p.box_top <= at.y + b.size and p.box_bottom >= at.y - b.size and
        hod.hurt_self(p, b.players, {elements = hod.elements.fire, lethal = b.deadly}) then
      hod.log("info", string.format("things: the blast of %s hurt player %s by %d, frame %d", at.who, tostring(p.index), b.players, frame))
    end
  end
end)
