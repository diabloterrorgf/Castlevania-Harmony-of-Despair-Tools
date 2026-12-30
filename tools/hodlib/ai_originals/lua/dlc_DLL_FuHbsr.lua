-- Fire Pillar (DLL_FuHbsr): its own AI, written down (docs/research/ai_copies/DLL_FuHbsr.md). Its think 0x893119A0,
-- state +17600: 0 delay, 1 hidden, 2 burning; its timer +17604 keeps what is left over at each change, as here.
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("DLL_FuHbsr")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {size = 0, gap = 0, delay = 0, flame = 0, t = 0}

enemy.states.start = {                  -- its start 0x893115B0 and placement 0x89311558
  on_enter = function(me)
    me:gravity(false)
    me:stop()
    me:hide()
    me:harmless(true)                   -- (its start sets its box off: it hurts only by its flame)
    me.size = me:setting("Size")        -- "Size": 0 random, 1 animation 2, 2 animation 1, 3 animation 0
    local dir = me:setting("Direction")  -- "Direction": 0 up, 1 down, 2 right, 3 left
    me.gap = me:setting("Interval") / 10  -- "Interval": its hidden time, 0.1 s steps
    if me.gap < 0.01 then               -- 0: 2 s, 1 s on Hard
      me.gap = 2
      if me:hard_mode() then
        me.gap = 1
      end
    end
    me.delay = me:setting("Delay") / 10  -- "Delay": before the first burst, 0.1 s steps
    if dir == 1 then                    -- its picture turned as its own code turns it (part rotation)
      me:rotate(180)
    elseif dir == 2 then
      me:rotate(-90)
    elseif dir == 3 then
      me:rotate(90)
    end
    me.flame = 0
    me.t = 0
  end,
  each_frame = function(me)             -- state 0: once
    me.t = me.t + me:frame_time()
    if me.t > me.delay then
      me.t = me.t - me.delay
      return "hidden"
    end
  end,
}

enemy.states.hidden = function(me)      -- state 1: hidden, then the flame
  me.t = me.t + me:frame_time()
  if me.t > me.gap then
    me.t = me.t - me.gap
    if me.size == 0 then
      me.flame = math.floor(me:random_int(0, 29999) / 10000)
    elseif me.size == 1 then
      me.flame = 2
    elseif me.size == 2 then
      me.flame = 1
    elseif me.size == 3 then
      me.flame = 0
    end
    if me.size <= 3 then
      me:play(me.flame)
    end
    me:show()
    return "burn"
  end
end

enemy.states.burn = function(me)        -- state 2: its flame, as long as its size lasts
  me:attack_box_of_frame(0)             -- its flame hurts through the first box of each frame, turned with it (0x89311A98)
  me.t = me.t + me:frame_time()
  local last = 0.9
  if me.flame == 1 then
    last = 0.6
  elseif me.flame == 2 then
    last = 0.4
  end
  if me.t > last then
    me.t = me.t - last
    me:hide()
    return "hidden"
  end
end
