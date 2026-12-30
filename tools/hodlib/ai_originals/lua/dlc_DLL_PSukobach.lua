-- Ukoback (DLL_PSukobach): its own AI, written down (docs/research/ai_copies/DLL_PSukobach.md). Think 0x88791A28,
-- state +17600: 0 -> 1, 1 fly 0x88791C28 (all of its life), 2 dying 0x88791F60 (its own death).
-- It flies on a diagonal (angle +17628) at 1 px a frame and bounces off walls, floors and ceilings.
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("DLL_PSukobach")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {spd = 0, h = 0, v = 0, a = 0, latched = false, shot_t = 0, lasty = 0}

enemy.states.start = {
  on_enter = function(me)
    me:gravity(false)
    me.spd = 59.94                      -- px/s (71.928 on Hard)
    if me:hard_mode() then
      me.spd = 71.928
    end
    me.h = 1                            -- its sideways side, as placed
    if me:dx("player") < 0 and me:facing_player() then
      me.h = -1
    end
    if me:dx("player") > 0 and not me:facing_player() then
      me.h = -1
    end
    me.v = -1                           -- its up/down side: the level editor's "Start" (0 moving up, 1 moving down)
    if me:setting("Start") == 1 then
      me.v = 1
    end
    if me.h > 0 then
      me.a = 45 * me.v                  -- 45 / -45 degrees (y down)
    else
      me.a = 180 - 45 * me.v            -- 135 / -135
    end
    if me.a > 180 then
      me.a = me.a - 360
    end
    me.latched = false
    me.shot_t = 0
    me.lasty = me:dy("home")
  end,
  each_frame = function(me)
    local bounce = 90 + me:random(0, 22.5)  -- this frame's bounce angle, 90-112.5 degrees
    local turned = false
    if me:room() ~= me:room("home") then  -- out of its own room: turns back once
      if not me.latched then
        me.a = me.a + 180
        me.latched = true
      end
      turned = true
    else
      me.latched = false
    end
    if not turned and me:wall_ahead() then  -- a wall on its side
      turned = true
      if me.h < 0 == (me.v < 0) then
        me.a = me.a + bounce
      else
        me.a = me.a - bounce
      end
    end
    -- (how far it went up since the last frame (dy(home) = home y - y): 0 when a ceiling stopped it)
    local moved = me:dy("home") - me.lasty
    me.lasty = me:dy("home")
    if not turned and me.v < 0 and moved <= 0 and me:time_in_state() > 0.1 then  -- a ceiling
      if me.h < 0 then
        me.a = me.a - bounce
      else
        me.a = me.a + bounce
      end
    elseif not turned and me.v > 0 and me:on_ground() then  -- a floor
      if me.h < 0 then
        me.a = me.a + bounce
      else
        me.a = me.a - bounce
      end
    end
    if math.abs(me.a) > 180 then
      if me.a < 0 then
        me.a = me.a + 360
      else
        me.a = me.a - 360
      end
    end
    me:velocity(me.spd * math.cos(math.rad(me.a)), me.spd * math.sin(math.rad(me.a)))
    me.h = 1
    if math.cos(math.rad(me.a)) < 0 then
      me.h = -1
    end
    me.v = 1
    if math.sin(math.rad(me.a)) < 0 then
      me.v = -1
    end
    if me.h < 0 then
      me:face("left")
    else
      me:face("right")
    end
    if me:room("player") == me:room() then  -- with a player in its room it fires its own shot once a second
      me.shot_t = me.shot_t + me:frame_time()
      if me.shot_t >= 1 then
        me.shot_t = 0
        -- its own shot (type 0, id 55, from its middle, 1.2 x its attack power):
        me:shoot("ukoback fire", {x = 0, y = 0})  -- (at its position)
      end
    else
      me.shot_t = 0
    end
  end,
}
