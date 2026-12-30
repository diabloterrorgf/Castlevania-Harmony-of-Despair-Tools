-- Dracula (x1dr00): his own AI, written down (docs/research/ai_copies/x1dr00.md). The placed x1dr00 is an invisible
-- controller (think: a shared stub); its first update builds his three forms, each its own object with its own record
-- (50-52) and HP: the fighter (form 1), x1dr01 (form 2, the demon) and DRA3 (form 3). The controller passes its target
-- to the form now fighting, follows that form's position, passes hits on to its HP and starts the next form when the
-- last one is done. This script is the controller's view: one body that plays the three forms in turn.
-- Form changes: each form's own HP runs out (800 / 1500 / 1200 HP); on one HP bar that is at 77 % and 34 %.
-- `attack own N` here means attack N of the form now fighting (fighter 1-3, x1dr01 1-4, DRA3 1-4; DRA3's other four
-- are written as comments: the language has 4 numbers). Sounds are all asked for by name in his code (one number:
-- the flames' 354, played by their own object), so the script plays none. His death is DRA3's own.
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("x1dr00")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {nxt = 0, last = 0, jx = 0, t1 = 0, t2 = 0, s = 0}

enemy.states.start = function(me)       -- controller: 1 s after it is active (solo: at once) it starts the fighter
  me:gravity(false)
  me:walls(false)
  me:velocity(0, 0)
  return "f1_start"
end

-- ---- Form 1: the fighter (think +0xF3A4, states 0-8) ----
enemy.states.f1_start = {               -- activation: seated pose (animation 12), 60 px above the floor under it
  on_enter = function(me)
    me:velocity(0, 0)
    me:play("sit")
  end,
  each_frame = function(me)             -- intro sub 1: a player in its room (room at its own position) within 192 px across
    me:velocity(0, 0)
    if me:has_player() and me:room("player") == me:room() and math.abs(me:dx("player")) < 192 then
      me:face("player")                 -- (voice VX_DRA_EVENT1, or EVENT2 to the player with character 2; the boss music)
      return "f1_intro"
    end
  end,
}

-- intro subs 2-4: 3.58 s of words, the seated pose again, then it drops its glass
enemy.states.f1_intro = function(me)
  me:velocity(0, 0)
  if me:time_in_state() >= 3.58 then
    me:play("sit")
    return "f1_glass"
  end
end

enemy.states.f1_glass = function(me)    -- (its glass falls and breaks on the floor, SE_BS_DRA_GLASS: its own pictures)
  me:velocity(0, 0)
  if me:time_in_state() >= 3 then
    return "f1_out"
  end
end

-- state 3: warp out: animation 13 (SE_BS_DRA_WARP, laugh VX_DRA_WARAI1), fades over 1 s
enemy.states.f1_out = function(me)
  me:velocity(0, 0)
  if me:hp_percent() <= 77 then
    return "f1_change"
  end
  me:play("warp")
  me:opacity(100 - math.min(me:time_in_state(), 1) * 100)
  if me:time_in_state() >= 1 then
    me:hide()
    me:harmless(true)
    return "f1_gone"
  end
end

enemy.states.f1_gone = function(me)     -- state 1: gone 1 s; rolls its next attack and one of five spots
  me:velocity(0, 0)
  if me:hp_percent() <= 77 then
    return "f1_change"
  end
  if me:time_in_state() >= 1 then
    local roll = me:random_int(0, 9999) % 10  -- 0-2 flames, 3-5 orbs, 6-9 fire pillars
    me.nxt = 3
    if roll < 3 then
      me.nxt = 1
    elseif roll < 6 then
      me.nxt = 2
    end
    local k = me:random_int(0, 4)       -- the five spots: its seat +-0, 108, 216 px, 73 px above the floor
    me:teleport_home()
    me:teleport((k - 2) * 108, -13)
    me:face("player")
    me:play("warp")
    me:show()
    return "f1_in"
  end
end

enemy.states.f1_in = function(me)       -- state 2: warp in (SE_BS_DRA_WARP), fades in over about 1 s, then its attack
  me:velocity(0, 0)
  if me:hp_percent() <= 77 then
    return "f1_change"
  end
  me:opacity(math.min(me:time_in_state(), 1) * 100)
  if me:time_in_state() >= 1 then
    me:harmless(false)                  -- (its attack boxes work only at full opacity)
    if me.nxt == 1 then
      me:own_attack(1)                  -- state 4 flames: animation 0, 3-5 flames, 0.5 s, animation 1
      return "f1_after"
    elseif me.nxt == 2 then
      me:own_attack(2)                  -- state 5 orbs: 4 (6 on Hard) every 0.75 s; at half its HP fire pillars too
      return "f1_after"
    else
      me:own_attack(3)                  -- state 6 fire pillars under the players in its room (voice VX_DRA_ATK4)
      return "f1_after_pose"
    end
  end
end

enemy.states.f1_after = function(me)    -- (its own attack runs; it ends in its warp out)
  me:velocity(0, 0)
  if me:hp_percent() <= 77 then
    return "f1_change"
  end
  if me:time_in_state() >= 2 then
    return "f1_out"
  end
end

-- after the pillars: 3 s, animation 3, then its pose (state 0: animation 13, 1 s)
enemy.states.f1_after_pose = function(me)
  me:velocity(0, 0)
  if me:hp_percent() <= 77 then
    return "f1_change"
  end
  if me:time_in_state() >= 4 then
    me:play("warp")
  end
  if me:time_in_state() >= 5 then
    return "f1_out"
  end
end

-- state 7 (its own code at its 0 HP): animation 4 (VX_DRA_CHANGE1) 3.07 s, it shatters
enemy.states.f1_change = function(me)
  me:velocity(0, 0)                     -- (SE_BS_DRA_HENSIN, VX_DRA_CHANGE5) over 2 s; then the controller starts form 2
  me:harmless(true)
  me:show()
  me:opacity(100)
  if me:time_in_state() >= 5 then
    return "f2_start"
  end
end

-- ---- Form 2: x1dr01, the demon (think +0xF3A4, states 0-7) ----
enemy.states.f2_start = function(me)    -- dropped where form 1 stood (70 px above the floor), facing as it faced
  me:gravity(true)
  me:walls(true)
  me:harmless(false)
  me:stop()
  me.last = 0
  return "f2_idle"
end

enemy.states.f2_idle = function(me)     -- state 0: animation 0; its decision: a check every 1 s, at 2.5 s it acts anyway
  me:stop()                             -- (a fire pillar under every player in its room every 5 s, in any state: its own code)
  if me:hp_percent() <= 34 then
    return "f2_change"
  end
  me:play("stand")
  if me:time_in_state() > 1 and me:has_player() and me:room("player") == me:room() then
    if not me:facing_player() then
      return "f2_turn"
    end
    return "f2_pick"
  end
  if me:time_in_state() > 2.5 then
    return "f2_pick"
  end
end

enemy.states.f2_turn = function(me)     -- state 2: animation 9, turns after 1.25 s
  me:stop()
  if me:hp_percent() <= 34 then
    return "f2_change"
  end
  me:play("turn")
  if me:time_in_state() > 1.25 then
    me:turn()
    return "f2_idle"
  end
end

-- its pick: by where it stands in its arena (its stage x against 320, the room to the
enemy.states.f2_pick = function(me)
  local r = me:random_int(0, 9999) % 10  -- walls), its facing, the player's distance, and its last pick
  local m = math.abs(me:dx("home"))     -- (from its arena's middle: the copy's start point stands for x 320)
  local d = me:distance("player")
  local big = me:dx("home") > 0 == (me:dx("player") > 0)  -- (faces the side with more room)
  local a = 6                           -- facing right: 6 before 3; facing left: 3 before 6
  local b = 3
  if me:dx("player") < 0 then
    a = 3
    b = 6
  end
  local n
  if m < 32 then                        -- the middle: mostly the vacuum
    n = 5
    if r == 7 then
      n = 6
    end
    if r >= 8 then
      n = 3
    end
  elseif m < 125 then
    if not big then                     -- facing the near wall: the leap
      n = 4
    elseif m < 64 then
      n = 1
      if r < 2 then
        n = 5
      elseif r < 5 then
        n = a
      elseif r < 8 then
        n = b
      end
    else
      n = 1
      if r < 3 then
        n = a
      elseif r < 6 then
        n = b
      end
    end
  else                                  -- near a side
    n = 4
    if d > 192 then
      if r < 3 then
        n = 3
      elseif r < 6 then
        n = 6
      end
    elseif d > 128 and r < 5 then
      n = 1
    end
  end
  if n == me.last and (n == 3 or n == 6) then  -- never the orb or the fireballs twice in a row
    r = me:random_int(0, 9999) % 10
    local k = 1
    if r < 5 then
      k = 9 - n
    elseif r < 8 then
      k = 4
    end
    n = k
  end
  me.last = n
  if n == 1 then
    return "f2_hop"
  end
  if n == 3 then
    me:own_attack(1)                    -- state 3 orb: animation 7, a magic orb 30 px ahead, 3 s
  end
  if n == 4 then
    me:own_attack(2)                    -- state 4 leap toward the open side (400 px/s up), three rays every 0.2125 s
  end
  if n == 5 then
    me:own_attack(3)                    -- state 5 vacuum 2.5 s, then its beam for 2 s while it slides back
  end
  if n == 6 then
    me:own_attack(4)                    -- state 6 five fireballs, 0.75 s apart (0.5 s on Hard)
  end
  return "f2_idle"
end

enemy.states.f2_hop = function(me)      -- state 1: animation 1; at 0.5 s it hops (SE_BS_GEGOS_JUMP)
  me:stop()
  me:play("hop")
  if me:time_in_state() >= 0.5 then
    me.jx = me:dx("player")
    if me.jx > 192 then
      me.jx = 192
    end
    if me.jx < -192 then
      me.jx = -192
    end
    me.jx = me.jx * me:random(0.5, 1)   -- px/s sideways: lands 0.5-1 times the gap away
    me:velocity(me.jx, -300)            -- 300 px/s up
    return "f2_air"
  end
end

enemy.states.f2_air = function(me)      -- in the air (the game's gravity): animation 2 when falling near the floor
  me:velocity(me.jx, me:vy())
  if me:wall_ahead() then
    me.jx = 0
  end
  if me:vy() / 60 > 0 then
    me:play("land")
  end
  if me:on_ground() and me:time_in_state() > 0.1 then
    me:stop()                           -- (landing debris of its own and SE_BS_GEGOS_FOOT)
    return "f2_land"
  end
end

enemy.states.f2_land = function(me)
  me:stop()
  if me:animation_done() or me:time_in_state() > 1 then
    return "f2_idle"
  end
end

-- state 7 (its own code at its 0 HP): voices VX_DRA_CHANGE2 4.14 s, CHANGE4 3.37 s, its
enemy.states.f2_change = function(me)
  me:stop()                             -- change (SE_BS_DRA_HENSIN, the second boss track), a fade; then the controller starts DRA3
  me:harmless(true)
  if me:time_in_state() >= 12 then
    return "f3_start"
  end
end

-- ---- Form 3: DRA3 (think +0xF3A4, states 0-12; its three hands are parts of its own) ----
enemy.states.f3_start = function(me)    -- state 0: 0.25 s, then 1 s more
  me:gravity(false)
  me:walls(false)
  me:harmless(false)
  me:velocity(0, 0)
  if me:time_in_state() > 1.25 then
    me.t1 = 0
    me.t2 = 0
    return "f3_wait"
  end
end

-- state 1 and its brain: every 1 s it re-centres or checks the range, every 2 s attacks
enemy.states.f3_wait = function(me)
  me:velocity(0, 0)                     -- (a fire pillar under every player in its room every 5 s, in any state: its own code)
  me.t1 = me.t1 + me:frame_time()
  me.t2 = me.t2 + me:frame_time()
  local near = false
  if me.t1 > 1 then
    me.t1 = 0
    -- more than 64 px off its arena's middle: slides toward the side with more room
    if math.abs(me:dx("home")) > 64 then
      me.t2 = 0
      if me:dx("home") < 0 then
        return "f3_slide_left"
      end
      return "f3_slide_right"
    end
    if me:has_player() and me:distance("player") < 128 then
      near = true
    end
  end
  if me.t2 > 2 or near then
    me.t2 = 0
    return "f3_pick"
  end
end

enemy.states.f3_pick = function(me)     -- its pick: r = RandInt(0, 10000) % 10, f and g in 0.1 steps
  local r = me:random_int(0, 9999) % 10
  local f = me:random_int(0, 10) * 0.1
  local g = me:random_int(0, 10) * 0.1
  local above = false
  if me:has_player() and me:dy("player") < 0 then
    above = true                        -- (the player higher than it)
  end
  if me:hp_percent() < 50 * 1200 / 3500 and r < 3 then
    -- attack own 8 # state 11 buff: 10 s immune to one kind of hit (no number left)
    return "f3_after"
  end
  if r < 2 then
    if above then
      -- attack own 5 # state 2 hand strikes (r' < 5), else state 3 the triangle trap
      if me:random_int(0, 9999) % 10 >= 5 then
        me:own_attack(1)
      end
      return "f3_after"
    end
    if me:dx("home") < 0 then
      return "f3_slide_left"
    end
    return "f3_slide_right"
  end
  if r == 2 then
    -- attack own 7 # state 10 fire pillar
    return "f3_after"
  end
  if r == 3 then
    -- attack own 6 # state 9 hand flames
    return "f3_after"
  end
  if r == 4 then
    -- attack own 8 # (no buff on) state 11 buff
    return "f3_after"
  end
  if r == 5 then
    if f >= 0.5 then
      me:own_attack(4)                  -- state 8 big attack 2
    else
      me:own_attack(3)                  -- state 7 big attack 1
    end
  elseif r == 6 then
    if f < 0.5 then
      me:own_attack(2)                  -- state 6 grab (its own code checks for a player it can grab)
    elseif g < 0.5 then
      me:own_attack(3)
    else
      me:own_attack(4)
    end
  else
    if f < 0.5 then
      me:own_attack(2)
    else
      me:own_attack(1)                  -- state 3 triangle trap
    end
  end
  return "f3_after"
end

enemy.states.f3_after = function(me)    -- its own attacks end in state 1 (its wait)
  me.t1 = 0
  me.t2 = 0
  return "f3_wait"
end

-- state 4: after 1 s a slide at 240 px/s (SE_BS_MENAS_CHOP), slowing 240 px/s a second
enemy.states.f3_slide_right = function(me)
  if me:time_in_state() < 1 then
    me:velocity(0, 0)
    me.s = 240
  elseif me:time_in_state() < 1.8 then
    me.s = math.max(me.s - 240 * me:frame_time(), 0)
    me:velocity(me.s, 0)
  else
    me:velocity(0, 0)
    me.t1 = 0
    me.t2 = 0
    return "f3_wait"
  end
end

enemy.states.f3_slide_left = function(me)  -- state 5: the same to the left
  if me:time_in_state() < 1 then
    me:velocity(0, 0)
    me.s = 240
  elseif me:time_in_state() < 1.8 then
    me.s = math.max(me.s - 240 * me:frame_time(), 0)
    me:velocity(-me.s, 0)
  else
    me:velocity(0, 0)
    me.t1 = 0
    me.t2 = 0
    return "f3_wait"
  end
end
