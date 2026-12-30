-- A hopping dwarf that never keeps still: small hops at you or away from you, and now and then a wild leap
-- Nobody can tell where it leaps next. Wait until it comes down, and strike it there.
local enemy = hod.enemy("enemy")

enemy.values = {side = -1, speed = 0, fall = 0, up = false, next = 0, pose = 0, twitch = false, air = 0}
enemy.first = "squat"

local function look(me)                               -- turns to you, and keeps which way that is: 1 right, -1 left
  local x = me:dx("player")
  me:face("player")
  if x ~= 0 then me.side = x > 0 and 1 or -1 end
end

local function faces(me)                             -- it looks the way "side" says (at a state's beginning: what an old state does last can be lost with two PCs)
  me:face(me.side > 0 and "right" or "left")
end

enemy.states.squat = {                                -- it bobs up and down until it makes up its mind
  on_enter = function(me)
    me:gravity(true)
    me:stop()
    look(me)
    show(me, "low")
    me.up, me.next, me.air = false, BOB_FOR, 0
  end,
  each_frame = function(me)
    if not me:on_ground() then                        -- dropped by somebody: it only falls until it is down
      if me.air == 0 then show(me, "falling") end
      me.air, me.next = me.air + me:frame_time(), me:time_in_state() + BOB_FOR
      return
    end
    if me.air > 0 then
      me.air = 0
      show(me, "low")
    end
    if me:time_in_state() < me.next - 0.001 then return end
    me.next = me.next + BOB_FOR
    if me:chance(LEAPS) then
      me.fall = -me:random(LEAP_LEAST, LEAP_MOST)
      me.speed, me.twitch = me:random(-LEAP_FAR, LEAP_FAR), false
      local x = me:dx("player") * me.side
      local far = x > SEES or math.abs(me:dy("player") + 20) > SEES_HIGH                 -- (it goes for you only when it looks your way)
      if x > 0 and far then me.speed = me:random(LEAP_NEAR, LEAP_FAR) end
      return "hop"
    end
    if me:chance(HOPS) then
      look(me)
      me.fall = -HOP_UP
      me.speed = me:chance(50) and -HOP_SPEED or HOP_SPEED
      me.twitch = me:chance(TWITCHES)                 -- many a hop is over before it began
      return "hop"
    end
    me.up = not me.up
    show(me, me.up and "high" or "low")
  end,
}

enemy.states.hop = {
  on_enter = function(me)
    me:gravity(false)                                 -- it falls as in its own game
    faces(me)
    me:sound("SAR_EN_NOMI_JUMP")
    me.pose = 0
  end,
  each_frame = function(me)
    if me.fall > 0 and me:on_ground() then return "squat" end
    if me:wall_ahead() and me.speed > 0 then me.speed = 0 end
    me.fall = me.fall + FALLS * me:frame_time()
    if me.twitch and me.fall < 0 and me:time_in_state() > 1.5 * me:frame_time() then me.fall = 1.6 * HOP_UP end
    me:velocity(me.side * me.speed, me.fall)
    local now = me.fall < -STILL and 1 or me.fall < STILL and 2 or 3
    if now ~= me.pose then
      me.pose = now
      show(me, now == 1 and "rising" or now == 2 and "top" or "falling")
    end
  end,
}
