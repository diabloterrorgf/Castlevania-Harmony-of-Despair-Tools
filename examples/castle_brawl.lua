-- Castle Brawl Example
-- WHAT TO LOOK AT: there are five coins, and beaten dogs leave them. A coin nobody takes in time is gone, and another dog has
-- it. Hit another player, and one of theirs flies out. Who holds all five wins at once; after three minutes whoever has most does. Hit the
-- block in the middle with your head: every dog that stands on something topples over. Left and right are joined.
--
-- Who decides: the host's PC keeps the round (S below) and sends it to everybody. A player's own PC decides what that player
-- does: touching a coin, hitting the block, being knocked out. It tells the host with hod.net.send.
--@spawn @DOG@
local DOG = "@DOG@"
local LEFT, RIGHT, TOP = @LEFT@, @RIGHT@, @TOP@        -- the hall, in pixels
local BLOCK = { @BLOCK@ }                    -- left, top, right, bottom
local LOOKS = { @LOOKS@ }    -- what stands in its place after each blow
local SHELVES = { @SHELVES@ }    -- left, right, top
local STARTS = { @STARTS@ }
local HOLES = { @HOLES@ }                    -- where the dogs come out: x, y, facing
local TUNNEL = @TUNNEL@
local COINS = 5                          -- in a round
local ROUND = 180                        -- seconds a round lasts at most (its own clock)
local EARLIER = 9                        -- in Survival it is over so much sooner: at 180 s the game ends the round by its own scores
local LIFE, BLINK = 8, 3                 -- seconds a coin lies there; it blinks for the last ones
local COLOURS = { 0xFF7FB4FF, 0xFFFF8C8C, 0xFF9CE68C, 0xFFFFD86B, 0xFFD9A0FF, 0xFFFFB37A }

-- The round. coins: {id, x, y, vx, vy} each, as it was thrown (every PC lets it fly by itself); made: how many are out of the dogs (lying or held);
-- score: by the player's number as text; blows: how often the block was hit in all; by: who hit it last; winner: a
-- player's number, OPEN or DRAW.
local OPEN, DRAW = -1, -2
-- left: seconds of the round.
local S = { coins = {}, left = ROUND + 4, next_id = 1, made = 0, score = {}, blows = 0, broken = 0, by = -1, winner = OPEN }
local now = 0
local survival = nil                     -- the mode, known from this PC's first update on

local function key(i) return "p" .. i end

