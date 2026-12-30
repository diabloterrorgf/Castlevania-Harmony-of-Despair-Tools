# Make your own enemy with Lua

This guide is for you if you have never programmed. You start with an enemy that does nothing. At the end it walks up and down, notices the player, runs after them, attacks and shoots.

Every step is a finished script. Copy it into the page, and the preview beside it plays it at once. Nothing can break: if something is wrong, the page says what and in which line.

## Before you start

You need OpenHoD in a version that runs enemies from a script. If yours is older, the page says so before anything is installed.

1. Open the **Enemy Maker**. Pick **From scratch** at the top and click **New enemy**.
2. On the **Art** tab, add at least one picture. It should look to the left. One is enough for now.
3. On the **Frames** tab, pick your picture and click **Add box**. Draw the box around the body. This first box is **box 0**: here players hit your enemy, and touching it hurts them. Every picture you add later needs its box 0 too.
4. On the **Animations** tab, make one animation from your picture.
5. On the **Behaviour** tab, pick **My AI**. The page then turns **Gravity** on and takes the collision box **from box 0**, so that your enemy stands on the floor. Leave both as they are.
6. Below, click **Script**.

![The Behaviour tab: the script on the left, the preview on the right](../tools/editor/static/enemy_guide/1_page.png)

The left side is the script. The right side is the **preview**: a small room with your enemy and one player who stands still. It starts over when you change something, and when you click **Run again**.

**What works today:** everything in this guide works for enemies made from scratch, alone and online. **Copies** of the game's own enemies can have a script too. With an older OpenHoD some lines run only in the preview; the page marks those lines **Preview only**.

## Step 1: an enemy that stands there

```lua
-- My first enemy
local enemy = hod.enemy("my_enemy")

enemy.states.stand = function(me)
  me:stop()
end
```

Line by line:

- `-- My first enemy` is a **comment**. Everything behind `--` is only for you. The game skips it.
- `local enemy = hod.enemy("my_enemy")` says: this script belongs to an enemy. This line stands at the top of every enemy script. The name between the quotes is up to you.
- `enemy.states.stand = function(me)` begins a **state**. A state is one thing the enemy can be busy with: standing, walking, biting. This one is called `stand`.
- `me:stop()` is an **order**. `me` is this enemy. After the `:` comes what it should do. The brackets always belong to it, even when they are empty.
- `end` closes the state.

One thing is important: **the lines of a state run again and again, 60 times a second,** until the enemy goes to another state.

## Step 2: it walks up and down

```lua
-- It walks up and down
local enemy = hod.enemy("my_enemy")

enemy.states.walk = function(me)
  me:patrol(40)
end
```

`me:patrol(40)` walks the way the enemy faces, and turns around at walls and where the floor ends. The number is its speed: 40 pixels in a second. The player's body is about 40 pixels tall.

**Try it:** change 40 to 120 and watch the preview.

## Step 3: it notices the player

Now the enemy gets a second state. It has to decide when to change, and for that there is `if`.

```lua
-- It walks up and down, and stops when you come near
local enemy = hod.enemy("my_enemy")

enemy.first = "walk"

enemy.states.walk = function(me)
  me:patrol(40)
  if me:distance("player") < 160 then
    return "notice"
  end
end

enemy.states.notice = function(me)
  me:stop()
  me:face("player")
  me:say("!")
end
```

- `enemy.first = "walk"` says which state it begins with. You need this line as soon as there are two states.
- `me:distance("player")` is a **question**. The answer is a number: how many pixels away the player is.
- `if … then … end` does the lines in between only when it is true. `<` means "less than", `>` means "more than".
- `return "notice"` goes to the state `notice`. Its name stands in quotes.
- `me:say("!")` shows a small bubble, in the preview only. That is handy for seeing what your enemy is up to.

## Step 4: it runs after the player

