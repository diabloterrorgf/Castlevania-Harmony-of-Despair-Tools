---@meta
-- hod.* API for LuaLS (sumneko Lua) and EmmyLua: made by tools/hodlib/luals_gen.py from the "API index" at the end of
-- docs/research/behaviour_api/BEHAVIOUR_API_SPEC.md. Do not edit: change the spec's index and run the generator again.
-- Spec version: v0.75


---A sprite value from hod.sprite, hod.texture or hod.body_sprite.
---@alias Sprite integer

---Element and status bits (hod.elements), or 0.
---@alias ElementMask integer

---A mask of hod.elements bits, or a list of their names ({"fire", "holy"}).
---@alias Elements integer|string[]

---A cast kind 1-11 or its hod.cast_kinds name.
---@alias CastKind integer|"weapon"|"subweapon"|"soul"|"dark_magic"|"spell"|"glyph"|"spirit"|"beast"|"weapon_skill"|"martial_art"|"union"

---An item type 1-15 or its hod.item_kinds name.
---@alias ItemKind integer|"money"|"hearts"|"weapon"|"armor"|"subweapon"|"soul"|"darkmagic"|"spell"|"glyph"|"spirit"|"beast"|"martial"|"consumable"|"special"

---A status: a name, or 0 poison, 1 curse, 2 stone.
---@alias Status integer|"poison"|"curse"|"stone"

---How a cast or item event ends: the game's own way, the script's, or refused.
---@alias CastAnswer "native"|"handled"|"refuse"

---"debug" lines are written only in debug mode.
---@alias LogLevel "debug"|"info"|"warn"|"error"

---An exact draw layer (not with list).
---@alias DrawLayer "far"|"bg"|"characters"|"front"|"front_pers"

---A menu screen name (hod.menu_screens).
---@alias MenuScreenName "select"|"equip"|"martial"|"menu-823E6340"|"menu-823F4090"|"menu-82434480"|"menu-8243A600"|"select-confirm"

---A rectangle for hod.debug.box: corners, x/y/w/h, or a list {x, y, w, h}.
---@alias Box {x0: number, y0: number, x1: number, y1: number}|{x: number, y: number, w: number, h: number}|number[]

---A field name for hod.get / hod.set. Players: the Player fields and "equip.0"-"equip.14" (item id in that slot, 0 empty). A host character of this mod adds its template's fields (state, next_state, motion, ...), velocity.x/y, grounded, crouching, seat, move.*. Enemies and shots: their class fields, then the catalogued fields of their base and template. Unknown names raise.
---@alias FieldName "hp"|"hp_max"|"mp"|"mp_max"|"is_local"|"alive"|"index"|"x"|"y"|"feet_x"|"feet_y"|"box_left"|"box_top"|"box_right"|"box_bottom"|"facing"|"scale_x"|"scale_y"|"guard"|"held"|"int"|"atk"|"weapon_atk"|"str"|"def"|"lck"|"con"|"mnd"|"character"|"body.frame"|"body.anim"|"playtime"|"equip.0"|"equip.1"|"equip.2"|"equip.3"|"equip.4"|"equip.5"|"equip.6"|"equip.7"|"equip.8"|"equip.9"|"equip.10"|"equip.11"|"equip.12"|"equip.13"|"equip.14"|"velocity.x"|"velocity.y"|"grounded"|"crouching"|"seat"|"move.walk_speed"|"move.jump_velocity"|"move.gravity_scale"|"move.air_jumps_max"|"state"|"next_state"|"motion"|"vx"|"vy"|"target_x"|"target_y"|"death_ticks"|"on_floor"|"wall_left"|"wall_right"|"marker"|"owner"|"level"|"struck"|"ends"|string

---An engine object handle (opaque userdata). A stale handle reads nil and most calls answer false or nil.
---@class Handle

