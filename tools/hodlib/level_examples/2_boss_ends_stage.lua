-- The stage ends with its boss
-- At the latest five seconds after the boss is beaten its chest appears, even when other enemies must still be beaten; opening it ends the stage.
-- Place a boss chest in the level: without one the stage doesn't end.
hod.on("boss_defeated", function(e)
  hod.after(5, function()       -- 5 seconds later
    hod.clear_stage()
  end)
end)