```lua
-- It notices you, runs after you, and gives up when you get away
local enemy = hod.enemy("my_enemy")

enemy.first = "walk"

enemy.states.walk = function(me)
  me:patrol(40)
  if me:distance("player") < 160 then
    return "notice"
  end
end

enemy.states.notice = function(me)
  me:stop()
  me:face("player")
  me:say("!")
  me:wait(0.5)
  return "chase"
end

enemy.states.chase = function(me)
  me:walk_toward("player", 90)
  if me:distance("player") > 300 or me:ledge_ahead() then
    return "walk"
  end
end
```

- `me:wait(0.5)` waits half a second. Then the state goes on with the next line.
- `me:walk_toward("player", 90)` walks to the player. The speed comes second.
- `or` means: one of the two is enough. `me:ledge_ahead()` asks whether the floor ends in front of it, or goes down by one block or more. So it doesn't fall down while it runs. If it should walk down such a step, use `me:walk_forward` instead of `me:patrol`, and leave `me:ledge_ahead()` out of the question.

Why does it notice at 160 but give up only at 300? If both numbers were the same, it would change its mind all the time.

## Step 5: it attacks

An attack is easier to play against when you can see it coming. So it has three parts: it winds up, it jumps at you, it rests.

```lua
-- It chases you and lunges at you
local enemy = hod.enemy("my_enemy")

enemy.first = "walk"

enemy.states.walk = function(me)
  me:patrol(40)
  if me:distance("player") < 160 then
    return "chase"
  end
end

enemy.states.chase = function(me)
  me:walk_toward("player", 90)
  if me:distance("player") < 70 then
    return "attack"
  end
  if me:distance("player") > 300 or me:ledge_ahead() then
    return "walk"
  end
end

enemy.states.attack = function(me)
  -- it winds up
  me:stop()
  me:face("player")
  me:wait(0.4)
  -- it lunges
  me:jump(20)
  me:walk_forward(220)
  me:wait(0.4)
  -- it rests
  me:stop()
  me:wait(0.8)
  return "chase"
end
```

- Touching your enemy hurts the player. So a fast lunge is already an attack.
- A walk goes on until you give the next order. That is why `me:walk_forward(220)` followed by `me:wait(0.4)` runs for 0.4 seconds, and `me:stop()` ends it.
- `me:jump(20)` jumps 20 pixels high. It only works while the enemy stands on the ground.

## Step 6: it shoots

```lua
-- It chases you, lunges at you, and throws a bone from far away
local enemy = hod.enemy("my_enemy")

enemy.first = "walk"

enemy.states.walk = function(me)
  me:patrol(40)
  if me:distance("player") < 200 then
    return "chase"
  end
end

enemy.states.chase = function(me)
  me:walk_toward("player", 60)
  if me:distance("player") > 100 and me:every(2) then
    me:shoot("bone", {speed = 180, angle = 30})
  end
  if me:distance("player") < 70 then
    return "attack"
  end
  if me:distance("player") > 300 or me:ledge_ahead() then
    return "walk"
  end
end

enemy.states.attack = function(me)
  me:stop()
  me:face("player")
  me:wait(0.4)
  me:jump(20)
  me:walk_forward(220)
  me:wait(0.4)
  me:stop()
  me:wait(0.8)
  return "chase"
end
```

- `me:every(2)` is true once every 2 seconds. Without it the enemy would shoot 60 times a second.
- `and` means: both have to be true.
- `me:shoot("bone", {speed = 180, angle = 30})` throws a bone. `angle` says how steep: 0 is straight ahead, 90 is straight up.
- `"bone"` is one of the game's own shots. It belongs to the DLC *Origins*: players without that DLC see no bone. Your enemy can also have shots of its own. Make one on the **Shots** tab and write its name here.

## Step 7: it shows its animations

So far your enemy slides around with one picture. Give it more animations on the **Animations** tab. This script needs three, with the names `stand`, `walk` and `bite`.

