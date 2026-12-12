-- {{title}}: a starter behaviour script (made by hodtools new).
-- The whole API is in luals/hod_api.lua (hover any hod.* call in your editor; spec: docs/research/behaviour_api/).
-- Scripts register handlers with hod.on(event, fn) while they load. Numbers you may want to change live in settings.json.

local S = hod.data("settings")   -- a read-only table made from files/behaviour/settings.json

hod.log("info", S.message)

-- stage_start: a stage begins. Rules made after load (modifiers, overrides) are dropped when a stage ends,
-- so a script that keeps one up makes it again here or in after_update.
hod.on("stage_start", function()
  for _, p in ipairs(hod.players()) do
    hod.heal(p, S.heal_per_stage)   -- the game's own recovery (popup and sync)
  end
  hod.log("info", string.format("%s: stage started, %d player(s)", "{{id}}", #hod.players()))
end)

-- hod.after(seconds, fn) runs fn later; hod.every(seconds, fn) repeats. Neither runs while the game is paused.
hod.after(1, function() hod.log("info", "{{id}}: one second after the load") end)
