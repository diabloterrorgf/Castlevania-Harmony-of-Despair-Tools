-- Practice mode: full HP and MP (kept full, or on a key), invincibility on and off, optional one-hit kills, the last
-- hit's damage and the room number in a status line; with the Hitbox overlay (this mod depends on it) for the boxes and
-- the AI view. For learning bosses and testing levels. Design: docs/research/PRACTICE_MODE.md.
-- Only this machine's players; nothing online: while an online session is seen the mod withdraws its rules and waits.
-- Saves: the mod itself saves nothing; what play gains (experience, gold, drops, mastery, chapter clears; faster with
-- invincibility and one-hit kills) is the game's and is saved as usual.
-- Data: "options" (the player's choices in the Mod Loader: the keys, the HP/MP mode, the start states).

local OPT = hod.data("options") or {}

-- ---------------------------------------------------------------------------------------------------- settings
local function opt(id, default)
  local v = OPT[id]
  if v == nil or v == "" then return default end
  return v
end
local function key_opt(id, default)
  local v = opt(id, default)
  if v == "off" then return nil end
  return v
end
local KEYS = {refill = key_opt("key_refill", "HOME"), invincible = key_opt("key_invincible", "PAGEUP"),
              onehit = key_opt("key_onehit", "PAGEDOWN"), status = key_opt("key_status", "DELETE")}
local KEEP_FULL = opt("hp_mp", "full") == "full"
local START = {invincible = opt("invincible", "on") == "on", onehit = opt("onehit", "off") == "on",
               status = opt("status", "shown") == "shown"}
local ONEHIT_SCALE = 1000   -- (the attack rule's most: spec v0.47)
local REFILL_GAP = 4        -- (updates between two refills of one player: a heal is queued to the update's drain)

local on = {invincible = START.invincible, onehit = START.onehit, status = START.status}
local rules = {}            -- player index -> {dmg = damage rule handle, atk = attack rule handle}
local last_refill = {}      -- player index -> update number of its last refill
local updates = 0
local offline = true        -- false while an online session is seen
local dealt, taken = nil, nil
local locals = {}          -- player index -> this machine's player handle (this stage)

local function log(...) hod.log("info", "Practice mode:", ...) end

-- ---------------------------------------------------------------------------------------------------- online
local function online_now()
  if type(hod.is_host) == "function" and not hod.is_host() then return true end   -- (a guest)
  local ps = hod.players() or {}
  for i = 1, #ps do
    if ps[i].is_local == false then return true end   -- (the host's view: another machine's player)
  end
  return false
end

-- ---------------------------------------------------------------------------------------------------- rules
local function drop_rules(idx)
  local r = rules[idx]
  if not r then return end
  if r.dmg then hod.withdraw(r.dmg); log("invincibility rule withdrawn") end
  if r.atk then hod.withdraw(r.atk); log("one-hit kill rule withdrawn") end
  rules[idx] = nil
end
local function drop_all() for idx in pairs(rules) do drop_rules(idx) end end

local function apply_rules(p)   -- (the rules match the toggles; set from this player's own update)
  local idx = p.index or 1
  local r = rules[idx]
  if not r then r = {}; rules[idx] = r end
  if on.invincible and not r.dmg then
    r.dmg = hod.damage_rule{target = p, cancel = true}   -- (no seconds: until withdrawn)
    if r.dmg then log("invincibility rule set") else on.invincible = false; log("invincibility: no rule left (off)") end
  elseif not on.invincible and r.dmg then
    hod.withdraw(r.dmg); r.dmg = nil
    log("invincibility rule withdrawn")
  end
  if on.onehit and not r.atk then
    r.atk = hod.attack_rule{player = p, scale = ONEHIT_SCALE}   -- (no hits or seconds: until withdrawn)
    if r.atk then log("one-hit kill rule set") else on.onehit = false; log("one-hit kills: no rule left (off)") end
  elseif not on.onehit and r.atk then
    hod.withdraw(r.atk); r.atk = nil
    log("one-hit kill rule withdrawn")
  end
end

local function refill(p, force)
  local idx = p.index or 1
  if not force and last_refill[idx] and updates - last_refill[idx] < REFILL_GAP then return end
  local did = false
  if p.hp and p.hp_max and p.hp < p.hp_max then hod.heal(p, p.hp_max - p.hp); did = true end
  if p.mp and p.mp_max and p.mp < p.mp_max then hod.restore_mp(p, p.mp_max - p.mp); did = true end
  if did then last_refill[idx] = updates end
end

-- ---------------------------------------------------------------------------------------------------- keys
local frame_no, keys_frame, was, keys_now = 0, -1, {}, {}
local function key_now(name)   -- (one read per key a frame)
  if keys_frame ~= frame_no then
    if keys_frame < frame_no - 2 then was = {} end   -- (after a gap, a menu or a load: old taps are ignored)
    keys_now, keys_frame = {}, frame_no
  end
  local v = keys_now[name]
  if v == nil then
    local okk, d = pcall(hod.key, name)
    v = okk and d or false
    keys_now[name] = v
  end
  return v
end
local function pressed(action)
  local name = KEYS[action]
  if not name then return false end
  local down = key_now(name)
  local p = down and was[action] == false   -- (nil: the first read after a gap: ignored)
  was[action] = down
  return p
end

-- ---------------------------------------------------------------------------------------------------- status line
local BOLD = hod.sprite("data/opd/skill/dbg/p_dbg01.opd")   -- (the Hitbox overlay's bold font, frames 32-126)
local B_ADV = "45589:94669945558888888888558898<98:988;:5998<::8:889:9<989656885998:95:95585;999:67598;7885558"
local STATUS_X, STATUS_Y = 12, 690   -- (screen pixels of a 1280x720 view: bottom left, clear of the overlay's legend)
local function draw_text(s, x, y, tint)
  local o = {tint = tint, list = 6, depth = 1e6, space = "screen"}
  for i = 1, #s do
    local b = s:byte(i)
    if b >= 32 and b < 127 then
      if b > 32 then hod.draw(BOLD, b, x, y, o) end
      x = x + B_ADV:byte(b - 31) - 48
    end
  end
end
local function key_label(action) return KEYS[action] and ("[" .. KEYS[action] .. "]") or "" end
local function status_text(p)
  if not offline then return "PRACTICE MODE: off online", 0xFF8080 end
  local parts = {"PRACTICE", (KEEP_FULL and "HP/MP full " or "HP/MP ") .. key_label("refill"),
                 (on.invincible and "INVINCIBLE " or "invincible off ") .. key_label("invincible"),
                 (on.onehit and "1-HIT KILLS (rewards saved) " or "1-hit off ") .. key_label("onehit")}
  if p.x and p.y and type(hod.room_at) == "function" then
    local room = hod.room_at(p.x, p.y)
    if room then parts[#parts + 1] = "room " .. room end
  end
  parts[#parts + 1] = "dealt " .. (dealt and tostring(math.floor(dealt)) or "-")
  parts[#parts + 1] = "taken " .. (taken and tostring(math.floor(taken)) or (on.invincible and "0 (invincible)" or "-"))
  return table.concat(parts, "  "), 0xFFFFFF
end

-- ---------------------------------------------------------------------------------------------------- events
local seen = {}
local function drawer(p)   -- (this machine's lowest-numbered player that updated lately: keys and drawing, once a frame)
  local idx = p.index or 1
  seen[idx] = frame_no
  for i = 0, idx - 1 do
    if seen[i] and seen[i] >= frame_no - 2 then return false end
  end
  return true
end

hod.on("frame", function() frame_no = frame_no + 1 end)

hod.on("stage_start", function()
  rules, last_refill, seen, locals, dealt, taken = {}, {}, {}, {}, nil, nil   -- (the engine dropped last stage's rules; the toggles stay)
end)

hod.on("after_update", function(p)
  local now_offline = not online_now()   -- (from every player's update: a remote one's too)
  if now_offline ~= offline then
    offline = now_offline
    if offline then log("no online session: on again") else drop_all(); log("online session: off (nothing is sent)") end
  end
  if not p.is_local then return end
  updates = updates + 1
  locals[p.index or 1] = p
  local first = drawer(p)
  if first and pressed("status") then on.status = not on.status end
  if not offline then
    if first and on.status and hod.sprite_ready(BOLD) then draw_text((status_text(p)), STATUS_X, STATUS_Y, 0xFF8080) end
    return
  end
  local force = false
  if first then
    if pressed("invincible") then on.invincible = not on.invincible; log("invincible", on.invincible and "on" or "off") end
    if pressed("onehit") then
      on.onehit = not on.onehit
      log("one-hit kills", on.onehit and "on (experience, gold and drops are saved as usual)" or "off")
    end
    if pressed("refill") then force = true end
  end
  apply_rules(p)
  if KEEP_FULL or force then refill(p, force) end
  if first and on.status and hod.sprite_ready(BOLD) then
    local s, tint = status_text(p)
    draw_text(s, STATUS_X, STATUS_Y, tint)
  end
end)

local function mine(h)   -- (one of this machine's players this stage: the handles compare equal)
  if not h then return false end
  for _, q in pairs(locals) do if q == h then return true end end
  return false
end

-- A weapon's hit reaches `hit` with the weapon's collider as its attacker; only the `hurt` before it names the player
-- behind it (`by`). The hits come later, at the frame's drain, in the hurts' order: each takes its target's oldest hurt.
local hurts = {}            -- {target, mine, frame}: the hurts of others this frame, for their hits
local function hurt_was_mine(target)
  for i = 1, #hurts do
    if hurts[i].target == target then return table.remove(hurts, i).mine end
  end
  return false
end

hod.on("hurt", function(target, source, amount, _, _, by)
  if offline and not mine(target) then
    while hurts[1] and (hurts[1].frame < frame_no - 2 or #hurts >= 64) do table.remove(hurts, 1) end   -- (no hit came)
    hurts[#hurts + 1] = {target = target, mine = mine(by) or mine(source), frame = frame_no}
  end
  if not offline or not on.invincible or not mine(target) then return end
  taken = amount   -- (reached only when the damage rule was missed: the rule cancels first, then hit's hp_lost is 0)
  return {cancel = true}   -- (the fallback for a missed rule: the damage rule cancels first)
end)

hod.on("hit", function(attacker, target, hp_lost)
  if not offline or not hp_lost then return end
  local from_me = hurt_was_mine(target) or mine(attacker)
  if from_me and not mine(target) then
    dealt = hp_lost
    hod.log("debug", "dealt", hp_lost)
  end
  if mine(target) and hp_lost > 0 then taken = hp_lost end   -- (a cancelled hit lands 0: the hurt's amount stays)
end)

log("loaded: HP/MP", KEEP_FULL and "kept full" or "on its key", "; invincible", START.invincible and "on" or "off",
    "; one-hit kills", START.onehit and "on" or "off")
