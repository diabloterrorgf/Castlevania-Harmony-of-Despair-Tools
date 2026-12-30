-- Hops along on its one stake and never stops; only a wall turns it round
-- It doesn't aim at you: duck under the top of a hop, or hit it as it comes down. At each landing it tips forward, a bit farther than you expect.
local enemy = hod.enemy("enemy")

enemy.values = {side = -1, rise = 0, lean = 0, up = 0, turned = false}
enemy.first = "start"

local function lean(me, degrees)                     -- forwards, the way it hops
  me.lean = degrees
  turned(me, me.side * degrees)
end

local function swing(me)                              -- its arms: up both, or one up and one down; mostly the other way each time
  if me:chance(75) then me.up = 1 - me.up end
  show(me, me.up == 1 and "hop" or "swing")
end

local function turn(me)
  me:turn()
  me.side = -me.side
end

enemy.states.start = {
  on_enter = function(me)
    local x = me:dx("player")
    me.side = me:has_player() and x > 0 and 1 or -1  -- the way it looks: 1 right, -1 left
    me:face(me.side > 0 and "right" or "left")
    me:gravity(false)                                -- it falls as in its own game
    swing(me)
  end,
  each_frame = function(me) return "hop" end,
}

enemy.states.hop = {
  on_enter = function(me) me.rise, me.turned = HOP_SPEED, false end,
  each_frame = function(me)
    local dt = me:frame_time()
    if me.rise < 0 and me:on_ground() then
      me:velocity(0, 0)
      return "tip"
    end
    if me:wall_ahead() and not me.turned then        -- (once in a hop: between two walls it would climb up for ever)
      turn(me)
      me.rise, me.turned = HOP_SPEED, true
    end
    lean(me, me.lean * STRAIGHTENS ^ (dt * 60))      -- it swings upright again in the air
    me:velocity(me:wall_ahead() and 0 or me.side * AHEAD_SPEED, -me.rise)
    me.rise = me.rise - FALL * dt
  end,
}

enemy.states.tip = {                                 -- it stands on its stake and falls forward over it
  on_enter = function(me)
    me:velocity(0, 0)
    lean(me, 0)
    swing(me)
    me:sound("SAR_EN_SCROW_JUMP")
  end,
  each_frame = function(me)
    if me:time_in_state() >= TIPS_FOR - 0.001 then return "hop" end
    local before, dt = me.lean, me:frame_time()
    lean(me, before + TIPS * dt)
    local way = STAKE * (math.sin(math.rad(me.lean)) - math.sin(math.rad(before)))
    me:velocity(me:wall_ahead() and 0 or me.side * way / dt, 0)
  end,
}
