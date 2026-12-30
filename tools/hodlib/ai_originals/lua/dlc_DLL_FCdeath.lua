-- R. Grim Reaper (DLL_FCdeath): its own AI, written down (docs/research/ai_copies/DLL_FCdeath.md). Think 0x88391A30,
-- state +17600: 0 measure 0x88391BE0, 1 hidden + 3 decide 0x883923E8, 2 appear 0x88391D90, 4 hop 0x88391EF8,
-- 5 dying (its own), 6 pause 0x88392118; sickles 0x88392C98 (shot type 0, id 78: not one of our shots yet).
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("DLL_FCdeath")
enemy.first = "measure"
-- its own values (me.<name>) and what they start as
enemy.values = {
  bot = 0, top = 0, right = 0, left = 0, midx = 0, pw = 0, hdir = 0, sickles = false, st = 0, t = 0, vis = false,
  aimed = false, prevaimed = false, hx = 0, hy = 0, g = 0, wx = 0, wy = 0, air = 0,
}

local function div(a, b) return b ~= 0 and a / b or 0 end          -- (by 0: 0)
local function angle(y, x) return (x ~= 0 or y ~= 0) and math.deg(math.atan(y, x)) or 0 end

enemy.states.measure = {                -- state 0: its room's edges, in 16 px steps from its start (relative to its start)
  on_enter = function(me)
    me:gravity(false)
    me:walls(false)
    me:velocity(0, 0)
    me:hide()
    me:harmless(true)
  end,
  each_frame = function(me)
    if me:room() ~= me:room("home") then
      me.bot = 0 - me:dy("home") - 16
      me:teleport_home()
      return "m_up"
    end
    me:teleport(0, 16)
  end,
}

enemy.states.m_up = function(me)
  if me:room() ~= me:room("home") then
    me.top = 0 - me:dy("home") + 16
    me:teleport_home()
    return "m_right"
  end
  me:teleport(0, -16)
end

enemy.states.m_right = function(me)
  if me:room() ~= me:room("home") then
    me.right = 0 - me:dx("home") - 16
    me:teleport_home()
    return "m_left"
  end
  me:teleport(16, 0)
end

enemy.states.m_left = function(me)
  if me:room() ~= me:room("home") then
    me.left = 0 - me:dx("home") + 16
    me:teleport_home()
    me.midx = (me.left + me.right) / 2  -- the room's middle (+17660 / +17664)
    local midy = (me.top + me.bot) / 2
    return "hidden"
  end
  me:teleport(-16, 0)
end

enemy.states.hidden = function(me)      -- state 1: hidden until a player in its room is left of the middle + 64 px
  me:velocity(0, 0)
  me.pw = 1.5                           -- its pause: 1.5 s, 1 s on Hard
  if me:hard_mode() then
    me.pw = 1
  end
  if me:has_player() and me:room("player") == me:room() and me:dx("player") - me:dx("home") < me.midx + 64 then
    me.hdir = 1                         -- its first hop: the way it faces (its placed side)
    if not me:facing_player() then
      if me:dx("player") >= 0 then
        me.hdir = -1
      end
    elseif me:dx("player") < 0 then
      me.hdir = -1
    end
    me.sickles = false
    me.st = 0
    return "hidden_wait"
  end
end

enemy.states.hidden_wait = function(me)  -- state 6 with command 2: still hidden for the pause
  me:velocity(0, 0)
  if me:time_in_state() >= me.pw then
    return "appear"
  end
end

enemy.states.appear = {                 -- state 2: slides down 80 px in 0.5 s flickering, flickers to 1.5 s, then solid
  on_enter = function(me)
    me:velocity(0, 0)
    me.t = 0
    me.vis = false
  end,
  each_frame = function(me)
    me.t = me.t + me:frame_time()
    if me.t < 1.5 then
      me.vis = not me.vis
      if me.vis then
        me:show()
      else
        me:hide()
      end
      me:offset(0, -80 * (1 - math.min(math.max(2 * me.t, 0), 1)))
    else
      me:offset(0, 0)
      me:show()
      me:harmless(false)
      me.sickles = true                 -- (its sickles start with its first decision)
      me.aimed = false
      return "decide"
    end
  end,
}

