-- dash_tackle: a short wind-up, a dash forward with an attack box in front, then a brake (the Nathan host's Tackle,
-- proof-nathan-host/main.lua, made generic). A wall stops the dash (velocity.x is the slide's field). Ground only.
return function(M)
  local P = M.params
  local ID = "mv-dash-tackle"
  return {states = {{
    id = ID, motion = M.motion("dash"),
    enter = function(p)
      local v = hod.vars(p)
      v.dash = {t = 0, dir = M.facing(p), vx = 0}
      M.vx(p, 0)
    end,
    update = function(p, dt)
      local k = hod.vars(p).dash
      if not k then hod.set_state(p, M.IDLE) return end
      dt = M.dt(dt)
      k.t = k.t + dt
      local W, D = P.windup, P.dash
      if k.t >= W + D + P.brake then
        M.vx(p, 0)
        hod.set_state(p, M.IDLE)
        return
      end
      local walk = M.walk(p)
      if k.t < W then
        k.vx = 0
      elseif k.t < W + D then
        k.vx = k.dir * walk * P.speed
        M.hit(p, k.dir, {ahead = 14, up = 0, hw = 18, hh = 22, power = M.power(p, P.power), ["repeat"] = W + D})
      else   -- the brake: from the speed it has now (a wall that stopped it keeps it stopped)
        local speed = math.abs(M.get_vx(p))
        k.vx = k.dir * math.max(0, speed - walk * P.speed / math.max(P.brake, 1 / 60) * dt)
      end
      M.vx(p, k.vx)
    end,
    exit = function(p)
      M.vx(p, 0)
      hod.vars(p).dash = nil
    end,
  }}}
end
