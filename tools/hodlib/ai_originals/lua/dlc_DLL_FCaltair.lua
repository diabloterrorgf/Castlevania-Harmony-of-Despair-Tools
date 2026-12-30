-- R. Eagle (DLL_FCaltair): its own AI, written down (docs/research/ai_copies/DLL_FCaltair.md). Think 0x889917A8,
-- state +17600: 0 start (inline), 1 fly 0x889918C0 (sub-state +17608: 0 fly, 1 pause), 3 dying 0x88991B80 (its own).
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("DLL_FCaltair")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {tt = 0, t = 0}

enemy.states.start = function(me)       -- state 0 / state 1's entry
  me:gravity(false)
  me:walls(false)
  me:velocity(0, 0)
  me.tt = 0                             -- +17628: the turn's 1 s lock
  if me:hard_mode() then                -- Hard: flies for good, no pauses
    me.t = 0
    return "fly"
  end
  if me:random_int(0, 9999) < 5000 then
    me.t = me:random(0, 1)              -- its fly timer starts partway (RandFloat(0, 1)); it flies until it passes 1 s
    return "fly"
  end
  me.t = me:random(0, 0.5)              -- its pause timer starts partway (RandFloat(0, 0.5)); it pauses until it passes 0.5 s
  return "pause"
end

enemy.states.fly = function(me)         -- sub-state 0
  if me.tt > 0 then
    me.tt = me.tt - me:frame_time()
  -- outside its start room: turns (130 px/s the other way), then 1 s before the next turn
  elseif me:room() ~= me:room("home") then
    me.tt = 1
    me:turn()
  end
  me:walk_forward(130)                  -- 130 px/s the way it faces
  if not me:hard_mode() then
    me.t = me.t + me:frame_time()
    if me.t > 1 then
      me.t = 0
      return "pause"
    end
  end
end

enemy.states.pause = function(me)       -- sub-state 1
  me:velocity(0, 0)
  me.t = me.t + me:frame_time()
  if me.t > 0.5 then
    me.t = 0
    return "fly"
  end
end
