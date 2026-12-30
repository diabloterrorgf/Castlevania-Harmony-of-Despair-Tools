-- Ectoplasm (fu_he): its own AI, written down (docs/research/ai_copies/fu_he.md). Its think 0x822CFF10 (state +0xF3A4:
-- 0 start, 1 drift, 2 swirl, 4 dying, 5 gone; the swirl's sub-state +0xF414). It has no collision of its own: it floats
-- through everything. Points are kept relative to its home (dx(home)), as its code keeps them in the stage.
-- Its death is always its own (its voice, a burst, fading out in 20 steps).
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("fu_he")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {hx = 0, hy = 0, g = 0, wob = 0, sx = 0, sy = 0, a = 0, r = 0, laps = 0, turned = 0, sc = 0, spd = 0}

local function div(a, b) return b ~= 0 and a / b or 0 end          -- (by 0: 0)
local function sign(x) return x > 0 and 1 or x < 0 and -1 or 0 end  -- 1, -1 or 0
local function angle(y, x) return (x ~= 0 or y ~= 0) and math.deg(math.atan(y, x)) or 0 end

enemy.states.start = function(me)       -- state 0: its first heading is its facing (+0x78); then it drifts
  me.hx = 1
  if me:chance(50) then                 -- (its placed facing is not readable here: one side at random)
    me.hx = -1
  end
  me.hy = 0
  me.g = 0                              -- its swell (+0xF428): drawn at 1 + g x 0.5 when not wobbling
  me.wob = 0                            -- its wobble counter (+0xF4B4), 0 when not wobbling
  return "drift"
end

enemy.states.drift = function(me)       -- state 1: a heading pulled toward its home by small random turns, 10 px/s
  local k = me:frame_time() * 60
  if me:was_hit() and me:has_player() then  -- its hit virtual: remembers where its target stood, starts the wobble
    me.sx = me:dx("player") - me:dx("home")
    me.sy = me:dy("player") - me:dy("home")
    me.wob = 1
  end
  local tx = me:random(0.01, 0.03)      -- (two random turns a frame, one per axis)
  local ty = me:random(0.01, 0.03)
  if me:room() ~= me:room("home") then  -- outside its own room it turns harder (+0.01)
    tx = tx + 0.01
    ty = ty + 0.01
  end
  me.hx = me.hx + tx * sign(me:dx("home")) * k
  me.hy = me.hy + ty * sign(me:dy("home")) * k
  local l = math.sqrt(me.hx * me.hx + me.hy * me.hy)
  if l > 0 then
    me.hx = me.hx / l
    me.hy = me.hy / l
  end
  if me:distance("home") > 100 then     -- beyond 100 px: half its heading, half straight back home
    me:velocity((div(me:dx("home"), me:distance("home")) + me.hx) * 5, (div(me:dy("home"), me:distance("home")) + me.hy) * 5)
  else
    me:velocity(me.hx * 10, me.hy * 10)
  end
  if me.wob > 0 then                    -- the wobble: its size pulses for 48 frames
    me.wob = me.wob + k
    me:scale(1 + math.sin(math.rad(me.wob * 0.5 * 57.3)) * 0.4)
    if me.wob > 48 then
      me.wob = 0
      me.g = 0
      -- a player inside a 300 px box around it and in its room: it swirls round the remembered spot
      if me:has_player() and math.abs(me:dx("player")) < 300 and math.abs(me:dy("player")) < 300
          and me:room("player") == me:room() then
        return "swirl_in"
      end
    end
  else
    me.g = math.max(me.g - 0.1 * k, 0)
    me:scale(1 + me.g * 0.5)
  end
end

enemy.states.swirl_in = {               -- state 2, sub-state 0: flies onto its circle (140 px out from the spot)
  on_enter = function(me)
    local k = me:frame_time() * 60
    local ox = me.sx + me:dx("home")    -- (the spot, from it)
    local oy = me.sy + me:dy("home")
    me.a = angle(0 - oy, 0 - ox)        -- (its angle round the spot)
    me.r = 140
    me.laps = 0
    me.turned = 0
    me.sc = 1 + me.g * 0.5
  end,
  each_frame = function(me)             -- sub-state 1: 2.5 degrees a frame round the spot, 7 px closer each lap, 3 laps
    local k = me:frame_time() * 60
    if me:was_hit() and me:has_player() then  -- (a new hit moves the spot)
      me.sx = me:dx("player") - me:dx("home")
      me.sy = me:dy("player") - me:dy("home")
    end
    local ox = me.sx + me:dx("home")
    local oy = me.sy + me:dy("home")
    me.a = me.a + 2.5 * k
    me.turned = me.turned + 2.5 * k
    if me.turned >= 360 then
      me.turned = me.turned - 360
      me.laps = me.laps + 1
      me.r = 140 - 7 * me.laps
    end
    if me.laps >= 3 then
      me.spd = 0
      return "settle"
    end
    -- (on its circle by the next frame)
    me:velocity((ox + me.r * math.cos(math.rad(me.a))) * 60, (oy + me.r * math.sin(math.rad(me.a))) * 60)
    me.sc = math.min(me.sc + 0.05 * k, 4)  -- swells to 4x its size
    me:scale(me.sc)
  end,
}

enemy.states.settle = function(me)      -- sub-state 2: speeds up 0.05 px a frame each frame (at most 4) onto the spot,
  local ox = me.sx + me:dx("home")      -- until within 3 px (its course turns 13 % a frame toward it: here straight at it)
  local oy = me.sy + me:dy("home")
  local d = math.sqrt(ox * ox + oy * oy)
  if d < 3 then
    me:velocity(0, 0)
    return "shrink"
  end
  me.spd = math.min(me.spd + 0.05 * me:frame_time() * 60, 4)
  me:velocity(div(ox, d) * math.min(d, me.spd) * 60, div(oy, d) * math.min(d, me.spd) * 60)
end

enemy.states.shrink = function(me)      -- sub-state 3: shrinks back to its size, 0.08 a frame, then drifts again
  me:velocity(0, 0)
  me.sc = math.max(me.sc - 0.08 * me:frame_time() * 60, 1)
  me:scale(me.sc)
  if me.sc <= 1 then
    me.g = 0
    me.wob = 0
    return "drift"
  end
end
