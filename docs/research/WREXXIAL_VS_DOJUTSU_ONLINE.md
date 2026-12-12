# Wrexxial vs Dojutsu: online play and "runs better" (research, 2026-12-12)

**Summary.** Neither recomp changes HoD's own netcode. Both keep the game's peer-to-peer state sync, so Dojutsu's edge is not a better netcode model.
It comes from the layers around it: a newer SDK with many audio, thread and clock fixes, a transport where the game socket talks straight to the peer, and internet play that worked out of the box 13 days before Wrexxial had any.
Wrexxial v0.6.0 has one proven session-killing bug (a server re-address drops running sessions, issue #28), one relay server in Germany, and a 2 ms extra receive hop.
A Steam-only transport would remove most of the transport gap by itself. The SDK gap is a separate matter. Rollback is not what makes Dojutsu feel better.

## 1. Sources and method

- **Wrexxial:** `recomps/wrexxial/HarmonyRecomp` at v0.6.0. Its SDK pin (`sdk-pin.txt`, commit `1bd0a6a` in a third-party fork of rexglue-sdk) has the file tree of upstream v0.8.0 (`0024b38`, 2026-05-16) plus one CI-file fix. That is 143 upstream commits behind v0.10.0. On top: 34 "SDK change" patches in `scripts/build.py`.
- **Dojutsu:** public repo `github.com/Dojutsu/Harmony-of-Despair` (no license file). Game code is on `master`. All online code lives in its SDK branch `rexglue-sdk/windows-private-lan` at `badc151`, the commit its Windows release workflow pins (`.github/workflows/build-release.yml:63-67`). That branch is upstream ReXGlue v0.10.0 (2026-08-21) plus 202 Dojutsu commits. One release so far: v2026.10.18 (Windows, Linux, macOS, Android, iOS).
- Read only: cloned into the session scratchpad. Nothing was built or run.
- Community reports come from Wrexxial's GitHub issues. No direct Dojutsu-vs-Wrexxial comparison was found on the web, so "people say" stays hearsay.
- **PROVEN** = seen in code, a commit or a log. **LIKELY** = inferred, not measured. **UNKNOWN** = needs a test.
- Dojutsu paths are in its SDK branch unless marked `repo:`. Wrexxial paths are in `HarmonyRecomp/` unless marked `SDK:`.

## 2. What is the same in both

- HoD's netcode is untouched. Each peer still simulates its own player and sends its own state packets (about 42 packets/s per peer in the issue #28 log).
- Neither adds prediction, interpolation, jitter buffers, lockstep or rollback. Neither changes the send rate or the packet contents.
- Both replace the 360 network layer at the import level (NetDll Winsock, XNet, XNetQos, XSession) and move the game's port 1000 to a host UDP port.
- Same renderer path (D3D12 on Windows, Vulkan on Linux), clang, `-ffp-model=strict`, the same guest vblank thread (a 1 ms sleep loop), and SDL input by default.
- So "runs better" must come from transport, timing and runtime fixes.

## 3. Side by side

| Area | Wrexxial v0.6.0 | Dojutsu v2026.10.18 |
|---|---|---|
| SDK base | ReXGlue v0.8.0 (2026-05-16) + 34 patches | ReXGlue v0.10.0 (2026-08-21) + 202 commits |
| Install | The player's PC compiles the game: 10-30 min (README:39), about 30 min on a Steam Deck (README:54). Online is off by default | Prebuilt binaries. The launcher turns online on (repo: `Setup-Harmony.ps1:399-424`) |
| Internet play since | v0.5.0, 2026-10-31. Before that only LAN or a virtual LAN: Radmin, ZeroTier, Tailscale (README of v0.4.2, lines 29 and 135-141) | First release, 2026-10-18 |
| Lobby | Own UDP server `server/hrnp_server.py` (Python, one thread) at 87.106.10.23 (`src/netplay/netplay.cpp:41`). Geo-IP: Karlsruhe, DE | HTTPS directory `hod.dojutsu.net` (repo: `docs/MASTER_SERVER.md`). Geo-IP: New Jersey, US. The directory never carries gameplay |
| Addresses | The server hands each client a virtual IP 10.66.x.y. The game's own IP is pinned once at start (`netplay.cpp:200-201`) | The directory assigns logical addresses per player pair (240.x.x.x, 45 s lease; repo: `tools/master_server/gameplay.py`) |
| Socket model | One online socket of its own. Game sockets get a virtual inbox (`gamesock.cpp:457-474`) | The game's own UDP socket is the network socket (`src/system/xsocket.cpp`: `SendTo` 1149-1281, `RecvFromNative` 778-978) |
| NAT traversal | The server introduces peers. Punch every 200 ms for 6 s, to public then local addresses (`online.cpp:34-35, 223-230`) | Rendezvous on UDP 30740. Punch every 100 ms from the real gameplay socket (`src/system/xam/nat_probe.cpp:886`). Same-house LAN route (commit bf1963a) |
| Relay | Through the lobby server from the first packet until a punch answer arrives (`online.cpp:206-216`). After 6 s without one, the pair stays relayed until the server introduces it again (`online.cpp:413`) | Only after 400 ms (gameplay links) or 1 s without an answer (`nat_probe.cpp:51-57, 876-882`). Once relayed it stays relayed, and a late direct packet is answered through the relay so both sides use it (`nat_probe.cpp:312, 1063-1078`) |
| Direct path lost later | Never re-checked and never moved back to the relay (`online.cpp:289-294`) | Not re-checked either. Only a new peer endpoint from the rendezvous server clears the link, and then the relay can take over (`nat_probe.cpp:419-424, 1040`) |
| Encryption | None | Every gameplay datagram is sealed per pair (`xsocket.cpp:154-178`; repo: `docs/PROTECTED_LAN.md`) |
| Receive path | Online thread -> inbox -> pump thread that waits in a 2 ms `select` on the native sockets (`gamesock.cpp:407-448`) | Pump thread polls the game socket every 1 ms (`src/kernel/xam/xam_net.cpp:499-524`) |
| Send path | Game thread -> `online::Send`: mutex, header, `sendto` (`online.cpp:577-590`) | Game thread -> seal -> `sendto` (`xsocket.cpp:1149-1281`) |
| QoS answer | A real probe per session, up to 900 ms each, one after another. No answer = "not contacted". 10 Mbit/s (`hooks.cpp:366-400`, `lobby.cpp:631-660`) | No probe. Every target "contacted", RTT 1 ms, 100 Mbit/s (`xam_net.cpp:1534-1570`) |
| Frame rate online | Menu offers 30/60/90/120/144/unlocked, online too (`graphics_menu.cpp:303-335`) | Fixed 60, no menu |
| Timer resolution | `timeBeginPeriod(1)` since v0.3.4 (`game_fixes.cpp:78-82`). Before that 15.6 ms, because its SDK turns SDL's 1 ms off (SDK: `src/audio/sdl/sdl_audio_driver.cpp:40`) | SDL3 sets 1 ms (upstream 1f23f2a) since the first release |

## 4. Why Dojutsu can feel better

Ranked by how much a player would notice.

### 4.1 Running sessions drop when the server re-addresses a player (PROVEN, Wrexxial only)

- The game's own IP is read once and pinned (`netplay.cpp:200-201`).
- When the server restarts, or hears no HELLO for 45 s (`hrnp_server.py:49`), it hands out a new virtual IP (`hrnp_server.py:258-277`). The client takes it silently (`online.cpp:341-354`).
- Our packets now carry the new address. The peers and both games still know the old one, so the packets no longer match a player.
- Issue #28's log shows exactly this: a new address mid-session (10.66.11.84 -> .90), both games leave the session 5 s later, the peer is "lost" after 20 s.
- Dojutsu: the directory only sets up pair links, and gameplay runs on the real sockets. Whether a link survives a directory outage is UNKNOWN (the 45 s leases are renewed through the directory).

### 4.2 Relay detours (PROVEN design, LIKELY impact)

- Wrexxial sends all game packets through one Python process in Karlsruhe until the punch succeeds. Pairs that never punch through (strict NAT, CGNAT, mobile data) stay there for the session.
- For two players in North America that adds a transatlantic round trip to every packet: LIKELY +100-200 ms RTT. For players in Europe the German relay is the closer one.
- The server is one Python thread with per-packet set checks (`hrnp_server.py:334-349, 372-398`). Fine for a few rooms. LIKELY queues under load; not measured.
- Dojutsu punches twice as often, from the game's own socket, and goes to its relay only when a link is still unanswered after 400 ms. Its directory sits in New Jersey. The relay host is the rendezvous server the directory names, presumably the same machine.
- In both recomps a pair that ends up relayed stays relayed. Neither moves a dead direct path back to the relay.
- Geo-IP locations are approximate.

### 4.3 Older SDK: audio, thread and clock fixes missing (PROVEN diff, LIKELY impact)

Wrexxial's SDK is upstream v0.8.0, so it predates these later upstream fixes, and none is among its 34 patches. Dojutsu has all of them. (Between v0.8.0 and 2026-06-25 upstream mostly added features: achievements, SDL3 windowing, the GPU plugin.)

| Upstream commit | Fix | What a player may notice |
|---|---|---|
| e2c377d | Decode kicked XMA contexts inline. The old wait "stalls the realtime audio thread 50-100ms" (commit comment). The old code is still in Wrexxial's SDK (`src/audio/xma_decoder.cpp:296-304`) | Audio hitches in busy scenes |
| b75556a, 819e384, 598ac5f, a1d9d5a | XMA loop wraps emitted garbage or silenced the last 192 samples; MDCT tail; ffmpeg flush | Clicks and glitches in looping music and sounds |
| 1a70e55, b13dee4 | APCs keep guest registers; cr2-cr4 and fpscr are saved | Rare crashes after async I/O |
| c1cc177 | GPU page-valid flags coherent at frame end | Rare stale textures |
| 99c08d1 | Cheaper file opens | Shorter stage loads |
| 6c9acf2 | Lost wakeup at thread start (POSIX only) | Rare hangs on Linux and Steam Deck |

Dojutsu's own commits add more timing work: the guest clock keeps fractional ticks and rejects stale samples (6edf857), absolute wait deadlines (3f9eeb9, 1e040c1), fractional POSIX sleeps (0e4321e, 089d156), atomic vblank and swap counters (45bfc0c).

Wrexxial's guest clock still has both clock problems (SDK: `src/core/clock.cpp:66-88`):
- The host time is sampled before the lock. A stale sample moves the anchor back, and the next update counts that time twice. The guest clock jumps ahead a little.
- On Linux the host clock runs at 1 GHz (ratio 1/20). Every update drops the remainder, so the guest clock runs slow. On Windows the ratio is exactly 5:1 and nothing is lost.
- LIKELY small on Windows, LIKELY noticeable on Linux and Steam Deck. The size is UNKNOWN.

### 4.4 First impressions: Dojutsu was ready first (PROVEN timeline)

- 2026-10-18: Dojutsu release with invite codes, NAT traversal and relay. Its notes say online works between all versions, mobile data included.
- 2026-10-28: Wrexxial v0.2.0-beta. Internet play needed a virtual LAN until v0.5.0 (2026-10-31).
- v0.2.0 to v0.3.3 had no 1 ms timer. Vblanks came in bursts and many PCs ran at 30 FPS with input lag; RivaTuner hid it (commit a7abb58, issue #11). Fixed in v0.3.4 (2026-10-29).
- Online crash sources were fixed later: stale dispatcher handles (SDK change 6) and a thunk pool that ran out after about 16,000 module lookups in co-op (SDK change 27).
- Comparisons from that window would rightly say Dojutsu runs better. Most of these points are fixed in v0.6.0.

### 4.5 Session search and QoS (PROVEN code, LIKELY effect)

- A Wrexxial search lists rooms (700 ms), joins up to 6 of them (700 ms each), searches the LAN (1 s) (`netplay.cpp:255-267`, `sessions.cpp:577-584`), then probes each session for QoS, up to 900 ms each, one after another (`hooks.cpp:366-400`). A full search can take several seconds.
- A session whose probe gets no answer is reported "not contacted". The game may treat it as unjoinable.
- Probes made before the punch completes measure the relay path, so the game's quality bars may show the slow path.
- Dojutsu answers QoS at once with perfect numbers. Whether the game uses the RTT beyond the bars is UNKNOWN.

### 4.6 Extra receive hop (PROVEN, small)

- In Wrexxial an online packet lands in an inbox. If the game waits on an overlapped receive, the pump thread sees the packet only after its 2 ms `select` on the empty native sockets ends (`gamesock.cpp:443`). The wake-up call does not interrupt that `select` (`gamesock.cpp:473`).
- So up to about 2 ms extra per packet. Dojutsu's 1 ms poll costs up to about 1 ms. Both are far below one frame (16.7 ms).
- Not a main cause.

### 4.7 Mixed frame rates online (PROVEN option, LIKELY risk)

- Wrexxial lets each player pick 30 to 144 FPS or unlocked, also online. The game measures time itself, but some logic counts frames (`src/framerate_fixes.cpp`). The menu tooltip admits a few enemies still act faster above 60.
- Whether HoD sends more packets at higher rates, and how peers at different rates agree on enemy timing, is UNKNOWN and untested.
- With Dojutsu everyone runs at 60.

### 4.8 Input feel (PROVEN design, LIKELY small)

- Wrexxial SDK change 24 (`scripts/build.py:1849`) queues every button or direction change and hands the game one per read (at most 8 entries, at most 100 ms old). No input is lost, but during fast input the newest press can arrive a few frames late.
- Dojutsu hands the game the latest state. A quick diagonal can be lost (the bug change 24 fixed), but presses feel snappier.

### 4.9 Community reports (hearsay)

- #11 (v0.3.x): 30 FPS and input lag. Fixed in v0.3.4.
- #16: a driver FPS cap plus G-SYNC halved the frame rate.
- #25 (v0.6.0): unlocked frame rate around 100 FPS with the GPU at 100% at times; the reporter finds the recomp "unnecessarily heavy".
- #28 (v0.6.0): the session drop of 4.1.
- #30: two instances on one PC fight over UDP 49000.
- #5: relay and punching "worked perfectly first try" for that reporter.

## 5. Where Wrexxial is ahead, or Dojutsu is risky

- **Thunk leak:** Dojutsu's SDK still hands out a new thunk on every `XexGetProcedureAddress` by ordinal (`src/system/user_module.cpp:239-251`, `src/system/function_dispatcher.cpp:415-446`). Wrexxial found that HoD does this on every use of a shot or enemy module, and co-op crashed after about 16,000 lookups (SDK change 27, `scripts/build.py:2102`). LIKELY a latent crash in long Dojutsu co-op sessions. Keep change 27 in the fork.
- **UI repaint:** Dojutsu repaints the UI nonstop while any ImGui dialog exists (`src/ui/imgui_drawer.cpp:456-460`). Wrexxial SDK change 23 fixed this; before it, an FPS counter alone dropped slow GPUs to about 15 FPS.
- **QoS:** Dojutsu's numbers are made up (1 ms, 100 Mbit/s).
- **Europe:** pairs that need a relay get a closer one with Wrexxial (Germany) than with Dojutsu (US).
- **License:** Dojutsu has no license file. We may learn from its design but must not copy its code. Upstream ReXGlue commits are under the SDK's own license and can be cherry-picked.

## 6. Unknowns

- How the game uses the QoS RTT and bandwidth: only for the quality bars, or also for host choice or send rate.
- The game's packet rate at 120 FPS compared with 60 FPS.
- The real size of the guest clock drift on Linux in Wrexxial's SDK.
- Whether Dojutsu's thunk leak triggers in practice.
- Whether a Dojutsu session survives a directory outage.
