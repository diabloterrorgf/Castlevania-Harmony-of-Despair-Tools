# Sound memory: history

## Moved from START_HERE 2026-12-05

## 2. Current state

- Commits (local, not pushed): `6eef42c` (estimate, research, mod), `b3dc517` (mod v2, caveats); the shared-file parts
  went in the main session's `a0f102a`. All of it is in **0.4.0-ALPHA** (being re-committed and rebuilt by the main
  session; there is no 0.4.1).
- Reviews: the mod and the estimate each finished their loop (two rounds in a row without majors); the 256 MiB drop
  had its own clean round.
- In the game (2026-11-22, our v0.6.0 source build `wrexxial-v0.6.0-2d977c2`): see `SOUND_HEAP.md` section 6.
  32 MiB loads a 10.6 MB track with Charlotte's voices; 128/192 run chapter 6; 256 crashed chapter 6 and was dropped.
- Release-tagged build (`recomps\wrexxial\game_v060_tag`, the same exe as every setup install): tested 2026-11-29 on a
  copy, with the object memory runs (`OBJECT_HEAP.md` section 8): the sound heap set to 32 and 192 MiB and in effect
  as the game started. Both v0.6.0 builds are in `SOUND_HEAP_TESTED` (mod version 4). Music was not listened to there, and the user decided that check is not needed (2026-11-29).

- Pending: the release-build test (section 2).
