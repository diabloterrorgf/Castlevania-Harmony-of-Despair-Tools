# Cast router: build plan for option 2 of T-charmods-mix-mechanics (2026-12-15)

**Status:** step 1 (data) done 2026-12-16; step 2 (router) written and tested offline 2026-12-21, "Step 2 as built" in §8.1; step 3 (entries 112 / 283) written and tested offline 2026-12-21, "Step 3 as built"; step 4 (loose ends) written and tested offline 2026-12-21, "Step 4 as built"; step 5 (Loader and Builder) 2026-12-22; step 7 (the kit) written and checked offline 2026-12-22, "Step 7 as built", not run. Option 1 (`mix-mechanics`) has landed in the fork.
A custom character casts souls, glyphs, spells, dark magic, spirits, Maria's skills and subweapons of other characters. The
equipped item decides whose cast runs. Design: [CHARACTER_MIX_MECHANICS_DESIGN.md](CHARACTER_MIX_MECHANICS_DESIGN.md) §4.2 item 4;
this plan replaces that item where the two differ (§1). OpenHoD only.

**Evidence.** Everything was read in code, offline; nothing has run in the game.
- Tags: **[code]** read in decompiled code or source, **[data]** read in game data, **[doc]** from a note, **[inferred]** follows but
  not traced, **[open]** not proven (all listed in §9). A table headed [code] is [code] except where a cell says otherwise.
- `8xxxxxxx` = exe function (title update 2). `0x1xxxx` = rva in the **plain** player module; Soma's unless another is named.
  Title update 2's module code sits at other rvas (design note, "Evidence"), so code must read the addresses from the vtables.
- "Entry N" = word N of the ctrl vtable. "Slot N" = the state object at ctrl+92+4N. Offsets are decimal unless written 0x.
- Fork files are those of `mix-mechanics` at 5adbad6. The research read 7cba077; the one difference that matters here is that a
  function is now replaced with `guestfn::Set`, for calls from the exe and from the module alike. New answers must use it too.
- **Host** = the character's own template. **Donor** = the template whose cast runs.

## 1. What the research changed

| The design says | What the code does |
|---|---|
| Casts run in states 23 and 25 | **State 25 is never entered**, in any of the 12 modules. An air cast stays in states 11-16, whose updates call slot 25's object directly (0x1D518 for 11-14, 0x1D028 for 15 / 16). Nothing may be keyed on "current state = 25" [code; calls with a computed state number were not followed] |
| Donor objects sit in two script slots | They don't need slots, and wouldn't fit: seven donors make 14 objects, a host has 9-16 free slots. They go into the engine's own guest memory (§3.2) |
| Redirecting enter / update / exit is enough | It isn't. Host code also reads and copies **fields** of its own slot-25 object (§3.3) |
| The states ignore the class in ctrl+316 | Alucard's updates read it (0x11EE8, 0x12C10). It must keep the donor's class during the cast; it does |
| Entry 283's refusals are by index | Jonathan's (0x11500) tests the **weapon type**, which is 1 for many foreign items. He would refuse them in the air |
| Remaps apply "while a donor is active" | The borrow's remaps look at the current state, which is 11-16 in the air. The donor's request is recognised by its return address instead (§3.5) |
| R2: do a foreign shot's art and sounds load? | **Art: yes**, the equip call loads it by item type (`8245A400`). **Sounds: yes** as far as read; only the voice is silent (§5.3) |

## 2. How a cast runs today

### 2.1 From the button to the state [code]

1. `824470B8` (player update) calls the skill button `82450C88`. Pressed 0x80 plus a direction picks equipment word 8-11 = kind 2-5.
   It checks MP against `823CA298` and calls **entry 112** (0x150B8) with kind, index, class and weapon type.
2. Entry 112 refuses when a request is waiting (ctrl+604 ≠ 6), entry 250 says busy, the kind's cooldown (ctrl+504 + 4·kind)
   runs, entry 283 says no, or the current or next state takes no attacks. On yes it writes ctrl+604 (kind), +312 (index),
   +316 (class), +320 (weapon type).
3. **The MP is paid at once** (entry 37). There is no refund.
4. The same frame's state update turns +604 into +608 and asks for state 23 (ground), 24 (crouch) or runs slot 25's enter
   (air). The base update (0x141F8) then sets +604 back to 6, whether or not a state took it.

| Place | When the enter runs | Who calls it |
|---|---|---|
| Ground | next frame | base update, through slot 23 |
| Crouch | next frame | state 24's enter (0x11B88) writes ctrl+572 = 23 and calls slot 23's enter |
| Air | same frame | states 11-16; also Soma 38, Shanoa 37 / 38, Julius 41, Richter 39 / 40 |

**The class is right at every enter:** only entry 112, entry 115 (remote copies) and the constructor write ctrl+316.
**A cast can't start during a cast** on the owner's machine: entry 250 (0x163D0) is busy while ctrl+608 is 2-5.

### 2.2 What each donor's cast does (kinds 2-5) [code]

| Donor, class | 23: enter / update / exit | 25: enter / update / exit | Motions | Shot queued | Special |
|---|---|---|---|---|---|
| **Soma** 3 | 0x115C8 / 11898 / 119B8 | 0x11F88 / 12250 / 12370 | 239, 240; souls 28, 34: 223 | in the update, from 0.1835 s; 28, 34 at the enter | 28 and 34 are tied shots (§2.4) |
| **Shanoa** 6 | 0x11668 / 11838 / 118A8 | 0x11B68 / 11D38 / 11DB8 | 73, 75 | enter | asks for Magnes (37); lands from 75 into 73 (§3.3) |
| **Charlotte** 5 | 0x116A0 / 117A8 / 117C0 | 0x11920 / 11A58 / 11A70 | 239, 240 | enter | not 1, 3, 17 in the air; 9 is tied; component 9 |
| **Alucard** 4 | 0x11B08 / 11EE8 / 12090 | 0x12728 / 12C10 / 12D00 | 8; index 2: 239 | enter; index 2 in the update, from 0.333 s | air: only 1 and 3, with a 1 s cooldown; 2 held: class 3 index 3; component 4 |
| **Maria** 8 | 0x114D8 / 115D0 / 11678 | 0x117F8 / 118E0 / 118F8 | 239, 240; 4: 222 | enter | not 4 in the air; 4 (Hymn) ends by its own timer at 4.727 s |
| **Yoko** 7 | 0x112C8 / 113B0 / 113C8 | 0x11518 / 11608 / 11620 | 239; 1: 222; 2: 223, also in the air | enter | none |
| **Simon** 2 | 0x113A8 / 11468 / 11488 | 0x115F0 / 116A8 / 116C0 | 239, 240 | enter | none |

### 2.3 What the donor's code needs from the character

| Need | Answer |
|---|---|
| Control block fields | Only the common part. None of these donors' casts reads or writes ctrl+840 or above, or +756..+768 [code] |
| Object | 44 bytes (Shanoa, Charlotte, Maria, Yoko, Simon), 48 (Soma), 52 (Alucard). +4 ctrl, +8 entity, +12 input. Alucard's 23 reads +44..+51, which his init leaves unset: they must be 0 [code] |
| Host's ctrl entries | Same code in all modules, except **279** (voice: 0 for a foreign class, so silent) and 164 (Magnes' anchor point) [code] |
| Other module code and data | Donor helpers that touch only the object, the ctrl, the entity and input; constants; the donor's two allocator words: its shot queue (ctrl+420) grows with them, so they must equal the host's. `borrow_one` compares them, `donor_load` only checks that the donor's is set [code] |
| Capability bits | Charlotte 0x10 and Alucard 0x20, for a visual effect only (components 9 and 4). Shanoa 0x4 only with Magnes. The others none [code] |
| Art | The **host's** animation for the motion number. Missing on some frames (§5.2) [data, plain modules] |
| Sound | Maria plays effect 32 (whether her bank must be loaded for it is [open]) and, for Hymn, cue 30 of the host's voice table; Alucard's held Hellfire plays the host's cue 34. Both are wrong lines, or nothing [code] |

