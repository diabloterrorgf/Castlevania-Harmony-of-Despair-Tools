-- Example: art that may load late.
-- A mod's sprite (hod.sprite, declared once while the script loads) is requested with the stage. In a busy stage its
-- file can still be queued for many seconds, and a draw before then shows nothing. The engine logs
--   behaviour-art: art <path> not loaded <n> s into the stage ...   and later   ... found <n> s into the stage
-- in the log. Your script's part: check hod.sprite_ready(sprite) and draw only when it is true, so a late sprite
-- just appears when it turns up, and do not treat "not ready yet" as "missing".

-- (Here a sprite of the game's own files, so that the example works as it is. The art of one of your items:
--  hod.sprite(hod.data("assets").sprites["<item id>"].path), as in ../csplus_art.)
local ART = hod.sprite("data/opd/skill/rbc/p_rbc08.opd")

hod.on("after_update", function(p, dt)
  if not p.alive or not hod.sprite_ready(ART) then return end   -- not there yet: try again next update
  hod.draw(ART, 0, p.x, p.y - 40, {relative = "after_body"})      -- frame 0 above the player
end)
