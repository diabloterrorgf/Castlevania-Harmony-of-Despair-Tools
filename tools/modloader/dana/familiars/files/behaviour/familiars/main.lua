-- Dana's Familiars on the behaviour API: the proof (docs/research/behaviour_api/FAMILIARS_BEHAVIOUR_PLAN.md §3), to
-- replace the compiled feature "familiars" (tools/hodproxy/familiars.h, ported from DanaCrysalis's CVHDmods with her
-- permission) once the side-by-side game check (plan §5) passes. The same rules, from scripts + data alone:
--   A familiar card in Alucard's Enchanted slot (equipment word 13) makes its familiar follow him. The Ghost clings to
--   an enemy and strikes with SotN's orb ring (soul steal from enough cards); the Bat dives at the first enemy in its
--   lane; the Demon casts fire, ice and lightning in turn; the Sword circles or rushes, and on down, down-forward,
--   forward, up-forward, up, down + X/Y (each within 30 frames) casts Sword Brothers for MP; the Faerie cures poison,
--   curse and stone and casts Charlotte's Heal below a share of max HP. Copies owned scale power and cooldowns; damage
--   is the game's spell rule with Alucard's INT. Every machine runs every Alucard's familiar; only the owner's machine
--   strikes, heals and spends MP.
-- Data: settings.json (familiars.h's keys and Dana's defaults, without the *_item keys);
-- the cards are the mod's own items ghost, bat, faerie, demon and sword, asked for by name (hod.item); art (the art recipe's
-- frame map as JSON: ghost_first, ghost_orb, bat_first, demon_first, sword_first, sword_upgraded, sword_trail,
-- part_frame[126], anim_start[46] (65535 = none), steps [[ticks, part], ...]; offline/make_art_json.py writes it from
-- the loader's familiars.dat until the recipe writes it). Everything is checked at load: a bad value stops the mod
-- with the reason (the compiled feature turned itself off).
--
-- Built engine parts used (proxy ec06885, ce0c377, 58dcd25 and older): hod.body_sprite(p) (G1) for every draw, depth
-- 40000 / list 5 on hod.draw and hod.draw_quads (G2), p.character (G9), the global tick (p == nil) as the mod's clock,
-- hod.enemy_boxes (G3) once per tick per familiar, hod.owned (G5) for the copies, hod.strike with target / min_y
-- (G11: the engine re-aims each hit at the target's box at prepare), the hit event's strike argument, hod.spend_mp,
-- hod.heal, hod.net, hod.sound / hod.sound_bank, hod.rand_int, p.int, p.held, hod.get(p, "equip.enchanted"),
-- hod.get(enemy, "alive"), hod.has_status / hod.cure_status (G6: the Faerie's cure), hod.cast_skill (G7: her Heal
-- object) with hod.skill_power for the spell kind as the fallback (G7b), hod.soul_orb / hod.exists (G8: the Ghost's
-- soul steal heals when the orb arrives).
--
-- G10 (strike keys 0-63) is not needed: runner 9's penned run (2026-12-01) showed repeat = 0 with no key lands the
-- same hits per enemy as the compiled per-sword keys (plan §2 G10).
--
-- Differences from familiars.h that stay after the gaps are built (the closest behaviour is kept):
--   - Alucard is p.character == hod.character("game:character/alucard"), not a vtable compare.
--   - Logic runs in after_update (every player, every machine), draws in the frame handler (its own budget), both in
--     p's own update; the compiled tick and draw hooks run at the same points.
--   - Lua numbers are doubles (the compiled math is float32): positions and powers can differ in the last bits.
--   - Hurt boxes: G3 gives bounds, so a quad's centre is its bounds' middle (the compiled one averages the four
--     vertices); they come nearest the query point first (the compiled cache in slot order), which only breaks ties.
--     Immune boxes (two strikes without HP) are keyed by (enemy, part) and last 480 ticks of the mod's clock (the
--     compiled 8 s of wall time).
--   - Logs name the enemy handle, not its name (no enemy-name call).
--   - Voice-line rolls use hod.rand_int (the compiled LCG; both differ per machine anyway).
--   - Remote copies: the owner sends its copies ("copies", 1-99) when the familiar starts and when the count changes
--     (at most once a second); remote looks use it (the compiled code read this machine's save: a wrong number).
--     Sword Brothers is announced with hod.net ("brothers", the copies), not the "SB"/"RO" spawn tags: a machine with
--     the compiled feature doesn't replay it, and the other way round (plan §4, accepted).
--   - The Faerie's wander phase starts from the player number (the compiled one from the owner's address).
--   - Strikes: at most 768 live per mod (the engine's cap); one refused stops this player's strikes for that update.
--   - The Faerie's cure is queued (hod.cure_status, run at p's drain, which cures only a status p still has); the
--     compiled one called the Remedy cure at once. Her log line is written when it is queued.
--   - The Heal object gets p's facing as its direction (hod.cast_skill takes 1 or -1; the compiled factory call passed
--     0). The spell itself is settings faerie_heal_spell, by the game's name.
local S = hod.data("settings")
local ARTV = hod.data("art")
local TEST = {}            -- the pure functions the offline harness checks (and its one switch, no_prefilter)
FAMILIARS_TEST = TEST

-- ---- settings (familiars.h kRanges; lo, hi, default, whole)
local RANGES = {
  {"max_copies", 1, 99, 9, true}, {"search_x", 1, 5000, 240},
  {"search_y", 1, 5000, 144}, {"ghost_power_l1", 0, 9999, 10}, {"ghost_power_max", 0, 9999, 40},
  {"ghost_steal_from", 0, 98, 7, true}, {"ghost_steal_max", 0, 999, 8}, {"ghost_steal_l1", 0, 999, 8}, {"ghost_delay_scale", 0.05, 10, 0.5},
  {"ghost_min_delay", 1, 10000, 42, true}, {"ghost_approach_divisor", 1, 1000, 24}, {"ghost_approach_max", 0.1, 100, 2.5},
  {"ghost_cling_share", 0.01, 1, 0.12}, {"ghost_cling_catch_up", 0.1, 100, 3.5}, {"ghost_cling_hold", 0, 1000, 16},
  {"ghost_cling_release", 0, 1000, 64}, {"ghost_lost_grace", 0, 10000, 60, true}, {"ghost_face_dead_zone", 0, 100, 6},
  {"bat_power_l1", 0, 9999, 8}, {"bat_power_max", 0, 9999, 30}, {"bat_cooldown", 1, 10000, 50, true},
  {"demon_power_l1", 0, 9999, 14}, {"demon_power_max", 0, 9999, 48}, {"demon_cooldown", 1, 10000, 86, true},
  {"sword_power_l1", 0, 9999, 12}, {"sword_power_max", 0, 9999, 44}, {"sword_cooldown", 1, 10000, 66, true},
  {"brothers_mp", 0, 999, 30}, {"brothers_power_l1", 0, 9999, 20}, {"brothers_power_max", 0, 9999, 60},
  {"brothers_radius", 1, 10000, 800}, {"faerie_cure_cooldown_1", 0.1, 3600, 12},
  {"faerie_cure_cooldown_max", 0.1, 3600, 4}, {"faerie_heal_cooldown_1", 0.1, 3600, 45},
  {"faerie_heal_cooldown_max", 0.1, 3600, 20}, {"faerie_heal_below", 0.01, 0.99, 0.33},
  {"faerie_cure_sound", 0, 65535, 0x885, true}, {"faerie_heal_sound", 0, 65535, 0x887, true},
  -- (a test switch, not in familiars.h: 1 / true = the Sword Brothers wheel plays but makes no strikes, so a game check
  --  can tell its hits from the other hits in the run; default 0)
  {"debug_no_wheel_strikes", 0, 1, 0, true},
}
local V = {}
do
  local known = {faerie_heal_spell = true}
  for _, r in ipairs(RANGES) do
    local k, lo, hi, d, whole = r[1], r[2], r[3], r[4], r[5]
    known[k] = true
    local v = S[k]
    if type(v) == "boolean" and lo == 0 and hi == 1 and whole then v = v and 1 or 0 end   -- (a switch: true / false)
    if v == nil then
      V[k] = d
    else
      assert(type(v) == "number" and v == v and v >= lo and v <= hi and (not whole or v == math.floor(v)),
             "settings: " .. k .. " must be " .. (whole and "a whole number " or "") .. lo .. ".." .. hi)
      V[k] = whole and math.tointeger(v) or v
    end
  end
  for k in pairs(S) do assert(known[k], "settings: unknown key " .. tostring(k)) end
end
-- the Faerie's heal: a spell of the game, by name
local HEAL = hod.item(S.faerie_heal_spell or "game:spell/heal")
assert(HEAL, "settings: faerie_heal_spell must be a spell of the game, such as game:spell/heal")
local ALUCARD = hod.character("game:character/alucard")

-- ---- the cards: the mod's own items, by name
local NAMES = {"ghost", "bat", "faerie", "demon", "sword"}
local ITEM, KIND_OF = {}, {}
for _, n in ipairs(NAMES) do
  local it = assert(hod.item(n), "the mod's item " .. n .. " is missing")
  ITEM[n], KIND_OF[it] = it, n
end

