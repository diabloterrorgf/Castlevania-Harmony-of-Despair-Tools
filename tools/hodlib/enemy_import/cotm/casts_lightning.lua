-- Three clouds gather above you, in one of three ways; lightning strikes out of all of them at once
local function cloud(me, k)                          -- where the k-th is, from the demon: ahead, down
  local n = 2 * (3 * (me.way - 1) + k)
  return me.over + CLOUD_AT[n - 1] * me.side, me.under - FLOOR + CLOUD_AT[n]
end

spells = {function(me, k, wait)
  if k == 1 then                                     -- over where you are now: get away from there
    me.way, me.over, me.under = me:random_int(1, 3), ahead_of_you(me), your_feet(me)
    if me:dx("player") ~= 0 then me.side = me:facing_player() == (me:dx("player") > 0) and 1 or -1 end    -- it looks to the right or to the left
  end
  local x, y = cloud(me, k)
  if in_reach(x, y) then me:shoot_later("charge", wait - CLOUD_ENDS, {x = x, y = y}) end
end}

let_go = function(me)
  for k = 1, 3 do
    local x, y = cloud(me, k)
    if in_reach(x, y) then me:shoot("bolt", {speed = 0, x = x, y = y}) end
  end
end
