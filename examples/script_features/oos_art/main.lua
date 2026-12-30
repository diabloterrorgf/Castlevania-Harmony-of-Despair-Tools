-- Example: a sprite made from the player's own copy of another game, shown by a script (hodmod.json: "art" makes it,
-- the ring "ring" carries it). While a player wears the ring, Desmond's upper body (all that this sheet holds) hovers beside them.
-- To use it for something else keep the two lines that find the sprite, and draw it where you need it.

local RING = hod.item("ring")   -- the mod's item (its "id" in hodmod.json), compared with ==
local ART = hod.sprite(hod.data("assets").sprites["ring"].path)   -- the art of the item "ring"
local FRAMES, SECONDS = 4, 0.15   -- how many frames the recipe makes (its "frames" list), and how long each stays
local LOOKS_LEFT = false   -- how the other game drew it: true when its figures look left
local AT_FEET = true   -- where the frames' own point is: true between the feet, false in the middle (the recipe's "origin")

local BANK = hod.data("assets").sounds["sound"]   -- the bank of "sounds" in hodmod.json
hod.sound_bank(BANK.xsb, BANK.xwb)
local CUE = "VX_OOSTHEME_01"

local function wearing(p)
  for slot = 0, 14 do
    if hod.get(p, "equip." .. slot) == RING then return true end
  end
  return false
end

local age = {}   -- player index -> seconds the ring has been on
local played = {}   -- player index -> the sound has been heard

hod.on("stage_start", function() age, played = {}, {} end)

hod.on("after_update", function(p, dt)
  local key = p.index
  if not p.alive or not wearing(p) then age[key], played[key] = nil, nil return end
  -- once a stage. The bank loads with the stage: until it is there hod.sound answers false, so ask again
  if not played[key] then played[key] = hod.sound(CUE, p.x, p.y) end
  age[key] = (age[key] or 0) + dt
  if not hod.sprite_ready(ART) then return end   -- art loads with the stage: not there yet, try again next update
  local frame = math.floor(age[key] / SECONDS) % FRAMES
  local y = AT_FEET and p.feet_y or p.y   -- (p.y is the middle of the player's body)
  hod.draw(ART, frame, p.x - 40 * p.facing, y, {relative = "before_body", flip = (p.facing < 0) ~= LOOKS_LEFT})
end)
