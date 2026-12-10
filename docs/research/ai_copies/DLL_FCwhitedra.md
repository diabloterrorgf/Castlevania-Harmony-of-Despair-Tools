# R. Skele-Dragon (`DLL_FCwhitedra`), its own AI decoded (2026-11-29)

Image base 0x88600000. [seen] unless marked; from the existing decoding, rechecked at the addresses below. Used by
`tools/hodlib/ai_originals/dlc_DLL_FCwhitedra.json`.

## States (think 0x88611B38, +17600)
- Hit flag +17618 (OnDamaged), death flag +17619.
- Sight 0x88612240: +545 == +544 (same room), +17612 (side) * dx > 0 (in front), |dx| < 208, |dy| < 176.
- **0 idle**: sight or hit -> 1.
- **1 extend** 0x88611CA0: neck reach +17632 = side * 44 * t / 1.0 (/ 0.5 when `vt+0x40`, s16, Hard).
- **2 attack** 0x88611DA8: a head target dy + RandFloat(-48, -16) every 0.5 s (0.3), head +17636 moves 50 px/s
  (100); a shot on head frame 1 every second cycle (+17772; every cycle on Hard); 5 s without sight (+17776) -> 3.
- **3 sway** 0x88611FE0: random heights around its own; sight or hit -> 2.
- **4 dying** 0x88612150: its own (the neck pieces' death pictures).
- Shot 0x886127A0: ShotReq type 8 id 23 ("fireball") via PushEffect 0x88613C70, direction player - mouth, no
  speed; Hard adds +-0.5236 rad (three requests). dllshotFCfireball ignores the direction.
- **Copy (2026-12-08):** the fireballs follow its mouth (head part 0 = anim part): frame 0 re-arms (+17768), frame 1
  while armed fires on every second opening (+17772), every one on Hard; no facing gate, as the original. Live check
  owed (C-em-ai-hitbox-dlc).

## Sounds
None of its own.

## Shot start point (2026-12-07, Reserve 156)

Read in the retail module (`hodxex.exe` flat image, capstone); "X ahead, Y down" as the Enemy Maker's `shoot ... from X, Y` (side = its facing, +1 right). The copy preset uses it.

- Shot 0x886127A0: its mouth, (x + neck +17632 + side * 4, y + head +17636 + 4) (0x88601CF0 = 4). The neck
  reaches side * 44 (state 1), so 48 px ahead at full reach. The head eases at 50 px/s (100 Hard) toward
  target +17764 = (the target point +0x9C y - its y) + RandFloat(-48, -16) (0x88611E58): it follows the
  player's height. The preset uses `from 48, -28` (a player level with it); `from` takes numbers only.