**Kinds 0 and 1 are weapon swings** in the same functions. A donor's enter must never run for them, nor with ctrl+608 = 6.

### 2.4 Tied shots [code]

`8244CE88` ends some shots when the owner's state (ctrl+572) or motion number (ctrl+584) is no longer the one at the cast: Soma 28 and 34,
Charlotte 9, Maria 4. Dark magic 0 ends after 30 s, or when a character with the `mist` group enters
the mist (entry 266, as on Alucard). So the router keeps the real state id and the donor's motion **number**.
The Builder changes only what that number draws.

## 3. The swap

### 3.1 Choice: redirect the calls of the host's slot-23 / 25 objects

The host's enter, update and exit of 23 and 25 are six functions per image. Each is in exactly one vtable word and has no direct call, in
all 12 modules [code, checked by script]. `bhports::route` can answer all six with a new ownership test: the object's ctrl is a checked host
player's, and that ctrl's slot 23 or 25 holds the object. No vtable word is written.

Not chosen: putting the donor's object into the slot. The air states fetch slot 25's object **before** the enter and use
it afterwards (0x1D518, 0x1D028), so they would stay on the old one.

### 3.2 Data

```
struct CastDonor { uint8_t group1, cls, tmpl; bool ok; uint32_t obj[2], vt[2]; };   // [0] = 23, [1] = 25
HostPlayer += CastDonor cast[7]; int8_t cast_on;                                    // -1: the host's own cast
guest block "behaviour-charhost-cast": 16 players x 7 donors x 2 x 64 bytes = 14 KB
```

Seven is every class (2-8); a frame with a class of its own needs six, Axe Armor up to seven. `hub::block` allows 64 KB, is
made once and is kept for the session, so nothing is freed and a new player just builds its objects again.

**Building a donor** (after `mech_setup` in `charhost_before`): `donor_load`, the state's row in `charhost_borrow.h` (23 and 25 of these
donors have no `why` and no tail), clear the 64 bytes, run the constructor, the init's stores, the vtable. This is `borrow_one`
without slot, claim and its own allocation: split it out as `donor_build`. **Keep its check that the donor's allocator word equals the host's** (§2.3). A failure turns that group off with one log line.

### 3.3 The router

```
enter:            k = (ctrl+608 in 2..5) ? the donor with cls == ctrl+316 : none;   cast_on = k     (decided only here)
enter/update/exit: k = cast_on
                  none, or obj+4 != ctrl, or obj+8 != ctrl+88's value -> the host's own function, same registers
                  copy bytes 20..43 of the host's object to the donor's; run the donor's function on it; copy them back
```

**Why the copy:** three host paths use the host object's fields directly [code].
- The air states read obj+32 after the update: 1 locks air control (0x1D5C8, 0x1D190).
- **Landing hand-over** (0x1BB10): with a motion that has a ground twin (entry 285) and entry 262 = 0, it writes ctrl+572 = 23, copies obj+20
  and +28 from slot 25's object to slot 23's, and **runs no enter**. Of all casts only Shanoa's glyph does this (75 → 73). With the copy and one `cast_on` for
  both slots, her 23 should carry on [inferred]. Otherwise a Soma host would fire a soul with the glyph's index.
  - The game copies only +20 and +28; +24, +32, +36 and +40 of slot 23's object are left from an older use (+36 and +40 move the attack box).
    So remember which slot was called last: when 23 is called after 25 with no enter between, fill the donor's 23 object from the donor's
    **25** object first.
  - Shanoa herself never lands this way, so this path has never run with her code. Fallback if a test shows trouble: answer entry 262 with 1
    while a donor is active. The glyph then ends on landing, as on her own frame.
  - Hosts today: Soma, Charlotte, Maria, Simon, Yoko, Fuma, Axe Armor. Not Alucard or Shanoa (entry 262), nor Julius (his
    entry 285). Richter and Jonathan have no art for 73; once the Builder adds it they do it too [inferred].
- The state's reset (word 4) clears obj+20 and is also called from outside (entry 122, the landing code).

Run the donor's function on the same register context, not through `hub::call`, and hold no engine lock: it calls setState.

**`cast_on` may be out of date after a cast, and that is harmless:** every new use of slot 23 or 25 starts with an enter, which decides
again. The two cases without an enter (the landing, and a forced change into an air state) are the ones that must keep the donor. Remote copies
decide the same way.

### 3.4 Every ending

| Ending | What runs [code] | Host restored by | Router's work |
|---|---|---|---|
| Motion ends, ground | `82447CA4` → entry 98 (0x14FB0) → slot 23's exit | donor's exit: reset, setState(1) | redirect the exit |
| Motion ends, air | entry 98 → the air state's exit (0x12AA0, 0x1D460) → slot 25's exit | donor's exit: reset; stays in the air state | redirect the exit |
| Hymn | donor's update, its own timer | reset, setState(1) | none |
| Hurt, death, ground | donor's update → TryHurt (0x1B088) → donor's exit, setState(26-31) | reset | `hurt_react` must also accept the donor's TryHurt address (`tryhurt_call`) |
| Hurt, death, air | host's air state: TryHurt → its exit → slot 25's exit | reset | redirect the exit |
| Off a ledge, backdash, command move | donor's update: reset, then setState | reset | none |
| Landing | slot 25's exit, or the hand-over of §3.3 | reset | the field copy |
| Magnes | setState(37); her 37's enter (0x12560) resets | reset | §3.5 |
| Teleport, ride end | `82453680`: entry 122 (a reset), then setState(8) | reset | none |
| **Room change, revive** | `82449328`: setState(32), no exit | state 32's enter (0x19628, call at 0x19704), in all 12 modules | none |
| Captured | entry 41 (0x14BE0): setState(1), no exit | the next reset | as the stock game |
| **A mod's script, a group trigger or a `native_off` redirect forces a state** | setState (entry 86, 0x16860) never calls the old state's exit. The enters of 1-16, 21, 22, 31 and 33-36 don't reset | **nothing: ctrl+608 stays 2-5, entry 250 stays busy, no attack works** [inferred] | call the current state's reset (word 4) first, as `mech_reset` does. That is right in the air too: states 1-16 and 22 share one reset (0x1B470) that also sets ctrl+608 and +604 = 6; 23-25 have theirs (0x1A988) [code, sharing checked in all 12] |
| Character change, respawn, stage end | player destructor `82445C68` | the ctrl is gone | clear the player's record in that hook |
| Mod reloaded or switched off | nothing | the running cast finishes with its old objects | the next enter decides again |
| Pause | no update | – | none |

Nothing else of the host is changed during a cast: no ctrl field, vtable word or slot is replaced, so there is nothing more to put back. On Richter, Julius and Jonathan frames ctrl+840 and the whip bytes
after it keep their old values during a donor's cast; only those frames' own swings read them, and each swing sets them first [inferred]. A shot
already queued flies on (tied shots end, §2.4). A cut Soma or Hellfire cast loses its shot and the MP, as in the stock game. Alucard's component 4 turns
itself off after 0.5 s (`824662A8`) and Charlotte's 9 only makes one effect (`82467840`).

