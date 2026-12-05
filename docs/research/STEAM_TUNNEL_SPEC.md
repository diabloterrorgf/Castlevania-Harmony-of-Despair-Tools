# Steam tunnel for online co-op: spec

Status (2026-11-29): v1 built in the Mod Loader (Online button; `tools/modloader/steamtunnel.py`, `steamapi.py`),
App ID 480; real Steam smoke test passed (lobby create, data, leave); not yet run with the game. The user chose this route. Background and the code facts it rests on:
`docs/research/NETPLAY_WREXXIAL_VS_DOJUTSU.md`.

## 1. Goal

Wrexxial v0.6.0 players join each other by **room code** (and later by Steam friends list). Nobody shares or sees an
IP address. The game, its runtime, the proxy and the exe are not changed. Everything runs in the Mod Loader.

The traffic goes through **Valve's Steam Datagram Relay (SDR)** with ICE turned off (relay only). That is what hides
the IPs. The user accepted Valve's relays for this.

## 2. How it works

v0.6.0 already has a serverless LAN/VPN mode (`netplay_server = ""`). The Mod Loader turns it into a "LAN" over
Steam:

- **Stand-in addresses.** Every copy of the game in the room gets one: `127.66.0.N`, N = 1..6 (a "slot"), handed
  out by the lobby owner. One Steam account has one slot for its Play (instance 1) and one more for each Start
  Instance 2-6 copy it runs in the room (section 8). All of 127.0.0.0/8 is loopback on Windows.
- **Settings.** Before launch, the Mod Loader writes into `harmonyrecomp.toml`:
  - `netplay_enabled = true`
  - `netplay_server = ""`
  - `netplay_ip = "127.66.0.<own N>"` (pinned, so `NoteRemoteHost` never switches it; `src/netplay/netplay.cpp:118`, `:280`)
  - `netplay_peers` = every other player's stand-in address.
- **Bridge sockets.** A bridge (Python, in the Mod Loader) binds UDP `127.66.0.<N>:47658` (lobby) and
  `127.66.0.<N>:49000` (game) for **every other** player N.
- **Outgoing.** When the local game sends to `127.66.0.N:<port>`, the packet lands on the bridge socket for N. The
  bridge sends it over Steam to player N, tagged with the port.
- **Incoming.** A packet from player M with port P is sent by the bridge to the local game at `127.0.0.1:P`, from its
  socket `127.66.0.M:P`. The game then sees the source `127.66.0.M:P`, which is M's stand-in address. That is what
  the game's search result (`sessions.cpp:215`, `FillXnAddr(f.from.ip)`) and XNet need.

**Tested here (2026-11-29, Python):**
- A socket bound to `127.66.0.2:P` and a game socket bound to `0.0.0.0:P` coexist, in either bind order.
- The game sending to `127.66.0.2:P` reaches the bridge socket, which sees the source `127.0.0.1:P`.
- The bridge sending to `127.0.0.1:P` reaches the game, which sees the source `127.66.0.2:P`.
- The game's own sockets do not set exclusive use, so this matches (`gamesock.cpp:724`; `udp.cpp:219`;
  SO_REUSEADDR only when the game asks).

**Not tested yet:**
- the game process itself with the bridge;
- XNet/QoS over the bridge;
- 3+ players. Players also talk to each other, not only to the host, so the bridge carries every pair.

## 3. Steam parts

- **Library.** `steam_api64.dll` from the official Steamworks SDK (Valve). Already downloaded (SDK 1.65, `steamworks_sdk_165.zip` in the repo root, gitignored),
  and don't commit it unless the SDK license allows it. Call its flat C API through `ctypes`. Callbacks go through
  `SteamAPI_ManualDispatch_*`. No native code of ours (only the proxy is native code in this project).
- **App ID: 480 (Spacewar), decided and in use** (the build and the 2026-11-29 Steam smoke test use it). The
  options were:
  - **480 (Spacewar):** Valve's test app, used by many fan mods. Gray area under Valve's terms, and players show as
    "Playing Spacewar".
  - **Own ID:** a Steamworks partner fee and Valve's approval.
  - Make it one setting (`steam_appid`), written to `steam_appid.txt` next to the bridge.
