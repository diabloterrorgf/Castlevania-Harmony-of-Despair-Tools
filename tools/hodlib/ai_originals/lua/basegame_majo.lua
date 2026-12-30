-- Witch (majo): her own AI, written down (docs/research/ai_copies/majo.md). Her think sub_822E7FD0: states at +0xF3A4
-- (sub_822E8900), entries in sub_822E8028 (pending state +0xF3A8). She has no collision of her own: she flies, through
-- walls. Points are kept relative to her home, as her code keeps them in the stage. Her death is always her own (a
-- burst of particles, her voice).
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("majo")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {hurt = false, next_ = 0, sx = 0, sy = 0, ux = 0, uy = 0, spd = 0, casting = 0}

local function div(a, b) return b ~= 0 and a / b or 0 end          -- (by 0: 0)
local function sign(x) return x > 0 and 1 or x < 0 and -1 or 0 end  -- 1, -1 or 0

enemy.states.start = function(me)
  me.hurt = false
  return "float"
end

-- state 0 entry (822E8824): animation 0 looped, speed 0, timer 1 s (no `velocity`: her own code flies her)
enemy.states.float = {
  on_enter = function(me)
    me:play("hover")
    me.next_ = 1
  end,
  each_frame = function(me)             -- state 0: timer +0xF3D8 counts down, then sub_822E8D90 decides
    if me:was_hit() then                -- (her hit virtual vt+0x84 sets a flag)
      me.hurt = true
    end
    if me:time_in_state() >= me.next_ then
      me.next_ = me:time_in_state() + 1
      if me.hurt then
        me.hurt = false
        if me:random_int(-10, 9) > 0 then  -- 9 in 20
          return "floor_spell"          -- state 2
        end
        me.next_ = me:time_in_state() + 0.5  -- else the next decision comes after half a second
      elseif me:has_player() and me:distance("player") < 320 then  -- sub_822E98E8: a living player within 320 px
        if me:random_int(-10, 9) > 0 then  -- 9 in 20: her spell (state 3: her own flight and cast)
          me:own_attack(1)
          return "spell_wait"
        end
        return "trip"                   -- else a flight only (state 1)
      end
    end
  end,
}

-- States 1 and 3 (sub_822E8E78): her spot is 24-60 px past the player on the far side and 12-48 px above them, picked
-- once; she turns first when it is behind her, then flies in a straight line toward it.
enemy.states.trip = function(me)
  local side = sign(me:dx("player"))
  if side == 0 then
    side = 1
  end
  me.sx = me:dx("player") + side * (me:random(-24, 12) + 48) - me:dx("home")  -- (the spot, from her home)
  me.sy = me:dy("player") - (me:random(-12, 24) + 24) - me:dy("home")
  me.ux = me.sx + me:dx("home")
  me.uy = me.sy + me:dy("home")
  local d = math.sqrt(me.ux * me.ux + me.uy * me.uy)
  if d < 1 then
    d = 1
  end
  me.ux = div(me.ux, d)                 -- her course, fixed for the trip
  me.uy = div(me.uy, d)
  me.spd = 80
  if not me:facing_player() then        -- the spot is behind her (it is past the player)
    me:face("player")
    me:play("turn")                     -- her turn animation (822E87D8), then animation 0
    return "trip__turning"
  end
  me:play("fly")                        -- no turn: animation 3
  return "trip__go"
end

enemy.states.trip__turning = function(me)
  me:velocity(0, 0)
  if me:animation_done() then
    me:play("hover")
    return "trip__go"
  end
end

enemy.states.trip__go = function(me)    -- 80 px/s, +80 px/s each second, at most 120 px/s
  me.spd = math.min(me.spd + 80 * me:frame_time(), 120)
  me:velocity(me.ux * me.spd, me.uy * me.spd)
  local ox = me.sx + me:dx("home")
  local oy = me.sy + me:dy("home")
  -- (or past it: her own flight may have moved her)
  if math.sqrt(ox * ox + oy * oy) < 24 or ox * me.ux + oy * me.uy <= 0 then
    return "trip__glide"
  end
end

-- within 24 px of her spot: on along her course, slowing by 120 px/s each second
enemy.states.trip__glide = function(me)
  me.spd = math.max(me.spd - 120 * me:frame_time(), 0)
  me:velocity(me.ux * me.spd, me.uy * me.spd)
  if me.spd <= 0 then
    me:velocity(0, 0)
    if me.casting == 1 then
      return "cast"
    end
    return "float"
  end
end

enemy.states.cast = {                   -- state 3 after the trip: animation 1, her spell at its frame 19 (about 1.4 s in)
  on_enter = function(me)
    me:velocity(0, 0)
    me:play("cast")
    -- (not reached now: attack own 1 casts in her own code; attack own 3 would cast here, where she is)
    me:wait(1.4)                        -- (docs/research/ai_copies/majo.md "Proxy needs")
  end,
  each_frame = function(me)
    if me:animation_done() then
      return "float"
    end
  end,
}

-- state 2 (sub_822E8C18): looks for a floor up to 200 px under her; with one, her own attack object on that floor (vt+0x6C),
-- 2 s; without one, straight back
enemy.states.floor_spell = function(me)
  me:own_attack(2)                      -- her floor spell: her own code looks for the floor, makes her attack, 2 s
  me:wait(2)
  return "float"
end

enemy.states.spell_wait = function(me)  -- her own flight and cast run (attack own 1): about 5 s, then she floats again
  me:wait(5.5)
  return "float"
end
