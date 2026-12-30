-- A root that stands still, with a long vine that sways above it and spits seeds; badly hurt it opens its flower and lets out slow clouds
-- Its seeds fly level and drop: go under them to its root, and mind the head of the vine. Seeds and clouds can be struck away.
local enemy = hod.enemy("enemy")

enemy.values = {side = -1, clock = 0, next = 0, open = 0}
enemy.first = "sway"

local function tip(me)                                -- where the head of its vine is now: ahead, and above its point
  local t = 2 * math.pi * me.clock / SWAYS_FOR
  return LINKS - 2 * LINKS * math.cos(2 * t + math.pi * LINKS / 8), 4 * LINKS + 2 * LINKS * math.sin(t)
end

local function sways(me)                              -- its picture goes round once in SWAYS_FOR, and the clock with it
  me.clock = me.clock + me:frame_time()
  if me.clock >= SWAYS_FOR then me.clock = me.clock - SWAYS_FOR end
end

local function clouds(me, n, speed, slower, up)       -- they drift away ahead, each a bit slower, higher or lower than the others
  local x, y = tip(me)
  for _ = 1, n do
    local ahead, rise = speed - me:random(0, slower), me:random(-up, up)
    me:shoot("cloud", {speed = math.sqrt(ahead * ahead + rise * rise), angle = math.deg(math.atan(rise, ahead)), x = x + CLOUD_AHEAD, y = -y + me:random(-CLOUD_OFF, CLOUD_OFF)})
  end
  me:sound("SAR_EN_EFLWR_TANE")
end

enemy.states.sway = {
  on_enter = function(me)
    me:stop()
    me:face("player")
    show(me, "sway")
    me.next = REST + OPENS
  end,
  each_frame = function(me)
    sways(me)
    if me:hp_percent() <= 50 then return "opens" end
    if me:time_in_state() < me.next then return end
    local x, y = tip(me)
    if me:hard_mode() then
      me.next = me.next + REST_HARD + OPENS
      me:shoot("stone seed", {speed = me:random(SEED_SPEED_HARD, SEED_SPEED_HARD + SEED_MORE_HARD), x = x + SEED_AHEAD, y = -y})
      me:shoot("stone seed", {speed = me:random(SEED_SPEED_HARD, SEED_SPEED_HARD + SEED_MORE_HARD), x = x + SEED_AHEAD, y = -y})
    else
      me.next = me.next + REST + OPENS
      me:shoot("stone seed", {speed = me:random(SEED_SPEED, SEED_SPEED + SEED_MORE), x = x + SEED_AHEAD, y = -y})
    end
    me:sound("SAR_EN_EFLWR_HONE")
  end,
}

enemy.states.opens = {                                -- no more seeds: it only sways, until its flower can open without a jump of the vine
  each_frame = function(me)
    local before = math.floor(4 * me.clock / SWAYS_FOR)
    sways(me)
    me.open = math.floor(4 * me.clock / SWAYS_FOR)     -- (the open one has its picture from four places of the sway on)
    if me:time_in_state() >= OPENS_AFTER and me.open ~= before then return "opened" end
  end,
}

enemy.states.opened = {                               -- for good
  on_enter = function(me)
    me.clock = me.open * SWAYS_FOR / 4
    show(me, "opened_" .. math.floor(me.open))
    me:sound("SAR_EN_EFLWR_KASA")
    me.next = CLOUD_REST + (me:hard_mode() and 0 or me:random(0, CLOUD_REST_MORE))
  end,
  each_frame = function(me)
    sways(me)
    if me:time_in_state() < me.next then return end
    if me:hard_mode() then
      me.next = me.next + CLOUD_REST
      clouds(me, CLOUDS + CLOUDS_MORE_HARD, CLOUD_SPEED_HARD, CLOUD_SLOWER_HARD, CLOUD_UP_HARD)
    else
      me.next = me.next + CLOUD_REST + me:random(0, CLOUD_REST_MORE)
      clouds(me, CLOUDS, CLOUD_SPEED, CLOUD_SLOWER, CLOUD_UP)
    end
  end,
}
