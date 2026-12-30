-- R. Vampire Bat (DLL_FCbat): its own AI, written down (docs/research/ai_copies/DLL_FCbat.md). Think 0x883117E8, state
-- +17600: 0 hang 0x883118E8, 1 swoop 0x883119C8, 2 fly 0x88311DD8, 3 vanish 0x88311FA0, 4 dying (its own); no collision.
-- Placement "Flight" (+17640): 0 sine bob (its picture bobs), 1 straight dive.
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("DLL_FCbat")
enemy.first = "hang"
-- its own values (me.<name>) and what they start as
enemy.values = {sp = 0, side = 0, tt = 0, wx = 0, wy = 0, ax = 0, ay = 0, t = 0, per = 0, ph = 0, vis = false}

local function div(a, b) return b ~= 0 and a / b or 0 end          -- (by 0: 0)

enemy.states.hang = function(me)        -- state 0
  me:gravity(false)
  me:walls(false)
  me:velocity(0, 0)
  if me:was_hit() or me:has_player() and me:room("player") == me:room() and me:dy("player") > -27
      and me:dy("player") < 96 and math.abs(me:dx("player")) < 160 then
    return "swoop"
  end
end

enemy.states.swoop = {                  -- state 1's entry
  on_enter = function(me)
    me.sp = 90                          -- its flying speed, px/s
    local kt = 0.7                      -- its swoop's extra time for the deepest drop
    if me:hard_mode() then
      me.sp = 120
      kt = 0.4
    end
    me.side = 1
    if me:dx("player") < 0 then
      me.side = -1
    end
    if me.side > 0 then
      me:face("right")
    else
      me:face("left")
    end
    local d = math.min(math.max(me:dy("player"), 8), 96)
    me.tt = 0.3 + math.min(math.max((d - 8) / 88, 0), 1) * kt
    me.wx = 0
    me.wy = div(2 * d, me.tt)           -- its drop speed, slowing to 0 at the end (it lands on the player's height)
    me.ax = div(me.side * me.sp, me.tt)  -- its forward speed builds to sp
    me.ay = 0 - div(me.wy, me.tt)
    me.t = 0
    me:play("fly")
  end,
  each_frame = function(me)
    me.t = me.t + me:frame_time()
    if me.t < me.tt then
      me.wx = me.wx + me.ax * me:frame_time()
      me.wy = me.wy + me.ay * me:frame_time()
      me:velocity(me.wx, me.wy)
      if me:setting("Flight") == 0 then  -- sine bob: its picture sinks 16 px during the swoop
        me:offset(0, math.sin(math.rad(div(90 * me.t, me.tt))) * 16)
      end
    else
      return "fly"
    end
  end,
}

enemy.states.fly = {                    -- state 2
  on_enter = function(me)
    me:velocity(me.side * me.sp, 0)
    me.per = 1                          -- its bob: once a second, twice on Hard
    if me:hard_mode() then
      me.per = 0.5
    end
    me.ph = 0
  end,
  each_frame = function(me)
    if me:setting("Flight") == 0 then
      me.ph = me.ph + me:frame_time()
      if me.ph > me.per then
        me.ph = me.ph - me.per
      end
      me:offset(0, math.sin(math.rad(div(360 * me.ph, me.per) + 90)) * 16)
    end
    if me:room() ~= me:room("home") then  -- out of its room: it vanishes
      return "vanish"
    end
  end,
}

enemy.states.vanish = {                 -- state 3: flies on, flickering every frame for 0.3 s, then gone
  on_enter = function(me)
    me.t = 0
    me.vis = false
  end,
  each_frame = function(me)
    if me:setting("Flight") == 0 then
      me.ph = me.ph + me:frame_time()
      if me.ph > me.per then
        me.ph = me.ph - me.per
      end
      me:offset(0, math.sin(math.rad(div(360 * me.ph, me.per) + 90)) * 16)
    end
    me.t = me.t + me:frame_time()
    if me.t < 0.3 then
      me.vis = not me.vis
      if me.vis then
        me:show()
      else
        me:hide()
      end
    else
      me:hide()
      me:harmless(true)
      me:velocity(0, 0)
      return "gone"
    end
  end,
}

enemy.states.gone = function(me)
  me:velocity(0, 0)
end
