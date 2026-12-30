-- A gift in each new room
-- Heals a player a little when they walk into another room.
hod.on("room_changed", function(p, room, from)
  if p.is_local then            -- each player's own machine heals its own player
    hod.heal(p, 20)
  end
end)
