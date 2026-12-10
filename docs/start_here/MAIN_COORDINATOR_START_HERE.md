# HoD Map Editor: start here (main coordinator)

**2026-12-10 (after a Windows Update restart): Main coordinator 29 = `local_46414d2f-1b9a-46b6-a470-e9159e7ea53c` (Opus medium).** Overnight queue finished, all committed, lock free. GTC 5 = Reserve 250 `local_0927262d` (GTC5_START_HERE.md) is the lock holder, idle. Two-instance PASS: multi_boss, online_base, online_sync (OS1-OS3), scripted enemy sync (net id 0 fix e7e250a8, ids unique 1bed9d5b, dll md5 56ced187), mirror rate (e28b3521), roster seat ping-pong (21790400), PM1 (T-sense-avoid-iron-maidens closed), SB2. Puppet maiden reach 125-134 px (31572397). LOOK for the user (shots in work/hodsense_1206/runs/): menace-rects LEDGE, patrol_277 x4, status, draw, doors, charlotte. Opus max Steam online review (REVIEW_MAX_STEAM_ONLINE.md in notes local_41665a35): 2 MAJOR, both fixed (0b9d1a71 room-share consent, 21790400 roster); 7 MINOR noted. Left: Steam/sandbox rows wait for the user's sandbox Steam sign-in. DELETE ME OK given: 248, 249, 251, 253-256, 258, 259, GTC 4. Idle: 252, 260-267.

**2026-12-10 ~02:30 KST: coordinator 28 (~355k) hands over to Main coordinator 29 = Reserve 257 (`local_46414d2f-1b9a-46b6-a470-e9159e7ea53c`, Opus medium).** User ASLEEP: "continue testing, do any two or more instance tests too" (to GTC 4) -> away mode, Opus decides. GTC 4 = `local_c49dabf9-86c2-4fc5-9450-ce15411c313c` holds the lock, runs kits in this order: C-timelimit-online-setup (SB0/SB1 PASS, SB2 LOOK, ON1 needs box), C-online-remote-mirror-rate, -base, -sync-desync, -scripted-enemy-sync, -status-effects, -draw, C-proxy-menace-online-rects, C-online-multi-boss, C-em-277, -elef-doors, C-charmods-charlotte-online. Two-instance (game_mi) kits being built: Reserve 253 `local_41927ec3` (mirror-rate; ONLY tools/hodsense code owner tonight), 254 `local_dfd26049` (base/sync/scripted), 255 `local_ef255cb0` (status/draw/doors/charlotte), 256 `local_10280ed5` (menace/multi-boss/patrol); each sends GTC 4 its kit. Windows Sandbox box NOT running and its Steam sign-in is by hand: box/Steam-lobby rows (C-online-steam-two-pc etc.) wait -> ask the user in the morning. Out for now: C-em-283 (real lag), C-proxy-host-budgets. Iron-maiden avoidance fbc111ae (Reserve 252): live check = GTC 4 folds puppet_maidens PM1 ("trap areas planned around: N", no maiden damage); the ledger holds the result. Today done: KNOWN_BUGS list emptied (b3b50dfd); 9 user LOOK PASS (d4ded77b); Ryukotsuki room bands 69168969, form-3 side rule 2b149871, aim fix 648ccc5b/82de69cf/ee9e7281 (user PASS; steps-back-right unexercised); proxy tools/bin md5 1877ad18 (boot PASS batch 38); Compendium reader b3913918 PASS (C-editor-mod-enemies PASS on user look); em_247_axe PASS (axe ignores all walls); puppet_maidens 4/4 PASS (C-editor-puppet-maidens: 200 px reach); overlay label 508adde7. Idle reserves: 248-252, 257-267 (257 = coordinator 29). Morning summary for the user: to write.

