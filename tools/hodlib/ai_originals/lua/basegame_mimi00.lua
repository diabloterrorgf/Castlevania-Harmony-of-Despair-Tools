-- Mimic (mimi00): its own think, states 0-6 below (docs/research/ai_copies/mimi00.md). Speeds in px/s (the script
-- divides by 60); its vertical speed is the game's (vy), plus its own extra 300 px/s each second in the air.
-- Its wake-up is a game message; the copy stands in with its lunge box.
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("mimi00")
enemy.first = "closed"
-- its own values (me.<name>) and what they start as
enemy.values = {chomp = false, dir = 0, s = 0}

local function sign(x) return x > 0 and 1 or x < 0 and -1 or 0 end  -- 1, -1 or 0

enemy.states.closed = function(me)      -- state 0: closed, until woken (stand-in: a player inside its lunge box)
  -- its chomp: sound 205 once each time its body shows frame 18 (mimi00.md; its think 0x82335B08, every state)
  if me:animation_frame() == 18 then
    if not me.chomp then
      me:sound("SE_EN_MIMIC_KAMITSUKI")
      me.chomp = true
    end
  else
    me.chomp = false
  end
  me:velocity(0, me:vy())
  if me:has_player() and math.abs(me:dx("player")) <= 200 and math.abs(me:dy("player")) <= 150 then
    me:play("open")
    return "opening"
  end
end

enemy.states.opening = function(me)     -- states 1-2: animation 1 to the end of its cycle
  -- its chomp: sound 205 once each time its body shows frame 18 (mimi00.md; its think 0x82335B08, every state)
  if me:animation_frame() == 18 then
    if not me.chomp then
      me:sound("SE_EN_MIMIC_KAMITSUKI")
      me.chomp = true
    end
  else
    me.chomp = false
  end
  me:velocity(0, me:vy())
  if me:animation_done() then
    return "decide"
  end
end

enemy.states.decide = function(me)      -- faces its target; near (200 px across, 150 px up or down): lunge, else walk
  -- its chomp: sound 205 once each time its body shows frame 18 (mimi00.md; its think 0x82335B08, every state)
  if me:animation_frame() == 18 then
    if not me.chomp then
      me:sound("SE_EN_MIMIC_KAMITSUKI")
      me.chomp = true
    end
  else
    me.chomp = false
  end
  me:face("player")
  me.dir = sign(me:dx("player"))
  if me.dir == 0 then
    me.dir = 1
  end
  if math.abs(me:dx("player")) <= 200 and math.abs(me:dy("player")) <= 150 then
    me:play("lunge")
    me.s = 0
    return "lunge"
  end
  me:play("walk")
  me.s = 0
  return "walk"
end

enemy.states.walk = function(me)        -- state 3: speeds up 120 px/s each second, at most 60 px/s
  -- its chomp: sound 205 once each time its body shows frame 18 (mimi00.md; its think 0x82335B08, every state)
  if me:animation_frame() == 18 then
    if not me.chomp then
      me:sound("SE_EN_MIMIC_KAMITSUKI")
      me.chomp = true
    end
  else
    me.chomp = false
  end
  me.s = math.min(60, me.s + 120 * me:frame_time())
  local g = 0
  if not me:on_ground() then
    g = 300 * me:frame_time() / 60
  end
  me:velocity(me.dir * me.s, (me:vy() / 60 + g) * 60)
  if me:wall_ahead() or me:ledge_ahead() then  -- its own check (a 16 px wall sweep and a ledge probe) fails: brake
    return "brake"
  end
  if math.abs(me:dx("player")) <= 200 and math.abs(me:dy("player")) <= 150 then
    me:play("lunge")
    return "lunge"
  end
  if me:animation_done() then           -- each cycle: decide again
    return "decide"
  end
end

enemy.states.lunge = function(me)       -- state 5: speeds up 300 px/s each second, at most 250 px/s
  -- its chomp: sound 205 once each time its body shows frame 18 (mimi00.md; its think 0x82335B08, every state)
  if me:animation_frame() == 18 then
    if not me.chomp then
      me:sound("SE_EN_MIMIC_KAMITSUKI")
      me.chomp = true
    end
  else
    me.chomp = false
  end
  me.s = math.min(250, me.s + 300 * me:frame_time())
  local g = 0
  if not me:on_ground() then
    g = 300 * me:frame_time() / 60
  end
  me:velocity(me.dir * me.s, (me:vy() / 60 + g) * 60)
  if me:wall_ahead() or me:ledge_ahead() then
    return "brake"
  end
  if not me:facing_player() and math.abs(me:dx("player")) >= 40 then  -- its target got 40 px or more behind it
    return "brake"
  end
end

enemy.states.brake = function(me)       -- state 6: slows by 400 px/s each second until it stands
  -- its chomp: sound 205 once each time its body shows frame 18 (mimi00.md; its think 0x82335B08, every state)
  if me:animation_frame() == 18 then
    if not me.chomp then
      me:sound("SE_EN_MIMIC_KAMITSUKI")
      me.chomp = true
    end
  else
    me.chomp = false
  end
  me.s = me.s - 400 * me:frame_time()
  if me.s <= 0 then
    me.s = 0
    me:velocity(0, me:vy())
    me:play("walk")
    return "recover"
  end
  me:velocity(me.dir * me.s, me:vy())
end

enemy.states.recover = function(me)     -- state 4: at each cycle's end faces its target; the way clear: lunge or walk
  -- its chomp: sound 205 once each time its body shows frame 18 (mimi00.md; its think 0x82335B08, every state)
  if me:animation_frame() == 18 then
    if not me.chomp then
      me:sound("SE_EN_MIMIC_KAMITSUKI")
      me.chomp = true
    end
  else
    me.chomp = false
  end
  me:velocity(0, me:vy())
  if me:animation_done() then
    me:face("player")
    me.dir = sign(me:dx("player"))
    if me.dir == 0 then
      me.dir = 1
    end
    if not me:wall_ahead() and not me:ledge_ahead() then
      me.s = 0
      if me:distance("player") < 400 then
        me:play("lunge")
        return "lunge"
      end
      me:play("walk")
      return "walk"
    end
    me:play("walk")
  end
end
