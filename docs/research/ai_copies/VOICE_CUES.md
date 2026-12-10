# Voice cues by name from the AI (`voice "VX_..."`): design read, 2026-12-08

**Status:** built 2026-12-08 as designed (EXT 49; hodai_sound.h kSoundTable / table_ok / voice_entry_ok, hodai_exe.h
Services::voice, hodai_engine.cpp voice_code, hodproxy.cpp voice_ok; compiler, preview, Persephone's preset;
work/ai_voice_1208 tests). Game checks owed: C-em-ai-voice.

T-em-ai-voice. A script action that plays a base-game voice cue by name at the enemy, as Persephone's state 10 does
(VX_PROS_ATK, `bl 0x825993B0` at 0x82344B38). Static reads of the guest image through `tools/ppc.py`, 2026-12-08.
Tags: [seen] read in the code; [unconfirmed] needs a game check; [design] a choice made here, not a game fact.

## 1. The game's calls [seen]

- **`sub_825993B0(const char* name, const float* pos, int force)`**, the play by name at a position. Gate: unless
  `force` is non-zero, it plays only while the stage manager `*0x8291D9C8` has flag 0x1000 at `+8` (the null test and
  the reads at 0x825993C8 / 0x825993D4 / 0x825993D8, the same words `hodsnd::code_ok` checks). If `name[0] == 'V'`
  it goes through `825919B0` (the voice-language swap below), else `82591818(name, 0)`. A cue handle back
  (`gen << 16 | slot`), -1 when nothing played; then `82591D70(handle, pos)` puts it at the position.
- **`sub_82239218(const char* name, int x, int y, int force)`**: makes the position vector from the two ints
  (`fcfid`, floats on the stack) and calls `825993B0(name, &pos, force)`. The engines already call it
  (`hodsnd::kPlay`, own sounds, EXT 43) and its prologue is in `hodsnd::code_ok`. **The voice action uses this one**:
  no float vector to build. The only difference from the original is that the position is floored to whole px (the
  original passes its `+0x58` x/y floats as they are). Nobody can hear half a pixel.
- **`825919B0`, the swap:** with the voice-language flag `*0x8291CB84 == 0` (English) a name starting `VXJ_` becomes
  `VX_` + the rest. With the flag set (Japanese), a name starting `VX_` becomes `VXJ_` + the rest. Any other name stays
  as it is. The new name goes into its own 0x90-byte stack buffer (`r1+0x50`, frame 0xE0). Then `82591818(buf, 0)`
  plays the first loaded bank cue of that name. The caller's text is only read, never written.
- **Why `sound N` can't do it:** `sound N` is `sub_82250AD8` -> `82599310(id, &pos, 0)` -> `82591790`. That copies
  the table name `0x821091C0 + id * 0x80` (ids < 0x1683) and calls `82591818` straight, **without the swap**. So
  `sound 417` (VX_PROS_ATK's id) asks for the English cue name even with Japanese voices on. [unconfirmed: plays
  nothing then, if the loaded VXJ_ bank's cues are named VXJ_..., as hodai_sound.h's notes say.] With English voices
  `sound 417` might already play it. The action is still needed for the Japanese case and so that scripts can write
  cue names.
- **Persephone's own call** (0x82344B20..0x82344B50): `r3 = 0x821E4BC8` ("VX_PROS_ATK", her own copy of the
  string), `r4` = the stack copy of her `+0x58` (x, y floats), `r5 = 0`. Then `82599310(0x4A, same pos, 0)`, her sound
  74.

## 2. Where the names come from [seen]

- **The game's sound table** at `0x821091C0` (0x1683 entries of 0x80 bytes, NUL-terminated names) is the list
  `tools/hodlib/game_sound_ids.txt` holds (its line 3 is id 0). 2,646 of its 5,763 names start `VX_`. VX_PROS_ATK is
  id 417 (0x821091C0 + 417 * 0x80 = 0x82116240, where `ppc.py str` finds it). Every by-name cue the ai_copies docs list
  is in the table: VX_ASH_WARAI 558, VX_MAJO_TAME 405, VX_ECTOPLASM_OUT 398, VX_DRA_WARAI1 648. Their SE_ names are in
  it too (SE_EN_ZOMBI_COME 201, SE_BS_GEGOS_JUMP 330).
- **Per base:** each base's voices are the `VX_<BASE>_...` names in that file (Persephone: VX_PROS_ATK, VX_PROS_OUT,
  VX_PROS_LETSGO, VX_PROS_WELCOME, VX_PROS_SKIRT). The ones a base's own code says are in its ai_copies doc ("voices
  by name"). The compiler does not limit a base to its own names. Any `VX_` name in the table is allowed, and plays
  only if its bank is loaded (next point).