```lua
-- The same enemy with its animations. It needs three: stand, walk and bite
local enemy = hod.enemy("my_enemy")

enemy.first = "walk"

enemy.states.walk = {
  on_enter = function(me)
    me:play("walk")
  end,
  each_frame = function(me)
    me:patrol(40)
    if me:distance("player") < 160 then
      return "chase"
    end
  end,
}

enemy.states.chase = {
  on_enter = function(me)
    me:play("walk")
  end,
  each_frame = function(me)
    me:walk_toward("player", 90)
    if me:distance("player") < 50 then
      return "attack"
    end
    if me:distance("player") > 300 or me:ledge_ahead() then
      return "walk"
    end
  end,
}

enemy.states.attack = function(me)
  me:stop()
  me:face("player")
  me:play("stand")
  me:wait(0.4)
  me:attack("bite")
  me:wait(0.6)
  me:play("stand")
  me:wait(0.6)
  return "chase"
end
```

An animation has to be started **once**. If you start it 60 times a second, you only ever see its first picture. That is why a state can have two parts:

- `on_enter` runs once, when the state begins.
- `each_frame` then runs again and again, as you know it.

The state `attack` doesn't need this. Its lines run only once, because it waits in between and then leaves.

`me:attack("bite")` plays an animation too, and for a moment your enemy hurts wherever its body is. Should the bite reach farther than its body? On the **Frames** tab, add a second box to the biting pictures and tick **Box 1 is its attack box**.

![A click on Show its states draws the states and where each one leads](../tools/editor/static/enemy_guide/2_states.png)

**That's it.** Click **Save**, then **Preview in game** to meet your enemy. To use it, open your level in the Level Editor and place it like any other enemy.

## How do I …?

Each answer is a piece to put **inside a state**, between `function(me)` and `end`. Where an answer needs more than that, it is a whole script.

### … make it jump now and then?

```lua state
me:patrol(40)
if me:every(1) and me:chance(50) then
  me:jump(48)
end
```

Once a second it tosses a coin. `me:chance(50)` is true in 50 of 100 cases.

### … make it jump over walls?

```lua state
me:walk_toward("player", 90)
if me:wall_ahead() then
  me:jump(60)
end
```

### … do something every few seconds?

```lua state
me:stop()
if me:every(3) then
  me:turn()
end
```

The first time is at once, when the state begins. Write only one `me:every` in a line.

### … wait a different time each time?

```lua state
me:stop()
me:wait(me:random(0.5, 2))
me:jump(30)
me:wait(0.5)
```

### … shoot three shots at once?

```lua state
me:stop()
me:face("player")
if me:every(2) then
  me:shoot("fireball", {speed = 150, angle = 25})
  me:shoot("fireball", {speed = 150})
  me:shoot("fireball", {speed = 150, angle = -25})
end
```

