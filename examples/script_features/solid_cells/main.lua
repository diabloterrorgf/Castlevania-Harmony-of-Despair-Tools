-- Example: a platform made of script-made solid cells.
-- A new press of Y (0x40 in p.held) by this machine's live player makes a 3-cell wide platform below the body that
-- stands 5 s. Every walker (players, enemies, Extended collision) treats the cells as terrain.
--
-- hod.solid_box(owner, x0, y0, x1, y1, ticks) -> n   world pixels, box [x0,x1) x [y0,y1), at most 64 cells, ticks
--   1-3600 stage frames. Only EMPTY 16x16 cells are filled; a cell another owner holds is refused; n = cells held now
--   (0: nothing made). The owner's cells go when the owner (a player, enemy or shot handle) does; nil = the mod.
-- hod.solid_clear(owner [, x0, y0, x1, y1]) -> n     empties this owner's cells (all, or those inside the box).
-- hod.cell(x, y) -> code, script   what the game reads at (x, y), and whether a script made the cell.
-- Cells also go at stage start/end and when the mod is turned off. Caps: 64 cells per mod, 256 in all.
-- Online: nothing is sent. Each machine runs its own scripts; this one acts only on the local player's press.

local BTN = 0x40
local TICKS = 300
local last = {}   -- player index -> held buttons on the last update

hod.on("after_update", function(p, dt)
  local held = p.held or 0
  local pressed = (held & BTN) ~= 0 and ((last[p.index] or 0) & BTN) == 0
  last[p.index] = held
  if not (pressed and p.is_local and p.alive) then return end
  local x0 = math.floor((p.x - 24) / 16) * 16   -- snap the left edge to the 16 px grid: exactly 3 cells wide
  local y0 = math.floor((p.y + 24) / 16) * 16   -- a row a little below the body centre
  local n = hod.solid_box(p, x0, y0, x0 + 48, y0 + 16, TICKS)
  hod.log("info", "solid cells made", n, "script cell?", select(2, hod.cell(x0 + 8, y0 + 8)))
end)
