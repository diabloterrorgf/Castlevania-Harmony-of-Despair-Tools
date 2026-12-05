-- Example: the input and trace tools for mod makers (Behaviour API follow-up B). Needs a HoD proxy and tools newer
-- than 0.7.3-SUPERALPHA. Open the Mod Loader's "Mod log..." to see the lines below live.
--
-- What it shows:
--   hod.input.hold_for: the jump-kick input-order fix. Pads can send Down a read after Jump; in the air the game then
--     sees a lone Jump (an air jump) where the player meant Down + Jump (a dive kick). Held back for up to 2 reads,
--     the Jump reaches the game together with Down, or on its own one read later: never lost, never doubled. Only in
--     the air (`when`): a ground jump is never delayed.
--   hod.input.history(p, n): the last reads as the game got them (newest first), here logged when Jump is pressed;
--   hod.input.inject(p, buttons, reads): buttons added to the game's reads (here: nothing, see the comment below);
--   hod.trace{...}: a player's fields logged after each of its updates, for a few seconds after a press.

local JUMP = 0x10                                -- (the pressed bit of Jump, the held bit of Down:
local DOWN = 0x8                                 --  CHARLOTTE_DIVE_KICK.md)
local holds = {}                                 -- the hold_for handle per player, made once per stage (a hold
-- also ends when the player's object is made anew mid-stage; this example then has none until the next stage)

hod.on("stage_start", function() holds = {} end)   -- (the engine dropped last stage's holds)

hod.on("after_update", function(p, dt)
  if not p.is_local then return end              -- (input tools work on this machine's players only)
  local key = p.index or 1
  if not holds[key] then
    holds[key] = hod.input.hold_for{player = p, first = "jump", with = "down", window = 2, when = {airborne = true}}
  end

  -- the last 4 reads; when the newest pressed Jump, log them and trace the next second of the jump
  local h = hod.input.history(p, 4)
  if h and h[1] and (h[1].pressed & JUMP) ~= 0 then
    local parts = {}
    for i, r in ipairs(h) do parts[#parts + 1] = string.format("%d:%X/%X", i, r.held, r.pressed) end
    hod.log("info", "jump read; last reads held/pressed: " .. table.concat(parts, " "))
    hod.trace{player = p, fields = {"x", "y", "grounded", "air_jumps_used"}, state = true, ticks = 60}
  end

  -- hod.input.inject(p, DOWN, 1) would hold Down for the next read, as if the pad sent it. Left out here: an example
  -- that pressed buttons by itself would get in the way of playing.
end)