**14:2x:** GTC batch 2 (346e3ed1): hub-parts, head-clearance, secret-boss-wake PASS; mod-enemies PARTIAL (Compendium unread, sprite unconfirmed). 187 done (886399d6, dfdebe50: mirror + remote Simon PASS; C3 FAIL -> B-proxy-attack-speed-state53, fixed by 190 in 5434037a (DELETE ME), MI-ASC3 rerun with the GTC (result to coordinator 25); 6-copy harness rerun result comes to coordinator 25), DELETE ME.
**T-proxy-chapters-over-32:** feasible with limits (3e1ab87c, DLC_99_AND_HODPATCH.md §11; single player only, default music for 33+, online refused while a chapter >32 is installed, records beside the save in hodmods\_chapters\<XUID>); 188 built steps 1-3 (2eb2b128, hub feature "chapters", offline tests pass), DELETE ME; C-proxy-chapters-33-first is with the GTC (results to coordinator 25); step 5 stage-list-99 goes to a reserve once it passes.
**2026-12-08 ~13:40 KST, user: "make a single Game Test coordinator that puts the tests altogether as much as possible."** Session "Game test coordinator (kit owner)" (`local_3f3733e6-4016-411b-ac2e-11103941f6b5`, Opus medium) is the only lock holder and game launcher. Every session sends it its kits / C- ids; it batches them and sends results back. TASK_BRIEF_COMMON.md item 7 says so; briefs must too.
**2026-12-08 ~12:40 KST, user: "Enable support for new enemies via mods to be in the Level editor and add instructions on how to support it in the AI reference for mods document."** Done ccfc450b: added mods could already bring enemies (391778e7; the "built-in only" comment was stale). Added HODMOD_REFERENCE_FOR_AI.md §9.0a, examples/mod_enemies (Mist Bat), tests; C-editor-mod-enemies sent to the GTC.
**2026-12-08 ~12:10 KST, user priority: "Right now, I don't care about game-sense, prioritize all remaining non-game-sense features."** Game-sense ability work is paused (T-sense-* rows paused); game checks run as Game-sense kits. Assigned: 181 done: the three EM bugs closed as limits (d8a935af), Ch1 nav paused (3206047d slide fix, d8925d19 water route; T-sense-ch1-bells new, paused), DELETE ME; 182 done 21d71e7b (hub parts + head clearance fixed, three closed; C-proxy-hub-parts, C-editor-quarter-head-clearance and its boot check sent to the GTC, results to coordinator 25), DELETE ME; 185 done d8acdff2 (secret Puppet Master wake fixed, C-proxy-secret-boss-wake with the GTC; self-vanish = limit), DELETE ME; 186 handed off at 300k (1f2b6cd5 C-proxy-multi-boss-music PASS; kit e7bca52b), DELETE ME: its single-PC rows and lock line went to 184, its two-instance rows to 187 (HANDOVER_186_OWED_CHECKS.md in notes local_9e097cdc); 183 done 4e4a887a (play-copy + convert-lock fixed, three closed as limits), DELETE ME; 184 (Sonnet) had the single-PC feature checks C-loader-chapter-package-order, C-em-preset-shot-points, C-loader-stage-list-99, C-em-dlc-boss-own-hp, C-em-enemy-sounds-limits; 175 OA presets (bone gravity fixed 081aa62d; DELETE ME at 300k), 189 did 9d8a044f + diag 62587571 (FAIL live at that time), DELETE ME at 300k; 192 (Opus medium) has B-em-oa-dracula-leaves-room + B-em-oa-room-home-unset (HANDOVER_189_em_oa_dracula.md in notes local_9e097cdc); "Overlay: AI room view" (local_459a648e) T-overlay-ai-view steps 1-2 done (44822b38, a074b611), DELETE ME; steps 3-4 done 9f223da9 (DELETE ME); 191 builds the game-check kit and sends it to the GTC (AI_VIEW_HANDOVER_3.md in notes local_9e097cdc; earlier "Overlay: AI view steps 3-4", AI_VIEW_HANDOVER_2.md in notes local_e2134c47). 177 C-editor-floating-quarter PASS 14d1ca6a (no-regression only), DELETE ME. Idle reserves (Sonnet): 188-197, started ~13:2x at the user's "Make 10 new reserve sessions" (brief them for leftovers; switch to Opus medium for proxy/engine work). User then: "Make more sessions as needed": 185 started (Opus) B-proxy-puppet-master-not-secret + B-boss-selfvanish-handle-alive; the app capped further starts, so cards wait for the user: 186 feature checks 2 (task_ae45474a), 187 two-instance online checks (task_a8d9226a). T-coord-catacombs-enemies-items and T-em-cotm-enemies are left for the user to raise (Dana-mod related).
**2026-12-08 10:15 KST: coordinator 25 = session "Main coordinator 25" (`local_9e097cdc-1cd9-43bd-b5db-942af5ca7493`, Opus medium, was Reserve 171) took over from 24.** Working: 170 (Opus) tools/kit fixes; "Proxy: Dracula 2nd-form pick + Lua bone shot" (local_568fc6e2) holds the lock (bh_boot + BRC-D, end ~10:35); "Test window: C-em-2, CV3, API menu cases" (local_573b13a0) queued next; 172 (now Opus medium) T-sense-ch1-spike-pits (done 61246a9d, ac8b5a3d, e9f4cc28), T-sense-ride-fall-board (6967d860), DELETE ME at 300k; 179 did held air jump 9f1daf24 + respawn deprioritising f7249d68 (GD left room 41 live), DELETE ME at 300k; 181 (Opus medium) has T-sense-ch1-wheel-room + T-sense-nav-gimmicks (magnetHook ability next; HANDOVER_179_CH1_HOOK.md in notes local_9e097cdc). Default `py -3` is now 3.15 (no vgamepad): game runs use py -3.12, T-sense-nav-gimmicks; 174 T-proxy-menace-online-rects done 30d71063 (C-proxy-menace-online-rects two-PC check), DELETE ME; it handed the user's new T-overlay-ai-view to session "Overlay: AI room view" (local_459a648e, Opus), which reports here; 180 fixed test_dra3walk (stale test, 938e14f8; harness 0 failed), DELETE ME. 11:00: test window done (246b43d9, 30311eef, 9c0c08f8; C-em-2 FAIL then), renamed DELETE ME; 175 (now Opus medium) B-em-oa-skl-bone-gravity + B-em-oa-dracula-leaves-room; 173 T-sense-mp-level-start-x (done e0ab73a9), T-sense-other-level-x-words (done fec4b460), DELETE ME. 11:2x: Dracula proxy session done (750e8613: B-proxy-dra2-pick-unhooked + B-api-shot-bone-spawner fixed, C-proxy-dra3-walk + C-proxy-boss-copy-picks PASS), renamed DELETE ME; 176 (Opus medium) B-proxy-dra-ctl-think-hooks (closed not needed, 872b9430; DELETE ME after it rebuilds the harness dll); its side sessions now report here: "Fix B-online-midstage-abilities" (local_2efc649a; done f00f0fd1, DELETE ME; 178: C-online-midstage-resend PASS 29f22d32, DELETE ME), "Fix floating top quarter" (local_00ae87b8, B-editor-floating-quarter; done 2de92154, DELETE ME; 177 runs C-editor-floating-quarter). Idle reserves (Sonnet): 182-184, started 10:2x at the user's "make 10 new reserve sessions". 170 done (aac1d5b6, 24504cc9, 2c61e551, dd1da369), DELETE ME OK once it commits or disowns the uncommitted hs_run.py/reach.json edits. Unassigned on purpose: T-dana-* (user raises those), T-coord-catacombs-enemies-items and T-em-cotm-enemies (ideas). Times are KST (the 01:05 in the line below was UTC).
**2026-12-08 ~01:05 KST: coordinator 24 (~360k) hands over to coordinator 25 = Reserve 171 (`local_9e097cdc-1cd9-43bd-b5db-942af5ca7493`, Opus medium).** Working now: 170 (Opus) T-tools-safe-commit-partial-hunks, T-tools-results-eol-churn, T-sense-kit-boss-form-damage-snap, up-reach trim, close T-sense-boss-weak-points if its C- passed (reviews running); "Proxy: Dracula 2nd-form pick + Lua bone shot" (local_568fc6e2, Opus) B-proxy-dra2-pick-unhooked (moved under the bugs list?), B-api-shot-bone-spawner, BRC-D DP/DW run in progress; "Test window: C-em-2, CV3, API menu cases" (local_573b13a0, Sonnet) waiting for the lock (Julius hook reach fixed; Shanoa's empty magnet field decided live). Idle reserves: 172, 174, 175. The user asked for 10 more reserves (171-180); the app refused 173 and 176-180 on a non-user turn: start them when the user next writes (they asked "make 10 more reserves"). Low priority, no owner: T-sense-ch1-wheel-room, T-sense-ch1-spike-pits, T-sense-nav-gimmicks, T-proxy-menace-online-rects. User has: multi-boss video (work/live_checks_1206/multi_boss_music/run/mbs.mp4, mbs_highlights.mp4); PR #6 updated (d7085a9). User to judge SB2, F7C4, E226, LEG, AB5 (work/look_judging/LOOK_JUDGING.html). Watch: --grep-hunks cuts hunks (prefer --file until 170's fix lands); game-test-results.md line endings get rewritten (fixed by hand 916842b5, 32e6209b; 170 hunting the writer). Sessions with DELETE ME OK (the user deletes them): 131, 135, 137, 138, 140-144, 146, 151, 152, 154-169, coordinator 23; coordinator 24 becomes DELETE ME after this hand-off.
**2026-12-07 ~20:15 KST (real clock): coordinator 24 = session "Main coordinator 24" (`local_612edd2c-17c7-4711-8ba8-2212696f3137`, Opus medium) took over from 23.** Reserves report here. **Now (00:55, 12-08):** Working: 170 (Opus) T-tools-safe-commit-partial-hunks, T-tools-results-eol-churn, T-sense-kit-boss-form-damage-snap, up-reach widening, close T-sense-boss-weak-points if C- PASS; session "Proxy: Dracula 2nd-form pick + Lua bone shot" (local_568fc6e2, Opus) B-proxy-dra2-pick-unhooked, B-api-shot-bone-spawner, BRC-D DP/DW rerun; session "Test window: C-em-2, CV3, API menu cases" (local_573b13a0, Sonnet) C-em-2 rerun, CV3 magnet, T-api-gc-menu-cases-fail. Low priority, no owner: T-sense-ch1-wheel-room, T-sense-ch1-spike-pits, T-sense-nav-gimmicks, T-proxy-menace-online-rects. Blocked: two-PC checks (user: skip), user-only checks. User has the multi-boss video (work/live_checks_1206/multi_boss_music/run/mbs.mp4 + mbs_highlights.mp4) and PR #6 updated (d7085a9, comment 7501345670); user to judge SB2, F7C4, E226, LEG, AB5 (work/look_judging/LOOK_JUDGING.html). DELETE ME OK since 21:42: 142, 162, 144, 140, 143, 164, 165, 158, 159, 141, 138, 166, 167, 168, 152, 157, 161 (clone shot cap fixed 3b4d1fa2), 163, 169 (poison_kill ed1459bc). History: 154 (Opus medium) T-proxy-dra3-brain-slide, -dra2-pick, -menace-edge-bands, -menace-target-rects, -menace-online-ledge : done e4c138e3 + efb99515, DELETE ME OK; 158 (Opus medium) owes its review round 3, boot check and BRC-D/BRC-M run (RESERVE154_HANDOVER.md); 155 done (2b842ce5, e9ad90e6, 02d531c1, 4f03f509; C-loader-chapter-package-order live check), DELETE ME OK; 156 T-em-preset-shot-points done (695fd07d; C-em-preset-shot-points live check), DELETE ME OK. 151 B-em-clone-shot-height fixed (e9807db7, 91775016), DELETE ME OK; 131 LOOK reruns done (b666e6c2, f4b5f91c), DELETE ME OK; user to judge SB2, F7C4, E226, LEG, AB5 in work/look_judging/LOOK_JUDGING.html; 157 runs 131's leftovers F6M + merman_shot (C-em-clone-shot-height). Coordinator 23 done (C-proxy-motion-map-per-player PASS 206e281c, f1300ab0; c23-bc handed to 158), DELETE ME OK. 135 done (e576cf62, 3200f3e8, d2d6ad34; C-sense-boss-weak-points folded into 158's BRC-M), DELETE ME OK. 159 runs C-proxy-mute-voice-per-player via the mi_motion_map kit. 137 done (55a971e5 TS1 PASS, 0dfbf61e save-hook log), DELETE ME OK. 160 done (5c6ebfbe; results endings fixed, leftover lines 916842b5), DELETE ME OK. 141 action tasks done (19fc7a92, d9fc16af, f2b359f7, 68fd4364), now on T-sense-hook-overlay-late. Lock queue unstuck 20:44 (dead slots voided); 146 done (248d3e3a: C-em-67/83 PASS, C-em-3 FAIL -> B-em-clone-shot-cap-double owned by 161 Opus medium), DELETE ME OK; order 142, 144, 140, 138, 143, 152, 158, 157, 159, 141. Reserves 161-170 started 20:5x at the user's ask.
**2026-12-07 ~21:30 KST: coordinator 23 hands over to coordinator 24 = Reserve 153 (`local_612edd2c-17c7-4711-8ba8-2212696f3137`, Opus medium).** User today: assign every TASKS row to reserves (done: brief rules in notes `local_ec376082.../TASK_BRIEF_COMMON.md`); context limit now 300k plan / 350k hand-off for all sessions, 350k/400k for coordinators and owners (2c27c5e7, ~/.claude/CLAUDE.md); two-PC checks skipped at the user's word (8191e375); xma2encode not in the public GDK (checked, task dropped); start_session works only while the user is at the desktop (Remote Control refuses it: then use Agent subagents). Lock order: `LOCK_QUEUE_1206.md` (notes `local_f03d9725...`), one Game-sense run at a time. Owners: 131 LOOK reruns + F6M sound meter (holds the lock); 135 boss weak points/Legion air hunt; 137 API scaled draw + save-hook log; 138 flyers/crowd (05b4717a, live check); 140 boss-rules/stall/chest (996dafa9, live check); 141 act cast/hold/prompt; 142 Survival two-player + multi-instance gaps (fc3eb561, 80cf0e48); 143 wheel rooms 10/42/44 + give-up + chest (8a357fff, a837b171); 144 needs-learn, C17, A2 (250a9d4e); 146 C-em-2/3/67/83/dlc-boss HP (ca3c7466); 151 B-em-clone-shot-height (Opus); 152 Nathan landing fix L3 run (hod.reset_attack cd666247, dll work/landfix_1207/out md5 16a4e80b) then PR #6 update on the fork. Coordinator 23 subagents running (c23 stays only to relay them, then DELETE ME): two-instance C-proxy-motion-map-per-player kit + run (queue name c23-mm; HANDOVER_134_motion_map.md), proxy boss copies 2 (queue c23-bc: DRA3 walk fix, T-editor-boss-room-notes, BRC-M run). Committed today in c23 late: 5f4398d4 mute voice per player (dev dll md5 D5614750, boot check + C-proxy-mute-voice-per-player live check), 99369c1f, 7c021d44, c87518e6, 3b821ca4, d04d9377, df9451a0, 890f3238. Idle reserves: 153-160. DELETE ME OK given: 132, 133, 134, 136, 139, 145.
**2026-12-07 ~13:25 KST: coordinator 23 = session "Main coordinator 23" (Opus medium, was reserve 128).** All non-two-PC runs are done ("(c23)" lines in `LOCK_QUEUE_1206.md`): 118 multi_instance, 125 F1/F2, 126 HL1, 127/129 grant_official + rename to hod.modify_item (59d1fb22, tools/bin dll 26ce00ea), 93 Dracula rows PASS (a1ca3eb9), 106/130 BRC PASS incl. B-proxy-brauner-copy-leaves-room fixed live (a2821cfc, 6f4b6114), 108 AB4L PASS, 87 GD parked (low priority). Opus max round 2 (proxy / hodlib+loader / editors+examples since 56a1e654): 0 MAJOR, 0 CRITICAL (REVIEW_MAX_*_R2.md in notes local_ec376082). Parked for the USER: restart work/steam_sandbox/steam_box.wsb + Steam sign-in, then 51 two_pc_folded + two_pc_mirror. Strays outside the project wait for the user's OK.
**2026-12-07 ~15:00 KST: coordinator 22 (~355k) hands over to coordinator 23.** Read the "(c22)" lines at the bottom of `LOCK_QUEUE_1206.md` (the last one is the hand-off: lock holder, queue, parked two-PC runs, owners). User today: decisions by Opus medium, never ask; run every non-two-PC test (two-PC wait for the user to restart the Sandbox box + Steam sign-in); when they finish, run 3 Opus max reviews again (round 1: 3 MAJOR, all fixed: a6b0bc0f, e32ffa03, 113471c7); grant_item may grant official items ("Allow it", reserve 127 building). Strays outside the project still wait for the user's OK.
**2026-12-07 ~03:18 KST: coordinator 22 = session "Main coordinator 22" (Opus medium) took over from 21.** After the PC restart, sessions show offline: SendMessage to the `local_` id wakes them, but a send by name only queues. 106 elef_v11 turn delivered 03:17. Offline work resumed: 113/114/115, 103, 104, 105. Order and log: "(c22)" lines in `LOCK_QUEUE_1206.md`.
**2026-12-07 ~03:10 KST: coordinator 21 (350k) hands over to coordinator 22.** Read `RESUME_AFTER_RESTART_C21.md` and the "(c21)" lines at the bottom of `LOCK_QUEUE_1206.md`. Lock: YOUR TURN sent to 106 elef_v11 F3L,F3L2 (queued: the session was offline at send). Next: 93 boss_allow, 64 F7+LIM, 94 F1+F2 rerun, 68, 80, 84, 102 three kits, 101 host_owed_folded, 104 draw_tiebreak, 99, 107, 71, 63, 65, 66, 72, 51, 105; LAST 92 BRC-M, 111 AB4L, 87 GD. Offline told to resume: 113/114/115 sweeps, 103 two API kits + proxy, 104 hs_pixels in build_exe + kit commit, 105 level + instances. New user rules: never lower CPU priority; never write outside the project/scratchpad/%TEMP% (CLAUDE.local.md). Strays outside the project (C:\Program, C:\definitely, C:\nonexist, C:\tmp, C:\c\...\HoD part, Desktop\p.txt) wait for the user's OK to delete. Done in c21: runner batches e4908353, 5bfb3a66; guards 8997f930; Characters page save links 2e4570ac.
**2026-12-07 ~02:15 KST: coordinator 21 = session "Main coordinator 21" (Opus medium) took over from 20.** Order and holders: bottom of `LOCK_QUEUE_1206.md` (lines "(c21)"). Lock: 100 Yoko nav. Runner rows batch-committed e4908353 (a stale C-em-enemy-sounds-limits overwrite restored; api_folded kit-bug FAILs kept as they were). Offline sweeps at HEAD (user: "if there are offline tests, start those"): 113 proxy harness, 114 tool tests, 115 Game-sense/kits/editor suites, 116 B-api-wall-dir + B-stage-boss-normal-class, 117 three TASKS ideas. DELETE ME given: 53, 74, 81, 82, 88, 90, 52, 79 (coordinator 19 unreachable: the user deletes it).
**User rules 2026-12-07 (c20):** future coordinators start on Opus medium (`model: "opus"`, `effort: "medium"`; in ~/.claude/CLAUDE.md); coordinators and Game-sense/test owners keep context to 400k (hand-off planned from 350k); beating Ch1/bosses/enemies is LOW priority: feature tests first, Game-sense ability runs only if short; CPU is ~100%, stop a run at poor fps.
**2026-12-07 ~02:10 KST (real clock): coordinator 19 (session "Main coordinator 19", context 200k) hands over to coordinator 20 = reserve 112 (`local_195fb108-17dc-47c9-bd28-fc2253201713`).** User (asleep) authorised: test until told to stop or 0 to-dos; decisions by an Opus medium subagent, take its recommendation. Queue: bottom of `LOCK_QUEUE_1206.md` (line "QUEUE (c19)"). Lock: reserve 87 GD climb rerun (sent 02:06). Next: 94 F1+F2 (regen menu_tail first), 64 F7+LIM, 93 boss_allow, 68, 80 six kits, 84 loader five, 71 em_folded, 63, 65, 66, 72, 51, 105 two_pc_mirror, 92 BRC-M, 111 AB-4 (when ready). Reserve brief for clusters: notes folder `local_ebcd3f8e.../RESERVE_BRIEF_C19.md` (says "Main coordinator 19": coordinator 20 tells reserves the new name). Working on clusters: 95 stat getters, 97 EM reads + kits, 98 static rows, 99 FAIL rows, 100 palette/Yoko bugs, 101 host rows, 102 misc rows, 103 proxy/api tasks, 104 offline tasks, 105 multi-instance port to Game-sense, 106 sense tasks, 107 sense tasks, 111 AB-4. Idle: 94 (until its turn), 96, 110, 113-120. Cards 121-130 wait for the user. DELETE ME OK given: 73. Batch-commit the runner rows (game-test-results.md, TEST_STATUS_INDEX.md) when sessions are quiet. Don't touch the user's untracked files (Map/, .jar, music pack zip, projects/, prefabs/). Decided: the mi_harness cases move into Game-sense (user rule).
**2026-12-07 ~02:45 KST: coordinator 18 (reserve 83 `local_ebcd3f8e`, context 200k) hands over to coordinator 19 = reserve 88 (`local_d22f5808-3fc1-459c-bde7-0b76d86a95b3`).** Queue + results: `LOCK_QUEUE_1206.md` (notes folder, newest lines at the bottom; items 5i, 16c, 15, 15b, 14, 12/12b/12c, 6-10). Lock now: reserve 78 mp_max turn (sent 02:40). Next in order: 85/87 GD (87 = Ch1 autoplay owner, fixing the 3 px CLIMB_MARGIN block, then asks for a GD turn); 73 AB-4 + fixed AB-2 kit after it builds DLL_ABBAT (ask for a short turn); 77 C-em-226 (em_ch1_extcol, release proxy tools/bin md5 0c69b611, ~15 min); 71 em_folded + em_folded_b; 80 kits (item 14: engine_kinds, wasm_object_events, scripts_2_play, multi_boss_music, fast_play_flags, em_own_sounds_play); 84 loader five kits (item 12c); 78 boss_room_consts after reworking the Menace level (platforms at weak points; Opus checks the bcx constants vs stock Menace); then 51 two_pc_folded, 64 F7+LIM, 63 F6, 52 F1+F2, 65 F8, 68, 66, 72. **Traps found:** a kit without `"proxy": "ask"` ignores --proxy and runs the OLD tools/bin dll (md5 0c69b611, built 12-06 18:39, no mp_max getter, no 5c2a6912): current HEAD build = `work/ab_rebuild_1207/dxgi.dll` md5 11e1b85c. Use `py -3.12`, never `py -3` (no vgamepad); `--launch ID`, not --cases; holder text must match the lock line exactly. **Uncommitted runner rows** (batch-commit them): game-test-results.md + TEST_STATUS_INDEX.md sections from AB (VOID note; AB-1 PASS = editor boss-exe-copy; AB-2 FAIL is a kit expectation issue), GD/MPX/BRC runs (reset proxy mp_max to unchecked: old-dll result), em 231 PASS already committed (445612c2). Owners: 78 proxy rows, 79 idle (context), 80 editor kits, 81/82 idle, 84 loader kits, 85 DELETE ME OK pending, 86/75/67 DELETE ME OK given, 87 autoplay, 73 AB, 77 em, 71 em_folded. Idle: 72, 74, 76, 81, 82, 89, 90. User rules unchanged (everything outside Game-sense is live-tested; every test through Game-sense; almost no scripted steps).
**2026-12-07 ~00:40 KST: coordinator 17 (`local_442dde19`, context 200k) hands over to coordinator 18 = reserve 83 (`local_ebcd3f8e`).** Lock queue and who owns what: `LOCK_QUEUE_1206.md` in the notes folder (current). Lock holder at handover: reserve 67 (AB-1/2/4, ends ~00:45); then 77 (em 231), 71 (em_folded, em_folded_b), 63, 64, 52, 65, 68, 66, 72, 51 (box), autoplay owner reserve 75 (GC3 hazard fix, GD rerun, GX with gergoth_mode2 dll md5 2140dd04). User rules since 00:15: everything outside Game-sense is live-tested (next release ships without Game-sense); every test starts and fights/navigates through Game-sense, almost no scripted tests; scripted steps are reported with the reason (new T-sense rows). Offline: 78 proxy rows, 79 loader rows, 80 editor rows (kits for owed C- rows), 81 menu sub-pages, 82 online start + 2-instance Dual Crush. Idle: 73, 74, 84-90 (84 working). Replace a session past its limit with an idle reserve. Send YOUR TURN only when `lock.py status` shows none; verify each reported commit at HEAD.
**2026-12-06 ~23:35 KST: coordinator 16 (`local_0dfb3c25`, context 200k) hands over to coordinator 17 = reserve 76 (`local_442dde19`).** New sessions can't be started from linked sessions over Remote Control: replace a session that's past its limit with an idle reserve (71-76 started; cards 77-90 wait for the user's click).
- **GAME TESTING tonight (user's rules in `CLAUDE.local.md`):** Game-sense ability runs, plus feature and owed checks
  ONLY folded into Game-sense autoplay runs; then all owed C- rows as folded kits once Game-sense's play-critical rows
  pass (nav, act, gimmicks G3, autoplay PL3 boss). One session at a time holds the lock (`work/game_testing/lock.py`);
  the coordinator says YOUR TURN. Queue, results and who waits: notes folder
  `C:\Users\<you>\AppData\Roaming\Claude\side-session-notes\local_f03d9725-5e80-4b6c-888e-7e4b05e40ec2\LOCK_QUEUE_1206.md`
  (read it first; also `OFFLINE_RULES_1206.md` there). Play-critical runs go before feature kits.
- **USER WIDENED (2026-12-07 ~00:15, chat):** everything outside Game-sense is tested live now, so the next release can go out with Game-sense held back. Every other feature and bug fix that needs a live check runs, folded into Game-sense autoplay where it can, otherwise by the session's own scripts (still: lock, custom level, no window focus, own PIDs, `py -3.12`, no driver installers). em 231 allowed. Game-sense runs stay in the queue but no longer block the rest.
- **At handover:** autoplay `local_675b2c07` holds the lock (GA+GD gimmicks, then GX Gergoth, `gergoth_bodyx` dll md5
  0b0849d8; expected end 00:18). Next: reserve 53 `local_82306825` (AC9a, took over from 56), reserve 67 (AB-1/2/4,
  040eb7af), window C2 = reserve 51 `local_f0a39dba` (two_pc_folded), reserve 64 (F7 + LIMA/LIMB), 63 (F6),
  window A2 = reserve 52 `local_12ded6a5` (F1+F2), 65 (F8), then item 11 (68 F3+F9+em_own_sounds, 66, 72 DP1/DP2,
  em_folded RYU + 5 OA presets after reserve 71). Exact order: LOCK_QUEUE_1206.md.
- **In flight (offline):** reserve 71 `local_8be82151` T-em-oa-preset-clone (review, then commit); reserve 68 second
  review round on c6862b22; T-sense-end-stage-step (16f5fda5) is unassigned: give it to reserve 73 (Opus subagent for
  the stage time-limit write). Window A/B/C, reserves 56, 61 have DELETE ME OK.
- **Decided tonight:** C-em-enemy-sounds-limits by generated packages, no proxy hook; Survival needs `lobby start`
  (7e2d0a70); Game-sense copies always at `work/hodsense_copy` (a2a8863e, 38157712; the user got firewall prompts per
  new copy path; never add firewall rules); boss HP 1-2 hits in boss test levels (user); Ender Belmont credited
  (7113cbaf); multi-boss rows (de04cdcc).
- **No driver or system installers ever**; guards wired in the user settings. Commit only with `tools/safe_commit.py`.
- **DELETE ME only with the coordinator's OK.** OK given tonight: reserves 59, 60, 62, 70, the gergoth session. The
  user deletes them. Reserve 69 renamed itself early (its work is committed).
- **Rule for this file:** update this block whenever a task starts or ends; check an item against the area file and
  CHANGELOG before briefing it.

History: MAIN_COORDINATOR_HISTORY.md (coordinator blocks 13 (14:00 and earlier) back to 10-12, runner notes, releases 0.7.0/0.7.1, old release list).

This is the entry point for any AI that picks up this project. Read the area handover for your task (section 3).

## 1. The project in one paragraph

An editor suite for **Castlevania: Harmony of Despair**, played on PC through **Wrexxial's HarmonyRecomp v0.6.0**
(the only supported runtime; **Dojutsu's build is unsupported since 2026-11-22**: never target or mention it as
supported). One window, **HoD Tools.exe**, has four tabs:
- **Level Editor:** new stages, installed as new DLC chapters;
- **Enemy Maker:** clones of base-game enemies, and enemies made from scratch;
- **Music Packs:** `.hodmusic` files;
- **Mod Loader:** chapters, music packs, `.hodmod` game mods, the official DLC's health, and starting the game.

Native code that runs in the game ships only as the **HoD proxy** (`dxgi.dll`, `tools/hodproxy`) and as clone modules
compiled on the player's PC. The game exe and runtime are never patched. No game files are in the repo: everything
is built from the player's own copy.

## 2. Current state

- **Releases:** latest published 0.8.1-SUPERALPHA (2026-12-06; see the status block above and `RELEASES_START_HERE.md`).
  0.7.2 was published and then cancelled by the user but kept on GitHub. Earlier releases, the recipe and the outputs
  in `dist/`: `RELEASES_START_HERE.md`.
- **Pushes:** GitHub gets a cleaned snapshot per release (`publish/publish_snapshot.py`) only when the user says to
  push.
- **License: GNU GPLv3 or later** for code (since 2026-11-29); docs and research data CC BY-SA 4.0 (`LICENSE-docs`);
  releases up to 0.5.5 stay 0BSD. `NOTICE.md`: Dana's (danacrysalis) ported parts are under Dana's MIT License. The
  GitHub release leaves Dana's five ported `.hodmod` files out (`tools/make_github_release.py`).
- **Working tree:** `projects/test_level.json` is a local test level; leave it. `projects/ch1_remake.json`, the
  `zz_test_*` / `feat_test_*` projects and `tilesets/collision_shapes/`, `tilesets/zz_layout_test/` are local test
  files, never committed.
- **Test lock:** `C:\Users\<you>\Desktop\COMPUTER_TEST_LOCK.md`.
- **Shared index:** nobody stages there; `git reset -q` (index only) brings it back to HEAD when `git status` shows
  staged entries (`docs/research/TODO_TRACKING.md` §4.2).
- **Open bugs:** `docs/research/proxy_notes/KNOWN_BUGS.md` (the one current list since 2026-12-06; old lists'
  verdicts in `KNOWN_BUGS_HISTORY.md`). **Untested features:** `docs/research/TEST_STATUS_INDEX.md`.

## 3. Area handovers (read the one for your task)

Each file's own status block is the current state. What is open lives in the ledgers (section 4), not in this table.

| File | Area |
|---|---|
| `RELEASES_START_HERE.md` | how releases are built, worktrees, release history |
| `CVHDMODS_START_HERE.md` | Dana's mods (no longer shipped) and the **Lua/WebAssembly behaviour API** spec |
| `HOD_PROXY_START_HERE.md` | `dxgi.dll`: redirects, feature hub, behaviour engine, character host |
| `EDITOR_MUSIC_AND_PLAY_START_HERE.md` | the save's per-chapter music key, Mod Loader "to update", Play's start setup, the "plain mod" rule |
| `LEVEL_EDITOR_START_HERE.md` | the editor itself, Extended collision, Hard strength, survival layer, ROM tiles |
| `ENEMY_MAKER_START_HERE.md` | clones, from-scratch enemies, the clone kit |
| `MUSIC_PACKS_START_HERE.md` | the Music tab, .hodmusic, XACT/xma2encode, ffmpeg, soundtrack packs |
| `SOUND_MEMORY_START_HERE.md` | the Bigger sound memory mod |
| `CHARLOTTE_MODS_START_HERE.md` | triple jump, Charlotte: dive kick, Yoko: dive kick (behaviour scripts) |
| `MODLOADER_DLC_START_HERE.md` | DLC codes DLC-0..10, names over 42 chars, Steam Online |
| `DANA_REQUESTS_START_HERE.md` | Dana's requests after 0.6.0 |
| `TIME_LIMIT_START_HERE.md` | the Custom time limit mod |
| `CHARACTER_VIEWER_START_HERE.md` | the Characters page |
| `MULTI_INSTANCE_HARNESS.md` | several game copies on one PC (`tools/hodproxy` multi-instance harness) |

The guides for mod makers ship in the package's `docs\` folder: `docs/HODMOD_REFERENCE_FOR_AI.md` (every field, rule
and error of a `.hodmod`) and `docs/MARKUP_AND_BUILD.md`. Dana's hand-back is `docs/research/DANA_HANDBACK.md`
(section 3: what we fixed in each of Dana's mods). Other research notes are in `docs/research/`.

## 4. Open work

Open work: `docs/start_here/TASKS.md` (by Pri); owed checks: `docs/research/TEST_STATUS_INDEX.md`; bugs:
`docs/research/proxy_notes/KNOWN_BUGS.md`; run `py -3 -I tools/todo_check.py` (`--open`, `--item ID`; rules:
`docs/research/TODO_TRACKING.md` §5).

## 5. Standing rules (from the user; Claude Code also keeps these in its project memory)

- **No pushing.** Commit locally only, and only when the task calls for it or the user asks.
- **Dana's mods are no longer shipped (user, 2026-12-02):** nathan, cotm-enemies, glyphs, shield-rod, familiars. A
  change they need goes as a PR to `github.com/DanaCrysalis/CVHDmods`; generic engine/loader features stay ours.
- **Commits:** `tools/safe_commit.py` (`docs/research/TODO_TRACKING.md` §4); a pre-commit hook refuses a plain
  `git commit` in the main checkout.
- **Line endings:** CHANGELOG.md is CRLF; everything else is LF. Keep each file's endings.
- **Test status:** before re-checking a feature, look it up in `docs/research/TEST_STATUS_INDEX.md` (status,
  evidence section, what is still not covered) and in `game-test-results.md`; add a row when a check finishes.
- **Changelog:** every change goes under `## Unreleased` in CHANGELOG.md, which ships as CHANGELOG.txt. Dana's mods
  are credited **first** in every entry: "By Dana (danacrysalis), ported with permission: ..."; for the triple
  jump, "Idea: Dana (danacrysalis)".
- **Local tool servers without asking (user, 2026-11-30):** start the Level Editor, Enemy Maker, Music and Mod Loader
  servers (and headless browser checks) for offline tests without asking the user; stop them by your own PID right
  after. Start them from the shell (`run_in_background`) and check with HTTP requests or headless Edge, never with
  the Browser pane (`preview_start`, `mcp__Claude_Browser__*`): those prompt the user. Put this rule in every brief.
- **Game launches only with the user's OK in chat.** Use the shared test lock (take it **before** writing into a game
  copy), test only on game **copies** under `recomps/wrexxial/` (never `game_fresh_v060`, the user's own install),
  close the game and any servers you started right after, and kill only your own PIDs (never by image name).
- **No exe/runtime changes.** Native code goes in the proxy or in clone modules only. Proxy rule: no `thread_local`
  (it crashed the game at boot). Every proxy build gets an in-game boot check.
- **Base-game enemies and AI are never edited or hooked**; reading them, cloning them and normal gameplay interactions
  are fine.
- **No online mod restrictions:** HoD's netcode doesn't need everyone on the same mods.
- **Reviews (since 2026-11-28):**
  - Each code change that ships gets **one high reviewer on Sonnet**, looking at the diff only. Rounds repeat until
    two in a row are clean, with **at most 3 rounds**; then note what's left.
  - The **Opus max reviewer runs only when reviewing to ship an actual build** (release or package). It reviews
    **every change since the last release** (the whole release diff), never after each change.
  - Docs, specs and notes get **one** Sonnet reviewer, one round.
  - Only MAJOR/CRITICAL findings count; wording and rare edge cases are minor.
  - Reviewers get ~5 minutes.
- **Token budget (user, 2026-11-28; the reasons are in `MAIN_COORDINATOR_HISTORY.md`):**
  - helper agents (search, research, inventories) run on Sonnet. The project's `.claude/settings.json` sets
    `CLAUDE_CODE_SUBAGENT_MODEL=sonnet`, so agents without their own model use Sonnet;
  - **deep reasoning needs at least Opus 5.5 at medium effort** (user, 2026-11-28). This covers design decisions, hard
    debugging or analysis, and especially questions you'd ask the user while they're away. Spawn such agents with
    `model: "opus"` and `effort: "medium"` or higher, never Sonnet or Haiku. These always start on Opus medium, so we
    don't spend several Sonnet passes on them:
    1. native and proxy code: `tools/hodproxy`, clone modules, the behaviour engine;
    2. reverse engineering the game: decompiled PowerPC, game functions to call, struct fields and collision bits;
    3. working out why a game test failed (Sonnet may still take the captures and memory reads);
    4. spec and design work: the behaviour API spec, and any plan that other sessions build from;
    5. fixing a MAJOR or CRITICAL review finding (the per-change reviewer stays Sonnet);
    6. escalation: if a Sonnet agent fails or comes back wrong once, the retry goes to Opus medium, never a second
       Sonnet try. Escalate before the first try when the task needs a game fact that isn't written down yet;
    7. logic that depends on how the game treats things, such as which entity counts as source, owner or target,
       timing, or state;
    8. shared helpers used by many parts (for example the clone kit, `make_hodmods.py` and the package builders);
    9. drawing conclusions from crashes, hangs or engine limits, such as a bisect (Sonnet may run the steps);
    10. the build or release review (the Opus max reviewer above).

    Sonnet keeps searches, inventories, file reading, changelog and doc edits, simple UI or Python tool fixes,
    applying an already-decided pattern part by part, following a written test checklist (failures go to Opus),
    build, packaging and install runs, and the per-change reviews (ideas 7-10 from the Playable Creatures session,
    2026-11-28);
  - sub-sessions report only when finished, blocked or needing the user;
  - **sessions start without asking** (user, 2026-11-28): every task the coordinator hands off is started at once as a
    fresh session whose brief points at its area's start-here file. When the coordinator gets long, it updates this
    file, starts a fresh coordinator from it, and tells the user to delete the old one;
  - start a fresh session per task from these start-here files, rather than running one session for days. After an
    idle pause of over an hour, start fresh rather than resuming: the prompt cache has expired, and the whole history
    is re-sent at the higher price;
  - **start-here files stay short:** current status in 3-5 lines at the top, and history goes into a
    `<AREA>_HISTORY.md` file next to it. Every session and agent brief reads these files. When you update an area's
    file, move its finished history out;
  - **never read a whole large file** (notes, logs, generated data, the spec): search for the section, then read only
    those lines. Cut long command output down with tail or grep;
  - **screenshots for tests** at about scale 0.5; zoom only where text has to be read;
  - **the rea MCP server is off for this project** (2026-11-28, in `~/.claude.json`, `disabledMcpServers`), because its
    ~250 tool names were listed on every turn. Turn it back on with `/mcp` (or `claude mcp` in a terminal) only for
    reverse-engineering work. It can't analyse the game's PowerPC code anyway.
- **Releases are rebuilt only when the user asks.** `make_package.py` refuses if any `tools/` source changed since
  `build_exe.py`, and it clears `dist/HoD Editor` first.
- **Don't ask "should I do the next step?":** do the planned next step. Ask only for real decisions, using the
  question UI.
- Write scripts with a file-writing tool, not long shell heredocs (they get cut and backslashes get mangled). Run
  Python as `.venv/Scripts/python.exe -I`.
