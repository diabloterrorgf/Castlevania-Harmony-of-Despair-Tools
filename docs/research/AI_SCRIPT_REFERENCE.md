<!-- Made by tools/docs_ai_reference.py; edit that script or tools/hodlib/luaenemy.py, not this file -->

# The old AI language and its Lua

Before 2026-12-23 an enemy's AI was written in a language of the tools' own. It is gone from the pages: such an AI opens as Lua, and stays as it was until you change its text. This list is for reading old files. **What each call does stands in one place only: [ENEMY_LUA_CALLS.md](ENEMY_LUA_CALLS.md).** To learn it: [the guide](../ENEMY_LUA_GUIDE.md).

- `hodtools enemy-script convert FILE.txt` turns a whole old script into Lua.
- `state NAME:` is `enemy.states.NAME = function(me)`, `goto NAME` is `return "NAME"`, `every 2:` is `if me:every(2) then`, `#` is `--`.
- Old speeds are pixels a frame, Lua's are pixels a second: times 60.
- In the old language 0 counted as no, a value never set was 0, and dividing by 0 gave 0. The converter writes that out where it matters.
- `placement(N)` is `me:setting("its name in the Level Editor")`. `carrying` was the Harpy's only. `spawn` never worked.

| Old line | In Lua |
|---|---|
| `move stop` | `me:stop()` |
| `move toward player 1.5` | `me:walk_toward("player", 90)` |
| `move away player 1` | `me:walk_away("player", 60)` |
| `move forward 1` | `me:walk_forward(60)` |
| `move home 1` | `me:go_home(60)` |
| `move patrol 1` | `me:patrol(60)` |
| `move fly toward player 1` | `me:fly_toward("player", 60)` |
| `move hover 1` | `me:hover()` |
| `move path 1` | `me:follow_path(60)` |
| `gravity off` | `me:gravity(false)` |
| `walls off` | `me:walls(false)` |
| `leash 200` | `me:leash(200)` |
| `face player` | `me:face("player")` |
| `turn` | `me:turn()` |
| `jump 48` | `me:jump(48)` |
| `anim 1` | `me:play("animation_1")` |
| `attack 2` | `me:attack("animation_2")` |
| `attack own 1` | `me:own_attack(1)` |
| `own state 1` | `me:own_state(1)` |
| `form 2` | `me:form(2)` |
| `shoot "axe" speed 3 angle 20` | `me:shoot("axe", {speed = 180, angle = 20})` |
| `velocity 1, 0` | `me:velocity(60, 0)` |
| `offset 0, 4` | `me:offset(0, 4)` |
| `opacity 50` | `me:opacity(50)` |
| `rotate 45` | `me:rotate(45)` |
| `scale 2` | `me:scale(2)` |
| `show` | `me:show()` |
| `hide` | `me:hide()` |
| `sound 98` | `me:sound("SE_EN_D_TROOPER_UMAASHI")` |
| `voice "VX_PROS_ATK"` | `me:voice("VX_PROS_ATK")` |
| `effect 2` | `me:effect(2)` |
| `teleport 32, 0` | `me:teleport(32, 0)` |
| `teleport home` | `me:teleport_home()` |
| `harmless on` | `me:harmless(true)` |
| `heal` | `me:heal()` |
| `hitbox 8, -22, 48, -16` | `me:attack_box(8, -22, 48, -16)` |
| `hitbox frame 0` | `me:attack_box_of_frame(0)` |
| `say "!"` | `me:say("!")` |
| `wait 0.5` | `me:wait(0.5)` |

| Old value | In Lua |
|---|---|
| `distance(player)` | `me:distance("player")` |
| `distance(home)` | `me:distance("home")` |
| `dx(player)` | `me:dx("player")` |
| `dy(player)` | `me:dy("player")` |
| `dx(home)` | `me:dx("home")` |
| `dy(home)` | `me:dy("home")` |
| `facing_player` | `me:facing_player()` |
| `on_ground` | `me:on_ground()` |
| `wall_ahead` | `me:wall_ahead()` |
| `ledge_ahead` | `me:ledge_ahead()` |
| `hp` | `me:hp()` |
| `hp_percent` | `me:hp_percent()` |
| `time_in_state` | `me:time_in_state()` |
| `anim_done` | `me:animation_done()` |
| `players` | `me:players()` |
| `vx` | `me:vx() / 60` |
| `vy` | `me:vy() / 60` |
| `frame_time` | `me:frame_time()` |
| `hard_mode` | `me:hard_mode()` |
| `hit` | `me:was_hit()` |
| `in_water` | `me:in_water()` |
| `sees_player` | `me:sees_player()` |
| `has_path` | `me:has_path()` |
| `anim_frame` | `me:animation_frame()` |
| `room_left` | `me:room_left()` |
| `room_right` | `me:room_right()` |
| `own_running` | `me:own_state_running()` |
| `room` | `me:room()` |
| `room(player)` | `me:room("player")` |
| `chance(25)` | `me:chance(25)` |
| `random(1, 3)` | `me:random(1, 3)` |
| `randint(0, 3)` | `me:random_int(0, 2)` |
