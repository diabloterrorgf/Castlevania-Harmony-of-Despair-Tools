-- ground_pound: Down + X in the air. A short hang, a fast drop straight down, and on landing a wide hit around the
-- feet, then a short recovery. An air state (`air`): the drop is integrated here; landing is the game's floor flag or
-- the floor's push-out under the feet (M.landed). After 2 s without a floor the game's fall takes over.
return function(M)
  local P = M.params
  local ID = "mv-ground-pound"
  return {states = {{
    id = ID, motion = M.motion("pound"), air = true,
    enter = function(p)
      hod.vars(p).pound = {t = 0, phase = "hang", land_t = 0}
      M.vx(p, 0)
      M.vy(p, 0)
    end,
    update = function(p, dt)
      local k = hod.vars(p).pound
      if not k then hod.set_state(p, M.FALL) return end
      dt = M.dt(dt)
      k.t = k.t + dt
      if k.phase == "hang" then
        M.vx(p, 0)
        M.vy(p, 0)
        if k.t >= P.hang then k.phase = "drop" end
      elseif k.phase == "drop" then
        M.vx(p, 0)
        M.vy(p, P.speed)
        if M.landed(p, P.speed) then
          k.phase, k.land_t = "land", 0
          M.vy(p, 0)
          local power = M.power(p, P.power)
          if power then   -- (one wide box around the feet, both sides)
            hod.strike{owner = p, x = p.x, y = M.feet_y(p) - 12, hw = P.width, hh = 12, power = power, key = 0,
                       ["repeat"] = 1.0, life = 4 / 60}
          end
        elseif k.t >= 2.0 then
          hod.set_state(p, M.FALL)
        end
      else   -- "land": the recovery on the floor
        M.vx(p, 0)
        k.land_t = k.land_t + dt
        if k.land_t >= P.recover then hod.set_state(p, M.IDLE) end
      end
    end,
    exit = function(p)
      hod.vars(p).pound = nil
    end,
  }}}
end
