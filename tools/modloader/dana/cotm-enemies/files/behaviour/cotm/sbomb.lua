-- Skeleton Bomber (CotM enemy 7) as a behaviour enemy: a copy of the 8-bit Bat (enemy "sbomb", think
-- instead, a floor walker) and its bombs, puppets that behave like Legion's falling body (shot "sbomb-bomb", think
-- instead). By Dana (danacrysalis), ported with permission: tools/
-- cotmmodule/src/sbomb_module.cpp and sbomb_shot.cpp (cotm_puppet_shot.h), from the user's own ROM (Dana's
-- SKELETON_BOMBER_SPEC.md).
--
-- CotM (60 ticks a second): walks 0.25 px/tick, turning by a timer (40 at spawn; 30-40 ticks when it was heading
-- toward the player within 48 px or away while farther, else 10-15) and at walls. A throw timer (0 at spawn) restarts
-- at 150-210 ticks; with the player within 136 px across and 112 px up/down it stops, faces the player and throws
-- (15 + 6 + 15 ticks; the bomb leaves at tick 21, 14 px ahead and 24 px up), else the timer is quartered. The bomb
-- falls (0x16C1 / 65536 px/tick^2) and explodes on any terrain (48 ticks), or is gone after 6 s. A hit stuns it 12
-- ticks (the Bat's flight absorbed). Death: 32 ticks (the bones scatter), then the Bat's own death.
local S = {
  fire = 0x4000010A,             -- the bomb's touch: fire (as the 8-bit Fishman's fireball)
  rows = 32,
  walk = 0.25,                   -- px/tick
  throw_ticks = 36, release = 21, death_ticks = 32, blast_ticks = 48, bomb_life = 360,
  gravity = 0x16C1 / 65536,
  anim_walk = 0, anim_throw = 1, anim_death = 2,   -- body animations (cotm_bomber_art BODY_ANIM)
  shot_bomb = 0, shot_blast = 1,                   -- the shot's (SHOT_ANIM)
  stun = 12,
  fall = 600, fall_max = 300,    -- px/s^2, px/s (the compiled update's own fall while off the floor)
  wall_ahead = 12, wall_up = 16, -- the wall probe (only where the wall contacts can't be read)
}
SBOMB = S
local R = COTM.random

local function set_anim(e, v, anim)
  if v.anim == anim then return end
  v.anim = anim
  COTM.enemy_sprite(e, {anim = anim})
end
local function set_facing(e, v)   -- (the art faces left: mirrored to face right)
  COTM.enemy_sprite(e, {flip = v.dir > 0})
end

local function throw(e, v)
  local x, feet, px, py = e.x, e.y, e.target_x, e.target_y
  local dx, dy = math.min(math.abs(px - x), 160), math.min(math.abs(py - feet), 120)
  local facing_player = (px - x) * v.dir > 0
  local b = {x = x + 14 * v.dir, y = feet - 24, t = 0, blast = false}
  b.vx = v.dir * (facing_player and dx / 136 or R(0x1001) / 65536)
  b.vy = -2 - (py < feet and 3 * (dx + dy) / 496 or 0)
  b.id = COTM.spawn(e, v, S.rows, {shot = "sbomb-bomb", power = 1, attributes = S.fire}, b.x, b.y, S.shot_bomb, false)
  if b.id then
    local bombs = v.bombs
    bombs[#bombs + 1] = b
    v.bombs = bombs
  end
end

local function tick_bombs(v)
  local keep = {}
  for _, m in ipairs(v.bombs) do
    m.t = m.t + 1
    if m.blast then
      if m.t >= S.blast_ticks then m.id = COTM.remove(v, m.id) end
    else
      m.x, m.y = m.x + m.vx, m.y + m.vy
      m.vy = m.vy + S.gravity
      local hit = COTM.any_terrain(m.x, m.y + 3) or COTM.any_terrain(m.x + (m.vx >= 0 and 3 or -3), m.y) or
                  COTM.any_terrain(m.x, m.y - 3)
      if hit then   -- CotM: explode
        m.blast, m.t = true, 0
        COTM.set_row(v, m.id, m.x, m.y, S.shot_blast, false)
      elseif m.t >= S.bomb_life then
        m.id = COTM.remove(v, m.id)
      else
        COTM.set_row(v, m.id, m.x, m.y, S.shot_bomb, m.vx < 0)
      end
    end
    if m.id then keep[#keep + 1] = m end
  end
  v.bombs = keep
end

local function wall_ahead(e, v)
  local c
  if v.dir < 0 then c = e.wall_left else c = e.wall_right end
  local touch = COTM.contact(c)
  if touch ~= nil then return touch end
  return hod.wall(e.x + v.dir * S.wall_ahead, e.y - S.wall_up) == true
end

local function tick(e, v)
  v.t = v.t + 1
  tick_bombs(v)
  local x, feet, px, py = e.x, e.y, e.target_x, e.target_y
  if v.stun > 0 then
    v.stun, v.vx = v.stun - 1, 0
    return
  end
  if v.throwing then   -- 0x0802C40C / 0x0802C4C4
    v.vx = 0
    set_anim(e, v, S.anim_throw)
    v.throw_clock = v.throw_clock + 1
    if v.throw_clock == S.release then throw(e, v) end
    if v.throw_clock >= S.throw_ticks then
      v.throwing, v.throw_clock = false, 0
      v.dir = R(2) == 1 and 1 or -1   -- CotM: walks on either way
      set_anim(e, v, S.anim_walk)
    end
    set_facing(e, v)
    return
  end
  set_anim(e, v, S.anim_walk)   -- walk (0x0802C2B4)
  v.throw_t = v.throw_t - 1
  if v.throw_t <= 0 then
    v.throw_t = R(61) + 150
    if math.abs(px - x) <= 136 and math.abs(py - feet) <= 112 then
      v.throwing, v.throw_clock = true, 0
      v.dir = px >= x and 1 or -1   -- (user, 2026-11-21: always toward the player)
      set_facing(e, v)
      v.vx = 0
      return
    end
    v.throw_t = v.throw_t // 4
  end
  if wall_ahead(e, v) then v.dir, v.turn_t = -v.dir, R(11) + 30 end
  v.turn_t = v.turn_t - 1
  if v.turn_t <= 0 then
    local far = math.abs(px - x) > 48
    local toward = (px - x) * v.dir > 0
    local long
    if toward then long = not far else long = far end
    v.turn_t = long and R(11) + 30 or R(6) + 10   -- 0x0802C396
    v.dir = -v.dir
  end
  v.vx = v.dir * S.walk * 60
  set_facing(e, v)
end

hod.on("think", function(e, dt)
  local v = hod.vars(e)
  v.cotm = "sbomb"
  if not v.started then
    v.started, v.dir, v.turn_t, v.throw_t, v.t, v.stun, v.throw_clock = true, 1, 40, 0, 0, 0, 0
    v.throwing, v.vx, v.vy, v.bombs = false, 0, 0, {}
    v.dir = e.target_x >= e.x and 1 or -1
  end
  local seq = e.death_ticks or 0
  if seq > 0 then   -- CotM death: the bones scatter (32 ticks), the bombs fly on; then the Bat's death
    v.hit = false
    set_anim(e, v, S.anim_death)
    hod.enemy_move(e, 0, 0)
    tick_bombs(v)
    if seq == 1 then   -- (its last tick: bombs and explosions still out go with it)
      COTM.remove_all(v)
      v.bombs = {}
    end
    return
  end
  if v.hit then v.hit, v.stun = false, S.stun end   -- a hit: CotM's short stun, not the Bat's flight
  for _ = 1, COTM.ticks(v, dt) do tick(e, v) end
  if COTM.floor_push(e.x, e.y + 2) == 0 then   -- off the floor: falls (the floor walker keeps it on the floor)
    v.vy = math.min(v.vy + S.fall * dt, S.fall_max)
  else
    v.vy = 0
  end
  hod.enemy_move(e, v.vx, v.vy)
end, {filter = {enemy = "sbomb"}})

hod.on("dying", function(e) return {sequence_ticks = S.death_ticks} end, {filter = {enemy = "sbomb"}})

hod.on("hurt", function(t, s, amount)
  if COTM.kind(t) ~= "sbomb" then return nil end
  hod.vars(t).hit = true
  return {absorb = true}
end)

hod.on("shot_think", function(s, dt) COTM.follow(s, dt) end, {filter = {shot = "sbomb-bomb"}})
