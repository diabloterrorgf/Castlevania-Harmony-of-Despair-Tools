-- Rolls on without a stop, wheels its arm round when you are near, and turns only when it has passed you
-- It takes its time to turn: that is your chance. Badly hurt it stops for good and shoots needles ahead: get behind it.
local enemy = hod.enemy("enemy")

enemy.values = {round = 0, sent = 0, puffs = 0, turned = false}
enemy.first = "roll"

local function arm(me, turned)                       -- the blade at the end of its arm hurts, wherever it is (degrees from its rest, low behind it)
  local a = math.rad(45 + turned)
  local x, y = -4 - ARM * math.cos(a), ARM * math.sin(a) - SHOULDER
  me:attack_box(x - 8, y - 8, x + 8, y + 8)
end

enemy.states.roll = {
  on_enter = function(me)
    if me.turned then
      me.turned = false
      me:turn()
      if not me:wall_ahead() and not me:ledge_ahead() then          -- (its axle is not in the middle of it; never into a step)
        me:teleport((me:facing_player() == (me:dx("player") > 0) and 1 or -1) * TURN_SHIFT, 0)
      end
    end
    show(me, "roll")
    me.round, me.puffs = 0, 0
  end,
  each_frame = function(me)
    if me:wall_ahead() or me:ledge_ahead() then return "turn" end
    me:walk_forward(ROLL_SPEED)
    if me:time_in_state() >= (me.puffs + 1) * STEAM_EACH - 0.001 then      -- it lets off steam as long as it rolls
      me.puffs = me.puffs + 1
      me:sound("SAR_EN_TIN_YUGE")
    end
    arm(me, 360 * (1 - me.round / ARM_ROUND))
    if me.round > 0 then                             -- it ends each round of its arm before it does anything else
      me.round = me.round + me:frame_time()
      if me.round < ARM_ROUND then return end
    end
    if not me:facing_player() then return "turn" end
    if me:hp_percent() <= BADLY_HURT then return "open" end
    local x, y = me:dx("player"), me:dy("player") + 20 + SHOULDER
    local near = math.sqrt(x * x + y * y) <= NEAR
    if near then me:sound("SAR_EN_TIN_SWING") end    -- its arm goes round
    -- (the glow behind its blade grows in the first round, from the second on it is there all around)
    if near then show(me, me.round > 0 and "wheel" or "wheel_on") elseif me.round > 0 then show(me, "roll") end
    me.round = near and me:frame_time() or 0
  end,
}

enemy.states.turn = {
  on_enter = function(me) show(me, "turn") end,
  each_frame = function(me)
    local t = me:time_in_state()
    if t < SLOWS_FOR and not me:wall_ahead() and not me:ledge_ahead() then me:walk_forward(ROLL_SPEED * (1 - t / SLOWS_FOR)) else me:stop() end
    if t < TURN_FOR then return end
    me.turned = true                                 -- (it turns as it rolls on)
    return "roll"
  end,
}

enemy.states.open = {                                -- it opens up, and from then on it stands and shoots
  on_enter = function(me)
    me:stop()
    show(me, "open")
  end,
  each_frame = function(me)
    arm(me, 0)
    if me:time_in_state() >= OPEN_FOR then return "shoot" end
  end,
}

enemy.states.shoot = {
  on_enter = function(me)
    show(me, "gun")
    me.sent = 0
  end,
  each_frame = function(me)
    arm(me, 0)
    local t = me:time_in_state()
    if t >= me.sent * NEEDLE_EACH and me.sent < NEEDLES then
      me.sent = me.sent + 1
      if me.sent == NEEDLES then show(me, "spikes") end
      me:shoot("needle", {speed = NEEDLE_SPEED, angle = 0, y = -NEEDLE_Y + me:random_int(0, 1)})
    end
    if t >= SHOOTS_AGAIN then return "shoot" end
  end,
}
