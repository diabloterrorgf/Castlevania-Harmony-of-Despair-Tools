-- Nathan Graves on the Simon character host (CHARACTER_HOST_DESIGN.md H6, step 1: whip and Tackle). By Dana
-- (danacrysalis), ported with permission: her CVHDmods Nathan (mods/nathan), re-created in Lua from the compiled port
-- (tools/nathanmodule/src/nathan_tackle_guest.h, nathan_audio_guest.h, nathan_dss_guest.h Animations).
-- Written against spec v0.23 (BEHAVIOUR_API_SPEC.md) as the HoD proxy built it ("v0.23: the proxy half, H5", H5-1..25)
-- and the template tools/charhost/templates/simon.json. The spec questions (README.md Q1-Q10) and their answers: there.
-- The character's entry in hodmod.json names this script, its "motions" file, its "commands" and its "states" ("tackle"
-- first); the named motion "tackle" takes host:simon's first free motion id (193, H5-13).
--
-- What is native and what is script here:
--   * The whip is Simon's own (states 23-25, motions 187-192, his hit boxes and whip ATK, PAAT online): the host keeps
--     it (design 3.2 "the template's native weapon swing"). Only the art changes: motions 187-190 already point at body
--     slots 16/17/16/16 in Simon's table, so the mod's body art gives Nathan's poses; motions.json remaps the two held
--     spins (191, 192: none in Simon's table) to Nathan's slots 28 and 29, as Dana's Animations() does with no DSS.
--   * The Tackle (down, down-forward, forward + attack) is Simon's native command: the module's matcher asks vtable
--     entry 268 (the template's `martial_query`, a `command` entry), and the character's "commands" in hodmod.json
--     answers with the mod's Martial Art "tackle" (Dana's row: MP 15), so the game lists it, takes its MP (the command starter,
--     before state 37's enter: never paid again here, Dana's double cost fixed in the compiled port) and asks for
--     state 37. State 37 is the template's first script-state slot, so "tackle" is the first state (declaration order
--     = the manifest's `states` order). Its enter/update/exit below replace Simon's (the VK shot) for this seat only.
--   * Base voice: Simon's voice cues are muted (the template's voice_cue slot "silent"; "voice": false in hodmod.json)
--     and Nathan's cues play from the mod's own bank on the same state and HP edges as Dana's FrameSounds, for local and
--     remote copies alike.
local S = hod.data("settings")
local BANK = hod.data("assets").sounds["voice"]   -- (his cues, VX_NAT_S..., made from the player's own ROM; dss.lua's too)
hod.sound_bank(BANK.xsb, BANK.xwb)
local T = S.tackle
local SND = S.sounds
local NAME = "nathan"
local IDLE = 1   -- the template's idle state (simon.json states.idle)

local function num(v, lo, hi, what)
  assert(type(v) == "number" and v >= lo and v <= hi, "settings: " .. what .. " " .. lo .. ".." .. hi)
  return v
end
num(T.windup_seconds, 0, 1, "tackle.windup_seconds")
num(T.seconds, T.windup_seconds, 5, "tackle.seconds")
num(T.dash_seconds, 0, T.seconds - T.windup_seconds, "tackle.dash_seconds")
num(T.speed_walks, 0, 10, "tackle.speed_walks")
num(T.brake_walks, 0, 100, "tackle.brake_walks")
num(T.power, 0, 100, "tackle.power")
num(T.hit_half_width, 1, 256, "tackle.hit_half_width")
num(T.hit_half_height, 1, 256, "tackle.hit_half_height")
num(T.hit_ahead, -256, 256, "tackle.hit_ahead")
num(T.hit_up, -256, 256, "tackle.hit_up")
num(T.repeat_seconds, 0, 2, "tackle.repeat_seconds")
num(S.walk_base_default, 1, 1000, "walk_base_default")
num(S.cotm_hz, 1, 240, "cotm_hz")
assert(type(SND.cue) == "string" and SND.cue:find("%%03d"), "settings: sounds.cue, a pattern with %03d")

local BY_CHARACTER = {filter = {character = NAME}}

