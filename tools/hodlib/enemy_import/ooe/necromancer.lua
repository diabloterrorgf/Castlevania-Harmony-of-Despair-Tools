-- Waits until you are near, then stands and calls zombies out of the ground, one after the other, until something stops him
-- A hit breaks his spell: he vanishes and appears somewhere else near you, and begins again. His zombies stay.
local enemy = hod.enemy("enemy")

enemy.values = {pause = 0, next = 0}
enemy.first = "waits"

local function feet(me)                              -- how far your feet are below his (you are seen at the middle of your body)
  return me:dy("player") + 20
end

enemy.states.waits = {
  on_enter = function(me) show(me, "stand") end,
  each_frame = function(me)
    if me:was_hit() or math.abs(me:dx("player")) <= SEES and math.abs(feet(me)) <= SEES_UP then return "ready" end
  end,
}

enemy.states.ready = {
  on_enter = function(me) show(me, "stand") end,
  each_frame = function(me)
    if me:time_in_state() < me.pause then return end
    me:face("player")
    return "casts"
  end,
}

local function in_room(me, x)                        -- is there still room, so far to the right of him?
  return x >= me:room_left() + EDGE and x <= me:room_right() - EDGE
end

local function says(me)                              -- his call, and now and then a word
  me:sound("SAR_EN_NECRM_CALL")
  if me:chance(25) then me:sound(me:chance(50) and "STRM_EN_NECRM_V01" or "STRM_EN_NECRM_V03") end
end

local function calls(me)                             -- a zombie, somewhere to his left or right, but not where you stand
  says(me)
  if me:let_go_alive("zombie") >= AT_ONCE then return end
  local you = me:facing_player() and math.abs(me:dx("player")) or -math.abs(me:dx("player"))
  local x = me:random(-CALLS_BESIDE, CALLS_BESIDE)
  local right = me:facing_player() == (me:dx("player") > 0) and x or -x       -- (x is ahead of him)
  if math.abs(x - you) >= NOT_ON_YOU and in_room(me, right) then me:let_go("zombie", {x = x, y = 0}) end
end

local LIT = 80 / 60                                  -- seconds: so long the light around him grows as he begins; from then on it pulses on and on

enemy.states.casts = {
  on_enter = function(me)
    show(me, "cast")
    me.lit = false                                   -- (each PC's own)
    me:sound("SAR_PL_G_START")
    me:sound("SAR_EN_NECRM_CALL")
    me.next = FIRST_AFTER
  end,
  each_frame = function(me)
    if me:was_hit() then return "breaks_off" end
    me.glows = me:time_in_state() >= LIT / 2
    if not me.lit and me:time_in_state() >= LIT then
      me.lit = true
      show(me, "casting")
    end
    if me:time_in_state() < me.next then return end
    me.next = me.next + me:random(NEXT_LEAST, NEXT_MOST)
    calls(me)
  end,
}

enemy.states.breaks_off = {
  on_enter = function(me)
    show(me, me.glows and "breaks" or "stand")       -- (what light there was rises and fades)
    me.glows = false
    me.next = 0
  end,
  each_frame = function(me)
    local t = me:time_in_state() - LEAVES_AFTER
    if t < 0 then return end
    if me.next == 0 then
      me.next = 1
      me:sound("SAR_EN_NECRM_WARP")
    end
    me:opacity(math.max(0, 100 * (1 - t / GOES_FOR)))
    if t >= GOES_FOR then return "away" end
  end,
}

enemy.states.away = {
  on_enter = function(me)
    me:stop()
    me:hide()
    me:harmless(true)                                -- until he is to be seen again
    me.pause = AWAY_FOR
  end,
  each_frame = function(me)
    -- (nobody left alive, or you are in another room: he stays away until you are back)
    if me:time_in_state() >= me.pause and me:has_player() and me:room("player") == me:room("home") then return "arrives" end
  end,
}

enemy.states.arrives = {                             -- on the floor beside you, never on you
  on_enter = function(me)
    me:teleport_home()                               -- (from there: how far his room goes)
    local off = (me:chance(50) and 1 or -1) * me:random(NOT_ON_YOU, BESIDE)
    if not in_room(me, me:dx("player") + off) then off = -off end              -- no room on that side: the other one
    local x = me:dx("player") + off
    me:teleport(math.max(me:room_left() + EDGE, math.min(me:room_right() - EDGE, x)), feet(me))
    me.pause = 0
  end,
  each_frame = function(me)
    me.pause = me.pause + 1
    if me.pause < 2 then return end                  -- (a frame later: is there a wall between you?)
    return me:sees_player() and "back" or "elsewhere"
  end,
}

enemy.states.elsewhere = function(me)
  return me:has_player() and me:room("player") == me:room("home") and "arrives" or "away"
end

enemy.states.back = {
  on_enter = function(me)
    me:opacity(0)
    me:show()
    me:face("player")
    show(me, "stand")
    me:sound("SAR_EN_NECRM_WARP_O")
  end,
  each_frame = function(me)
    me:opacity(math.min(100, 100 * me:time_in_state() / GOES_FOR))
    if me:time_in_state() < GOES_FOR then return end
    me:opacity(100)
    me:harmless(false)
    me.pause = READY_FOR
    return "ready"
  end,
}
