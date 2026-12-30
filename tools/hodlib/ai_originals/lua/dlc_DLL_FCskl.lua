-- R. Skeleton (DLL_FCskl): its own AI, written down (docs/research/ai_copies/DLL_FCskl.md). Think 0x88511A70,
-- state +17600: 0 idle (inline), 1 decide 0x88511C30, 2 shuffle 0x88511E38, 3 throw 0x88512068, 4 jump 0x885121C0,
-- 5 dying (its own). Bone: 0x885122A0.
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("DLL_FCskl")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {cool = 0, lost = 0, ledges = 0, fwd = false, rev = false, n = 0}

enemy.states.start = function(me)
  me.cool = 0.2                         -- its throw pause (+17632), 0.2 s
  me.lost = 0                           -- out of range (+17644), 5 s
  me.ledges = me:setting("Ledges")      -- "Ledges" (+17648): turns back at ledges instead of jumping
  return "idle"
end

enemy.states.idle = function(me)        -- state 0
  me:stop()
  if me:was_hit() or me:has_player() and me:room("player") == me:room() and math.abs(me:dx("player")) < 176
      and math.abs(me:dy("player")) < 96 then
    me.lost = 0
    return "decide"
  end
end

enemy.states.decide = function(me)      -- state 1: faces the player, 0.1 s, then a throw or a shuffle
  me:stop()
  me:face("player")
  me.cool = math.min(me.cool + me:frame_time(), 0.2)
  if me:was_hit() or me:room("player") == me:room() and math.abs(me:dx("player")) < 176
      and math.abs(me:dy("player")) < 96 then
    me.lost = 0
  else
    me.lost = me.lost + me:frame_time()
  end
  if me.lost > 5 then
    return "idle"
  end
  if me:time_in_state() > 0.1 then
    if math.abs(me:dx("player")) < 96 and math.abs(me:dy("player")) < 128 and me.cool >= 0.2
        and me:random_int(0, 9999) >= 6000 then
      return "throw"
    end
    return "shuffle_start"
  end
end

enemy.states.shuffle_start = {
  on_enter = function(me)
    -- toward the player beyond 64 px, away when closer (1 = toward)
    me.fwd = false
    if math.abs(me:dx("player")) > 64 then
      me.fwd = true
    end
    me.rev = false                      -- 1 after a wall turned it back in this shuffle
  end,
  each_frame = function(me)             -- state 2: 0.2 s at 100 px/s
    if me.fwd then
      me:walk_toward("player", 1.667 * 60)
    else
      me:walk_away("player", 1.667 * 60)
    end
    if me:wall_ahead() then
      me.fwd = not me.fwd
      me.rev = not me.rev
    elseif me:ledge_ahead() then
      if me.ledges == 1 then            -- "Ledges": a ledge turns it back like a wall
        me.fwd = not me.fwd
        me.rev = not me.rev
      elseif not me.rev then            -- it jumps across when no wall turned it back
        return "jump"
      else
        return "shuffle_stop"
      end
    end
    if me:was_hit() or me:room("player") == me:room() and math.abs(me:dx("player")) < 176
        and math.abs(me:dy("player")) < 96 then
      me.lost = 0
    else
      me.lost = me.lost + me:frame_time()
    end
    if me.lost > 5 then
      return "idle"
    end
    if me:time_in_state() > 0.2 then
      return "decide"
    end
  end,
}

enemy.states.shuffle_stop = function(me)
  me:stop()
  if me:time_in_state() > 0.2 then
    return "decide"
  end
end

enemy.states.jump = {                   -- state 4: vx = side * 70, vy = -220 (about 40 px high)
  on_enter = function(me)
    me:walk_forward(1.167 * 60)
    me:jump(40)
    me:wait(0.1)
  end,
  each_frame = function(me)
    if me:wall_ahead() then
      me:walk_forward(0.267 * 60)       -- 16 px/s against a wall
    else
      me:walk_forward(1.167 * 60)
    end
    if me:on_ground() then
      return "decide"
    end
  end,
}

enemy.states.throw = {                  -- state 3: RandInt(1, 3) bones, RandInt(2, 5) on Hard
  on_enter = function(me)
    me:stop()
    me:face("player")
    me.n = me:random_int(1, 2)
    if me:hard_mode() then
      me.n = me:random_int(2, 4)
    end
  end,
  each_frame = function(me)
    me:face("player")
    if me:every(0.2) then
      -- a lob: RandFloat(64, 96) px high under its gravity 640 px/s^2 (vy = -sqrt(1280 h)), landing RandFloat(48, 80) px
      -- ahead
      local up = math.sqrt(2 * 640 * me:random(64, 96))
      local fw = me:random(48, 80) * 640 / (2 * up)
      me:shoot("bone", {speed = math.sqrt(fw * fw + up * up), angle = math.deg(math.atan(up, fw)), x = 0, y = -16})
      me.n = me.n - 1
    end
    if me.n <= 0 and me:time_in_state() > 0.1 then
      me.cool = 0
      return "decide"
    end
  end,
}
