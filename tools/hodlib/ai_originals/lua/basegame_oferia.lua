-- Frozen Shade (oferia): its own think, states 0-4 below (docs/research/ai_copies/oferia.md). No collision of its own.
-- Speeds in px/s (the script divides by 60). Its ice shot and its frost breath are its own code (attack own 1 / 2).
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("oferia")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {w = 0, f = 0, sp = 0}

enemy.states.start = function(me)       -- state 0: animation 0, a random timer and wave factor
  me:play("hover")
  me.w = me:random(0, 6)                -- its timer (s)
  me.f = me:random(0.7, 1)
  me.sp = 0
  return "float"
end

enemy.states.float = function(me)       -- state 1: the wave, plus a drift toward the player's height or back home
  me.w = me.w + me:frame_time()
  me.sp = math.min(20, me.sp + 0.1)     -- its wave speed, built up by 0.1 a frame to 20 px/s
  local v_x = math.cos(math.rad(me.w * 57.3)) * me.sp * me.f
  local v_y = math.sin(math.rad(me.w * 57.3)) * me.sp * me.f
  if me:has_player() and math.abs(me:dx("player")) < 200 and math.abs(me:dy("player")) < 100 then
    v_y = v_y + 0.15 * me:dy("player")  -- toward the player's height: 0.15 x the difference, px/s
  else
    v_x = v_x + 0.1 * me:dx("home")
    v_y = v_y + 0.1 * me:dy("home")
  end
  me:velocity(v_x, v_y)
  me:opacity((153 + 51 * math.cos(math.rad(me.w * 57.3))) * 100 / 255)  -- its flicker: alpha 153 +/- 51
  -- a player behind it within 200 px, 100 px up or down: the turn
  if me:has_player() and not me:facing_player() and math.abs(me:dx("player")) < 200
      and math.abs(me:dy("player")) < 100 then
    me:play("turn")
    return "turn"
  end
  -- at each animation cycle's end, a player in front within 200 px and -10..40 px vertically: 1 in 5 each
  if me:animation_done() and me:has_player() and me:facing_player() and math.abs(me:dx("player")) < 200
      and me:dy("player") > -10 and me:dy("player") < 40 then
    local r = me:random_int(0, 4)
    if r == 1 then
      me:own_attack(1)                  -- its ice shot: it slows, fires its own shot, rests 5 s
    elseif r == 2 then
      -- its frost breath: it slows to a stop, animation 1, its breath at frame 187 for 2 s, animation 3
      me:own_attack(2)
    else
      me:play("hover")
    end
  end
end

enemy.states.turn = function(me)        -- state 2: animation 4 while its drift slows 5% a frame; at its end it turns round
  me:velocity(me:vx() * 0.95, me:vy() * 0.95)
  me.w = me.w + me:frame_time()
  me:opacity((153 + 51 * math.cos(math.rad(me.w * 57.3))) * 100 / 255)
  if me:animation_done() then
    me:face("player")
    me:play("hover")
    me.sp = me.sp * 0.95
    return "float"
  end
end
