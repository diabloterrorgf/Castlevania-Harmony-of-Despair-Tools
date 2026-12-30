
-- In the water: it floats up to the surface, follows you there, and leaps when you stand above it
enemy.states.float = {
  on_enter = function(me)
    me:gravity(false)
    turned(me, 0)
    me.wet = true
    me:face("player")
    looks(me)
    show(me, "float")
    me.rise = 0
  end,
  each_frame = function(me)
    me.dry = me:in_water() and 0 or me.dry + me:frame_time()
    if me.dry > 0.5 then                              -- out of the water: it walks on
      me.dry = 0
      return "think"
    end
    if me:in_water() then me.rise = me.rise + FLOATS_UP * me:frame_time() else me.rise = -FLOAT_SPEED end      -- at the surface it bobs
    me:velocity(me:wall_ahead() and 0 or me.side * FLOAT_SPEED, -me.rise)
    if me:dy("player") + 20 < -LEAPS_BELOW and math.abs(me:dx("player")) < LEAPS_AT then return "leap" end
    if me:time_in_state() >= FLOAT_LAP then return "float" end
  end,
}

local CURLS_FOR = 4 / 60                              -- seconds: it curls up before it turns over

enemy.states.leap = {                                 -- straight up; on the way down it turns over
  on_enter = function(me)
    show(me, "leap")
    me.rise, me.spin = LEAP_UP, 0
  end,
  each_frame = function(me)
    local before = me.rise
    me.rise = me.rise - FALLS * me:frame_time()
    me:velocity(0, -me.rise)
    if me.rise > 0 then return end
    if before > 0 then
      show(me, "fall")
      me.spin = -SPINS * CURLS_FOR
    end
    me.spin = me.spin + SPINS * me:frame_time()
    turned(me, me.side * math.max(0, me.spin))
    if me:on_ground() then return "land" end
    if me:in_water() then return "dive" end
  end,
}

enemy.states.dive = {                                 -- it sinks, slower and slower
  on_enter = function(me)
    me:gravity(false)
    turned(me, 0)
    show(me, "float")
    me.rise = math.min(0, me.rise)
  end,
  each_frame = function(me)
    local left = math.max(0, 1 - me:time_in_state() / DIVES_FOR)
    me:velocity(0, -me.rise * DIVES_KEEPS * left)
    if left <= 0 then return "float" end
  end,
}
