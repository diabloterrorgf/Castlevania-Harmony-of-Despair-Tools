-- dodge_roll: RB on the ground. A roll forward (or back with `back`), untouchable for the first `guard` seconds: the
-- runner's hurt chain answers {amount = 0, cancel = true} for hits in that window (no damage, no hit reaction).
return function(M)
  local P = M.params
  local ID = "mv-dodge-roll"
  return {
    states = {{
      id = ID, motion = M.motion("roll"),
      enter = function(p)
        local dir = M.facing(p) * (P.back and -1 or 1)
        hod.vars(p).roll = {t = 0, dir = dir}
        M.vx(p, dir * M.walk(p) * P.speed)
      end,
      update = function(p, dt)
        local k = hod.vars(p).roll
        if not k then hod.set_state(p, M.IDLE) return end
        k.t = k.t + M.dt(dt)
        if k.t >= P.seconds then
          M.vx(p, 0)
          hod.set_state(p, M.IDLE)
          return
        end
        local speed = M.walk(p) * P.speed * (1 - 0.5 * k.t / P.seconds)
        M.vx(p, k.dir * math.min(math.abs(M.get_vx(p)) + 1, speed))
      end,
      exit = function(p)
        M.vx(p, 0)
        hod.vars(p).roll = nil
      end,
    }},
    hurt = function(p, v, amount)
      local k = v.roll
      if k and k.t < P.guard then return {amount = 0, cancel = true} end
      return nil
    end,
  }
end
