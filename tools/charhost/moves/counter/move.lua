-- counter: X soon after taking a hit (within `window` seconds). A quick lunge with an attack box in front,
-- untouchable while it lasts. Works from the ground or the air (an air state; it ends in the game's fall when not on
-- the floor). The hit that opens the window is the runner's: any hit the moves didn't cancel.
return function(M)
  local P = M.params
  local ID = "mv-counter"
  return {
    spawn = function(p, v) v.counter_window = P.window end,
    states = {{
      id = ID, motion = M.motion("strike"), air = true,
      enter = function(p)
        local v = hod.vars(p)
        v.hurt_t = nil   -- (one counter per hit)
        v.counter = {t = 0, dir = M.facing(p)}
        M.vy(p, 0)
      end,
      update = function(p, dt)
        local k = hod.vars(p).counter
        if not k then hod.set_state(p, M.FALL) return end
        k.t = k.t + M.dt(dt)
        if k.t >= P.seconds then
          M.vx(p, 0)
          hod.set_state(p, M.landed(p) and M.IDLE or M.FALL)
          return
        end
        M.vx(p, k.dir * M.walk(p) * P.lunge)
        M.vy(p, 0)
        M.hit(p, k.dir, {ahead = 18, up = 0, hw = 22, hh = 22, power = M.power(p, P.power), ["repeat"] = P.seconds})
      end,
      exit = function(p)
        M.vx(p, 0)
        hod.vars(p).counter = nil
      end,
    }},
    hurt = function(p, v, amount)
      if v.counter then return {amount = 0, cancel = true} end
      return nil
    end,
  }
end
