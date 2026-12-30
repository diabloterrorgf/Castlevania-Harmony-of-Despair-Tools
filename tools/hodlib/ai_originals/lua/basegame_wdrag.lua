-- White Dragon (wdrag): its own AI, written down (docs/research/ai_copies/wdrag.md). Think 0x82368B60, states at
-- +0xF3A4; a fixed head on a neck of joints its own code moves. Its two attacks are its own code: attack own 1 its
-- breath (state 3: the head aims, its breath object on for 1.5 s), attack own 2 its neck swing (state 4).
-- Its death is always its own (explosions and sounds).
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("wdrag")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {acc = 0, last = 0, count = 0, t = 0}

enemy.states.start = function(me)       -- its states 0-1: sets random sway targets for its neck
  me.acc = 0
  me.last = -1
  me.count = 0
  me.t = 0
  me:stop()
  return "watch"
end

-- its state 2: sways its neck; while a player stands in its room, every 2 s it rolls
enemy.states.watch = function(me)
  if me:has_player() and me:room("player") == me:room("home") then
    me.t = me.t + me:frame_time()
    if me.t >= 2 then
      me.t = 0
      me.acc = math.min(100, me.acc + 30)  -- the chance grows 30 points a try (30, 60, 90, 100)
      if me:random(0, 100) <= me.acc then
        me.acc = 0
        local p = 50                    -- two attacks, 50/50; the one used last is less likely to repeat
        if me.last == 0 then
          p = 50 / (me.count + 1)
        end
        if me.last == 1 then
          p = 100 - 50 / (me.count + 1)
        end
        local pick = 1
        if me:random(0, 100) < p then
          pick = 0
        end
        if pick == me.last then
          me.count = me.count + 1
        else
          me.count = 1
        end
        me.last = pick
        if pick == 0 then
          return "breath"
        end
        return "swing"
      end
    end
  else                                  -- out of its room: the roll's timer and its last attack are forgotten
    me.t = 0
    me.last = -1
  end
end

-- its state 3: head swings to an aim point near its target over 1 s, breathes 1.5 s
enemy.states.breath = function(me)
  me:own_attack(1)                      -- state 3: its own breath
  me:wait(2.6)
  return "cool"
end

enemy.states.swing = function(me)       -- its state 4: its neck swung at the player in several quick phases
  me:own_attack(2)                      -- state 4: its own neck swing
  me:wait(3)
  return "cool"
end

enemy.states.cool = function(me)        -- after an attack its roll timer starts at -1 s: 3 s to the next roll
  me.t = -1
  return "watch"
end
