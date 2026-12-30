-- Pejora's Mask (DLL_FuHannya): its own AI, written down (docs/research/ai_copies/DLL_FuHannya.md). Think 0x890116E0,
-- state +17600: 0 start (inline), 1 cruise 0x890117D8, 2 change height 0x890119F8, 3 dive/sweep/return 0x89011B70,
-- 4 dying (its own). "Player below" 0x89011F38: same room, |dx| < 64, |dy| < 512.
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("DLL_FuHannya")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {spd = 0, low = 0, lvl = 0, cd = 0, myroom = 0, edge = false, late = false, seen = false}

local function sign(x) return x > 0 and 1 or x < 0 and -1 or 0 end  -- 1, -1 or 0

enemy.states.start = function(me)       -- state 0: its cruise heights (+17624 its start, +17628 Travel x 16 px below)
  me:gravity(false)
  me:walls(false)
  me.spd = 2                            -- 120 px/s; 160 on Hard
  if me:hard_mode() then
    me.spd = 160 / 60
  end
  me.low = me:setting("Travel") * 16    -- "Travel": the second height, px below its start (0: none)
  me.lvl = 0                            -- the height it cruises at: 0 its start, 1 the second
  me.cd = 0                             -- its pause after a dive
  me.myroom = me:room()
  me.edge = false
  return "cruise"
end

enemy.states.cruise = {                 -- state 1: 50/50 a dive at once, or once the player has passed under it
  on_enter = function(me)
    me.late = false
    if me:random_int(0, 99999) >= 50000 then
      me.late = true
    end
    me.seen = false
  end,
  each_frame = function(me)
    me:walk_forward(me.spd * 60)
    -- where its room ends (its code looks 64 px ahead; the script turns as it leaves the room)
    if me:room() ~= me.myroom then
      if not me.edge then
        me.edge = true
        if me.low == 0 then
          me:turn()
        else
          return "change"
        end
      end
    else
      me.edge = false
    end
    if me.cd > 0 then
      me.cd = me.cd - me:frame_time()
    else
      local below = me:has_player() and me:room("player") == me:room() and math.abs(me:dx("player")) < 64 and math.abs(me:dy("player")) < 512
      if not me.late then
        if below then
          return "dive"
        end
      elseif below then
        me.seen = true
      elseif me.seen then
        return "dive"
      end
    end
  end,
}

enemy.states.change = {                 -- state 2: turns, then straight to its other cruise height
  on_enter = function(me)
    me:turn()
    me.lvl = 1 - me.lvl
  end,
  each_frame = function(me)
    local h = 0 - me:dy("home")         -- its height below its start
    local tgt = me.lvl * me.low
    me:velocity(0, me.spd * sign(tgt - h) * 60)
    if math.abs(tgt - h) <= me.spd then
      me:teleport(0, tgt - h)
      return "cruise"
    end
  end,
}

enemy.states.dive = function(me)        -- state 3, part 0: straight up or down to the player's height
  me:velocity(0, me.spd * sign(me:dy("player")) * 60)
  if math.abs(me:dy("player")) <= me.spd or me:room() ~= me.myroom then
    me:teleport(0, me:dy("player"))
    me:face("player")
    return "sweep"
  end
end

enemy.states.sweep = function(me)       -- part 1: toward the player for up to 1.5 s, or where its room ends
  me:walk_forward(me.spd * 60)
  if me:time_in_state() > 1.5 or me:room() ~= me.myroom then
    return "back"
  end
end

enemy.states.back = function(me)        -- part 2: straight back to its cruise height, then a 1.5 s pause
  local h = 0 - me:dy("home")
  local tgt = me.lvl * me.low
  me:velocity(0, me.spd * sign(tgt - h) * 60)
  if math.abs(tgt - h) <= me.spd then
    me:teleport(0, tgt - h)
    me.cd = 1.5
    return "cruise"
  end
end
