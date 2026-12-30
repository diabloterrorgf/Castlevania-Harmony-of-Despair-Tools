-- Crawls up and down on the sea bed, and now and then stops to spout ink to both sides
-- The clouds hurt only while they are small and dark; wait until they grow thin, or jump over it from behind while it spouts.
local enemy = hod.enemy("enemy")

enemy.values = {turns = 0, spouts = 0, way = 0, next = 0, stuck = 0}
enemy.first = "arrive"

local function pose(me, name)                         -- its head looks to the same side always, whichever way it crawls: so there are two of each picture
  local x = me:dx("player")
  if x ~= 0 and me:facing_player() == (x > 0) then name = name .. "_r" end
  show(me, name)
end

enemy.states.arrive = function(me)
  me:face("player")
  me.turns = me:random(FIRST, FIRST + FIRST_MORE)     -- until it turns round
  me.spouts = me:random(FIRST, FIRST + FIRST_MORE)    -- until it spouts
  return "crawl"
end

enemy.states.crawl = {
  on_enter = function(me) pose(me, "crawl") end,
  each_frame = function(me)
    me.turns, me.stuck = me.turns - me:frame_time(), me.stuck - me:frame_time()
    if me.turns <= 0 or me:wall_ahead() or me:ledge_ahead() then
      if me.stuck > 0 then                            -- it turned just now: there is no room on either side
        me:stop()
        me.spouts = me.spouts - me:frame_time()
      else
        me:turn()
        pose(me, "crawl")
        me.turns, me.stuck = me:random(CRAWLS, CRAWLS + CRAWLS_MORE), 1
      end
    else
      me:walk_forward(CRAWL_SPEED)
      me.spouts = me.spouts - me:frame_time()
    end
    if me.spouts <= 0 then return "spout" end
  end,
}

enemy.states.spout = {                                -- each cloud flies a bit more to one side than the last, to and fro
  on_enter = function(me)
    me:stop()
    pose(me, "spout")
    me:sound("SAR_EN_COCTP_SUMI")
    me.way, me.next = me:random(0, 360), EVERY
    me.turns = me:random(CRAWLS, CRAWLS + CRAWLS_MORE)
  end,
  each_frame = function(me)
    local t = me:time_in_state()
    if t >= me.next and t < SPOUTS_FOR - LAST then
      me.next = me.next + EVERY
      me:shoot("ink", {speed = INK_SPEED * math.sin(math.rad(me.way + SWAY * t)), angle = 0})
    end
    if t >= SPOUTS_FOR then
      me.spouts = me:random(CRAWLS, CRAWLS + CRAWLS_MORE)
      return "crawl"
    end
  end,
}