### 3.5 Glyphs together with Magnes

Shanoa's 23 and 25 updates call setState(37) through the host's entry 86. The setState thunk sees that the **return address lies in the image of
one of this ctrl's cast donors** and applies that group's remap (37 → the host slot of her 37). This works in every state and never touches
the host's own request for 37.
- If the remapped state is already the current one, drop the request. Her own check (0x11D6C, "am I in 37") compares with 37, not with the host
  slot, so a glyph held into a pull would restart the pull each frame [inferred].
- Without the `magnes` group, bit 0x4 is off and 37 is never asked for.
- `held_install` must also install the thunk when a cast group has remaps.

### 3.6 Refusals belong in entry 112

A donor's enter that refuses has already cost the MP. So the fork answers **entry 112** for all templates (its function is unique in each), for
kinds 2-5 whose class belongs to a cast group of the character:
1. The donor couldn't be built (module or DLC missing): answer 0. No MP, no pose.
2. In the air (ctrl+308 neither 0 nor 1) and the donor's `air_rule` refuses the index: answer 0.
3. Otherwise run the original with a "foreign cast" mark set. While it is set, **entry 283** answers yes.

Entry 283 is answered only on Charlotte (0x113F8), Alucard (0x11A78), Maria (0x113F0) and Jonathan (0x11500). On the other eight it
is a shared "return 1" that must be left alone. It isn't told the class, which is why the mark is needed. Remote copies use
entry 115, which has no checks: the owner has already decided.

A class with **no** group on the character keeps today's behaviour (a wrong shot). The Builder's `equips` must not allow such items.

## 4. MP, cooldown, charge and power

| Question | Answer |
|---|---|
| MP cost | The item row, by type (`823CA298`). No template, character or stat changes it [code] |
| Cooldown | One per slot direction, on the ctrl. Of these donors' casts only Alucard's 1 and 3 in the air set one (1 s). Works on any host [code] |
| Hold | Only dark magic 2 (Hellfire held → class 3, index 3). It reads the held button from the common input. No auto-repeat [code] |
| Charge | Charlotte's charge is option 1's `charge` group, not a cast. What it does to her spells' power is **[open]** |
| Level | Copies owned, or this character's mastery points for glyphs, spirits, beasts and subweapons (`823CA6D8`). So a new character starts those at the lowest level [code] |
| Growth | Souls, dark magic and spells also grow with the **host def's** collection list (`82451BA8`). An empty list is full growth for them but holds the slot-0 weapon's attack at its minimum (`8245D320`, DEF_RECORD_FIELDS.md §3), so the Builder never empties a frame's list: see "Step 5 as built" [code] |
| Held Hellfire's level | `823CA6D8` uses dark magic 2's level only for character id 2. A mix character gets its own soul 3's, often the minimum. Step 4 fixes this |

## 5. Items, menu and art

### 5.1 Equipping

- A glyph, a soul, a spell and a spirit can already sit together in words 8-11, with the character's `equips` kinds
  (`src/hod/chars/equip.cpp`); menu, stage start, drops and remote copies all ask it through `823C98B0` [code]. Skill sets and saves already
  handle any item there (`sets.h`, `rows.h`).
- Words 8-11 are open on every frame but **Axe Armor** (equipment mask 0): the Builder's record must open them there.
- The menu shows the mixed list under the stock "skills" title. Help text, icons and MP line of a mixed row: [open], a menu look.
- Not all of a kind are casts: souls of row type 5, 9, 10, 13, 14 go to word 12 and 3, 4, 6, 7, 8, 11, 12 to word 13 (`8246EC70`);
  glyph 4 (Magnes) and beast 3 go to word 12.

| Item type | Class | Castable (words 8-11) | Weapon type 1: refused in the air by Jonathan's entry 283 [data] |
|---|---|---|---|
| 5 subweapon | 2 | all | index 10 (Wrecking Ball; rightly refused) |
| 6 soul | 3 | the row types not listed above | none (castable souls have 0) |
| 7 dark magic | 4 | 0-4 | 0, 2, 3, 4 |
| 8 spell | 5 | all | 0, 2, 3, 5, 7-10 |
| 9 glyph | 6 | all but 4 | 0, 1, 3 |
| 10 spirit | 7 | 0-2 | 0, 2 |
| 11 beast | 8 | all but 3 | 0, 2 |

Type = the walk of `0x821D4878`, class = `0x821D48E0`, allowed characters = `823C98B0`, word = `823C96C8`.
The index lists of entry 283 on the other three frames are their own donors' air rules: Charlotte refuses 1, 3, 17; Alucard allows only 1, 3; Maria refuses 4.
- **Souls drop only for character id 1** (`82243248`). A mix character casts the save's souls but earns none. Step 6 covers it.

### 5.2 Motions the frame must have [data, plain modules]

"–" = no animation:

| Motion | Needed by | Frames without it |
|---|---|---|
| 239, 240 | Soma, Charlotte, Maria, Yoko, Simon; 239 for Hellfire | Shanoa |
| 73, 75 | Shanoa | Richter, Jonathan (both); Julius (73) |
| 222 | Maria 4, Yoko 1 | Simon, Axe Armor |
| 223 | Soma 28, 34; Yoko 2 | Shanoa, Simon, Julius, Axe Armor |
| 8 | Alucard (0, 1, 3, 4) | every frame but Alucard |

**A missing one costs the shot, not only the look.** The old animation keeps playing (`82449C30`) and the cast ends with it. If that is before
0.1835 s (Soma) or 0.333 s (Hellfire), the MP is paid and nothing comes out [code]. So the Builder must give every needed motion an animation, and for
Soma's 239 / 240 and Hellfire's 239 one that lasts long enough. One number has one animation per character: Soma's and Charlotte's casts share 239.

### 5.3 Shots and modules

- Shots are exe code picked by class and index (`8244CA98` → `8246C4B0` → `824881C8` → `82487EF8`), with no template check. `8245A400`
  loads the art when the item is equipped, also for remote copies; if it isn't loaded, the shot loads it itself (`82486648`), at worst a hitch [code].
- All 113 constant sound numbers in shot code are common effects (`SE_`), loaded at boot [code; doc]. Ten functions compute theirs: [open].
- Glyphs 5-7, the DLC souls and the DLC subweapons have their shots in DLC files. Without the DLC there is no shot and no crash [code; doc].
- **The donor's module** must be installed for the pose: Maria needs DLC 12, Yoko DLC 14, Simon his DLC. It stays loaded for the session.

## 6. Online

**No new network field is needed** [code]. What the other game gets for one cast:

| Record | Sent | Content | Effect on the copy |
|---|---|---|---|
| PAAT | frame of the press | kind only | `824626F0` looks up the item in the copy's **own** equipment words, works out class and index, calls entry 115. The copy's state then starts the cast, and the router picks the same donor |
| PAMA | every 100 ms, or when the state changes | position, state (23, or 11-16 in the air) | confirms the state |
| PASH | when the shot is made | class, index, level, position | makes the shot. The donors' queue functions do nothing on a copy, so there is no second shot |
| Equipment (type 2) | stage start, menu closed, skill set switched | all words, fork ids | the copy's words and the shots' art |

