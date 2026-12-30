-- Beat 20 enemies
-- When 20 enemies are beaten, whoever beats them, the boss chest appears; opening it ends the stage. The number left stands at the top.
-- Place a boss chest in the level (without one the stage doesn't end); a boss isn't needed. Change the number.
local GOAL = 20
local beaten = 0

hod.on("death", function(e)                            -- every machine counts, so every machine clears the stage
  local info = hod.enemy_info and hod.enemy_info(e)
  if info and info.object then return end               -- (a barrel is no enemy)
  beaten = beaten + 1
  if beaten == GOAL then
    hod.after(3, hod.clear_stage)
  end
end, { filter = { kind = "enemy" } })

hod.on("frame", function()
  if beaten < GOAL and hod.overlay.ready() then
    hod.overlay.text(560, 60, "Left: " .. (GOAL - beaten), { size = 2, space = "screen", outline = true })
  end
end)
