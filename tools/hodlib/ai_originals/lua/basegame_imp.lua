-- Imp (imp): its own AI, written down (docs/research/ai_copies/imp.md). Its waits, wake test and hover are its think's
-- states 0-4 below; its three attacks are its own code (attack own 1 / 2 / 3), so their moves, sounds and the grab are
-- exactly its own. Its death is always its own (a sound, knocked back, spinning and fading out over 1 s).
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("imp")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {keep = 0, gap = 0, wake = 0, phase = 0, bob = 0, t = 0, ay = 0}

local function div(a, b) return b ~= 0 and a / b or 0 end          -- (by 0: 0)
local function sign(x) return x > 0 and 1 or x < 0 and -1 or 0 end  -- 1, -1 or 0

enemy.states.start = {                  -- state 0: its keep distance and sideways gap (rolled once), its wake range
  on_enter = function(me)
    me.keep = me:random(80, 120)        -- how close it comes
    me.gap = me:random(30, 70)          -- the sideways gap it keeps when close
    me.wake = me:setting("Sight") * 16  -- the level editor's "Sight" x 16 px; 0 means 256
    if me.wake == 0 then
      me.wake = 256
    end
    me.phase = me:random(0, 1)          -- (its bob's phase)
    me.bob = 16                         -- its bob: 16 px
    if me:setting("Idle") == 1 then     -- "Idle": 1 hovers (bobbing) while it waits
      return "wait_bob"
    end
    if me:setting("Idle") == 2 then     -- 2: a sound, then the bobbing wait
      me:sound("SE_EN_INP_SHUTSUGEN")
      return "wait_bob"
    end
  end,
  each_frame = function(me)             -- state 1: still, until a player in its room is close on both axes
    me:velocity(0, 0)
    if me:has_player() and math.abs(me:dx("player")) < me.wake and math.abs(me:dy("player")) < me.wake
        and me:room("player") == me:room("home") then
      return "notice"
    end
  end,
}

enemy.states.wait_bob = function(me)    -- state 2: the same, bobbing; it wakes without a sound
  me:velocity(0, 0)
  me.phase = me.phase + me:frame_time()
  me:offset(0, math.sin(math.rad(me.phase * 360)) * me.bob)
  if me:has_player() and math.abs(me:dx("player")) < me.wake and math.abs(me:dy("player")) < me.wake
      and me:room("player") == me:room("home") then
    return "hover"
  end
end

enemy.states.notice = function(me)      -- state 3: turns to the player, its sound, then hovers
  me:face("player")
  me:sound("SE_EN_INP_SHUTSUGEN")
  return "hover"
end

-- state 4: its steering (accelerations in px/s each second), the 100 px/s cap, the bob
enemy.states.hover = function(me)
  if not me:has_player() then           -- (its player gone: back to the bobbing wait)
    return "wait_bob"
  end
  me:face("player")
  me.t = math.min(me.t, 7) + me:frame_time()  -- its attack timer, capped at 7
  local v_x = me:vx()                   -- (its velocity in px/s)
  local v_y = me:vy()
  local ax
  if me:distance("player") > me.keep then  -- too far: steers toward 1.2 x the offset to the player
    ax = 1.2 * me:dx("player") - v_x
    me.ay = 1.2 * me:dy("player") - v_y
  -- too close sideways: pushes away from the player's side, keeps 48 px above them
  elseif math.abs(me:dx("player")) < me.gap then
    ax = 150 * sign(-me:dx("player"))
    if me:dx("player") == 0 then
      ax = 150
    end
    if me:dy("player") < 48 then
      me.ay = me.ay - 150
    else
      me.ay = -5 * v_y
    end
  else                                  -- in place: brakes, keeps 48 px above the player, and attacks every 7 s
    ax = -5 * v_x
    if me:dy("player") < 48 then
      me.ay = -150
    else
      me.ay = -5 * v_y
    end
    if me.t > 7 then
      me.t = 0
      local pick = me:random_int(0, 14)  -- its own roll: 1 in 3 each
      if pick < 5 then
        me:own_attack(2)                -- its swoop
      elseif pick < 10 then
        me:own_attack(3)                -- its grab
      else
        me:own_attack(1)                -- its shot
      end
    end
  end
  v_x = v_x + ax * me:frame_time()
  v_y = v_y + me.ay * me:frame_time()
  local s = math.sqrt(v_x * v_x + v_y * v_y)
  if s > 100 then                       -- its speed, at most 100 px/s
    v_x = div(v_x * 100, s)
    v_y = div(v_y * 100, s)
    s = 100
  end
  me:velocity(v_x, v_y)
  me.phase = me.phase + me:frame_time()  -- its bob: 16 px once a second, less the faster it flies
  me:offset(0, math.sin(math.rad(me.phase * 360)) * me.bob * (200 - s) / 200)
end