| Case | What the other player sees |
|---|---|
| PAMA(23) and PAAT in one frame | right cast, one frame late: enter 23 first runs with ctrl+608 = 6, which the router leaves to the host |
| PAAT lost, or overwritten by damage in the same frame | no cast pose; the shot still appears. Stock behaviour |
| Skill set switched just before the cast | perhaps the old item's pose once; the shot is right. Which record is applied first is [open] |
| Mod, `equips` or donor DLC missing there | no pose, or the host's own pose; the shot appears if its own files are there. Both PCs need the same mod, as today |

On a copy whose donor couldn't be built, the router runs the host's own cast: a pose, and no shot, because copies queue none.
Two players with different donors don't meet: everything is per player. The stock limit of one tied shot per kind of tie (§2.4) is shared by one player's donors.

## 7. Which groups work

| Group | Verdict | Why |
|---|---|---|
| soma `souls`, shanoa `glyphs`, charlotte `spells`, alucard `dark_magic`, maria `skills` | **yes**, on all other frames | §2.3; art per §5.2 |
| yoko `spirits` (new) | **yes** | the simplest donor: no bit, remap or air rule |
| simon `subweapons` (new), for frames without class 2 | **yes**, except Wrecking Ball (index 10) | his 23 / 25 use no private field. He can't hold the ball |
| Subweapons between Simon, Richter, Julius, Jonathan, Getsu (fuma) | no router needed | their own casts already queue class 2 for any index. Wrecking Ball works properly only on Jonathan |
| Richter, Julius, Jonathan as subweapon donors | **no** | their 23 / 25 write ctrl+840, past the end of most frames' ctrl |
| Getsu as a donor | not offered | his casts would work, but Simon covers them |
| Axe Armor as a donor | **no** | his cast queues no shot |
| Weapon skills: Soma 37, Alucard 39, Simon 37 | **not a cast**: §8.2 | own states, chosen by the **equipped weapon's** row (+42), class 9 shot |
| Martial arts: Jonathan 37-40, Julius 37 / 38, Richter 41, Maria 37 | **not a cast**: §8.2 | own states, started by the typed command when the art is owned. Not equipped |
| Richter 37-40 and his item crash | **no** | private fields (+841..+843), or lead into states that have them |

Every frame can be the host. Charlotte, Alucard, Maria and Jonathan need the entry 283 answer.

## 8. Steps

Each step lands alone. Until step 5 the Mod Loader refuses cast groups, so steps 2-4 change nothing for players. Every step: Sonnet reviews as usual, fork
steps with a full build and run_tests hod + online. Before step 2 ask the coordinator who owns `tools/hodproxy` and the `bh_*.h` files.

### 8.1 Casts (this row)

| Step | Content | Files | Offline tests |
|---|---|---|---|
| **1. Data** | Groups `spirits` and `subweapons`. Cast groups take no slot and no `borrow` entry; their remaps stay, dropped without the `with` group. Minimum animation times (0.1835, 0.333 s) and the index list per motion | `tools/charhost/template.py`, `groupcode.py`, `templates/yoko.json`, `simon.json` and the five casters, `tools/hodproxy/gen_charhost_groups.py`, `charhost_groups.h`, `tools/charhost/test_groups.py` | Against the module images: class and motions of the new groups; words 0-2 of 23 / 25 unique in all 12; no constant setState(25); which modules have their own entry 283; entry 285's answer for 73 / 75 |
| **2. Router** | `donor_build`, guest block, six routes, choice, field copy, per-use checks, record cleared in the `82445C68` hook. Tables: `g_fork_words` 256 → 512, `kMaxRoutes` 1024 → 2048 (worst case 12 × 11 × 14 = 1848) | new `tools/hodproxy/behaviour/bh_castroute.h` (plain C++: choice, copy, air rule), new `tools/hodproxy/charhost_cast.h`; `charhost.h`, `charhost_tmpl.h`, `charhost_mech.h`, `tools/recompfork/sync_behaviour.py`; fork only, in `src/hod/`: `behaviour/bh_charports.h`, `bh_charuuid.h`, `bh_host.cpp`, `chars/modules_game.cpp`, `tests/run_tests.cmd` | new `test_castroute.cpp` with `gen_extract.py` / `gen_harness.h`: **Soma's real recompiled** base update, air update, landing and crouch enter with fake donor functions. Cases in §8.3. `test_charports.cpp` for the limits |
| **3. Entry 112 / 283** | §3.6, installed for all templates (112) and the four (283) | fork `chars/modules.h`, `modules_game.cpp`, `bh_host.cpp`; `charhost_cast.h` | `test_char_modules.cpp`: ground, air, each rule, donor missing, own class, weapon kinds, Jonathan's type 1, the mark cleared after a refusal |
| **4. Loose ends** | Return-address remap and "already there" rule (§3.5); donor's TryHurt for `hurt_react`; reset before forced states; Hellfire's level: for a character with `dark_magic`, soul 3's level is the higher of soul 3's and dark magic 2's. Ends with the feature name `char-casts` | `charhost.h`, `charhost_mech.h`, `charhost_cast.h`, the engine's feature list; fork `items/gen_items_walks.py`, `items_walks.cpp` | harness `test_charmech.inc` (remap, reset); `test_castroute.cpp` (hurt in the donor's update); items test for the level |
| **5. Loader and Builder** | Accept cast groups; `needs_features: ["char-casts"]`, so older builds keep the mod off. `equips` per group: castable items only, no Wrecking Ball, no word 12 / 13 items. Axe Armor's words 8-11. `growth` filled from the groups. Motions with a pick per id; refuse a missing one; warn or refuse a too short one. Notes: no voice, donor DLC, the wrong voice lines of Hymn and the held Hellfire | `tools/hodlib/behaviourmod.py`, `tools/charhost/mechanics.py`, `charbuild.py`, `tools/editor/static/charbuild_mechanics.js`, `docs/HODMOD_REFERENCE_FOR_AI.md`, CHANGELOG | `test_mechanics.py` (every cast group on every frame), `test_nativemoves.py`, `tools/modloader/test_charbuild_page.py` |
| **6. Soul drops** | A character with `souls` earns souls: the id 1 test in `82243248` also says yes for it | fork `items` port of `82243248` and its generator | items test: id 1, mix character, other character |
| **7. Kit and docs** | §8.4, the owed C- row, design note and row brought up to date | `work/mix_mechanics/`, `TEST_STATUS_INDEX.md`, docs | `hodsense.py run KIT --check` |

**Order inside step 2:** one donor without rule or remap first (Soma on Simon's frame), then Charlotte (air rule), Shanoa (landing), Alucard (shot in the
update), Maria (Hymn), Yoko, Simon.

**Step 1 as built** (2026-12-16; `tools/charhost/test_groups.py` checks all of it):
- Seven cast groups: the five, `spirits` (yoko) and `subweapons` (simon). `casts` has two new keys: `plays`, a row per state and motion with the item
  indexes it is for (`only` / `not`) and `shot_at`, the seconds at which the shot leaves (Soma 0.1835, Hellfire 0.3333; the animation must last two
  frames at 30 FPS longer, 0.25 and 0.4: `mechanics.SHOT_ROOM`, B-tools-mix-shot-short-animation); and `not_on`,
  the frames that cast the class themselves (fuma, jonathan, julius, richter for `subweapons`).
- `template.place_groups` gives a cast group no slot and no borrow. `template.place_casts` gives its donor, class and remap (Shanoa's 37 → the slot
  Magnes got; empty without `magnes`). Limits stay those of the borrowed groups: 8 states, and the host's free slots.
- `charhost_groups.h` has 15 groups and Soma's two moved by one: look groups up by name, never by index. `plays` and `not_on` are for the Builder and
  aren't in the header. The fork's copy is still the old one until step 2 syncs it.
- **Step 2 must change the engine here:** it still wants a borrow for each of a cast group's two states (`bh_character_api.h` at the group check,
  `charhost_mech.h` in the set-up), and casts nothing for a cast group a hand-written mod names. The Python side refuses those until step 5.
