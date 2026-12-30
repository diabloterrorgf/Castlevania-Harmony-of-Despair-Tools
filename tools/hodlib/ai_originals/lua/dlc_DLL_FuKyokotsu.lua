-- Oxocutioner (DLL_FuKyokotsu): its own AI, written down as far as the language goes
-- (docs/research/ai_copies/DLL_FuKyokotsu.md). Think 0x89211E18, state +17600: 0 setup 0x89211F78, 1 wait / 2 walk
-- 0x89212C68 + 0x89212408, 3 death (its own), 4 timed pause; heads and absorb 0x892136C0, souls 0x89213D48 every frame.
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("DLL_FuKyokotsu")
enemy.first = "setup"
-- its own values (me.<name>) and what they start as
enemy.values = {heads = 0, souls_ready = false, spd = 0, pause = 0, grow = 0, time_since_throw = 0, beats = 0}

enemy.states.setup = {                  -- state 0: (measures its room, finds its two partner bosses)
  on_enter = function(me)
    me.heads = 0                        -- partner heads absorbed: no sensor for its partners (set by hand)
    me.souls_ready = true
    me.spd = 0.33                       -- 20 px/s, 40 on Hard
    me.pause = 1.5
    me.grow = 3.8                       -- a thrown soul grows back after 3.8 s, 2.8 on Hard
    if me:hard_mode() then
      me.spd = 0.67
      me.pause = 1
      me.grow = 2.8
    end
    me:stop()
  end,
  each_frame = function(me)             -- state 1: until a player is in its room, then its start pause
    me:stop()
    if me:has_player() and me:room("player") == me:room() then
      me:wait(me.pause)
      return "walk"
    end
  end,
}

enemy.states.walk = function(me)        -- state 2: walks; picks an attack every 1.5 s
  me:walk_forward(me.spd * 60)
  if me:wall_ahead() then               -- (its turn points: about 190 px inside its room's walls)
    me:turn()
  end
  if me.heads >= 2 then
    if me:every(3) then
      -- pillar attack 0x892129F0: 1.5 s wind-up, then pillars over 5 s (its own shot, type 0 id 88, which
      -- 0x89212B88 sends with argument 2, as Ryukotsuki drops his blades) at 16 spots of its room 32 px
      -- apart; the copy drops one over itself, 160 px up as Ryukotsuki does (its spots' height [inferred])
      me:shoot("oxocutioner pillar", {x = 0, y = -160})
      me:say("pillars")
    end
  end
  if not me.souls_ready and me.time_since_throw >= me.grow then
    me.souls_ready = true
  end
  me.time_since_throw = me.time_since_throw + me:frame_time()
  if me:time_in_state() >= 1.5 then
    if me.souls_ready then
      return "souls"
    else
      return "hop"
    end
  end
end

enemy.states.souls = function(me)       -- 0x89213140: targets picked, 1.5 s wind-up while walking
  me:walk_forward(me.spd * 60)
  if me:wall_ahead() then
    me:turn()
  end
  me.time_since_throw = me.time_since_throw + me:frame_time()
  if me:time_in_state() >= 1.5 then
    return "throw"
  end
end

enemy.states.throw = function(me)       -- 0x892128C8: stands; one soul every 0.5 s, 6 beats, then 1 s
  me:stop()
  if me:every(0.5) then
    -- its own soul (type 0 id 88): six hover around it (spots 0x89201D20, not mirrored) and the throw takes them
    -- in one of four orders (0x892128C8, table 0x89201FB4); here the first order, as when it faces right.
    -- Switched off (2026-12-09): its regrowth 0x89213D48 sends each with argument 1 and its slot in +28, and
    -- the soul then follows its own slot table, which only its own code moves and throws; with the copy's 0
    -- (a player's soul) it sat at the map's corner
    -- if beats == 0:
    -- shoot "oxocutioner soul" from 36, -16
    -- if beats == 1:
    -- shoot "oxocutioner soul" from -36, -16
    -- if beats == 2:
    -- shoot "oxocutioner soul" from 36, -48
    -- if beats == 3:
    -- shoot "oxocutioner soul" from -36, -48
    -- if beats == 4:
    -- shoot "oxocutioner soul" from 22, -80
    -- if beats == 5:
    -- shoot "oxocutioner soul" from -22, -80
    me.beats = me.beats + 1
  end
  if me.beats >= 6 then
    me:wait(1)
    me.beats = 0
    me.souls_ready = false
    me.time_since_throw = 0
    return "walk"
  end
end

enemy.states.hop = function(me)         -- 0x89212408: 1.5 s, then two hops (vy -250 px/s), the second 0.2 s after landing
  me:walk_forward(me.spd * 60)
  if me:wall_ahead() then
    me:turn()
  end
  me.time_since_throw = me.time_since_throw + me:frame_time()
  if me:time_in_state() >= 1.5 then
    me:jump(54)
    me:wait(0.2)
    return "hop_air"
  end
end

enemy.states.hop_air = function(me)
  me:walk_forward(me.spd * 60)
  if me:on_ground() then
    me:wait(0.2)
    me:jump(54)
    me:wait(0.2)
    return "hop_air2"
  end
end

enemy.states.hop_air2 = function(me)
  me:walk_forward(me.spd * 60)
  if me:on_ground() then
    return "walk"
  end
end