- **Lobby.**
  - `ISteamMatchmaking::CreateLobby(k_ELobbyTypeInvisible, 6)`. Invisible lobbies are not listed, but anyone with the
    lobby ID can join.
  - **Room code** = the lobby's 64-bit SteamID in Crockford base32 (about 13 characters, shown in groups). The code
    is a lobby ID, not an address.
  - The owner hands out the stand-in addresses as **lobby data** `vip:<steamid> = N` (`SetLobbyData`, owner only).
    Not member data: `SetLobbyMemberData` only sets the caller's own entry.
  - **Only the owner allocates; members only read.** A joiner waits until its `vip:<own steamid>` appears before it
    writes the toml and launches. A new owner after migration keeps the existing entries and allocates only for new
    members.
- **Transport.**
  - `ISteamNetworkingMessages`: `SendMessageToUser` with `k_nSteamNetworkingSend_UnreliableNoNagle | AutoRestartBrokenSession`
    (it was UnreliableNoDelay until 2026-11-29; that flag drops a packet Steam can't send at once:
    `ONLINE_SYNC_AND_DESYNC.md` R9). Port 0 in the packet header is the bridges' own control channel
    (heartbeat, desync fingerprints), never passed to the game.
    on one channel, and `ReceiveMessagesOnChannel`.
  - Accept `SteamNetworkingMessagesSessionRequest_t` only from current lobby members.
  - Set `k_ESteamNetworkingConfig_P2P_Transport_ICE_Enable = 0` globally **before** any session, so SDR is used only
    and peers never learn each other's IP.
- **Packet format:** 1 byte version, 2 bytes port (47658 or 49000), then the game's datagram unchanged.
  - **Sizes and delivery.** Lobby packets (port 47658) go up to 1400 bytes (`lobby.cpp:25`, `kMaxDatagram`): search
    answers carry the DLC list and session ad. Send them with `k_nSteamNetworkingSend_Reliable`, which also fragments
    them. They are request/answer packets, so the delay doesn't matter. Game packets (49000) go unreliable and
    no-Nagle. If one is larger than an unreliable message allows (about 1100-1200 bytes), send it reliable and log it,
    and count the 3 header bytes. Never drop a packet silently for its size.
  - Drop anything from non-members or with an unknown port.
  - Call `ISteamNetworkingUtils::InitRelayNetworkAccess()` at start. Free every received message
    (`SteamAPI_SteamNetworkingMessage_t_Release`). Use the flat-API interface accessors, not C++ vtables.
- **Ping.** `ISteamNetworkingMessages::GetSessionConnectionInfo` gives the ping per player; show it in the Mod Loader.

## 4. Mod Loader flow

1. **Online tab:**
   - Steam status: running and signed in, or not.
   - **Host** button: creates the lobby and shows the code with a copy button.
   - **Join** box: code entry.
   - Player list: name, stand-in address, ping, and "relay" (always, by design).
2. **Launch.** Once the lobby is set:
   - back up the `netplay_*` lines of `harmonyrecomp.toml`, then write the values from section 2;
   - start the bridge;
   - start the game. Use the existing launch path; on Wrexxial that is `play_chapter --launch` / `gamepaths`.
3. **Late joiners.** Someone joining after the game started needs a stand-in address that the running games already
   know: `netplay_peers` is read once at start (`netplay.cpp` Startup).
   - **v1:** write all six possible addresses (`127.66.0.1-6`, minus your own) into `netplay_peers` from the start,
     and bind bridge sockets for each one as soon as that slot gets a member. A search to an empty slot just gets no
     answer.
4. **In the game.** Everyone uses the game's normal Search; the host's team appears and they join as usual. The
   search also broadcasts on the real LAN (`lobby.cpp:471-485`). That never reaches the bridge, but on a shared home
   network it can find real LAN players too.
5. **Game exit / Leave:** stop the bridge, leave the lobby, and restore the backed-up toml lines. Do this on a crash
   of the Mod Loader too, at the next start, if a backup is still there.
   - The backup is kept twice: `loader_data\online_toml_backup.json` and `harmonyrecomp.toml.hodtools-online-backup.json`
     next to the toml (user 2026-12-01: these toml edits are the accepted exception to "never write the install").
     The copy next to the toml restores after a crash even from a new or moved tools folder.
