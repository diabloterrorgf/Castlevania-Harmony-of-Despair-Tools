-- Rusty (Rustea Sprincul, C-Lab's Rusty for the PC-98) on the Julius character host. By Dana (danacrysalis),
-- CVHDmods. Her whip swings as Julius's (host:julius keeps it native: the up and diagonal whips and the Magnes swing) with
-- her own art and without his whip hold (below); her body art and sounds are made on the player's PC from their own Rusty disk image. This script is her
-- whip rule, her hold-Up pose and twirl, and her
-- four sub-weapons (the mod's own items), written after HoD Tools' contrib example
-- contrib/hod-tools/rusty-subweapons/main.lua and her compiled CVHDmods modules (mods/rusty):
--   Chappy        an owl that flies out, seeks the nearest enemy and strikes it (PAGE1's owl frames)
--   Hourglass     Time Slow: faster steps and a faster whip for 8 s + 0.5 s a level (hod.modifier speed and
--                 attack_speed: the engine scales the body and the whip sprite's rates together, so the strand stays
--                 in her hand), mastery once a second
--   Mind Slasher  eight star discs spiral out from her (PAGE2's star), each hits an enemy once
--   Shadow Dance  her shadows dance with her and nothing hurts her for 2 s + 0.15 s a level (a hurt answer cancels
--                 the hit; the shadows are her body drawn from hod.body_history), mastery once a second
-- Every cast is answered "handled" (hod.claim_skill): the game plays her throw pose and takes the row's MP, the
-- script makes the effect a throw's wind-up later (the "cast" event, on every machine, as the Glyphs mod's; the
-- engine's cast_fire never arrived for her in game). Hits and mastery: her own machine only.
-- Items go by their names in hodmod.json (hod.item), art and sounds by what the Mod Loader made (hod.data("assets")).
local S = hod.data("settings")
local ASSETS = hod.data("assets")
local NAME = "rusty"
local BY_CHARACTER = {filter = {character = NAME}}
local SPR = hod.sprite(ASSETS.sprites.rsw.path)
hod.sound_bank(ASSETS.sounds.se.xsb, ASSETS.sounds.se.xwb)
local abs, floor, min, max, sin, cos, pi = math.abs, math.floor, math.min, math.max, math.sin, math.cos, math.pi

local SUBS = {"chappy", "hourglass", "mind-slasher", "shadow-dance"}
local ID_OF = {}   -- [item] = its name here
for _, name in ipairs(SUBS) do
  ID_OF[assert(hod.item(name), "items: " .. name .. " missing")] = name
  hod.claim_skill{item = name, result = "handled"}
end
local CHAPPY, HOURGLASS, SLASHER, SHADOW = table.unpack(SUBS)

local F = S.frames   -- (frame numbers of p_rsw.opd, the recipe's output order)
local SND = S.sounds
local function sound(cue, x, y) if cue and x and y then hod.sound(cue, x, y) end end
local function dt_of(dt) return (type(dt) == "number" and dt > 0 and dt <= 0.1) and dt or 1 / 60 end
local function power_of(p, name, level, fallback)
  local v = hod.skill_power(p, name, level)
  v = (type(v) == "number" and v == v) and floor(abs(v)) or fallback
  return max(1, v)
end

-- ---- per-player state -------------------------------------------------------------------------------------------
local owls, discs, buffs = {}, {}, {}
local function list(t, p) local l = t[p] if not l then l = {} t[p] = l end return l end

-- ---- casts: the cast event starts a wind-up, then fire[name](p, level, x, y, dir) --------------------------------
local fire, pending, noted = {}, {}, {}
local function note(key, ...)   -- (one line a session for each key: what a test's log needs to tell)
  if noted[key] then return end
  noted[key] = true
  hod.log("info", "rusty: " .. string.format(...))
end
-- A raised error turns the whole mod off for the session (skills, whip rule, sounds), so every handler and every part
-- of the update runs through safe(): the error is logged once and only that call is lost.
local function safe(what, fn, ...)
  local ok, r = pcall(fn, ...)
  if ok then return r end
  if not noted["error " .. what] then
    noted["error " .. what] = true
    hod.log("warn", "rusty: ERROR in " .. what .. ": " .. tostring(r))
  end
end
local function guarded(what, fn) return function(...) return safe(what, fn, ...) end end
local function on_cast(p, e)
  local name, level = ID_OF[e.item], e.level
  if not name then return end
  note("cast " .. name, "cast %s level %s state %s at %s %s", name, tostring(level), tostring(hod.get(p, "state")),
       tostring(p.x), tostring(p.y))
  if p.alive then
    local l = list(pending, p)
    l[#l + 1] = {t = S.cast.delay, name = name, level = level or 0}
  end
end
for _, name in ipairs(SUBS) do
  hod.on("cast", function(...) safe("cast", on_cast, ...) return "handled" end, {filter = {item = name}})
end
local function update_casts(p, dt)
  local l = pending[p]
  if not l or #l == 0 then return end
  local keep = {}
  for _, c in ipairs(l) do
    c.t = c.t - dt
    if c.t > 0 then keep[#keep + 1] = c
    elseif p.alive and p.x and p.y then
      local dir = p.facing == -1 and -1 or 1
      safe("skill " .. c.name, fire[c.name], p, c.level, p.x + dir * S.cast.forward, p.y - S.cast.up, dir)
    end
  end
  pending[p] = keep
end

-- ---- Chappy ------------------------------------------------------------------------------------------------------
local OW = S.chappy
fire[CHAPPY] = function(p, level, x, y, dir)
  local l = list(owls, p)
  if #l >= OW.max_live then return end
  l[#l + 1] = {x = x, y = y + OW.rise, dir = dir, vx = dir * OW.speed, vy = 0, level = level, age = 0}
  sound(SND.chappy, x, y)
end

local function update_owls(p, dt, mine)
  local l = owls[p]
  if not l or #l == 0 then return end
  local keep = {}
  for _, a in ipairs(l) do
    a.age = a.age + dt
    if a.strike and hod.strike_touched(a.strike) and not a.counted then
      a.counted = true
      if mine then hod.add_mastery(p, CHAPPY, 1) end
    end
    if a.age < OW.seconds then
      local e, ex, ey = nil, nil, nil
      if a.age >= OW.seek_after then e, ex, ey = hod.nearest_enemy(a.x, a.y, OW.seek_range) end
      if e and ex and ey then   -- steer: turn the velocity toward the enemy, keep the speed
        local dx, dy = ex - a.x, ey - a.y
        local d = math.sqrt(dx * dx + dy * dy)
        if d > 1 then
          local tx, ty = dx / d * OW.speed, dy / d * OW.speed
          local k = min(1, OW.turn * dt)
          a.vx, a.vy = a.vx + (tx - a.vx) * k, a.vy + (ty - a.vy) * k
        end
        a.swoop = true
      end
      a.x, a.y = a.x + a.vx * dt, a.y + a.vy * dt
      if a.vx ~= 0 then a.dir = a.vx < 0 and -1 or 1 end
      if mine then
        a.power = a.power or power_of(p, CHAPPY, a.level, OW.power)
        a.strike = hod.strike{owner = p, x = a.x, y = a.y, hw = OW.half, hh = OW.half, power = a.power,
                              life = .05, key = 0, ["repeat"] = OW.repeat_seconds}
      end
      local f
      if a.swoop then f = F.owl_swoop[floor(a.age * 60 / OW.ticks) % #F.owl_swoop + 1]
      else f = F.owl_flap[floor(a.age * 60 / OW.ticks) % #F.owl_flap + 1] end
      hod.draw(SPR, f, a.x, a.y, {flip = a.dir < 0, scale_x = OW.scale, scale_y = OW.scale, depth = 40000, list = 5})
      keep[#keep + 1] = a
    end
  end
  owls[p] = keep
end

-- ---- Mind Slasher ------------------------------------------------------------------------------------------------
local MS = S.mind_slasher
fire[SLASHER] = function(p, level, x, y, dir)
  local l = list(discs, p)
  if #l >= MS.max_live then return end
  l[#l + 1] = {x = p.x, y = p.y, dir = dir, level = level, ticks = 0}
  sound(SND.mind_slasher, x, y)
end

local function update_discs(p, dt, mine)
  local l = discs[p]
  if not l or #l == 0 then return end
  local keep = {}
  local life = MS.steps * MS.step_ticks
  local body = hod.body_sprite(p)
  for _, a in ipairs(l) do
    a.ticks = a.ticks + dt * 60
    if a.ticks < life then
      a.x, a.y = p.x or a.x, p.y or a.y   -- (the ring stays centred on her)
      local step = a.ticks / MS.step_ticks
      local r = MS.r0 + MS.dr * step
      if mine and not a.power then a.power = power_of(p, SLASHER, a.level, MS.power) end
      for k = 0, MS.discs - 1 do
        local ang = k * 2 * pi / MS.discs + MS.spin * step
        local dx, dy = a.x + cos(ang) * r, a.y + sin(ang) * r
        if mine then
          local last = a["t" .. k]   -- (the last frame's strike of this disc: touched means it hit)
          if last and not a.counted and hod.strike_touched(last) then
            a.counted = true         -- (mastery once a cast, as the game gives its own sub-weapons per hit)
            hod.add_mastery(p, SLASHER, 1)
          end
          a["t" .. k] = hod.strike{owner = p, x = dx, y = dy, hw = MS.half, hh = MS.half, power = a.power,
                                   life = .05, key = k % 3 + 1, ["repeat"] = min(2, life / 60)}
        end
        -- star, white, star, white ... around the ring, each disc flipping every few ticks (the white one: the same
        -- disc from her body sprite with her file's flat white row)
        if body and (k + floor(a.ticks / MS.flip_ticks)) % 2 == 1 then
          hod.draw(body, S.disc_frame, dx, dy, {scale_x = MS.scale, scale_y = MS.scale, depth = 40000, list = 5, palette = MS.white_row})
        else
          hod.draw(SPR, F.star, dx, dy, {scale_x = MS.scale, scale_y = MS.scale, depth = 40000, list = 5})
        end
      end
      keep[#keep + 1] = a
    end
  end
  discs[p] = keep
end

-- ---- Hourglass (Time Slow) and Shadow Dance: buffs -------------------------------------------------------------
local HG, SD = S.hourglass, S.shadow_dance
local function buff_of(p) return list(buffs, p) end
local function end_haste(b)
  if b.speed then hod.withdraw(b.speed) end
  if b.attack then hod.withdraw(b.attack) end
  b.speed, b.attack, b.haste = nil, nil, nil
end

fire[HOURGLASS] = function(p, level, x, y, dir)
  local b = buff_of(p)
  end_haste(b)
  b.haste = HG.seconds + HG.per_level * (level or 0)
  b.haste_tick = 0
  b.speed = hod.modifier{player = p, stat = "speed", scale = HG.speed_scale}
  b.attack = hod.modifier{player = p, stat = "attack_speed", scale = HG.attack_scale}
  sound(SND.hourglass, x, y)
end

fire[SHADOW] = function(p, level, x, y, dir)
  local b = buff_of(p)
  b.shadow = SD.seconds + SD.per_level * (level or 0)
  b.shadow_tick = 0
  sound(SND.shadow_dance, x, y)
end

hod.on("hurt", guarded("hurt", function(target, source, amount, elements, status)
  local b = buffs[target]
  if b and b.shadow and b.shadow > 0 then return {cancel = true} end
end), BY_CHARACTER)

-- A body picture where the game draws it: p.x, p.y (and the history's) are the body box's centre, the pictures' origin
-- is at her feet. A turned-arm frame brings its other three pieces.
local row_of = {}   -- [player] = the palette row the game draws her body with (her costume)
hod.on("draw_body", guarded("draw_body", function(p, frame, palette)
  if math.type(palette) == "integer" and palette >= 0 and palette <= 255 then row_of[p] = palette end
end), BY_CHARACTER)
local function draw_pose(ow, sprite, f, cx, cy, dir, o, only_pieces)
  local m = S.middles[tostring(f)]
  local x, y = cx - dir * (m and m[1] or 0), cy - (m and m[2] or S.stand_middle)
  o.flip = dir < 0
  o.palette = o.palette or (ow and row_of[ow]) or 0
  if not only_pieces then hod.draw(sprite, f, x, y, o) end
  local pieces = S.arms[tostring(f)]
  if pieces then for _, g in ipairs(pieces) do hod.draw(sprite, g, x, y, o) end end
end
local function update_arm(p)
  local f = hod.get(p, "body.frame")
  if f and S.arms[tostring(f)] and p.x and p.y then
    local sprite = hod.body_sprite(p)
    note("arm" .. f, "turned arm, frame %d, motion %s at %s %s", f, tostring(hod.get(p, "motion")), tostring(p.x), tostring(p.y))
    if sprite then draw_pose(p, sprite, f, p.x, p.y, p.facing == -1 and -1 or 1, {relative = "after_body"}, true) end
  end
end

local function update_buffs(p, dt, mine)
  local b = buffs[p]
  if not b then return end
  if b.haste then
    b.haste = b.haste - dt
    b.haste_tick = b.haste_tick + dt
    if b.haste_tick >= 1 then
      b.haste_tick = b.haste_tick - 1
      if mine then hod.add_mastery(p, HOURGLASS, 1) end
    end
    if b.haste <= 0 then end_haste(b)
    elseif b.haste > HG.blink_seconds or floor(b.haste * 8) % 2 == 0 then
      local x, y = p.x, p.y
      if x and y then local f = hod.get(p, "body.frame")   -- (icon_up: from her feet, as the native icon)
        local m = f and S.middles[tostring(f)]
        hod.draw(SPR, F.hourglass, x, y - (m and m[2] or S.stand_middle) - HG.icon_up, {scale_x = HG.icon_scale, scale_y = HG.icon_scale}) end
    end
  end
  if b.shadow then
    b.shadow = b.shadow - dt
    b.shadow_tick = b.shadow_tick + dt
    if b.shadow_tick >= 1 then
      b.shadow_tick = b.shadow_tick - 1
      if mine then hod.add_mastery(p, SHADOW, 1) end
    end
    if b.shadow <= 0 then b.shadow = nil
    else
      -- the original's flat blue shadows: the poses she had 11 (dark) and 5 (light) updates ago, blinking at the end
      local sprite = hod.body_sprite(p)
      if sprite and (b.shadow > SD.blink_seconds or floor(b.shadow * 15) % 2 == 0) then
        for i, n in ipairs(SD.echo_updates) do
          local hx, hy, hf, hface = hod.body_history(p, n)
          if hf and hf >= 0 and hx and hy then
            draw_pose(p, sprite, hf, hx, hy, hface == -1 and -1 or 1,
                      {relative = "before_body", palette = SD.echo_rows[i]})
          end
        end
      end
    end
  end
end

-- ---- no whip hold, the hold-Up twirl (mods/rusty/src/rusty_voice.cpp) ----------------------------------
-- Julius keeps his whip out (state 39) while an attack button stays held through a swing (his ctrl+840, dropped by the
-- first swing update without the button; on the ground and in the air alike). So a held attack button is hidden from
-- him always, but for a new press, RB and the Magnes swing (40 / 41), as the native build does; state 39 is left at once
-- if it still starts: to the stand, or in the air to the fall.
local ATTACK, RB, UP, HOLD, IDLE, FALL, HOLD_UP = 0x20 | 0x40, 0x100, 4, 39, 1, 15, 33   -- (33: his hold-Up state, log 2026-12-03)
local me = {}
local function body_of(p) local b = me[p] if not b then b = {state = 0, held = 0, up = 0} me[p] = b end return b end
local function state_of(p, b)
  local s = hod.get(p, "state")
  return type(s) == "number" and s or b.state
end
-- Hanging from a Magnes point, or about to: the swing that reaches one asks for state 40 (next_state), and state 40 lets
-- go in its first update without the button, so the button has to be there before the state shows as 40.
local function on_magnes(p, b)
  local st, nx, m = state_of(p, b), hod.get(p, "next_state"), hod.get(p, "motion")
  return st == 40 or st == 41 or nx == 40 or nx == 41 or m == 232 or (m and m >= 258 and m <= 260) or false
end
hod.on("input", guarded("input", function(p, held, pressed, released)
  local b = body_of(p)
  b.held = held
  if held & RB ~= 0 then return end                                -- (RB is the whip swing: never touched)
  if held & ATTACK == 0 or pressed & ATTACK ~= 0 then return end   -- (a new press always swings)
  if not on_magnes(p, b) then return {buttons = held & ~ATTACK} end
end), BY_CHARACTER)
-- Her hold-Up pose and, after 5 s, her level-clear twirl with "Yatta!" as the spin ends: pictures drawn over her
-- standing ones (hod.body_override hides her, as Nathan's summons do his), so no motion of Julius's is touched.
local T = S.twirl
local function show(p, b, target)   -- (her body hidden, the picture drawn in its place: a frame_map never showed while she stood)
  if (target ~= nil) ~= (b.shown ~= nil) then
    local ok
    if target then ok = hod.body_override(p, {hide = true}) else ok = hod.body_override(p) end
    note(target and "pose" or "unpose", "taunt picture %s: %s", tostring(target), tostring(ok))
    if not ok then return end
  end
  b.shown = target
  local sprite = target and hod.body_sprite(p)
  if sprite and p.x and p.y then
    draw_pose(p, sprite, target, p.x, p.y, p.facing == -1 and -1 or 1, {relative = "after_body"})
  end
end
local function update_taunt(p, b, dt, mine)
  if not mine then return end
  local st = state_of(p, b)
  local held = b.held | (math.type(p.held) == "integer" and p.held or 0)
  if held & 0xF == UP then
    note("up" .. st, "Up held: buttons %X / %s, state %d, motion %s, frame %s, at %s %s", b.held, tostring(p.held), st,
         tostring(hod.get(p, "motion")), tostring(hod.get(p, "body.frame")), tostring(p.x), tostring(p.y))
  end
  if held & 0xF ~= UP or held & ATTACK ~= 0 or (st ~= IDLE and st ~= HOLD_UP) or not p.alive then
    if b.shown then show(p, b, nil) end
    b.up, b.yatta = 0, nil
    return
  end
  b.up = b.up + dt * 60
  if b.up >= T.after_ticks then note("twirl", "twirl at state %d", st) end
  local spin = b.up - T.after_ticks
  if spin < 0 then show(p, b, T.pose)
  else show(p, b, T.frames[min(#T.frames, floor(spin / T.frame_ticks) + 1)]) end
  if spin >= T.yatta_ticks and not b.yatta then
    b.yatta = true
    note("yatta", "Yatta!")
    sound(SND.yatta, p.x, p.y)
  end
end
local function update_body(p, dt, mine)
  if not mine then return end
  local b = body_of(p)
  local st = state_of(p, b)
  if st == HOLD and b.held & RB == 0 then
    local air = hod.get(p, "air_mode")
    note("hold", "whip hold left, air_mode %s", tostring(air))
    hod.set_state(p, air == 2 and FALL or IDLE)
    -- (the hold is Julius's whip attack: clear its bookkeeping as the game's own reset does, so an
    -- air jump after it isn't skipped)
    hod.reset_attack(p)
  end
  if st == IDLE or st == 7 then note("at" .. st, "state %d at %s %s", st, tostring(p.x), tostring(p.y)) end
end
-- Her four sub-weapons, two copies each from the start (by design: they never drop). The def gives one of each;
-- hod.modify_item gives the rest, on her own machine, once a stage. An item is done when it has enough or its give was queued (the count shows at a later update).
local function update_copies(p, b, mine)
  if not mine or b.copies_done then return end
  local want = S.start_copies or 2
  b.copies = b.copies or {}
  local done = true
  for _, name in ipairs(SUBS) do
    if not b.copies[name] then
      local have = hod.owned(p, name)
      if have == nil then done = false
      elseif have >= want or hod.modify_item(p, name, min(9, want - have)) then
        if have < want then note("copies " .. name, "%s: %d -> %d copies", name, have, want) end
        b.copies[name] = true
      else done = false end
    end
  end
  b.copies_done = done
end

-- her death cry (the template's death state)
hod.on("state_enter", guarded("state_enter", function(p, state)
  local b = body_of(p)
  if type(state) == "number" then b.state = state end
  if state == S.death_state then note("death", "death cry") sound(SND.death, p.x, p.y) end
end), BY_CHARACTER)

-- ---- her updates (every machine draws; her own machine hits and earns mastery) -----------------------------------
hod.on("after_update", function(p, dt)
  dt = dt_of(dt)
  local mine = p.is_local == true
  safe("casts", update_casts, p, dt)
  safe("owls", update_owls, p, dt, mine)
  safe("discs", update_discs, p, dt, mine)
  safe("buffs", update_buffs, p, dt, mine)
  safe("arm", update_arm, p)
  safe("body", update_body, p, dt, mine)
  safe("taunt", update_taunt, p, body_of(p), dt, mine)
  safe("copies", update_copies, p, body_of(p), mine)
end, BY_CHARACTER)

local function reset()
  for _, b in pairs(buffs) do end_haste(b) end
  owls, discs, buffs, me, pending = {}, {}, {}, {}, {}
end
hod.on("stage_start", reset)
hod.on("stage_end", reset)
