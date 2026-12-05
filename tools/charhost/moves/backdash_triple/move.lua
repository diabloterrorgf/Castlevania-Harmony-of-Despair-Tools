-- backdash_triple: the native backdash, chained. A backdash press while the backdash (state 6) plays cancels its
-- recovery: the runner sends the player to stand for one read and presses backdash again on the next read, so the
-- game's own backdash starts again (its speed, boxes and sounds). Up to `count` in a row, then a rest before the next
-- one. `distance` scales every backdash (the generic "backdash" modifier, a percent of the native one).
return function(M)
  local P = M.params
  local BD = M.B.backdash
  return {
    spawn = function(p, v)
      v.bd = {n = 0, quiet = 0, rest = 0, again = false, last = nil}
      if P.distance ~= 1 then hod.modifier{player = p, stat = "backdash", scale = P.distance} end
    end,
    input = function(p, s, held, pressed, v)
      local k = v.bd
      if not k then return nil end
      if k.again then   -- (the read after the cancel: the game sees a fresh backdash press in stand)
        k.again = false
        return {buttons = held | BD, pressed = pressed | BD}
      end
      if pressed & BD == 0 then return nil end
      if k.rest > 0 then return {buttons = held & ~BD, pressed = pressed & ~BD} end   -- (resting: the press is dropped)
      if s == 6 and k.n < P.count and hod.set_state(p, M.IDLE) then
        k.again = true
        return {buttons = held & ~BD, pressed = pressed & ~BD}
      end
      return nil
    end,
    after_update = function(p, v, dt)
      local k = v.bd
      if not k then return end
      dt = M.dt(dt)
      local s = hod.get(p, "state")
      if s == 6 and k.last ~= 6 then
        k.n = k.n + 1
        if k.n >= P.count then k.rest = P.rest end
      end
      k.last = s
      if k.rest > 0 then k.rest = math.max(0, k.rest - dt) end
      if s == 6 or k.again then k.quiet = 0 else k.quiet = k.quiet + dt end
      if k.quiet > 0.2 and k.rest == 0 then k.n = 0 end   -- (a pause ends the chain)
    end,
  }
end
