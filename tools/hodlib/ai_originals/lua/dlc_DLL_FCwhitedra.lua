-- R. Skele-Dragon (DLL_FCwhitedra): its own AI, written down (docs/research/ai_copies/DLL_FCwhitedra.md).
-- Think 0x88611B38, state +17600: 0 idle (inline + sight test 0x88612240), 1 extend 0x88611CA0, 2 attack 0x88611DA8,
-- 3 sway 0x88611FE0, 4 dying 0x88612150 (its own); neck pieces placed each frame by 0x88612558.
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("DLL_FCwhitedra")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {reach = 0, cyc = false, armed = false, seen = 0}

enemy.states.start = {
  on_enter = function(me)
    me:gravity(false)
    me:stop()
    me.reach = 1                        -- its neck stretch, 1 s (0.5 s on Hard)
    if me:hard_mode() then
      me.reach = 0.5
    end
    me.cyc = false                      -- its mouth's cycles (+17772): a fireball every second one, every one on Hard
    me.armed = true                     -- (+17768 clear: the next time its mouth shows frame 1 counts)
  end,
  each_frame = function(me)             -- state 0: its sight (same room, in front, 208 x 176 px) or a hit wakes it
    me:stop()
    if me:was_hit() or me:has_player() and me:room("player") == me:room() and me:facing_player()
        and math.abs(me:dx("player")) < 208 and math.abs(me:dy("player")) < 176 then
      return "extend"
    end
  end,
}

enemy.states.extend = function(me)      -- state 1: the neck stretches 44 px forward (drawn by its own code)
  if me:time_in_state() >= me.reach then
    me.seen = 0
    return "attack"
  end
end

enemy.states.attack = {                 -- state 2's entry (0x88611E1C): its mouth plays animation 1, looping ("dragon head
  on_enter = function(me)
    me:play("mouth_open")               -- open": frame 1 for 39 ticks, then frame 0 for 26; animation 0, its start, is the
    -- closed mouth alone, so anim_frame never left 0 there [GTC 3 batch 3 HB_SKELE])
  end,
  each_frame = function(me)             -- state 2: breathes fire while the player is in front
    me:stop()
    local sight = me:room("player") == me:room() and me:facing_player() and math.abs(me:dx("player")) < 208 and math.abs(me:dy("player")) < 176
    if sight then
      me.seen = 0
    else
      me.seen = me.seen + me:frame_time()
    end
    if me:animation_frame() == 0 then   -- its mouth (head part 0's animation 1, looping) back at frame 0: armed again
      me.armed = true
    -- its mouth opens (frame 1, 0x88611F2C): every second time, every time on Hard
    elseif me:animation_frame() == 1 and me.armed then
      me.armed = false
      me.cyc = not me.cyc
      if me:hard_mode() or not me.cyc then
        -- its fireball (0x886127A0: aimed at the player, but the fireball's own code flies straight ahead), from its
        -- mouth: 48 px ahead at full reach (neck 44 + 4); its head follows the player's height (player dy - 48..-16,
        -- + 4 px), so the -28 here is for a player level with it
        me:shoot("fireball", {x = 48, y = -28})
        if me:hard_mode() then          -- Hard: three requests (aimed, +30 and -30 degrees; all fly straight ahead)
          me:shoot("fireball", {x = 48, y = -28})
          me:shoot("fireball", {x = 48, y = -28})
        end
      end
    end
    if me.seen > 5 then                 -- 5 s (+17776) without seeing a player: sways
      return "sway"
    end
  end,
}

enemy.states.sway = {                   -- state 3's entry (0x88612054): its mouth back to animation 0 (closed)
  on_enter = function(me)
    me:play("mouth_closed")
  end,
  each_frame = function(me)             -- state 3: sways at random until it sees a player or is hit
    me:stop()
    if me:was_hit() or me:has_player() and me:room("player") == me:room() and me:facing_player()
        and math.abs(me:dx("player")) < 208 and math.abs(me:dy("player")) < 176 then
      me.seen = 0
      return "attack"
    end
  end,
}
