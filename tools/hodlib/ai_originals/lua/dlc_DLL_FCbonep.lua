-- R. Dragon Cannon / Bone Pillar (DLL_FCbonep): its own AI, written down (docs/research/ai_copies/DLL_FCbonep.md). Think
-- 0x881119C8, state +17600: 0 idle 0x88111A78, 1 wait 0x88111B30, 2 fire 0x88111D28 (shot 0x88111F50), 3 dying (its own).
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("DLL_FCbonep")
enemy.first = "idle"
-- its own values (me.<name>) and what they start as
enemy.values = {every_t = 0, wt = 0, lost = 0, ft = 0, n = 0}

enemy.states.idle = {                   -- state 0
  on_enter = function(me)
    me:velocity(0, me:vy())
    me:play("stand")
  end,
  each_frame = function(me)
    if me:was_hit() or me:has_player() and me:room("player") == me:room() and math.abs(me:dx("player")) < 192
        and math.abs(me:dy("player")) < 80 then
      me.every_t = 3                    -- its spit interval: 3 s, 1.5 on Hard
      if me:hard_mode() then
        me.every_t = 1.5
      end
      me.wt = me:random(0, me.every_t)  -- coming from idle: its timer starts partway (RandFloat(0, interval))
      me.lost = 0
      return "wait"
    end
  end,
}

enemy.states.wait = function(me)        -- state 1
  me:face("player")
  me.wt = me.wt + me:frame_time()
  if me.wt > me.every_t then
    return "fire"
  end
  if me:was_hit() or me:has_player() and me:room("player") == me:room() and math.abs(me:dx("player")) < 192
      and math.abs(me:dy("player")) < 80 then
    me.lost = 0                         -- (a hit, OnDamaged +17623, starts the 5 s over)
  else
    me.lost = me.lost + me:frame_time()
    if me.lost > 5 then
      return "idle"
    end
  end
end

enemy.states.fire = {                   -- state 2: rears up 1 s, then two spits 0.5 s apart
  on_enter = function(me)
    me:play("rear_up")
    me.ft = 0
  end,
  each_frame = function(me)
    me:face("player")
    if me:was_hit() then
      me.lost = 0
    end
    me.ft = me.ft + me:frame_time()
    if me.ft > 1 then
      me:play("stand")
      me.ft = 0.5                       -- (so the first spit comes at once)
      me.n = 0
      return "fire_spit"
    end
  end,
}

enemy.states.fire_spit = function(me)
  me:face("player")
  if me:was_hit() then
    me.lost = 0
  end
  me.ft = me.ft + me:frame_time()
  if me.ft > 0.5 then
    me.ft = me.ft - 0.5
    -- the game's fireball (type 8, id 23), 20 px above its base, no speed of its own
    me:shoot("fireball", {x = 0, y = -20})
    if me:hard_mode() then              -- on Hard: two more, aimed (side, -0.4) and (side, 0.4) at 1 px/s
      me:shoot("fireball", {speed = 1.077, angle = 21.8, x = 0, y = -20})
      me:shoot("fireball", {speed = 1.077, angle = -21.8, x = 0, y = -20})
    end
    me.n = me.n + 1
    if me.n >= 2 then
      me.wt = 0                         -- back from a spit: its timer starts at 0
      return "wait"
    end
  end
end
