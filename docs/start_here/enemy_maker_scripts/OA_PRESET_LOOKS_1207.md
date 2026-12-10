# OA presets: what the 2026-12-07 01:38-01:50 live run showed (reserve 71; rows C-em-2, B-em-oa-preset-no-clone)

Run: `em_folded` / `em_folded_b` at 98d1ea3a, proxy `work/ab_rebuild_1207/dxgi.dll` (md5 11e1b85c). The key-moment
shots (`work/hodsense_1206/run/oa_*_play_shots`) fire on hits and deaths only, so the clone is a few pixels at the
floor edge or not visible (Medusa Head and Merman start hidden): they do not show a weave or shot angles.

- Medusa Head: clone module loaded (DLL_eN49D); starts hidden at x 1310 y 600 and crosses x 970-1330 every ~2 s, the
  written-down lane (+-160 around 1150); the stock code (x 0) is gone. Snapshot y stays 600 because the weave is a
  picture offset (`offset 0, sin*48`): the weave needs the user's eyes (or a picture sampler). Shot at t38 shows only the player.
- Merman: x leaves 1150 and then walks (1090-1210) = it left the hidden state, which only the leap does. The leap arc
  (350 px/s up, 500 px/s^2: 1.4 s) falls between the 2 s snapshots, so y reads 736. Metric changed to "x leaves the
  start spot". After landing the script only approaches/spits (never hides again): one leap per run, as written.
  The leap itself needs the user's eyes or `snap every:0.5`.
- Gaibon: flies (y 600-650) near the player, hits taken; shot angles not readable from the shots (the clone is
  ~10 px) - user's eyes.
- Skeleton: walks 1090-1150 at y 735; bone angle not readable - user's eyes.
- Dracula: module loaded; teleports (x 1150, 1438, 1295, 487, 159, 28); player died at ~90 s; shot at t50 shows him
  as a small figure left of the player; teleport/shot look needs the user's eyes.
Game-sense: nav, autoplay, stage entry worked; a death or the time cap shortens the sample (RYU 38 s, Dracula 2 min).
