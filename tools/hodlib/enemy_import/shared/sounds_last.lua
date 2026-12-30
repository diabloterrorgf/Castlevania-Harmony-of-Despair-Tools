
-- Before each frame of a state: the sounds whose moment in the animation has come
enemy.values.picture, enemy.values.shown = "", 0
for _, state in pairs(enemy.states) do
  local frame = type(state) == "table" and state.each_frame
  if frame then
    state.each_frame = function(me)
      local list = SOUNDS[me.picture]
      if not list then return frame(me) end
      local from = me.shown
      local anew = list.again and from > list.again - 0.001          -- it starts its next round in this frame
      local now = (anew and math.max(0, from - list.again) or from) + me:frame_time()
      if anew then from = 0 end
      me.shown = now                                 -- (before the frame: a `show` in it begins at 0)
      local to = frame(me)
      if not (anew and to) then                      -- (a state that ends with its animation doesn't begin another round)
        for _, s in ipairs(list) do
          if s[1] >= from - 0.001 and s[1] < now - 0.001 and (not s[3] or me:chance(s[3])) then me:sound(s[2]) end
        end
      end
      return to
    end
  end
end
