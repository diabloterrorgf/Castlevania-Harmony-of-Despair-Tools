# Practice mode (built-in mod `practice-mode`, T-mod-practice-mode; 2026-12-12, Opus)

STATUS: built and tested offline (checker, Lua load, `hodtools test` mock runs, the Mod Loader's lists); not tried in
the game: C-mod-practice-mode-live.

A built-in Lua behaviour mod, toggled in the Mod Loader like the Hitbox overlay. It uses only existing `hod.*` calls;
the proxy is untouched. Brainstorm item 24 (user, 2026-12-12): start a room with full HP/MP, invincibility on and off,
the hit box overlay shown; for learning bosses and testing levels.

## 1. Features and the calls behind them

| Feature | How | Calls / options |
|---|---|---|
| Full HP and MP | Option "HP and MP": **kept full** (default: any loss is refilled a few frames later) or **on its key only**. Key (default Home) refills now in both modes | `p.hp`, `p.hp_max`, `p.mp`, `p.mp_max`; `hod.heal(p, n)`, `hod.restore_mp(p, n)` (the game's recovery: its green number shows) |
| Invincibility on/off | Key (default Page Up); option for the state at the first stage (default on); a toggle stays across stages | `hod.damage_rule{target = p, cancel = true}` (lock-free, before the hurt chain; no `seconds`: kept until `hod.withdraw`); plus a `hurt` handler answering `{cancel = true}` as the fallback when a rule is missed |
| Hit box / AI-view overlay | `depends` on the built-in **Hitbox overlay** (so it is on whenever practice mode is); its own keys stay (F8 all, F5, F9, F1, End) | the overlay mod; its font art (`p_dbg01.opd`) also draws practice mode's status line |
| Restart the room or boss | **Gap** (2.1). Today: the Level Editor's Play again (a fresh stage at the level's player start) | none |
| Start any room | The Level Editor's **Player start**: drag Player start 1 into the room, then Play (the `__playtest__` copy). The status line names the room the player is in (`hod.room_at`) | Level Editor; `hod.room_at(x, y)` |
| One-hit kills (optional) | Key (default Page Down); option for the start state (default off). Weapon hits x1000 | `hod.attack_rule{player = p, scale = 1000}` (no `hits` / `seconds`: kept until `hod.withdraw`, bh_rules_api.h defaults 0) |
| Damage numbers | Status line: the last hit this player dealt and took (HP lost; while invincible "0 (invincible)": the rule cancels before any event sees the amount) | `hit` event (attacker, target, hp_lost) |
| Status line on/off | Key (default Delete); option for the start state | screen-space `hod.draw` of the overlay's bold font |
| Freeze the timer (optional) | **Gap** (2.1) | none |

Keys are read with `hod.key` while the game window is in front, one action per press. Defaults avoid the game's and the
tools' keys: the recomp's F2-F4, F6, F7, F11 and console key; F10 (Windows menu), F12 (Steam screenshots); the overlay's
F1, F5, F8, F9, End; the debug panel's Ctrl + Insert. Each key is an option (Home, Page Up, Page Down, Delete, Insert,
Numpad 1 or 2, or no key; a Mod Loader option has at most 8 choices). The Mod Loader does not check two mods' keys against each other: a player who moves an overlay
key to Home etc. should move practice mode's too.

**No pad combos:** every face button, bumper, trigger, BACK and START already acts in a stage, the left stick click
held 1 s is the overlay's optional toggle, the right stick click is the camera zoom and both clicks held are the debug
panel. Practice mode is keyboard only; a pad player can still use it from the keyboard.

## 2. Limits and gaps

- **Saves:** the mod itself writes nothing that is saved. **What play gains is saved as usual:** the experience,
  gold, drops, mastery and chapter clears of each kill and clear (sooner with invincibility, and with one-hit kills
  above all). The mod's summary, the guide and its one-hit-kill option say so. The Mod Loader's save backups (made before every start) are
  the way back. A gap: no call holds back a kill's rewards (an `exp`/drop event or a "no save this stage" switch).
- **Online:** manifest `online: "local-only"` (the loader's wording; no online rule for other mods). In the stage the
  script turns itself off while it sees an online session: `hod.is_host()` false (a guest), or any player in
  `hod.players()` that is not this machine's (`is_local == false`, the host's view). It withdraws its rules, stops
  refilling and its status line says "off online". When the session ends it comes back. A gap: no call reads the
  proxy's online role directly (the host of a session no one joined yet looks offline; nothing practice mode does is
  sent anywhere then either).
- **Invincibility** covers damage through the game's incoming damage path (the rule and the `hurt` answer). Pits,
  instant-death traps and statuses (poison, curse, stone) are unchecked in the game (C-row).
- **One-hit kills** scale weapon swings only (the whip setup and the weapon collision query, spec v0.47); spells,
  sub-weapons and souls hit as usual. Floor of damage x 1000, so a few bosses may still take two hits.
- **2.1 Gaps (need proxy calls, for the proxy sessions to plan; not built):**
  1. *Restart the room / boss:* `hod.restart_stage()` or a player position set (`hod.set(p, "x"/"y")`) to return to a
     recorded room entry; enemies would still need a reset, so a stage restart is the useful one.
  2. *Freeze the timer:* a read/hold of the stage clock (`hod.stage_time`, a modifier on it).
  3. *Start any room of a base-game chapter:* the loader has no start-position option; custom levels use the Level
     Editor's Player start.
  4. *Online role:* `hod.online()` (offline / host / guest from `esync::role_of`).
  5. *Rewards:* a way to hold back a kill's experience and drops (see Saves).

## 3. Tests

Offline: `hodtools check` on the built mod, `hodtools test tools/modloader/builtin/practice-mode` (mock runs: refills
in both modes, invincibility's rule and `hurt` answer, one-hit kills' rule, the start states from options, the online
switch-off and its return), `tools/modloader/test_practice_mode.py` (manifest, options data, the shipped list, keys).
In the game: C-mod-practice-mode-live in `docs/research/TEST_STATUS_INDEX.md`.
