-- Owed game test 302 (ENEMY_PATROL_PATHS.md §8): the test mod zz-path-enemy's enemy "lpath" (a Bat clone, think
-- instead) follows the patrol path the level links to it through hod.enemy_path, passing vx, vy to hod.enemy_move.
-- One placement has a path (it should walk and pause), one has none (hod.enemy_path answers nil: it holds still).
-- Logs "path302 lua: ..." lines to hodproxy.log: each state change, and a line every 2 s.
local seen = 0

hod.on("think", function(e, dt)
  local v = hod.vars(e)
  if not v.id then
    seen = seen + 1
    v.id, v.f = seen, 0
  end
  v.f = v.f + 1
  local vx, vy, st = hod.enemy_path(e)
  if vx then
    hod.enemy_move(e, vx, vy)
  else
    hod.enemy_move(e, 0, 0)
  end
  st = st or "nil"
  -- (the picture is the script's to choose: the path only gives the velocity. Change it when the state changes,
  -- or the enemy slides in whatever picture it had: the Bat template's flight is animation 1, its hang 0, and a bat
  -- keeps flapping while it waits; a walker would play its walk on "walk" and its stand on "wait" and "end")
  if st ~= v.st and (st == "walk" or v.st == nil) then
    hod.enemy_sprite(e, {anim = 1})
  end
  if st ~= v.st or v.f % 120 == 1 then
    hod.log("info", string.format("path302 lua: #%d f=%d x=%.1f y=%.1f state=%s vx=%.1f vy=%.1f", v.id, v.f, e.x, e.y,
                                  st, vx or 0, vy or 0))
    v.st = st
  end
end, {filter = {enemy = "lpath"}})

hod.log("info", "path302 lua: loaded")
