-- Ghost (sf_bor): its own think, states 0-3 below (docs/research/ai_copies/sf_bor.md). No collision of its own: it
-- floats through walls. Speeds in px/s (the script divides by 60); its heading (ux, uy) is a unit vector it turns.
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("sf_bor")
enemy.first = "appear"
-- its own values (me.<name>) and what they start as
enemy.values = {ux = 0, uy = 0, alpha = 0, base = 0, n = 0, nx = 0, ny = 0, k = 0, rl = 0, rx = 0, ry = 0}

local function div(a, b) return b ~= 0 and a / b or 0 end          -- (by 0: 0)
local function sign(x) return x > 0 and 1 or x < 0 and -1 or 0 end  -- 1, -1 or 0

enemy.states.appear = function(me)      -- state 0: its sound, animation 1, a start heading; invisible at first
  me:sound("SE_EN_GHOST_SHUTSUGEN")
  me:play("hover")
  me.ux = 1
  me.uy = 0
  if not me:facing_player() then
    me.ux = -1
  end
  me.alpha = 0
  me:opacity(0)
  me.base = 20                          -- its speed: 20 px/s, 30 on Hard
  me.n = 0.02                           -- its turn per frame: up to 0.02 per axis, 0.04 on Hard
  if me:hard_mode() then
    me.base = 30
    me.n = 0.04
  end
  return "drift"
end

enemy.states.drift = function(me)       -- state 1: fades in, drifts at random near its spawn point
  if me:was_hit() then
    return "recoil"
  end
  me.alpha = math.min(255, me.alpha + 60 * me:frame_time())
  me:opacity(me.alpha * 100 / 255)
  me.nx = me:random(0 - me.n, me.n)
  me.ny = me:random(0 - me.n, me.n)
  if me:distance("home") > 64 then      -- too far from its spawn point: its nudges point home
    me.nx = math.abs(me.nx) * sign(me:dx("home"))
    me.ny = math.abs(me.ny) * sign(me:dy("home"))
  end
  me.ux = me.ux + me.nx
  me.uy = me.uy + me.ny
  local l = math.sqrt(me.ux * me.ux + me.uy * me.uy)
  me.ux = div(me.ux, l)
  me.uy = div(me.uy, l)
  me:velocity(me.ux * me.base, me.uy * me.base)
  if me.ux > 0 then
    me:face("right")
  else
    me:face("left")
  end
  -- fully visible: a player in front of it within 100 px across and 100 px up or down
  if me.alpha >= 255 and me:has_player() and me:facing_player() and math.abs(me:dx("player")) < 100
      and math.abs(me:dy("player")) < 100 then
    me.k = 50
    return "chase"
  end
end

enemy.states.chase = function(me)       -- state 2: homes in, its heading turning gradually toward the player
  if me:was_hit() then
    return "recoil"
  end
  if not me:has_player() then
    return "drift"
  end
  me.k = me.k + me:frame_time() * 60
  if me.k >= 50 then                    -- every 50 frames: faces the player, picks its turn toward the player's side
    me.k = 0
    me:face("player")
    me.nx = me:random(0, me.n) * sign(me:dx("player"))
    me.ny = me:random(0, me.n) * sign(me:dy("player"))
  end
  me.ux = me.ux + me.nx
  me.uy = me.uy + me.ny
  local l = math.sqrt(me.ux * me.ux + me.uy * me.uy)
  me.ux = div(me.ux, l)
  me.uy = div(me.uy, l)
  local d = me:distance("player")
  local s = me.base
  if d < 150 then                       -- closer than 150 px: up to twice as fast
    s = me.base * (2 - d / 150)
  end
  me:velocity(me.ux * s, me.uy * s)
end

enemy.states.recoil = function(me)      -- state 3: pushed off at twice its speed, slowing to its speed over 30 frames
  if me:time_in_state() == 0 or me.rl == 0 then
    me.rx = 0 - me:dx("player")         -- (the original is pushed along the hit's own direction)
    me.ry = 0 - me:dy("player")
    me.rl = math.sqrt(me.rx * me.rx + me.ry * me.ry)
    if me.rl == 0 then
      me.rx = 1
      me.rl = 1
    end
    me.rx = div(me.rx, me.rl)
    me.ry = div(me.ry, me.rl)
  end
  local s = 2 * me.base - me:time_in_state() * 60 * me.base / 30
  me:velocity(me.rx * s, me.ry * s)
  if s <= me.base then
    me.rl = 0
    if me:has_player() and math.abs(me:dx("player")) < 200 and math.abs(me:dy("player")) < 200 then
      me.k = 50
      return "chase"
    end
    return "drift"
  end
end
