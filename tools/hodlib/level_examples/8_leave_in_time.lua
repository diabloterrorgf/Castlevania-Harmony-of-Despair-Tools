-- Leave in time
-- Who walks into a place sees a number count down from 10, and is hurt every second once it is at 0.
-- Change the place (left, top, right, bottom in pixels), the seconds and the damage.
local LEFT, TOP, RIGHT, BOTTOM = 600, 300, 1100, 600
local SECONDS, DAMAGE = 10, 30
local left = nil                                       -- the seconds left; nil outside the place

local function me()                                    -- this machine's own player, when it stands in the place
  for _, p in ipairs(hod.players()) do
    local x, y = p.feet_x, p.feet_y
    if p.is_local and p.alive and x and y and x > LEFT and x < RIGHT and y > TOP and y < BOTTOM then return p end
  end
end

hod.every(1, function()
  local p = me()
  if not p then
    left = nil
  elseif not left then
    left = SECONDS
  elseif left > 0 then
    left = left - 1
  else
    hod.hurt_self(p, DAMAGE)                           -- never below 1 HP; add {lethal = true} to let it kill
  end
end)

hod.on("frame", function()
  if left and hod.overlay.ready() then
    hod.overlay.text(620, 120, tostring(left), { size = 4, space = "screen", outline = true })
  end
end)
