-- Example: a thrown sub-weapon as a Lua actor. hodmod.json beside this file is the whole mod: the item "blade", its art
-- (a recipe that reads the player's own Rusty disk image) and this script. README.md explains it step by step.
--
-- What it does: the mod's own sub-weapon is answered "handled", so the game plays the throw pose, spends its MP and makes
-- no shot of its own. When the throw reaches the frame where the game would have made its object, cast_fire gives the
-- place and facing; the script makes a blade there that flies, spins, hits each enemy once (the game's own collider,
-- hod.strike), and bursts on a wall, a floor or its first hit. Every machine runs the cast (a remote player's copy too),
-- so every screen draws the blade; only the thrower's machine makes the hits.
--
-- The art: Rusty's PAGE2 sheet, output frames in the recipe's order:
--   0      PAGE2 frame 51, the four-point star (origin "center": it spins about its middle)
--   1 - 4  PAGE2 frames 40 - 43, the small burst

local BLADE = hod.item("blade")   -- the mod's item (its "id" in hodmod.json): a value, compared with ==
local SPR = hod.sprite(hod.data("assets").sprites["blade"].path)   -- the item's art

local STAR, BURST = 0, {1, 2, 3, 4}
local SPEED = 360            -- px/s along its facing
local LIFE = 1.0             -- s before it bursts on its own
local SPIN = 18              -- radians/s
local SCALE = .5             -- the PAGE2 star is 64 px wide: half size
local HALF = 10              -- the hit box's half size (px)
local BURST_TICKS = 3        -- 60 Hz ticks per burst frame
local POWER_MIN = 1

-- The item is the mod's own: answer every cast of it "handled" (no native object; the game's MP and throw pose stay).
-- A claim is declared once and read without running Lua, so a busy script never turns the cast into a native one.
hod.claim_skill{item = BLADE, result = "handled"}

local next_key = 0   -- each blade hits with a key of its own: blades that share one would not hit an enemy again so soon

local live = {}   -- [player handle] = {actor, ...}
local by_strike = {}   -- [strike] = the blade that made it (the hit event names the strike)

-- A hit by one of the blades (the thrower's machine only, where strikes are made): mastery, and the blade bursts.
-- (The hit event's 5th argument is the strike.)
hod.on("hit", function(attacker, target, hp, elements, strike)
  local a = strike and by_strike[strike]
  if not a then return end
  if attacker and attacker.is_local then hod.add_mastery(attacker, BLADE, 1) end
  a.hit = true
end)

local function list_of(p)
  local l = live[p]
  if not l then l = {} live[p] = l end
  return l
end

-- 1. The throw frame: the place and facing the game would have used for its own object.
hod.on("cast_fire", function(p, e)
  local l = list_of(p)
  if #l >= 4 then return end   -- (a cap of your choice: Rusty throws one at a time)
  l[#l + 1] = {x = e.x, y = e.y, dir = e.dir, level = e.level, age = 0, spin = 0, key = next_key}
  next_key = (next_key + 1) % 120   -- (hod.strike takes 0 to 127; 120 and up are hod.throw's)
end, {filter = {item = BLADE}})

local function burst(a)
  a.burst = 0
  a.strike = nil
  for _, s in ipairs(a.strikes or {}) do by_strike[s] = nil end   -- (a later hit of an old strike is ignored)
  a.strikes = nil
end

-- 2. Each update of the thrower (on every machine): move, test terrain, hit, draw.
hod.on("after_update", function(p, dt)
  local l = live[p]
  if not l or #l == 0 then return end
  local mine = p.is_local == true
  local keep = {}
  for _, a in ipairs(l) do
    a.age = a.age + dt
    if not a.burst then
      -- a hit since the last update (the hit event above): one hit ends the blade (a pierce would leave this out)
      if a.hit then
        burst(a)
      else
        a.x = a.x + a.dir * SPEED * dt
        a.spin = a.spin + SPIN * dt
        if hod.wall(a.x + a.dir * HALF, a.y) or (hod.floor_push(a.x, a.y) or 0) ~= 0 or a.age >= LIFE then
          burst(a)
        elseif mine then
          -- the power: the game's own formula for this item at the cast's level (nil outside a game call: try again)
          a.power = a.power or hod.skill_power(p, BLADE, a.level)
          a.strike = hod.strike{owner = p, x = a.x, y = a.y, hw = HALF, hh = HALF,
                                power = math.max(POWER_MIN, math.floor(math.abs(a.power or POWER_MIN))),
                                life = .05, key = a.key, ["repeat"] = LIFE}
          if a.strike then
            by_strike[a.strike] = a
            a.strikes = a.strikes or {}
            a.strikes[#a.strikes + 1] = a.strike
          end
        end
      end
    end
    if a.burst then
      a.burst = a.burst + dt * 60
      local f = BURST[math.floor(a.burst / BURST_TICKS) + 1]
      if f then
        hod.draw(SPR, f, a.x, a.y)
        keep[#keep + 1] = a
      end
    else
      hod.draw(SPR, STAR, a.x, a.y, {angle = a.spin * a.dir, scale_x = SCALE, scale_y = SCALE, flip = a.dir < 0})
      keep[#keep + 1] = a
    end
  end
  live[p] = keep
end)

-- 3. A new stage (or a reload) starts empty.
hod.on("stage_start", function() live = {} by_strike = {} end)
