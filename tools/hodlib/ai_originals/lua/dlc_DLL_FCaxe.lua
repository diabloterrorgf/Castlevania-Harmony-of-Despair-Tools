-- R. Axe-Man (DLL_FCaxe): its own AI, written down (docs/research/ai_copies/DLL_FCaxe.md). Think 0x88091A10, state
-- +17600: 0 idle (inline), 1 active 0x88091B80 (sub-state +17604: 0 stand, 1 step right, 2 step left), 2 dying (its own).
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("DLL_FCaxe")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {every_t = 0, st = 0, throwt = 0, lost = 0, nextd = 0, sub = 0, stuck = false, lastx = 0}

enemy.states.start = function(me)
  me:velocity(0, me:vy())
  return "idle"
end

-- state 0: still until a player in its room is within 256 px, or a hit (OnDamaged +17623)
enemy.states.idle = function(me)
  me:velocity(0, me:vy())
  if me:was_hit() or me:has_player() and me:room("player") == me:room() and math.abs(me:dx("player")) < 256
      and math.abs(me:dy("player")) < 256 then
    return "active"
  end
end

enemy.states.active = {                 -- state 1's entry
  on_enter = function(me)
    me.every_t = 5                      -- its throw interval: 5 s, 2.5 on Hard
    if me:hard_mode() then
      me.every_t = 2.5
    end
    me.st = me:random(0, 0.2)           -- +17608: the step timer starts partway
    me.throwt = me:random(0, me.every_t)  -- +17632: the throw timer starts partway
    me.lost = 0                         -- +17636
    me.nextd = 0                        -- +17628: the next step's side (1 right, 2 left), forced after a blocked step
    me.sub = 0
  end,
  each_frame = function(me)
    me:face("player")                   -- +17612: it always faces the player (also while it backs away)
    me.st = me.st + me:frame_time()
    local wx
    if me.sub == 0 then                 -- stand 0.2 s, then the step's side
      wx = 0
      if me.st > 0.2 then
        if me.nextd == 0 then
          if me:dx("player") > 96 then
            me.nextd = 1                -- far: toward the player
          elseif me:dx("player") <= -96 then
            me.nextd = 2
          elseif me:dx("player") < 0 then
            me.nextd = 1                -- close: away from the player
          else
            me.nextd = 2
          end
        end
        me.sub = me.nextd
        me.nextd = 0
        me.st = 0
        me.stuck = false
        me.lastx = 0 - me:dx("home")
      end
    else                                -- step 0.2 s at 40 px/s; a wall or a ledge on its way stops it and turns the next step
      local sd = 1
      if me.sub == 2 then
        sd = -1
      end
      local fd = 1
      if me:dx("player") < 0 then
        fd = -1
      end
      if not me.stuck then
        if sd == fd and (me:wall_ahead() or me:ledge_ahead()) then
          me.stuck = true               -- (stepping toward the player: its own probes)
        end
        if sd ~= fd and me.st > 0.05 and math.abs(0 - me:dx("home") - me.lastx) < 0.2 then
          me.stuck = true               -- (backing away: it faces the other way, so a step that does not move is a wall)
        end
        if me.stuck then
          me.nextd = 1
          if sd > 0 then
            me.nextd = 2
          end
        end
      end
      me.lastx = 0 - me:dx("home")
      wx = sd * 40
      if me.stuck then
        wx = 0
      end
      if me.st > 0.2 then
        me.sub = 0
        me.st = 0
      end
    end
    me:velocity(wx, me:vy())
    -- its 5 s with no player in range (its room, 256 px) sends it back to idle; a hit starts them over
    if me:was_hit() or me:has_player() and me:room("player") == me:room() and math.abs(me:dx("player")) < 256
        and math.abs(me:dy("player")) < 256 then
      me.lost = 0
    else
      me.lost = me.lost + me:frame_time()
      if me.lost > 5 then
        return "idle"
      end
    end
    me.throwt = me.throwt + me:frame_time()
    if me.throwt > me.every_t then      -- an axe: the game's axe shot (type 0, id 61), thrown the way it faces
      me.throwt = 0
      if me:chance(50) then             -- at its own x, 23 or 5 px up (RandInt(0, 100) < 50)
        me:shoot("axe", {x = 0, y = -23})
      else
        me:shoot("axe", {x = 0, y = -5})
      end
    end
  end,
}
