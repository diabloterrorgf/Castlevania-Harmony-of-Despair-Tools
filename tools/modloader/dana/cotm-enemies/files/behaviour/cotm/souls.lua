-- The CotM souls and the Lightning Orb as behaviour shots (COTM_ENEMIES_BEHAVIOUR_PLAN parts D2 and G): four shots
-- that behave like the R. Zombie soul: "pworm-soul" (beside), "cerbs-soul" (instead), "cerbs-orb" (Charlotte's
-- Lightning Orb, instead) and "sbomb-soul" (instead). By Dana (danacrysalis), ported with permission: tools/cotmmodule/src pworm_soul.cpp, cotm_orb_spell.h
-- (cerbs_soul.cpp, cerbs_spell.cpp) and sbomb_soul.cpp, same numbers, same order of decisions; 60 ticks a second at any
-- frame rate (v5; the compiled updates and v4 stepped once a frame).
--
-- Differences by choice: random numbers from hod.rand; the worm soul's longer life (the compiled one moves
-- the template's limit +0x32C, which no field reaches) runs as the template's own until just before its limit, then
-- this script crawls the worm itself (hod.shot_mode "instead") and ends it at the compiled limit.
local SOULS = {
  -- Poison Worm soul: thrown from the hand, crawls instead of walking
  worm_hand_x = 20, worm_hand_y = 40, worm_throw_x = 90, worm_throw_y = 210, worm_crawl = 24,
  worm_life = 8, worm_life_level = 0.5,             -- s (the compiled limit)
  zombie_life = 3, zombie_life_level = 0.25,        -- s (the template's own limit, set at the cast)
  worm_handover = 0.1,                              -- s before the template's limit: this script takes over
  worm_gravity = 640,                               -- px/s^2 (the template's airborne fall)
  worm_wall_x = 6, worm_wall_y = 4,                 -- the wall probe (as pworm.lua's small worms)
  -- Cerberus soul and the Lightning Orb: one behaviour (cotm_orb_spell.h)
  hand_x = 16, hand_y = 40, rise_speed = 6, rise_height = 112, ceiling_gap = 12, swell_ticks = 5,
  rain_base = 90, rain_level = 10, bolt_every = 12, drift = 0.6, drift_turn = 40, fade_ticks = 24,
  piece_step = 32, piece_ticks = 12, max_pieces = 12,
  -- Skeleton Bomber soul: a lobbed bomb
  bomb_hand_x = 16, bomb_hand_y = 40, bomb_forward = 3, bomb_up = 2.5, bomb_gravity = 0x16C1 / 65536,
  bomb_blast_ticks = 48, bomb_flight_ticks = 360, bomb_probe = 4,
}
CotmSouls = SOULS
-- Cerberus's shot sprite (cotm_cerberus_art SHOT_ANIM), the souls' kit art
local ORB = {small = 0, small_fade = 6, flare = 13, bolt = 16, blank = 25}
local BOMB = {bomb = 0, blast = 1, blank = 2}
-- The item of each orb shot: its pieces are shots of the same item, owned by the caster
local ORB_ITEM = {["cerbs-soul"] = "cerberus", ["cerbs-orb"] = "lightning-orb"}

-- cotm_orb_spell.h Draw: shown, upright, unscaled, the setup's extra layers hidden (anim applied only on a change)
local function draw(s, anim, flip)
  COTM.shot_sprite(s, {anim = anim, flip = flip and true or false, shown = true, rotation = 0, scale_x = 1, scale_y = 1,
                       hide_layers = true})
end
-- cotm_orb_spell.h MoveTo: to (x, y) this frame by velocity (the exe moves it)
local function move_to(s, x, y, dt) hod.shot_move(s, (x - s.x) / dt, (y - s.y) / dt) end
-- The template ends and destroys it (its timer past its limit), nothing drawn
local function finish(s, blank)
  draw(s, blank, false)
  hod.shot_move(s, 0, 0)
  hod.shot_keep(s, false)
  hod.shot_end(s)
end
local function sign(v) return (v == 1 or v == -1) and v or 1 end

-- ---- Poison Worm soul (pworm_soul.cpp) ----------------------------------------------------------------------------
local function worm(s, dt)
  local v = hod.vars(s)
  if not v.started then   -- (the template's state 0 has run: thrown from the hand, not dropped at the feet)
    local dir = sign(s.dir)
    local level = s.level or 0
    v.started, v.dir, v.age, v.zombie = true, dir, 0, 0
    v.life = SOULS.worm_life + SOULS.worm_life_level * level
    v.zombie_limit = SOULS.zombie_life + SOULS.zombie_life_level * level
    hod.shot_place(s, s.x + dir * SOULS.worm_hand_x, s.y - SOULS.worm_hand_y)
    hod.shot_move(s, dir * SOULS.worm_throw_x, -SOULS.worm_throw_y)
    return
  end
  v.age = v.age + dt
  if not v.own then   -- the template's update ran first (beside): a worm's crawl instead of a zombie's walk
    v.zombie = v.zombie + dt
    if s.state == 2 then hod.shot_move(s, sign(s.dir) * SOULS.worm_crawl, s.vy) end
    if v.zombie + SOULS.worm_handover >= v.zombie_limit and v.life > v.zombie_limit then
      v.own, v.dir, v.vy = true, sign(s.dir), s.vy   -- (from the next think the template's update waits)
      hod.shot_mode(s, "instead")
    end
    return
  end
  if v.age >= v.life then   -- the compiled limit: the template's own end (it fades the worm)
    hod.shot_move(s, 0, 0)
    hod.shot_end(s)
    return
  end
  -- its own crawl (the template's states 1-2: fall onto a floor, crawl, turn at walls, fall again off an edge)
  local x, y = s.x, s.y
  if COTM.floor_push(x, y + 1) ~= 0 then
    local p = COTM.floor_push(x, y)
    if p < 0 then hod.shot_place(s, x, y + p) end
    local ahead = x + v.dir * SOULS.worm_wall_x
    if hod.wall(ahead, y - SOULS.worm_wall_y) == true then
      v.dir = -v.dir
      COTM.shot_sprite(s, {flip = v.dir > 0})
    end
    v.vy = 0
    hod.shot_move(s, v.dir * SOULS.worm_crawl, 0)
  else
    v.vy = v.vy + SOULS.worm_gravity * dt
    hod.shot_move(s, s.vx, v.vy)
  end
end

-- ---- Cerberus soul and the Lightning Orb (cotm_orb_spell.h) -------------------------------------------------------
local function shuffled()
  local order = {0, 1, 2, 3}
  for i = 4, 2, -1 do
    local j = hod.rand_int(1, i)
    order[i], order[j] = order[j], order[i]
  end
  return order
end

-- SpawnPiece: one bolt piece from the skill factory, owned by the caster; the column ends at a floor
local function spawn_piece(s, line, from, x, y, gen)
  if gen >= SOULS.max_pieces or COTM.floor_push(x, y) ~= 0 then return end
  local p = hod.spawn_shot(s, {item = ORB_ITEM[line], x = x, y = y, dir = 1, level = from.level})
  if not p then return end
  local pv = hod.vars(p)   -- (it thinks from the next frame: its state is ready before then)
  pv.started, pv.bolt, pv.x, pv.y, pv.gen, pv.level, pv.order, pv.t = true, true, x, y, gen, from.level, shuffled(), 0
end

local function orb_start(s, v)
  v.started = true
  local dir = sign(s.dir)
  v.dir, v.level, v.phase, v.t, v.wave, v.bolt_n, v.risen, v.base_y = dir, math.min(s.level or 0, 9), 0, 0, 0, 0, 0, 0
  v.rain = SOULS.rain_base + SOULS.rain_level * v.level
  v.x, v.y, v.vx = s.x + dir * SOULS.hand_x, s.y - SOULS.hand_y, SOULS.drift * dir
  hod.shot_place(s, v.x, v.y)
end

-- One tick of an orb or a bolt piece -> what to draw, or nil when it ends
local function orb_tick(s, v, line)
  v.t = v.t + 1
  local anim, flip = ORB.small, false
  if v.bolt then
    local k = math.min(v.t // 3, 3)
    anim, flip = ORB.bolt + v.order[k + 1], k % 2 == 1
    if v.t == 3 then spawn_piece(s, line, v, v.x, v.y + SOULS.piece_step, v.gen + 1) end
    if v.t >= SOULS.piece_ticks then return nil end
  elseif v.phase == 0 then   -- rise to the set height, or under a ceiling
    local step = math.min(SOULS.rise_speed, SOULS.rise_height - v.risen)
    if COTM.ceiling(v.x, v.y - step - SOULS.ceiling_gap) or step <= 0 then
      v.phase, v.t = 1, 0
    else
      v.y, v.risen = v.y - step, v.risen + step
      if v.risen >= SOULS.rise_height then v.phase, v.t = 1, 0 end
    end
  elseif v.phase == 1 then   -- swell into the orb
    anim = ORB.small + math.min(v.t, 3)
    if v.t >= SOULS.swell_ticks then v.phase, v.t, v.base_y = 2, 0, v.y end
  elseif v.phase == 2 then   -- sway and rain bolts
    v.wave = v.wave + 0x217
    v.y = v.base_y - 6 * math.sin(v.wave / 65536 * 2 * math.pi)
    if v.t % SOULS.drift_turn == 0 then v.vx = -v.vx end
    v.x = v.x + v.vx
    anim = v.t < 8 and ORB.small + 3 + math.min(v.t // 3, 2) or ORB.flare
    if v.t >= 8 and (v.t - 8) % SOULS.bolt_every == 0 then
      v.bolt_n = v.bolt_n + 1
      local side = v.bolt_n % 2 == 1 and 1 or -1
      spawn_piece(s, line, v, v.x + side * hod.rand_int(0, 4), v.y + SOULS.piece_step, 0)
    end
    if v.t >= v.rain then v.phase, v.t = 3, 0 end
  else   -- shrink away
    anim = ORB.small_fade + math.max(0, 5 - v.t // 4)
    if v.t >= SOULS.fade_ticks then return nil end
  end
  return anim, flip
end
local function orb(line)
  return function(s, dt)
    local o = s.owner
    if o and COTM.kind(o) == "cerbs" then return COTM.follow(s, dt) end   -- Cerberus's own orb or bolt: his row
    local v = hod.vars(s)
    if v.gone then return finish(s, ORB.blank) end
    if not v.started then orb_start(s, v) end   -- a cast: the orb (a piece's state is set when it is made)
    for _ = 1, COTM.ticks(v, dt) do
      v.anim, v.flip = orb_tick(s, v, line)
      if not v.anim then
        v.gone = true
        return finish(s, ORB.blank)
      end
    end
    move_to(s, v.x, v.y, dt)
    draw(s, v.anim or (v.bolt and ORB.bolt + v.order[1] or ORB.small), v.flip)
  end
end

-- ---- Skeleton Bomber soul (sbomb_soul.cpp) ------------------------------------------------------------------------
local function terrain(x, y) return COTM.any_terrain(x, y) end
local function bomb_tick(s, v)
  v.t = v.t + 1
  if not v.blast then
    local hit = (s.struck or 0) ~= v.struck or (s.ends or 0) ~= v.ends
    v.x, v.y = v.x + v.vx, v.y + v.vy
    v.vy = v.vy + SOULS.bomb_gravity
    local d = SOULS.bomb_probe
    local ahead = v.vx >= 0 and d or -d
    if hit or terrain(v.x, v.y + d) or terrain(v.x + ahead, v.y) or terrain(v.x, v.y - d) then
      v.blast, v.t = true, 0
    elseif v.t >= SOULS.bomb_flight_ticks then
      return true
    end
  elseif v.t >= SOULS.bomb_blast_ticks then
    return true
  end
  return false
end
local function bomb(s, dt)
  local v = hod.vars(s)
  if v.gone then return finish(s, BOMB.blank) end
  if not v.started then   -- lobbed from the hand; a hit's "end now" explodes it (hod.shot_keep counts it)
    local dir = sign(s.dir)
    v.started, v.dir, v.t, v.blast = true, dir, 0, false
    v.x, v.y = s.x + dir * SOULS.bomb_hand_x, s.y - SOULS.bomb_hand_y
    v.vx, v.vy = dir * SOULS.bomb_forward, -SOULS.bomb_up
    v.struck, v.ends = s.struck or 0, s.ends or 0
    hod.shot_place(s, v.x, v.y)
    hod.shot_keep(s, true)
  end
  for _ = 1, COTM.ticks(v, dt) do
    if bomb_tick(s, v) then
      v.gone = true
      return finish(s, BOMB.blank)
    end
  end
  if v.blast then hod.shot_move(s, 0, 0) else move_to(s, v.x, v.y, dt) end
  draw(s, v.blast and BOMB.blast or BOMB.bomb, v.dir > 0)   -- (the art faces left)
end

hod.on("shot_think", worm, {filter = {shot = "pworm-soul"}})
hod.on("shot_think", orb("cerbs-soul"), {filter = {shot = "cerbs-soul"}})
hod.on("shot_think", orb("cerbs-orb"), {filter = {shot = "cerbs-orb"}})
hod.on("shot_think", bomb, {filter = {shot = "sbomb-soul"}})