-- ---- the frame map (familiars.h parse_art's checks), copied into 0-based tables
local FRAME_KEYS = {"ghost_first", "ghost_orb", "bat_first", "demon_first", "sword_first", "sword_upgraded", "sword_trail"}
local ART, PART_FRAME, ANIM_START, STEP_T, STEP_P = {}, {}, {}, {}, {}
local NO_ANIM = 65535
local NSTEPS = 0
do
  local function int_in(v, lo, hi) return math.type(v) == "integer" and v >= lo and v <= hi end
  for _, k in ipairs(FRAME_KEYS) do   -- (the draws add up to 16 to a first frame: demon_first + 5 + 4 x 2 + 3)
    assert(int_in(ARTV[k], 0, 65535 - 16), "art: " .. k .. ", a frame number 0.." .. (65535 - 16))
    ART[k] = ARTV[k]
  end
  local n = 0
  for i, v in ipairs(ARTV.part_frame or {}) do
    assert(int_in(v, 0, 65535), "art: part_frame values 0..65535")
    PART_FRAME[i - 1], n = v, i
  end
  assert(n == 126, "art: part_frame must have 126 entries")
  n = 0
  for i, v in ipairs(ARTV.anim_start or {}) do
    assert(int_in(v, 0, 65535), "art: anim_start values 0..65535")
    ANIM_START[i - 1], n = v, i
  end
  assert(n == 46, "art: anim_start must have 46 entries")
  for i, s in ipairs(ARTV.steps or {}) do
    assert(i <= 100000, "art: at most 100000 steps")
    assert(int_in(s[1], -32768, 32767) and int_in(s[2], -32768, 32767), "art: each step is [ticks, part] (i16)")
    STEP_T[i - 1], STEP_P[i - 1], NSTEPS = s[1], s[2], i
  end
  for a = 0, 45 do
    assert(ANIM_START[a] == NO_ANIM or ANIM_START[a] < NSTEPS, "art: an animation starts past the steps")
  end
  for _, need in ipairs({4, 14, 18}) do   -- (the Faerie's wings, her hover, her use pose: without them she can't act)
    assert(ANIM_START[need] ~= NO_ANIM, "art: the Faerie's animation " .. need .. " is missing")
  end
end

local BANK = hod.data("assets").sounds["familiar"]
hod.sound_bank(BANK.xsb, BANK.xwb)
hod.log("info", string.format("familiars: %d cards; %d Faerie steps", #NAMES, NSTEPS))

-- ---- game facts and Dana's tuning (familiars.h)
local DEPTH, LIST = 40000, 5            -- above enemies; render list 5 where the body's is lower (G2)
local GHOST_REACH = 16
local DELAY = {120, 120, 100, 100, 90, 90, 75, 75, 60}   -- SotN's Ghost attack delays by level/10
local IMMUNE_TICKS = 480                -- (the compiled 8 s)
local CUE = {faerie_oh_no = 0x891, fire_spear = 0x8A3, ice_spear = 0x8A4, thunder_spear = 0x8A5, slash = 0x8B2,
             slice = 0x8B3, sweep = 0x672, wing_flap = 0x6C6, glass_shards = 0x6B0, screech = 0x64E, swoosh = 0x63F,
             brothers = 0x8B6, magic_switch = 0x69D, heal = 0x68E}
local PAD_LEFT, PAD_RIGHT, PAD_UP, PAD_DOWN, PAD_ATTACK = 1, 2, 4, 8, 0x20 | 0x40
local BROTHERS_COPIES, BROTHERS_SPACING = 64, 2
local BROTHERS_SPIN, BROTHERS_TOP, BROTHERS_CENTRE, BROTHERS_SPEED = 360 / 64, 200, 40, 25
local DEMON_ELEMENTS = {[0] = 0x100, [1] = 0x200, [2] = 0x400}   -- fire, ice, lightning (hod.elements bits)
local SWORD_RUSH_COPIES, SWORD_LANE_HEIGHT = 7, 56
local STATUS_COUNT, FAERIE_USE_POSE, FAERIE_REST_TICKS, FAERIE_REACH_TICKS, FAERIE_USE_TICKS = 3, 11, 60, 150, 240
local TICK = 1 / 60
local INF = math.huge
local RAD = math.pi / 180

-- ---- math (familiars.h)
local floor, ceil, sqrt, sin, cos, abs, min, max = math.floor, math.ceil, math.sqrt, math.sin, math.cos, math.abs, math.min,
  math.max
local function round(x) return x >= 0 and floor(x + 0.5) or -floor(-x + 0.5) end   -- (lround)
local function clamp(x, lo, hi) return x < lo and lo or (x > hi and hi or x) end
local function finite(x) return x == x and x ~= INF and x ~= -INF end
local function hypot(x, y) return sqrt(x * x + y * y) end
local function angle_of(dx, dy) return round(math.atan(-dy, dx) * 4096 / (2 * math.pi)) & 0xFFF end   -- (y up)
local function step_angle(target, current, step)
  local d = ((target - current + 2048) & 0xFFF) - 2048
  return (current + clamp(d, -step, step)) & 0xFFF
end
local function sin_a(a) return sin(a * 2 * math.pi / 4096) end
local function cos_a(a) return cos(a * 2 * math.pi / 4096) end
local function ease(tick, duration)
  local t = clamp(tick / duration, 0, 1)
  return t * t * (3 - 2 * t)
end
local function lerp(a, c, t) return a + (c - a) * t end
local function remainder(x, y)   -- (remainderf: the nearest multiple, ties to even)
  local n = x / y
  local k = floor(n + 0.5)
  if k - n == 0.5 and k % 2 ~= 0 then k = k - 1 end
  return x - k * y
end
local function roll(n) return hod.rand_int(0, n - 1) end
local function leash() return hypot(V.search_x, V.search_y) + 88 end
TEST.angle_of, TEST.step_angle, TEST.ease, TEST.remainder = angle_of, step_angle, ease, remainder

-- ---- the mod's clock: the global tick (p == nil) runs once per 1/60 s of frame time (G1)
local NOW = 0
hod.on("tick", function(p) if p == nil then NOW = NOW + 1 end end)

-- ---- per-call state of the player being updated
local LOCAL, STRIKE_FULL, PLAYER = false, false, nil

local function sound_id(x, y, id)
  if finite(x) and finite(y) and abs(x) <= 2e9 and abs(y) <= 2e9 then
    hod.sound(string.format("SE_FM_%04X", id & 0xFFFF), x, y)
  end
end

-- ---- enemy hurt boxes. A box: {enemy, x0, y0, x1, y1, x, y, kind = "rect" | "circle" | "quad", guard, part}
local IMMUNE = {}          -- {enemy, part, until} (the compiled g_immune, 32 entries)
local SHAPES = {}          -- this tick's boxes, immune ones and guarding boxes of enemies with an open box left out
local ALIVE = {}           -- enemy -> alive, read once per tick (load_shapes clears it)
local function enemy_alive(e)
  if e == nil then return false end
  local v = ALIVE[e]
  if v == nil then
    v = hod.get(e, "alive") == true
    ALIVE[e] = v
  end
  return v
end
local function query_boxes(x, y, half)   -- (G3: at most 64, nearest (x, y) first; dead enemies left out)
  half = min(half, 4096)
  return hod.enemy_boxes{x = x, y = y, hw = half, hh = half}
end
local function is_immune(b)
  for _, m in ipairs(IMMUNE) do
    if m.enemy == b.enemy and m.part == b.part and NOW < m["until"] then return true end
  end
  return false
end
local function load_shapes(x, y, half)   -- (familiars.h fresh_shapes)
  ALIVE = {}
  local raw, out, open = query_boxes(x, y, half), {}, {}
  for _, b in ipairs(raw) do
    if not is_immune(b) then
      if b.x == nil then b.x, b.y = (b.x0 + b.x1) * 0.5, (b.y0 + b.y1) * 0.5 end
      out[#out + 1] = b
      if not b.guard then open[b.enemy] = true end
    end
  end
  local n = 0
  for i = 1, #out do
    local b = out[i]
    if not (b.guard and open[b.enemy]) then n = n + 1; out[n] = b end
  end
  for i = #out, n + 1, -1 do out[i] = nil end
  SHAPES = out
end
local function mark_immune(b)
  local slot
  for _, m in ipairs(IMMUNE) do
    if m.enemy == b.enemy and m.part == b.part then slot = m break end
  end
  if not slot then
    if #IMMUNE < 32 then
      slot = {}
      IMMUNE[#IMMUNE + 1] = slot
    else
      slot = IMMUNE[1]
      for _, m in ipairs(IMMUNE) do if m["until"] < slot["until"] then slot = m end end
    end
  end
  slot.enemy, slot.part, slot["until"] = b.enemy, b.part, NOW + IMMUNE_TICKS
end
-- the motion segment clipped to the box grown by the attack's footprint: entry fraction 0..1, or INF
local function sweep_entry(sw, b)   -- (no closure: the Brothers wheel calls it thousands of times a tick)
  local enter, exit = 0, 1
  local start, m = sw.x0, sw.x1 - sw.x0
  local lo, hi = b.x0 - sw.hw, b.x1 + sw.hw
  if m == 0 then
    if start < lo or start > hi then return INF end
  else
    local a, c = (lo - start) / m, (hi - start) / m
    if a > c then a, c = c, a end
    if a > enter then enter = a end
    if c < exit then exit = c end
    if enter > exit then return INF end
  end
  start, m = sw.y0, sw.y1 - sw.y0
  lo, hi = b.y0 - sw.hh, b.y1 + sw.hh
  if m == 0 then
    if start < lo or start > hi then return INF end
  else
    local a, c = (lo - start) / m, (hi - start) / m
    if a > c then a, c = c, a end
    if a > enter then enter = a end
    if c < exit then exit = c end
    if enter > exit then return INF end
  end
  return enter
end
-- the nearest live enemy box (or, tracking `wanted`, its nearest box or the union of its boxes); familiars.h find_target
local function find_target(x, y, wanted, nearest_shape, contact, excluded, list)
  local horizontal, vertical = V.search_x, V.search_y
  local best, nearest = nil, INF
  for _, sb in ipairs(list or SHAPES) do
    local e = sb.enemy
    if (wanted and wanted ~= e) or (excluded and excluded[e]) or not enemy_alive(e) then goto continue end
    if wanted and not nearest_shape then
      if not best then
        best = {enemy = e, x0 = sb.x0, y0 = sb.y0, x1 = sb.x1, y1 = sb.y1}
      else
        best.x0, best.y0, best.x1, best.y1 = min(best.x0, sb.x0), min(best.y0, sb.y0), max(best.x1, sb.x1), max(best.y1, sb.y1)
      end
      goto continue
    end
    do
      local y0 = sb.y0
      if contact then
        y0 = max(y0, contact.min_y or -INF)
        if y0 > sb.y1 then goto continue end
      end
      local box = sb
      if y0 ~= sb.y0 then
        box = {enemy = e, x0 = sb.x0, y0 = y0, x1 = sb.x1, y1 = sb.y1, x = sb.x, y = sb.y, kind = sb.kind, guard = sb.guard,
               part = sb.part}
      end
      local dx, dy = max(box.x0 - x, 0, x - box.x1), max(box.y0 - y, 0, y - box.y1)
      if not wanted and not contact and (dx > horizontal or dy > vertical) then goto continue end
      local d = (contact and not wanted) and sweep_entry(contact, box) or dx * dx + dy * dy
      if not wanted and box.guard then d = d + 1e20 end
      if contact and wanted and not finite(sweep_entry(contact, box)) then goto continue end
      if d < nearest then nearest, best = d, box end
    end
    ::continue::
  end
  if best and wanted and not nearest_shape then
    best.x, best.y, best.kind = (best.x0 + best.x1) * 0.5, (best.y0 + best.y1) * 0.5, "rect"
    best.part, best.guard, best.union = nil, false, true
  end
  return best
end
local function aim_point(t, gx, gy)
  if t.kind ~= "rect" then return t.x, clamp(t.y, t.y0, t.y1) end
  local mx, my = min(8, (t.x1 - t.x0) * 0.5), min(8, (t.y1 - t.y0) * 0.5)
  return clamp(gx, t.x0 + mx, t.x1 - mx), clamp(gy, t.y0 + my, t.y1 - my)
end
local function outside(t, x, y)
  local dx, dy = max(t.x0 - x, 0, x - t.x1), max(t.y0 - y, 0, y - t.y1)
  return sqrt(dx * dx + dy * dy)
end
TEST.find_target, TEST.aim_point, TEST.outside, TEST.sweep_entry = find_target, aim_point, outside, sweep_entry
TEST.load_shapes = load_shapes

-- ---- power, cooldowns, copies
local function power_of(copies, lo, hi, int)   -- the plan's p = lo + (hi-lo)(n-1)/(max-1); p + (p/64 + .25) INT
  local top = max(2, V.max_copies)
  local p = lo + (hi - lo) * (min(copies, top) - 1) / (top - 1)
  local total = p + (p / 64 + 0.25) * int
  return finite(total) and max(1, floor(total)) or 1
end
local function power(p, copies, lo, hi)
  local int = p.int
  if not (int and finite(int)) then int = 0 end
  return power_of(copies, lo, hi, int)
end
local function cooldown(one, top, copies)
  local mx = max(2, V.max_copies)
  local n = clamp(copies, 1, mx)
  return V[one] + (V[top] - V[one]) * (n - 1) / (mx - 1)
end
TEST.power_of, TEST.cooldown = power_of, cooldown
local REMOTE_COPIES = {}   -- player -> copies a remote owner sent
local function copies_now(p, kind)   -- (G5: this machine's save; a remote owner sends its own, "copies")
  if not LOCAL then return REMOTE_COPIES[p] or 1 end
  return clamp(hod.owned(p, ITEM[kind]) or 1, 1, V.max_copies)
end

-- ---- strikes (owner machine only) and what they hit
local STRIKES = {}         -- strike -> {f, p, x, y, enemy, sword, tick}
-- one attack area; with `target` the engine re-aims it at that enemy's nearest box at prepare, the box's top clipped
-- at min_y, and waits up to its life for one (G11, the compiled contact hit)
-- A remote copy makes no strike but answers true, as familiars.h's hit() does on every machine: its looks (the Bat
-- banking away, the Sword's hit list and voice line) follow the owner's.
local function hit(f, p, x, y, damage, hw, hh, element, target, min_y, sword)
  if not (finite(x) and finite(y) and finite(damage)) then return false end
  if not LOCAL then return true end
  if STRIKE_FULL then return false end
  local t = {owner = p, x = x, y = y, hw = hw, hh = hh, power = clamp(damage, 1, 1e6), life = 0.12}
  if element and element ~= 0 then t.elements = element end
  if sword then
    t["repeat"] = 0        -- (no repeat window, no key: the queue's 2-tick spacing per enemy does the compiled
                           -- per-sword keys' job; G10 not needed, plan §2)
  else
    t["repeat"], t.key = 0.25, 0   -- (the compiled key 0xFB and its quarter second: one key for every familiar hit)
  end
  if target then
    t.target = target
    if min_y and finite(min_y) then t.min_y = min_y end
  end
  local s = hod.strike(t)
  if not s then
    if not target then STRIKE_FULL = true end   -- (the mod's 768 are live; with a target nil may be a gone enemy)
    return false
  end
  STRIKES[s] = {f = f, p = p, x = x, y = y, enemy = target, sword = sword, tick = NOW}
  return true
end
-- a familiar struck `box` (this machine's player only): two strikes in a row that took no HP mark the box immune
local function note_strike(f, box)
  if not box or box.union or not LOCAL then return end
  local pr = f.probe
  if pr.waiting and pr.enemy == box.enemy and pr.part == box.part then
    if pr.landed then
      pr.misses = 0
    else
      pr.misses = pr.misses + 1
      if pr.misses >= 2 then
        mark_immune(box)
        pr.misses = 0
        hod.log("info", string.format("familiars: a hurt box of enemy %s (part %s) takes no damage: skipped for a while",
                                      tostring(box.enemy), tostring(box.part)))
      end
    end
  else
    pr.enemy, pr.part, pr.misses = box.enemy, box.part, 0
  end
  pr.waiting, pr.landed = true, false
end
local function log_event(f, s)
  if f.events < 40 then
    f.events = f.events + 1
    hod.log("info", "familiars: " .. s)
  end
end

-- ---- per-Alucard state (familiars.h struct Familiar)
local F = {}
local function new_attack(facing_left)
  return {phase = "follow", target = nil, age = 0, cooldown = 0, spell = 0, missing_ticks = 0, struck = false,
          facing_left = facing_left or false, sword_move = "circle", sword_approach_angle = 0, sword_hits = {}}
end
local function new_anim() return {anim = -1, step = 0, ticks = 0} end
local function new_faerie()
  return {body = new_anim(), wings = new_anim(), mode = "follow", action = 0, wait = 0, wander = 0, angle = 0,
          flag = 0, cure_cooldown = 0, heal_cooldown = 0}
end
local function new_brothers()
  return {step = -1, t = 0, copies = 0, combo = 0, timer = 0, cx = 0, cy = 0, angle = 0, start = 0, radius = 0, held = 0,
          hit = {}, queue = {}, released = {}, issued = 0, landed = 0}
end
local function new_familiar(item, kind)
  return {item = item, kind = kind, attack = new_attack(), faerie = new_faerie(), brothers = new_brothers(),
          active = false, left = false, step = 0, angle = 0, bob = 0, counter = 0, anim = 0, cloud = -1, opacity = 128,
          fade = -1, x = 0, y = 0, vx = 0, vy = 0, ticks = 0, target = nil, copies = 1, events = 0, idle = 0,
          probe = {enemy = nil, part = nil, misses = 0, waiting = false, landed = false}, lost = 0, recheck = 0,
          recount = 0, steals = {}, ring = 0, ring_ticks = 30, logged = false, sent_copies = nil, sent_at = -INF}
end

-- ---- the Ghost (one tick of SotN's clock, Dana's tuning)
local function soul_steal(g, p)
  if not LOCAL then g.steals = {} return end
  local keep = {}
  for _, st in ipairs(g.steals) do
    st.ticks = st.ticks + 1
    if st.ticks == 1 then
      -- the game's orb from the enemy (still there) to Alucard, from where the strike was (G8); healed when it
      -- arrives (hod.exists turns false) or after 180 ticks; no orb: healed next tick (familiars.h soul_steal).
      -- (pcall: the hit's target is an enemy handle for every familiar strike, but soul_orb raises on another kind)
      if st.enemy and hod.exists(st.enemy) then
        local ok, orb = pcall(hod.soul_orb, st.enemy, p, st.x, st.y)
        st.orb = ok and orb or nil
      end
      if not st.orb then st.ticks = 180 end
    elseif st.ticks >= 180 or not hod.exists(st.orb) then
      hod.heal(p, st.amount)
      sound_id(p.x or 0, p.y or 0, CUE.heal)
      st.amount = 0
    end
    if st.amount > 0 then keep[#keep + 1] = st end
  end
  g.steals = keep
end
-- its speed towards a place: `share` of the way per tick, at most `most`, never slower than a quarter pixel on an axis it
-- moves along. -> the distance in whole pixels
local function ghost_course(g, to_x, to_y, share, most)
  local dx, dy = to_x - g.x, to_y - g.y
  local far = floor(sqrt(dx * dx + dy * dy))
  local pace = min(far * share, most)
  local function axis(v)
    if v == 0 then return v end
    return v > 0 and max(v, 0.25) or min(v, -0.25)
  end
  g.angle = step_angle(angle_of(dx, dy), g.angle, 512)
  g.vx, g.vy = axis(cos_a(g.angle) * pace), axis(-sin_a(g.angle) * pace)
  return far
end
local function tick_ghost(g, p, px, py, player_left)
  local tx, ty = px + (player_left and 18 or -18), py - 32 + sin_a(g.bob) * 4
  g.bob = (g.bob + 32) & 0xFFF
  g.anim = (g.anim + 1) % 16
  g.opacity = g.opacity + g.fade
  if g.opacity <= 64 or g.opacity >= 128 then g.fade = -g.fade end
  if g.cloud >= 0 then
    g.ring = (g.ring + 50) & 0xFFF
    g.cloud = g.cloud + 1
    if g.cloud > g.ring_ticks then g.cloud = -1 end
  end
  if #g.steals > 0 then soul_steal(g, p) end
  if g.step <= 1 then
    -- turns round once its place is behind it: at once while it looks Alucard's way, else from 32 px on
    local behind = (floor(g.x) - floor(tx)) * (g.left and 1 or -1)
    if behind >= (g.left == player_left and 0 or 32) then g.left = not g.left end
    local far = ghost_course(g, tx, ty, 1 / 64, INF)
    if far > 256 then g.vx, g.vy = (tx - g.x) / 4, (ty - g.y) / 4 end
    g.x, g.y = g.x + g.vx, g.y + g.vy
    g.target = find_target(px, py)
    if g.target then
      g.idle, g.step, g.counter = 0, 2, 0
      log_event(g, string.format("Ghost target %s at %.0f,%.0f", tostring(g.target.enemy), g.target.x, g.target.y))
    end
    return
  end
  local now = find_target(g.x, g.y, g.target.enemy)
  if not now then   -- (hurt boxes go away during some animations: held a while unless the enemy is gone)
    g.lost = g.lost + 1
    if not enemy_alive(g.target.enemy) or g.lost > V.ghost_lost_grace then
      g.step, g.target, g.cloud, g.lost = 1, nil, -1, 0
      return
    end
    now = g.target
  else
    g.lost = 0
  end
  g.target = now
  if outside(now, px, py) > leash() then
    g.step, g.target, g.cloud, g.lost, g.counter = 1, nil, -1, 0, 0
    return
  end
  g.recheck = g.recheck + 1
  if g.recheck >= 15 then   -- (a target with only guarding boxes: switch to any enemy that can be hurt)
    g.recheck = 0
    local box = find_target(g.x, g.y, g.target.enemy, true)
    if box and box.guard then
      local other = find_target(px, py)
      if other and other.enemy ~= g.target.enemy and not other.guard then
        g.target, g.step, g.counter, g.cloud, g.lost = other, 2, 0, -1, 0
        return
      end
    end
  end
  local ax, ay = aim_point(now, g.x, g.y)
  local dz = V.ghost_face_dead_zone
  if ax - g.x > dz then g.left = true elseif g.x - ax > dz then g.left = false end
  local di = min(g.copies, 9)
  local delay = max(V.ghost_min_delay, round(DELAY[di] * V.ghost_delay_scale))
  local lead = min(30, delay - 1)
  local out = outside(now, g.x, g.y)
  if g.step == 3 then   -- (clinging: glide onto the aim point; count within hold, let go past release)
    local dx, dy = ax - g.x, ay - g.y
    local distance = sqrt(dx * dx + dy * dy)
    local step = min(distance * V.ghost_cling_share, V.ghost_cling_catch_up)
    g.vx = distance > 0 and dx / distance * step or 0
    g.vy = distance > 0 and dy / distance * step or 0
    if out > V.ghost_cling_release then
      g.step, g.counter, g.cloud = 2, 0, -1
    elseif out > V.ghost_cling_hold then
      -- (out of reach: the count waits)
    else
      g.counter = g.counter + 1
      if g.counter == delay - lead then
        g.cloud, g.ring_ticks, g.ring = 0, lead, 0
        sound_id(g.x, g.y, CUE.glass_shards)
      elseif g.counter > delay then
        local shape = find_target(g.x, g.y, g.target.enemy, true)
        if not shape then
          g.counter = delay - 6
        else
          g.counter = 0
          local hx, hy = aim_point(shape, g.x, g.y)
          local dmg = power(p, g.copies, V.ghost_power_l1, V.ghost_power_max)
          hit(g, p, hx, hy, dmg, GHOST_REACH, GHOST_REACH, 0, shape.enemy)
          note_strike(g, shape)
          log_event(g, string.format("Ghost attack %s: %.0f power", tostring(shape.enemy), dmg))
        end
      end
    end
  else
    local distance = ghost_course(g, ax, ay, 1 / V.ghost_approach_divisor, V.ghost_approach_max)
    if distance < 12 or out < 4 then g.counter, g.step = 0, 3 end
  end
  g.x, g.y = g.x + g.vx, g.y + g.vy
end

-- ---- Bat, Demon, Sword
local STYLE = {   -- name, power keys, cooldown key, windup, strike_ticks, hover, approach, speeds, reach
  bat = {name = "Bat", lo = "bat_power_l1", hi = "bat_power_max", cooldown = "bat_cooldown", windup = 3,
         strike_ticks = 24, hover_x = 22, hover_y = 34, approach_x = 24, approach_y = 34, approach_speed = 4.2,
         strike_speed = 5.0, reach_x = 18, reach_y = 16},
  demon = {name = "Demon", lo = "demon_power_l1", hi = "demon_power_max", cooldown = "demon_cooldown", windup = 12,
           strike_ticks = 12, hover_x = 32, hover_y = 26, approach_x = 29, approach_y = 2, approach_speed = 3.5,
           strike_speed = 0, reach_x = 26, reach_y = 22},
  sword = {name = "Sword", lo = "sword_power_l1", hi = "sword_power_max", cooldown = "sword_cooldown", windup = 30,
           strike_ticks = 0, hover_x = 28, hover_y = 28, approach_x = 8, approach_y = 0, approach_speed = 6.0,
           strike_speed = 0, reach_x = 15, reach_y = 13},
}
local function sword_windup(m) return m == "circle" and 30 or 60 end
local function sword_active(m) return m == "circle" and 64 or 45 end
local function sword_recovery(m) return m == "circle" and 30 or 15 end
-- the blade at `age`: centre, angle (degrees), hilt, tip, pivot
local function sword_slash(f, age)
  local a = f.attack
  local move = a.sword_move
  local strike_age, dir = age - sword_windup(move), a.facing_left and -1 or 1
  local angle, advance, drop = 0, 0, 0
  if move == "circle" then
    local turns = clamp(strike_age, 0, sword_active(move))
    local settle = ease(strike_age - sword_active(move), sword_recovery(move))
    angle = dir * turns * (360 / 32) + lerp(a.sword_approach_angle, 0, settle)
  else
    angle = lerp(a.sword_approach_angle, dir * 72, ease(age, 20))
    if strike_age > 0 then
      local drive, ex = clamp(strike_age / 28, 0, 1), ease(strike_age - 28, 17)
      advance, drop, angle = 102 * drive + 20 * ex, 30 * drive - 44 * ex, dir * (72 + 60 * ex)
    end
    if strike_age > sword_active(move) then
      angle = lerp(angle, 0, ease(strike_age - sword_active(move), sword_recovery(move)))
    end
  end
  local dx, dy = sin(angle * RAD), cos(angle * RAD)
  local x, y = f.x + dir * advance, f.y + drop
  return {x = x, y = y, angle = angle, hilt_x = x - dx * 15, hilt_y = y - dy * 15, tip_x = x + dx * 26,
          tip_y = y + dy * 26, pivot_x = x, pivot_y = y}
end
TEST.sword_slash = sword_slash
local function move_toward(f, x, y, speed)
  local dx, dy = x - f.x, y - f.y
  local d = hypot(dx, dy)
  if d <= speed then
    f.x, f.y = x, y
    return true
  end
  f.x, f.y = f.x + dx * (speed / d), f.y + dy * (speed / d)
  return false
end
local function first_in_approach(x, y, t, half_height)
  if not t then return t end
  local ax, ay = aim_point(t, x, y)
  local lane = {x0 = x, y0 = y, x1 = ax, y1 = ay, hw = 0, hh = half_height}
  local first = find_target(x, y, nil, false, lane)
  if first and first.guard and not t.guard then return t end
  return first or t
end
local function sword_hits(f, p, st)
  local a = f.attack
  local blade, prior = sword_slash(f, a.age), sword_slash(f, a.age - 1)
  local paths = {{x0 = blade.hilt_x, y0 = blade.hilt_y, x1 = blade.tip_x, y1 = blade.tip_y, hw = 16, hh = 14},
                 {x0 = prior.tip_x, y0 = prior.tip_y, x1 = blade.tip_x, y1 = blade.tip_y, hw = 16, hh = 14}}
  local pw
  for _, path in ipairs(paths) do
    for _ = 1, 32 do
      local c = find_target(blade.tip_x, blade.tip_y, nil, false, path, a.sword_hits)
      if not c then break end
      local x, y = aim_point(c, blade.tip_x, blade.tip_y)
      pw = pw or power(p, f.copies, V[st.lo], V[st.hi])
      if not hit(f, p, x, y, pw, st.reach_x, st.reach_y, 0, c.enemy) then return end
      a.sword_hits[c.enemy] = true
      a.sword_hit_count = (a.sword_hit_count or 0) + 1
      if a.sword_hit_count == 1 then
        note_strike(f, c)
        local rl = roll(16)
        if rl < 2 then sound_id(f.x, f.y, rl == 1 and CUE.slash or CUE.slice) end
      end
    end
  end
end
local function finish_attack(a, st)
  a.phase, a.target, a.age, a.cooldown, a.struck, a.missing_ticks = "follow", nil, 0, V[st.cooldown], false, 0
  a.sword_hits, a.sword_hit_count, a.sword_approach_angle = {}, 0, 0
end

-- ---- Sword Brothers (SotN's spell 7 as a Sword Card command; Dana's)
local function start_brothers(f)
  local bb = f.brothers
  bb.step, bb.t, bb.copies, bb.radius, bb.hit, bb.queue, bb.released, bb.issued, bb.landed = 0, 0, 0, 0, {}, {}, {}, 0, 0
  bb.angle, bb.debug_said = 180, nil
  local a = f.attack
  a.phase, a.age, a.struck, a.sword_hits, a.sword_hit_count = "follow", 0, false, {}, 0
end
local function cast_brothers(f, p)
  local mp, cost = p.mp, V.brothers_mp
  if not (mp and finite(mp)) or mp < cost or (cost > 0 and not hod.spend_mp(p, cost)) then
    hod.log("info", string.format("familiars: Sword Brothers: %.0f MP needed, %.0f left", cost, mp or 0))
    return
  end
  start_brothers(f)
  hod.net.send(p, "brothers", clamp(f.copies, 1, 99))   -- (announced: the other machines replay it)
  hod.log("info", string.format("familiars: Sword Brothers cast for %.0f MP (%.0f left)", cost, mp - cost))
end
-- the combo from p.held (this machine's player): down, down-forward, forward, up-forward, up, down, then X or Y
local function brothers_input(f, p, player_left)
  local bb = f.brothers
  local held = p.held or 0
  local pressed = held & ~bb.held
  bb.held = held
  if bb.step >= 0 then bb.combo = 0 return end
  local dirs, fwd = held & 0xF, player_left and PAD_LEFT or PAD_RIGHT
  local function nxt() bb.timer, bb.combo = 30, bb.combo + 1 end
  local function expire()
    bb.timer = bb.timer - 1
    if bb.timer <= 0 then bb.combo = 0 end
  end
  local c = bb.combo
  if c == 0 then
    if dirs == PAD_DOWN then nxt() end
  elseif c == 1 then
    if dirs == PAD_DOWN | fwd then nxt() else expire() end
  elseif c == 2 then
    if dirs == fwd then nxt() else expire() end
  elseif c == 3 then
    if dirs == PAD_UP | fwd then nxt() else expire() end
  elseif c == 4 then
    if dirs == PAD_UP then nxt() else expire() end
  elseif c == 5 then
    if dirs == PAD_DOWN then nxt() else expire() end
  elseif c == 6 then
    if pressed & PAD_ATTACK ~= 0 then
      bb.combo = 0
      cast_brothers(f, p)
    else
      expire()
    end
  else
    bb.combo = 0
  end
end
local function wheel_blade(cx, cy, radius, angle)
  local rr = angle * RAD
  local dx, dy = sin(rr), cos(rr)
  return cx + dx * (15 + radius), cy + dy * (15 + radius), angle
end
local function release_strikes(f, p)
  local bb = f.brothers
  if V.debug_no_wheel_strikes == 1 and #bb.queue > 0 then   -- (the test switch: the queue is dropped, nothing struck)
    if not bb.debug_said then
      bb.debug_said = true
      hod.log("info", "familiars: debug_no_wheel_strikes: this Sword Brothers wheel makes no strikes")
    end
    bb.queue = {}
    return
  end
  local now = bb.t + (bb.step == 7 and 100000 or 0)
  local pw
  local done, keep = {}, {}
  for _, s in ipairs(bb.queue) do
    local last = bb.released[s.enemy]
    if not enemy_alive(s.enemy) then
      -- (dropped)
    elseif done[s.enemy] or (last and now - last < BROTHERS_SPACING) then
      keep[#keep + 1] = s
    else
      done[s.enemy], bb.released[s.enemy] = true, now
      local x, y = s.x, s.y
      local box = find_target(x, y, s.enemy, true)
      if box then x, y = aim_point(box, s.x, s.y) end
      pw = pw or power(p, f.copies, V.brothers_power_l1, V.brothers_power_max)
      -- (aimed at a box found now: submitted now, in this update, as familiars.h's hit() submits at once; a strike with
      --  a target waits for its prepare in the next update and re-checks the box then, the likely cause of the Lua run's one hit
      --  short per enemy against the compiled one (runner 9, 2026-12-01). Only without a box now does it wait for the target's.)
      if hit(f, p, x, y, pw, 8, 8, 0, not box and s.enemy or nil, nil, s.sword) then bb.issued = bb.issued + 1 end
    end
  end
  bb.queue = keep
end
-- only the boxes the wheel's blades can reach between the last radius and the new one (plan §3.3)
local function ring_boxes(bb, before, after)
  local lo, hi, out = 15 + before - 25, 15 + after + 25, {}
  for _, b in ipairs(SHAPES) do
    local nx, ny = clamp(bb.cx, b.x0, b.x1), clamp(bb.cy, b.y0, b.y1)
    local fx, fy = max(abs(b.x0 - bb.cx), abs(b.x1 - bb.cx)), max(abs(b.y0 - bb.cy), abs(b.y1 - bb.cy))
    if hypot(fx, fy) >= lo and hypot(nx - bb.cx, ny - bb.cy) <= hi then out[#out + 1] = b end
  end
  return out
end
-- each sword's candidate boxes: a sword flies out along its own ray from the wheel's centre (angle A: direction
-- sin A, cos A), so it can only meet a box (grown by its path's 10 px, + 1) whose angular span from the centre holds A.
-- Every box goes to the swords in its span (all of them when the centre is inside it); find_target still decides.
local function sword_candidates(bb, near)
  local cand = {}
  local function add(k, b)
    local l = cand[k]
    if not l then l = {}; cand[k] = l end
    l[#l + 1] = b
  end
  for _, b in ipairs(near) do
    local x0, y0, x1, y1 = b.x0 - 11 - bb.cx, b.y0 - 11 - bb.cy, b.x1 + 11 - bb.cx, b.y1 + 11 - bb.cy
    if TEST.no_prefilter or (x0 <= 0 and x1 >= 0 and y0 <= 0 and y1 >= 0) then
      for k = 0, BROTHERS_COPIES - 1 do add(k, b) end
    else
      local ref = math.atan((x0 + x1) * 0.5, (y0 + y1) * 0.5) / RAD
      local lo, hi = 0, 0
      for _, c in ipairs({{x0, y0}, {x1, y0}, {x0, y1}, {x1, y1}}) do
        local d = remainder(math.atan(c[1], c[2]) / RAD - ref, 360)
        if d < lo then lo = d end
        if d > hi then hi = d end
      end
      local first = math.ceil((ref + lo - bb.start) / BROTHERS_SPIN)
      local last = floor((ref + hi - bb.start) / BROTHERS_SPIN)
      for j = first, min(last, first + BROTHERS_COPIES - 1) do add(j % BROTHERS_COPIES, b) end
    end
  end
  return cand
end
local function tick_brothers(f, p, px, py, st)
  local bb = f.brothers
  bb.t = bb.t + 1
  local radius = V.brothers_radius
  local step = bb.step
  if step == 0 then   -- (a swoosh, a swooping flight to the top of the screen, tip leading)
    if bb.t == 1 then sound_id(f.x, f.y, CUE.swoosh) end
    local tx, ty = px, py - BROTHERS_TOP
    local heading = math.atan(tx - f.x, ty - f.y) / RAD
    bb.angle = bb.angle + clamp(remainder(heading - bb.angle, 360), -8, 8)
    f.x, f.y = f.x + sin(bb.angle * RAD) * 6, f.y + cos(bb.angle * RAD) * 6
    if hypot(tx - f.x, ty - f.y) < 8 or bb.t > 120 then
      f.x, f.y, bb.cx, bb.cy, bb.step, bb.t, bb.angle = tx, ty, px, py - BROTHERS_CENTRE, 1, 0, 0
      sound_id(f.x, f.y, CUE.swoosh)
    end
  elseif step == 1 then
    f.y, f.x = lerp(bb.cy - (BROTHERS_TOP - BROTHERS_CENTRE), bb.cy, min(1, bb.t / 16)), bb.cx
    if bb.t >= 16 then
      bb.step, bb.t = 2, 0
      sound_id(f.x, f.y, CUE.brothers)
    end
  elseif step == 2 then
    if bb.t > 70 then bb.step, bb.t = 3, 0 end
  elseif step == 3 then
    bb.angle = bb.angle + BROTHERS_SPIN
    if bb.t >= 32 then bb.step, bb.t, bb.start, bb.copies = 4, 0, bb.angle, 1 end
  elseif step == 4 then
    bb.angle = bb.angle + BROTHERS_SPIN
    bb.copies = bb.copies + 1
    if bb.copies >= BROTHERS_COPIES then bb.step, bb.t = 5, 0 end
  elseif step == 5 then
    if bb.t > 15 then
      bb.step, bb.t, bb.hit = 6, 0, {}
      sound_id(bb.cx, bb.cy, CUE.magic_switch)
    end
  elseif step == 6 then   -- (each sword strikes what it flies through, once per enemy)
    local before = bb.radius
    bb.radius = min(radius, bb.t * BROTHERS_SPEED)
    local cand = sword_candidates(bb, ring_boxes(bb, before, bb.radius))
    for k = 0, BROTHERS_COPIES - 1 do
      local list = cand[k]
      if list then
        local angle = bb.start + k * BROTHERS_SPIN
        local fx, fy = wheel_blade(bb.cx, bb.cy, before, angle)
        local tx, ty = wheel_blade(bb.cx, bb.cy, bb.radius, angle)
        local path = {x0 = fx, y0 = fy, x1 = tx, y1 = ty, hw = 10, hh = 10}
        local struck = bb.hit[k]
        if not struck then struck = {}; bb.hit[k] = struck end
        for _ = 1, 4 do
          local e = find_target(tx, ty, nil, false, path, struck, list)
          if not e then break end
          struck[e.enemy] = true
          local x, y = aim_point(e, tx, ty)
          bb.queue[#bb.queue + 1] = {sword = k, enemy = e.enemy, x = x, y = y}
        end
      end
    end
    release_strikes(f, p)
    if bb.radius >= radius then bb.step, bb.t = 7, 0 end
  elseif step == 7 then
    release_strikes(f, p)
    if bb.t > 30 and (#bb.queue == 0 or bb.t > 240) then
      hod.log("info", string.format("familiars: Sword Brothers: %d sword hits sent, %d took HP, %d dropped", bb.issued,
                                    bb.landed, #bb.queue))
      bb.step, bb.queue = -1, {}
      finish_attack(f.attack, st)
      f.x, f.y = bb.cx, bb.cy
    end
  end
end

local function tick_attack(f, p, px, py, player_left, st)
  local a = f.attack
  local bat, sword, demon = st == STYLE.bat, st == STYLE.sword, st == STYLE.demon
  if sword and f.brothers.step >= 0 then return tick_brothers(f, p, px, py, st) end
  local forward = player_left and -1 or 1
  local follow_x, follow_y = px - forward * st.hover_x, py - st.hover_y + 4 * sin_a(f.bob)
  f.bob = (f.bob + 64) & 0xFFF
  f.anim = (f.anim + 1) % 120
  if hypot(f.x - px, f.y - py) > leash() then
    f.x, f.y = follow_x, follow_y
    finish_attack(a, st)
  end
  if a.phase == "follow" then
    local gap = hypot(follow_x - f.x, follow_y - f.y)
    move_toward(f, follow_x, follow_y, clamp(gap * 0.12, 0.3, 5.5))
    a.facing_left = player_left
    if a.cooldown > 0 then a.cooldown = a.cooldown - 1 return end
    local t = find_target(px, py)
    if bat or sword then t = first_in_approach(px, py, t, sword and SWORD_LANE_HEIGHT or 14) end
    if t then
      a.target, a.phase, a.age, a.facing_left = t.enemy, "approach", 0, t.x < px
      if sword then
        f.idle = 0
        a.sword_move = f.copies >= SWORD_RUSH_COPIES and "rush" or "circle"
      end
    end
    return
  end
  local windup = sword and sword_windup(a.sword_move) or st.windup
  if sword and a.phase == "strike" and a.age >= windup then   -- (once it swings it finishes; every enemy crossed counts)
    local active = sword_active(a.sword_move)
    a.age = a.age + 1
    local strike_age = a.age - windup
    if strike_age == 1 then sound_id(f.x, f.y, a.sword_move == "rush" and CUE.wing_flap or CUE.sweep) end
    if strike_age <= active then sword_hits(f, p, st) end
    if strike_age >= active + sword_recovery(a.sword_move) then
      local e = sword_slash(f, a.age)
      f.x, f.y = e.x, e.y
      finish_attack(a, st)
    end
    return
  end
  if sword and a.phase == "approach" and a.age % 8 == 0 then   -- (an enemy that stepped into the lane)
    local locked = find_target(px, py, a.target, true)
    local first = first_in_approach(px, py, locked, SWORD_LANE_HEIGHT)
    if first and first.enemy ~= a.target then a.target, a.facing_left = first.enemy, first.x < px end
  end
  local dir = a.facing_left and -1 or 1
  local aim_y_hint, bat_torso_top = sword and py or f.y, -INF
  if bat then
    local bounds = find_target(f.x, f.y, a.target)
    if bounds and bounds.y1 - bounds.y0 >= 72 then
      bat_torso_top, aim_y_hint = lerp(bounds.y0, bounds.y1, 0.55), lerp(bounds.y0, bounds.y1, 0.72)
    end
  end
  local t = find_target(f.x, aim_y_hint, a.target, true)
  if not t and not a.struck then
    a.missing_ticks = a.missing_ticks + 1
    if not enemy_alive(a.target) or a.missing_ticks > (sword and 24 or 10) then finish_attack(a, st) end
    return
  end
  a.missing_ticks = 0
  if t and outside(t, px, py) > leash() then return finish_attack(a, st) end
  local aim_x, aim_y = f.x, f.y
  if t then aim_x, aim_y = aim_point(t, f.x, aim_y_hint) end
  local rush = sword and a.sword_move == "rush"
  local approach_x = rush and 52 or st.approach_x
  local start_x, start_y = f.x, f.y
  if t then start_x, start_y = (dir > 0 and t.x0 or t.x1) - dir * approach_x, aim_y - (rush and 22 or st.approach_y) end
  if a.phase == "approach" then
    local speed = st.approach_speed
    if sword then
      local dx, dy = start_x - f.x, start_y - f.y
      local gap = hypot(dx, dy)
      speed = clamp(gap / 16, 1.5, speed)
      if gap > 2 then
        local heading = math.atan(dx, dy) / RAD
        local delta = remainder(heading - a.sword_approach_angle, 360)
        a.sword_approach_angle = a.sword_approach_angle + clamp(delta, -360 / 128, 360 / 128)
      end
    end
    if move_toward(f, start_x, start_y, speed) then
      a.phase = "strike"
      if demon and roll(16) < 1 then
        local spears = {[0] = CUE.fire_spear, [1] = CUE.ice_spear, [2] = CUE.thunder_spear}
        sound_id(f.x, f.y, spears[a.spell % 3])
      elseif bat and roll(3) == 0 then
        sound_id(f.x, f.y, CUE.screech)
      end
      a.age, f.vx, f.vy = 0, 0, 0
    else
      a.age = a.age + 1
      if a.age >= 135 then finish_attack(a, st) end
    end
    return
  end
  a.age = a.age + 1
  local strike_age = a.age - windup
  if strike_age <= 0 then
    if rush then move_toward(f, start_x, start_y, 1.5) end
    return
  end
  local hit_x, hit_y = f.x, f.y
  local can_hit, bat_contact = false, nil
  if bat then
    if a.struck then   -- (keep the impact speed and bank upwards through the rest of the pass)
      f.vx, f.vy = lerp(f.vx, dir * 2.8, 0.16), lerp(f.vy, -2.4, 0.20)
      f.x, f.y = f.x + f.vx, f.y + f.vy
    else
      local speed = st.strike_speed * min(1, 0.35 + 0.13 * strike_age)
      move_toward(f, aim_x, aim_y, speed)
      f.vx, f.vy = f.x - hit_x, f.y - hit_y
      local dive = {x0 = hit_x, y0 = hit_y, x1 = f.x, y1 = f.y, hw = st.reach_x, hh = st.reach_y, min_y = bat_torso_top}
      bat_contact = find_target(f.x, f.y, a.target, true, dive)
      can_hit = bat_contact ~= nil
      if can_hit then hit_x, hit_y = aim_point(bat_contact, f.x, f.y) end
    end
  else
    hit_x = hit_x + dir * 29
    can_hit = t ~= nil and strike_age >= 3 and abs(aim_x - hit_x) <= st.reach_x and abs(aim_y - hit_y) <= st.reach_y
  end
  if not a.struck and can_hit then
    local element = demon and DEMON_ELEMENTS[a.spell % 3] or 0
    local dmg = power(p, f.copies, V[st.lo], V[st.hi])
    note_strike(f, bat and bat_contact or t)
    -- (only the Bat's hit is a contact hit, with its torso floor; the Demon's lands where it is, as familiars.h)
    a.struck = hit(f, p, hit_x, hit_y, dmg, st.reach_x, st.reach_y, element, bat_contact and bat_contact.enemy,
                   bat_torso_top)
    if a.struck then
      log_event(f, string.format("%s attack %s: %.0f power, element %X", st.name, tostring(a.target), dmg, element))
    end
  end
  if strike_age >= st.strike_ticks then
    if demon then a.spell = (a.spell + 1) % 3 end
    finish_attack(a, st)
  end
end

-- ---- the Faerie (SotN's servant tt_002, Dana's design: cures and heals, never attacks)
local function set_anim(a, anim)
  if a.anim == anim or anim < 0 or anim >= 46 or ANIM_START[anim] == NO_ANIM then return end
  a.anim, a.step = anim, ANIM_START[anim]
  a.ticks = STEP_T[a.step]
end
local function step_anim(a)   -- (ServantUpdateAnim: ticks 0 loops, -1 holds, -2 goes to animation `part`)
  if a.anim < 0 then return end
  a.ticks = a.ticks - 1
  if a.ticks > 0 then return end
  if a.step + 1 >= NSTEPS then a.ticks = 1 << 30 return end   -- (a table that ends: hold)
  local nt, np = STEP_T[a.step + 1], STEP_P[a.step + 1]
  if nt > 0 then
    a.step, a.ticks = a.step + 1, nt
  elseif nt == 0 then
    a.step = ANIM_START[a.anim]
    a.ticks = STEP_T[a.step]
  elseif nt == -1 then
    a.ticks = 1 << 30
  else
    a.anim = -1
    set_anim(a, np)
  end
end
local function pose_of(a) return a.anim < 0 and -1 or a.step - ANIM_START[a.anim] end
local function part_frame(a)
  local part = a.anim < 0 and 0 or STEP_P[a.step]
  return (part > 1 and part < 126) and PART_FRAME[part] or 0
end
TEST.set_anim, TEST.step_anim, TEST.pose_of, TEST.part_frame, TEST.new_anim = set_anim, step_anim, pose_of, part_frame,
  new_anim
local function wings_of(body)
  if body == 11 or body == 12 or body == 14 or body == 15 or body == 41 or body == 44 then return 4, true end
  if body == 16 then return 3, false end
  return -1, false
end
-- The Faerie's pose follows how she moves. f.flag is what she is doing (0 hovers, 1 flies ahead, 2 rises or sinks); what her
-- speed asks for picks the next pose from this table. A speed between two bounds asks for nothing: she keeps her pose.
local HOVER, AHEAD, UPDOWN = 0, 1, 2
local FAERIE_POSES = {   -- [asked for][what she does now] = {what she does next, the animation}
  hover = {[AHEAD] = {HOVER, 41}, [UPDOWN] = {HOVER, 14}},
  ahead = {[HOVER] = {AHEAD, 15}, [UPDOWN] = {HOVER, 14}},   -- (from a rise she hovers first)
  up = {}, down = {},
}
for now = HOVER, UPDOWN do FAERIE_POSES.up[now], FAERIE_POSES.down[now] = {UPDOWN, 12}, {UPDOWN, 11} end
local function faerie_asks(vx, vy)
  local side, rise = abs(vx), abs(vy)
  if rise > side then return rise < 0.5 and "hover" or rise > 1 and (vy < 0 and "up" or "down") or nil end
  return side > 0.5625 and "ahead" or side < 0.375 and "hover" or nil
end
local function pose_faerie(g)
  local f, asks = g.faerie, faerie_asks(g.vx, g.vy)
  local pose = asks and FAERIE_POSES[asks][f.flag]
  if pose then
    f.flag = pose[1]
    set_anim(f.body, pose[2])
  end
  if abs(g.vx) > 0.5 and abs(g.vx) >= abs(g.vy) then g.left = g.vx >= 0 end
end
local STATUS = {[0] = "poison", [1] = "curse", [2] = "stone"}
local function status_active(p, i)   -- (the player component's own query, any player; nil (no game call now): none)
  return hod.has_status(p, STATUS[i]) == true
end
local function any_status(p)
  for i = 0, STATUS_COUNT - 1 do if status_active(p, i) then return true end end
  return false
end
local function low_hp(p)
  local hp, mx = p.hp, p.hp_max
  return hp ~= nil and mx ~= nil and finite(hp) and finite(mx) and mx > 0 and hp > 0 and hp < mx * V.faerie_heal_below
end
-- Charlotte's Heal from the skill factory at level = cards - 1, at Alucard (G7); when the factory makes nothing (the
-- skill's resources not loaded on this stage) the skill's power through the game's recovery instead (G7b), up to max
-- HP (familiars.h faerie_heal)
local function faerie_heal(g, p)
  local level = min(clamp(g.copies, 1, V.max_copies) - 1, 8)   -- (level = cards - 1: the skill's levels 1-9)
  local spell = hod.cast_skill{player = p, item = HEAL, level = level}
  if spell then
    hod.log("info", string.format("familiars: Faerie cast Heal (level %d)", level + 1))
    return
  end
  local pw = hod.skill_power(p, HEAL, level)
  local amount = pw and -pw
  local hp, mx = p.hp, p.hp_max
  if not (amount and amount > 0 and finite(amount) and hp and mx and finite(hp) and finite(mx)) then return end
  local gained = min(mx, hp + amount) - hp
  if not (gained > 0) then return end
  hod.heal(p, ceil(gained))   -- (the game's recovery, not a direct write: green number, sync)
  hod.log("info", string.format("familiars: Faerie: no Heal object (level %d); %.0f HP through the game's recovery",
                                level + 1, ceil(gained)))
end
local function faerie_act(g, p)
  local f = g.faerie
  if f.action == 1 then
    sound_id(g.x, g.y, V.faerie_cure_sound)
    f.cure_cooldown = cooldown("faerie_cure_cooldown_1", "faerie_cure_cooldown_max", g.copies)
    if not LOCAL then return end
    for i = 0, STATUS_COUNT - 1 do
      if status_active(p, i) then
        hod.cure_status(p, STATUS[i])   -- (the Remedy item's call at p's drain, as hod.heal; owner only: LOCAL)
        log_event(g, "Faerie cured status " .. i)
      end
    end
  else
    sound_id(g.x, g.y, V.faerie_heal_sound)
    f.heal_cooldown = cooldown("faerie_heal_cooldown_1", "faerie_heal_cooldown_max", g.copies)
    if LOCAL then faerie_heal(g, p) end
  end
end
-- one tick of flight towards a place, turning by at most `turn`. -> the distance before it
local function faerie_flies(g, tx, ty, speed, turn, jump)
  local f, dx, dy = g.faerie, tx - g.x, ty - g.y
  f.angle = step_angle(angle_of(dx, dy), f.angle, turn)
  g.vx, g.vy = cos_a(f.angle) * speed, -sin_a(f.angle) * speed
  if jump then g.vx, g.vy = dx / 4, dy / 4 end
  pose_faerie(g)
  g.x, g.y = g.x + g.vx, g.y + g.vy
  return sqrt(dx * dx + dy * dy)
end
local FAERIE_PACE = {{40, 0.5, 0x20}, {60, 1, 0x40}, {100, 2, 0x60}, {INF, 4, 0x80}}   -- (nearer than, speed, turn)
local function faerie_follows(g, tx, ty)
  local far = sqrt((tx - g.x) ^ 2 + (ty - g.y) ^ 2)
  local k = 1
  while k < #FAERIE_PACE and far >= FAERIE_PACE[k][1] do k = k + 1 end
  faerie_flies(g, tx, ty, FAERIE_PACE[k][2], FAERIE_PACE[k][3], far >= 256)
end
local function tick_faerie(g, p, px, py, player_left)
  local f = g.faerie
  if f.cure_cooldown > 0 then f.cure_cooldown = f.cure_cooldown - TICK end
  if f.heal_cooldown > 0 then f.heal_cooldown = f.heal_cooldown - TICK end
  local mode = f.mode
  if mode == "follow" then
    f.wander = (f.wander + 0x10) & 0xFFF
    faerie_follows(g, px + (player_left and 24 or -24) + cos_a(f.wander // 2) * 8, py - 32 - sin_a(f.wander) * 4)
    local action = 0
    if f.cure_cooldown <= 0 and any_status(p) then action = 1
    elseif f.heal_cooldown <= 0 and low_hp(p) then action = 2 end
    if action ~= 0 then
      f.action, f.mode, f.wait, f.flag = action, "fly", 0, 0
      set_anim(f.body, 14)
    end
  elseif mode == "fly" then
    local d = faerie_flies(g, px + (player_left and -24 or 24), py - 24, 2, 0x180)
    f.wait = f.wait + 1
    if d < 2 or f.wait > FAERIE_REACH_TICKS then
      f.mode, f.wait = "use", 0
      set_anim(f.body, 18)
    end
  elseif mode == "use" then   -- (acts on the use pose; a pose that never comes acts after FAERIE_USE_TICKS)
    g.left = not player_left
    local acts = pose_of(f.body) == FAERIE_USE_POSE
    if not acts then f.wait = f.wait + 1; acts = f.wait > FAERIE_USE_TICKS end
    if acts then
      faerie_act(g, p)
      f.mode, f.wait = "rest", 0
    end
  elseif mode == "rest" then
    f.wait = f.wait + 1
    if f.wait > FAERIE_REST_TICKS then
      f.mode, f.flag = "follow", 0
      set_anim(f.body, 14)
    end
  end
  step_anim(f.body)
  local w = wings_of(f.body.anim)
  if w >= 0 then
    set_anim(f.wings, w)
    step_anim(f.wings)
  end
end

-- ---- online: copies for remote looks, a remote Sword Brothers
local function send_copies(f, p)
  if f.sent_copies == f.copies or NOW - f.sent_at < 60 then return end
  if hod.net.send(p, "copies", clamp(f.copies, 1, 99)) then f.sent_copies, f.sent_at = f.copies, NOW end
end
hod.net.on("copies", function(sender, value)
  if not sender or sender.is_local or math.type(value) ~= "integer" or value < 1 or value > 99 then return end
  REMOTE_COPIES[sender] = min(value, V.max_copies)
  local f = F[sender]
  if f and f.active then f.copies = REMOTE_COPIES[sender] end
end)
hod.net.on("brothers", function(sender, value)
  if not sender or sender.is_local or math.type(value) ~= "integer" or value < 1 or value > 99 then return end
  local f = F[sender]
  if f and f.active and f.kind == "sword" then
    f.copies = min(value, V.max_copies)
    start_brothers(f)
    hod.log("info", string.format("familiars: online player %d cast Sword Brothers", sender.index or -1))
  end
end)

-- the Ghost's heal a hit at most: ghost_steal_l1 at one card to ghost_steal_max at max_copies (drop-in v9)
local function ghost_steal_cap(copies)
  local span = V.max_copies - 1
  local k = span > 0 and (clamp(copies, 1, V.max_copies) - 1) / span or 1
  return V.ghost_steal_l1 + (V.ghost_steal_max - V.ghost_steal_l1) * k
end
-- ---- what a strike hit (the owner's machine: the hit event, queued): soul steal, immune probe, Brothers count
hod.on("hit", function(attacker, target, hp_lost, elements, s)
  local e = s and STRIKES[s]
  if not e or not (hp_lost and hp_lost > 0) then return end
  local f = e.f
  if F[e.p] ~= f or not f.active then return end
  f.probe.landed = true
  if e.sword then f.brothers.landed = f.brothers.landed + 1 end
  if f.kind == "ghost" and f.copies - 1 >= V.ghost_steal_from and #f.steals < 8 then
    f.steals[#f.steals + 1] = {enemy = e.enemy or target, x = e.x, y = e.y, ticks = 0,
                               amount = max(1, floor(min(hp_lost, ghost_steal_cap(f.copies))))}
  end
end)

-- ---- the tick: every Alucard's familiar, on every machine (after the game's player update)
local function start_familiar(f, p, kind)
  local st = STYLE[kind]
  local player_left = p.facing == -1
  f.active, f.step, f.counter, f.cloud, f.target, f.lost = true, 1, 0, -1, nil, 0
  local x = st and st.hover_x or (kind == "faerie" and 24 or 18)
  local y = st and st.hover_y or 32
  f.x, f.y = (p.x or 0) + (player_left and x or -x), (p.y or 0) - y
  f.vx, f.vy, f.left, f.ticks = 0, 0, not player_left, 0
  f.attack = new_attack(player_left)
  f.faerie = new_faerie()
  f.faerie.wander = ((p.index or 0) + 1) * 0x2A5 & 0xFFF
  set_anim(f.faerie.body, 14)
  f.copies = copies_now(p, kind)
  if not f.logged then
    f.logged = true
    hod.log("info", string.format("familiars: %s on for player %d (%s), %d card(s)", st and st.name or
                                  (kind == "faerie" and "Faerie" or "Ghost"), p.index or -1, LOCAL and "local" or "remote",
                                  f.copies))
  end
end
local FRAME_NO = 0
hod.on("after_update", function(p, dt)
  FRAME_NO = FRAME_NO + 1
  if FRAME_NO % 120 == 0 then   -- (old strikes go: their hits arrive within a few frames)
    for s, e in pairs(STRIKES) do
      if NOW - e.tick > 240 then STRIKES[s] = nil end
    end
  end
  local f = F[p]
  local it = nil   -- (his card: an item, or nil)
  if p.character == ALUCARD then it = hod.get(p, "equip.enchanted") end
  local kind = it and KIND_OF[it] or nil
  if not f then
    if not kind then return end
    f = new_familiar(it, kind)
    F[p] = f
  end
  if not kind or p.alive ~= true then
    if f.active and kind and f.item == ITEM.faerie then sound_id(f.x, f.y, CUE.faerie_oh_no) end   -- (SotN: "oh no")
    f.active, f.step = false, 0
    return
  end
  if f.item ~= it then
    f = new_familiar(it, kind)
    F[p] = f
  end
  LOCAL, STRIKE_FULL, PLAYER = p.is_local == true, false, p
  local px, py = p.x, p.y
  if not (px and py and finite(px) and finite(py)) then return end
  if not f.active then start_familiar(f, p, kind) end
  if not (finite(f.x) and finite(f.y)) then f.active = false return end
  if not (dt and dt > 0) or dt > 0.25 then dt = TICK end
  f.ticks = f.ticks + dt / TICK
  local player_left = p.facing == -1
  local st = STYLE[kind]
  if kind == "sword" and LOCAL then brothers_input(f, p, player_left) end
  f.recount = f.recount + 1
  if f.recount >= 60 then   -- (a card picked up during the run counts within a second)
    f.recount = 0
    f.copies = copies_now(p, kind)
  end
  if LOCAL then send_copies(f, p) end
  local n = 0
  while f.ticks >= 1 and n < 4 do
    n = n + 1
    f.ticks = f.ticks - 1
    if kind ~= "faerie" then
      local bb = f.brothers
      if bb.step >= 5 then load_shapes(bb.cx, bb.cy, V.brothers_radius + 64)   -- (the wheel's whole reach)
      else load_shapes(px, py, leash() + 64) end
    end
    if kind == "faerie" then tick_faerie(f, p, px, py, player_left)
    elseif st then tick_attack(f, p, px, py, player_left, st)
    else tick_ghost(f, p, px, py, player_left) end
  end
  if f.ticks > 1 then f.ticks = 0 end
end, {filter = {player = true}})

-- ---- drawing: frames of Alucard's own body sprite (the art recipe appends the familiar frames to P_ARU_00.OPD)
local BODY, BSX, BSY, DRAW_FULL
local function draw_frame(frame, x, y, flip, opacity, additive, rotation_degrees, depth, tint)
  if DRAW_FULL or not (finite(x) and finite(y)) or abs(x) > 1e7 or abs(y) > 1e7 then return end   -- (hod.draw's range)
  local o = {scale_x = BSX, scale_y = BSY, opacity = clamp(opacity or 1, 0, 1), depth = depth or DEPTH, list = LIST}
  if flip then o.flip = true end
  if additive then o.blend = "add" end
  if rotation_degrees and rotation_degrees ~= 0 then o.angle = rotation_degrees * RAD end
  if tint then o.tint = tint end
  if not hod.draw(BODY, frame, x, y, o) then DRAW_FULL = true end
end
local BAT_POSES = {{0, 4}, {1, 1}, {2, 1}, {9, 1}, {3, 1}, {4, 1}, {5, 4}, {6, 2}, {7, 2}, {8, 2}, {9, 1}, {2, 2}, {1, 2}}
local function bat_flight_frame(tick)   -- (the SotN Bat's flight loop)
  tick = tick % 24
  for _, ps in ipairs(BAT_POSES) do
    if tick < ps[2] then return ART.bat_first + ps[1] end
    tick = tick - ps[2]
  end
  return ART.bat_first
end
local TRAIL_ORDER = {1, 4, 3, 2}
TEST.trail_order = TRAIL_ORDER
local function draw_sword_trail(f)
  local a = f.attack
  local windup, age = sword_windup(a.sword_move), a.age
  local strike, active = age - windup, sword_active(a.sword_move)
  local trail_ticks, segment_ticks = 16, 2
  if strike <= 0 or strike >= active + trail_ticks then return end
  local first, last = max(windup, age - trail_ticks), min(age, windup + active)
  local center = sword_slash(f, age)
  local function edge(tick, outer)   -- (in the compiled local frame: x right, y up, from the pivot)
    local blade = sword_slash(f, tick)
    local t = clamp((age - tick) / trail_ticks, 0, 1)
    local width = 0.32 * 4 * t * (1 - t)
    local radius = outer and 1.04 or 1.03 - width
    local x, y = lerp(blade.pivot_x, blade.tip_x, radius), lerp(blade.pivot_y, blade.tip_y, radius)
    if a.sword_move == "rush" then x, y = blade.tip_x, blade.tip_y + (outer and -1 or 1) * width * 23 end
    return {x - center.pivot_x, center.pivot_y - y}
  end
  local verts = {}
  for start = first, last - 1, segment_ticks do
    local stop = min(start + segment_ticks, last)
    local strip = {edge(start, true), edge(start, false), edge(stop, false), edge(stop, true)}
    local area = 0
    for i = 1, 4 do
      local q, r = strip[i], strip[i % 4 + 1]
      area = area + q[1] * r[2] - q[2] * r[1]
    end
    if abs(area) >= 0.01 then
      if area < 0 then strip[1], strip[4], strip[2], strip[3] = strip[4], strip[1], strip[3], strip[2] end
      local fd = clamp(1 - (age - (start + stop) * 0.5) / trail_ticks, 0, 1)
      local alpha = round(96 * fd)
      if alpha > 0 then
        local color = alpha << 24 | 0xFFFFFF   -- (white, the compiled tint 0xFFFFFF00 | alpha)
        -- (the compiled code writes strip[i] as the game's vertex i; the engine takes game vertex i from the mod's
        -- vertex {0, 3, 2, 1}[i], so the mod's order is strip 1, 4, 3, 2: the same winding. Back to world pixels;
        -- u/v the frame's middle: one solid colour, as the compiled packet)
        for _, i in ipairs(TRAIL_ORDER) do
          verts[#verts + 1] = {center.pivot_x + strip[i][1], center.pivot_y - strip[i][2], 0.5, 0.5, color}
        end
      end
    end
  end
  if #verts > 0 and not DRAW_FULL then
    if not hod.draw_quads{source = {BODY, ART.sword_trail}, verts = verts, depth = DEPTH - 1, list = LIST} then
      DRAW_FULL = true
    end
  end
end
local function draw_faerie(g)
  local w, behind = wings_of(g.faerie.body.anim)
  local wings = w >= 0 and part_frame(g.faerie.wings) or 0
  local figure = part_frame(g.faerie.body)
  if wings ~= 0 and behind then draw_frame(wings, g.x, g.y, g.left, 1) end
  if figure ~= 0 then draw_frame(figure, g.x, g.y, g.left, 1) end
  if wings ~= 0 and not behind then draw_frame(wings, g.x, g.y, g.left, 1) end
end
local function sword_frame(f) return f.copies >= V.max_copies and ART.sword_upgraded or ART.sword_first end
local function draw_brothers(f)
  local bb = f.brothers
  local frame = sword_frame(f)
  local fade = bb.step == 7 and max(0, 1 - bb.t / 30) or 1
  if bb.step >= 4 then
    for k = 0, min(bb.copies, BROTHERS_COPIES) - 1 do
      local x, y, ang = wheel_blade(bb.cx, bb.cy, bb.radius, bb.start + k * BROTHERS_SPIN)
      draw_frame(frame, x, y, false, 0.55 * fade, true, ang)
    end
  end
  if bb.step >= 3 then
    local x, y, ang = wheel_blade(bb.cx, bb.cy, 0, bb.angle)
    draw_frame(frame, x, y, false, fade, false, ang)
  else
    draw_frame(frame, f.x, f.y, false, 1, false, bb.angle)
  end
end
local DEMON_FLAP = {[0] = 0, 1, 2, 3, 4, 3, 2, 1}
local function draw_attacker(f)
  local a = f.attack
  local striking, flip, rotation, frame = a.phase == "strike", a.facing_left, 0, nil
  if f.kind == "bat" then
    frame = bat_flight_frame(f.anim)
    if striking then rotation = clamp(f.vy * 5, -22, 22) * (a.facing_left and -1 or 1) end
    flip = not flip   -- (the disc's Bat faces left)
  elseif f.kind == "demon" then
    frame = ART.demon_first + DEMON_FLAP[(f.anim // 3) % 8]
    if striking and a.age > 8 then frame = ART.demon_first + 5 + 4 * (a.spell % 3) + min(3, (a.age - 9) // 4) end
  else
    if f.brothers.step >= 0 then return draw_brothers(f) end
    frame = sword_frame(f)
    if a.phase == "approach" then rotation = a.sword_approach_angle end
    if striking then
      local blade = sword_slash(f, a.age)
      draw_sword_trail(f)
      draw_frame(frame, blade.x, blade.y, false, 1, false, blade.angle)
      return
    end
    flip = false
  end
  draw_frame(frame, f.x, f.y, flip, 1, false, rotation)
end
hod.on("frame", function(p, dt)
  local g = F[p]
  if not g or not g.active then return end
  local sx, sy = p.scale_x, p.scale_y
  if not (sx and sy) or abs(sx) < 1e-6 or abs(sy) < 1e-6 then return end
  BODY = hod.body_sprite(p)
  if not BODY then return end
  BSX, BSY, DRAW_FULL = clamp(abs(sx), 1 / 64, 64), clamp(abs(sy), 1 / 64, 64), false
  if g.kind == "faerie" then return draw_faerie(g) end
  if g.kind ~= "ghost" then return draw_attacker(g) end
  local part = 1 + g.anim // 2   -- (idle: servant parts 1-8, two ticks each; the opacity pulse 80-100 %)
  local opacity = 0.8 + 0.2 * (g.opacity - 64) / 64
  draw_frame(ART.ghost_first + part - 1, g.x, g.y, g.left, opacity)
  if g.cloud >= 0 then
    local radius = max(0, g.ring_ticks - g.cloud)
    for k = 0, 7 do
      local ang = (g.ring + (k << 9)) & 0xFFF
      draw_frame(ART.ghost_orb, g.x + cos_a(ang) * radius, g.y - sin_a(ang) * radius, false, 1, true)
    end
  end
end, {filter = {player = true}})

hod.on("stage_end", function()   -- (handles never outlive a stage)
  F, STRIKES, IMMUNE, REMOTE_COPIES, SHAPES = {}, {}, {}, {}, {}
end)
TEST.state = function(p) return F[p] end
