-- Game-sense test mod (setup "keep_alive" in a kit): keeps this machine's players alive. Test-only: never shipped.
--
-- Hit checks in Game-sense see a hit as the player's HP dropping, so damage still lands:
--   - a hit that would kill is cut to leave 1 HP (at 1 HP or less the hit is cancelled: no damage, no reaction);
--   - every EVERY_S seconds a hurt player is healed back to max with the game's own heal (hod.heal).
-- Log lines (the proxy log), counted by Game-sense after the launch: "keep_alive on", "keep_alive heal",
-- "keep_alive saved".

local EVERY_S = 2   -- (Game-sense writes this line from setup.keep_alive.every_s)
local EVERY = math.max(1, math.floor(EVERY_S * 60 + 0.5))   -- ticks between heal passes
local ticks = 0

hod.log("info", string.format("keep_alive on: heal every %d ticks", EVERY))

hod.on("stage_start", function() ticks = 0 end)

hod.on("tick", function()
  ticks = ticks + 1
  if ticks % EVERY ~= 0 then return end
  for _, p in ipairs(hod.players()) do
    local hp, max = p.hp, p.hp_max
    if p.is_local and p.alive ~= false and hp and max and hp < max then
      local add = math.ceil(max - hp)
      if hod.heal(p, add) ~= false then
        hod.log("info", string.format("keep_alive heal +%d (%d of %d)", add, math.floor(hp), math.floor(max)))
      end
    end
  end
end)

-- (order: last in the chain, so another mod's scale-up can't turn the capped hit back into a kill)
hod.on("hurt", function(target, source, amount)
  if not target.is_local then return end      -- (enemies and other machines' players)
  local hp = target.hp
  if not hp or not amount or amount < hp then return end
  if hp > 1 then
    hod.log("info", string.format("keep_alive saved: hit %d cut to %d (hp %d)", math.floor(amount),
                                  math.floor(hp - 1), math.floor(hp)))
    return {amount = hp - 1}
  end
  hod.log("info", string.format("keep_alive saved: hit %d cancelled (hp %s)", math.floor(amount), tostring(hp)))
  return {cancel = true}
end, {order = 1000})
