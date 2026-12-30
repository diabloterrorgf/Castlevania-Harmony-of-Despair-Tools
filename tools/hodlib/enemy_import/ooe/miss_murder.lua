-- Comes out of the air beside you, hanging upside down, and snips with her long scissors
-- You hear and see her two seconds before the blades close: step away or behind her, then strike. She is gone again quickly, and at once when a blow hurts her badly.
local enemy = hod.enemy("enemy")

enemy.values = {pause = 0, y = 0, still = 0, side = 1, to_x = 0, to_y = 0}
enemy.first = "lurk"

local function badly_hurt(me)
  return me:was_hit() and me:hp_percent() <= 50
end

enemy.states.lurk = {                                 -- nowhere to be seen, until you stand near her place
  on_enter = function(me)
    me:gravity(false)
    me:walls(false)
    me:hide()
    me:velocity(0, 0)
    me:teleport_home()
    me.still = 0
  end,
  each_frame = function(me)
    local x, y = me:dx("player"), me:dy("player") + 20
    if math.abs(y - me.y) < 0.5 then me.still = me.still + me:frame_time() else me.y, me.still = y, 0 end      -- not while you are in the air
    if me:time_in_state() < me.pause or me.still < 0.15 then return end
    if math.abs(x) <= WAKES and math.abs(y) <= WAKES_UP then
      me.side = me:chance(50) and 1 or -1
      me.to_x, me.to_y = x + me.side * BESIDE, y            -- (from her home, where she is now)
      return "look"
    end
  end,
}

enemy.states.look = {                                 -- is there room for her?
  on_enter = function(me) me:teleport(me:dx("home") + me.to_x, me:dy("home") + me.to_y) end,
  each_frame = function(me)
    if me:sees_player() then return "snip" end
    me.pause = TRIES_AGAIN
    return "lurk"
  end,
}

enemy.states.snip = {
  on_enter = function(me)
    me:teleport(0, LOWER)                             -- (so that her blades reach the small ones too)
    me:face("player")
    me:show()
    show(me, "snips")
  end,
  each_frame = function(me)
    if badly_hurt(me) then return "struck" end
    if me:time_in_state() < TURNS_FOR then me:face("player") end
    if me:time_in_state() >= SNIP_FOR then return "leave" end
  end,
}

enemy.states.leave = {
  on_enter = function(me) show(me, "leave") end,
  each_frame = function(me)
    if badly_hurt(me) then return "struck" end
    if me:time_in_state() < LEAVE_FOR then return end
    me.pause = me:random(LURKS, LURKS + LURKS_MORE)
    return "lurk"
  end,
}

enemy.states.struck = {                               -- she starts, then she is gone
  on_enter = function(me) show(me, "struck") end,
  each_frame = function(me)
    if badly_hurt(me) then return "struck" end
    if me:time_in_state() >= STRUCK_FOR then return "fade" end
  end,
}

enemy.states.fade = {
  on_enter = function(me) show(me, "fade") end,
  each_frame = function(me)
    if badly_hurt(me) then return "struck" end
    if me:time_in_state() < FADES_FOR then return end
    me.pause = me:random(LURKS, LURKS + LURKS_MORE)
    return "lurk"
  end,
}
