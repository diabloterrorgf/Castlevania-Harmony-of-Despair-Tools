-- R. Red Skeleton (DLL_FCredskl): its own AI, written down (docs/research/ai_copies/DLL_FCredskl.md). Think 0x885917B0,
-- state +17600: 0 pile 0x885919D8, 1 rise (inline), 2 walk 0x88591AE8, 3 collapse (inline), 4 dying (inline, its own).
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("DLL_FCredskl")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {spd = 0, gap = 0, t = 0, away = 0}

enemy.states.start = function(me)
  me:harmless(true)                     -- a pile: its touch box off (+17480)
  me.spd = 50 / 60                      -- its step: 50 px/s, one a second
  me.gap = 1
  if me:hard_mode() then                -- Hard: 100 px/s, a step every 0.2 s
    me.spd = 100 / 60
    me.gap = 0.2
  end
  return "pile"
end

enemy.states.pile = {                   -- state 0: its rise animation (5) held on its first picture
  on_enter = function(me)
    me:stop()
    me:harmless(true)
    me:play("rise")
  end,
  each_frame = function(me)
    if me:has_player() and me:room("player") == me:room() and math.abs(me:dx("player")) < 80
        and math.abs(me:dy("player")) < 64 then
      return "rise"
    end
  end,
}

enemy.states.rise = {                   -- state 1: the rise animation once, then its touch hurts
  on_enter = function(me)
    me:play("rise")
  end,
  each_frame = function(me)
    if me:time_in_state() > 0.1 and me:animation_done() then
      me:harmless(false)
      me.t = me.gap                     -- (its first step at once)
      me.away = 0
      return "stand"
    end
  end,
}

enemy.states.stand = function(me)       -- state 2, between steps: counts to its next step
  me:stop()
  me.t = me.t + me:frame_time()
  if me:wall_ahead() or me:ledge_ahead() then
    me:turn()
  end
  if me:was_hit() then                  -- being hit starts its 5 s count again
    me.away = 0
  end
  if me:room("player") ~= me:room() then  -- 5 s without a player in its room: it collapses
    me.away = me.away + me:frame_time()
    if me.away > 5 then
      return "collapse"
    end
  else
    me.away = 0
  end
  if me.t > me.gap then
    me:face("player")
    me:play("walk")
    me:walk_forward(me.spd * 60)
    return "step"
  end
end

enemy.states.step = function(me)        -- state 2, one step: its walking animation, then it stands
  if me:wall_ahead() or me:ledge_ahead() then
    me:turn()
  end
  if me:was_hit() then
    me.away = 0
  end
  if me:room("player") ~= me:room() then
    me.away = me.away + me:frame_time()
    if me.away > 5 then
      return "collapse"
    end
  else
    me.away = 0
  end
  if me:time_in_state() > 0.1 and me:animation_done() then
    me.t = 0
    return "stand"
  end
end

enemy.states.collapse = {               -- state 3: falls apart (animation 4), harmless, then a pile again
  on_enter = function(me)
    me:harmless(true)
    me:stop()
    me:play("collapse")
  end,
  each_frame = function(me)
    if me:time_in_state() > 0.1 and me:animation_done() then
      return "pile"
    end
  end,
}