- `tools/charhost/tu2image.py` applies a module's `.dllp` as the SDK does, so the checks also run on the code the game runs.

**Step 2 as built** (2026-12-21; offline only). Where it differs from §3:
- **Files:** `behaviour/bh_castroute.h` (choice, field copy, landing, per-use check: plain C++) and `charhost_cast.h` (donors, routes, the three thunks
  `char_cast_enter` / `update` / `exit`). `borrow_one` is split into `donor_state` and `donor_object`, which both features use.
- **No table sizes:** the word list and the route table grow. A donor sits at its group's index (`kMaxCharMech` per player), not in a fixed 7.
- A cast group of the host's own template is off with a log line: the module casts those itself.
- The per-use check compares the ctrl (+4) and the entity (+8) of the donor's object. The player destructor's hook forgets the player's donors.
- Log lines: `behaviour: casts: seat N: soma souls on (item class 3)`, `... off: <reason>`, and once per player, donor and place
  `soma's air cast runs: class C index I, kind K, state S`.
- **Copies of skills** (items/castas.h, newer than this plan) put the original's index at ctrl+312, so donors need nothing for them. Step 3's entry 112
  answer must run inside that code, and the air rules see the original's index.
- **Tests:** fork `test_castroute.cpp` (the router under Soma's and Shanoa's own recompiled state code), `test_charports.cpp` (the growing table), and
  in the harness `test_charhost_cast.inc` (the game half with real donor images; `make_images.py` writes those).
- **Characters without casts:** one scenario (script states, five borrowed moves, a mechanic group, a character with neither, three stages, module
  unloads) gave the same game calls, log, routes and guest memory on the headers before and after.

**Step 3 as built** (2026-12-21; offline only). §3.6 as planned:
- **Engine:** `castroute::ask` (the donor there, and its rule for the air) and `charhost_cast_ask`, which the fork calls through `g_cast_ask`:
  -1 the module's own rules, 0 refused, 1 the donor casts it. A group of the host's own template is -1.
- **Fork:** `chars/modules.h` `CastAsk`, `AnswerAttack`, `RuleLeftOut`; the answers for entries 112 and 283 in `modules_game.cpp`. An entry 283 that is
  "li r3,1; blr" is left alone, found by its code and not by the template's name. The mark is per thread and goes away after a refusal too.
- **Tests:** `test_castroute.cpp` `TestButton`: entry 112's real code with each of the four real entry 283 functions, ground and air, 32 indexes, both weapon
  types. Harness: `charhost_cast_ask` with the groups' real data.