-- Everybody's number (p.index), the lowest first. Who isn't in the game's list counts for ten seconds more: somebody may be
-- missing for a moment, or while dead.
local seen = {}
local function everybody()
  for _, p in ipairs(hod.players()) do seen[p.index] = now end
  local list = {}
  for index, at in pairs(seen) do
    if now < at + 10 then list[#list + 1] = index else seen[index] = nil end
  end
  table.sort(list)
  return list
end

-- 1, 2, ..: which player somebody is, for texts. (index is the game's own number: from 0 offline, from 32 in an online room)
local function place(index)
  local n = 1
  for _, i in ipairs(everybody()) do
    if i < index then n = n + 1 end
  end
  return n
end

-- One line in the game's log for each thing that happens (the host's PC only)
local function note(...) hod.log("info", "brawl:", ...) end

local function me()
  for _, p in ipairs(hod.players()) do
    if p.is_local then return p end
  end
end

-- ---------------------------------------------------------------- the host
local dirty, sent_at = true, -10         -- the round has to go out
local tickets, next_dog, dogs_made = {}, 4, 0
local round_ends = nil                   -- a draw: when the next round begins; Survival: when the game ends
local refused = nil                      -- why it didn't end
local gone_at = {}                       -- when each coin is gone, by its id

local function throw_coin(x, y, vx, vy)
  x = math.max(LEFT + TUNNEL + 12, math.min(RIGHT - TUNNEL - 12, x))    -- never in a tunnel
  S.coins[#S.coins + 1] = { S.next_id, math.floor(x), math.floor(y), math.floor(vx), math.floor(vy) }
  gone_at[S.next_id] = now + LIFE
  note("coin", S.next_id, "out at", math.floor(x), math.floor(y))
  S.next_id = S.next_id + 1
  dirty = true
end

-- Somebody holds all five, or the time is up: who has most? (By the score, not by hod.players(): the dead count too)
local function count()
  local best, who = 0, DRAW
  for k, n in pairs(S.score) do
    if n > best then best, who = n, tonumber(k:sub(2)) elseif n == best then who = DRAW end
  end
  if S.winner ~= OPEN or best < COINS and S.left > 0 then return end
  S.winner, dirty = who, true
  note(who == DRAW and "a draw" or "player " .. place(who) .. " wins with", best)
end

local function old_coins()
  for i = #S.coins, 1, -1 do
    local at = gone_at[S.coins[i][1]]
    if not at then                       -- (this PC became the host in the middle of the round)
      gone_at[S.coins[i][1]] = now + LIFE
    elseif now >= at then
      note("coin", S.coins[i][1], "is gone")
      table.remove(S.coins, i)
      S.made, dirty = S.made - 1, true   -- the next beaten dog has it
    end
  end
end

-- Who has left the game takes no coin along: the dogs have theirs again.
local function leavers()
  local here = {}
  for _, index in ipairs(everybody()) do here[key(index)] = true end
  for k, n in pairs(S.score) do
    if not here[k] then
      if S.winner == OPEN then S.made = S.made - n end
      S.score[k], dirty = nil, true
    end
  end
end

local function alive_dogs()
  local n = 0
  for i = #tickets, 1, -1 do
    local e = hod.spawned(tickets[i])    -- nil: not there yet, false: gone or refused
    if e == false or (e and not e.alive) then table.remove(tickets, i) else n = n + 1 end
  end
  return n
end

local function send_dogs()
  if S.winner ~= OPEN or now < next_dog then return end
  if alive_dogs() >= math.min(2 + now // 25, 5) then return end
  local h = HOLES[dogs_made % #HOLES + 1]
  local ticket = hod.spawn_enemy(DOG, h[1], h[2], { facing = h[3] })
  if ticket then
    tickets[#tickets + 1] = ticket
    dogs_made = dogs_made + 1
  end
  next_dog = now + math.max(1.5, 4 - now / 40)
end

local function put_block()                                             -- the block as it is after S.broken blows
  if S.broken == 0 then
    hod.restore_blocks(BLOCK[1], BLOCK[2], BLOCK[3], BLOCK[4])
  else
    local l = LOOKS[S.broken]
    hod.copy_blocks(l[1], l[2], l[3], l[4], BLOCK[1], BLOCK[2])
  end
end

local function new_round()
  S.coins, S.made, S.score, S.winner, S.broken, S.left = {}, 0, {}, OPEN, 0, ROUND
  round_ends, dirty = nil, true
  put_block()
end

-- The round is decided. Co-op: a winner opens the chest, a draw is played once more. Survival: the game's own end, with the coins as points.
local function after_round()
  round_ends = round_ends or now + (survival and 2 or 4)               -- (here, so that a new host goes on with it)
  if now < round_ends then return end
  if not survival then
    if S.winner == DRAW then new_round() end
    return
  end
  local points = {}
  for k, n in pairs(S.score) do points[tonumber(k:sub(2))] = n end
  local ok, why = hod.end_survival(points)                             -- (most points win; equal: all of them; nobody has any: a draw)
  if not ok and why ~= refused then
    refused = why
    note("the round doesn't end:", why)
  end
end

hod.net.on("coin", function(sender, id)
  if not hod.is_host() or S.winner ~= OPEN then return end
  for i, c in ipairs(S.coins) do
    if c[1] == id then
      table.remove(S.coins, i)
      local k = key(sender.index)
      S.score[k] = (S.score[k] or 0) + 1
      note("coin", id, "to player", place(sender.index))
      dirty = true
      return
    end
  end
end)

hod.net.on("blow", function(sender, blows)                             -- blows: how many the sender has seen, so two at once are one
  if not hod.is_host() or blows ~= S.blows or S.broken >= #LOOKS then return end
  note("blow", S.broken + 1, "by player", place(sender.index))
  S.blows, S.broken, S.by, dirty = S.blows + 1, S.broken + 1, sender.index, true
  put_block()
end)

hod.net.on("lost", function(sender, at)                                -- hit by a player, knocked out or dead: one coin flies out
  if not hod.is_host() or type(at) ~= "table" or type(at[1]) ~= "number" or type(at[2]) ~= "number" then return end
  local k = key(sender.index)
  if S.winner == OPEN and (S.score[k] or 0) > 0 then
    S.score[k] = S.score[k] - 1
    note("player", place(sender.index), "loses a coin")
    local angle = math.rad(20 + 140 * hod.rand())                      -- anywhere upwards
    throw_coin(at[1], at[2], 230 * math.cos(angle), -230 * math.sin(angle))
  end
end)

hod.on("death", function(e)
  if not hod.is_host() or S.winner ~= OPEN or S.made >= COINS then return end
  S.made = S.made + 1
  throw_coin(e.x or (LEFT + RIGHT) / 2, (e.y or TOP + 64) - 10, 0, -120)
end, { filter = { kind = "enemy" } })

-- ---------------------------------------------------------------- every PC
local seen_blows, flash = 0, 0
local ended = false                      -- this PC has seen the winner

local function stands(e)                 -- its feet are on a shelf or the ground (e.on_floor is for the game's own enemies only)
  for _, s in ipairs(SHELVES) do
    if math.abs(e.y - s[3]) <= 4 and e.x > s[1] - 12 and e.x < s[2] + 12 then return true end
  end
  return false
end

local function changed(p)                -- something new in the round, seen by this PC
  if S.blows > seen_blows then
    seen_blows, flash = S.blows, 0.25
    if p and S.by == p.index then        -- the one who hit the block topples the dogs: a weak blow
      for i, e in ipairs(hod.actors({ kind = "enemy" }) or {}) do
        if e.alive and stands(e) then
          hod.strike({ owner = p, x = e.x, y = e.y - 10, hw = 14, hh = 14, power = 3, target = e, key = 20 + i % 100, life = 0.1 })
        end
      end
    end
  end
  if S.winner >= 0 and not ended then
    ended = true
    if not survival then hod.clear_stage() end                         -- Co-op: the chest appears, and opening it ends the level for all
  elseif S.winner == OPEN then
    ended = false
  end
end

hod.net.on("round", function(_, s)
  if hod.is_host() or type(s) ~= "table" or type(s.coins) ~= "table" then return end
  S = s
end)

-- Players hurt each other. In Survival the game does it itself. In Co-op it asks this event, then drops the blow: when no
-- "hit" follows within three frames, the player's own PC deals it.
local blow, spared, loses, paid = nil, 0, false, 0       -- loses: a coin of this PC's player flies out; paid: seconds in which a blow's coin counts for the knock-out or death it brings, too
hod.on("hurt", function(target, source, amount, _, _, by)
  if target ~= me() then return end                                    -- (also asked for enemies)
  if by and by ~= target then
    if spared <= 0 and not blow then blow = { amount = math.min(amount, target.hp_max * 0.3), frames = 3 } end
  elseif source ~= target then
    return { amount = target.hp_max * 0.2 }                            -- a dog's touch: the same for every character, and it may kill
  end
end)

hod.on("hit", function(attacker, target)
  if target == me() and attacker ~= target then
    if blow then loses, paid = true, 0.6 end                           -- (blow: it was a player)
    blow, spared = nil, 0.6
  end
end)

-- The coins fly on every PC by themselves, from how they were thrown: gravity, and a bounce on shelves and walls.
local flying = {}                        -- by id: {x, y, vx, vy, age}

local function fly(dt)
  local there = {}
  for _, c in ipairs(S.coins) do
    local f = flying[c[1]] or { x = c[2], y = c[3], vx = c[4], vy = c[5], age = 0 }
    f.age = f.age + dt
    if not f.rests then
      local y = f.y
      f.vy = math.min(f.vy + 700 * dt, 400)
      f.x, f.y = f.x + f.vx * dt, f.y + f.vy * dt
      if f.x < LEFT + TUNNEL + 8 then f.x, f.vx = LEFT + TUNNEL + 8, math.abs(f.vx) end
      if f.x > RIGHT - TUNNEL - 8 then f.x, f.vx = RIGHT - TUNNEL - 8, -math.abs(f.vx) end
      if f.y < TOP + 60 then f.y, f.vy = TOP + 60, math.abs(f.vy) end
      for _, s in ipairs(SHELVES) do
        if f.vy > 0 and y <= s[3] and f.y >= s[3] and f.x >= s[1] and f.x < s[2] then
          f.y, f.vx, f.vy = s[3], f.vx * 0.6, -f.vy * 0.5
          f.rests = f.vy > -40
          break
        end
      end
    end
    there[c[1]] = f
  end
  flying = there
end

local died = false                       -- this PC's player is dead
local claimed, last_top, out_rest, block_rest = {}, 0, 0, 0       -- block_rest: seconds until this player can hit the block again: one jump, one blow

hod.on("after_update", function(p, dt)
  if not p.is_local then return end
  if survival == nil then
    survival = not hod.skeletons_go_on()                               -- (no in Survival, where nobody becomes a skeleton)
    if survival and hod.is_host() then S.left = S.left - EARLIER end
  end
  changed(p)
  fly(dt)
  if hod.is_host() and (dirty or now > sent_at + 1) then               -- (a dead host too)
    if hod.net.send(p, "round", S) then dirty, sent_at = false, now end
  end
  paid = paid - dt
  if not p.alive then                    -- a coin poorer; the player gets up again, in Co-op as a skeleton, and fights on
    if not died then died, blow, loses = true, nil, loses or paid <= 0 end
    if loses and hod.net.send(p, "lost", { math.floor(p.x), math.floor(p.y) - 8 }) then loses = false end
    return
  end
  died = false

  spared = spared - dt
  if blow then
    blow.frames = blow.frames - 1
    if blow.frames <= 0 then
      hod.hurt_self(p, math.max(1, math.floor(blow.amount)))
      blow, spared, loses, paid = nil, 0.6, true, 0.6
    end
  end
  out_rest = out_rest - dt
  local out = out_rest <= 0 and p.hp <= 1               -- (once: the healing takes a frame or two)
  if out then out_rest = 1 end
  if loses or out and paid <= 0 then
    if hod.net.send(p, "lost", { math.floor(p.x), math.floor(p.y) - 8 }) then loses = false end
  end

  -- knocked out: back at a start with full HP, one coin poorer
  if out then
    local s = STARTS[p.index % #STARTS + 1]
    hod.anchor(p, s[1], s[2] - 1 - (p.feet_y - p.y), 0.1)
    hod.heal(p, p.hp_max)
    hod.damage_rule({ target = p, cancel = true, seconds = 2 })
    return
  end

  -- out at one side, in at the other
  if p.x < LEFT - 8 then
    hod.anchor(p, RIGHT, p.y, 1 / 60)
  elseif p.x > RIGHT + 8 then
    hod.anchor(p, LEFT, p.y, 1 / 60)
  end

  -- a coin
  for _, c in ipairs(S.coins) do
    local f = flying[c[1]]               -- (not in the first moment: who lost it would have it back at once)
    if f and f.age > 0.4 and p.box_right > f.x - 8 and p.box_left < f.x + 8 and p.box_bottom > f.y - 18 and p.box_top < f.y and now > (claimed[c[1]] or 0) then
      if hod.net.send(p, "coin", c[1]) then claimed[c[1]] = now + 1 end                 -- (asked again when nothing came of it)
    end
  end

  -- the block, hit with the head on the way up
  local rising = last_top - p.box_top > 0.5
  last_top, block_rest = p.box_top, block_rest - dt
  if rising and S.broken < #LOOKS and block_rest <= 0 and p.box_right > BLOCK[1] and p.box_left < BLOCK[3] and
     p.box_top <= BLOCK[4] + 6 and p.box_top > BLOCK[4] - 12 then
    if hod.net.send(p, "blow", S.blows) then block_rest = 0.8 end
  end
end)

hod.every(0.25, function()
  now, S.left = now + 0.25, S.winner == OPEN and S.left - 0.25 or S.left
  if not hod.is_host() then return end
  send_dogs()
  leavers()
  old_coins()
  count()
  if S.winner ~= OPEN then after_round() end
end)

-- ---------------------------------------------------------------- the picture
local function disc(x, y, rx, ry, colour, space)
  local q = {}
  local px, py = { -1, -0.7, 0, 0.7, 1 }, { 0, 0.7, 1, 0.7, 0 }
  for i = 1, 4 do
    q[#q + 1] = { x + px[i] * rx, y - py[i] * ry, colour }
    q[#q + 1] = { x + px[i + 1] * rx, y - py[i + 1] * ry, colour }
    q[#q + 1] = { x + px[i + 1] * rx, y + py[i + 1] * ry, colour }
    q[#q + 1] = { x + px[i] * rx, y + py[i] * ry, colour }
  end
  hod.overlay.quads(q, { space = space })
end

local function coin(x, y, r, turn, space)
  disc(x, y, r * turn + 1, r + 1, 0xFF1C1210, space)
  disc(x, y, r * turn, r, 0xFFCE9E3E, space)
  disc(x - r * 0.1 * turn, y - r * 0.1, r * 0.66 * turn, r * 0.66, 0xFFFFE28C, space)
end

local clock = 0
hod.on("frame", function(_, dt)
  if not hod.overlay.ready() then return end
  clock, flash = clock + dt, flash - dt
  for _, c in ipairs(S.coins) do
    local f = flying[c[1]]
    if f and (f.age < LIFE - BLINK or f.age * 8 % 2 < 1) then coin(f.x, f.y - 8, 7, math.max(0.15, math.abs(math.cos(clock * 2.5 + c[1]))), "world") end
  end
  if flash > 0 then
    local a = math.floor(flash * 400) << 24 | 0xFFFFFF
    hod.overlay.quads({ { 0, 0, a }, { 1280, 0, a }, { 1280, 720, a }, { 0, 720, a } }, { space = "screen" })
  end
  local list = everybody()
  for i, index in ipairs(list) do
    local x, k, colour = 640 + (i - (#list + 1) / 2) * 150, key(index), COLOURS[(i - 1) % #COLOURS + 1]
    hod.overlay.text(x - 60, 672, "P" .. i, { size = 2, space = "screen", outline = true, color = colour })
    for n = 1, COINS do
      if n <= (S.score[k] or 0) then coin(x - 32 + 17 * n, 682, 7, 1, "screen") else disc(x - 32 + 17 * n, 682, 7, 7, 0x90000000, "screen") end
    end
  end
  for n = 1, COINS do                    -- the coins that are still to come
    local x = 640 + (n - (COINS + 1) / 2) * 20
    if n > S.made then coin(x, 52, 7, 1, "screen") else disc(x, 52, 7, 7, 0x90000000, "screen") end
  end
  local s = math.max(0, math.min(ROUND, math.ceil(S.left)))
  local time = string.format("%d:%02d", s // 60, s % 60)
  hod.overlay.text(640 - hod.overlay.text_width(time, { size = 2 }) / 2, 8, time, { size = 2, space = "screen", outline = true, color = s <= 10 and 0xFFFF7060 or 0xFFFFFFFF })
  local text = S.winner == DRAW and (survival and "A DRAW!" or "A DRAW! Once more") or S.winner >= 0 and ("PLAYER " .. place(S.winner) .. (survival and " WINS!" or " WINS! Open the chest")) or
    clock < 6 and "Five coins. Who holds most of them wins!" or
    clock < 13 and "Beat dogs for coins. Hit the block from below." or nil
  if text then
    hod.overlay.text(640 - hod.overlay.text_width(text, { size = 3 }) / 2, 74, text, { size = 3, space = "screen", outline = true })
  end
end)
