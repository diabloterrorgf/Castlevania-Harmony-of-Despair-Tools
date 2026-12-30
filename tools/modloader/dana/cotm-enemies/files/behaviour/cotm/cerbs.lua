-- Cerberus (CotM boss, enemy 68) as a behaviour enemy: a copy of Legion (enemy "cerbs", think instead)
-- and its projectiles, puppets that behave like Legion's falling body (shot "cerbs-shot", think instead). By Dana (danacrysalis), ported with permission: tools/cotmmodule/src/
-- cerbs_module.cpp (Dana's CERBERUS_SPEC.md, the ROM's own numbers, Dana's final tuning) and cerbs_shot.cpp.
--
-- Sleeps facing the player; wakes within 160 px or on a hit and starts the boss fight. Walk loop: walks the arena
-- (180 px either side of its spawn), growls and shakes, leaps at the player; every so often a howl and a rear-up pick
-- the next attack: the walk/leap loop, the laser (leap to the far ledge, hop, aim down, a beam that sweeps up) or two
-- lightning orbs that drift and rain bolt columns. Death: rears up and howls, bursts with explosions while flashing,
-- flickers out (450 ticks), then Legion's own death (the gauge, the chest, the chapter clear).
-- The orbs and bolts: as the compiled boss, shots of Charlotte's Lightning Orb itself ("cerbs-orb", the spell's
-- own shot: learnable by her guard), puppets of his rows like the others (souls.lua "cerbs-orb"
-- follows them; plan part D2), with the same art and touch (lightning, power 0.8).
local C = {
  rows = 64,
  harmless = 0x40000000, beam_attack = 0x4000000A, lightning = 0x4000040A,
  fx = 1 / 65536,
  arena = 180, wall = 190, wake = 160,
  beam_rotation_sign = -1, beam_length = 400, beam_pieces = 25, beam_piece = 64,
  head = 64,
  start_drop = 480,
  death_flicker = 330, death_gone = 450, death_booms = 420,
}
C.gravity = 0x2D82 * C.fx            -- leaps (px/tick^2)
C.walk_gravity = 0x16C1 * C.fx       -- walking off a ledge, the orbs' rise
CERBS = C
-- Body frames (cotm_cerberus_art poses order: Legion's layers take a frame number, not an animation)
local F = {walk = 0, walk_open = 8, raised = 16, up = 17, crouch = 18, crouch_open = 19, leap = 20, lowered = 21,
           aim_open = 22, aim_closed = 53, blank = 84}
local WALK_TICKS = {16, 10, 10, 12, 16, 10, 10, 12}
local REAR_TICKS = {10, 13, 20, 13, 10}
local REAR_FRAMES = {F.walk, F.raised, F.up, F.raised, F.walk}
local AIM_FRAMES = 31
local REAR_TOTAL, WALK_CYCLE = 66, 96
-- Shot animations (cotm_cerberus_art SHOT_ANIM)
local A = {small = 0, small_fade = 6, orb = 12, flare = 13, puff = 14, flash = 15, bolt = 16, beam_hit = 20, beam = 21,
           explosion = 24}
local CUES = {howl = "VX_EN_CERB_HOWL", leap = "VX_EN_CERB_LEAP", growl = "VX_EN_CERB_GROWL", land = "VX_EN_CERB_LAND",
              laser = "VX_EN_CERB_LASER", flare = "VX_EN_CERB_FLARE", death = "VX_EN_CERB_DEATH"}
local R, idiv, clamp = COTM.random, COTM.idiv, COTM.clamp
local PI = math.pi

local function sound(c, cue) hod.sound(CUES[cue], c.x, c.y - 32) end
local function go(c, mode, step) c.mode, c.step, c.t = mode, step, 0 end
local function next_step(c) go(c, c.mode, c.step + 1) end
local function face(c, px) c.facing = px >= c.x and 1 or -1 end

-- ---- puppet shots -------------------------------------------------------------------------------------------------
local E, V   -- (the enemy thinking now and its vars: set by state_of)
local function spawn(c, x, y, anim, flip, attrs, power, spell)
  local req = spell and {shot = "cerbs-orb", power = power, attributes = attrs} or
              {shot = "cerbs-shot", power = power, attributes = attrs}
  return COTM.spawn(E, V, C.rows, req, x, y, anim, flip)
end
local function set_row(c, id, x, y, anim, flip) COTM.set_row(V, id, x, y, anim, flip) end
local function remove(c, id) return COTM.remove(V, id) end
local function remove_all(c)
  COTM.remove_all(V)
  c.beam, c.beam_vis, c.flash, c.bolts = {}, nil, nil, {}
  for _, o in ipairs(c.orbs) do o.row, o.live, o.done = nil, false, true end
end

-- ---- movement -----------------------------------------------------------------------------------------------------
-- Leaps, hops and falls: gravity, land on whatever floor or ledge is below (only coming down: ledges are one-way), stop
-- at the room's walls. True on landing.
local function airborne(c, gravity)
  c.vy = c.vy + (gravity or C.gravity)
  c.x, c.y = c.x + c.vx, c.y + c.vy
  if math.abs(c.x - c.x0) > C.wall then
    c.x = c.x0 + (c.x - c.x0 >= 0 and C.wall or -C.wall)
    c.vx = 0
  end
  if c.vy < 0 and COTM.ceiling(c.x, c.y - C.head) then   -- bumped the ceiling: fall back
    c.y = c.y - c.vy
    c.vy = 0
  end
  if c.vy > 0 then
    local push = COTM.floor_push(c.x, c.y)
    if push < 0 and push > -24 then
      c.y, c.vx, c.vy = c.y + push, 0, 0
      return true
    end
    if c.y >= c.floor + 64 then   -- never lost below the room
      c.y, c.vx, c.vy = c.floor, 0, 0
      return true
    end
  end
  return false
end

-- The laser ledge at x: the second ledge up from the arena floor (user, 2026-11-21); the first if only one; the
-- current height if none. Stops at the ceiling.
local function laser_ledge(c, x)
  local tops, found = {}, 0
  local y = c.floor - 8
  while y > c.floor - 240 and found < 2 do
    if COTM.ceiling(x, y) then break end
    local push = COTM.floor_push(x, y)
    if push < 0 then
      found = found + 1
      tops[found] = y + push
      y = y + push   -- (continue above this ledge)
    end
    y = y - 4
  end
  return found == 2 and tops[2] or found == 1 and tops[1] or c.y
end

local function on_floor(c) return c.y >= c.floor - 2 end

-- The arena floor at the start: the placement's y when its feet are on the ground, else the first floor or ledge below
-- it within 480 px, else the placement's y (logged once: a hovering Cerberus)
local function start_floor(x, y)
  if COTM.floor_push(x, y + 2) ~= 0 then return y end
  for d = 4, C.start_drop, 2 do
    local push = COTM.floor_push(x, y + d)
    if push < 0 then return y + d + push end
  end
  hod.log("warn", string.format("Cerberus placed at (%.0f, %.0f) has no floor or ledge within %d px below: he stays "
                                .. "at that height (move his placement onto the ground)", x, y, C.start_drop))
  return y
end

-- A jump landing at (tx, ty) coming down from 20 px above the higher end
local function jump_to(c, tx, ty)
  local top = math.min(c.y, ty) - 20
  c.vy = -math.sqrt(2 * C.gravity * (c.y - top))
  local up = -c.vy / C.gravity
  local down = math.sqrt(2 * (ty - top) / C.gravity)
  c.vx = (tx - c.x) / (up + down)
end

local function walk_frame(t)   -- 0..7
  for k = 1, 8 do
    if t < WALK_TICKS[k] then return k - 1 end
    t = t - WALK_TICKS[k]
  end
  return 0
end

-- The drawn head angle eases between rest and the beam's: rising (B6) 0 -> 0x2400, beam on: angle + 0x1000, after
-- (B9) back from -0x1800 to 0
local function draw_angle(c)
  if c.mode == "laser" and c.step == 6 then return idiv(c.angle * 0x2400, 0x1400) end
  if c.mode == "laser" and c.step == 9 and c.t >= 8 then return idiv(c.angle * 0x1800, 0x2800) end
  return c.angle + 0x1000
end
local function aim_index(c) return clamp(idiv(0x2400 - draw_angle(c) + 0x100, 0x200), 0, AIM_FRAMES - 1) end

-- The open mouth of the drawn aim frame: 34 px ahead of and 4 px below the head's anchor, turned with the head
local function mouth(c)
  local a = (0x2400 - 0x200 * aim_index(c)) / 65536 * 2 * PI
  local cs, sn = math.cos(a), math.sin(a)
  return c.x + 20 * c.facing + c.facing * (34 * cs - 4 * sn), c.y - 38 + 34 * sn + 4 * cs
end

-- CotM walk step (0x0809A610): 0.5 px/tick by facing on the stepping frames (not 0 and 4); turns at the arena's ends;
-- the mouth opens at random for 16 ticks; walking off a ledge falls
local function walk_step(c)
  if c.mouth_t > 0 then c.mouth_t = c.mouth_t - 1
  elseif R(128) == 0 then c.mouth_t = 16 end
  if c.falling then
    if airborne(c, C.walk_gravity) then c.falling = false end
    return
  end
  if c.x <= c.x0 - C.arena then c.facing = 1 end
  if c.x > c.x0 + C.arena then c.facing = -1 end
  local f = walk_frame(c.walk_t)
  if f ~= 0 and f ~= 4 then c.x = c.x + 0.5 * c.facing end
  if COTM.floor_push(c.x, c.y + 2) == 0 then c.falling, c.vx, c.vy = true, 0.5 * c.facing, 0 end
end

-- The attack after a rear-up (C2): prefer the other attack not yet used; both new or both used: either
local OTHER = {[0] = {1, 2}, [1] = {0, 2}, [2] = {0, 1}}
local function pick_next(c)
  local a, b = OTHER[c.attack][1], OTHER[c.attack][2]
  if c.used[a] ~= c.used[b] then return c.used[a] and b or a end
  return R(2) == 1 and b or a
end

-- ---- the laser (emitter 0x176): one shot draws the beam (a 64 px frame stretched and turned); while it damages (mode
-- 2), invisible box shots every 16 px along it carry the hits
local function beam(c, mode)
  if mode ~= 2 then
    for i = 1, C.beam_pieces do c.beam[i] = remove(c, c.beam[i]) end
  end
  if mode == 0 then
    c.beam_vis = remove(c, c.beam_vis)
    c.beam_mode = 0
    return
  end
  local a = c.angle + 0x1000
  local rad = a / 65536 * 2 * PI
  local dx, dy = math.cos(rad) * c.facing, math.sin(rad)
  local ox, oy = mouth(c)
  local anim = A.beam + (mode == 3 and 0 or mode == 2 and 1 or 2)
  local rotation = C.beam_rotation_sign * math.atan(dy, dx)
  if not c.beam_vis then c.beam_vis = spawn(c, ox, oy, anim, false, C.harmless, 0) end
  set_row(c, c.beam_vis, ox, oy, anim, false)
  COTM.set_transform(V, c.beam_vis, rotation, C.beam_length / C.beam_piece, 1)
  if mode == 2 then
    for i = 1, C.beam_pieces do
      local px, py = ox + dx * (8 + 16 * (i - 1)), oy + dy * (8 + 16 * (i - 1))
      if not c.beam[i] then c.beam[i] = spawn(c, px, py, A.beam_hit, false, C.beam_attack, 1)
      else set_row(c, c.beam[i], px, py, A.beam_hit, false) end
    end
  end
  c.beam_mode = mode
end

-- ---- lightning orbs (0x177) and bolts (0x17E) ---------------------------------------------------------------------
local function bolt_column(c, x, y, gen)
  local order = {0, 1, 2, 3}
  for i = 4, 2, -1 do   -- (a shuffle)
    local j = hod.rand_int(1, i)
    order[i], order[j] = order[j], order[i]
  end
  local b = {x = x, y = y, t = 0, gen = gen, order = order}
  b.row = spawn(c, x, y, A.bolt + order[1], R(2) == 1, C.lightning, 0.8, true)
  if b.row then c.bolts[#c.bolts + 1] = b end
end

local function tick_bolts(c)
  local spawn_at, keep = {}, {}
  for _, b in ipairs(c.bolts) do
    b.t = b.t + 1
    if b.t % 3 == 0 and b.t < 12 then set_row(c, b.row, b.x, b.y, A.bolt + b.order[b.t // 3 + 1], R(2) == 1) end
    -- (CotM stops a column after 3 pieces; here it reaches the arena floor: user, 2026-11-21)
    if b.t == 3 and b.gen < 12 and b.y + 16 < c.floor then spawn_at[#spawn_at + 1] = {b.x, b.y + 32, b.gen + 1} end
    if b.t >= 12 then b.row = remove(c, b.row) end
    if b.row then keep[#keep + 1] = b end
  end
  c.bolts = keep
  for _, s in ipairs(spawn_at) do bolt_column(c, s[1], s[2], s[3]) end
end

local function launch_orb(c, o, dir)
  for k in pairs(o) do o[k] = nil end
  o.live, o.done, o.dir, o.phase, o.t, o.wave, o.bolt_t = true, false, dir, 0, 0, 0, 0
  o.x, o.y, o.vx, o.vy, o.base_y = c.x, c.y - 32, dir * 1.25, -3.5, 0
  o.row = spawn(c, o.x, o.y, A.small, false, C.lightning, 0.8, true)
end

local function tick_orb(c, o)
  if not o.live then return end
  o.t = o.t + 1
  local anim = A.orb
  local function bob()
    o.wave = o.wave + 0x217
    o.y = o.base_y - 8 * math.sin(o.wave / 65536 * 2 * PI)
  end
  if o.phase == 0 then          -- F0 rise to the top of the arc
    o.vy = o.vy + C.walk_gravity
    o.x, o.y = o.x + o.vx, o.y + o.vy
    anim = A.small
    if o.vy >= 0 then o.base_y, o.phase, o.t = o.y, 1, 0 end
  elseif o.phase == 1 then      -- F1 swell, then the blue orb
    anim = A.small + math.min(o.t, 3)
    if o.t >= 5 then o.phase, o.t = 2, 0 end
  elseif o.phase == 2 then      -- F2 hover with a bob, then drift
    bob()
    if o.t >= 30 then o.vx, o.phase, o.t = o.dir * 0.5, 3, 0 end
  elseif o.phase == 3 then      -- F3 drift; swell and flare; bolts; 360 ticks
    bob()
    o.x = o.x + o.vx
    if o.t % 128 == 0 then o.vx = -o.vx end
    if o.t >= 45 and o.t < 53 then anim = A.small + (o.t < 48 and 3 or o.t < 51 and 4 or 5) end
    if o.t >= 53 then
      if o.t == 53 then sound(c, "flare") end
      anim = A.flare
      o.bolt_t = o.bolt_t + 1
      if o.bolt_t % 12 == 0 then
        local side = o.bolt_t % 24 == 0 and 1 or -1
        bolt_column(c, o.x + side * R(5), o.y + 32, 0)
      end
    end
    if o.t >= 360 then o.phase, o.t = 4, 0 end
  elseif o.phase == 4 then      -- F4 shrink away, then gone
    bob()
    o.x = o.x + o.vx
    anim = A.small_fade + math.max(0, 5 - o.t // 4)
    if o.t >= 24 then
      o.row, o.live, o.done = remove(c, o.row), false, true
      return
    end
  end
  set_row(c, o.row, o.x, o.y, anim, false)
end

-- ---- the AI (CotM 0x0866FB90 and below), one tick -----------------------------------------------------------------
local function tick(c, px, py)
  c.t = c.t + 1
  for _, o in ipairs(c.orbs) do tick_orb(c, o) end
  tick_bolts(c)
  if c.flash then
    c.flash_t = c.flash_t + 1
    if c.flash_t >= 10 then c.flash = remove(c, c.flash) end
  end
  local m, s = c.mode, c.step
  if m == "sleep" then                                  -- A1: face the player; wake by distance or a hit
    face(c, px)
    if not c.awake and (c.hit or (math.abs(px - c.x) < C.wake and math.abs(py - c.y) < 160)) then
      c.awake, c.t = true, 0
      COTM.boss_start(E)                              -- (the boss music: Legion's own fight code would set it)
    end
    if c.awake and c.t >= 30 then
      c.attack, c.used[0], c.cycles = 0, true, 0
      go(c, "walk", 2)
    end
  elseif m == "walk" then
    if s == 2 then                                      -- A2 walk; decisions at each walk cycle's end
      walk_step(c)
      if not c.falling then
        c.walk_t = c.walk_t + 1
        if c.walk_t >= WALK_CYCLE then
          c.walk_t = 0
          c.cycles = c.cycles + 1
          if c.cycles & 0xF == 2 then
            if c.cycles & 0x80 ~= 0 then go(c, "pick", 0)
            elseif on_floor(c) then c.mouth = false; go(c, "walk", 4) end   -- (no leaps from a ledge: user)
          elseif not on_floor(c) then
            -- on a ledge: keep walking the same way until it drops off
          elseif R(4) == 0 then
            face(c, px)
          else
            face(c, px); sound(c, "growl"); go(c, "walk", 3)
          end
        end
      end
    elseif s == 3 then                                  -- A3 shake 60 ticks, then leap or walk on
      c.shake = (c.t // 2) % 2 == 1 and 1 or -1
      if c.t >= 60 then
        c.shake = 0
        if R(2) == 1 and on_floor(c) then go(c, "walk", 4)
        else face(c, px); c.walk_t = 0; go(c, "walk", 2) end
      end
    elseif s == 4 then                                  -- A4 wind-up: step forward, open mouth, aim, leap
      face(c, px)
      if c.t <= 10 then c.x = clamp(c.x + 0.5 * c.facing, c.x0 - C.arena, c.x0 + C.arena) end
      if c.t >= 40 then c.mouth = true end
      if c.t >= 60 then
        local a = math.atan(py - c.y, px - c.x)         -- screen angle, y down
        local lo, hi = -3 * PI / 4, -PI / 4             -- up-forward
        if a < lo or a > hi then a = c.facing < 0 and lo or hi end
        c.vx, c.vy = 8 * math.cos(a), 8 * math.sin(a)
        sound(c, "leap")
        go(c, "walk", 5)
      end
    elseif s == 5 then                                  -- A5-A6 airborne until a floor or ledge
      if airborne(c) then sound(c, "land"); go(c, "walk", 7) end
    elseif s == 7 then                                  -- A7 land
      c.mouth = false
      go(c, "walk", 8)
    elseif s == 8 then                                  -- A8 recover; two walk cycles later the picker
      if c.t >= 60 then c.cycles = 0x81; face(c, px); c.walk_t = 0; go(c, "walk", 2) end
    end
  elseif m == "pick" then
    if s == 0 then c.mouth = false; next_step(c)                                   -- C0
    elseif s == 1 then face(c, px); if c.t >= 30 then sound(c, "howl"); next_step(c) end   -- C1
    elseif s == 2 then                                                            -- C2 rear up, choose
      if c.t >= REAR_TOTAL then
        c.next = pick_next(c)
        c.palette = c.next == 1 and 2 or c.next == 2 and 1 or 0   -- (the laser's near-white set 2, the orbs' pink 1)
        next_step(c)
      end
    elseif s == 3 then                                                            -- C3 wait, then the attack
      if c.t >= 90 then
        c.attack = c.next
        c.used[c.attack] = true
        if c.attack == 0 then c.cycles, c.walk_t = 0, 0; go(c, "walk", 2)
        elseif c.attack == 1 then go(c, "laser", 0)
        else go(c, "orbs", 0) end
      end
    end
  elseif m == "laser" then
    if s == 0 then                                      -- B0: leap onto the far side's ledge
      c.mouth = true
      c.target_x = c.x > c.x0 and c.x0 - 136 or c.x0 + 136
      local ty = laser_ledge(c, c.target_x)
      c.facing = c.target_x >= c.x and 1 or -1
      if math.abs(c.target_x - c.x) < 8 and math.abs(ty - c.y) < 4 then
        go(c, "laser", 3)
      else
        jump_to(c, c.target_x, ty)
        sound(c, "growl")
        next_step(c)
      end
    elseif s == 1 then if c.t >= 20 then sound(c, "leap"); next_step(c) end         -- B1 wind-up
    elseif s == 2 then if airborne(c) then sound(c, "land"); c.mouth = false; next_step(c) end   -- B2 land
    elseif s == 3 then                                                            -- B3 face the centre, hop
      c.facing = c.x <= c.x0 and 1 or -1
      if c.t >= 10 then c.vx, c.vy, c.mouth = 0, -5, true; next_step(c) end
    elseif s == 4 then if airborne(c) then sound(c, "land"); c.mouth = false; next_step(c) end   -- B4 land
    elseif s == 5 then if c.t >= 10 then c.angle = 0; next_step(c) end            -- B5 head lowered
    elseif s == 6 then                                                            -- B6 aim down to 0x1400; flash
      if c.t >= 10 then
        c.angle = math.min(c.angle + 0x80, 0x1400)
        if c.angle == 0x1400 then
          c.mouth = true
          local mx, my = mouth(c)
          c.flash = spawn(c, mx, my, A.flash, c.facing < 0, C.harmless, 0)
          c.flash_t = 0
          next_step(c)
        end
      end
    elseif s == 7 then                                                            -- B7 charge (thick, harmless)
      if c.t == 10 then sound(c, "laser") end
      beam(c, 3)
      if c.t >= 36 then next_step(c) end
    elseif s == 8 then                                                            -- B8 sweep up (damaging)
      c.angle = math.max(c.angle - 0x80, -0x2800)
      beam(c, 2)
      if c.angle == -0x2800 then next_step(c) end
    elseif s == 9 then                                                            -- B9 thin, off, head back
      if c.t < 4 then beam(c, 2)
      elseif c.t < 8 then beam(c, 1)
      else
        if c.t == 8 then beam(c, 0) end
        c.mouth = false
        c.angle = math.min(c.angle + 0x80, 0)
        if c.angle == 0 then next_step(c) end
      end
    elseif s == 10 then                                                           -- B10 hop down to the middle
      if c.t >= 10 then
        c.vy, c.vx, c.mouth = -4, 2.5 * c.facing, true
        sound(c, "leap")
        next_step(c)
      end
    elseif s == 11 then if airborne(c) then sound(c, "land"); c.mouth = false; next_step(c) end
    elseif s == 12 then if c.t >= 10 then go(c, "pick", 0) end
    end
  elseif m == "orbs" then
    if s == 0 then c.mouth = false; sound(c, "growl"); next_step(c)              -- D0
    elseif s == 1 then                                                            -- D1 shake; two orbs; rear up
      if c.t >= 20 then c.shake = (c.t // 2) % 2 == 1 and 1 or -1 end
      if c.t >= 60 then
        c.shake = 0
        launch_orb(c, c.orbs[1], 1)
        launch_orb(c, c.orbs[2], -1)
        next_step(c)
      end
    elseif s == 2 then if c.t >= REAR_TOTAL then next_step(c) end                 -- D2
    elseif s == 3 then                                                            -- D3 until both orbs are done
      c.shake = (c.t // 2) % 2 == 1 and 1 or -1
      if (c.orbs[1].done and c.orbs[2].done) or c.t >= 900 then c.shake = 0; next_step(c) end
    elseif s == 4 then if c.t >= 20 then go(c, "pick", 0) end
    end
  end
end

local function rear_frame(t)
  for k = 1, 5 do
    if t < REAR_TICKS[k] then return REAR_FRAMES[k] end
    t = t - REAR_TICKS[k]
  end
  return F.walk
end

local function frame_for(c)   -- the body frame to show now
  local walk = (c.mouth_t > 0 and F.walk_open or F.walk) + walk_frame(c.walk_t)
  local m, s = c.mode, c.step
  if m == "walk" then
    if s == 2 then return c.falling and F.leap or walk end
    if s == 4 then return c.mouth and F.crouch_open or F.crouch end
    if s == 5 then return F.leap end
    return F.crouch
  elseif m == "pick" or m == "orbs" then
    return s == 2 and rear_frame(c.t) or F.walk
  elseif m == "laser" then
    if s == 0 then return F.crouch_open end
    if s == 1 or s == 2 or s == 4 or s == 11 then return F.leap end
    if s == 3 or s == 10 or s == 12 then return F.crouch end
    if s == 5 then return F.lowered end
    return (c.mouth and F.aim_open or F.aim_closed) + aim_index(c)
  end
  return F.walk
end

-- ---- death (CotM 0x0866FBA0): rears up and howls, holds it flashing and bursting (2 explosions every 4 ticks around
-- the body), then flickers out; Legion's death runs alongside
local function death_shown(t)
  if t < C.death_flicker then return true end
  if t >= C.death_gone then return false end
  local period = math.max(2, 12 - (t - C.death_flicker) // 12)
  return (t // period) % 2 == 0
end

local function death_tick(c)
  c.death_t = c.death_t + 1
  if c.death_t == 1 then sound(c, "death") end
  local keep = {}
  for _, b in ipairs(c.booms) do
    b.t = b.t + 1
    if b.t >= 32 then b.row = remove(c, b.row) end
    if b.row then keep[#keep + 1] = b end
  end
  c.booms = keep
  if c.death_t % 4 == 0 and c.death_t < C.death_booms then
    for _ = 1, 2 do
      local bx, by = c.x + (R(81) - 40), c.y - 30 + (R(43) - 24)
      local row = spawn(c, bx, by, A.explosion, R(2) == 1, C.harmless, 0)
      if row then c.booms[#c.booms + 1] = {row = row, t = 0} end
    end
  end
end

local function state_of(e)
  local v = hod.vars(e)
  v.cotm = "cerbs"
  local c = v.c
  if not c then
    c = {started = false, awake = false, hit = false, dead = false, x0 = 0, floor = 0, x = 0, y = 0, vx = 0, vy = 0,
         falling = false, facing = -1, mode = "sleep", step = 0, t = 0, cycles = 0, walk_t = 0, mouth_t = 0,
         attack = 0, next = 0, used = {[0] = false, [1] = false, [2] = false}, angle = 0, mouth = false,
         target_x = 0, shake = 0, acc = 0, anim = -1, palette = 0, beam = {}, beam_mode = 0, flash_t = 0,
         orbs = {{live = false, done = true}, {live = false, done = true}}, bolts = {}, death_t = 0, booms = {}}
    v.c = c
  end
  E, V = e, v
  return c, v
end

-- Online, another player's PC may decide where he is: it steers this copy after our think, so his place is the body's, not
-- the one this script worked out (each PC rolls its own attacks). Offline and on the PC that decides: false.
local function led(e)
  if hod.owns then return hod.owns(e) == false end
  return hod.is_host ~= nil and not hod.is_host()   -- (engines before hod.owns: the host decides)
end

local function show(e, c, frame, shown, palette)
  local t = {flip = c.facing > 0, palette = palette}   -- (the art faces left: mirrored to face right)
  if c.anim ~= frame then c.anim, t.anim = frame, frame end
  if shown ~= nil then t.shown = shown end
  COTM.enemy_sprite(e, t)
end

hod.on("think", function(e, dt)
  local c = state_of(e)
  if c.started and led(e) then c.x, c.y = e.x, e.y end   -- (the shots, leaps and bursts start from the body)
  local seq = e.death_ticks or 0
  if seq > 0 then   -- the CotM death: stays put while it plays
    if not c.dead then c.dead = true; remove_all(c) end
    death_tick(c)
    local t = c.death_t
    show(e, c, t < 23 and rear_frame(t) or F.up, death_shown(t), (t < C.death_gone and (t // 2) % 2 == 1) and 2 or c.palette)
    hod.enemy_move(e, (c.x - e.x) / dt, (c.y - e.y) / dt)
    return
  end
  local ax, ay = e.x, e.y
  if not c.started then
    c.started, c.x0, c.x = true, ax, ax
    c.floor = start_floor(ax, ay)
    c.y = c.floor
  end
  for _ = 1, COTM.ticks(c, dt) do tick(c, e.target_x, e.target_y) end
  -- the exe moves the stand-in by its velocity: steer it onto the CotM path
  hod.enemy_move(e, (c.x + c.shake - ax) / dt, (c.y - ay) / dt)
  show(e, c, frame_for(c), nil, c.palette)
end, {filter = {enemy = "cerbs"}})

-- (template = "beside", engine part E B1: Legion's update runs its death alongside the sequence, as the compiled boss:
-- the gauge, the chest and the clear come at once; option own_shots_only drops Legion's falling bodies)
hod.on("dying", function(e) return {sequence_ticks = C.death_gone, template = "beside"} end, {filter = {enemy = "cerbs"}})

-- Any hit wakes it (the compiled slot 31 / 32 callbacks); Legion's hit reaction never runs (its think doesn't)
hod.on("hurt", function(t, s, amount)
  if COTM.kind(t) ~= "cerbs" then return nil end
  local c = hod.vars(t).c
  if c then c.hit = true end
  return nil
end)

hod.on("shot_think", function(s, dt) COTM.follow(s, dt) end, {filter = {shot = "cerbs-shot"}})