enemy.states.decide = {                 -- state 3
  on_enter = function(me)
    me:velocity(0, 0)
    me.prevaimed = me.aimed             -- (its sickles go by the hop it last made until the next one starts)
    local fdir
    if me:has_player() and me:room("player") == me:room("home") and me:room() == me:room("home") then
      me.aimed = false                  -- a sideways hop in its kept direction, facing the player while it waits
      me.hx = me.hdir
      me.hy = 0
      fdir = 1
      if me:dx("player") < 0 then
        fdir = -1
      end
    else
      me.aimed = true                   -- a hop aimed at the player (whole degrees, as its own)
      local a = math.floor(angle(me:dy("player"), me:dx("player")))
      if a < 0 then
        a = a + 360
      end
      me.hx = math.cos(math.rad(a))
      me.hy = math.sin(math.rad(a))
      fdir = 1
      if me.hx < 0 then
        fdir = -1
      end
    end
    if fdir > 0 then
      me:face("right")
    else
      me:face("left")
    end
  end,
  each_frame = function(me)             -- state 6 with command 4: still for the pause, then the hop
    me:velocity(0, 0)
    me.st = me.st + me:frame_time()
    if me.sickles then                  -- its sickles: every 2.5 s (1 s on Hard), half that during an aimed hop
      local sk = 2.5
      if me:hard_mode() then
        sk = 1
      end
      if me.prevaimed then
        sk = sk / 2
      end
      if me.st > sk then
        me.st = me.st - sk
        -- (type 0, id 78): 1 s later, at a random spot in its room (aimed: within 128 px of it; no fixed point for `from`)
        me:shoot("sickle")
      end
    end
    if me:time_in_state() >= me.pw then
      return "hop"
    end
  end,
}

enemy.states.hop = {                    -- state 4: its own arc
  on_enter = function(me)
    me.g = 156.8
    local up = 140
    local sx = 70
    local ax_s = 105
    if me:hard_mode() then
      me.g = 320
      up = 200
      sx = 100
      ax_s = 150
    end
    if not me.aimed then
      me.wx = me.hx * sx
      me.wy = 0 - up
    else
      me.wx = me.hx * ax_s
      me.wy = me.hy * ax_s - up
    end
    me.air = div(2 * up, me.g)          -- an aimed hop lands after its arc's time
  end,
  each_frame = function(me)
    me.wy = me.wy + me.g * me:frame_time()
    me:velocity(me.wx, me.wy)
    me.st = me.st + me:frame_time()
    local sk = 2.5
    if me:hard_mode() then
      sk = 1
    end
    if me.aimed then
      sk = sk / 2
    end
    if me.st > sk then
      me.st = me.st - sk
      -- (type 0, id 78): 1 s later, at a random spot in its room (aimed: within 128 px of it; no fixed point for `from`)
      me:shoot("sickle")
    end
    local ox = 0 - me:dx("home")
    if not me.aimed then
      if me.wx > 0 and ox > me.right or me.wx < 0 and ox < me.left then
        me.wx = 0 - me.wx               -- it turns at its room's side edges
      end
      if me.wy > 0 and me:dy("home") < 0 and ox < me.right and ox > me.left then
        me.hdir = 1                     -- landed at its start height: it keeps the direction it was going
        if me.wx <= 0 then
          me.hdir = -1
        end
        me:velocity(0, 0)
        return "decide"
      end
    elseif me:time_in_state() >= me.air then
      me.hdir = 1
      if me.wx <= 0 then
        me.hdir = -1
      end
      me:velocity(0, 0)
      return "decide"
    end
  end,
}
