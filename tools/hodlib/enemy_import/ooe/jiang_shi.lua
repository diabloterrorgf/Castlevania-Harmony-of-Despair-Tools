-- Comes out of the dark stiff as a board, hops at you with outstretched arms, sends out an orb that drifts after you, and calls small ones out of the ground
-- He turns slowly and only after a hop: get behind him, and hit him while he makes the orb. The orb follows you for a while: outrun it, no blow stops it.
local enemy = hod.enemy("enemy")

enemy.values = {side = -1, clock = 0, orb_at = 0, spell_at = 1, row = 0, landed = 0, poses = "", bumped = false}
enemy.first = "hidden"

local TICK = 1 / 60
local IN_THE_AIR = 2 * HOP_SPEED / FALL              -- how long a hop on level ground lasts
local GIVES_WAY = 0.05                               -- if the floor isn't there by then, he falls on, past an edge

local function faces(me)                             -- he stands still and looks to his side: 1 right, -1 left
  me:stop()
  me:face(me.side > 0 and "right" or "left")
end

-- What he does next. He turns when you got behind him. Magic that is ready goes first, and of two the one that has been ready longer. Else he hops, one to four times in a row
local function chooses(me)
  if me.bumped or me:dx("player") * me.side < 0 then return "turn" end
  if me.row > 0 then return "hop" end
  local orb, spell = me.clock - me.orb_at, me.clock - me.spell_at
  if spell >= 0 and spell > orb and me:let_go_alive("small") < AT_ONCE then return "spell" end
  if orb >= 0 then return "orb" end
  if me:chance(BREATHES) then return "breathe" end
  me.row = me:random_int(HOPS_LEAST, HOPS_MOST)
  return "hop"
end

local function ends(me, follows)                     -- a state is over: his clock goes on by it (it goes with him to the other PCs)
  me.clock = me.clock + me:time_in_state() + TICK
  return follows or chooses(me)
end

-- He stands in one pose for so long. begins: what he does as it starts; over: what comes after it
local function pose(picture, lasts, begins, over)
  return {
    on_enter = function(me)
      faces(me)
      show(me, picture)
      if begins then begins(me) end
    end,
    each_frame = function(me)
      if me:time_in_state() < lasts - TICK / 2 then return end
      if type(over) == "function" then return over(me) end
      return ends(me, over)
    end,
  }
end

enemy.states.hidden = {
  on_enter = function(me)
    me:face("player")
    local x = me:dx("player")
    if x ~= 0 then me.side = x > 0 and 1 or -1 end
    me:hide()
    me:harmless(true)                                -- (until he moves)
    show(me, "stiff")
  end,
  each_frame = function(me)
    if me:time_in_state() >= HIDDEN_FOR then return "stiff" end
  end,
}

enemy.states.stiff = pose("stiff", STIFF_FOR, function(me) me:show() end, "wakes")
enemy.states.wakes = pose("wakes", WAKES_FOR, nil, function(me)
  me.row = me:random_int(HOPS_LEAST, HOPS_MOST)
  return "hop"
end)

enemy.states.breathe = pose("breathe", BREATHE_FOR)
enemy.states.turn = pose("turn", TURN_FOR, nil, function(me)
  me.side, me.row, me.bumped = -me.side, 0, false    -- (he faces that way with the next picture)
  return ends(me)
end)

enemy.states.hop = {                                 -- one hop: he crouches, flies, lands and straightens up
  on_enter = function(me)
    faces(me)
    me:harmless(false)
    me.landed, me.poses = 0, ""
  end,
  each_frame = function(me)
    local t = me:time_in_state()
    local air = t - CROUCH_FOR + TICK / 2            -- so long ago he left the ground
    local rise = HOP_SPEED - FALL * air
    if air >= 0 and me.landed == 0 then
      local late = air - IN_THE_AIR
      if rise < 0 and me:on_ground() then
        me:gravity(true)
        me:stop()
        me.landed = (late > 0 and late < GIVES_WAY) and t - late or t
      else
        me:gravity(false)                            -- he falls as in his own game
        local wall = me:wall_ahead()
        if wall then me.bumped = true end
        me:velocity((wall or late > 0 and late < GIVES_WAY) and 0 or me.side * AHEAD_SPEED, -rise)
      end
    end
    local since = me.landed > 0 and t - me.landed or 0
    if since >= LAND_FOR + STRAIGHTEN_FOR - TICK / 2 then
      me.row = me.row - 1
      return ends(me)
    end
    local picture = air < 0 and "crouch" or me.landed == 0 and "hop" or since < LAND_FOR and "land" or "straighten"
    if picture ~= me.poses then
      me.poses = picture
      show(me, picture)
    end
  end,
}

-- The orb: he gets ready, draws it out of the air in front of him, and holds out his arms while it comes for you
enemy.states.orb = pose("ready", READY_FOR, nil, "draws")
enemy.states.draws = pose("draws", ORB_FORMS, function(me)
  local up = math.deg(math.atan(ORB_RISES, DASH_SPEED * DASH_FOR / 2))         -- it darts ahead and a little up
  me:shoot_later("orb", ORB_FORMS + ORB_HANGS, {speed = DASH_SPEED, angle = up, x = ORB_X, y = -ORB_UP})
end, "sends")
enemy.states.sends = pose("sends", SENDS_FOR + HOLDS_FOR, function(me) me:sound("SAR_EN_KYONS_SHOT") end, "lowers")
enemy.states.lowers = pose("lowers", LOWERS_FOR, nil, function(me)
  me.orb_at = me.clock + me:time_in_state() + me:random(ORB_LEAST, ORB_MOST)
  return ends(me)
end)

-- The spell: he draws a sign with raised hands, then small ones come out of the ground beside him, one after the other
enemy.states.spell = pose("casts", CASTS_FOR, function(me) me:sound("SAR_PL_G_START") end, function(me)
  me.row = CALLS                                     -- (he hops no row now: so many are still to come)
  return ends(me, "calls")
end)

enemy.states.calls = {
  on_enter = function(me)
    me.row = me.row - 1
    local far = me:random(BESIDE_LEAST, BESIDE_MOST)
    local right, left = me:room_right() - EDGE >= far, me:room_left() + EDGE <= -far                -- is there room for one?
    if not (right or left) then return end
    if right and left then right = me:chance(50) end
    if me:let_go("small", {x = (right and far or -far) * me.side, y = 0}) then me:sound("SAR_EN_KYONS_SON") end
  end,
  each_frame = function(me)
    local last = me.row <= 0
    if me:time_in_state() < (last and 0.03 or CALLS_EVERY - TICK) then return end
    if not last then return ends(me, "calls") end
    me.spell_at = me.clock + me:time_in_state() + me:random(SPELL_LEAST, SPELL_MOST)
    return ends(me)
  end,
}
