-- words.txt in Lua, line for line
local it = hod.enemy("snort")
it.first = "calm"

function it.states.calm(me)
  me.n = (me.n or 0) + 1
  me.k = me.k or 0
  if me:every(0.75) then
    me:turn()
    me.k = me.k + 1
  end
  if me:every(0.2) then
    if me:chance(40) then me:shoot("axe", {speed = 180, angle = 20}) end
  end
  if me:chance(3) then me:sound("SE_74") end
  if me.n > 90 then
    me.n = 0
    return "volley"
  end
  if me:on_ground() and me:chance(2) then me:jump(me:random(20, 80)) end
end

function it.states.volley(me)
  me:velocity(90, -30)
  for i = 0, 3 do me:shoot("bone", {speed = 120, angle = 10 * i}) end
  me:effect(2, {x = 4, y = -8})
  me:wait(0.1)
  if me:time_in_state() > 1.2 then return "drift" end
  me:wait(0)
  me:opacity(50)
end

function it.states.drift(me)
  me:gravity(false)
  me:walls(false)
  me:fly_toward("player", 75)
  me:offset(0, math.sin(math.rad(me:time_in_state() * 180)) * 4)
  me:rotate(me:time_in_state() * 90)
  me:scale(1.5)
  me:leash(200)
  if me:hp_percent() < 50 or me:time_in_state() > 1 then
    me:gravity(true)
    me:walls(true)
    me:rotate(0)
    me:scale(1)
    return "again"
  end
end

function it.states.again(me)
  me:walk_away("player", 120)
  if me.k > 3 then
    me.k = 0
    return "calm"
  end
  me.k = me.k + 1
  me:wait(me:random(0.05, 0.3))
  return "again"
end
