# Game-sense without a virtual controller (T-hodsense-software-pad)

Asked for on 2026-12-24: Game-sense without a virtual controller on the PC, giving its input to the game directly.

STATUS 2026-12-24, 23:35: DONE and proven in the game (C-hodsense-software-pad: nine runs). Tools on main 6009ec13. Fork branch
`soft-pad` a53a845c (on train-17's eaed0335), install `recomps/hodfork/game_train17pad`; it lands with train-17. No SDK change. Left: the
kits still in use move to that install. Not tried: the Windows Sandbox, Linux.

## 1. In short

- OpenHoD gets its own input driver, `softpad`, beside `xinput` and `sdl3`. To the SDK it is a pad like any other, so the
  button remap, seat assignment, prompts, title, menus, dialogs, rumble and tap handling all see a real pad.
- Its pads come from Game-sense's pad server (`tools/hodsense/softpad.py`), which takes the place of the ViGEm daemon
  (`paddaemon.py`) and speaks the same lines on the same port. Kits and their scripts stay as they are.
- No driver, no `vgamepad`, no XInput slot. ViGEm stays for the checks of §6 only.

## 2. The game's side (fork, `src/hod/softpad/`: `feed` the stream and states, `driver` the SDK's side)

- **Switched on by one thing:** the environment variable `HOD_SOFT_PAD`, the full address of the pad server's stream
  (`pipe:\\.\pipe\openhod-pad-<32 random hex digits>`, or `socket:<path or @name>`). It is read once at the start and stays in
  the environment: a game that starts itself again (a Discord join) has the same pads. A setting, the settings file or the command line can't switch it on.
  A start without it doesn't register the driver at all.
- **When on:** the module is registered in `OnRegisterModules`; `OnConfigure` sets `hid.drivers = softpad` at the lock
  layer, above the player's file, the environment and the command line. `xinput` and `sdl3` are then never opened: the
  user's own controller can't reach the game. `hid.background_input` is on, except with `HOD_PAD=<n>f` (a check of the focus
  rule). The log says "software pads (a test start)".
- **The game is the client.** It connects to the address, says `{"softpad": 1, "instance": n, "pid": p}` (n = `HOD_INSTANCE`, 1
  when missing) and then only reads. So the server can be up before the game (a pad that is plugged in at boot), stay up
  over many starts, and serve many games. Nothing in the game listens: there is no name another program could write to.
- **Lines from the server:** `{"seq": s, "pads": [{"id": 1, "b": <button bits>, "lt", "rt", "lx", "ly", "rx", "ry"}, ...]}`: always
  the whole state of every plugged pad. A pad that is not in the list is unplugged. `id` is 1 or higher, with no highest one
  here; how many players a pad list feeds is the SDK's and the game's rule.
- **Lines to the server:** `{"ack": s}` when the driver has the state. (Rumble is taken and dropped.)
- **Between two reads of the game** the driver keeps what went down (`TakeDevicePresses`) and the furthest stick and trigger
  samples (`TakeDeviceExtremes`), as the XInput driver does with its 1 ms poll. Better than that poll: no tap can fall
  between two polls, because every line is seen.
- **The stream breaks:** every pad is unplugged (never a button held for ever) and the driver tries again every 250 ms.
- **Start:** `Initialize` waits up to 2 s for the first state, so a pad is there from the first read. No server: the game starts
  without a pad and goes on trying.
- `id` 1-4 is also given as the pad's slot (`PadIdentity::xinput_slot`), so a pad keeps its number after a replug and
  `HOD_PAD=<n>` works as with real pads.
- **The script engine** read XInput by itself (`hod.key("pad a")`, the panel's stick clicks): in a test start it reads the software pads.
- **Mods** have no way in: scripts see neither the environment nor a pipe, and the driver has no function in the
  behaviour API, the game API or the console. Online it is a pad, no cheat: it works in an online start, where the game API's test
  token is dropped. That is why it is not a game API call.

`input.inject` stays as it is (frames counted at the game's drain, needs a pad and the test token). It can't do this job: no
sticks, no title before the first drain, not online, no replug.

## 3. Game-sense's side

- **`softpad.py --feed ADDRESS [--ports P1,P2,..] [--pads N]`**: the line server of `paddaemon.py` (`set A,R`, `reset`, `rsy F`, `ls X Y`, `rs X Y`,
  `lines`, `quit`; a connection that ends lets go what it holds), without ViGEm. New lines: `pad K <line>` (another pad
  of the same game), `plug K`, `unplug K`, `start N` (pads 1..N in, nothing held), `raw A,R lx ly rx ry lt rt` (everything at once), `pads`, `games` (which are connected),
  `soft` (its address). In a kit: the step `pad_line`. `set` answers `ok` once the game has taken the state (at most 0.5 s; without a game at once).
- **Several games:** one server, one line port per game: port k moves the pads of the game that says instance k (with one port: any
  game, since a run beside another numbers its game 12, 13).
  Each game has pads of its own, so there is no limit of four, no shared pad 4 and no `HOD_PAD`. `ml_pads: N` uses this, for up to the Mod Loader's six games
  (ViGEm: four). Its `own_pads` setting stays off then. A script of the kit finds the ports in `HODSENSE_PADS`.
- **The address is the run's**, made once: a server that died is started again at the same one, and the running games come back
  to it. It is in the run's environment, so every way of starting a game passes it on (direct play, play_chapter, the exe alone, the Mod
  Loader's Play and Start Instance n, a kit's own script). Not a start by the Steam client: that game reads real pads.
- **Two runs side by side** each have a server of their own with a random address. A run with software pads takes none of the four
  XInput places in `hs_slots`.
- **Kit setting** `setup.pad`: `"soft"` (default), `"vigem"`, or `"none"` (starts with no controller; `plug 1` later). A launch that
  doesn't say uses ViGEm, and the log says so, with an older OpenHoD install (the exe doesn't hold the text `HOD_SOFT_PAD`), an older copy,
  `setup.instances` (the older PC build's shared install), or where it sets `hid.drivers` or `HOD_PAD` itself.
- **`vgamepad` is asked for only when a launch of the run really uses ViGEm.**
- Never takes focus: nothing here touches a window.

## 4. Kits

Survey 2026-12-24: 709 kits. A kit says nothing about pads in the normal case, so the default moves it once its install has the
driver; the `needs` texts "XInput slots 1-2 free" are only out of date. Changed by hand: `gb_step.py` (two copies) and `pm_step.py`, which
talked to the ViGEm daemons themselves, and `fork_launcher_page`, which checks own pads (`"pad": "vigem"`).
Each changed kit gets its `made_by` entry. Installs older than the driver have to be built again before their kits stop needing ViGEm.

## 5. Sandbox, Linux, Android

- **Windows Sandbox:** the box's agent (`work/steam_sandbox/box/agent.py`) serves the software pads itself, and `setup.ps1` puts no ViGEm
  driver into the box when the staged game has them. Not tried in a box yet.
- **Linux:** the same code over a Unix socket (`localstream` has it). Game-sense itself doesn't run on Linux yet.
- **Android:** the driver is in the build. The debug build would get the address from its access file and reach the PC through
  `adb reverse localabstract:<name>`. Not built now: Game-sense has no phone run.

## 6. What still needs ViGEm (`"pad": "vigem"`)

Only checks of the Windows path itself: the SDK's `xinput` and `sdl3` drivers (plugging, the guide button, one pad seen by both),
`HOD_PAD` / own pads as players use them on real slots, and pads while Steam Input is on. An older copy too.

## 7. Proof

Offline: driver tests against a fake server (taps between reads, extremes, unplug, broken stream, five pads, bad lines, no
variable = nothing), the server's lines, two servers side by side, `run --check` without `vgamepad`. In a game: the same kit
once with each kind of pad; two games at once with a pad each; title and menus; replug; a start without a pad; the user's own pad not
reaching the game.
