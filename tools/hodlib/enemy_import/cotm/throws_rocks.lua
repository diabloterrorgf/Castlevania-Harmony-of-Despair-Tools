-- It throws three rocks, one after the other, each a bit shorter than the last.
local ROCKS = {{FAST_1, RISE_1}, {FAST_2, RISE_2}, {FAST_3, RISE_3}}

enemy.states.attack = {
  on_enter = function(me)
    me:play("throw")
    me.made = 0
    me.throws = 1
  end,
  each_frame = function(me)
    local t = me:time_in_state()
    if me.throws < #ROCKS and t >= me.throws * THROW_FOR then
      me.throws = me.throws + 1
      me:play("throw")
    end
    local rock = ROCKS[me.made + 1]
    if rock and t >= me.made * THROW_FOR + THROW_AFTER then
      me.made = me.made + 1
      local fast, rise = rock[1], rock[2]
      me:shoot("rock", {speed = math.sqrt(fast * fast + rise * rise), angle = math.deg(math.atan(rise, fast)), x = HAND_X, y = HAND_Y})
    end
    if t >= #ROCKS * THROW_FOR then return "march" end
  end,
}
