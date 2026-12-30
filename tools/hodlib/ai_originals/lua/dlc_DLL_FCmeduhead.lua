-- R. Medusa = Medusa Head (DLL_FCmeduhead): its own AI, written down (docs/research/ai_copies/DLL_FCmeduhead.md).
-- Think 0x88811848, state +17600: 0 start 0x88811928, 1 appear 0x88811A78, 2 cross 0x88811B58, 3 respawn 0x88811C50,
-- 4 dying (its own code). No collision; it never looks at the players.
-- Its lane is its placement's patrol box, which the script can't read. Stand-in: a box centred on where it is placed,
-- `half` px to each side and `tall` px high: set them to the box's half width and height.
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("DLL_FCmeduhead")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {half = 0, tall = 0, period = 0, phase = 0, side = 0, delay = 0, vis = false}

local function div(a, b) return b ~= 0 and a / b or 0 end          -- (by 0: 0)

enemy.states.start = function(me)       -- activation 0x88811650 and state 0
  me:gravity(false)
  me:walls(false)
  me:hide()
  me:harmless(true)
  me:velocity(0, 0)
  me.half = 160                         -- (stand-in) half the patrol box's width, px
  me.tall = 0                           -- (stand-in) the patrol box's height, px
  me.period = 2                         -- its weave: 48 px up and down every 2 s (1.5 s on Hard), from a random phase
  if me:hard_mode() then
    me.period = 1.5
  end
  me.phase = me:random(0, me.period)
  me:offset(0, math.sin(math.rad(div(me.phase * 360, me.period))) * 48)
  local ox = -me:dx("home")             -- (its x from the box's middle)
  if ox < 0 then                        -- nearer the left edge: it goes there and will fly right
    me.side = 1
    me:face("right")
    me.delay = (ox + me.half) / 45
    me:teleport(-me.half - ox, 0)
  else                                  -- else the right edge, flying left
    me.side = -1
    me:face("left")
    me.delay = (me.half - ox) / 45
    me:teleport(me.half - ox, 0)
  end
  return "hold"
end

enemy.states.hold = function(me)        -- hidden, harmless, for (distance it moved to the edge) / 45 s
  me:wait(math.max(me.delay, 0))
  return "appear"
end

enemy.states.appear = {                 -- state 1: touch on, 90 px/s across, flickers in for 1 s
  on_enter = function(me)
    me:harmless(false)
    me:velocity(me.side * 90, 0)
    me.vis = false
  end,
  each_frame = function(me)
    me.phase = me.phase + me:frame_time()
    if me.phase > me.period then
      me.phase = me.phase - me.period
    end
    me:offset(0, math.sin(math.rad(div(me.phase * 360, me.period))) * 48)
    if me:time_in_state() >= 1 then
      me:show()
      return "cross"
    end
    me.vis = not me.vis
    if me.vis then
      me:show()
    else
      me:hide()
    end
  end,
}

enemy.states.cross = function(me)       -- state 2: 90 px/s, level, until it is past the far edge
  me:velocity(me.side * 90, 0)
  me.phase = me.phase + me:frame_time()
  if me.phase > me.period then
    me.phase = me.phase - me.period
  end
  me:offset(0, math.sin(math.rad(div(me.phase * 360, me.period))) * 48)
  local ox = -me:dx("home")
  if me.side > 0 and ox > me.half then
    return "respawn"
  end
  if me.side < 0 and ox < -me.half then
    return "respawn"
  end
end

enemy.states.respawn = function(me)     -- state 3: flickers out for 0.3 s (still flying, still hurting)
  me.phase = me.phase + me:frame_time()
  if me.phase > me.period then
    me.phase = me.phase - me.period
  end
  me:offset(0, math.sin(math.rad(div(me.phase * 360, me.period))) * 48)
  if me:time_in_state() >= 0.3 then
    me:hide()
    local ox = -me:dx("home")
    local oy = -me:dy("home")
    local ny = me:random(-me.tall / 2, me.tall / 2)  -- a random height inside the box
    if me:random_int(0, 9999) < 5000 then  -- 50/50: the left edge flying right, or the right edge flying left
      me.side = 1
      me:face("right")
      me:teleport(-me.half - ox, ny - oy)
    else
      me.side = -1
      me:face("left")
      me:teleport(me.half - ox, ny - oy)
    end
    me:heal()
    return "appear"
  end
  me.vis = not me.vis
  if me.vis then
    me:show()
  else
    me:hide()
  end
end
