# Local co-op: is the PS3 couch co-op hidden in the Xbox 360 code?

Research only (2026-11-29). Nothing was built, launched or changed. Code looked at: Wrexxial's HarmonyRecomp v0.6.0
(`recomps/wrexxial/HarmonyRecomp`, its generated PowerPC-to-C++ in `generated/Default`, and `rexglue-sdk`).

## Summary

- **PS3:** up to **4 local players on one shared screen** (no split screen), using the game's existing zoom to keep
  everyone in view. Online stays at 6. It was a PS3-only feature; the Xbox version never got it.
- **Xbox code: partly there, not switchable.** The engine's input layer is built for 4 pads, and every player object
  carries its own pad index. But the game only ever makes **one local player**, fed by the one "active" pad picked on
  the title screen. There is no hidden menu entry or flag that turns local co-op on. (Strings in `default.xex` could
  not be searched: the file is compressed.)
- **The recomp:** by default every controller drives player 1 (`merge_controllers = true`). Switched off, each pad is
  its own user, but the runtime only signs in **user 0**, so pads 2-4 have no profile.
- **Realistic route: two (or more) game windows on one PC, joined through Wrexxial's online code**, with a local
  copy of Wrexxial's room server. Each player gets their own window, camera and HUD (side by side, like split
  screen). It needs no exe or runtime change, but it does need a small piece of proxy code. Two instances can't both
  bind the game port, and each one needs its own pad. **Medium effort, and untested.**
- **True one-window couch co-op** (like PS3) would mean creating extra local players, signing in users 1-3, and a
  shared camera, all through hooks. **Hard**, and full of "the one local player" assumptions. Not recommended.

## 1. The PS3 version's local co-op

