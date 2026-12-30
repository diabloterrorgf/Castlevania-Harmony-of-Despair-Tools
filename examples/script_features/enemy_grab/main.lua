-- Example: jump on an enemy, ride it, throw it (OpenHoD only: needs_features "enemy-grab" and "enemy-info";
-- spec v0.76 hod.enemy_info, v0.77 hod.grab).
--   Land on a small enemy: the player rides it.  Jump: throws it forward.  Down + Jump: climbs off.
-- Any enemy that answers grabbable works: the game's own, official DLC and mod enemies, most bosses once their intro is over.
-- On an OpenHoD with hod.things (spec v0.80) also the game's own candles, urns and clocks: hold Down beside one for half a
-- second to lift it over the head.  Jump throws it, Down + Jump lets it fall to pieces.
-- Each script runs on every PC of an online game, but grabs only for its own player (is_local).

local JUMP, DOWN = 0x10, 0x8        -- button bits of the input event
local MAX_W, MAX_H = 48, 72         -- the largest enemy this player can lift, px
local last_y                        -- its feet y one update ago (to know that it falls)
local me, falling                   -- this PC's player; true while it falls
local crouched = 0                  -- the updates it has held Down on the ground, for lifting a thing
local left, wait = nil, 0           -- the enemy it just got off, and the updates until it may ride that one again

-- The enemy right under the player's feet that it may ride, or nil. Shapes that guard (a shield) don't count.
local function under(p)
  local boxes = hod.enemy_boxes{x = p.feet_x, y = p.feet_y, hw = 10, hh = 10}
  for _, b in ipairs(boxes or {}) do
    if not b.guard and p.feet_y <= b.y0 + 14 and not (b.enemy == left and wait > 0) then
      local i = hod.enemy_info(b.enemy)
      if i and i.grabbable and (i.w or 999) <= MAX_W and (i.h or 999) <= MAX_H then return b.enemy end
    end
  end
end

-- Down held beside a thing of the game: the nearest one goes over the player's head.
-- (Asked when it is needed: hod.things finds nothing until the opening countdown ends, so a list made at the stage's start is empty.)
local function lift(p)
  crouched = (p.held & DOWN) ~= 0 and not falling and crouched + 1 or 0
  if crouched ~= 30 or not hod.things or hod.held(p) then return end
  for _, t in ipairs(hod.things{x = p.feet_x, y = p.feet_y - 16, hw = 16, hh = 24}) do
    if t.grabbable and t.w <= MAX_W and t.h <= MAX_H then return hod.grab(p, t.thing, {y = -56, time = 20}) end
  end
end

hod.on("stage_start", function() me, last_y, falling, left, wait, crouched = nil, nil, false, nil, 0, 0 end)

hod.on("after_update", function(p)
  if not p.is_local or not p.alive then return end
  local y = p.feet_y
  falling = last_y ~= nil and y > last_y + 0.5
  me, last_y = p, y
  if wait > 0 then wait = wait - 1 end
  lift(p)
  if not falling or hod.held(p) then return end      -- (hod.held: also while the thrown enemy still flies)
  local e = under(p)
  if not e then return end
  -- y 0: the feet on the top of its body. After 8 s it shakes the player off by itself.
  local ok, why = hod.grab(p, e, {mode = "ride", y = 0, time = 8})
  if not ok then hod.log("info", "no grab: " .. why) end
end)

-- Landing on an enemy must not hurt: the contact is refused while the player comes down on it.
hod.on("hurt", function(target, source)
  if not source or not falling or target ~= me then return end   -- (target: a mod's own enemy too)
  if source == under(target) or (source == left and wait > 0) then return {cancel = true} end
end)

hod.on("input", function(p, held, pressed)
  if (pressed & JUMP) == 0 then return end
  local e, state = hod.held(p)
  if not e or state ~= "held" then return end
  if (held & DOWN) ~= 0 then
    hod.release(p)
  else
    -- Damage is a strike's power at four moments; leave one out and that moment does none.
    -- (A thing of the game has no HP: only target_damage counts, and it breaks at the first thing it meets.)
    hod.throw(p, {vx = 600 * p.facing, vy = -150,
                  target_damage = 60,                    -- every enemy it hits, once each
                  hit_damage = 20,                       -- the thrown enemy, for each enemy it hits
                  land_damage = {floor = 40, wall = 80}  -- the thrown enemy, once; nothing at a ceiling
                 })
  end
  return {consume = true}                                -- (the game doesn't see this Jump)
end)

-- The events come on every PC, so effects and sounds made here are seen by everyone.
hod.on("throw_hit", function(p, e, target) hod.log("info", "the thrown enemy hit another one") end)
hod.on("grab_end", function(p, e, reason)
  hod.log("info", "grab over: " .. reason)
  -- Enemies are no floors: after climbing off, the player falls past this one and must not land on it again at once.
  if p.is_local then left, wait = e, 60 end
end)
