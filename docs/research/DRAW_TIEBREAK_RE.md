# Draw order at equal depth: RE result (T-api-draw-tiebreak, 2026-12-07, Opus medium, code-read only)

- Submit: `823D2648` -> render-list append `82472478` (list n at `[0x8291D9B8] + n*48 + 136`, cap 4096, lock when byte +180 set).
- Per frame: `82472C88` runs the 11 lists through `82472548`, which push_backs each packet into renderer layer
  `[0x8291CFAC + (n+22)*4]` (`8261BE98`).
- Sort: `8261AE30` filters (`8261AF78`, keeps order), then unless layer flag +8 bit 0 calls `8261B770`: MSVC introsort
  (partition `8261B8F0`, heap fallback `8261BDA0`, insertion sort `8261BC20` for 32 or fewer). Key: float at packet
  +0x19C only, strict less-than ascending. That the partition uses the same key is a guess from the std::sort shape.
- Result: a list of 32 or fewer draws keeps submission order at equal depth (insertion sort is stable); a longer list
  reorders equal depths. That is the flicker. Other threads' packets may also interleave (inferred).
- Proxy side keeps order: `ev_owner_draws` (`bh_events.h:2367`) -> `behaviour_art_one` (`features.h:2648`) -> `copy_draw`
  (`bh_art.h:209`, writes the float depth to sprite +0x60, copied to packet +0x19C) -> `823D2648`.
- Fix design (not built): in `copy_draw`, after the final depth (with the body clamp), add k float ulps, k = earlier draws
  of this pass with the same final depth. f32 step is 1/256 at depth 32768-65535, 1/512 at 16384-32767. Per-depth k stays
  small (a global counter would reach 2.0 over 512 draws). Draws of different players stay unordered. Sorting the proxy's
  own queue would not help (the game re-sorts).
- Live check (Game-sense kit, owed): two overlapping different-coloured sprites A then B at one depth on one list, plus
  about 40 filler draws on that list to force the over-32 path; about 60 frames; expect B on top in every frame; read
  +0x19C of the list's packets to see the stepped depths.
- Built 2026-12-07: `draw_tiebreak` in `bh_art.h` (55bccc7e, c68184b4, 9456eec9) and the kit
  `work/draw_tiebreak_1207/draw_tiebreak.json` (the "not built" above is history). First live run 07:10 showed no block
  at all; kit fixed (f3277c41). The 07:17 run PASSED: blue on top in all 60 frames, the plain `hod.draw` control showed.
  No run without the proxy change was made, so whether the old proxy fails this kit is not shown.
- Scaled texture draws (T-api-texture-scaled-draw, 2026-12-07 20:35, kit `work/texture_scale_1207/texture_scale.json`):
  `hod.draw` of mod texture art at `scale_x = scale_y = 3` shows. With the draw_tiebreak dev proxy (md5 7bcc72f0), a 64 px block drew 192 px on
  both layer "front" and list 3 / depth 900, its top-left at (x, y), with every call returning true. The 07:10 blank was
  the kit (blocks at p.y - 40 sat in the floor; the run's expect error), not the draw. No bug filed.
