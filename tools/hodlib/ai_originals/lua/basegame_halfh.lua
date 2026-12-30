-- Dead Warrior (halfh): its own AI, written down (docs/research/ai_copies/halfh.md). Its think sub_82323778, state =
-- +0xF3A4. Its death is always its own (it breaks into 13 pieces over 2 s).
-- Walks 240 px/s along its side, at most 70 px either way from where it started; at a wall 50 px ahead or the end of
-- that range it skids to a stop and turns round. Right after a turn it may dash and leap at a player ahead.
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("halfh")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {dir = 0, can_leap = false, step_f = 0, step_t = 0, stepped = false, spd = 0}

enemy.states.start = function(me)
  me:gravity(true)
  me:walls(true)
  me:play("walk")                       -- its walk (looped), as its state 0 plays it (0x82324480)
  -- its walking side (+0xF58C): read here from which way it faces
  me.dir = -1
  if me:facing_player() and me:dx("player") > 0 or not me:facing_player() and me:dx("player") < 0 then
    me.dir = 1
  end
  me.can_leap = false
  return "walk"
end

enemy.states.walk = function(me)        -- state 1
  -- its foot steps: sound 98 at ticks 10 and 20 of each 30-tick cycle of its walk (animation 1: frames 5-9, 6
  -- ticks each), 4 ticks into frame 6 and 2 into frame 8 (0x82323FF4..0x823240E4: its sprite's tick counter,
  -- latches +0xF5B9 / +0xF5BA); only in its walk (state 1), not while it speeds up after a turn. After a leap it
  -- walks on with its leap animation 0 still looping (its landing plays none, 0x82323AA4..0x82323B18) and steps by
  -- the same ticks: frames 0-4, 6 ticks each, so 4 ticks into frame 1 and 2 into frame 3
  if me:animation_frame() ~= me.step_f then
    me.step_f = me:animation_frame()
    me.step_t = 0
    me.stepped = false
  else
    me.step_t = me.step_t + me:frame_time()
  end
  if not me.stepped and (me:animation_frame() == 6 or me:animation_frame() == 1) and me.step_t >= 3.5 / 60 then
    me:sound("SE_EN_D_TROOPER_UMAASHI")
    me.stepped = true
  end
  if not me.stepped and (me:animation_frame() == 8 or me:animation_frame() == 3) and me.step_t >= 1.5 / 60 then
    me:sound("SE_EN_D_TROOPER_UMAASHI")
    me.stepped = true
  end
  me:walk_forward(240)                  -- vx = side x 240 px/s (0x82324104..0x82324134)
  -- the end of its range: 70 px past its start on the side it walks (0x82324170..0x82324254, +0xF584 = its start)
  if me:dx("home") * me.dir < -70 then
    return "skid"
  end
  -- a wall 50 px ahead at its body's height (sub_823C2720 at 0x82324308): our probe looks only 2 px ahead
  if me:wall_ahead() then
    return "skid"
  end
  -- the leap: only in the first 0.05 s after a turn (+0xF5A0 < 0.05 and +0xF5BB), 1 in 20 a frame
  -- (sub_825C08C8(0, 20) == 0), with a player within 200 px ahead and 100 px up or down (sub_8224F0F8)
  if me.can_leap and me:time_in_state() < 0.05 then
    if me:has_player() and math.abs(me:dx("player")) <= 200 and me:dx("player") * me.dir >= 0
        and math.abs(me:dy("player")) <= 100 then
      if me:random_int(0, 19) == 0 then
        return "leap"
      end
    end
  end
end

enemy.states.skid = {                   -- state 2, step 0: speed 240, its skid animation 2
  on_enter = function(me)
    me:play("skid")
    me.spd = 4
  end,
  each_frame = function(me)             -- state 2, step 1: 12 px/s less every frame (not timed: per frame), about 20 frames
    me.spd = me.spd - 0.2
    if me.spd <= 0 then
      return "turn_round"
    end
    me:walk_forward(math.abs(me.spd * 60))
  end,
}

enemy.states.turn_round = {             -- end of step 1: walk animation again, both sprites flipped, the side reversed
  on_enter = function(me)
    me:play("walk")
    me:turn()
    me.dir = 0 - me.dir
    me.spd = 0
  end,
  each_frame = function(me)             -- state 2, step 2: 48 px/s more every frame up to 240, then walk again
    me.spd = me.spd + 0.8
    me:walk_forward(math.abs(math.min(me.spd, 4) * 60))
    if me.spd >= 4 then
      me.can_leap = true
      return "walk"
    end
  end,
}

enemy.states.leap = {                   -- state 3 (0x82323B70 / 0x82323B1C / 0x8232396C)
  on_enter = function(me)
    me.can_leap = false
    me:play("leap")                     -- its leap animation, played on entering state 3 (0x823243D8)
    me:walk_forward(3.33 * 60)          -- step 0: 200 px/s along its side for 0.2 s
    me:wait(0.2)
    me:jump(75)                         -- step 1: vy = -300 px/s (about 75 px under the game's gravity) and its sound
    me:sound("SE_EN_D_TROOPER_UMA")     -- (0x61)
    me:wait(0.1)
  end,
  -- step 2: until it stands again and is no longer rising; its landing plays no animation: it walks on with animation 0
  -- (0x82323AA4..0x82323B18)
  each_frame = function(me)
    if me:on_ground() then
      me:stop()
      return "walk"
    end
  end,
}
