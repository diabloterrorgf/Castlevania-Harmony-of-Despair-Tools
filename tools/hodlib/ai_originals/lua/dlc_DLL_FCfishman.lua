-- R. Fish Man (DLL_FCfishman): its own AI, written down (docs/research/ai_copies/DLL_FCfishman.md). Think 0x88911828,
-- state +17600: 0 hidden 0x889119B0, 1 leap 0x88911B58, 2 wander 0x88911FE8, 3 approach 0x88912200, 4 spit 0x88912450,
-- 5 fall 0x88912548, 6 dive 0x88912630, 7 dying (its own).
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("DLL_FCfishman")
enemy.first = "hidden"
-- its own values (me.<name>) and what they start as
enemy.values = {lost = 0, wy = 0, t = 0}

enemy.states.hidden = function(me)      -- state 0: invisible, harmless, no collision
  me:walls(false)
  me:gravity(false)
  me:velocity(0, 0)
  me:hide()
  me:harmless(true)
  me.lost = 0
  if me:has_player() and me:room("player") == me:room() and math.abs(me:dx("player")) > 128
      and math.abs(me:dx("player")) < 144 and math.abs(me:dy("player")) < 160 then
    return "leap"
  end
end

enemy.states.leap = {                   -- state 1: 350 px/s up, its own gravity 500 px/s^2
  on_enter = function(me)
    me:face("player")
    me:walls(true)
    me.wy = -350
  end,
  each_frame = function(me)
    me.wy = me.wy + 500 * me:frame_time()
    me:velocity(0, me.wy)
    if me.wy < 0 and not me:in_water() then  -- rising out of the water it shows (its splash is its own effect)
      me:show()
      me:harmless(false)
    end
    if me.wy >= 0 and me:in_water() then  -- falling back into water: it dives
      return "dive"
    end
    if me.wy >= 0 and me:on_ground() then  -- landed: turned to the player, 50/50 approach or spit
      me:velocity(0, 0)
      me:gravity(true)
      me:face("player")
      if me:random_int(0, 9999) < 5000 then
        return "approach"
      end
      return "spit"
    end
  end,
}

enemy.states.approach = {               -- state 3: faces the player once, then walks the way it faces
  on_enter = function(me)
    me:face("player")
    me.t = 0
  end,
  each_frame = function(me)
    local sp = 1                        -- 60 px/s, 120 on Hard
    local st = 1                        -- it spits after 1 s, 0.5 on Hard
    if me:hard_mode() then
      sp = 2
      st = 0.5
    end
    if me:wall_ahead() then
      me:turn()
    end
    me:walk_forward(sp * 60)
    if me:was_hit() then
      me.lost = 0
    end
    if me:in_water() then
      return "dive"
    end
    if not me:on_ground() then
      return "fall"
    end
    if me:has_player() and me:room("player") == me:room() then
      me.lost = 0
    else
      me.lost = me.lost + me:frame_time()
      if me.lost > 5 then               -- no player in its room for 5 s: wanders
        return "wander"
      end
    end
    me.t = me.t + me:frame_time()
    if me.t > st then
      return "spit"
    end
  end,
}

enemy.states.spit = function(me)        -- state 4
  me:stop()
  me:wait(0.3)
  -- the game's fireball (type 8, id 23), from 6 px ahead and 24 px up (its mouth)
  me:shoot("fireball", {x = 6, y = -24})
  if me:hard_mode() then                -- on Hard a second one, (side, -0.5) at 1 px/s
    me:shoot("fireball", {speed = 1.118, angle = 26.6, x = 6, y = -24})
  end
  me:wait(0.3)
  return "approach"
end

enemy.states.wander = {                 -- state 2: turns around, walks on
  on_enter = function(me)
    me:turn()
  end,
  each_frame = function(me)
    local sp = 1
    if me:hard_mode() then
      sp = 2
    end
    if me:wall_ahead() then
      me:turn()
    end
    me:walk_forward(sp * 60)
    if me:in_water() then
      return "dive"
    end
    if not me:on_ground() then
      return "fall"
    end
    if me:was_hit() or me:has_player() and me:room("player") == me:room() and math.abs(me:dx("player")) < 128
        and math.abs(me:dy("player")) < 128 then
      me.lost = 0
      return "approach"
    end
  end,
}

enemy.states.fall = function(me)        -- state 5
  me:stop()
  if me:in_water() then
    return "dive"
  end
  if me:on_ground() then
    return "approach"
  end
end

enemy.states.dive = function(me)        -- state 6: heals, hidden 3 s, back to its start, waiting again
  me:velocity(0, 0)
  me:heal()
  me:hide()
  me:harmless(true)
  me:walls(false)
  me:gravity(false)
  me:wait(3)
  me:teleport_home()
  return "hidden"
end
