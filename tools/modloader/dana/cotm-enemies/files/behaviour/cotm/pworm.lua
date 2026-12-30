-- Poison Worm (CotM enemy 50) as a behaviour enemy: a copy of the 8-bit Bat (enemy "pworm", think
-- instead) and its small worms, a shot that behaves like Legion's falling body (shot "pworm-small", think beside). By Dana (danacrysalis), ported with permission: tools/cotmmodule/src/
-- pworm_module.cpp and pworm_shot.cpp, Dana's final tuning.
--
-- The mass hangs, creeps toward the player's x within 32 px of where it spawned (re-aiming every 2-4 s), never flies.
-- While the player is below it (|dx| <= 96, 0 < dy <= 156) it releases small worms as enemy shots: bursts of 4, 20-40
-- frames apart, then 210 frames, with at most 12 of its shots within their 20 s lifetime. A hit throws three worm
-- chunks (the Bat's flight is absorbed); its death explodes in place for 60 ticks, then the Bat's own death.
local P = {
  shot_attributes = 0x40004042,       -- Legion's body request (0x40000042) + poison (0x4000)
  harmless = 0x40000000,
  creep = 7.5,                        -- px/s (CotM 0.125 px/frame)
  home_range = 32,
  retarget_min = 2, retarget_max = 4,
  range_x = 96, range_y = 156,
  drop_y = 24, drop_spread_x = 10,
  burst_gap_min = 20 / 60, burst_gap_max = 40 / 60, burst_pause = 210 / 60, burst = 4,
  max_children = 12, shot_life = 20,
  hit_debris = 3,
  death_ticks = 60, death_gap = 6,    -- explosions at tick % 6 == 1, chunks at tick % 6 == 2
  explosion_y = 18, death_sink = 0,
}
PWORM = P   -- (the offline checks read the numbers)
local U = COTM.uniform

-- One shot of the mass (as Legion fills its body request): marker 0 right / 1 left a small worm; 2 left / 3 right a
-- worm-chunk debris; 4 an explosion (the small-worm shot makes both harmless and flies them itself)
local function release(e, x, y, marker, harmful)
  return hod.enemy_shot(e, {shot = "pworm-small", x = x, y = y, power = 0.6, marker = marker,
                            attributes = harmful and P.shot_attributes or P.harmless})
end
local function debris(e)
  local x, y = e.x + U(-12, 12), e.y + U(2, 12)
  return release(e, x, y, hod.rand() < 0.5 and 2 or 3, false)
end
local function explode(e)
  return release(e, e.x + U(-10, 10), e.y + P.explosion_y + U(-4, 4), 4, false)
end

local function frame(e, v, dt)
  local x, y = e.x, e.y
  if not v.started then
    v.started, v.home_x, v.retarget, v.release, v.left, v.clock, v.expiry = true, x, 0, 0, P.burst, 0, {}
  end
  local px, py = e.target_x, e.target_y
  v.retarget = v.retarget - dt
  if v.retarget <= 0 then
    v.dir = px > x and 1 or -1
    v.retarget = U(P.retarget_min, P.retarget_max)
  end
  if x < v.home_x - P.home_range then v.dir = 1 end
  if x > v.home_x + P.home_range then v.dir = -1 end
  hod.enemy_move(e, v.dir * P.creep, 0)

  v.clock = v.clock + dt
  local live = {}
  for _, t in ipairs(v.expiry) do if t > v.clock then live[#live + 1] = t end end
  v.expiry = live
  v.release = v.release - dt
  if v.release <= 0 then
    local dx, dy = math.abs(px - x), py - y
    if dy > 0 and dx <= P.range_x and dy <= P.range_y then   -- CotM: player below and near
      if #v.expiry < P.max_children then
        local cx, cy = x + U(-P.drop_spread_x, P.drop_spread_x), y + P.drop_y + U(0, 4)
        if release(e, cx, cy, hod.rand() < 0.5 and 1 or 0, true) then   -- (CotM: a random crawl direction)
          local ex = v.expiry
          ex[#ex + 1] = v.clock + P.shot_life
          v.expiry = ex
        end
      end
      v.left = v.left - 1
      if v.left <= 0 then
        v.left, v.release = P.burst, P.burst_pause
      else
        v.release = U(P.burst_gap_min, P.burst_gap_max)
      end
    else
      v.release = U(P.burst_gap_min, P.burst_gap_max)
    end
  end
end

-- CotM death (0x080582EC): still; explosions and chunks every 6 ticks for 60 ticks (collision off at once: option
-- no_collision_dying); then the Bat's own death is the final puff
local function dying(e, v)
  local tick = P.death_ticks + 1 - e.death_ticks   -- 1..60
  v.hit = false
  if tick % P.death_gap == 1 then explode(e) end
  if tick % P.death_gap == 2 then debris(e) end
  hod.enemy_move(e, 0, P.death_sink)
end

hod.on("think", function(e, dt)
  local v = hod.vars(e)
  v.cotm = "pworm"
  if (e.death_ticks or 0) > 0 then return dying(e, v) end
  if v.hit then   -- a hit that doesn't kill: chunks (the Bat's flight was absorbed)
    v.hit = false
    if v.started then for _ = 1, P.hit_debris do debris(e) end end
  end
  frame(e, v, dt)
end, {filter = {enemy = "pworm"}})

hod.on("dying", function(e)
  local v = hod.vars(e)
  if not v.started then return nil end   -- (it never hung: the Bat's death at once, as the compiled one)
  return {sequence_ticks = P.death_ticks}
end, {filter = {enemy = "pworm"}})

-- A hit keeps the mass hanging: the Bat's hit flag is cleared before its next think (absorb); the chunks follow there
hod.on("hurt", function(t, s, amount)
  if COTM.kind(t) ~= "pworm" then return nil end
  hod.vars(t).hit = true
  return {absorb = true}
end)

-- ---- the small worms and the mass's debris ("pworm-small"; the falling body's update runs first: beside) -----------
local W = {
  crawl = 9.375,             -- px/s (CotM 0.15625 px/frame)
  life = 20,                 -- s (the mass's shot_life)
  fall_anim = 0x70, crawl_anim = 0x72, death_anim = 0x71,
  debris_anims = {0x60, 0x61, 0x62, 0x63}, debris_gravity = 420,
  explosion_anim = 0x64, explosion_time = 32 / 60,
  -- (the wall probe: the body bursts when a point 8 px ahead of it is in a wall. It rests 16 px above the floor, so 12 px
  -- below it is about 4 px above the floor: steps of half a tile and more count, slopes don't)
  wall_ahead = 10, wall_up = -12,
}
PWORM_SMALL = W

local function chunk_setup(sv, marker)
  if marker == 4 then
    sv.vx, sv.vy, sv.age, sv.life, sv.anim, sv.exploding = 0, 0, 0, W.explosion_time, W.explosion_anim, true
  else
    sv.vx = (marker == 2 and -1 or 1) * U(30, 90)
    sv.vy, sv.age, sv.life = -U(90, 180), 0, U(0.35, 0.6)
    sv.anim, sv.exploding = W.debris_anims[hod.rand_int(1, 4)], false
  end
end

hod.on("shot_think", function(s, dt)
  local sv = hod.vars(s)
  if sv.kind == nil then   -- (its first think: the compiled setup's choices)
    local m = s.marker or 0
    if m == 2 or m == 3 or m == 4 then
      sv.kind, sv.left = "chunk", m == 2
      chunk_setup(sv, m)
    else
      sv.kind, sv.left, sv.age = "worm", m == 1, 0
    end
  end
  if sv.kind == "chunk" then   -- its own flight, not the body's states
    sv.age = sv.age + dt
    if not sv.exploding then sv.vy = sv.vy + W.debris_gravity * dt end
    if not sv.exploding and sv.age >= sv.life then chunk_setup(sv, 4) end   -- the fake worm bursts
    hod.shot_move(s, sv.vx, sv.vy)
    COTM.shot_sprite(s, {anim = sv.anim, flip = not sv.left, shown = true, hide_layers = true})
    if sv.age >= sv.life then hod.shot_end(s) end
    return
  end
  sv.age = sv.age + dt
  local state = s.state   -- (the falling body's: 0 falling, 1 on the floor, 2 and up its death)
  if state and state >= 2 then   -- (dying: the body's own update ends it)
    COTM.shot_sprite(s, {anim = W.death_anim, flip = not sv.left, shown = true, hide_layers = true})
    return
  end
  if sv.age > W.life then   -- crawls off: the body's death spray
    hod.shot_end(s, "die")
    return
  end
  local dir = sv.left and -1 or 1
  local c
  if sv.left then c = s.wall_left else c = s.wall_right end
  -- (the falling body doesn't ask the game for its walls: the contacts read 0 even at one, so the probe decides)
  local touch = COTM.contact(c) or hod.wall(s.x + dir * W.wall_ahead, s.y - W.wall_up) == true
  if touch and (state or 1) == 1 then   -- turns at walls
    sv.left = not sv.left
    dir = -dir
  end
  local vy = s.vy or 0
  hod.shot_move(s, dir * W.crawl, vy)   -- (the body's update set its fall; the crawl speed is the worm's)
  local falling = math.abs(vy) > 1
  if state then falling = state == 0 end
  COTM.shot_sprite(s, {anim = falling and W.fall_anim or W.crawl_anim, flip = not sv.left, shown = true,
                       hide_layers = true})
end, {filter = {shot = "pworm-small"}})
