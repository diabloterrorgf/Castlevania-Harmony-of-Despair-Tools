

-- It stays as it was put there until a player comes near: OpenHoD runs every enemy from the stage's start on, its own game only what is on the screen
do
  local name = enemy.first
  local state = enemy.states[name]
  local frame = type(state) == "table" and state.each_frame or state
  local function wait(me)
    if me.waits_over then return frame(me) end
    me:stop()
    if not me.waits_still then
      me.waits_still = true
      me.waits_held = FLIES or me:in_water()
      if me.waits_held then me:gravity(false) end      -- (it may only say so itself in its first state; one that swims stays at its height)
      if WAITS then me:play(WAITS) end               -- (a walker would walk on the spot: one picture of its own instead)
    end
    if not me:was_hit() and (not me:has_player() or math.abs(me:dx("player")) > 300 or math.abs(me:dy("player") + 20) > 200) then return end
    me.waits_over = true
    if me.waits_held then me:gravity(true) end
    if not me:was_hit() then return name end         -- (from its beginning, as if it had been put there now)
    local goes = type(state) == "table" and state.on_enter and state.on_enter(me)      -- (a blow is told in this one frame only: its beginning and its first frame at once)
    return goes or frame(me) or name
  end
  enemy.values.waits_over, enemy.values.waits_still, enemy.values.waits_held = false, false, false
  if type(state) == "table" then state.each_frame = wait else enemy.states[name] = wait end
end
