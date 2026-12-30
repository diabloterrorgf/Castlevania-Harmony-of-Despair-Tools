-- The Shield Rod on the behaviour API: the proof (spec §11 step 3, docs/research/behaviour_api/SHIELD_ROD_BEHAVIOUR_PLAN.md
-- part I), side by side with the compiled feature "shield-rod" (tools/hodproxy/shieldrod.h, ported from
-- DanaCrysalis's CVHDmods with her permission). The same rules, from scripts + data alone:
--   Alucard holds a shield in one hand slot and the rod in the other. Guarding with the shield (its button held: X for
--   slot 0, Y for slot 1) and a new press of the rod's button casts that shield's SotN spell; its MP is paid once (too
--   little MP: the refused sound, nothing spent). Only one spell at a time per player (the Axe Knight also waits for the
--   last knight). Buffs (Leather DEF, Knight ATK, Shaman INT, Herald fire/thunder, Goddess dark resistance: x0.5) last
--   buff_frames and are shared with the players within share_x/share_y px of the caster, with a notice sprite; the
--   attacks replay SotN's traced spell geometry (the data's timelines: ticks, quads, child actors, events, sounds) as
--   strikes of the game's own colliders at the magic rule P + (P/64 + 0.25) x INT (floored, at least 1); the Axe Knight
--   walks the stage's floor and swings at a wall, a high step or the first enemy it touches; Medusa's beams home on the
--   nearest enemy; the Alucard Shield, while guarded with it, drains 1 MP every leech_drain_every frames and its guard
--   rectangle strikes every 6 frames: a contact that takes HP heals leech_hp, gives leech_mp MP and makes the caster
--   invulnerable for leech_invulnerable frames. The rod adds rod_attack_with_shield ATK to its own weapon while the
--   other hand holds a shield. Online, the caster announces the cast (hod.net); other machines replay it without MP
--   and only the caster's machine strikes (the engine's strikes are the caster's machine's only).
-- The rod is the mod's own item "shield-rod" and the shields are the game's, all asked for by name (hod.item): the
-- script holds no item number. The rest is
-- settings.json (shieldrod.h's keys and defaults) and spells.bin, the Mod Loader's shield-rod.dat (format in
-- shieldrod.h's header), checked here as parse_data checks it.
-- Differences from shieldrod.h (where the API can't say it exactly; the closest behaviour is kept):
--   - No Alucard check (the API has no character field): any player holding the rod and a spell shield casts (the rod
--     and the shields are Alucard's items). The rod's ATK bonus asks for one of the data's 13 spell shields in the
--     other hand, not any item of the game's shield category (no item-category call).
--   - Buff and rod modifiers (hod.modifier atk/def/int, the rod's atk with item=) follow the state once per player
--     update (the compiled getters read it at every call): a buff ends at that player's update after its last frame.
--     Fire/thunder/dark resistance and the invulnerability are hurt-event answers ({amount = x0.5}, {cancel = true}).
--   - The status screen's numbers (rod +5, buffs, resistance %) are not shown (no status-summary call).
--   - Strikes: at most 768 live per mod (the engine's cap, each about its life + 0.1 s): when one is refused, this
--     player's update makes no more that frame (the compiled feature had no cap; Fire's ~228 areas a 6-frame pulse,
--     with 3 pulses live at once, fit).
--     Region areas pass their centre and half sizes; the engine rounds the half sizes up (at most 1 px wider).
--   - The Alucard Shield's contact area is the guard rectangle hod.guard_box gives during a guard, learned relative to
--     the player (mirrored after a turn). HoD's guard lasts about 80 ms a press (state 23) and the game's guard hand
--     and rectangle only then, so the leech strikes while the shield's button is held, as its MP drain does, over the
--     last rectangle learned (the compiled one struck only during a guard, so a held button never struck: runner 12's
--     re-check, shieldrod_leech_fail_diagnosis.md). The contact is the hit event
--     (queued; attacker = the strike's owner, its 5th argument the strike) instead of the enemy-HP hook: the heal and
--     the MP go through hod.heal / hod.restore_mp at the caster's drain (the same game calls), a frame later.
--   - The Axe Knight's "touched an enemy" is hod.strike_touched polled at its next update (the compiled attack thunk
--     sets it before that update: the same frame in practice).
--   - Draws: hod.draw's flip (the engine also sets the mirrored vertex flag) and opacity (vertex alpha; the compiled
--     one writes the sprite's opacity field). Quads: the packet the compiled one writes (vertex offsets in the art's own
--     pixels at the spell's origin, unscaled; the colour rotated to hod.draw_quads' 0xAARRGGBB; the half-texel uv
--     insets), but the engine draws each quad's frame at its rounded first vertex (sub-pixel) and batches quads of one
--     frame; draws past the engine's per-frame limits (512 draws, 2048 quad vertices) are dropped. Logic and draws are
--     two handlers (after_update, then frame) so each has its own instruction budget.
--   - Lua numbers are doubles (the compiled math is float32): powers, homing angles and positions can differ in the
--     last bits; Medusa's turn uses fmod for remainderf.
--   - MP: hod.spend_mp (MP >= cost, as the compiled check); the leech drain spends min(1, MP) (the compiled one clamps
--     at 0). Net: hod.net's own tags (not "SR"/"OD"): a machine with the compiled feature doesn't replay this mod's
--     casts, and the other way round; at most 4 announces a second per player.
--   - Sounds: at most 16 cues per frame for the mod (the engine's cap). The bank is hod.sound_bank's (every stage).
--   - The data is read once at load (the compiled one at the first guard); a file that fails a check turns the mod off
--     with the reason (the compiled feature logs it and does nothing). One step per player update with dt > 0.
local S = hod.data("rod-settings")
local ROD = assert(hod.item("shield-rod"), "the mod's item shield-rod is missing")
hod.claim_skill{item = ROD, result = "native"}   -- (its swing stays the game's own)
local function opt(k, lo, hi, d, whole)
  local v = S[k]
  if v == nil then return d end
  assert(type(v) == "number" and v >= lo and v <= hi and (not whole or v == math.floor(v)),
         "settings: " .. k .. " " .. lo .. ".." .. hi)
  return whole and math.tointeger(v) or v
end
local CFG = {
  rod_attack = opt("rod_attack_with_shield", 0, 999, 5), buff_frames = opt("buff_frames", 60, 100000, 4096, true),
  buff_amount = opt("buff_amount", 0, 999, 20), share_x = opt("share_x", 0, 10000, 320),
  share_y = opt("share_y", 0, 10000, 240), leech_hp = opt("leech_hp", 0, 999, 8), leech_mp = opt("leech_mp", 0, 999, 1),
  leech_invulnerable = opt("leech_invulnerable", 0, 10000, 96, true),
  leech_drain_every = opt("leech_drain_every", 1, 10000, 8, true), leech_power = opt("leech_power", 0, 9999, 30),
}

-- ---- game facts and Dana's measured numbers (shieldrod.h)
local BTN = {[0] = 0x20, [1] = 0x40}   -- (X, Y in the held-button mask, by hand slot)
local LEECH_HIT_FRAMES, IRON_HIT_FRAMES, IRON_PULSE_FRAMES = 6, 12, 3
local VIEW_W, VIEW_H = 854, 480         -- (the close view at 1280x720, sprite scale 1.5)
local ORIGIN_X, ORIGIN_Y = 64, 47       -- (the native knight frames' pivot)
local REFUSED = "SE_SYS_GET_MAGICITEM"
local LEATHER, KNIGHT, IRON, AXE, HERALD, DARK, GODDESS, SHAMAN, MEDUSA, SKULL, FIRE, ALUCARD, ALUCART = 0, 1, 2, 3, 4,
  5, 6, 7, 8, 9, 10, 11, 12
local NSPELLS = 13
local NAMES = {[0] = "Leather", "Knight", "Iron", "Axe Knight", "Herald", "Dark", "Goddess", "Shaman", "Medusa", "Skull",
               "Fire", "Alucard", "Alucart"}
local ATK, DEF, INT, FIRE_RES, THUNDER_RES, DARK_RES = 1, 2, 3, 4, 5, 6   -- (buff kinds: shieldrod.h's order + 1)
local IDLE, WALK, SWING = 0, 1, 2
local TAU = 2 * math.pi

-- ---- spells.bin (shieldrod.h parse_data: every index checked; any failure: the mod is off with the reason)
local B = hod.bytes("spells")
local N = B:len()
local REC = {24, 60, 12, 59, 37, 12, 6, 12, 4, 6, 24}
local function bad(why) error("shield-rod: spells.bin not used: " .. why, 0) end
if N < 56 then bad("not a shield-rod.dat (magic)") end
do
  local m = {B:unpack("B8", 0)}
  local want = {72, 79, 68, 83, 82, 68, 49, 0}   -- "HODSRD1\0"
  for i = 1, 8 do if m[i] ~= want[i] then bad("not a shield-rod.dat (magic)") end end
end
if B:unpack("I", 8) ~= 1 then bad("version is not 1") end
local CNT = {B:unpack("I11", 12)}
local OFF = {}
do
  local need = 56
  for i = 1, 11 do
    OFF[i] = need
    need = need + CNT[i] * REC[i]
  end
  if need ~= N then bad(string.format("its size is not what its counts say (%d, file %d)", need, N)) end
end
if CNT[1] ~= NSPELLS or CNT[2] ~= 1 or CNT[3] ~= NSPELLS or CNT[6] ~= 2 * NSPELLS or CNT[10] ~= CNT[6] + CNT[8] then
  bad("a fixed table has the wrong count")
end
local NQUADS, NTICKS, NEVENTS, NSOUNDS = CNT[4], CNT[5], CNT[7], CNT[9]
local OFF_QUAD, OFF_TICK = OFF[4], OFF[5]

-- the 13 shields by the game's names, in the data's spell order (its own item column isn't read)
local SHIELD_NAMES = {[0] = "leather-shield", "knight-shield", "iron-shield", "axe-knight-shield", "herald-shield",
                      "dark-shield", "goddess-shield", "shaman-shield", "medusa-shield", "skull-shield", "fire-shield",
                      "alucard-shield", "alucart-shield"}
local SHIELDS, SPELL_OF_ITEM = {}, {}   -- [spell] = {item, sprite, spell, mp, power, element}; [item] = row
for i = 0, NSPELLS - 1 do
  local _, sprite, spell, mp, power, element = B:unpack("IIIfiI", OFF[1] + 24 * i)
  local item = assert(hod.item("game:weapon/" .. SHIELD_NAMES[i]), "the game's " .. SHIELD_NAMES[i] .. " is missing")
  if spell ~= i or not (mp >= 0 and mp < 10000) or power < 0 or power > 100000 or sprite > 0xFF then
    bad("shield row " .. i .. " is not valid")
  end
  local row = {item = item, sprite = sprite, spell = spell, mp = mp, power = power, element = element}
  SHIELDS[i] = row
  SPELL_OF_ITEM[item] = row
end
local AXE_ROW = {}
do
  local v = {B:unpack("I7i8", OFF[2])}
  AXE_ROW.shield_frame, AXE_ROW.walk, AXE_ROW.swing, AXE_ROW.after = v[1], {[0] = v[2], v[3], v[4], v[5]}, v[6], v[7]
  AXE_ROW.walk_box = {x = v[8], y = v[9], w = v[10], h = v[11]}
  AXE_ROW.swing_box = {x = v[12], y = v[13], w = v[14], h = v[15]}
  for i = 8, 15 do if v[i] < -1024 or v[i] > 1024 then bad("the axe knight's boxes are not valid") end end
end
local NOTICE = {}   -- [spell][kind] = frame
for i = 0, NSPELLS - 1 do NOTICE[i] = {B:unpack("H6", OFF[3] + 12 * i)} end
for i = 0, NTICKS - 1 do   -- (a tick's quads within the table; first + count read at +13)
  local first, count = B:unpack("IH", OFF_TICK + 37 * i + 13)
  if first + count > NQUADS then bad("a tick's quads are outside the table") end
end
local CLIPS = {}
for i = 0, CNT[6] - 1 do
  local first, count, ef, ec = B:unpack("IHIH", OFF[6] + 12 * i)
  CLIPS[i] = {first = first, count = count, event_first = ef, event_count = ec}
end
local EVENTS = {}
for i = 0, NEVENTS - 1 do
  local tk, factory = B:unpack("HI", OFF[7] + 6 * i)
  EVENTS[i] = {tick = tk, factory = factory}
end
for i = 0, CNT[6] - 1 do
  local c = CLIPS[i]
  if c.count == 0 or c.first + c.count > NTICKS or c.event_first + c.event_count > NEVENTS then
    bad("a clip's ticks or events are outside the tables")
  end
end
local CHILDREN = {}
for i = 0, CNT[8] - 1 do
  local spell, facing, variant, fn, start, first, count = B:unpack("BBBBHIH", OFF[8] + 12 * i)
  if spell >= NSPELLS or facing > 1 or count == 0 or first + count > NTICKS then bad("a child is not valid") end
  CHILDREN[i] = {spell = spell, facing = facing, variant = variant, fn = fn, start = start, first = first, count = count}
end
local SOUNDS = {}
for i = 0, NSOUNDS - 1 do
  local tk, id = B:unpack("HH", OFF[9] + 4 * i)
  SOUNDS[i] = {tick = tk, cue = string.format("SE_SR_%04X", id)}
end
local TRACKS = {}   -- [track] = {[tick] = {cue, ...}} (the clips' tracks, then each child's)
for i = 0, CNT[10] - 1 do
  local first, count = B:unpack("IH", OFF[10] + 6 * i)
  if first + count > NSOUNDS then bad("a sound track is outside the table") end
  local by = {}
  for k = first, first + count - 1 do
    local s = SOUNDS[k]
    local l = by[s.tick]
    if not l then l = {}; by[s.tick] = l end
    l[#l + 1] = s.cue
  end
  TRACKS[i] = by
end
local ART = {}   -- [sprite * 2^32 + frame] = {pivot_x, pivot_y} (only frames the data lists are drawn)
for i = 0, CNT[11] - 1 do
  local sprite, frame, pvx, pvy, ox, oy = B:unpack("IIiiii", OFF[11] + 24 * i)
  local k = sprite * 4294967296 + frame
  if ART[k] == nil then ART[k] = {pvx - ox, pvy - oy} end
end
-- children by (spell, facing) and start, in the data's order (spawn_children's scan)
local CHILD_AT = {}
for i = 0, CNT[8] - 1 do
  local c = CHILDREN[i]
  local key = c.spell * 2 + c.facing
  local by = CHILD_AT[key]
  if not by then by = {}; CHILD_AT[key] = by end
  local l = by[c.start]
  if not l then l = {}; by[c.start] = l end
  l[#l + 1] = i
end
local NCLIPS = CNT[6]

-- the shield sprites (the game's P_ARSH%02X, served by the Mod Loader's recipes): one per sprite id the data uses
local SPRITE = {}
do
  local ids, seen = {}, {}
  local function want(id) if not seen[id] then seen[id] = true; ids[#ids + 1] = id end end
  for i = 0, NSPELLS - 1 do want(SHIELDS[i].sprite) end
  for k in pairs(ART) do want(k // 4294967296) end
  table.sort(ids)
  for n, id in ipairs(ids) do
    if n <= 16 and id <= 0xFF then SPRITE[id] = hod.sprite(string.format("data/opd/weapon/ar/p_arsh%02x.opd", id)) end
  end
  if #ids > 16 then hod.log("warn", "shield-rod: more than 16 shield sprites: some are not drawn") end
end
local BANK = hod.data("assets").sounds["shieldrod"]
hod.sound_bank(BANK.xsb, BANK.xwb)
hod.log("info", string.format("shield-rod: %d quads, %d ticks, %d children, %d sounds", NQUADS, NTICKS, CNT[8], NSOUNDS))

-- ---- the data's records, read when needed (the big tables stay in spells.bin)
local TICK_FMT, QUAD_FMT = "iihHBIHHhhhhBBih", "HHHh8H8I4HHB"
local function tick(i)
  local x, y, sc, fr, vis, first, cnt, _, scy, rot, hx, hy, hw, hh, mv, ang = B:unpack(TICK_FMT, OFF_TICK + 37 * i)
  return {x = x / 65536, y = y / 65536, scale = sc, frame = fr, visible = vis, first = first, count = cnt,
          scale_y = scy, rotation = rot, hx = hx, hy = hy, hw = hw, hh = hh, move = mv, angle = ang}
end
-- a quad as a flat array: [1] frame, [2] mode, [3] priority, [4..11] xy (x0 y0 .. x3 y3), [12..19] uv, [20..23]
-- colour (the packet's RRGGBBAA), [24] width, [25] height, [26] role
local function quad(i) return {B:unpack(QUAD_FMT, OFF_QUAD + 59 * i)} end
local function quads_of(t)   -- (once per tick table: hits and draws share it)
  local q = t.q
  if q then return q end
  q = {}
  for i = 0, t.count - 1 do q[i] = quad(t.first + i) end
  t.q = q
  return q
end

-- ---- per-player state (Dana's)
local states = {}    -- [player] = state
local leech_strikes = {}   -- [strike] = {player, gen, target, frame}
local generation = 0
local frame_no = 0
local function new_knight()
  local k = {phase = IDLE, t = 0, walked = 0, falling = 0, x = 0, y = 0, vy = 0, dir = 1, grounded = false,
             touched = false, sprite = 0, gen = 0, power = 0, trails = {}, strikes = {}}
  for i = 1, 6 do k.trails[i] = {x = 0, y = 0, frame = 62, age = 24, dir = 1} end
  return k
end
local function new_notices()
  local n = {}
  for i = 1, 6 do n[i] = {life = 0} end
  return n
end
local function state(p, create)
  local s = states[p]
  if s or not create then return s end
  s = {buff = {0, 0, 0, 0, 0, 0}, held = 0, knight = new_knight(), visual = {active = false}, actors = {}, leech = 0,
       leech_tick = 0, leech_gen = 0, leech_contact = 0, invulnerable = 0, notices = new_notices(), mods = {}, modv = {}}
  states[p] = s
  return s
end

-- the modifiers: made the first time they are needed, then set each update (withdrawn at the stage's end)
local warned_mod = false
local function set_mod(p, s, key, stat, value, item)
  if (s.modv[key] or 0) == value then return end
  local m = s.mods[key]
  if not m then
    m = hod.modifier{stat = stat, player = p, add = value, item = item}
    if not m then
      if not warned_mod then hod.log("warn", "shield-rod: no modifier left: a bonus does nothing"); warned_mod = true end
      return
    end
    s.mods[key] = m
  else
    hod.set_modifier(m, {add = value})
  end
  s.modv[key] = value
end
local function buff_mods(p, s)
  set_mod(p, s, "atk", "atk", s.buff[ATK] > 0 and CFG.buff_amount or 0)
  set_mod(p, s, "def", "def", s.buff[DEF] > 0 and CFG.buff_amount or 0)
  set_mod(p, s, "int", "int", s.buff[INT] > 0 and CFG.buff_amount or 0)
end

-- ---- this update's context (one player's after_update)
local LOCAL, INT_TOTAL, STAGE_W, STAGE_H, STRIKE_FULL
local function int_total(p)
  if INT_TOTAL == nil then
    local v = p.int
    INT_TOTAL = (v and v == v) and v or 0
  end
  return INT_TOTAL
end
-- the game's magic rule P + (P/64 + 0.25) x INT (SotN's spells have no skill row: the rule with the game's INT total)
local function magic_power(p, power)
  local v = power + (power / 64 + 0.25) * math.max(0, int_total(p))
  if v ~= v or v == math.huge or v == -math.huge then return 1 end
  return math.max(1, math.floor(v))
end
local function in_stage(x, y) return STAGE_W and x >= 0 and y >= 0 and x < STAGE_W and y < STAGE_H end
local function strike(p, t)
  if STRIKE_FULL or not LOCAL then return nil end
  local h = hod.strike(t)
  if not h then STRIKE_FULL = true end   -- (the mod's 768 are live: no more this update)
  return h
end
local function key_of(t, kind)
  if kind == "leech" then t["repeat"], t.key = LEECH_HIT_FRAMES / 60, 2
  elseif kind == "iron" then t["repeat"], t.key = IRON_HIT_FRAMES / 60 - 1e-6, 1
  elseif kind == "dark" then t.key = 0 end
  return t
end
-- shieldrod.h hit(): one area at (x, y), half sizes hw, hh (whole px)
local function hit(p, x, y, hw, hh, damage, element, kind)
  if not (x == x and y == y and math.abs(x) <= 1e7 and math.abs(y) <= 1e7) or not (damage > 0 and damage <= 1e6) or
     hw <= 0 or hh <= 0 or not in_stage(x, y) then
    return nil
  end
  local t = {owner = p, x = x, y = y, hw = math.min(hw, 4096), hh = math.min(hh, 4096), power = damage}
  if element ~= 0 then t.elements = element end
  return strike(p, key_of(t, kind))
end
-- area_hit(): clipped to the stage, one area per collision region it touches (the engine's regions)
local function area_hit(p, left, top, right, bottom, power, element, kind)
  if not STAGE_W or not (power > 0 and power <= 1e6) then return end
  left, top = math.max(0, left), math.max(0, top)
  right, bottom = math.min(STAGE_W - 1, right), math.min(STAGE_H - 1, bottom)
  if not (right - left >= 2) or not (bottom - top >= 2) then return end
  local hw, hh = math.max(1, (right - left) * 0.5), math.max(1, (bottom - top) * 0.5)
  local t = {owner = p, x = (left + right) * 0.5, y = (top + bottom) * 0.5, hw = math.min(hw, 4096),
             hh = math.min(hh, 4096), power = power, regions = true}
  if element and element ~= 0 then t.elements = element end
  strike(p, key_of(t, kind))
end
local function sounds(track, age, x, y)
  local by = TRACKS[track]
  local l = by and by[age]
  if not l then return end
  for _, cue in ipairs(l) do hod.sound(cue, x, y) end
end

-- ---- the Alucard Shield's contact area
local EQ = {[0] = "equip.main_hand", [1] = "equip.off_hand"}
local function eq(p, slot) return hod.get(p, EQ[slot]) end   -- (an item, or nil)
local function guarding_alucard_shield(p)
  local hand = p.guard
  if hand ~= 0 and hand ~= 1 or eq(p, hand) ~= SHIELDS[ALUCARD].item then return false end
  if not p.is_local then return true end   -- (remote copies: their guard slot comes in the snapshot)
  return (p.held or 0) & BTN[hand] ~= 0
end

-- ---- the Axe Knight
local function feet() return AXE_ROW.walk_box.y + AXE_ROW.walk_box.h - ORIGIN_Y end
local function half(v) return v >= 0 and v // 2 or -((-v) // 2) end   -- (C's int / 2)
local function knight_hit(p, k, box)
  local cx = k.x + (box.x + box.w * 0.5 - ORIGIN_X) * k.dir
  local cy = k.y + (box.y + box.h * 0.5 - ORIGIN_Y)
  local h = hit(p, cx, cy, half(box.w), half(box.h), k.power, 0)
  if h then k.strikes[#k.strikes + 1] = h end
end
local CYCLE = {[0] = 0, 0, 0, 1, 1, 2, 2, 3, 3, 3, 2, 2, 1, 1}
local function knight_frame(k)
  if k.phase == SWING then return k.t <= 1 and AXE_ROW.swing or AXE_ROW.after end
  return AXE_ROW.walk[CYCLE[k.walked % 14]]
end
local function floor_push(x, y) return hod.floor_push(x, y) or 0 end
local function wall(x, y) return hod.wall(x, y) == true end
local function update_knight(p, k)
  for _, t in ipairs(k.trails) do if t.age < 24 then t.age = t.age + 1 end end
  if k.phase == IDLE then return end
  if k.phase == WALK and not k.touched then   -- (its strikes' attack resolves since the last update)
    for _, h in ipairs(k.strikes) do
      if hod.strike_touched(h) then k.touched = true; break end
    end
  end
  if #k.strikes > 8 then table.remove(k.strikes, 1) end
  k.t = k.t + 1
  local a = AXE_ROW
  if k.phase == WALK then
    local ft = k.y + feet()
    local ahead = k.x + (a.walk_box.x + a.walk_box.w - ORIGIN_X) * k.dir + k.dir
    local walled = false
    if not k.grounded then   -- (SotN: 1 px a frame forward, gravity 1/8, at most 6)
      k.x = k.x + k.dir
      k.y = k.y + k.vy
      k.vy = math.min(6, k.vy + 0.125)
      local push = floor_push(k.x, k.y + feet())
      if push < 0 then
        k.y, k.grounded, k.vy = k.y + push, true, 0
        hod.sound("SE_SR_064B", k.x, k.y)
      end
    else
      if (k.t - 1) % 10 == 0 then hod.sound("SE_SR_064B", k.x, k.y) end
      if wall(ahead, ft - 24) or wall(ahead, ft - 40) then
        k.touched, walled = true, true   -- (a wall at chest height: swing now, this frame's walk skipped)
      else
        k.x = k.x + 2.5 * k.dir
        local pr = k.y + feet() + 8
        local push = floor_push(k.x, pr)
        if push < 0 and push >= -24 then k.y = k.y + pr + push - (k.y + feet())
        elseif push < -24 then k.touched = true   -- (a step too high: a wall)
        else k.grounded, k.vy = false, 0 end
      end
    end
    if not walled then
      if k.walked % 4 == 0 then
        local tr = k.trails[(k.walked // 4) % 6 + 1]
        tr.x, tr.y, tr.frame, tr.age, tr.dir = k.x, k.y, knight_frame(k), 0, k.dir
      end
      k.walked = k.walked + 1
      if k.walked % 6 == 1 then knight_hit(p, k, a.walk_box) end
      if k.walked > 360 then k.touched = true end   -- (six seconds at most)
      if not k.grounded then
        k.falling = k.falling + 1
        if k.falling > 90 then
          hod.log("info", "shield-rod: the Axe Knight found no floor; the spell ends")
          k.phase = IDLE
        end
      end
      if k.grounded then k.falling = 0 end
    end
  elseif k.phase == SWING then
    if k.t == 1 then knight_hit(p, k, a.swing_box) end
    if k.t >= 13 then k.phase = IDLE end
  end
  if k.phase == WALK and k.touched then
    k.phase, k.t = SWING, 0
    hod.sound("SE_SR_0634", k.x, k.y)
  end
end

-- ---- casting
local function clip_of(spell, dir) return CLIPS[spell * 2 + (dir < 0 and 1 or 0)] end
local function can_apply(p, s, sp)
  local x, y = p.x, p.y
  if s.visual.active or not (x and y and x == x and y == y) then return false end
  if sp.spell == AXE and s.knight.phase ~= IDLE then return false end
  return true
end
local function apply(p, s, sp)
  if not can_apply(p, s, sp) then return false end
  generation = generation + 1
  s.visual = {active = true, spell = sp.spell, sprite = sp.sprite, t = 0, dir = (p.facing or 1) < 0 and -1 or 1, x = p.x,
              y = p.y, gen = generation}
  return true
end
local function cast(p, s, sp)
  local mp = p.mp
  if not (mp and mp == mp) then return end
  if mp < sp.mp then
    hod.log("info", string.format("shield-rod: %s Shield spell: %.0f MP needed, %.0f left", NAMES[sp.spell], sp.mp, mp))
    hod.sound(REFUSED, p.x or 0, p.y or 0)
    return
  end
  if not can_apply(p, s, sp) then
    hod.log("info", string.format("shield-rod: %s Shield spell not cast (another is still active); no MP spent",
                                  NAMES[sp.spell]))
    return
  end
  if sp.mp > 0 and not hod.spend_mp(p, sp.mp) then return end   -- (the game has no MP spend of its own: as Dana's)
  apply(p, s, sp)
  hod.net.send(p, "cast", sp.spell)   -- (announced: other machines replay it without MP)
  hod.log("info", string.format("shield-rod: cast the %s Shield spell for %.0f MP (%.0f left)", NAMES[sp.spell], sp.mp,
                                p.mp or (mp - sp.mp)))
end

-- buffs: the caster and the players near it, on every machine (each buffs its own players' stats)
local function share_buff(p, kind)
  local own = state(p, true)
  own.buff[kind] = CFG.buff_frames
  buff_mods(p, own)
  local px, py = p.x, p.y
  if not (px and py) then return end
  for _, ally in ipairs(hod.players()) do
    if ally ~= p then
      local ax, ay = ally.x, ally.y
      if ax and ay and math.abs(ax - px) <= CFG.share_x and math.abs(ay - py) <= CFG.share_y then
        local a = state(ally, true)
        a.buff[kind] = CFG.buff_frames
        buff_mods(ally, a)
      end
    end
  end
end
local function spawn_children(s)
  local v = s.visual
  local by = CHILD_AT[v.spell * 2 + (v.dir < 0 and 1 or 0)]
  local list = by and by[v.t]
  if not list then return end
  local min_x, min_y, max_x, max_y = math.huge, math.huge, -math.huge, -math.huge
  local starts = {}
  for _, i in ipairs(list) do
    local t = tick(CHILDREN[i].first)
    starts[i] = t
    if v.spell == DARK then
      min_x, max_x = math.min(min_x, t.x), math.max(max_x, t.x)
      min_y, max_y = math.min(min_y, t.y), math.max(max_y, t.y)
    end
  end
  for _, i in ipairs(list) do
    local c = CHILDREN[i]
    local slot
    for k = 1, #s.actors do if not s.actors[k].active then slot = k; break end end
    if not slot and #s.actors < 96 then slot = #s.actors + 1 end
    if slot then
      generation = generation + 1
      local a = {active = true, spell = v.spell, gen = generation, sprite = v.sprite, clip = i, life = c.count, age = -1,
                 variant = c.variant, dir = v.dir, x = v.x, y = v.y, power = SHIELDS[c.spell].power, head_x = 0,
                 head_y = 0, heading = 0, rotation = 0, edges = {}}
      if v.spell == DARK then   -- (the 32 spawn points spread over HoD's close view, each actor moved whole)
        local t = starts[i]
        local u = max_x > min_x and (t.x - min_x) / (max_x - min_x) or 0.5
        local w = max_y > min_y and (t.y - min_y) / (max_y - min_y) or 0.5
        a.x = a.x + (u - 0.5) * (VIEW_W - 24) - t.x
        a.y = a.y + (w - 0.5) * (VIEW_H - 48) - t.y
      end
      s.actors[slot] = a
    end
  end
end
local BUFF_OF = {[6] = INT, [7] = ATK, [8] = DEF, [9] = FIRE_RES, [10] = THUNDER_RES, [15] = DARK_RES}
local function dispatch(p, s, t, factory)
  local v = s.visual
  local sp = SHIELDS[v.spell]
  local kind, variant = factory & 0xFFF, (factory >> 16) & 0x7F
  local x, y = v.x + t.x, v.y + t.y
  if kind == 55 then
    local b = BUFF_OF[variant]
    if b then
      share_buff(p, b)
      local line = 0
      for _, n in ipairs(s.notices) do if n.life ~= 0 then line = line + 1 end end
      s.notices[b] = {life = 120, x = v.x, y = v.y - 12 * line, sprite = v.sprite, frame = NOTICE[v.spell][b]}
    end
    return
  end
  if v.spell == AXE and kind == 88 and s.knight.phase == IDLE then
    local k = new_knight()
    generation = generation + 1
    k.phase, k.x, k.y, k.dir, k.sprite, k.gen = WALK, x, y, v.dir, sp.sprite, generation
    k.power = magic_power(p, sp.power)
    s.knight = k
  elseif v.spell == ALUCARD and kind == 44 then
    generation = generation + 1
    s.leech, s.leech_tick, s.leech_gen = CFG.buff_frames, 0, generation
  elseif v.spell == DARK and kind == 96 then
    area_hit(p, v.x - VIEW_W * 0.5, v.y - VIEW_H * 0.5, v.x + VIEW_W * 0.5, v.y + VIEW_H * 0.5, magic_power(p, sp.power), 0,
             "dark")
    hod.log("info", string.format("shield-rod: Dark area at (%.0f,%.0f), 854x480", v.x, v.y))
  end
end

-- ---- per-frame effects
local function copy(q) return table.move(q, 1, 26, 1, {}) end
local function lround16(v)
  local r = v >= 0 and math.floor(v + 0.5) or -math.floor(-v + 0.5)
  return math.max(-32768, math.min(32767, r))
end
local function actor_quad(a, t, src, segment)
  if a.spell == SKULL and src[26] == 1 then
    local q = copy(src)
    if a.dir > 0 then q[6] = q[4] + VIEW_W; q[10] = q[6]
    else q[4] = q[6] - VIEW_W; q[8] = q[4] end
    return q
  end
  local n = #a.edges
  if a.spell ~= MEDUSA or n < 2 then return src end
  local count = math.min(t.count, n - 1)
  if segment >= count then return src end
  local older, newer = a.edges[count - segment + 1], a.edges[count - segment]
  local q = copy(src)
  q[4], q[5], q[6], q[7] = lround16(older[1]), lround16(older[2]), lround16(newer[1]), lround16(newer[2])
  q[8], q[9], q[10], q[11] = lround16(older[3]), lround16(older[4]), lround16(newer[3]), lround16(newer[4])
  return q
end
local function quad_hit(p, a, q, damage, element)
  local dark = (q[20] | q[21] | q[22] | q[23]) & 0xFFFFFF == 0
  if q[2] & 1 ~= 0 and dark then return end
  local pieces = a.spell == FIRE and 4 or 1
  local function dist(i, j) local dx, dy = q[4 + i] - q[4 + j], q[5 + i] - q[5 + j]; return math.sqrt(dx * dx + dy * dy) end
  local across = dist(0, 4) + dist(2, 6) > dist(0, 2) + dist(4, 6)
  for part = 0, pieces - 1 do
    local mnx, mny, mxx, mxy = math.huge, math.huge, -math.huge, -math.huge
    for edge = 0, 1 do
      for e = 0, 1 do
        local l = across and edge * 2 or edge * 4
        local rt = l + (across and 4 or 2)
        local u = (part + e) / pieces
        local x, y = q[4 + l] + u * (q[4 + rt] - q[4 + l]), q[5 + l] + u * (q[5 + rt] - q[5 + l])
        mnx, mxx, mny, mxy = math.min(mnx, x), math.max(mxx, x), math.min(mny, y), math.max(mxy, y)
      end
    end
    area_hit(p, a.x + mnx, a.y + mny, a.x + mxx, a.y + mxy, damage, element)
  end
end
local function wrap(d)   -- (remainderf(d, tau): into [-pi, pi])
  d = math.fmod(d, TAU)
  if d > math.pi then d = d - TAU elseif d < -math.pi then d = d + TAU end
  return d
end
local function update_actor(p, a)
  a.age = a.age + 1
  if a.age >= a.life then a.active = false; return end
  local child = CHILDREN[a.clip]
  local t = tick(child.first + a.age)
  a.cur = t
  if a.spell == MEDUSA then
    local initial = (a.dir > 0 and 0x700 - (a.variant << 9) or (a.variant << 9) + 0x100) * TAU / 4096
    if a.age == 0 then
      a.head_x, a.head_y, a.heading = t.x, t.y, -initial
    else
      local e, ex, ey = hod.nearest_enemy(a.x + a.head_x, a.y + a.head_y, 600)
      if e then
        a.target = e
        local desired = math.atan(ey - a.y - a.head_y, ex - a.x - a.head_x)
        local turn = math.min(256, 80 + (a.age - 1) * 8) * TAU / 4096
        a.heading = a.heading + math.max(-turn, math.min(turn, wrap(desired - a.heading)))
      end
      local step = t.move / 65536
      a.head_x, a.head_y = a.head_x + math.cos(a.heading) * step, a.head_y + math.sin(a.heading) * step
    end
    a.rotation = a.heading + t.angle * TAU / 4096
    if a.head_x ~= a.head_x or a.head_y ~= a.head_y or math.abs(a.head_x) > 2048 or math.abs(a.head_y) > 2048 then
      a.active = false
      return
    end
    local e = {a.head_x, a.head_y - 8, a.head_x, a.head_y + 8}
    if t.count > 0 then
      local q = quads_of(t)[t.count - 1]
      local c, sn = math.cos(a.rotation), math.sin(a.rotation)
      local dx0, dy0, dx1, dy1 = q[6] - t.x, q[7] - t.y, q[10] - t.x, q[11] - t.y
      e = {a.head_x + c * dx0 - sn * dy0, a.head_y + sn * dx0 + c * dy0, a.head_x + c * dx1 - sn * dy1,
           a.head_y + sn * dx1 + c * dy1}
    end
    table.insert(a.edges, 1, e)
    if #a.edges > 19 then a.edges[20] = nil end
  end
  local medusa = a.spell == MEDUSA
  sounds(NCLIPS + a.clip, a.age, a.x + (medusa and a.head_x or t.x), a.y + (medusa and a.head_y or t.y))
  if a.power <= 0 or a.age % (a.spell == IRON and IRON_PULSE_FRAMES or 6) ~= 0 or not LOCAL or STRIKE_FULL then return end
  local damage = magic_power(p, a.power)
  local x, y = a.x + t.x, a.y + t.y
  local element = a.spell == FIRE and 0x100 or medusa and 0x8000 or 0
  local kind = a.spell == IRON and "iron" or nil
  if a.spell == IRON and t.count > 0 then   -- (the whole 128 px blade, in 8 tiles)
    local q = quads_of(t)[0]
    for part = 0, 7 do
      local mnx, mny, mxx, mxy = math.huge, math.huge, -math.huge, -math.huge
      for edge = 0, 1 do
        for e = 0, 1 do
          local u = (part + e) / 8
          local l = edge * 4
          local rt = l + 2
          local qx, qy = q[4 + l] + u * (q[4 + rt] - q[4 + l]), q[5 + l] + u * (q[5 + rt] - q[5 + l])
          mnx, mxx, mny, mxy = math.min(mnx, qx), math.max(mxx, qx), math.min(mny, qy), math.max(mxy, qy)
        end
      end
      hit(p, a.x + (mnx + mxx) * 0.5, a.y + (mny + mxy) * 0.5, math.max(1, math.ceil((mxx - mnx) * 0.5)),
          math.max(1, math.ceil((mxy - mny) * 0.5)), damage, element, kind)
    end
  elseif a.spell == SKULL then
    local qs = quads_of(t)
    for i = 0, t.count - 1 do
      if qs[i][26] == 1 then
        local q = actor_quad(a, t, qs[i], i)
        area_hit(p, a.x + math.min(q[4], q[6]), a.y + math.min(q[5], q[9]), a.x + math.max(q[4], q[6]),
                 a.y + math.max(q[5], q[9]), damage, 0)
      end
    end
  elseif a.spell == FIRE or a.spell == DARK then
    local qs = quads_of(t)
    for i = 0, t.count - 1 do
      quad_hit(p, a, actor_quad(a, t, qs[i], i), damage, element)
      if STRIKE_FULL then break end
    end
  elseif t.hw ~= 0 and t.hh ~= 0 then
    hit(p, x + t.hx * a.dir, y + t.hy, t.hw, t.hh, damage, element, kind)
  elseif medusa and t.count > 0 then   -- (SotN's six-pixel damage child follows the beam's head)
    hit(p, a.x + a.head_x, a.y + a.head_y, 6, 6, damage, element, kind)
  end
end
local function update_leech(p, s)
  local guarding = false
  if LOCAL then
    local held = p.held or 0
    for i = 0, 1 do
      guarding = guarding or (eq(p, i) == SHIELDS[ALUCARD].item and held & BTN[i] ~= 0)
    end
  else
    guarding = guarding_alucard_shield(p)
  end
  if not guarding then return end
  s.leech_tick = s.leech_tick + 1
  if LOCAL then   -- (the MP is the caster's own; a remote copy only replays the contact)
    local mp = p.mp
    if not (mp and mp == mp) then s.leech = 0; return end
    if s.leech_tick % CFG.leech_drain_every == 0 and mp > 0 then hod.spend_mp(p, math.min(1, mp)) end
    s.leech = s.leech - 1
    if s.leech == 0 or (p.mp or 0) <= 0 then s.leech = 0; return end
  else
    s.leech = s.leech - 1
    if s.leech == 0 then return end
  end
  -- (HoD's guard lasts about 80 ms a press, state 23, and the game's guard hand and rectangle only then: holding the
  -- button keeps no guard, runner 12's leech re-check. The strike follows the held button, as the drain does, over
  -- the live rectangle or the last one learned, mirrored after a turn)
  if s.leech_tick % LEECH_HIT_FRAMES == 0 and LOCAL and s.gbox and p.x and p.y then
    local g, dir = s.gbox, (p.facing or 1) < 0 and -1 or 1
    local l, t, r, b = g[1], g[2], g[3], g[4]
    if dir ~= g[5] then l, r = -r, -l end
    l, r, t, b = l + p.x, r + p.x, t + p.y, b + p.y
    if l then
      if not s.leech_logged then
        s.leech_logged = true
        hod.log("info", string.format("shield-rod: leech: first strike over (%.0f,%.0f)-(%.0f,%.0f)", l, t, r, b))
      end
      local h = hit(p, (l + r) * 0.5, (t + b) * 0.5, math.ceil((r - l) * 0.5), math.ceil((b - t) * 0.5),
                    magic_power(p, CFG.leech_power), 0, "leech")
      if h then leech_strikes[h] = {player = p, gen = s.leech_gen, frame = frame_no} end
    end
  end
end
-- The Alucard Shield's guard rectangle, relative to the player and its facing, learned whenever the game registers
-- one (hod.guard_box: only during a guard, state 23, about 80 ms a press) while that shield is in a hand: the leech
-- strikes over it later while the button is held (update_leech)
local function learn_guard(p, s)
  local hand = p.guard   -- (the hand guarding now: its shield must be the Alucard Shield, not the other hand's)
  if not (LOCAL and (hand == 0 or hand == 1) and eq(p, hand) == SHIELDS[ALUCARD].item) then return end
  local gl, gt, gr, gb = hod.guard_box(p)
  local x, y = p.x, p.y
  if not (gl and x and y) then return end
  if not s.gbox then
    hod.log("info", string.format("shield-rod: leech: guard box learned (%.0f,%.0f)-(%.0f,%.0f) from the player",
                                  gl - x, gt - y, gr - x, gb - y))
  end
  s.gbox = {gl - x, gt - y, gr - x, gb - y, (p.facing or 1) < 0 and -1 or 1}
end
local function update_effects(p, s)
  learn_guard(p, s)
  for _, n in ipairs(s.notices) do if n.life > 0 then n.life = n.life - 1 end end
  if s.invulnerable > 0 then s.invulnerable = s.invulnerable - 1 end
  if s.leech_contact > 0 then s.leech_contact = s.leech_contact - 1 end
  local v = s.visual
  if v.active then
    local c = clip_of(v.spell, v.dir)
    if v.t >= c.count then
      v.active = false
    else
      spawn_children(s)
      local t = tick(c.first + v.t)
      v.cur = t
      for i = c.event_first, c.event_first + c.event_count - 1 do
        local e = EVENTS[i]
        if e.tick == v.t then dispatch(p, s, t, e.factory) end
      end
      sounds(v.spell * 2 + (v.dir < 0 and 1 or 0), v.t, v.x + t.x, v.y + t.y)
      local sp = SHIELDS[v.spell]
      if v.spell ~= DARK and t.hw ~= 0 and t.hh ~= 0 and v.t % 6 == 0 and sp.power > 0 and LOCAL then
        hit(p, v.x + t.x + t.hx * v.dir, v.y + t.y + t.hy, t.hw, t.hh, magic_power(p, sp.power), 0)
      end
      v.t = v.t + 1
    end
  end
  for _, a in ipairs(s.actors) do
    if a.active then update_actor(p, a) end
  end
  if s.leech > 0 then update_leech(p, s) end
end

hod.on("after_update", function(p, dt)
  if not (dt > 0) then return end
  frame_no = frame_no + 1
  if frame_no % 120 == 0 then   -- (old leech strikes go: their contacts arrive within a few frames)
    for h, e in pairs(leech_strikes) do
      if frame_no - e.frame > 240 then leech_strikes[h] = nil end
    end
  end
  local alive = p.alive
  local s = state(p, alive == true)
  if not s then return end
  for k = 1, 6 do if s.buff[k] > 0 then s.buff[k] = s.buff[k] - 1 end end
  LOCAL, INT_TOTAL, STRIKE_FULL = p.is_local == true, nil, false
  STAGE_W, STAGE_H = hod.stage_size()
  if not alive then
    s.held, s.knight, s.visual, s.leech = 0, new_knight(), {active = false}, 0
    s.actors, s.notices = {}, new_notices()
  else
    update_effects(p, s)
    update_knight(p, s.knight)
    if not LOCAL then
      s.held = 0
    else
      local held = p.held or 0
      local pressed = held & ~s.held
      s.held = held
      local items = {[0] = eq(p, 0), [1] = eq(p, 1)}
      for shield = 0, 1 do
        local rod = 1 - shield
        if items[rod] == ROD and held & BTN[shield] ~= 0 and pressed & BTN[rod] ~= 0 then
          local sp = items[shield] and SPELL_OF_ITEM[items[shield]]
          if sp then cast(p, s, sp) end
        end
      end
    end
  end
  buff_mods(p, s)
  -- the rod's ATK on its own weapon while the other hand holds a (spell) shield
  local e0, e1 = eq(p, 0), eq(p, 1)
  local other
  if e0 == ROD then other = e1 elseif e1 == ROD then other = e0 end
  local with_shield = other ~= nil and SPELL_OF_ITEM[other] ~= nil
  set_mod(p, s, "rod", "atk", with_shield and CFG.rod_attack or 0, ROD)
end, {filter = {player = true}})

-- ---- the Alucard Shield's contact: a strike of its leech took HP from an enemy
hod.on("hit", function(attacker, target, hp_lost, elements, sk)
  if not sk then return end
  local e = leech_strikes[sk]
  if not e then return end
  local p = e.player
  local s = states[p]
  if not s or s.leech <= 0 or s.leech_gen ~= e.gen or s.leech_contact > 0 or not p.alive then return end
  if not (hp_lost and hp_lost > 0) or not target or e.target == target then return end
  e.target = target
  s.leech_contact, s.invulnerable = LEECH_HIT_FRAMES, CFG.leech_invulnerable
  if not s.contact_logged then
    s.contact_logged = true
    hod.log("info", string.format("shield-rod: leech: first contact (%.0f HP taken): +%g HP, +%g MP", hp_lost,
                                  CFG.leech_hp, CFG.leech_mp))
  end
  if CFG.leech_hp > 0 then hod.heal(p, CFG.leech_hp) end           -- (the game's recovery: green number, sync)
  if CFG.leech_mp > 0 then hod.restore_mp(p, CFG.leech_mp) end     -- (hearts are HoD's MP)
end)

-- ---- incoming damage: the Alucard Shield's invulnerability cancels it; Herald/Goddess resistances halve it
hod.on("hurt", function(target, source, amount, elements)
  local s = states[target]
  if not s or not (amount and amount >= 0) then return end
  if s.invulnerable > 0 then return {cancel = true} end
  local el = elements or 0
  if (s.buff[FIRE_RES] > 0 and el & 0x100 ~= 0) or (s.buff[THUNDER_RES] > 0 and el & 0x400 ~= 0) or
     (s.buff[DARK_RES] > 0 and el & 0x1000 ~= 0) then
    return {amount = amount * 0.5}
  end
end)

-- ---- online: a remote copy replays an announced cast (no MP; the strikes are its own machine's)
hod.net.on("cast", function(sender, value)
  if not sender or sender.is_local or sender.alive ~= true then return end
  local sp = math.type(value) == "integer" and SHIELDS[value] or nil   -- (the spell's number, 0-12)
  if not sp then return end
  local s = state(sender, true)
  if apply(sender, s, sp) then
    hod.log("info", string.format("shield-rod: online player %d cast the %s Shield spell", sender.index or -1,
                                  NAMES[sp.spell]))
  else
    hod.log("info", string.format("shield-rod: online player %d's %s Shield spell not replayed (a spell is still active)",
                                  sender.index or -1, NAMES[sp.spell]))
  end
end)

-- ---- drawing (the frame handler: after after_update, its own budget)
local BSX, BSY, READY, DRAW_FULL, QUAD_FULL
local function ready(id)
  local spr = SPRITE[id]
  if not spr then return nil end
  local r = READY[id]
  if r == nil then r = hod.sprite_ready(spr); READY[id] = r end
  return r and spr or nil
end
local function draw_frame(id, frame, wx, wy, scale, dir, add, opacity, scale_y, rotation)
  if DRAW_FULL or not (scale > 0) or scale_y == 0 or not (wx == wx and wy == wy) then return end
  local pv = ART[id * 4294967296 + frame]
  local spr = pv and ready(id)
  if not spr then return end   -- (only frames the data lists)
  local sx, sy = BSX * scale, BSY * ((scale_y == nil or scale_y < 0) and scale or scale_y)
  if not (sx >= 1 / 64 and sx <= 64 and sy >= 1 / 64 and sy <= 64) then return end
  if pv[1] < -4096 or pv[1] > 4096 or pv[2] < -4096 or pv[2] > 4096 then return end
  local o = {scale_x = sx, scale_y = sy, opacity = math.max(0, math.min(1, opacity or 1)), flip = dir < 0,
             pivot_x = pv[1], pivot_y = pv[2]}
  if add then o.blend = "add" end
  if rotation and rotation ~= 0 and rotation == rotation then o.angle = rotation end
  if not hod.draw(spr, frame, wx, wy, o) then DRAW_FULL = true end
end
-- the PSX quads of a tick, in priority order (stable), batched by frame and blend
local CORNERS = {0, 1, 3, 2}
local function draw_quads(id, qs, count, x, y, a, t)
  if QUAD_FULL or count == 0 then return end
  local spr = ready(id)
  if not spr then return end
  local order = {}
  for i = 0, count - 1 do order[i + 1] = i end
  table.sort(order, function(m, n)
    local pm, pn = qs[m][3], qs[n][3]
    if pm ~= pn then return pm < pn end
    return m < n
  end)
  local verts, bframe, badd = {}, nil, nil
  local function flush()
    if #verts > 0 and not QUAD_FULL then
      local o = {source = {spr, bframe}, verts = verts}
      if badd then o.blend = "add" end
      if not hod.draw_quads(o) then QUAD_FULL = true end
    end
    verts = {}
  end
  for _, i in ipairs(order) do
    local q = a and actor_quad(a, t, qs[i], i) or qs[i]
    local frame, add = q[1], q[2] & 1 ~= 0
    if ART[id * 4294967296 + frame] then   -- (the compiled draw_quad goes through draw_frame: listed frames only)
      if frame ~= bframe or add ~= badd or #verts >= 400 then flush(); bframe, badd = frame, add end
      local iu = q[24] > 0 and 1 / (2 * q[24]) or 0
      local iv = q[25] > 0 and 1 / (2 * q[25]) or 0
      for _, k in ipairs(CORNERS) do   -- (the mod's TL, TR, BR, BL from the PSX corner order 0 1 2 3)
        local c = q[20 + k]
        verts[#verts + 1] = {x + q[4 + 2 * k], y + q[5 + 2 * k], iu + (1 - 2 * iu) * q[12 + 2 * k] / 65535,
                             iv + (1 - 2 * iv) * q[13 + 2 * k] / 65535, (c >> 8 | (c & 0xFF) << 24) & 0xFFFFFFFF}
      end
    end
  end
  flush()
end
local function draw_tick(id, t, x, y, dir, a)
  local count = math.min(t.count, 128)
  if count > 0 then draw_quads(id, quads_of(t), count, x, y, a, t) end
  if t.visible ~= 0 then
    draw_frame(id, t.frame, x + t.x, y + t.y, t.scale / 256, dir, false, 1, t.scale_y / 256, t.rotation * 360 / 4096)
  end
end
hod.on("frame", function(p, dt)
  local s = states[p]
  if not s then return end
  local sx, sy = p.scale_x, p.scale_y
  if not (sx and sy) or math.abs(sx) < 1e-6 or math.abs(sy) < 1e-6 then return end
  BSX, BSY, READY, DRAW_FULL, QUAD_FULL = math.abs(sx), math.abs(sy), {}, false, false
  local k = s.knight
  for _, tr in ipairs(k.trails) do
    if tr.age < 24 then draw_frame(k.sprite, tr.frame, tr.x, tr.y, 1, tr.dir, false, (128 - tr.age * 2) / 256) end
  end
  if k.phase ~= IDLE then draw_frame(k.sprite, knight_frame(k), k.x, k.y, 1, k.dir) end
  local v = s.visual
  if v.active then
    local c = clip_of(v.spell, v.dir)
    local i = math.min(math.max(0, v.t - 1), c.count - 1)
    local t = (v.cur and v.t - 1 == i) and v.cur or tick(c.first + i)
    draw_tick(v.sprite, t, v.x, v.y, v.dir)
  end
  for _, a in ipairs(s.actors) do
    if a.active and a.age >= 0 and a.age < a.life then
      local t = a.cur or tick(CHILDREN[a.clip].first + a.age)
      draw_tick(a.sprite, t, a.x, a.y, a.dir, a)
    end
  end
  for _, n in ipairs(s.notices) do
    if n.life > 0 then draw_frame(n.sprite, n.frame, n.x, n.y - 72, 1, 1, false, math.min(1, n.life / 20)) end
  end
end, {filter = {player = true}})

hod.on("stage_end", function()
  for _, s in pairs(states) do
    for _, m in pairs(s.mods) do hod.withdraw(m) end
  end
  states, leech_strikes = {}, {}
end)
