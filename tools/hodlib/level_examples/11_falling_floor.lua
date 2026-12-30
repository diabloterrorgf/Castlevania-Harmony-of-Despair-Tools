-- A floor that falls away
-- Somebody steps on a bridge, and it falls apart piece by piece behind them. After ten seconds it is back.
-- Change the bridge (left, top, right, bottom in pixels, as the Level Editor shows them).
local LEFT, TOP, RIGHT, BOTTOM = 640, 480, 960, 496
local PIECE = 32                                       -- so wide is a piece: two blocks
local gone = false

local function on_it()
  for _, p in ipairs(hod.players()) do
    local x, y = p.feet_x, p.feet_y
    if p.alive and x and y and x > LEFT and x < RIGHT and y > TOP - 24 and y <= TOP + 8 then return true end
  end
end

hod.every(0.1, function()
  if gone or not on_it() then return end
  -- online every PC counts along, but only the host's calls change blocks: when the host leaves, the next one goes on
  gone = true
  local n = 0
  for x = LEFT, RIGHT - 1, PIECE do
    n = n + 1
    hod.after(0.6 + n * 0.25, function()
      hod.clear_blocks(x, TOP, math.min(x + PIECE, RIGHT), BOTTOM)
    end)
  end
  hod.after(10 + n * 0.25, function()
    hod.restore_blocks(LEFT, TOP, RIGHT, BOTTOM)
    gone = false
  end)
end)
