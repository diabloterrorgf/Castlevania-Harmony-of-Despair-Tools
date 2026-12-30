-- Arma Custos on the behaviour API: the proof (spec step 3), side by side with the compiled feature "arma-custos"
-- (tools/hodproxy/glyphs.h, ported from DanaCrysalis's CVHDmods with her permission). The same rules:
--   a cast of the glyph by this machine's live player starts a live STR bonus for `seconds` (a recast restarts it):
--   the level value (str_level1..str_max over the glyph level 1..9) x (1 + missing_hp_bonus x the missing HP
--   fraction), x custos_pair_multiplier while equipment slots 0 and 1 hold the two Custos items (either way round).
--   It is a str modifier (hod.modifier: the game's STR total and the status screen's summary), updated every frame of
--   that player; one mastery point per `mastery_every_seconds` of buff (4 a frame at most). It ends at death, at the
--   end of its time or of the stage. A frame of 0.25 s or more (a hitch or a pause, clamped by the engine) runs no
--   timer, as the compiled one. The glyph makes no native object: claimed "handled".
-- The cast art (the proof's second part), glyphs.h's numbers: OoE's sprite file (the Mod Loader serves it with the
-- player's OoE data only), for any player this machine sees cast it: Cerberus's head behind her for the buff's length
-- (facing her way, OoE's pose loop, fading in over 0.3 s and out over its last second; a recast keeps its clock) and a
-- ring burst (additive). Times in 60 Hz frames.
-- Differences: the bonus follows HP once a frame (the compiled one at every STR read).
local S = hod.data("settings")
local GLYPH, SECONDS, STR1, STRMAX = hod.item("arma-custos"), S.seconds, S.str_level1, S.str_max
local MISSING = S.missing_hp_bonus or 0
local PAIR = S.custos_pair_multiplier or 1
local ITEM_A, ITEM_B = S.custos_item_a and hod.item(S.custos_item_a), S.custos_item_b and hod.item(S.custos_item_b)   -- (game: names)
local MASTERY_EVERY = S.mastery_every_seconds or 1.5
assert(GLYPH, "the mod's item arma-custos is missing")
assert(type(SECONDS) == "number" and SECONDS >= 1 and SECONDS <= 3600, "settings: seconds 1..3600")
assert(type(STR1) == "number" and STR1 >= 0 and STR1 <= 999, "settings: str_level1 0..999")
assert(type(STRMAX) == "number" and STRMAX >= 0 and STRMAX <= 999, "settings: str_max 0..999")
assert(type(MISSING) == "number" and MISSING >= 0 and MISSING <= 10, "settings: missing_hp_bonus 0..10")
assert(type(PAIR) == "number" and PAIR >= 0 and PAIR <= 10, "settings: custos_pair_multiplier 0..10")
assert(type(MASTERY_EVERY) == "number" and MASTERY_EVERY >= 0.1 and MASTERY_EVERY <= 600,
       "settings: mastery_every_seconds 0.1..600")
-- The glyph is claimed at load ("handled": no native object, no MP cost of ours): as a package, the Mod Loader adds
-- its row pre-claimed "refuse", and only the mod's own claim upgrades it (a cast handler alone never sees the cast;
-- K7 C1, 2026-12-01). Without a row (bh_proof's copy) it is a plain handled claim.
hod.claim_skill{item = GLYPH, result = "handled"}

local buffs = {}   -- [player] = {level, remaining, mastery, mod}
local fx = {}      -- [player] = {visual, shown, ring, drawn}

local function opt(k, lo, hi, d, whole)
  local v = S[k]
  if v == nil then return d end
  assert(type(v) == "number" and v >= lo and v <= hi and (not whole or math.type(v) == "integer"),
         "settings: " .. k .. " " .. lo .. ".." .. hi)
  return v
end
local L = {ring_frames = opt("ring_frames", 1, 64, 6, true), ring_a0 = opt("ring_a0", 0, 255, 0, true),
           ring_b0 = opt("ring_b0", 0, 255, 6, true), head0 = opt("head0", 0, 255, 12, true),
           ring_step = opt("ring_step", 0.25, 60, 2), ring_b_delay = opt("ring_b_delay", 0, 120, 4),
           head_step = opt("head_step", 0.25, 60, 3), head_x = opt("head_offset_x", -256, 256, -20),
           head_y = opt("head_offset_y", -256, 256, -42), head_opacity = opt("head_opacity", 0, 1, 0.75), loop = {}}
local LOOP = {0, 1, 0, 1, 0, 1, 2, 1, 0, 1, 0, 1}   -- (OoE animation 1: frames 6, 7, 8)
for k = 0, 11 do L.loop[k] = opt("head_loop_" .. k, 0, 15, LOOP[k + 1], true) end
local ART = hod.sprite(hod.data("assets").sprites["acx00"].path)

local function art_frame(p, dt)
  local f = fx[p]
  if not f then return end
  if not p.alive then
    fx[p] = nil
    return
  end
  if dt > 0 and dt < 0.25 then
    if f.ring >= 0 then
      f.ring = f.ring + dt * 60
      if f.ring >= L.ring_b_delay + L.ring_frames * L.ring_step then f.ring = -1 end
    end
    if f.visual > 0 then
      f.visual = f.visual - dt
      if f.drawn then f.shown = f.shown + dt end
    end
    if f.visual <= 0 and f.ring < 0 then
      fx[p] = nil
      return
    end
  end
  local cx, cy, sx, sy = p.x, p.y, p.scale_x, p.scale_y
  if not (cx and cy and sx and sy) or not hod.sprite_ready(ART) then return end
  local left = p.facing == -1
  if f.visual > 0 then
    local pose = L.loop[math.floor(f.shown * 60 / L.head_step) % 12]
    local opacity = L.head_opacity * math.min(1, f.shown / 0.3) * math.min(1, f.visual / 1)
    local x, y = cx + (left and -L.head_x or L.head_x) * sx, cy + L.head_y * sy
    hod.draw(ART, L.head0 + pose, x, y, {scale_x = sx, scale_y = sy, opacity = hod.clamp(opacity, 0, 1), flip = left})
    f.drawn = true   -- (the head's clock starts at its first drawn frame)
  end
  if f.ring >= 0 then
    local a = math.floor(f.ring / L.ring_step)
    if a < L.ring_frames then hod.draw(ART, L.ring_a0 + a, cx, cy, {scale_x = sx, scale_y = sy, blend = "add"}) end
    if f.ring >= L.ring_b_delay then
      local b = math.floor((f.ring - L.ring_b_delay) / L.ring_step)
      if b < L.ring_frames then hod.draw(ART, L.ring_b0 + b, cx, cy, {scale_x = sx, scale_y = sy, blend = "add"}) end
    end
  end
end

local function pair(p)
  if not ITEM_A or not ITEM_B then return false end
  local x, y = hod.get(p, "equip.main_hand"), hod.get(p, "equip.off_hand")
  return (x == ITEM_A and y == ITEM_B) or (x == ITEM_B and y == ITEM_A)
end

local function bonus(p, b)
  local hp, mx = p.hp, p.hp_max
  if not hp or not mx then return 0 end
  local missing = mx > 0 and hod.clamp(1 - hp / mx, 0, 1) or 0
  local v = STR1 + (STRMAX - STR1) * b.level / 8
  v = v * (1 + MISSING * missing)
  if pair(p) then v = v * PAIR end
  return v > 0 and v < math.huge and v or 0
end

local function stop(p, why)
  local b = buffs[p]
  if not b then return end
  if b.mod then hod.withdraw(b.mod) end
  buffs[p] = nil
  hod.log("info", "arma-custos: buff ended (" .. why .. ")")
end

hod.on("cast", function(p, e)
  local level = e.level
  if not p.alive then return "handled" end
  local f = fx[p]   -- (the effect shows for any player this machine sees cast it)
  if f and f.visual > 0 then f.visual, f.ring = SECONDS, 0
  else fx[p] = {visual = SECONDS, shown = 0, ring = 0, drawn = false} end
  if not p.is_local then return "handled" end   -- (the buff is the caster's machine's)
  stop(p, "recast")
  local b = {level = math.min(level, 8), remaining = SECONDS, mastery = 0}
  b.mod = hod.modifier{stat = "str", player = p, add = bonus(p, b)}
  if not b.mod then
    hod.log("warn", "arma-custos: no modifier left: this cast does nothing")
    return "handled"
  end
  buffs[p] = b
  hod.log("info", string.format("arma-custos: cast at level %d: STR +%.1f now, %.0f s", b.level + 1, bonus(p, b), SECONDS))
  return "handled"
end, {filter = {item = GLYPH}})

hod.on("frame", function(p, dt)
  art_frame(p, dt)
  local b = buffs[p]
  if not b then return end
  if not p.alive then return stop(p, "HP 0") end
  if not p.is_local then return stop(p, "player gone") end
  if dt > 0 and dt < 0.25 then   -- (a hitch or pause frame runs no timer)
    b.remaining = b.remaining - dt
    b.mastery = b.mastery + dt
    local points = 0
    while b.mastery >= MASTERY_EVERY and points < 4 do
      b.mastery = b.mastery - MASTERY_EVERY
      points = points + 1
    end
    if points > 0 then hod.add_mastery(p, GLYPH, points) end
    if b.remaining <= 0 then return stop(p, "time") end
  end
  hod.set_modifier(b.mod, {add = bonus(p, b)})
end, {filter = {player = true}})

hod.on("stage_end", function() buffs, fx = {}, {} end)