Three shots at once and eight in a second are the most one enemy fires. It leaves out the rest. (An enemy's file can raise that: `own.limits`.)

### … shoot right at the player?

```lua state
me:stop()
me:face("player")
if me:every(2) then
  local ahead = math.abs(me:dx("player"))
  local up = -me:dy("player")
  me:shoot("fireball", {speed = 180, angle = math.deg(math.atan(up, ahead))})
end
```

`me:dx` says how far to the side the player is, `me:dy` how far below. The last line turns that into an angle. You can copy it as it is.

### … make it fly?

```lua state
me:gravity(false)
me:fly_toward("player", 60)
```

`me:gravity(false)` keeps it from falling. With `me:walls(false)` it also flies through walls.

**Hung in the air in a level?** Say `me:gravity(false)` right at the start of its first state, before any `if` or `me:wait`. Then it starts exactly where you put it. Otherwise the game puts it on the floor under it as the stage begins.

### … keep it near its place?

```lua state
me:leash(120)
me:patrol(40)
```

"home" is the place where you put it in the level. `me:leash(120)` never lets it go farther than 120 pixels from there, to the left or right. `me:patrol` turns around at that end, as at a wall, so the enemy walks up and down near its place. When it chases the player with `me:walk_toward`, it stops there.

### … make it walk to one end and stay there?

```lua state
me:leash(120)
if math.abs(me:dx("home")) > 115 then
  me:stop()
else
  me:patrol(40)
end
```

It stops a little before the end of its leash, where `me:patrol` would turn it around. Older versions of the tools and of OpenHoD stopped a patrol there by themselves.

### … make it run away when I come close?

```lua state
if me:distance("player") < 120 then
  me:walk_away("player", 80)
else
  me:stop()
  me:face("player")
end
```

`else` is for all other cases.

### … let it attack only when it can see me?

```lua state
me:stop()
if me:sees_player() and me:every(2) then
  me:face("player")
  me:shoot("axe", {speed = 180, angle = 45})
end
```

`me:sees_player()` is true when no wall stands between the two. It doesn't matter which way the enemy looks, or how far away you are. The preview always answers true, even with a wall between you. Try the wall in the game.

### … make it react when I hit it?

```lua state
me:patrol(40)
if me:was_hit() then
  me:face("player")
  me:jump(40)
end
```

Nobody hits it in the preview. Try this one in the game. `me:was_hit()` also says yes when your weapon touches the enemy's own attack box (its sword or fist), though it lost no HP. To count real hits, compare its HP.

### … make it angry when it has little HP?

```lua
local enemy = hod.enemy("my_enemy")

enemy.first = "calm"

enemy.states.calm = function(me)
  me:walk_toward("player", 40)
  if me:hp_percent() < 50 then
    return "angry"
  end
end

enemy.states.angry = function(me)
  me:walk_toward("player", 110)
  if me:every(1.5) then
    me:shoot("fireball", {speed = 200})
  end
end
```

It never leaves `angry`, because there is no `return` in it.

### … let it count or remember something?

```lua
local enemy = hod.enemy("my_enemy")

enemy.first = "hop"
enemy.values = {hops = 0}

enemy.states.hop = function(me)
  me:face("player")
  me:jump(30)
  me:walk_forward(60)
  me:wait(0.7)
  me.hops = me.hops + 1
  if me.hops == 3 then
    me.hops = 0
    return "rest"
  end
end

enemy.states.rest = function(me)
  me:stop()
  me:wait(1.5)
  return "hop"
end
```

`me.hops` is a value of your own. Mind the **dot**: orders have a `:`, your own values have a `.`. `enemy.values` says what they start with. Each enemy has its own.

### … do something only once?

```lua
local enemy = hod.enemy("my_enemy")

enemy.states.guard = {
  on_enter = function(me)
    me:stop()
    me:say("Halt!")
  end,
  each_frame = function(me)
    me:face("player")
  end,
}
```

### … make it vanish and come back behind me?

```lua state
me:stop()
me:hide()
me:wait(1)
if me:has_player() then
  if me:dx("player") > 0 then
    me:teleport(me:dx("player") + 60, 0)
  else
    me:teleport(me:dx("player") - 60, 0)
  end
end
me:show()
me:face("player")
me:wait(2)
```

While it is hidden, it can't hurt anyone and nobody can hit it.

### … make a ghost?

```lua state
me:opacity(50)
me:harmless(true)
me:gravity(false)
me:walls(false)
me:fly_toward("player", 40)
```

`me:opacity(50)` makes it half see-through. With `me:harmless(true)` touching it doesn't hurt, but you can still hit it.

### … play a sound?

```lua state
me:patrol(40)
if me:every(4) then
  me:sound("SE_EN_ZOMBI_COME")
end
```

The button **Sounds…** above the script lists the game's sounds, plays them, and writes the one you pick into the script. Sounds you added to your enemy work too, by their names.

### … make it harder on Hard?

```lua state
local speed = 60
if me:hard_mode() then
  speed = 100
end
me:walk_toward("player", speed)
```

`local speed = 60` gives a number a name. Then you can use it, and change it in one place.

### … make it bigger or smaller?

```lua state
me:scale(1.5)
me:patrol(30)
```

This changes only the picture. The boxes that hit and get hit stay as they were.

## When something goes wrong

The page checks your script while you type. Mistakes stand in a list under the script, each with its line. Click one to go there.

![A mistake in the list, and its line marked in the script](../tools/editor/static/enemy_guide/3_mistake.png)

These are the ones you will meet most often.

**A word is spelt wrong.** The page guesses what you meant.

```lua wrong
local enemy = hod.enemy("my_enemy")
enemy.states.walk = function(me)
  me:wlak_forward(60)
end
```

> Mistake, line 3: there is no me:wlak_forward; did you mean me:walk_forward?

**A dot instead of a colon.** Orders and questions have a `:`.

```lua wrong
local enemy = hod.enemy("my_enemy")
enemy.states.stand = function(me)
  me.stop()
end
```

> Mistake, line 3: write me:stop(...), with a colon

**An `end` is missing.** Each `function`, `if` and `for` needs its own `end`. The page names the one that has none.

```lua wrong
local enemy = hod.enemy("my_enemy")
enemy.states.walk = function(me)
  me:patrol(40)
  if me:wall_ahead() then
    me:jump(40)
end
```

> Mistake, line 6: `function` in line 2 has no `end`: the script ends before it

It names the `function`, but the forgotten one belongs to the `if`. Lines that are moved in evenly make such things easy to see.

**The `then` is missing.**

```lua wrong
local enemy = hod.enemy("my_enemy")
enemy.states.walk = function(me)
  if me:wall_ahead()
    me:jump(40)
  end
end
```

> Mistake, line 4: `then` is missing here: there is "me" instead

**The name of a state is spelt in two ways.** Capital letters count too.

```lua wrong
local enemy = hod.enemy("my_enemy")
enemy.first = "walk"
enemy.states.walk = function(me)
  me:patrol(40)
  if me:distance("player") < 100 then
    return "chse"
  end
end
enemy.states.chase = function(me)
  me:walk_toward("player", 90)
end
```

> Mistake, line 6: there is no state "chse"; did you mean "chase"?

**Nothing says where to begin.** With two states or more, it needs `enemy.first`.

```lua wrong
local enemy = hod.enemy("my_enemy")
enemy.states.walk = function(me)
  me:patrol(40)
  if me:wall_ahead() then return "rest" end
end
enemy.states.rest = function(me)
  me:stop()
  me:wait(1)
  return "walk"
end
```

> Mistake, line 1: the first state is not set (.first = "walk")

**The enemy has no animation of that name.** Compare it with the **Animations** tab. In the script the names are in small letters, with `_` for a space.

```lua wrong
local enemy = hod.enemy("my_enemy")
enemy.states.attack = function(me)
  me:attack("bit")
  me:wait(1)
end
```

> Mistake, line 3: me:attack: this enemy has no animation "bit"; did you mean "bite"?

**It wants to shoot all the time.** This is no mistake, but hardly what you meant.

```lua wrong
local enemy = hod.enemy("my_enemy")
enemy.states.stand = function(me)
  me:shoot("bone", {speed = 180})
end
```

> Look at this, line 3: me:shoot in every frame: an enemy fires at most 8 shots a second, the rest are left out; put it in an `if me:every(1) then`

**You use a value that was never set.** Give it a start in `enemy.values`.

```lua wrong
local enemy = hod.enemy("my_enemy")
enemy.states.stand = function(me)
  if me.angry then
    me:turn()
  end
end
```

> Look at this, line 3: me.angry is never set

And some things the page can't know:

- **The animation stands still.** It is started in every frame. Put `me:play` into `on_enter` (step 7).
- **It never leaves a state.** Look for the `return`. Is the number in the `if` one that can happen?
- **It falls through the floor.** On the **Behaviour** tab it needs a collision box and gravity.
- **You can't hit it, and it doesn't hurt you.** One of its pictures has no box 0. Add it on the **Frames** tab.
- **It dies at once in the game, and so do all others of its kind.** That is a mistake that shows only while the script runs. It switches the script off until you start the game again. The preview finds many of these. It says "after … s it stopped" and names the line.

## Everything an enemy can do

You don't have to remember any names. Write `me:` and a list opens. **What can I write?** above the script shows all calls with a short text, and a button that writes each one for you.

![What can I write? beside the script](../tools/editor/static/enemy_guide/4_what.png)

The reference has the same calls with all details, and what is different for copies of the game's enemies: [all calls](research/ENEMY_LUA_CALLS.md).

**Start from an example…** above the script has six small enemies: one that walks, one that throws, one that chases, one that flies, one that hops, and a boss with two phases. Change them as you like. That is the quickest way to learn.
