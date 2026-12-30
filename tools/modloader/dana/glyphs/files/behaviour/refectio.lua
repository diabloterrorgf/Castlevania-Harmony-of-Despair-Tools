-- Refectio on the behaviour API: the proof (spec step 3), side by side with the compiled feature "refectio"
-- (tools/hodproxy/glyphs.h, ported from DanaCrysalis's CVHDmods with her permission). The same rules, step by step:
--   a cast of the glyph (the cast event, for this item) by this machine's live player: the total heal
--   is the game's own spell power of the glyph at the cast's level (negative = a heal), paid in `ticks` whole-HP
--   ticks, one every `tick_seconds` of that player's own frames (dt as the engine gives it, ≤ 0.25 s); a recast
--   restarts it; it ends at death or when the stage ends. Each frame's ticks go through the game's recovery
--   (hod.heal: green number, online sync), clipped to the room left (full HP: nothing, no mastery); one mastery point
--   per tick that paid HP, at most the HP healed (16 a frame at most). The glyph makes no native object: claimed "handled".
-- The cast art (the proof's second part), glyphs.h's numbers: Dana's sprite file (the Mod Loader serves it), for any
-- player this machine sees cast it: two ring sequences (additive), a plume of two translucent layers in strips whose
-- edges follow the caster's recent positions (hod.draw_quads on each band's own rectangle, learned from the game's
-- draw: a band not drawn yet is drawn plain once) and small flecks, for the regen's length. Times in 60 Hz frames.
-- Differences: hod.rand instead of the compiled one's seeded xorshift; a band's top follows its rectangle's height (the
-- compiled one reads the drawn quad); a frame of 0.25 s or more counts as 0.25 s (the engine's clamp).
-- The glyph is the mod's own item "refectio", asked for by that name (hod.item): the script holds no item number.
local S = hod.data("settings")
local GLYPH, TICKS, TICK_S = hod.item("refectio"), S.ticks, S.tick_seconds
assert(GLYPH, "the mod's item refectio is missing")
assert(math.type(TICKS) == "integer" and TICKS >= 1 and TICKS <= 600, "settings: ticks 1..600")
assert(type(TICK_S) == "number" and TICK_S >= 0.05 and TICK_S <= 60, "settings: tick_seconds 0.05..60")
-- The glyph is claimed at load ("handled": no native object, no MP cost of ours): as a package, the Mod Loader adds
-- its row pre-claimed "refuse", and only the mod's own claim upgrades it (a cast handler alone never sees the cast;
-- K7 C1, 2026-12-01). Without a row (bh_proof's copy) it is a plain handled claim.
hod.claim_skill{item = GLYPH, result = "handled"}

-- the art's layout (frame numbers in its sprite) and Dana's fx numbers: settings keys as the compiled one's
local function opt(k, lo, hi, d, whole)
  local v = S[k]
  if v == nil then return d end
  assert(type(v) == "number" and v >= lo and v <= hi and (not whole or math.type(v) == "integer"),
         "settings: " .. k .. " " .. lo .. ".." .. hi)
  return v
end
local L = {
  ring_frames = opt("ring_frames", 1, 64, 6, true), ring_a0 = opt("ring_a0", 0, 255, 0, true),
  ring_b0 = opt("ring_b0", 0, 255, 6, true), wisp_frames = opt("wisp_frames", 1, 64, 8, true),
  fleck0 = opt("fleck0", 0, 255, 20, true), fleck_frames = opt("fleck_frames", 1, 64, 6, true),
  band0 = opt("smoke_band0", 0, 255, 26, true), bands = opt("smoke_bands", 1, 16, 10, true),
  ring_step = opt("ring_step_frames", 0.25, 60, 2), wisp_step = opt("wisp_step_frames", 0.25, 60, 3),
  ring_b_delay = opt("ring_b_delay_frames", 0, 120, 2), ring_offset_y = opt("ring_offset_y", -256, 256, -6),
  wisp_every = opt("wisp_every_frames", 0.25, 60, 4), rise_min = opt("wisp_rise_min", 0, 32, 2),
  rise_max = opt("wisp_rise_max", 0, 32, 3), spread_x = opt("wisp_spread_x", 0, 128, 8),
  spread_y = opt("wisp_spread_y", 0, 128, 4), drift = opt("wisp_drift", 0, 16, 0.5),
  wisp_offset_y = opt("wisp_offset_y", -256, 256, 4),
}
local ART_OK = L.rise_max >= L.rise_min   -- (else no art, as the compiled one)
local ART = hod.sprite(hod.data("assets").sprites["rfx00"].path)
local TURN = 2 * math.pi
local FLECK_LIFE, SWAY, PLUME_H = 32, TURN * 0x444 / 65536, 0.72

local regen = {}   -- [player] = {total, done, clock}
local fx = {}      -- [player] = the cast art's state

local function start_fx(p)
  local old = fx[p]
  fx[p] = {ring = 0, ring_started = false, smoke = TICKS * TICK_S * 60, smoke_age = 0, spawn = 0, phase = 0,
           trail = nil, last = nil, flecks = old and old.flecks or {}}   -- (a recast keeps the flecks in the air)
end

hod.on("cast", function(p, e)
  local level = e.level
  if not p.alive then return "handled" end
  if ART_OK then start_fx(p) end   -- (the effect shows for any player this machine sees cast it)
  if not p.is_local then return "handled" end   -- (only the caster's machine heals)
  local power = hod.skill_power(p, GLYPH, level)
  if not power then
    hod.log("warn", "refectio: the game's spell power could not be read: nothing to do")
    return "handled"
  end
  local total = -power
  if not (total > 0) or total == math.huge then
    hod.log("warn", "refectio: the glyph's power " .. power .. " is not a heal: nothing to do")
    return "handled"
  end
  regen[p] = {total = total, done = 0, clock = 0}   -- (recasting restarts it)
  hod.log("info", string.format("refectio: cast at level %d: %.1f HP over %d ticks", level + 1, total, TICKS))
  return "handled"
end, {filter = {item = GLYPH}})

-- one frame of the effect (frames: dt x 60); false when it is over
local function update_fx(p, f, frames, cx, cy, sx, sy)
  if f.ring >= 0 and f.ring_started then
    f.ring = f.ring + frames
    if f.ring >= L.ring_b_delay + L.ring_frames * L.ring_step then f.ring = -1 end
  end
  local live = false
  for i = #f.flecks, 1, -1 do
    local k = f.flecks[i]
    local nxt = k.age + frames
    if nxt >= FLECK_LIFE then
      table.remove(f.flecks, i)
    else
      k.x = k.x + k.drift * frames
      k.y = k.y - k.rise * frames * (1 - (k.age + nxt) / (2 * FLECK_LIFE))
      k.age = nxt
      live = true
    end
  end
  if f.smoke > 0 then
    local span, old_age = math.min(frames, f.smoke), f.smoke_age
    f.smoke_age = f.smoke_age + span
    f.smoke = f.smoke - span
    local n = 2 * L.bands + 2
    if not f.trail then
      f.trail = {}
      for i = 1, n do f.trail[i] = {cx, cy} end
      f.last = {cx, cy}
    end
    -- (the wave sampled at the 60 Hz tick boundaries, as the DS records it)
    local tick, k = math.floor(old_age) + 1, 0
    while tick <= math.floor(f.smoke_age) and k < 16 do
      local t = (tick - old_age) / frames
      local x, y = hod.lerp(f.last[1], cx, t), hod.lerp(f.last[2], cy, t)
      f.phase = math.fmod(f.phase + (16 + 1008 * hod.rand()) * TURN / 65536, TURN)
      table.remove(f.trail)
      table.insert(f.trail, 1, {x + 4 * sx * math.sin(f.phase), y + 16 * sy * PLUME_H * math.sin(tick * SWAY)})
      tick, k = tick + 1, k + 1
    end
    f.last = {cx, cy}
    local guard = 0
    while f.spawn < span and guard < 64 do
      guard = guard + 1
      local age = frames - f.spawn
      f.spawn = f.spawn + L.wisp_every
      if age < FLECK_LIFE and #f.flecks < 16 then
        local drift = (hod.rand() * 2 - 1) * L.drift * sx
        local rise = (L.rise_min + hod.rand() * (L.rise_max - L.rise_min)) * sy
        local x = cx + (hod.rand() * 2 - 1) * L.spread_x * sx
        local y = cy + (L.wisp_offset_y + (hod.rand() * 2 - 1) * L.spread_y) * sy
        local pose = math.min(math.floor(hod.rand() * L.fleck_frames), L.fleck_frames - 1)
        f.flecks[#f.flecks + 1] = {x = x + drift * age, y = y - rise * age * (1 - age / (2 * FLECK_LIFE)), sx = sx,
                                   sy = sy, drift = drift, rise = rise, age = age, pose = pose}
        live = true
      end
    end
    f.spawn = f.spawn - span
  end
  return live or f.smoke > 0 or (f.ring_started and f.ring >= 0)   -- (rings never drawn don't keep it up)
end

-- the plume: adjacent strips share one warped edge (glyphs.h draw_smoke), each band one quad
local function draw_smoke(f, cx, cy, sx, sy, left)
  local nb = L.bands
  local pose = math.floor(f.smoke_age / L.wisp_step) % L.wisp_frames
  local fraction = f.smoke_age - math.floor(f.smoke_age)
  local pulse = 0.5 * math.abs(math.sin(f.smoke_age * TURN / 256))
  local width = 1.25 + 0.5 * math.abs(math.sin(f.phase + fraction * TURN / 126))
  local height = PLUME_H * math.min(1, (f.smoke_age + 1) / 32)
  local fade = math.min(1, f.smoke / 16)
  local rot = math.sin(f.smoke_age * SWAY) * TURN / 128
  local c, s = math.cos(rot), math.sin(rot)
  local y = cy - 8 * sy   -- (the upper-body anchor)
  local ex, ey = {[0] = 0}, {[0] = 0}
  for e = 1, nb do
    local older, newer = f.trail[2 * e + 1], f.trail[2 * e]
    local span = e / (nb + 1)
    ex[e] = span * (hod.lerp(older[1], newer[1], fraction) - cx)
    ey[e] = 0.5 * span * (hod.lerp(older[2], newer[2], fraction) - cy)
  end
  for layer = 0, 1 do
    local opacity, scale = pulse + 0.5 * layer, layer == 0 and 1.2 or 1
    local scx, scy = sx * width * scale, sy * height * scale
    local tint = {}
    for e = 0, nb do
      local profile = 2 + 12 * math.sin(TURN * e / (2 * nb))
      local a = hod.clamp((1 + profile * opacity) / 31 * fade, 0, 1)
      tint[e] = math.floor(255 * a + 0.5) << 24 | 0xFFFFFF
    end
    local bottom_y = ey[0]
    for e = 0, nb - 1 do
      local frame = L.band0 + pose * nb + (nb - 1 - e)
      local rx, ry, rw, rh = hod.frame_rect(ART, frame)
      if not rx then   -- (not drawn yet: once unscaled and invisible, which teaches the engine its rectangle)
        hod.draw(ART, frame, cx, y, {opacity = 0})
        bottom_y = ey[e + 1]
      else
        local top_y = math.min(ey[e + 1], bottom_y + 0.8 * rh * scy)
        local mid = rx + rw / 2
        local verts = {}
        -- (the mod's corner order TL, TR, BR, BL; local frame pixels, y down; shifts in world pixels)
        local corners = {{rx, ry, 0, 0, false}, {rx + rw, ry, 1, 0, false}, {rx + rw, ry + rh, 1, 1, true},
                         {rx, ry + rh, 0, 1, true}}
        for i = 1, 4 do
          local q = corners[i]
          local lx, ly, bottom = q[1], q[2], q[5]
          local b = e + (bottom and 0 or 1)
          local bend = b > 0 and ex[b] - ex[b - 1] or 0
          local inside = (lx < mid and bend > 0) or (lx > mid and bend < 0)
          local wx = (lx + ex[b] * (inside and 0.75 or 1) / scx) * scx
          local wy = (ly + (bottom and bottom_y or top_y) / scy) * scy
          if left then wx = -wx end
          verts[i] = {cx + c * wx - s * wy, y + s * wx + c * wy, q[3], q[4], tint[b]}
        end
        hod.draw_quads{source = {ART, frame}, verts = verts}
        bottom_y = top_y
      end
    end
  end
end

local function draw_fx(f, cx, cy, sx, sy, left)
  if f.ring >= 0 then
    local ring_y = cy + L.ring_offset_y * sy
    local a = math.floor(f.ring / L.ring_step)
    if a < L.ring_frames then hod.draw(ART, L.ring_a0 + a, cx, ring_y, {scale_x = sx, scale_y = sy, blend = "add"}) end
    if f.ring >= L.ring_b_delay then
      local b = math.floor((f.ring - L.ring_b_delay) / L.ring_step)
      if b < L.ring_frames then hod.draw(ART, L.ring_b0 + b, cx, ring_y, {scale_x = sx, scale_y = sy, blend = "add"}) end
    end
  end
  if f.smoke > 0 and f.trail then draw_smoke(f, cx, cy, sx, sy, left) end
  for _, k in ipairs(f.flecks) do
    local alpha = (1 + math.floor(24 * (1 - k.age / FLECK_LIFE) + 0.5)) / 31
    hod.draw(ART, L.fleck0 + k.pose, k.x, k.y, {scale_x = k.sx, scale_y = k.sy, opacity = hod.clamp(alpha, 0, 1)})
  end
end

local function art_frame(p, dt)
  local f = fx[p]
  if not f then return end
  if not p.alive then
    fx[p] = nil
    return
  end
  local cx, cy, sx, sy = p.x, p.y, p.scale_x, p.scale_y
  if not (cx and cy and sx and sy) then return end
  if not update_fx(p, f, dt * 60, cx, cy, sx, sy) then
    fx[p] = nil
    return
  end
  if not hod.sprite_ready(ART) then return end   -- (loading: the ring clock starts at its first drawn frame)
  f.ring_started = true
  draw_fx(f, cx, cy, sx, sy, p.facing == -1)
end

hod.on("frame", function(p, dt)
  if dt > 0 then art_frame(p, dt) end
  local r = regen[p]
  if not r then return end
  if not p.is_local or not p.alive then
    regen[p] = nil
    return
  end
  if not (dt > 0) then return end
  r.clock = r.clock + dt
  local amount, paid, n = 0, 0, 0
  while r.clock >= TICK_S and r.done < TICKS and n < 16 do
    r.clock = r.clock - TICK_S
    r.done = r.done + 1
    n = n + 1
    -- whole-HP ticks that add up to the total: floor(T*k/n) - floor(T*(k-1)/n)
    local share = math.floor(r.total * r.done / TICKS) - math.floor(r.total * (r.done - 1) / TICKS)
    amount = amount + share
    if share > 0 then paid = paid + 1 end
  end
  if r.done >= TICKS then regen[p] = nil end
  if not (amount > 0) then return end
  local hp, hp_max = p.hp, p.hp_max
  if not hp or not hp_max then return end
  local room = hp_max - hp
  if not (room > 0) then return end   -- (full HP: no recovery, no number, no mastery)
  local heal = math.min(amount, math.ceil(room))   -- (whole HP: the game's recovery drops fractions)
  if not hod.heal(p, heal) then return end
  local points = math.min(paid, math.ceil(heal), 16)
  if points > 0 then hod.add_mastery(p, GLYPH, points) end
end, {filter = {player = true}})

hod.on("stage_end", function() regen, fx = {}, {} end)
