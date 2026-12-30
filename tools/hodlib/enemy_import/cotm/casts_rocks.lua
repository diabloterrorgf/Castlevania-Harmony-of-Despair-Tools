-- It stays where it is while you are in its reach. The ground cracks beside you, and rocks break out, one after the other, right through your place.
spot = function(me)
  local x = me:dx("player")
  return math.abs(x) <= REACH and 0 or x, me:dy("home")
end

local function can_begin(me, way)                    -- beside you on that side: in the room, and in its reach
  local x = me:dx("player") + way * BESIDE
  return x > me:room_left() and x < me:room_right() and math.abs(x) <= REACH
end

local function rise(me, shot, k)                     -- out of the ground at the k-th place, if that is in the room
  local x, y = me:dx("home") + me.over - me.way * (k - 1) * ROCK_GAP, me:dy("home") + me.under
  if x <= me:room_left() or x >= me:room_right() or not in_reach(x, y) then return end
  me:shoot(shot, {speed = 0, x = x * me.side, y = y})
end

enemy.states.cast = {
  on_enter = function(me)
    me:velocity(0, 0)
    me:play("cast")
    me.made, me.let, me.floats, me.under = 0, false, false, -100000
  end,
  each_frame = function(me)
    local t = me:time_in_state()
    if t < CAST_FOR then
      me.under = math.max(me.under, your_feet(me) - me:dy("home"))      -- the lowest your feet were: the ground, also when you jump
    elseif not me.let then
      me.let = true
      me.way = me:chance(50) and 1 or -1             -- from your right or from your left
      if not can_begin(me, me.way) then me.way = -me.way end
      if not can_begin(me, me.way) then return "hover" end
      me.over = me:dx("player") - me:dx("home") + me.way * BESIDE
      if me:dx("player") ~= 0 then me.side = me:facing_player() == (me:dx("player") > 0) and 1 or -1 end    -- it looks to the right or to the left
      me:play("let_go")
      rise(me, "ground", 1)
    end
    if t >= CAST_FOR + LET_GO_FOR then
      if not me.floats then
        me.floats = true
        me:play("walk")
      end
      me:velocity(0, bob(me))
    end
    if me.made > ROCKS then
      me:velocity(0, 0)
      return "hover"
    end
    if t >= CAST_FOR + CRACK_AFTER + me.made * ROCK_EVERY then
      if me.made == 0 then rise(me, "ground 1", 1) else rise(me, "rock", me.made) end
      me.made = me.made + 1
    end
  end,
}
