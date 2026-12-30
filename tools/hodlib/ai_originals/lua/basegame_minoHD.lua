-- Minotaur (minoHD): its own think 0x82337A00, states at obj+0xF3A4 (jump table 0x821DF1D0)
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("minoHD")
enemy.first = "wait"
-- its own values (me.<name>) and what they start as
enemy.values = {tw = 0, ct = 0, su = 0}

enemy.states.wait = function(me)        -- its state 1: waits for a player within 200 px (across and up/down)
  me:stop()
  -- (its hurt call wakes it too)
  if me:was_hit() or me:has_player() and math.abs(me:dx("player")) <= 200 and math.abs(me:dy("player")) <= 200 then
    me:play("walk")
    return "walk"
  end
  me:wait(0.1)
end

enemy.states.walk = function(me)        -- its state 2: walk animation 0 toward its target
  me:face("player")
  -- its speed: 10 px/s plus a surge (+0xF3F0) that grows 120 px/s each second and goes back to 0 on ticks 5-20 and
  -- 44-60 of walk animation 0's clock (inner +0x14 in 1/60 s ticks, 0x82338024..0x82338068; not its key frame number:
  -- anim 0 shows frames 0-3, 72 and 75). It moves at the speed it had before this frame's change
  local dtw = me:time_in_state() - me.tw  -- (the time since this body last ran: its `wait` makes that a few frames)
  if dtw <= 0 then                      -- (just came into the walk: its walk animation starts again)
    dtw = 0
    me.ct = 0
    me.su = 0
  elseif dtw > 0.25 then
    dtw = 0.05
  end
  me.tw = me:time_in_state()
  me.ct = me.ct + dtw
  if me.ct * 60 >= 75 then              -- (the clock goes round once a cycle, 75 ticks)
    me.ct = me.ct - 75 / 60
  end
  me:walk_toward("player", math.abs(10 + me.su))
  local f = math.floor(me.ct * 60)
  if f >= 5 and f <= 20 or f >= 44 and f <= 60 then
    me.su = 0
  else
    me.su = me.su + 120 * dtw
  end
  if me:wall_ahead() or me:ledge_ahead() then  -- its own check stops it
    me:stop()
  end
  if me:animation_done() then           -- each walk cycle, with the player within 200 px: 1 in 3 to try an attack,
    if math.abs(me:dx("player")) <= 200 and math.abs(me:dy("player")) <= 200 and me:chance(33) then
      local pick = me:random(0, 5)      -- one of five, each needing the player inside its box in front of it
      if pick < 1 then
        if me:facing_player() and math.abs(me:dx("player")) <= 100 and math.abs(me:dy("player")) <= 50 then
          return "attack_a"
        end
      elseif pick < 2 then
        if me:on_ground() and me:facing_player() and math.abs(me:dx("player")) <= 100 and me:dy("player") >= -200
            and me:dy("player") <= 100 then
          return "attack_b"
        end
      elseif pick < 3 then
        if me:facing_player() and math.abs(me:dx("player")) <= 130 and math.abs(me:dy("player")) <= 100 then
          return "attack_c"
        end
      elseif pick < 4 then
        if me:facing_player() and math.abs(me:dx("player")) <= 70 and math.abs(me:dy("player")) <= 100 then
          return "attack_d"
        end
      else
        if me:facing_player() and math.abs(me:dx("player")) <= 170 and math.abs(me:dy("player")) <= 100 then
          return "attack_e"
        end
      end
    end
    me:play("walk")
    me.ct = 0
  end
  me:wait(0.05)
end

enemy.states.attack_a = function(me)    -- its state 4: animation 10 (box 100 px ahead, 50 px up/down)
  me:stop()
  me:own_attack(2)
  me:wait(2.6)
  me:play("walk")
  return "walk"
end

enemy.states.attack_b = function(me)    -- its state 5: animation 8 (box 100 px ahead, up to 200 px above)
  me:stop()
  me:own_attack(3)
  me:wait(2.5)
  me:play("walk")
  return "walk"
end

enemy.states.attack_c = function(me)    -- its state 6: animation 4 (box 130 px ahead)
  me:stop()
  me:own_attack(4)
  me:wait(2.2)
  me:play("walk")
  return "walk"
end

enemy.states.attack_d = {               -- its state 7: animation 9 (box 70 px ahead)
  on_enter = function(me)
    me:stop()
    me:attack("melee")
  end,
  each_frame = function(me)             -- back to walking (animation 0) when the attack animation ends
    if me:animation_done() then
      me:play("walk")
      return "walk"
    end
    return
  end,
}

enemy.states.attack_e = function(me)    -- its state 3: animation 2, then 3 (box 170 px ahead)
  me:stop()
  me:own_attack(1)
  me:wait(3.5)
  me:play("walk")
  return "walk"
end
