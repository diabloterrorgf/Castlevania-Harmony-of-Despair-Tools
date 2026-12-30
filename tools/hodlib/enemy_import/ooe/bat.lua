-- Hangs asleep until you come near, then flutters straight at you in waves around the height of your head
-- One hit is enough. It only goes one way: duck or jump and it is past, but it turns round far behind you.
local enemy = hod.enemy("enemy")

enemy.values = {side = -1, clock = 0, pause = 0, awake = false}
enemy.first = "sleep"

enemy.states.sleep = {
  on_enter = function(me)
    me:gravity(false)
    me:walls(false)
    show(me, "sleep")
    me:face("player")
  end,
  each_frame = function(me)
    local below = me:dy("player") + 20
    if math.abs(me:dx("player")) <= WAKES and below >= -WAKES_UP and below <= WAKES_DOWN then return "wake" end
  end,
}

enemy.states.wake = {
  on_enter = function(me)
    me.pause = me:random(WAIT_LEAST, WAIT_MOST)
    me.awake = false
  end,
  each_frame = function(me)
    if me:time_in_state() < me.pause then return end
    if not me.awake then
      me.awake = true
      show(me, "wake")
    elseif me:time_in_state() >= me.pause + WAKE_FOR then
      return "fly"
    end
  end,
}

enemy.states.fly = {
  on_enter = function(me)
    show(me, "fly")
    me:face("player")
    me.side = me:dx("player") > 0 and 1 or -1
    me.clock = 0
  end,
  each_frame = function(me)
    me.clock = me.clock + me:frame_time()
    local to_head = (me:dy("player") + 20 - HEAD) / (me:hard_mode() and COMES_HARD or COMES)
    me:velocity(me.side * (me:hard_mode() and FLY_HARD or FLY_SPEED), WAVES * math.sin(2 * math.pi * me.clock / LAP) + to_head)
    if math.abs(me:dx("player")) > FAR_PAST and not me:facing_player() then return "fly" end
  end,
}
