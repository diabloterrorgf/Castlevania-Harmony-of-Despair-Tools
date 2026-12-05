-- Example: a mod with offline tests, and a recording of the game for a new one (Behaviour API follow-up B). Needs a
-- HoD proxy and tools newer than 0.7.3-SUPERALPHA.
--
-- What the mod does (two small rules, so the tests have something to check):
--   - a second Jump press within 12 ticks of the first reaches the game as Down + Jump (a dive kick in the air);
--   - a hit on this machine's player while under a third of max HP is halved.
--
-- Its tests (tests/*.json beside this file) run with no game:
--     python tools/hodtools.py test examples/script_features/offline_test        (a release: hodtools.exe test ...)
-- Each test loads the mod fresh in the real behaviour engine with a mock player, plays its steps (updates, inputs,
-- hits) and checks the answers, the mod's log lines and its calls. -v prints every step.
--
-- A recording: with Debug on in the Mod Loader, the first input read of each stage starts hod.debug.record (the
-- player's input and hurt events for 10 seconds, with the fields the mod read and the game's answers) into the mod's
-- log. Then
--     python tools/hodtools.py test examples/script_features/offline_test --from-log <the game's hodmods\hodproxy.log>
-- writes tests/recording_<n>.json: the same events played offline, the game's answers expected. Off debug mode
-- hod.debug.record does nothing and returns false, so the call can stay in.

local JUMP, DOWN = 0x10, 0x8
local QUICK = 12                 -- ticks between the two presses
local ticks = 0                  -- the stage's ticks (the global tick event: 60 a second)
local last_jump = nil            -- the tick of the last Jump press
local recording = false

hod.on("stage_start", function() ticks, last_jump, recording = 0, nil, false end)
hod.on("tick", function() ticks = ticks + 1 end)

hod.on("input", function(p, held, pressed)
  if not recording and hod.debug.on() then   -- (from the stage's first read: the test then starts as the stage did)
    recording = hod.debug.record{player = p, events = {"input", "hurt"}, ticks = 600}
  end
  if (pressed & JUMP) == 0 then return end
  local quick = last_jump ~= nil and ticks - last_jump <= QUICK
  last_jump = ticks
  if quick then
    hod.log("info", "quick second Jump: Down + Jump")
    last_jump = nil              -- (a third press starts over)
    return {buttons = held | DOWN, pressed = pressed | DOWN}
  end
end)

hod.on("hurt", function(target, source, amount)
  if not target.is_local then return end      -- (enemies and other machines' players: nil)
  local hp, max = target.hp, target.hp_max
  if hp and max and hp < max / 3 then
    hod.log("info", string.format("low HP (%d of %d): hit %d halved", hp, max, amount))
    return {amount = amount / 2}
  end
end)
