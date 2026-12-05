-- uppercut: Up + X on the ground. A rising attack: the player jumps up (and a little forward) with an attack box
-- above and in front, then the game's own fall state takes over (its gravity, air control and landing). An air state
-- (`air`): the no-floor check would end it at once otherwise. The rise is integrated here (gravity `gravity`).
return function(M)
  local P = M.params
  local ID = "mv-uppercut"
  return {states = {{
    id = ID, motion = M.motion("rise"), air = true,
    enter = function(p)
      local dir = M.facing(p)
      hod.vars(p).upper = {t = 0, dir = dir, vy = -P.rise}
      M.vx(p, dir * M.walk(p) * P.forward)
      M.vy(p, -P.rise)
    end,
    update = function(p, dt)
      local k = hod.vars(p).upper
      if not k then hod.set_state(p, M.FALL) return end
      dt = M.dt(dt)
      k.t = k.t + dt
      k.vy = k.vy + P.gravity * dt
      if k.vy >= 0 or k.t >= 1.0 then   -- (the top of the rise: the native fall from here)
        hod.set_state(p, M.FALL)
        return
      end
      M.vy(p, k.vy)
      M.vx(p, k.dir * M.walk(p) * P.forward)
      M.hit(p, k.dir, {ahead = 10, up = 24, hw = 18, hh = 30, power = M.power(p, P.power), ["repeat"] = 1.0})
    end,
    exit = function(p)
      hod.vars(p).upper = nil
    end,
  }}}
end