| Point | Finding | Source |
| --- | --- | --- |
| Players | Up to 4 local players on one console; online up to 6 | [Game Informer, 2011-07-07](https://www.gameinformer.com/games/castlevania_harmony_of_despair/b/ps3/archive/2011/07/07/castlevania-harmony-of-despair-finally-coming-to-playstation-network-adds-local-co-op.aspx) ("4-player local co-op play"); [Siliconera](https://www.siliconera.com/castlevania-harmony-of-despair-with-couch-co-op-coming-to-psn-next-week/) |
| Exclusive | PS3-only; the Xbox version is internet co-op only | [Wikipedia](https://en.wikipedia.org/wiki/Castlevania:_Harmony_of_Despair) |
| Screen | One shared screen, no split; the view zooms out to fit everyone, so characters get small | [GamingBolt review](https://gamingbolt.com/castlevania-harmony-of-despair-ps3-review) |
| Bundled | Julius, Yoko and Chapter 7 (paid DLC on Xbox) | Game Informer, Wikipedia |

Not confirmed by any source found: which modes allow local players (co-op chapters, Survival, versus), whether local
and online players can mix, how the HUD shows per-player HP/MP, and why Xbox never got it. No Xbox title update ever
added it.

The Xbox game already has the zoom the PS3 reused (right stick). On Xbox, though, the camera follows only the local
player.

## 2. What the Xbox code has

All addresses are guest addresses in the v0.6.0 recompiled code.

### Input: built for 4 pads (CONFIRMED in code)

- `sub_82765818` is the game's `XInputGetState` wrapper (it calls `XamInputGetState`). Its only caller is the
  engine's pad poller `sub_8260FC50`, which reads the user index at pad+16. The device manager `sub_8260BD10` keeps
  an array of pads and refuses indices of 4 or more. This is ordinary 4-pad engine code.
- The input manager `*(0x8291DA20)` maps ports to pads (`+736 + 4·port`) and keeps a mask block per pad
  (`+752 + 144·pad`), as `FAST_PLAY.md` already notes. `sub_825C3FC0(button, user)` reads any user 0-3, and user 4
  means "any of the 4 pads".
- `sub_82445228` / `sub_824451B0(button, user)` take a fast path when `user` equals the active user
  (GAME_STATE+4), and otherwise ask the input manager for that user's pad.

### Players: each one has a pad index, but only one is local (CONFIRMED in code; meaning of the fields INFERRED)

- The player's input builder `sub_824495E8` reads every game button through `sub_82445228` and friends with
  **user = player+2356**. It only runs when player+2352 is 1 (local) and player+2380 is 1.
- The stage loader `sub_82479998` makes the players:
  - **single player** (GAME_STATE+4038 set): one player through `sub_8245CD58`, with +2352 = 1 and
    **+2356 = GAME_STATE+4**, the active user;
  - **online:** a loop over the session members (`sub_82441B70(i)`). A member is local (+2352 = 1) when it equals
    `sub_82441B00()`, the session member for the active user; every other member is remote (+2352 = 2). Each one is
    made by `sub_8247B9D0`, which for a local player again sets **+2356 = GAME_STATE+4**.
- So the per-player pad index is real, but it is only ever written from the one active user. Nothing makes a second
  local player.

### Active user: picked on the title screen (CONFIRMED in code)

- `sub_82223C30(user)` stores GAME_STATE+4, for user < 4.
- The title/menu controller `sub_824802F8` loops over pads 0-3 and checks Start (5) or A (13). The pad that pressed
  is checked with `sub_82655E68` (likely "signed in") and becomes the active user. This is the standard Xbox "press
  Start on any pad" pattern, not local co-op.

### Remote players can't be driven by a second pad

A remote player (+2352 = 2) skips the input builder. Its state comes from the network: packets are pushed by the
net thread and drained in the player's update (`RESEARCH_BEHAVIOUR_FACTS.md`, `824626F0`). Turning one into a
"local" player on the same machine would mean two local broadcasters sharing one session member. That doesn't work
without a real second peer.

### Menus, strings, debug flags

- **No local-co-op menu entry, flag or debug switch was found.** The only player-making paths are the two above.
- `default.xex` is compressed (`XEX2`, no plain strings), so a string search needs the loaded image. That would be a
  memory dump during a game test, which wasn't done.
- The camera and HUD code were not traced.

## 3. What the recomp does with several controllers

- `rexglue-sdk/src/input/input_system.cpp`:
  - **On (default):** `merge_controllers` makes all pads drive user 0. Pads 1-3 report "not connected".
  - **Off:** in F6 > Controls this is "All controllers control player 1"; each pad is its own user.
- The input backend is `input_backend` (SDL by default, or XInput). SDL hands out the slots itself. Input isn't gated
  on window focus by the runtime, but SDL's own default drops pad events when the window is in the background. The
  environment variable `SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS=1` should lift that; not tested. The XInput backend
  reads pads regardless of focus.
- **Only user 0 has a profile.** `XamUserGetSigninState` returns signed in only for user 0, both in the SDK
  (`xam_user.cpp`) and in Wrexxial's netplay hooks. `XamUserGetSigninInfo` answers "no such user" for anyone else.
  So pressing Start on pad 2 likely leads to a sign-in prompt or a refusal (not tested).

## 4. Verdict

**Partly there, not switchable.** The 4-pad input layer and the per-player pad index are engine plumbing that local
co-op would need. Everything above that is missing: a second local player, profiles for users 1-3, a camera for
several players and menus per player. The PS3 port added those itself.

### Route A: two windows through the online code (recommended if wanted; Medium)

Each player runs their own copy of the game. The copies join each other as an online game, through a **local** copy
of Wrexxial's room server (`server/hrnp_server.py`, standard-library Python, UDP 47660), with `netplay_server =
127.0.0.1`. The game's own co-op sync does the rest. Up to 4 windows fit HoD's online limit of 6.

What it needs, none of it an exe or runtime change on disk:

1. **Separate game copies, each with its own `harmonyrecomp.toml`:** `netplay_enabled = true`, its own
   `netplay_name` (the XUID is a hash of name and host name), its own `netplay_port` (47658, 47659, …), and its own
   `user_data_root` (so the saves stay apart).
2. **The game-port clash (proxy).** The game binds its UDP port 1000. Wrexxial maps that to host port 49000
   (`gamesock.cpp`, `kHostPortOffset`), and a failed bind fails session creation, so the second copy can't host or
   join. Over the virtual network the real port isn't needed, because game ports travel inside Wrexxial's own packets.
   So the HoD proxy (`dxgi.dll`, in memory only) can hook the host's `bind`/`getsockname` imports in copy 2+, bind
   port 0, and report 49000 back. The alternative is to ask Wrexxial upstream for a `netplay_host_port_offset`
   setting (a few lines).
3. **One pad per window (proxy or config).** Every copy must play as user 0, because only user 0 is signed in. So
   copy N needs physical pad N to appear as pad 0. With `input_backend = "xinput"`, a proxy hook on the host's
   `XInputGetState`/`XInputSetState` imports can swap the slots per copy (a few dozen lines). With SDL,
   `SDL_GAMECONTROLLER_IGNORE_DEVICES` only works if the pads are different models.
4. **A launcher** (Mod Loader or Play): it makes the copies, writes the settings, starts the local server and the
   copies, and places the windows side by side. Then one window hosts and the others join by room code.

What it gives: each player has their own camera and HUD, a better view than PS3's shared, zoomed-out screen. The cost
is running 2-4 full game instances (GPU, memory) and joining through the online menus each time.

Unknowns to test, after the user's go-ahead (on game copies, with the lock):
- that both copies start and run at full speed together;
- that a copy whose real bind went to port 0 still hosts and joins over the virtual network;
- that the copies reach each other directly through the local endpoints Wrexxial exchanges (`online.cpp`), not
  only through the relay;
- that pads are read in the background;
- that audio from 2-4 copies is acceptable.

### Route B: real one-window couch co-op (Hard; not recommended)

Hooks through the proxy would need to:
- create 1-3 more local players in `sub_82479998`/`sub_8247B9D0`, with +2356 = 1..3;
- answer sign-in, XUID and profile calls for users 1-3;
- give each extra player a session member (online) or a stand-in (offline);
- write a shared camera that zooms to fit;
- make the pause and inventory menus work per player;
- find every place that treats the active user as "the" player (saves, HUD focus, results screen).

Most of this is game semantics that can only be checked in game, so it means many RE and test rounds. The proxy is
owned by the behaviour-engine session.

## 5. Several instances on one PC without a VM: per-instance proxy options and Play's Start Instance 2-6 (design and build, 2026-12-05)

Route A, built as generic proxy options (`tools/hodproxy/gameport.h` game port, `padmap.h` pad, `audiodev.h` output
device, `instance.h` settings file / title / log; read by `copyopts.h`) and the Mod Loader's split Play button (5.6).
Nothing in the exe, the runtime or the install changes; nothing is mod-specific. Offline tests: `test_gameport.cpp`,
`test_instance.cpp`, `tools/modloader/test_instances.py`, `test_instances_page.py`. **Not game-tested yet** (5.5).

### 5.1 What the game socket's port is used for (Wrexxial v0.6.0 source, `src/netplay/`)

- The game binds its VDP socket to game port 1000. `gamesock.cpp` `Bind` (line 724) binds host port 1000 +
  `kHostPortOffset` (48000) = **49000**, a constant. A second copy's bind fails, and a failed bind fails session
  creation (Wrexxial issue #30).
- **Online (netplay_server set, also a local `hrnp_server.py`):** the game's packets never use that socket's real
  port. `SendTo` to a virtual address (10.66.x.x) goes to `online::Send(dst_vip, src_port, dst_port, ...)`, carried
  in the online client's own packets on its **own** socket (`online.cpp` opens it on port 0, any free port; the server
  and the peers learn that endpoint from `HELLO` and the local candidates). Received frames are handed to the game by
  virtual port (`online::Listen(port)` <- `ListenVirtual`). After the bind, `Bind` reads the port back with
  `getsockname` and listens on `GamePort(port)` (49000 -> 1000). So in online mode the real bind only has to
  succeed, and `getsockname` has to say 49000.
- **LAN/VPN without a server:** peers send to `<ip>:49000` itself (`ToHostPort`), with no way to learn another port.
  A copy with a moved game port can't be reached that way. Not supported; the option's log line says so.
- **The lobby port** (`netplay_port`, default 47658) is already a setting; each copy sets its own in its own toml.
  In online mode lobby traffic also rides the virtual network (`online::Listen(lobby::kDefaultPort)`), so the real
  lobby port only has to be free.

### 5.2 Why a moved port, not a per-copy loopback address

- A per-copy address (bind 127.0.0.2:49000 vs 127.0.0.3:49000) would still need every copy changed (copy 1's stock
  bind is 0.0.0.0:49000, which blocks the others), depends on Windows' rules for a specific bind next to a wildcard
  one, and still needs `getsockname` to report the address the game expects. A moved port needs one rule: game
  socket binds go to another port, and `getsockname` reports the asked one.

### 5.3 The options

Each is an environment variable (a launcher's per-copy start) or a line of the copy's own `hodmods\copy.txt`
(`key value`, `#` comments; the variable wins):

| Option | Value | What it does |
| --- | --- | --- |
| `HOD_GAME_PORT` / `game_port` | `0` (any free port) or 1024-65535 | harmonyrecomp.exe's WS2_32 import slots `bind`, `getsockname`, `closesocket` -> wrappers. An IPv4 bind of a game socket port (48001-49023, game ports 1-1023; keep `netplay_port` outside this range) binds `n + game port - 1000` instead (0: any free port; off the end: any free port). `getsockname` on such a socket reports the asked port; `closesocket` forgets it. Every other bind (lobby, online client, the runtime's own sockets) is untouched. Log: `gameport: on (...)`, then `gameport: game socket port 49000 bound as <real>`. |
| `HOD_PAD` / `pad` | 1-4 (the pad's player light), or `<n>f` (focus mode) | rexruntime.dll's `GetProcAddress` import slot -> a wrapper. When the runtime's XInput driver takes `XInputGetState`, `XInputGetStateEx` (ordinal 100), `XInputGetCapabilities`, `XInputSetState` or `XInputGetKeystroke` from an `xinput*.dll`, it gets a version where user 0 is pad n and users 1-3 are "not connected". The built-in "Gamepad on message boxes" (`padbox.h`) reads only pad n too. **Needs `input_backend = "xinput"`** in the copy's toml: the SDL backend reads pads through SDL's own drivers. Log: `pad: on (...)`, then `pad: XInputGetState wrapped (xinput1_4.dll) ...`. **Focus mode** `<n>f`: pad n only while one of this process's windows is the foreground window (user32 `GetForegroundWindow` looked up, not imported); out of front the pad stays connected but reads untouched, keystrokes are empty and rumble is dropped. XInput has 4 users, so copies 4, 5 and 6 share pad 4 this way (SDL can't be steered: the game window isn't SDL's, so SDL hands background pad events to every copy). |

| `HOD_AUDIO_DEVICE` / `audio_device` | an output endpoint id `{0.0.0.00000000}.{guid}`, or `default` | The runtime has no device setting: its SDL3 driver opens the default playback device, and SDL's WASAPI code finds it with `CoCreateInstance(MMDeviceEnumerator)` -> `GetDefaultAudioEndpoint(eRender)` and follows `OnDefaultDeviceChanged`. rexruntime.dll's `CoCreateInstance` import slot -> a wrapper that hands out the enumerator inside a small COM wrapper: `GetDefaultAudioEndpoint(eRender)` answers `GetDevice(<id>)` (Windows' default when that device can't be opened), and its notification registrations drop `OnDefaultDeviceChanged(eRender)` (else SDL would follow Windows' new default). Log: `audio: on (...)`, then `audio: default output -> <id>`. |
| `HOD_INSTANCE` / `instance` | 1-6 | rexruntime's `CreateWindowExW` / `SetWindowTextW` slots: top-level window titles end with " - Instance n". |
| `HOD_INSTANCE_DIR` (variable only) | a folder holding the instance's `harmonyrecomp.toml` | The settings file `<exe folder>\harmonyrecomp.toml` is read and written as `<folder>\harmonyrecomp.toml` (msvcp140 `std::_Fiopen`, wide and narrow, in the exe's and rexruntime's import slots; rexruntime's is chained after the redirects' hook), and the proxy log goes to `<folder>\hodproxy.log`. Why: the runtime loads the settings file AFTER the command line and the `REX_*` variables (`rex_app.cpp`), so a value in it beats a per-instance option, and the game's settings menu writes every changed value back into it. |

All fail closed (a bad value or a slot that can't be found or written logs `<name>: off (why)` and changes nothing),
add no imports (the originals are called through the slots' own values and the COM vtables), and keep the proxy's
TLS at the CRT's 8 bytes. Offline: `test_gameport.cpp` (79: sockets, pads, copy.txt) and `test_instance.cpp` (56:
this PC's real MMDeviceEnumerator through the wrapper, a real `std::ifstream` / `ofstream` redirect, real window
titles).

### 5.4 A two-copy setup on one PC

1. Two game copies (never the install), each with its own `harmonyrecomp.toml`: `netplay_enabled = true`,
   `netplay_server = "127.0.0.1:47660"`, its own `netplay_name` (the XUID hashes name and host name) and
   `netplay_port` (47658, 47659), its own `user_data_root`, `input_backend = "xinput"`.
2. Copy 2 (and up): `game_port 0` in `hodmods\copy.txt` (or `HOD_GAME_PORT=0`). Every copy: `pad <n>`.
3. A local room server (`server/hrnp_server.py`), then both copies; copy 1 hosts, copy 2 joins by room code
   (F6 > Online).

### 5.5 Game checks (done 2026-12-05, lock slot 28: G1-G3 PASS, and G4: six instances in one room and one stage at 59-60 FPS each; `game-test-results.md`)

G1: two copies on the host as in 5.4 with two ViGEm pads; both `hodproxy.log` files show `pad: on`, copy 2's
`gameport: ... bound as <port>`; copy 2 joins copy 1's room; one action in the room (copy 2's player moves, seen in
copy 1's window); each pad drives only its own copy.
G2 (audio): copy 1 on output device A, copy 2 on device B (`audio_device`); each log shows `audio: default output ->`
its id; each device's peak meter (`IAudioMeterInformation`, as the sound tests read it) moves while its own copy
plays and stays still while only the other copy makes sound (mute one copy's window at a time with F-key or pause).
G3 (Mod Loader): Play, then Start Instance 2 from the arrow; the second window's title ends with "Instance 2", its
log and saves are in `loader_data\instances\2`; the player's `harmonyrecomp.toml` is unchanged after both close.

### 5.6 The Mod Loader: Play's Start Instance 2-6 (`tools/modloader/instances.py`, `static/instances.js`)

- **Play** is a split button: Play itself is instance 1, as before; the arrow opens "Start Instance 2" to "6"
  (an online room holds 6). An instance needs a running Play from this Mod Loader: it starts the same program with
  the same game-mod variables (`_LAST_START`), so it runs the same mods.
- **Settings > Instances:** an output device for each of 1-6 ("Default" = Windows' own; the list is the registry's
  `MMDevices\Audio\Render` active endpoints, no COM in Python) and "Each instance plays with its own pad".
  Stored in `loader_data\instances.json`.
- **What each instance n (2-6) gets** (`loader_data\instances\<n>\`):
  - its **settings file** (the player's `harmonyrecomp.toml` with: `netplay_enabled = true`, `netplay_name` =
    "<player's name> n" cut to 15 characters, so its own online XUID; `netplay_port` 47661+n; `fullscreen = false`;
    `log_file` in the folder; `input_backend = "xinput"` with own pads, for every instance), written before each start
    (`HOD_INSTANCE_DIR`);
  - its **saves**: `--user_data_root=<folder>\user`, with `0000000000000000` (the DLC and the installed chapters) a
    junction to the player's content folder and the profile folders copied once from the player's (same unlocks;
    later starts keep the instance's own). Two instances never share a save or its lock;
  - `HOD_INSTANCE=n` (title " - Instance n"), `HOD_GAME_PORT=0`, `HOD_PAD=n` (own pads: instances 1-3 `n`, instances 4-6 all `4f`, pad 4 for the window in front), `HOD_AUDIO_DEVICE` (its
    device); its **logs** (`harmonyrecomp.log`, `hodproxy.log`) in the folder.
- **Instance 1 (Play)** is unchanged unless set: a device for 1 adds `HOD_AUDIO_DEVICE`; own pads add `HOD_PAD=1` and
  `--input_backend=xinput` (only when the player's settings file has no `input_backend` line: a line there beats the
  command line). Instance 1 hosts, so it needs online play on (the message says so when it is off).
- **Found in the game (2026-12-05):** XInput has 4 pads (hence 4-6 on `4f`); three players joining within 30 ms crashed a member's game (base game, the XSessionJoin thread, guest sub_827A51D0): join one at a time; a client given the room server's virtual address 10.66.0.10 was refused by every non-host member (restarted, at .13, it joined): the room server or online layer, not the proxy.
- **Known limits (v1):** mod save data (behaviour stores) stays read-only in instances 2-6 (its root is the player's
  content folder: `bh_store.h` checks it, fail-closed); files the proxy writes into `<exe>\hodmods` for mods
  (`characters.json`, the roster) are shared; Settings changes made inside an instance's window last until that
  instance's next start (its file is written again from the player's); the Steam tunnel's LAN mode can't reach an
  instance (its game port moved). Mods that need the Mod Loader live while stages load act on instance 1 only.

### 5.7 Why members drop a joiner right after joining it (offline analysis, 2026-12-05; not game-tested)

Data: the G4 run's room J29G2X (instance logs, host `game_mi/logs/harmonyrecomp_002.log`, `run_mi/hrnp.log`); first
pass in `work/online_addr_1205/FINDINGS.md`.

- **The guest code (base game).** The "add remote players" routine sub_82787D30 calls XSessionJoinRemote
  (sub_82752280), then sub_82784A58. If that fails, it calls XSessionLeaveRemote (sub_827523D8) for the same players
  (loc_82788420), in the same millisecond. sub_82784A58 looks up the player's connection handle (player +100) in the
  game's connection table (sub_8278E710 -> sub_82794EF0 -> sub_82792458). It fails with 0x807A1009 when the handle
  isn't in the table any more, or its slot is marked -1. That handle is the connection that the "add player"
  message (type 169, handler sub_82789088, handle at message +16) **arrived on** (stored at +100 in sub_82787D30).
  So the drop means one thing: the connection to that peer was closed or replaced between receiving the message
  and processing it. Both sides do it: the joiner drops the members, and the members drop the joiner. The joiner's
  link to the host survives.
- **The trigger is the one-PC setup, not Wrexxial's online layer or our proxy.** On one PC the search's LAN
  broadcast reaches the host's lobby (`lobby::SearchTargets`: broadcast to `netplay_remote_port` 47658, plus the
  virtual peers), and the LAN reply wins. So the session's host address is the PC's real IP, and every game packet
  goes over real UDP to `192.168.50.113:<that copy's moved port>`. In room 1, instance 2 even found the host at the
  Hyper-V switch address 172.18.80.1. All six copies then share **one IP**. Any XNADDR the game builds from a
  packet's source address (`XNetInAddrToXnAddr` -> `FillXnAddr(ip)`) is byte-identical for every copy. Only the
  port tells them apart, and the game's peer identity (XNADDR, machine id, one console per IP) was never designed
  for that. Each copy's own XNADDR is meanwhile its virtual address (10.66.0.x). So the addressing is mixed: the
  host is known by its LAN address, the members by their virtual addresses, and packets go by LAN IP and port.
  Two side effects point to peers being mixed up: 30 s after each failed join, the host also dropped one *other*
  member (3, then 2), as if that member's link to the host had been hit.
- **Not explained:** why only the instance-4 process at 10.66.0.10 failed (twice, as 4th and 6th player, against
  members that were fresh each time). The same XUID at .13 and a new port was accepted. Ports and join timing show
  no pattern. Nothing on the path reads the address itself (FINDINGS.md). Settling this needs a logged repro.
- **Workaround now:** restart the dropped instance and rejoin (it worked each time: 4, 3, 2). Join one at a time.
- **Settings fix to test (a game check with the lock; not applied):** in `tools/modloader/instances.py`
  `instance_toml`, give instances 2-6 `netplay_remote_port = 47662`, a port no copy's lobby listens on. Their LAN
  broadcast then misses the host. The search is answered only over the virtual network (`{vip, kDefaultPort}`),
  so the host's XNADDR is its virtual address and all game traffic goes through the online layer, one 10.66.0.x
  address per copy. That is the same as separate PCs, which is Wrexxial's tested path. It changes nothing in the
  exe or the install, and the player's own toml stays untouched. Check: six instances join one room 3 times;
  members log no `XSessionLeave remote` right after `XSessionJoin remote`; host and members show no
  `game traffic: first packet to 192.168.50.113` (traffic is virtual). Risk: QoS and search depend only on the
  virtual path. If the search finds nothing, revert.
- **Tested (slot 29d, 2026-12-05):** this was game-tested through game_mi's toml (`netplay_remote_port = 47699`):
  0 of 10 joins dropped, against 3 of 13 with the LAN search (`game-test-results.md`). No address pattern: run A
  dropped a player at 10.66.0.3. The harness now sets it at every start (`mictl.SEARCH_PORT`). The Mod Loader's
  `instance_toml` sets it for instances 2-6 (`SEARCH_PORTS`, 47662). Game-checked from Start Instance in GT-2d (2026-12-05 17:14): instance tomls 47662, the player's toml untouched, 5 of 5 joins on the first try, 0 drops, every join to host 10.66.0.1.

## Not verified

- Every in-game claim above. No game was launched.
- The strings in the loaded game image.
- The camera and HUD code.
- What `sub_82655E68` really checks.
- Whether the player's +2380 is "controllable" or something else.
- The PS3 details marked "not confirmed" in section 1.