6. **Firewall.** Loopback traffic needs no firewall rule. Note this in the UI, because players often expect one.

## 5. Edge cases to handle

- **Steam not running, or no App ID:** show a clear message; don't touch the toml.
- **Lobby owner leaves:** Steam picks a new owner, and the stand-in addresses must stay the same. Store them in lobby
  data, not only in memory. The game itself migrates its host (`XSessionMigrateHost`).
- **Version mismatch:** the game's own lobby check still hides incompatible teams. Put the game version in the lobby
  data too and warn before launch.
- **Name:** `netplay_name` = the Steam persona name, cut to 15 characters and made unique per lobby (the game needs
  different names).
- **Two copies on one PC:** Start Instance 2-6 copies join the room with slots of their own (section 8; designed
  2026-12-05). Without the Mod Loader's tunnel the game can't: UDP 49000 is fixed (Wrexxial issue #30).

## 6. Testing (needs the user)

1. **Unit tests**, no Steam: encode and decode the code, the packet format, the toml write/restore, and a loopback
   bridge with a fake transport between two local socket sets.
2. **One PC, two Steam accounts:** not possible (one Steam client per PC). Instead, an in-process fake transport
   test with two bridges on different stand-in addresses. **Done in the game on 2026-12-05 with Windows Sandbox** (a second
   Steam client in the sandbox: `work/steam_sandbox/README.md`): PASS (game-test-results.md, "Steam tunnel on one PC
   with Windows Sandbox"). The sandbox game's LAN path must be blocked, or the game's own LAN search joins around the
   tunnel.
3. **Two PCs on different internet connections, with the user and a friend** (game launches only with the user's
   OK): host, join by code, play one chapter. Check the ping and that Search finds the team. Repeat with 3 players if
   possible.

## 7. Open decisions for the user

- ~~App ID 480 vs own ID~~: decided, 480 is used (section 3). An own ID stays possible later through the
  `steam_appid` setting.
- ~~Download of the Steamworks SDK~~: done. Steamworks SDK 1.65 (`steamworks_sdk_165.zip`) is in the repo root,
  gitignored.
- Steam friends invite (later): needs Rich Presence or overlay, which isn't available for the Mod Loader's browser
  UI. Leave it out of v1.

## 8. Several copies on one PC (Start Instance 2-6 in a Steam room)

Status: built 2026-12-05 in the Mod Loader (Reserve 8, for coordinator 14; offline tests in
`test_steamtunnel.py`); not tried in the game yet. In the Online dialog the button is **+ Add a local guest** (the
user's wording, 2026-12-05): it starts the next free instance 2-6 as a guest in the room.

**Goal.** One PC runs Play (instance 1) and Start Instance 2-6 copies (`tools/modloader/instances.py`), and every copy
plays in the same Steam room as the remote players. One Steam account, several slots. Nothing in the proxy or the game
changes: the proxy's per-copy options (`HOD_GAME_PORT`, `HOD_INSTANCE_DIR`; `LOCAL_COOP.md` 5.3) already exist.

### 8.1 Today (checked offline 2026-12-05, FakeTransport)

- `allocate()` gives one slot per member (`vip:<steamid> = N`); the packet header is version 1 + port, no slot.
- The bridge binds `127.66.0.M:47658/49000` for every other slot and delivers every incoming packet to
  `127.0.0.1:47658/49000`: instance 1's ports (even when the player's `netplay_port` is not 47658).
- `instance_toml()` copies the player's file, which holds the tunnel's values while instance 1 plays online: instance 2
  would pin instance 1's own `netplay_ip` and its peer list. Its game socket is on any free port (`HOD_GAME_PORT=0`), and
  in LAN mode peers send game packets to port 49000 (`gamesock.cpp` HostPort, `gameport.h`), so it can't be reached.

### 8.2 Facts the design rests on

- A copy's lobby socket is `0.0.0.0:<netplay_port>` (instance 1: the player's, default 47658; instance n:
  `47661 + n`). Its game socket is `0.0.0.0:49000` for instance 1, and `HOD_GAME_PORT` + 0 for an instance (the
  proxy's game-port option: game port 1000 binds the asked base; `getsockname` still reports 49000, so the game
  believes it is on 49000).
- Every copy sends lobby packets to the peer list's explicit port (47658) and game packets to `<ip>:49000`. Search
  answers are followed back to their source port (`lobby.cpp:418`). Addresses carry no port (`FillXnAddr`). So the
  wire ports stay 47658 and 49000; only the bridge's last step, the delivery to a local copy, uses that copy's real
  ports.
- A packet a copy sends arrives at a bridge socket from `127.x:<the copy's own socket port>`: the source port tells
  which local copy sent it, as long as each copy's lobby and game ports are known and different.
- The game binds one game socket, game port 1000 (every "game socket ... bound to port" line in this repo's game logs,
  54 of them on 2026-12-05, is `49000 (game port 1000)`), and its lobby traffic (search, answers, QoS) all goes
  through the one lobby socket (`lobby.cpp`). So each copy sends from exactly two ports. Should a later build bind
  more game ports, the bridge's "unknown source" count (8.5) shows it.

### 8.3 Slots per copy

- Each Mod Loader in the room sets its own **member data**: `tun = 2` (it speaks this design) and
  `copies = "1,2,4"` (the instance numbers that want a slot; instance 1 always while in the room).
- The owner allocates per (member, instance): members' existing pairs keep their slot, pairs gone free theirs, new
  pairs take the lowest free slot in instance order (6 in all; a pair over six gets none).
- Lobby data: `vips:<steamid> = "1:1,2:3"` (instance:slot) for every member, and still `vip:<steamid> = N` = the slot
  of its instance 1, for older Mod Loaders.
- **Reading** (everyone, `read_table`): instance 1's slot is always `vip:` (a slot two members claim: the first
  member's). A member's extra slots (instances 2-6) come from its `vips:` only when that gives instance 1 the same
  slot as `vip:`, and each extra slot is nobody's `vip:` slot and no other extra's (members in id order). So an
  older owner, which hands out `vip:` slots alone and never touches `vips:`, can never leave a stale extra slot to
  clash with a player: that extra just has no slot. (The design review asked for an owner stamp; this rule covers
  the same case and also lets a version-2 owner hand the room to another version-2 owner without moving any copy.)
- **Allocating** (a version-2 owner, `allocate_copies`): from what it reads; it writes `vip:` and `vips:` for every
  member, and deletes both keys of members who left. An older owner (no `tun`) writes `vip:` only, and copies 2-6 then have no slot: their bridges
  stop delivering to them, and the Online dialog says why (8.7).

### 8.4 Packet format version 2

- Version 2: 1 byte version (2), 2 bytes port, 1 byte source slot, 1 byte target slot, then the datagram (5 header
  bytes; `UNRELIABLE_MAX` counts them).
- Sending: version 2 to a member whose member data has `tun = 2`; version 1 (no slots) to an older one, and only
  between the two members' instance-1 slots (anything else to an older member is dropped and counted: it has no
  idea of more slots).
