local function way_on(me)                            -- whether it can walk on. At a wall or an edge it turns round; with none to go either way it stands. Second answer: it turned
  if not me:wall_ahead() and not me:ledge_ahead() then return true end
  me:turn()
  if not me:wall_ahead() and not me:ledge_ahead() then return true, true end
  me:turn()
  me:stop()
  return false
end

