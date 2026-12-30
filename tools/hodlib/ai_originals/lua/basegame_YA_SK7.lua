-- Nova Skeleton (YA_SK7): its own AI, written down (docs/research/ai_copies/YA_SK7.md). Its think 0x822EA9C0 runs
-- states 0-8 on +0xF444; it decides only at the end of each animation cycle, walks at 60 px/s (+0xF450) in a direction
-- it changes only when the player leaves its 70-130 px band, and backs away still facing the player. Its beam is its
-- own (attack own 1: the request its vt+0x6C fires). Its death is always its own (a fade over 2 s).
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("YA_SK7")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {dir = 0, ready = 0, armed = false, spent = false, woke = false}

local function sign(x) return x > 0 and 1 or x < 0 and -1 or 0 end  -- 1, -1 or 0

enemy.states.start = {                  -- state 0: standing animation 4 (looped), then the wait
  on_enter = function(me)
    me:stop()
    me:play("stand")
    me.dir = 0                          -- its walk direction (+0xF448): none until the player first leaves the band
    me.ready = 0                        -- its shot timer (+0xF454)
    me.armed = false                    -- (+0xF459)
    me.spent = false                    -- (+0xF467: set when its charge ends without a beam; it never fires again)
    me.woke = false                     -- (+0xF460: set when it is hit; then it wakes without the room test)
  end,
  each_frame = function(me)             -- state 1: at each cycle end, a player in its room within 250 px across, 100 up or down
    if me:was_hit() then
      me.woke = true                    -- (once hit it wakes at the next cycle end, wherever the player is)
    end
    if me:animation_done() and me:has_player() then
      if me.woke or me:room("player") == me:room("home") and math.abs(me:dx("player")) < 250
          and math.abs(me:dy("player")) < 100 then
        me.ready = 3.5                  -- (it may fire on its first walk cycle)
        return "walk_start"
      end
    end
  end,
}

enemy.states.lost = function(me)        -- state 2: no player: standing (animation 4) until one is in its box again
  if me:animation_done() and me:has_player() and math.abs(me:dx("player")) < 250
      and math.abs(me:dy("player")) < 100 then
    me.ready = 0                        -- (no room test here)
    return "walk_start"
  end
end

enemy.states.walk_start = {             -- entering state 3 (from 1, 2 and 7): faces, picks its direction, walks
  on_enter = function(me)
    me:face("player")
    if math.abs(me:dx("player")) <= 70 then  -- too close: backs away, still facing the player
      me.dir = -sign(me:dx("player"))
    elseif math.abs(me:dx("player")) >= 130 then  -- too far: comes closer
      me.dir = sign(me:dx("player"))
    end
    me:velocity(me.dir * 60, 0)         -- 60 px/s; in between it keeps its last direction
    me:play("walk")
  end,
  each_frame = function(me)             -- state 3: walking (animation 0, looped)
    me.ready = me.ready + me:frame_time()
    if not me.armed and me.ready >= 3.5 and math.abs(me:dx("player")) < 130 and me:dy("player") > -60
        and me:dy("player") < 1 then
      me.armed = true                   -- 3.5 s since its last shot, the player within 130 px across, level or up to 60 above
    end
    if me:animation_done() then         -- its decisions, at each cycle end only
      if me.armed and not me.spent then
        return "charge"
      end
      if not me:has_player() then
        me:stop()
        me:play("stand")
        return "lost"
      end
      me:face("player")
      if math.abs(me:dx("player")) <= 70 then
        me.dir = -sign(me:dx("player"))
        me:velocity(me.dir * 60, 0)
      elseif math.abs(me:dx("player")) >= 130 then
        me.dir = sign(me:dx("player"))
        me:velocity(me.dir * 60, 0)
      end
    end
  end,
}

enemy.states.charge = {                 -- state 4: stops and charges (animation 1, once; its own charge object is made here)
  on_enter = function(me)
    me:stop()
    me.armed = false
    me:play("charge")
  end,
  each_frame = function(me)             -- (its charge object's report starts the beam; the copy fires at animation 1's end)
    if me:animation_done() then
      me:play("beam")
      me:own_attack(1)                  -- state 5's entry: its beam, fired by its own code
      return "after_beam"
    end
  end,
}

enemy.states.after_beam = function(me)  -- state 5: animation 2 to its end, then animation 3
  if me:animation_done() then
    me:play("recover")
    return "after3"
  end
end

enemy.states.after3 = function(me)      -- state 6: animation 3 to its end
  if me:animation_done() then
    return "rest"
  end
end

-- state 7: its rest compares its shot timer (still over 3.5) with 1 s: it walks at once
enemy.states.rest = function(me)
  me.ready = 0
  if not me:has_player() then
    me:stop()
    me:play("stand")
    return "lost"
  end
  return "walk_start"
end
