-- Man-eating Plant (syoku): its own AI, written down (docs/research/ai_copies/syoku.md). Its think 0x8235AB50 runs a
-- state function at +0xF3E4 (start 0x8235C268 -> wait 0x8235C380 -> attack 1 0x8235C4E0 <-> attack 2 0x8235C698).
-- It never moves and never turns after it is placed. Its seed is its own (attack own 1), and so is its second
-- attack's object (attack own 2). Its death is always its own (with its sound).
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("syoku")
enemy.first = "wait"
-- its own values (me.<name>) and what they start as
enemy.values = {n = 0}

enemy.states.wait = {                   -- 0x8235C380: animation 1 looped
  on_enter = function(me)
    me:stop()
    me:play("stand")
  end,
  each_frame = function(me)
    -- a player in its room in front of it (its side +0xF3B8), less than 200 px away sideways, at most 100 px above
    -- or 50 px below it (0x8235D988 / 0x8235D820), or a hit (vt+0x84 sets +0xF3C8), wakes it
    if me:has_player() and me:room("player") == me:room() and me:facing_player() and math.abs(me:dx("player")) < 200
        and me:dy("player") > -100 and me:dy("player") < 50 then
      return "attack1"
    end
    if me:was_hit() then
      return "attack1"
    end
  end,
}

enemy.states.attack1 = function(me)     -- 0x8235C4E0: animation 0 looped, three 1.29 s cycles
  me:play("spit")
  me.n = 0
  return "attack1__cycle"
end

enemy.states.attack1__cycle = function(me)
  me:wait(0.52)                         -- at 0.52 s into each cycle its seed (+0xF3F5, made in its vt+0x6C 0x8235A6A0)
  me:own_attack(1)
  me:wait(0.77)                         -- the cycle is 1.29 s
  me.n = me.n + 1
  if me.n >= 3 then
    return "attack2"
  end
  return "attack1__cycle"
end

enemy.states.attack2 = function(me)     -- 0x8235C698: animation 2 looped, its opening sound
  me:play("open")
  me:sound("SE_EN_SHOKUJINBANA_HIRAKU")
  me.n = 0
  return "attack2__cycle"
end

enemy.states.attack2__cycle = function(me)
  me:wait(1)                            -- at 1.0 s into each of two 1.29 s cycles, its second attack (+0xF3F6)
  me:own_attack(2)                      -- its second attack's object (+0xF3F6, made in its vt+0x6C)
  me:wait(0.29)
  me.n = me.n + 1
  if me.n >= 2 then
    me:wait(0.42)                       -- then on to 3.0 s, back to the first attack (it never goes back to waiting)
    return "attack1"
  end
  return "attack2__cycle"
end
