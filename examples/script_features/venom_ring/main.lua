-- Example: a ring that poisons enemies on hit and curses its wearer now and then (spec "Statuses inflicted").
--
-- Enemies: there is no "add a status to an enemy" call. The game poisons an enemy from a hit's status bit, through
-- that enemy's own table (most bosses refuse; some enemies only by chance), on the attacker's machine. So the ring
-- adds the poison bit to its wearer's weapon hits with an attack rule, and the game does the rest (timer, effect,
-- damage).
-- The wearer: hod.add_status runs the game's own add path at the player's drain (this machine's player only), so an
-- immune player (ability 38-40) stays clean. Here: cursed for 3 seconds every 20 seconds while the ring is worn.
--
-- The same pattern as "Equipment moves": check what is worn in after_update (an item already worn when a stage starts
-- sends no "equip" event), forget the handles at stage_start (rules made after the load are stage rules), and
-- withdraw exactly what this script made when the ring comes off.

local RING = hod.item("ring")   -- the mod's item (its "id" in hodmod.json): a value, compared with ==
assert(RING, "items: ring")

local CURSE_EVERY, CURSE_FOR = 20, 3   -- seconds

local function wearing(p)
  for slot = 0, 14 do
    if hod.get(p, "equip." .. slot) == RING then return true end
  end
  return false
end

local made = {}   -- player index -> {rule = the attack rule, t = seconds worn since the last curse}

hod.on("stage_start", function() made = {} end)   -- (the engine dropped last stage's rules)

hod.on("after_update", function(p, dt)
  local key, on = p.index, wearing(p)
  local m = made[key]
  if on and not m then
    m = {rule = hod.attack_rule{player = p, add_elements = {"poison"}}, t = 0}
    made[key] = m
  elseif not on and m then
    hod.withdraw(m.rule)
    made[key] = nil
    return
  end
  if not m then return end
  m.t = m.t + dt
  if m.t >= CURSE_EVERY then
    m.t = 0
    hod.add_status(p, "curse", CURSE_FOR)   -- (false for another machine's player: its own script curses it there)
  end
end)
