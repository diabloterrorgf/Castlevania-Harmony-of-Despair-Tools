local function show(me, picture)                     -- plays an animation, and the sounds that belong to it (SOUNDS above)
  local before = SOUNDS[me.picture]
  if before and not before.again then                -- one that sits on the last moment of the animation before
    for _, s in ipairs(before) do
      if s[1] >= me.shown - 0.001 and s[1] < me.shown + 0.02 and (not s[3] or me:chance(s[3])) then me:sound(s[2]) end
    end
  end
  me:play(picture)
  me.picture, me.shown = picture, 0
end

