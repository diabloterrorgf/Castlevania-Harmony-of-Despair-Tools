-- Skeleton Gunman (fu_sg): its own AI, written down (docs/research/ai_copies/fu_sg.md). Its think 0x822E2840 (state
-- +0xF3A4: 0-2 its three parts, 3-5 the waits before them, 6 dying; sub-state +0xF3A8, timer +0xF3B0). Its gun is its
-- own (attack own 1: its own bullet, fired at once). Its death is always its own (sparks with a sound, fading out).
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("fu_sg")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {sight = 0, side = 0, fr_seen = false}

enemy.states.start = function(me)
  -- its placement picks the first part and its sight (320 / 368 / 344 px for parts 1 / 2 / 3; not a level-editor
  -- setting): the first, as most placements
  me.sight = 320
  -- it backs off against the way it was placed facing (+0x78 x -24 px/s), whatever way it turns later
  me.side = 1
  if me:has_player() and (me:facing_player() and me:dx("player") < 0 or not me:facing_player()
      and me:dx("player") > 0) then
    me.side = -1
  end
  return "wait_1"
end

-- state 3: frozen, until a player is in front within its sight, 48 px above to 24 px
enemy.states.wait_1 = function(me)
  me:velocity(0, 0)                     -- below its feet, in its room (0x822E37B8)
  me:play("shoot")
  while not (me:has_player() and me:facing_player() and math.abs(me:dx("player")) <= me.sight
      and me:dy("player") >= -48 and me:dy("player") <= 24 and me:room("player") == me:room()) do
    me:wait(0.05)
  end
  return "part_1"
end

enemy.states.part_1 = function(me)      -- state 0 (0x822E2C30), started by 0x822E3210: faces the player
  me:face("player")
  me:play("shoot")
  -- its gun (attack own 1: its own bullet at once) fires each loop of animation 0 at frame 6, re-armed at frame 4
  -- (0x822E2D98..0x822E2DD8: frame 4 clears +0xF3BC; frame 6 with it clear asks for the gun, +0xF3BD), for 2.333 s.
  -- An older engine (frame 0 always): one shot, 0.2 s in
  local armed = true
  local fired = false
  while me:time_in_state() < 2.333 do
    if me:animation_frame() > 0 and me:time_in_state() > 0.05 then  -- (an older engine always says 0: fr_seen stays 0)
      me.fr_seen = true
    end
    if me.fr_seen then
      if me:animation_frame() == 4 then
        armed = true
      elseif me:animation_frame() == 6 and armed and me:time_in_state() > 0.05 then
        me:own_attack(1)
        armed = false
        fired = true
      end
    elseif not fired and me:time_in_state() >= 0.2 then
      me:own_attack(1)
      fired = true
    end
    me:wait(0.01)
  end
  me:play("animation_2")
  me:wait(0.5)
  me:play("walk_back")                  -- backs off at 24 px/s against its placed facing
  me:velocity(me.side * -24, me:vy())
  me:wait(2)
  me:velocity(0, 0)
  me:play("stand")
  me:wait(0.5)
  if me:has_player() and me:room("player") == me:room() then  -- the next part needs a player in its room (0x822E3648)
    return "part_2"
  end
  return "wait_2"
end

enemy.states.wait_2 = function(me)      -- state 4
  me:velocity(0, 0)
  me:play("reload")
  while not (me:has_player() and me:facing_player() and math.abs(me:dx("player")) <= me.sight
      and me:dy("player") >= -48 and me:dy("player") <= 24 and me:room("player") == me:room()) do
    me:wait(0.05)
  end
  return "part_2"
end

enemy.states.part_2 = function(me)      -- state 1 (0x822E2E30), started by 0x822E3370
  me:face("player")
  me:play("reload")
  me:wait(0.567)
  me:sound("SE_EN_S_GUNMAN_SHELL")      -- (0x6E)
  me:wait(1.1)
  me:sound("SE_EN_S_GUNMAN_SOUTEN")     -- (0x6F)
  me:wait(2)
  me:play("animation_2")
  me:wait(0.667)
  me:play("walk_back")
  me:velocity(me.side * -24, me:vy())
  me:wait(1)
  me:velocity(0, 0)
  if me:has_player() and me:room("player") == me:room() then
    return "part_3"
  end
  return "wait_3"
end

enemy.states.wait_3 = function(me)      -- state 5
  me:velocity(0, 0)
  me:play("walk_back")
  while not (me:has_player() and me:facing_player() and math.abs(me:dx("player")) <= me.sight
      and me:dy("player") >= -48 and me:dy("player") <= 24 and me:room("player") == me:room()) do
    me:wait(0.05)
  end
  return "part_3"
end

enemy.states.part_3 = function(me)      -- state 2 (0x822E3018), started by 0x822E34F0: stands 3.667 s, then backs off
  me:face("player")
  me:velocity(0, 0)
  me:wait(3.667)
  me:play("walk_back")
  me:velocity(me.side * -24, me:vy())
  me:wait(1)
  me:velocity(0, 0)
  me:play("stand")
  me:wait(0.667)
  if me:has_player() and me:room("player") == me:room() then
    return "part_1"
  end
  return "wait_1"
end
