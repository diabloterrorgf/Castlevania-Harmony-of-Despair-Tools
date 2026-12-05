-- Voice language: English or Japanese voices for each character (and boss), in place of the game's one setting.
-- Data: "voices" (voices.json: the rows, each an option of the Mod Loader's page and the voice-name tags it covers:
-- a bank "VX_SOMA", its cues "VX_SOM_..."), "options" (the player's choices: "en", "ja" or "game" per row).
-- Every character row is set, "game" too, so that the "others" row ("*": enemies and the bosses without a row of their
-- own) never reaches a character. Needs a HoD proxy with hod.voice_language (2026-12-05): an older one only logs once.

local ROWS = (hod.data("voices") or {}).rows or {}
local OPT = hod.data("options") or {}

if type(hod.voice_language) ~= "function" then
  hod.log("warn", "Voice language: this HoD proxy has no hod.voice_language: the game's own setting stays")
  return
end

local set = 0
for _, row in ipairs(ROWS) do
  local lang = OPT[row.option] or "game"
  if lang ~= "en" and lang ~= "ja" then lang = "game" end
  for _, tag in ipairs(row.tags or {}) do
    hod.voice_language(tag, lang)
  end
  if lang ~= "game" then set = set + 1 end
end
hod.log("info", "Voice language: " .. set .. " of " .. #ROWS .. " choices differ from the game's setting")
