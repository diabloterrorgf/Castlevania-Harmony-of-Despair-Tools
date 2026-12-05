-- Example: looking inside a script mod (Behaviour API follow-up B). Needs a HoD proxy and tools newer than
-- 0.7.3-SUPERALPHA. Turn the mod's Debug option on in the Mod Loader and open Mod log... while the game runs.
--
--   hod.debug.fields(p)      every field hod.get can read on p now, its value and whether hod.set may write it
--   hod.debug.hooks(base)    a character module's fingerprinted functions on this build: ok / missing / unchecked
--   hod.debug.stats()        per handler: calls, instructions (last / max / total), CPU ms; memory, limits, queues
--   hod.debug.mark(name) ... hod.debug.measure(name)   (debug) instructions and CPU between two points of a handler;
--                            min / avg / max go into the log at each stage end ("measure <name>: ...")
--   hod.debug.net(true)      (debug) every net message this mod sends or receives on this machine goes into the log
-- fields, hooks and stats work off debug mode too; mark, measure and net do nothing there (false / nil), so the calls
-- can stay in a shipped mod. In debug mode each stage end also logs one "stats:" line with the costliest handlers.
--
-- Offline (no game): python tools/hodtools.py test examples/script_features/debug_inspect -v
-- runs tests/inspect.json; -v prints the log and each handler's stats.

local JUMP = 0x10
local listed = false

hod.debug.net(true)   -- (debug mode: the sends and receives below are logged; off debug mode a no-op)

hod.on("stage_start", function() listed = false end)

-- The first update of each stage: the player's fields and one module's hooks, into the log
hod.on("frame", function(p)
  if listed then return end
  listed = true
  for _, f in ipairs(hod.debug.fields(p)) do
    if f.value ~= nil then
      hod.log("debug", string.format("field %s = %s%s", f.name, tostring(f.value), f.writable and " (writable)" or ""))
    end
  end
  local hk = hod.debug.hooks("dllCharlotte.dll")   -- (also "host:charlotte"; hod.debug.hooks() lists every base)
  for _, e in ipairs(hk.entries) do
    hod.log("debug", string.format("hook %s %s: %s (%s)", hk.base, e.name, e.status, hk.module))
  end
end, {filter = {player = true}})

-- A Jump press: a net message to every machine (each logs it with hod.debug.net), and a measured piece of work
hod.on("input", function(p, held, pressed)
  if (pressed & JUMP) == 0 then return end
  hod.debug.mark("sum")
  local s = 0
  for i = 1, 200 do s = s + i * i end
  local instr = hod.debug.measure("sum")   -- (nil off debug mode)
  if instr then hod.log("debug", "the sum took " .. instr .. " instructions") end
  hod.net.send(p, "ping", s % 65536)
end)

hod.net.on("ping", function(sender, value)
  hod.log("info", "ping " .. value .. " from player " .. sender.index)
end)

-- At the stage's end: the costliest handler so far
hod.on("stage_end", function()
  local top
  for _, h in ipairs(hod.debug.stats().handlers) do
    if not top or h.max > top.max then top = h end
  end
  if top then hod.log("info", string.format("costliest handler: %s, %d instructions at most", top.name, top.max)) end
end)
