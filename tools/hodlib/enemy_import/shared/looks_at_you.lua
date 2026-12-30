

-- It looks at you from the start, whatever side it was placed to look to: its own game turns it as it makes it ("turns_to_you" in the book; behind begins.lua)
do
  local name = enemy.first
  local state = enemy.states[name]
  local frame = type(state) == "table" and state.each_frame or state
  local function looks(me)
    if not me.waits_over and me:has_player() then me:face("player") end      -- (as long as it waits, and as the wait ends: its first state then begins that way, on every PC)
    return frame(me)
  end
  if type(state) == "table" then state.each_frame = looks else enemy.states[name] = looks end
end
