# The Sea Demon (`sedm`): what "Only my AI" (mode 2) needs (read 2026-12-08)

Offline read for T-em-ai-exe-replace-more (TU2 image, `tools/ppc.py`). [seen] unless marked [inferred] or [not read].
Its own AI: sedm.md. Mode 2 replaces its think (vt+0x70); the activation (vt+0x68), vt+0x6C and the touch box vt+0x9C
still run, and its own think runs while it dies. Same layout as the Thunder Demon: thdm_MODE2.md has the think's
order and the build; this note gives the Sea Demon's addresses and differences.

## Vtable 0x821E4E30

vt+0x8 0x8234D390 setup (0x8234D5A0, sedm.md's "activation", is in it: the hover time +0xF3D0 = 3.0, 1.5 on Hard),
**vt+0x68 0x8234D5F0 activation**, vt+0x24 0x8234E5B8 its own draw hook (draws +260[0] and the part; frdm / thdm
share 0x8231D0E8), vt+0x4C 0x82360488 placement (shared: +0xF3A4 = (r4 != 0)), vt+0x6C 0x8234D9F0, vt+0x70 0x8234E1B0
think, vt+0x9C 0x8234E800 touch box, vt+0x84 0x825F4170 (a shared do-nothing stub), vt+0x88 0x8235FDF8 (shared).

## The part

`j_sedm.jnt2`, 0xE0 bytes, made by the setup (0x8234D3C8, stored 0x8234D3E0), freed by the destructor 0x8234D230;
visible byte part+0x14 = 1 from its constructor; animation requests as the Thunder Demon's. Its draw hook draws both
+260[0] and the part.

## After the activation alone

- (needs part != 0) +260[0] anim 0 (loop 1) at 0x8234D660, +244[0] hidden always (0x8234D72C), part and +260[0]
  placed once (0x8234D774..0x8234D868).
- Placement byte +0xF3A4 set: +260[0] hidden and part+0x14 = 0 (0x8234D74C..0x8234D770); nothing in mode 2 shows them.
- No alpha, collision (kNoCollision), gravity or timers. The part keeps its loaded pose: its anim-0 request is applied
  only by `sub_823CEEA0`.

## Its think 0x8234E1B0

As the Thunder Demon's: placement 0x8234E2E4..0x8234E418, `sub_82360348` (the shared touch latch +0xF3E9) at
0x8234E420, the handler +0xF430, `sub_823CEEA0(part, dt)` at 0x8234E440 (only here).

## Animations

+260[0] (loop 1, force 0): anim 0 at 0x8234D660 (activation) and 0x8234F878 (hover), anim 1 at 0x82350190 (dive) and
0x82350CC0 (death). Part: 0 hover, 1 climb, 2 strike, 3 wind-up, 4 dive, 6 death, 7-9 the strike's steps (frdm's but
6). The constructor's request (0, 0, 2, 1) at 0x8234D514; wait entry (0, 0, 2, 0) at 0x8234F348.

Part requests (read 2026-12-09), written as the Thunder Demon's (entry only, +0x70 = 0, +0x78 = 0, +0x10 |= 4,
+0x48 &= ~0xE; thdm_MODE2.md has the fields and `sub_823CEEA0`). Handler, anim and +0x74: start 0x8234EFC0 none,
decide 0x8234F170 none, wait A 0x8234F300 0 / 2, wait B 0x8234F460 none, appear 0x8234F568 0 / 2, hover 0x8234F7C0
0 / 2, climb 0x8234FA68 1 / 2, brake 0x8234FD68 none (leaves through 0x823510F8), wind-up 0x8234FEA0 3 / 0, dive
0x82350100 4 / 0, close in 0x823503F0 2 / 2, strike steps 0x82350688 7 / 0, 0x823507E8 8 / 2, 0x82350958 9 / 0,
0x82350AC0 10 / 0, death 0x82350C18 6 / 2 (entered by vt+0x58 0x8234E7A0 unless already in a death handler), second
death stage 0x82350EC0 6 / 2 (sets the draw flag +0xF468 at 0x82350FC0: the death fade).

## Draw

vt+0x24 0x8234E5B8: the Thunder Demon's draw (thdm_MODE2.md "Draw path") with its flag byte at +0xF468: +260[0]
(while its byte +0xC is set) then the part (while part+0x14 != 0); both on screen.

## Touch damage

vt+0x9C 0x8234E800: returns unless the part is loaded, no sprite is loading, not dying and not in wait 0x8234F460; the
body box (part+0x3C, `sub_823C4C40`) every frame; the joints' attack points only while +0xF3E9 (the shared latch
`sub_82360348`, thdm_MODE2.md: armed when its body box touches a player's shape). **No touch damage in mode 2**
[inferred: +0xF3E9 zero from the constructor, and only the latch writes it].

## vt+0x6C 0x8234D9F0

+0xF45C builds its 0x150C strike body (`sub_82503558`, handle +0xF458), +0xF45D launches it at the target +0xF3E0;
both set only by its strike handlers 0x82350834 / 0x823509A0. Its tail turns a hit (+0xF400) into handler 0x8234F170
and hit-pause values. Harmless in mode 2. Its strike as attack own needs +0xF3E0, which only its wait handlers set
(each frame from +0x2C): a mode-2 entry must write it, as the imp's does +0xF448.

## Its own appear

Start 0x8234EFC0: part+0x38 = 5, vt+0xB0(5), +0xF3B8 = the room; wait 0x8234F460 (+0xF3A4 set, hidden) or 0x8234F300
(shows part and body). Decide 0x8234F170 waits (1 - +0xF3FC) s, then appear 0x8234F568 (+0xF3A4 and +0xF3E8 == 0):
sound 215, part and body shown, alpha = timer * 0.5 * 255 over 2 s on +260[0] and 15 joint colours, then hover.

## Blockers and build

As thdm_MODE2.md's build plan (dm_sync, part requests for `anim N`, the hidden start's part show), with its own
addresses: think 0x8234E1B0, its calls at 0x8234E420 / 0x8234E440, placement constants 0x829210F8 (0, -40) and
0x829210E8 (0, -5) (the same values). One dm_sync covers frdm, thdm and sedm. Differences to carry: its own draw hook
(same code, flag +0xF468) and touch box, its strike body 0x150C (frdm 0x19C via 0x824CA6A0). Not read: 0x823510F8,
vt+0xBC 0x82351848, the start values of +0xF3E8 / +0xF3E4.
