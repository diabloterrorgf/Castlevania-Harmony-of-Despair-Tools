# Main coordinator: history (moved out of MAIN_COORDINATOR_START_HERE.md on 2026-11-28)

## Coordinator 27 status block (moved 2026-12-09)

**2026-12-08 ~19:40 KST: coordinator 26 (350k) hands over to coordinator 27 = Reserve 217 (`local_6a73dc81-2ee4-4258-8239-3a57ed16440e`, Opus medium).** Working (all offline, report to the coordinator): 214 finished chapters 33-99 F1-F4 + item 4 (6218bfb9, 49cea61f, 8118b8f5, 234cb277, 65cea8a4; kit sl99 + dll_234cb277 with GTC 3; left: T-hodsense-netplay-after-start; c27 kept the held-back titles package number), DELETE ME; 215 finished T-em-ai-frame-dlc (3d57dd7d; kit em_ai_hitbox_dlc queued with GTC 3) and T-em-ai-start-hidden (75cdf761; kit em_start_hidden with GTC 3; new rows T-em-ai-start-hidden-rest, B-em-oa-medusa-double-body) and wrote the T-em-ai-own-state design (4e36006c; build plan OWN_STATE_HANDOVER.md in the current notes folder), DELETE ME; 218 built most of own-state (UNCOMMITTED in the checkout; OWN_STATE_BUILD_HANDOVER.md in notes folder local_6a73dc81-...), DELETE ME at 302k; 219 finished own-state (f40439e6; kit em_ai_own_state with GTC 3; rows T-em-ai-own-state-hops, -rest), DELETE ME; user ~20:50 "split up remaining offline work": 220 wrote T-em-ai-voice design (f56208a6, VOICE_CUES.md), waits to build; 221 wrote base-game start-hidden findings (369d22e4; rows T-em-ai-exe-replace-more, T-em-ai-exe-imp-fade) and built the zombie gate (51708738; kit em_exe_start_hidden + dll work/exe_start_hidden_1208/proxy with GTC 3), DELETE ME; 222 found the 3 OA preset bugs already fixed in code; rows updated, kit em_oa_room_home with GTC 3, fixed new B-em-oa-ukoback-ceiling-sign (f0e8251c; untracked projects/enemies/cqsj6.json still has the old Ukoback line), DELETE ME; 223 built T-hodsense-netplay-after-start (6300ad42; sl99 case LN, notes sent to GTC 3), DELETE ME; 224 built chapters 33+ music picks (6bfe237a design, 76107835 build; kit music33 with GTC 3, dll in %TEMP%\hodproxy_224_out), DELETE ME; reserves 225-227 (Sonnet, user ~20:30 "10 more reserve sessions") are idle; 216 finished Game-sense review clips (35c4df70, kits 6ac6e4e3; live in GTC 3 batch 1), DELETE ME. GTC 3 (`local_f01c297c-a1d6-4609-9c38-42da17715037`) holds a ready queue (boot, clone slots 64, frame presets, OA_DRAC, multipart body, frame presets2, exe body, tick sounds) and runs NOTHING until the user says (user ~18:45: "start a game test coordinator, but do not run any tests"). Engine (one editor at a time): 220 built T-em-ai-voice (99029967; kit em_ai_voice with GTC 3; new row T-gs-voice-check), DELETE ME; 226 built T-em-ai-own-state-hops (stopgap 130e4a10, fix 180a03e0; B-em-ai-own-state-gravity "fix built"; risk: 8 px floor tolerance), DELETE ME; the engine is free; 225 read the imp (83263b73) and built the fix (8c8e621c) and T-gs-voice-check (21367c25, Game-sense cue reads; 220's 557f623a sets Japanese by mod), DELETE ME; GTC 3 told to build one proxy from HEAD for all current-proxy kits; 226 read R-own-1 (5a58932f: own states 6/7/9 need exe gravity), removes state 9 from the Dracula preset now and builds T-em-ai-own-state-hops after 220; 227 read the 5 classes (8395a3a9) and built Moldy Corpse, Frozen Shade and Sniper (3a45d0bf, proxy only; kit em_exe_replace_more + work/r227/bin/dxgi.dll with GTC 3), DELETE ME; the demons' Opus read waits for a new session (r227_exe_replace_more_handover.md in notes folder local_6a73dc81-...); later: T-em-ai-own-state-rest. **After the restart, user (2026-12-09, asleep): "Tell all to continue and tests may begin overnight, do not ask me for anything I am sleeping".** 228/229/230 resumed from their pause notes; GTC 3 told GO (one HEAD proxy first, boot check; failures to the coordinator; the review-clip by-ear questions wait for morning). Decide everything on Opus medium; ask the user nothing. Earlier, ~22:40 user: "Pause all sessions, get to a stopping point, I want to restart." 228/229/230 were told to stop at a clean point and write HANDOVER_<n>_PAUSE.md in notes folder local_6a73dc81-... if anything is left uncommitted. After the restart, resume each from its handover (230 keeps the engine). GTC 3 still runs nothing. User ~22:20 "Make 20 new sessions": 228-237 started (Sonnet), 238-247 are cards for the user to start. 228 built Game-sense keep_alive + play --no-fight (18dda53c), DELETE ME; walk-through merges done (GTC3_WALKTHROUGH_PLAN.md §3; kits *_walk.json in work/hodsense_1206/kits, all with GTC 3): 231 em_walk_start_hidden + em_walk_exe_hidden, 232 hitbox_dlc + multipart (a21f3835), 233 exe_body + oa_room_home + voice; 231-233 DELETE ME; 229 (`local_c4546b99-762d-45b0-9115-54ebe28fad42`) did the demons part read (bf03e7aa; build plan in thdm_MODE2.md "Build") and wrote half the build (hodai_exe.h, uncommitted; HANDOVER_229_DM_BUILD.md), DELETE ME at 300k; 235 finished it (188305a3; kit em_exe_demons_walk + work/r235/bin/dxgi.dll with GTC 3; new row T-em-ai-dm-part-looks), DELETE ME; 236 (`local_fc508c5f-48a7-42f2-9c7f-0f1160b0ab74`, Opus medium) holds the engine for T-em-ai-own-state-ryukotsu, then T-em-ai-dm-part-looks; 230 built T-em-ai-own-state-rest (1db80c7c: Chimyriad, Queen Medusa; kit with GTC 3; new rows T-em-ai-own-state-ryukotsu (c27: copy his move setup, not the online-client hack), B-em-ai-ryukotsu-hp-gate), DELETE ME; 234 built the C-em-ai-ryukotsu-hp-gate kit (26d6b4e0), DELETE ME. GTC 3 batch 1 (00:48-01:58, GTC3_BATCH1_RESULTS.md): clone_slots_64, frame_presets2, exe_body, tick_sounds, start_hidden, sl99 A/D/S/B/C/E PASS (C-loader-stage-list-99 PASS); C-proxy-chapters-33-first still PARTIAL. Fixes routed (rules: BATCH1_FIX_RULES.md in notes folder local_6a73dc81-...): 237 own_state + OA_DRAC HP, 238 FP_AXE + RH_UKO, 239 hitbox_dlc, 240 base-game copy reads, 241 voice B/C, 242 sl99 LN + music33 kits. Batches 2-3 running. Idle reserves: 243-247 (238-247 started by the user from cards); 214, 215, 216, 218 DELETE ME. Notes: side-session-notes\local_fcfaff05-f98e-4ba6-8aff-0277fd81a742 (current) and \local_4ca5f436-178d-413f-8f82-c5c4711e26e5 (reviews: CHAPTERS99_REVIEW_1208.md, GTC3_START_HERE.md, from_coordinator25\DRACULA_AI_REVIEW_1208.md). Earlier status: MAIN_COORDINATOR_HISTORY.md, coordinator 26 block.

## Coordinator 26 status block (moved 2026-12-08)

**2026-12-08 ~13:40 KST: coordinator 25 (~355k) hands over to coordinator 26 = Reserve 193 (`local_4ca5f436-178d-413f-8f82-c5c4711e26e5`, Opus medium).** User priorities today: non-Game-sense features first (Game-sense ability rows paused); one Game test coordinator ("Game test coordinator (kit owner)"; GTC 2 = Reserve 194 `local_27785e5f-f25d-42de-b3d9-ed6d36972f1c` since ~13:55, took over from GTC 1 `local_3f3733e6-4016-411b-ac2e-11103941f6b5` at 350k) is the only lock holder and batches every game check (TASK_BRIEF_COMMON.md item 7; memory one-game-test-coordinator). Working: GTC (queue: SP_DOKUGAN, 191 AI view, 184 owed_186 EM/RY, ch33 rerun, 192 OAND diagnostic; lock to ~14:45);  192 (Opus) B-em-oa-dracula-leaves-room + B-em-oa-room-home-unset. Results arriving at the coordinator for closed sessions: C-proxy-chapters-33-first rerun (188's; on PASS brief a reserve on step 5 stage-list-99, DLC_99_AND_HODPATCH.md §11). Latest PASSes: 184 owed checks done (04a79925: package order, shot points, C-em-284 PASS; ryukotsu-room-x, host-templates, sound-limits, dlc-boss-own-hp PARTIAL; 184 DELETE ME; stale shot note -> T-em-own-shot-notes), T-overlay-ai-view done (11f0a5b1; C-proxy-rooms/-ai-view/-ai-senses/-debug-feed PASS; 191 DELETE ME by coordinator 26), C-online-multi-instance-harness (3d3400eb), attack-speed C3 (b9a82710, row PARTIAL: C5 two PCs). T-em-fuma-copy-shot-flight fixed (f03257d3, Decapiclops copy shots got argument 0; new "dokugan bomb"), 195 DELETE ME; fuma_shots 14:22: sweep + Fugu PASS, eye-shot fail was the kit (46e451ec); C-em-fuma-copy-shots PASS, row closed 352326c9; 200 DELETE ME. T-overlay-readable built (ee168312, screen-space draw spec v0.66, bold legend font; 196 DELETE ME); then 5fe0ca3a (in-world first 5x7 font bold, legend 11 px); user ~14:30 "okay fonts look good enough": T-overlay-readable closed dbefb7b7. T-overlay-flicker-light: 198 found the cause (sprite draw rounds to whole world px; shake), spec v0.67 built uncommitted; 201 finished it (4e37905e spec v0.67 snap; C-api-draw-snap PARTIAL, legend PASS; row closed 9af7f622; user: "let's move past this"); in-world judder parked as T-overlay-world-judder (only if the user raises it); 198, 201 DELETE ME. C-proxy-chapters-33-first PASS (c398fb80); User ~15:05: "Stop and have opus max review the 99 chapters mod": all chapters 33-99 / stage-list-99 work stopped (199 holds); GTC 2's Opus max review -> CHAPTERS99_REVIEW_1208.md (coordinator 25's notes folder); sl99 run 4 (15:01): boot, 91 rows, chapter 99 start OK, but wrong row titles (21, 39, 49) and garbage score panels for unplayed >32. User won't watch runs live: GTC judges LOOKs from shots. Earlier: step 5 stage-list-99 offline done (79e210fb, 197 DELETE ME); 199 (Opus) adds Game-sense extra_chapters + C-loader-stage-list-99 kit (SL99_HANDOVER_197.md in coordinator 25's notes folder). **Chapters 33-99 resumed (user: "Resume chapters fixes 1-4, loader text package for F4"): CHAPTERS99_REVIEW_1208.md done (no CRITICAL; F1 score panel old offsets, F2 netplay lobby lists 33-99, F3 direct launch skips stage-list-99, F4 titles = 64-package text limit); 212 committed F1 6218bfb9 + F2 49cea61f (DELETE ME); 214 (Opus) finishes F3, item 4, F4, kit (CH99_FIXES_HANDOVER_212.md in my notes folder local_fcfaff05).** **~18:45 user: "start a game test coordinator, but do not run any tests": GTC 3 = `local_f01c297c-a1d6-4609-9c38-42da17715037` (Opus medium), builds the ready queue (GTC3_START_HERE.md in the local_4ca5f436 notes folder), runs nothing until the user says.** AI engine (resume) done: 146102d9 (seed, anim_frame, room edges, DLC body parts, start-hidden, R. The Count), 007109f9 (6 presets by anim_frame), 49a501b3 (kit em_multipart_body); 3 kits with GTC 3 (em_oa_numbers, em_multipart_body, em_frame_presets; dll work/clone_slots_64/proxy/dxgi.dll); DELETE ME. T-em-ai-anim-frame done 6a0d29cd (Gunman, Mimic, Merman, Persephone; kit em_frame_presets2 with GTC 3 asks the user's ear for double sounds), 208 DELETE ME; T-em-ai-tick-sounds done 25c0f3bf (Dead Warrior steps, Persephone sound 74; kit em_tick_sounds by ear with GTC 3); 211 now fixes the Dead Warrior walk-anim bug; new row T-em-ai-voice (engine: after 213). T-em-ai-frame-dlc (213). T-em-ai-body-parts-exe committed c2530f07 (kit em_exe_body with GTC 3; 209, 210 DELETE ME); T-em-ai-frame-dlc built by 213 (DELETE ME; new hitbox actions in hodai_engine.cpp, 5 presets), 215 (Opus) reviews/commits/kit (AI_FRAME_DLC_HANDOVER_1208.md in my notes folder local_fcfaff05); Dead Warrior walk bug fixed be1c8299 (211 DELETE ME); later T-em-ai-start-hidden, T-em-ai-own-state (engine: after 213); later T-em-ai-start-hidden (R. Ghost, Amalaric Sniper, Sea/Thunder Demon) and T-em-ai-own-state (engine files: after 209). Idle reserves (Sonnet, new account, user ask ~18:50): 210-217 (ids: list_sessions, titles "Reserve N (idle)"). **Coordinator 26's id on the new account: `local_fcfaff05-f98e-4ba6-8aff-0277fd81a742` (the old local_4ca5f436 is gone; its notes folder still holds the hand-over notes).** T-em-clone-slots-64 committed ff85e76c (64 slots, 32-63 at 0x89F00000-0x8BE00000; proxy built, not boot-checked); game check owed: kit work/hodsense_1206/kits/em_clone_slots_64.json (proxy: ask, work/clone_slots_64/proxy/dxgi.dll). **~18:20 RESUMED on the new account (user: "Continue offline tasks"); old sessions gone, no Game test coordinator. Started "AI engine shared fixes (resume)" (`local_5fbcc78f-b1d7-44b2-bc4f-e6fd82dfbb38`) and "Clone slots 32 to 64 (resume)" (`local_3610eb46-0621-4f57-a484-8a5c99c9b875`), both Opus medium, offline only (kits built, not run). The 99-chapters Opus max review was lost with GTC 2: rerunning as coordinator 26's background agent -> CHAPTERS99_REVIEW_1208.md in my notes folder. Notes of coordinator 25 copied to my notes folder\from_coordinator25.** Earlier, ~15:40 PAUSED: user switching accounts; every session told to stop at a clean point and write hand-over notes in side-session-notes\local_4ca5f436-178d-413f-8f82-c5c4711e26e5 (HANDOVER_T-em-clone-slots-64.md, also HANDOVER_CLONE_SLOTS_64.md = 202; memory-map answer: no, the recomp only takes call tables in 0x80000000-0x90000000, so pack inside; slots 32-63 at 0x89F00000-0x8BE00000 decided, uncommitted, proxy build failed (log unread), review + kit owed; HANDOVER_ai_engine_shared_fixes.md = AI engine session: uncommitted, one R. The Count review round owed before one commit) / GTC_START_HERE.md (GTC 2) / SL99_STATUS_199.md (199) / HANDOVER_192_em_oa_dracula.md (192). Open: Opus max review of the 99-chapters mod (CHAPTERS99_REVIEW_1208.md, user stopped ch33-99 work until it reports); user's memory-map question with 202. Resume by reading those notes.** ~15:30 user: "make 64 [clone slots] but keep the original slot addresses for the first 32" -> 202 (Opus) T-em-clone-slots-64; the AI engine session's G1 multi-part check waits on it (no stored-module deletes). ~15:00 user started "AI engine shared fixes (Dracula review)" (`local_8b290af6-9875-4957-9efd-8b30bbe96951`, Opus medium): shared engine fixes ranked in DRACULA_AI_REVIEW_1208.md "Generalization" (seed, frame sensor, all body parts, intros, roomx_row), then Dracula; adopts 192's uncommitted edits (192 standing down). Earlier, user ~14:25: "No more Dracula fixes until the max reviewer is done" (192 stopped; its rerun 2 glided but Dracula "shot off the screen at high speed"). GTC 2 running a user-asked Opus max review of the Dracula clone AI (DRACULA_AI_REVIEW_1208.md in coordinator 25's notes folder; summary to me, 192, user). Idle reserves (Sonnet, started by coordinator 26 on user ask ~14:30): 198-207 (ids: list_sessions, titles "Reserve N (idle)"). Open owed: C-editor-mod-enemies PARTIAL (Compendium + sprite need eyes), Merman leap height (needs a per-tick trace: Game-sense paused). DELETE ME given today: 170, 172-174, 176-183, 185-190, test window, Dracula proxy, floating quarter, midstage, overlay x2; the user deletes them.

## Coordinator 14 status blocks (moved 2026-12-06)

**2026-12-05 ~13:20 KST, coordinator 14, before a Windows restart (Windows Sandbox enabled, user OK):** after the restart, resume (SendMessage) v2 borrowed moves local_606f4acb (resume note in coordinator 14 notes charparts_v2_kit) and Reserve 1 = "Two-player tests: Windows Sandbox" local_99bb7a53 (on Opus; `work\mp_sandbox\RESUME.md`; phase 2 = prove two instances join a room, then CM6, hod.debug.net, online roster swap). Reserves 2-10 idle. Lock free; voice fast-start PASS (c22486c7).

**2026-12-05 ~12:55 KST, coordinator 14:** all DELETE ME sessions deleted by the user. New idle reserves (Sonnet; switch to Opus before design work; brief by SendMessage + rename): R1 local_99bb7a53, R2 local_b717e6be, R3 local_8410b0dc, R4 local_ea47a35a, R5 local_880d3021, R6 local_a84f96b9, R7 local_fdaaf36b, R8 local_027ee277, R9 local_f05c2a60, R10 local_358dddd7. Live: v2 borrowed moves in local_606f4acb (long; hand to a reserve if it runs out), voice fast-start slot 23 local_cb6873b4.

**2026-12-05 ~01:35 KST, coordinator 14 = local_f03d9725-5e80-4b6c-888e-7e4b05e40ec2** (CLAUDE.local.md updated). All 8 in-flight sessions told to report to it. Inti Creates brief (Bloodstained CotM 1/2, Gal Guardians) given to Reserve 1 (12-05) local_99fc368e. Idle reserves: Reserve 3 local_83dba59e, Reserve 5 local_b55cbdef; Reserves 2, 4, 6-10 (12-05) NOT started (app refuses starts on session-started turns; needs the user's word). Renamed DELETE ME (finished): local_b147c162, local_063f26d8, local_b0e6e00d, local_391c6611, local_443fcd07, local_a248e1ff, local_3408a64c. To-dos (1)-(3) below still open.

**2026-12-05 ~01:15 KST, coordinator 13 -> coordinator 14 (user asked: new coordinator + 10 new reserve sessions; old
sessions renamed "DELETE ME"; the user deletes them).** Released: 0.7.2 (published, then "cancelled" but kept) and
0.7.3-SUPERALPHA (v0.7.3, main b048674). Since 0.7.3 on main, NOT pushed, NOT released: Unreleased has "Tested since
0.7.3" (rule: memory release-notes-tested-since). Done tonight: ROM art for DS USA/JP/KR (1785fbe, b569797), OoE
glyphs e75f8bd, GBA all releases + Double Pack (984f732, 6d07385, eb122f2), music zones whole body 3ecff60, gamepad
on message boxes 7c38d7c/c461a87, group-switch example level d2cd8be, patrol 302 5a4f11e, characters key/cue_ja/VXJ_/
cell_height game PASS. Release proxy must be rebuilt (new proxy code). Dana PR: DanaCrysalis/CVHDmods#3 (Reserve 9
pushes updates to our fork branch tools-072-073-requests).
IN FLIGHT (old sessions finish their task, then are renamed DELETE ME): NES art Reserve 10 local_a8b02949 (game check
pending); Rosenkreuzstilette Reserve 7 local_33d5116b (game check pending; its ROM_ART section must be renumbered 15);
Getsu host wave grows with sword level Reserve 1 local_8cdf034a (game check pending, nothing committed); per-character
voice language mod Reserve 6 local_c09625fc; patrol fixes (Glasya Labolas walk/return, Succubus disguised) + 303
patrol-research local_438c6566; Castlevania collections (Dominus installed; Advance/Anniversary not) Reserve 2
local_8cb4737d; Gestalt + Touhou Luna Nights Reserve 8 local_ea3e8d10; Cave Story+/La-Mulana(2) via an Opus agent in
Reserve 9 local_f8923048. NOT STARTED: Bloodstained CotM 1/2 + Gal Guardians: brief in side-session-notes
local_de363c0a-.../BRIEF_inti_creates_art_sources_2026-12-05.md (give it to a fresh reserve).
TO DO for coordinator 14: (1) when all sessions are idle: back up the 37 working-tree files that differ from HEAD, then
update the checkout's files to HEAD (user OK'd), reset the shared index again (sessions re-stage into it), (2) then
regenerate the changelog + guide PDFs from HEAD (user asked), (3) owed online two-player tests need a second PC.
Today's game-test OK from the user stands (lock, --no-mnk, ViGEm). Defender false positive: user handles it.

Read this only when a task needs the background. The start-here file keeps the current state.

## Coordinator 8 (2026-12-01, 08:05 to evening)

Done: K7 C1-C3 retired + game PASS (old save too); Shield Rod leech v7 2423405; build.cmd engine 6ff374b; frame counts
059d036; G8/G9; C4 prep; hod.equip, AV fix d87acfc, G5-G7, DSS engine gaps f861948; Nathan DSS 2-3 ef9dbfc; WASM C1/B1-B3
7d9b8f2 + C2 c991ed6; user rule no in-place writes (f6a0558 ML, 553be5d proxy; loader_data stays portable); lost-file
fixes 0badc67/5354e3f (no give-original picker); save backups + Play put-back 038476a. User: release not yet; wamrc
ships if in-game B5 >= 2x; merged feature branches deleted.

**Coordinator now (2026-12-01): coordinator 8, local_b0e9c068-7024-4ac9-8554-6566ed8f764f.** Log: coordinator5_queue.md.
Done today: K7 C1-C3 retired + game PASS incl. old save (08b5594 1fffab6 27107d2 0de8377; leech fix 2423405 v7), build.cmd
with engine 6ff374b, frame counts 059d036, G8/G9 host Nathan, C4 prep 3d3edf4, hod.equip cb9cf05, AV fix d87acfc, G5 da0f5dd,
G6 a6b5342 (newest DLL history_proxy md5 1451d27d), WASM C1+B1-B3 7d9b8f2. Reserves used up and replaced (12-01 pm);
from those briefs: proxy writer local_d002e528 + runner 13 local_8e277657 running. Reserves: Opus r16 local_ad90aa05, r17 local_c5037ea0, r18 local_3fb61d14; Sonnet r19 local_c49734c7, r20 local_4344f93b. Release: not yet.

## Coordinator 7 status block (2026-11-30 22:10 to 2026-12-01 08:00, moved by coordinator 8)

**Coordinator now (2026-11-30, ~22:10 KST): coordinator 7, local_44920cc0-4f71-4341-acb7-174a33f95e0b** (coordinators
5 local_876cf27e and 6 local_d0fecc61 were deleted by accident; log continues in coordinator5_queue.md). Running:
runner 5 (local_552005a1: motionend_proxy checks, then its handover queue), host packages (local_d74afab8: weapon art,
Nathan body pages, re-seat, Nathan builder held/whip_spin), proxy writer (local_91d9e751: K2-K4, then Familiars gaps).
Shared notes: side-session-notes\local_876cf27e-....
**~23:30 KST:** game tests stopped by the user ("we will test later"); runner 5 results 770b57d (motionend boot,
h5b, Tackle, double jump on flat PASS; held whip spin FAIL -> Opus diagnosis held_spin_fail_diagnosis.md). Owed to the
next runner: held-spin re-run after its fix, boots checks (speed_boots_checks; Speed Boots + instant Jump Boots
3e54498, aura bfca9b2), host cards 3-5, host files A/B, kinds rows A, M5 5, test13/Soma rest, Shield Rod, bench, CotM
souls/Orb, C3/C7/H1 (list in runner 5's 770b57d section); seat-14 Soma B2 re-run after b9c0906 (per-seat body
names; expect 1.1 s swing, 1.13 s stand loop); kinds_proxy checks (4c6cd2c, hodproxy_kinds_checks) and heldfix_a1_proxy (3122ede, md5 a74be2fa, replaces kinds_proxy:
held-spin re-run + GC1 Catacombs shots, hodproxy_heldfix_a1_checks_2026-12-01), now inside g1_g2_g9_proxy (ec06885,
md5 2116120f: body_sprite, draw depth/lists, global tick; hodproxy_g1_g2_g9_checks_2026-12-01), now inside
g3_g5_g11_proxy (ce0c377, md5 6e7e09fd: enemy_boxes, owned, strike target; hodproxy_g3_g5_g11_checks_2026-12-01),
now inside g6_g8_proxy (58dcd25, md5 5bddb7a8: has_status, cure_status, cast_skill, soul_orb, exists; spawn handle fix;
hodproxy_g6_g8_checks_2026-12-01). Also owed: familiars_lua_checks, own-sounds-game-check, speed_boots_checks.
**~07:00 KST 12-01 (overnight done; game tests still allowed, no runner active):** newest DLL vtcopy_proxy md5
aa37e93b (all fixes, A5, 5 host templates, full shot vtables). PASS overnight: held spin, seat-14 Soma, boots B3/B3b/
B5/B7 aura, GC1, GC2 (scripted CotM, no crash, 9 bombs), A5 GC3, Familiars Lua (heal, cure with real poison, soul
steal, Sword Brothers within tolerance), K7 C1 glyphs (Refectio + Arma), K7 C2 Fire Shield, Maria/Charlotte/Shanoa
hosts seats 13+14, added-mod shot pool. Results: game-test-results.md runner 6-10 sections.
**Waiting on the user:** own enemy sounds test (clone kit setup = downloads); K7 deletions of compiled glyphs/shield-rod/
familiars (checks passed; deleting = switching the built-in mods to behaviour packages: tie to the release switches?);
release / wamrc / old worktrees. Open minor: Charlotte C7, other spell shields, shot-pool clean close, Charlotte
effects sprite, frame-count RE for body_override frames.
Idle reserves (brief by SendMessage, rename): r1 local_78253806 (proxy writer context), r2 local_1e875d51, r3
local_64bdb614, r5 local_3d22a024 (Opus); r8 local_4b4794e3, r10 local_a65135aa (Sonnet). Long, don't reuse: r4, r6,
r7, r9.
For the user: the proxy writer overwrote tools\bin\hodproxy\dxgi.dll with a build of current source (rebuilt at release).
**Running (12-01, later):** proxy writer local_75ff0f98 (rest of A2, A5, K7, K8), ROM recipes part 2 local_ddf2fe35
(rom-sound, A4/A7/A8), Mod Loader generic part 2 local_f481d2f2 (Shield Rod, A5/A6 fields, A1, A9). Card: Familiars
Lua part 2. Done today: 3122ede ec06885 ce0c377 df59267 58dcd25 (proxy), f4e24d7 (v0.30), f6d5b54 (start path),
cc337ef 71ce5a1 (ML generic), 6991a83 (rom-sprite), d801233 (Familiars Lua 1), 028dfdb (own sounds), 0a27d4e (HoD Mods
external), e7881e2 (fixes). Owed by the user: release, wamrc, old worktree/branch cleanup, reopening game tests. Queued mod side (no session): cotmkit/enemyproxy check "hodshotmodules 2" before K8.
Since: HoD Mods tab (8b97559, fe27e4b, 4e89525), proxy audit 0bb15c5 (next proxy writer = card, audit order).
**Shared index:** private-index commits leave `.git/index` stale (files show as staged deletions); the coordinator
runs `git read-tree HEAD` after each batch of commits. Never `git commit` from the shared index.

## The 0.5 line

- 0.5.0: Dana's CVHDmods ports, the music-reinstall fix, Play's game-mod start, simple mods everywhere, and the
  release proxy with redirects and the feature hub.
- 0.5.1: the module sources the package was missing, and the proxy's masked fingerprints.
- 0.5.2: chest chances divided by 10, the Sword Card arrows, the familiar card icon.
- 0.5.3: XMA music import in the editor, and a re-exported level replaces its older export.
- 0.5.4: Cerberus plays the level's boss music.
- 0.5.5: clone building maps 8.3 folder names, which fixed a player's privacy leak in a clone module.
- Details are in `RELEASES_START_HERE.md` and CHANGELOG.md.

## Closed tasks

- **Mod enemy's old art in installed levels** (found 2026-11-25): fixed in d352b51 (in 0.5.5). Installed levels pick
  up a mod enemy's changed art without a reinstall.
- **Housekeeping, done 2026-11-28 (user's choice):**
  - the worktrees `release051`, `release053`, `release055`, `fix052` and `fixleak` were removed (their branches stay);
  - the test game copies (`game_nathandss`, `game_nathanspike`, `game_nathanmod`, `game_catacombs`, `game_itemtest`,
    `game_release`) were deleted. A new game test makes a fresh copy of `recomps/wrexxial/game`;
  - the old builds in `dist/` (0.3.1 to 0.5.2) and old test folders in `work/` were deleted; 0.5.5 was kept.
  - Worktrees hold junctions: delete each junction with `[System.IO.Directory]::Delete` before `git worktree remove`.

## How the earlier sessions were organised (all deleted)

The main session coordinated sub-sessions per area: CVHDmods plan, HoD proxy owner, the 0.5.0 release fix, and the
editor music bug. Earlier there were also Level Editor, Enemy Maker, Music Packs, Sound memory, Charlotte mods and
Mod Loader DLC sessions. Each wrote its `<AREA>_START_HERE.md` before stopping. A new AI doesn't need to recreate that
structure: pick the area, read its handover, work in a fresh session.

## Why the token rules exist (2026-11-28)

The token tally showed long-lived main threads re-reading 420k-525k tokens of context on every call, about half of all
use. Uncapped Opus review rounds came to about 280M tokens. The main session also spent a full turn on every one-line
relay of a child's progress note. The extra rules from the BG3 / Playable Creatures project (same day) target the same
costs: start-here files every session reads, whole-file reads, full-size screenshots, unused MCP tool lists, and
resuming after the prompt cache has expired.

## Coordinator start-here before the 2026-12-02 refresh (moved by coordinator 9)

### Status blocks

**Coordinator now (2026-12-01 evening): coordinator 9, local_28304885-065c-4688-a7fe-cfb75c2d0232** (started by coordinator 8 local_b0e9c068, which the user retires).
**0.6.0-SUPERALPHA built 2026-12-01** (branch release/0.6.0-superalpha = 37e0760; dist/ zip + 7z f89a7015, notes, Discord, GitHub folder).
Not pushed, not installed; final game check skipped by the user. Running: none. Game tests stopped (quick checks only with the user's OK).
Owed tests: local_b0e9c068/runner19 handover + local_876cf27e/release_game_check_2026-12-01.md. Next: C4, CotM to Enemy Maker (later). Log: coordinator5_queue.md.


**Status (2026-11-30, ~03:15 KST, coordinator 5, local_876cf27e-ebd5-4c7b-8e8d-b693e9271d95, takes over):** latest release 0.5.5-SUPERALPHA; main carries much
Unreleased work (2b, 2c). Nothing pushed. **Game tests need the user's OK in chat** (one runner, the
lock). Start new jobs as fresh sessions; if a start is refused (event turn, Remote Control, 5-working cap) message a
free reserve the full brief and rename it, or put up a card when the user is at the desktop. Sessions report to the
coordinator by SendMessage themselves (`CLAUDE.local.md`). History: `MAIN_COORDINATOR_HISTORY.md`.

**State at ~22:30 KST (coordinator 5):** user at the desktop; game tests allowed this evening (one runner, the lock).
Coordinator log: `coordinator5_queue.md` in side-session-notes\local_5827b28d-...; check notes and diagnoses in
side-session-notes\local_876cf27e-.... Since 19:30: hub 256 + CotM D2/E (e2c5c23, c15745b, 9db8b15), item events
(72cdaae, v0.27), speed/jump fix (3320c0a: walk + jump PASS in game, double jump not scaled), compiled mods plan +
spec v0.28 with per-room custom collision shapes (e68f834, 2cd01db, 1a85e32, c9c7b9e), Mod Loader kinds (bc23450,
a315903), Level Editor shapes (0858f1b, 9ba8784), host cards (55e7afa), H6 host Nathan gated (7d24b2e, 0b492d8),
Familiars plan (6152e6a), CotM Lua enemies off (04a7f1f), Jump Boots off (7f25535), benchmark (a34d06c),
WASM load-time compile design (ee3e2ab, ccc5ecb). **Running:** runner 5 (local_552005a1), proxy writer
(local_4630bb55: motion-end loop, loop flag + held attack, double jump, kinds K2-K4, Familiars gaps), host package
files (local_d74afab8: weapon art, Nathan body pages, seat-14 swing), CotM follow-ups (own_shots_only, s103,
soul/Orb scripts). **Release switches** (flipped on main 2026-12-01, shipped in 0.6.0-SUPERALPHA): JUMP_BOOTS_IN_MOD,
NATHAN_HOST_IN_MOD, KINDS_IN_MOD, cotmkit.SCRIPTED. **Owed by the user:** a release when wanted (Opus max review over
all changes since 0.5.5); the wamrc ship-or-dev-only decision before WASM step C3.

### Old section 2 (current state, 2b, 2c)

- **Latest release: 0.5.5-SUPERALPHA** (2026-11-27).
  - Release branch `release/0.5.5-superalpha` (c97b2f6); on main, 553acb9.
  - Outputs in `dist/`: `HoD-Editor-0.5.5-SUPERALPHA.zip/.7z`, `github-release-0.5.5-SUPERALPHA/` (ready to drag onto
    GitHub's release page: zip without Dana's five ported mods, the two .hodmod guides, `RELEASE_DESCRIPTION.md`,
    `HOW_TO_UPLOAD.md`), `DISCORD_` and `RELEASE_NOTES_0.5.5-SUPERALPHA.md`.
  - Releases since 0.5.4 are built from a branch cut from the **previous release's tree**, not from main. Main
    carries dev-only work under `## Unreleased`, which includes the behaviour engine.
- **License: GNU GPLv3 or later** since 2026-11-29 (user: anyone using our code must open-source their project).
  Docs and research data (`docs/`, `tools/hodlib/ai_originals/`) are CC BY-SA 4.0 (`LICENSE-docs`); the two `.hodmod`
  guides' examples are free to copy. Releases up to 0.5.5 stay 0BSD. Content made with the tools isn't covered. `NOTICE.md`:
  the parts ported from Dana's (danacrysalis) CVHDmods are under Dana's MIT License (added 2026-11-25). The GitHub
  release leaves Dana's five ported `.hodmod` files out (nathan, cotm-enemies, glyphs, shield-rod, familiars); the
  Charlotte triple jump (our code, Dana's idea) stays. `tools/make_github_release.py` does this.
- **Working tree:** `projects/test_level.json` is a local test level; leave it.
- **Test lock:** `C:\Users\<you>\Desktop\COMPUTER_TEST_LOCK.md`.

## 2b. Work since 2026-11-28 (all committed locally, nothing pushed)

- **License:** GPLv3-or-later for code (450e685); docs and research data CC BY-SA 4.0 (afb1ae8); Dana's ports MIT
  (cb03eff). Mod Loader **Credits & License** button with `tools/modloader/static/credits.json` (ec55f4e, e2c3487).
- **GitHub publishing:** `publish/publish_snapshot.py` (6703e87, 3f66ac3: AI license notice files); repo
  `github.com/diabloterrorgf/Castlevania-Harmony-of-Despair-Tools`; push only at the next release, when the user says.
- **New built-in mods:** More object memory (`object-heap`, c2ed335, game-tested), Custom time limit (`time-limit`,
  8d43e52, with a Level Editor setting and Mod Loader checks). Mod Loader warns for Bigger sound memory (b70ab31).
- **Bosses:** Legion copies fixed, DLC mini-boss clones, copies don't count toward the one-DLC-boss rule (367e32c,
  c8804f9, 6e358e8, 39535fd); boss settings for every custom enemy and base-game boss copies (5c73896, 34ae575).
  Findings: `docs/research/BOSS_STAGE_DEPENDENCIES.md`.
- **Enemy Maker AI copies:** every "its own AI" rewritten, engine 3, bytecode format 2, the Imp with its own attacks
  (2150dc1).
- **Online:** research `NETPLAY_WREXXIAL_VS_DOJUTSU.md`, `LOCAL_COOP.md`, `ONLINE_SYNC_AND_DESYNC.md`; Steam tunnel
  (App ID 480, SDK 1.65 downloaded; spec `STEAM_TUNNEL_SPEC.md`, handover `MODLOADER_DLC_START_HERE.md` section 8);
  Mod Loader Online: desync check, setup differences shown as information only, steadier Steam rooms (41284e2,
  da87582, f870fe9). Still owed: a real two-PC test over Steam with the user and a friend. User decisions: steadiness
  through Steam only, never touching Wrexxial's server; automatic resync researched, not built.

## 2c. Night of 2026-11-29/30 (coordinator 3; all committed locally)

- **Done:** boss copies Astarte/Dracula (475af40); custom enemy sounds + attack own for 18 classes (0577b24); Mod
  Loader behaviour groundwork + budget meter (1a41713); mod list import with the player's own files and per-player
  missing / "not fully configured for play" lists in online rooms (421963c); behaviour proofs 2-3 (4002681, 1220962);
  Shield Rod on the behaviour API (3240fcc, ae305f2, ac11f15); item slots (f7740f4, game-tested c1cc43c); Start-wait
  and Skeleton Bomber bomb fixes (30eeda8); hidden warp mirror in "Enhanced Level Editor Features" (fcc9283);
  Survival arenas: game mod (04aafe5), Level Editor Survival layer + Mod Loader arena picker (1ce6955, 7d9e952);
  offline leftovers: Level Editor (2469cc8), Music/Play (6875585), Enemy Maker (76bca78); re-save asks for a new UUID
  + randomness audit (df68550).
- **Designs/research:** mod save data (af23197, 9a59b4d; R1-R7 76f0b9e, open point §9 item 6 for the user); UUID
  identity (a2e7b84; D1-D5 settled); Survival stages (4f066ba); character slots (3f8db06, 163581f, CS-1..CS-4 settled);
  save number-keyed fields (9d9c3a5).
- **UUID build:** A1 0d1faea, P0 9d9c3a5, B1 0c92204, B2 ef3eb97, B3+B4 f5813c0, C1 c7ca43d.
- **Running at hand-over (S0+S1 since done, 674d814):** UUID C2 save remap (local_f89f5ea3, in `modloader.py` Start hook + `saveremap.py`);
  UUID C5 level references (local_25e8e960); character slots S0+S1 (local_46483cc2, commits plan task 10's text
  too); behaviour engine next step (local_844c9283: CotM enemies on the behaviour API, then the proxy minors; the
  only proxy writer).
- **Queue (start each when its dependency is committed):** Mod Loader offline fixes after C2 releases `modloader.py`
  (Cancel for a waiting Start, longer first CotM build wait, content-folder wording, pane headers under 650 px,
  icon-sheet note, `status()` with a placed library, `resrecipes.VERSION`, Music/Play items 4 and 7 in
  `EDITOR_MUSIC_AND_PLAY_START_HERE.md`, Charlotte water-flag clamp in `make_hodmods.py`); C3 mod lists after C2;
  mod save data build after the location rewrite (proxy part after the behaviour session releases the proxy), then
  C4; character slots S8 (Nathan's souls/whip on item slots + the triple jump's online text) after S2 (both edit
  `make_hodmods.py`); S6 after C2; S7 last. S5 + CotM parts B, F: a fresh proxy session (card; the behaviour session finished 842946a, 5b67e61 and is gone).
- **Reserves** (idle, for when the user is away and a start is refused; message the full brief, then rename):
  reserve-2 local_7a532fa4, reserve-3 local_9a0114b8, reserve-4 local_aa54afd4, reserve-5 local_9b386e7c.
- **Settled 2026-11-30:** mod save §9 item 6: stores go next to the game save (content root), see §9 item 1; the
  Wrexxial long-names issue is dropped (not filed); the old worktrees were already removed on 2026-11-28.
- **Coordinator 4** (local_5827b28d) from 2026-11-30 ~01:00 KST. Started: S1 hooks + S2 (local_230a4687), S3
  (local_8e0801b3, Sonnet), S4 (local_adf113df), mod save location rewrite (local_11bf90ba, docs).
- **Night 2026-11-30 01:00-07:00 (user asleep):** decisions without the user go to Opus medium+ and are written in
  the area docs for the morning report; no game tests (BG3 "Playable Creatures" holds the lock from 01:00 and
  messages the coordinator on release). Also started: S8 (local_81a6e23b; `make_hodmods.py` after S2), Mod Loader
  offline fixes (local_92c18bef, Sonnet; `modloader.py` after C2), proxy S5 + CotM B/F (local_73ad8900). S3 done
  499a1fb. Extra reserves were refused (5 working at once); when reserves 2-5 are used, finished sessions take the
  next piece (C3 to the C2 session first). Proxy: S5 9c75e06, CotM B+F ceaec0e; proxy session continues with CotM
  C+D, then the mod save proxy part (brief from the mod save build, local_20c30e60). Queued: CotM part G (Mod Loader
  writes the `behaviour.txt` option lines) after the Mod Loader fixes and C2 release `modloader.py`.
- **By 01:10 KST committed:** C2 7b98a79, C5 31d4e3a, C4 (inside the store build), S2+hooks 5e01d34, S4 a731d3a,
  S5 9c75e06, CotM B+F ceaec0e, Mod Loader fixes bd256f4/fd2ab4e, mod save Loader side 106b1a7/7b0ee60 (stores stay
  off until a proxy build carries `hodstores 1`). Running: S8 (local_81a6e23b, review), proxy CotM C+D then mod save
  proxy part (reserve-2 local_7a532fa4), C3 then CotM part G (reserve-3 local_9a0114b8), S6 after C3 (reserve-4
  local_aa54afd4). Left: S7 after S6 (reserve-5 or a finished session). Sessions done and deletable: S2, S3, S4,
  Mod Loader fixes, mod save design, mod save build, old proxy (local_73ad8900).
- **01:45 KST:** S8 done (7f0b74e, 46c0e63). S10 designed: `docs/research/CHARACTER_HOST_DESIGN.md` (752d3eb; user
  settled CH-1..CH-6: Simon template, Nathan = H6 on the host, S9 dropped); H1 Simon RE running (reserve-10
  local_60fab038); H0 waits for v0.22's merge. Game tests allowed tonight (user, 01:40): one runner, reserve-9
  local_ea5f3362. Also running: S7 + test store (local_9b386e7c), behaviour Loader items (local_3a582bc7), Nathan
  bugs analysis (local_e2ca2a93). Free reserves: 11 local_a4276ab6, 12 local_89295f19, 14 local_e8ccd010.
- **02:30 KST:** Enemy Maker M5 built (82e9a24; its session deleted). Waiting: the runner's M5 attack-box result
  (to the coordinator, notes file `m5_attack_box_results.md`; checks 2/4 failing = box flag bits wrong, fallback in
  FROM_SCRATCH_ENEMY_DESIGN "M5"); after the proxy commits the `dll/shot/dllshot<5>` modules.txt rule, start a
  fresh Enemy Maker session for M5's shot game checks (same M5 section + ENEMY_MAKER §5). Character host: H2
  1d7007a; H3 (local_508a8e90) and H4 (local_16850e84) running; H5 queued in the proxy session (local_e6efd4ab).
- **Branches:** old `release/0.4.1`, `0.5.1`, `0.5.3` and `fix/*` deleted, kept as `archive/*` tags (user OK,
  2026-11-30). The `feature/*` and `preview/all-features` branches remain.
- **Shared index:** private-index commits leave git's shared index stale ("MM"/"D " in `git status`); ignore it and
  always build a private index from HEAD.

### Old section 4 (open tasks)

1. **Behaviour engine (proxy):** the 3 MAJORs are fixed (484e7ec), spec v0.21 is settled with icon-sheet merging
   (ad93e0a), and step 2 (mod loading, `hod.*` API, events, deferred calls, snapshots, budgets) is committed up to
   235f107 / 905f827. Next steps are in `HOD_PROXY_START_HERE.md` (status block and section 8). The Mod Loader side
   is task 5.
2. **Game tests owed** (each needs the user's OK to launch; section 5):
   - 0.5.2's Sword Card arrows, familiar card icon and chest rates;
   - a Nathan clone build from a packaged install, and on a PC with a long user name (0.5.5);
   - the music-reinstall fix with a save that used the music menu;
   - Play with a level using mod enemies;
   - the triple jump + jump kick together;
   - Music Packs edits after import;
   - Sound memory's release-build test;
   - from 2026-11-29/30: Shield Rod compiled vs Lua; hidden warp boot check + in-game; Survival arena (solo,
     two-arena pick, swap back to co-op Chapter 1, online, under 6 starts); glyphs at their numbers after C1;
     Skeleton Bomber bomb and Start-wait; Ectoplasm rows 7/8 look; mod save R1-R7's five checks (§8b.9);
     character slots G1-G5; behaviour proofs' open checks (Lua plume quads, stage-end budget lines, body override).
3. **Known bugs listed for players** (CHANGELOG, Known bugs):
   - Nathan's Tackle stops dashing after an MP refusal (probably in Dana's original too);
   - Nathan's shots near slopes and walls;
   - (fixed in 30eeda8, game checks owed: the Skeleton Bomber's thrown bomb 8 px low; Start waiting for a build
     dropped if HoD Tools closes).

   The proxy's collision lock isn't proven deadlock-free (watch for a hang, not a crash: `docs/research/proxy_notes/KNOWN_BUGS.md`).
4. **Small leftovers:**
   - the triple jump's description still says "Everyone playing online together needs this mod", which contradicts
     the no-online-restriction rule (fix the text in `tools/make_hodmods.py` and rebuild that mod);
   - minor items in each area handover's open list.
5. **Mod Loader side of the behaviour engine** (whenever the Mod Loader or `.hodmod` build work runs next): two
   contract additions from the engine (34c3a8f, 235f107) are written up in
   `docs/research/behaviour_api/LOADER_CONTRACT_2026-11-29.md`. The start build must write `row` lines into
   `behaviour.txt`, and the Mod Loader should show a budget meter parsed from the `budget` lines in `hodproxy.log`.
6. **Mod save data (user, 2026-11-29: add to the plan):** the game's `savedata.dat` is a fixed 15,104 bytes with
   fixed arrays (32 chapters, kill counters, one inventory byte per item id) and no free room, and behaviour mods can
   only read it (`hod.save_slot`). Mods that keep their own progress need a separate per-save, per-mod file kept by
   the Mod Loader or the proxy. Needs a design first (Opus): where it lives, which save slot it follows, size caps,
   the `hod.*` calls (a spec addition after v0.21), what happens online and when a mod is removed.
   **Design done** (`docs/research/behaviour_api/MOD_SAVE_DATA_DESIGN.md`; stores next to the game save at
   `<content root>\hodmods\<uuid32>-SAVES\<xuid>\` since 4db4736, user 2026-11-30). **Mod Loader side built**
   (106b1a7, 7b0ee60; off until a proxy build has `hodstores 1`). Left: the proxy part (brief
   `mod_save_proxy_brief.md` in the coordinator's notes folder, proxy session), C2's `numbers.json` move under
   `store.lock` (given to the S6 session), Debug mode's "Use a test store", game checks §8b.9 1-6.
7. **Housekeeping:** done 2026-11-30 (old branches kept as `archive/*` tags; ~10 GB of old captures and test game copies deleted).
8. **Catacombs stage:** the level was not recreated (user's choice). The deliverable is the mod enemies and items in
   the editor. The stage is REDRUM's, who allows his compiled maps, but the file hasn't been obtained.
9. **UUID identity (user, 2026-11-29):** every thing a creator makes (mods, items of every kind, characters, levels,
   custom and library enemies, music packs, lists) gets a UUID minted by its tool; code keys everything by UUID and
   names are display text only; the tools map UUIDs to the game's numbers per install and remap the save when a
   number moves. **Design done:** `docs/research/UUID_IDENTITY_DESIGN.md` (build plan §13: A1 identity core first,
   then B1-B4, C1 item slots' name keys -> UUIDs, C2 save remap, C3-C5). D1-D4 accepted as recommended (user, 2026-11-29). **All mods
   change to UUIDs** (user, 2026-11-29): old name ids are accepted as legacy in the next release only, then dropped.
   Done: A1 0d1faea, P0 9d9c3a5, B1 0c92204, B2 ef3eb97, B3+B4 f5813c0. Next: C1 (card proposed), then C2 and C5,
   then C3/C4. C5 also takes ITEM_SLOTS_SPEC §10b (the Level Editor places item-slot items, by UUID not name).
   ITEM_SLOTS and MOD_SAVE_DATA changes are listed in §11 for their owners.
10. **Character slots** (from the item-slots session, 2026-11-29): a second new character beside Nathan, per
    `docs/research/ITEM_SLOTS_SPEC.md` §10c: character ids 12-16 handed out by a registry (by UUID), more than one
    player module per start, Nathan's souls and whip onto item slots, martial arts as a kind. Needs Opus (proxy,
    player modules). **Design done:** `docs/research/CHARACTER_SLOTS_DESIGN.md` (seats are 12-15, not 12-16: id 16
    is the base game's hidden Axe Armor; select list holds 16 rows; build plan S0-S8 §8; decisions CS-1..CS-4 §9
    settled by the user 2026-11-30: seats per start, save move yes, Nathan treated like the others (pinned 12 for
    the next release only, then per start: S9), mods never bring a module: a built-in character host runs Lua/WASM
    characters (S10); owed game checks G1-G5).

## Coordinator 9 status block (2026-12-02, moved when coordinator 10 started)

**Status 2026-12-02 (coordinator 9, local_28304885-065c-4688-a7fe-cfb75c2d0232): latest release 0.6.1-SUPERALPHA**
(hotfix on 0.6.0: Shanoa leaf-function lookup, built-in mod updates, modding docs + examples/wasm in the package).
Built, not pushed, not installed; no game check and no Opus max review (user). The 0.6.x release proxy has never
booted in the game. Running: none. Game tests stopped until the user's OK. Next: Dana's open requests
(`DANA_REQUESTS_START_HERE.md`), WASM step C4, CotM to the Enemy Maker later. History: `MAIN_COORDINATOR_HISTORY.md`.

## Coordinator 12 (2026-12-03 ~01:20-03:40 KST), status lines moved from the start-here

**Coordinator 12 = local_c34f2f71-5687-4da0-83f4-cb57c2dd6e8e** (took over ~01:20 KST 12-03; r6/runner 23/r8/r9 told to
report here). `CLAUDE.local.md` names coordinator 12 (coordinator 11 edited it at hand-over).
r6 done (6f50e98 cell_height live, 70b1092 hit_filter design §18; dev proxy md5 ebaa6139 queued with runner 23); r11
local_a17900ea pure kinds 3 DONE: 8b452a9 hit_filter live (all five pure kinds built), 85816ac docs; dev proxy
proxy_8b452a9 md5 1052d479; game checks B1/H1/H2/C1 queued with runner 23 (replies to r11); FAIL H2 (nosub has no effect; census d045cf8: class (6,3) is the whip hit, not the sub-weapon) -> r11; open: shield-guard census
tuple. r8 local_f45921e0 Character Viewer DONE (426b963 + adfac08, Mod Loader /characters; CHARACTER_VIEWER_START_HERE.md;
CV-G1..G3 queued with runner 23; Sonnet re-check of adfac08 running; also packed Dana's upstream Nathan v8 to
work/dana_nathan_upstream/ for the user). r12 local_a6bd8bea = equipment
effects API + Soma rainbow example in examples/ (user asked coordinator 11; not a Mod Loader default). r13 local_5be0d865 = FAIL EM2 fix (TU2 .dllp base-player
fingerprints: air_jumps/can_kick/air_backdash dead for the 6 .dllp characters) + FAIL EM7 (kick scale lasts 1 frame: shared 480 max-fall clamp; rewrite vy each
frame in behaviour_move_after). EM2 FIXED fde7c57 (TU2 fingerprints accepted, log line per vtable; dev proxy
proxy_em2_fde7c57 md5 CA618B9A; recheck queued with runner 23); EM7 next on r13.
ai-limit-check DONE (deletable): user's Church "enemies doing nothing" = layout, not an AI cap (Chimyriad inside a
jump-through ledge; Oxocutioner in the lower boss-door gap). User fix: move Chimyriad to the bottom band, wall off the
floor door gap. AI1 memory read DONE (user OK, 01:45-01:50): CORRECTION, cause is NOT layout: Fuma trio (DLL_FuKyokotsu/FuRyukibi/
FuDokugan) wait forever in setup for partners at the Fuma stage's fixed points. USER FIX: use Enemy Maker clones.
r15 Level Editor warning DONE cbe34d7 (clones not flagged); r16 local_205b3069 (Opus, user asked) completes
the Fuma trio clones (souls, pillars, shots, eye/sweep, partner absorb) and ships ready-made "(Fixed Clone)" entries in the
Level Editor + Enemy Maker library with a use-outside-Fuma note; warnings point to them; boss + mini-boss forms like the 0.6.x boss copies (user). Part 1 DONE 65315e9: clones run their
base AI, new engine step fuma_link finds partners anywhere or fights alone (game checks queued with runner 24);
Part 2 DONE 9969f85: 6 Fixed Clone entries (boss/mini-boss) in Custom enemies, warnings name them,
fuma_hold boss rule; FT1-FT6 queued with runner 24 (FT5 checks the dead slot holder keeps thinking); r17 local_cfbe9ef0 (Opus, user said yes) allows
custom enemies in packages 21-99: DONE 5acbfe8 (old six tried first; 21-99 minus 31; name case-flips limit a
n-letter name to 2^n-1 packages; Compendium shows "never defeated" above 20; game check 238 queued with runner 24). Notes: ai_limit_check_2026-12-03.md.
Runner 23 (5ecf112): EM2 recheck PASS (Soma, Jonathan); K10 G1/G3/G4 PASS, G6/G7 data, G5 not run; FAIL K10-G2 (stand
height follows stock stand-in: ground-class check sub_82454AA8) -> r3 FIXED fef5edd (stand-in = quantised code, empty above first body row, half-empty body rows take the
other half; walk check kept; dev proxy k10_g2fix_proxy md5 BA9165B4; G2 + G4 ledge recheck PASS on fef5edd; G5/G6 not run).
Runner 23 retired (runner23_HANDOVER.md); Runner 24 retired (1e2daa5, runner24_HANDOVER.md); RUNNER 25 = r19 local_fdcc581f (Sonnet; Opus subagent
diagnoses FAILs). r18 local_15240e10 (Opus, user asked): decode Fuma multi-boss, then false boss tags
+ multiple real final bosses (docs/research/MULTI_BOSS.md). Phase 1: Fuma has ONE boss (Ryukotsuki); the trio are
optional mini-bosses. Phase 2 building: proxy kind boss_rules (clear held until every "must be beaten" placement
dies; intro re-run per "tag" placement), editor checkboxes, replaces fuma_hold. Free: r20.
r9 hitbox overlay DONE bbdde37 (built-in Lua mod hitbox-overlay: F8/F5/F9/F1 keys, 8 options incl. fill; generic
hod.key, hod.collision_boxes, hod.cells; dev proxy out\hitbox_overlay_proxy md5 f413ab32; boot + overlay checks queued
with runner 24; not tried in game). SHIPS next version (user).
EM2 game recheck PASS; EM7 FIXED 60e9c8e (kick holds k x entry vy under the 480 cap; dev proxy proxy_em7_60e9c8e md5
C7033266); EM7 game recheck PASS (Simon/Soma/Jonathan 675 held, diagonal, 0.5, 4 no fall-through). Runner 24: EM9/EM10/EM12/YK1 PASS, YK2 partial (lunge not seen), EM11 needs a 2nd local
player; FAIL EM13 air_backdash (mode == 2 misses falling mode 3) -> r13 FIXED 525cd3f (air = mode 2 or 3, not in the kick; dev proxy proxy_em13_525cd3f md5 626EF330 has
EM2+EM7+EM13; EM13 + EM14 game PASS; r13 DONE).
r12 equipment effects DONE 1cf56f1 (USER ANSWER: yes, equipment can do stats/MP/movement/damage rules/on-hit/looks/
sounds via a worn-check script; new hod.body_override tint; example examples/silly_soma_item "Prismatic Plodders", not
an ML default); TINT-1..5 queued with runner 24 (proxy_1cf56f1 md5 41c2859d, replies to r12). EM6 PASS (4 chars), EM5 skipped (needs triple-jump mod). Runner 23 so far: HEAD boots PASS,
233-235 PASS (no HUD boss bar in base HoD), 236 partial, census, stat_curve, EM3/EM4 PASS. Free: r14-r20.

## Moved from START_HERE 2026-12-05

**2026-12-04 ~14:00 KST, coordinator 13 -> handing off.** Since 0.7.1 (all on main, NOT pushed, next release):
air_jumps fix 3dc5a26 + game cases e331dfd (room change untested: test-level warp mirror didn't warp, unexplored);
Dana's requests: old familiar cards remap a55d286 (game PASS 79a1cf9), select_voice + select-confirm e33c2ff (game PASS),
rom-icon AAME/PC98-RUSTY + item-icon-art x8 262d20d, seat-12 pin dropped d882f40/ee857a3 (user OK), item_slots
characters for sub-weapons 9f30696, Julius host own whip art 38d7478. Replies for Dana were given to the user.
GAME TESTS WAITING FOR THE USER'S OK (overnight OK ended 07:00; ask, never assume): icons (Reserve 4 local_063f26d8),
seat 12 (Reserve 8 local_ea3e8d10), sub-weapon mask (Reserve 10 local_a8b02949), Julius whip (Reserve 7 local_33d5116b);
each has its harness ready. Defender flags HoD Tools.exe as Wacatac.H!ml (false positive, local scan clean): user
submits to Microsoft; user said NO note on the release page; VirusTotal not checked (Chrome not connected).

**2026-12-04 ~06:00 KST, coordinator 13: 0.7.1-SUPERALPHA RELEASED** (GitHub prerelease v0.7.1-SUPERALPHA, snapshot
6c2a19e; release/0.7.1-superalpha f787d68; main 102b83d/b1b8930; 7z sha256 30c1c8a5...8700). Opus max review 69354b2:
3 MAJOR fixed (97f9d50 host check, d252657 patrol caps 1024/4096, 18a74f2 one-way stairs only in opted-in stages), all
game-checked. Discord text in dist/DISCORD_0.7.1-SUPERALPHA.md, NOT posted; not installed. Owed (two players): enemy
sync 285-288, EG-6, statuses online, patrol 277, R9-5, music online, Catacombs 278-283; also 302/303, Character Viewer
G2. Shared git index is stale: never commit from it.

**2026-12-04 ~03:40 KST, coordinator 13 (local_de363c0a): NEXT RELEASE APPROVED.** User (2026-12-04 ~01:00): once
everything is game-tested and fixed as far as possible, run the Opus max review over every change since 0.7.0, fix
MAJOR/CRITICAL, bump, build (no Dana .hodmods), publish via publish/publish_snapshot.py, push + GitHub release (memory
`release-0-7-1-plan`). Drafts: docs/release_drafts/RELEASE_NOTES_NEXT.md + DISCORD_NEXT.md (4edaad1). Done tonight on
main: one-way collision set (df5dcf9, game PASS 2c8540f, enemy walker a799341), enemy-switch groups/mirrors (563c379,
EG-1..5 PASS), boss_rules.txt write fix c4d75de + hub decoder fix 0017435, patrol paths 57f79fc (game PASS), scripted
enemies online 1ec1604, statuses 9ecc64f/f4c3e3f, equipment abilities 8d648e0/359a918, DoS/PoR ROM art b6bc0ef/385c1b9,
Alucard host fix 2358694, suite fixes 0d33eed/4f62288. In flight (reserves renamed): patrol phase 2 + bosses
local_438c6566, Fuma host hit #298 local_8cb4737d, Axe Armor modifiers #299 local_33d5116b, cast_fire #300
local_a8b02949, music zones local_c09625fc, stone seconds local_ea3e8d10, Thief Ring drop read local_063f26d8, chest
open #301 local_3408a64c. Owed online (two players): enemy sync, gates EG-6, statuses, patrol 277. Shared git index is
stale (old staged copies): never commit from it.

**Status 2026-12-02 late (coordinator 10, id in `CLAUDE.local.md`): latest release 0.6.1-SUPERALPHA** (not pushed;
the user cancelled the push/release). Since then on main: **all 12 characters are hosts** (templates da5eaac Julius,
805435d, aeac840, 7a95736, e8a4a06, 55f6688, 8a97444; proxy rows ca9e277 + b81ad8a); **Dana's five mods no longer ship**
(72559a4; changes to them go to Dana as patches/PRs, builders write to `tools/dana_mods`); Dana's requests 4-6 (5ffe649),
7a/7b (75082ee, 7c designed, 2 needs a capture), 8 (ca031e2, script art retried all stage); .hodmod cap 256 (a2994fc);
PC-98 Rusty source, scaling, draw places, animation tables (c7f9860..2179ffc); weapon-index caps only Shanoa's (a5b09cb).
Nathan player report: cause found (Simon's whip row), generic part f9c66cd, Nathan patch B + v10 in notes waiting on the
user's call: left to Dana; patches sent as PR DanaCrysalis/CVHDmods#1 (gh signed in as diabloterrorgf). Music zones
(f52e050: editor layer 9, built-in music-zones mod, hod.music). Player log (91371e2; proxy checks the game's guest code, 21d56b5). Dana 7c (3f80a47: remote copies keep held attacks), 9 (30b0664: cast_fire, Lua sub-weapons).
2026-12-03 (coordinator 10 handing over to 11): guides + changelog PDFs (f71f607, 6bca799; `tools/make_changelog_pdfs.py`);
PR #1 also carries 7c + request 9 notes; WASM `compile` key (5c8511e), G1/pure pool/C4 being committed by wasm-compile-c4;
Enemy Maker finish = card task_cd48bc19 (user asked). Owed too: compile-never vs auto log check.
**2026-12-03 ~00:30 KST, coordinator 11 (local_a372b2e4):** done: WASM G1/pure pool/C4 c84667a, Enemy Maker own-enemy
boss 796c6d3, test fix f9a2956. **User asleep: game tests allowed until they say stop** (one runner: runner22
local_9f63a6e3); running: equip-move-scripts local_1410ea91 (Dana: jump/dive kick/backdash API), wasm-pure-kinds
local_d33fc59b. Reserves (idle, brief by SendMessage + rename): r1 local_8f524c7f, r2 local_94fb0c1f, r3 local_57109f14,
r4 local_c85f117c, r5 local_bb58c486, r6 local_de761f81, r7 local_ef242d47, r8 local_f45921e0, r9 local_976a5ffc,
r10 local_c34f2f71, r11 local_a17900ea, r12 local_a6bd8bea, r13 local_5be0d865, r14 local_e4eaad87, r15 local_dfcdd7ac,
r16 local_205b3069, r17 local_cfbe9ef0, r18 local_15240e10, r19 local_fdcc581f, r20 local_de363c0a. Reserves start on
Opus: set_session_model to Sonnet before briefing Sonnet-grade work (checklists, docs, builds, inventories).
Night of 12-03 so far: dce38b8 equip moves (Dana answer in coordinator notes, not sent), 70a03f0/fa01275/6104b54 pure
kinds (stat_curve, shot_path live; cell_height designed, live later in 6f50e98), 7fb472c+cdb21ca K10 v2, 79c106e+5731f51 examples/script_features,
45de71e runner22 results (no FAILs; 233 boss bar/stage clear unverified). Reserves used: r1 (retired), r2 K10 (done),
r3 K10 proxy, r4 examples (done), r5 Dana PR review, r6 pure kinds 2, r7 runner 23 (only game runner now).
Later: cdb21ca K10 proxy (r3 done), 01075e0 Dana PR #1 rebased to her main (head 10dbbd8, open), f9eec8d can_kick +
air_backdash, f17c690 yoko-dive-kick built-in mod (equip-move-scripts local_1410ea91, done). Working: r6 local_de761f81
(cell_height, hit_filter on census, shot_path test mod), r7 runner 23 local_ef242d47 (queue: 233 retry, EM1-15, YK1-6,
K10-G1..7, census, pure kinds), r8 local_f45921e0 Character Viewer tab in the Mod Loader (user; future Character Maker),
r9 local_976a5ffc hitbox/hurtbox/collision overlay mod with key toggles (user: SHIPS next version). Free reserves:
r11-r20 (r10 became coordinator 12). Deletable: r1, r2, r3, r4, runner22, ai-limit-check, wasm-compile-c4. Queue empty -> one Opus max review since 0.6.1, fix MAJORs.
**2026-12-03 ~03:40 KST, coordinator 12 (local_c34f2f71) hands over to coordinator 13 (r20 local_de363c0a).** Details
of the night: `MAIN_COORDINATOR_HISTORY.md` "Coordinator 12". User asleep-ish (answers over Remote Control now and then);
game tests allowed until they say stop, ONE runner. Done and on main tonight: cell_height 6f50e98, hit_filter 8b452a9,
EM2 fde7c57 + EM7 60e9c8e + EM13 525cd3f (all game PASS), K10-G2 fef5edd (game PASS), Character Viewer 426b963/adfac08,
equipment effects + tint + "Prismatic Plodders" example 1cf56f1, hitbox overlay mod bbdde37 (SHIPS next version), Fuma
trio warning cbe34d7, Fuma trio clones 65315e9 + Fixed Clones (boss/mini-boss) 9969f85, packages 21-99 5acbfe8.
Finding: custom variants of the Fuma trio never activate outside their stage (wait for partners at fixed points); Legend
of Fuma has ONE real boss (Ryukotsuki), the trio are optional mini-bosses (docs/research/MULTI_BOSS.md, r18).
**Working:** RUNNER 25 r19 local_fdcc581f (Sonnet; queue in runner24_HANDOVER.md: H1, C1, 7d, FT1-3/6, 238, K10 G5/G6,
TINT-1..5, hitbox overlay, CV-G1..3, EM 237/163/236, YK2 close-up/YK3-6); r11 local_a17900ea fixing FAIL H2 (hit_filter
nosub: census shows class (6,3) is the whip hit, not the sub-weapon); r18 local_15240e10 (Opus, user asked) false boss
tags + multiple real final bosses: proxy kind boss_rules + editor checkboxes, replaces r16's fuma_hold (FT5 waits on
it); r16 local_205b3069 waits for FT results / boss_rules. Idle and finished (reply to their testers only): r3 K10,
r8 Character Viewer (waits on the user: add Dana's upstream Nathan v8 from work/dana_nathan_upstream/?), r9 overlay,
r12 equipment, r13 moves, r17 packages. Free reserves: none (r20 = coordinator 13). Deletable: r1, r2, r4, r6, runner22,
runner 23, runner 24, ai-limit-check, wasm-compile-c4, equip-move-scripts, wasm-pure-kinds. Open: shield-guard census
tuple; EM11 (2nd local player); EM5 (triple-jump mod). Queue empty -> one Opus max review since 0.6.1 (main 9c7d782),
fix MAJORs. No release, push or deletions.
**Coordinator 13 (r20 local_de363c0a) from ~03:45 KST.** H2 fixed cd58e4e (classes 4/6 swapped in names only; proxy
proxy_8b452a9 still valid); r11 owes game reruns via runner 25: H2 (nosub md5 36043b17), H1, C1, 7d; results go to r11.
Boss rules 5cf44c8 (r18: Target tag / Must be beaten / More boss rooms, proxy kind boss_rules; round-3 fixes unreviewed
after the cap); game checks MB-0..7 queued with runner 25; r16 drops fuma_hold, sends FT5. Release: rebuild the
collision-shapes .hodmod.
Fuma trio (r16): 74d66a9 boss form on boss rules, ecc7e51 partner-search freeze (FT1.1 FAIL) + duplicate mini-boss
entries fixed; runner 25 reruns FT1.1, FT2/3, FT6 kills, FT5. r16 also asked to add a ReadScope to apply_gravity (same
slow readable() pattern): done 902c22d, game check GC1 queued with runner 25.
User 2026-12-03: Dana's upstream Nathan v8 stays OUT of the Mod Loader (r8 told).
User: convert own mods to WASM where AOT helps -> r13 local_5be0d865 (not Dana's mods; checks via runner 25).
Secret bosses 8f1ae84 (r18, user asked; last fix after the review cap); MB-8 queued with runner 25.
r13: no user mod worth converting (overlay ~200 us/frame, revisit); user told r13 "All calls should be available in both
lua and wasm" -> Lua/WASM API parity in 3 stages (debug view+set/grounded/ceiling_push; charhost calls+events; enemy/shot
calls+think events).
Level Editor Guide + PDF: Fuma trio Fixed Clones section fd0c02d (r16, user asked).
**User ~04:00 KST: RELEASE + PUSH APPROVED** once every task is done and the Opus max review (since 0.6.1, main
9c7d782) and its MAJOR fixes are complete: build **0.7.0** (user; -SUPERALPHA suffix as before) (RELEASES_START_HERE recipe), push its snapshot to
the USER's GitHub (diabloterrorgf/Castlevania-Harmony-of-Despair-Tools, publish_snapshot.py) and make the GitHub
release. Never Dana's repo. Memory: github-publish.
**~07:30 KST: queue nearly empty.** OPUS MAX REVIEW running: r1 local_8f524c7f (max effort) -> findings file
opus_max_review_0.7.0.md in the coordinator notes folder; coordinator routes MAJOR fixes, then 0.7.0 build + push.
MB-4 PASS (runner 26): boss rules fully game-checked. Runner 26 queue empty (idle).
**Opus max review DONE (r1): 5 MAJOR, 0 CRITICAL** (opus_max_review_0.7.0.md). Fixing: #1 solo/co-op-only must-beat
never clears + #3 l-boss-more listener -> r18; #2 wasm examples lack builds + package check, #5 publish_snapshot
excludes Dana's code (decided: exclude by prefix) -> r12; #4 resizeLevel skips music zones -> r9. Then 0.7.0 build+push.
#2 + #5 DONE 0b77494 (r12). #4 DONE 9578563 (r9). #1 + #3 DONE a3c5068 (r18: solo/co-op-only must-beat refused at build). ALL 5 FIXED.
**RELEASE 0.7.0-SUPERALPHA PUBLISHED (r12):** release/0.7.0-superalpha e95f7f8, main c1755c4; 7z 50,085,950 B md5
c8b7ca1f, zip md5 73e9793d; snapshot 04534d8 pushed to diabloterrorgf/Castlevania-Harmony-of-Despair-Tools; GitHub
pre-release v0.7.0-SUPERALPHA (7z+zip). Not installed. Worktree work/release070 still there (junctions inside). User 2026-12-03: Dana's code may stay in GitHub history as an old example, but no release carries her .hodmods: the 0.6.1 release 7z/zip (which had all five by mistake) were replaced with repacks without them (originals in dist/original_0.6.1_assets/). NOTE for the release: work/publish holds a TEST snapshot 1ba53f3 (from 55df854) on top of
origin/main 71c8f7d: drop it (reset work/publish to origin/main) before the real --ref release/0.7.0 --push. The
0.6.1 snapshot already on GitHub contains Dana's folders (shipped with her OK then); 0.7.0 removes them going forward.
Unchecked-in-game release risks: music zones, six newer host templates, boss rules online. Minor shot_path note (r6): a right-moving pathed shot outlives the room
(game cull only left/top?); mods should end it (hod.shot_end / bounded path); mention in the spec when next touched. Blocked on the user/2 PCs: 236 JP + loopback, YK6, net delivery, online.
Runner 25 (a67fe63): Fuma rounds 1+2, H2 rerun/H1/C1, GC1 done; next hit census, MB-0..8, 238, K10 G5/G6, TINT, overlay,
CV-G, EM 237/163/236, YK. TRAP: play_chapter fast start overwrites the copy's dxgi.dll with tools\bin's BF240EF3; copy
the test proxy in after it (runner 25 auditing tonight's PASSes for this). Fix of play_chapter -> r12 local_a6bd8bea (Sonnet).
Fuma round 2 (r16): FT1.1/1.2/2/3/6/5 + GC1 PASS; open: third kill (Decapiclops unhittable after y writes; base point).
Proxy audit (runner 25): behaviour runs VALID; em_boss.py runs INVALID (233, 234, 236 x3, boss1/2/3/normal of runners
22-24 ran BF240EF3) -> requeued; FT5 to rerun with MB (Fuma ran BF240EF3). Fixed 7a4cac4: play_chapter --proxy <file> / --keep-proxy, md5 logged
(default still replaces, for Play; r12 done, idle).
Lua/WASM parity (r13): e0e3618, 71365db, ed4daf1 (debug view, charhost, enemy/shot calls, object/char events to WASM);
483deb0 no mod converted. Boot check out_par3 f821883e queued. r13 doing stage 5 (input, net receive, answered events)
+ an in-game WASM test mod for the owed WASM-call checks.
Fuma trio DONE (r16, idle): all game checks PASS incl. FT5 on boss_rules proxy; 9e550e0 guide note (Decapiclops needs a
reachable room). Unchecked: boss chest appearing, online. Release: make sure test clone rt4jf / zz_test_* levels don't ship.
Runner 25 (6e0ce32, 645022c): par3 boot PASS (f821883e, AOT tier live); MB-0..3,5..8 + FT5 PASS; open MB-4 (no DLC
placement, r18), boss chest not visible in strips, H2r whip FAIL not reproduced (r11). Owed: WASM-call checks (r13 mod).
Pure kinds (r11, cb14d98): H2 nosub PASS, C1 PASS, H1 partly (no enemy shot reached the player). Owed: noshot vs a
real enemy shot, shield-guard census tuple, 7d shot_path (runner 25 queue).
**RUNNER 26 = r17 local_cfbe9ef0 (Sonnet)** takes the queue from runner25_HANDOVER.md (coordinator notes folder);
runner 25 local_fdcc581f hands it the lock, then retires. H2 rerun PASS x2; MB-8c: Puppet Master face close-up still
plays (to r18).
Boss rules game checks DONE (r18 ddcdf36): MB-0..3,5..8,8c + FT5 PASS; empty-slot experiment reverted (Puppet Master
close-up is its own entrance, can't be fully secret). r18 now looks at: no boss chest on clear in the test level (even
unflagged). MB-4 owed (runner 26).
Parity stage 5 b0ffb97 (r13): answered events via answer() import, input, draw_body, net_on; proof mods wasm-parity +
wasm-host queued with runner 26 (out_par5 CFF84713). r13 adding a WASM enemy proof mod; net delivery owed (2 PCs). Done fcac5d3 (zz-wasm-enemy, queued with runner 26;
start via Loader Start/Play for HOD_BEHAVIOUR). r13 finished, idle.
Boss chest: not a bug (gimmick x whole px vs enemy x half px; runner looked at the wrong spot); MB-CH PASS e92d729.
r18 done apart from MB-4 (runner 26).
Runner 26 (e9d1905..73b06eb): EM 233/234/238 PASS, 236+237 PARTIAL, 163 FAIL (walls-off clones fall through floor) ->
r16; WASM parity/host PASS, wasm-enemy PASS to kill, dying INVALID (clone art path missing) + debug view n=0 -> r13.
r16: 163 = designed (walls off + gravity on falls; doc 8f43670, recheck with gravity off queued); 237 harness offset
(recheck queued); 236 only recorder gap. No engine bug.
r13 3db08e6: module-clone "art": "template" (Bat sheets copied from player's DLC 04) fixes wasm-enemy's invisible bat;
rerun queued. Debug view n=0 is by design (500 ms arm; README fix 53f8b9c) = PASS. r13 done; wasm-enemy rerun PASS 5ca555f (parity fully game-checked except net delivery, 2 PCs).
EM rechecks 9be9c0c: 237 PASS; 163 (walls+gravity off) matches the landing-wait warning, nothing to fix. Owed: Glasya
state 4/5 near the player, 236 recording + JP twin. r16 idle.
Hitbox overlay (r9 local_976a5ffc): F9/F1 FAILs fixed 968c9a8 (hod.key counts quick taps; pad toggle = 1 s left-stick
hold); recheck ALL PASS (runner 26). Owed: F2 frame time, shield guard box; hurtboxes now drawn over the fill 890dab0: ALL PASS incl. F2 (no cost) + shield guard box. Overlay DONE (r9 idle).
Character Viewer CV-G1..3 results 0fe3126 (r8). Open: game draws a hurtbox on 365/415 Soma frames with no art box ->
RE of 8244A450 by r3 local_57109f14 (Opus): solved d14da54 (per-character default box entity+0x980, ctrl entry 164,
standing/crouched); viewer draws it 2a60740 (all 12 incl. Richter, r8); runner 26 size check queued.
Yoko dive kick (f17c690; owner equip-move-scripts, retired): YK2-5 PASS 0ac0e91, YK6 needs 2 PCs. Nothing to fix.
CV-G2 partial, G3 skipped (r8). Runner 26 left: hurtbox size check, H1 enemy shot, 7d, MB-4, 236 loopback/JP.
Runner 26 (03a3f00, f8ac28b, cb81b61): H1 noshot PASS, default hurtbox idle/crouch PASS. **7d shot_path "sine" CRASHES
the game (2/2, exe+0x224EE3 / +0x1AE81CD) FIXED fb15572 by r11 (wrapper vs module object offsets); 7d rerun ALL PASS on proxy_e35a94c (421da9eb)**; also hitfilter-noshot.hodmod has an empty builds list.
Runner 26: TINT-1..5 PASS 0bc643b, K10 G5/G6 PASS, overlay b085aef PASS. To r12: prismatic-plodders manifest lacks
"builds" (Loader refuses it); play_chapter.py:536 sets HARMONY_MNK_MODE=true (breaks the no-mnk rule). Fixed 152b436 + 736a6db (builds lists in 9
examples, pack_hodmod default; play_chapter --no-mnk, test launches must pass it). r12 done. Pre-existing: test_cotm_enemies_mod 1 FAIL from an uncommitted
make_hodmods.py version bump (someone else's).
**Game tests need the user's
OK:** boot check of toolsin proxy bf240ef3 (b81ad8a), host checks per `HOD_PROXY_START_HERE.md`, D7-1..5, guest-code boot on game_setup_v060, 7c two-PC online, R9-1..6, Ch6 art, music zones (MUSIC_SWITCH.md),
solid cells, glyphs/nathan v9. History: `MAIN_COORDINATOR_HISTORY.md`.


- **Releases:** 0.6.1-SUPERALPHA (2026-12-02, branch `release/0.6.1-superalpha` 1d70318, worktree `work/release061`;
  main 9c7d782) and 0.6.0-SUPERALPHA (2026-12-01, branch 37e0760; main 1af2bc0). Outputs in `dist/` (zip, 7z,
  `github-release-*`, `RELEASE_NOTES_*`, `DISCORD_*`). Details and the recipe: `RELEASES_START_HERE.md`.
  0.6.0 was built from main (the whole Unreleased list); 0.6.1 is 0.6.0 plus cherry-picks.

## Old sections 2-4 of the start-here file (replaced 2026-12-06 by the old-version clean-up)

Verdicts: 0.7.3 -> 0.8.1 is the latest release; "release proxy boot check owed" done (0.8.1 proxy game-checked);
"4 game tests owed" (Editor music) PASS 2026-12-05; Sound memory "release-build test pending" tested 2026-11-29;
Charlotte "two mods together never tried" PASS 2026-12-05; spec "v0.2-v0.17" is now v0.2-v0.30+; Dana: PRs #1-3
closed 2026-12-06, nothing waits on her, `answers_for_dana.md` moot; "0.6.x release proxy's boot check", the
runner19 / release_game_check_2026-12-01 lists and scripted CotM v4 are superseded by TEST_STATUS_INDEX.md
(rebuilt 2026-12-06 from every untested list) and owed-game-tests.md; "built-in mod updates with Dana's v8 files"
obsolete (her mods no longer ship); WASM step C4: the `compile` key shipped, pure functions still wait;
two-PC Steam test: now via Windows Sandbox, still owed.

### 2. Current state

- **Releases:** latest published 0.7.3-SUPERALPHA (2026-12-04; main b048674). 0.7.2 was published and then cancelled by the
  user but kept on GitHub. Earlier releases, the recipe and the outputs in `dist/`: `RELEASES_START_HERE.md`.
- **Nothing pushed.** GitHub gets a cleaned snapshot per release (`publish/publish_snapshot.py`) only when the user
  says to push.
- **License: GNU GPLv3 or later** for code (since 2026-11-29); docs and research data CC BY-SA 4.0 (`LICENSE-docs`);
  releases up to 0.5.5 stay 0BSD. `NOTICE.md`: Dana's (danacrysalis) ported parts are under Dana's MIT License. The
  GitHub release leaves Dana's five ported `.hodmod` files out (`tools/make_github_release.py`).
- **Working tree:** `projects/test_level.json` is a local test level; leave it. `projects/ch1_remake.json`, the
  `zz_test_*` / `feat_test_*` projects and `tilesets/collision_shapes/`, `tilesets/zz_layout_test/` are local test
  files, never committed.
- **Test lock:** `C:\Users\<you>\Desktop\COMPUTER_TEST_LOCK.md`.
- **Shared index:** private-index commits leave git's shared index stale ("MM"/"D " in `git status`); ignore it and
  always build a private index from HEAD.

### 3. Area handovers (read the one for your task)

| File | Area | State |
|---|---|---|
| `RELEASES_START_HERE.md` | how releases are built, 0.5.x fixes, worktrees | releases up to 0.6.1 and the recipe; 0.5.0-0.5.2 investigation log in `releases/` |
| `CVHDMODS_START_HERE.md` | Dana's mods ported into the Mod Loader; the **Lua/WebAssembly behaviour API** spec | spec v0.2-v0.17 settled; v0.18-v0.20 pending v0.21 (majors listed at the spec's end), in `docs/research/behaviour_api/` |
| `HOD_PROXY_START_HERE.md` | `dxgi.dll`: redirects, feature hub, Nathan/glyph/rod/familiar features, behaviour engine | engine, WASM AOT tier, character host; release proxy boot check owed (its status block) |
| `EDITOR_MUSIC_AND_PLAY_START_HERE.md` | the save's per-chapter music key, Mod Loader "to update", Play's start setup, the "plain mod" rule | done; 4 game tests owed |
| `LEVEL_EDITOR_START_HERE.md` | the editor itself, Extended collision, Hard strength | done; accepted limits listed |
| `ENEMY_MAKER_START_HERE.md` | clones, from-scratch enemies, the clone kit | M5 (own projectiles, sounds, bosses) open |
| `MUSIC_PACKS_START_HERE.md` | the Music tab, .hodmusic, XACT/xma2encode, ffmpeg | edits after import not heard in game; xma2encode untested |
| `SOUND_MEMORY_START_HERE.md` | the Bigger sound memory mod | release-build test pending |
| `CHARLOTTE_MODS_START_HERE.md` | triple jump and jump kick mods | the two mods together never tried |
| `MODLOADER_DLC_START_HERE.md` | DLC codes DLC-0..10, names over 42 chars, the content-folder box | upstream Wrexxial issue drafted; dropped by the user 2026-11-30 (not filed) |
| `DANA_REQUESTS_START_HERE.md` | Dana's notes after 0.6.0: bug A and item B done (0.6.1), open requests 1-7 | answers not sent yet |
| `TIME_LIMIT_START_HERE.md` | the Custom time limit mod | see its file |

The guides for mod makers ship in the package's `docs\` folder: `docs/HODMOD_REFERENCE_FOR_AI.md` (every field, rule
and error of a `.hodmod`) and `docs/MARKUP_AND_BUILD.md`. Dana's hand-back is `docs/research/DANA_HANDBACK.md`
(section 3: what we fixed in each of Dana's mods). Other research notes are in `docs/research/`.

### 4. Open tasks, in rough priority order

1. **Dana's requests** (`DANA_REQUESTS_START_HERE.md`): all built except 2 (Defensive Gear card slot: needs a game
   capture, D7-5), 3 (Nathan's per-frame whip boxes: Dana's mod, left to her) and 7's Charm crash (waiting for Dana's
   log). Fixes for her mods go to PR DanaCrysalis/CVHDmods#1; `answers_for_dana.md` not sent yet.
2. **Game tests owed** (each needs the user's OK and the test lock): the 0.6.x release proxy's boot check first (every
   proxy build gets one); then the lists in local_b0e9c068's runner19 handover and local_876cf27e's
   `release_game_check_2026-12-01.md`; built-in mod updates with Dana's v8 files; scripted CotM v4.
3. **WASM step C4** and the manifest `compile` key: session wasm-compile-c4 started 2026-12-02.
4. **CotM enemies to the Enemy Maker** (later; they ship scripted and untested in game).
5. **Online:** a real two-PC test over Steam with the user and a friend (`MODLOADER_DLC_HISTORY.md` section 8).
6. **Known bugs:** `docs/research/proxy_notes/KNOWN_BUGS.md` is the current list (2026-12-06). The 0.5.0 items
   (Nathan's Tackle and shots, the collision lock) are fixed or obsolete: `KNOWN_BUGS_HISTORY.md` next to it.
7. **Catacombs stage:** not recreated (user's choice); the deliverable is the mod enemies and items in the editor.


## Coordinator 14 -> 15 status block (2026-12-06 ~15:30, moved out 18:40)

**2026-12-06 ~15:30 KST, coordinator 14 -> coordinator 15 (user asked for a new main coordinator).**
- **Released:** 0.8.0-SUPERALPHA and 0.8.1-SUPERALPHA (v0.8.1, snapshot dcfeae1). The 0.8.1 fixes: Odyssey's
  hod.sprite per stage and Martial Arts footer, Ender Belmont's instance 2 mod items, and per-instance saves with
  Copy. All are game-checked. main is 388752f9; nothing since 0.8.1 is pushed.
- **In flight, the API batch:** the master `local_d351ca23` builds and commits on branch `api-batch-1206` in
  `work/itemname_wt`. That branch has item_name (v0.33, also on main), gravity, subweapon_cost, enemy keys and the
  save_slot menu-event fix.
  - Reserves 30-40 each write one call on their own `api-<call>` branch (`work/api_plans_1206/BUILD_BRIEF.md`).
    Some are done: grant_item 18478c02, menu_value e7e9766d, menu_draw part 1 b50e049b, parity 5d3b8aba, martial
    launcher ec889570.
  - The user's rule: one batch review after everything is built (Opus for the hook code; the first pass of 31-40
    was written on Sonnet). Then main, then one combined game-check brief, which needs the user's OK.
  - Plans and the audit: `work/api_plans_1206/`, `work/api_audit_1206/NOT_BUILT.md`.
- **Idle reserves:** 41 local_d5ec75f5, 42 local_92705b10, 43 local_315a0afa, 44 local_248fb9ee, 45 local_96ef574b,
  46 local_a0d8eb28, 47 local_1bb9d912. The cards for 48-50 are unstarted.
- **Done 12-06:**
  - Cleanup: the shared checkout and index were reset to HEAD; the backup is in `work/cleanup_1206/`.
  - The old hotfix worktree was removed, and Dana's PRs #1-3 were closed on GitHub (merged in our tree earlier).
  - Simon's whip research: `work/simon_whip_1206/FINDINGS.md`.
- **Open:** the netem matrix (skipped by the user) and ST6b. The `CHARACTER_PARTS_DESIGN.md` note still calls
  ctrl+608 "whip levels"; the user wasn't asked about fixing it.
