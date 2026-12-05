-- slide: Down + Jump on the ground. A burst of speed that slows to a stop, low to the ground (the hurt box comes from
-- the chosen animation's frames, so pick a crouch-height one), with an optional hit at the feet.
return function(M)
  local P = M.params
  local ID = "mv-slide"
  return {states = {{
    id = ID, motion = M.motion("slide"),
    enter = function(p)
      hod.vars(p).slide = {t = 0, dir = M.facing(p)}
      M.vy(p, 0)   -- (a late Down: the native jump began a read earlier)
      M.vx(p, M.facing(p) * M.walk(p) * P.speed)
    end,
    update = function(p, dt)
      local k = hod.vars(p).slide
      if not k then hod.set_state(p, M.IDLE) return end
      dt = M.dt(dt)
      k.t = k.t + dt
      if k.t >= P.seconds then
        M.vx(p, 0)
        hod.set_state(p, M.IDLE)
        return
      end
      local start = M.walk(p) * P.speed
      M.vx(p, k.dir * math.min(math.abs(M.get_vx(p)), start * (1 - k.t / P.seconds)))   -- (linear slow-down; walls keep 0)
      if P.power > 0 then
        M.hit(p, k.dir, {ahead = 16, up = 10, feet = true, hw = 16, hh = 10, power = M.power(p, P.power), ["repeat"] = P.seconds})
      end
    end,
    exit = function(p)
      M.vx(p, 0)
      hod.vars(p).slide = nil
    end,
  }}}
end
