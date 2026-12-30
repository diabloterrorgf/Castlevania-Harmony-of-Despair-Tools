-- Jump Boots (Enhanced Level Editor Features): a pickup a level places with setItem. Touching it doubles the player's
-- jump height for 10 seconds (user 2026-11-30: "only lasts 10 seconds for now"; SECONDS below), with an aura.
--
-- The item is a consumable of the mod (format 2, OPENHOD_FORMAT2_STAGE_KEYS.md section 6): the script runs as api 2,
-- so it names the item by its id ("jump-boots" in hodmod.json), never by a number. It works like HoD's sweets and food: touching it in the stage uses
-- it at once (user 2026-11-30: "instantly used"); it never goes into the inventory and never needs the item button. A consumable lying in a stage is
-- eaten on touch by the game itself (docs/research/ITEM_EVENTS_RE.md §3.2); this script answers the `pickup` event for
-- it with the boost and "handled", which skips the game's give, so nothing lands in the inventory whatever the source
-- (a pair from a chest included). The owner picks it up, so the buff is the owner's own; a second pair while the
-- first is on is eaten and restarts the 10 seconds (one modifier, refreshed; the aura counts down anew). The `item_use` handler is only a safety net for a pair that reached the
-- inventory anyway (the game's own pickup path with no `pickup` answer, e.g. a busy lock): it boosts and uses one
-- up, and refreshes the boost the same way.
-- (The chest -> inventory -> item button path itself is kept for future items: tools/modloader/builtin/
-- inventory-example/inventory_item.lua, docs/start_here/MODLOADER_DLC_START_HERE.md.)
-- Needs from OpenHoD's script engine (api 2): the `pickup` and `item_use` events (ITEM_EVENTS_RE.md §5) and the "jump" modifier stat.

assert(hod.item("jump-boots"), "items: jump-boots, the mod's consumable")
local MINE = {item = "jump-boots"}   -- (api 2: the item by name; a typo raises)
local SCALE = math.sqrt(2) -- jump height x2: "jump" scales the take-off speed, and the height goes with its square
local SECONDS = 10        -- how long the boost lasts (the modifier ends itself; stage_end withdraws it early)

local boosted = {}         -- player handle -> {modifier handle, now it ends, aura phase}, this stage

local now = 0              -- seconds this start: the engine has no in-script clock (no hod.time), so the global tick adds up dt
hod.on("tick", function(p, dt)
  if p == nil then now = now + dt end   -- (the global tick has no player; the per-player ones are skipped)
end)

local function boost(p)
  local b = boosted[p]
  if b and now < b[2] then hod.withdraw(b[1]) end   -- still on: a new pair restarts the 10 s (one modifier, refreshed, never stacked)
  boosted[p] = {hod.modifier{player = p, stat = "jump", scale = SCALE, seconds = SECONDS}, now + SECONDS}   -- (a fresh aura count: no phase)
  return true
end

hod.on("pickup", function(p, e)
  boost(p)          -- (eaten at once, like a sweet: handled skips the game's give, so nothing goes to the inventory)
  return "handled"
end, {filter = MINE})

hod.on("item_use", function(p, e)
  if e.how == "pickup" then   -- (safety net: an instant pickup the `pickup` handler did not answer)
    boost(p)
    return "handled"
  end
  return boost(p) and "handled" or "refuse"
end, {filter = MINE, result = "refuse", miss = "refuse"})

-- The aura (user 2026-11-30, "palette pulse"): while the boost lasts, the player's body flashes between its own palette and
-- PALETTE (blue-ish), and the flashing gets faster the closer the boost is to its end ("speeds up until it goes away").
-- Only the engine's generic hod.body_override (a palette swap of the body; no compiled code for this mod). Which palette
-- number looks right is a guess to tune in game (the costume palettes, 0-255); a failed call is ignored (pcall) so it can't
-- turn the whole mod off.
local PALETTE = 1
local function flash(p, on)
  pcall(hod.body_override, p, on and {palette = PALETTE} or nil)   -- (nil: the body as the game draws it)
end

hod.on("frame", function(p, dt)
  local b = boosted[p]
  if not b then return end
  local left = b[2] - now
  if left <= 0 then
    boosted[p] = nil
    flash(p, false)
    return
  end
  b[3] = (b[3] or 0) + (1.5 + (SECONDS - left) * 0.9) * dt   -- flashes a second: 1.5 at first, ~10 at the end
  flash(p, b[3] % 1 < 0.5)
end, {filter = {player = true}})

hod.on("stage_start", function()   -- (a stage can end without stage_end: the engine drops its modifiers anyway)
  boosted = {}
end)

hod.on("stage_end", function()
  for p, b in pairs(boosted) do
    flash(p, false)
    hod.withdraw(b[1])
  end
  boosted = {}
end)