**Step 4 as built** (2026-12-21; offline only). Where it differs from §3.4 / §3.5 / §4:
- **Remap (3.5):** `castroute::request` in the setState thunk: a return address in `base .. base + 0x90000` of a donor (the 12 images lie
  0x90000 apart) and a `from` in its remap list gives the host slot; that slot being the current state drops the call. Every copy, as
  the borrowed moves' remaps. The remap list is built at the set-up from the borrows that set-up filled (a refused Magnes borrow: no
  remap). `held_install` counts the cast groups' remaps from the data. Log: `casts: seat N: shanoa's setState(37) asks for state S`.
- **TryHurt (3.4):** each donor keeps its TryHurt's setState return (its image's code: plain or title update); `hurt_react` takes it
  besides the host's. Shanoa's real update calls from 0x8325A848, as computed.
- **Reset before a forced state (3.4):** `cast_reset_forced` (ctrl+608 2-5, a different state asked for, a character with cast groups):
  the current state's word 4. Called for a group trigger whose start has no reset of its own (`mech_start`), a `native_off` redirect and
  `also_stops`. `hod.set_state` (Lua and WASM) only marks the player (it has no game context); `charhost_forced`, right before the
  game's update (after `before_update`), takes the mark. The game's own forced changes (captured, room change, landing) are left as
  the stock game has them.
- **Held Hellfire's level (4):** fork `items/hellfire.h`, a GATE line of `gen_items_walks.py` in `sub_823CA6D8` where it compares the
  character with 2. Types 6-8 count copies owned, so the two levels are read by the port itself on copies of the registers.
  The engine answers `charhost_has_group(id, "alucard", "dark_magic")` from the character's data.
- **Feature `char-casts`** in the fork's `src/hod/host.h` kFeatures (the stamp lists it; step 5's loader needs it).
- **Review notes:** an enter inside a donor's call (`Casts::enters` changed) leaves the object to that enter's `end`. An enter whose
  donor's group is no longer the character's (mod changed or removed after the set-up) runs the host's own, as entry 112 then answers.
- **Not covered offline:** a group trigger's reset (magnet / guardian) is the same function as the redirect's, tested there only;
  `hod.set_state`'s mark is tested through the mark itself, not through a script.
- **Tests:** harness `test_charhost_cast.inc` section 9 (Shanoa's title-update image: glyphs, Magnes' borrows, souls), 106 checks;
  fork `test_castroute.cpp` `TestDonorCalls` (her real update's setState(37) and TryHurt return addresses), `test_mastery_wide.cpp`
  (the level for id 2, a dark_magic character, others).

**Step 5 as built** (2026-12-22; offline only). Where it differs from §5 or decides what the plan left open:
- **Loader:** `behaviourmod.check_mechanics` takes cast groups with no borrow (`not_on` and the host's own still refused by
  `place_groups`); `behaviourmod.casts_used` / `CASTS_FEATURE` = `char-casts`. Format 1 refuses such a mod without it in
  `needs_features`; format 2 (`hodmod2`) adds it, as it does `char-mechanics`.
- **Builder** (`mechanics.py`): every group has a `kind` ("button", "cast"; "command": §8.2 and its feature
  `char-arts`, so the page lists kinds under their own headings and `features()` maps them). `CASTS` holds each group's
  castable items: the 60 souls of row types 1 and 2 (the castable ones; checked against the game's table), glyphs but 4,
  all spells, dark magic 0-4, beasts but 3, spirits 0-2, subweapons but 10. They go into `equips`; words 8-11 are taken off
  the fixed slots (Axe Armor), and a parts file that fixes one is refused.
- **Growth** (revised 2026-12-22 after review): one list feeds both the weapon's attack (`8245D320`: min + (max - min) x
  cur / (9 x count), cur = mastery levels (mode 2) or copies (mode 1); count 0 or mode 0 = minimum) and the casts' power
  (`82451BA8`: one ratio, sum min(copies, 9) / (9 x count), any mode; count 0 = 1.0 at `0x82102FDC`). The options:
  (a) empty: casts full from the start, the weapon frozen at its minimum on 9 of 12 frames (all with a list in mode 1 or
  2); (b) the frame's list kept: the weapon as stock, but on the mastery frames the casts follow the copies of
  subweapons, glyphs, spirits or beasts, not their mastery; (c) a merge: stock lists are full (room = count on every
  frame), so it means replacing, and any mastery items kept tie the casts the same way; (d) a larger list: no, the room
  ends at the record's end, and the mode changes nothing for the casts. Built: the items of those kinds the character
  casts, the frame's own first, then the groups', cut at the room; mode 2 becomes 1, mode 0 stays. So Charlotte, Soma
  and Alucard keep their list as it is (b), the mastery frames get the casts (Jonathan: the first 12 souls), and their
  weapon grows with the casts' copies (a soul, dark magic or spell counts its copies 0-9 in mode 1 and 2, `823CA6D8`);
  only Axe Armor (room 0, its weapon had no list) gets the empty list. Noted; a list of the author's own is kept.
- **Motions:** the Builder reads each body animation's length from its opd (keys' ticks / 60), which settles §9's first
  row for the Builder. A cast group's motion with only a stand-in (no animation of the body's own, no pick in the
  group or the Looks part) is refused, and so is a `shot_at` motion whose animation is shorter. A ROM body's lengths
  aren't known: a note instead.
- **Notes:** no voice line, Hymn's and the held Hellfire's wrong lines (in the groups' limits), the donor's DLC (also
  for groups with no script slot), an item from a DLC shoots only where it is installed.
- **Tests:** `test_mechanics.py` (every cast group on all 73 frames that offer it, items, slots, growth, motions,
  refusals; with `HOD_TEST_EXE` the game half builds each and checks the souls against the game), `test_nativemoves.py`
  (check_mechanics, format 1 `needs_features`), `test_charbuild_page.py` (the Casts list, labels, a pick, the server).

**Step 6 as built** (2026-12-22; fork 0885b01b, landed in sdk-newest bf051da1 with landing train 5; offline tests only).
`src/hod/items/soul_drops.h` holds the rule: a custom character whose `mechanics` name Soma's `souls` group earns soul drops as
Soma does. The game's drop walk (`sub_82243248`, the test at 0x822432C4) takes such a character as slot character 1 through
`LOOT_GATE` in `gen_items_walks.py`; the mods' drop lists (`loot_game.cpp` `OnEnemyRolled`) leave souls to that roll for them, as for Soma. `bh_host.cpp` asks
`charhost_has_group(id, "soma", "souls")`. Everyone else rolls as before (`test_loot`: port against original, 60,000 rolls).

**Step 7 as built** (2026-12-22; written and checked offline, not run). Where it differs from 8.4:
- **One kit, one run:** `work/mix_mechanics/kits/mix_mechanics.json` holds this row (C-charmods-cast-router) and the owed
  C-charmods-mix-mechanics rerun (MM1-MM9), made by `make_kit.py` from `make_mods.py`'s Builder characters (`CB.make`, as the
  page does). The install is one parameter, `make_mods.SOURCE` (`HOD_KIT_SOURCE`), now `game_train5` (bf051da1, game API 31); about 25-30 minutes,
  alone not needed, offline. Each case after a launch's first restarts the stage, each ends with a 0.2-minute autoplay.
- **Characters:** A, B, C, D as planned. The Builder needs motion picks on three frames (5.2): B 8 / 222 / 223 -> Simon's
  anim 18, 239 -> 16 (his own 239 lasts 0.317 s, under Hellfire's 0.3333); C 73 / 75 -> Jonathan's 17 / 18; D 223 / 239 / 240
  -> Shanoa's 38 / 38 / 42. B and C have LCK 255 (`stat_4`) for the soul drops.
- **Every case needs game API 31** (game_train5 has it): state, next state, motion, MP, HP, place and ctrl+608 (`attack_kind`) through
  `player.get`, sampled every game frame; skill slots through `player.loadout`; items by `save.give` / `player.equip`; copies are
  `save.owned` >> 4 (the raw inventory byte). ctrl+608 is the slot's kind (2-5) during a cast and 6 after it; Alucard's
  air cast never shows it (his enter, dllAlucard rva 0x12728, queues the shot and writes 6 in the same call). The donor, class and
  index come from the router's first-run log line per donor and place.
- **A shot came out:** two standing Skeletons (copies whose AI only stands, 500000 HP, x 345 and 385) lose HP, or a new object of the
  shot class owned by the player is in the entity table (`stage.objects`). Air casts are done twice: once watched, once with the objects
  read every 0.1 s. The Zombie is no target: it sinks, rises and gets its HP back.
- **Hits come from `player.hurt`** (a hazard's hit with its flinch, 40 of 900 HP), given right after a cast's press (CR4: ground and air).
- **Cases:** CR1 (B, four passes so each class is cast from every slot; crouching is always slot 11, the down-held one), CR2 /
  CR2S (air refusals), CR3, CR4 (hurt during a ground and an air cast), CR4R (a restart during a cast), CR4F (Magnes'
  trigger during a spell: the forced state's reset), CR4A (Jonathan's Uppercut typed during a glyph cast), CR5, CR6 (the held
  Hellfire's damage before and after 7 more copies of dark magic 2, soul 3 at 0 and B's growth souls at 9 both times), CR7, CRD, S6 / S6N
  (16 zombie kills each), CR8 as bursts beside the casts. NEEDS: CR9 (two PCs), CR10 (by ear), CR8M (menu look).
- **Checks of the kit itself:** `work/mix_mechanics/test_kit.py` judges every case on made-up answers of a correct game and of 26 faults.
  The Opus max review of 2026-12-22 found 8 MAJOR kit faults (first presses lost beside a burst, raw inventory bytes, the Zombie, no
  shot checks, ...) and its re-check 2 more (Alucard's air kind; the mist hears RB only 18-22 frames after the first press), all
  fixed in this form. Every case is recorded.
- **Left out:** a room change (one-room level), death and respawn during a cast (no safe death on OpenHoD without the memory
  keep-alive), a ledge under a ground cast (a static level can't take the floor away; landings are in CR1 and CR3).

### 8.2 Weapon skills and martial arts: their own row, after this one (T-charmods-mix-arts)

They don't go through 23 / 25, so the router doesn't help them, and they don't need it: they are option 1 borrowed states (they take a host
slot) with a new trigger kind, **"command"**, that uses the **game's own command path** instead of a matcher of ours. Researched 2026-12-22, offline
(read in code, nothing run); notes `MIX_ARTS_A_MODULES.md` (modules), `MIX_ARTS_B_EXE.md` (exe), `MIX_ARTS_C_ENGINE.md` (our engine) in the
coordinator's side-session notes folder.

**The chain** [code]: `824495E8` keeps the input history and `82449A40` runs only behind caps bit 0x1 (entry 265, ctrl+528) → **entry 267** picks the
row of the command table that the history matches → **entry 268** gives the kind and index → kind 9: `82451CB0` takes the weapon of the hand pressed,
skill = its row +42 − 1, and asks **entry 95**; kind 10: the art → **entry 89** stores the request (+352 = 1, +356 = ctrl+336[row], +364 index, +368 / +372
weapon index / class, +376 cost, +380 hand) → the **command block** in the current state's update: local player (ctrl+556 = 1), entry 42 no,
ctrl+596 ≠ 0, MP ≥ +376 → the current state's reset (word 4), setState(+356), **+360 = +356**, MP paid. No exit is called.

| Fact [code] | What it means |
|---|---|
| Entries 42, 87-92, 265, 267, 268, 89 and the command block are the **same code in all 12 modules** (Soma and Alucard split the block in two) | One fork answer fits every host |
| **Every** module's updates of states 1-9, 17-21, 23 and 24 call the block, also Shanoa, Charlotte, Yoko, Fuma and Axe Armor. In the air only Richter's 11-16 do (but his wrapper lets only his own art 1 through: Opus max review) | Nothing new consumes the request. Commands work on the ground only (Richter: his own art 1 in the air too) |
| Those five lack only bit 0x1 and the table: the base constructor zeroes ctrl+332..348. The ctrl+832 / +836 callback setters exist in their modules | Setting the bit and a table is enough for 267 / 268 / 89; that the exe fills +832 / +836 for them is [inferred] |
| **Entry 95 differs:** Soma yes for skills 0-5 and 18, Alucard 6-24, Simon 25, the other nine `li r3,0` | The fork answers it from the character's groups |
| **ctrl+344 (the kind) is one word per character**, not per row. Entry 268 returns it for every row; **entry 267 checks ownership and MP only when +344 = 10**, for every row | Stock tables can't mix weapon skills and arts. A mixed table needs answers for 267 **and** 268 per row |
| **The target state belongs to the row, not the skill.** All three weapon-skill tables have the same input (D, DF, F, X/Y); 267 keeps the first longest match | Skills 0-5 → Soma's 37 and 6-24 → Alucard's 39 can't be two rows. The fork answers **entry 89** and sets +356 by the skill index |
| The tables are module data, but reached only through pointers in the ctrl (+332, +336, +340, +348); nothing assumes a size | The fork points them at its own arrays after the init: no module or exe change |
| The art and weapon-skill states read no ctrl+840 and up (helpers shared by more than three states and Alucard's / Simon's shot-queue calls: [open]), no +360 / +376, compare with no state number of their own, and make no template check. Weapon skills read +364, +368, +372, +380 and tag their class 9 shot with the current state number | Borrowable as they are. Jonathan 37 / 40 ask entry 279 for a voice: silent on Maria, Simon, Richter, Julius, Fuma and Axe Armor frames |
| **Damage:** `8244A450` uses the art's row while the current state equals ctrl+360. The block writes +360 = +356, so with +356 = the host slot the trap of the old §8.2 is closed by the stock code. For kind 9 the stock game reads an art row with the skill index too; keep that, set +360 exactly as stock | No answer needed |
| **Art ownership is the save's, for every character** (`823CAC80` reads one inventory byte, no character id); cost `823CA298` from the art's row. Nothing on the path checks the character id or template; the usable-by masks (`823C98B0`) only gate chests and the Martial Arts page | A mix character can do every owned art its table maps. Its `equips` decides what the page shows |
| Class 9 shots get level 0 for every character; weapon skills and arts earn no mastery | Nothing to fix |
| **Online:** PAMA carries +360 and +364 (bytes, `82461F50`); the copy calls entry 90, which sets +360..+380. Commands send no PAAT | **No new network field.** Same mod on both PCs gives the same host slots. Indexes stay ≤ 255 |
| **During a donor cast** (§3): every caster's 23 update calls its copy of the same block; no 25 update calls it | A command cancels a routed ground cast the same way whoever the donor is: the block runs inside the **donor's** 23 update, so it calls word 4 of the donor's object (the donor's 23 reset; that it frees ctrl+608 as 0x1B470 does is [inferred]), the router copies +20..43 back, and setState runs no exit, so `cast_on` goes stale, which §3.3 already makes harmless |
| Today `commands` data answers entry 268 only (charhost.h `charhost_thunk_command`), and refuses a stock row whose state is a script slot (`command_slot`, charhost.h:1018-1031: Simon's weapon-skill row on a host started the mod's first script state). Entry 267 isn't answered. `hod.cast_skill{kind="martial_art"}` exists, not game-checked | Build on that thunk. A row the fork adds **on purpose** targets a script slot and must be let through |

**As built (2026-12-22; fork branch `mix-arts`, tools branch `mix-arts-tools`; nothing run in the game).** The first design (our own table behind
ctrl+332..348, ctrl+344 = 0, and answers for entries 267 / 268 / 89 / 95) was dropped for **one source port of the game's command step
`82449A40`** (fork `src/hod/chars/commands_game.cpp`): no writes into the ctrl's table and no guest arrays; entry 95 is `li r3,0; blr` on nine templates
and shares its address with some twenty other entries, so it can't be answered by address; and `82449A40` has one caller (`82446AD8`), a direct call.
1. **Groups** (`tools/charhost/templates/*.json`): 11 with trigger kind `command`: `soma_skills` (37; skills 0-5, 18), `alucard_skills` (39; 6-24),
   `simon_skills` (37; 25), `jonathan_uppercut` / `danger_knee` / `sonic_strike` / `forward_roll` (40, 37, 38, 39), `julius_uppercut` / `omnia_vanitas` (38, 37),
   `richter_uppercut` (41), `guardian_knuckle` (Maria 37), each with caps 0x1 and one borrowed state. (A group's name is used once over all templates.) The input, kind
   and art come from a new template key **`commands`**, the module's own table as its init sets it up. `test_groups.py` reads both from all 12 modules, plain and
   with title update 2, and the motions each skill plays: Soma 0: 133, 1: 139, 2: 145, 3: 133 / 139, 4: 28, 145, 147 (a swing, no shot), 5 and 18: 157; Alucard 6: 2,
   7 and 19: 13, 9: 8, 11 and 12: 163, 13: 223, the rest 121. Their shots leave at the enter, Simon's (187) after 0.1835 s.
2. **Engine** (`charhost_mech.h charhost_commands`, `behaviour/bh_charcommand.h`): the rows of a player's groups that are on, with the host slot of each state.
   Caps bit 0x1 is answered as every group's bits are (entries 264 / 265).
3. **The step** (fork): no rows (every official character, every mod character without such a group) → the game's own function, untouched. Else the history is
   matched as entry 267 does, and the **longest input wins; of equal ones the character's own command, then a borrowed art, then a borrowed weapon skill** (B, D, DF, F, Y is
   Danger Knee and a skill's input at once). Its own command counts only when it would do something: a script-slot row and a weapon whose skill entry 95
   refuses don't. An art needs to be owned (`823CAC80`) and its MP (`823CA298`) there; a weapon skill comes from the weapon in the hand pressed (row +42 - 1; 19 wants
   the same item in both). A group's command stores what entry 89 stores, +356 = the host slot, and clears the history. The rest is stock: the command block, MP, +360, damage, PAMA.
4. **Typed only** (user, 2026-12-22): no start from an equipment word or the skill button.
5. **Builder and Loader:** kind "command", feature **`char-arts`**; the arts go into `equips` so the Martial Arts page lists them. Refused: two arts typed the same (the
   Uppercuts; Sonic Strike and Guardian Knuckle), and an art typed like one the frame keeps (its `commands` rows whose state is no script slot). Limits: 8 borrowed states, 8
   groups, the frame's free slots.
   **An art's hit is the body's** [code]: `8244A450` hits with box 1 of the frame the body shows; the game adds a box of its own only while entry 121
   (ctrl+0x27D) says yes, and of the borrowable arts only Sonic Strike (38) sets that. So an Uppercut on a body whose motion 33 is a plain jump costs its MP and hits nothing: the
   Builder says so (`strike_notes`) and names the animations that have a box.
   **No art on Axe Armor's frame** [code]: at 0x8244A8B4 the attack code asks entry 144 for id 16, a call site that frame answers with 16 for mod characters too
   (`base_id_sites`), and takes the power from `8244EE18`: 0 but for motion 73. Builder and Loader refuse the arts there; weapon skills shoot as anywhere.
   **A player's record is found by its ctrl's address**, which the game gives to another player later: `charhost_commands` answers only while the ctrl's character is the
   record's, and the player destructor clears the record's groups (Opus max review: the game's own Soma would have got a dead mod character's rows and stood still for good).
6. **Tests:** fork `test_charcommands` runs the port over the exe's, Jonathan's, Soma's and Yoko's recompiled code: without groups all of memory and the registers
   are the original's on 20,000 random histories; the matcher against entry 267 on 20,000; the choice against the stock step on 20,000; and named cases (not owned,
   too little MP, request pending, both facings, a dead row, the ties). Harness `test_charhost` (rows, caps, a fallen mod). Kit:
   `work/mix_mechanics/kits/mix_arts.json` (C-charmods-mix-arts; `make_arts_kit.py`).

**What it changes for §8.1 steps 5-7:** nothing in the router. Step 5: leave room in the Builder's Mechanics part and in `needs_features` for
"command" groups (a separate feature name, `char-arts`); a picked item list must not offer arts as castable (they have class 0). Step 7: add to the kit
(CR4) "a martial art or weapon skill typed during a ground cast": the donor's 23 reset runs, ctrl+608 back to 6, the art's state entered, the next cast is the host's own.

### 8.3 Cases for `test_castroute.cpp`

Choice by class; the second enter chooses again; kinds 0 / 1 and ctrl+608 = 6 go to the host; crouch; air in the same frame; the landing 75 → 73 keeps
Shanoa, her phase and her 25 object's values; all other casts end on landing; obj+32 reaches the air state; hurt in the air reaches the donor's exit; a forced state during a ground cast and during an air cast, each
followed by a new attack; a forced change into an air state; a ctrl address used again by another player; a copy that gets PAMA(23) before PAAT; a donor that couldn't be built; two players with different donors.

### 8.4 The kit (written in step 7; runs only when game testing is open)

`work/mix_mechanics/kits/cast_router.json`: custom test level (flat floor, one ledge, a penned zombie, a magnet), direct start, folded
into an autoplay. Casts are explicit steps. Characters: **A** Soma's frame with glyphs, Magnes, spells; **B** Simon's frame with souls, dark magic, Maria's skills,
spirits; **C** Jonathan's frame with glyphs and spells; **D** Shanoa's frame with souls and subweapons.

| Check | Judged by reads (ctrl+572, +584, +604, +608, +316, MP, the router's log line, enemy HP) |
|---|---|
| CR1 | Four classes in words 8-11 of one character (B), each cast on the ground, crouching and in the air: donor named in the log, MP down by the item's cost once, the shot hits |
| CR2 | Air refusals: spells 1, 3, 17, dark magic 0, 2, 4 and Maria's 4: no state change, **no MP spent** |
| CR3 | Glyph in the air landing in the cast (A): 75 → 73, then idle; the next cast is the host's own soul |
| CR4 | Hurt during a cast, ground and air; a ledge; a room change; death and respawn: ctrl+608 back to 6, and a weapon swing and a host cast work afterwards |
| CR5 | Glyph cast, then Magnes held near the magnet, and during the pull (A) |
| CR6 | Hellfire tapped and held; the held one's level (B) |
| CR7 | Jonathan's frame in the air with glyphs 0, 1, 3 (C) |
| CR8 | Looks at 100%: shot art of every class without its character in the stage; the poses; Charlotte's and Alucard's effects. Menu look of the mixed skill row |
| CR9 | Two instances: the partner's copy has the same donor, pose and one shot per cast; a skill set switch right before a cast |
| By ear (user) | Shot sounds; no wrong voice line besides Hymn's and the held Hellfire's |

## 9. Not proven

| Open | Settled by | Matters for |
|---|---|---|
| Title update 2's motion tables; how long each animation lasts, offline | reading the tables; whether the Builder knows frame times wasn't checked | step 5 |
| A held glyph restarting the pull (inferred) | Shanoa's 25 update with Magnes' real check 0x832514E8 (`test_castroute.cpp` answers it with "no") | step 4 |
| The landing hand-over in the game (offline it works) | CR3 | step 2 |
| A forced state from 12-14 or 38 during a cast | `test_castroute.cpp` | step 4 |
| Maria's sound effect 32 without her in the stage | by ear | a Builder note |
| Order of an equipment record and PAAT in one frame | CR9 | online only |
| What DLC shots read from the owner's state; ten computed sound numbers | a sweep of `generated/dllshot*`; by ear | DLC items |
| What Charlotte's charge does to spells | users of ctrl+764 and component 8 (`82466AE8`) | a Builder note |
| Mix arts: who calls entry 87 (ctrl+596, "skills allowed now"); that 0x1A988 frees ctrl+608 when a command cancels a cast; what a weapon-skill state's own hits do while state = ctrl+360 | harness tests of mix-arts step 2; exe callers of entry 87 | T-charmods-mix-arts |
| Mix arts: the art states' shared helpers (ctrl fields past 840); whether an effect of the donor's art shows on another frame | the kit C-charmods-mix-arts | T-charmods-mix-arts |

**Settled in step 1** (offline, by `test_groups.py`):
- **Nobody asks for state 25.** In all 12 modules, and in the six patched ones, every request and every write of ctrl+572 / +580 was followed over
  every path, jump tables too. Three numbers are not constants: entry 86's own argument, the base update handing on ctrl+580, and ctrl+356, which comes
  from the command moves' list (37-41, never 25). The exe asks in four places: 32, 8, 1 or 8, and in `824626F0` 31 or the state the owner's
  game sent. `82250B78` and `82254F80` call the same entry number of an enemy's object.
- **The exe reads no state slot** through player+0x924 (each of those loads followed for 60 instructions; a ctrl passed on to another function,
  or a pointer into it, is not followed).
- **Title update 2's casts are the plain ones:** same classes, motions, indexes, shot times, air rules and remaps for the four patched donors (Soma, Shanoa, Charlotte, Alucard; Maria, Yoko and
  Simon have no patch), and the ctrl vtables sit at the same rvas. The state handlers' rvas differ, so still read them from the vtables. The one
  difference is in Soma's `guardian`, which is not a cast: B-charmods-guardian-soul-67.

**Settled in step 3:** `82490310` calls word 112 of the object at its +384 with no arguments but the object, and takes the answer as a yes or no.
A player's entry 112 reads a kind, an index, a class and a weapon type, so this is another kind of object and no cast [code].

**Settled in step 2** (offline, by `test_castroute.cpp` on the game's own code):
- **A forced state during a cast** leaves ctrl+608 at its kind: entry 250 stays busy and entry 112 refuses everything while the player stays in
  ground states. If they fall or enter 15, slot 25's update goes on with the same caster, and the landing or motion end frees it. Calling the running
  state's reset (word 4) first fixes it, ground and air: step 4 needs it.
- **The landing 75 -> 73** works with Shanoa's code from states 15 and 16: no exit, no enter, one shot, and the next cast is the host's own. The entry
  262 fallback isn't needed.
- State 23 and the request in one frame on a remote copy: the donor enters on the next frame.

Nothing here needs a user decision before step 3. Full reading notes (per-state fields, call sites, records):
`CAST_ROUTER_A_CASTERS.md` to `CAST_ROUTER_E_ENGINE.md` in the coordinator's side-session notes folder; what the build needs is in this file.
