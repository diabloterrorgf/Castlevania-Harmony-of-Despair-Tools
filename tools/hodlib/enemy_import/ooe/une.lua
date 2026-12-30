-- A bud in the ground that shoots up when you come near, and then sways there
-- It never moves. Strike it from a step away, or jump over it.
local enemy = hod.enemy("enemy")

enemy.values = {grown = false}
enemy.first = "bud"

enemy.states.bud = {
  on_enter = function(me)
    me:stop()
    me:face("player")
    show(me, "bud")
  end,
  each_frame = function(me)
    if math.abs(me:dx("player")) <= WAKES and math.abs(me:dy("player") + 20) <= WAKES_UP then return "sprout" end
  end,
}

enemy.states.sprout = {
  on_enter = function(me) show(me, "sprout") end,
  each_frame = function(me)
    if not me.grown and me:time_in_state() >= SPROUTS_FOR then
      me.grown = true
      show(me, "sway")
    end
  end,
}