---A player handle. Reading p.<field> is the same as hod.get(p, "<field>"); nil when it can't be read now.
---@class Player : Handle
---@field index integer The player number.
---@field character integer? The character id the game runs this player as (the select screen's number; a host seat's own id).
---@field hp number Current HP.
---@field hp_max number Max HP.
---@field mp number Current MP.
---@field mp_max number Max MP.
---@field is_local boolean This machine's own player.
---@field alive boolean The player is alive.
---@field x number World x of the body box's centre (where the game draws cast art), not the feet.
---@field y number World y of the body box's centre: about half the body's height above the feet.
---@field feet_x number The middle of the body box's bottom edge, x (the Level Editor's frame).
---@field feet_y number The middle of the body box's bottom edge, y: the point the player stands on.
---@field box_left number The body box's left side in world pixels.
---@field box_top number The body box's top in world pixels.
---@field box_right number The body box's right side in world pixels.
---@field box_bottom number The body box's bottom in world pixels (equals feet_y).
---@field facing integer 1 facing right, -1 facing left.
---@field scale_x number The body sprite's x scale.
---@field scale_y number The body sprite's y scale.
---@field guard integer The hand that is guarding: 0, 1, or -1 for none.
---@field held integer This machine's player: its held game buttons (the input event's bits); 0 for other players.
---@field int number? INT total with every modifier (a game call: nil outside a handler that runs game code).
---@field atk number? ATK total with every modifier (a game call).
---@field weapon_atk number? The equipped weapon's own ATK (a game call).
---@field str number? STR total with every modifier.
---@field def number? DEF total with every modifier.
---@field lck number? LCK total with every modifier.
---@field con number? CON total with equipment and timed effects (hod.modifier can't change it).
---@field mnd number? MND total with equipment and timed effects (hod.modifier can't change it).
---@field playtime integer The save's play time.
---@field body {frame: integer, anim: integer?}? p.body.frame: the frame the game last drew the body with; nil right after an animation restart. p.body.anim (v0.75): the animation the body plays now (the anim event's clip).

---An enemy handle (any enemy; calls that change one take only the mod's own enemies).
---@class Enemy : Handle
---@field x number World x.
---@field y number World y.
---@field vx number Velocity x (px/s).
---@field vy number Velocity y (px/s).
---@field facing integer 1 right, -1 left.
---@field hp number Current HP.
---@field hp_max number Max HP.
---@field alive boolean The enemy is alive.
---@field target_x number x of the point its AI targets.
---@field target_y number y of the point its AI targets.
---@field death_ticks integer Ticks into its death sequence.
---@field on_floor integer Non-zero while it stands on a floor.
---@field wall_left integer Non-zero when a wall touches its left side.
---@field wall_right integer Non-zero when a wall touches its right side.

---A shot handle. Fields read only on a shot of the mod's declared shot modules; the game's own shots read nil.
---@class Shot : Handle
---@field x number World x.
---@field y number World y.
---@field vx number Velocity x (px/s).
---@field vy number Velocity y (px/s).
---@field marker integer The marker the shot was made with (hod.enemy_shot's marker).
---@field owner Handle? The player or enemy that owns it.
---@field level integer The shot's level.
---@field struck integer How many times it has struck.
---@field ends integer Ends the template asked for while hod.shot_keep held it.

---An actor handle (a stage gimmick). No named fields.
---@class Actor : Handle

---A handle from a rule, claim, modifier, hold or box call; give it to hod.withdraw.
---@class Rule : Handle

---A playing sound from hod.sound.
---@class SoundHandle : Handle

---A read-only view of a `bins` file (hod.bytes).
---@class Bytes

---A read-only view of a `data` JSON file: v.key, v[1], #v, pairs(v). Writes raise.
---@class DataView

---An object's own table (hod.vars): v.key, v.key = value; lives until the object is removed.
---@class Vars

---The options of hod.on. Unknown keys raise.
---@class OnOpts
---@field order? integer Chain order, -1000000 to 1000000 (lower runs first; default 0).
---@field filter? EventFilter Run only for matching events; a key the event doesn't read raises.
---@field result? CastAnswer item_use / pickup: the answer when a run returns none (default "native"; non-native only at load).
---@field miss? CastAnswer cast / item_use / pickup: the answer when the handler can't run (busy, error). Default: result. Load only.

---Filter keys; each event reads only some (see its event line).
---@class EventFilter
---@field player? Player|true A player handle, or true for every player's own frame / tick.
---@field character? string The local name of one of this mod's host characters.
---@field kind? any spawn/remove/death: "player"|"enemy"|"actor"|"shot"; cast events: a CastKind; item events: an ItemKind.
---@field index? integer The skill or item index (0 or more).
---@field how? "button"|"pickup" item_use only.
---@field screen? MenuScreenName menu only.
---@field enemy? string think / dying: the id of one of this mod's enemy lines.
---@field shot? string shot_think: the id of one of this mod's shot lines.

---What a hurt handler may return.
---@class HurtAnswer
---@field amount? number The new damage (0 to 1e9).
---@field cancel? boolean No hit at all (no reaction); ends the chain.
---@field strip_status? Elements Status bits removed from the hit.
---@field absorb? boolean The hit heals instead (only the answer of the mod that declared the target).

---What an input handler may return.
---@class InputAnswer
---@field consume? boolean The game sees no buttons this read.
---@field buttons? integer The held word to use instead.
---@field pressed? integer With buttons: the pressed word (default: the edge against the last held).
---@field released? integer With buttons: the released word (default: the edge against the last held).

---What an attack handler may return.
---@class AttackAnswer
---@field add_elements? Elements Element or status bits added to the hit.
---@field scale? number Damage x scale (0-1000; the result is at least 1).
---@field cancel? boolean The hit deals nothing (a whip still breaks candles); ends the chain.

---What a dying handler may return.
---@class DyingAnswer
---@field sequence_ticks? integer The script runs its own death for this many ticks (0-1800), then the base death runs.
---@field template? "beside"|"instead" "beside": the template's think also runs during the sequence.

---What a hurt_react handler may return (nil: the game's reaction).
---@class HurtReactAnswer
---@field state string|integer A script state's id or a native state number of the character.

---hod.state's table (host characters, at load only). Unknown keys raise.
---@class StateDef
---@field id string The script state's id (one of the character's "states").
---@field enter? fun(p: Player, from: any): any Runs when the state starts; from is the state it came from.
---@field update? fun(p: Player, dt: number) Runs each update while in the state.
---@field exit? fun(p: Player, to: any) Runs when the state ends; to is the next state or nil.
---@field display? fun(p: Player, a: integer?, b: integer?) Runs on remote copies (a replay: draw and sounds only).
---@field motion_end? fun(p: Player) Runs when the state's motion ends.
---@field motion? string One of the character's motion names, played on entry.
---@field cancel? table Which inputs may cancel the state (see the spec's host-character sections).
---@field air? boolean An airborne state.
---@field character? string Which host character (left out: the mod's only one).
---@field mirror? boolean|"stream"|"buttons" Send the state to remote copies; "stream" / "buttons" every frame (hod.stream).

---hod.hurt_rule's table (host characters, at load only).
---@class HurtRuleDef
---@field character? string Which host character.
---@field kind? integer|integer[]|"any" The hurt kind(s) 1-13, or "any".
---@field native? integer The native reaction state 26-30.
---@field from? string|integer Only from this state (script id or native number).
---@field state string|integer The state to go to instead.

---hod.claim_skill's table.
---@class ClaimOpts
---@field kind CastKind The cast kind.
---@field index integer The skill index.
---@field result? CastAnswer The answer while claimed.
---@field mp_cost? number MP cost of the claimed cast.
---@field player? Player Only this player (not with character).
---@field order? integer Chain order.
---@field character? string Only this host character of the mod (not with player, not on an added row).

---hod.damage_rule's table: one of cancel, scale, set or absorb.
---@class DamageRuleOpts
---@field target Player|Enemy A player, or one of the mod's own live enemies (cancel / scale / set only).
---@field when? {elements?: Elements, status?: Elements} Only hits with these bits.
---@field cancel? boolean The hit is dropped.
---@field scale? number Damage x scale.
---@field set? number Damage set to this.
---@field absorb? boolean Players: the hit heals instead.
---@field strip_status? Elements Status bits removed from the hit.
---@field seconds? number The rule lasts this long.
---@field order? integer Chain order.
---@field after_hit_seconds? number Only within this long (1/60-60 s) after the target's last hit that took HP.
---@field heals? true|"only" Players: also (or only) the heals that reach the damage hook.

---hod.attack_rule's table: add_elements or scale is needed.
---@class AttackRuleOpts
---@field player Player Whose native swings it covers.
---@field add_elements? Elements Bits added to each covered hit.
---@field scale? number Damage x scale (0-1000).
---@field hits? integer Ends after this many covered swings.
---@field seconds? number Ends after this long.
---@field order? integer Chain order.

---hod.modifier's table.
---@class ModifierOpts
---@field stat string "mp_gain", "str", "int", "def", "lck", "atk", "mp_regen", "speed", "jump", "attack_speed", "backdash", "kick", "air_jumps", "can_kick", "air_backdash", "subweapon_cost", "gravity", or "ability.<name or 1-43>".
---@field player? Player Only this player.
---@field add? number Added after scale.
---@field scale? number Multiplies the value.
---@field source? "hit"|"curse"|"item"|"hearts"|"other" mp_gain only: which gains it changes.
---@field weapon? integer atk only: just this weapon index (0-65535).
---@field item? integer subweapon_cost only: just this item id.
---@field at_least? number The value after this modifier is held at or above this.
---@field at_most? number The value after this modifier is held at or below this.
---@field round? "none"|"floor"|"ceil"|"nearest" Rounding after scale and add, before the limits.
---@field seconds? number The modifier lasts this long.
---@field order? integer Chain order.

---hod.set_modifier's table.
---@class SetModifierOpts
---@field add? number New add.
---@field scale? number New scale.
---@field at_least? number|false New lower limit; false clears it.
---@field at_most? number|false New upper limit; false clears it.
---@field round? "none"|"floor"|"ceil"|"nearest" New rounding.

---hod.body_override's table (no table: cleared).
---@class BodyOverrideOpts
---@field frame_map? table<integer, integer> {[from] = to}: body frames drawn as other frames.
---@field palette? integer Palette row 0-255.
---@field palette_of? string Use this loaded resource's palette table (with frame_map frames).
---@field hide? boolean Do not draw the body.
---@field tint? integer|table 0xRRGGBB, or {c1, ..., c8, period = seconds}: colours blended in turn.

---hod.strike's table. Unknown keys raise.
---@class StrikeOpts
---@field owner Player This machine's live player (strikes hit only on the caster's machine).
---@field x number Centre x (world).
---@field y number Centre y (world).
---@field hw number Half width (1-4096 px).
---@field hh number Half height (1-4096 px).
---@field power number The damage the game takes (above 0, at most 1e6; an ally strike: below 0).
---@field elements? Elements Element and status bits.
---@field ["repeat"] number? The repeat-hit window (0-2 s, default 1). A Lua keyword: write ["repeat"] = s.
---@field key? integer 0-127: strikes with one key share a target's repeat-hit window.
---@field life? number 0.01-0.5 s (default 0.12).
---@field regions? boolean Clip to the stage, one strike per collision region.
---@field target? Enemy Re-centre on this enemy's nearest box each frame (not with regions).
---@field min_y? number With target: the box's top is clipped at this y.
---@field team? "player"|"ally" "ally" with power below 0: heals other players.
---@field status_seconds? number 0.1-3600, elements with stone: an enemy this strike stones is turned back after it (every machine).

---hod.hurtbox's table.
---@class HurtboxOpts
---@field owner Player Whose box.
---@field box number[] {l, t, r, b} in px from the feet point, y down (replace), or deltas (grow), or the touch box.
---@field crouch? number[] {l, t, r, b} while crouched.
---@field mode? "replace"|"grow"|"touch" Default "replace". "touch" only reports touches (the hurtbox_touch event).
---@field team? "enemy"|"player" touch: who touches it (default "enemy": the players' attacks).
---@field ["repeat"] number? touch: one source once in this time (0-5 s, default 0.5). Write ["repeat"] = s.

---hod.cast_skill's table. Unknown keys raise.
---@class CastSkillOpts
---@field player Player This machine's player, from its own update.
---@field kind CastKind The cast kind ("martial_art" performs the character's own art and returns true).
---@field index integer 0-0xFFFF.
---@field level? integer 0-98, 0-based (default 0).
---@field x? number Default p.x.
---@field y? number Default p.y.
---@field dir? integer 1 right or -1 left (default p.facing).

---hod.draw's options. Unknown keys raise.
---@class DrawOpts
---@field relative? "after_body"|"before_body"|"world" Draw after (default) or before the body.
---@field blend? "alpha"|"add" Default "alpha".
---@field scale_x? number 1/64..64.
---@field scale_y? number 1/64..64.
---@field angle? number Radians.
---@field opacity? number 0..1.
---@field flip? boolean Mirror the frame.
---@field tint? integer 0xRRGGBB.
---@field pivot_x? number Pivot x (texels).
---@field pivot_y? number Pivot y (texels).
---@field depth? number -1e6..1e6; never below the body's own depth.
---@field list? integer Render list 0-6; raised only, never lowered (not with layer).
---@field layer? DrawLayer An exact layer (not with list).
---@field palette? integer Palette row 0-255.
---@field palette_of? string Use this loaded resource's palette table.
---@field space? "world"|"screen" "screen": pixels of a 1280x720 view, 0, 0 top-left.
---@field snap? boolean World space: land on whole back-buffer pixels so small text doesn't shimmer.

---hod.draw_quads's table.
---@class DrawQuadsOpts
---@field source table {sprite, frame} or {texture = id}.
---@field verts table {{x, y, u, v, color}, ...}: 4 corners a quad (top-left, top-right, bottom-right, bottom-left); u/v 0..1; color 0xAARRGGBB.
---@field relative? "after_body"|"before_body"|"world" As hod.draw.
---@field blend? "alpha"|"add" As hod.draw.
---@field layer? DrawLayer As hod.draw.
---@field depth? number As hod.draw.
---@field list? integer As hod.draw.
---@field palette? integer As hod.draw.
---@field palette_of? string As hod.draw.
---@field space? "world"|"screen" As hod.draw.

---hod.menu_draw's options.
---@class MenuDrawOpts
---@field screen MenuScreenName The menu screen ("select-confirm" raises).
---@field name? string The row's key on that screen (default "1"; the same key replaces).
---@field depth? number Relative to the menu's own sprites.
---@field scale_x? number As hod.draw.
---@field scale_y? number As hod.draw.
---@field angle? number As hod.draw.
---@field opacity? number As hod.draw.
---@field flip? boolean As hod.draw.
---@field tint? integer As hod.draw.
---@field blend? "alpha"|"add" As hod.draw.
---@field palette? integer As hod.draw.
---@field pivot_x? number As hod.draw.
---@field pivot_y? number As hod.draw.

---hod.sprite's options.
---@class SpriteOpts
---@field names? string[] 1-4 resource names the game may know the file by (31 bytes each).

---hod.enemy_sprite's table: only the keys given change.
---@class EnemySpriteOpts
---@field anim? integer Animation 0-0xFFFF (restarts it).
---@field flip? boolean Mirrored.
---@field shown? boolean Drawn.
---@field palette? integer Palette 0-0xFFFF.

---hod.shot_sprite's table: only the keys given change.
---@class ShotSpriteOpts
---@field anim? integer Animation 0-0xFFFF (applied only when it differs).
---@field flip? boolean Mirrored.
---@field shown? boolean Drawn.
---@field rotation? number Radians, -1000 to 1000.
---@field scale_x? number 0..100.
---@field scale_y? number 0..100.
---@field hide_layers? boolean Hide the setup's extra layers.

---hod.enemy_shot's table.
---@class EnemyShotOpts
---@field id integer The shot id.
---@field category? integer Default 11.
---@field x? number Default: the enemy's x.
---@field y? number Default: the enemy's y.
---@field power? number Default 1.
---@field attributes? integer Default 0x40000000.
---@field marker? integer Default 0 (read back as the shot's marker).

---hod.spawn_shot's table. kind and id are needed.
---@class SpawnShotOpts
---@field kind integer The game's skill kind 0-11.
---@field id integer 0-0xFFFF.
---@field x? number Default s.x.
---@field y? number Default s.y.
---@field dir? integer Default s's direction, or 1.
---@field level? integer Default s.level.

---hod.actors's table.
---@class ActorsOpts
---@field kind "enemy"|"shot"|"actor"|"player" Which objects ("actor" = gimmicks).
---@field max? integer 1-96 (default 96).

---hod.enemy_boxes's table.
---@class EnemyBoxesOpts
---@field x number Centre x.
---@field y number Centre y.
---@field hw number Half width 0-4096.
---@field hh number Half height 0-4096.
---@field enemy? Enemy Only this enemy's boxes, wherever they are.

---One of hod.enemy_boxes's results.
---@class EnemyBox
---@field enemy Enemy Whose box.
---@field x0 number Bounds, world.
---@field y0 number Bounds, world.
---@field x1 number Bounds, world.
---@field y1 number Bounds, world.
---@field kind "rect"|"circle"|"quad" The shape (the bounds enclose it).
---@field guard boolean A hit there does no damage.
---@field part integer 1-255, stable per body part this session.

---One of hod.collision_boxes's results.
---@class CollisionBox
---@field kind "rect"|"circle"|"quad" The shape.
---@field x0 number Bounds.
---@field y0 number Bounds.
---@field x1 number Bounds.
---@field y1 number Bounds.
---@field cx number Centre x.
---@field cy number Centre y.
---@field r? number Circle radius.
---@field quad? number[] A quad's 8 numbers.
---@field flags integer The raw request word (0x2 attack, 0x8 hittable, 0x10 guard).
---@field list integer The collision list.
---@field query boolean True: an attacker's query.
---@field owner "player"|"enemy"|"other" Whose shape.

---Options of the hod.debug draws.
---@class DebugDrawOpts
---@field space? "world"|"screen" Default "world".
---@field fill? integer box: a see-through fill of this alpha (0-255).
---@field width? number box / line: 1-16 px.
---@field size? number point: 1-32 px.
---@field color? integer text: 0xRRGGBB or 0xAARRGGBB.
---@field scale? number text: 0.25-8.

---hod.debug.record's table. Unknown keys raise.
---@class RecordOpts
---@field player? Player Whose events (default: the event's player).
---@field events? string[] Event names (all when left out).
---@field ticks? integer p's next n updates (1-600, default 60; 0 ends it).

---hod.trace's table.
---@class TraceOpts
---@field player Player Any player, remote copies too.
---@field fields? string[] Up to 16 field names.
---@field state? boolean Also log the state.
---@field next_state? boolean Also log next_state.
---@field ticks? integer 1-600 (default 60; 0 ends it).

---hod.input.hold_for's table.
---@class HoldForOpts
---@field player Player This machine's player.
---@field first "jump"|integer The press held back ("jump" = 0x10).
---@field with "down"|integer The press it waits for ("down" = 0x8).
---@field window? integer 1-3 reads.
---@field when {airborne?: boolean, states?: integer[]} Required: airborne, or one of 1-8 states.

---hod.last_stop's result.
---@class StopRecord
---@field why "time" Why it stopped.
---@field handler string The event, "timer", or the global the engine ran.
---@field nth? integer Which hod.on handler of that event (absent for timers).
---@field ago number Seconds since.
---@field cpu_ms number The cut entry's CPU.
---@field count integer Stops since the last clear.
---@field recent integer Stops in the 10 s up to it.

---@alias HodEvent
---| "frame" # Once a frame (global, p nil); with filter player = p or true, each player's own frame
---| "tick" # Once per 1/60 s of frame time (at most 4 a frame); per player with filter player
---| "before_update" # Before a player's native update
---| "after_update" # After a player's native update
---| "stage_start" # A stage starts; hod.on may also be called here.
---| "stage_end" # A stage ends.
---| "spawn" # An object appears
---| "remove" # An object is removed
---| "death" # An object dies
---| "revive" # A player revives.
---| "input" # This machine's player's buttons, before its native update
---| "cast" # A skill, item, sub-weapon or art starts
---| "cast_preload" # The game preloads a skill's resources ("native" or "handled")
---| "cast_fire" # A handled cast reached the frame the game would make its object
---| "equip" # An equipment slot (0-14) changed
---| "hurt" # Before damage lands
---| "hit" # After an attack lands; strike is the hod.strike that made it, if any.
---| "attack" # A player's own native hit is built
---| "mp_gain" # MP is gained (hod.mp_sources); return the new amount.
---| "mastery" # The game awards mastery; return the new points
---| "subweapon_cost" # The B-slot item's MP cost is read for a throw; return the new cost
---| "anim" # A player's body animation clip or drawn frame changed
---| "draw_body" # A player's body is about to be drawn (a notice; register at load only)
---| "menu" # A menu screen draws (hod.menu_screens code; character on the equipment screen)
---| "store" # The store is ready: "loaded", or "profile" after a profile change
---| "think" # One of the mod's own enemies thinks (instead of or beside its base think)
---| "dying" # One of the mod's own enemies starts dying (once)
---| "shot_think" # One of the mod's own shots thinks
---| "character_spawn" # A host player of the mod's character is made (stage start or join, local and remote)
---| "character_off" # Named by the engine but never sent (the whole mod goes off instead).
---| "state_enter" # A host character enters a state (script id or native number)
---| "state_exit" # A host character leaves a state
---| "land" # A host character's native landing
---| "display" # A remote copy enters a script state (a replay: draw and sounds only)
---| "item_use" # A consumable is about to be used
---| "pickup" # An item is about to be given (x, y: the player's position)
---| "hurt_react" # A host character's native hurt reaction is chosen (Lua only)
---| "hurtbox_touch" # A touch-mode hod.hurtbox was touched: kind "weapon", "subweapon", "strike", "shot", "enemy", "player

---The behaviour API: every call a Lua behaviour script can make.
---@class hod
hod = {}

---The live objects of a kind from the game's table (nil without a stage). Order differs between machines.
---@param opts ActorsOpts
---@return Handle[]?
function hod.actors(opts) end

---Awards 1-16 mastery points (subweapon, glyph, spirit, beast only).
---@param p Player
---@param kind CastKind
---@param index integer
---@param points integer
---@return boolean
function hod.add_mastery(p, kind, index, points) end

---Gives the status at p's drain with the game's checks; seconds 1/60-3600 sets its timer.
---@param p Player
---@param status Status
---@param seconds? number|{seconds: number}
---@return boolean
function hod.add_status(p, status, seconds) end

---Runs fn once after s seconds (1/60 s up to a year); returns the timer id.
---@param s number
---@param fn function
---@return integer
function hod.after(s, fn) end

---What the proxy's enemy code decided in the last complete frame, one record per enemy; the first call is empty.
---@return table[]
function hod.ai_view() end

---Holds this machine's player at (x, y) for up to 600 s; hod.anchor(p) releases.
---@param p Player
---@param x? number
---@param y? number
---@param seconds? number
---@return boolean
function hod.anchor(p, x, y, seconds) end

---The API version.
---@type integer
hod.api = 1

---Adds elements to or scales a player's native swings.
---@param opts AttackRuleOpts
---@return Rule?
function hod.attack_rule(opts) end

---x, y, frame, facing of p n updates ago (0-47).
---@param p Player
---@param n integer
---@return number?
---@return number?
---@return integer?
---@return integer?
function hod.body_history(p, n) end

---Changes how p's body is drawn (frame map, palette, hide, tint); no opts clears it.
---@param p Player
---@param opts? BodyOverrideOpts
---@return boolean
function hod.body_override(p, opts) end

---A sprite value meaning p's own body sprite as drawn; nil for a stale p.
---@param p Player
---@return Sprite?
function hod.body_sprite(p) end

---One of the mod's `bins` files, read-only. Unknown names raise.
---@param name string
---@return Bytes
function hod.bytes(name) end

---This machine's view x0, y0, x1, y1 in stage pixels; nil when none.
---@return number?
---@return number?
---@return number?
---@return number?
function hod.camera() end

---Stops a timer; true when it was one of this mod's live timers.
---@param id integer
---@return boolean
function hod.cancel(id) end

hod.cast_kinds = {}
---Cast kind: beast.
---@type integer
hod.cast_kinds.beast = 8

---Cast kind: dark magic.
---@type integer
hod.cast_kinds.dark_magic = 4

---Cast kind: glyph.
---@type integer
hod.cast_kinds.glyph = 6

---Cast kind: martial art (hod.cast_skill performs the character's own art).
---@type integer
hod.cast_kinds.martial_art = 10

---Cast kind: soul.
---@type integer
hod.cast_kinds.soul = 3

---Cast kind: spell.
---@type integer
hod.cast_kinds.spell = 5

---Cast kind: spirit.
---@type integer
hod.cast_kinds.spirit = 7

---Cast kind: sub-weapon.
---@type integer
hod.cast_kinds.subweapon = 2

---Cast kind: union.
---@type integer
hod.cast_kinds.union = 11

---Cast kind: weapon.
---@type integer
hod.cast_kinds.weapon = 1

---Cast kind: weapon skill.
---@type integer
hod.cast_kinds.weapon_skill = 9

---Makes the skill's object for p (no pose, no MP, no cast event); nil when the factory makes none.
---@param opts CastSkillOpts
---@return Handle|boolean|nil
function hod.cast_skill(opts) end

---The ceiling's push-out at (x, y) (non-zero: a ceiling there).
---@param x number
---@param y number
---@return integer?
function hod.ceiling_push(x, y) end

---The cell's attribute byte and whether a script cell is there; nil without a stage.
---@param x number
---@param y number
---@return integer?
---@return boolean?
function hod.cell(x, y) end

---A collision_shapes cell's kind, water and 16 row masks; nil for a stock cell.
---@param x number
---@param y number
---@return string?
---@return boolean?
---@return integer[]?
function hod.cell_mask(x, y) end

---Cells merged into row runs by a 256-byte class string: flat {cx, cy, n, code, ...}.
---@param x0 number
---@param y0 number
---@param x1 number
---@param y1 number
---@param classes string
---@return integer[]?
function hod.cell_runs(x0, y0, x1, y1, classes) end

---The 16 px cells over an area: codes (one byte each, row-major), cx, cy, w, h.
---@param x0 number
---@param y0 number
---@param x1 number
---@param y1 number
---@return string?
---@return integer?
---@return integer?
---@return integer?
---@return integer?
function hod.cells(x0, y0, x1, y1) end

---The mod's local name for p's character, or nil.
---@param p Player
---@return string?
function hod.character(p) end

---Claims a skill row: casts of it answer the claim's result.
---@param opts ClaimOpts
---@return Rule
function hod.claim_skill(opts) end

---x held between lo and hi (lo > hi raises).
---@param x number
---@param lo number
---@param hi number
---@return number
function hod.clamp(x, lo, hi) end

---At p's drain, removes enemy shots within radius (1-256 px) of p's position + (dx, dy).
---@param p Player
---@param radius number
---@param dx? number
---@param dy? number
---@return boolean
function hod.clear_enemy_shots(p, radius, dx, dy) end

---Forgets the last_stop record; true when there was one.
---@return boolean
function hod.clear_stop() end

---The collision shapes of the last complete frame (up to 1024); the first call after a pause is empty.
---@return CollisionBox[]
function hod.collision_boxes() end

---Debug mode only: this handler entry's script CPU so far in ms; nil otherwise.
---@return number?
function hod.cpu_ms() end

---Cures the status at p's drain (the Remedy's own call).
---@param p Player
---@param status Status
---@return boolean
function hod.cure_status(p, status) end

---Changes hits on a target without a handler; nil when the table is full.
---@param opts DamageRuleOpts
---@return Rule?
function hod.damage_rule(opts) end

---One of the mod's data files: a read-only view of the JSON (a plain value for a scalar). Unknown names raise.
---@param name string
---@return any
function hod.data(name) end

hod.debug = {}
---Debug: when cond is false or nil, logs msg and a traceback and turns the mod off.
---@param cond any
---@param msg? string
function hod.debug.assert(cond, msg) end

---Debug: a rectangle outline this frame: (box [, color [, opts]]) or (x, y, w, h [, color [, opts]]).
---@param box_or_x Box|number
---@param ... any
---@return boolean
function hod.debug.box(box_or_x, ...) end

---A readable text of a value (tables to depth 0-4, default 2).
---@param value any
---@param depth? integer
---@return string
function hod.debug.dump(value, depth) end

---Every catalogue field of h's kind, its value now and whether hod.set may write it.
---@param h Handle
---@return {name: string, value: any, writable: boolean}[]
function hod.debug.fields(h) end

---A character module's checked functions {base, module, entries}; no argument: the list of bases.
---@param base? string
---@return any
function hod.debug.hooks(base) end

---Debug: a line this frame.
---@param x1 number
---@param y1 number
---@param x2 number
---@param y2 number
---@param color? integer
---@param opts? DebugDrawOpts
---@return boolean
function hod.debug.line(x1, y1, x2, y2, color, opts) end

---Debug: starts a measured span in this handler entry.
---@param name string
---@return boolean
function hod.debug.mark(name) end

---Debug: instructions and CPU ms since name's mark.
---@param name string
---@return integer?
---@return number?
function hod.debug.measure(name) end

---Debug: log this mod's net sends and receives (default true).
---@param on? boolean
---@return boolean
function hod.debug.net(on) end

---The mod runs in debug mode.
---@return boolean
function hod.debug.on() end

---Debug: a small square this frame.
---@param x number
---@param y number
---@param color? integer
---@param opts? DebugDrawOpts
---@return boolean
function hod.debug.point(x, y, color, opts) end

---Debug: records a player's events and reads into the log (for hodtools test --from-log).
---@param opts RecordOpts
---@return boolean
function hod.debug.record(opts) end

---Handler costs, memory, limits and queue counts for this start.
---@return table
function hod.debug.stats() end

---Debug: ASCII text (128 characters) this frame.
---@param x number
---@param y number
---@param str string
---@param opts? DebugDrawOpts
---@return boolean
function hod.debug.text(x, y, str, opts) end

---Debug: "name: value" in an on-screen table this frame.
---@param name string
---@param value any
---@return boolean
function hod.debug.watch(name, value) end

---Shapes an outside tool wrote to hodmods/debug/<name>.txt and its stamp; false, stamp when unchanged; nil no file.
---@param name string
---@param stamp? integer
---@param max? integer
---@return any
---@return integer?
function hod.debug_feed(name, stamp, max) end

---Whether an action for h now waits for the owner's drain (false only inside a player's own update).
---@param h? Handle
---@return boolean
function hod.deferred(h) end

---The distance between two points.
---@param x1 number
---@param y1 number
---@param x2 number
---@param y2 number
---@return number
function hod.dist(x1, y1, x2, y2) end

---Lowers HP at p's drain, never below 1: no number, no event, no death.
---@param p Player
---@param hp number
---@return boolean
function hod.drain_hp(p, hp) end

---Draws one frame this frame; only from a player's own update. False when the list is full.
---@param sprite Sprite
---@param frame integer
---@param x number
---@param y number
---@param opts? DrawOpts
---@return boolean
function hod.draw(sprite, frame, x, y, opts) end

---Draws textured quads (2048 vertices a frame).
---@param opts DrawQuadsOpts
---@return boolean
function hod.draw_quads(opts) end

hod.elements = {}
---Curse status bit.
---@type integer
hod.elements.curse = 0x2000

---Dark element bit.
---@type integer
hod.elements.dark = 0x1000

---Fire element bit.
---@type integer
hod.elements.fire = 0x100

---Holy element bit.
---@type integer
hod.elements.holy = 0x800

---Ice element bit.
---@type integer
hod.elements.ice = 0x200

---Lightning element bit.
---@type integer
hod.elements.lightning = 0x400

---Pierce element bit.
---@type integer
hod.elements.pierce = 0x80

---Poison status bit.
---@type integer
hod.elements.poison = 0x4000

---Slash element bit.
---@type integer
hod.elements.slash = 0x20

---Stone status bit.
---@type integer
hod.elements.stone = 0x8000

---Strike element bit.
---@type integer
hod.elements.strike = 0x40

---Starts the boss fight and its music for the mod's own enemy.
---@param e Enemy
---@return boolean
function hod.enemy_boss_start(e) end

---Up to 64 enemy hurt shapes from the last 100 ms that meet the area, nearest first.
---@param opts EnemyBoxesOpts
---@return EnemyBox[]?
function hod.enemy_boxes(opts) end

---Draws any enemy as a flat 0xRRGGBB silhouette for seconds (0-3600) on this machine; nil colour or 0 s removes it.
---@param e Enemy
---@param colour integer?
---@param seconds number?
---@return boolean
function hod.enemy_fill(e, colour, seconds) end

---The mod's own live enemy dies the game's way (drops, kill count).
---@param e Enemy
---@return boolean
function hod.enemy_kill(e) end

---Sets the velocity (px/s) of one of the mod's own enemies.
---@param e Enemy
---@param vx number
---@param vy number
---@return boolean
function hod.enemy_move(e, vx, vy) end

---One frame along the level's patrol path: vx, vy and the step.
---@param e Enemy
---@param speed? number
---@param flying? boolean
---@return number?
---@return number?
---@return ("walk"|"wait"|"end")?
function hod.enemy_path(e, speed, flying) end

---The mod's own enemy fires a shot.
---@param e Enemy
---@param opts EnemyShotOpts
---@return boolean
function hod.enemy_shot(e, opts) end

---Changes the mod's own enemy's sprite.
---@param e Enemy
---@param opts EnemySpriteOpts
---@return boolean
function hod.enemy_sprite(e, opts) end

---Puts item (0: the slot's default) into slot 0-14 at p's drain, with the game's checks.
---@param p Player
---@param slot integer
---@param item integer
---@return boolean
function hod.equip(p, slot, item) end

---Runs fn every s seconds; returns the timer id.
---@param s number
---@param fn function
---@return integer
function hod.every(s, fn) end

---h is live and the game still has the object (nil is false).
---@param h Handle?
---@return boolean
function hod.exists(h) end

---Turns this machine's player: 1 right, -1 left.
---@param p Player
---@param dir integer
---@return boolean
function hod.facing(p, dir) end

---The floor's push-out at (x, y) (below 0: the floor is that far up); nil outside a game hook.
---@param x number
---@param y number
---@return integer?
function hod.floor_push(x, y) end

---The frame's x, y, w, h in its own pixels; nil until the game drew it once.
---@param sprite Sprite
---@param frame integer
---@return number?
---@return number?
---@return number?
---@return number?
function hod.frame_rect(sprite, frame) end

---Reads a named field (nil: not readable now). Unknown names raise.
---@param h Handle
---@param field FieldName
---@return any
function hod.get(h, field) end

---On the ground; nil when p is not one of the mod's host characters.
---@param p Player
---@return boolean?
function hod.grounded(p) end

---p's native held-guard rectangle l, t, r, b (world); nil when none.
---@param p Player
---@return number?
---@return number?
---@return number?
---@return number?
function hod.guard_box(p) end

---p has the status now; nil outside a handler that runs game code.
---@param p Player
---@param status Status
---@return boolean?
function hod.has_status(p, status) end

---Heals through the game's recovery (green number, synced) at p's drain; this machine's live player only.
---@param p Player
---@param hp number
---@return boolean
function hod.heal(p, hp) end

---Adds a hurt reaction rule for a host character; at load only.
---@param def HurtRuleDef
function hod.hurt_rule(def) end

---Hurts this machine's player through the game's damage path at its drain. The hurt and hit events see source == target. reaction defaults to true, lethal to false.
---@param p Player
---@param amount number
---@param opts? {reaction?: boolean, lethal?: boolean, elements?: Elements, from?: "front"|"back"}
---@return boolean
function hod.hurt_self(p, amount, opts) end

---Replaces or grows p's real hurt box, or adds a touch-only box; withdraw to undo.
---@param opts HurtboxOpts
---@return Rule?
function hod.hurtbox(opts) end

hod.input = {}
---The last n (1-16) input reads of this machine's player, newest first.
---@param p Player
---@param n? integer
---@return {held: integer, pressed: integer}[]?
function hod.input.history(p, n) end

---Holds back a press up to a window so it arrives together with a second one.
---@param opts HoldForOpts
---@return Rule?
function hod.input.hold_for(opts) end

---Adds these buttons to p's next reads (0-3600); 0 ends it.
---@param p Player
---@param buttons integer
---@param reads integer
---@return boolean
function hod.input.inject(p, buttons, reads) end

---Ends a hold_for.
---@param handle Rule
---@return boolean
function hod.input.release(handle) end

---Hides these buttons from the game for p's next reads (0-3600); 0 releases.
---@param p Player
---@param buttons integer
---@param reads integer
---@return boolean
function hod.input.suppress(p, buttons, reads) end

---False only on an online guest.
---@return boolean
function hod.is_host() end

---True inside a display handler (a remote copy: draw and sounds only; the store is read-only).
---@return boolean
function hod.is_replay() end

hod.item_kinds = {}
---Item type: armour.
---@type integer
hod.item_kinds.armor = 4

---Item type: beast.
---@type integer
hod.item_kinds.beast = 11

---Item type: consumable.
---@type integer
hod.item_kinds.consumable = 13

---Item type: dark magic.
---@type integer
hod.item_kinds.darkmagic = 7

---Item type: glyph.
---@type integer
hod.item_kinds.glyph = 9

---Item type: hearts.
---@type integer
hod.item_kinds.hearts = 2

---Item type: martial art.
---@type integer
hod.item_kinds.martial = 12

---Item type: money.
---@type integer
hod.item_kinds.money = 1

---Item type: soul.
---@type integer
hod.item_kinds.soul = 6

---Item type: special.
---@type integer
hod.item_kinds.special = 14

---Item type: spell.
---@type integer
hod.item_kinds.spell = 8

---Item type: spirit.
---@type integer
hod.item_kinds.spirit = 10

---Item type: sub-weapon.
---@type integer
hod.item_kinds.subweapon = 5

---Item type: weapon.
---@type integer
hod.item_kinds.weapon = 3

---The item's name: a game text id or 1-63 ASCII characters; nil the game's own.
---@param item integer
---@param name? integer|string
---@return boolean
function hod.item_name(item, name) end

---The item's description as a game text id; nil withdraws.
---@param item integer
---@param text_id? integer
---@return boolean
function hod.item_text(item, text_id) end

---The key or pad button is held now ("F1", "A", "SPACE", "PAD_A", ...). Keys count only while the game's window is in front.
---@param name string
---@return boolean
function hod.key(name) end

---The mod's latest handler cut by the 20 ms CPU guard, kept until hod.clear_stop().
---@return StopRecord?
function hod.last_stop() end

---a + (b - a) * t.
---@param a number
---@param b number
---@param t number
---@return number
function hod.lerp(a, b, t) end

---Writes the values to the mod's log at that level ("debug" only in debug mode).
---@param level LogLevel
---@param ... any
function hod.log(level, ...) end

---Mastery points in this machine's save (who: its player or character 1-16).
---@param who Player|integer
---@param kind CastKind
---@param index integer
---@return integer?
function hod.mastery(who, kind, index) end

---Draws a frame on a menu screen until withdrawn; (nil, {screen, name}) withdraws a row.
---@param sprite Sprite?
---@param frame integer|MenuDrawOpts
---@param x? number
---@param y? number
---@param opts? MenuDrawOpts
---@return boolean
function hod.menu_draw(sprite, frame, x, y, opts) end

---Withdraws this mod's menu_draw rows (on one screen or all); the count.
---@param screen? MenuScreenName
---@return integer
function hod.menu_draw_clear(screen) end

---The item's menu footer shows "LV." and MP numbers (0-99999); both nil withdraw.
---@param item integer
---@param lv? integer
---@param mp? integer
---@return boolean
function hod.menu_footer(item, lv, mp) end

---The palette row (0-255) a host character's body uses in the menus in costume 0-7; nil the game's row.
---@param costume integer
---@param row? integer
---@param character? string
---@return boolean
function hod.menu_palette(costume, row, character) end

hod.menu_screens = {}
---Menu screen: the equipment screen.
---@type integer
hod.menu_screens.equip = 1

---Menu screen: the Martial Arts page.
---@type integer
hod.menu_screens.martial = 6

---Menu screen: a footer screen, named by its game function.
---@type integer
hod.menu_screens["menu-823E6340"] = 2

---Menu screen: a footer screen, named by its game function.
---@type integer
hod.menu_screens["menu-823F4090"] = 3

---Menu screen: a footer screen, named by its game function.
---@type integer
hod.menu_screens["menu-82434480"] = 4

---Menu screen: a footer screen, named by its game function.
---@type integer
hod.menu_screens["menu-8243A600"] = 5

---Menu screen: Character Select.
---@type integer
hod.menu_screens.select = 0

---Menu screen: Character Select's confirm (menu_draw refuses it).
---@type integer
hod.menu_screens["select-confirm"] = 7

---A retained text row, e.g. "martial.<art>" (16 bytes, "{attack}" allowed); nil withdraws.
---@param slot string
---@param text? string
---@return boolean
function hod.menu_text(slot, text) end

---A number shown on the status pages only ("str", "atk", "resist.fire", ...); nil withdraws.
---@param name string
---@param value? integer|{set?: integer, add?: integer}
---@param character? integer
---@return boolean
function hod.menu_value(name, value, character) end

---In a mirror state: two bytes (0-255) sent to the remote copies.
---@param p Player
---@param a integer
---@param b? integer
---@return boolean
function hod.mirror(p, a, b) end

---In a mirror state: the two bytes last sent or received.
---@param p Player
---@return integer?
---@return integer?
function hod.mirrored(p) end

---A stat modifier the game applies whenever it reads the stat.
---@param opts ModifierOpts
---@return Rule?
function hod.modifier(opts) end

---Gives (1-9) or takes (-1 to -9) copies of an item the mod declares, at p's drain. Forms: (p, item, change) or (p, kind, index, change). Permanent in the save.
---@param p Player
---@param item_or_kind integer|ItemKind
---@param index_or_change integer
---@param change? integer
---@return boolean
function hod.modify_item(p, item_or_kind, index_or_change, change) end

---{[motion id] = anim}: which animation a native motion plays (at most 16; nil: all back).
---@param p Player
---@param map? table<integer, integer>
---@return boolean
function hod.motion_map(p, map) end

hod.mp_sources = {}
---mp_gain source: the curse status's drain (a negative amount).
---@type integer
hod.mp_sources.curse = 2

---mp_gain source: hearts.
---@type integer
hod.mp_sources.hearts = 4

---mp_gain source: a hit.
---@type integer
hod.mp_sources.hit = 1

---mp_gain source: an item.
---@type integer
hod.mp_sources.item = 3

---mp_gain source: anything else (regeneration).
---@type integer
hod.mp_sources.other = 0

---Switches this machine's music: true switching or playing, false no such track, nil not now (ask later).
---@param cue string
---@return boolean?
function hod.music(cue) end

---The cue playing.
---@return string?
function hod.music_now() end

---Silences the character's native voice cues while on.
---@param p Player
---@param on boolean
---@return boolean
function hod.mute_native_voice(p, on) end

---Turns a native move group off or on ("subweapon", "weapon_y", "whip", "action_53").
---@param p Player
---@param group string
---@param off boolean
---@return boolean
function hod.native_off(p, group, off) end

---The live enemy nearest (x, y) within r (at most 2000 px) and its position.
---@param x number
---@param y number
---@param r number
---@return Enemy?
---@return number?
---@return number?
function hod.nearest_enemy(x, y, r) end

hod.net = {}
---Receives hod.net.send messages; at load or in stage_start. Values are untrusted.
---@param name string
---@param fn fun(sender: Player, value: integer)
function hod.net.on(name, fn) end

---Sends value (0-65535) under name ([a-z0-9_-], 1-40) to every machine running the mod; from p's own update, 4 a second.
---@param p Player
---@param name string
---@param value integer
---@return boolean
function hod.net.send(p, name, value) end

---Adds a handler (see the event lines). Only while the mod loads or in stage_start; 64 a mod.
---@overload fun(event: "frame", fn: fun(p: Player?, dt: number), opts?: OnOpts)
---@overload fun(event: "tick", fn: fun(p: Player?, dt: number), opts?: OnOpts)
---@overload fun(event: "before_update", fn: fun(p: Player, dt: number), opts?: OnOpts)
---@overload fun(event: "after_update", fn: fun(p: Player, dt: number), opts?: OnOpts)
---@overload fun(event: "stage_start", fn: fun(), opts?: OnOpts)
---@overload fun(event: "stage_end", fn: fun(), opts?: OnOpts)
---@overload fun(event: "spawn", fn: fun(h: Handle), opts?: OnOpts)
---@overload fun(event: "remove", fn: fun(h: Handle), opts?: OnOpts)
---@overload fun(event: "death", fn: fun(h: Handle), opts?: OnOpts)
---@overload fun(event: "revive", fn: fun(p: Player), opts?: OnOpts)
---@overload fun(event: "input", fn: (fun(p: Player, held: integer, pressed: integer, released: integer): InputAnswer?), opts?: OnOpts)
---@overload fun(event: "cast", fn: (fun(p: Player, kind: integer, index: integer, level: integer): CastAnswer?), opts?: OnOpts)
---@overload fun(event: "cast_preload", fn: (fun(p: Player, kind: integer, index: integer): CastAnswer?), opts?: OnOpts)
---@overload fun(event: "cast_fire", fn: fun(p: Player, kind: integer, index: integer, level: integer, x: number, y: number, dir: integer), opts?: OnOpts)
---@overload fun(event: "equip", fn: fun(p: Player, slot: integer, item: integer), opts?: OnOpts)
---@overload fun(event: "hurt", fn: (fun(target: Player|Enemy, source: Handle?, amount: number, elements: integer, status: integer, by: Player?): HurtAnswer?), opts?: OnOpts)
---@overload fun(event: "hit", fn: fun(attacker: Handle?, target: Handle, hp_lost: number, elements: integer, strike: Handle?), opts?: OnOpts)
---@overload fun(event: "attack", fn: (fun(p: Player, hit: Handle?): AttackAnswer?), opts?: OnOpts)
---@overload fun(event: "mp_gain", fn: (fun(p: Player, amount: number, source: integer): number?), opts?: OnOpts)
---@overload fun(event: "mastery", fn: (fun(p: Player, kind: integer, index: integer, points: integer): number?), opts?: OnOpts)
---@overload fun(event: "subweapon_cost", fn: (fun(p: Player, item: integer, cost: number): number?), opts?: OnOpts)
---@overload fun(event: "anim", fn: fun(p: Player, clip: integer, frame: integer, motion: integer), opts?: OnOpts)
---@overload fun(event: "draw_body", fn: fun(p: Player, frame: integer, palette: integer), opts?: OnOpts)
---@overload fun(event: "menu", fn: fun(screen: integer, character: integer?), opts?: OnOpts)
---@overload fun(event: "store", fn: fun(reason: string), opts?: OnOpts)
---@overload fun(event: "think", fn: fun(e: Enemy, dt: number), opts?: OnOpts)
---@overload fun(event: "dying", fn: (fun(e: Enemy): DyingAnswer?), opts?: OnOpts)
---@overload fun(event: "shot_think", fn: fun(s: Shot, dt: number), opts?: OnOpts)
---@overload fun(event: "character_spawn", fn: fun(p: Player), opts?: OnOpts)
---@overload fun(event: "character_off", fn: fun(p: Player, reason: any), opts?: OnOpts)
---@overload fun(event: "state_enter", fn: fun(p: Player, state: string|integer), opts?: OnOpts)
---@overload fun(event: "state_exit", fn: fun(p: Player, state: string|integer), opts?: OnOpts)
---@overload fun(event: "land", fn: fun(p: Player), opts?: OnOpts)
---@overload fun(event: "display", fn: fun(p: Player, state: string|integer, a: integer?, b: integer?), opts?: OnOpts)
---@overload fun(event: "item_use", fn: (fun(p: Player, kind: integer, index: integer, how: "button"|"pickup"): CastAnswer?), opts?: OnOpts)
---@overload fun(event: "pickup", fn: (fun(p: Player, kind: integer, index: integer, x: number, y: number, src: Handle?): CastAnswer?), opts?: OnOpts)
---@overload fun(event: "hurt_react", fn: (fun(p: Player, kind: integer, native: integer, from: integer): HurtReactAnswer?), opts?: OnOpts)
---@overload fun(event: "hurtbox_touch", fn: fun(h: Rule, attacker: Handle?, kind: string), opts?: OnOpts)
---@param event HodEvent|string
---@param fn function
---@param opts? OnOpts
function hod.on(event, fn, opts) end

hod.overlay = {}
---Quads on the overlay layer, 4 vertices a quad ({x, y, u, v, color} or {x, y, color}, 0xAARRGGBB); opts.space "world" or "screen". One frame.
---@param verts table[]
---@param opts? table
---@return boolean
function hod.overlay.quads(verts, opts) end

---The proxy's overlay layer is drawing (a D3D12 swap chain hooked); false: draw with hod.draw_quads instead. Lua only.
---@return boolean
function hod.overlay.ready() end

---Text on the overlay layer (<=128 printable ASCII); opts color, size, style ("collision", "ai", "panel"), outline, space. One frame.
---@param x number
---@param y number
---@param str string
---@param opts? table
---@return boolean
function hod.overlay.text(x, y, str, opts) end

---Width and line height of a text in 1280x720 screen pixels for that size and style.
---@param str string
---@param opts? table
---@return number
---@return number
function hod.overlay.text_width(str, opts) end

---Copies owned in this machine's save, by item id or by (kind, index). p nil: this machine's save.
---@param p Player?
---@param item_or_kind integer|ItemKind
---@param index? integer
---@return integer?
function hod.owned(p, item_or_kind, index) end

---True when this machine decides for enemy e (offline; the host on the proxy); nil when e is gone.
---@param e Enemy
---@return boolean?
function hod.owns(e) end

---Plays one of the character's motions on any copy of p.
---@param p Player
---@param name string
---@return boolean
function hod.play_motion(p, name) end

---The stage's live players.
---@return Player[]
function hod.players() end

---Asks the game to load a skill's resources this stage: true asked, false 16 asks already, nil not possible here.
---@param category integer|CastKind
---@param id integer
---@return boolean?
function hod.preload_shot(category, id) end

---0 up to 1 from the mod's own generator (not the same on other machines).
---@return number
function hod.rand() end

---A whole number from a to b, both included.
---@param a integer
---@param b integer
---@return integer
function hod.rand_int(a, b) end

---The first blocking cell along the segment: cx, cy, code, hx, hy; false none; nil no stage.
---@param x0 number
---@param y0 number
---@param x1 number
---@param y1 number
---@param classes? string
---@return any
function hod.ray_cell(x0, y0, x1, y1, classes) end

---The game's own attack reset (no state change); use with hod.set_state to end a native attack early.
---@param p Player
---@return boolean
function hod.reset_attack(p) end

---Gives MP through the game's recovery at p's drain.
---@param p Player
---@param mp number
---@return boolean
function hod.restore_mp(p, mp) end

---The room byte at a point and its extent x0, y0, x1, y1.
---@param x number
---@param y number
---@return integer?
---@return number?
---@return number?
---@return number?
---@return number?
function hod.room_at(x, y) end

---Room bytes over the area as row runs: flat {cx, cy, n, room, ...}.
---@param x0 number
---@param y0 number
---@param x1 number
---@param y1 number
---@return integer[]?
function hod.rooms(x0, y0, x1, y1) end

---Hits a damage rule changed or swings an attack rule covered; nil otherwise.
---@param h Rule
---@return integer?
function hod.rule_uses(h) end

---The item in character 1-16's slot 0-14 in this machine's save (0 empty).
---@param character integer
---@param slot integer
---@return integer?
function hod.saved_equip(character, slot) end

---Writes a host character's field (this mod's own character, on its owner's machine only).
---@param h Player
---@param field FieldName
---@param v number
---@return boolean
function hod.set(h, field, v) end

---Changes a modifier.
---@param h Rule
---@param opts SetModifierOpts
---@return boolean
function hod.set_modifier(h, opts) end

---Switches this machine's player to a script state (id) or native state number.
---@param p Player
---@param state string|integer
---@return boolean
function hod.set_state(p, state) end

hod.shared = {}
---A copy of a shared value (a new table for a table), or nil.
---@param key string
---@return any
function hod.shared.get(key) end

---Copies a value in (key 1-64 bytes); nil deletes it.
---@param key string
---@param value any
function hod.shared.set(key, value) end

---Ends the mod's own shot at its next think ("die": the death spray).
---@param s Shot
---@param how? "die"
---@return boolean
function hod.shot_end(s, how) end

---While on, the template's own "end now" is ignored (counted in s.ends).
---@param s Shot
---@param on boolean
---@return boolean
function hod.shot_keep(s, on) end

---The shot's think mode from its next think (nil: its line's).
---@param s Shot
---@param mode? "beside"|"instead"
---@return boolean
function hod.shot_mode(s, mode) end

---Sets the mod's own shot's velocity (px/s).
---@param s Shot
---@param vx number
---@param vy number
---@return boolean
function hod.shot_move(s, vx, vy) end

---Moves the mod's own shot now.
---@param s Shot
---@param x number
---@param y number
---@return boolean
function hod.shot_place(s, x, y) end

---Changes the mod's own shot's sprite.
---@param s Shot
---@param opts ShotSpriteOpts
---@return boolean
function hod.shot_sprite(s, opts) end

---The game's power formula for a skill at level (0-based); a heal is negative.
---@param p Player
---@param kind CastKind
---@param index integer
---@param level integer
---@return number?
function hod.skill_power(p, kind, index, level) end

---Makes the cells the box covers solid for ticks frames; the cells held.
---@param owner Handle?
---@param x0 number
---@param y0 number
---@param x1 number
---@param y1 number
---@param ticks integer
---@param shape? "full"|"bottom"
---@return integer
function hod.solid_box(owner, x0, y0, x1, y1, ticks, shape) end

---Empties this mod's cells of that owner, all or in a box.
---@param owner Handle?
---@param x0? number
---@param y0? number
---@param x1? number
---@param y1? number
---@return integer
function hod.solid_clear(owner, x0, y0, x1, y1) end

---The game's soul-steal orb (a look only: heal when hod.exists turns false).
---@param from Enemy
---@param to Player
---@param x number
---@param y number
---@return Handle?
function hod.soul_orb(from, to, x, y) end

---Plays a loaded bank's cue at (x, y); false over the 4 ms sound budget a frame.
---@param cue string
---@param x number
---@param y number
---@return boolean
---@return SoundHandle?
function hod.sound(cue, x, y) end

---Queues a sound bank with every stage.
---@param xsb string
---@param xwb string
---@return boolean
function hod.sound_bank(xsb, xwb) end

---The cue is still playing.
---@param h SoundHandle
---@return boolean?
function hod.sound_playing(h) end

---A shot from the game's skill factory, owned by s's owner; only from s's shot_think.
---@param s Shot
---@param opts SpawnShotOpts
---@return Shot?
function hod.spawn_shot(s, opts) end

---Takes MP now, from p's own update; false when p has too little.
---@param p Player
---@param mp number
---@return boolean
function hod.spend_mp(p, mp) end

---A sprite file by game path ("data/....opd"); while the mod loads only (999 a mod, 65536 in all; was 64 / 255 in 0.10.0; the game's file table must keep 128 records free, else not loaded: one log line).
---@param path string
---@param opts? SpriteOpts
---@return Sprite
function hod.sprite(path, opts) end

---The sprite is loaded for this stage (or the shown menu).
---@param sprite Sprite
---@return boolean
function hod.sprite_ready(sprite) end

---The stage's name, e.g. "stage31_99"; nil between stages.
---@return string?
function hod.stage() end

---The stage's width and height in pixels; nil without a stage.
---@return number?
---@return number?
function hod.stage_size() end

---Declares a script state of a host character; at load only.
---@param def StateDef
function hod.state(def) end

---Stops a sound at once.
---@param h SoundHandle
---@return boolean
function hod.stop_sound(h) end

hod.store = {}
---Empties the store.
---@return boolean
function hod.store.clear() end

---Writes the store now: only in stage_end and menu handlers, at most once per 10 s.
---@return boolean
function hod.store.flush() end

---A copy of the stored value, or nil.
---@param key string
---@return any
function hod.store.get(key) end

---The keys, sorted.
---@return string[]
function hod.store.keys() end

---The mod's save store is loaded.
---@return boolean
function hod.store.ready() end

---Stores a copy (nil deletes): true, or false and the reason.
---@param key string
---@param value any
---@return boolean
---@return string?
function hod.store.set(key, value) end

---Sets the data version (set it last when migrating).
---@param n integer
---@return boolean
function hod.store.set_version(n) end

---Bytes used and bytes allowed.
---@return integer
---@return integer
function hod.store.size() end

---The store's state.
---@return "ok"|"new"|"backup"|"lost"|"newer"|"debug"|"off"|"in_use"|"newer_mod"
function hod.store.status() end

---The store's data version.
---@return integer
function hod.store.version() end

---A write would be kept now.
---@return boolean
function hod.store.writable() end

---In a "stream" state: a word (0-65535) sent in every frame's record.
---@param p Player
---@param v integer
---@return boolean
function hod.stream(p, v) end

---"stream": the word; "buttons": held, pressed, released. nil before any.
---@param p Player
---@return integer?
---@return integer?
---@return integer?
function hod.streamed(p) end

---An attack area the game resolves as its own; nil outside a hook that runs game code.
---@param opts StrikeOpts
---@return Handle?
function hod.strike(opts) end

---One of the strike's hits took HP from an enemy.
---@param s Handle
---@return boolean
function hod.strike_touched(s) end

---One of the mod's assets.textures: its sprite and frame. Unknown ids raise.
---@param id string
---@return Sprite
---@return integer
function hod.texture(id) end

---Logs the named fields of a player after each of its next updates. False: 16 traces already.
---@param opts TraceOpts
---@return boolean
function hod.trace(opts) end

---The object's own table (players, enemies, actors, shots); players keep it across death.
---@param h Handle
---@return Vars
function hod.vars(h) end

---While the mod loads only: voices with this tag ("*" every tag) play in that language.
---@param tag string
---@param lang "en"|"ja"|"game"
---@return boolean
function hod.voice_language(tag, lang) end

---The game's wall probes find a wall there; nil outside a game hook.
---@param x number
---@param y number
---@return boolean?
function hod.wall(x, y) end

---Keeps value as a row of the script debug panel (debug mode, while the panel shows the mod). Call it every frame.
---@param name string
---@param value any
---@return boolean
function hod.watch(name, value) end

---While p's whip-kind weapon attacks, play animation clip of its sprite instead (nil or -1: native).
---@param p Player
---@param clip? integer
---@param weapon? integer
---@return boolean
function hod.weapon_clip(p, clip, weapon) end

---Removes a rule, modifier, claim (an added row's claim goes back to its default) or hurtbox.
---@param h Handle
---@return boolean
function hod.withdraw(h) end

---Optional. The OLD scripts' hook, called once before a reload tears them down. Return plain Lua data (no handles, functions or cycles) to carry it to on_reload. Lua only.
---@return any
function on_unload() end

---Optional. The NEW scripts' hook, called once after the new top level and before the mod is on again, with a copy of what on_unload returned (nil if none or it failed). Lua only.
---@param old_state? any
function on_reload(old_state) end
