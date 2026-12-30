-- R. Black Knight (DLL_FClance): its own AI, written down (docs/research/ai_copies/DLL_FClance.md). Think 0x88211930,
-- state +17600: 0 wander 0x88211A58, 1 follow 0x88211C70, 2 dying (its own code). Its speed: 30 px/s, 60 on Hard.
-- Its notice test: a player in its room, under 128 px across, and the player's body centre 0-48 px above its feet
-- (dy(player) is the same point the game gives it: a player standing on its floor is about 20 px above, so it is seen).
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("DLL_FClance")
enemy.first = "wander"
-- its own values (me.<name>) and what they start as
enemy.values = {t = 0, turn_at = 0, lost = 0}

enemy.states.wander = {                 -- state 0, on entering: its turn timer and a turn time of 3-5 s
  on_enter = function(me)
    me.t = 0
    me.turn_at = me:random(3, 5)
  end,
  each_frame = function(me)
    local speed = 0.5
    if me:hard_mode() then
      speed = 1
    end
    if me:was_hit() then                -- hurt: it follows (its OnDamaged)
      return "follow"
    end
    if me:wall_ahead() or me:ledge_ahead() then
      me:turn()                         -- (a wall or ledge turn does not restart its turn timer)
    else
      me.t = me.t + me:frame_time()
      if me.t > me.turn_at then         -- its own turn every 3-5 s
        me.t = 0
        me.turn_at = me:random(3, 5)
        me:turn()
      end
    end
    me:walk_forward(speed * 60)
    if me:room("player") == me:room() and math.abs(me:dx("player")) < 128 and me:dy("player") > -48
        and me:dy("player") < 0 then
      return "follow"
    end
  end,
}

enemy.states.follow = {                 -- state 1, on entering: its turn timer at 1 s (it turns to the player at once)
  on_enter = function(me)
    me.t = 1
    me.lost = 0
  end,
  each_frame = function(me)
    local speed = 0.5
    if me:hard_mode() then
      speed = 1
    end
    if me:was_hit() then
      me.lost = 0
    end
    if me:wall_ahead() or me:ledge_ahead() then
      me.t = 0
      me:turn()
    else
      me.t = me.t + me:frame_time()
      if me.t > 1 then                  -- once a second: turns to the player's side (right when straight above)
        me.t = 0
        if me:dx("player") < 0 then
          me:face("left")
        else
          me:face("right")
        end
      end
    end
    me:walk_forward(speed * 60)
    if me:room("player") == me:room() and math.abs(me:dx("player")) < 128 and me:dy("player") > -48
        and me:dy("player") < 0 then
      me.lost = 0
    else
      me.lost = me.lost + me:frame_time()
      if me.lost > 5 then               -- 5 s without seeing a player: back to wandering
        return "wander"
      end
    end
  end,
}
