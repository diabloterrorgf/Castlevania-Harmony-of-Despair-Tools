-- Skeleton (ya_skl): its own AI, written down (docs/research/ai_copies/ya_skl.md). Its think's states 0 (idle),
-- 1 (wake), 2 (approach, with its back-off flag and its throw timer) and 3 (throw: its own bone, attack own 1).
-- Its death is always its own (its pieces fly off).
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("ya_skl")
enemy.first = "idle"
-- its own values (me.<name>) and what they start as
enemy.values = {t = 0, throw_at = 0, backing = false, back_t = 0, back_for = 0}

enemy.states.idle = {                   -- state 0: animation 2 looped, still; its throw timer starts over
  on_enter = function(me)
    me:stop()
    me:play("stand")
    me.t = 0
  end,
  each_frame = function(me)             -- a player within 160 px (straight line), or a hit, wakes it
    if me:distance("player") < 160 or me:was_hit() then
      return "wake"
    end
  end,
}

enemy.states.wake = function(me)        -- state 1: animation 0 (walk) looped
  me:play("walk")
  if me.throw_at == 0 then
    me.throw_at = 96 + me:random(-32, 32)
  end
  return "approach"
end

-- state 2: walks along the line to the player at 45 px/s, backs off while its flag is set
enemy.states.approach = function(me)
  if me:distance("player") > 256 then   -- gives up
    return "idle"
  end
  me.t = me.t + me:frame_time()         -- its throw timer (it runs while it backs off too)
  if me.backing then                    -- its back-off flag, cleared when its time is up
    me.back_t = me.back_t + me:frame_time()
    if me.back_t > me.back_for then
      me.backing = false
    end
  end
  local ax = math.abs(me:dx("player"))
  local toward = true
  if ax > 128 then                      -- far: walks toward, even while backing off
    toward = true
  elseif ax > 64 then
    if me.backing then
      toward = false
    else
      local limit = 2                   -- 2 s (1 s on Hard) without a throw: it throws anyway
      if me:hard_mode() then
        limit = 1
      end
      if ax < me.throw_at - 2 or me.t > limit then
        return "throw"
      end
    end
  else                                  -- within 64 px: backs off for 2-3 s
    if me.backing then
      toward = false
    else
      me.backing = true
      me.back_t = 0
      me.back_for = me:random(2, 3)
    end
  end
  -- (its 45 px/s along the line to the player: the sideways part)
  local sp = 0.75 * ax / math.max(me:distance("player"), 1)
  if toward then
    me:walk_toward("player", sp * 60)
  else
    me:walk_away("player", sp * 60)
  end
end

enemy.states.throw = {                  -- state 3: turns to the player and throws its own bone (animation 1, the bone at frame 31)
  on_enter = function(me)
    me:stop()
    me:face("player")
    me.t = 0
    me:own_attack(1)
  end,
  each_frame = function(me)             -- when animation 1 ends: walk again, a new throw distance, backs off 0.5-1.5 s
    if me:animation_done() then
      me:play("walk")
      me.throw_at = 96 + me:random(-32, 32)
      me.backing = true
      me.back_t = 0
      me.back_for = me:random(0.5, 1.5)
      return "approach"
    end
  end,
}