- Receiving: version 2 is checked (the source slot must be the sending member's, the target one of this PC's
  copies); version 1 means "from the member's instance-1 slot, to my instance 1". The control channel (port 0) stays
  version 1 both ways, so heartbeats, desync fingerprints and the room share work with older Mod Loaders as before.

### 8.5 The bridge

- `set_local({slot: (lobby_port, game_port)})`: this PC's copies (instance 1: its toml's `netplay_port` and 49000;
  instance n: `47661 + n` and its `HOD_GAME_PORT`). `set_peers({slot: member})` as before, now several slots per member.
- Binding: every slot of the room's other members, as today. With two or more local copies, also every local slot
  (copy-to-copy packets on this PC go through the bridge too: a copy sending to `127.66.0.<other copy>:49000` would
  otherwise land on instance 1's `0.0.0.0:49000`). With one local copy, the own slot stays unbound (today's
  behaviour).
- Out (socket `(T, P)` got a datagram from source port `sp`): the source slot S is the local copy whose lobby (P =
  47658) or game (P = 49000) port is `sp`; with one local copy, it is that copy whatever `sp` is (today). Unknown:
  dropped and counted. T local: delivered on this PC from socket `(S, P)` to `127.0.0.1:<T's port for P>`. T remote:
  sent to T's member, version 2 `(P, S, T)` (or version 1, above). The drops for an unknown source port are counted
  apart (`unknown_source` in the bridge's stats, shown with the Online state's bridge numbers).
