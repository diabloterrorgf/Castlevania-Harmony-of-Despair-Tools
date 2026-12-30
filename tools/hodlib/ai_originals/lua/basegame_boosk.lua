-- Spittle Bone (boosk): its own AI, written down (docs/research/ai_copies/boosk.md). Its think 0x822F7968 switches on
-- its state +0xF3A4 (1 floor, 2 ceiling, 3 / 4 walls, 5 / 6 slopes, 7 death). It has no collision of its own: its code
-- follows the surface cell by cell and rounds every corner onto the next wall, ceiling or floor, its parts turned to
-- the surface. Its picture is never turned round. Its activation (its own code) puts it on the floor below, the
-- ceiling above ("Hang") or the wall to its right ("Cling") and turns its parts to that surface.
-- Our language has no cell query to follow a wall or a ceiling, so here it crawls along the surface it starts on and
-- goes back the other way (still not turned round) where its own code would go round a corner.
-- Its head shake and spit are its own (attack own 1, with its Spit box on); its timing is:
-- first 5-10 s (RandInt(50, 100) x 0.1) after it appears, then every 7 s: its head swings +-45 degrees at 90 degrees
-- a second for 2 s with its spit held at its mouth, then eases back over 1 s and waits 5 s.
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("boosk")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {spit = 0, st = 0, next_ = 0, spd = 0}

enemy.states.start = {
  on_enter = function(me)
    me.spit = me:setting("Spit")
    me.st = 0
    me.next_ = me:random_int(50, 99) * 0.1
    me.spd = 1                          -- +0xF3E4: 60 px/s, or "Speed" x 60 for 2-8
    if me:setting("Speed") >= 2 and me:setting("Speed") <= 8 then
      me.spd = me:setting("Speed")
    end
    if me:setting("Hang") == 1 then     -- "Hang" (asked first): on the ceiling (state 2)
      return "ceiling"
    end
    if me:setting("Cling") == 1 then    -- "Cling": on a wall (states 3 / 4)
      return "wall"
    end
  end,
  each_frame = function(me)             -- state 1: along the floor its own side (+0xF3B4) says
    me.st = me.st + me:frame_time()
    if me.spit ~= 0 and me.st >= me.next_ then
      me:own_attack(1)                  -- its head shake: its spit at its mouth, swung +-45 degrees for 2 s
      me.st = 0
      me.next_ = 7
    end
    me:walk_forward(math.abs(me.spd * 60))
    if me:wall_ahead() or me:ledge_ahead() then  -- (its own code climbs the wall / goes down over the edge here)
      me:turn()                         -- (the AI's side only: its picture is never turned)
    end
  end,
}

enemy.states.ceiling = function(me)     -- state 2: upside down along the ceiling
  me.st = me.st + me:frame_time()
  if me.spit ~= 0 and me.st >= me.next_ then
    me:own_attack(1)                    -- its head shake: its spit at its mouth, swung +-45 degrees for 2 s
    me.st = 0
    me.next_ = 7
  end
  me:walk_forward(math.abs(me.spd * 60))
  if me:wall_ahead() then               -- (its own code goes down the wall here; at the ceiling's end it goes round it)
    me:turn()
  end
end

enemy.states.wall = function(me)        -- states 3 / 4: up or down the wall; the copy can't follow a wall: it holds on
  me.st = me.st + me:frame_time()
  if me.spit ~= 0 and me.st >= me.next_ then
    me:own_attack(1)                    -- its head shake: its spit at its mouth, swung +-45 degrees for 2 s
    me.st = 0
    me.next_ = 7
  end
  me:stop()
end
