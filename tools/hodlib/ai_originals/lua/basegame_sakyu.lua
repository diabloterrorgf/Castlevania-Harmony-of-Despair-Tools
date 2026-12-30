-- Succubus (sakyu), her own AI read from her think sub_82348210: the state is a function pointer at +0xF3A8,
-- chosen by her activation sub_82347758 from her placement byte +0xF3A5 (the level editor's "No disguise" box).
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("sakyu")
enemy.first = "start"

enemy.states.start = function(me)
  if me:setting("No disguise") == 0 then  -- "No disguise" clear (the default): the disguised stander (sub_82348600)
    return "stand"
  end
  return "notice"
end

-- ---- the mover
enemy.states.notice = {                 -- sub_823489B0: animation 1 ("fly") where she is, until she notices a player
  on_enter = function(me)
    me:stop()
    me:play("fly")
  end,
  each_frame = function(me)
    -- a player on about her level and in sight (sub_8234AB38 / sub_8234B430; or her flag +0xF3C8): she faces
    -- that player and walks (sub_82348B10)
    if me:has_player() and me:dy("player") > -44 and me:dy("player") <= 0 then
      me:face("player")
      return "walk"
    end
  end,
}

enemy.states.walk = {                   -- sub_82348B10
  on_enter = function(me)
    me:play("fly")                      -- animation 1 ("fly") looped
  end,
  each_frame = function(me)
    me:patrol(60)                       -- 60 px/s; her own check (sub_8234B7D0) turns her at a wall or ledge 8 px ahead
    -- a player behind her on about her level (sub_8234AB38 / sub_8234B430: 0..44 px above, in sight): she turns round
    if me:has_player() and not me:facing_player() and me:dy("player") > -44 and me:dy("player") <= 0 then
      me:face("player")
    end
    -- a player in front within 70 px on about her level (sub_8234AC10): 30% a step back, else an approach
    if me:has_player() and me:facing_player() and math.abs(me:dx("player")) < 70 and me:dy("player") > -44
        and me:dy("player") <= 0 then
      if me:chance(30) then
        return "leap_back"              -- sub_823493A0 (with an effect)
      end
      me:sound("SE_EN_SACUBAS_TOBITSUKI")  -- (her own leap's sound is her approach's)
      me:own_attack(1)                  -- her own leap and bite (beside her own AI; refused unless she walks)
      return "approach"                 -- sub_82348D98 (with a sound)
    end
  end,
}

enemy.states.approach = function(me)    -- 35 px/s forwards for 1.3 s (stops at a wall or ledge), then one of two moves
  if me:time_in_state() == 0 then
    me:sound("SE_EN_SACUBAS_BACKDASH")  -- (sub_8234B6A0's sound)
  end
  me:walk_forward(34.98)
  if me:wall_ahead() or me:ledge_ahead() then
    me:stop()
  end
  if me:time_in_state() >= 1.3 then
    me:stop()
    if me:chance(50) then               -- sub_8234BA28
      return "attack"                   -- sub_82348FD0
    end
    return "leap"                       -- sub_823498B8
  end
end

enemy.states.attack = function(me)      -- animation 2 ("attack"), about 0.65-0.8 s
  me:stop()
  me:sound("SE_EN_SACUBAS_HIKKAKI")     -- (sub_8234BA28's two sounds: 192 / 194)
  me:play("attack")
  me:wait(0.8)
  return "walk"
end

enemy.states.leap = {                   -- sub_823498B8: animation 4 ("tobituki")
  on_enter = function(me)
    me:stop()
    me:sound("SE_EN_SACUBAS_TOBITSUKI")
    me:play("leap")
  end,
  each_frame = function(me)             -- the lunge starts about 27% into animation 4 (her own frame test; 0.2 s here)
    if me:time_in_state() >= 0.2 then
      return "leap__lunge"
    end
  end,
}

enemy.states.leap__lunge = function(me)
  -- forwards at 112.5 px/s (1.875 px a frame), slowing by 140.6 px/s each second (0x82349CE4..0x82349D28):
  -- stopped after 0.8 s, about 45 px on
  local v = math.max(0, 1.875 - 2.344 * me:time_in_state())
  me:walk_forward(v * 60)
  -- only her body touching her target player, standing or walking (0x82349A3C..0x82349AD0), makes the bite
  -- (a 16 x 24 px box stands in for the touch; the player's own state can't be read)
  if me:has_player() and math.abs(me:dx("player")) < 16 and math.abs(me:dy("player")) < 24 then
    return "bite"
  end
  if me:time_in_state() >= 0.8 then     -- a miss: she walks again after 0.8 s
    me:stop()
    return "walk"
  end
end

enemy.states.bite = function(me)        -- sub_82349DA8 (0x8234A100..0x8234A198): she clings 15 px to the player's side
  -- and plays animation 6 ("bite") with a tick every 0.3 s; after 0.9 s she lets go. (Holding on to the player
  -- can't be written: here she stops beside them)
  me:stop()
  me:play("bite")
  me:wait(0.9)
  return "spring_back"
end

enemy.states.spring_back = {            -- 0x8234A1E8..0x8234A250, 0x82349E5C: backwards at 90 px/s, slowing, animation 1, 1 s
  on_enter = function(me)
    me:play("fly")
  end,
  each_frame = function(me)
    local v = math.max(0, 1.5 * (1 - me:time_in_state()))  -- (its rate of slowing was not read: evenly to a stop here)
    me:walk_forward(v * 60)
    if me:time_in_state() >= 1 then
      me:stop()
      return "walk"
    end
  end,
}

-- animation 5 ("tobituki:kaeri"), 90 px/s for about half a second (she checks behind her)
enemy.states.leap_back = function(me)
  me:play("leap_back")
  me:walk_forward(90)
  me:wait(0.5)
  me:stop()
  return "walk"
end

-- ---- the disguised stander (sub_82348600)
enemy.states.stand = {
  on_enter = function(me)
    me:stop()
    me:play("disguise_stand")           -- animation 8 looped (the woman in a red dress)
  end,
  each_frame = function(me)
    if me:was_hit() then                -- hit, the woman turns into the succubus (animations 10, then 11), then walks
      me:play("change")
      return "change"
    end
    if me:has_player() and me:dy("player") > -44 and me:dy("player") <= 0 then
      me:face("player")                 -- turns to a player on about her level
    end
    if me:has_player() and me:facing_player() and math.abs(me:dx("player")) < 40 and me:dy("player") > -44
        and me:dy("player") <= 0 then
      me:play("animation_9")            -- sub_823487D0: animation 9 for 0.85 s
      me:wait(0.85)
      return "stand"
    end
  end,
}

enemy.states.change = function(me)      -- sub_82348870 / sub_82348910: animation 10 for 0.8 s, animation 11 for 0.85 s
  me:stop()
  if me:time_in_state() >= 0.8 then
    me:play("change_end")
    return "change2"
  end
end

enemy.states.change2 = function(me)
  if me:time_in_state() >= 0.85 then
    return "walk"
  end
end
