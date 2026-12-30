-- A ball of needles that lies on the ground, or floats in the water, and does nothing
-- Don't touch it. A weapon breaks it at a safe distance.
local enemy = hod.enemy("enemy")

enemy.values = {glints = 0, clock = 0, floats = false}
enemy.first = "lie"

enemy.states.lie = {
  on_enter = function(me)
    show(me, "still")
    me.glints = 0
    me.floats = me:in_water()                         -- where it was placed decides: in the water it keeps its place
    if me.floats then me:gravity(false) else me:stop() end
  end,
  each_frame = function(me)
    local dt = me:frame_time()
    if me.floats then                                 -- it rises and sinks a little
      me.clock = me.clock + dt
      me:velocity(0, (me:dy("home") + BOBS * math.sin(2 * math.pi * me.clock / BOBS_FOR)) / dt)
    end
    local before = me.glints
    me.glints = math.max(0, me.glints - dt)
    if me:chance(GLINTS * 60 * dt) then me.glints = me.glints + GLINT_FOR end
    if before <= 0 and me.glints > 0 then show(me, "glint") elseif before > 0 and me.glints <= 0 then show(me, "still") end
  end,
}
