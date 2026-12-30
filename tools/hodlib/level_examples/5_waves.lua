-- Waves
-- Three waves of enemies. The next one comes three seconds after the last enemy of a wave is beaten.
-- Each line of WAVES is a wave: the enemy, how many, and where (pixels). Every enemy named there needs its own @spawn line.
--@spawn zombi
--@spawn ya_skl
local WAVES = {
  { "zombi", 3, 800, 400 },
  { "ya_skl", 3, 800, 400 },
  { "zombi", 6, 800, 400 },
}
local wave, tickets, waiting = 0, {}, true

local function next_wave()
  wave = wave + 1
  local w = WAVES[wave]
  if not w then return end                             -- all beaten: nothing more comes
  tickets, waiting = {}, false
  for i = 1, w[2] do
    tickets[i] = hod.spawn_enemy(w[1], w[3] + (i - 1) * 40, w[4])   -- side by side
  end
end

local function one_left()
  for _, t in pairs(tickets) do
    local e = hod.spawned(t)                           -- nil: not there yet, false: it couldn't come or is gone
    if e == nil or (e and e.alive) then return true end
  end
  return false
end

hod.every(0.5, function()
  if waiting or wave > #WAVES or not hod.is_host() or one_left() then return end
  waiting = true
  hod.after(3, next_wave)
end)

hod.on("stage_start", function()
  if hod.is_host() then hod.after(5, next_wave) end    -- the first one after five seconds
end)
