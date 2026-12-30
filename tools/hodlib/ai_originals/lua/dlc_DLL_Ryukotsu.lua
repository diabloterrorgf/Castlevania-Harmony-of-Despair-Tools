-- Ryukotsuki (DLL_Ryukotsu): its own AI, written down (docs/research/ai_copies/DLL_Ryukotsu.md). Think 0x8BF11FF8,
-- state +17600 through a jump table (0x8BF01D28): 0 wait 0x8BF13060, 2 form 1 0x8BF13138, 3-4 burst 0x8BF137D0 /
-- 0x8BF13938, 6 form 2 0x8BF13A38, 7-8 burst 0x8BF13EF0 / 0x8BF14030, 10 form 3 0x8BF14140, 11 dying 0x8BF14700
-- (its own death; 1, 5, 9: online waits). HP thresholds from Init 0x8BF11B38: form 2 at 80 % of max HP, form 3 at 60 %.
-- Its shots are its own (the Legend of Fuma's): its breaths come from its own states; its form-3 fan and rocks
-- are sent as its code sends them ("ryukotsuki fan": fireballs along the angle it aims; "ryukotsuki rock": a
-- blade dropped over the player).
-- Its own states (`own state N`, 2026-12-09; AI_ENGINE_SHARED_RULES.md section 8,
-- docs/research/ai_copies/DLL_Ryukotsu_OWN_STATE.md): its form 1 and form 2 moves and both bursts run by its
-- own code (its real breaths, vanish spots, pieces and sounds). When the engine refuses one (another form, not
-- at its start height, a room too narrow for the vanish) no time passed (t0) and the script copy runs instead.
-- Form 3 stays the script's, with its own animations (B-em-ai-ryukotsu-form3-anim): its code makes it
-- unhurtable while its animation is 5..8 (0x8BF12610 sets +66, which the exe's hit path 82246DF0 reads as
-- "no damage"), so as in the game it can be hurt only in its slam (9, 10) and while it holds a fan or rain (4);
-- its pause (5), step (6), wind-up (7) and fire (8) can't be hurt. The lengths are the script's (guessed).
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("DLL_Ryukotsu")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {pause = 0, walk = 0, hop_vy = 0, last = 0, hops = 0, side = 0, act = 0, flick = false}

local function sign(x) return x > 0 and 1 or x < 0 and -1 or 0 end  -- 1, -1 or 0
local function angle(y, x) return (x ~= 0 or y ~= 0) and math.deg(math.atan(y, x)) or 0 end

enemy.states.start = {
  on_enter = function(me)
    me.pause = 0.4                      -- its numbers (Init's table 0x8BF31188); Hard: shorter pauses, faster walk and hop
    me.walk = 59.94
    me.hop_vy = -299.7
    if me:hard_mode() then
      me.pause = 0.3
      me.walk = 89.91
      me.hop_vy = -329.67
    end
    me.last = 0
    me.hops = 0
  end,
  each_frame = function(me)             -- state 0: until a player is in its room (once), then 1 s
    me:velocity(0, me:vy())
    if me:room("player") == me:room() then
      me:wait(1)
      return "choose1"
    end
  end,
}

enemy.states.choose1 = function(me)     -- form 1: walk, hop (repeated while hops <= 1), vanish or fire breath
  if me:hp_percent() <= 60 then
    return "burst3"
  end
  if me:hp_percent() <= 80 then
    return "burst2"
  end
  me:face("player")
  me.side = sign(me:dx("player"))
  if me.side == 0 then
    me.side = 1
  end
  if me.last == 2 and me.hops <= 1 then
    me.act = 2
  else
    local r = me:random_int(0, 3)
    if r == me.last - 1 then
      r = r + 1
      if r >= 4 then
        r = 0
      end
    end
    me.act = r + 1
  end
  if me.act == 2 then
    me.hops = me.hops + 1
  else
    me.hops = 0
  end
  me.last = me.act
  local t0 = me:time_in_state()
  if me.act == 1 then
    me:own_state(21)
  elseif me.act == 2 then
    me:own_state(22)
  elseif me.act == 3 then
    me:own_state(23)
  elseif me.act == 4 then
    me:own_state(24)
  end
  if me:time_in_state() - t0 >= 0.05 then
    return "pause1"
  end
  if me.act == 1 then
    return "walk1"
  end
  if me.act == 2 then
    return "hop1"
  end
  if me.act == 3 then
    return "vanish1"
  end
  return "breath1"
end

enemy.states.walk1 = function(me)       -- 1 s at 60 px/s (90 on Hard), turning back at walls
  if me:wall_ahead() then
    me:turn()
    me.side = -me.side
  end
  me:velocity(me.side * me.walk, me:vy())
  if me:time_in_state() >= 1 then
    return "pause1"
  end
end

enemy.states.hop1 = {                   -- a hop: 3 x its walk speed forward, up at 300 px/s (330 on Hard)
  on_enter = function(me)
    me:velocity(me.side * me.walk * 3, me.hop_vy)
    me:wait(0)
  end,
  each_frame = function(me)
    if me:wall_ahead() then
      me:turn()
      me.side = -me.side
    end
    me:velocity(me.side * me.walk * 3, me:vy())
    if me:on_ground() and me:time_in_state() > 0.1 then
      me:velocity(0, me:vy())
      return "pause1"
    end
  end,
}

enemy.states.vanish1 = function(me)     -- flickers for 1.5 s (it reappears at a set spot of its own stage at 0.75 s)
  me:velocity(0, me:vy())
  if me:every(0.05) then
    me.flick = not me.flick
    if me.flick then
      me:hide()
    else
      me:show()
    end
  end
  if me:time_in_state() >= 1.5 then
    me:show()
    return "pause1"
  end
end

enemy.states.breath1 = function(me)
  me:velocity(0, me:vy())
  me:wait(0.5)
  -- its fire breath (shot type 11, id 4):
  me:shoot("ryukotsuki fire", {x = 8, y = -16})  -- (8 px ahead, 16 px up: 0x8BF13138)
  me:wait(0.5)
  return "pause1"
end

enemy.states.pause1 = function(me)
  me:velocity(0, me:vy())
  me:wait(me.pause)
  return "choose1"
end

enemy.states.burst2 = function(me)      -- at 80 % HP: it bursts apart and rebuilds (1.5 s, rebuild, 1.5 s, stand, 1 s)
  me:velocity(0, me:vy())
  local t0 = me:time_in_state()
  me:own_state(3)
  if me:time_in_state() - t0 >= 0.05 then
    me.last = 0
    me.hops = 0
    return "choose2"
  end
  me:sound("SE_SYS_GET_HEALITEM")
  me:wait(1.5)
  me:sound("SE_UNI_BOMB_L")
  me:wait(1.5)
  me:sound("SE_UNI_BOMB_L")
  me:wait(1)
  me.last = 0
  me.hops = 0
  return "choose2"
end

enemy.states.choose2 = function(me)     -- form 2: a slow walk or one of two fire breaths
  if me:hp_percent() <= 60 then
    return "burst3"
  end
  me:face("player")
  me.side = sign(me:dx("player"))
  if me.side == 0 then
    me.side = 1
  end
  if me.last == 2 or me.last == 3 then
    if me.hops <= 1 then
      me.act = 5 - me.last
    else
      me.act = 1
    end
  else
    local r = me:random_int(0, 2)
    if r == me.last - 1 then
      r = r + 1
      if r >= 3 then
        r = 0
      end
    end
    me.act = r + 1
  end
  if me.act == 1 then
    me.hops = 0
  else
    me.hops = me.hops + 1
  end
  me.last = me.act
  local t0 = me:time_in_state()
  if me.act == 1 then
    me:own_state(61)
  elseif me.act == 2 then
    me:own_state(62)
  elseif me.act == 3 then
    me:own_state(63)
  end
  if me:time_in_state() - t0 >= 0.05 then
    return "pause2"
  end
  if me.act == 1 then
    return "walk2"
  end
  return "breath2"
end

enemy.states.walk2 = function(me)       -- 1 s at 30 px/s, turning back at walls
  if me:wall_ahead() then
    me:turn()
    me.side = -me.side
  end
  me:velocity(me.side * 29.97, me:vy())
  if me:time_in_state() >= 1 then
    return "pause2"
  end
end

enemy.states.breath2 = function(me)
  me:velocity(0, me:vy())
  me:wait(0.25)
  -- its fire breath (shot type 11, id 4) from 16 px ahead and 34 px up (move 2) or 17 px up (move 3; 0x8BF13BCC):
  if me.act == 2 then
    me:shoot("ryukotsuki fire", {x = 16, y = -34})
  else
    me:shoot("ryukotsuki fire", {x = 16, y = -17})
  end
  me:wait(0.75)
  return "pause2"
end

enemy.states.pause2 = function(me)
  me:velocity(0, me:vy())
  me:wait(me.pause)
  return "choose2"
end

-- at 60 % HP: bursts apart again and reforms at its start, facing left (its start = where it is placed, +17704 / +17708 from
-- 0x8BF11E20 [code]: its own stage puts it at x 4128 of room 3664-4288, right of the 4055 line; place a copy in the right
-- part of its room)
enemy.states.burst3 = function(me)
  me:velocity(0, me:vy())
  local t0 = me:time_in_state()
  me:own_state(7)
  if me:time_in_state() - t0 >= 0.05 then
    me.side = -1
    me.last = 1
    me.hops = 0
    return "choose3"
  end
  me:sound("SE_SYS_GET_HEALITEM")
  me:wait(1.5)
  me:sound("SE_UNI_BOMB_L")
  me:wait(1.5)
  me:teleport_home()
  me:face("left")
  me:play("stand")                      -- (its reform pose: can't be hurt)
  me.side = -1
  me.last = 1
  me.hops = 0
  return "choose3"
end

enemy.states.choose3 = function(me)     -- form 3: steps, a slam, a fire fan or a rain (weights 1 : 4 : 2.5 : 2.5)
  -- Its side and the first pick (0x8BF14140 sub 0, 2026-12-09) [code]: a player to its right -> it faces right
  -- and fires its fan, nothing else picked; else it faces the player 70 % / away 30 %, turned the other way while
  -- it is left of its stage's x 4055 (the word 0x1CE0). It is drawn facing left all form 3 whatever its side (its
  -- turn 0x8BF12550: animations 4-10 unflipped), so the side only moves its steps. [inferred] the line in a copy's
  -- room: the same share of the room as 4055 of its own 3664-4288 (centre 3976), as RoomXScope maps the word for
  -- its own code; `line` = the line's x minus its x (outside a room 0: no turn).
  local wide = me:room_right() - me:room_left()
  local line = 0
  if wide > 0 then
    line = (me:room_left() + me:room_right()) / 2 + 79 * wide / 624
  end
  me.act = 0
  if me:dx("player") > 0 then
    me.side = 1
    me.act = 3
  else
    me.side = -1
    if me:chance(30) then
      me.side = 1
    end
    if line > 0 then
      me.side = -me.side
    end
  end
  if me.side == 1 then
    me:face("right")
  else
    me:face("left")
  end
  if me.act > 0 then
    me.act = 3
  elseif me.last == 4 then
    me.act = 2
    if me:chance(50) then
      me.act = 3
    end
  elseif me.last == 3 then
    me.act = 1
  elseif me.last == 2 then
    if line > 0 then                    -- (after a slam, left of the line: a step [code, 0x8BF1442C])
      me.act = 1
    elseif me:chance(50) then
      me.act = 3
    else
      me.act = 4
    end
    if me.hops == 0 and me:chance(80) then
      me.act = 2
    elseif me.hops == 1 and me:chance(10) then
      me.act = 2
    end
  end
  if me.act == 0 then
    local r = me:random_int(0, 999)
    if r < 100 then
      me.act = 1
    elseif r < 500 then
      me.act = 2
    elseif r < 750 then
      me.act = 3
    else
      me.act = 4
    end
  end
  if me.act == me.last then
    me.hops = me.hops + 1
  else
    me.hops = 0
  end
  me.last = me.act
  if me.act == 1 then
    return "step3"
  end
  if me.act == 2 then
    return "slam3"
  end
  if me.act == 3 then
    return "fire3"
  end
  return "rain3"
end

enemy.states.step3 = function(me)       -- two 16 px steps (its position jumps), 0.4 s apart
  me:velocity(0, me:vy())
  me:play("step")                       -- (its step: can't be hurt)
  me:wait(me.pause)
  -- its step turns back when the next x leaves its stage's 3880-4170 (0x8BF14800, the words 0x1CE4 / 0x1CE8)
  -- [code]; in a copy's room the band's share of the room as above [inferred]
  local wide = me:room_right() - me:room_left()
  local mid = (me:room_left() + me:room_right()) / 2
  if wide > 0 and (me.side * 16 < mid - 96 * wide / 624 or me.side * 16 > mid + 194 * wide / 624) then
    me:turn()
    me.side = -me.side
  end
  me:teleport(me.side * 16, 0)
  me:wait(me.pause)
  wide = me:room_right() - me:room_left()
  mid = (me:room_left() + me:room_right()) / 2
  if wide > 0 and (me.side * 16 < mid - 96 * wide / 624 or me.side * 16 > mid + 194 * wide / 624) then
    me:turn()
    me.side = -me.side
  end
  me:teleport(me.side * 16, 0)
  return "pause3"
end

enemy.states.slam3 = function(me)       -- a step, then its ground slam
  me:velocity(0, me:vy())
  if me.hops > 0 then                   -- (a slam right after a slam starts at the slam itself: 0x8BF14684)
    return "slam3_hit"
  end
  me:play("wind_up")                    -- (its wind-up: can't be hurt)
  me:wait(me.pause)
  -- (the step's band, as in step3)
  local wide = me:room_right() - me:room_left()
  local mid = (me:room_left() + me:room_right()) / 2
  if wide > 0 and (me.side * 16 < mid - 96 * wide / 624 or me.side * 16 > mid + 194 * wide / 624) then
    me:turn()
    me.side = -me.side
  end
  me:teleport(me.side * 16, 0)
  -- on Hard a blade falls over the player as its slam comes down (0x8BF14858: shot 0/88 as it drops it, at the
  -- player's x, 160 px above its feet; none in a slam right after a slam, which starts at the slam itself)
  if me:hard_mode() then
    me:shoot("ryukotsuki rock", {x = 0, y = -160})
  end
  return "slam3_hit"
end

enemy.states.slam3_hit = function(me)   -- its slam (animation 9, then 10: it can be hurt until its pause)
  me:velocity(0, me:vy())
  me:play("slam")
  me:sound("SE_BS_ASH_AIR_FURI")
  me:wait(0.75)
  me:play("slam_end")
  me:wait(0.75)
  return "pause3"
end

enemy.states.fire3 = function(me)       -- a step, then its fan: three fireballs aimed near the player
  me:velocity(0, me:vy())
  -- its aim, taken as it picks the fan (0x8BF14AE8): from 50 px left of it and 130 px up toward the player, in
  -- degrees from straight right (y down); its three shots 0..29 degrees more than -50, -15 and +20 off it
  local aim = angle(me:dy("player") + 130, me:dx("player") + 50)
  local t1 = aim + me:random_int(0, 29) - 50
  local t2 = aim + me:random_int(0, 29) - 15
  local t3 = aim + me:random_int(0, 29) + 20
  me:play("wind_up")                    -- (its wind-up: can't be hurt)
  me:wait(me.pause)
  -- (the step's band, as in step3)
  local wide = me:room_right() - me:room_left()
  local mid = (me:room_left() + me:room_right()) / 2
  if wide > 0 and (me.side * 16 < mid - 96 * wide / 624 or me.side * 16 > mid + 194 * wide / 624) then
    me:turn()
    me.side = -me.side
  end
  me:teleport(me.side * 16, 0)
  me:play("cast_hold")                  -- (it holds the fan: it can be hurt)
  me:wait(0.5)
  me:play("cast")                       -- (it fires: can't be hurt)
  -- its three fireballs (shot 11/4 as its fan sends it, 0x8BF14D08: 150 px/s along its aim, the first big with its
  -- sound, all bouncing off walls and floors twice, three times on Hard), from 50 px left of it and 130 px up
  -- whichever way it faces (0x8BF14F8C); `angle` counts up from where it faces: aim t is -t facing right, t - 180 left
  if me.side == 1 then
    me:shoot("ryukotsuki fan lead", {speed = 150, angle = -t1, x = -50, y = -130})
    me:shoot("ryukotsuki fan", {speed = 150, angle = -t2, x = -50, y = -130})
    me:shoot("ryukotsuki fan", {speed = 150, angle = -t3, x = -50, y = -130})
  else
    me:shoot("ryukotsuki fan lead", {speed = 150, angle = t1 - 180, x = 50, y = -130})
    me:shoot("ryukotsuki fan", {speed = 150, angle = t2 - 180, x = 50, y = -130})
    me:shoot("ryukotsuki fan", {speed = 150, angle = t3 - 180, x = 50, y = -130})
  end
  me:wait(1)
  return "pause3"
end

enemy.states.rain3 = function(me)       -- blades falling over the player and 60, 120, 180, 240 px to each side
  me:velocity(0, me:vy())
  me:play("cast_hold")                  -- (it calls the rain: it can be hurt)
  me:wait(1)
  me:play("cast")                       -- (the rain falls: can't be hurt)
  -- (0x8BF15210, the blades of its three rains: shot 0/88 as it drops them, 160 px above its feet at the player's
  -- x + k x 60, k = 0, 1, -1 .. 4, -4, each only inside its stage's x 3710-4180 (the words 0x1D0C / 0x1D10); in a
  -- copy's room the band's share of the room as RoomXScope maps them [inferred], outside a room none. Its other two
  -- rains fire the Decapiclops' and Chimyriad's soul shots, which the shot list doesn't have)
  local wide = me:room_right() - me:room_left()
  local mid = (me:room_left() + me:room_right()) / 2
  local lo = -100000
  local hi = 100000
  if wide > 0 then
    lo = mid - 266 * wide / 624
    hi = mid + 204 * wide / 624
  end
  local p = me:dx("player")
  if p >= lo and p <= hi then
    me:shoot("ryukotsuki rock", {x = 0, y = -160})
  end
  if p + 60 >= lo and p + 60 <= hi then
    me:shoot("ryukotsuki rock", {x = 60, y = -160})
  end
  if p - 60 >= lo and p - 60 <= hi then
    me:shoot("ryukotsuki rock", {x = -60, y = -160})
  end
  me:wait(0)                            -- (the AI fires at most 3 shots a frame and 8 a second)
  if p + 120 >= lo and p + 120 <= hi then
    me:shoot("ryukotsuki rock", {x = 120, y = -160})
  end
  if p - 120 >= lo and p - 120 <= hi then
    me:shoot("ryukotsuki rock", {x = -120, y = -160})
  end
  if p + 180 >= lo and p + 180 <= hi then
    me:shoot("ryukotsuki rock", {x = 180, y = -160})
  end
  me:wait(0)
  if p - 180 >= lo and p - 180 <= hi then
    me:shoot("ryukotsuki rock", {x = -180, y = -160})
  end
  if p + 240 >= lo and p + 240 <= hi then
    me:shoot("ryukotsuki rock", {x = 240, y = -160})
  end
  if p - 240 >= lo and p - 240 <= hi then
    me:shoot("ryukotsuki rock", {x = -240, y = -160})
  end
  me:wait(1)
  return "pause3"
end

enemy.states.pause3 = function(me)
  me:velocity(0, me:vy())
  me:play("stand")                      -- (its stance: can't be hurt)
  me:wait(me.pause)
  return "choose3"
end
