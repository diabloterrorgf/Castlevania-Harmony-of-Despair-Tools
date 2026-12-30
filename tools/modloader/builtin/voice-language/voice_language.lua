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

-- The "modchars" row has no tags of its own: on OpenHoD the game lists its mod characters with their voice tags
-- (hod.mod_characters(), T-recomp-fork-uuid-char-seatless T-10: "C<8 hex>" from each character's UUID). A HoD proxy has
-- no such call: the row does nothing there (its seat rows "host12".."host15" cover its mod characters). A character's own
-- sound bank (its select voice, extra lines: "VX_K<8 hex>") has a tag the game doesn't list: the Mod Loader gives those
-- (data "mod-voices"); one that is also a row's of its own stays that row's.
local function row_tags(row)
  if row.option ~= "modchars" or type(hod.mod_characters) ~= "function" then return row.tags or {} end
  local tags = {}
  for _, c in ipairs(hod.mod_characters() or {}) do
    if type(c.voice) == "string" and c.voice ~= "" then tags[#tags + 1] = c.voice end
  end
  local named = {}
  for _, r in ipairs(ROWS) do
    for _, t in ipairs(r.tags or {}) do named[t] = true end
  end
  for _, t in ipairs((hod.data("mod-voices") or {}).tags or {}) do
    if not named[t] then tags[#tags + 1] = t end
  end
  return tags
end

local set = 0
for _, row in ipairs(ROWS) do
  local lang = OPT[row.option] or "game"
  if lang ~= "en" and lang ~= "ja" then lang = "game" end
  for _, tag in ipairs(row_tags(row)) do
    hod.voice_language(tag, lang)
  end
  if lang ~= "game" then set = set + 1 end
end
hod.log("info", "Voice language: " .. set .. " of " .. #ROWS .. " choices differ from the game's setting")