- **Loaded or not:** `82591818` looks in the banks loaded right now; a name whose bank is not loaded plays nothing (no
  crash, `825993B0` returns -1). **Build-time finding (2026-12-08, a byte search of the install's 94 .xsb files):**
  VX_PROS_ATK and VXJ_PROS_ATK are cues of `data/sound/SE_Presets.xsb`, the preset bank that `sound N` plays from
  (hodlib/gamesounds.py), with 44 other enemy voices in both languages: VX_ARIORU_ATK / _DAM / _OUT,
  VX_ECTOPLASM_OUT, VX_FRANKEN_ATK / _DAM / _OUT, VX_FROZEN_ATK / _OUT, VX_HARPIE_OUT, VX_MAJO_LIGHT / _OUT / _TAME /
  _VOLT, VX_MOLDCORPS_OUT, VX_MUMMY_OUT, VX_PROS_ATK / _LETSGO / _OUT / _SKIRT / _WELCOME, VX_RERAIE_ATK1-3 / _OUT,
  VX_SPECTOR_OUT, VX_SUCB_ATK1-3 / _LAUGH / _OUT / _TEMP1 / _TEMP2, VX_ZONBIE_COME / _OUT (and the players'
  VX_*_SELECT). [unconfirmed, likely] the preset bank is loaded in every stage (custom chapters' `sound N` play), so
  these voices play anywhere. Others live in their own banks (VX_ASH_* in `VX_ASH.xsb` / `VXJ_ASH.xsb`: the boss
  banks, loaded per chapter) and play only where that bank is loaded. The game check in section 6 confirms it for
  Persephone.

## 3. The name string in guest memory [design]

- **No copy.** The compiler turns the name into its table id, and the engine passes `r3 = 0x821091C0 + id * 0x80`,
  the game's own read-only table entry (below 0xE0000000: no host offset). Neither callee writes it, and the swap
  copies it into its own buffer. So there is no stack scratch, no length limit beyond the table's 0x7F, and no text
  in the program.
- **Fail closed:** before the first call the engine checks that the entry at that id starts `"VX_"` and has a NUL
  within 0x80 bytes. It also needs the `hodsnd::code_ok` words to have passed, which cover `82239218` and the gate in
  `825993B0`. If either fails, the action does nothing, as with the other EXT actions. One more check worth making
  once: the two words of `82591790` that build the table address, `0x825917AC: 0x3D608211` (lis r11,0x8211) and
  `0x825917B4: 0x396B91C0` (addi r11,r11,-0x6E40) [seen]. They show that the table is still at 0x821091C0.
- **The other way** (rejected): copy the name to `lib.frame() + kArgs` as EXT 43 does. That would let names outside
  the table be played, but the program would have to carry text, and every base cue the docs list is in the table.

## 4. Engines

- **EXT id:** the next free action id, **49** if nobody takes it first (48 is `own_state`, Reserve 219's current
  build; check `EXT` in hodlib/enemyai.py when building). One argument: the table id. It shares the `e.snd`
  rate cap with `sound` and `own_sound`.
- **hodai_exe.h (base-game copies, through the proxy):** a new `Services` member,
  `GuestFn voice = nullptr;   // sub_82239218(name, int x, int y, force 0)`. The proxy fills it as it fills
  `own_sound` (hodproxy.cpp near 2840): `if (g_bcx.snd_ok) s.voice = g_bcx.snd_play;`. `snd_ok` already includes
  `hodsnd::code_ok`. The action:
  `case 49: if (sv.voice && e.snd.allowed(e.vm.frame) && std::isfinite(a0) && a0 >= 0 && a0 < 0x1683 && voice_entry_ok(base, uint32_t(a0))) call_f(sv.voice, 0x821091C0u + uint32_t(a0) * 0x80u, floor(x), floor(y), 0, 4, 0.0);`
  `call_f` takes four integer arguments, so the fourth is force 0: n = 4, not 3 as for `sound`.
- **hodai_engine.cpp (DLC copies):** the same as EXT 43's call (lines ~1928-1945). Gated on `room()`,
  `g_snd.code == 1` (hodsnd::code_ok passed) and the entry check. It does not need `g_snd.count` or `bank.ready`:
  it uses the game's banks, not its own. `r3` is the table address, r4/r5 the floored x/y, r6 0, then
  `REX_CALL_INDIRECT_FUNC(hodsnd::kPlay)`. **Gap:** `g_snd.code` is set only in the HAIS path (line ~491) when the
  clone has own sounds. The voice needs `hodsnd::code_ok` checked once on its own, for clones with no Sounds list.
- **engine_version:** the new action changes the engines' hash, as every EXT addition does.

## 5. Script syntax, compiler and preview

- **Syntax:** `voice "VX_PROS_ATK"`. One string, a name from the game's sound table that starts `VX_` (a `VXJ_`
  name is refused: the swap picks the language itself). Errors: not in the table -> "no game voice named X";
  not `VX_` -> "voice takes a VX_ name; for other game sounds write sound N".
- **Compiler (hodlib/enemyai.py):** `EXT["voice"] = (49, 1)`, and `"voice"` added to `EXT_ACTIONS` (~line 125:
  `parse_action` sends only those to `_ext_action`, ~705; without it: "unknown action 'voice'") and to the actions'
  help / argument table (~210, beside `"sound": "N"`). In `_ext_action`, before the generic path, refusing anything
  but one `str` argument, `voice` with one `str` argument
  looks the name up in game_sound_ids.txt (load it once; the id is its line index after the two comment lines) and
  emits `("ext", {"id": "voice", "args": [("num", id)]})`. A `sound "NAME"` is still the enemy's own sound
  (EXT 43), so the keyword stays separate.
- **Preview (`enemyai.py` ~3324):** add `"voice"` to the event names, so the trace shows `("voice", 417)`. An editor
  label can show the name from the id. The preview plays no audio, as with `sound`.
- **Persephone preset (`ai_originals/basegame_pros.json`):** in state 10's attack, at the tick it plays sound 74
  (55/60 s in), put `voice "VX_PROS_ATK"` just before `sound 74`, as her code does.

## 6. Checks owed (game, through a Game-sense kit)

1. With English voices: a Persephone copy in a custom test level says VX_PROS_ATK with sound 74, once per attack (by
   ear; or read the cue slot count in 82591818's table). This tells whether her bank is loaded outside her chapter
   (section 2).
2. With Japanese voices: the same copy says the VXJ_ version (the swap works through `82239218`).
3. A clone with no own Sounds list (DLC engine) says a voice too (the code_ok gap in section 4 is fixed).

## 7. Which cue played: the cue slots (code read 2026-12-08, T-gs-voice-check) [seen unless marked]

- **`82591818(name, r4)`**: `825CE970(name)` claims a slot, then `825CEA80` queues the start. Then it picks the
  category from the name (`BGM_` 1, `VX_` / `VXJ_` 0x11, others 5) and copies the category's name (table 0x82104D60 +
  category * 0x80, `8258FD40`) to the slot's +0x86. It returns the handle, or -1.
- **`825CE970`**: walks the slot table `[0x8291CCD4]` (count `[0x8291CCE0]`, 0x364 bytes a slot) for the first slot
  whose +0 is 0. It sets +0 = -1, copies the name to +6, and sets +4 = the start counter u16 `[0x8291CCCC]` + 1
  (back to 1 after 0x7FFF). The handle is `+4 << 16 | slot`. The copy is `strncpy(+6, name, strlen(name))`
  (`82755D90`), so no NUL is written. A shorter name over a longer one keeps the old tail unless the slot was cleared
  (not read), so readers match a name as a prefix.
- **`825CEA80`** only posts message 0x80000001 (handle, the name) to the sound thread (`825CCDE0`). Whether a loaded
  bank has that name is decided there.
- **So a slot shows the name a play asked for**, after `825919B0`'s swap. For `voice`, by-id `sound N` and the
  game's own by-name plays alike, that tells the voice language. It doesn't show that a loaded bank had the cue.
  [inferred: the sound thread frees the slot (+0 = 0) when the cue ends or isn't found; the name stays until the slot
  is claimed again]
- **The slot with +4 == the counter** is the newest start. A start number seen in many samples is one start.
- **Game-sense** (`tools/hodsense`): `read cues` / `watch cues` with `name` (one name or a list; hs_sound.cues), and
  `cue_starts(value, name, before)` in expects. Kit em_ai_voice watches both language versions while its autoplay
  runs, because slots are reused and one read afterwards could miss a start. A `read cues` just before is the baseline,
  because a freed slot keeps its name. Its Japanese launches use the voice-language
  mod. The wav stays for whether it is heard.

## Draft for AI_ENGINE_SHARED_RULES.md (section 9)

> ## 9. Voice cues by name (`voice "VX_..."`, all copies; design 2026-12-08, build owed)
>
> T-em-ai-voice, ai_copies/VOICE_CUES.md. EXT 49 (or the next free id), one argument: the cue's id in the game's
> sound table (0x821091C0, 0x80 a name; tools/hodlib/game_sound_ids.txt). The engines call `sub_82239218(table +
> id * 0x80, floor x, floor y, 0)` (hodsnd::kPlay), which calls `825993B0`. That swaps VX_ / VXJ_ to the voice
> language and plays only while the stage runs. Passing the table entry needs no copy and no text in the program.
> The engine checks the entry starts `VX_` and that `hodsnd::code_ok` passed, else nothing plays. It shares the
> `sound` rate cap. `sound N` can't stand in for it, because `82599310` skips the language swap. A voice whose bank
> isn't loaded plays nothing; whether a base enemy's voice bank is loaded in a custom chapter is still to be
> checked in the game.
