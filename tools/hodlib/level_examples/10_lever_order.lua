-- Levers in the right order
-- Three levers open a door, but only in the right order. A wrong one throws all of them back.
-- In the level: three levers (switch) named "lever 1", "lever 2" and "lever 3", none of them for one use only,
-- and a door (bossDoor or shutterV) named "door".
-- An object gets its name in its settings: Name for the script.
local ORDER = { "lever 2", "lever 1", "lever 3" }
local right = 0                                        -- how many are right so far

hod.on("switched", function(name, on)
  if not on or right >= #ORDER then return end         -- a lever that goes back, or solved already
  if name == ORDER[right + 1] then
    right = right + 1
    if right == #ORDER then hod.switch("door", true) end
  elseif name:find("^lever ") then
    right = 0
    if hod.is_host() then                              -- online, only the host moves things
      hod.after(0.5, function()
        for _, lever in ipairs(ORDER) do hod.switch(lever, false) end
      end)
    end
  end
end)