- In: delivered from socket `(S, P)` to `127.0.0.1:<T's port for P>`. Sockets for every slot of the other members
  are bound already; a source slot not bound yet (a member's new copy) is bound on `set_peers`.

### 8.6 Start Instance 2-6 while in an Online room

- Only while this Mod Loader is in a Steam room and its Play is running online (phase "playing"); otherwise the
  instances meet through the room server as today.
- Start Instance n adds n to `copies`, then waits (up to 10 s, `tick` keeps running) for the owner's slot. No slot
  (room full, older owner, no answer): the start is refused with the reason, and n leaves `copies`.
- The instance's toml (`instance_toml`, then the tunnel's values on top): `netplay_enabled = true`,
  `netplay_server = ""`, `netplay_ip = "127.66.0.<its slot>"`, `netplay_peers` = the other five slots with `:47658`,
  `netplay_remote_port` = the search port, `netplay_name` = the player's drawable name with " n" (`instance_name`),
  `netplay_port = 47661 + n`. Its start: `HOD_GAME_PORT = 49100 + 16 n` (fixed, so the bridge knows where to
  deliver; 49132-49196, spaced so a later build's extra game ports 1001-1015 would not reach the next copy's; outside
  the game socket's 48001-49023 and the lobby and room ports).
- The bridge gets the copy in `set_local` before the copy starts. When the copy's process ends (the Mod Loader
  holds it: `_INSTANCES`), n leaves `copies`; the owner frees its slot and every bridge drops it from its peers. A
  copy started again gets a slot again.
- Copies joining or leaving mid-room: every copy's `netplay_peers` already holds all six addresses (read once at
  start), so only the bridges' tables change, on the next lobby refresh.
- Leaving the room or closing Play: every instance's slot goes with the room. Running instances lose the room (their
  bridge is gone); the Online state says so.
- The room's host leaves while a player plays (it closed its game; game test ST 5, 2026-12-05): with nobody else in
  the room, that player's Mod Loader leaves too and says why (its game plays on alone; the settings go back when it
  closes); with others still there, it says once who holds the room now (the game picks its team's new host itself).
  A player who holds the room itself stays, alone or not, as a host waiting for players does. Local guests count as
  company: a player with a guest running stays. Only a host that was a known other member at launch counts.
- For testers: the Mod Loader's log has `room slots: 127.66.0.1 <name>, 127.66.0.3 <name> (local guest 2), ...` each
  time the table changes, and `/api/online/state` gives it as `slots` ({slot, address, member, name, instance}).

### 8.7 Older Mod Loaders in the room

- A member without `tun = 2` gets only its instance-1 traffic, as today. While one is in the room, Start Instance is
  refused: "<name> has an older Mod Loader: copies on one PC need everyone on this version". One joining while copies
  play: a note in the Online dialog. The copies keep playing while a version-2 member owns the room; if Steam makes
  the older member the owner, copies 2-6 lose their slots (8.3) and the note says so.

### 8.8 The Online state

- One player row per slot: the member's name, " (instance n)" for its copies 2-6, the slot's address, and the
  member's ping and link (shared by its copies).

### 8.9 Tests (offline)

- Allocation: several instances per member, keep / free / lowest free, six in all, `vip:` kept for instance 1,
  an older owner's lobby data read as one slot each; a version-2 owner, then an older owner (new `vip:` slots, stale
  `vips:`), then a version-2 owner again: never two members on one slot.
- Packets: version 2 round trip; version 1 still read; a version-2 packet to an older member never sent.
- Bridges on loopback (FakeTransport): two copies on PC A (instance 1 + instance 2 on their own ports) and one on PC
  B: A1 <-> B, A2 <-> B, A1 <-> A2 (local, through the bridge), each seeing the right source address; a copy whose
  slot leaves stops getting packets.
- Start Instance in a room: the instance toml's values and `HOD_GAME_PORT`; the refusal reasons.
