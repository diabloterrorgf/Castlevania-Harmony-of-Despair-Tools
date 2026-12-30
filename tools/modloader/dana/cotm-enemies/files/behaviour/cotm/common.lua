-- CotM enemies as behaviour mods (docs/research/behaviour_api/COTM_ENEMIES_BEHAVIOUR_PLAN.md part G): the shared
-- helpers of pworm.lua, sbomb.lua and cerbs.lua (one Lua state per mod: this entry script loads first). By Dana
-- (danacrysalis), ported with permission: the behaviour is Dana's compiled modules' (tools/cotmmodule/src), line for
-- line where the engine allows it.
COTM = {}

-- CotM runs once per 60 Hz tick. The compiled modules step their logic by an accumulator capped at 4 ticks a frame.
COTM.TICK = 1 / 60
function COTM.ticks(v, dt)
  v.acc = math.min((v.acc or 0) + dt, 4 * COTM.TICK)
  local n = 0
  while v.acc >= COTM.TICK do
    v.acc = v.acc - COTM.TICK
    n = n + 1
  end
  return n
end

function COTM.uniform(lo, hi) return lo + (hi - lo) * hod.rand() end
function COTM.random(n) return hod.rand_int(0, n - 1) end   -- (C++'s Random(n): 0..n-1)
function COTM.idiv(a, b)                                     -- (C's integer division: toward zero)
  local q = a / b
  return q >= 0 and math.floor(q) or math.ceil(q)
end
function COTM.clamp(v, lo, hi) return v < lo and lo or v > hi and hi or v end

-- The stage probes (game calls; nil outside a game scope or without a stage counts as open space)
function COTM.floor_push(x, y) return hod.floor_push(x, y) or 0 end   -- < 0: px up out of a floor or ledge
function COTM.ceiling(x, y)
  local c = hod.ceiling_push(x, y)
  return c ~= nil and c ~= 0
end
function COTM.any_terrain(x, y)   -- (cotm_common.h AnyTerrain: floor, ceiling or wall)
  return COTM.floor_push(x, y) ~= 0 or COTM.ceiling(x, y) or hod.wall(x, y) == true
end

-- Sprites: on an engine without these calls the enemies still move and hit, but show their templates' frames.
function COTM.enemy_sprite(e, t)
  local f = hod.enemy_sprite
  if f then return f(e, t) end
  return false
end
function COTM.shot_sprite(s, t)
  local f = hod.shot_sprite
  if f then return f(s, t) end
  return false
end
-- The boss fight's start (the stand-in's +62 = 1: the boss music)
function COTM.boss_start(e)
  local f = hod.enemy_boss_start
  if f then return f(e) end
  return false
end

-- One of the game's own contact fields (a signed push-out, 0 = none): true / false, nil when it can't be read
function COTM.contact(c)
  if c == nil then return nil end
  return c ~= 0 and c ~= false
end

-- Puppet shots (cotm_puppet_shot.h): an enemy runs CotM's projectile logic and keeps one row per shot in its own
-- vars (rows[serial] = {x, y, anim, flip, rot, sx, sy}); the shot fired with that serial as its marker follows its row
-- every frame by velocity and ends when the row is gone (or its owner is). Serials are never reused, so a new shot
-- never takes an old one's row (the compiled table's 30-tick cool-down).
function COTM.rows(v)
  if not v.rows then v.rows, v.serial, v.nrows = {}, 0, 0 end
  return v.rows
end
function COTM.spawn(e, v, max, req, x, y, anim, flip)
  local rows = COTM.rows(v)
  if v.nrows >= max then return nil end
  local serial = v.serial + 1
  req.x, req.y, req.marker = x, y, serial
  if not hod.enemy_shot(e, req) then return nil end
  v.serial, v.nrows = serial, v.nrows + 1
  rows[serial] = {x = x, y = y, anim = anim, flip = flip and true or false, rot = 0, sx = 1, sy = 1}
  return serial
end
function COTM.set_row(v, id, x, y, anim, flip)
  local r = id and v.rows and v.rows[id]
  if not r then return end
  r.x, r.y, r.anim, r.flip = x, y, anim, flip and true or false
end
function COTM.set_transform(v, id, rot, sx, sy)
  local r = id and v.rows and v.rows[id]
  if not r then return end
  r.rot, r.sx, r.sy = rot, sx, sy
end
function COTM.remove(v, id)
  if id and v.rows and v.rows[id] then
    v.rows[id] = nil
    v.nrows = v.nrows - 1
  end
  return nil
end
function COTM.remove_all(v)
  if v.rows then
    for id in pairs(v.rows) do v.rows[id] = nil end
    v.nrows = 0
  end
end
-- A puppet shot's think (shot line "instead", template legion_body): follow the row, or end
function COTM.follow(s, dt)
  local sv = hod.vars(s)
  if sv.row == nil then sv.row, sv.owner = s.marker or 0, s.owner end
  local o = sv.owner
  local rows = o and hod.vars(o).rows
  local r = rows and rows[sv.row]
  if not r then
    hod.shot_move(s, 0, 0)
    hod.shot_end(s)
    return
  end
  if sv.rx == r.x and sv.ry == r.y then   -- (it stands still, as a blast does: put there each frame, because at a floor
    hod.shot_place(s, r.x, r.y)           -- the falling body takes its own speed again and would slide)
    hod.shot_move(s, 0, 0)
  else
    hod.shot_move(s, (r.x - s.x) / dt, (r.y - s.y) / dt)
  end
  sv.rx, sv.ry = r.x, r.y
  COTM.shot_sprite(s, {anim = r.anim, flip = r.flip, shown = true, rotation = r.rot, scale_x = r.sx, scale_y = r.sy,
                       hide_layers = true})
end

-- Which of this mod's enemies a handle is (set at its first think; nil for players and other enemies)
function COTM.kind(h) return hod.vars(h).cotm end
