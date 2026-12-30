
-- Fading copies of itself that lie where it has just been, in the states of COPIES. The script before this one says:
--   COPIES = {states = {leap = 2}, pictures = {spin = true}, solid = 77, weak = 23, fades = seconds or nil}
--     states: how many 60ths of a second lie between two copies there. pictures: what it shows there; each needs a twin called name .. "_r" that looks to the right
--     (the book's "flipped"), as the game mirrors an enemy but never its parts. {dart = "flame"}: its copies show "flame" meanwhile ("flame_r"). solid, weak: percent, the newest copy and the oldest. fades: all are gone so long after they began
--   me.tilt = degrees where it turns its picture. And the book has "parts": {"copy": {"count": 8, ...}}: seven copies, the oldest first, and the last is the enemy itself:
-- the game draws every part in front of the enemy's own picture, which is not seen meanwhile (its boxes stay as they are)
--   me.side = 1 while it looks right, -1 left, where it keeps that: with no player to go by the copies look that way. Without it: to the left.
-- To know: a state that holds in me:wait isn't followed, and one after the copies that begins with me:wait leaves them there until the wait is over. When the copies end, the
-- enemy is put to opacity 100 after the next state's own on_enter: don't fade it there. Other rows in "parts": what lies before the enemy comes after "copy", what lies behind it before.
local COPY = 8
local COPY_NEAR = 16                                 -- pixels: copies closer than that lie over each other, so each is weaker: together they are as solid as one
local COPY_LEAPS = 900                               -- pixels a second: faster is no flight, another PC has it elsewhere. Then the copies go along

local function copies_end(me, gone)                  -- (me.copying: its looks and this go to the other PCs with each state. So one may have to take copies away that it never laid)
  if me.copying then
    for n = 1, COPY do me:part_show("copy", n, false) end
    me:opacity(100)
    me.copying = false
  end
  me.copies = gone
end

local function copied(me, state, begins)             -- once in each frame, when the state has done its own (on every PC: me.copies is each one's own)
  local every, c = COPIES.states[state], me.copies
  if not every or not COPIES.pictures[me.picture] then return copies_end(me) end
  if c and c.gone then return copies_end(me, c) end
  local dt, x, y = me:frame_time(), -me:dx("home"), -me:dy("home")
  if not c then
    c = {at = 0, x = x, y = y, step_x = 0, step_y = 0, trail = {}, plays = {}}
    me.copies = c
  else
    c.at = c.at + dt
  end
  local fade = COPIES.fades and 1 - c.at / COPIES.fades or 1
  if fade <= 0 then
    return copies_end(me, {gone = true})
  end
  if not me.copying then
    me:opacity(0)
    me.copying, c.plays = true, {}
  end
  if begins then c.plays[0] = nil end                -- (another PC's word may have given the last part another picture)
  local trail, to = c.trail, me:dx("player")
  if math.max(math.abs(x - c.x), math.abs(y - c.y)) > COPY_LEAPS * dt then
    for _, was in ipairs(trail) do was.x, was.y = was.x + x - c.x - c.step_x, was.y + y - c.y - c.step_y end      -- (less its own way in this frame)
  else
    c.step_x, c.step_y = x - c.x, y - c.y
  end
  c.x, c.y = x, y
  if to ~= 0 then c.side = me:facing_player() == (to > 0) and 1 or -1 elseif not c.side or not me:has_player() then c.side = me.side or c.side or -1 end
  local other, twin = COPIES.pictures[me.picture], c.side > 0 and "_r" or ""
  local name = me.picture .. twin
  if not c.show or c.show.name ~= name then c.show = {name = name, copy = (other == true and me.picture or other) .. twin} end      -- (a table of its own each time, so a copy knows it anew)
  trail[#trail + 1] = {at = c.at, x = x, y = y, turn = me.tilt or 0, show = c.show}
  local places, i = {}, #trail
  for n = 0, COPY - 1 do                             -- (from itself back to the oldest)
    local at = c.at - n * every / 60
    while i > 1 and trail[i].at > at + 0.0001 do i = i - 1 end
    local older, newer = trail[i], trail[i + 1] or trail[i]
    local born = older.at <= at + 0.0001
    me:part_show("copy", COPY - n, born)
    if born then
      local part = math.max(0, math.min(1, (at - older.at) / math.max(newer.at - older.at, 0.0001)))
      local turn = older.show == newer.show and (newer.turn - older.turn + 180) % 360 - 180 or 0
      local place = {x = older.x + (newer.x - older.x) * part, y = older.y + (newer.y - older.y) * part}
      places[n] = place
      me:part_move("copy", COPY - n, place.x - x, place.y - y, older.turn + turn * part)
      if c.plays[n] ~= older.show then               -- (so late as it is behind: it shows what the enemy showed then)
        c.plays[n] = older.show
        me:part_play("copy", COPY - n, n == 0 and older.show.name or older.show.copy)
      end
    end
  end
  me:part_opacity("copy", COPY, 100)
  local behind, last = 0, nil
  for n = COPY - 1, 1, -1 do
    local place = places[n]
    if place then
      local seen = (COPIES.solid + (COPIES.weak - COPIES.solid) * (n - 1) / (COPY - 2)) / 100 * fade
      local near = last and math.max(0, 1 - math.sqrt((place.x - last.x) ^ 2 + (place.y - last.y) ^ 2) / COPY_NEAR) or 0
      me:part_opacity("copy", COPY - n, 100 * math.max(0, 1 - (1 - seen) / (1 - behind * near)))
      behind, last = seen, place
    end
  end
  while #trail > 2 and trail[2].at < c.at - (COPY - 1) * every / 60 do table.remove(trail, 1) end
end

for name, state in pairs(enemy.states) do            -- (each keeps the frames it has: nothing it does changes)
  local function after(run, begins)
    return run and function(me)
      local to = run(me)
      copied(me, name, begins)
      return to
    end
  end
  if type(state) == "table" then
    state.on_enter, state.each_frame = after(state.on_enter, true), after(state.each_frame)
  else
    enemy.states[name] = after(state)
  end
end