local function frame_dt(dt)   -- (Dana's clamp: (0, 0.1] else one 60 Hz frame)
  return (type(dt) == "number" and dt > 0 and dt <= 0.1) and dt or 1 / 60
end
local function play(p, id)
  local x, y = p.x, p.y
  if id and x and y then hod.sound(string.format(SND.cue, id), x, y) end
end
-- velocity.x on a host: body+336, the slide's own field, so walls stop him as they stop a slide (Q5)
local function set_vx(p, vx) hod.set(p, "velocity.x", vx) end
local function walk_speed(p)   -- the native walk speed (body+316, 90 at init; Q4: boots not included yet)
  local w = hod.get(p, "walk_base")
  if type(w) ~= "number" or w <= 0 then w = S.walk_base_default end
  return w
end
local function melee_power(p)  -- Dana's MeleePower: the game's melee attack value x the Tackle's scale, floored, ≥ 1
  local atk = p.atk            -- (Q3: the game's 824519C8 for the whip's slot, a game call like "int")
  if type(atk) ~= "number" then return nil end
  return math.max(1, math.floor(atk * T.power))
end

-- ---- the Tackle: script state "tackle" (slot 37) ------------------------------------------------------------------
local warned = false
hod.state{
  id = "tackle", motion = "tackle", cancel = {},
  enter = function(p, from)
    local v = hod.vars(p)
    v.tackle = {t = 0, dir = p.facing == -1 and -1 or 1, vx = 0}   -- (the native facing as the slide reads it)
    set_vx(p, 0)                     -- (the pose: the state's motion "tackle", written by the engine before enter, H5-16)
    play(p, T.sound)                                                 -- CotM's dash
  end,
  update = function(p, dt)
    local k = hod.vars(p).tackle
    if not k then hod.set_state(p, IDLE) return end
    dt = frame_dt(dt)
    k.t = k.t + dt
    -- (TryHurt and the no-floor check run before this handler, as in every Simon state update: a hit knocks him back,
    -- a ledge drops him into the fall state 15, and this update is skipped; Q1, built)
    if k.t >= T.seconds then
      set_vx(p, 0)
      hod.set_state(p, IDLE)   -- (Q6: a normal leave runs only exit below)
      return
    end
    local walk = walk_speed(p)
    local W, D = T.windup_seconds, T.dash_seconds
    if k.t < W then
      k.vx = 0
    elseif k.t < W + D then
      k.vx = k.dir * walk * T.speed_walks
      local power = melee_power(p)
      if power then
        -- One attack area that follows him for the dash: re-made each frame where he is; one key, so an enemy is hit
        -- once per Tackle (repeat window ≥ the dash; a Tackle lasts longer than the window, so the next one hits again)
        hod.strike{owner = p, x = p.x + k.dir * T.hit_ahead, y = p.y - T.hit_up, hw = T.hit_half_width,
                   hh = T.hit_half_height, power = power, key = 0, ["repeat"] = T.repeat_seconds, life = 2 / 60}
      elseif not warned then
        warned = true
        hod.log("warn", "tackle: no attack value on this engine build (p.atk), the dash makes no hit")
      end
    else
      local now = hod.get(p, "velocity.x")   -- (a wall that stopped him keeps him stopped)
      local speed = math.abs(type(now) == "number" and now or k.vx)
      k.vx = k.dir * math.max(0, speed - T.brake_walks * walk * dt)
    end
    set_vx(p, k.vx)
  end,
  exit = function(p, to)
    set_vx(p, 0)
    hod.vars(p).tackle = nil
  end,
  display = function(p, a, b)   -- a remote copy (the state record, H5-21..23): the motion is the state's; the sound ours
    play(p, T.sound)
  end,
}

-- ---- base voice: Dana's FrameSounds edges, for every copy of the character -----------------------------------------
local function air(s) return s and s >= 11 and s <= 16 end
local function ground(s) return s and ((s >= 1 and s <= 9) or s == 23 or s == 24) end
local function whip_swing(m) return m and m >= 187 and m <= 190 end
local function whip_any(m) return m and m >= 187 and m <= 192 end

hod.on("character_spawn", function(p)
  hod.mute_native_voice(p, true)   -- (the template's voice_cue slot: "silent")
  hod.vars(p).audio = nil
end, BY_CHARACTER)

hod.on("after_update", function(p, dt)
  local v = hod.vars(p)
  local state, motion, hp = hod.get(p, "state"), hod.get(p, "motion"), p.hp
  if not (state and motion and hp) then return end
  local a = v.audio
  if not a then
    v.audio = {state = state, motion = motion, hp = hp, hurt = 0, swing = 0, spin = 0}
    return
  end
  local old_state, old_motion, old_hp = a.state, a.motion, a.hp
  a.state, a.motion, a.hp = state, motion, hp
  if hp <= 0 and old_hp > 0 then play(p, SND.death) return end
  if hp < old_hp and hp > 0 then
    play(p, SND.hurt[a.hurt % #SND.hurt + 1])
    a.hurt = a.hurt + 1
  end
  if hp <= 0 then return end
  if state ~= old_state and state == 11 and not air(old_state) then play(p, SND.jump)
  elseif state ~= old_state and state == 12 then play(p, SND.air_jump)
  elseif air(old_state) and ground(state) then play(p, SND.land) end
  if p.is_local and air(old_state) and whip_any(old_motion) and (state == 23 or state == 24 or state == 25) then
    -- (bug notes: an air whip that lands became Simon's standing whip and held him to the floor; it ends, as other
    -- characters' air attacks do). hod.reset_attack (HoD Tools 0.9.0) clears the whip's attack bookkeeping as the game's
    -- own landing does: a plain set_state left it set, so the next jump had no double jump; no second landing thud.
    hod.set_state(p, IDLE)
    if rawget(hod, "reset_attack") then hod.reset_attack(p) end
    return
  end
  if (state == 23 or state == 24) and (motion == 191 or motion == 192) then   -- the held spin: every 8 CotM ticks
    if motion ~= old_motion then a.spin = 0 end
    a.spin = a.spin - frame_dt(dt)
    if a.spin <= 0 then
      play(p, SND.spin)
      a.spin = a.spin + SND.spin_ticks / S.cotm_hz
    end
  else
    a.spin = 0
  end
  if motion ~= old_motion then
    play(p, SND.motion[tostring(motion)])
    if whip_swing(motion) then   -- (Dana's swing start 836DBEF8: a grunt every 3rd swing)
      if a.swing % SND.swing_every == 0 then play(p, SND.swing[(a.swing // SND.swing_every) % #SND.swing + 1]) end
      a.swing = a.swing + 1
    end
  end
end, BY_CHARACTER)
