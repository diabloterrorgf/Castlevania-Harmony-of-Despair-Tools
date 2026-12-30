# Changelog

What changed in each version of HoD Tools (Level Editor, Enemy Maker, Mod Loader) and of OpenHoD. The newest version is at the top; changes not
in a release yet are under "Unreleased". The release package carries this file as CHANGELOG.txt.

## 1.0.0 (2026-12-30)

**OpenHoD** is *Castlevania: Harmony of Despair* for Windows and Android, made on your own device from your own Xbox 360 files. **HoD Tools** is
the program around it: it makes the game, starts it with your mods, and has a Level Editor, an Enemy Maker, a character builder and a music
page. This is OpenHoD's first public release.

**There are no game files in the downloads.** You need your own copy of the game and title update 2. DLC you own is used. The game needs none, and a
level or a new character only when it uses something from that DLC.

### Start here

**Windows** (64-bit Windows 10 or 11): unzip **HoD-Editor-1.0.0.zip**, start **HoD Tools.exe** (if Windows shows "Windows protected your PC": **More info**, then **Run anyway**), press **Install OpenHoD**, choose the folder with your Xbox 360
files, then **Check** and **Make OpenHoD**. Your PC makes the game itself, once: a few minutes on a fast PC, up to half an hour on a slow one.
If Windows lacks Microsoft's Visual C++ Runtime, HoD Tools says so first, with a button for Microsoft's download.

**Android** (Android 10 or later, 64-bit ARM, Vulkan 1.1): install **OpenHoD-1.0.0-android.apk**, open **OpenHoD Game**, choose the folder with your Xbox 360 files
and tap **Build the game**. **OpenHoD Settings** has your mods, settings, saves and online play. Without a controller
you play with buttons on the screen.

The guide, `HoD Level Editor Guide.pdf`, shows every step with pictures.

**Coming from HoD Tools 0.10.1 or older?**
- These tools work with OpenHoD only. To go on with the older PC build of the game, keep your old tools and their guide.
- Unzip the new version over the old one. Your levels, mods, their order and settings, profiles and music come along.
- When you make OpenHoD, your saves from the older build can come along as a copy: HoD Tools asks, or, if you keep saves in
  Documents, copies them by itself. The older build keeps its own.
- Your copied save is converted at the first start and keeps its mod items and characters. The save as it was stays beside it.
- Five of Dana's mods come with HoD Tools now. If you added an older copy of one, the new one is used in its place. What you own and wear stays.
  The separate **Shield Rod** isn't one of them. If you have it from elsewhere, it can't run beside **Shield Rod and Familiars**: turn on only one of the two.
- Files that mods make from your *Symphony of the Night* disc are made once again after the update. That happens by itself.
- **Install a level again** when an enemy in it has sounds of its own. For a level with copies of DLC enemies HoD Tools may ask to build them again:
  say yes, and press **Update** on an installed chapter that shows it. Then such a copy no longer turns invisible when a stage is started again.

### New in the game

**Playing**
- **Your own colors.** The color list of every character ends in **Custom**: change any of the costume's 15 colors, name your palette and keep it.
  Others see it online without any mod.
- **30, 60, 120 or unlimited pictures a second.** Enemies, bosses, shots and effects keep their speed at each of them.
- **Direct3D 12 or Vulkan**, higher resolution, sharper or softer pictures, and screens of 16:10, 4:3, 21:9 and 32:9, where you see more of the
  level and nothing is stretched. All of it is on a Graphics page in the game's own menu.
- **Shaders are made at the first start**, with a line at the top left, so fights don't stutter.
- **Choose the sound's output device** in the game (Windows).
- **Character voices:** as in the original game, quieter with the distance for everyone, or heard on the whole map.
- **Far sounds** are no longer heard at full volume now and then.
- **Sound Settings has a clearer page:** every setting stands with its value on one line.
- **Keyboard and mouse** are off at first (Windows): turn them on in HoD Tools, **Settings…**, **Game settings…**.
- **"Quit Stage"** in the pause menu takes you out of a stage without going back to the title.
- **Survival in other levels:** the host chooses the game's own stage or any installed level with a Survival layout, in Host Lobby or in
  Preparations. Everybody needs that level.
- **Your save is safer:** a crash, a power cut or a full disk while saving no longer costs it.
- **Saves, DLC and levels are in the folder `user` beside the game.** Copy that folder before you delete OpenHoD's.
- The new pages and messages are in the game's six languages. Japanese letters are shown in each of them.
- **What only worked with Xbox Live is gone:** Leaderboards in the menus, the Gamer Card in a room, and "You must sign in to Xbox LIVE" after a
  stage. Your own best times and high scores stay.

**Playing online**, up to six players, without Xbox Live
- **Join Lobby and Host Lobby** are the two rows after Co-op or Survival. They were Quick Match and Create a Team. Custom Match, Private Slots and
  Country are gone: you find a friend's room by its code or an invitation.
- **Room code:** the host sends a short code. No player sees another's internet address, it needs neither Steam nor a router setting, and it is
  there on phones, too. The data goes over Cloudflare; the Privacy Policy says what is seen there.
- **Steam** (Windows): a room for your friends or for everyone. Other players don't see your internet address unless you both turn on the direct
  route. A phone gets into such a room only by its direct code, when the host ticks **Direct** in the Online window. That code holds
  the host's internet address.
- **Direct code:** your game talks to the others without a service between you. The code holds your internet address, so give it only to people you know.
  OpenHoD asks your router to open the port, on a phone too. If that can't work, the game says why.
- **An Online page in the game:** your name, who can join, who is in the room and how good each connection is.
- **Characters needn't be the same.** If you don't have somebody's character, from a mod or from DLC, you see Axe Armor in its place, and a note
  says who it really is. What enemies drop, the shop, pictures, sounds, music and texts may differ too.
- **Everything else has to match.** If it doesn't, the game says what, and one click in HoD Tools sets your mods like the host's.
- **Discord** (Windows) shows what you play, and friends can join your Steam room from there. It is on at first; turn it off on the Online page.

**Levels, characters, enemies and mods**
- **As many as you like:** chapters, characters, enemies and items. Two mods no longer take each other's place.
- **Levels with enemies from Circle of the Moon or Order of Ecclesia** run on Android, too: under **Chapters** the app asks for your own copy of the game
  once.
- **Mods and levels made from other games** work on Android, too, Dana's mods among them: press **Choose your copy of …** at the mod or level. What comes
  from the game is made on the device.
  The same goes for a level that takes an imported enemy from a mod.
- **Saves on Android:** **Bring saves in** asks before it replaces yours and keeps a copy. **Put earlier saves back** brings one of the last five back.
- **Saves between phone and PC:** **Export saves** in the app makes a zip that HoD Tools takes with **Import a save** (**Clear Save Data Options…**). **Export for
  a phone** there makes one for the app. Mods' own saves come along; levels, music packs, mods and DLC don't.
- **More for your mods on Android:** mod profiles, which you can share with a PC, too; which mods change the same things and which one wins; newer versions of
  mods from GitHub, only when you ask for them; the order of the characters; the music of chapters above 32.
- **Memory grows by itself.** Long music tracks and stages with thousands of enemies load without a mod.
- **Your last mods stay on** when you start the game from Steam or a shortcut. Hold **Shift** at the start to play without them.
- **What a mod adds stays in your save** while the mod is off, and replays find it again.

**Five mods by Dana (DanaCrysalis)**, updated for OpenHoD and off until you turn them on
- **Nathan Graves** and **Rusty**, two new characters; **seven new glyphs** for Shanoa; the **Shield Rod and five familiars** for Alucard; and
  **three enemies from Circle of the Moon** for your own levels, with their souls.
- **Each needs your own copy of the game it comes from:** Circle of the Moon, Order of Ecclesia, Symphony of the Night (all USA) or Rusty (PC-98).
  HoD Tools or the Android app makes the art and sound from it on your device. Each mod's text names the DLC it needs.

### New in HoD Tools

**Level Editor**
- **Things to pick up, throw and break:** make a barrel that explodes or a table that breaks in the Enemy Maker, without a script. RT picks it up and
  throws it. Exploding Barrels Example shows it.
- **Next chapter:** a cleared level leads straight into another one, with the same character, alone and online.
- **Smaller files to share:** a level only names the art and rooms it takes from the game, and each player's own game makes them. A level with a
  DLC's tiles or far background needs that DLC, and HoD Tools says which.
- **New blocks, all part of the game now:** half and quarter blocks, one-way walls, ceilings and floors, water that hurts, stairs you can walk under.
- **Hidden warps, Jump Boots, Speed Boots, music zones and a time limit of your own** need no mod any more.
- **Boss rooms** shut their doors when a player walks in and open when the boss is beaten. They can show an HP bar.
- **Patrol paths:** many DLC enemies follow a path you draw, and so do copies of them.
- **Skeletons fight on:** tick it in Level settings, and the stage goes on when every player is a skeleton. It is off at first.
- **Level scripts:** a level can bring its own script. It opens doors, starts lifts, calls in enemies, changes blocks while you play, and in
  Survival says who wins. Finished scripts to start from are in the script window.
- **Much bigger levels:** up to 4,095 cells a side, with a background picture of your own at any size.
- **Tiles, rooms and backgrounds from Order of Ecclesia and Circle of the Moon**, from your own copies (USA), as from Dawn of Sorrow and Aria of Sorrow
  before: press the import button beside the tileset list and choose **Your own GBA / DS ROM** at **From**. A level you share carries none of their art;
  each player's own copy draws it.
- **Tiles and backgrounds from Aria of Sorrow come out right.** They had been jumbled since HoD Tools 0.8.0. (One room of Dawn of Sorrow, sector 9 room 26,
  had four small holes.)
  - For the right pictures, import the tileset or background again and paint with the new one.
  - Levels made before still work and keep their old look. Keep the old tileset while a level uses it.
  - Friends need HoD Tools 1.0.0 for a level with the new Aria tiles. Older versions refuse it and wrongly say the ROM is another release.
- **A level whose tileset is missing** says so when you open it, and what to do. It isn't exported or played with wrong tiles. The same goes for a level
  saved in 1.0.0 whose tileset from a ROM was swapped for another one.
- **Play** starts the game right in your level, without menus. After a change it starts the stage again in the running game.
- **Example levels** show the new things: play them, then open them and see how they are made.
- **Castle Brawl**, one of them, is a one-screen fight for five coins: alone, or with up to six players in Co-op or Survival.

**Enemy Maker**
- **Enemies from Circle of the Moon and Order of Ecclesia with their behaviour**, from your own copy of the game (USA): press **Import** on one, then
  change what you like. They move, attack and die as in their own game, with small differences. Ready so far:
  - **Circle of the Moon (22):** Earth Armor, Electric Skeleton, Flame Armor, Forest Armor, Fox Archer, Fox Hunter, Grizzly, Holy Armor, Hyena, Ice Armor, Skeleton, Skeleton Knight, Skeleton Soldier, Skeleton Spear, Stone Armor, Were-bear, Were-horse, Were-jaguar, Were-panther, Were-wolf, Will o' the Wisp, Wind Armor
  - **Order of Ecclesia (86):** Altair, Arachne, Automaton ZX26, Automaton ZX27, Axe Knight, Balloon, Banshee, Bat, Bitterfly, Black Crow, Black Fomor, Black Panther, Blade Master, Blood Skeleton, Bone Archer, Bone Pillar, Bone Scimitar, Bugbear, Cave Troll, Chosen Une, Curse Diva, Dark Octopus, Decarabia, Devil, Draculina, Dullahan, Ectoplasm, Edimmu, Evil Force, Fishhead, Flea Man, Forneus, Gargoyle, Gelso, Ghost, Ghoul, Gorgon Head, Grave Digger, Imp, Invisible Man, Jersey Devil, Jiang Shi, Killer Fish, Ladycat, Lilith, Lizardman, Lizardman Blade, Lorelai, Mad Butcher, Mad Snatcher, Mandragora, Medusa Head, Merman (red and orange), Mimic, Miss Murder, Necromancer, Needles, Nominon, Nova Skeleton, Owl, Owl Knight, Peeping Eye, Polkir, Rock Knight, Saint Elmo, Scarecrow, Sea Stinger, Skeleton, Skeleton Frisky, Skeleton Hero, Skull Spider, Spear Guard, Specter, Spectral Sword, Stone Rose, Tin Man, Une, Werebat, Werewolf, White Dragon, White Fomor, Winged Guard, Winged Skeleton, Yeti, Zombie
- **Weaknesses and elements as in their own game:** imported enemies are weak to the same things and resist the same things, and hurt with fire, ice, poison,
  curse, stone and the other elements. HP, attack and defence are fitted to HoD's enemies; **Strength: as in its own game** keeps the original HP and attack.
- **To play a level with such enemies** you need your own copy of their game: add the chapter in the Mod Loader, press **Choose your copy…** on its card
  once for each game, then **Install**. You don't need the Enemy Maker for it. If the game is linked under **Your games**, Install uses that
  copy by itself.
- **Looks for your own enemies** from Circle of the Moon, Harmony of Dissonance, Aria of Sorrow, Order of Ecclesia and Portrait of Ruin: over 500 enemies, from
  your own copies (Enemy Maker, **From a ROM…**).
- **Enemies made from scratch, placed over Platform (jump through, top half),** no longer fall through it, also in levels that are installed already.
- **Nothing to build:** copies of the game's enemies, of DLC enemies and enemies made from scratch run at once, for you and for whoever gets your
  level. A copy of a DLC enemy needs that DLC.
- **Two different big DLC bosses** (The Count, Beelzebub, Legion, Ryukotsuki) can stand in one level now.
- **Write behaviour in Lua**, with finished examples and a preview, or go on with rules.
- **More for enemies made from scratch:** choose how one dies and what its projectiles do (slow down, follow the player, burn, freeze, poison), without a
  script. It can also let other enemies go and have parts, such as swords that circle it; ready examples for its script are there.
- Copies can have a size of their own, and you choose which enemies can be grabbed.

**Building a character**
- Mix weapon skills, martial arts, spells and moves of different characters; add your own animations, costume colors, voices and starting equipment.
- Use a body from your own DS Castlevania.
- Your own animations stand on the floor on every frame. If a character you made before stands too high, open its file and press **Put them on the floor**.
- No limit of four, and no seats. New characters from the finished download.

**Mod Loader**
- **Your games** (Settings): link your copies of other games once. The tools then use them by themselves; for a mod, press **Use your linked
  copy** in its settings (the gear). Choose a file, or a folder to look through. Your files are only read, and nothing leaves your PC.
- **The first window asks one thing:** install OpenHoD, or where yours is. It finds one on this PC by itself.
- **New mod…** makes a mod to start from, **Pack and add** checks it and turns it on, and **Mod log…** shows what it does.
- Much faster with many mods. A newer OpenHoD is put over the old one with a backup, and **Roll back** brings the old one back.
- **A full disk doesn't damage installed levels.** If a level's header file is damaged or missing, Start offers to put it right.
- **Safer files:** mods, chapters and enemies from others never bring program code for your PC. They are Lua or WebAssembly scripts and data.

**Terms of Service and Privacy Policy** come with this release, and you are asked once whether you accept them. In short: no account, no
ads, no tracking, and no log or crash report is sent by itself. For room codes the online pages ask our room server whether they work, and it keeps
a few short-lived notes about rooms and, against abuse, your internet address in scrambled form for a few days at most.

### For mod makers

- **Mod format 2** has no slot numbers: items, characters, enemies, chapters and texts have names. `hodtools modernize` moves an older mod over.
  Older mods are still read, except those that change the game's program code.
- **Scripts can do much more:** grab, carry and throw enemies (most bosses too) and the game's candles, lamps, urns and clocks, spawn enemies, clear a stage, send values to other players, draw on the screen,
  keep save data. The fixed counts per mod are gone; a mod has 16 MB of memory.
- **Test without the game:** `hodtools check` and `hodtools test`.
- **Enemies made from scratch** can have parts with HP of their own, let other enemies go, show a death animation, and hurt with the game's elements.
- **`facing` in `hod.spawn_enemy` was the wrong way round.** If your script made up for it, turn it back.
- **Sounds a mod plays get quieter with distance**, as the game's own do. `hod.sound_everywhere` is for those that shouldn't.
- Start with `HODMOD_REFERENCE_FOR_AI.md`. It is written so that you can hand it to an AI, too.

### Tested now, untested in earlier notes

- 0.10.1's fix: after an update the Mod Loader builds character and enemy libraries once and then starts the game.
- A character's own animations from PNG pictures show in the game (0.10.0's known bug).
- Pictures a mod draws on the screen stay in place while the camera zooms (0.10.0's known bug).
- `hod.owns` online.

### Known bugs

- **On a new Windows PC the Mod Loader can say "Room codes don't work right now"**, and looking for updates can fail: Windows lacks a certificate that
  HoD Tools can't fetch itself. Close HoD Tools, run **Fix online on a new PC.bat** from its folder once, and start again. It lets Windows fetch the
  certificate, installs nothing else and needs no administrator. This way was tried in parts, not yet as a whole on a new PC.
- In a rare case HoD Tools' first page stayed empty at the very first start (1 of about 25). Close the window and start it again.
- **With two or more players:** an enemy that a script or another enemy creates while the stage is running can stand a few pixels off on the other
  player's screen. Enemies placed in the level are not known to do this.

### Known limits

- **Everybody in a room needs the same version of OpenHoD.**
- **Android:** the speed drops when the phone gets warm. On a Galaxy Z Fold4 chapter 1 ran at 60 pictures a second at first and at about 36 after six to
  eight minutes.
- **Android** can't make levels, enemies or characters. Make them on a PC and take the files along. Mods and
  levels made from an installed PC game need a PC, too: the app only takes games that are one file, such as a ROM or a disc image.
- **Room codes:** chapters and mods are not sent that way. Get them in a Steam or direct room, or as a file.
- **Enemies notice players only in their own room.** What an enemy drops is the same everywhere in the game.
- **An imported music track can be in one installed level at a time.** Import it under another title for a second one.
- Rooms with a boss, a custom enemy, a spawner or an enemy switch: 255 in a level. Kinds of custom enemies: 99 in a level.
- **Enemies made from scratch** can't follow drawn paths, and neither can bosses.
- **Enemies you made yourself:** when your weapon touches an enemy's own attack box (its sword or fist), `me:was_hit()` says yes though it lost no HP.
  A script that counts hits can count one too many. HP, kills and online play are right.
- **Some of the game's own enemies and copies of them** (the Skeleton, for example) fall through **Platform (jump through, top half)** when the stage
  starts, if you place them on it in the Level Editor. Arachne, Stone Rose and enemies that a script, a spawner or another enemy makes during play
  can, too. Use **Platform (jump through, bottom half)** or **Ledge 0x01 (stand on top)** instead.
- **Circle of the Moon's** Dark, Poison and Thunder Armor and its five Demons can't be imported with their behaviour yet, only their looks.
- **Bugbear** (Order of Ecclesia), online: its lightning can land up to 47 pixels beside where the other player sees it. **Mad Butcher** and **White Fomor**
  can die looking the other way, or a little to the side, on the other player's screen.
- **Tiles from a ROM:** nine layers of Aria of Sorrow show solid red blocks when you take them alone: Layer 2 of sector 3, room 14; of sector 6, rooms 9, 20,
  26, 28, 29 and 33; and of sector 11, room 13; and Layer 1 of sector 6, room 30. In Dawn of Sorrow, sector 2, room 27 comes out black, and Layer 1 of
  sector 9, room 1 has eight empty blocks.
- **Looks from a ROM:** the Sand Worm, Poison Worm, Quezlcoatl and White Dragons from Aria of Sorrow, Portrait of Ruin and Order of Ecclesia come
  without their bodies. Hanged Bones and Skeleton Tree are only ribs and skull. Big enemies made of pieces have one picture of the whole enemy;
  their other animations show the pieces.
- **Players' cards in the lobby and the list of rooms show plain letters and digits only:** "Jose" for "José", "Player 2" for a Japanese name.
- **Online, a dog of Castle Brawl Example** can for a few seconds lie on another floor for the other player.
- With pictures wider than 16:9 some menus keep bars at the sides.

All numbers and their reasons: `docs/README_DETAILS.md`.

### Not tested yet

- **Online play:** Further online testing is required. Please report any issues on the
  [Issues page](https://github.com/diabloterrorgf/Castlevania-Harmony-of-Despair-Tools/issues).
- **Other phones, tablets and handhelds** than one Galaxy Z Fold4, and most graphics cards: the new graphics code ran mainly on an RTX 4090.
- **A PC without Microsoft's Visual C++ Runtime**, and a Windows whose own language is Japanese, Korean or Chinese.
- **On Android:** the buttons on the screen.
- **On a real phone:** this release's app, which ran on an emulator only. Never tried there with any version: adding chapters, music packs, mods and levels
  made from other games, taking a save to the PC and back, a call that comes in while you play, how long the newest app takes to make the
  game, and opening the router's port for a direct code.
- **A game HoD Tools made on your PC** has not been updated to a newer version yet.
- **Looks from a ROM:** 14 of the 542 enemies were looked at in the game. The pictures of all were compared with the ROMs' on a PC.
- **Imported enemies in Hard mode.**
- **Some attacks of imported enemies:** the Grave Digger's clutch, the Mermen's leap out of the water, the Spear Guard's stab upwards and how it goes on
  without its spear, the Bitterfly's angry flight, the Black Panther's high leap, White Fomor as he fades, and the Cave Troll's tongue in Hard mode.
- **The new sounds of imported enemies:** nobody has listened to them yet, above all to the ones they make as they die.
- **One-way walls and ceilings** with flying enemies.
- Putting the PC to sleep in the middle of a game, and a graphics driver that restarts while playing.
- **What a mod added to your save** when you start the game without HoD Tools and without that mod.
- A boss that sleeps until its room is entered in a level with more than 255 rooms, and a timed stone on a boss.

Please tell us what you find, with the log from **Settings…**, or on Android with **Share the game's logs**. Look through a log before you post it: it can hold names.

### Thanks

The makers of HarmonyRecomp, which OpenHoD grew from, Tom Clay and contributors for the ReXGlue SDK, and Ben Vanik and the Xenia
contributors. Dana, REDRUM, Jonblu, Marco Andronaco, Dojutsu, Full-Send-Comp, Ender Belmont, Ecks, Kreis, Grady219, and Rocher, our first tester.
Everybody by name: **Credits** in the README and in HoD Tools.

An unofficial fan project, not affiliated with or endorsed by Konami.

## 0.10.1-SUPERALPHA (2026-12-14)

## 0.10.0-SUPERALPHA (2026-12-13)

### Tested since 0.9.1
- **A recoloured DLC variant placed from the Level Editor drew stock** (0.9.1's one known bug): fixed and game-checked (C-em-dlc-variant-names PASS, see below).

### Changed and fixed

- **The Mod Loader and Play keep the HoD proxy for a level with a plain copy of an official DLC enemy** (2026-12-13; checked in the game: C-proxy-dlc-plain-copy PASS, a stock R. Skeleton beside a stats-only copy installed and started through the Mod Loader; B-em-dlc-stock-beside-variant): a plain copy (stats only, not a clone) placed beside the stock enemy needs the proxy, or HarmonyRecomp v0.6.0 crashes in that stage. Install and Start now place the tools' proxy whenever such a copy is installed and never take it away while it is; Play refuses the level if the proxy can't be placed.
- **Script mods: an `hod.enemy_fill` colour stays on through the enemy's death** (2026-12-13; checked in the game: C-api-enemy-fill PASS, B-api-enemy-fill-death): a filled Skeleton's death pieces drew in their normal colours; they now fly apart and fade in the fill colour.
- **Script mods: a strike aimed at an enemy lands on the first try** (2026-12-13; checked in the game: C-proxy-strike-first-try PASS, 10 of 10 strikes landed on the first try; B-strike-submit-race): `hod.strike{target = e}` hit only about 4 times in 10, because the HoD proxy submitted it while the enemies were already checking for hits. It is now submitted before any enemy checks, as the game's own attacks are.
- **Level Editor: levels with more than 255 rooms** (2026-12-13; checked in the game: C-le-room-id-reuse PASS, a 308-room level on HarmonyRecomp 0.6.0; a boss fight that starts only on entering its room is not tried yet; T-le-room-id-reuse): the Room tool, Auto rooms and the boss room now accept room numbers up to 65535. On export the editor gives each room a game id from 1..255 and reuses an id only where the game can't tell the rooms apart (rooms 40 cells apart or more; boss, switch, group, spawner and special-AI rooms keep ids of their own); a level of 255 rooms or fewer exports byte for byte as before. A level past 255 rooms is saved as level format 12 (older editors say it is newer); the export names the rooms with ids of their own if 255 ids are not enough.
- **The last three resistance boxes are named as the game reads them** (2026-12-13, B-em-resist-status-labels): the enemy resistance boxes in the Level Editor and the Enemy Maker now read Curse, Stone, Poison (they said Poison, Curse, Stone). Only the names changed: the saved values stay in the same places, so a value an author set on "Poison" before now shows on "Curse" (the game applies it to curse). Quick-variant resistance names follow the same order.
- **An official DLC enemy and a plain copy of it can share a stage again** (2026-12-13; checked in the game with a recoloured copy: C-proxy-dlc-module-reuse PASS, T-proxy-dlc-module-reuse, B-em-dlc-stock-beside-variant): the HoD proxy now lets the copy use the official enemy's module that is already loaded, instead of loading it a second time from the level's package (which crashed HarmonyRecomp v0.6.0). With these tools' proxy, Play and Install no longer refuse such a level; with an older proxy they still do.

- **Behaviour API v0.75: player field `body.anim`** (2026-12-13; tested offline only, the game check is folded into C-charmods-move-art, T-sense-trace-anim): `hod.get(p, "body.anim")` and `p.body.anim` give the animation the player's body plays now (the `anim` event's clip, e.g. 28 for a Simon move's own art), so `hod.trace` and Game-sense kits can see it on every update.
- **The game keeps full speed when its window is not in front** (2026-12-13; checked in the game: C-game-fps-unfocused PASS, B-game-slow-unfocused): Windows 11 slowed a covered or minimized game (its 1 ms timer was ignored, and a background game could run at low clock). The proxy now opts the game out of that throttling at start, so tests that never take focus and players with the game in the background get 60 FPS. `HOD_POWER_THROTTLE=default` keeps Windows' choice. Game-sense: a new kit step `fps S` (+ `window minimized`) measures the game's frames a second.
- **Script mods: `hod.owns(e)`** (2026-12-13; tested offline only, the game check is owed; T-api-owner-not-host): `hod.owns(e)` (WASM `owns`) says whether this machine decides for an enemy: always offline, and online the session's host, which on the HoD proxy (HarmonyRecomp 0.6.0) decides for every enemy, as before.
- **Recoloured DLC enemy variants keep their colours** (2026-12-13; game-checked: a red R. Skeleton variant drew red, B-em-dlc-variant-colours, C-em-dlc-variant-names PASS): a variant of a DLC enemy recoloured in the Level Editor (Custom enemies colours) drew in the stock colours when anything loaded the official sprite files first, and the game shares sprite files by name: always for enemies that throw or shoot (R. Skeleton, Berrigan, Fishhead, Gaibon, Ukoback, Legion, Ryukotsu: the enemy's own shot loads them). Installing the level now also writes the recoloured sprites under names of their own, and the HoD proxy (placed next to the game when it can be) makes the variant draw from them (its shots keep the stock look). Install the level again to get this. Without the proxy the variant draws as before.
- **Level Editor: a level that places an official DLC enemy beside a plain copy of it is refused** (2026-12-13; B-em-dlc-stock-beside-variant): on HarmonyRecomp v0.6.0 such a stage crashed the game (both load the same enemy module, and the second load wrecks the first). Play and Install now say so and ask you to make the copy a clone (its own module), which works beside the official enemy, or to take the official enemy out.
- **Script mods: `hod.enemy_fill` and timed enemy stone** (2026-12-13; checked in the game: C-api-enemy-fill PASS, C-api-strike-status-seconds PASS (a boss not tried), T-api-enemy-fill, T-api-strike-status-seconds): `hod.enemy_fill(e, colour, seconds)` draws any enemy as a flat silhouette in one colour, with the game's own constant-colour shader (a look on this machine only; send a `net:` message to show it on others). `hod.strike{..., status_seconds = s}` ends a stone the strike gives after s seconds, on every machine; the game itself never ends an enemy's stone. The enemy's own resistance still applies, so bosses refuse.
- **Character mods: `hod.cast_skill` can no longer start a host's script state through the host's own martial art** (2026-12-13; checked in the game: C-api-script-only-cast-skill PASS, T-api-script-only-cast-skill): on a Maria host, casting her stock martial art (her command 0, state 37) started the mod's first script state, as Simon's stick command did before 0.9.0. The launcher now skips a host's own command that leads into a script state; arts the mod's `commands` answer still cast. A check of every host found no other way in.
- **Mod Loader: turning a host character off no longer stops the next one from installing** (2026-12-13; checked in the game: C-loader-seat-move PASS, B-loader-seat-move-clash): when the seats moved, a character's package was refused because the moved character's old package still held that seat's body file, until Install was pressed again. The old package now goes out first and is made again.
- **Mod Loader: Start asks when game-mod changes are not installed** (2026-12-13; tested offline only, T-modloader-options-need-install): a changed gear option (or a mod turned on or off) took effect only after Install, and Start said nothing. Start now names the mods and offers to install first; Cancel starts as last installed.
- **Script mods: 999 sprites a mod, no fixed total** (2026-12-13; tested offline only): the HoD proxy's sprite table now grows as mods ask for sprites, so a mod may name up to 999 with `hod.sprite` (was 64) and all mods together are no longer held to 255. The Mod Loader's check of a mod's `assets` sprites follows (999). The game's file table still bounds what a stage can load: the proxy asks for a sprite only while 128 records stay free (2048 on the stock game, 8192 with the File table setting).
- **Script mods: 64 sprites a mod and 255 in all, up from 16 and 32** (2026-12-13; checked in the game: C-api-sprite-total PASS, 80 extra sprites with the File table at 8192; T-api-sprite-total): with several character and glyph mods on (Sonia, the M-308 Gunner, Gabriel, Nathan, the Familiars, New Glyphs), `hod.sprite` ran out ("no sprite left (16 per mod, 32 in all)"), so a mod failed to load or lost its effect art. The HoD proxy now takes 64 sprites a mod and 255 in all. The game's own file table, 2048 files for everything a stage loads (its art, sounds and every mod's sprites together; running out would crash it), is raised to 8192 by the game mod **Bigger sound and object memory**, whose new third setting **File table** is 8192 by default (2048 is the game's own; it also gives the game 4 MiB more PC memory for the table; the older PC build; T-api-file-table-raise). The proxy still asks for a mod's sprite only while 128 records stay free, so with 8192 that limit is far away; a sprite past it is not loaded and the log says "not requested: the game's file table has N records free".
- **Mod reference: corrections from a mod author's notes** (2026-12-13; docs only, T-docs-modauthor-notes-0100): there is no `hod.time()` (the reference called it the frame clock; count `tick` events or add up `dt` instead); `hod.mastery` is marked game-tested; the `chest-items` section says that `hodtools check` prints the hashes an overlay comes out as and `hodtools build-hashes` writes them in, so they need no working out.
- **Character moves: the counter pressed during a knockback works again** (2026-12-13; game-tested, B-charhost-counter-knockback-offline, C-charhost-counter-queue PASS): since the HoD proxy stopped scripts from changing the state while a player is being knocked back, an X pressed during the knockback did nothing. The move library now keeps that press and starts the counter as soon as the knockback ends.
- **Script mods: textured screen-space quads stay sharp when the view is zoomed** (2026-12-13; game-tested, B-api-screen-quads-uv-zoom, C-api-screen-quads-uv-zoom): `hod.draw_quads` with `space = "screen"` drew a texture up to about a quarter texel off while the camera was zoomed out, so a small pixel-art texture could lose or repeat an edge row or column. Quads now sample their texture as `hod.draw` sprites do.
- **Script mods: a mod's own texture drawn from the stage's first frame shows** (2026-12-13; game-tested, B-api-texture-early-draw, C-api-texture-early-draw): a mod that drew its own texture with `hod.draw` or `hod.draw_quads` before `hod.sprite_ready` was true saw nothing for the whole stage. Draws now wait until the HoD proxy has found the texture, then show.
- **Script mods: a mod's own textures wait until the game has really loaded them** (2026-12-13; game-tested, B-api-texture-find-not-ready, C-api-texture-find-not-ready): in a busy stage a mod texture could be used while its colours and image pages were still loading, which could leave it invisible for the stage now and then. The HoD proxy now uses a texture only once the game itself says it is ready.
- **Character Builder, "Make your own move": own animations from a PNG strip** (2026-12-13; tested offline only; in the game the own frames did not show yet (C-charmods-move-art FAIL, a known bug); T-charmods-move-art): an *Own animations* box under the move editor takes a PNG strip (frames side by side, equal width) or a single picture, with a name, the frame width (default: the height), the pivot at the feet (default: bottom centre) and the frame time in 1/60 s ticks (one number or one per frame). A move's animation picker lists them after the body's own ("+ name (own)"), the preview plays them, and the parts file keeps them. Build puts the PNGs in the mod; on each player's PC the body art recipe adds their frames, pages and colours to that player's copy of the body (new file names, the body's own frames and colours unchanged), so the art is the author's own and the game's files stay the player's. Too many colours for the body's free palette rows: they are cut to 15 and the build says so.
- **Character Builder, "Make your own move": movement stops at a span's end, the preview moves the body, and an animation that hits by itself is shown** (2026-12-13; tested offline only, the game check is owed, T-charmods-custom-move-span-stop, T-charmods-custom-move-preview-motion, T-charmods-custom-move-anim-hitboxes, C-charmods-custom-move-span-stop): a Movement span's speed now goes back to 0 when the span ends, so a move no longer keeps sliding without a stop span added by hand (tick "keep going after" on the span to let the speed carry on). Play and the ruler now slide the body by the node's Movement spans (with about the game's gravity) and put it back at the loop. An animation whose own frames carry an attack box (Simon's 7 "sly", 8 "kick", 9 "kick naname") gets a "hits by itself" warning beside its pick, its own box is drawn in orange in the preview, and Build notes it: such an animation strikes in the game on top of the move's hit boxes.
- **Game-sense: two games started by the Mod Loader, each on its own pad** (2026-12-12; tested offline only, not run in the game yet): a kit whose games the kit's own Mod Loader starts (`"launch_by": "modloader"`) can now set `"ml_pads": 2` (or 3). Game-sense turns on the loader's own-pads setting, plugs that many virtual pads (the XInput slots must be free), and gives each game its own pad, so `inst_hs` / `inst_pad` steps drive the second game, for example through the online lobby. The kit's `env` reaches every game the loader starts. Windows are never brought to the front.

## 0.9.1-SUPERALPHA (2026-12-12)

### Added
- **Script mods: `hodtools new` starts a mod, `hodtools pack` makes it, and the editor completes `hod.*`** (2026-12-12; tested offline only, not tried in the game yet, T-tools-mod-templates, T-tools-api-autocomplete): `hodtools new script|item|enemy|character|level-feature <name>` makes a working mod folder (a commented manifest, a starter script, a README, new UUIDs), based on the shipped examples, and `hodtools pack <folder>` packs it into a `.hodmod` after the Mod Loader's own checks; every starter passes `hodtools check`. Each folder carries `luals/hod_api.lua` and a `.luarc.json`: in VS Code with the Lua extension by sumneko (or any LuaLS editor) every `hod.*` call, its arguments, the option tables, the event names for `hod.on` and the constants complete as you type, with the docs on hover, and a wrong argument count is underlined. The file is made from the behaviour spec's new API index by `tools/hodlib/luals_gen.py`, so it follows the spec; the release package carries it in `docs\luals\`, with `docs\HOD_AUTOCOMPLETE.md`. No VS Code extension of our own (LuaLS needs none). The Mod Loader has no "New mod" button yet.
- **Practice mode: a new built-in game mod** (2026-12-12; tested offline only, not tried in the game yet, T-mod-practice-mode, C-mod-practice-mode-live): for learning bosses and testing levels. Turn it on in the Mod Loader: HP and MP stay full (or refill on Home), Page Up turns invincibility on and off, Page Down one-hit kills (weapon hits x1000), Delete a status line with the last hit's damage dealt and taken and the room number. It turns the Hitbox overlay on too. The keys and the start states are options. The mod itself saves nothing, but what you gain while practising (experience, gold, drops, clears) is saved as usual. Off in online sessions. Restarting a room and freezing the timer need new script calls (listed in docs/research/PRACTICE_MODE.md); to start in a room of your own level, move Player start 1 there in the Level Editor and Play.
- **Enemy Maker: a Timeline tab for an enemy's AI** (2026-12-12; game-tested, T-em-timeline-editor, C-em-timeline): lay out an enemy's attack patterns as blocks (move, wait, wind-up, attack with shots or sounds at times in it, cooldown, jump, face, settings, "if → lane", "chance → lane") on lanes with a seconds ruler, in phases that start by a condition such as HP below half. Drag blocks from the palette, along a lane or onto another one, and drag a block's edge to change its time. The tab writes ordinary HoD Script, so the AI check, the room preview (with a playhead on the block running) and the game run it as any script. "Edit as script" and back keeps the timeline when the script still matches it; a script changed beyond that opens read-only and stays what runs. AI_SCRIPT_REFERENCE.md A.11b describes it.
- **Character Builder: make your own moves as a graph and a timeline** (2026-12-12; game-tested, T-charmods-behaviour-graph, C-charmods-behaviour-graph): in the Moves panel, "Make your own move" lays out a move as nodes joined by arrows (the button or direction + button that starts it, or that cancels one node into the next inside a time window you drag) and each node as tracks on a seconds ruler: its animation, hit boxes, movement, invulnerable time and sounds. Drag spans to move or resize them, double-click to add one, scrub the ruler to see the hit boxes in the preview; each node can cost MP and have a cooldown. The Mod Loader checks the move as you edit and shows the script it makes; the move goes into the character like a library move. The Enemy Maker's Timeline tab gets the same Graph view: its lanes as nodes, the If / Chance blocks and lane ends as arrows, and a drag from one lane onto another adds an "If → lane" block.
- **Script mods: hot reload** (2026-12-12; tested offline only, not tried in the game yet, T-api-hot-reload, C-api-hot-reload): edit a Debug script mod while the game runs and see the change without restarting. `hodtools reload <mod id>` asks the running Mod Loader for a Reload and prints the game's answer; `--watch <the mod's .hodmod or folder>` does it after each save. A broken edit never stops the running mod: a syntax error, bad JSON or a broken WebAssembly module is refused before anything changes, and an error while the new version starts puts the last version that worked back (its saved-data writes undone). The result shows for 5 s on the yellow line at the bottom left of the game screen. Lua mods can keep their state across a reload with `on_unload()` / `on_reload(old_state)`. Mods with `"reload": "now"` change at the next frame, others at the next stage start; never while playing online. Needs a HoD proxy built after 0.9.0.
- **Script mods: an in-game debug panel** (2026-12-12; tested in the game in part: the pad hold, the watches, the errors and the look passed, CTRL + INSERT is still owed, T-api-debug-panel, C-api-debug-panel): for mods with their Debug option on, CTRL + INSERT (or both stick clicks held 1 s) opens a panel at the right of the screen showing one mod at a time, live: its handlers' CPU last frame, its errors, stops and reload results (kept even before you open it, and shown after the mod is turned off), its recent events, and values the script names with the new `hod.watch(name, value)` (Lua and WebAssembly). Press again for the next Debug mod, then closed. It stays still while the view scrolls, costs nothing without a Debug mod, and nothing of it is sent online.
- **Enemy Maker: Make variant… makes a new enemy from an existing one in one step** (2026-12-12; game-tested, T-em-quick-variants, C-em-quick-variants): pick one of your enemies, a DLC enemy or a base-game one, give it a name, colours (hue, saturation, light, a new tint that keeps the shading, and palette-row swaps, with a live preview) and stats (HP, attack, defences, points and drop chances times the source's or set; drops; resistances). It keeps the source's moves, AI, animations and sounds and is an ordinary enemy of your library, placed in the Level Editor and packaged like any other. From a DLC enemy it is a variant or, for colours of its own, an own module (build it after); a variant of one of your clones gets its own game name and guest address. Size can't be changed: the game would draw it bigger but hit it at its base's size (guide "Quick variants"). The tint and row swaps are new colour settings: older tools ignore them.
- **Mod Loader: Overlaps… shows which mods change the same things** (2026-12-12; tested offline only, T-loader-conflict-view): a new button in the top bar lists, pair by pair, the game mods that are on (and installed music packs) that touch the same game file, module bytes, item index, skill row, enemy slot or kit module, motion, HoD proxy feature settings, engine kind, preferred character id, character host or music track, and who wins where the Mod Loader decides it (game files: the lowest mod's version; most others: the mod higher in the list). Pairs the loader's own checks don't let both be on are marked refused. It is for your information only: it never stops a start and has nothing to do with online play.
- **Mod Loader: Check for updates for game mods** (2026-12-12; tested offline only, T-loader-mod-update-check): a mod can name where new versions are published (`"published": {"github": "owner/repo"}` in its manifest, AI reference section 2). Check for updates above the Mods list asks GitHub, only when you click it, for each such mod's latest release and shows "update available: vX" with a link to the release page; Update downloads it, backs up the copy you have and adds the new one with the same checks as Add, and Roll back puts the old copy back. No login, no background checks and nothing about you is sent; being offline or over GitHub's limit is said plainly. Mods without the field show nothing.
- **Mod Loader: mod profiles** (2026-12-12; tested offline only, T-loader-mod-profiles): Profiles… saves the game mods that are on, with their order and options, under a name; Switch to it turns them on and the others off in one click, as Install would. Profiles can be renamed, duplicated, deleted, and exported or imported as .hodprofile files. A mod a profile names that you don't have is shown as missing and kept in the profile, never dropped. Profiles are kept in the Mod Loader's own folder; chapters stay as they are (Export list… carries those).
- **Scripts can read mastery: `hod.mastery(p, kind, index)`** (2026-12-11; game-tested, C-api-mastery-read): a Lua or WASM mod can read how many mastery points a character has for a sub-weapon, glyph, spirit or beast, for this PC's player or any character by number (also on the menus before a stage). Before, a mod could only award mastery and watch awards, so it had to guess the level (as the Simon whip example did). Game-sense's save read and `hodsense.py save` now list mastery too, and kits can check it with `mastery(save, character, index)`. `hodtools test` can fake both in a mod's offline tests (fields `mastery.N` and `owned.T.I`).

### Changed
- **Hitbox overlay and script debug panel: sharp at any zoom, with your choice of font and size** (2026-12-12; tested in the game in part: the debug panel's look passed (your look check), the Hitbox overlay's look and the font choices are still owed, T-api-overlay-style, C-api-overlay-style): the Hitbox overlay (version 5) now draws its boxes, collision cells, AI view and legend on the HoD proxy's own overlay layer, over the finished picture in your screen's real pixels, like the debug panel, so lines and letters stay crisp when the camera zooms and it is no longer limited to 500 shapes a frame. Mod Loader Settings > Overlay text picks a font (Pixel 5x7, Pixel 5x7 bold, Outlined, or a Windows font such as Consolas or Segoe UI) and a size (50-400 %) for the debug panel, the overlay's collision legend and its AI labels; it applies from the next start. By default the legend and the collision labels use Segoe UI at 150 %, and the AI labels and the debug panel Consolas at 125 %, anti-aliased with a dark outline, and the legend's rows follow the font's height, a little apart; the pixel fonts stay as choices. Script mods can draw there too with `hod.overlay` (spec 5.7). With an older proxy the overlay draws as before. The debug panel moves to the left of the legend (or of any box a mod draws in its place on the overlay layer; starting under your HUD if it reaches it; below the legend when there is no room on the left), so the two no longer overlap at any window size, and the legend's text now fits inside its box in windows that aren't 16:9. In a window that isn't 16:9 (where the game shows its picture between black bars), the boxes and collision cells are now drawn on the picture as the game shows it: before, they were stretched over the whole window and the floor's collision cells were drawn up to a tile below the floor. Zoomed far out, the collision cells at the bottom of the view (usually the floor) are no longer left out.
- **Mod Loader Online: less lag over Steam** (2026-12-12; tested offline only, not tried on two PCs yet, T-online-steam-lag, C-online-steam-lag): a packet from another player could wait up to 16 ms in the Mod Loader before reaching your game (much longer while the Mod Loader was busy with something else); it now waits about 1 ms. Game packets over 1100 bytes no longer wait for lost packets before them, the Mod Loaders' own messages (heartbeat, desync check, mod downloads) no longer share the game's queue, and Steam is allowed to send faster. New in the Online dialog: **Allow direct connection** (off by default): with another player who has it on too, Steam may connect you straight to each other, usually faster, as the older PC build's own online does, but each of you can then see the other's IP address (while it is on, Steam may pass yours to the other players in the room as it tries, even to one who has it off). The Route column shows relay or direct; while the game runs, the dialog shows the bridge's packet counts and wait times, and the log gets a `net:` line every 30 s.
- **Level Editor: enemies of a game mod you added show in the palette right away** (2026-12-12; tested in the game in part: the palette listing passed and Cerberus is drawn, the Poison Worm's and Skeleton Bomber's art in play is still owed, T-editor-thirdparty-enemy-mods, C-editor-thirdparty-enemy-mods): each enemy an added mod's enemy_kit names is listed under From game mods by its own name as soon as the mod is added, greyed out with "turn it on in the Mod Loader's Game mods" until the Mod Loader has made it on this PC (before, it stayed missing with no word why). Dana's CotM enemies update (cotm-enemies v5 from her CVHDmods repository) is read as before: its Poison Worm, Cerberus and Skeleton Bomber are listed and placeable once it is on. A copy of one of Dana's mods that asks for more than the tools last shipped is now treated as an ordinary added mod in the editor too, as the Mod Loader already did. The AI reference (9.0a) says what a mod must carry for its enemies to show up.

### Fixed
- **Start works again with player modules, character hosts and enemy modules** (2026-12-14; tested offline only, with real library files; the game check is owed, C-loader-host-rebuild-once; B-loader-host-rebuild-loop): 0.10.0 read every host library built on this PC as "damaged or built for another recomp" (a fault in how it read their import tables). So Start never started the game with a character on a host (such as Sonia Belmont or M-308 Gunner) or a player module: it built the module again every minute, forever. The CotM enemies' kit modules could not be built ("does not load with the game's runtime"), and levels with cloned enemies had their modules left out of the game's list. Libraries are read right again. A module is now built at most once per session for the same module file, tools, game version and clone kit: a new build that is still refused is said, with why, instead of being built again. After updating from 0.9.1 or 0.10.0, Start builds each player module, character host and kit module once more (a few minutes each).
- **A build left unfinished by a closed Mod Loader no longer blocks Start** (2026-12-14; tested offline only): a build folder's busy mark now names the process that builds, so a mark whose process is gone is cleared at once (0.10.0 waited 3 hours: "another build is using ... (its _building mark is fresh)"). A mark left by 0.10.0 counts for 5 minutes. A build running in another Mod Loader still keeps its folder.
- **A game mod's kit shot modules say what to do** (2026-12-14): a kit shot module that can't be used (such as one of the CotM enemies' seven) now says the Mod Loader builds it again on this PC when you press Start or Apply, not "its author must build it again"; a kit whose modules are due for a build after a tools or game update says Start or Apply builds them.

- **Online: the official DLC bosses past tile 409** (2026-12-12; game-tested: the machine checks passed in two Game-sense runs and the look checks passed, B-online-wide-map-host-points, T-proxy-wide-maps-dlc-official, C-online-wide-map-dlc-official): with Enhanced Level Editor Features on, R. Grim Reaper, Decapiclops, R. Phantom Bat, R. Queen Medusa, R. Mummy Man, R. Hunchback, R. The Creature and Ryukotsuki now attack and move to the right place on a guest past tile 409 (the Grim Reaper's sickles on every machine). This works within about 3277 px of the boss. The Level Editor's level check no longer lists them as a limit.
- **Online: Grim Reaper and Decapiclops clones past tile 409** (2026-12-12; game-tested, B-online-wide-map-host-points, C-online-wide-map-dlc-clones): an Enemy Maker clone of R. Grim Reaper or Decapiclops now puts its attacks and moves at the right place on levels over 409 tiles wide or tall. The game stores and sends these bosses' points in 16 bits, which wrap past 6553.6 px: a clone's sickles appeared 409.6 tiles to the left (on every machine), and on the other players' screens the Grim Reaper jumped 409.6 tiles to the left and fell through the floor, and Decapiclops flew to the wrong place. The clone's own module now unwraps each point to the one nearest the boss. Clones made earlier are flagged for a rebuild (Build modules), as after any AI engine update. The official DLC bosses are fixed by the entry on the official DLC bosses. Clones of R. Phantom Bat, R. Queen Medusa, R. Mummy Man, R. Hunchback, R. The Creature and Ryukotsuki get the same fix for the hop they receive as a guest (game-tested, C-online-wide-map-dlc-clones2; the Hunchback in normal mode is not covered); clones built before need Build modules in the Enemy Maker. Enemy Maker: a R. Hunchback clone in Igor mode (flags 16) now finds a R. The Creature clone to ride, as the stock one finds the stock Creature (the engine repeats the exe's lookup for Creature clones; game-tested, C-online-wide-map-dlc-clones2).
- **Online: players and enemies past tile 409 on wide or tall custom levels** (2026-12-12; game-tested, B-online-wide-map-x-wrap, C-online-wide-map-x-wrap): the game sends positions online as tenths of a pixel in 16 bits, so past 6553.6 px (409.6 tiles) they wrapped: other players showed up at the left side of the map, and enemies there saw players far away, so projectile enemies never shot. The HoD proxy now unwraps them (feature "wide-maps", part of Enhanced Level Editor Features: see the next entry); each player needs this proxy. The Level Editor's level check warns about levels over 409 cells wide or tall.
- **Online: bosses, Dracula, enemy commands and spawners past tile 409, through Enhanced Level Editor Features** (2026-12-12; game-tested, B-online-wide-map-host-points, C-online-wide-map-x-wrap): the host's moves for bosses (Astarte, Brauner, Gergoth, Menace, Legion's puppet, Death), Dracula's three forms, the Succubus, Frankenstein, the Final Guard and the Dullahan, and the spots where spawners bring enemies back, were sent in the same 16 bits and wrapped on the other players' screens past 6553.6 px; Shanoa's held magnet too. The HoD proxy now unwraps all of them. The fix ("wide-maps") is now part of Enhanced Level Editor Features: the Mod Loader turns it on for every start that game mod is on in, and a level over 409 cells wide or tall needs that mod. The Level Editor's level check says so. The DLC bosses read these moves in their own code and are fixed by their own entries.
- **Script mods: the debug panel is drawn by the proxy itself, sharp at any window size and zoom** (2026-12-12; tested in the game in part: the panel shows and its look at zoom passed (your look check); CTRL + INSERT is still owed, B-api-screen-text-zoom, C-api-debug-panel): the debug panel's small letters came out garbled when the camera was zoomed out (right stick click) and at window sizes other than 1280x720. The panel no longer goes through the game's sprites: the HoD proxy draws it into the finished picture just before it is shown, at a whole-number size from the window's real resolution (1x at 720p, 2x at 1080p, 3x at 1440p, 4x at 4K), top right on a solid dark box, the same at every zoom. It needs no font art any more. `HOD_OVERLAY=0` turns this drawing off. Screen-space `hod.draw` text and text with `snap = true` also draw sharper while zoomed out (they still use the game's sprites). The panel's pad hold (both stick clicks) still steps the zoom once, because the game zooms on the right stick press itself; press it again to step back. Needs a HoD proxy built after this change.
- **HoD proxy: hub features keep working on builds whose code has moved** (2026-12-12; tested offline only, the boot check is owed, B-proxy-hubmasks-sse-riprel): the proxy checks each game function it hooks against a fingerprint that ignores address fields. Some SSE instructions' data addresses were not ignored, so on a build where the game code sits a few bytes further from its data (such as a rebuilt game) 61 of the 117 functions failed the check and their features turned themselves off. Every such address is ignored now; stock HarmonyRecomp v0.6.0 builds were not affected and still match. Needs a HoD proxy built after 0.9.0.
- **Mod Loader: a mod made for HarmonyRecomp v0.6.0 is accepted on every v0.6.0 build** (2026-12-12; tested offline only, B-loader-release-build-alias): a script mod whose build list names only `harmonyrecomp-v0.6.0` (as Dana's Rusty v2 does) was refused as "made for HarmonyRecomp v0.6.0 only" on the tools' own v0.6.0 build (`harmonyrecomp-v0.6.0-2d977c2`, compiled from the same release), and the other way round; both names now count as the same release. Other builds, such as one without title update 2, are still refused, and mods that patch the game's exe still need their exact build.
- **Enemy Maker: a recoloured own-module enemy now shows its own colours next to its source** (2026-12-12; game-tested, B-em-variant-colours-not-applied, C-em-quick-variants): the game keeps sprite files by name, so a clone with the stock file names drew with whichever palette loaded first (its plain source's, in the game test). Each clone's sprite files now get names of their own when a level is installed. A variant of a DLC enemy draws with the official DLC's sprites in the game, so Make variant… now offers colours only as an own module, and picks that by default for a DLC enemy (B-em-dlc-variant-colours stays open for the Level Editor's colours on DLC variants).

## 0.9.0-SUPERALPHA (2026-12-10)

- Online: a scripted (`instead`) enemy that is the first enemy of a stage (net id 0) now follows the host's copy on the other players' PCs; before, the proxy took id 0 for "no id" and never sent it (B-proxy-esync-net-id-zero).
- **Online: two players on the same added character no longer make their PCs swap that seat back and forth** (2026-12-10; game-tested, B-proxy-roster-seat-pingpong): when two players in one room used the same roster seat (12-15) and their PCs had different characters on it, the two PCs kept claiming the seat back from each other, about once per round trip, for up to an hour or more. Every other player's Character Select swapped that seat back and forth meanwhile, and later swaps of that seat could get lost. Now neither PC answers while the other player stands on the seat: each player keeps their own character, the others see one of the two, and it settles at once.
- **Mod Loader Online: a player who takes over a room no longer shares their files without agreeing** (2026-12-10; tested offline only, not tried online yet (it needs three Steam accounts), B-modloader-share-consent-owner-change): when the host had ticked "Let players download my chapters and game mods" and then left, Steam made another player the host, and that player's Mod Loader took the old host's tick as its own and sent its chapters and game mods to anyone who asked. Only the host's own tick counts now: a new host starts with downloads off and its box unticked until it ticks it, and the room's game version (for the version warning) now follows the new host too.
- **Gergoth, Menace and Brauner copies follow their own room again when nothing else about them is changed** (2026-12-10; tested offline only, not tried in the game yet, B-tools-baseclones-filter): a plain copy of one of these bosses (no AI, colours, gravity or boss setting of its own) got no line in the proxy's base-clone list, so when it was the only copy of a base-game enemy installed it fought with the stock boss room's walls and floor instead of its own room. Every such copy now gets its line, as Dracula copies already did.
- **Game-sense autoplay keeps out of iron maidens** (2026-12-10; offline-tested only, not yet seen in the game, T-sense-avoid-iron-maidens stays open): Game-sense now finds every iron maiden (the trap kind) in memory and plans its walks, dodges and jumps around the maiden's trap box (x-8..x+8, y-32..y of its base, grown by 10 / 6 px), so autoplay no longer walks into the Puppet Master's maidens. The rule is a table (`TRAP_TYPES` in `tools/hodsense/hs_nav.py`): another trap object is added with its vtable and field offsets.
- **Level Editor: Check level knows what the Puppet Master needs** (2026-12-10; read from the game's code, only partly game-tested, the rest still owed, C-editor-puppet-maidens): it warns when a Puppet Master (stock or a copy) has no iron maiden with Boss uses it on, has an iron maiden (Boss uses it on) more than about 125 px from him (measured in the game 2026-12-10: his dolls' points must be within 110 px of the maiden, the player's distance does not count; one maiden 125 px away worked, 134 px and more did not), or is not the stage's boss (iron maidens serve only the stage's boss, so a mini-boss copy never gets one; without one he stops attacking after his first iron-maiden try), and marks as an error one whose own point is in no room (his fight starts only when a player stands in the room at his own point, so players can't hurt him). His inspector note, the iron maiden's Boss uses it tip, the Enemy Maker's note and the guide say what he needs; a PushBox blocks an iron maiden (it is no cover for players, as the old note said).
- **Game-sense shots: an enemy's name and HP are no longer run together** (2026-12-09; tested offline only, by rendering a test shot). The label beside each enemy marker now reads like "E2 DLL_aBBA | hp 999920" instead of "E2 DLL_aBBA 999920", whose space was too narrow to see in the small shot font.
- **Enemy Maker: Ryukotsuki's copy aims his form-3 fire fan at the player and drops his rocks over the player** (2026-12-09; tested offline only, not tried in the game yet, C-em-ryukotsu-form3-face): the "Only my AI" preset's fan was one fireball flying straight ahead 130 px up, over the player's head, and its rocks appeared at the map's top-left corner: both shots were sent with a setting of 0, which is his form-1 breath and the rock's player-soul form. New shots `"ryukotsuki fan lead"` / `"ryukotsuki fan"` fly along the angle given and bounce off walls and floors as his do, and `"ryukotsuki rock"` falls as his blade, its `from` X counted from the player's x. The preset now fires his three fireballs at where the player was when it picked the fan (with his spread), drops the blade rain over the player at every rain and, on Hard, a blade at his slam. Clone modules are flagged for Build modules again (engine change).
- **Enemy Maker: the Oxocutioner's copy drops his own pillar, and no longer leaves souls at the map's corner** (2026-12-09; tested offline only, not tried in the game yet): its "Only my AI" preset sent his pillar and his souls with the same setting of 0 (a player's soul form), so they appeared at the map's top-left corner. `"oxocutioner pillar"` now gets his own setting (the blade Ryukotsuki also drops) and the preset drops one over him every 3 s once it has both partners' heads (`heads`, set by hand); his souls need his own code to circle and throw them, so the preset's soul shots are switched off (it still stands for its throw).
- **Enemy Maker: Ryukotsuki's copy picks his form-3 side as the game does** (2026-12-09; tested offline only, not tried in the game yet, T-em-ryukotsu-form3-face-rule, C-em-ryukotsu-form3-face): in form 3 the "Only my AI" preset faced the player 70% / away 30% everywhere. As in his own code, a player to his right now gets his fire fan; otherwise his side is turned the other way while he is left of his stage's x 4055 line, so he steps back toward the right part of his room, and his steps turn back at the edges of his step band (both measured as the same share of the copy's room). He reforms for form 3 where he was placed, as in the game, so the Level Editor's level check now asks for a Ryukotsuki clone in the right part of his room.
- **Enemy Maker: a Ryukotsuki copy in a wider room drops his rocks there** (2026-12-09; tested offline only, not tried in the game yet, B-em-ryukotsu-room-x-rain-no-rocks): a copy moved his rock rain's band, his form-3 steps' band and his form-3 move pick into his room without widening them, so in a room wider than his stock 624 px the rain fell only in the middle of it and a player elsewhere got no rocks. They now cover the same share of the copy's room as in his stock room (his vanish spots still move with the room's centre). Copies built before this are flagged for Build modules again.
- **Enemy Maker: a `show` in "Only my AI" no longer draws R. Red Skeleton's death pose or the Fuma trio's partner heads** (2026-12-09; game-tested, B-em-ai-show-hidden-parts, C-em-ai-show-hidden-parts): a `show` with no `hide` before it showed every body part, and on R. Red Skeleton, Decapiclops, Oxocutioner and Chimyriad some of those are pictures their own code shows only at one moment (its collapse, the absorbed heads). It now shows their usual look only; `hide` then `show` still gives back what was shown.
- **Enemy Maker: R. The Count's copies stay in their own room when it has no wall to the next one** (2026-12-09; tested offline only, not tried in the game yet, B-em-oa-dracula-leaves-room): his own teleport and dash used the nearest walls as his room's edges, so in a level with open rooms he glided into the next room; they now stop at his room's edges. The Harpy preset's kick sound now plays partway through the kick, as the game's does, not at its start.
- **HoD proxy: the online Create Team form no longer offers chapters 33-99** (2026-12-09; tested offline only, not tried in the game yet, B-proxy-chapters-online-form): the host's Create Team Chapter field (and the other online forms that ask whether a chapter is open) could still step onto a chapter above 32; they now get the game's own answer, chapters 1-32 only. Single player's Select a Chapter still lists 33-99.
- **Enemy Maker: R. The Count's copies finish measuring wide rooms at their start** (2026-12-09; game-tested, C-em-ai-own-state): the engine gave his room measure only 1 s, too short for a wide room, so
  his own teleport, dash and transform were refused unless his AI measured the room itself; it now has up to 10 s.
- **Enemy Maker: the Fire, Thunder and Sea Demon's own look follows their AI's `opacity`, `scale`, `rotate` and `offset`, and `anim_frame` reads their animation** (2026-12-09; game-tested,
  C-em-ai-dm-part-looks). With "Only my AI" these four changed only a small sprite beside the demon's jointed body, so the demon itself never faded, grew, turned or moved; now they act on the jointed body
  (every joint's opacity, its size and turn about its root joint, its place), and `anim_frame` answers the key its animation is on. If the game's code is not as the tools know it, they leave the body as before.
- **Enemy Maker: R. The Count's copies measure their room again, so their own teleport, dash and transform run** (2026-12-09; game-tested, C-em-ai-own-state): his room measure stopped after 1 s, too short for a wide room, so his own teleport, dash and transform were always refused and their stand-in copies ran instead. His preset now runs the measure itself once a player is in his room.
- **Enemy Maker: the Axe Knight copy with "its own AI" walks again** (2026-12-09; game-tested, C-em-ai-shared-boot): since the frame-timed presets it stood still for good, because its step pauses were matched against its walk's picture number (0-3) instead of its walk's clock. It now stomps forward and pauses about half of each step, as the original does.
- **Enemy Maker: the Harpy, Minotaur and Moldy Corpse copies with "its own AI" move as the originals do again** (2026-12-09; tested in the Enemy Maker's preview only): the same mistake as the Axe Knight's, matching their timed steps against the picture number instead of the animation's clock. The Harpy never flapped and sank to the floor; the Minotaur and the Moldy Corpse walked at a steady crawl. Now the Harpy flaps once a wing beat, the Minotaur walks in surges (10 px/s, gathering 120 px/s each second, back to 10 twice a step) and the Moldy Corpse lurches.
- **Enemy Maker: the Amalaric Sniper copy with "Only my AI" appears again, and the Chimyriad copy keeps using its own moves** (2026-12-09; built and tested offline only, not yet re-run in the game): the Sniper never noticed any player, so it stayed hidden and harmless for good; it now gets its target and appears once a player is in its room. A Chimyriad flight across a wide room was cut short and left him below his flying height, after which every later move of his own was refused; long flights now get time from his room's width, and a cut-short move puts him back at his height.
- **Enemy Maker: Ryukotsuki's copies can run his own moves and bursts (`own state N`), and can be killed again**
  (2026-12-09; game-tested, C-em-ai-own-state-ryukotsu). His walk, hop, vanish
  (back at one of his 8 spots in his own room, unhurtable meanwhile) and fire breath (21-24), his second form's walk
  and high and low fire breaths (61-63), and both bursts with his flying pieces (3 into his second form, 7 into his
  third, reforming where he was placed). His preset uses them, falling back to the script copies when his code
  can't run one (another form, not at the height he was placed at, a room too narrow for the vanish). His "Only my
  AI" copies no longer hold at 80 % HP (B-em-ai-ryukotsu-hp-gate, game-tested). Clones built before
  this are flagged for a rebuild (new engine version).
- **Enemy Maker: Chimyriad's and R. Queen Medusa's copies can run their own moves (`own state N`)** (2026-12-09;
  game-tested, C-em-ai-own-state-rest). Chimyriad: his rise, glide, flip
  (vanishing and turning upside down), charge and 13-shot stream, each in his own room's spots; the engine measures
  his room when he starts. R. Queen Medusa: her pause with her wake look (her waiting picture gone), her wind-up with
  her own snakes and her flight, and whole rounds of her own attack loop. Their presets use them, falling back to the
  script copies when one can't run. Ryukotsuki followed (the entry above).
- **Enemy Maker: "Only my AI" for the Fire, Thunder and Sea Demon** (2026-12-09; game-tested,
  C-em-exe-demons): their copies can now run only your AI. Their jointed body follows them wherever your AI
  moves them, `anim N` / `attack N` pose it with the demon's own poses (0 hover, 1 climb, 2 close in, 3 wind-up, 4 dive,
  6 death, 7-10 its strike steps), and `anim_done` waits for that pose. They stay hidden and harmless until a player
  enters their room, and they hurt by touch once a player touches them, as their own AI does.
- **Enemy Maker: "Only my AI" for three more base-game enemies: Moldy Corpse, Frozen Shade, Amalaric Sniper**
  (2026-12-08; game-tested, C-em-exe-replace-more): their copies can now run only
  your AI. The Moldy Corpse walks with its own collision (start your script with `anim 0` for its buried pose); the Frozen Shade floats and shows as solid
  (its shimmer is its own AI's); the Amalaric Sniper stays hidden and harmless until a player enters its room. All
  three hurt by touch.
- **Enemy Maker: a base-game Imp copy with "Only my AI" no longer stays invisible** (2026-12-08; game-tested,
  C-em-exe-start-hidden): an Imp placed with "Idle" 0 (waits still, the default) or 2 never
  appeared, because only its own AI, which "Only my AI" replaces, shows it. It now appears when a player enters its
  room. An "Idle" 1 Imp shows from the start as before. Until a player enters its room, an Imp copy does no touch damage.
- **Enemy Maker: a base-game Zombie copy with "Only my AI" stays hidden until you enter its room** (2026-12-08; game-tested,
  C-em-exe-start-hidden): it used to stand visible from the stage start. It
  now stays hidden and harmless until a player is in its room, or until its AI uses show, hide or opacity (its own
  intro).
- **Enemy Maker: the Ukoback's official AI climbs again** (2026-12-08; tested in the AI simulator and game-tested,
  C-em-oa-room-home): its "Official AI" preset treated every frame of a climb as hitting a ceiling, so it
  turned down at once and stayed near the floor. It now flies up as placed and bounces off real ceilings.
- **Mod Loader and HoD proxy: pick the music of chapters 33-99** (2026-12-08; game-tested, C-proxy-chapters-33-music): an installed chapter above 32 now has a Music box in the Mod Loader, with stage, boss and extra music picks taken from the game's tracks, installed music packs and your own tracks ("Level's own music" by default). The game's own music menu keeps to chapters 1-32. The picks are kept beside the game's save (`hodmods\_chapters\music.json`, never in the save or the install), so they stay after a save and a restart. A picked track that is no longer in the game (its pack removed) plays the level's own music instead of silence; the Mod Loader warns when a pick names a track no installed package has.
- **Enemy Maker AI: `voice "VX_NAME"` says a game voice by name** (2026-12-08; game-tested, C-em-ai-voice): the new AI action `voice "VX_NAME"` says one of the game's voice lines at the enemy, in the voice language the player set (the game swaps the English and Japanese versions itself). It takes only `VX_` names the game has; other names are refused (for other game sounds write `sound N`). It works on base-game copies and on DLC copies and clones, and the preview shows it as an event. Persephone's preset now says her attack voice (`VX_PROS_ATK`) with her sound 74. 45 enemy voices (Persephone, the Succubus, Frankenstein, Aliorumnas, the witches, the Zombie...) are always loaded and play anywhere; a boss's voice plays only where its boss sounds are loaded.
- **Enemy Maker: R. The Count's copies can run his own moves (`own state N`)** (2026-12-08; game-tested, C-em-ai-own-state): the new AI action `own state N` (optionally `own state N, COLUMN`) lets an "Only my AI" copy of R. The Count run one of his own states with his own code, and the AI waits until it ends: his rise (1), teleport (2, COLUMN: which column of his room), backdash (3), hellfire (4), transform into his true form (5), flame waves (8), charge (9) and far spell (10). His room measure runs once by itself at his start. The AI check refuses it on other enemies and beside his own AI. His written-down AI now uses these, each with its script copy as a fallback when his code can't run the state. Clones built before this are flagged for a rebuild (new engine version).
- **Enemy Maker: R. The Count's own hops (6) and leap (7), and his own charge (9) back** (2026-12-08; game-tested, C-em-ai-own-state): these three jump with the game's gravity, which "Only my AI" turns off, so the engine now turns it on while one runs and gives it back afterwards (B-em-ai-own-state-gravity). They start only in his true form, after his room measure, while he stands on his room's floor with collision on; `own state 6, PATTERN` picks his hop pattern (0..4). A jump still running after 10 s is stopped with no speed left. His written-down AI uses all three, each with its script copy as a fallback.
- **Enemy Maker: five more DLC copies stay hidden until a player comes into their room** (2026-12-08; game-tested, C-em-start-hidden): enemies made from R. Ghost, R. Zombie, R. Grim Reaper, R. Merman and R. Medusa Head with "Only my AI" no longer stand in plain view from the stage's start: as their own code keeps them hidden, the copy shows itself when a player enters its room, or when its AI first uses `show`, `hide` or `opacity` (its own intro), as R. The Count's already did. Their written-down AIs keep their own wake-up tests. Clones built before this are flagged for a rebuild (new engine version).
- **Enemy Maker: AI scripts of DLC clones can add attack boxes (`hitbox`), and five DLC copies hurt and shoot on their own frames** (2026-12-08; game-tested, C-em-ai-hitbox-dlc): the new action `hitbox L, T, R, B` (a box L..R px ahead, T..B px below) or `hitbox frame N` (box N of the frame its animation shows, turned with its picture) hurts players for that frame, the way the DLC enemies' own code pushes its attack boxes; only on clones of DLC enemies (the AI check refuses it on base-game enemies). The written-down AIs now use it: Hellmont's whip hurts only on its swing's frame 4, Peepilliary's attack and the Fire Pillar's flame hurt through their frames' boxes (no longer a 0.6 s touch box or a small touch at its base), R. Skele-Dragon breathes fire on every second opening of its mouth (every one on Hard) and Decapiclops fires its eye shot 0.7 s into its look frame, as their own code times them. Clones built before this are flagged for a rebuild (new engine version).
- **Mod Loader: chapters installed in package numbers 64-99 show their own titles** (2026-12-08; offline-tested, not tried in the game yet, B-proxy-sl99-row-titles): a game text id has room for 64 packages, so a chapter in package 64-99 showed another chapter's title (or none) in Select a Chapter and on the single player page. The Mod Loader now keeps one small text package of its own, `HoDTitles_NN` (a free number below 64, kept free for it), with the titles and music names of the packages 64-99, and points their ids there. It is made, updated and removed by itself at Start and after every install change; mod lists and packs made from an installed chapter keep the chapter's own ids.
- **HoD proxy: the records of chapters 33-99 are never written over when their file can't be read** (2026-12-08; offline-tested, not tried in the game yet): when `chapters.json` was there but could not be opened at load (held by another program, no access, a cloud file not on this PC), the game started with no records for chapters 33-99, and its next save replaced the file's records with that session's. Now that start shows no 33-99 records and leaves the file as it is until a later load reads it. The Mod Loader's Start also refuses more than 99 stages in the chapter list (Select a Chapter holds 99 at most).
- **HoD proxy and Mod Loader: a start from Steam or the game's exe with more than 32 stages installed** (2026-12-08; offline-tested, not tried in the game yet): only the Mod Loader's Start used to grow Select a Chapter to 99 entries, so a start from Steam, the exe or another launcher with more than 32 stages installed could crash when Select a Chapter opened. The Mod Loader now leaves `hodmods\stagelist.keep` next to the game while more than 32 stages are installed, and the HoD proxy grows the screen at every start while that file is there.
- **HoD proxy and Mod Loader: chapters 33-99 stay out of online lobbies** (2026-12-08; offline-tested, not tried in the game yet): with chapters above 32 installed, the game's own online lobby (F6 > Online) could list them, and picking one makes the lobby read past its 32 chapter slots. The lobby's chapter list now gets the game's own answer again, so it shows chapters 1-32 only, and the Mod Loader's Start (and the editor's Play) refuses while online play is on in the game's settings (`netplay_enabled` in `harmonyrecomp.toml`) and a chapter above 32 is installed, as the Online panel already did. Single player keeps chapters 33-99.
- **Enemy Maker: the Dead Warrior copy's walk has its foot steps, and Persephone's first attack its sound** (2026-12-08; game-tested, C-em-tick-sounds): timed as their own code times them, by the animation's ticks (the Dead Warrior's sound 98 twice a walk cycle, also while it walks on after a leap, Persephone's sound 74 55/60 s into her attack). The Dullahan's turn steps and Aliorumnas's cast sound stay with their own code.
- **HoD proxy: Select a Chapter shows the records of chapters 33-99 again when more than 32 stages are installed** (2026-12-08; offline-tested, not tried in the game yet, B-proxy-sl99-empty-records): with more than 32 stages, the score panel of a chapter above 32 showed another chapter's best time, or 0 and 0:00.00, instead of its own records or "no record". The panel now reads the chapter list where the grown Select a Chapter screen keeps it.
- **Enemy Maker: the Cave Troll, Dead Warrior and Aliorumnas copies' AI scripts show, hide and play on their whole body** (2026-12-08; game-tested, C-em-exe-body-sprites): these three draw their body from a still pose picture and an animated one, and an AI's `hide`, `show`, `opacity`, `offset`, `rotate` and `scale` used to reach only the first animated picture. They now act on every picture of the body: `hide` hides the pose that was shown and `show` brings back that same pose, and `anim N` / `attack N` play on the animated picture and hide the pose, as the originals' own code does before each animation.
- **Enemy Maker: 64 cloned enemies instead of 32** (2026-12-08; game-tested, C-em-clone-slots-64): the Enemy Maker, Mod Loader, proxy and AI engine now take 64 clone guest addresses. The first 32 keep their addresses (0x86000000-0x87F00000), so clones built before still work; the new 32 sit at 0x89F00000-0x8BE00000 and are handed out only once the first 32 are in use. A clone at a new address needs the new proxy.
- **Enemy Maker: AI copies no longer replay the same random choices every play** (2026-12-08; offline-tested, not tried in the game yet): an AI's `chance`, `random` and `randint` started from the same numbers every time, so a boss copy made the same moves in the same order in every play. Each enemy's numbers now also come from the game's own random number for it and a number that changes each play. Online, every machine uses the same numbers: the stage seed the host sends at the start, mixed with the enemy, so a copy makes the same choices on every screen (2026-12-10; offline-tested, the two-PC check C-em-ai-seed-online is owed). Test kits that need the same choices every time set `HOD_AI_SEED` (any whole number) in their game environment.
- **Enemy Maker: the R. The Count copy ("its own AI") presents himself like the original** (2026-12-08; game-tested, C-em-2): he can now be hit (every hit used to pass through him, so he never transformed or died), and only on his head, as in the original. He stays unseen until a player enters his room, then blinks into view. His teleports really hide him: he vanishes at once, glides unseen and blinks back in for 1 s, instead of sliding across the room in plain view. His cape opens for every fireball fan, which comes on the cast's 4th frame, and he can be hit only from the cast until shortly after it, as in the game. At 60% HP his true form appears and plays its own animations. The Start-from preset that was called "Count Dracula" was a simple lookalike; it is now "Dracula-like, simple" (his real AI is the copy "R. The Count").
- **Enemy Maker: AI scripts can wait for an animation frame and see their room's edges, and picture actions reach the whole body** (2026-12-08; offline-tested, not tried in the game yet): new values `anim_frame` (the frame the animation shows now, the number the original enemies' own code checks, so a script can shoot on the cast's frame 4 instead of after a guessed wait), `room_left` and `room_right` (how far its room's edges are). On copies of DLC enemies with a body of several parts (R. Red Skeleton, Decapiclops, Oxocutioner, Chimyriad, Ukoback, R. The Count), `offset`, `opacity`, `rotate`, `scale`, `show` and `hide` now act on every part of the body instead of only the first one, and `hide` then `show` brings back only what was shown. R. The Count's `anim` plays on his cape, the part his own code animates.
- **Enemy Maker: six "its own AI" copies time their steps by animation frame** (2026-12-08; offline-tested, not tried in the game yet): Malachi's sound comes on his animation's frame 14, the Axe Knight and Disc Armor stop on their walk's step frames, the Harpy beats its wings on frames 19-21, and the Moldy Corpse lurches and the Minotaur surges on their walk's frames, as the originals' own code does, instead of guessed steady speeds and waits (in the preview; in the game for the Axe Knight's "Only my AI" copy, the only one of the six that offers it).
- **Enemy Maker: four more "its own AI" copies follow their originals' frames** (2026-12-08; game-tested): the Skeleton Gunman fires on every loop of its aiming animation (frame 6) instead of once, the Mimic chomps (sound 205) when its body shows frame 18, the Merman's wind-up ends on its animation's frame 12 instead of after a guessed 1.85 s, and Persephone holds still for the first 0.6 s of her creep before moving in, as their own code does. The Skeleton Gunman, Mimic and Merman copies keep their old timing on an engine without the frame value.
- **Enemy Maker: the Decapiclops copy's eye shot flies at the player, and its sweep drops falling shots** (2026-12-08; offline-tested, not tried in the game yet): the Decapiclops shot was sent a setting that made it a harmless helper firing two extra shots; `"dokugan eye"` now flies as the original's eye shot, a new shot `"dokugan bomb"` falls as its sweep's, and the "Its own AI" copy aims its eye shot at the player.
- **Enemy Maker: the Decapiclops and Kung Fugu copy notes are up to date** (2026-12-08): they said the copy fires nothing; it fires the original's projectile, and the notes now say how that differs (the Decapiclops copy's shots are not aimed).
- **Level Editor: Menace's AI areas are drawn in his room** (2026-12-08; offline-tested): a new view under Enemies in the Layers list, "Boss AI areas" (on by default, the eye turns it off and the editor remembers it), draws the spots Menace's AI decides with: his floor, the ledge, the two rooms above, his walk clamp and his aim points, labelled like the Hitbox overlay's AI view, where the HoD proxy puts them for the room he is placed in (a stock Menace keeps his own stage's coordinates). Gergoth (attack window, fall line, wall stops), Brauner (intro area, centre, perches) and Dracula (his room's centre) get theirs too. They follow the boss and the room as you edit.
- **Hitbox overlay: a steady, readable legend beside the timer** (2026-12-08; game-tested, C-api-draw-screen): the colour legend sits at the top right just left of the stage timer, in three short columns, so it no longer covers the player's HUD. It no longer flickers while the view scrolls: it is drawn in screen space, placed with the camera the game draws that frame with, on whole pixels. Its text uses a smaller bold font with a black outline on a near-solid dark backing. The AI view's labels in the world are back in the overlay's first small block font, now in bold, and move with the boxes they label instead of juddering a pixel back and forth while the view scrolls.
- **Script mods: draws in screen space** (2026-12-08; spec v0.66; game-tested, C-api-draw-screen): `hod.draw` and `hod.draw_quads` take `space = "screen"`: x / y are pixels of a 1280x720 screen, and the HoD proxy places the draw with the camera of the moment it is drawn, so a HUD-like draw stays still while the view scrolls (WASM: flags bit 3). Spec v0.67 (C-api-draw-snap, game-tested): screen-space draws also stay put while the view shakes, and `hod.draw` takes `snap = true`, which puts a world draw on exact screen pixels with whole pixels per texel, so small text keeps its shape while the view scrolls (WASM: flags bit 4). Both now land on exact pixels: before, the game rounded every draw to whole stage pixels.
- **Mods: attack_speed now speeds up the co-op skeleton's throw** (2026-12-08; offline-tested, not tried in the game yet, C-proxy-attack-speed-re): `hod.modifier{stat = "attack_speed"}` also counts a player's X / Y action state (state 53, the skeleton form after dying in co-op) as attacking, so its throw comes k times sooner and its animation runs k times faster (B-proxy-attack-speed-state53).
- **Mod Loader and HoD proxy: chapters above 32, in single player** (2026-12-08; game-tested, C-proxy-chapters-33-first): a mod can now be installed as chapter 33-99 (the chapter list still holds 32 stages in all). The game's save only has room for the records of chapters 1-32, so the HoD proxy keeps the clear marks, best times and high scores of chapters 33-99 itself, in `hodmods\_chapters\<profile>\chapters.json` beside the game save, and the game's own save never gets them. Chapters 33-99 play their stage's own music (no music picks yet). Online play stays at chapters 1-32: the Online panel refuses to host, join or start while a chapter above 32 is installed.
- **Level Editor: the player walks under a top quarter just above its head** (2026-12-08; game-tested, C-editor-quarter-head-clearance): with Extended collision, a ceiling of top quarters 1-7 px above the player's head no longer stops the walk; a body that reaches the quarters still stops at their side.
- **Proxy: one hook that can't be installed no longer turns off boss rules or tagged warp mirrors** (2026-12-08; offline-tested, C-proxy-hub-parts): if a PC's game build refuses the enemy-switch group hooks, only switch groups go back to the game's own switches (boss tags and required enemies stay on); if it refuses the warp mirror message hook, switched mirrors work as normal mirrors (other tags stay on). The Mod Loader shows a warning naming the part.
- **Level Editor: a secret boss stays asleep until someone finds it** (2026-12-08; game-tested, C-proxy-secret-boss-wake): a stock boss marked "must be beaten" without a Target tag now waits until a player reaches its room, so the Puppet Master no longer plays his entrance at the stage start from across the map; he plays it when you find him.
- **Mods: how to add new enemies for the Level Editor, with an example** (2026-12-08; game-tested, C-editor-mod-enemies): `docs/HODMOD_REFERENCE_FOR_AI.md` section 9.0a explains how a mod you add brings enemies that the Level Editor lists and levels can place: the manifest fields, the file layout, the limits, and what happens when the mod is off or missing. `examples/mod_enemies` is a small example mod, the Mist Bat: a Bat clone with its own name, stats, picture and a Lua script. Its `make_example.py` packs and checks it.
- **Mod Loader: Start checks the Level Editor's own installs** (2026-12-08; offline-tested): a level the editor installed itself is now refused when a game mod it needs is off, like any chapter. Play's test copy never stops a Start; the page says what it is missing.
- **Music: converting an older pack no longer holds up saving your other packs** (2026-12-08; offline-tested).
- **Hitbox overlay: an AI view of the room** (2026-12-08; game-tested, C-proxy-rooms): a new layer (key End, or its own option; another option turns it off at a stage's start) shows how enemy AI reads the room: every room border, each enemy's room tinted and labelled, a line to the enemy's target and ticks where it senses a wall. For mod makers, the HoD proxy gains `hod.rooms` and `hod.room_at` (the game's own room of each stage cell, the one enemies compare with their targets'). Enemy Maker boss copies (Menace, Gergoth, Brauner, Dracula) also show the room their AI was moved into and the spots and areas it decides with (`hod.ai_view`; C-proxy-ai-view). Enemy Maker base clones with an AI show what their senses read: the target, the sight ray (clear or blocked), the wall and ledge probes at the points asked with their answers, and the patrol side (C-proxy-ai-senses). With `hodsense play --overlay-feed`, the layer also shows how Game-sense reads the stage: its rooms, the spots it can stand on and the moves it has worked out (C-proxy-debug-feed). For mod makers and tool writers, `hod.debug_feed(name)` reads shapes any outside tool writes to the game copy's `hodmods\debug\<name>.txt`.
- **Proxy: a Menace copy on an online host goes for players on its own room's ledge and floor** (2026-12-08; offline-checked, two-PC check C-proxy-menace-online-rects owed): his target pick's four player rect tests now use the copy's room (a hook on the game's rect test, only for starts with boss copies).
- **Enemy Maker: the R. Skeleton and Count Dracula "its own AI" copies act like the originals** (2026-12-08;
  offline-checked, game-tested, C-em-2): the Skeleton's bones flew twice as high and far (the copy used gravity
  1280; the game's bone falls at 640). Dracula's dash ran out of his room to the next wall; now, like the game, it is a
  backdash (he keeps facing the same way) that only starts with the player behind him and stops 16 px inside his room's
  edge, and his teleport glide stops there too. His teleport glide now really carries him across his room (in the game
  he stayed at its edge): each teleport lands on a random spot of his whole room, the edges a bit more often, as in
  the original. Copies of DLC enemies whose AI asks for "the room it started in" (`room(home)`: Altair, the
  bats, Death, Medusa, the panther, Ketsugan, Ukobach) now get that room; before, it never matched.
- **Extended collision: the space under a floating top quarter is free** (2026-12-08; game-tested):
  the 8 px under a top quarter block read as solid to enemies, items, shots and the water test, so an
  enemy could stand on air under one. Now only the player's walk sees that space as part of the block, and only when
  the player's body reaches the block (so walking into its side still stops); a player whose head is under it walks on.
- **Game-sense review clips** (2026-12-08; offline-tested, T-hs-review-clips): a recorded kit case can name `"clips"`: the pieces of its video to watch or hear, found at the moments a read saw the event (an enemy's state turning to its attack, a leap to its next skid), each cut with the game's own sound and a caption, joined into one short MP4 per question in the run's `review` folder with a `REVIEW.md` answer list (a trigger that never came says "not seen in this run"). The kits em_frame_presets2 and em_tick_sounds now end with one-enemy launches (copy and control) for the Mimic's chomp, Malachi's claw, the Dead Warrior's steps and walk after a leap, and Persephone's attack sound. Reads can pick the enemy nearest an x (`near`) and read 16-bit words.
- **Game-sense: ledge swings plan with the sword's real arc** (2026-12-09; offline-tested, not run in the game yet): from the ledge in front of Ryukotsuki every swing missed his chest box: the stand was planned with one box around the whole swing, but the sword sweeps down from overhead and its far part never reaches as high as that box's corner. Game-sense now remembers each piece of the swing it has seen this run and picks the stand where a piece really reaches the hurt box without touching a guard. His test level moves the ledge 16 px higher (48 px over his floor), runs it the whole width of the room with no gaps, widens the room to the left and places him in the middle, so a stand exists wherever he drifts.
- **Game-sense: the way to that ledge goes around the boss, not through him** (2026-12-09; offline-tested, not run in the game yet): the player was always behind Ryukotsuki, and every route to the ledge in front of him went through his body, so his touch knocked the player back to the floor before a swing. The walk to the ledge now treats his body as a no-go area and climbs over him when the level has a way; a strike that finds him moved off the ledge's reach plans again instead of swinging into his guard. His test level adds steps and a high bridge over his head for this.
- **Game-sense: a boss whose only hurt box is up high is struck from a ledge** (2026-12-09; offline-tested, not run in the game yet): when a boss's one hurt box is above every swing from its floor (Ryukotsuki's form 3, on his chest) and a ledge in the room puts the player's sword into it, Game-sense climbs onto that ledge and swings from where the swing reaches the box without touching one of his guard boxes first. The Ryukotsuki own-states test level is now plain (no background tiles) and has rows of thin ledges 32 px over his floor for this.
- **Game-sense: jump attacks avoid a boss's guard, and thrown sub attacks are aimed** (2026-12-09; offline-tested, not run in the game yet): a jump attack now takes off outside the boss's body, and plans the swing so that its own frames (learned from an earlier swing in the run) reach the hurt box without first touching one of the boss's guard boxes, where a hit does no damage; it may drift in during the jump to get there. A thrown sub-weapon or soul is watched as it flies, and once its arc is known Game-sense walks to a spot where that arc passes through a hurt box up high before it throws (Ryukotsuki's form 3, whose only hurt box is far above the floor). Each run now also writes a swings file beside its report, with every frame of each jump swing and throw next to the boss's hurt and guard boxes.
- **Game-sense: a boss on the floor is fought on the floor** (2026-12-09; offline-tested, not run in the game yet): a hurt box that flashed up high in front of a boss for a moment made Game-sense treat the whole boss as flying and only try jump attacks. It now checks a few readings and jumps only when every hurt box stays up high, and its log says which box a jump attack aimed at.
- **Game-sense: no more endless jump attacks at a ground boss** (2026-12-09; offline-tested, not run in the game yet): one odd swing could make Game-sense think its sword reached only a few pixels up, so it treated a boss standing on the floor as flying and only tried jump attacks for the rest of the fight. Such a swing no longer counts, a later swing that reaches farther undoes it, and jump attacks now aim well into the hurt box instead of its edge.
- **Game-sense: better aim at bosses** (2026-12-09; offline-tested, not run in the game yet): a strike at an enemy with several hurt boxes now aims at the box its hits land on (else the boxes over its body), not one box around all of them, which left jump attacks short of Ryukotsuki's narrow body; a strike re-aims when the target teleports instead of giving up; after two misses standing on top of a boss the next strikes stand a little farther back; and a background `burst --bg` at the end of a run keeps all its frames (it saved black 1x1 pictures once the game closed).
- **Game-sense: walk-through runs with an immortal player** (2026-12-09; offline-tested, not run in the game yet): a kit's setup can say `"keep_alive": true` (or `{"every_s": S}`): a test-only mod keeps the player alive, cutting a hit that would kill to leave 1 HP and healing back to full every 2 s, while hits still land and are counted. `play --no-fight` walks the route to its goal (`--until room:N`, `explored`, `boss` or `time`) without attacking, picking fights or dodging, so one start can walk past a row of rooms with one enemy each. Both are described in tools/hodsense/KITS.md.
- **Game-sense: online checks with chapters above 32** (2026-12-08; offline-tested, T-hodsense-netplay-after-start): a kit's `setup.netplay` can say `"when": "after_start"`: online play stays off for the Mod Loader's Start (which refuses a chapter above 32 while it is on) and goes on right after it. Multi-instance kits can install their test level as chapter 33-99 and set online play on game_mi's settings: instance 1 then plays offline and the other instances go online.
- **Game-sense passes enemies that respawn** (2026-12-08; offline-tested): an enemy that comes back where one of its
  kind was killed in the same room is no longer stopped for and fought, only when it closes in on the player (or
  right after a move past it failed); `--until clear` no longer hunts it. Its spot is remembered for later runs, and
  the play report counts how many were passed.
- **Game-sense holds the air jump for high ledges** (2026-12-08; offline-tested): a jump that falls back just short
  of a ledge above is now also tried with Jump held to the top of both rises, so Chapter 1's climb out of room 41 is
  planned again (4 -> 14 reachable rooms offline). Calibrate measures the held air jump, and play presses a plain air
  jump as long as calibrate does (0.2 s, was 0.12 s: it rose lower than planned).
- **Game-sense times its jumps onto swinging and moving floors** (2026-12-08; offline-tested): a jump onto a moving
  floor now waits so it lands just as the floor reaches its end, instead of taking off then and finding the floor
  gone (Chapter 1 room 48's pendulums over the spike pit). Getting off a moving floor no longer waits for the feet to
  stop, which let the floor carry Soma back. Offline maps can add a level's pendulums too.
- **Game-sense plans with a swing's real height after a miss** (2026-12-08; offline-tested): the learned reach only
  grows, so it kept saying Soma's swing reaches 84 px up while it really reaches 58. After a missed swing whose own box
  stayed lower, autoplay now plans the rest of the run with the height it saw, as it already did for the forward reach.
- **Dracula copies' 2nd form picks its attacks from its own room; a Lua `shoot` of the bone makes one bone** (2026-12-08):
  the proxy never hooked the 2nd form (it has no room words), and it looked for both later forms from the controller's
  think, which never runs, with the wrong handle lookup: so neither form ran in its own room (the 3rd form's walk to its
  room's centre and brain included). Now they are found from the controller's update. And the behaviour API's enemy
  shot left the bone's argument at 0, which makes a bone spawner (two bones), as the AI engines did before.
- **Game-sense autoplay retries ways it gave up on once its navigation changes** (2026-12-08; offline-tested): a room
  link that failed twice was skipped in every later run; now it is skipped only by the same navigation code, and for
  at most 5 runs.
- **`hodsense.py run` stops at once on a Python without vgamepad** (2026-12-08): it says so before making a game copy
  or writing any result, instead of failing at the pad and leaving an ERROR entry.
- **Game-sense air hunts jump at a boss's high head** (2026-12-08; offline-tested): autoplay's air hunt (a flyer, or a
  boss whose hurt box sits above the ground swing) now plans only jump and dive attacks. Against Dracula's head it kept
  picking a ground swing that the learned reach said would reach 84 px up, while the real swing reached 58.
- **Game-sense navigation: a late air jump under a low ceiling** (2026-12-07; offline-tested, not tried in the game
  yet): when an air jump at the top of a jump would bump a ledge above, routes also try it pressed a little into the
  fall, which carries farther. Chapter 1's climb out of room 41's upper part (onto the ledge under a ledge) is now
  planned, so autoplay's offline reach grows from rooms 41/42/47/48 to 14 rooms.
- **Game-sense records videos of game test runs** (2026-12-07): `hodsense.py record` or a kit's `"record": true`
  writes an MP4 of only the game window (also when it is covered; it never takes focus) with only the game's own sound,
  encoded while it runs (the GPU's encoder when there is one). One file per case and per game window, next to the
  run's results; dropped frames are counted.
- **A custom chapter no longer loses its music because of its package number** (2026-12-07; game-tested): the game looks stage music up in package order and stops at the first higher chapter, so a chapter installed in
  a later package than a higher one had no stage or boss music and no music-zone switches. The Level Editor's Install
  now picks a package number that keeps the order where it can; it and the Mod Loader say so when a chapter ends up
  without music.
- **Enemy Maker clones can fire from the right spot** (2026-12-07; not checked in the game yet): `shoot "NAME" from
  X, Y` starts a shot X px ahead of the enemy and Y px below it (negative: above). The official-AI copies use their
  stock shot points, so a Fish Man copy spits its fireball from its mouth instead of along the floor (also Bone
  Pillar, Axe Armor, Skeleton, Giant Bat, Kung Fugu). Rebuild a clone's module to get it. The other copies with shots
  start them where their own code does too (Medusa, Mummy, Skele-Dragon, The Count, Decapiclops, Oxocutioner's souls,
  Chimyriad, Slogra, Fish Head, Gaibon, Ukoback, Beelzebub, Legion's lasers, Ryukotsuki's breath and fire fan).
- **Importing an older mod list says why its set code can't match** (2026-12-07): a list that names Custom time limit or
  Music zones (both part of Enhanced Level Editor Features now) no longer ends with "import the list again"; the Mod
  Loader says the list is from older tools and that its maker can save it again.
- **Level Editor: Menace, Brauner and Dracula copies get their own room notes** (2026-12-07): a copy made in the Enemy
  Maker now says the room size it needs (Menace 2592 x 1328 px, Brauner 672 x 192 px, Dracula 512 px across) instead of
  "put his room at the stock coordinates", and the level check warns when a copy's room is smaller
  (or, for Menace, when its floor is below y 1984). The stock bosses
  keep their stock coordinates.
- **Dracula copies' third form fires its big attacks in its own room** (2026-12-07): with the HoD proxy, a copy of
  Dracula made in the Enemy Maker no longer walks to x 320 of his own stage before its three big attacks (where, in a
  room elsewhere, they never fired): it walks to the middle of the room it stands in and fires there.
- **Dracula and Menace copies choose their moves from their own room** (2026-12-07; game-tested): with
  the HoD proxy, a Dracula copy's second form picks its middle-of-the-room moves near its own room's centre (it used
  only its "near a side" moves away from his stage), its third form dashes back toward its room's middle only when it
  is far from it, and a Menace copy uses his edge moves near his own room's walls (not near his stage's). Offline
  games; online, these stay as before.
- **The Enemy Maker says when a copy's own sounds can never play** (2026-12-07): a cloned enemy or base-game copy with
  sounds of its own but no AI of yours now shows a note under its Sounds list: only a `sound` line in its AI plays them.
- **Tools run from source no longer call a good enemy module "damaged"** (2026-12-07): with a Python that has no
  `pefile`, installing a level warned that its module was damaged or built for another recomp. The packaged tools were
  not affected.
- **Script mods can end a native attack without a second landing sound** (2026-12-07; spec v0.61; game-tested): `hod.reset_attack(p)` clears the attack as the game's own landing does, without changing the state or
  playing anything. Nathan's fix for the lost double jump after a landed air whip used the landing state, which
  played the landing thud twice; with this call he stands and the thud plays once.
- **Muting one player's native voice no longer mutes the other player on the same host character** (2026-12-07;
  B-proxy-mute-voice-per-seat; game-tested): `hod.mute_native_voice(p, on)` now silences only player p.
  Before, two players on one host character (both Nathan online) shared one switch, so one player's mute silenced both.

- **Two players on the same host character keep their own motion maps** (2026-12-07; B-proxy-motion-map-per-seat;
  game-tested): `hod.motion_map(p, ...)` now changes only player p's whip poses. Before, two players
  both playing one mod character (two Nathans online) shared one map, so the last call set both, and words could be
  lost. A mod that remembers the map it sent must remember it per player (or send it every update): one cache for
  the whole character now leaves the second player's map empty. A remote copy's spawn also no longer resets this
  machine's player's `native_off` groups and air jumps.
- **A Legion copy gets its body box from `walls on`** (2026-12-07; checked in the game): an Enemy Maker Legion clone
  with only its own AI passed through walls and never fell, because the room check asked about the wrong spot. Cloned
  enemies need their modules built again (Build modules) to get the fix.
- **A Brauner copy stays in his own room** (2026-12-07): a Brauner boss copy placed in another room no longer moves back
  to the place of his stock room during the fight. Checked in the game: he stays in his room.
- **Script mods can give or take the game's own items** (2026-12-07): `hod.modify_item` now also works on base-game and
  official DLC items that a mod lists in `behaviour.items` as `{"official": <number>, "kind": "<kind>"}`. A mod that
  names a DLC item needs that DLC installed. Game-tested.
- Game-sense: a boss whose weak spot is above every ground swing (Dracula's head) now gets jump attacks after a few
  misses instead of a hundred ground swings: the air try is no longer stopped by the boss's own body standing under
  it, and the "step closer" after misses stops at 60 px. Offline tests pass; the Dracula game run is next.
- Game-sense: better at flying enemies and crowds (offline tests only so far): it plans around a Medusa Head's weave,
  throws at a high flyer no jump can reach, counts hits on any enemy in a crowd, backs off when hurt, and stops
  repeating a dodge that does not work.
- Game-sense: autoplay now treats a level's "Stage boss" and "Must be beaten" enemies as bosses, whatever enemy they are (from the level file, or the installed chapter's boss rules), and a boss approach that keeps stopping for hits that never land now swings from where it stands.
- Game-sense: game mods that patch the game while it starts ("Bigger sound and object memory") are now applied in its test runs, and a run where one did not take effect fails instead of running without it.
- Game-sense: new kit reads `dlc` (an Enemy Maker DLC clone's sprite parts and facing) and `shots` (how many shots it
  fires).
- Game-sense test runner: two launches with their own tool folders now run in one command; a play run alongside a
  `watch` step fails it if the game closed; `--selftest all` no longer loses output; cheap `--at EVENT=read` hooks run
  at the moment of the event (2026-12-07; offline tests only).
- Game-sense autoplay fights bosses with weak points (2026-12-07; game-tested): a boss with several hurt parts
  (Menace's knee, heart, face) is struck one part at a time, from a spot whose swing reaches that part (a platform),
  and the part that takes the most damage is kept and remembered for the next fight. A boss floating above every
  ground swing with no platform in reach (Legion) is jump-attacked at once instead of after a few rounds of waiting.
- Game-sense: new `act hold X|Y|B --hold S` holds an attack button, and casting a host character's beast (RB) now counts as a success when the summon starts.
- **Mod Loader: an older mod list with its files imports again** (2026-12-07): importing a list saved with 0.8.1 failed with an error when it held Custom time limit or Music zones, which are now part of Enhanced Level Editor Features. Those two are now skipped and the list's other mods are added.

- **Game-sense fails a test whose game closed during play** (2026-12-07): some checks passed even when the game had
  exited mid-run, and autoplay waited to its time limit and could count the vanished enemies as killed. A play now
  stops after 3 seconds without the game and the step fails.

- **Game-sense checks several game copies on one PC at once** (2026-12-07; not run in the game yet): a kit launch can now start 2-6 copies of the test game. Each copy is driven and read through Game-sense: its menus, its pad, its reads and its autoplay, and several copies can play at the same time. A new read checks that no game window took the focus and that hidden windows still draw and run. The old multi-instance cases (Charlotte's online kick, the debug net messages, the roster swap, 4-6 copies sharing a pad) are in a kit.
- **Script mods read CON and MND** (2026-12-07): `p.con` and `p.mnd` (Lua `hod.get(p, "con")`, WASM `get_num` with the same names) are the player's CON and MND totals, equipment and timed effects included, as `p.str` and `p.lck`. `hod.modifier` can't change them. Game-tested.
- **Gergoth, Menace, Brauner and Dracula copies fight in any room** (2026-12-06; needs the HoD proxy that comes with
  these tools; game-tested): these bosses' AI compares positions with fixed numbers from their own stage
  (Gergoth attacks only while he stands at Chapter 1's tower x, Brauner's fight never starts outside his room, Dracula's
  last form never uses its three big attacks). An Enemy Maker copy now has those numbers moved to its own room while its
  AI runs: Gergoth's to the middle of the floor between his walls, the others' to their room's edges or centre. The
  stock bosses in their own chapters are unchanged. A copy's room should still be at least the stock room's size.
  Exceptions (2026-12-07, for crash safety): numbers the game also uses elsewhere are no longer changed, so Dracula
  copies' 2nd and 3rd forms keep their stock numbers (the three big attacks walk to the stock spot first), and Menace
  copies keep the stock edge bands and some stock target areas.
- **Game-sense autoplay finishes stages without a boss; kit runs keep their logs** (2026-12-06): `play --until clear` on a stage with no boss now hunts down the enemies left (any cost, a few tries each) and waits for the stage's end, instead of giving up with enemies alive. Its report says how many were hunted and which were given up. When a kit run removes its game copy, it first keeps the copy's proxy log and the game's newest logs in the launch's run folder. It also retries a file the closing game still holds, so no copy is left behind.
- **Game-sense starts a Survival run from the team lobby: `hodsense.py lobby start`** (2026-12-06): after Finalize Team the lobby (page 14) still needs Ready and Start the Game, so the Survival kits sat there for 120 s. The new step presses the lobby's row 1 until the stage loads (never Disband), with an offline selftest and a learn case (LK13) that records the rows after each press.
- **Game-sense navigation and action fixes from its first game runs** (2026-12-06): routes now break a standing
  breakable wall on the way (the game's map marks the wall solid, so no route was found past it) and keep a few pixels
  clear of spikes when landing; `nav hop` and `nav divekick` at an enemy walking at you wait for the right moment
  instead of walking into its reach; a jump right after a landing is no longer dropped; a dive kick that never starts
  reports whether the character may kick (a dive mod that did not apply); `goto` steps off spikes it was knocked onto.
  `act use` / `act heal` wait for the pad to be idle, press again once if nothing happened, and say which sign showed
  the use; `act intercept` counts a one-hit kill and walks to a far-off target first. The kit runner checks the pad
  before every case and starts it again if it went away.
- **Game-sense plays a stage by itself: `hodsense.py play`** (2026-12-06): explores, finds the boss area from the game itself
- **Game-sense autoplay jumps out of spike pits and hits enemies in the air** (2026-12-06): standing on spikes with no safe spot under it, it jumps out toward the nearest floor first. An enemy above its sword swing gets a planned jump or dive attack, then a thrown sub-weapon or bullet soul (for Soma, the Skeleton bone). Moving floors are watched until both ends are seen before it plans a ride.
- **Game-sense sees stage gimmicks** (2026-12-06): `hodsense.py nav solids` lists the collision objects a stage adds (moving floors, gates, lifts), with which ones move and the placed gimmick each belongs to; autoplay plans with the ones that stand still, so a closed gate is a wall. Collision codes 0x25 and 0x35 count as ledges, not spikes (Chapter 1 room 42 is crossable now). Offline so far: moving floors can be ridden in planning (`hs_ride`), and a strike that cannot reach its spot swings from where it stands instead of retrying.
- **Game-sense autoplay fights bosses more carefully** (2026-12-06): after its first game run it no longer walks through an attack on screen to reach a spot. It stops trying a way after three dodges in place, and when one more hit would end the run it heals or strikes only where no attack was seen. The autoplay test level now uses a weak copy of Astarte (attack 1) so the agent lives long enough to learn her moves.
- **Game-sense checks features during autoplay: `play --snap` and `play --at`** (2026-12-06): a kit can check a mod, enemy, item or boss while autoplay plays its test level, not in a separate scripted walk. `--snap EVENT` records the player, the enemies (HP, boss flag) and the stage clock when the run starts, enters a room, first sees a boss, kills an enemy, dies, beats the boss, every few seconds or at the end; `--at "EVENT=COMMAND"` runs one hodsense command there (a screenshot, a read, an item use, a pickup). Kit expects read them with `snaps`, `snap`, `bosses`, `hooks_ran` and `play_ok`; `tools/hodsense/KITS.md` "Folded kits" has the pattern. Offline-tested; not run in the game yet.
  (any stage: the boss enemy, the map marker, boss doors, or a test level's Boss room), travels room by room, kills
  enemies in its way, heals, carries on after deaths, gets past stuck spots, learns where a boss's attacks land and
  fights from the safest spot, and takes the fast way when the timer runs short. Ends with PASS/FAIL and a report;
  kits call it as a step. Built and tested offline only: not yet run in the game (`work/hodsense_1206/AUTOPLAY_DESIGN.md`).
- **Item icons from your own DS Castlevania ROMs** (2026-12-06): a mod's `rom-icon` recipe can now take an item
  icon from the player's Dawn of Sorrow, Portrait of Ruin or Order of Ecclesia ROM (USA, Japanese and Korean
  releases), drawn in the game's own item colours, and the Mod Loader's Art & Sounds page lists every item icon
  of those ROMs. Nothing is downloaded: the art is read from the player's copy. Game-tested
  (`docs/research/ROM_ART_RECIPES.md` 9.4).
- **Level Editor: "Stage boss" makes any enemy the stage's boss** (2026-12-06): a new box in the inspector, next to
  Target tag and Must be beaten. The enemy gets the Target tag, must be beaten to clear, gets the game's boss HP and
  attack scaling, and the level's boss music starts when a player reaches its room and fades when every Stage boss is
  beaten (an enemy with boss music of its own keeps it). The level check warns about a level with no boss music of its
  own, two Stage bosses where one plays its own music, and boss boxes in Survival (they do nothing there). Limit
  (`B-stage-boss-normal-class`): only Dullahan and the base-game bosses (and copies of them) get the boss HP and boss
  slot; any other enemy (Skeleton, Zombie, ...) as Stage boss, or as an Enemy Maker copy with "Counts as the stage's
  boss", keeps normal HP, because the game's base update would stop it from taking damage (the editor and the Enemy
  Maker say so next to the box); tag, clear and music still work. The bosses other than Dullahan are not yet checked
  as Stage bosses in the game. In the HoD
  proxy's boss rules: a Stage boss that leaves without dying no longer counts as beaten, an enemy seen dying stays
  beaten if it respawns, and the rules stay off in Survival. Needs the new HoD proxy (an older one gets Target tag +
  Must be beaten only). Not yet checked in the game (`docs/research/ANY_ENEMY_BOSS.md`).
  Limit (`B-boss-selfvanish-handle-alive`): the Stage boss box and the level check warn when the boss is a Vampire Bat
  (DLL_FCbat or a clone of it) in a level with more than one room: it vanishes for good when it leaves its start room and
  the stage never clears; keep it in one room.

- **Stage boss: boss music reads the right position; copy note corrected** (2026-12-07): the proxy's boss-music check read the player's position at an enemy's offset, so the music could miss a player standing in the boss's room (found in the first live Skeleton-boss run); it now reads the player's own position. The Enemy Maker's note on an unlisted base-game class's copy now says what happens: "Counts as the stage's boss" does nothing for the game on such a copy (normal enemy: normal HP, no intro, no clear, no music); tick Stage boss on its placement in the Level Editor instead. Needs the new HoD proxy for the music. Not yet checked in the game.

- **HoD proxy: it can't hang on its own locks any more** (2026-12-06): the four locks the proxy holds while it calls game code (mod art, the voice-language switch, the character roster, the Martial Arts cost line) are now waited for at most 20 ms (50 ms for the roster) instead of forever. On a timeout the proxy logs one line ("... the lock was held 20 ms by another thread: ...") and carries on safely: that frame is drawn without the mod's art, a voice bank is queued in the game's own language, a roster tick or a swap press is skipped (a received roster message is kept for the next tick). No timeout is expected in normal play; if `hodproxy.log` shows one, please report it. The roster's table build and save writes still wait as before (skipping them would lose data). Offline-tested (`tools/hodproxy/tests/harness/run_all.ps1`, new `waits` stress suite); game-tested.

- **`play_chapter --netplay`: online switches for a game copy** (2026-12-06): every copy of the older PC build starts with `netplay_enabled = false`, so the Multiplayer menus can't start. `--netplay` (with `--exe` the copy's harmonyrecomp.exe; optional `--netplay-name`, at most 15 characters, and `--netplay-server`, `""` = LAN only) sets those keys in the copy's harmonyrecomp.toml before the start and refuses the player's install; new `tools/hodlib/netplay_toml.py` (top-level keys only, line endings and BOM kept). The Mod Loader's Online Start and Start Instance 2-6 already set `netplay_enabled`. Tested offline on temp tomls (`py -3.12 tools/hodlib/test_netplay_toml.py`); game-tested.

- **Drawing helpers and the time-limit status, small fixes** (review leftovers, 2026-12-06): `hoddraw.lua`'s `b:beam` no longer spends one quad's budget when only one of its two quads fits (it draws nothing and counts both as cut); `D.text` and `D.afterimages` now count their sprites (4 vertices each) in the frame's vertex budget, as well as the draw count; NaN inputs no longer slip through (`line`, `beam`, `ring`, `pie`, `polyline`, `D.reserve`, `D.segments`, `D.frame` limits; the same checks in `hoddraw.h`). Enhanced Level Editor Features no longer says "no installed chapter asks for its own time limit" at every start: its status shows that only for a mod that does nothing else, and the time limits only when a chapter has one. Checked: `hod.menu_draw`'s sort by load order is under the table's lock after the round 2 merge too. Tested offline (draw helpers' Lua and WASM self-tests, time limit suites); the draw helpers are game-tested.
### Added
- **`hodtools items` lists the game's items** (2026-12-07): filter by type, name or package, pick a language, or save as JSON.
- **Level check: a note for Dracula copies in wide rooms** (2026-12-07): rooms wider than 640 px are flagged (the limit is a chosen margin, not measured).
- **Characters page: save a character's sprites** (asked by a player: "how do i pull sprites from the character viewer as a text file? or a png"). New **Save sprite sheet (PNG)** and **Save frame data (JSON)** links beside the character picker save every frame of the body art as one image, plus a text file with each frame's place in that image, its boxes and pivot, and the animations with their timings. The weapon bar has the same two links for the weapon shown. Everything comes from your own game files.
- **Host characters' script states can play on other players' screens too** (from Ender Belmont's notes on building the M-308 Gunner mod) (`mirror = true` in `hod.state`): another machine's copy of your character now runs the state's update every frame and its exit, as a replay (draw, sound and read only; the owner's machine still decides moves and hits). The owner can send two small numbers with `hod.mirror(p, a, b)` and every machine reads them with `hod.mirrored(p)`, on the state record that already exists, so it costs no extra network traffic. Built and tested offline, game-tested online.
- **Host characters' script states can follow the owner frame by frame online** (`mirror = "stream"` or `"buttons"` in `hod.state`; 2026-12-10): such a state sends one small record every frame. With `"stream"` the owner sends its own number each frame (`hod.stream(p, v)`, 0-65535); with `"buttons"` it sends the buttons the player holds, and the other machines' copies run your mod's `input` handlers as replays with them. Every machine reads the frame's value with `hod.streamed(p)`. A two-instance measurement showed the game's channel carries one record a frame with no loss or reordering. Built and tested offline, not yet game-checked (the first two-instance check failed and is still open, C-online-remote-mirror-stream).
- **Script mods can read a player's max MP** (from Ender Belmont's notes on building the M-308 Gunner mod): `p.mp_max` (`hod.get(p, "mp_max")`, WASM the same name) is the player's maximum MP, the number the game clamps MP to. Game-tested.
- **Script mods can time themselves in debug mode** (from Ender Belmont's notes on building the M-308 Gunner mod): `hod.cpu_ms()` (WASM `cpu_ms`) gives the CPU time the running handler has used so far, the same clock the 20 ms guard reads; it answers nil when debug mode is off.
- **Script mods can ask for the first wall along a line** (from Ender Belmont's notes on building the M-308 Gunner mod): `hod.ray_cell(x0, y0, x1, y1)` walks the stage cells the line crosses and answers the first solid one and where the line enters it, in one call (Lua and WASM; your own list of stopping codes optional).
- **Script mods read more stats** (from Ender Belmont's notes on building the M-308 Gunner mod): `p.str`, `p.def` and `p.lck` (the game's totals, every `hod.modifier` included, as `p.int`; Lua `hod.get` and WASM `get`). CON, MND and MP max aren't readable yet.

- **La-Mulana 2 as an art and sound source.** A mod's resources block can now read the player's own installed La-Mulana 2 (Steam, a Unity 2017.2 game: the player picks `LaMulana2.exe`; game code `LAMULANA2-STEAM`) as a `pc-game` source, as Gestalt: its sprites (also the ones packed in Sprite Atlases, such as Lumisa's, each cut to its own shape), textures for item icons and its sounds (Vorbis, decoded by the player's ffmpeg) for `rom-sprite` (`pc-frames`), `rom-icon` and `rom-sound` (`pc-wav`). Sprites of the same names cut from several pictures (Lumisa's costumes) are told apart by a set: `.../sprites/p/a2495e0f`; spaces in Unity names are written `_`. Examples `examples/script_features/lamulana2_art` and `lamulana2_icons`. The install is only read. Offline tests pass; game-tested (`docs/research/TEST_STATUS_INDEX.md`).
- **Game-sense is in the release package: `hodtools hodsense`.** The tools program now has the `hodsense` command (everything `hodsense.py` does except the kit runner `run`, which copies the tools' Python files and needs the source folder), and `hodtools hodsense-pad` for the ViGEm pad daemon; `hodtools hodsense --help` and `--selftest all` run from the package. vgamepad and its x64 ViGEmClient.dll are built in (the ViGEmBus driver itself is not shipped: install it for pad input); its learned menu data ships, this PC's `hodsense.local.json`, shots and caches never do. The package carries `docs\HODSENSE_FOR_MOD_CREATORS.md`, and the guide's Game-sense section is updated (guide PDF rebuilt).

- **Game-sense for mod creators: `tools/hodsense`** (source folder; not in the packaged program yet). It reads the running game's memory and says what happens: players' and enemies' positions, HP and hit boxes, each hit with its damage and attacker, the selected menu row, what is equipped or owned. It drives one background pad (walk, attack, pick menu rows) and ends each check with PASS or FAIL, so no test depends on reading a screenshot. A kit file (your mod, a test level, steps and checks) runs a whole test on a copy of your install: `hodsense.py run` (offline-tested only so far: no kit has run against the game yet). See `docs/HODSENSE_FOR_MOD_CREATORS.md` and the guide's Mod Loader chapter. Not covered yet: the chat wheel, items dropped on the floor.
- **Game-sense navigation: `nav goto`, `nav dodge`, `nav block`, `nav calibrate`** (offline-tested; not tried in the game yet). `hodsense.py nav goto --xy X Y` (or `--room N`, `--enemy SEL`) plans a route over the level's collision for the character in play and drives the pad along it: walks, slides under low ceilings, jumps and air-jumps to ledges and up through one-way floors, drops through them, falls off edges and takes warp mirrors, checking each landing and planning again on a miss; on the way it dodges enemy attacks and projectiles (stop, crouch, guard, jump, backdash, slide). `nav plan --level my_level.json` shows the route offline; `nav dodge` and `nav block` (Soma's guardian souls, Alucard's shield) stand and defend; `nav calibrate` measures a character's walk, jumps, slide and backdash and keeps them. A kit for the live check is ready (`work/hodsense_1206/kits/nav_gamecheck.json`).
- **Game-sense navigation: water, mirrors, breakable walls, backdash, hop, dive kick** (offline-tested; not tried in the game yet). Routes now swim (strokes, then the air jump once out of the water), use the editor's tagged mirrors (hidden, automatic, "Enter" door; switched ones with `--warps-on`) and break breakable walls on the way. New: `nav warps`, `nav warp M0`, `nav walls`, `nav break W0`, `nav backdash --times 3`, `nav hop zombi`, `nav divekick [zombi] [--straight] [--chain 1]` (Charlotte and Yoko with their dive kick mods and `--dive-mod`), `nav calibrate --water`; dodges can also hop over or dive away.
- **Game-sense actions: `act`** (offline-tested; not tried in the game yet). `hodsense.py act chests` lists the treasure chests and `act open` walks to one, presses RT and reports what it gave; `act use` and `act heal` use the equipped consumable (hold LT, press RT) and check the count and HP/MP, `act goto --heal-below 40` heals on the way; `act attacks` lists each equipped weapon, sub-weapon, soul, spell or glyph with its button and MP cost, the max MP, and whether a Dual Crush is possible (or why not); `act cast` fires one through the character's own button; `act dualcrush` performs one with a second player; `act strike --predict` and `act intercept` aim at where a moving enemy will be (walking, patrolling, jumping or floating), with jump strikes and dive kicks.
- **Game-sense: the chat wheel, floor items, menu walks, box-side reads** (offline-tested; not tried in the game yet). `hodsense.py ui explore` walks a menu page's rows and remembers where each leads, so `goto` reaches pages nobody wrote down; `ui learn-chat` finds the chat wheel (BACK in a stage) and `ui` then reports it open; `windows` lists the game's window objects; `read banks` lists the loaded sound banks; the `motion` field gives the body's current motion id. In kits: `watch` can play a pad sequence while it samples (`with_pad`), an expect can print the value it judged (`show`), and on two PCs the Windows Sandbox side runs hodsense too (`box_hs`, `"on": "box"` reads).
- **Game-sense listens: `hodsense.py listen`, and reads shown text** (offline-tested; not tried in the game yet). `listen` records only the game's own sound (Windows per-process capture, no driver or extra program) and, with `--match CHAR:IDS`, says which of that character's voices it heard, matched against the voice bank extracted from your own game files; Dual Crush voices are worked out from the game's own rules. `read text "Name"` finds a string the game has shown (it copies every shown text into memory), so a renamed item's popup can be checked without a screenshot. In kits: a `listen` step, voice and loudness checks (`heard`, `voice`, `loud`, `find_in`) and a box-side capture, so voice checks on two PCs and a music track over 32 MiB (built from your own stage music) are judged by the machine.
- **A drawing helper library for script mods, 2D and 3D: `examples/draw_helpers/`** (no proxy change: it draws with `hod.draw_quads` and `hod.draw`). `hoddraw.lua` gives lines and beams, circles, rings, arcs, pies, polygons and stars, gradients, strips along a path, trails and afterimages, a particle system, debug-font text and easing; and 3D meshes (cube, crystal, sphere, torus, cylinder, plane, your own) with a perspective or flat camera, back-face culling, a back-to-front sort, split faces against texture warping, light shading and an additive glow. Everything shares one budget under the 2048-corner limit and lowers its detail, with a log line, when a frame would go over. `hoddraw.h` is the same for C mods compiled to WebAssembly, for heavy meshes and particles. The example `crystal_spell/` spins a textured crystal over the caster with a glowing ring and sparks, from its own pictures (needs the textures change, `hod.texture`). Checked offline (`py -3 examples/draw_helpers/test_draw_helpers.py`) and game-tested.
- **Lua mods can read why a handler was cut: `hod.last_stop()` and `hod.clear_stop()`.** When the CPU time guard stops a Lua handler (past 20 ms; the 3rd stop within 10 s turns the mod off), `hod.last_stop()` returns the latest stop: `{why = "time", handler, nth, ago, cpu_ms, count, recent}` (which event or timer, which of its handlers, how long ago, how many since the last clear), kept until `hod.clear_stop()`. A script can repair what the cut handler left half-done. Lua only: a WebAssembly time stop already turns the mod off. Game-tested.
- **A host character's equipment columns can draw as a base character's.** A mod's host character entry takes `"menu_column": {"as_character": 1}`: on the equipment screens its icon column shows the Enchanted slot and its name, as Soma's does (with the character's own `menu_icons` icon when it has one). Base characters and characters without the key draw as before. Game-tested.
- **Script mods can ship their own pictures and draw quads with them: `assets.textures` and `hod.draw_quads{source = {texture = "glow"}}`** (also `hod.texture(id)` -> sprite, frame; WASM `texture`). A texture is a PNG of the mod's own (up to 16, 128x128, 15 colours each); the Mod Loader makes them one sprite on your PC from the mod's files only, and the HoD proxy loads it with each stage like any mod sprite. Needs a proxy after 0.8.1. Game-tested.
- **Characters page: every sound and every weapon swing read, and host characters' weapons.** No state's sound is "computed" any more: the Dual Crush voices show per partner (the partner's name, else START/ANSWER_WAZA) and by stage. Each weapon's swing now shows what the attack states start for it, for all twelve characters: Alucard's special weapons by index (the Tonfa, Valmanway and the shot weapons), Soma's thrown weapons, and Soma's, Alucard's and Shanoa's left hand. Host characters get the weapon bar too: their package's own weapon, its utility rows and the game's rows their mod opens for them, with art and swing. Read offline from the code; not checked in the game yet.
- **Behaviour enemies take `touch: {"status": ["poison", "curse", "stone"]}`: touching the enemy poisons, curses or petrifies** (Mod Loader only, one field line `setup attributes or ...`; curse and stone are not game-checked yet). The Mod Loader's refusal of the old enemy data keys (`stats`, `drops`, `soul`, `compendium`, `sprites`, `voice_bank`, `script`) and of `assets.textures` now says where each one lives: the enemy kit, the event filter `{enemy = id}`, or a one-frame sprite (`assets.textures` is taken again since: see the textures entry above).
- **Script mods can change what a B-slot item costs in MP: the `subweapon_cost` event now fires (Lua and WebAssembly) and `hod.modifier{stat = "subweapon_cost"}` works** (WASM modifier stat 18). `hod.on("subweapon_cost", function(p, item, cost) return n end)` gets the player, the item id and the cost the throw would take and answers a new cost; the modifier takes `scale`, `add` and, in Lua, `item = id` to change one item only. The result is rounded and held within 0-65535 (0 is a free throw); a cost above the player's MP still blocks the throw. It covers sub-weapons, bullet souls and B-slot glyphs for the base-game characters; the menus keep showing the game's cost, and Charlotte's spells, Maria's beasts and held items are not covered. Not game-checked yet.
- **Script mods can make a character perform its own martial art: `hod.cast_skill{player = p, kind = "martial_art", index = n}`** (WASM `cast_skill(p, 10, n, ...)`). It goes through the game's own command path, as if the art's input had been pressed: the game checks and takes the MP cost, so the script must not spend it. It works for Jonathan, Julius, Maria, Richter and host characters built on them, and only for an art in that character's own list; it returns nil otherwise. It used to return nil for every martial art. Not game-checked yet.
- **Script mods can scale a player's gravity: `hod.modifier{stat = "gravity", scale = 0.5, player = p}`** (WASM modifier stat 17). It works on base-game and host characters, in percent of stock (0.25 to 3 times, held within 145-1740): jumps go higher and falls slower with less, and the change shows mid-air. Stacks with other gear like the other stats. `source`, `weapon` and `part` are refused. The game's fall speed limit is unchanged. Not game-checked yet.
- **Script mods can rename an item: `hod.item_name(item, name)`** (asked by a modder: an Offensive Gear whip that renames itself as its owner's sub-weapon mastery rises, "Leather Whip" then "Chain Whip"). The name changes wherever the game shows it on your PC: the equipment and item menus, shops and the popup when you pick the item up. `name` is a text of the mod's package (so it follows the game's language) or a plain name of up to 63 characters (letters, digits, spaces and the usual punctuation, shown as it is in every language); nil gives the game's name back. Only your own screens change: nothing is sent online or written to the save. Game-tested.
- **Script mods can change the numbers on the status pages: `hod.menu_value(name, value [, character])`.** Stats, ATK, DEF, HP/MP and the resistances, for every character or one: set a number, or add to the game's own. Only what the menus show changes (your real stats, damage and the save stay as they are), only on your PC; nothing is sent online. Not tried in the game yet.
- **WebAssembly scripts catch up with Lua in four places** (Lua/WASM parity). A `hit` handler can take a fifth argument, the strike that made the hit (0 for any other hit), as Lua's; 4-argument handlers keep working. `modifier` can limit an `atk` bonus to one weapon (source = the weapon index, as Lua's `weapon`). The new `draw_pivot` import is `draw_palette` with Lua's `pivot_x` / `pivot_y`. The new `on_miss` import registers a `cast`, `item_use` or `pickup` handler with Lua's `miss=`: the answer the game gets when the handler can't run at that moment (its mod busy, or the handler trapped); before, a busy WebAssembly mod let the game's own cast or item through.
- **Script mods can give or take their own items: `hod.modify_item(p, item, change)`.** A change of 1 to 9 gives copies, -1 to -9 takes them, through the game's own inventory calls (the ones a chest and a used potion go through): the count stays within the game's maximum, a give adds to the stage score as a chest does, and an item taken down to no copies is unequipped. Only items the mod lists in its `behaviour.items` can be given or taken. The change is written to your save, so the Mod Loader says "This mod can add or remove items in your save" and backs your saves up before such a mod goes on. Game-tested.
- **Script mods can draw their own sprites on Character Select: `hod.menu_draw(sprite, frame, x, y, {screen = "select"})`**. A drawing stays until the mod takes it back (`hod.menu_draw(nil, {screen, name})` or `hod.menu_draw_clear()`), so a mod can set it once or change its frame every menu frame to animate it. Scale, angle, opacity, flip, tint, blend and palette work as with `hod.draw`. Only your own screen shows it: nothing is sent online. Not tried in the game yet.
- **`hod.menu_draw` also draws on the equipment screen, the other status screens and the Martial Arts page** (`screen = "equip"`, `"martial"`, or any other `hod.menu_screens` name). A drawing shows while its page is on screen. Game-tested.
- **Mods can set which palette row their character uses in menus, per costume: `hod.menu_palette(costume, row)`** (WASM `menu_palette`), or without a script the host character's `"menu_palettes": {"0": 40}`. The row is one of the character's own palette file, so a costume can show its own colours on Character Select and the lobby's player list. Only your own screens change: nothing is sent online or saved, and a stage keeps its own colours. Not tried in the game yet.
- **Host characters can choose their own hurt reaction: a `"hurt"` list in the character entry (or `hod.hurt_rule`) and the `hurt_react` event send a hit to one of the mod's states in place of the native flinch or knockback** (death is unchanged; this machine's player, others follow its state). Rules match the hit's kind (1-13, a list or "any"), or the reaction the game picked (26-30), and optionally the state being left; a Lua `hurt_react` handler answers first. Before, a mod had to wait a frame and call `hod.set_state`, which showed one frame of the native pose.
- **Script mods can stop a sound: `hod.sound` now also returns a handle; `hod.stop_sound(h)` stops a looping or long cue and `hod.sound_playing(h)` tells whether it still plays** (Lua and WASM). A mod's cues still playing stop when its effects are undone or it reloads.
- **Script mods can list this stage's actors: `hod.actors{kind = "enemy"}`** (enemies, shots, gimmicks or players; Lua and WASM).
- **Script mods can load a skill's or shot's art during a stage: `hod.preload_shot(category, id)`**, so `hod.cast_skill` can cast skills the player hasn't equipped (Lua and WASM).
- **Script mods can hurt their own player through the game's damage path: `hod.hurt_self(p, amount, {reaction, lethal, elements, from})`** (the number, flinch, knock-back and i-frames, DEF and armour abilities; never below 1 HP unless `lethal = true`, which kills through the game's own death). The `hurt` and `hit` events see source == target. WASM `hurt_self`. Not tried in the game yet.
- **Script rules take more options:** `hod.modifier` takes `round` (floor, ceil or nearest, before its limits), `hod.attack_rule` takes `scale` (the covered swings' damage times n), `hod.claim_skill` takes `character` (one of the mod's own host characters only), and `hod.damage_rule` takes `after_hit_seconds` (the rule only applies for that long after a hit that took HP). `part` on a modifier now says it was removed instead of "not in this engine build".
- **Damage rules can absorb and touch heals, and enemies:** `hod.damage_rule` takes `absorb = true` (the hit heals the player instead, with the game's green number), `heals = true` or `"only"` (the rule also or only changes the heals that pass through the damage code: ally strikes and heal colliders, not potions or blood), and a `target` that is one of the mod's own enemies (cancel, scale or set its hits). `hod.draw` and `hod.draw_quads` take `layer` (`far`, `bg`, `characters`, `front`, `front_pers`) to draw exactly on that layer. The dropped keys `flag` (damage rules), `weapon` and `swing_motions` (attack rules) now say what to do instead.
- **Script mods can resize or replace a player's hurt box: `hod.hurtbox{owner = p, box = {l, t, r, b}}`** (`mode = "grow"` adds to the game's own box instead, so animated shapes keep working; an optional `crouch` box is used while crouching). The box is the one enemies, their shots and hazards hit; it turns with the player, Spiked Mail follows it, and the hitbox overlay shows it. `hod.withdraw(h)` gives the game's box back. Each player's damage is still decided on that player's own PC, so nothing desyncs online. `mode = "touch"` makes a box that only reports what touches it (`hod.on("hurtbox_touch", function(h, attacker, kind))`: a player's weapon, sub-weapon or strike, or an enemy, its shot or a hazard), for props, decoys and shields. Not game-checked yet.
- **The package now carries Valve's `steam_api64.dll`** (the Online button's Steam library, from the Steamworks SDK 1.65 redistributables, shipped as the SDK Access Agreement allows), so nobody has to copy it in by hand.
- **Script mods (WASM): a `subweapon_cost` modifier can name its item** (game-tested), as Lua's `item =` does: `modifier`'s `source` is the item id for stat 18 (-1 every item).

### Changed
- **Item icon recipes reach the whole armor and weapon sheets** (from Ender Belmont's notes on building the M-308 Gunner mod): `item-icon-art` and `rom-icon` take cells 0-383 on the armor sheet and 0-255 on the weapon sheet (were 0-127 on every sheet), so a mod can put a new armour icon in the armor sheet's free cells 252-383 without carrying the whole sheet.
- **Custom time limit and Music zones are part of Enhanced Level Editor Features** (version 11): they are level editor features, so they are no longer game mods of their own. A level with its own time limit or music zones now needs Enhanced Level Editor Features (the editor's Level check, Install and Play ask for it). Chapters, levels, share packs and mod lists made before, which name the old mods, keep working with no re-save; old copies of the two mods are left out of the Mod Loader's list. The time limit and music zones were game-tested as their own mods and again under the merged mod.
- **Charlotte's and Yoko's dive kick mods have plain names**: "Charlotte: dive kick" and "Yoko: dive kick" (were "Jonathan's leftover jump kick" and "the jump kick every character has"); the triple jump's text names the dive kick mod. Nothing else changes.

- **A .hodmod without a `uuid` no longer loads.** Mods made before UUIDs (read up to 0.8.1 by the name-based rules) are refused with "mod <id> has no uuid"; levels, chapters and music packs are not affected. To keep such a mod's identity, write the UUIDs `identity.py --migrate <file>` prints into its manifest (the mod, each item and each package) and add the mod again. `docs/HODMOD_REFERENCE_FOR_AI.md` 2.3 says how.
- **Everything else made before UUIDs still loads, with a warning.** A music pack, a chapter, a level (or its game mod enemies named "mod:<id>/<enemy>", or the game mods it needs named by id) or a share pack without a uuid now says so where you see it: the Mod Loader's chapter and music pack rows, the Music tab's exports, and the editor's status line and Check level when you open or import it. A later release may stop loading these: re-save them (a level in the editor, a music pack by exporting it again from the Music tab), or run `identity.py --migrate` on a .hodmusic.

### Fixed

- **Level Editor and Mod Loader: levels with a cloned enemy install on OpenHoD again** (2026-12-13; tested offline only, the game rerun is owed, B-loader-fork-clone-pack-refused): since OpenHoD's enemy modules were left out of chapter packs, Install refused every such level on OpenHoD v0.14 ("its enemy modules are built for another game only"). Packs made only to install on this PC now keep them; exported chapter packs and mod lists still never carry them.
- **Game-sense: `lobby create/start --difficulty hard` no longer changes your Hard unlock, `--selftest all` no longer crashes, and `record` no longer writes into the game folder from the package** (2026-12-10; offline-tested): the save's "chapter 6 cleared on Normal" byte is set only when it reads 0 and put back on every failure, and `lobby start` locks it again only when `lobby create` set it in that game (before, `lobby start` wiped an earned unlock and a failed `lobby create` left an unearned one). Each selftest part now reports PASS, SKIP (a missing tool or module, or not in the package) or FAIL. `record` and `run --video` refuse in the package, and from the source folder say what is missing, before creating anything. The runner's copy clean-up only removes folders marked as Game-sense copies, so a `copy_dir` pointed at a real install can't lose it. The docs now list exactly what Game-sense writes, and warn that `pip install vgamepad` starts the ViGEmBus driver installer.
- **HoD proxy: the "more than 32 chapters" stop no longer risks a hang at launch** (2026-12-10; offline-tested): when more than 32 chapters are installed and the proxy can't hook a game build at all, its message and stop came from inside Windows' DLL loading, which could freeze the game with no window. The message now shows a moment later, at the game's graphics start, and the game then closes as intended.
- **Game-sense: half and quarter blocks are no longer taken for spikes** (2026-12-10; offline-tested only, not yet seen in the game, T-sense-collshape-codes): Game-sense read the Level Editor's collision-shape cells (codes 0x10-0x1F) raw, so the quarter blocks 0x14-0x16 looked like base-game hazards and autoplay would not cross them (two-PC run R2 C7). It now reads the start's shape table (the game's `kinds\collision_shapes.txt`, or a level file's own shape rows) and maps each shape to the plain block it acts like: a step, a wall, a ledge or a real hazard.
- **Mod Loader: joining an Online room from an old room no longer fails** (2026-12-10; offline-tested): a player still in an earlier room (for example after a refused start, when its host left and Steam made this player the owner of the empty room) got "leave the current room first" when joining or hosting a new one. The old room is now left by itself first; joining the room you are already in changes nothing, and Host while hosting keeps the same room. While the room's game is starting or running, joining or hosting elsewhere is still refused.
- **Mod Loader: an Online start can go ahead without a game mod a chapter needs, when asked** (2026-12-10; offline-tested): the Online start still refuses by default when an installed chapter needs a game mod that is off on this PC (such as Enhanced Level Editor Features), as the plain Start does. The loader's `/api/online/launch` request now takes `{"anyway": true}` to start regardless, with a note naming what is missing (for tests of a mixed room, or a player who accepts that the chapter may not work right). There is no button for it on the page.
- **Enemy Maker: Ryukotsuki's "Only my AI" copies can be hurt in their third form** (2026-12-09; offline-tested, not yet checked in game): the game makes him unhurtable while he plays his stance, step, wind-up and firing animations, and the copy's third form stood in his stance the whole time, so no hit did damage. The preset now plays his own third-form animations, and as in the game he can be hurt during his slam and while he holds his fire fan or rain (B-em-ai-ryukotsu-form3-anim).
- **Enemy Maker: the R. Skele-Dragon's "Only my AI" preset breathes fire again** (2026-12-09; offline-tested, not yet checked in game): it waited for its mouth to open but never started the mouth's opening animation, so it never fired; it now plays it on attack, as the original (B-em-whitedra-mouth-anim).
- **Game-sense: `play --no-fight` walks through an enemy it can't jump over** (2026-12-09; offline-tested, the walk-through kits' rerun owed): a big enemy standing in the way (one no jump clears) ended the walk; with `--no-fight` the player now walks through it and takes the hit (B-hodsense-walk-blocked-no-fight).
- **Game-sense: a hit by an enemy's attack box is no longer counted as a shot** (2026-12-09; offline-tested, C-em-ai-hitbox-dlc rerun owed): `hits` tagged a hit "shot" whenever the box was filed apart from the enemy's body, which the game also does for an Enemy Maker `hitbox` box. A tagged hit now says `shot_kind` "object" (a flying shot) or "record" (an attack box).
- **Online, abilities and equipment a script mod changes mid-stage show on the other players' screens at once** (2026-12-08; needs the HoD proxy that comes with these tools; game-tested online): a `hod.modifier` ability grant, `hod.modify_item` or `hod.equip` during a stage reached the others only at the next stage. The proxy now has the game send your equipment and abilities again right after such a change (at most once a second).
- **A cloned enemy's `shoot "bone"` throws one bone, falling as the Skeleton's does** (2026-12-08; rebuild the
  clone's modules, which the Enemy Maker asks for): each bone made a second bone about 0.12 s later, so a clone fired
  twice as many as its script and the shot cap allow. Base-game copies get the same fix with the next HoD proxy build.
- **A consumable a script mod equips with `hod.equip` can be used** (2026-12-07; needs the HoD proxy that comes with
  these tools; the game check is still owed): `hod.equip(p, 14, item)` now sets the item's count as the equip screen
  does, so the item button uses it.
- **A script mod's soul or spell shot knows its level at once** (2026-12-07; needs the HoD proxy that comes with these tools): a declared shot's `level` read 0 until the shot's first update, so `hod.cast_skill`'s answer and the shot's `spawn` event saw level 0. It now reads the cast's level from the moment the shot is made. Game-tested.
- **Script mods' draws at the same depth keep their order** (2026-12-07; needs the HoD proxy that comes with these tools): with more than 32 draws on one layer the game could shuffle draws at one depth, so they flickered over each other. Later `hod.draw` / `hod.draw_quads` calls now draw on top. Checked in the game with 42 overlapping quads (no run without the change to compare).
- **Enemy Maker copies with only their own sounds load them** (2026-12-07; needs the HoD proxy that comes with these
  tools; the load was checked in the game): a base-game enemy copy with sounds and nothing else of its own was treated as a
  plain copy, so its sound bank never loaded. Sounds are still played only by an AI script's `sound` line.
- **Drawing helpers: ARGB colours no longer turn the mod off.** `D.text` and `D.afterimages` in `hoddraw.lua` now take
  0xAARRGGBB colours (the alpha byte sets the opacity; alpha 0, as in plain 0xRRGGBB, stays solid). A mod with its own
  copy of `hoddraw.lua` needs the new file.
- **Ryukotsuki clones now vanish, step and drop their rocks in their own room** (not tried in the game yet). His AI uses fixed x
  of his own stage (x 3664-4288), so a clone anywhere else reappeared outside its room, shuffled in place and dropped no rocks;
  a clone's module now moves those x to the room it stands in. Clone modules built before need **Build modules** again
  (the Enemy Maker flags them). Stock Ryukotsuki and his variants are unchanged. The Level Editor's boss notes now say where
  Menace, Brauner and Dracula must stand: their AI also uses fixed spots of their own stages (their copies get the same
  room fix later).
- **Mod Loader: a level installed from the Level Editor (or a Play started there) now calls off a Start that is waiting for a build** (known since 0.5.0; not tried in the game yet). The Level Editor runs as its own program, so the waiting Start never heard about it and could open the game with a set of chapters you had not pressed Start for. Now that Start is dropped, and the Mod Loader says why: press Start again.
- **Script mods: a spell or soul shot's `level` field reads again** (game-tested). The HoD proxy checked that one byte with a test that always failed, so `hod.get(shot, "level")` was nil and a cast's level fell back to 0.
- **Script mods: a damage rule's `absorb` after a `set = 0` or `scale = 0` rule now just blocks the hit** (game-tested). It handed the game a hit of power 0 instead of a heal.
- **Script mods: `hod.damage_rule` on one of the mod's own enemies that is gone gives nil** instead of raising, as the WASM call already gave 0 (another mod's live enemy still raises).
- **Character mods: a Shanoa host no longer opens Shanoa's base Confodere** (game-tested). A seat would look for art the base game doesn't have; the character keeps Confodere through its own copy of the weapon. Rebuild a Shanoa-host mod to get the change.
- **Characters page: a host character's own body art and sounds show.** The page read only an older form of a mod's package list, so characters built on a host (the test characters, Build a character) showed the host's body art instead of their own.
- **Script mods' `menu` event now passes the character id on the equipment screen** (it was nil there). A mod that adds items or reads a character's loadout before a stage can tell whose equipment screen is open and read it with `hod.saved_equip(id, slot)`.
- **A host character's display handler can no longer write the mod's save store** (the spec's replay rule: a copy of another player's state replays on this machine and must not change this machine's save). While `hod.is_replay()` is true, `hod.store.set`, `clear` and `set_version` (WASM `store_set`, `store_clear`, `store_set_version`) return false and `writable()` is false; reads still work. The mod log says so once.
- **The Mod Loader no longer offers to delete your own "- Copy" of an official DLC package.** A file such as "<package name> - Copy" (made by Windows Explorer) next to a listed 42-character package was taken for a leftover of an interrupted name fix and offered for deletion; it is left alone now.
- **A program update no longer serves converter output made by older converter code.** In the compiled program the converters' code is part of the cache key by content again (the build writes `code_hash.txt` next to `hodtools.exe`); before, only the file names counted there, so a changed converter needed `resrecipes.VERSION` raised.
- **Script mods: starting sound cues no longer gets a mod switched off** (from Ender Belmont's notes on building the M-308 Gunner mod) (game-tested). A cue start from `hod.sound` does the game's own work (looking the cue up in every loaded sound bank, then playing it) on the script's time, so two cue starts in one handler could pass the 20 ms CPU limit, and the third stop in 10 seconds turned the mod off for the rest of the start. The game's sound calls (`hod.sound`, `hod.stop_sound`, `hod.sound_playing`, `hod.music`) no longer count toward the limit. Instead a mod gets 4 ms of the game's sound work a frame: past it a cue start answers false without playing (start it next frame), and each stage end logs what the sound calls cost.
- **Script mods: a CPU time stop now says what it stopped and where the time went, and the Mod Loader shows it** (from Ender Belmont's notes on building the M-308 Gunner mod) (game-tested). The log line names the handler (e.g. `after_update #1`), its CPU and its sound calls; the Mod Loader shows, under the mod, how often its scripts were stopped at the game's last start and whether it was turned off.
- **Script mods: why a mod stopped always reaches the log** (from Ender Belmont's notes on building the M-308 Gunner mod) (game-tested). Stops, errors and "turned off" lines get through even when the mod's lines have filled their cap, and each stage end says how many lines the caps dropped ("N log lines dropped this start").
- **Character mods: `hod.set_state` answers false while the player is being knocked back or dying** (from Ender Belmont's notes on building the M-308 Gunner mod) (game-tested). The game sent the new state straight back in the same frame, and the character floated on in the knock-back until landing.
- **Character mods on the Simon (and Maria) host: the host's own stick command no longer starts the mod's first script state** (from Ender Belmont's notes on building the M-308 Gunner mod) (game-tested). Simon's down, down-forward, forward + attack (his weapon skill) asks for state 37, which is also the first script-state slot, so the command ran the mod's first `hod.state` (and took the skill's MP). Now that command does nothing unless the mod's `commands` data answers it (as the Nathan host does).
- **Script mods in debug mode show CPU time stops 1 and 2 on screen** (from Ender Belmont's notes on building the M-308 Gunner mod) (game-tested): a yellow line at the bottom left names the mod, the stop (1 of 3, 2 of 3), the handler and its CPU, for 5 seconds. It needs the mod's Debug switch on (the line uses the debug font).
- **The Mod Loader explains overlays stacked on another mod's file** instead of only "it may still not work": the result was checked for its structure only, which is usually enough; if the mod misbehaves, try it without the other mod. A mod refused for missing overlay hashes is told to write 64 zeros and run `hodtools build-hashes`.
- **The Mod Loader's description of the `behaviour` capability no longer says it is "not in the released proxy yet".** `docs/HODMOD_REFERENCE_FOR_AI.md` was checked against the loader's code: it now lists the `item_slots`, `behaviour`, `enemy_kit` and `survival_arena` blocks, the `pc98-convert`, `item-slots` and `behaviour` capabilities, the real limits and the current error texts.

### Tested since 0.8.1

These entries passed in the game (or were proven offline) earlier, but no `Tested since` block named them: tested earlier, first named now. The sections of `game-test-results.md` and what is still not covered are in `docs/research/TEST_STATUS_INDEX.md`.

**Character hosts**

- **Jonathan, Richter, Alucard and Yoko as character hosts** (0.7.0; tested earlier, first named now): each booted, walked and jumped in a test level in the 2026-12-04 sweep.
- **Getsu Fuma as a character host** (0.7.0; tested earlier, first named now): his sword wave worked at levels 0, 1 and 2. Not tried: the counters rising by use in play.
- **Axe Armor as a character host** (0.7.0; tested earlier, first named now): boots, walks and jumps; his own weapon rows fire and use MP. His weapon hits for about 1 damage only, so that part stays open.
- **A character host's weapon can use the mod's own weapon sprites** (0.7.0; tested earlier, first named now).
- **Characters built on Maria Renard** (0.6.0; tested earlier, first named now) and **test characters with the host's own moves turned off** (0.6.0; tested earlier, first named now).

**Scripts and the Behaviour API**

- **WebAssembly scripts: hurt, attack, MP and mastery events, input, host characters, own enemies and shots** (0.7.0; tested earlier, first named now). Of the object and character events, `spawn`, `hit`, `death`, `character_spawn`, `state_enter`, `state_exit` and `land` passed; `remove`, `revive` and `display` did not get a check.
- **WebAssembly debug view; pure functions; a script off the compiled tier** (0.7.0; tested earlier, first named now). The ceiling push-out's value passed too.
- **Equipment that tints the wearer, and the silly example item** (0.7.0; tested earlier, first named now).
- **The dive kick stays fast for the whole kick** (0.7.0 fix; tested earlier, first named now).
- **Mods bring shot modules; the shot-module pool; `module-clone` recipes** (0.6.0; tested earlier, first named now).
- **Item events for mods; attack speed; walk speed and jump** (0.6.0; tested earlier, first named now).
- **`hod.body_override` palettes** (0.6.0; tested earlier, first named now). `palette_of` on the host Skeleton passed too.

**Mod Loader and mod making**

- **Data and binary files made from your own game files; menu icons from a recipe's frames; the tools' mods describing their enemies in the manifest** (0.6.0; tested earlier, first named now).
- **Mods can hold 256 files; a mod's details list sprites with no art; the message for the older PC build (Mod Loader half)** (0.7.0; proven by the offline tests `test_hodmod_limits.py` and `test_hubfeatures.py`, no game check needed for the first two).
- **A clone's slot "auto" from the enemy kit** (0.6.0; proven offline by `test_behaviour_slots.py`; explicit slots passed in the game).

**Enemies, collision and the proxy**

- **Clones borrow their template's art; Oxocutioner, Chimyriad and Decapiclops clones fight anywhere, alone or together** (0.7.0; tested earlier, first named now).
- **An enemy made from scratch can be the stage's boss** (0.7.0; tested earlier, first named now).
- **Mods bring enemies a level can place; behaviour mods declare their own enemies** (0.6.0; tested earlier, first named now).
- **Sounds for enemies made from scratch** (0.6.0; tested earlier, first named now). Telling the tones apart is still owed.
- **Standing on a collision shape whose top is not at the cell's top or middle** (0.7.0 fix; tested earlier, first named now).
- **The "Yoko: the jump kick every character has" mod** (0.7.0; tested earlier, first named now): the kick itself passed. Not tried: how it looks on another player's screen.
- **The HoD proxy checks the game's own code; the proxy runs the engine kinds** (0.7.0 and 0.6.0; tested earlier, first named now). The AUTO mirror entry is still drawn, a known finding.

## 0.8.1-SUPERALPHA (2026-12-06)

### Added

- **Start Instance 2-6: each instance keeps its own saves and mod saves, and Settings > Instances can copy yours to one** (asked by the user). An instance already had its own game save, copied from yours at its first start; now its mod saves (`hod.store`) come with it and are its own too. Before, mod saves were off in every instance (its log said `store.lock is held ... stores read-only`). Each start of an instance also brings its saves up to date with the start's item numbers, as Play does with yours. **Copy my saves and mod saves to** (Settings > Instances) replaces an instance's saves and mod saves with a copy of yours; its own are moved to `loader_data\instances\<n>\old-saves\<date>` first. Close the games before copying. Reload no longer reaches a running instance (it has its own copy of the game mod files): restart that instance instead. Game-checked 2026-12-06 with a test mod counting menu visits in `hod.store`: instance 2 started with instance 1's count and then kept its own (1 and 2 in two files), and Copy refused while a game ran, then put instance 2 back to instance 1's count and kept its own in old-saves. With more than four new characters (the roster), a benched character swapped in an instance comes with the instance's own progress (a copy of yours at its first start or Copy, its own from then on); the rows of characters whose mod isn't known are copied and moved aside with the rest.

### Fixed

- **Start Instance 2-6 keeps mod items in the equipment** (reported by Ender Belmont). In a second copy of the game, the items mods add (character sub-weapons, armour, weapons, glyphs) were dropped from every character's equipment as soon as the save loaded, while instance 1 kept them with the same save. The files mods put in an official package were served only under Play's own content folder, and an instance names that folder through its own user folder, so it read the stock tables and saw no mod items. Each instance now gets its own copy of the start's file table. An instance whose save already lost its items gets them back with Settings > Instances > Copy (below). Game-checked 2026-12-06 with the Gabriel Belmont mod: before the fix instance 2 dropped Gabriel's coat and four sub-weapons on loading, after it both instances keep them and the gear menu lists them.
- **Script art (`hod.sprite`) draws again from the second stage of a session** (reported by Odyssey, with the Gabriel Belmont mod). Playing a stage a second time, or any later stage, could reuse the first stage's art state: the proxy sent no load request, `hod.sprite_ready` stayed true and `hod.draw` drew nothing. The art is now loaded again at every stage start, for package art and game art alike. Game-checked 2026-12-06: the same custom stage played three times in one session drew the sprite each time, with a new load request after each stage start. Inside the `stage_start` handler itself `hod.sprite_ready` still reads the previous stage's value; it turns false from the first update and true once the art is found.
- **`hod.menu_footer` now shows on the Martial Arts page** (reported by Odyssey, with the Gabriel Belmont mod). That page has no footer of its own, so a martial art's footer row now replaces its cost line under the list: "LV. n  MP n" in the game's own labels (a hidden side left out). The `menu` event for screen "martial" also fires every frame while the page is open, so a row set there shows at once. Game-checked 2026-12-06: with `hod.menu_footer(item, 7, 3)` the line read "LV. 7  MP 3" for each art and followed the cursor; the equipment screens' footers are unchanged. The Martial Arts page exists only in the lobby's menu before a mission: the pause menu in a stage (START) has no Martial Arts page and fires no `menu` event.

## 0.8.0-SUPERALPHA (2026-12-05)

### Added

- **Online over Steam: local guests** (asked by the user). While your game plays in a Steam room, the Online dialog's new **+ Add a local guest** button starts another copy of the game on this PC (an instance, as Play's arrow does: its own window, saves and pad) with its own place in the room, so two or more people on one PC can play with the others in the room. Start Instance 2-6 does the same while you are in a room. Each guest shows in everyone's player list. A room holds six players and guests in all. Everyone in the room needs this version of the tools for guests; the dialog names anyone who doesn't. Closing a guest's window gives its place back. Not tried in the game yet.
- **Start Instance 2-6: several game windows on one PC, each with its own pad and sound output** (tried in the game, up to six in one room). Start the game in the Mod Loader is now a split button: its arrow opens Start Instance 2 to 6, which start more windows of the same game (after Start, with the same game mods); they meet in an online room (host in one, join by the room code in the others, F6 > Online). Each instance has its own saves, settings and logs in `loader_data\instances`, its window title ends with "Instance n", and Settings > Instances chooses each instance's sound output device (1-6, or Windows' default) and whether each plays with its own pad (Windows has 4 pad slots: instances 4 to 6 share pad 4, which drives the one whose window is in front). The HoD proxy's per-instance options behind it also work for game copies started by hand (`hodmods\copy.txt` lines `game_port 0`, `pad <1-4>` or `pad 4f`, `audio_device <id>`, `instance <n>`). Online rooms only: LAN play without a server can't reach instances 2-6. Details: `docs/research/LOCAL_COOP.md` section 5.
- **A character mod's starting items can follow its items' numbers** (asked by the user: "Okay, add it"; checked offline with Gabriel Belmont and Rusty, not tried in the game yet). A package's def-clone may now name its starting sub-weapons and collection by item reference (`{"item": "<uuid>", "as": "id"}`) instead of fixed numbers, so when another mod's items take those numbers first, the character still starts with their own items. The Mod Loader makes the package again whenever the numbers change. Mods that use this need this Mod Loader or newer: older ones refuse them.
- **Mods and the tools can take art, icons and music from Castlevania: Order of Shadows (the J2ME phone game)** (the user's request: "Add support for the two types of Order of Shadows roms"; checked against the player's own files). Both v1.0.8 builds are read: the generic MIDP 2.0 .jar and the Motorola A1000 .jar, alone or in the .zip that holds both (their data files are the same, so a mod accepts either). New source kind `j2me-jar` and capability `oos-convert`: `rom-sprite` takes a picture's frames as the game cuts them (`j2me-frames`: Desmond, the 13 enemies the rooms place), `rom-icon` the 8x8 item icons, `rom-sound` and soundtrack packs its MIDI music and effects (rendered by the tools' built-in synth, so not the phone's own sound). The Level Editor's ROM tiles draw its 31 rooms, the Enemy Maker's "From a ROM..." lists its enemies (frames only: the game animates them in code) and its MIDI files as sounds, and the Mod Loader's Art & Sounds page browses it. Examples `examples/script_features/oos_art` and `oos_icons`; `docs/research/ROM_ART_RECIPES.md` section 22. Not read: the game's "DAC" behaviour scripts, its animations (in code), boss names (no data names them) and the menu icon the manifest names (neither .jar has it); the character tools stay DS-only.

- **Reload a script mod without restarting the game** (Behaviour API follow-up B). With a mod's **Debug** option on, the Mod log dialog now has a **Reload** button: rebuild or add the mod's `.hodmod` again, press Reload, and the running game takes its new scripts and data at the next stage start (or at once for a mod whose behaviour block says `"reload": "now"`), keeping its save data. The game's answer shows in the dialog. Anything else (new scripts or data files, rows, items, enemies, characters, motions, store lines, or a script that now needs a game hook the start didn't install) is refused with what needs a new start; mods with host characters or pure functions, and online games, always need a new start. Lua and WebAssembly.
- **Test a script mod offline, and record it in the game for a test** (Behaviour API follow-up B). `hodtools test <mod folder or .hodmod>` runs the mod's Lua and WebAssembly scripts in the real behaviour engine with no game, against its `tests/*.json`: steps (player updates, button reads, hits, host-character states), the player's fields before each, and what to expect (the game's answer, log lines, calls such as strikes and field writes, fields after). Each test loads the mod fresh; the report says PASS or FAIL with the step that differed, the mod's log and its budget peaks (`-v`: every step). With a mod's **Debug** option on, `hod.debug.record{events = {...}, ticks = n}` (WebAssembly `debug_record`) writes one player's events, their arguments, the fields the mod read and the game's answers into the mod log (600 updates and 256 KB at most), and `hodtools test <mod> --from-log <hodproxy.log>` turns that recording into a test that plays the same events offline. Example: `examples/script_features/offline_test`.
- **Look inside a script mod: its fields, hooks, costs and net messages** (Behaviour API follow-up B). `hod.debug.fields(h)` lists every field `hod.get` can read on a player, enemy or shot now, its value and whether `hod.set` may write it (the mod's own host character adds its template fields); `hod.debug.hooks(base)` says for each fingerprinted function of a character module (`"host:charlotte"`, `"charlotte"` or `"dllCharlotte.dll"`) whether it is ok, missing or unchecked on this build (`hod.debug.hooks()` lists the bases); `hod.debug.stats()` gives per handler the calls, instructions (last, max, total) and CPU ms, plus memory, timers, the queue, time stops and limits hit. With the mod's **Debug** option on, `hod.debug.mark(name)` / `hod.debug.measure(name)` measure instructions and CPU between two points of one handler (min / avg / max go into the Mod log at each stage end), `hod.debug.net(true)` logs every net message the mod sends (sent or not, and why) or receives on this machine, and each stage end logs one `stats:` line with the costliest handlers. WebAssembly: `debug_fields`, `debug_hooks`, `debug_stats` (JSON), `debug_mark`, `debug_measure`, `debug_net`. `hodtools test` now loops net messages back and prints each handler's stats with `-v`. Example: `examples/script_features/debug_inspect`.

- **Character from a ROM, in one click** (asked by the user: "is 4 possible??"; checked against the player's own dumps, and tried in the game with Portrait of Ruin's Jonathan in chapter 1). The Mod Loader's new **Character from a ROM…** button takes your own Dawn of Sorrow, Portrait of Ruin or Order of Ecclesia ROM (a `.nds` or a `.zip` of one; a collection's `game.exe` lacks the program files the character tables are in), a character in it (Soma, Julius, Yoko, Alucard, Jonathan, Charlotte, Maria or Shanoa) and a host, and makes a game mod with that character's own poses on every move of the host. On its own host a character matches pose for pose, since HoD's bodies are the DS animations with the same timing; on another host each move takes the character's matching pose (stand, walk, jump, attack, hurt, death and so on). The host's timing and hit boxes are kept either way. The mod holds only recipes: the poses are drawn from your ROM on your PC. Voices, weapon art and the GBA characters are not done yet. `rom-sprite` gained `share`, `pages_max` (up to 64 pages) and per-frame `boxes` lists. Details: `docs/research/ROM_CHARACTER.md`.

- **Mods can take art from Touhou Luna Nights and Gestalt: Steam & Cinder (Steam)** (the user's request: "Add ... Gestalt, Touhou Luna Nights ... support"; checked against the player's Steam installs; game-checked 2026-12-05: a Luna Nights icon (Sakuya's pocket watch) and a Gestalt icon (a sword) in HoD's sub-weapon list, read from the Steam installs by the Mod Loader). The Mod Loader asks for the game's program (`touhou_luna_nights.exe` or `Gestalt.exe`) and reads its install folder: a GameMaker game's `data.win` or a Unity game's `.assets` files; nothing in that folder is changed. `rom-sprite` turns a sprite's frames into HoD frames (new source `pc-frames`: Sakuya, Aletheia and any other sprite), `rom-icon` takes item icons from them and `rom-sound` their sound effects (`pc-wav`: all 200 of Luna Nights' effects and its music (the music through ffmpeg, as the Music tab uses), Gestalt's 93 uncompressed ones such as Aletheia's jump and blade swings, and its 685 Vorbis-compressed ones such as its music and Aletheia's double jump, decoded through ffmpeg with the help of python-fsb5's MIT-licensed table of Vorbis headers (shipped with its license; 13 clips whose names repeat or hold brackets or quotes can't be named by a path yet)); capability `pcgame-convert`. Examples: `examples/script_features/luna_art`, `gestalt_art` and `pc_icons`.

- **Input and trace tools for script mods** (Behaviour API follow-up B). `hod.input.history(p, n)` gives the last reads of this machine's player as the game got them (held and pressed, newest first). `hod.input.inject(p, buttons, reads)` adds buttons to the next reads, as if the pad sent them. `hod.input.hold_for{...}` / `hod.input.release` hold a press back for 1-3 reads until a second button joins it, only while airborne or in given states: the fix for pads that send Down a read after Jump, so a dive kick doesn't turn into an air jump (never lost, never doubled). `hod.trace{player, fields, ticks}` logs a player's fields after each of its updates, including any field of its character module (`state`, `air_mode`, `grounded`...) for the game's own characters too. All in Lua and WebAssembly; example `examples/script_features/input_tools`.

- **Tracebacks for WebAssembly script mods** (Behaviour API follow-up B). When a WASM script traps (a bug, `hod.debug.assert`, a spent budget), the mod's log now shows where: up to 16 frames, innermost first, each with the function's name from the module's name section and its byte offset in the `.wasm` file (`at tb_inner [func 3] @0x1a3`). Ship a source map beside the script (`files/behaviour/<id>.wasm.map`, at most 1 MB, e.g. emscripten's `-gsource-map`) and each frame also names `file:line`. A mod with its Debug option on runs on the interpreter so it always gets a traceback; on the compiled tier a trap says to turn Debug on for one.

- **Tiles and backgrounds from your own GBA / DS ROMs in the Level Editor.** Tilesets, Import has a new source, **Your own GBA / DS ROM**: pick Castlevania: Dawn of Sorrow (USA) or Aria of Sorrow (USA), a room and one of its layers, then use the layer as laid out (a whole room's art as the brush), its tiles in a grid to paint with, or the layer as the level's parallax background (scale 1 or 2). A level shares only a recipe, never the art: share packs and chapters carry which room and layer, and each player's own ROM draws the tiles again (the Mod Loader says which ROM a chapter needs and has **Pick ROM…**; a share pack imported without the ROM gets a placeholder and **Rebuild**). Levels using them are format 11, share packs version 9, chapters format 12. Details: `docs/research/ROM_TILES.md`.
- **More than four new characters: the bench** (asked by the user: "extend the playable character limit"). With a HoD proxy that has the character roster, a character mod that finds all four character seats (12-15) taken no longer turns off: it waits on the bench (up to 15 characters, ids 17-31) and the proxy swaps it onto a seat whose character is on the same host on the character-select screen. Its details in Game mods say "on the bench this start" and the seats it can take. Start builds its package for that seat at bench names, writes `roster.txt` for the proxy (the seats, the bench, the files each holder serves, the bench characters' save rows) and reads the proxy's `characters.json` back, so each character's progress follows it through in-game swaps. With an older proxy nothing changes. On the character-select screen, **RB** on a new character's row swaps the next character of the same host onto that seat (its body, voice, menu art and save progress go with it); a seat cycles through its own character and the benched ones no other seat holds. Tried in the game with six characters on the Soma host (four seated, two benched): swaps on two seats, a stage played as a benched character, and the save and the next Start keeping who holds which seat.

- **Debug draws for script mods** (Behaviour API follow-up B). With a mod's **Debug** option on in the Mod Loader, `hod.debug.box`, `hod.debug.line`, `hod.debug.point` and `hod.debug.text` draw over the game for one frame (in stage pixels, or `{space = "screen"}` for a 1280x720 view of the camera), and `hod.debug.watch(name, value)` keeps live values in a small table at the screen's top-left. Off debug mode they do nothing and return false, so a mod can ship with them left in. Lua and WASM; the Mod Loader serves the debug art for the start by itself. New example: `examples/script_features/debug_tools`.

- **Enemies made from scratch can take their art and sounds from your own GBA or DS ROM.** In the Enemy Maker, the Art tab's **From a ROM…** shows the enemies of Circle of the Moon (20) and Order of Ecclesia (12) drawn from your own copy (choose it once), and **Use** gives your enemy that enemy's frames, animations and body boxes. The same dialog lists the ROM's sounds (Order of Ecclesia's enemy voices by name, Circle of the Moon's song numbers) to listen to and add. Nothing from the ROM is shared: a level, chapter or enemy file records which ROM it needs, and in the Mod Loader a chapter that needs one says so, with **Choose your copy…**; it installs once that ROM is on the PC. Two ready examples are in `examples/rom_enemies`. (Tried in the game: Circle of the Moon's Skeleton drawn from the ROM, walking and hit in a chapter installed through the Mod Loader.)
- **Bench characters online** (coordinator's task, from the user; tried in the game with two copies in one room: a swap seen on the other PC, a seat the other player is on refused, a player who joined later caught up; a PC without the character tried too: it showed Axe Armor). A character swapped onto a seat with **RB** on the character-select screen is now told to the other players in the online room: each PC that has that character on its bench shows it on that seat too, unless its own player is on that seat. A PC without the character shows a player on that seat as Axe Armor, the way the game shows an official DLC character that PC doesn't own (the user's decision; tried in the game with two copies: Axe Armor in the lobby and in a stage, no crash). You can't swap a seat another player in the room is on. Players who join later see the swapped characters, and if two players swap the same seat at the same moment, every PC ends up on the same character. Each PC keeps its own save progress for every character. At most four new characters can be in a room at once, one per seat. Needs the HoD proxy with this change on each PC.
- **Build a character from parts** (asked by the user: "a 'Build a template' based on all the parts characters have"; tried in the game: a Jonathan frame with Alucard's body and set HP/MP in chapter 1; its voices not heard yet). The Characters page has a new **Build a character** link. Pick one of the 12 characters as the **frame**: its walking, jumping, X attack, sub-weapons or spells and getting hurt. These are that character's own game code and can't be split. Then take the rest from anyone: the **body art** (with its hurt boxes), the **voice**, the **stats** (HP, MP and the five stat bytes), walk speed, jump height, gravity and air jumps, the name, biography, weapon name and portrait (the biography shows on Character Select; before 2026-12-05 it was drawn at the screen's top left in the menus and during the stage). When the frame has a move the chosen body has no animation for (Jonathan's whip on Alucard's art), the page shows the closest one, lets you pick another and previews both side by side. **Build and add** makes a normal game mod and adds it to the Mod Loader. The mod holds none of the game's files: the art and voices are copied from the player's own game when it is turned on, so it can be shared. Choices can be saved as a parts file and opened again. Weapons, sub-weapon and spell sets from other characters, and ready-made scripted moves, are later steps (docs/research/charhost/CHARACTER_PARTS_DESIGN.md).
- **Build a character: ready-made scripted moves** (asked by the user: "yes build the move library"; tried in the game 2026-12-05: the seven moves on a host character). A new **Moves** part adds moves written as scripts to a built character: a dash tackle, a slide, a triple backdash, a dodge roll that takes no damage at its start, an uppercut, a ground pound, and a counter attack right after being hit. Each one has its own button combination (which you can change), settings with safe limits, and an animation from the chosen body. They use the frame's free script slots, and the page shows how many are left. Mod makers can add moves to the library (tools/charhost/moves/README.md).
- **Build a character: another character's own moves** (coordinator's task, Build a character v2; tried in the game 2026-12-05: Simon's whip, Charlotte's book, Axe Armor's axe and Yoko's staff on a Soma frame swing and hit, and a stage end and a second stage keep the moves). The **Moves** part has a new **Native move from another character** picker: choose a character, one of its moves and a button combination. The built character then runs that character's own game code for the move, through the HoD proxy's borrowed moves (Behaviour API v0.31). The list: Simon's whip, Charlotte's book, Axe Armor's axe and Yoko's staff attacks (all tried in the game). The button combinations are Up+X and RB: the other character's attack reads a held Down or sideways direction and turns into its crouch or walk, so Down+Jump and forward tapped twice are not offered (Axe Armor's axe on forward tapped twice walked off at once in the game). The move's animations come from the chosen body: the exact ones when the body is that character's, otherwise the body's own or closest, which you can change. Moves that can't work on the chosen frame are refused with the reason. Each native move takes one of the frame's free slots, and the donor character's module must be installed on every PC that plays it (Simon, Yoko: their DLC).
- **Mod log in the Mod Loader, and better logs for script mods** (Behaviour API follow-up B). A new **Mod log…** button shows the game's log live while it runs, filtered by mod, by level (debug, info, warnings, errors) and by text, with the last 5 starts' logs to look back at (the HoD proxy now keeps `hodproxy.log` and `hodproxy.1.log` … `hodproxy.4.log`). A script's log lines now carry the game tick and the player whose update ran it (`t=1234 p1`, `-` for none). A script mod gets one warning line when its memory passes 75% of its 16 MB, and one when a call is refused by a cap (512 draws a frame, the draw buffer, 768 strikes).
- **Typos in `hod.*` names are caught before the game starts.** Adding a mod in the Mod Loader, and `hodtools check`, now look at every `hod.<name>` and `hod.<table>.<name>` a mod's Lua scripts spell out and warn about any this HoD Tools' engine doesn't have, with the nearest real name (`main:12: hod.lgo is not in this engine's hod table (log?)`). A warning, never a refusal: a mod made for a newer engine still adds.

- **Music packs made from a game's own soundtrack** (asked by the user; tried in the game: a Dawn of Sorrow track made from the ROM played as a level's stage music, past its loop). In the Music tab, the new **From a game** box opens your copy of a GBA or DS Castlevania (the ROM, a .zip of it, or a Steam collection's game.exe) or a DxLib game, lists its songs, plays 30 seconds of one and adds it to a pack with the loop the game plays, made seamless. The exported pack carries no music, only which tracks to take: each player's Mod Loader makes the music from their own copy when the pack is added (it asks for the copy once and remembers it) and installs that. Levels and music zones can then use the tracks like any pack's. Examples: four Aria of Sorrow songs and four Dawn of Sorrow tracks in examples/soundtracks.
- **Art & Sounds page in the Mod Loader** (asked by the user: an art and sound browser "in its own tab"). For mod makers: the **Art & Sounds** link opens a page where you add your own copies of the games the art and sound recipes read (ROMs, discs, Rusty's disk, the Steam games and collections), browse their sprites (frames, palettes, animations), sounds (played) and item icons, and get a ready recipe snippet with the resources block for your copy: copy it, or add it to a mod open on the HoD Mods page. Previews are made from your files on the fly; nothing is saved or sent. New sources other sessions add to the readers show up there by themselves (docs/research/ROM_ART_RECIPES.md section 20; checked offline on every dump and install on this PC).

- **Sounds from every Castlevania game the art reads** (asked by the user: "Add sound for all castlevania games too"). A mod's `rom-sound` recipe now also takes the Castlevania Double Pack's two games (USA and Europe: their songs and effects, the same as the single releases') and the three NES games (Castlevania, Simon's Quest, Dracula's Curse, USA): the NES has no recorded sounds, so the loader plays each sound with the game's own sound driver and an NES sound chip model, from the player's own ROM. `tools/nes_sound_info.py` lists a game's sounds and saves one to listen to.

- **Character Viewer: weapons and the sounds of each move.** For the 12 game characters, pick a weapon the character can equip: its own art plays over the attack states with its hit box and swing sound (weapons whose swing the character's code mutes stay quiet). Each state now lists the voices and sound effects its code starts (random picks, 30% chances, sounds by soul or spell) and plays them as the state starts, and Soma's attacks show which motion each weapon class plays. Many more states show their motions. All of this is read from the game's own code and files; that the weapon's animation starts on the same frame as the body's was checked in the game.

- **More room for mod save data** (asked by the user: "extend the save file limit"). A mod's saved data per game profile can now hold 1 MB and 16,384 keys (was 64 KB and 1,024). The game's own save keeps its size and layout, so saves from the unmodded game still load. Needs this release's HoD proxy (mark `hodstores 3`); with an older proxy the old caps stay and Import refuses a bigger store.
- **Two mods that put an item icon in the same cell can now both be on** (the Behaviour API's icon merge, as built; tried in the game 2026-12-05). Give an icon an id (`rom-icon`: `"id"` in the icon; `item-icon-art`: `"id"`, `"id2"` ...) and, when another mod already has a different icon in its cell, the Mod Loader puts it in the next free cell after it. The mod's item rows name it as `{"icon": "<id>"}` (in an `item_slots` item's `set` and in table-edit recipes) and get the cell it ended up in at each start. Icons without an id work as before. `HODMOD_REFERENCE_FOR_AI.md` 7.6.

- **Sounds from the Steam Castlevania collections** (asked by the user: "Add sound for all castlevania games too"). `rom-sound` reads the Advance Collection's Circle of the Moon, Harmony of Dissonance and Aria of Sorrow (the collection replaced the m4a engine's code: the cartridge's song tables, checked, by game code) and the Dominus Collection's Dawn of Sorrow, Portrait of Ruin and Order of Ecclesia (its own sound_data.sdat, served at the cartridge's path; a mod accepts it by its sha256). Same capabilities as the cartridges. A DoS recipe can now name its root-level sound_data.sdat. The Anniversary Collection waits for the NES sound reader. (docs/research/ROM_ART_RECIPES.md 19.5; checked against the cartridges: the same banks, OoE's re-encoded voices the same lengths; not tried in the game yet)

- **Mods can take art from the Steam Castlevania collections** (asked by the user: "Add ... the 2d castlevanias ... X:\STEAM\steamapps\common"). For a GBA, NES or DS source the player may pick the game.exe of the Castlevania Advance, Anniversary or Dominus Collection: the Mod Loader reads the games inside in memory (never writing to the install) and the recipes made for the cartridges run on them. Advance: Circle of the Moon (USA, Europe), Harmony of Dissonance and Aria of Sorrow (USA, Europe, Japan); Anniversary: Simon's Quest and Dracula's Curse (Castlevania's copy is laid out anew: refused); Dominus: Dawn of Sorrow, Portrait of Ruin and Order of Ecclesia, files by path and palette lists found by their bytes (recipes that read the games' code need the cartridge). A mod accepts a collection's GBA or NES copy by its own sha256 (docs/research/ROM_ART_RECIPES.md section 19; checked against the cartridge dumps: the same pixels; game check PASS 2026-12-05: one art per game, 8 games)

- **Voice language per character** (new built-in mod, off by default). Choose English or Japanese voices for each character instead of the game's one setting: Soma, Alucard, Jonathan, Charlotte, Shanoa, Julius, Yoko, Richter, Maria, Simon, the host characters of seats 12-15, the bosses with voices of their own (Dracula, Death, Astarte, Brauner, Puppet Master) and one choice for all other enemies and bosses. Character Select's voices follow it too. Getsu Fuma and Axe Armor have no voices. Scripts get `hod.voice_language(tag, lang)`, and a mod may now have up to 24 options (8 before; an older Mod Loader refuses more). Needs the HoD proxy that comes with these tools.

- **Mods can take art and sounds from Cave Story+ and La-Mulana (Steam)** (asked by the user: "Add La Mulana 2, Both Gal Guardians, both Bloodstained 2d games, the 2d castlevanias, Gestalt, Touhou Luna Nights, Cave Story, and La Mulana support as well"; checked against the player's Steam installs; item icons tried in the game 2026-12-05, sounds not yet). The Mod Loader asks for the game's program (`CaveStory+.exe` or `LaMulanaWin.exe`) and reads its install folder; nothing in that folder is changed. `rom-sprite` cuts the games' `.png` pages into frames (new source `png-sheet`: by equal cells, such as Quote's, by a list of rects, or by the rects of a La-Mulana `.mdd` file, such as Lemeza's), `rom-icon` takes item icons from them and `rom-sound` their sound effects (`png-game-wav`) and the start of their music (`png-game-ogg`, decoded by ffmpeg, which the Music tab can get); capabilities `csplus-convert` and `lamulana-convert`. Examples: `examples/script_features/csplus_art`, `lamulana_art` and `csplus_lamulana_icons`. La-Mulana 2 is a Unity game and is not read yet: the Mod Loader says so when its program is chosen.
- **Mods can take sounds from Grim Guardians: Demon Purge and Gal Guardians: Servants of the Dark (Steam)** (asked for the user: "write our own decoder for Gal Guardians' .bigrp audio"): `rom-sound` reads the games' effects, voices, ambience and music (`inti-sound` with `GGDP-STEAM` or `GGSD-STEAM`: a `.bigrp` by the game's name, or by its index record's hash, as most of Servants' names are not in its program). The engine's own codec is decoded in Python, equal sample for sample to the game's decoder; its tables are found with the keys in the player's own program (Steamless, optional), so players who found the keys before are asked to find them once more. Checked against the player's Steam installs and tried in the game: a Demon Purge voice line and a Servants loop, played by a script from `file:` overlay banks, heard on every play.
- **Mods can take art from Grim Guardians: Demon Purge and Gal Guardians: Servants of the Dark (Steam)** (asked by the user: "both Gal Guardians"): `rom-sprite` (`inti-osb`) and `rom-icon` read their sprite banks by the games' own names (`GGDP-STEAM`, `GGSD-STEAM`); the keys and the file index are found in the player's own program, unpacked with Steamless (optional), as for Curse of the Moon. Compressed UI textures are refused. Checked against the player's Steam installs and tried in the game: an icon from each game shows in the sub-weapon list.
- **Mods can take sounds from Bloodstained: Curse of the Moon and Curse of the Moon 2 (Steam)** (asked by the user: "yes add sound support for all of them"): `rom-sound` reads the games' own sound effects and voices (`inti-sound`: a sound bank and the sound's number; the games' codec decoded in Python, nothing added to install); the same keys as their art, found with Steamless (optional); their music is not read. Checked against the player's Steam installs (every effect and voice decodes) and tried in the game: an effect from each game, played by a script from `file:` overlay banks, heard on every play.
- **Mods can take art from Bloodstained: Curse of the Moon and Curse of the Moon 2 (Steam)** (asked by the user: "Add La Mulana 2, Both Gal Guardians, both Bloodstained 2d games, ..."; checked against the player's Steam installs and tried in the game: an icon from each game shows in the sub-weapon list). The Mod Loader asks for the game's program (`COTM.exe` in Curse of the Moon's `exe` folder, or Curse of the Moon 2's `game.exe`) and reads its install folder; nothing in that folder is changed. The games' files are encrypted and named by a hash; the keys are never shipped: the first time, the Mod Loader asks to use Steamless (atom0s's open-source SteamStub remover, an optional download from its GitHub releases that the player confirms) on a copy of the program, finds the keys in it, keeps them in the tools' folder and deletes the copies (without Steamless these games stay off). `rom-sprite` draws the games' sprite banks frame by frame (new source `inti-osb`: Zangetsu, Dominique) and `rom-icon` takes item icons from them (a sub-weapon icon, a portrait cropped); capability `inti-convert`. Examples: `examples/script_features/cotm_art`, `cotm2_art` and `cotm_icons`.

- **Mods can take art and sounds from Rosenkreuzstilette and Rosenkreuzstilette Freudenstachel (Steam)** (asked by the user: "Add support for X:\STEAM\steamapps\common\Rosenkreuzstilette Freudenstachel and X:\STEAM\steamapps\common\Rosenkreuzstilette"; checked against the player's Steam installs; item icons tried in the game 2026-12-05, sounds not yet). The Mod Loader asks for the game's program (`rks.exe` or `rksf.exe`) and reads its install folder, on into the game's `.dat` archives; nothing in that folder is changed. `rom-sprite` cuts the games' sprite sheets into frames (new source `dxlib-cells`: Spiritia, Grolla and any other sheet), `rom-icon` takes item icons from their pictures and `rom-sound` their `.wav` sounds (`dxlib-wav`); capability `rks-convert`. Examples: `examples/script_features/rks_art`, `rksf_art` and `rks_icons`.

- **Group Switch Example, an example level in the editor's level list** (asked by the user: "add a group switch example level to the editor"). Two zombies open a door and a third turns on a warp mirror, through enemy switches that wait for a group: open it and look at each enemy's **Opens switch groups**, each switch's **Waits for** and the mirror's Behaviour. It needs Enhanced Level Editor Features, which the level turns on by itself. The editor adds it to your levels once, at its first start; your changes to it are kept through updates, and once deleted it stays deleted. (Not played in the game yet; the same setup passed its game checks.)

- **Mods can use sprites and item icons from the Castlevania NES games** (the user's request). A mod's ROM art can
  read the player's own Castlevania, Castlevania II: Simon's Quest or Castlevania III: Dracula's Curse (USA) `.nes`
  file: `rom-sprite` source `nes-sprite`, and `rom-icon` icons, with the capabilities `cv1-convert`, `cv2-convert` and
  `cv3-convert`. The Mod Loader asks for "NES ROMs". `tools/nes_sprite_info.py` has Simon (CV1, CV2), Trevor, Grant,
  Sypha, Alucard and the pickups as presets and writes the recipe. Checked on the three real dumps; tried in the game
  2026-12-05: item icons drawn from all three ROMs showed on Jonathan's sub-weapons (all eight
  icons of the test; the CV2 thrown dagger and the CV3 axe and dagger in a second check).

- **Mods can take art from every GBA Castlevania: Harmony of Dissonance, Aria of Sorrow and the European and Japanese releases** (asked by the user: "make sure we work with all of them"; checked against the real dumps; tried in the game 2026-12-05: item icons from the European CotM and HoD ROMs, the Japanese AoS ROM and both games of the European Double Pack showed on their items). `rom-sprite` reads Harmony of Dissonance and Aria of Sorrow sprites (new sources `gba-sprite` and `gba-cells`; Soma's poses are cells), `rom-icon` their item icons and `rom-sound` their m4a songs, for the USA, European and Japanese ROMs (capabilities `hodis-convert`, `aos-convert`). Recipes for the USA Circle of the Moon and Harmony of Dissonance also run on the European ROMs, which keep the same offsets; the Mod Loader asks for any of them. The Castlevania Double Pack (USA, Europe; one 16 MB cart) works too: each of its two games has recipe codes of its own (`BXKE-ACH` and `BXKE-A2C`, `BXKP-` for the European cart), and draws the same art as the single releases. The Japanese Circle of the Moon is refused with a message naming the ROMs to give. Ready recipes for Juste, Soma and an item icon from each release: `tools/hodlib/rom_art/gba_examples.json`.

- **Mods can take Dawn of Sorrow, Portrait of Ruin and Order of Ecclesia art and sounds from the Japanese and Korean releases too** (checked against the real dumps; tried in the game with the Japanese ones). `tools/ds_sprite_info.py` now reads Dawn of Sorrow Japan (Rev 1), Portrait of Ruin Japan (Rev 0 or Rev 1) and Order of Ecclesia Japan and Korea as well as the USA releases, and `rom-sprite` and `rom-sound` take their game codes (`ACVJ`, `ACBJ`, `YR9J`, `YR9K`). Their art and sound files are the USA ones, so a recipe made from them gives the same files; it still names its own release. Any other release is refused with the list of supported dumps. Also fixed: the helper read Portrait of Ruin's Richter from the wrong table entry.
- **New built-in game mod: Gamepad on message boxes** (the user asked for it; needs the HoD proxy that comes with these tools; checked in the game). The game's message boxes, which the runtime shows in its own little window (the pause menu's Exit Game "Any unsaved data will be lost. Are you sure?"), answered only a mouse click. With this mod on in the Mod Loader, the pad answers them: A picks Yes and B picks No. The A or B you are still holding from the menu doesn't count until you let go. Xbox-style (XInput) pads, and pads Steam Input shows as one. Nothing on disk changes; on a runtime the proxy doesn't know, the mod stays off and says why.
- **Behaviour mods can give a base-game character's motions other animations** (a `"motions"` list in the `.hodmod` behaviour block: which character, which motion, which animation, also an animation the mod's sprite recipe adds or one per option). The HoD proxy writes them into each player's own copy of that character's motion table, on every machine; two mods can't change the same motion. Needs the HoD proxy that comes with these tools (an older one: the start says to update). Tried in the game with Charlotte's jump kick.
- **Install and Play warn when a flying enemy copy can't get its walls where it starts** (found by an owed game test, 2026-12-05). An Enemy Maker copy of a flyer (bat, Gaibon, ghost...) that says `walls on` gets a body for walls only where that body fits; in a space lower or narrower than it, it flies on, through walls too, until it reaches room. The level's export now names each such copy, its body's size and the space where it starts.
- **Behaviour mods can name the equipment list's header per character** (Dana's pull request 1 to the GitHub repo; needs the HoD proxy that comes with these tools; compiled, not tried in the game yet). A new engine kind `menu_labels` in the `.hodmod` behaviour block: up to 10 rows `{"slot": "rb" | "enchanted", "characters": [...], "text": ...}` replace the header "Personal Skill" or "Enchantment Soul" of the equipment list for characters 2 and 12-15 (or a mod's own character by reference); text 1-24 printable ASCII characters. Everyone else, and Soma, keep the game's headers. An older HoD proxy shows the game's own headers and Start says so; two mods giving one character's list different headers stop the start.
- **Script mods: `hod.solid_box` can make bottom-half solid cells** (Dana's pull request 2 to the GitHub repo; needs the HoD proxy that comes with these tools; compiled, not tried in the game yet). A 7th argument `"bottom"` (default `"full"`) fills the box with the game's bottom-half block (collision 0x33: stand on it 8 px up, a wall below that); a held cell is tested against its own shape. WASM: `solid_box_shape(..., shape)`, 0 full, 1 bottom. An older HoD proxy ignores the argument and makes full cells. Players can walk along a row of bottom cells and off its ends: in the game a player standing on a bottom-half block could not take a step (the game's walk check counts the whole cell), so the proxy now answers its top half as air to that check while the player stands on it; the landing, wall and head-bump checks still see the half block (found in the game, 2026-12-05; the fix was tried in the game: walking along and off a bottom row, and its sides block like a full row; the head bump was not tried).
- **Scripts can read a character's saved equipment, and the save's items with no player** (Dana's pull request 3 to the GitHub repo; needs the HoD proxy that comes with these tools; compiled, not tried in the game yet). `hod.saved_equip(character, slot)` gives the item in a character's equipment slot as this machine's save holds it, and `hod.owned(nil, item)` counts an item in this machine's save with no player, so a mod can show the right text in the menus before a stage, where no player exists. Both read this machine's save only (for what it shows, not for anything shared online). WASM: `saved_equip(character, slot)`, and `owned` with player 0 (it trapped before).
- **Test tools: fake lag and desync tests for online play over the Steam tunnel** (asked by the user; checked offline, the game run is queued with Game Testing). For tests only, the Mod Loader's tunnel can now add delay, jitter, packet loss, doubled and out-of-order packets and a short outage to the traffic between game copies, per link, from a file named by the `HOD_TUNNEL_NETEM` variable, and `HOD_FAKE_STEAM` hosts a test room on one PC with no Steam. Both are off unless set, so players never get them. The multi-instance harness (`work/mi_harness.py run N --tunnel --case netmatrix`) runs 2-6 copies this way and measures lag spikes, position and HP agreement between copies, hit sync and drops for each condition, with Steadier connection on and off.

### Changed

- **Script mods: `hod.key`'s pad buttons work while the game's window is in the background** (asked by the user: "We now made every instance game pad specific, remove the need for front window focus for hod.key"). A pad button now reads the pads this copy of the game reads: with the pad option (`HOD_PAD=<n>`) only pad n, without it any pad, as the game itself does. Keyboard keys still count only while the window is in front. Needs the HoD proxy that comes with these tools. Tried in the game: two copies, each with its own pad; presses on copy 1's pad with its window in the background reached only copy 1.
- **Script enemies: a log line for each one's death, per stage** (Catacombs online tests). The HoD proxy log now says `behaviour: enemy <id> dying (<n> this stage run; x, y)` the first time each script enemy starts dying in a stage, then at its 2nd, 4th, 8th... death there, on every machine. Testers can now see that Cerberus died, and died once; the `first death` line is only the first death of anything since the game started (a player's death used it up).
- **Script mods: `hod.strike`'s `key` takes 0-127 now (was 0-3)** (asked by the user: "why dont we accept strike key 4?"; tried in the game: Dana's Nathan v11 cast Uranus, the damage landed and the mod stayed on). Strikes with one key still share a target's repeat-hit window, and keys 0-3 behave exactly as before. Dana's Nathan uses key 4 for Uranus' whole-screen hit, which used to stop the mod with "key must be a number from 0 to 3"; it works with this HoD proxy. A mod that uses keys above 3 needs this proxy on every machine.
- **Note: the 0.7.0 entries for `stat_curve` and `shot_path` say `cell_height`, `hit_filter` and `shot_path` aren't available; that is out of date.** All of them are available now (see the later sections), and `cell_height` was tried in the game, including through the Mod Loader on the 0.7.3 proxy.
- **Charlotte: triple jump and Charlotte: Jonathan's leftover jump kick are behaviour scripts now** (Lua on the HoD proxy's air jumps and can kick modifiers and the new motions list) instead of changing her code and tables in memory. They work as before (checked in the game side by side with the old versions: the same jumps, kicks, water and slide choice), and stay on if you had them on. HarmonyRecomp v0.6.0 only, and they need the HoD proxy that comes with these tools. Not tried yet: a second player's Charlotte online.
- **Patrol paths: pauses at the points, and the rule that skips a point an enemy can't reach, run on the game's own clock, not by counting frames** (needs the HoD proxy that comes with these tools). Online, every machine moves the path enemies itself, so a machine that ran slower used to pause longer and drift out of step with the others. Now a 0.5 s pause lasts 0.5 s at any frame rate. Levels and the editor's pause field are unchanged. Game-checked 2026-12-05: 0.5 s pauses lasted 0.48-0.53 s.
- **The HoD proxy holds no mod's data any more** (asked by the user: "Check our proxy for any mod specific code and make it generic instead"). Enhanced Level Editor Features' six half and quarter blocks and its hidden, automatic and door warp-mirror tags were also compiled into the proxy, behind the old switch `HOD_COLLSHAPES=1` and the feature `hidden-warp`; both are gone, and the blocks and tags now come only from the mod's own engine kinds, as every other mod's do. Nothing changes for players: the Mod Loader already ran that mod as kinds, and the Level Editor's Play now switches the mod on for the run when the level or an installed chapter needs it (it used to set the old switch). The tool mark `hodshotmodules cotm` named after the Catacombs kit is gone too (the tools read the generic `hodshotmodules 3`). The release check (proxyrelease.py) refuses a proxy that still holds any of them. Not tried in the game yet.

### Fixed

- **HoD proxy: no more crash files while you hit the game's own enemies with a script mod on** (a player's logs, 2026-12-04; checked offline, not tried in the game yet). With a script mod that reacts to damage loaded, each hit on one of the game's own enemies made the proxy read a number in that enemy as if it were an address. The proxy caught the bad read and the game played on, but the game's crash logger wrote `crash_*.txt` files for them (the player's logs had five at a time, early in a stage), which looked like a crash in `dxgi.dll`. The proxy now reads that place only on a mod's own enemies. Needs the HoD proxy that comes with these tools.
- **Start Instance 2-6: game mods that work while you play now work in every instance** (found in the game, Survival, 2026-12-05). The Survival arena, stage time limits and mods that go in as stages load only ran in the game started with Play; a second copy on the same PC loaded the castle instead of the arena. Each instance now gets the same game mods as Play, kept in its own game while it runs, and each game mod in the list shows how it stands in each instance (#2, #3...). Not tried in the game yet.
- **Survival arena: the Mod Loader no longer gives up on the older PC build at its start** (found by game test GT-2c, 2026-12-05; tried in the game: Survival plays the arena, its items and timer work. A second game started on the same PC with Start Instance 2-6 still plays the game's own map: only the game the Mod Loader started gets the swap). With the **Survival arena** mod on, Survival still played the game's own map, and the mod said "this game's Survival stage loading is not the one this mod was made for". Its check of the game read the game's memory before the game had loaded, saw nothing there and turned the mod off for that run. It now checks only once the game is up, as the stage time limit mod does.
- **Build a character: another character's attack now hits every time and plays to its end** (found in a game test: Charlotte's book and Axe Armor's axe swung but did no damage; tried in the game 2026-12-05: Simon's, Charlotte's and Axe Armor's swings play to their end and hit as hard as a plain attack). Every borrowed attack, Simon's whip too, was cut short after a few frames and its hits counted as your last plain attack's, so a target hit by that attack took no damage from it (Simon's whip hit only now and then). The game starts its own record of a weapon attack when you press attack, which keeps the swing from being cancelled and makes each swing a new hit; a borrowed move skipped that. Native moves now start that record as the game does (the HoD proxy's borrowed moves take a new `"attack"` key, Behaviour API v0.31; rebuild a character to get it). The swing uses your character's equipped weapon, as its own attacks do. Charlotte's and Axe Armor's attacks are on the list again, and Yoko's is on it now (tried in the game).
- **Mod Loader: a Steam name in Chinese, Japanese or Korean no longer breaks Online play's upkeep** (found by game test ST6, 2026-12-05). When the Mod Loader's console or log file couldn't show the name, each update of the room's address list raised an error and skipped the rest of that update; the name is now shown with "?" there instead. After the host leaves and your game closes, the Online dialog also says your settings are back.
- **Mods with scripts: a sprite in the mod's own package is drawn** (found in a game test: Order of Shadows' Desmond, from the example `oos_art`'s package, logged "no art (data/oos/p_desmd.opd is not there)" and nothing was drawn; tried in the game since: Desmond drawn from the package, GT-1c 6d6ed863). The HoD proxy looked for a `hod.sprite` file only among the game's own files and the files the Mod Loader serves, and asked the game to load it from the game's data, where a package's files are not. It now also finds the file in the mod's installed package and loads it from that package, as it already did for a mod's sound banks. `hodproxy.log` says which package a sprite comes from, or that it is in two packages (then it is not drawn).
- **Online over Steam: when the room's host closes their game, the others' Online dialog no longer stays on "playing" by itself** (found by the local-guest game test, 2026-12-05). A player left alone in the room leaves it too and is told why (their game plays on alone; the online settings go back when it closes). With other players still there, the dialog says who holds the room now. The Mod Loader's log also lists who has which stand-in address (local guests too) each time that changes. Not tried in the game yet.
- **The example art mods install again** (found in a game test: Order of Shadows' `oos_art` failed with "rom-sprite also made data/oos/c_desm.col, data/oos/f_desmd.csr, which the package does not take"; checked offline, the Order of Shadows art and its sound bank not tried in the game yet). The ten `examples/script_features/*_art` packages named only the sprite's `.opd` (and `oos_art` only its bank's `.xwb`), while a `rom-sprite` run also makes the `.csr` pages and the `.col` (and a `rom-sound` run the `.xsb`), so the Mod Loader refused them. Each now names the folder the run writes into (`"data/oos/"`, `"data/sound/"`), as a mod of your own should. `cotm_art`'s summary is cut to the 600 characters the Mod Loader takes. New `tools/hodlib/test_example_packages.py` packs every shipped example that builds packages as the Mod Loader reads it and assembles its packages from the player's own games where they are found, so an example can't go stale unnoticed again.
- **Script mods can call the game from a button handler** (found by the two-player check). `hod.net.send`, `hod.sound` and the stage and item lookups made in an `input` handler always failed ("the game call can't be made now" in the mod log), so `examples/script_features/debug_inspect`'s ping on Jump never reached the other machine. The HoD proxy now lets that handler call the game as the player's update handlers can. Needs the HoD proxy that comes with these tools.
- **Start Instance 2-6: joining a room no longer drops a player now and then** (found by the multi-instance game tests, 2026-12-05). With several copies on one PC, a joining copy sometimes found the room over the home network instead of the room server, and the players already in the room dropped it right after it joined (3 of 13 joins in the tests). Copies 2-6 now look for rooms only through the room server: a run set up that way had no drops in 10 joins. Your own Play window and its settings are unchanged. Not yet checked in the game from the Mod Loader's Start Instance itself.
- **Two modder tools fixed after their game check** (Behaviour API follow-up B). A test made from a recording with `hodtools test --from-log` now passes when the recording was started from a handler, such as a button press: the line that handler logged after `hod.debug.record` was taken as the first step's expected log line, so the new test failed. And `hod.debug.hooks` on a base-game player's own module that the title update changed (Soma, Charlotte, Shanoa, Jonathan, Alucard, Axe Armor) now says "unchecked" for the four functions it has no fingerprint for, instead of "missing"; the docs now say what puts a base module in memory for it (an `air_jumps`, `can_kick` or `air_backdash` modifier, `hod.trace` of a template field, `hod.input.hold_for`'s `when`, or base-module motions).
- **A script mod's sound bank inside its package now loads** (`hod.sound_bank`), from the package the game mounted, as an enemy's sounds do; before, only banks among the game's files or a file overlay loaded. And `hod.sound` now answers true only when a loaded bank has the sound: a sound no loaded bank has is not played, answers false and is noted in the mod log.
- **Music zones switch when any part of the player goes in, not only the feet** (the user's request: a known limit in the 0.7.3 notes; needs the HoD proxy that comes with these tools; game-checked 2026-12-05). A zone at head or chest height, or one the player only reaches by jumping, now changes the music. Zones that worked before still do. For mod makers: new player fields `box_left`, `box_top`, `box_right`, `box_bottom` (the body box in stage pixels).

- **Patrol paths: Glasya Labolas hops along its path and goes back to it** (the 0.7.3 notes' known limits; needs the HoD proxy that comes with these tools). It has no walk, so it used to slide along in its standing pose: it now moves by its own lunge, as its own AI does (at its own speed: the path's speed isn't used), turning toward each point first. Once it noticed a player it used to stay in its fight for good: now, when it hasn't seen the player for 3 seconds and the path's Resume is on, it goes back to its path. Only custom chapters are changed. The Succubus still follows a path only when placed with "No disguise": her disguise never moves in the game and has no walking picture, so a disguised one waits as before. Game-checked 2026-12-05 on a path of two points: it hopped from point to point with its lunge, fought the player as before, and went back to hopping along its path about 3 s after the player left.

- **Character mods on the Getsu Fuma host: the sword's wave now grows as Getsu's does** (needs the HoD proxy that comes with these tools; checked in the game: after one swing the wave's level was 0, 1 and 2 for use totals of 3, 20 and 27, the damage matched stock Getsu's step for step, and the wave grew the same way as stock Getsu's at each level, with the same start and end sizes). The game picks the wave's size (0, 1 or 2) from the levels of the character's three sub-weapons, which grow the more that character uses them, but only for Getsu himself, so a character on his host always fired the first wave. A host's levels are its own, counted apart from Getsu's. The proxy now gives Getsu's character id to just those two checks of the game, so the host's wave follows the same rule, at the same moments, as Getsu's; everywhere else the character keeps its own id (docs/research/charhost/FUMA_TEMPLATE_RE.md, Fix 3).
- **Patrol paths: Enemy Maker copies that follow their path with `move path` walk with their walk picture** (found by owed game test 303; needs the HoD proxy that comes with these tools). A copy whose AI hands it back to its path (`extend`), or one whose AI walks the path itself (`replace`), used to slide along it in its standing picture. It now plays its class's walk while it moves and its stand at the points, as an enemy the path moves by itself does. A picture the AI chose itself (an attack, `anim`) is left alone. Game-checked 2026-12-05 with a Skeleton copy of each kind.
- **Enemy Maker: a Dracula copy with only your AI now turns where you can see it** (found by an owed game test, 2026-12-05). With "Only my AI" his copy showed a body that his turns never flip, so his side changed but his picture did not; now it shows the body of his current form, the one his turn flips, as his own AI does. Copies built before are flagged for **Build modules** again.
- **Scripts: `hod.cast_skill` objects face the way they are asked** (Dana's pull request 3 to the GitHub repo; needs the HoD proxy that comes with these tools; tried in the game: dir 1 went right and dir -1 left whichever way the player faced, and no dir followed a right facing). The game's skill factory takes a facing word (0 right, 1 left), but the proxy passed `dir` as 1 or -1, so every object it made faced left. `dir` is now turned into the game's word; scripts don't change.
- **The card icon's Enchanted name shows on the Defensive Gear page** (Dana's pull request 1 to the GitHub repo; needs the HoD proxy that comes with these tools; compiled, not tried in the game yet). For a character with its own card icon (`menu_icons`), the right-hand column there drew the icon but left its name blank: two of the equipment screens show that name only while the screen's Soma byte is set, which the proxy set only around the icon column. It is now set for those two screens' whole draw.
- **Online over Steam: players on the same home network now always play through the Steam room** (found by the first game test of the Online button's room, 2026-12-05). The game's own search for a team also looked on the home network, so two players there could join each other directly, around Steam. The Mod Loader now points that search at a port no game listens on while you play online, and tells the game each player's Steam stand-in with its port. Your own online settings are put back when the game closes, as before. Not tried in the game yet.
- **Online over Steam: a Steam name the game can't draw no longer shows blank on the gamer cards** (found by the same test). The game's European fonts have Latin letters only, so a name in, for example, Japanese, Korean or Cyrillic letters showed as nothing. The Mod Loader now gives the game the name's letters it can draw (full-width letters as plain ones, accented letters the fonts lack without their accent) and uses "Player N" when none are left, N being your place in the room. The Mod Loader's own player list still shows your Steam name.
- **Online over Steam: the Online dialog shows every player's stand-in address**, not only your own (found by the same test), so it can be matched with the game's logs.
- **Start says loudly when code mods are off because the tools' Python has no pefile** (found by the same test: a copy of the tools run on a Python without pefile turned a code mod off at every start, and nothing said so). The start's message now begins with "CODE MODS ARE OFF FOR THIS START", in red, names those mods and says how to fix it. The release's HoD Tools has pefile built in; the Python kind of package (`make_package.py --python`) now ships it too and refuses to build without it.

### Tested since 0.7.3

- **Online over Steam: the Online button's room** (tried in the game on one PC: the main Steam account on the PC and a second account in Windows Sandbox): one player made a room, the other joined with its code, the game's own Search found the team, and both played a stage together with each hit seen on both screens, at 60 FPS, with a ping of about 10 ms over Steam's relays. Leaving the room, leaving the stage, or closing the game all worked, and each player's online settings were put back. Not tried yet between two PCs on different internet connections. Two players on the same home network may connect directly, not through Steam; a player whose Steam name uses non-Latin letters shows without a name in the game.
- **Several copies of the game on one PC: Start Instance 2-6** (new since 0.7.3, tried in the game): two copies started from the Mod Loader joined one online room, each played with its own pad and sent its sound to its own output device; six copies, each with its own pad slot, profile and game port, joined one room and played the same chapter 1 stage together at 59-60 FPS each, and a move on one screen showed on the others.
- **Tiles and backgrounds from your own GBA / DS ROMs** (new since 0.7.3, tried in the game): a level whose background layer was painted with a Dawn of Sorrow room and whose far background was an Aria of Sorrow layer was shared as a chapter without the ROM art; the Mod Loader drew both again from the player's own ROMs on install, and in the game they looked the same as in the editor.
- **Character from a ROM** (new since 0.7.3, tried in the game): Jonathan made from the player's own Portrait of Ruin (USA) ROM with the Mod Loader's button, on his own host, played chapter 1. His body drew in every move tried (stand, walk, jump, crouch, whip attack, hurt), the whip hit a zombie, and the game didn't crash with no voice bank for the character. The first try showed no body at all: the body file stayed at the template's name; fixed before the pass.
- **Mod save data over 64 KB** (tried in the game): a test mod kept 100 values of 1,000 characters (about 100 KB) in its save data; after the game was closed and started again, all 100 came back unchanged.
- **Character Viewer: a weapon's swing starts with the body** (tried in the game): Soma's axe attack in chapter 1, captured frame by frame, shows the axe on the body's first attack frame and every later axe picture on the same frame as the body's, as the Characters page plays it.
- **Art from Dawn of Sorrow, Portrait of Ruin and Order of Ecclesia** (0.7.1's `ds-sprite`, tried in the game): Soma's high-jump spin, Jonathan's walk and an Order of Ecclesia sprite (`ooe-sprite`) were made from the player's own ROMs as a host character's body and showed in chapter 1. The 0.7.1 line still says it was not tried on those ROMs or in the game.
- **Order of Ecclesia glyph art** (`ooe-refectio-art`, `ooe-arma-custos-art`, tried in the game): with Dana's glyphs mod (not shipped) and the USA ROM, Refectio's rings and plume and Arma Custos's Cerberus head showed on Shanoa when she cast them. From the Japanese and Korean ROMs the same recipes make the same files (checked offline only); the mod still accepts only the USA ROM.
- **`item_slots` sub-weapons: the `characters` key** (0.7.2's entry, tried in the game): a Dagger copy with its mask set to 0 and a `characters` key naming a host character on seat 13 could be equipped by that character, and stock Simon (the host's template) was refused, so the loader set seat 13's bit and only that one. The 0.7.3 line still says only the offline tests cover the key.
- **Host select voice: the Japanese cue (`cue_ja`)** (0.7.2's `select_voice`, tried in the game offline): with the game's voices in Japanese (set in memory, as this build has no menu for it), confirming the host character played its `cue_ja`; with English voices it played its `cue`, and the game's own characters kept their own voices. The 0.7.2 and 0.7.3 notes list the Japanese cue as untested; two players online are still untested.
- **Enemy Maker: an enemy's own sounds with Japanese voices** (0.6.0's sounds for enemies made from scratch; this part tried in the game): with the game's voices in Japanese (set in memory), the game loaded the enemy's `VXJ_` twin bank in place of its `VX_` bank, and both of the enemy's own sounds played (8 plays). With three copies of the enemy the `VXJ_` bank loaded once, and when the player died and started the stage again it loaded again, once. The 0.6.0 line still says it was not tried in the game.
- **`cell_height` collision shapes** (0.7.0's entry, tried in the game through the Mod Loader on the shipped 0.7.3 proxy): a shape made by a `cell_height` function walled and held the player exactly like the same shape drawn as a mask, and a body the free-height rules refuse acted as the game's own code (a full block), with no crash. 0.7.3's notes still list `cell_height` shapes as untested.
- **Enemy Maker copies handing back with `move path`** (0.7.3's patrol paths with an `extend` AI, tried in the game): a penned Skeleton copy that chased the player went back onto its path when they were over 500 px away and walked it on at the path's speed. At first it walked back in its standing picture (it slid); fixed the same day, it walks back with its walk picture now.
- **Scripts can give the game's own armour abilities: a worn ring with a grant, and chests** (0.7.1's entry, tried in the game): a real Thief Ring worn together with an `ability.thief_ring` grant of 1 counted as two rings in the game's totals, and with a grant of 2 as three; with the ring taken off the grant of 2 counted 2, and 0 once withdrawn. Opening a chest, the chests' ring count read 1 for the ring alone, 2 for the ring with a grant of 1 or 2 (the game stops at 2), and 2 for a grant of 2 alone. The 0.7.1 line still says these were not tried; two players are still untested.
- **Mods with scripts: the `air_jumps` modifier after a room change** (0.7.2's landing fix, tried in the game): with `air_jumps` +1, Soma took two air jumps per jump before walking into the next room, in that room, and again after walking back.
- **Enemy Maker copies of the game's own enemies: a killed copy stays dead, and a second stage start starts afresh** (tried in the game): a zombie copy with an AI (both `extend` and `replace`) killed by the player never rose again and its script stopped at death; starting the stage again in the same game re-read the copies' settings (a copy taken out of the list came back as plain data) and the copies' scripts ran again from the start.
- **One-way walls stop walking enemies on their solid side only** (tried in the game): Axe Armors walking on their own AI passed one-way walls from the open side and were held at the solid face on every later walk.
- **Enemies made from scratch in the Monster Compendium** (tried in the game): after a from-scratch boss was killed, its compendium entry showed its name, own picture, score, kill count, drop and description.
- **Voice language per character: a boss's row and a host seat's row** (this release's new voice-language mod, tried in the game): with Death set to Japanese while the game was in English, Death's voice cue `VX_DEATH_ATK1` played as `VXJ_DEATH_ATK1`; with host seat 13 set to Japanese, its Character Select voice took the Japanese cue. Also tried: the same for host seats 12, 14 and 15, and a real fight in Chapter 5's stage with Death set to Japanese (his bank was queued in Japanese and a cue played as `VXJ_DEATH_ATK9`). Still not tried: Dracula and online.
- **Patrol paths: no enemy slides in a still picture** (0.7.3's patrol paths, tried in the game 2026-12-05 with every kind of enemy a path moves in view at once). The walkers and bosses (Skeleton, Axe Knight, Yorick, Minotaur, Succubus, the Enemy Maker copies), the flyers (the R. Vampire Bat, R. Phantom Bat, Gaibon, Harpy, Ghost, R. Raven, Ectoplasm, Peepilliary, Witch) and Glasya Labolas's hops all move with a moving picture. The Peeping Eye looks as it does when it wanders by itself, and the Imp stays faded out as it is when idle. A game mod's scripted enemy chooses its own picture: its script sets it with `hod.enemy_sprite` when `hod.enemy_path` says it starts walking or waiting (the Lua and WebAssembly notes show how).
- **Item icons from Cave Story+, La-Mulana, Rosenkreuzstilette and Freudenstachel (Steam installs), and from the Steam Castlevania Advance and Anniversary Collections** (the 0.7.3-era entries that were checked against the player's installs only; tried in the game): a test mod pointed four sub-weapon rows at sub-sheet cells made by `rom-icon` from each Steam install, and Knife, Axe, Holy Water and Cross showed Cave Story+'s Polar Star, La-Mulana's axe, Spiritia's head and the Schnee Kristall in Jonathan's Offensive Gear and in the Item Compendium. A second mod took Circle of the Moon (AAME) from the Advance Collection's `game.exe` and Dracula's Curse (NES-CV3-USA) from the Anniversary Collection's: Knife showed Nathan's card and Axe the Dracula's Curse item frame, each the shape of the sheet the loader built. The Dominus Collection's art was checked offline only (byte for byte as from the cartridges). The Cave Story+/La-Mulana and Rosenkreuzstilette lines above still say not tried in the game; their sprite and sound recipes are still checked offline only.
- **Group Switch Example level** (tried in the game through the editor's Play, no mnk, Soma on Chapter 32): the door at x 704 stopped the player at x 699 while the first group's zombies were not both down (one down, one alive: still shut), opened once both were down, the mirror showed its "Enter mirror" prompt only after the third zombie was down, and holding RT on it at x 1041 put the player at x 1400, past the wall at x 1200. The "Not played in the game yet" line above is out of date.
- **Two mods with an item icon in the same cell** (this release's icon merge, tried in the game): two test mods each drew an icon in item-sheet cell 122 with an id and added a consumable whose icon names that id; with both on, the first kept cell 122, the second moved to 123, and in the lobby's item list Icon Test A showed the first mod's red cross and Icon Test B the second mod's blue square.
- **A reinstalled level plays its new music, and the Mod Loader's "to update"** (0.5's save-music fix and re-exported levels, tried in the game; music read from game memory, not by ear): a level installed by the Mod Loader with a music-menu pick saved for its chapter was exported again with other stage music; the Mod Loader took it as an update of the installed level, updating it cleared the saved pick, and the game's music track was then the new stage music. With the old pick written back, it was the old music, so the clearing is what makes the new music play.
- **Play with game mods on, and an XMA import as stage music** (0.5's Play start and XMA imports, tried in the game; music read from game memory, not by ear): with three Mod Loader mods on that work only from a tools start, the level editor's Play started the level with all three in its start setup (hitbox-overlay's script and pad-message-box seen running; time-limit idle, as the level has no time limit), and the game's music track was the tone imported as XMA.
- **Items dropped onto player-only stairs fall through** (Enhanced Level Editor Features, tried in the game): a Potion dropped by an enemy over a player-only "^" fell through it to the floor under it, while one over ordinary stairs beside it rested on top.
- **One-way walls and Jonathan's Knife** (tried in the game): one-way walls don't stop a thrown Knife from either side, just like the ordinary wall next to them in the same room, and the whip reaches over them as usual.
- **Enemy Maker: DLC enemy copies built with the clone kit** (tried in the game): bat, Gaibon, Dracula, Warg, Ryukotsu and zombie copies built from the clone kit ran their scripts. Turns flip the zombie, Warg and Ryukotsu drawings with their side, `move forward 2` moves 2 px a frame, `jump 48` rises 48 px, and `gravity`, `walls off`, `anim` and `shoot` work. A bat copy with `walls on` stops at walls and ceilings and lands. A Gaibon copy told `walls on` under a ceiling lower than its body got no walls until it had room, and flew through a wall meanwhile (now in the guide); with room, its walls held against a wall and a ceiling. Dracula's picture with only your AI is fixed (see Fixed) and now turns with his side in the game.
- **Voice language: set both a character's bank tag and cue tag** (tried in the game, a fast start into Chapter 1): with Soma set to Japanese through the Voice language mod, her Japanese bank (VX_SOMA) was queued. An earlier check had set only the cue tag SOM, so no bank was queued and her swapped cues played nothing; tags match whole, so a script setting hod.voice_language by hand sets both (SOMA and SOM). The mod itself already does.

## 0.7.3-SUPERALPHA (2026-12-04)

### Tested since 0.7.2

These 0.7.2 entries have been tried in the game since the release; their own lines below in that section still read as they did then.

- **Item icons from Circle of the Moon and Rusty (PC-98)** (tried in the game): Nathan's DSS card from the CotM ROM (`rom-icon` `AAME`) and Rusty's four sub-weapon pickups (`PC98-RUSTY`) showed on their items in the gear slot, the gear list and the Item Compendium; three `item-icon-art` drawings and both `rom-icon` kinds chained on one sheet, and each icon in the game had the same pixels as the sheet the loader built. Icons no mod touched kept their stock look. Soul lists draw the soul type's orb rather than a row's cell, so the check used sub-weapon rows.
- **Four new characters at once (seat 12)** (tried in the game): four host characters took seats 12-15 and each was selectable and playable in chapter 1. A save with the compiled Nathan's rows on seat 12 kept them, byte for byte, in his mod's save folder, and the seat started empty for the new character.
- **`item_slots` sub-weapon characters** (tried in the game): the game's own can-use check reads the mask at row +0x22: Simon could equip Simon's dagger but not Jonathan's, and Jonathan only his own. The `characters` key, which names mod characters (seats 12-15), sets the same bits; that part is covered by the offline tests.
- **The Julius host's own whip art** (tried in the game on the whip hold and the Magnes swing): a host whose package carries its own whip art loaded it and showed its own chain in every frame of the whip hold and of the Magnes swing on both of chapter 1's hooks, and stock Julius kept his.
- **`hod.draw` online fix** (tried in the game offline): with the new proxy, `hod.draw` and `hod.body_sprite` still work offline. Two players online have not been tried; that needs a second PC.

## 0.7.2-SUPERALPHA (2026-12-04)

### Added

- **Host characters can have a voice on Character Select** (asked by Dana). A mod's host character may name `"select_voice": {"bank": ..., "cue": ..., "cue_ja": ...}` (one of its sound banks and a cue); the cue plays when the character is confirmed, the way the game plays its own characters' select voices. Scripts get a `menu` screen `"select-confirm"` with the confirmed character's number, the `"select"` screen now passes the character under the cursor, and `hod.sound` works in `menu` handlers (on menus it plays without a position). The game's own characters keep their own voices. Needs the HoD proxy that comes with these tools.
- **Mods can take item icons from Circle of the Moon and Rusty (PC-98), and put more icons on a sheet** (asked by Dana; checked against the real CotM USA ROM and Rusty's English-patch disk, not tried in the game). `rom-icon` reads `"rom": "AAME"` (an OAM frame of the player's CotM ROM: Nathan's card, cell 80) and `"rom": "PC98-RUSTY"` (a frame of Rusty's `.TBL` sheets, cropped and shrunk: her four sub-weapon pickups, cells 48-51), besides the SotN disc. `item-icon-art` takes up to 8 drawings (`item_icon2.png` ... `item_icon8.png` with `cell2` ... `cell8`) instead of 2, and one mod may use it, `rom-icon` and `sotn-card-icon` more than once on one sheet: each runs on the sheet as the one before it left it.

### Fixed

- **Four new characters fit at once: seat 12 is no longer kept for the retired compiled Nathan** (asked by Dana). The host Nathan replaced the compiled one, whose pin left seat 12 empty; now every character, the built-in Nathan too, takes its preferred seat or the lowest free one of 12-15 (by UUID), so a fifth is the one turned away. Saves keep everyone's progress: the compiled Nathan's rows on 12 move to his mod's save folder when another character takes the seat (and come back only to him), the host Nathan's follow him to whatever seat he gets, and rows on 12 with no record of their owner are parked like 13-15 instead of being given to Nathan. The added-mod refusal of his uuid stays. Tests: test_charseats, test_charsave `test_pin_dropped`, test_charslots, test_charslots_ui, test_charsave_start.
- **Characters on the Julius host show their own whip on the whip hold and the Magnes swing** (asked by Dana). Julius's module always loaded his own chain art (`p_wpa9.opd`) for these, so a character with its own whip (Rusty's `p_wpe0.opd`) swung her whip on X but showed Julius's chain while holding or swinging. When the character's package carries its own whip art with at least the clips and chain-link frames Julius's has, the character's host is now built to load that file from the package. Stock Julius and every other character are unchanged; whip art with fewer clips keeps Julius's chain. Not tried in the game yet.
- **Mod Loader: a sub-weapon in `item_slots` can name the characters who may use it** (asked by Dana). `"characters"` was refused for sub-weapons because their character mask was listed as unknown; it is the u32 at row +0x22 (the game's own check reads it), so the loader now sets the listed characters' bits there as for the other kinds. A sub-weapon that is sold with a mask of 0 is now refused (no character could buy it), and its unused-slot rows are copies with mask 0 instead of rows of zeros.
- **Mods with scripts: the `air_jumps` modifier no longer stops working after some landings** (a player's report: "the extra jump periodically just stops"). The proxy counted the air jumps until the player entered the landing state 17 or 18, but the game also lands into other states: holding forward into the run-out landing, landing during an air attack, landing after a hit, and leaving water. After one of those the count stayed full and only the game's own single air jump worked, until a normal landing. The count now starts again on every landing (any update that ends on the ground or in water). The same fix covers a character host's `move.air_jumps_max`. Checked in the game on all 11 base characters and two character hosts: forward, air-attack, hurt and water landings, and making and withdrawing the modifier again.
- **Familiar cards from before the Mod Loader are back** (By Dana (danacrysalis), her report and proposed fix; tested in the game 2026-12-04: Alucard's card slot shows the Bat Card again and the copies are back). Players who had the familiar cards under the old CVHDmods familiars kept them in their save as souls 111-115, but the Mod Loader numbers the cards from 119 up (above the souls 116-118 kept for the CotM enemies), so Alucard's card slot said "Unused slot". At Start the Mod Loader now moves those old cards to the numbers the cards have on that install: copies add up (at most 9) and an equipped card stays equipped. The save before the move is kept in save_backups. A card stays where it is when another item has its old number now, and a save without old cards is not touched. Nothing to do: the next Start does it.
- **Mods with scripts: `hod.draw` effects show in online games** (a player's report; needs the HoD proxy that comes with these tools; checked offline, not tried in the game yet). Online the game numbers the players from 32, but the proxy only knew 0-15, so online every player's script handlers ran as if they belonged to no player: everything drawn with `hod.draw` or `hod.draw_quads` was refused, on both PCs, and work a script queued for its player was dropped. The proxy now gives the online players their own slots, so the player's own effects and the other player's copy are drawn as offline; host characters' script states too. `hod.body_sprite` works online as well. `hod.get(p, "index")` still gives the game's number (32, 33, ...).

## 0.7.1-SUPERALPHA (2026-12-04)

### Added

- **Mods can use art and sounds from Dawn of Sorrow and Portrait of Ruin** (checked on Order of Ecclesia's ROM only; not yet tried on a Dawn of Sorrow or Portrait of Ruin ROM, nor in the game). A mod's `rom-sprite` recipe can now read sprites from the player's own Dawn of Sorrow or Portrait of Ruin (USA) ROM with the new `ds-sprite` source, which also works on Order of Ecclesia. It reads both the games' sprite files and the sprites kept in the game's code, for example Soma's. `rom-sound` reads their sound archives as it does Order of Ecclesia's. Mods that use them need `dos-convert` or `por-convert`. For mod makers, the new `tools/ds_sprite_info.py` reads your own ROM, prints what a recipe needs, draws an animation's frames so you can pick them, and writes a ready recipe (`examples/rom_art/README.md`, with the Hippogryph high jump as the example).
- **A timed stone ends by itself:** `hod.add_status(p, "stone", seconds)` now cures the stone when the seconds run out (the game's own clock and cure), unless the player mashed out first; without seconds stone still lasts until the player mashes out (needs a HoD proxy newer than 0.7.0; tried in the game 2026-12-04: a 3-second stone with no input ended by itself after about 3 s).
- **Scripts can inflict poison, curse and stone** (needs a HoD proxy newer than 0.7.0; tried in the game, 2026-12-04: a 5-second curse on the player, the game's 30-second poison, a curse-immune player left clean, and a poison weapon poisoning a penned zombie; stone too: it petrifies until the player mashes the pad, which a player who presses nothing never does, the stone-immunity ability refuses it, and a stone weapon stones an enemy; online play not tried yet). A behaviour script's new `hod.add_status(player, "poison" | "curse" | "stone", seconds)` gives this machine's player a status through the game's own code, so the game's rules hold: an immune player stays clean, and the effect, voice and timer are the game's (poison 30 s and curse 10 s unless `seconds` says otherwise). WebAssembly mods get `add_status` too. Enemies are poisoned, cursed or turned to stone by hits that carry the status, as the game does it: `hod.attack_rule{add_elements = {"poison"}}` on a player's weapon, or a strike's `elements`, and each enemy's own resistances decide. New example: `examples/script_features/venom_ring` (a ring that poisons enemies on hit and curses its wearer now and then).
- **Scripts can give the game's own armour abilities** (needs a HoD proxy newer than 0.7.0; tried in the game, 2026-12-04: the grants showed in the game's own equipment totals, the mastery gain went 1, 2, 1 as a Master Ring grant came and went, and the Thief Ring's drop count read 1, 2, 0 at kills as a grant was added and taken away; a worn ring together with a grant, the chest counter and two players are not tried yet). A behaviour script can now grant any of the game's 36 armour abilities to a player with `hod.modifier{stat = "ability.thief_ring", add = 1}` (or `ability.master_ring`, `ability.spiked_boots`, any id 1-43; WebAssembly: modifier stat 16). The grant stacks with what the player wears, as one more worn item, and keeps the game's rules: rings count (two Thief Rings boost drops twice; chests still stop at 2), boots and other abilities add their value, run speed and backdash take the highest. So one custom item can combine several stock effects, for example a ring with the Thief Ring's drop boost and the Master Ring's mastery boost. The Gambler Glasses and the Miser Ring can be granted, but nothing was found that reads them yet. New example: `examples/script_features/fused_ring`.
- **Level check: more than one boss chest.** The game uses only the first boss chest (a treasureBox of style 4) in a difficulty's list: the others never appear and their contents are never given. The Level check now warns when Normal, Hard or a Survival layer has more than one, and names where the first one is. Found in a player's Catacombs level, which had two boss chests on top of each other. Warning only; nothing is blocked.
- **Enhanced Level Editor Features: enemy patrol paths** (tried in the game, 2026-12-04: walkers, flyers, stairs, the Minotaur, both bosses, Enemy Maker copies and `move path`; needs the HoD proxy that comes with these tools). Draw a path on the new **Paths** layer and link placed enemies to it: they walk (or fly) along it, with a speed, a pause at each point and loop, back-and-forth or once, until they see the player; then they fight as usual and, with **Resume** on, go back to the path. Works on the stock Skeleton, Axe Knight, Yorick and the miniboss Minotaur, the flyers Ghost, Peeping Eye, Harpy, Ectoplasm, Imp and Witch, the DLC Bat, Giant Bat, Crow, Gaibon and Ketsugan, the bosses Glasya Labolas (it slides along in its standing pose and never goes back to the path once it has noticed you) and the Succubus (only when placed with "No disguise"), and Enemy Maker copies of these (an own-AI copy follows the path until its AI first moves). An Enemy Maker copy of any other base-game enemy follows its path when its AI says the new **`move path`** (Behaviour; `has_path` tells whether it has one), and a game mod's scripted enemy when its script calls the new **`hod.enemy_path(e)`** (Lua and WASM; tried in the game 2026-12-05 with a test mod: a Lua enemy walked and paused along its path, a WASM one flew round a box path, one with no path stood still). Other bosses, the Medusa Head, enemies that stand still or start hidden, and enemies made from DLC enemies or from scratch can't be given a path. Walkers go up and over stairs that enemies use and through player-only stairs. Only custom chapters are changed: default chapters always play as normal. Online, the host's enemies walk the paths. All installed chapters together can have 1024 paths and 4096 enemies on paths (a Hard layer that plays Normal's takes no extra room; tried in the game with 70 paths on Normal and Hard); if they don't all fit, the Mod Loader leaves out whole levels and says which, and the level check warns past 512 enemies on paths in one level. Found and fixed while testing: a Peeping Eye on a path kept building up fall speed and drifted off it; its fall speed now goes back to 0 after each frame (tried in the game: it held its loop for 48 s).
- **Enhanced Level Editor Features: doors and mirrors that open when enemies are beaten** (tried in the game, 2026-12-04: the group door, the switched mirror, the stock switch and a restart through Play; two players online are not tried yet; needs the HoD proxy that comes with these tools). An enemy switch's new **Waits for** setting picks a group (1-20); give enemies that group under **Opens switch groups** and the switch fires once all of them are beaten, in any order, opening the doors linked under it. A warp mirror's Behaviour **off until switched on** keeps it hidden and unusable until the switch it is linked under sends on. (The game's own enemy switch, one nearest enemy, still works without the mod.)
- **Enhanced Level Editor Features: one-way floor** (tried in the game, 2026-12-04: you land on it from below and stay on it, and Down + jump does not drop you; needs the HoD proxy that comes with these tools). A new shape under Shapes in the Collision list: **One-way floor (jump up through, no dropping down)**. You jump up through it from below and stand on it, but Down + jump does not drop you through it. Enemies stand on it like a platform. The editor draws it teal with a bar on its top.
- **Enhanced Level Editor Features: stairs enemies ignore** (tried in the game, 2026-12-04: the player walks both kinds, and walkers climb and walk down the enemies-use stairs and walk straight through the player-only ones; needs the HoD proxy that comes with these tools). The Slope line has two kinds of one-way stairs now: **Stairs (one-way, enemies use)**, the stairs from before, which enemies walk up and down too, and **Stairs (one-way, player only)**, which only the player uses: enemies treat them as air and neither climb nor walk down them. Both come at every angle the Slope line draws (45°, over 2 cells and over 4 cells). Each player-only piece takes one of the room's 16 custom shape codes, like a shape; the editor draws them with a pink corner.
- **Enhanced Level Editor Features: one-way walls and a one-way ceiling** (tried in the game, 2026-12-04: each wall stops the player from its blocking side only, and the ceiling stops the head from below and lets you fall through from above; needs the HoD proxy that comes with these tools). Three new shapes under Shapes in the Collision list: **One-way wall, stops going right**, **One-way wall, stops going left** and **One-way ceiling (solid from below only)**. A one-way wall stops players and enemies only from one side; from the other they walk through it. The one-way ceiling stops your head when you jump into it from below; you fall through it from above. None of them is a floor. The HoD proxy runs them in its own wall and ceiling checks, and the Mod Loader starts such a level only with a HoD proxy that knows them. Shots that pass through walls on their own may also pass these both ways.
- **Enhanced Level Editor Features: one-way stairs** (tried in the game, 2026-12-04: up and down, from behind and from below, and Down + jump drops through; the one-frame stall after a "^" peak happens on the game's own stairs too, so it stays). With Extended collision on in Level settings, the Slope line tool (S) has a new option, **Stairs (one-way)**, and a level drawn with it needs the Enhanced Level Editor Features game mod (the Mod Loader starts it only with the mod on). The option draws floor slope pieces (45°, or over 2 or 4 cells) with nothing filled under them, and any flat parts as jump-through ledges, both directions. As in classic Castlevania you walk up and down them, walk under them, jump up through them from below, and Down + jump drops through them like a platform. Where a stair's lowest cell sits on a floor, walking into that cell from behind is still blocked (a 16 px step): end stairs at a wall or leave that floor open. One-way walls and ceilings need a HoD proxy change and are not in the editor yet (docs/research/ONE_WAY_COLLISION.md).

### Tested since 0.7.0

These 0.7.0 entries have been tried in the game since the release; their own lines above in that section still read as they did then.

- **`stat_curve`** (tried in the game): a curve on STR halved a player's total and Soma's hit on a penned zombie. The status screen was not checked.
- **`shot_path`** (tried in the game): a sine path ran in 2 of 2 runs, with no crash after the fix, and the shots followed the wave.
- **`hit_filter`** (tried in the game): a mod that removes the player's sub-weapon hits did so on a penned zombie, and the whip still hit. Other attacker and target pairs were not tried.
- **Axe Armor as a character host (`host:axearmor`)** (tried in the game): the host boots, walks and jumps, but X and B do nothing. The game's hidden Axe Armor has no equipment of his own, so a character mod on him must bring its own weapon and sub-weapon rows; the 0.7.0 line's "keeps his weapon swing and his axe throw" holds only then (a host with those rows is not tried in the game yet).
- **Chest recipes: `remove` and added entries** (the 0.7.0 `chest-items` entries; tried in the game, 2026-12-04): with `remove` [7,1] and an added dark magic 2, the Chapter 1 gold chest gave the added dark magic 2 when opened, and the entry it replaced did not appear.

### Fixed

- **Mods with scripts: `hod.strike_touched` now says when a strike hit** (found in the cast_fire tests). It stayed false in the game even when the strike took HP from an enemy, so scripts that wait for it (a thrown weapon that bursts on its first hit, a summon that turns back on contact) never saw a hit. It is now true from the next update after one of its hits takes HP (game-tested on a penned enemy).
- **Mods with scripts: cast_fire gives the right facing, and the thrown sub-weapon example hits** (game tests R9-3, R9-4, R9-6). A handled cast thrown to the left came with dir 1, so a scripted sub-weapon flew the wrong way; it now comes with -1. The worked example `examples/lua/thrown_subweapon` now notices its hits through the `hit` event, so it bursts on an enemy and gives mastery (`hod.strike_touched` didn't report its hits in the game).
- **Mods with scripts: a cast answered "handled" now really replaces the game's sub-weapon or spell** (found in the behaviour sweep, Simon's Bible and Cross). Before, the game still made its own skill object and no cast_fire event came, for every character. Now the game's object is not made, and cast_fire arrives at that moment with the place and facing the object would have had (tried in the game with Simon, Jonathan, Soma and Charlotte). The MP cost and the throw pose stay, as the behaviour API spec says.
- **Mods with scripts: the `air_jumps`, `can_kick` and `air_backdash` modifiers now work for a character mod's own characters too, and Down + Jump dive kicks again once an extra air jump has been used** (found in a game test: on the Axe Armor host character the three did nothing and said nothing). The HoD proxy left every character mod's character out of these three on purpose; it now gives them the same moves as the base-game character the host was copied from, and starts the air jump count from the mod's own `move.air_jumps_max` when it sets one. When a character can't get one of these moves, the proxy log says so once. With extra air jumps, Down + Jump used to take the next air jump instead of the dive kick. Now, as in the game itself, Down + Jump makes the first air jump and dive kicks after that; Jump alone still takes the air jumps that are left.
- **A ROM art recipe whose palette file name is too long is now refused when the mod is checked.** A `rom-sprite` sprite keeps its `.col` file's name in an 11-character slot, so a longer name (more than `c_` plus 5 characters plus `.col`) used to pass `hodtools check` and Add, then fail at Start with "palette name longer than the slot". The check now names the file and the limit. The PC-98 Rusty art example and the thrown sub-weapon guide had such names and now use `c_rbird.col` and `c_rsw00.col`.
- **Character mods on Alucard: the Mod Loader refused the package** (found in the game test of 2026-12-04). A character built on Alucard carried his sword picture as `wp/p_wp00.opd`, which is a base-game file (weapon picture 0), so the Mod Loader would not add the package. The sword picture now goes in as `wp/p_wp0c.opd` and the seat's weapon row points at picture 0x0C (a template's weapon can now name its own `seat_sprites`). Tried in the game: the Alucard host boots, draws his sword, turns to mist and hits like the real Alucard.
- **Music zones never changed the music** (found in the game test of 2026-12-04; the fix passed the game check the same night). The game plays a stage's own music without leaving its "stage loaded" state, and the HoD proxy only switched tracks once a switched track was playing, so walking into a zone did nothing. It now switches as soon as the stage's music has begun (not during the intro): walking into a zone fades to its track, and a zone with the track already playing restarts nothing. Needs the HoD proxy that comes with these tools.
- **Music zones missed a player standing on the floor** (found in the game test of 2026-12-04; fixed and game-checked the same night). A zone tested the middle of the player's body, about 20 pixels above the feet, so a thin zone drawn along a floor was never entered. Zones now test the player's feet, for every character (checked with Soma, Alucard and Jonathan). Mods can read the feet too: new player fields `feet_x` and `feet_y`. Needs the HoD proxy that comes with these tools; with an older proxy the zones work as before.
- **Level Editor: a short network hiccup at start no longer leaves the editor dead** (found in the test runs). If one of the editor's requests failed for a moment while it started (the PC busy), it stopped with "Startup failed: Failed to fetch" and needed a reload; such a request is now tried again. Saving a level also no longer fails with "Access is denied" when Windows or a virus scanner is reading the level file at that moment.
- **Fixed: scripted enemies out of step in online co-op** (needs the HoD proxy that comes with these tools; offline play was checked in the game and is unchanged; two players online are not tried yet). An enemy whose script replaces its own AI (`"think": "instead"`, as the Circle of the Moon enemies' Cerberus, Poison Worm and Skeleton Bomber) ran a separate copy on every player's PC, so it could stand somewhere else, or die and clear the stage early, on one PC only. The host's PC now sends each such enemy's position, and the other PCs move their copy to it; the scripts still run everywhere, so their attacks still reach every player. Offline play, stock enemies and default chapters are unchanged. Mod makers: new `hod.is_host()` (Lua; WebAssembly `is_host`) is false only on an online guest, for scripts that want to make their choices on the host and send them with `hod.net`.
- **Mod Loader: boss rules never reached the game** (found in the game test of 2026-12-04). The loader built the boss rules file (bosses that share a chapter, enemy-switch groups) but never wrote it into the game mods' data folder, so the HoD proxy said `boss_rules off` and those levels played without them. It is written at every Start now, and taken away when no chapter needs it.
- **Enhanced Level Editor Features: one-way stairs and one-way walls** (found in the game test of 2026-12-03; the fix passed the game check of 2026-12-04). On both kinds of one-way stairs the player dropped through between pieces or walked unevenly; the HoD proxy now treats the empty cells under the stairs like the solid fill under the game's own stairs, so walking them should match stock stairs, and Down + jump still drops through. One-way walls let the player walk through from both sides; they now stop the player from the side they block.
- **One-way stairs and one-way walls now hold** (fixes the two Enhanced Level Editor Features entries above after their first game check, 2026-12-03; the fix passed the game check of 2026-12-04). Stairs drawn with the Slope line's one-way options dropped the player and enemies between steps, because the game only climbs from step to step over solid ground under the stairs; the HoD proxy now holds bodies on one-way stairs itself, so the space under them stays open. One-way walls let the player walk through both ways; the proxy now stops the player's walk at the wall's blocking side. Needs the HoD proxy that comes with these tools.
- **One-way stair support only in levels that use the game mod** (release review, 2026-12-04; the fix passed the game check of 2026-12-04). The HoD proxy held bodies on open one-way floor slopes in every stage once any installed chapter needed Enhanced Level Editor Features. So a level that needs no collision mod, such as a 0.7.0 level drawn with open one-way slopes, played differently depending on which other chapters were installed, and online players with different chapters could disagree. The support now works only in stages of levels that need Enhanced Level Editor Features (stairs drawn with the Slope line's one-way options always do); every other stage plays as stock. A level that needs the mod for its other options (hidden warps, boss rules, gates, patrol paths) gets the support on its open one-way slopes too, the same on every machine.
- **Enhanced Level Editor Features: the mod's text fits the loader again.** The summary of the features build had grown past the loader's 600-character limit, so the mod was refused; it is shortened and still names every feature.

- **Test runs no longer leave headless Edge running.** A test run of the tools that was stopped part way (a time limit, a stopped task) left the headless Edge browsers and servers it had started running; 48 of them piled up in a day. The test scripts now run in a Windows job that closes everything they started when they end, however they end.
- **Character mods on Getsu Fuma: the sword's wave never came, so the sword did no damage** (found in the game test of 2026-12-04). Getsu's hits come from the wave his sword fires. The game found that wave by his own sword's number, and it set the wave's size only for Getsu himself. A character built on Getsu uses its own copy of the sword under another number and had no wave size, so no wave appeared. The character's program now asks for the wave by Getsu's sword number and starts with his first wave size; the character's own sword still decides when it fires. Tested in the game: the wave shows on each swing and hits as hard as Getsu's. The wave stays at its first size (Getsu's grows with his sword's level). Characters on Getsu are rebuilt by themselves at the next start (they still need Getsu Fuma's DLC).
- **Character mods on Axe Armor: the axe did almost no damage** (found in the game tests of 2026-12-04). The game gives Axe Armor his own axe attack only when the character is Axe Armor himself. A character built on him counts as a new character, so it used its equipped weapon's attack instead, which hit for 0-2 at most. A template now lists the few places where the game asks "is this Axe Armor", and the HoD proxy answers yes there for a character built on him. Everywhere else it stays its own character, so saves and items are unchanged. Tested in the game: a penned Axe Armor and a zombie now lose 9-10 HP a hit (0-2 before). As for every character, the swing still needs an equipped weapon. Characters need no rebuild.

## 0.7.0-SUPERALPHA (2026-12-03)

### Added

- **Mod makers: an enemy clone can borrow its template's art** (now game-tested, see docs/research/TEST_STATUS_INDEX.md). A `module-clone` recipe of the Bat may say `"art": "template"`: the Mod Loader then copies the Bat's sprite files from your own DLC 04 into the mod's enemy kit, so the clone is drawn and can be hit. Before, a clone with no art of its own was invisible and couldn't be hurt in a level. Players get it with the next release's tools.
- **Mods with scripts: WebAssembly scripts can answer the hurt, attack, MP and mastery events, change the input, and receive net messages** (now game-tested, see docs/research/TEST_STATUS_INDEX.md). The `hurt`, `attack`, `mp_gain`, `mastery`, `input` and `draw_body` handlers were Lua-only; WebAssembly scripts can now register them and give their answer with the new `answer` import, which uses the same field names as Lua's answer table. The new `net_on` import is `hod.net.on` for WebAssembly. Every call and event the engine emits now works in both Lua and WebAssembly, except `hod.vars` and Lua's small math helpers. Players get it with the next release's proxy.
- **Mods with scripts: WebAssembly scripts get the object and character events** (partly game-tested, see docs/research/TEST_STATUS_INDEX.md for what is left). `spawn`, `remove`, `death`, `revive`, `hit`, `character_spawn`, `state_enter`, `state_exit`, `land` and `display` handlers were Lua-only; WebAssembly scripts can now register them too, and a new `kind` import tells players, enemies, actors and shots apart (`HODMOD_REFERENCE_FOR_AI.md` lists the handler signatures). Players get it with the next release's proxy.
- **Mods with scripts: WebAssembly scripts can drive host characters and their own enemies and shots** (now game-tested, see docs/research/TEST_STATUS_INDEX.md). The calls that only Lua scripts had (`hod.set`, `hod.character`, `hod.grounded`, `hod.native_off`, `hod.motion_map`, `hod.mute_native_voice`, `hod.enemy_move`, `hod.enemy_kill`, `hod.enemy_shot`, `hod.enemy_sprite`, `hod.enemy_boss_start`, `hod.shot_move`, `hod.shot_place`, `hod.shot_end`, `hod.shot_mode`, `hod.shot_keep`, `hod.shot_sprite`, `hod.spawn_shot`) are now WebAssembly imports too, and WebAssembly scripts get the `think`, `dying` and `shot_think` events of their mod's own enemies and shots. `get_num` also reads a host character's fields, `shot_owner` gives a shot's owner and `decl_id` names which enemy or shot line a handler is for (`HODMOD_REFERENCE_FOR_AI.md` lists them). Players get it with the next release's proxy.
- **Mods with scripts: WebAssembly scripts can use the debug view and the ceiling push-out** (partly game-tested, see docs/research/TEST_STATUS_INDEX.md for what is left). `hod.key`, `hod.collision_boxes`, `hod.cells`, `hod.cell_runs`, `hod.cell_mask` and `hod.ceiling_push` were Lua-only; they are now WebAssembly imports with the same meaning, filling buffers the script passes (`HODMOD_REFERENCE_FOR_AI.md` lists them). A WebAssembly mod can now draw its own hitbox overlay. Players get it with the next release's proxy.
- **Several bosses in one level: Target tags and bosses that must all be beaten** (tested in the game). Each placed enemy now has two checkboxes in its settings: **Target tag** (the stage-start camera visits it with a Target tag, in list order) and **Must be beaten** (the stage clears, and the boss chest comes, only once every enemy so marked is beaten, in any order). A tag without Must be beaten is a decoy. Must be beaten without a tag is a secret boss: a level that uses the checkboxes shows Target tags only on the enemies tagged, none if nobody is. They work on stock bosses, copies, clones, enemies made from scratch and normal enemies. An enemy marked Must be beaten has to spawn in both solo and co-op: the level check shows an error, and installing refuses a level where it spawns in only one. Level settings has **More boss rooms**, which paints more rooms red on the pause map. It is part of **Enhanced Level Editor Features** (version 7), which a level using the checkboxes needs. Normal and Hard each keep their own checkboxes. The HoD proxy runs them as the engine kind `boss_rules` (new hub feature `boss-rules`). Research: the Legend of Fuma stage has one real boss (Ryukotsuki); its three generals are mini-bosses (docs/research/MULTI_BOSS.md).
- **Fixed Clones of Oxocutioner, Chimyriad and Decapiclops** (now game-tested, see docs/research/TEST_STATUS_INDEX.md). Use these outside the Fuma stage. The originals, and custom variants of them, wait forever for their partner bosses at the Fuma stage's own positions, so they never act. The Level Editor's Custom enemies dialog has a new **Fixed Clone** list with each of the three as a **boss** or a **mini-boss**. **Make and add** makes it in your enemy library once, builds its module on this PC and adds it to the level. A Fixed Clone waits for a player in its room and needs no partners. With other trio clones in the level, it fights alongside them and absorbs a beaten partner's head. As a boss, it plays the boss music when a player enters its room, and each one you place is marked "Target tag" and "Must be beaten", so with several of the trio as bosses the stage clears when the last of them is beaten, in any order (this needs Enhanced Level Editor Features). As a mini-boss, it takes no boss slot and never clears the stage. The level check's Fuma trio warning now names the Fixed Clone to use, and the Enemy Maker warns about a variant of one of the three.
- **Custom enemies in packages 9, 10 and 17-99** (not tried in the game yet). A level with custom enemies used to fit only packages 9, 10 and 17-20, so at most six such levels could be installed. It may now also go into 21-99. The Mod Loader and Play still try 20, 19, 18, 17, 10 and 9 first, because above package 20 the game keeps no kill count for an enemy: the Monster Compendium then always lists it as never defeated, without its name, stats or kill count. The enemy itself (stats, drops, AI) works the same. Packages 1-8 and 11-16 stay closed (their enemy numbers are the official DLC's). Enemies with short names (few letters after DLL_) fit fewer packages, as each package gets its own spelling of the name; the Mod Loader picks one that fits. Levels already installed keep their names.
- **Level check: Fuma trio warning.** Oxocutioner, Chimyriad and Decapiclops (stock or as variants) wait forever for partners at fixed points of the Fuma DLC stage (game memory read, 2026-12-03), so in any other level they stand still. The level check now warns for each one placed (Enemy Maker clones are not flagged) and suggests an Enemy Maker clone. Warning only; nothing is blocked.
- **Hitbox overlay** (a built-in game mod; not tried in the game yet): draws the game's attack hitboxes, hurtboxes, guard boxes and the level's collision (solid, one-way floors, ceilings and walls, half blocks, slopes, hazards, water, Level Editor shapes) over the stage in different colours, with a legend. Keys turn it on and off while the game window is in front: F8 everything, F5 hitboxes, F9 hurtboxes, F1 collision; its options change the keys, add a controller button (hold the left stick click for a second), choose whether it shows when a stage starts, and set the look: colour set (standard, high contrast, colour-blind friendly, pastel), line width and box fill (outline only, light, faint or strong fill). For mod makers, the HoD proxy gains a generic debug view (`hod.key`, `hod.collision_boxes`, `hod.cells`, `hod.cell_runs`, `hod.cell_mask`), a resource recipe `debug-font-art` (a white block and a small font for flat colour and text) and the behaviour data `{"computed": "options"}` (a mod's own chosen options).
- **Mod Loader: a Character Viewer** (the timing and boxes not compared with the game yet). The new **Characters** button opens a page that shows any of the 12 characters, or a custom character from an installed mod, state by state: stand, walk, backdash, jump, each attack, hurt, death and the rest, named as far as the research knows them. Pick a state to play its animation: play, pause, step a frame at a time, slow it down, and choose the game's frame rate (30, 60, 90, 120 or 144), which shows the keys a 30 fps game never draws. The hurt box and the attack box of every frame are drawn, each with its own switch. The character's voice bank and the player sound effects can be played, and a state plays its known voices as it starts; Mute turns them off. Lists of every motion and every animation show what the states don't. For a custom character the page reads the mod's motions file and its Lua script (script states, their motions, sounds and literal strike boxes; WASM: the states and motions only), on top of its host's states. Everything is read from your own game files when you open the page; nothing of the game is in the tools. This is the first step of a future Character Maker.
- **Mods with collision shapes: free heights (collision shapes v2; the Mod Loader side)** (needs a HoD proxy update that is not built yet; not tried in the game). A mod's collision shape may now have its top and bottom at any row, and more than one solid part in a column, as long as each column stays within 4 pixels of the cell's halves (other game code sees a column by halves). A level that uses such a shape needs a HoD proxy with "hodkinds 2"; without one the Mod Loader says to update the HoD proxy. Shapes made before keep working on today's proxy. Research: COLLISION_SHAPES.md section 7.
- **HoD proxy: collision shapes with free heights (collision shapes v2; the proxy side)** (not tried in the game yet). The HoD proxy now runs the free-height shapes the Mod Loader allows: it reads "kinds 2" files, builds each shape the same way the Mod Loader checks it (each column seen by halves, within 4 pixels), and carries "hodkinds 2", so the Mod Loader starts levels that use them.
- **Fixed: standing on a collision shape whose top is not at the cell's top or middle** (found in the game test, the fix now game-tested, see docs/research/TEST_STATUS_INDEX.md). A player stood 4 pixels too high on a floor whose top is at row 4 of its cell, and sank about 4 pixels into one whose top is at row 5. The Mod Loader and the HoD proxy now give the rest of the game's code air above such a shape's top and ground from its top row down.
- **Mods with scripts (Dana's (danacrysalis) question about equipment that changes moves): a script can change the air jumps, the backdash and the dive kick** (not tried in the game yet). Three new modifiers, for example while an item is worn: `hod.modifier{stat = "air_jumps"}` starts from the character's own number of air jumps (one) and can raise it to three or take it away (the 12 base-game characters; a character mod's own character keeps using `move.air_jumps_max`); `stat = "backdash"` makes the backdash faster and longer or slower and shorter, in percent; `stat = "kick"` changes the dive kick's speed, in percent, keeping its angle. Jump height was already possible with `stat = "jump"`.
- **Mods with scripts: a script can let a character dive kick, or stop it, and give a backdash in the air** (not tried in the game yet). Ten of the 12 characters already dive kick (after the double jump, hold Down and press Jump); Charlotte and Yoko have the kick in their code, switched off. `hod.modifier{stat = "can_kick", add = 1}` switches it on for that player (without kick frames, the Charlotte jump kick mod's or a sprite of your own, the dive moves but doesn't hit) and `scale = 0` switches it off for anyone. `stat = "air_backdash"` gives backdashes in the air, one per `add = 1`, up to three, given back on landing: the same push back as the ground backdash, while the character keeps its jump animation. Both for the 12 base-game characters.
- **Mods with scripts: equipment can tint the wearer, and a silly example item** (now game-tested, see docs/research/TEST_STATUS_INDEX.md). A script's `hod.body_override` takes a new `tint`: one colour, or up to 8 that the body pulses through (a glow, a rainbow), drawn by the game over its own colours, with no call per frame. The behaviour spec has a new "Equipment effects" table of what custom equipment can already do (stats, moves, damage and resistances, elements, on-hit effects, looks, sounds). New example: `examples/silly_soma_item`, the Prismatic Plodders, boots for Soma sold for 1 gold that halve his jump height, lower every stat by 1 and make him pulse in rainbow colours (not a Mod Loader default; needs a HoD proxy newer than 0.6.1).
- **Mod Loader: a new built-in mod, "Yoko: the jump kick every character has"** (partly game-tested, see docs/research/TEST_STATUS_INDEX.md for what is left). Like Charlotte's jump kick mod: Yoko's code has the same dive kick as the other characters, switched off. The mod switches it on and gives it frames of her own (her spell-cast lunge, one leg thrust out, with a kick hitbox), made from your copy of her sprite. In the air after a double jump, hold Down and press Jump. Needs the Yoko Belnades DLC and the HoD proxy. Mods can now change an official DLC's sprite this way (from the player's own copy, never a carried file).
- **Enemy Maker: an enemy made from scratch can be the stage's boss** (now game-tested, see docs/research/TEST_STATUS_INDEX.md). The "Counts as the stage's boss" box now shows for enemies made from scratch too. Built into its module: the first one the stage creates gets the boss intro and boss HP, its boss music starts when a player walks into its room, and beating it clears the stage (the boss chest appears). Others placed in the same stage play their boss music but don't clear it. Build the enemy again after changing the box; a level whose setting differs from its build is refused when it is packed (Play or Install). The level check counts it among the stage's bosses (boss chest, first-boss rules).
- **Mods with scripts: pure functions (`behaviour.pure`)** (now game-tested, see docs/research/TEST_STATUS_INDEX.md). A WebAssembly script may name exports as pure functions: numbers in, numbers out, no `hod.*` calls and no state, so the answer is the same on every PC. The first kind, `damage_formula`, gets the amount, element bits and status bits of every hit a player takes (after the damage rules, before the `hurt` handlers) and answers the new amount; it runs on any game thread with no lock, from a pool of 16 copies of the script. A call that traps or runs too long answers the entry's `default` and turns the mod off for the start, with a log line. Where the tools compile WASM, the pool runs compiled too (the next release's `hodwasmprep` is needed for that). `hodtools check` refuses an export that calls `hod.*`, writes globals or grows memory (`WASM_LOADTIME_COMPILE.md` section 14).
- **Mods with scripts: a second pure-function kind, `stat_curve`** (not tried in the game yet). HoD has no character levels, so the curve takes the game's own total: `(stat, total) -> new total` for a player's STR, INT, DEF, LCK and weapon ATK. The tools call it once at load for every whole total from 0 to 1023 and keep the answers as a table. Each time the game reads one of those stats, the total goes through the table (between two whole totals the answer is interpolated), then through the modifiers. This allows curves that modifiers can't make, such as diminishing returns. `cell_height`, `hit_filter` and `shot_path` still aren't available; `WASM_LOADTIME_COMPILE.md` section 15 gives each one's reason and `shot_path`'s final form (two calls, one per axis).
- **Mods with scripts: a third pure-function kind, `shot_path`** (not tried in the game yet). A mod's declared shot can follow a path its WebAssembly function draws: the shot's `"path": {"pure": <id>, "args": [p0, p1, p2]}` names a `shot_path` function `(t, p0, p1, p2, axis) -> offset`. Each frame, after the shot's own update, the HoD proxy calls it once for x and once for y with the shot's age in seconds, and places the shot at where it started plus that offset (x is mirrored for a shot that starts moving left). If the function fails, the shot keeps moving on its own (or, with a number default, uses that offset). The first game try crashed: the HoD proxy wrote the path into the wrong part of the shot. That is fixed but not retried yet. `WASM_LOADTIME_COMPILE.md` section 16.
- **Mods with scripts and collision shapes: a fourth pure-function kind, `cell_height`** (not tried in the game yet). A collision shape can now be made by the mod's own WebAssembly function: a `collision_shapes` entry with `"height": "<pure id>"` (instead of `rects` or `mask`) names a `cell_height` function `(x) -> top row`, called at the start for the 16 columns; each column's body runs from that row to the bottom (16: empty). The same free-height rules as drawn shapes apply. A body those rules refuse, or a function that fails, makes that shape act like its plain game code, with a line in the log. Needs the updated HoD proxy (it says "hodkinds 3"; the Mod Loader refuses the start on an older one). The Level Editor can't run the function, so it shows such a shape as a hatched cell named "(made by <id>)". `WASM_LOADTIME_COMPILE.md` section 17.
- **Mods with scripts: the fifth and last pure-function kind, `hit_filter`** (not tried in the game yet). A mod can take hits away: `hit_filter (attacker, target, how) -> 1 keep / 0 no hit` is called at the start for every input and kept as a table. Attacker and target are the kind of object on each side (0 none, such as a candle or a stage hazard; 1 a stage object; 2 a player; 3 an enemy; 4 a player's sub-weapon; 5 an enemy shot; 6 a player's main weapon (Simon's whip; other characters' weapons not checked yet); 7 anything else); `how` is 0 when the attacker's hit box is an attack and 1 when it is plain contact (an enemy's body, but also the main weapon and some shots). After the game finds a hit, the HoD proxy looks the three numbers up, and when an active mod's table says 0 the hit doesn't happen. It never adds a hit, and body pushing is never filtered. For example, `(5, 2) -> 0` makes the players immune to enemy shots. Which numbers the game uses was worked out from a census run in the game on 2026-12-03 (a shield guard was not seen yet). `WASM_LOADTIME_COMPILE.md` section 18.
- **Mods with scripts: a WebAssembly script can stay off the compiled tier** (now game-tested, see docs/research/TEST_STATUS_INDEX.md). A `behaviour.scripts` entry with `"wasm"` may say `"compile": "never"` (default `"auto"`): the Mod Loader then doesn't compile it at Start, and the HoD proxy keeps it on wasm3, the interpreter, even if an older compiled copy is in the cache (its log says "compile never"). Useful for a script that mostly calls `hod.*`, which runs a little slower compiled. `hodtools check` refuses any other value, or the key on a Lua script. Pure functions on the compiled tier (plan step C4) wait for the pure-function pool, which isn't built yet (`WASM_LOADTIME_COMPILE.md` section 13).
- **Mods with scripts (Dana's (danacrysalis) request for her Rusty character mod): a sub-weapon can be a script** (not tried in the game yet). A new script event, `cast_fire`, comes when a sub-weapon (or any skill) that a script handles reaches the frame where the game would have made its object, with that place and facing, so a script can throw its own object at the right moment from the right spot (and nothing comes when the throw is cut short). `hod.claim_skill` now takes a skill kind's name (`"subweapon"`) as the other skill calls do. A worked example, `examples/lua/thrown_subweapon/`, throws a spinning star from Rusty's PC-98 art as a script and shows how each of Rusty's four sub-weapons maps onto script calls. Needs a HoD proxy after 0.6.1.
- **Level Editor: music zones change the music where a player walks in** (the user's request; not tried in the game yet). A new Music zones layer (key 9) lets you draw rectangles on the map, each with a track: any stage or boss music, a music pack's track or your own imported music. When a player walks into a zone, the music fades to its track; if that track is already playing, nothing happens. Walking out keeps the music, a boss's music still starts as usual, and where zones overlap the one lower in the list counts. Zones move and resize by dragging, have undo and a lock, and the level check warns about a missing track or a zone past the level's edge. Install, Play and exported chapters carry them; the tracks they use are packed with the level. A chapter with zones needs the new built-in game mod **Music zones** (the Mod Loader turns it on with the chapter; Play turns it on for the run). Online, each player hears the zone they walked into. Needs the HoD proxy that comes with these tools: its scripts can now switch the music (`hod.music`, `hod.music_now`, `hod.stage`; see the behaviour API spec).
- **Mod Loader (By Dana (danacrysalis), her request for her Rusty character mod): mods can take art and sound from your own Rusty (PC-98) hard-disk image** (not tried in the game yet). A mod's resources block can name a PC-98 hard-disk image (`.hdi` or `.nhd`, or a `.zip` holding one): the Mod Loader reads its MS-DOS (FAT12/FAT16) partition and takes the files the mod names, each checked by its sha256; the Japanese release and the English patch (46 OkuMen) are told apart by their files and each one's game folder. `rom-sprite` gains a `pc98-tbl` source (Rusty's `.TBL`/`.DAT` sprite sheets with a stage's `.RGB` palette) and `rom-sound` the `pc98-voice` and `pc98-pps` sources (her 4-bit 16 kHz voices and PPS effects), so a mod ships no Rusty data. Sprites can be scaled (the PC-98's pixels are 1.2 times taller than wide): the default corrects that aspect; a mod can also keep the raw pixels, stand Rusty as tall as Alucard, Shanoa, Richter or Yoko, or give a height or free factors. Rusty's frames and her whip can be placed where her game places them (`"origin": "game"`: read from the game's own program on your disk; enemies, items and bosses at the game's own draw point), `tools/pc98_anim.py` prints the game's tables (her frames' places, the whip, hurt and special moves, each stage's enemy scripts with their parts and timing) to build animations from; her motions' frames are listed in the format doc, and a mod can find a file anywhere on the disk by its name (`"folder": "*"`), without knowing the folder. The formats are written up in docs/research/PC98_RUSTY_FORMATS.md.
- **Mods with scripts (By Dana (danacrysalis), her request for Order of Ecclesia's Cubus): scripts can make solid terrain** (not tried in the game yet). A behaviour script can make 16x16 stage cells solid for a while (`hod.solid_box`, `hod.solid_clear`, and `hod.cell` to read a cell; Lua and WebAssembly): players, enemies and items stand on them, bump into them and land on them like stage floor, through the game's own terrain layer. Only empty cells are filled, so real terrain is never weakened, and cells go by themselves when their time is up, their owner (a shot, an enemy, a player) goes, the stage ends or the mod is turned off. 64 cells per mod. A test script (`proof-solid-cells`) drops blocks that stack and crumble; Cubus itself comes with Dana's Glyphs update.
- **Nathan (By Dana (danacrysalis), ported with permission): Card Swap is back in his Y slot** (not tried in the game yet). The built-in nathan mod (version 9) gives the host Nathan's package a second weapon row, Card Swap (weapon 0x96, item 0xC9), next to the Hunter Whip, and a new seat starts with it in word 1, as the compiled Nathan did. Y stays his script's (the item only fills the slot). A seat that already played him gets it once at Start (owned and equipped in Y, when the slot is empty and he doesn't own it yet). Dana's request. A host character's weapon table can now carry such slot-only items ("utility" rows).
- **Character mods: Julius can be a character host (`host:julius`)** (Dana's request for her Rusty character mod; not tried in the game yet). A character mod can now run on a copy of Julius Belmont's player program (needs his DLC), so it keeps Julius's own whip moves: the up and diagonal whips, holding the whip out and the Magnes swing, plus his two special moves. Scripts get 11 states of their own. The game's HoD proxy still has to learn the new host before it runs in the game.
- **The HoD proxy knows the Julius host (`host:julius`)** (not tried in the game yet). Its development build now runs character mods on Julius: his state constructor, hurt check, no-floor check and start-motion function are checked by fingerprint in each copy before a mod's character runs, as for the other five hosts. Players get it with the next release's proxy.
- **Character mods: Jonathan can be a character host (`host:jonathan`)** (now game-tested, see docs/research/TEST_STATUS_INDEX.md). A character mod can now run on a copy of Jonathan Morris's player program from the base game, so it keeps Jonathan's own moves: the whip and holding it out, his sub-weapons, his four special moves and his MP skill on the 0x100 button. Scripts get 9 states of their own. The game's HoD proxy still has to learn the new host before it runs in the game.
- **Character mods: Richter can be a character host (`host:richter`)** (now game-tested, see docs/research/TEST_STATUS_INDEX.md). A character mod can now run on a copy of Richter Belmont's player program (needs his DLC), so it keeps Richter's own moves: the whip and holding it out, the item crash, his air move on the backdash button, his jump-button move from his landing state 10 and his two special moves. Scripts get 10 states of their own (43-52). A mod can turn off his sub-weapon, second attack, whip, item crash, backdash button and the unnamed action one by one. The HoD proxy still has to learn the template before it runs in the game. For testing there is the charhost-richter13 test character (`make_test_character.py --template richter`).
- **Mod making (Dana's (danacrysalis) request): chest recipes can take items out** (not tried in the game yet). The `chest-items` recipe gets `remove`: a list of `[category, index]` entries taken out of every chest it matches, the game's own entries or another mod's (Dana's Lapiste and Pneuma out of the Chapter 5 and 6 gold chests). It stacks with other mods' chest recipes in any order, and `add` may now be left out.
- **Mod making (Dana's (danacrysalis) request): an added item can be kept at or under an index** (proven offline by `test_itemslots`; the game shows only the item's index: docs/research/TEST_STATUS_INDEX.md). An `item_slots` entry may name `max_index`: the Mod Loader never numbers it higher, numbers such items before the others, and moves one registered higher before (with a note). Shanoa's weapon gate takes weapons up to 163, so Dana's Arcus, Ascia and Scutum can name `"max_index": 163` and never break silently. With nothing free up to it, the mod can't be on and says why.
- **Mod making (Dana's (danacrysalis) request): `hodtools check` and `hodtools build-hashes`.** Run on a `.hodmod` from a terminal, `check` reads it as the Mod Loader does, loads its Lua scripts and checks it on your game, listing every hash that differs from what its recipes make; `build-hashes` writes the mod again with the real hashes, so a mod made outside the tools no longer lists as "potential" for zero hashes. Resource recipes need the mod's files taken in the Mod Loader first.
- **Mod Loader (Dana's (danacrysalis) request): Lua scripts are checked when a mod is added.** Each script is loaded (not run) by the behaviour engine's own Lua 5.4.9, so a script the game wouldn't load (a syntax error, more than 200 locals in one function such as a script's main chunk, `<close>`, nesting too deep) is refused at Add with Lua's message, instead of failing at the game's start. The check is a small program built from the engine's Lua sources (`tools/bin/luacheck/hodluac.exe`).
- **Character mods: Alucard can be a character host (`host:alucard`)** (now game-tested, see docs/research/TEST_STATUS_INDEX.md). A character mod can now run on a copy of Alucard's player program from the base game, so it keeps Alucard's own moves: sword and shield swings with either hand, the shield guard, his dark magic spells, his sword command moves and the mist (the RB button, costs MP). Scripts get 13 states of their own. His sword's art is copied into the mod's package under the name the game asks a seat for. The game's HoD proxy still has to learn the new host before it runs in the game.
- **Character mods: Yoko can be a character host (`host:yoko`)** (now game-tested, see docs/research/TEST_STATUS_INDEX.md). A character mod can now run on a copy of Yoko Belnades's player program (needs her DLC), so it keeps Yoko's own staff swings and spell casting: her three spells (the sub-weapon button plus a direction) open to the mod's character, and the staff is drawn from her body art, so no weapon art is needed. Scripts get 16 states of their own (37-52), the most of any host. Her body name has less room, so a Yoko host's files use the short `ch13/p_ch13` folder names, as a Soma host's do. A Yoko host has no command moves. The template's equipment tables now take `spiritset` (her spells). Test character: `make_test_character.py --template yoko` (`charhost-yoko13`). The HoD proxy still needs its Yoko line before a game can run it.
- **Character mods: Axe Armor can be a character host (`host:axearmor`)** (partly game-tested, see docs/research/TEST_STATUS_INDEX.md for what is left). A character mod can now run on a copy of the base game's hidden Axe Armor player program, so it keeps his own body and moves: his weapon swing and his axe throw (the sub-weapon button). Scripts get 16 states of their own (37-52). Axe Armor has no voice and no equipment of his own: a character on this host is silent and brings its own weapon and sub-weapon rows if it wants them. Test character: `make_test_character.py --template axearmor` (`charhost-axearmor13`, which has no weapon). The HoD proxy still needs its Axe Armor line before a game can run it.
- **Character mods: Getsu Fuma can be a character host (`host:fuma`)** (now game-tested, see docs/research/TEST_STATUS_INDEX.md). A character mod can now run on a copy of Getsu Fuma's player program (needs his DLC), so it keeps Getsu's own sword swings, the wave his sword fires and his three sub-weapons. The character's own copy of Getsu's sword keeps the wave (the host build writes the copy's weapon index into his program). Scripts get 16 states of their own (37-52). Getsu has no command moves and no voice, so a Getsu host has neither. Test character: `make_test_character.py --template fuma` (`charhost-fuma13`). The HoD proxy still needs its Getsu line before a game can run it.
- **The HoD proxy knows six more hosts: Jonathan, Richter, Alucard, Yoko, Axe Armor and Getsu Fuma** (partly game-tested, see docs/research/TEST_STATUS_INDEX.md for what is left). Its development build now runs character mods on each of them (`host:jonathan`, `host:richter`, `host:alucard`, `host:yoko`, `host:axearmor`, `host:fuma`): each copy's state constructor, hurt check, no-floor check and start-motion function are checked by fingerprint before a mod's character runs, as for the first six hosts. Players get it with the next release's proxy.
- **Mods with scripts (Dana's (danacrysalis) requests for her Nathan): an attack can be cancelled, a hurt names the player behind it, and scripts can read the camera** (not tried in the game yet). An `attack` handler may answer `{cancel = true}`: the hit does nothing (before, `cancel` was ignored). The `hurt` event gets a sixth argument, the player behind the hit (also for a native sub-weapon's or a whip's hit), so a script can cancel its own player's sub-weapon damage. `hod.camera()` gives this machine's view as x0, y0, x1, y1 in stage pixels (WebAssembly: `camera`). Holding an attack on another player's screen online is designed, not built yet.
- **Character mods (Dana's (danacrysalis) request for her Nathan): a held attack keeps going on the other players' screens online** (not tried in the game yet). A character's `held` rule (an attack kept while its button is held, such as a whip spin) worked only on the holder's own screen: the copy of that player on the other machines has no buttons, so its spin ended there. Now the holder's game tells the other machines while the button is held (every half second) and when it is let go, and their copies keep the attack going for that long. If that word stops coming (a lost message, the player gone), a copy stops the attack after one second, so it never spins forever. Any host character with `held` rules gets this; scripts need no change. Players get it with the next release's proxy; both machines need it.

### Changed

- **Enemy AI reference: `walls off` says a walker falls out of the level.** With its walls off an enemy passes through floors too, so with gravity on it falls through the floor and out of the level (game test 163: Glasya Labolas, Malachi, the Merman and the Cave Troll did). The `walls` row in the guide's script reference now says so and that `gravity off` keeps it at its height.
- **The HoD proxy checks the game's own code, not how your PC compiled it** (now game-tested, see docs/research/TEST_STATUS_INDEX.md). HarmonyRecomp's setup compiles the game on each PC, so the proxy's check of the compiled functions it hooks warned on many correct v0.6.0 installs. It now says that in one information line at the start and, at the first call of a hooked function (the game is loaded by then), compares each hooked function's original game code with v0.6.0's (title update 2). It warns only when that code really differs (another game version): "features: warning: <feature>: sub_X: the game's own code is not HarmonyRecomp v0.6.0's with title update 2 (another game version?): hooked anyway"; otherwise one line says all of them match. The Mod Loader shows such a warning with the mod, as before.
- **Mod Loader: Dana's five mods no longer come with the tools** (the user's decision, 2026-12-02). Nathan, the CotM enemies, Glyphs, Shield Rod and Familiars (ported from Dana's (danacrysalis) CVHDmods) are not in the package any more: Dana releases them herself at https://github.com/DanaCrysalis/CVHDmods, and fixes we find go to her as pull requests. Add her release file in the Mod Loader's Game mods. It keeps working as before: same id and uuid, so your settings, item numbers and save data stay, and it keeps the rights the version these tools last shipped had (never more: no compiled code, no other code changes). A copy an older tools version left in the tools' mods folder is still used. Until you add it again, the files the Mod Loader took from your games for it are cleared, and taken again after you add it. The Charlotte triple jump (our own code) still comes with the tools.
- **Mods can hold up to 256 files (was 64)** (now proven offline, see docs/research/TEST_STATUS_INDEX.md). A character mod with a full body needs more than 64: Alucard's body alone is 63 files (61 pages, its palette and the body). The size limits stay as they were (64 MB file, 128 MB unpacked), and the error now names both limits.
- **Glyphs (By Dana (danacrysalis), ported with permission): Shanoa's weapon glyph range reaches weapon 163** (not tried in the game yet). The built-in glyphs mod (version 9) raises the bound her code uses to tell weapon glyphs from
  other weapons, from 138 to 163, by changing five bytes of her program code while the game runs (the older PC build; nothing on disk). Alone it changes nothing in play, since no weapon in 139-163 is Shanoa's; it lets a later glyphs
  update bring Dana's Arcus, Ascia and Scutum (weapons 161-163) through the Mod Loader's Add.
- Mod Loader: an update of a built-in mod that changes the game's program code may make only the code changes the built-in version makes, never others (before, the right to change code at all was enough).

- **Guide and changelog PDFs brought up to date.** The HoD Level Editor Guide now says that Dana's five mods are no longer part of the tools (add Dana's own release with Add), that Add checks a mod's Lua scripts, that a mod can hold 256 files, which twelve characters a character mod can be built on, `hodtools check` / `build-hashes`, and how the HoD proxy now checks the game's own code. New `tools/make_changelog_pdfs.py` makes `docs/HoD Editor Changelog.pdf` (latest release plus Unreleased) and `docs/HoD Editor Changelog - All Versions.pdf` from this file.

### Fixed

- **Enemy Maker clones with their own Gravity use less game time** (not measured in the game yet). Each enemy's gravity step checked the game's memory with about ten slow Windows calls per frame; it now makes a few. Rebuild clone modules to get it (the Enemy Maker flags them).
- **Mods with scripts: the backdash in the air (`stat = "air_backdash"`) now works while falling** (found in a game test: it never fired; the fix is not tried in the game yet). It only counted a press while the player was still rising, which is a very short window, so in practice it never happened. It now works for the whole jump, but not in the middle of a dive kick.
- **Enemy Maker: clones of Oxocutioner, Chimyriad and Decapiclops now fight anywhere, alone or together** (now game-tested, see docs/research/TEST_STATUS_INDEX.md). Their own code looks for its two partner bosses only at fixed points of the Fuma DLC stage, and anywhere else it waits for them forever. A clone with "Its base's own AI" (or "plus mine") now finds its partners anywhere in the level, stock ones or clones under any name. With none, it fights alone after 3 seconds. Everything else is the enemy's own code: the souls and pillars, absorbing a beaten partner's head, the sweep, the upside-down flip and every shot. Clones made before need their modules built again (the Enemy Maker asks).
- **Mods with scripts: a faster dive kick (`stat = "kick"`) now stays fast for the whole kick** (found in a game test; the fix is now game-tested, see docs/research/TEST_STATUS_INDEX.md). The game holds every fall to a top speed, so a kick sped up past it kept its speed for one frame only. The HoD proxy now puts the kick's own speed back each frame until the kick ends; the game's top speed for other falls is unchanged.
- **Mods with scripts: the `air_jumps`, `can_kick` and `air_backdash` modifiers now work for Soma, Charlotte, Shanoa, Jonathan, Alucard and Axe Armor** (found in a game test: Soma got no extra air jump; the fix is not tried in the game yet). The game runs these six characters with the title update's changes, where their code sits at other places, so the HoD proxy did not recognise them as base-game characters and quietly left their players out. It now knows both versions, and its log says once per character which one it found, or that it found none.
- **Mod Loader and HoD proxy: no more "your game is not HarmonyRecomp v0.6.0" for players who installed v0.6.0 with HarmonyRecomp's setup** (a player's report; not tried in the game yet). HarmonyRecomp's setup compiles the game on each player's PC with that PC's compiler libraries, so parts of the program come out different from the copy these tools were checked on, even though the game is the same. The HoD proxy still hooks them, and now says so in one summary line in hodproxy.log; the Mod Loader no longer tells these players to reinstall v0.6.0 and asks for hodproxy.log only if a mod misbehaves.
- **Mod Loader: a mod's details say which of its sprites have no art without your own ROM** (a player's report; not tried in the game yet). Glyphs' Arma Custos has art only from your own Order of Ecclesia ROM: without it the glyph works but nothing is drawn. Its details now say so next to the ROM setting.
- **Mods with scripts: art that loads late in a busy stage now still shows up** (not tried in the game yet). The HoD proxy looked for a script sprite (`hod.sprite`) for only about 4 seconds after a stage started, then stopped for the rest of the stage, without a word in the log. In a busy stage (Dana's tester saw it in Chapter 6) the art could still be loading then, so a cast ran without its picture. It now keeps looking every 5 seconds for the whole stage. `hodproxy.log` says once when a sprite is late, with what the game holds for it, and again when it turns up.
- **Character mods: a character host's weapon can use the mod's own weapon sprites** (now game-tested, see docs/research/TEST_STATUS_INDEX.md). Before, a character mod on a host always swung the host character's own weapon picture and hit area (Simon's whip on the Simon host), even when the mod's body art draws its own weapon. A host weapon row can now name its own sprite ids (`sprites`); the mod's package then carries those sprites itself and the host's weapon art is not copied. Found through a player's report on the built-in Nathan (since 0.6.0 he swings Simon (8-bit)'s whip: two whips, a short hit area); the Nathan side of the fix goes to Dana's Nathan.

## 0.6.1-SUPERALPHA (2026-12-02)

### Added
- **The package carries the modding docs and the WebAssembly examples.** Beside the .hodmod reference and the build
  guide, `docs\research\` now has the behaviour API spec, the ROM art recipes, the character host design, the item
  slots spec and the chest pools notes, at the paths the reference names. `examples\wasm\` has the two WebAssembly
  behaviour mods (Refectio and the speed test): built .hodmod files to add as they are, plus their C sources.
- **Mod Loader: Add takes an update of a mod that comes with the tools** (Dana's request). A newer version of a
  built-in mod (same uuid and id, higher version) can be added like any mod: it is used in the built-in's place, keeps
  its settings, save data and item numbers, and stays in the Mod Loader's own folder, so a tools update doesn't
  overwrite it; a tools update shipping the same or a newer version takes over again. The mod's line shows "built-in
  v7, update v8 added", and its right-click menu removes the update. An update can't do anything built-in-only the
  shipped version doesn't (no compiled mod code comes back through one). The tools now know their own mods by
  uuid, id and version (`mods/shipped.json`), so a file copied over a shipped mod gets the same rules instead of the
  built-in's powers.

### Fixed
- **Mod Loader: code writes into a character's module find every function** (fixes Dana's report). About a third of
  a player module's functions (leaf functions, without unwind data) were refused as "not found in its library", so
  `host-module-func` writes there never went in: Shanoa's weapon-glyph writes in dllShanoa among them. All 12 player
  modules were checked on both HarmonyRecomp v0.6.0 builds, and a new test resolves every mapped function each run.
- Docs: the .hodmod reference now lists the player, enemy and shot fields, the `hod.draw` options and what the
  `attack` and `cast` answers take, and three rules mod makers hit: item_slots row offsets start at 4, names in a mod
  are lower-case letters, digits and `-`, and rom-sprite pack pages keep x flips only. The build guide no longer says
  there is no generic converter.

## 0.6.0-SUPERALPHA (2026-12-01)

### Added
- Mod format: a behaviour data file may be `{"computed": "package-text"}` in a mod with one package. The Mod Loader
  writes `{"package": n, "text_bank": ...}` for it at each start, so a script can name texts in its package's banks.
  A `menu_icons` row's `characters` may name one of the mod's own characters by reference
  (`{"character": "<uuid>", "as": "id"}`), resolved to its seat at each start.
- Examples: `examples/wasm/` has two WebAssembly behaviour mods with their C source, a prebuilt `main.wasm` and a
  ready `.hodmod` each (Refectio, a glyph with its own item slot; the B5 benchmark), a packer (`pack_hodmod.py`, the
  Mod Loader's own checks) and a README on building and installing WASM mods.
- Mod Loader: WASM behaviour scripts are compiled for the HoD proxy's faster tier at Start (hodwasmprep + wamrc, the
  WASM C3 step): a cache in the tools' own `loader_data\aotcache` (no work when nothing changed, a tampered file is
  compiled again, 30-day pruning); a script that can't be compiled runs as before, with a note. A `.hodmod` holding
  `.aot`, `.o`, `.dll` or `.exe` files is refused (game modules are made on the player's PC). In-game benchmark B5:
  8.5x (math) and 15.6x (array) over wasm3.
- Package: the compiled WASM tier ships. The HoD proxy (`tools\bin\hodproxy\dxgi.dll`) now has WAMR 2.4.6's AOT
  runtime, and `tools\bin\wamr` holds `wamrc.exe` (WAMR's compiler, built with LLVM 20) and `hodwasmprep.exe` with
  their license files (about 23 MB more in the zip). Without that folder, or with a broken tool, WASM mods run on
  wasm3 as before, with a note at Start. (Build side: WAMR's runtime files are vendored in
  `tools/hodproxy/behaviour/wamr/src`, `build_wamrc.cmd` builds wamrc without this PC's paths, `build_exe.py`
  fills `tools/bin/wamr` and `make_package.py` refuses a package without it.)
- Behaviour mods: `hod.body_override` takes `palette_of` (another loaded game resource's palette table, e.g. "p_wpf0")
  for the body frames its `frame_map` names, at row `palette` (row 0 when left out); until that resource is loaded
  those draws show the game's own frame and palette. WASM `body_override_palette`. Host Nathan's Pluto + Black Dog
  Skeleton body frames use it, as the compiled Nathan's.
- Behaviour mods: `hod.draw` / `hod.draw_quads` take `palette` (a palette row 0-255) and `palette_of` (the palette
  table of another loaded game resource, e.g. the invisible weapon "p_wpf0", as the compiled Nathan's DSS effects);
  WASM `draw_palette` / `draw_quads_palette`. Host Nathan's DSS effect frames and shadow echo can use them.
- HoD proxy (dev/test): `HOD_BH_TIMING=<N>` times each behaviour handler's own CPU per runtime tier (Lua, wasm3, the
  AOT tier) and logs a `<mod>: timing:` line every N stage frames, for the in-game B5 number at the 60 fps cap;
  `stage_bench.py --timing N` sets it and `timing_report.py` turns two runs' logs into the AOT-over-wasm3 speed-up.
- Behaviour mods: a data file may be `{"computed": "<feature id>"}`, that feature's settings the Mod Loader works out
  at each start. The host Nathan's `dss-text` now uses `{"computed": "package-text"}` (his package's number and
  its text banks), for his Attribute cards' descriptions.
- Behaviour mods (HoD proxy, for host Nathan's DSS step 4): `p.weapon_atk` (the weapon's ATK without STR's share, the
  magic power's base), `hod.drain_hp(p, hp)` (lowers HP, never below 1, no hurt) and `hod.clear_enemy_shots(p, radius
  [, dx, dy])` (ends enemy shots near the player); Lua and WASM.
- Behaviour mods (HoD proxy, for host Nathan's DSS): the `mastery` event is now sent (sub-weapon, glyph, spirit and
  beast mastery awards to this machine's player; the answer replaces the points); the `attack` event takes
  `scale = n` (the hit's damage x n, floored, at least 1); modifiers take `at_least` / `at_most` (also
  `hod.set_modifier`, WASM `modifier_limits`); `input`, `attack`, `hurt` and `mastery` take the `character` filter.
- Save backups before every start: the Mod Loader's Start and the level editor's Play copy every profile's saves (and the mod save data next to them) to loader_data\save_backups, keeping the last 10 (Settings → Save backups; backups made for a reason are not counted). Play now puts the save back exactly as it was once the game closes, also at the next Play, editor start or Mod Loader Start if the editor closed mid-Play.
- WebAssembly mods' compiled tier, dev only (not in the release proxy; plan step C2): WAMR's AOT runtime in a dev proxy
  build, used only when HOD_WASM_AOT_DIR names a folder of compiled modules; wasm3 stays the default and the fallback.
  Offline the compute benchmark runs 9-18x faster; the in-game benchmark decides whether it ships.
- Nathan on the character host (now the shipped Nathan, nathan.hodmod version 7; not tried in the game yet): his DSS card magic, part
  one, as a Lua script: turning a pair on and off with RB, its MP cost and upkeep, the whip's poses, hit box and
  element, the stat boosts, the damage defences and Pluto + Manticore's half sub-weapon cost. Shots, summons, the DSS
  drawing, Card Swap, the menus and online play come next.
- HoD proxy (for Nathan's Dual Set-up System on the character host; not tried in the game yet): behaviour scripts can
  pick which animation of a host character's weapon plays for its attack, picture and hit boxes together
  (`hod.weapon_clip`), hold a player in place for a while (`hod.anchor`), change an item's description and its menu
  footer numbers (`hod.item_text`, `hod.menu_footer`), and block chosen buttons for a number of input reads
  (`hod.input.suppress`), all also from WebAssembly.
- HoD proxy (for Nathan's Martial Arts page on the character host; not tried in the game yet): behaviour scripts can
  set the input row shown for a Martial Art on the pause menu's Martial Arts page (`hod.menu_text("martial.11",
  "345{attack}")`, also from WebAssembly), with the attack button's own glyph, and react when that page is shown (the
  `menu` event's new "martial" screen).
- HoD proxy (for Nathan's Pluto shadow echo on the character host; not tried in the game yet): behaviour scripts can ask
  where a player was and how its body was drawn a few updates ago (`hod.body_history(p, n)`, up to 47 back, also
  from WebAssembly), for trailing echo effects.
- HoD proxy (for Nathan's Uranus+Unicorn on the character host; not tried in the game yet): a behaviour script's attack
  area can heal the other players instead of hurting enemies (`hod.strike` with a negative power and `team = "ally"`,
  also from WebAssembly), the way the game's own healing attacks do. Enemies take nothing from it.
- HoD proxy (for Nathan's Card Swap on the character host; not tried in the game yet): behaviour scripts can equip an item
  for this machine's player (`hod.equip(p, slot, item)`, also from WebAssembly). It goes through the game's own
  equip path, so only items the player owns and may use in that slot are equipped, and the loadout is kept like a
  change made in the equipment menu.
- HoD proxy (for Nathan's Dual Set-up System on the character host; not tried in the game yet): behaviour scripts can
  change a player's natural MP regeneration (`hod.modifier{stat = "mp_regen"}`), make a host character's native
  motions play other animations (`hod.motion_map`), and read this machine's play time of the player's character
  (`p.playtime`). The MP gain source that was called "regen" is really the curse status's MP drain: it is now
  "curse", and "regen" is refused with that reason.
- HoD proxy (not tried in the game yet): a behaviour mod's body frame remap (`hod.body_override{frame_map}`) can now
  use any frame of that body, checked against the body's own frame count as the game checks it, instead of only
  frames the game had already drawn on it that stage. An empty frame (one the game never draws) is still refused.
- **Characters can now be built on Maria Renard** (now game-tested, see docs/research/TEST_STATUS_INDEX.md). Maria (her DLC, package 12) is a third
  character host next to Simon and Soma: a mod's character with `"host": "maria"` plays on a copy of Maria's own
  module made on your PC, with her walk, jump, shots, sub-weapon throw and beast summon, her armour and beasts opened
  to its seat, and 14 states its scripts can fill. A Maria test character (`make_test_character.py --template maria`)
  checks it. The HoD proxy still needs a small update before the game runs it.
- **Characters can now be built on Charlotte Aulin** (not tried in the game yet). Charlotte (the base game) is
  another character host: a mod's character with `"host": "charlotte"` plays on a copy of her own module made on your
  PC. It keeps her walk, jump, book, spells and spell charge, her armour, book and spells are opened to its seat, and
  13 states its scripts can fill. Its body sprite loads from the mod's own package, and new `spell` and
  `spell_charge` groups turn her spell button and her spell charge off. Character host templates can now use a
  record further into a character file that holds several characters (Charlotte's in the base game's), and list
  spell and glyph tables. A Charlotte test character (`make_test_character.py --template charlotte`) checks it. The
  HoD proxy still needs a small update before the game runs it.
- **Test characters can turn the host's own moves off** (now game-tested, see docs/research/TEST_STATUS_INDEX.md). `make_test_character.py
  --native-off <groups>` lists any of the template's `native_off` groups in the test character's host entry; its title,
  log line and file name say so. `--template charlotte --native-off spell,spell_charge` is the Charlotte spell check.
- **Behaviour mods: data and binary files made from your own game files** (now game-tested, see docs/research/TEST_STATUS_INDEX.md). A behaviour
  block's `data` entry may name a resource recipe's output instead of a file the mod carries, and the new `bins` block
  (up to 8 files, 32 MB) gives scripts binary files read with `hod.bytes`, carried or made by a recipe. The Mod Loader
  makes them at each start from the same run as the mod's other files, so a mod never ships data taken from someone's
  disc. The Shield Rod's spell data can now reach its script this way.
- **Enemy Maker: sounds for enemies made from scratch** (partly game-tested, see docs/research/TEST_STATUS_INDEX.md for what is left). Their Sounds list imports any audio
  file as clones' does; the script plays `sound "NAME"` (its own) and `sound N` (the game's); and its Behaviour tab picks
- **Glyphs, Shield Rod and Familiars run as scripts now** (not tried in the game yet). The three mods that come with
  the tools no longer use the HoD proxy's built-in glyph, Shield Rod and familiar code: Refectio, Arma Custos, the Shield
  Rod's shield spells and the five familiars run as Lua scripts in the proxy's behaviour engine (the Enchanted row's card
  icon is a menu icon). Their items, numbers, chests, art and save backup are exactly as before, so saves keep their
  items. They need a HoD proxy with the behaviour engine and `hodkinds` (test builds for now; an older proxy says so).
- **Mods you add can bring shot modules too** (now game-tested, see docs/research/TEST_STATUS_INDEX.md). A mod's enemy kit may list shot modules
  (`enemy_kit.shots`), each made by a `module-clone` recipe of the game's own shot templates in its kit package. The HoD
  proxy's shot-module pool registers them (it must be a proxy with `hodshotmodules 3`: otherwise the mod says to update the
  tools), and the Mod Loader writes each module's clone slot beside it. Names are `dllshot` and 1-13 letters or digits,
  never an official module's, and two mods can't share a name or slot. Any other game module in a mod you add is still
  refused. `tools/make_test_shot_mod.py` makes a small test mod for checking it in the game.
- **Mods you add can bring enemies a level can place** (now game-tested, see docs/research/TEST_STATUS_INDEX.md). A mod that is not one of the tools'
  own may now have an `enemy_kit` block: its enemies are plain clones of the game's own enemy modules (module-clone
  recipes), their pictures and sounds are files the mod carries. The Level Editor lists them ("added game mod"), a level
  names them by the mod's and the enemy's UUID, and a chapter that places them needs that mod: Start says to add it in
  Game mods and turn it on. Two mods can't share an enemy module name or clone slot, and the editor never gives a new
  clone a mod's slot. Shot, soul and spell modules stay the tools' own mods' for now.
- **Menu icons can use the frames a mod's own recipe computes** (now game-tested, see docs/research/TEST_STATUS_INDEX.md). A behaviour `menu_icons`
  frame may be written `"card-icon/card_frame"` instead of a number: the Mod Loader takes the number the mod's
  card-icon-art recipe gives at each start (the mod needs no card-icon feature for it), so the compiled card-icon
  feature can be retired.
- **A character host's hold-to-continue rule can name a phase field** (not tried in the game yet). A `held` rule in a
  behaviour character may carry `"phase": {"field", "held", "release"}`: a read-only control field of the host
  (e.g. `attack_phase`) the HoD proxy sets while the button is held and at the release. The Mod Loader checks the
  field and numbers against the host template. The Nathan host package does not use it yet.
- **Behaviour enemies and shots can take their clone slot from the mod's enemy kit** (now proven offline, see docs/research/TEST_STATUS_INDEX.md). A
  behaviour `enemies` or `shots` entry may say `"slot": "auto"` with `"module": "<a module of the mod's enemy_kit>"`; it
  gets that module's slot, and an explicit slot beside a `module` must match, so a typo can no longer leave an enemy
  that never runs.
  a sound for a hit and for its death, its Shots tab one for each projectile (its own or a game sound by number). The
- **Characters can now be built on Shanoa** (not tried in the game yet). Shanoa (the base game) is another character
  host: a mod's character with `"host": "shanoa"` plays on a copy of her own module made on your PC. It keeps her
  walk, jump, glyph casting and Confodere, her armour, weapon and glyph tables are opened to its seat, and 14 states
  its scripts can fill. Her weapon swings with the generic cast pose until a later change names the weapon index in her
  attack states, and her weapon art is carried by the test character only. A Shanoa test character
  (`make_test_character.py --template shanoa`) checks it. The HoD proxy still needs a small update before the game
  runs it.
- **A Shanoa-based character swings its own rapier, and her weapon art ships with the template** (partly game-tested, see docs/research/TEST_STATUS_INDEX.md for what is left). Her attack states compare the weapon's number with her own Confodere's; a host character's copy of the
  weapon has another number, so it used the generic cast pose. The host build now writes the character's own weapon
  number into those compares (read from its package each time the host is built: a new generic `imm16` template
  patch). Her weapon art is copied from your game under the name the game asks for at a host seat (a weapon art
  `publish` map), so her test character no longer carries copies of it.
- **The tools' own mods can describe their enemies in the manifest** (now game-tested, see docs/research/TEST_STATUS_INDEX.md). A mod's new
  `enemy_kit` block names one of its packages, the resource recipes that make its enemies' files (sprites, sounds, the
  module clones), the enemies (name, stats, clone slot, template) and the package's shot modules. The Mod Loader makes
  the kit and builds the host libraries on your PC for every built-in mod that has the block, not only the CotM enemies
  (mods you add are refused for now: the editor places only the tools' own mods' enemies).
  game itself loads its bank from its package once a stage and plays the sounds (the calls the game's DLC enemies use; no
  proxy change). Adding, removing or renaming its sounds needs a new build. Tests: `hodlib/scratch/selftest_snd.py`,
  `tests/ownsounds.js` (headless Edge).
- **Mods can pull their own sprite art from the player's Order of Ecclesia or Circle of the Moon ROM.** A new resource recipe kind, `rom-sprite`, lets a .hodmod say which frames to take from the ROM (by NDS file path, or by CotM enemy index or ROM offsets), what to do with each one (move, flip, tilt, rotate, scale, crop, palette, hitbox, animations), and which sprite files come out, in the mod's package or as new game files. Nobody has to write Python for a new mod. The Mod Loader asks for the ROM as before and makes the files at Start; the mod carries no game art. A mod can also carry its own PNG pages as the art used when the player gives no ROM. The Refectio, Arma Custos and Poison Worm art are now written this way (`tools/hodlib/rom_art/`) and come out byte for byte as before; the Glyphs mod (version 6) uses `rom-sprite` and carries Refectio's own no-ROM art as PNG pages (its files are unchanged). Guide: `docs/HODMOD_REFERENCE_FOR_AI.md` 7.4; design: `docs/research/ROM_ART_RECIPES.md`; tests: `hodlib/test_romart.py`.
- **Mods can pull their own sound banks from the player's Circle of the Moon or Order of Ecclesia ROM.** A new resource recipe kind, `rom-sound`, lets a .hodmod name sounds from the ROM: CotM songs by number, or OoE streams and waves by their names in the game's sound archive (for example Shanoa's voices). It also sets how each sound is converted (rate, mono or stereo, silence trim, fade-out, cut length, volume and normalising) and which XACT banks come out with which cue names, with an optional Japanese-voice twin. Banks go in the mod's package or in the game's `data/sound/`, and behaviour scripts play them with `hod.sound_bank` and `hod.sound`. Nathan's voice banks and the CotM enemies' voice banks are now written this way (`tools/hodlib/rom_art/nathan_bank.json`, `cotm_voices.json`) and come out byte for byte as before; the old kinds `cotm-nathan-bank` and `cotm-voice-banks` stay for one release and run the new kind. Guide: `docs/HODMOD_REFERENCE_FOR_AI.md` 7.5; design: `docs/research/ROM_ART_RECIPES.md` section 7; tests: `hodlib/test_romsound.py`.
- **Any mod's character can get menu art from a portrait.** A new resource recipe kind, `character-menu-art`, makes a character's four menu pictures (character select, status screen, face panel and HUD face) from the mod's portrait, laid out like any official character's (for example Simon's, or the base game's Jonathan). Before, this only existed as Nathan's own `nathan-menu-art`, which is now the new kind with Simon's layout and gives the same files. The seat must always be given. Guide: `docs/HODMOD_REFERENCE_FOR_AI.md` 7.3; tests: `hodlib/test_character_menu_art.py`.
- **A ROM art recipe can say in the mod's own words what its no-ROM art is.** `rom-sprite`'s fallback takes an optional `note` (plain text, up to 120 characters) for the Mod Loader to show the player. The Glyphs mod's Refectio carries "Dana's generated art for the Refectio glyph", so this text no longer has to be built into the loader. Guide: `docs/HODMOD_REFERENCE_FOR_AI.md` 7.4.
- **Mods can pull their own sound banks from the player's Symphony of the Night disc.** `rom-sound` reads the SotN USA disc too (`"rom": "SLUS_00067"`): a sound is a DRA.BIN sound id, played as the game plays it (its scripts and the disc's own pitch code), from DRA.BIN's sounds or a familiar's `SERVANT/` bank. A bank can be written in the layout CVHDmods' SotN ports use (`"layout": "cvhd"`, each cue with its own volume). The Shield Rod's and the Familiars' sound banks are now this kind's data (`rom_art/shield_rod_bank.json`, `familiar_bank.json`) and come out byte for byte as before; their old recipe names still work for one release. Guide: `docs/HODMOD_REFERENCE_FOR_AI.md` 7.5. Tests: `hodlib/test_romsound.py`.
- **Mods can put Symphony of the Night item icons into the game's icon sheets.** A new resource recipe kind, `rom-icon`, takes 16x16 icons from the player's SotN disc (a relic's icon, or any item icon by its number and palette) and puts each into a free cell of one of the game's four icon sheets; two mods' icons stack as with `item-icon-art`. The Familiars' card icon is now this kind's data (`rom_art/sotn_card_icon.json`), byte for byte as before; `sotn-card-icon` still works for one release. Guide: `docs/HODMOD_REFERENCE_FOR_AI.md` 7.6. Tests: `hodlib/test_font_icons.py`.
- **The Lua Familiars' frame map can be made on the player's PC.** `sotn-familiar-art` with `{"behaviour": true}` makes the familiars' sprites as before and, in place of the compiled feature's familiars.dat, `art.json`: the same frame numbers, as a file a behaviour block's `data` names by recipe. A Lua build of the Familiars mod no longer has to carry art made from the builder's own disc. Tests: `hodlib/test_familiars_mod.py`.
- **Mods can port any Symphony of the Night weapon's sprite.** A new resource recipe kind, `rom-weapon`, makes a HoD weapon sprite from a weapon slot of the player's SotN disc, by the rules HoD used for its own SotN clubs (frames, hitboxes and animations from the slot, shaped like a game sprite you name), into an official DLC package's weapon folder or the base game's. The Shield Rod's sprite is now this kind's data (`rom_art/shield_rod_sprite.json`), byte for byte as before; `sotn-rod-sprite` still works for one release. Guide: `docs/HODMOD_REFERENCE_FOR_AI.md` 7.7. Tests: `hodlib/test_romweapon.py`.
- **The Familiars mod's Lua test build makes its frame map on the player's PC** (dev builds only, `make_hodmods.py --familiars-lua`): its behaviour data `art` is now the `sotn-familiar-art` recipe's `art.json`, the same bytes as the file it used to carry, so the build no longer holds anything made from the builder's own disc. Tests: `hodlib/test_familiars_mod.py`.
- **HoD Mods: a read-only look inside any game mod (.hodmod).** A new page (the **HoD Mods** link at the top of the level
  editor, Enemy Maker, Music tab and Mod Loader) opens a mod from the tools' list or from any file on your PC and shows its
  header (name, id, version, author, kinds, what it changes), a folder tree with sizes, a code viewer with colours for Lua,
  JSON, the .hodmod markup and text, C, WAT, Python, JavaScript and XML/HTML, pictures (PNG, JPG, GIF, BMP, WebP, DDS),
  sound players (WAV, OGG, MP3; the game's XMA/XWB/WMA formats converted with ffmpeg), sprite files drawn frame by frame with animations (pages and palette from the mod, else the game's), sound banks (.xwb)
  with a play button per track, and a hex view for everything else. The Mod Loader's game mod rows get a 🔍 button next to the gear that opens that mod there, read-only,
  with an Edit… link into the tab. Looking never writes to the mod or the game.
- **HoD Mods: the files outside the mod (its folder) are listed too.** Under the mod's own files the tab shows a second section, "Outside the mod (its folder)": the built resources the Mod Loader made from your game files and ROMs, the feature data and behaviour files it writes at Start, and the mod's package installed in your game copy, each with sizes. They open in the same viewers (code with line numbers, pictures and sprites, sounds and banks, hex) and are always read-only, also in the editing tab; when nothing is built it says "Not built yet: press Start in the Mod Loader once". Only the mod's own folders are reachable (no `..`, no links out). Tests: `hodlib/test_modview.py`, `test_modview_page.py`.
- **HoD Mods: make and change game mods in the tab.** Opened from its own link, the tab edits a copy of any mod (a draft
  in memory): code and text in the viewer, files and folders added, renamed and removed, the header fields (name, id,
  version, author, description), **New mod** starters (a Lua behaviour script), **Check** with the Mod Loader's own reader
  and **Save as…** to a new .hodmod the Mod Loader adds. Mods that come with the tools or were added in the Mod Loader are
  never overwritten; a file you save over is kept as a backup. Tests: `hodlib/test_modview.py`, `test_modedit.py`,
  `test_modview_page.py` (headless Edge).
- **The HoD proxy runs the engine kinds: your own collision shapes, mirror tags and menu icons** (partly game-tested, see docs/research/TEST_STATUS_INDEX.md for what is left). The proxy reads the tables the Mod Loader writes at each start: each stage's own collision shapes
  (per room; any mod's shapes, solid, platform, hazard or water, answered at a fixed cost per collision check), the
  warp mirror tags (not drawn, warp on touch, their own prompt text) and the Enchanted row's icon per character. The
  half and quarter blocks answer exactly as before (checked point by point against the old code). Older Mod Loaders
  keep working for one release (`HOD_COLLSHAPES=1` and `hidden-warp` still give the six blocks and the HIDE, AUTO and
  DOOR mirrors).
- By Dana (danacrysalis), ported with permission: **the CotM souls and Charlotte's Lightning Orb as scripts too**
  (behaviour engine, switched off with the CotM enemy scripts, so nothing changes in today's installs). The Poison
  Worm, Cerberus and Skeleton Bomber souls and the Lightning Orb now have Lua versions beside Dana's compiled code,
  with the same numbers: the thrown, crawling worm and its longer life, the rising orb that rains bolt columns, the
  lobbed bomb that bursts on a hit or the ground. Cerberus's scripted orbs and bolts are Lightning Orb shots again,
  so Charlotte's guard can learn them. The Mod Loader accepts the `own_shots_only` enemy option (no Legion bodies
  during the scripted Cerberus's death) and the `zombie_soul` shot template, and the scripted build's Cerberus
  clone no longer carries the compiled code's voice-bank patch. Checked offline only; the in-game checks are next.
- By Dana (danacrysalis), ported with permission: **Nathan on the character host can equip his DSS cards** (the
  `--nathan-host` build only; the shipped Nathan mod stays version 5, so nothing changes in today's installs). His 20
  cards now name both Nathans, so at each start they open to the seats the two Nathans actually hold, never to a fixed
  seat 12. The host Nathan's record shows the RB and Enchanted rows and a fresh seat starts with Mercury and
  Salamander, and his Enchanted row gets the card icon. Not checked in the game yet.
- By Dana (danacrysalis), ported with permission: **the host Nathan's record shows his own name** (the
  `--nathan-host` build only; not checked in the game yet). His name, biography and short name now come from his
  own package's text instead of Simon's.
- Mod Loader: **an added item can name the characters that may use it** (`item_slots` `"characters"`): at each start
  their seat bits go into the item's character mask, so a character mod's own weapons, armour, souls or glyphs follow
  its characters to whatever seats they get. A named character without a seat keeps the mod off, with the reason.
  The `card-icon` feature takes a list of characters.
- **The CotM enemies as scripts** (by Dana (danacrysalis), ported with permission: the Poison Worm, the Skeleton
  Bomber and Cerberus; behaviour engine, switched off, nothing changes in today's installs). The three enemies and
  their shots are written again as Lua scripts beside Dana's compiled code, with the same numbers: the worm's
  creep, bursts and chunks, the bomber's walk, throw and bombs, Cerberus's walk, leaps, laser, lightning orbs and
  death. The Mod Loader can build the CotM enemies mod with them in place of the compiled code once the HoD proxy
  draws a scripted enemy's own frames and the in-game checks pass; until then the mod ships as before. Offline
  checks run the scripts in the real engine against a mock stage.
- **Your own collision shapes, mirror tags and menu icons in a mod's markup** (engine kinds, Mod Loader side; needs a
  HoD proxy with kinds, not built yet, so nothing changes in today's installs). A `.hodmod`'s behaviour block can now
  define `collision_shapes` (cell shapes from rectangles or a 16x16 picture: solid, platform, hazard, water),
  `gimmick_tags` (warp mirror options by tag) and `menu_icons`, with no script needed. The Mod Loader checks them,
  merges every enabled mod's, reads each installed chapter's per-room shape table and writes the tables the proxy
  reads at the start; it refuses a start when two mods disagree, when a chapter uses a shape no enabled mod has, or when
  the HoD proxy can't run them. No library or DLC stage uses the codes 0x10-0x1F, so a room can hold 16 shapes.
  Enhanced Level Editor Features version 7 (its half and quarter blocks and the HIDE, AUTO and DOOR mirrors written
  as this markup) is built but switched off until the proxy is ready; old levels and old chapters keep working.
- **Items a mod adds now stay with its script** (behaviour engine; not tried in the game yet). For every consumable a
  behaviour mod adds, the Mod Loader tells the HoD proxy its number at each start, so the item does nothing on its own
  unless the mod's script answers for it. The path chest -> inventory -> item button (hold LT + RT) for such items stays,
  kept for future items (example script `tools/modloader/builtin/inventory-example/`, tested); the Jump Boots and
  Speed Boots do not use it: they are eaten on touch, like sweets.
- Level editor: **paint any mod's collision shapes** (the Level Editor side of the item above; the shapes run in the
  game once the HoD proxy has kinds). The Collision list has a "Shapes" group for each installed mod with shapes,
  drawn from their bodies; the half and quarter blocks are there as Enhanced Level Editor Features' shapes. Each room
  gives a shape a code of its own (up to 16 shapes per room; the 17th is refused, naming the room), and room changes,
  Auto rooms, copy/paste and saved areas keep every shape what it was. A shape whose mod is not installed shows as a
  red cell, and the level check says which mod is missing; Install, Play and Export chapter wait for it. The level
  then needs those mods. Levels that use only the half and quarter blocks save and build exactly as before; others are
  saved as level format 9, chapter format 10 and share pack version 7. Play switches the mods a level's shapes (and
  hidden mirrors) need on for that run only, and says so; the level check, the reach preview and floor snapping read
  any shape as the block it is most like. The guide for mod makers is in docs/HODMOD_REFERENCE_FOR_AI.md (10.5), and
  the user guide has a Shapes entry.
- **Item events for mods** (behaviour engine; now game-tested, see docs/research/TEST_STATUS_INDEX.md). A mod's script can now answer when a player
  uses a consumable (with the item button, or by touching one in a stage) and when an item is about to be given
  (touched in a stage, taken from a chest, absorbed). "native" lets the game do it; "handled" means the mod did the
  effect itself (the game still uses up the item and plays the use voice and motion, or shows the item's name);
  "refuse" stops it. A mod's own consumables are refused unless its script answers for them. The first user is the
  Jump Boots pickup of Enhanced Level Editor Features, still switched off until the release that ships the behaviour
  engine.
- **Nathan Graves on the Simon character host** (a test version, not tried in the game yet). By Dana (danacrysalis),
  ported with permission: the Nathan mod will also bring "Nathan Graves (host)", a second character beside the
  compiled Nathan, who stays as he is. He plays Simon's body and whip with Nathan's art, voice and portrait, and his
  Tackle (down, down-forward, forward + attack) is a script move. No DSS on him yet: his cards can't be equipped by a
  host character so far. His name still shows as Simon's on the select screen. He is built but switched off
  until the release that ships the behaviour engine (the tools' `--nathan-host` build has him): the Nathan mod
  as shipped stays the compiled Nathan only, so it keeps working on a HoD proxy without that engine.
- **Character mods: named motions reach the game.** The Mod Loader now writes a host character's `motions` file name
  for the game and checks the file first, the way the game's side reads it (names, animation numbers, how many new
  motions the host has room for). A host character without one no longer gets an empty entry the game would refuse.
- **Game mods' packages can reuse one made file at a host's per-seat name** (`"take"`): a character's body sprite or
  voice bank that another package of the same mod makes is placed at the host character's names without being made
  twice. Two packages may now each make menu art for their own character.
- **Script mods can make a character attack faster or slower** (now game-tested, see docs/research/TEST_STATUS_INDEX.md). `hod.modifier` now takes
  `stat = "attack_speed"` (0.5 to 2 times): while the character attacks, the body animation, the weapon swing with its
  hit boxes, and timed attack steps all run at that speed, for every character. A script character's named motions now
  play at their `speed` too.
- **Jump Boots, a level pickup (Enhanced Level Editor Features; built but switched off until the release).** A boot
  with two up arrows to place with an item pickup: touching it doubles the player's jump height for 10 seconds
  (for now), with an aura: the player's body flashes in another palette, faster and faster until it ends (the
  engine's generic `hod.body_override`; the palette number is a guess to tune in the game). Like a sweet it is used the moment it is touched and
  never goes into the inventory, a pair from a chest included. Its icon is drawn into a free cell of
  your own item icon sheet. It needs the HoD proxy's behaviour engine and its pickup/item_use events, so the default
  build leaves it out (`make_hodmods.JUMP_BOOTS_IN_MOD`, or `--jump-boots`): with a script inside, the whole mod would
  stop working on a proxy without the engine, Extended collision too. Not tried in the game yet.
- **Speed Boots, the Jump Boots' twin (Enhanced Level Editor Features; built but switched off with them).** A boot
  with two red arrows pointing forward, placed like the Jump Boots with an item pickup: used at once when touched, like a
  sweet (never into the inventory, a chest too), it doubles the player's walking speed
  for 10 seconds (the behaviour engine's `speed` modifier at 2; a second pair while it is on restarts the 10 seconds), with a
  aura: the body flashes in another palette, faster until it ends (`hod.body_override`, palette to tune). Same switch as the Jump Boots
  (`make_hodmods.JUMP_BOOTS_IN_MOD`, or `--jump-boots` / `--speed-boots`). Its icon is a second drawing in the same
  icon-sheet overlay (`item-icon-art` takes `item_icon2.png` and `cell2`). Not tried in the game yet.
- **Script mods can change a character's walk speed and jump** (now game-tested, see docs/research/TEST_STATUS_INDEX.md). `hod.modifier` now takes
  `stat = "speed"` (the walk and the air drift, for every character, host characters too) and `stat = "jump"` (the
  take-off speed of the jump and the double jump; 1.25 jumps about 1.56 times as high). Dashes, slides, souls and
  knockback keep their own speeds.
- **Soma host characters: named motions, all of Soma's weapons, and a clear refusal for two mods with one weapon
  number** (not tried in the game yet). Soma's module has 45 free motion numbers for a script character's own named
  motions (as Simon's 43); the game's HoD proxy still has to be updated to use them. Its seat can equip every weapon Soma can (base game and
  DLC 3, 4 and 7), each with Soma's art, not only his starting short sword. When two mods that are on give their
  character's weapon the same number, the Mod Loader keeps the first and names it in the second one's reason.
- **Mods can sell their own items in the lobby shop.** An added weapon, armour, sub-weapon or consumable (item slots) with
  `"shop": {"price": n}` is listed in the shop for the characters who can use it, at that price (it sells back for a
  quarter); `"unlock": "unlock"` lists it only once the game unlocks its extra shop stock. Added items without `shop` are
  never sold, even when copied from an item the shop sells. Not yet tried in the game.
- **Mod save data: a newer mod version's data stays safe.** When the game's HoD proxy supports it, an older version of a
  game mod only reads a save store that a newer version wrote. Mod save data shows each store's version and marks a newer
  one "read-only in game"; Start lists such mods (update the mod, or Clear its data), and Import's question says when a
  store is from a newer version.
- **Mod save data: the HoD proxy's version guard.** The game's side now keeps a store that a newer version of a
  mod wrote read-only for an older version (its scripts can still read it and can ask `hod.store.writable()`),
  and stamps each store with the mod's version when it saves.
- **Character mods: a host character's command table** (not playable yet). By Dana (danacrysalis), ported with
  permission: Nathan's Tackle is the first use. A host character in a mod can now name a data file of commands
  (`"commands"`): which martial art or weapon skill each of the host's own button commands starts. The Mod Loader
  checks the table before the game starts, the same way the game's side reads it. Nathan's entry for Simon's host is
  ready in the tools (his Tackle on the down, down-forward, forward + attack command) and joins his mod once his
  host version can run in game.
- **Script characters on a character host: named motions and a muted native voice** (not playable yet: the in-game
  checks come first). A host character's mod can now name its own motions over its body art (`motions` data: a new
  pose by animation number, or a new animation for one of the host's own motions), play them with
  `hod.play_motion`, give each script state a motion that starts with it, and silence the host's own voice with
  `hod.mute_native_voice` to play its own. Simon's host has 43 free motions; Soma's host takes only new animations
  for its own motions for now.
- **Script characters on a character host: WebAssembly script states and online moves** (not playable yet). A
  host character's script states can now be written in WebAssembly as well as Lua (`hod_state`, with
  `set_state`, `play_motion`, `facing` and `is_replay`). Online, when the character starts one of its script moves,
  the other players' machines learn which move, its motion and two small values from the move's start, so their
  copy shows the same pose and runs the move's display step (sounds, effects).
- **Script characters on a character host: turning, replays and the attack value** (not playable yet). A host
  character's scripts can turn it (`hod.facing`), tell a replayed copy on another player's machine apart
  (`hod.is_replay`), and any mod can read a player's weapon attack value as the game counts it (`p.atk`), so a
  scripted move such as Nathan's Tackle hits as hard as the game's own attacks.
- **Script characters on a character host: the HoD proxy's part** (not playable yet: the in-game checks come
  first). A markup character's scripts can now give it its own moves on Simon's (or Soma's) host: up to 16 script
  states (Soma 13), each with its own enter, update and exit steps, which a hit still interrupts as the host's own
  moves do (knockback and death work in them); `hod.set_state`, `hod.character`, `hod.grounded`, `hod.native_off`
  and `hod.set` for the host's movement and velocity fields; its own answers for the host's command moves (a
  `commands` data file); the host's own buttons switched off per group; the events `character_spawn`,
  `state_enter`, `state_exit`, `land` and `display`; twice the script time for the character's own player. If the
  character's scripts fail, the player goes on as the bare host and the log says "<mod>: scripts stopped; playing on
  the host's own moves". Named motions and the online state record come later.
- **Nathan on the character host, first step** (not playable yet: it waits for the HoD proxy's part). By Dana
  (danacrysalis), ported with permission: Nathan Graves is being re-created as a script character on Simon's host,
  beside his current version. Written so far: his Tackle (the same dash, timing, hit and MP cost as now), his whip
  (Simon's own swing with Nathan's art) and his voice, plus a small check the testers run first and the plan for his
  Dual Set-up System. Nothing changes in game until the proxy part is in.
- **Character mods: new characters on a character host** (the Mod Loader side; not playable yet: the HoD proxy's
  part is still being built). A mod can now make a brand-new player character with no code of its own: it runs on a
  copy of an official character (Simon's for now, so it needs Simon's DLC) built on your PC, with everything the
  character does in its Lua or WebAssembly scripts. Mods you add may have such characters; a character with a module
  of its own still comes only with the tools. The mod names the character with `"host"` in its behaviour block, takes
  the character's record from the host (`def-clone` `"from": {"host": "simon"}`), and can carry its art and voice
  under the host's names (`seat_names`), which the Mod Loader installs under the names of the character's seat.
  The Mod Loader's Start builds or puts in place the character's host itself (Start waits while it is built, as for
  the other builds) and installs the character's package for the id it gets on that start: its record, menu art and
  seat files follow the id, so a character made for id 13 that gets 14 works. A mod's details say which host its
  character plays on, which official DLC that needs and whether the host is built, and, when the character's
  scripts failed at the game's last start so it played on with the host's own moves, they say that too.
- **Mod Loader: Clear Save Data Options.** The "Clear chapter save data" button is now **Clear Save Data Options...**:
  one dialog with tick boxes, grouped, for what the save keeps for mods: custom chapters (high scores, best times,
  music; cleared marks only if you tick that too), the remembered music of each chapter, the new characters at ids
  12-15 (Nathan and other mods' characters; id 16 is the base game's hidden Axe Armor and is never cleared) and the
  progress kept for characters without a seat, mod items (how many you own, the equipment slots holding them, their
  mastery), custom enemies' kill counts and game mods' own save data. Each line says what it changes, the ticked lines
  are listed again before you confirm, and a copy of the save (and of any mod save files) is kept first. Base-game
  chapters have their own group, folded away. Nothing is cleared while the game runs. Not tried in the game yet.
- **Enemies made from scratch: an attack box and projectiles of their own** (not tried in the game yet). In the
  Frames tab, "Box 1 is its attack box" makes box 1 of each frame hurt players without being hittable there (a sword,
  a bite), and "Its body hurts on touch" can be turned off. A new Shots tab gives the enemy up to 8 projectiles of its
  own, each drawn with one of its animations, with where it starts, how long it lasts and whether walls and hits end
  it; its AI fires them with `shoot "NAME" speed S angle A`. They are built into one shot module of the enemy's own
  (real PowerPC code, like the enemy's) that travels in its package. The shots need an updated HoD proxy before they
  appear in the game.
- **Character mods: their ids in the Mod Loader** (not tried in the game yet). A game mod's details list each
  character it adds with the id (12-15) it gets on this start, the one it prefers, and its short UUID with a Copy
  button; a character mod that can't be on because all character seats are in use says so on its characters. In an
  online room, a player whose character your game doesn't have (or has at another id) is marked under their name,
  with what your game shows in its place (information only; older Mod Loaders send nothing for it).
- **Debug mode can use a test store**: a behaviour mod's Debug setting has "On, and use a test store", so testing
  writes the mod's save data into a test store and never touches the real one (only once the HoD proxy keeps mod
  save data).
- Behaviour mods' own enemies can fire shots, and mods can drive their own shots (dev builds only, not tried in the
  game yet): `hod.enemy_shot(e, {id, category, x, y, power, attributes, marker})` from the enemy's own `think` or
  `dying` handlers queues a shot the game fires from its shot registry; `preload <enemy id> <category> <shot id>`
  lines load shot art when the enemy is made; `shot <id> <clone slot> beside|instead` lines declare DLL shot clones
  whose `shot_think(s, dt)` handlers run each frame, with shot fields (position, speed, marker, owner),
  `hod.shot_move` and `hod.shot_end`; `hod.ceiling_push(x, y)` probes the stage ceiling. Parts C and D of the
  Catacombs enemies plan.
- Behaviour mods' own enemies can have a death sequence, absorb hits and take named options (dev builds only, not
  tried in the game yet): a `dying` handler answers `{sequence_ticks = n}` and the mod's `think` runs for n frames
  before the clone's own death (`e.death_ticks` counts down; `hod.enemy_move` still works); a `hurt` handler of the
  declaring mod answers `{absorb = true}` to stop the Bat template's hit reaction; `option <enemy id> <name>` lines in
  behaviour.txt name the template (bat, legion) and turn on poison touch, floor walker, no collision while dying,
  hidden layers, no corpses and the sound bank. Parts B and F of the Catacombs enemies plan.
- **Mod Loader: a player module for each character seat.** A new character's module can now be built for any
  seat 12-15 (`dllTest12` .. `dllTest15`). Seat 12 stays Nathan's at its old address. Seats 13-15 go at
  0x85700000, 0x85900000 and 0x85B00000, 2 MB apart, between the shot modules and the enemy clone slots, and
  each build is checked to fit its seat's room. Each seat's build sets the character id the module answers
  to its seat (`li r3,<seat>`, found through the player class's vtable entries 143/144). Up to four player
  modules are listed for the game, one per seat. When two packages bring the same seat, neither is used.
  Seats 13-15 need a HoD proxy with the new `hodplayermodule dlltest12-15` mark. Nathan builds exactly as
  before (checked: the same library). Not tried in the game yet, and no character other than Nathan uses a
  seat yet.
- **Your save keeps its mod items when their numbers move.** The game's save stores items, chapter records and kill
  counts by number, and a number can change: a save from another PC, a reinstall of the tools, an official DLC added
  later. At each Start (and the Level Editor's Play) the Mod Loader now checks each save against the numbers it was
  played with, and when something moved it rewrites the save to match: inventory, equipped items, glyph/spirit
  mastery, chapter records, music choices, cleared flags and kill counts. It keeps a copy first
  (`loader_data\save_backups\<profile>-<date>-remap.dat`) and says what moved ("Refectio moved from glyph 8 to 12").
  The first Start with this only records the numbers. To move a save to another PC, use **Export save** and
  **Import a save** in the Saves window (a `.hodsave` file: the save plus its numbers). Not yet checked in the game.
- **HoD proxy: four character seats.** The proxy registers a player module for each new-character seat 12-15
  (`data/player/dlltest12.dll` .. `dlltest15.dll`), not only Nathan's 12, and carries the mark
  `hodplayermodule dlltest12-15` beside the old one so the tools can tell it from an older proxy. The card-icon
  feature takes up to five card characters (`character_1` .. `character_5`). Nathan works as before. Not tried in
  the game yet.
- **Level Editor: saving a level that is already saved asks about its UUID.** Press Save (or Ctrl+S) on a level
  that already exists on disk and a small window asks: keep its UUID (the same level, updated: the default, also
  if you close the window) or give it a new UUID (from then on it is a different level, and the old one is
  remembered as the level it was made from, as with Save as copy). Play, Install, Share and autosave never ask.
  Random ids in the editor (level ids, custom enemy ids, prefab ids) now come from the system's secure random
  source, like its UUIDs; every UUID the tools make was already random that way (checked in all editors).
- **Survival arena (game mod): Survival can play a Level Editor chapter.** Survival has no stage choice: the
  game always plays its first stage (Chapter 1's map) with a separate Survival set file. The new built-in game mod
  **Survival arena** has the Mod Loader put an installed chapter that is a Survival arena (its package carries
  `data/stage/survival_set.dat` and `survival_set_hard.dat`) in that place while the game is in Survival, and the
  game's own order back after. Nothing on disk or in the game's code changes; keep the Mod Loader open while you
  play. Online, every player needs the same arena. With several arenas installed, a picker on the mod's row in the
  Mod Loader says which one plays (from the next start); arenas that can't be used are listed with why. Not tried
  in the game yet.
- **Level Editor: a Survival layer makes a level a Survival arena.** Pick **Survival** or **Survival (Hard)** next
  to Normal/Hard to edit the level's placements for the battle mode: 6 player starts, `survivalItem` pickups (now
  in the gimmick list), and its own doors, lifts and enemies. Level settings > Survival layer starts it from the
  level's own layout (6 starts without solo/co-op gates, no bosses or boss chests) or from the game's own Survival
  placements (made for Chapter 1's map), or removes it. Install and Export chapter package write it as the
  package's `survival_set.dat` and `survival_set_hard.dat`, which the Mod Loader keeps through install and mod
  lists; Play's copy leaves it out. Check level warns about fewer than 6 starts, a boss or a boss chest in the
  layer. An older editor keeps the layer when it saves (no new level format).
- **Every library enemy and every music pack has an identity (UUID).** A `.hodenemy` and a `.hodmusic` now carry a
  `uuid` that names what the thing is on every PC; names and ids are display text. New enemies and packs get one when
  made, saving and exporting again keep it, and an enemy or pack made before this gets one the first time it is read
  (an old music pack's is worked out from its id, so everyone who installs the same file agrees). The Enemy Maker has
  a **Duplicate** button (variants and base-game copies) that gives the copy its own identity, and a pack made by
  copying a file in Explorer is noticed: the Enemy Maker asks whether to give it its own identity. The details of an
  enemy and of a music pack show the short identity with a Copy button.
- **Every game mod has an identity (UUID), and mods name each other by it.** Dana's (danacrysalis) ported mods
  (Shield Rod, Familiars, the Glyphs, Nathan, the Catacombs enemies, the triple jump idea) and every other built-in
  mod now carry a `uuid` for the mod, its items and its packages, so a rename never breaks a save, a list or another
  mod; ids and titles are display text and file names (the collision mod, now titled Enhanced Level Editor
  Features, is still `collision-shapes` for the levels that need it). A `.hodmod` names the mods it needs or can't
  run with by UUID (`depends` with an optional lowest version, `conflicts_with`) and other mods' items by UUID. A
  mod made before this still works in this release only: the Mod Loader gives it the same UUIDs on every PC
  (`identity.py --migrate` prints them) and remembers them in `loader_data/identity.json`; its `requires` and
  `conflicts` ids are read until then. Adding a mod with the id of a different mod already there (another UUID) is
  refused, naming both, and one UUID under two ids is noticed. `docs/HODMOD_REFERENCE_FOR_AI.md` 2.3 says how to
  write them.
- **Enemies made from scratch can bring their own shot module** (Enemy Maker M5): the HoD proxy now registers a
  `dll/shot/dllshot<5 letters or digits>.dll` line in `hodmods\modules.txt` (its library
  `modules\harmonyrecomp_dllshot<same>.dll`), one per enemy at its own clone slot. The official `dllshotfcaxe` and any
  shot module the game registers itself are never replaced.
- **Behaviour mods can keep save data** (dev builds only, not tried in the game yet): `hod.store` in Lua and the
  `store_*` imports in WebAssembly keep a mod's own keys (numbers, text, true/false, flat tables; up to 64 KB) next
  to the game save, in `<content folder>\hodmods\<mod uuid>-SAVES\<profile>\store.json`. The store is written when the
  game saves (or by `hod.store.flush()` at the end of a stage or in a menu), loaded when the game loads its save, and
  a mod gets the `store` event when it is ready. A handler that fails takes back its store changes. A damaged file is
  replaced by its backup, and the damaged one is kept aside. A new game save sets the old mod saves aside. Two games on
  one content folder: the second one's mod saves are read-only. The proxy reads the Mod Loader's `stores.txt` and
  the `uuid`, `store_from` and `debug_store` lines; the Mod Loader writes them only for a proxy that has this.
- **Behaviour mods can declare their own enemies** (dev builds only, now game-tested, see docs/research/TEST_STATUS_INDEX.md): a behaviour block's
  `enemies` list names each enemy's clone slot, whether its `think` runs instead of or beside the template's, its
  template (`base`: bat or legion) and the proxy's named options (poison touch, floor walker, no collision while
  dying, hidden layers, no corpses, sound bank); the Mod Loader checks them as the HoD proxy does and writes them
  into `behaviour.txt` at the start. Two mods with one clone slot, or more than 48 enemies in all, stop the start
  with a message naming both mods.
- **Behaviour mods: the WebAssembly check, skill rows found by the Mod Loader, assets and characters** (dev builds
  only, not tried in the game yet). Every `.wasm` a behaviour mod carries is checked when the mod is added, as the
  HoD proxy and its WebAssembly runtime would check it (only WebAssembly 1.0, imports only from the behaviour API
  with their right types, at most 16 MB of memory...), so a bad module is refused with the reason instead of at
  the game's start. The Mod Loader now finds the skill rows a behaviour mod adds itself (its items and the rows its
  item tables add) and keeps them refused until the mod's scripts claim them; the block lists only the rows that
  work natively. A block may name its sprites and sound banks (`assets`) and the characters its scripts use
  (`characters`, with each start's seat), and its enemies' shots (`shots`, `preload_shots`).
- **Mod lists name their chapters and game mods by UUID.** A `.hodlist` now carries its own `uuid` and the
  `uuid` of each chapter and game mod it lists (not in the set code, which still says which files and numbers).
  Importing a list finds your version of a game mod by its UUID even under another id ("another version", kept
  on, set as listed), treats one id with another UUID as another mod (missing), and plans your other version of
  a listed level at the listed numbers (a move, never a second copy). A list made before this is matched by its
  hashes and ids as before; a damaged UUID in a list is ignored, never a damaged list.
- **Every level has an identity (UUID).** A level now carries a `uuid` that names what it is on every PC; its
  name and title are display text. New levels get one, saving and renaming keep it, and a level made before this
  gets one the first time it is opened. Its custom enemies get theirs from it, a link to a library enemy names that
  enemy's identity, and an enemy from a game mod names the mod and the enemy by theirs. **Save as copy** (Level
  settings) saves the level under another name as a level of its own, with its own identity and installs; the
  original keeps its last save. When two level files have one identity (a copy made in Explorer, or a pack imported
  twice), opening one asks once: "Is this a copy?" (give it its own identity, or keep it as the same level).
  Share packs and chapter packages carry the identity, so everyone who imports or installs the same pack agrees on
  it (a pack made before this gets one worked out from its contents). Level settings show the short identity with
  a Copy button. Older editors still open these levels (the level format number is unchanged).
- **Hidden warp mirrors: custom doors and teleporters.** A warp mirror's new **Behaviour** setting in the level
  editor: **hidden** keeps the mirror working (stand in it, the prompt shows, RT warps you) but draws neither of
  its two mirrors in the game; **hidden, automatic** warps the player as soon as they stand in the mirror's own end,
  with no prompt and no button (a one-way teleport trigger); **hidden "Enter" door** shows the prompt "Enter"
  instead of "Enter mirror" (the game's own text). Its second end can be any point in the level, so it makes a door
  or teleporter to anywhere. The editor marks them with a dashed outline and their kind. They need the game mod
  Enhanced Level Editor Features (its HoD proxy part runs them); without it they are normal mirrors. Hidden mirrors
  passed in the game, and so did the automatic and door ones (2026-11-30).
- **Item slots: mods add items by name, never by number.** A game mod names the items it adds (glyphs, spells,
  souls, weapons, armour, sub-weapons, consumables, special items, dark magic, spirits and beasts) and the Mod
  Loader gives each one a free number, keeps that number from start to start on this PC (so saves keep their
  items), and makes the item tables and their text itself. Any number of mods can add Shanoa glyphs, Charlotte
  spells or Soma souls without colliding, and nobody has to find a free slot by hand. Chests, enemy drops, the HoD
  proxy features' settings and behaviour scripts all get the numbers of that start. The Glyphs mod (Refectio and
  Arma Custos, still glyphs 8 and 9 for existing saves) and the Familiars mod (its five cards) now use it, and so do
  the Lua and WebAssembly examples of the two glyphs. Details: docs/research/ITEM_SLOTS_SPEC.md.
- **Item numbers follow the item's identity (UUID), not its name.** The Mod Loader's `item_slots.json` now keeps
  each mod item's number under the item's UUID (version 2), so renaming an item or its mod never moves it or loses
  it from a save. An older file is converted at the next start, keeping every number. Mods name items by UUID
  (`{"item": "<item uuid>"}`); a mod made before UUIDs may still name them by id in this release only. Which mod
  an item belongs to now comes from `loader_data/identity.json`, never from the item's name. The numbers the
  tools' own mods still fix by hand (Nathan's cards and whip, the Catacombs enemies' souls and Lightning Orb, the
  Shield Rod) are pinned entries. Behaviour scripts' `items` data gives each item's `uuid`. The Mod Loader also
  records each installed chapter's, package's and custom enemy's number by UUID in `identity.json` (for the coming
  save remap) and refuses to install one level twice as two chapters.
- **Levels name game mods, their enemies and their items by identity (UUID).** A level's chapter package
  now lists the game mods it needs by UUID (`needs_mods`, beside the old ids, which this release's Mod Loader
  still matches: they are worked out from the UUIDs on each PC, so a renamed mod still counts). A game mod's
  enemy in a level is found by its UUIDs when the level is built. Item-slot items (the glyphs mod's Refectio and
  Arma Custos, and any mod's added items) appear in the item pickers, and a level keeps a map of the ones it
  gives by UUID (`item_slots`): when this PC numbers such an item differently (another PC, a reinstall), opening,
  Play, Install and Export put the level's chests, pickups and drops on the new number. A level that gives such
  an item needs its mod. Levels and packs that name mods by id only are read in this release only, and saved with
  UUIDs. The item pickers now number an official DLC's items from the table's own first number. Not tried in the
  game yet.
- **Custom sounds for custom enemies** in the Enemy Maker: a clone of a DLC enemy or a copy of a base-game enemy
  (not a boss) gets a **Sounds** list. Import any audio file (wav, mp3, ogg, flac, m4a; ffmpeg converts it to the
  game's mono 22 kHz format), name each sound, play it, and use `sound "NAME"` in the enemy's script. Up to 16
  sounds of up to 10 s each, about 11 s in all per enemy (all game sound shares one memory; the sound memory
  estimate counts them). Installing the level builds the enemy's own voice bank (with the Japanese-voice twin)
  in its package; the game loads it once a stage and plays the sounds at the enemy's position. The sounds travel
  with the enemy in the library (.hodenemy), share packs and chapter packs. Clones need their modules built again.
- **More of the base-game enemies' own attacks** for `attack own N` beside their own AI: the Fire Demon's close
  attack and dive, the Sea Demon's strike, the Succubus's leap and bite, the Gurkha Master's two attacks, the
  Frozen Shade's frost breath, the Harpy's throw (only while it carries something: the new `carrying` value), the
  Amalaric Sniper's special, the Man-eating Plant's second shot, the Spittle Bone's spit, Lerajie's two shots,
  Yorick's kick, the White Dragon's breath and swing, the Disc Armor's throw, the Cave Troll's three attacks,
  Glasya Labolas's beam, the Witch's spells, Aliorumnas's parts and cast, and four of the Minotaur's attacks.
  The "its own AI" scripts of these enemies use them now.
- **Check for desyncs** in the Mod Loader's Online dialog (off by default, remembered). While you play online
  over the Steam room, the Mod Loader reads the stage's enemies from the game's memory twice a second (which ones,
  alive or dead, HP) and compares them with the other players who have it on, over the Steam bridge's own channel.
  When they stay different it warns in the dialog and writes `online_desync.log`, for example "enemy 23 has 140 HP
  here but 95 for Alex", or a different enemy under the same number, which means the stages or mods differ. It
  only reads: nothing in the game changes and nothing is blocked. Item drops and the stage timer are each player's
  own in HoD, so they are not compared. Background: `docs/research/ONLINE_SYNC_AND_DESYNC.md`.
- **Steadier Steam rooms** in the Mod Loader's Online dialog. The Mod Loaders in a room send each other a small
  heartbeat once a second from the moment everyone is in the room, so Steam's relay route is ready before the game
  sends its first packet. The player table's Route column now says how each connection is doing: steady, unstable
  (with the share of lost packets) or no answer, with Steam's own estimate in its tooltip; changes go to the log.
  Game packets now wait a moment when Steam can't send them at once (Steam's "no Nagle" mode) instead of being
  dropped. Players on an older Mod Loader still play together as before; their row just shows no heartbeat.
- **Who has a different setup,** in the Mod Loader's Online dialog: each player's Mod Loader shares their set
  code and a short summary of their chapters and same-set game mods in the Steam room, and the dialog says who
  differs and how, for example "Alex has a different set: you don't have Familiars; different levels at
  chapter 33". Information only: you can always play together (HoD doesn't need the same mods), but effects one
  of you lacks may not show for the other. The Online dialog's player table no longer shows the other players'
  stand-in addresses, only your own.
- **Match the host's setup** in the Mod Loader's Online dialog: the room's host's Mod Loader sends its mod list
  to everyone in the room. When you have all its chapters and game mods but set up differently, **Match the
  host's setup…** opens Import list on it (order, chapter numbers, game mods on and off, their settings). When
  you're missing some and the host has ticked **Let players download my chapters and game mods** (this room
  only, off by default), **Get them from the host** brings the host's list with its files through Steam and
  **Install from the host's files…** installs them the same way; enemy modules still ask first. Nothing is
  sent while the host is playing. The steadier connection is now a switch too (**Steadier connection**, on by
  default, remembered): off goes back to no heartbeat and dropping what Steam can't send at once.
- **Credits & License** button in the Mod Loader's status bar: a short, plain summary of the licenses (the tools
  under the GPLv3, the docs under CC BY-SA 4.0, Dana's ports under Dana's MIT License, the bundled parts under
  their own) and everyone we credit in one list: the maker of HarmonyRecomp, Dana (danacrysalis), REDRUM, Rocher,
  Jonblu (Blue Custom Music Pack 1), special thanks to Ecks, Kreis and Grady219, the sotn-decomp project, the
  Castlevania Wiki, Lua, wasm3 and the SoundFont authors. It takes the place of the status bar's thanks to Rocher,
  who is now in the list. The list is in `tools/modloader/static/credits.json`.
- **Object memory** in the game mod Bigger sound memory, now called **Bigger sound and object memory**: every enemy,
  gimmick, breakable block, shot and drop in a stage shares 24 MiB of memory, and a stage that needs more crashes
  while it loads (for example 145 bone pillars). The mod's new Object memory setting (its gear) makes it 32, 48 or
  64 MiB by changing one number in the game's code as it starts; the default keeps the game's 24. The extra comes
  from the PC's memory, not from textures or sound. Experimental: tried in single player on both of HarmonyRecomp's
  v0.6.0 builds (160 bone pillars load at 32 MiB, 50 tall ones at 64), not yet in boss fights or online.
- The level check knows that setting: a level whose objects don't fit the game's own memory says which Object
  memory size it needs, its chapter then needs the game mod at that size, and the Mod Loader's Start (and the
  editor's Play) refuses while the setting is lower. A level that fits but leaves less than 3.5 MB free gets a
  warning with the size that would give room, without requiring it.
- **Custom time limit** for a level (Level settings > Time limit): a chapter can have its own stage countdown,
  3 to 99 whole minutes, instead of the game's 30:00. It needs the new built-in **Custom time limit** game mod
  (the older PC build): the Mod Loader sets the limit as each such stage starts, so keep it open while you play.
  Other chapters keep 30:00 and Survival keeps its own. The level check warns about a limit under 10 minutes and
  refuses one out of range. The exported `.hodchapter` carries the limit (`time_limit`, in seconds) and says it
  needs the mod. The Mod Loader shows a warning bar with a one-click Turn on when chapters you install or plan
  need it, asks after Install and before Start, and the game starts only with it on. Play warns when the mod is
  off and plays with 30:00. Online, each player's clock is their own: a player without the mod sees 30:00 (not
  tested online). Tried in the game: 5:00 on Chapter 1. Research: `docs/research/TIME_LIMIT.md`.
- **Online** button in the Mod Loader (HarmonyRecomp v0.6.0, not tried in the game yet): play together with a room
  code instead of an IP address. One player clicks Host a room and sends the code; the others enter it and click
  Join. Everyone then clicks Start the game online and uses Search in the game's online menu. The game's traffic
  goes only through Steam's relay servers, so nobody sees anyone's IP. Everyone needs Steam running and signed in,
  and the same game version and mods (Export list / Import list). From the first Host or Join until the Mod Loader
  closes, Steam shows you as "Playing Spacewar" (Valve's test app). The Mod Loader sets the game's
  online settings for the room and puts your own back when the game closes, or at its next start after a crash. No
  firewall rule or port forwarding is needed. Needs `steam_api64.dll` from Valve's Steamworks SDK in the loader's
  `loader_data\steam` folder. Spec: `docs/research/STEAM_TUNNEL_SPEC.md`.
- **Mini-bosses** (non-boss copies of the DLC bosses): the Enemy Maker's new **Counts as the stage's boss** box on
  clones of Legion, Beelzebub, R. The Count and Ryukotsuki. Turned off, the copy fights like the boss but is a normal
  enemy to the game: no boss intro, beating it doesn't clear the stage, and a stage can have several. The Level
  Editor's Custom enemies dialog makes one in two clicks (**Mini-boss**, **Make and add**: made in your enemy library
  once, built and added to the level). Tried in game: two mini-boss Legions in one stage, with no stage boss taken.
- **Any custom enemy can be a boss, or not:** the Enemy Maker's **Counts as the stage's boss** box is now on every
  clone and every base-game copy (for example a Dullahan made the boss). A clone made a boss gets the boss music when a
  player walks into its room, and beating it clears the stage when it is the stage's boss (the first boss in the
  level). Clones need Build modules again after a change. Tried in game: an Axe Armor clone and a Dullahan copy made
  bosses each took the stage's boss slot, and beating them brought the boss chest and cleared the stage.
- **Base-game boss copies:** Gergoth, Puppet Master, Menace, Brauner and Death can be copied in the Enemy Maker (data
  only: name, stats, drops, bestiary), as bosses or as mini-bosses, and the Level Editor's Mini-boss list now makes
  them too. A Gergoth copy can **keep the floor** (no stomp through his tower and no half-HP lock), so he can be
  beaten in any room. These settings need the updated HoD proxy (an older one runs the copy as its base). Tried in
  game: Gergoth and Puppet Master mini-bosses took no boss slot, and the Gergoth copy stayed at 30 % HP (no snap back
  to half).
- **Astarte and Dracula copies:** the Enemy Maker can now copy Astarte and Dracula too, as bosses or mini-bosses, and
  the Level Editor's Mini-boss list makes them. Like every base-game copy they run through the HoD proxy (it puts them
  in the game), and they need the updated one. Astarte's data comes from the Pyramid Map Pack, so the PC that makes the
  level and players who install it need that DLC (her art is the base game's). A Dracula copy keeps Dracula's own stats,
  drops and resistances (his three forms read their own data, so the Enemy Maker shows them locked), and has no Monster
  Compendium entry of its own. The HoD proxy gives each Dracula copy its own block of network ids for his forms, so they
  don't clash with other enemies online (an older proxy runs the copy without that block). Tried in game: an Astarte
  copy as the boss (its own HP, beaten, stage boss defeat) and an Astarte mini-boss beside it (it took no boss slot and
  fought alongside); a Dracula copy as the boss, all three forms beaten, the boss chest came.
- **Level check: Astarte's room.** Astarte (and her copies) wakes only when a player walks into the room of the floor
  cell she stands on, at any distance. If that floor cell is in another room, or in none, she stays a picture forever
  and can't be hit; the level check now flags it. Tried in game: three rooms side by side, an Astarte in each outer
  room; she woke the moment a player stepped into her room, and the other one kept waiting.
- **Level check: boss chest.** A level with a boss but no boss chest (a treasureBox of style 4) is now flagged:
  beating the boss makes that chest appear, and opening it clears the stage, so without one the stage never ends.
  R. Grim Reaper (DLL_FCdeath) no longer counts as a boss in the Level Editor (the game never makes it one).
- **Boss notes in the Level Editor:** a selected boss shows what it needs from its stage and what its boss flags do,
  and the level check warns about Gergoth without his fafniFloor tower (he can't be beaten below half HP), Ryukotsuki
  outside x 3700-4200 (his fixed spots), R. The Count's helper (DLL_FcDraPet) placed before him, and a level with more than
  one boss (only the first in the list is the stage's boss). What each boss needs: `docs/research/BOSS_STAGE_DEPENDENCIES.md`.
- **AI copies that behave like the originals:** every base-game and DLC enemy's "Its own AI" (the Enemy Maker's AI
  page, Show original AI / Copy to my AI) was decoded again and rewritten with the new AI words below, and its list of
  what the copy can't do is now in plain words. Most are now "close" copies; what still can't be copied says why
  (3D-model enemies moved by their model, online sync of the copy's own choices, attacks whose own code isn't in the
  HoD proxy yet). Their own deaths always run as the original's, in every mode. Notes: `docs/research/ai_copies/`.
- **The Imp with "only my AI":** its copy waits for a player in its own room within its placement's Sight range (its
  Idle setting picks the still or bobbing wait), steers and slides as the original (at most 100 px/s), bobs, and every
  7 s starts one of its three own attacks: `attack own 1` its shot, `2` its swoop, `3` its grab, run by the Imp's own
  code on the copy (its moves, sounds, the grab's catch and hold, and its online message are the original's). Tried in
  game: the wait and wake, the hover, the bob, the shot, the swoop and the grab catching and carrying a player.
- **New AI words** (the AI script reference lists them): `velocity VX, VY` (a move at that speed, without turning), its
  speed `vx` / `vy`, `frame_time`, `hard_mode` (1 on Hard), `room` / `room(player)` / `room(home)` (rooms: "the player
  is in its room"), `hit`, `in_water`, `sees_player`, `placement(N)` (the level editor's placement settings of
  that enemy, where decoded); its picture: `offset`, `opacity`, `rotate`, `scale`, `show` / `hide`; `sound N`,
  `effect N`, `teleport`, `harmless on/off`, `heal`; and `sin`, `cos`, `atan2`, `sqrt`, `floor`, `round`,
  `randint`, `sign`. Sounds and effects are limited to 2 a frame and 8 a second per enemy. Both kinds of enemies
  (DLC clones and base-game copies) have them; enemies made from scratch don't yet.
- **New projectiles** for `shoot`: the Medusa's snakes, the Mummy's bandage, Death's sickle (Origins), the Fish Head's
  spit and the Ukoback's fire (The One Who is Many), Slogra's spear and Gaibon's fire (Lord of Flies), and the Legend
  of Fuma's shots (fugu shot, dokugan eye, oxocutioner soul / pillar, chimyriad shot, ryukotsuki fire / rock). As
  before, players need that DLC installed.
- **Sounds… in the Enemy Maker's AI page:** the game's own 538 sound effects by name (enemies, bosses, stage
  objects, players, voices), searchable, each with a play button; Insert puts `sound N` into the script with the
  sound's name as a comment. The previews are made once from your own game files (needs the bundled ffmpeg). The AI
  check says when a `sound N` plays nothing in the game, and the "its own AI" scripts now name their sounds.
- **Mod lists set up mods that need your own game files** (Dana's CVHDmods ports, such as the ones that take
  their enemies from your own Castlevania: Circle of the Moon ROM, and any other game mod that does). Importing a
  mod list, in the Mod Loader's Import list or with Match the host's setup in the Online dialog, now asks for those
  files the way turning the mod on by hand does: the mod's settings open with a note, its options already set as in
  the list, and you choose your copy of the game. If you don't have it, press "I don't have it" (or skip): that mod
  stays off, the rest of the list is set up, and the Mod Loader says what was left off and why. Optional files the
  list's maker gave a mod are offered too. The list's options were already carried; they now also apply to a mod
  that goes on only after its files are chosen.
- **Who is missing what, per player, in online rooms**: each player's Mod Loader checks the host's list, and
  everyone in the room (the host and every player) sees under each player's name which of the host's chapters and
  game mods they are missing, by name, and which they have but that are "not fully configured for play" (for
  example a mod still waiting for files from that player's own games). It never says why, and nothing is shared
  but the mods' names. The player's own Online dialog tells them why, with a Choose the files... button. A row
- **Game mods never change the game's own files.** The Mod Loader's Start (and the level editor's Play) hands the game
  every mod's version of a file through the HoD proxy while it runs; nothing is written into the game folder. Mods
  that only replace files now need a start from the Mod Loader or Play too: started from Steam or a shortcut, the game
  runs without them (up to 0.5.5 they were written into the game and worked from anywhere). Without a HoD proxy that
  serves files, such a mod can't be turned on. Files an older Mod Loader wrote into the game go back to the game's own
  by themselves (at the first look with the game closed, and at every change or start), from the copies it kept in the
  tools' folder. A file that is still a mod's version with no copy is named in a banner, with how to get it back
  (re-run HarmonyRecomp's setup for that game folder); mods that change it can't be on until then. The game's settings and
  lists the loader keeps (dlc_packages.txt, harmonyrecomp.toml, a dxgi.dll of your own kept as dxgi.chain.dll) are
  edited as before. Not tried in the game yet.
  that names something replaces the short "has a different set" note (older Mod Loaders still get the note).
  Information only: everyone still plays together (HoD doesn't need the same mods).
- **Open in Explorer** in the Mod Loader's Settings: buttons that open the save file (selected in its folder), the
  game's cache folder, the game's program, the game's logs and the HoD Tools logs in Windows Explorer.

### Changed
- **The Jump Boots, the Speed Boots and engine kinds are in the shipped Enhanced Level Editor Features mod**
  (collision-shapes.hodmod version 8; not tried in the game as shipped). Its half and quarter blocks and its mirror
  tags (HIDE, AUTO, DOOR) are engine-kinds markup in its behaviour block instead of the HoD proxy's old
  `collision-shapes` and `hidden-warp` features, and it carries both boots' scripts and icons. It needs the HoD proxy
  this release ships (behaviour engine and `hodkinds 1`); levels that name the old feature ids still find it.
  (`make_hodmods.JUMP_BOOTS_IN_MOD` and `KINDS_IN_MOD` are on.)
- **CotM enemies run as behaviour scripts** (cotm-enemies.hodmod version 4; by Dana (danacrysalis), ported with
  permission; not tried in the game as shipped). The Poison Worm, Cerberus and the Skeleton Bomber, their souls and
  the Lightning Orb are Lua scripts in the HoD proxy's behaviour engine, on plain module clones: no compiled CotM code
  is built on your PC any more. The souls (116-118) and the Lightning Orb (26) are `item_slots` items at the same
  numbers, so saves keep them. (`cotmkit.SCRIPTED` is on.)
- **Nathan is now a character on the Simon character host only** (nathan.hodmod version 7). The compiled Nathan
  (his game module, clone building, and the HoD proxy's `nathan-dss` and `card-icon` features) is retired: his whip,
  Dual Set-up System cards and Tackle run as Lua scripts in the behaviour engine. He gets a free character seat at each
  start (13 when it is free), not seat 12; his cards, the Tackle and Simon's armour and sub-weapons follow his seat.
  His card icon is a `menu_icons` row, his pair texts sit in his own package's text banks, and his invisible weapon
  sprite `p_wpf0` is served as a game file so his Pluto and Black Dog effects draw with its palette.
- The HoD proxy the tools ship leaves out the compiled Nathan's code (`nathan-dss`) and the old `card-icon` feature
  (built with `HOD_RETIRED_NATHAN`). Packaging stops if the proxy still has a retired port in it
  (`tools/hodlib/proxyrelease.py`).
- The proxy's file redirects work when the tools folder is deep: replacement files and the redirect table past
  260 characters open (also through a junction or a redirected Desktop/OneDrive folder). The proxy's warning for a
  game function that differs now says the exe is not the HarmonyRecomp v0.6.0 build these tools know, not "game update?".
- By Dana (danacrysalis), ported with permission: **Shield Rod** (version 5). The rod is now added through item
  slots: the Mod Loader makes its weapon row and text at each Start in official DLC package 02 (where its sprite is),
  as before, but numbers it like any other mod's item (still weapon 0xA0, item 0xD3, when that is free; saves made
  with earlier versions keep the rod). The built row and text are the same bytes as before. Not tried in the game yet.
- **No game mod says everyone online needs it** (HoD's netcode doesn't need the same mods). The Enhanced Level
  Editor Features mod (version 4) and the Survival arena mod (version 2) lose that sentence from their
  descriptions; the Charlotte triple jump mod's text was already clean (version 5). Both are also marked "safe" for online play now (were "same-set"), so they no longer count in the set code or the missing lists (collision-shapes version 5, survival-arena version 3). The Mod Loader's plan text for Survival arena no longer says every player needs the same arena.
- By Dana (danacrysalis), ported with permission: **Nathan Graves** (version 5). His 20 cards (souls 90-110) are now
  added through item slots: the Mod Loader makes their table and text at each Start, in an installed official DLC
  package, at the same numbers as before (his code module and saves need those), and his card drops, Hard boss
  chests and DSS settings name the cards instead of numbers. His whip rows and the Tackle stay as they were. Not
  tried in the game yet.
- The Charlotte: Jonathan's leftover jump kick game mod no longer says that everyone playing online together needs
  it: HoD's online play doesn't need the same mods. Version 4 of the mod; nothing else changed.
- The built-in game mod **Extended collision (half and quarter blocks)** is now called **Enhanced Level Editor
  Features**: it runs both Extended collision and the hidden warp mirrors. Levels and settings made with the old
  name keep working.
- **AI engine version 3:** scripts that use the new AI words are a new kind of program, which older tools' games
  refuse (the enemy then keeps its own AI instead of running half a script). Enemy modules built before are flagged
  for **Build modules** again, as with any engine change; base-game copies need the HoD proxy shipped with these
  tools. A script with a variable named like one of the new words (`hit`, `room`, `scale`, `sound`, `show`, `vx`,
  ...) is refused until the variable is renamed.
- The license is now the GNU GPL version 3 or later (LICENSE.txt). A program that contains or is built from this
  project's code must be shared as open source under the GPLv3 too. Levels, music packs, enemies and mods you
  make with the tools are yours, under any terms (NOTICE.txt). Versions up to 0.5.5-SUPERALPHA stay 0BSD.
- The documentation and research data (the docs folder, the enemy behaviour summaries) are under CC BY-SA 4.0
  (LICENSE-docs.txt): credit the HoD Tools authors and share adaptations alike. The code examples in the two
  .hodmod guides are free to copy into your mods.
- By Dana (danacrysalis), ported with permission: the five CVHDmods ports (Nathan Graves, the CotM enemies, Glyphs,
  Shield Rod, Familiars) are now under Dana's MIT License, which Dana added to CVHDmods on 2026-11-25. NOTICE.txt
  has the license text and Dana's note about the sotn-decomp references. The GitHub release still leaves them out.

### Fixed
- **Soma host characters' named motions now load in the game too** (the HoD proxy takes Soma's 45 free motion
  numbers from the same template list as the Mod Loader; before, it refused every new Soma motion). Not tried in the
  game yet.
- **Character mods: a character on a character host can use its host's weapons and armour** (not checked in the
  game yet). Characters on the Simon or Soma host had no weapon and couldn't attack: the game only keeps items
  whose row allows that character, and no game row allows the new character slots. A host character's package now
  makes its own copy of the host's starting weapon (Simon's whip, Soma's starting weapon) for its slot, with its
  name in the package's own text, and its mod adds the character to the armour, sub-weapon and soul rows the host
  character may use. Both follow the slot the character gets at each start. Soma's other weapons stay closed for
  now (their art has no slot for new characters). Mod makers: `tools/charhost/equipment.py` writes it.
- **Enemies made from scratch: a projectile set to end on a hit now ends when it hits a player** (checked in the
  game). Before, it hurt the player and then flew on to the end of its life, because the game tells a projectile
  it hit a player through a different call than the one the Enemy Maker's projectile code answered. That other call
  is really the game's own wall and floor contact, so a projectile now ends there only when walls end it. A
  projectile also asks the game to ignore the enemy that fired it and that enemy's own attacks (a safeguard: in the
  game the shooter's body never ended its own projectile). Enemies with projectiles that were saved before this get
  the fix when they are saved again in the Enemy Maker.
- **Enemies made from scratch: projectiles no longer crash the game at start, and attack boxes that can't reach are
  pointed out.** A level with an enemy that has its own projectiles crashed the game while it started: the game
  loads every file in a level's folder whose name contains "dllshot", and the level carried a second copy of the
  projectile code under such a name. That copy now has another name (levels installed before are fixed when they
  are installed again). In game the separate attack box works as it should; it only hurts a player standing inside
  it, and a player is a narrow 8 pixels wide, so the Enemy Maker now warns when a frame's attack box barely
  overlaps the body: an enemy attacks players already standing against it, and a box starting only at the body's
  edge misses them.
- **HoD proxy: a rare hang with Shield Rod is gone.** With Shield Rod on, the spell code could hold its own lock
  while it waited for the game's collision lock, while another thread held the collision lock and waited for the
  spell's lock (a hit taken, DEF read or Alucard Shield heal at the same moment): the game froze. Those hooks now
  wait at most half a millisecond and skip that one read when the lock is busy, and the collision lock itself is
  never waited on for more than 20 ms (logged as "the collision lock was held 20 ms"), so no such cycle can hang
  the game. Not tried in the game yet.
- **Axe Knight copies throw axes in their own colours.** A copy with its own sprites threw axes drawn from the
  stock Axe Knight's sprite file, so they stayed in the stock colours. The HoD proxy now points each axe the copy
  throws at the copy's own sprite file before the axe is first drawn (a stock Axe Knight's axes are unchanged). The
  Dead Warrior fix below is in the HoD proxy too now. Both checked in the game (2026-11-30), and the Enemy Maker
  no longer warns that an Axe Knight copy's axe stays in the stock colours.
- **Dead Warrior copies jump the full height beside their own AI.** Its own turn (the skid, animation 2) sets
  its whole speed every frame, so a `jump` that was in the air during one lost its rise (a `jump 48` reached
  25-46 px). The vertical part is kept now while the AI's jump is in the air; the skid itself is unchanged. Needs
  a newer HoD proxy (not tried in the game yet).
- By Dana (danacrysalis), ported with permission: **Nathan's Tackle is paid once.** The game already checks and
  takes a Martial Art's MP when it starts the move, and Nathan's code paid it again, so every Tackle cost 30 MP
  instead of 15. With 15 to 29 MP it took 15 and then didn't dash (the known bug "stops dashing after an MP
  refusal", also in Dana's original). The game's payment no longer counts as a sub-weapon throw either (no half
  back with Pluto + Manticore, no extra sub-weapon with Pluto + Serpent). Not tried in the game yet.
- Idea: Dana (danacrysalis): **Charlotte: triple jump** (version 5). Her air-jump count now stops at 2. If the
  in-water flag changed between the game's jump check and the jump itself, the count could reach 3 (harmless:
  "below 2" still refused a jump, and landing reset it). Not tried in the game yet, so its builds show "not yet
  tested".
- **Mod Loader: Cancel for a Start that waits for a build.** A "Cancel the waiting start" button appears next to Start while it waits for a host library build; the wait is called off and the game is not started. A Start may now wait up to 3 hours (it was 90 minutes) for the first CotM enemies build.
- **Mod Loader: a failed Install tells the save's music note too.** The note about music the save still remembers was added after the error text and lost; it is now part of the message.
- **Mod Loader: "to update" after a replaced export** also shows for chapters installed before pack hashes existed.
- **Mod Loader: a package with its own item icon sheets is noted** (it hides the base-sheet icons mods add), the Settings folder box says what the content folder is (the folder that holds a 0000000000000000 folder), and the pane headers wrap in windows under 650 px wide.
- **Mod Loader: a broken install that still has its host library placed can be turned on** (the check no longer refuses it for missing tool code the library no longer needs); resource recipe outputs made before the seat-aware change are not reused (`resrecipes.VERSION` 2); in a mixed start the plain mods' files on disk no longer change when a mod held off in the real check would turn on with the others off.
- **Music previews are made once ffmpeg exists.** Tracks and converted packs made while ffmpeg was missing had "no
  preview" for good. Getting ffmpeg (or setting its path) in the Music tab now builds the missing previews of XMA
  library tracks and of a pack's carried tracks. The pack warning says why ("ffmpeg is missing or could not decode
  them"), names up to three tracks and counts the rest.
- **Music packs: an edited pack reaches the game.** A track's loop and volume edited in the Music tab go into the
  exported pack, but once the pack was installed the Mod Loader only offered Take out, so the game kept the
  copy installed before. The Mod Loader now marks an installed pack whose file was made again ("changed since
  it was installed") and offers **Update**, which puts the new version in at the same package number. Dropping
  a new version of a pack already in the list replaces the loader's copy instead of adding a second entry
  whose music would clash. Not tried in the game yet.
- **XMA import without ffmpeg says so.** The Level Editor's Music dialog told nothing and Play was silent; it now
  says the track has no preview here and still plays in the game, and a too-large track keeps that note beside the
  size warning.
- **Play waits for a game mod's build** (its files or host library being made) for up to 10 minutes, as the Mod
  Loader's Start does, instead of refusing at once.
- **Play skips the game mods' package sync when nothing changed** (it ran on every Play while any mod had packages).
- **The save backups** the Mod Loader and Install make before changing a chapter's music keep the newest 20.
- **Enemy Maker leftovers.** The level check now warns ahead of time that a from-scratch enemy drawn from a base
  game or DLC enemy's pictures needs that game or DLC installed on every player's PC (an error when it is missing
  here). The Mod Loader's game folder is now used when it redraws such an enemy's pictures on install (it looked
  only at the editor's game). On native Linux the game's process is found again (the system cuts process names
  to 15 characters). On an Ectoplasm copy, a colour set on one of the blob's two alternating palette rows (7, 8)
  is set on the other too (a look in the game is still to check).
- **Level identity follow-ups.** "It's the same level" (the answer to *Is this a copy?*) is now kept by the
  level's uuid, not by file names, so renaming one of the two files no longer asks again or splits them. A draft
  restored after a crash now gets the *Is this a copy?* question too. **Save as copy** removes the kept draft of
  the original (its changes went into the copy). A chapter file whose manifest leaves out the game mods its mod
  enemies need (a hand-edited `needs_hodmods`) is now refused with a message saying what to add.
- Closing HoD Tools while the Mod Loader's Start waited for a build (a game mod's native code) lost that Start
  without a word. The next time you open the Mod Loader it now says that Start was waiting when the tools closed and
  the game was not started: press Start again (it waits again if the build is still needed).
- The Skeleton Bomber (Catacombs game mod) threw its bomb from 8 px too low, and measured how near you are from
  there too (the bomber itself was fixed in 0.5.0). Its module is built again the next time you start with the mod.
- The Extended collision game mod's thanks to REDRUM now names the right Discord server, HarmonyRecomp's
  HarmonyRecomp server (it said HarmonyDecomp). Version 2 of the mod; nothing else changed.
- The Mod Loader now tells you clearly when installed chapters or music packs need more sound memory than the
  game has: a warning bar at the top names them, with a button that turns the Bigger sound memory game mod on at
  the size they need (or sets it to that size). It also asks right after an Install that put such a chapter in,
  and before Start the game. Chapter rows show whether their music's need is met. The sound memory estimate under
  the packages is no longer grey and easy to miss.
- **Legion copies with "only my AI"**: their corpse parts could be broken, but nothing fell off and the core never
  opened, while the copy kept sending dead men. That mode skipped Legion's own code that breaks the parts off; the
  AI engine now calls it. Tried in game: the parts fall and the core opens. The AI engine changed, so every cloned
  enemy's modules need Build modules again (the Enemy Maker flags them).
- The level check no longer says a clone of Legion, Beelzebub, R. The Count or Ryukotsuki crashes beside another of
  them: clones have their own code address (tried in game: a Legion clone beside a stock Beelzebub). Variants still
  count.

### For developers
- **WASM compiled tier: wamrc builds, and the offline benchmark is in** (`tools/wasmtier_bench`, dev only). WAMR
  2.4.6's `wamrc` builds from source against the tools' own LLVM 20 (60.5 MB, 23 MB zipped). On the benchmark mod's
  compute work, WAMR's AOT tier with gas runs 6.7-17x faster than wasm3 offline; host calls are a little slower.
  Nothing ships yet: the in-game benchmark and boot checks come after the proxy's AOT runtime (plan
  WASM_LOADTIME_COMPILE.md §9, which also names a needed patch for loading AOT code on Windows).
- **HoD proxy: the compiled Glyphs, Shield Rod and Familiars are gone (K7 C1-C3).** Their side-by-side game checks
  passed and the built-in mods run as behaviour scripts (Mod Loader 08b5594), so `glyphs.h`, `shieldrod.h` and
  `familiars.h` and their rows and thunks are deleted; every generic call they had moved earlier stays (A1).
  Nathan's port stays until H6. A Start that still names one of them is logged and ignored. The proxy that ships
  these mods needs the behaviour engine: the tools' release build (`tools\hodproxy\build.cmd`) doesn't compile it
  yet. Boot DLL `work\behaviour_dev\out\k7_retired_proxy`; not yet tried in game.
- **Familiars (Lua): a test switch for the Sword Brothers check.** The proof's settings key `debug_no_wheel_strikes`
  (true or 1; default off) lets the wheel play but makes no strikes, so a game check can tell the wheel's hits from
  the other hits in the run. Offline tests cover it.
- **Familiars (Lua): Sword Brothers strikes go out at once, as the compiled ones** (K7 C3). Runner 9's penned check
  showed the Lua wheel about one hit short per enemy (near enemy 7 vs 8) with the same damage per hit. Its strikes
  carried their enemy as a target, which makes the engine wait for the next update before trying them; a strike aimed
  at a box found when it is released now goes without a target and is submitted at once. Per-sword keys (plan G10)
  are not needed. Offline check: every wheel strike is made at once at its enemy's box. A re-check in game confirms it.
- **HoD proxy: a scripted enemy's shots no longer crash the game when they end** (the scripted CotM build crashed
  about 6 s in). The proxy gave each declared module a copy of its vtable 309 slots long, as enemies' are, but shot
  modules' vtables are 356: the game deletes a shot through slot 355, which read the next declaration's copy (still 0:
  a call to nothing). The templates now carry their vtable length (`vt_slots`: enemies 309, the shot templates 356),
  shot copies cover all of it in blocks of their own, and a vtable that looks longer than its copy gets no copy (one
  log line; the object keeps its own). Checked on the real modules: each vtable ends exactly there. Not yet tried in game.
- **Glyph proofs claim their glyph** (K7 C1: the `glyphs-behaviour` package played the cast but nothing happened). As a
  package, the Mod Loader adds each glyph item's row pre-claimed "refuse", and only the mod's own `hod.claim_skill`
  upgrades it; `proof-refectio`, `proof-arma-custos` and `proof-refectio-wasm` never claimed, so the cast was refused
  before their handlers. They now claim it at load ("handled", no MP cost); their handlers run as the cast's
  notification. Shield Rod's and Familiars' proofs have no cast handler and need nothing. Dev packages rebuilt; an
  offline test reproduces the package case.
- **CotM enemies: a scripted dev build for the side-by-side check** (`make_hodmods.py --only cotm-enemies --cotm-scripted`, version 4, never shipped or committed). It is the mod without compiled code: the behaviour scripts with their old options as field lines (spec v0.30), the souls 116-118 and the Lightning Orb as `item_slots` items at exactly those indexes (the Mod Loader gives an item the index its own mod pins, `itemslots.PINS`), and plain `module-clone` recipes for all ten modules in the kit package and the enemy kit (Cerberus without its slot-103 word). A mod with an `enemy_kit` may now have both packages and `item_slots`. The default build is unchanged, byte for byte in its manifest. Tests: `hodlib/test_cotm_enemies_mod.py`, `modloader/test_itemslots.py`, `hodlib/test_modpackage.py`.
- **HoD proxy: host character Shanoa** (template `host:shanoa`, 79dd068): `gen_charhost.py` lists her (five templates),
  with a new optional template fact `slot_accept`: what the script-state slots' vtable copy answers to a native attack
  request. Her slot donor (state 38) answers yes, the other templates' donors no, so hers points at her own "no"
  (rva 0x1CC48, checked in her image and in each seat's clone; a seat whose code differs is refused). Boot DLL
  `work\behaviour_dev\out\hosts5_proxy`. Not yet tried in game.
- **Behaviour mods: a `held` rule's phase field is data (audit A5).** A host character's `held` rules no longer write
  ctrl +612 (2 while held, 3 at the release) for every character; a rule writes a phase only when it names one:
  `"phase": {"field": "<a ctrl i32/u32 field of the host template>", "held": n, "release": n}` (Nathan's would be
  `attack_phase`, 2 / 3). The game toggles +612 itself during the spin (runner 7), so the spin doesn't need it. Spec
  addendum at the end of BEHAVIOUR_API_SPEC.md; harness `test_charhost` 116. The Mod Loader's `behaviourmod.py` must
  accept the optional `phase` key before a package can name it (owed). Boot DLL `work\behaviour_dev\out\a5_hosts_proxy`.
- **HoD proxy: host characters Maria and Charlotte** (templates `host:maria`, `host:charlotte` from the character-host
  sessions' JSON, 7c9257d / 03938f6): `gen_charhost.py` lists them with their code fingerprints (constructor, TryHurt,
  no-floor; Charlotte's attack-state start-motion function too) and `charhost_templates.h` is regenerated (four
  templates; `attack_phase` in each). Boot DLL `work\behaviour_dev\out\hosts_heldfix3d_proxy`. Not yet tried in game.
- **Behaviour mods: `hod.body_override` palettes work** (runner 7: the Speed Boots aura showed nothing). The proxy
  applied a palette only below the highest row the game itself drew on that body this stage, so with Soma always on
  row 0 every palette from 1 up was dropped silently. Any row 0-255 now applies (a player's .col bank has 256 rows;
  rows past a character's costumes may draw black). Remapped frames still go only to frames the game drew on that body
  this stage (no frame count is known in memory). A value the draw can't use is logged (first time, then at powers of
  two). Spec: `draw_body`'s return value is ignored by design; only `body_override` changes the draw. Not yet tried in game.
- **HoD proxy: host characters' vtable words really change now (held-spin fix 3).** The runtime maps a module's image
  read-only, and the proxy's guest store swallowed the fault, so the clone's setState word stayed stock and the held
  spin never ran (runner 7: the page's protection was PAGE_READONLY; with the word written by hand the spin worked).
  `hubcore::wr_image` makes the word's page writable for that store, puts the protection back and reads it back; used
  for the setState word (install and per-update re-install), the martial-query word and the voice cue word. A write
  that still fails is logged. Harness `test_charhost` 110 (a read-only page case). Not yet re-tried in game.
- **HoD proxy: K7 prepared (the compiled ports' retirements, C1-C4).** A dev build with `-DHOD_RETIRED_GLYPHS`,
  `_SHIELDROD`, `_FAMILIARS` or `_NATHAN` leaves that port out (its include, rows and thunks); each alone, C1, C1+C2,
  C1-C3 and all four build. Found on the way and fixed: `shieldrod.h` called the settings reader through `glyphs.h`'s
  re-exports, and `features.h` / `familiars.h` got `gamecore.h`, `bh_gamefacts.h` and `bh_art.h` only through the
  ports' includes, so deleting `glyphs.h` (C1) would have broken the build. The default build is unchanged (every
  PE section byte-identical). Each port is still deleted only after its side-by-side game check passes.
- **HoD proxy: a shot-module pool for any mod** (the Mod Loader's A1/A2 "proxy follow-up"; now game-tested, see docs/research/TEST_STATUS_INDEX.md).
  `hodmods\modules.txt` shot lines take names of 1-24 letters or digits (`dll/shot/dllshot<name>.dll`, was 3-12); a
  clone line may name its clone slot as a fourth field (`|0x8XX00000`, one of the 32 slots); one module name offered
  by two different lines, or one slot by two modules, registers none of them (no list-order winner); at most 32 shot
  modules. New marks `hodshotmodules 3` (the tools write the slot field only when it is there: older proxies refuse
  such a line) and `hodshotpool 32`; `hodshotmodules 2` and `cotm` stay. Rules in `tools/hodproxy/modlines.h`, test
  `tools/hodproxy/test_modlines.cpp` (29). Boot DLL `work\behaviour_dev\out\shotpool_proxy\dxgi.dll`.
- **HoD proxy: held rules, second fix (the spin still played as a tap):** the setState word is read back after it is
  written (the install line shows the read-back) and checked at every update of the seat's player: a word that reads
  the stock function again (the module image written again after the set-up) is re-installed and logged; any other
  value is logged once and the rules are off. The thunk logs its first call after each install and each of its silent
  exits once (no stock function known, not this machine's player, no rules), so a failing spin shows why in
  hodproxy.log.
- **HoD proxy: field lines replace the compiled CotM enemy options (spec v0.30, audit A2):** a mod's enemy writes its
  own numbers as `field <id> <moment>[:before|:after] <name> <op> [value]` lines (moments setup, activate, died,
  death_start, death_beside, after_think; ops set, or, clear, copy), checked against the generated template table
  (`tools/enemyhost/templates/*.json` -> `behaviour/bh_enemy_templates.h`, new parser `behaviour/bh_fields.h`) and
  written by one function at each moment. The options `poison_touch`, `floor_walker`, `no_collision_dying`,
  `hide_layers` and `no_corpses` are refused by the proxy now (the Mod Loader translates them for one release); the
  Bat sync is `bat.json`'s own line and the shot ends are the templates' recipes. Small writes are checked byte-exact,
  so `floor_walker`'s settings, `no_collision_dying`, `sprite.ground` and the hit absorb now really write (they never
  did in the game since CotM part F). A template matches only when the clone's think and its code words are the
  template's. `e.<name>`, `s.<name>`, `hod.get` and WASM `get_num` (now also for enemies and shots) read the
  catalogued fields; `s.state`, `s.dir`, `s.wall_left`, `s.wall_right` keep their names. Mark `hodfields 1`. The
  golden test (8 recorded files) passes on the new code.
- Mod Loader (audit A8): a mod's description says what its art is without the optional ROM in the mod's own words
  (rom-sprite's fallback `note`, `resrecipes.fallback_note`), not from a table of glyph names in the loader; with no
  note, "the mod's own art".
- **Dev-only behaviour twins of Glyphs and Shield Rod (plan K7 C1/C2):** `tools/make_dev_behaviour_mods.py` writes
  `work/my_hodmods/glyphs-behaviour.hodmod` (Refectio and Arma Custos as the Lua proofs) and
  `shield-rod-behaviour.hodmod` from `tools/modloader/builtin/<id>/mod.json`: the built-in mod's items (new UUIDs),
  chests, resources and rom-sprite art, the compiled features' settings as the data file, `needs` behaviour. They are
  for the side-by-side game checks that retire `glyphs.h` / `shieldrod.h`. Not shipped. Shield Rod's `spells.bin` is a
  behaviour bin made at each start by the compiled feature's own `shield-rod.dat` recipe. Test `tools/modloader/test_dev_behaviour_mods.py`.
- **Behaviour mods: enemy field lines (spec v0.30, audit A5).** An enemy's `"fields"` (up to 32 lines
  `"<moment>[:before|:after] <name> <op> [<value>]"`) are checked against the HoD proxy's generated enemy catalogue
  (`tools/enemyhost/catalogue.json`: field names, types, element counts, array ranges, ops, moments), and the
  template names for `base` come from it too, no longer a list in the loader. The five old options (`poison_touch`,
  `floor_walker`, `no_collision_dying`, `no_corpses`, `hide_layers`) still work for one release: they become their
  field lines (spec v0.30 F, logged). The loader writes `field` lines only for a HoD proxy that carries `hodfields 1`.
  For an older proxy it writes today's option lines, and a mod with its own `fields` can't be turned on. Both release
  kinds now ship `tools/enemyhost`.
- **One command runs every in-page browser suite:** `tools/run_suites.py [name words] [--timeout S] [--list]` starts the
  Level Editor server and headless Edge on free ports, runs each `tools/editor/static/tests/*.js` (plus
  `musicpacks_api.py` and `test_modview_page.py`), prints pass/fail per suite, skips the suites that need the
  player's game files when `paths.json` has none, stops what it started by PID, exits 1 on any failure and writes
  `work/suite_report.txt`.
- **The four suites it found failing pass again** (no editor bug among them): `full` answers the keep-or-renew-UUID
  question a save of a saved level asks since that came in; `gimfields` tests "a newer editor's format is kept" with
  `levelFormat() + 1` (format 9 is this editor's own now); `collnames` follows the collision shapes change (boxes
  carry x0/x1, Extended collision's blocks are listed under Shapes, one heading per shape mod); `musictab`'s previews
  run because the runner starts Edge with autoplay allowed (muted). The runner also deletes the files a suite lists
  as created (`full` refused its next run over its own `full_test` level).
- **Item slots: an item can name the official package its table goes in** (`"package": N` on an `item_slots`
  entry, ITEM_SLOTS_SPEC.md §5), for items with files of their own next to their row (a DLC weapon's sprite is looked
  up in the package of its row). That package must be able to hold the table, else the mod can't be on; two items of
  one table naming different packages keep their mods off. Shield Rod uses it and left `itemslots.PINS` (its old pin
  is taken over, audit A3); the shield-rod mod builds a weapon item instead of its own `weaponset_dlc02.dat` and text.
- HoD proxy (Familiars G6, G7, G7b/A4, G8; not tried in the game yet): behaviour scripts can ask whether a player
  is poisoned, cursed or stoned (`hod.has_status`) and cure it the way the Remedy item does (`hod.cure_status`, at the
  player's next drain, only a status the player has); make the skill object the game's factory would make for their
  player, without a cast pose or MP (`hod.cast_skill{player, kind, index, level, x, y, dir}`, only from that player's
  own update); send the game's soul-steal orb from an enemy to their player (`hod.soul_orb`); and ask whether any
  handle's object still exists in the game (`hod.exists`). `hod.skill_power` and `hod.add_mastery` now take every cast
  kind, from the game's own cast-kind table (read from the exe: weapon, subweapon, soul, dark_magic, spell, glyph,
  spirit, beast, weapon_skill, martial_art, union; the new names are in `hod.cast_kinds`; `add_mastery` only for the
  kinds the game counts mastery for). Fixed: the handle `hod.spawn_shot` returned went stale at the next frame (the
  shot's own spawn event replaced it); it is kept now, as are `cast_skill`'s and `soul_orb`'s. WASM imports
  `has_status`, `cure_status`, `cast_skill`, `soul_orb`, `exists` (wasmcheck updated).
- Familiars as a Lua behaviour mod, first part (offline only; not tried in the game yet, the compiled feature
  stays on): `tools/hodproxy/behaviour/proof/proof-familiars/` re-creates Dana's Familiars (familiars.h) from a
  script and data: all five follow and draw (Alucard's own body sprite, depth 40000, list 5), the four fighters
  target and strike, Sword Brothers with its combo, MP and online announce, copies from the save, soul steal; it uses only
  built engine calls (G1, G2, G9, G3, G5, G11). Still stubs, marked TODO in the script: the Faerie's status cure
  (G6), her Heal object and fallback (G7, G7b), the soul orb's look (G8), per-sword repeat keys (G10).
  `offline/engine.cmd` runs it in the real engine against a mock game (105 checks: power, angles, sword poses and
  the Faerie's animation steps against familiars.h's formulas and the art recipe's own frame map, draws, strikes,
  combo, wheel budget under 100,000 Lua instructions a frame at 15 fps) and checks its behaviour block and calls
  with the Mod Loader's rules. The new calls are listed in HODMOD_REFERENCE_FOR_AI.md 10.3.
- Familiars as a Lua behaviour mod, second part (offline only; not tried in the game yet, the compiled feature stays
  on): the Faerie now cures poison, curse and stone (`hod.has_status`, `hod.cure_status`) and casts Charlotte's Heal
  (`hod.cast_skill`), with the skill's power through the game's recovery when no Heal object is made
  (`hod.skill_power`); the Ghost's soul steal sends the game's orb and heals when it arrives (`hod.soul_orb`,
  `hod.exists`; at most 180 ticks). Only the per-sword repeat keys (G10) are left, decided at the first game check.
  `offline/engine.cmd`: 136 checks. `make_hodmods.py --familiars-lua` (or `FAMILIARS_LUA = True`) builds a dev-only
  test build of the Familiars mod with the script in place of the compiled feature, for the side-by-side game check;
  the default build is unchanged. HODMOD_REFERENCE_FOR_AI.md 10.3 lists the five calls and the new `hod.cast_kinds`
  names.
- **Resource recipes: `module-clone`, one clone of an official DLC module for any mod** (audit A2; now game-tested, see docs/research/TEST_STATUS_INDEX.md). Params name the template, the clone's name and slot, and what changes by name only: the template's own
  strings (`strings`) and its one-number code words (`set`, e.g. a shot's `shot_id`, a soul's `soul_id`), from
  template data in `moduleclone.TEMPLATE_STRINGS` / `TEMPLATE_WORDS` (`moduleclone.clone_spec`). All ten CotM enemy
  modules come out byte for byte the same from such params (their compiled port's Cerberus word aside). Enemy clones
  go in the enemy kit, shot clones in a package's `dll/shot/`; the old `cotm-enemy-modules` / `cotm-kit-modules` kinds
  still work.
- HoD proxy (spec v0.30 A2, first piece; nothing in the proxy uses it yet): the DLC enemy and shot module templates
  are data now. `tools/enemyhost/templates/*.json` (the base catalogues `enemy.json` and `shot.json`, and `bat`,
  `legion`, `legion_body`, `zombie_soul`: think rva and its 8 code words, hit flag, allocator, "end now" slot, named
  fields behind pointers and arrays, the Bat's own sync line, the shot end/die recipes, zombie_soul's `dir` sign) go
  through `tools/hodproxy/gen_enemy_templates.py` (fingerprints checked in the recompiled modules when they are in the
  checkout; `--check` in run_all) into `behaviour/bh_enemy_templates.h` (plain tables, lines pre-parsed) and
  `tools/enemyhost/catalogue.json` (names, types, counts, array sizes, kinds, recipes, signs: what the Mod Loader
  validates `fields` against). The golden "writes per moment" of the old enemy options are recorded
  (`work/behaviour_dev/test_bh_fields_golden.cpp`, `golden/a2_*.txt`, the thunks copied verbatim out of features.h by
  `extract_features.py`; 8 fixtures) before that code is replaced. Found while recording: the proxy's `block_ok` refuses
  fewer than 4 or more than 4096 bytes, so `floor_walker`, `no_collision_dying` and the hit absorb never wrote in the
  game; the field lines will (the Skeleton Bomber walks floors for the first time after the rest of A2).
- **Item slots: a mod can move an item off the loader's pin list** (`itemslots.PINS`, audit A3). An item_slots item
  whose mod pinned its tested index before takes that index over (until then the registry keeps the dropped pin's
  index held, never given to another item), and the save remap files the save's pin entry under the item
  (`former_pins` in item_slots.json, `saveremap.rename`), so saves keep the item. No mod uses it yet: Shield Rod and
  the CotM enemies switch next.
- HoD proxy (Familiars G3, G5, G11; not tried in the game yet): behaviour scripts can list the enemy hurt boxes the
  game registered in the last 100 ms (`hod.enemy_boxes{x, y, hw, hh [, enemy]}`: bounds, rect/circle/quad, the guard
  bit and a body-part number, nearest first, up to 64; as the compiled familiars' cache), read how many copies of an
  item this machine's save holds (`hod.owned(p, item)` or `(p, kind, index)`), and aim a strike at an enemy
  (`target = e, min_y = n` on `hod.strike`: at each of the game's collision steps the strike re-centres on that
  enemy's nearest box and lands, or waits up to its life, as the compiled familiars' contact hits). WASM:
  `enemy_boxes`, `owned`, `strike_target`. The box table (`behaviour/bh_boxes.h`) is filled only for mods that use it.
  Spec: "Familiars G3, G5, G11" at the end of BEHAVIOUR_API_SPEC.md; tests in test_bh_game (550).
- HoD proxy (Familiars G1, G2, G9; not tried in the game yet): behaviour scripts can draw frames of a player's own
  body sprite file (`hod.body_sprite(p)`, as the compiled familiars draw the frames appended to Alucard's file; no
  resource swap, a frame past the file's count draws nothing), read `p.body.frame` (the frame the game drew last) and
  `p.character` (the character id, host seats included), and place a draw with `depth` and `list` on `hod.draw` /
  `hod.draw_quads` (never below the body's own; lists 0-6). WASM: `body_sprite`, `draw_placed`, `draw_quads_placed`.
  The global `tick` handler (p == nil) was checked offline to run once per 1/60 s of frame time. Spec: "Familiars G1,
  G2, G9" at the end of BEHAVIOUR_API_SPEC.md; tests `test_body_art` / `test_body_wasm` in test_bh_game (510).
- HoD proxy (audit A1, A3): the generic helpers the engine shares moved out of the Glyphs and Shield Rod ports,
  unchanged: guest memory, objects, settings reader and base-game addresses to `gamecore.h` (`gc::`), the sprite
  loader and draw to `behaviour/bh_art.h`, colliders, stage size, player list, sound and bank functions to
  `behaviour/bh_gamefacts.h`. The engine includes no mod port for them any more (K7 can delete a port). The
  modules.txt shot rule is generic for 3-12 character names (`dll/shot/dllshot<name>.dll`), the seven Catacombs names
  are no longer listed in the proxy, and the proxy logs the new mark `hodshotmodules 2` (`hodshotmodules cotm` stays
  one release).
- HoD proxy (engine kinds K2-K4, spec v0.28): `collshapes.h` is table driven: per-shape `mode/top/bottom/left/right/
  standin` tables built at boot from `HOD_FEATURE_DATA\kinds\collision_shapes.txt` (v1 bodies refused otherwise), one
  immutable code table per stage (`room_row` -> `slot[row][code]`), published at the stage enter by the stage's name
  (game state +0xFC3, Survival index 0: what `sub_82593438` picks in the next update, before the stage loads). Log
  lines `kinds: collision_shapes on (stage <name>: N shapes from <mods>)` / `off (<why>)` / `kinds: warning: ...`;
  mark `hodkinds 1`. Hub rows `gimmick-tags` (table-driven `hiddenwarp.h`, `kinds\gimmick_tags.txt`) and `menu-icons`
  (`cardicon.h`, `kinds\menu_icons.txt`, per-character frames; `card-icon.txt` still read with `card-icon`).
  `hidden-warp` and `HOD_COLLSHAPES=1` stay one release with ELEF's tags and six blocks. Tests:
  `test_collshapes.py` 55 (golden: the old six-block ports, frozen in `test_collshapes_ref.h`, equal the table ports
  with ELEF's six markup entries bit for bit, 1.6M comparisons plus object paths; per room, override bytes, the
  shared vector file `collision_shape_vectors.json` byte for byte, each kind against the spec table, a kinds.py-written file, 33 parser refusals).
- HoD proxy (character host, spec v0.29): **a named motion's `"loop"` now applies** (true loops, false plays once),
  a script state can have an optional `motion_end(p)` handler, and a host character's `characters.json` entry can
  give `"held"` rules: a native attack kept going while its button is held, with its own motion (the generic form of
  Dana's hold-to-spin; the host Nathan's held whip spin is two such rules). A script state entered straight over
  another one now runs the first one's `exit`. The proxy log names each feature's hooked rows (`features: rows of
  ...`). Offline only; the Mod Loader must pass the `held` key.
- wasm3 (behaviour engine): a WebAssembly divide or remainder now costs 900 gas units (20 adds) instead of
  upstream's 36,000 (800 adds), which allowed only about 2,500 divides per handler.
- HoD proxy (behaviour engine, CotM plan part E): **scripted enemies and shots can set their sprites**
  (`hod.enemy_sprite`, `hod.shot_sprite`), start a boss fight's music (`hod.enemy_boss_start`), and let the template's
  own death run beside a death sequence (`dying` answers `template = "beside"`, with the new option
  `own_shots_only`), so a scripted Cerberus brings the chest at once. Also enemy fields `on_floor` / `wall_left` /
  `wall_right`, shot fields `state` / `wall_left` / `wall_right`, `hod.shot_end(s, "die")` and `hod.shot_mode`. The
  proxy keeps a Bat-template enemy's sprite in step when its think is the script's. Offline only.
- HoD proxy (behaviour engine, CotM plan part D2): **behaviour scripts can run the souls' and spells' shots**. A
  `shot` line now also covers shots the game's skill factory makes (the CotM souls, the Lightning Orb), with a new
  shot template `zombie_soul`. New for scripts: `s.owner` (the casting player too), `s.level`, `s.struck`, `s.dir`,
  `s.ends`, `hod.shot_place`, `hod.shot_keep` (a hit doesn't end the shot), `hod.shot_end` for `zombie_soul`, and
  `hod.spawn_shot` (a shot owned by the caster, as the orb's bolt pieces). Offline only; the game checks are listed in
  `COTM_ENEMIES_BEHAVIOUR_PLAN.md` D2.
- HoD proxy (feature hub): **room for 256 hooked game functions** (was 64; the hooks every feature lists now name 64
  distinct functions, so the next one would have turned the whole hub off). The offline hub test boots 200 hooks and
  checks that 257 turn the hub off cleanly.
- HoD proxy (behaviour engine): **`character <name> <seat> <template>` lines** in a mod's behaviour.txt (spec v0.23 B)
  are read (before, any such line refused the mod). A seat 12-15 is one mod's; that mod's skill claims reach only
  players whose character id is one of its seats, read from the player module's id function (`li r3,N; blr`, never
  called); other players get only its added rows' defaults. `hod.character` and `filter = {character}` come with H5.
- Character slots: **any official player module can be a seat's template**, not only Simon's (Nathan's clone).
  `xexclone.official_clone` unpacks a retail (encrypted, compressed) module with hodxex.exe and rebases it to a seat's
  base; `enemyclone.clone` takes a `max_image` (None: no limit) because Alucard's image (0x90000) is larger than an
  enemy clone slot, and the seat slot is checked by `playermodule.placement` instead. `playermodule.find_id_vtable`
  finds the module's player vtable, the one whose entries 143/144 point at a `li r3,<id>; blr` (Soma 0x2E50 id 1,
  Alucard 0x2DA0 id 2, Jonathan 0x2E18 id 3, Shanoa 0x2D50 id 6, Charlotte 0x2EA0 id 7, Axe Armor 0x26C0 id 16, Simon
  and Nathan's clone 0x28E8); exactly one must match or it refuses. `playerhost.build(id_vtable=)` passes it on. A
  seat-13 host library built from Alucard's module (id 2 -> 13, call table inside seat 13's slot) in 24 s offline;
  the game check (G2) is still owed. Tests: `test_playerhost.py` (official_templates).
- Character host: **Simon's template data** (`tools/charhost/templates/simon.json`, piece H2 of
  CHARACTER_HOST_DESIGN §12), the `host:simon` catalogue entries the HoD proxy's engine and the host build will read:
  the module and def with their shas, the per-seat patches (id, body sprite, voice banks, damage cue) with their stock
  bytes and room, the controller and movement fields, 16 script-state slots (37 and 38-52, one `state_replace` of
  state 37), the `native_off` groups, the martial-art `command`, the motion table and the native state hooks. Every
  function is fingerprinted with the engine's own `code_sig` (lis immediates masked), so one entry holds in every
  seat's clone. `tools/charhost/template.py` checks the schema, and the bytes against the installed module. Tests:
  `test_template.py` (114 checks, with a seat-13 clone and the engine's own signature). Not tried in the game yet: the
  owed runtime checks C1-C9 are listed in the template.
- Character host: **the host build** (piece H3 of CHARACTER_HOST_DESIGN §12). `tools/charhost/build.py` makes a
  seat's host module from the player's own copy of the template's module (Simon's dllSimon.dll, DLC 15): checked by
  its sha, unpacked and rebased to the seat's base, checked against the template, then only the template's
  fixed-length data patches (id `li r3,<seat>`, body sprite, voice banks, damage cue at their per-seat names), each
  refused when its stock bytes differ, and checked again; no code of ours in it. One build per (seat, template) serves
  every markup character: the cache key is the template, its module's sha, the seat and the tools' build code.
  `playerhost` gains the character host side: `hosts_of_mod` (the manifest's `characters` + `behaviour.characters`
  hosts), `ensure_host`/`pending_host` (background build, cached with its clone), `place_host` (the clone becomes
  the package's `data/player/dllTest<seat>.dll`, its library and description beside it; another seat's host files
  are taken out, a carried module never) and `status` for host characters (the proxy's seat mark, the template
  module installed, a seat that already has a player module refused). `enemyproxy` lists a host with its seat's usual
  modules.txt line and keeps its `host` fields. A real seat-13 Simon host library built offline (call table inside
  its slot); the game check is owed. Tests: `tools/charhost/test_build.py`.
- Character host: **Soma's template and host build** (H2 + H3 for Soma, piece H8 of CHARACTER_HOST_DESIGN §12,
  from SOMA_TEMPLATE_RE.md). `tools/charhost/templates/soma.json` (`host:soma`): the base game's
  `data/player_dll/dllSoma.dll` (no DLC needed) and record 0 of the 6-record `player_default.def` (the def-clone keeps
  that one 340-byte record, count 1: the template's new `def.cut`), 13 script-state slots (40-52) through a replaced
  state 39, the body sprite at `ch<seat>` (its path holds 31 characters), the full 19-character voice bank, the 78
  voice cue names renamed `VX_SOM_` -> `VX_C<seat>_` in place (new patch kind `string_prefix`), and the `native_off`
  groups bullet, weapon_x, weapon_y, action_53 and **guardian** (new kind `clear_bits`: ctrl+528 bit 0x80 cleared
  once after init; `required`, so a mod's Soma character always has it off, since state 39 is the guardian pose).
  **The id fix (critical):** Soma's id entries 143/144 point at the module's shared `li r3,1; blr`, which 32 other
  places use (states' accept-attack slots and more); writing the seat's id over it would have changed them all. The
  template's new `id_stub` patch puts a private `li r3,<seat>; blr` into an unused 2-word gap (rva 0x21468) and points
  the two vtable words at it, the shared function untouched. Simon's path is unchanged. A guard now refuses to patch
  any id function that data outside the player vtable refers to (`playermodule.shared_id_refs`; of every official
  player module only Soma's is shared): `playermodule.patch_id` (also the character-slot path) and the template's
  image check. `template.default_module` and the Mod Loader's
  host reader find base-game modules (`data/...` from the game data next to the exe). Seat clones 12-15 build and
  check offline; the game check (S6) is owed. Tests: `tools/charhost/test_soma.py`.
- Character host: **Simon's gravity value as measured in the game.** `simon.json`'s `jump_g` (ctrl+708) stock is
  580.0, not the 313.6 read from the module's constructor (init writes it later), and the game check C5 showed it
  is gravity: default 580.0, range 145.0-1740.0, tagged game; C5's text now says 580.0 and 1160.0 (2x).
- Character host: **the compiled program and the Python package ship `tools/charhost`** (`build_exe.py` PACKAGES and
  DATA `charhost/templates`, `make_package.py` TOOL_DIRS without its tests; `charhost` is now a regular package), so the Mod Loader's host builds and
  status work outside the checkout. Tests: `test_make_package.py`.
- Item slots (character slots S8): **fixed items** (`itemslots.FIXED`), built-in items whose index never moves
  (Nathan's cards, which his compiled module compares by id; soul 101 inside them is reserved, a placeholder in his
  table), and a **`martial` kind** (martial arts, type 12). The game reads martial arts from the base table only, by
  its header count, up to index 99; a character's list shows at most 5. The Mod Loader's step appends them to
  `data/player/martialartsset.dat` and their text to the base banks; Nathan's Tackle (11) and whip rows
  (weapons 0x91-0x92) are pins (ITEM_SLOTS_SPEC.md §6, §10d). Tests: `tools/modloader/test_itemslots.py`.
- Mod save data, the Mod Loader's side (docs/research/behaviour_api/MOD_SAVE_DATA_DESIGN.md; §9 items 9-15 are this
  build's decisions): `tools/hodlib/modstores.py` keeps each behaviour mod's store per game profile next to the game
  save (`<content root>\hodmods\<uuid32>-SAVES\<profile>\store.json`), so every HoD Tools install that plays the
  save sees the same mod progress. It reads and checks the store file (header + data, CRC-32), takes the shared
  `store.lock` for every action and refuses while any game runs, lists stores (with "not installed here", set-aside
  stores, damaged files and "may belong to another save"), and does View, Export, Import, Clear, Restore, Delete and
  the remove dialog's "Also delete its save data", each with a backup zip in `hodmods\_backups` first. The start
  writes `behaviour\stores.txt` and the `uuid` / `store_from` / `debug_store` lines of `behaviour.txt` only for a HoD
  proxy build that keeps stores (mark `hodstores 1`); a `.hodmod` behaviour block may list `store_from` (up to 4
  other mods' UUIDs). The Mod Loader uses it at each start, in "Delete" of a game mod ("Also delete its save
  data?", off unless the player says OK) and in a new "Mod save data…" window under "Clear chapter save data…"
  (`/api/stores/*`). The proxy's part is still to build, so until then stores are off and nothing is written.
  Tests: `tools/hodlib/test_modstores.py`.
- `tools/hodlib/charseats.py`, the character seat registry (docs/research/CHARACTER_SLOTS_DESIGN.md §3, piece S1):
  new characters get game ids 12-15 (16 is the base game's hidden Axe Armor) at each start, by character UUID. Nathan
  is pinned to 12 for the next release only. The others go in UUID order, each to its preferred seat when free, else
  the lowest free one; a mod is seated whole or not at all, so the seats depend only on the set of characters that
  are on (the same on every PC with that set). It also reads a mod's `characters` block, refuses bad entries (no
  UUID, seat 16, a pin from a non-built-in mod, one character in two mods), resolves `{"character": uuid, "as":
  "id" | "bit" | "index" | "base"}` references and writes `identity.json` `numbers.character`. Not wired into
  the Mod Loader yet (after UUID piece C1). Tests: `tools/hodlib/test_charseats.py`. The documents now say seats
  12-15, not 12-16 (piece S0).
- Character slots piece S3, seat-aware recipes (docs/research/CHARACTER_SLOTS_DESIGN.md §3, §8): the `def-clone`
  recipe takes an optional `seat` (12-15) that writes the id at +0x04 and `Test<seat>` at +0x6C (the module's name);
  the `nathan-menu-art` kind takes the same `seat` and names its four textures `NN = seat - 1` (Nathan's seat 12
  gives the same bytes and names as before). A package whose recipes name two different seats is refused, and the
  seat is part of every build cache key, so a set of seats that comes back is not rebuilt. The module's own id
  function is piece S4's. Tests: `tools/hodlib/test_seat_recipes.py`.
- The record of which numbering a save is in (`numbers.json`, UUID piece C2) now sits next to the save, in
  `<content root>\hodmods\_profiles\<XUID>\`, so every HoD Tools install that plays one save remaps it from the
  numbering it is really in. An older copy in the Mod Loader's data is moved there once. The start's save check,
  and Export / Import a save, hold the mod saves' lock: they are refused while a game runs or another install holds
  it.
- Character slots piece S6, the save move (docs/research/CHARACTER_SLOTS_DESIGN.md §5): at each start the Mod
  Loader moves a character's 290 bytes of progress per profile save when its seat (id 12-15) changes holder. The
  old holder's rows go to its mod's save folder (`<content root>\hodmods\<mod>-SAVES\<XUID>\character_rows.bin`,
  with a check and the save's item numbers), the new holder's come back with its equipped items and mastery
  following their item numbers (or start empty), and the selected character goes to Soma when its seat changed.
  It runs in the same write and backup as the item remap; a damaged rows file refuses the start with the save
  untouched. Nathan is moved like the others: with him off his progress waits in his mod's folder and comes back
  byte for byte. Not tried in the game yet. Tests: `tools/hodlib/test_charsave.py`.
- Character slots: S1's hooks and piece S2 (docs/research/CHARACTER_SLOTS_DESIGN.md §3, §8). A mod's
  `characters` block (`uuid`, `name`, preferred `seat`, `pin` for built-in characters, and the `package` and `def`
  recipe that make the character's record) is read by `hodmod.py`; a character reference
  (`{"character": uuid, "as": ...}`) goes wherever an item reference may, is checked with the seats the mod was made
  with, and `check(seats=)` resolves it to this start's seat before the item references. The Mod Loader's scan hands
  out the seats over the mods that are on before their checks: a mod with no seat left, an added mod with a pin or
  a built-in character's UUID, or one naming a character that has no seat is incompatible, and the scan runs again
  without mods that turned out not on. A mod's details show its characters' ids; Start writes `identity.json`
  `numbers.character`. Nathan's mod (version 4) has his entry: his stored character UUID and pin 12.
  Documented in `docs/HODMOD_REFERENCE_FOR_AI.md` §9.1. Tests: `tools/modloader/test_charslots.py`.
- `hodmod.merge_settings` merges the card-icon feature for up to five characters (`character_1` ..
  `character_5`, as the HoD proxy now reads them), not two; `character_1` and `character_2` are still always
  written. Tests: `tools/hodlib/test_nathan_recipes.py`.
- `tools/hodlib/identity.py`, the identity core of the UUID design (docs/research/UUID_IDENTITY_DESIGN.md, piece
  A1): everything creators make will be tracked by a UUID, and names become display text only, so a rename breaks
  nothing. It has the project namespace, new UUIDs (v4), the one-time migration UUIDs for files made before UUIDs
  (v5, with fixed name rules), reading and short forms, references, duplicate and same-id checks, and the per-install
  catalog `loader_data/identity.json` (never drops an entry; safe when several tools save it). Old name ids are read
  in the next release only (`identity.LEGACY_NAMES`, the user's decision). `identity.py --migrate <file.hodmod>`
  prints a mod's UUIDs. Tested by `tools/hodlib/test_identity.py`; nothing uses it yet.
- The Charlotte: triple jump game mod (idea: Dana, danacrysalis) no longer says that everyone playing online
  together needs it: HoD's online play doesn't need the same mods. Version 4 of the mod; nothing else changed.
- `publish/publish_snapshot.py` makes the cleaned source snapshot for GitHub: one commit per release, without
  third-party files and with the Windows user folder replaced. NOTICE.txt now lists Lua 5.4 and wasm3, the
  behaviour engine's bundled sources.
- The HoD proxy has the first part of the behaviour engine (mods as Lua scripts and WebAssembly modules): Lua 5.4.9
  and wasm3 with the spec's limits built in (instruction and gas budgets, a CPU time guard, 16 MB per mod), and the
  engine's handles, locks and lock-free tables. Only in dev builds for now (-DHOD_FEATURE_BEHAVIOUR=1); it runs only
  when the Mod Loader sets HOD_BEHAVIOUR, and has no script API or game hooks yet.
- The behaviour engine checks every WebAssembly module before running it (dev builds only): only WebAssembly 1.0
  features, functions imported only from `hod`, and at most one memory with a declared maximum of 256 pages (16 MB).
  Anything else is refused with a reason in the log.
  It also caps what would make a module slow to load before its limits apply (globals, segments, functions,
  imports, `local.set`/`local.tee` instructions, and blocks in functions with many locals), so the largest module it accepts loads in well under a second.
- The behaviour engine loads the mods of a start (dev builds only): the mods HOD_BEHAVIOUR lists, from the Mod
  Loader's start data (`behaviour\<mod id>\behaviour.txt` and the scripts). A mod that fails to load is turned off
  with the reason in the log, and the other mods still load. Scripts have their first calls: `hod.log` (and `print`),
  `hod.on` to register event handlers, `hod.rand`, `hod.rand_int`, `hod.lerp`, `hod.clamp` and `hod.dist`, and
  WebAssembly modules can import `log`, `rand` and `rand_int`. No game event fires handlers yet.
- Behaviour mods can read data files (dev builds only): `data <name>` lines in `behaviour.txt` load `<name>.json`
  (strict JSON, at most 4 MB per mod, nested at most 32 deep, counted in the mod's 16 MB). Lua reads them with
  `hod.data(name)` as read-only tables; WebAssembly modules import `data`, `data_num`, `data_len`, `data_str` and
  `data_key`, which copy into the module's own buffer. WebAssembly `log` and the data reads now cost gas, and a mod
  that fills its 64 KB log still shows in the log why it was turned off.
- Behaviour mods have timers (dev builds only): `hod.after(s, fn)`, `hod.every(s, fn)` and `hod.cancel(id)` in Lua,
  and `after`, `every` and `cancel` for WebAssembly modules (the callback is a function of the module). Timers count
  in 60ths of a second of game ticks, at most 256 per mod; a timer made in a handler that was stopped is dropped, and
  timers made during a stage end with it. No game tick drives them yet.
- Behaviour mods can keep state (dev builds only): `hod.vars(h)` is a table of the mod's own per object (players,
  enemies, actors, shots; at most 64 keys each), and `hod.shared.get/set` passes copies of numbers, strings (up to
  4 KB) and flat tables between a mod's Lua and WebAssembly scripts (at most 256 keys and 256 KB per mod).
  WebAssembly modules import `shared_num`, `shared_set_num`, `shared_str`, `shared_set_str` and `shared_del`.
- Behaviour mods have a debug mode (dev builds only): a `debug 1` line in `behaviour.txt` (the Mod Loader's per-mod
  switch, still to come) turns on `hod.log("debug", ...)` lines, a 1 MB log instead of 64 KB, and
  `hod.debug.assert(cond, msg)`, which stops the mod with the message where a check fails. `hod.debug.dump(value)`
  shows a value safely (tables to 4 levels, handles, data paths), and `hod.debug.on()` says whether debug mode is on.
  A mod turned off by an error or a stop now logs a traceback (up to 16 lines of `script:line in function`, and the
  event it was handling). WebAssembly modules import `debug_on` and `debug_assert`.
- Behaviour mods get their first game events (dev builds only; tried in a stage, where frame, tick and timers ran on time): `stage_start` and
  `stage_end` when a stage begins and ends, and `frame` and `tick` (60 a second) while it plays, with timers running
  after each tick. All mods' handlers of an event run as one chain, by `order` and then load order. WebAssembly
  modules register theirs with the `on` import (these four events for now).
- Behaviour mods get per-player `frame` and `tick` events (dev builds only; tried in a stage with one player): a handler
  registered with `filter = {player = true}` runs in each player's own update with that player's handle; with a
  player handle it runs for that player only. Player handles last for one stage.
- Behaviour mods get `spawn`, `remove`, `death` and `revive` events (dev builds only, not tried in the game yet): a
  handler gets the object's handle, and `filter = {kind = "enemy"}` (or "player", "actor", "shot") picks one kind.
  Enemy deaths come from the game's kill handling; a player's death and revive come from their HP. An object's
  `hod.vars` go when it is removed.
- Behaviour mods get the `input` event (dev builds only, not tried in the game yet): before a local player's update
  acts on this frame's buttons, a handler sees them (held, pressed, released) and may return `{consume = true}`
  (the player does nothing this frame) or `{buttons = ...}` to replace them.
- Behaviour mods get `hurt`, `hit`, `mp_gain` and `attack` (dev builds only, not tried in the game yet): `hurt`
  comes before damage lands on a player or an enemy and can change the amount, cancel a player's hit or strip its
  status; `hit` comes after an attack landed, with the HP lost; `mp_gain` can change MP gains (`hod.mp_sources`
  tells hearts, items, hits and regen apart); `attack` can add elements to the player's own weapon hits.
  `hod.elements` names the element and status bits. `mastery` and `subweapon_cost` are not in yet.
- Behaviour mods get the rest of the first event list (dev builds only, not tried in the game yet): `before_update`
  and `after_update` around each player's update; `cast` when a player starts a weapon, subweapon, spell or glyph
  (answer "refuse" to stop it and get the MP back, or "handled" to let the mod do it instead, with `miss=` for when
  the handler can't run); `cast_preload`, which can stop a mod skill's resources from loading; `equip` when a slot
  changes; `anim` when the body's animation or frame changes; `draw_body`, which can change the body's frame or
  palette or hide it; and `menu` while a menu screen draws (Character Select and the equipment screen by name, the
  others by number until a game run names them). `hod.cast_kinds` and `hod.menu_screens` name the numbers.
- Behaviour mods written in WebAssembly can now handle `before_update`, `after_update`, `equip`, `anim`, `menu`,
  `cast` (returning 0 for native, 1 for handled, 2 for refuse) and `cast_preload` too (dev builds only, not tried in
  the game yet); a player reaches them as a small number that is never 0.
- Behaviour mods no longer miss events while busy (dev builds only, not tried in the game yet): a handler that can't
  run when its event fires, because its mod is still busy on another thread, now runs a little later instead (at the
  end of that player's update, or of the frame); the engine also has the queue that later actions (spawns, heals and
  so on) will use, so they run at safe points. `hod.deferred()` tells a script whether such an action would run now
  or later.
- Behaviour mods can declare answers that work without running a script (dev builds only, not tried in the game
  yet): `hod.claim_skill` says what a skill's cast does (handled, refused or native, with an extra MP cost), and
  `row` lines in `behaviour.txt` reserve a mod's own added skills, which are refused until a script says otherwise
  and stay refused if the mod stops; `hod.damage_rule` cancels, scales, sets or strips statuses from a player's
  incoming damage; `hod.attack_rule` adds elements to a player's next swings; `hod.modifier` changes MP gains; and
  `hod.body_override` changes a player's drawn frames, palette or visibility. `hod.withdraw` removes them. WebAssembly
  modules have the same calls. When a claim decides a cast, the mod's `cast` handlers are told about it afterwards,
  and `draw_body` handlers now set the body override instead of answering each draw.
- Behaviour mods have per-frame budgets (dev builds only, not tried in the game yet): a mod that spends more than
  its share of one frame for one player (1,000,000 Lua instructions or 4,000,000 WebAssembly operations) is turned
  off, and when all mods together spend too much in one frame the rest of their handlers wait until the next frame
  (counted in the log). A mod that is turned off now gives back what it set: its rules, claims, modifiers, body
  overrides, timers and queued work go (its own added skills stay refused).
- Behaviour mods report how much of their per-frame budget they use (dev builds only, not tried in the game yet): at
  the end of each stage the log gets a "budget peak" line per mod and player (the costliest frame as a percentage,
  and which event or timer cost the most), a "budget warning" line the first time a frame passes 75%, and a "budget
  over" line when a mod is turned off for it. The Mod Loader can show these as a meter.
- Behaviour mods can read and help players (dev builds only, not tried in the game yet): a player's HP, max HP,
  MP, whether it is this machine's player, whether it is alive, its number and its equipment (`p.hp`,
  `hod.get(p, "equip.0")`); `hod.heal` and `hod.add_mastery` go through the game's own recovery and mastery
  award (this machine's living players only, at the end of the player's update); `hod.skill_power` asks the
  game's power formula of a glyph; and `hod.modifier{stat = "str"}` changes a player's STR (attacks and the
  status screen). First proof: Refectio and Arma Custos remade as Lua mods (tools/hodproxy/behaviour/proof),
  to compare with the built-in glyph features in the game (their cast art comes next).
- Behaviour mods can draw (dev builds only, not tried in the game yet): `hod.sprite` names a sprite file the game
  loads with each stage (one the Mod Loader serves, for example), and a player's own handlers queue `hod.draw`
  (a frame at a position, with blend, scale, angle, opacity, flip and tint) and `hod.draw_quads` (quads of a
  frame's texture, for strips and trails), drawn with that player in the game's own sprite draw, before or after
  its body. `hod.frame_rect` gives a frame's size once the game has drawn it, `hod.sprite_ready` whether the sprite
  is loaded, and `p.x`, `p.y`, `p.facing`, `p.scale_x` and `p.scale_y` where and how the player is drawn. The Lua
  Refectio and Arma Custos now draw their cast art (rings, the plume, the flecks, Cerberus's head).
- Behaviour mods written in WebAssembly can read and help players and draw (dev builds only, not tried in the game
  yet): `get_num`, `heal`, `add_mastery`, `skill_power`, `sprite`, `sprite_ready`, `frame_rect`, `draw` and
  `draw_quads`. Third proof: Refectio written in C and built to WebAssembly (proof-refectio-wasm), with its rings
  and flecks.
- Behaviour mods tried in the game (dev builds only): Refectio as a Lua mod and as a WebAssembly mod heals exactly
  like the built-in glyph (level 1: 64.1 HP over 20 ticks, with the game's green numbers) and draws its art, and
  the Lua Arma Custos gives the same STR bonus. Fixed on the way: `hod.heal` and `hod.add_mastery` refused every
  player whose object appeared before its first update (all of them, in a real stage), the cast event's level was
  one too high, and `hod.frame_rect` could learn a flat size from a scaled draw (it now learns only from a draw at
  scale 1: draw a frame once with `opacity = 0` to learn it unseen). Notes for modders:
  docs/research/behaviour_api/MODDING_NOTES.md.
- Behaviour mods get the first calls the Shield Rod needs (dev builds only, not tried in the game yet): the player
  fields `guard`, `held` and `int`, `hod.players()`, `hod.spend_mp`, `hod.restore_mp`, `hod.floor_push`, `hod.wall` and
  `hod.stage_size` (also in WebAssembly), `weapon =` on `atk` modifiers (the bonus only for that weapon) and
  `pivot_x` / `pivot_y` on `hod.draw`. The plan for the rest: docs/research/behaviour_api/SHIELD_ROD_BEHAVIOUR_PLAN.md.
- Behaviour mods can read binary data files and play sounds (dev builds only, not tried in the game yet): a
  `bin <name>` line loads `<name>.bin` (up to 32 MB per mod), read with `hod.bytes(name):unpack(fmt, offset)`;
  `hod.sound_bank(xsb, xwb)` loads a sound bank with every stage and `hod.sound(cue, x, y)` plays one of its cues
  (also in WebAssembly). Part of the Shield Rod's plan.
- Behaviour mods can make attacks, read the guard box and the nearest enemy, and send messages to the other
  players' machines (dev builds only, not tried in the game yet): `hod.strike{...}` (an attack area the game
  resolves like its own), `hod.strike_touched`, `hod.guard_box(p)`, `hod.nearest_enemy(x, y, r)`, and
  `hod.net.send` / `hod.net.on` (through the game's own spawn event). Part of the Shield Rod's plan.
- The Shield Rod as a Lua behaviour mod (dev builds only, not tried in the game yet):
  `tools/hodproxy/behaviour/proof/proof-shield-rod/` re-creates the compiled feature from a script and the Mod
  Loader's data alone, as a test of the behaviour API.
- Behaviour mods can have enemies of their own (dev builds only, not tried in the game yet): a mod names its clone
  enemies in behaviour.txt (`enemy <id> <slot> beside|instead`), and its `think` handlers run every frame for them,
  beside the clone's own code or instead of it, with the enemy's position, speed, facing, HP and target as fields,
  `hod.enemy_move` and `hod.enemy_kill`. First part of moving the Catacombs enemies onto the behaviour API (plan:
  docs/research/behaviour_api/COTM_ENEMIES_BEHAVIOUR_PLAN.md).
- HoD proxy upkeep (not tried in the game yet): the behaviour engine's frame-wide cost check can no longer refuse a
  handler by mistake when a frame ends, Extended collision logs a warning when a code page keeps its write
  access, its trace names the 8 px row correctly, and `tools/build_exe.py` keeps an already tested proxy dll
  when its sources are unchanged (`--rebuild-proxy` builds it again).
- Behaviour mods can change INT, DEF, LCK and weapon ATK (dev builds only): `hod.modifier{stat = "int" | "def" |
  "lck" | "atk"}` as well as `str` and `mp_gain`, applied where the game computes each stat, so damage, drops and
  the status summary all see it. Tried in the game: STR, DEF, LCK and ATK change by the amounts given and attacks
  hit harder (INT not tried yet).
- Behaviour engine fixes (dev builds only): a WebAssembly module can no longer grow its memory past the mod's 16 MB
  when the mod has no room left, Lua handlers called from inside another handler now count toward its instruction
  budget, and a Lua error or a memory refusal while a mod loads or a handler is looked up turns the mod off instead
  of closing the game.
- The behaviour API spec is at v0.21 (docs/research/behaviour_api): Charlotte's triple jump needs no script (a check
  written as a field comparison and a rule on the jump state), handlers inside the game's own checks only read and
  store (game calls wait for the end of the player's update), debug formatting is capped and charged, and the item
  icon sheets are merged for every mod at each start, with `hod.icon` giving Lua and WebAssembly mods their cells.

## 0.5.5-SUPERALPHA (2026-11-27)

A small fix-up of 0.5.4-SUPERALPHA. Unpack it over 0.5.4.

### Fixed
- Mod Loader: a `.hodmod` overlay whose target is a `.dll`, `.exe`, `.o` or `.aot` file is refused (a mod never hands
  the game native code, whatever its file inside is called), and the file redirects refuse such a game file too.
- Mod Loader: two mods with one item UUID (a copy made with "Save as" in the HoD Mods tab) can't both be on: the
  second is refused with a message instead of silently taking the first one's item. "Save as" of a copy (its id or
  uuid changed) now gives it a new mod uuid if needed and new item UUIDs, in every text file of the mod.
- Mod Loader: an item numbers file (`loader_data\item_slots.json`) that can't be read, is damaged or was written by
  newer tools is no longer treated as empty and overwritten: the mods with items can't be on, Start is refused with
  a message, and the file is kept.
- Online rooms: Start's changes to the game's `harmonyrecomp.toml` (the netplay lines) are also backed up next to
  that file, so they are put back after a crash even from a new or moved tools folder. A backup line that isn't one
  line of its own setting is not written back, and a settings file that isn't UTF-8 no longer stops the loader.
- Release package: the compiled tools left out three data sets they read at run time: the ROM recipes' tables
  (`hodlib/rom_art`), so Nathan, Familiars, Shield Rod and the CotM enemies could not be started; the base-game AI
  placement settings (`hodlib/ai_placement`); and the game's sound list (`hodlib/game_sound_ids.txt`), so the Enemy
  Maker's Sounds picker failed. `make_package.py` now stops when any git-tracked data file of the shipped tools folders
  is missing from the package (unless it is on its short list of files that don't ship).
- Release package: Dana's ported mods' compiled module code (`tools/nathanmodule`, `tools/cotmmodule`, Python and C++)
  is no longer compiled into or shipped with the tools; it stays in the checkout for development builds. A mod that
  still asks for it (such as an old compiled nathan.hodmod) is refused with "this mod needs compiled module code ...
  that these tools don't ship" instead of building it. `make_package.py` stops if that code is in the package
  (`hodlib/proxyrelease.py` DANA_PACKAGES; `build_exe.py` records Nuitka's module list for the check).
- Release package: the Lua and wasm3 license texts (both are compiled into the HoD proxy) are in
  `HoD Editor Files\licenses`, beside the other third-party licenses.
- HoD proxy: a mod's `hod.draw` / `draw_quads` with `palette_of` is no longer invisible while that resource isn't loaded:
  it draws with the sprite's own palette (row 0) and the proxy logs it once (host Nathan's DSS effects used
  `p_wpf0`'s palette). A shot's `marker` is read from the game's shot wrapper first, as the compiled Cerberus
  did, so scripted Cerberus's orbs and bolts follow their rows. AOT log lines no longer say "(dev)"; a too-long
  `HOD_WASM_AOT_DIR` is logged.
- Behaviour mods: a `hod.body_override` frame with `palette_of` whose resource is not loaded yet keeps its mapped frame (drawn with the body's own palette) instead of the game's own frame, so the host Nathan's Pluto + Black Dog Skeleton shows; the host Nathan's script loads `p_wpf0` as a mod sprite for it.
- Behaviour mods: `hod.on("draw_body", ...)` takes a `player` or `character` filter (it was refused at load, so the
  host Nathan mod did not load with the DSS drawing on).
- Mod Loader: a game mod could stop with "the Mod Loader's copy of the game's own <file> is missing" after the game's
  folder was moved or renamed, or after a new tools folder replaced the old one (reported by a player on
  0.5.5-SUPERALPHA, for Nathan's data/opd/menu/p_ui_equip0.opd). The loader now finds its copy of the game's own file
  again by itself when it is kept under the game's old folder. Otherwise the message names the file and the game's
  own SHA-256 and says to re-run HarmonyRecomp's setup for that game folder (or reinstall the game), instead of "repair
  the game's files" (test: `tools/modloader/test_lost_files.py`).
  The note about features that ran on another game build no longer guesses "a game update?" (the newest official
  The older PC build is v0.6.0): it says the game's exe is not HarmonyRecomp v0.6.0, the build these tools know.
- HoD proxy: a host character's start (host Nathan) no longer makes the game write false crash reports (crash_*.txt,
  "access violation" in dxgi.dll). The proxy now asks whether a game code page is writable before changing a word in
  it, instead of trying and catching the fault.
- Shield Rod (version 7): the Alucard Shield spell's leech never hurt an enemy or healed. It drained MP while the shield's button was held, but it only struck during a guard, and in HoD a guard lasts about 80 ms a press, so holding the button never struck. It now strikes over the shield's guard area, learned at the guard press, for as long as the button is held. Not yet re-checked in the game.
- Level Editor: an enemy made from scratch added from the enemy library kept none of its own projectiles. A level whose own enemy shoots then failed to export with "no projectiles yet". It now keeps them, also through saving and reopening the level, as the Enemy Maker's library entry has them (tests: `tests/ownshotslevel.js`, `tests/own_level_shape.py`).
- Mod Loader: a mod that took over a pinned item number (the scripted CotM enemies' souls 116-118 and spell 26) no
  longer makes every Start say the save "was not checked for moved numbers": the number counts once.
- Level editor: weapons and subweapons now show their real names in the item list and the chest / pickup pickers (the
  editor took the row number as the name's text index; each row has its own, so for example weapon row 65 is the Mace and
  row 105 the Cinquedea, not the Leather Shield). A mod item whose name is a game text (`{"game": [group, index]}`) shows
  that text instead of the raw reference.
- Jump Boots / Speed Boots: eating a second pair of the same boots while the boost is on now restarts the 10 seconds
  and the aura countdown (one modifier, refreshed, never stacked) instead of changing nothing.
- Mod Loader: the Charlotte Jump Kick mod loads again. Since the `rom-sprite` change its sprite recipe, which has no params, stopped the mod's check with "KeyError 'params'". A mod that mixes such a recipe with a ROM or disc recipe no longer stops when its files are made either. A test now loads every built-in mod.
- Level editor: opening a level without collision cells no longer throws in the shape check (shapesForSave); the Enemy Maker's AI check
  for enemies made from scratch now refuses the newer AI words (velocity, room, sin, ...) the build refuses, with the same message.
- Start and Play need the HoD proxy only when a game mod needs it: a start with only plain file-replacing mods writes
  no redirect table, so it no longer asks for the proxy next to the game and isn't refused on a build the proxy can't
  run.
- Play's busy check now sees file extractions and mod builds the Mod Loader's server is running (and the Mod Loader sees
  the editor's): the two keep a shared job list in `loader_data/work/jobs`. The editor's first scan no longer deletes a
  `.partial` extraction the other server is writing.
- HoD proxy (host characters, `held` rules): the hold-to-spin install no longer happens only once per seat. The
  clone's setState word is checked at every stage set-up and pointed at the rule thunk again when it holds the stock
  code (a module image loaded again at the same address had silently undone it), and so is the martial-query word.
  The spin starts through the attack state's own start-motion function (Simon's states 23-25, fingerprinted by
  `gen_charhost.py` as `startmotion`; a bare motion write where a template has none), so the animation restarts.
  New log lines: `character <name>: N held rule(s) (state -> motion, ...)` at load, `seat N: held rules: N, setState
  word ... -> thunk ...` at each install, and one `seat N held rule K: setState(...) ... passed on: ...` line naming
  what did not match.
- By Dana (danacrysalis), ported with permission: **the host Nathan is drawn** (the `--nathan-host` build only;
  the shipped Nathan mod stays version 5). His body sprite on the character host loaded, but its palette and 82
  pages were left in the compiled Nathan's folder, so nothing was drawn. His host package now takes them too and keeps
  them beside the body in his seat's folder (`chost<seat>/`), and his crouch plays Dana's crouch-enter animation (motion
  20 -> animation 30). His held whip spin is back as data: holding X after a swing keeps the whip spinning, standing
  or crouching, until you let go (Dana's hold-to-spin as two "held" rules; the HoD proxy runs them). The Mod Loader
  moves every file in a host character's per-seat folder with its body sprite, at the package's own seat and when a
  start re-seats it, and accepts and passes a host character's "held" rules. Needs the game re-check.
- Mod Loader (character host): **fixed: a host character on seat 14 (or any seat after another host's) couldn't
  attack** (the Soma test character re-seated to 14 swung for one frame). The game reuses a body sprite already loaded
  under the same file name, whatever its folder, and every host character's body was called `p_body.opd`: the second
  one ran with the first one's art and animations, so its swing motion had no animation and ended at once. Each seat's
  body sprite now has a name of its own (`chost13/p_ch13.opd`, Soma's `ch14/p_ch14.opd`); mods still carry it as
  `chost/p_body.opd` (or `ch/p_body.opd`). Found in the game; the fix needs the game re-check.
- Character host (Soma): **a Soma host character's body sprite is loaded from its own package.** Stock Soma is a
  base-game character, so his module tells the game to open his body sprite and voice banks from the game disc; a Soma
  host's body is in its package, so it was never found and its swing ended after one frame (seen at seat 14 once each
  seat's body had its own name). The host build now points that one vtable entry (147) at the module's own "yes"
  answer, as Simon's already is (a new generic `vtable_word` template patch). The character file's model folder now
  names the seat's body (`ch14/p_ch14`, `chost13/p_ch13`), so the character-select preview finds it too. Every placed
  Soma host is built again at the next Start. Needs the game re-check.
- Mod Loader (character host): **a host character's weapon is drawn** (the Simon host's whip chain, Soma's starting
  sword, the host Nathan's Hunter Whip). The game loads a DLC weapon row's sprite only from the package that owns the
  row, and a host character's package owns its own weapon row but had none of the art. The package now gets the
  weapon's sprite, page and palette copied from your own game (Simon's from his DLC, Soma's from the base game, after
  a version check); the mod carries none of them. A package file that is a byte-for-byte copy of the game's own or an
  official DLC's file is no longer refused as a clash. Needs the game re-check.
- HoD proxy (character host): **fixed: a host character's move that plays a non-looping motion got stuck** (the host
  Nathan's Tackle stayed forever, sounding its dash cue every frame). The game calls a state's "exit" also when its
  motion ends; the engine now runs a script's `exit` only when the player is really hurt out of the state, and never
  enters the state again by itself. Needs the game re-check.
- HoD proxy (behaviour engine): **fixed: the `jump` modifier barely changed the double jump** (Simon's double jump
  keeps loading its rise speed while jump is held; the engine now scales that speed for the whole rise). Needs the
  game re-check.
- HoD proxy (behaviour engine): **fixed: the `speed` and `jump` modifiers did nothing in game** (the game test found
  walk speed and jump height unchanged). The engine now applies them around the player's module update (game function
  82447D40), where walking and jumping happen, instead of around the input pre-update before it. Needs the game
  re-check.
## 0.5.4-SUPERALPHA (2026-11-26)

A fix for the CotM enemies mod. Unpack it over 0.5.3, 0.5.2, 0.5.1 or 0.5.0.

### Game mods
- **CotM enemies: Cerberus' fight now plays the level's boss music.** Cerberus runs his own code in place of
  Legion's while he lives, and that code never told the game the boss fight had started, so the stage music played
  on through the fight. He now does when he wakes, as Legion does. The Cerberus module is built again once on your
  PC (the Mod Loader's Start waits for it).
- Mod Loader groundwork for behaviour mods (only with a test build of the HoD proxy; with the released proxy the
  Mod Loader says such a mod can't run): a .hodmod's `behaviour` block (Lua and WebAssembly scripts, JSON data,
  the skill rows the mod adds, its game builds) is checked when the mod is read, and Start writes behaviour.txt
  (with a `row` line per added skill row), the scripts and the data for the HoD proxy and sets HOD_BEHAVIOUR. Each
  behaviour mod's settings have a Debug switch; two mods adding the same skill row stop the start. Not yet: the
  WebAssembly validator (spec §8.4) and skill rows worked out from a mod's overlays and packages
  (hodlib/behaviourmod.py, tests in hodlib/test_behaviourmod.py).
- The Mod Loader reads the behaviour engine's budget lines in hodproxy.log and shows a meter on each behaviour mod
  that is on: green under 50% of the per-frame budget, yellow to 75%, red above, and why when a mod was turned off
  for going over (tests in modloader/test_budgetmeter.py).

## 0.5.3-SUPERALPHA (2026-11-26)

Music fixes. Unpack it over 0.5.2, 0.5.1 or 0.5.0.

### Level editor
- **Music imports in the game's own format (XMA).** The Level Editor's Music dialog now imports tracks as
  "Game quality (XMA, 48 kHz stereo)" with the Music tab's XACT (or xma2encode), as the Music tab does, and
  picks it by default when XACT is set up. XMA is far smaller than the uncompressed choices, so whole songs fit
  the game's sound memory (a 60 s track: 1.4 MB instead of 5.3 MB). Without XACT the dialog says to get it in
  the Music tab; the uncompressed choices stay, marked as such. XMA tracks' previews (made with ffmpeg) play
  from the dialog.
- **Mod Loader: a level exported again replaces its older export.** A browser saves a second download as
  "name (1).hodchapter", which the Mod Loader listed as a new chapter while the old file kept the level's chapter,
  so changes (new music, for one) only showed at another chapter number. Adding a newer export of an installed
  level now asks whether it takes that entry's place; Install then updates the chapter where it is.

## 0.5.2-SUPERALPHA (2026-11-25)

Fixes to the ports of Dana's mods. Unpack it over 0.5.1 or 0.5.0.

### Fixed in the ports of Dana's mods
- By Dana (danacrysalis), ported with permission: **Familiars**: the Sword Card's description shows the Sword Brothers
  command with arrows (↓↘→↗↑↓+X/Y, "MP 30" under it), as in Dana's original, instead of letters. The arrows are added
  to the game's English, German, French, Spanish and Italian fonts on your PC, from your own game files.
- By Dana (danacrysalis), ported with permission: **Familiars**: the five cards show Symphony of the Night's card icon
  (made from your own SotN disc), not the gold soul orb.
- By Dana (danacrysalis), ported with permission: **chest drops were ten times too likely** in Familiars, Glyphs,
  Shield Rod and Nathan Graves (also in Dana's originals): the game counts a chest item's chance in thousandths, not in
  ten-thousandths. The Faerie and Sword Cards and Refectio are now about 3% a purple chest (they were about 30%),
  Refectio and Arma Custos about 10% and 5% a boss chest, the Shield Rod 0.5% and Nathan's cards 1% a Hard boss chest.
- Mod files made from your own games (sprites, sounds) are made again once after updating.

### For mod makers
- New recipe kind `font-glyphs` (`{"set": "arrows"}`: arrows in the Latin fonts) and resource kind `sotn-card-icon`;
  the guides now say that a `chest-items` chance counts in thousandths (30 = 3%).

## 0.5.1-SUPERALPHA (2026-11-25)

A fix-up of 0.5.0-SUPERALPHA. If you pasted the 0.5.0 hotfix over your install, this replaces it.

### Fixed
- By Dana (danacrysalis), ported with permission: **Nathan Graves** and the **CotM enemies** could not be turned on
  ("can't be on" with "[Errno 2] No such file or directory: ...nathan_module.cpp", or "the CotM module sources
  lack ..."): the 0.5.0 package left out the C++ code that clone building compiles on your PC.
- The HoD proxy's game mod features (Nathan's DSS, Shield Rod, Familiars, the Glyphs and the collision fix that
  stops a crash with Nathan on) were switched off on almost every PC: the proxy took the game you built with
  HarmonyRecomp's setup for an unsupported version, because the setup's folder name ends up inside the game's program.
  The proxy now ignores those parts, and with a game build it doesn't know (an update of the older PC build) it no longer switches
  the features off: they stay on, and the Mod Loader shows a warning under each mod that uses them.
- Levels you installed pick up a game mod enemy's fixed art (the Skeleton Bomber drawn into the floor) without
  being installed again.
- A game mod whose module code is missing from the tools now says so ("reinstall the tools") instead of showing a
  raw file error.
- After updating, Nathan's and the CotM enemies' code is compiled once more on your PC (a few minutes, in the
  background, the first time they are turned on or the game is started).
- The package's README named the wrong license: the tools are under the BSD Zero Clause License (0BSD).

### Fixed
- Clone building (Nathan, the CotM enemies) could refuse its module with "the built module still holds the path of
  your user folder and your Windows user name", and the game then didn't start, when your Windows user name is
  longer than 8 characters: the tools saw their own folder under its short name (C:\Users\NAME~1\...),
  which the build didn't map away. It now maps every folder in its short and long form.
- When clone building refuses a module for that reason, the message now says where: the path it found, with your
  user folder shown as %USERPROFILE% and your user name as <user name>, so you can paste it in a report.

### For developers
- tools/make_package.py refuses to build a package that lacks any file clone building compiles on the player's PC
  (tools/test_make_package.py checks the lists).

## 0.5.0-SUPERALPHA (2026-11-25)

### Dana's CVHDmods in the Mod Loader
Five of Dana's (GitHub: DanaCrysalis) CVHDmods, ported with permission, come with the tools as game mods. Everything
they take from another Castlevania game is made on your PC from your own copy of that game (the Mod Loader asks for
it in the mod's settings, the gear); the tools carry none of it. They run in the HoD proxy that comes with the tools,
in games started from the Mod Loader's Start or the level editor's Play.
- By Dana (danacrysalis), ported with permission: **Shield Rod** (needs your own Symphony of the Night USA disc): Alucard's Shield Rod casts each
  shield's Symphony of the Night spell when he guards and presses the rod's button.
- By Dana (danacrysalis), ported with permission: **Familiars** (Symphony of the Night disc): a familiar card in Alucard's Enchanted slot brings its
  familiar (Ghost, Bat, Faerie, Demon, Sword), which follows him and fights.
- By Dana (danacrysalis), ported with permission: **Glyphs** (Order of Ecclesia USA ROM, optional): Shanoa's Refectio heals over time and Arma Custos
  raises her strength, with their own effects (drawn without the ROM's art if you don't give it).
- By Dana (danacrysalis), ported with permission: **Nathan Graves** (Circle of the Moon USA ROM, the Simon Belmont DLC, and clone building): a new
  playable character with Circle of the Moon's Dual Set-up System: all 20 cards, Card Swap, the summons, the Item
  Crashes, his whip and Tackle, his sounds and his menus. Cards drop from chests and enemies.
- By Dana (danacrysalis), ported with permission: **CotM enemies** (Circle of the Moon USA ROM, the One Who is Many and Origins DLC, and clone
  building): the Catacombs' Poison Worm, Skeleton Bomber and Cerberus (a boss), with Soma's souls for each of them
  and Charlotte's Lightning Orb. Place them in your own levels (see the level editor below).
- Idea: Dana (danacrysalis): **Charlotte triple jump** (our code, Dana's idea) now names Dana first in the Mod Loader.
- Game mods that need native code (Nathan, the CotM enemies) have it compiled on your PC the first time: the Mod
  Loader shows "needs clone building" until the Enemy Maker's clone-building kit is set up, then builds it in the
  background.

### Fixed in the ports of Dana's mods (also in the originals)
- Nathan's summons (Uranus) were drawn cut off: every summon but Salamander's lost part of its creature.
- The Skeleton Bomber was drawn half in the ground (8 px too low, with its hitbox).
- Nathan's attacks fell through floors (Apollo + Salamander's bomb exploded out of sight): they now meet floors,
  walls and slopes.
- A crash in the game's collision code with only Nathan on.
- The Skeleton Bomber's explosion outlived the bomber.
- Circle of the Moon's DSS effect sounds that the original left out now play (Apollo with Serpent, Manticore,
  Griffin, Thunderbird, Unicorn and Black Dog; Mars with Golem, Griffin and Cockatrice; Diana with Golem).

### Level editor
- **Fixed: a level's new music didn't play after Install** while the chapter kept its number (a new package
  number didn't help; only another chapter did). The game's save remembers each chapter's music once you use
  its music menu or play online, and keeps playing that track as long as it is anywhere in the game (a shipped
  track such as the default stage music, a music pack's, another level's). Install, Play and the Mod Loader now
  clear that saved music for the chapter they put in when it isn't the chapter's music (a copy of the save is
  kept first). Saves already stuck on old music are put right at the next Install. A track you chose for that
  chapter in the game's music menu is reset by a new Install too: choose it again.
- **Play starts levels with game mods' enemies, items and characters.** The level editor's Play now puts the game
  mods that are on in as the Mod Loader's Start does (their files, the HoD proxy's file redirects and feature
  settings), so a level with Nathan, the CotM enemies or the new glyphs plays from Play.
- **Enemies from game mods**: the enemy palette has a "From game mods" group with the CotM enemies, drawn with their
  own animated sprites; a placed one shows its name. A game mod's boss counts as the stage's one boss. They count
  toward the 10 custom enemies per level. On install their module, stats, sprites, Compendium picture, name and
  sounds come from the mod's files on your PC, never from the chapter file.
- Chests list a game mod's souls and spells (the CotM souls, the Lightning Orb) by name while the mod is installed.
- Chapters name every game mod they need: Play and the Mod Loader's Start refuse while one is off, and say which.
  Chapters with enemies from game mods use a newer chapter format.
- Share's import opens a .hodchapter's level (its game files are not used). The enemy inspector can snap an enemy to
  the ceiling above, and the object list can replace an object on Normal and Hard at once.

### Mod Loader
- **Simple game mods work however the game starts.** A game mod that only replaces files the game has is written
  into the game again (backed up, as in 0.4), so it also works when the game starts from Steam or a shortcut.
  Game mods that add files, use files from your own games or need the HoD proxy (Nathan, Glyphs, Familiars,
  Shield Rod, CotM enemies, ...) work only in games started from the Mod Loader's Start or the editor's Play; the
  Mod Loader says so under each of them.
- **A chapter whose file was made again is updated.** When a chapter's .hodchapter changed since it was installed
  (for example the level editor's Export of it), the Mod Loader shows it as "to update" and Install puts the new
  file in at the same package and chapter. Before, nothing changed until the package or chapter number was changed.
- **Start waits for a build**: pressed while a game mod's native code is being built, Start now waits and starts the
  game when the build is done (any change in the Mod Loader meanwhile calls it off).
- A mod whose native code is already built or being built shows a note instead of a red "can't be played".
- Mods that change the same file only in ways designed to combine (chest items, text, drops) are no longer marked
  "may not work".
- Declining Install's question says nothing was installed.

### For mod makers
- docs\MARKUP_AND_BUILD.md (the guide) and docs\HODMOD_REFERENCE_FOR_AI.md (every field, rule and error message
  of a .hodmod, written so you can hand it to your own AI) come in the package's docs folder.

### HoD proxy
- The HoD proxy that comes with the tools (dxgi.dll) now has the file redirects and the feature hub the CVHDmods
  ports run in. They are used only in games started from the Mod Loader's Start or the editor's Play.

### Known bugs
- **Nathan's Tackle** (down, down-forward, forward + attack) stops dashing after it was once refused for lack of MP:
  from then on it still takes the MP but doesn't dash. Probably in Dana's original too.
- Nathan's attacks near slopes and walls: an arc (Diana with Mandragora or Cockatrice, the Pluto bone and axe) cast
  facing up a slope ends at once; Diana with Golem's ground wave cast into a step up to 3 blocks high climbs onto it;
  Saturn's familiar shots aimed steeply up with Nathan's back near a wall are lost; a Diana fireball can appear past a
  1-2 block wall Nathan touches; level shots go into floor slopes (as in Dana's original).
- Mod Loader: a build taking over 90 minutes drops a waiting Start (press Start again). A change made in the level
  editor doesn't call off a waiting Start, and there is no Cancel button for it (any change in the Mod Loader calls it
  off).
- Not seen in game yet: Nathan's Black Dog aura; the CotM enemies' small worms, Cerberus's laser, casting souls
  116-118 and the Lightning Orb, and their Compendium entries; building Nathan and the CotM enemies with the clone kit
  on a fresh install.

## 0.4.1-ALPHA (2026-11-23)

### Mod Loader
- **Clearer game-folder setup.** The second box in the Settings dialog now asks for "where the game keeps its
  DLC and saves" (the older PC build: Documents\harmonyrecomp) instead of naming the 0000000000000000 folder. Choosing the
  game's own folder, or a folder inside the right one (0000000000000000, 58410A7A, 00000002, ...), now picks the
  right folder by itself and says so. When the folder doesn't exist yet, the message says why (the game makes it
  the first time it starts) and what to do.
- **Fixed: the game captured the mouse when started from the Mod Loader.** The Mod Loader turned on the game's
  keyboard-and-mouse mode for every start; it now leaves your own Controls setting alone. (Only the level editor's
  Play still turns it on for its run, since it presses the menu keys for you.)

## 0.4.0-ALPHA (2026-11-22)

### Music packs (new)
- Original idea by Jonblu from the HarmonyRecomp Discord server; the Music tab credits
  them at the bottom.
- **New Music Packs tab in HoD Tools** (next to the Level Editor and Enemy Maker tabs; the level editor's "Music
  packs" link opens it too): make music packs, DLC that only
  adds music tracks, as a **.hodmusic** file. A pack takes tracks from your music library, new imports, or an older
  pack, with a title for each track in the game; Export writes the .hodmusic, and the Mod Loader installs it.
- **Older music packs convert**: an Xbox content file as such packs are shared (no extension, like
  BlueCustomMusicPack1v2), a zip holding one, or an unpacked pack folder. Their tracks are kept byte for byte (an
  installed converted pack has the same music and titles as the original), and their XMA tracks get a preview to
  listen to in the tab. Chapters, characters and other DLC are refused (music only).
- **XMA tracks (the game's own sound quality)**: the game's music is XMA, compressed 48 kHz stereo; tracks imported
  from MP3/WAV are stored uncompressed (PCM) and have to be down-sampled to fit the game's sound memory, so long ones
  sound muffled. Two ways to XMA: import a track built with Microsoft's XNA Game Studio / XACT tools for Xbox 360
  (its .xwb wave bank) or an .xma file; or install Microsoft's Xbox 360 SDK yourself and give the Music tab the path
  of its xma2encode.exe, which then encodes imports to XMA (the tools can't download it for you). The encoder hookup
  is not tested yet (no SDK here). PCM import stays, marked as lower quality.
- **Get XACT from the Music tab**: Microsoft's XACT, the tool that builds Xbox 360 XMA tracks, comes with XNA Game
  Studio 4.0 Refresh, which Microsoft still offers. "Get XACT from Microsoft…" downloads its installer (41 MB, from
  download.microsoft.com, after asking), checks Microsoft's signature and the file's checksum, and unpacks only XACT
  (about 9 MB) into the tools' folder: nothing is installed into Windows, and neither Visual Studio nor admin rights
  are needed (7-Zip is, for unpacking). Or give the folder that has XactBld3.exe from your own XNA install. "Open
  XACT" opens its window too.
- **Imports encode to XMA with XACT**: once XACT is set up, tracks imported with "XMA" ticked are built by XACT's
  XactBld3 for Xbox 360: 48 kHz stereo XMA like the game's own music (a 6-second test tone: 117 KB instead of 1.15 MB
  uncompressed), keeping the loop points you set. Tried on XNA Game Studio 4.0 Refresh's XACT, and played in the game
  (HarmonyRecomp v0.6.0): an XACT track and a PCM track from one pack load and loop on a stage, and so does a converted
  older pack's track.
- XMA tracks over 8 MB are refused (XACT's own limit for XMA that plays from memory, as game music does).
- **Packs from other people are read safely**: damaged or hostile files (.hodmusic, older packs, zips, wave banks,
  text banks) are refused with a "damaged pack" message instead of an error, and can't make the tools use huge memory
  or time. MIDI imports longer than 30 minutes, or holding far more notes than any game music, are refused before
  anything is rendered (a held note in the built-in synth lasts at most 60 seconds).
- **Warnings when music is too large for the stock game**: the stock game's sound memory holds a music track up to
  5.1 MB. A larger track (in the Music tab, an import, a level's stage or boss music) now says which size of the
  "Bigger sound memory" game mod it needs (for example "needs 48 MiB"), a pack needing it says so when it is
  exported, and the Mod Loader shows it next to the pack, with a warning while that game mod is off or set too
  small. Tracks too large even for the game mod's largest size are refused.
- **New import quality: Best (48 kHz stereo)**, the rate the game plays at (the largest uncompressed quality; about
  27 s fit the stock sound memory, longer tracks need the Bigger sound memory game mod).
- Music pack installs use package numbers 1-63 only (above 63 a pack's track titles would show another package's
  text) and take the highest free one, leaving the low numbers to chapters.
- **Preview and loop points on import**: picking a file in the Music tab's import box shows its waveform. Play it,
  drag the green (loop start) and red (loop end) lines or type their times, and "Hear the loop" plays the seam the
  way the game does (from the start; at the loop end back to the loop start; what comes after the loop end is cut
  off on import). Loop points can snap to a zero crossing (a seam without a click). Files the browser can't play
  (MIDI, WMA, AC3) are decoded by the editor for the preview.
- **Volume gain on import** (dB, slider or number), heard in the preview as it will be imported; it works for XMA
  encodes too. The game's own music is mastered loud, so imports often need a few dB more.
- **Chapter 1's music as a reference to master against**: play Chapter 1's stage or boss music as the game plays it
  (its loop, and its in-game cue volume: the boss music plays about 2.7 dB louder than imports, which take the stage
  music's cue settings). The import box compares the picked track's loudness (RMS, with the gain) with it, and
  "Match the reference" sets the gain to about the same loudness. A warning shows when peaks would clip.
- **Master volume** for listening in the Music tab (previews, the reference and the pack's tracks; imports are not
  changed). MIDI imports can pick a SoundFont or the built-in synth, as in the level editor.
- **Get ffmpeg from the Music tab**: ffmpeg reads MP3, OGG, FLAC, M4A and other files for imports. "Get ffmpeg…"
  downloads ffmpeg 9.0.2 (gyan.dev's essentials build, 115 MB zip, from github.com/GyanD/codexffmpeg, after asking),
  checks its size and SHA-256, and unpacks only ffmpeg.exe and its license into the tools' folder; nothing is
  installed into Windows. Or give the path of your own ffmpeg.exe. One fetched while the editor runs is used at once.
- **Loop & volume of each track, after import**: every track of a pack has a "Loop & volume" column; Edit ▾ opens
  the same tools as the import box under it (its waveform, loop start and end, "Hear the loop", loops on or off,
  gain and "Match the reference"). Save keeps it with the pack and Export applies it: the loop goes into the track's
  loop setting (XMA loops on 128-sample steps, as the game's own), the gain into its in-game volume (the audio itself
  is not changed, up to about +24 dB). Tracks from your music library stay as they are for levels and other packs.
  Not yet heard in the game.
- **Progress while converting an older pack**: a bar shows reading the file, sending it to the editor and each track
  as it is copied and given a preview ("Track 7 of 20: …"); it carries on after a page reload.
- Older packs whose sound banks never had their checksum set (Blue Custom Music Pack 1, for one) can be edited too.

### Level editor
- **Fixed: Play and Stop closed every running game, including another install's.** They now close (and read the
  memory of) only the game run from the exe in use, matched by its full path; a game whose path can't be read is
  left running. The Mod Loader's and the Enemy Maker's "game is running" checks also look only at that install.
- The status bar thanks Rocher from the CV:HoD and HarmonyRecomp Discord servers for being our
  first tester. The Mod Loader's status bar does too.
- **Levels can use music from installed music packs** as stage or boss music: each installed pack is a group in the
  music lists. The level's chapter does not carry that music (it stays in its pack) and names the pack it needs;
  the Mod Loader warns, naming the pack, when a chapter's music pack is not installed.
- **Fixed: enemies on Hard were no stronger than on Normal in your levels.** The game multiplies enemy HP, attack
  and defence by six numbers each difficulty carries (ordinary enemies, then bosses). New levels left them out, so
  both difficulties got x1, and copying Normal's placements to Hard copied Normal's numbers too. A level without its
  own numbers now gets x1 on Normal and Chapter 1's Hard on Hard (enemies 4, 4, 1; bosses 2.75, 4, 2), and copying
  placements keeps each difficulty's own. Install or export your level again to get it.
- **Enemy strength in Level settings**: the six numbers for Normal and for Hard, each editable, or set both from any
  chapter of the game or your DLC; Defaults puts back x1 and Chapter 1's Hard. The level check warns when Hard
  enemies are no stronger than Normal ones.
- **Make Hard from Normal** (Level settings): replaces the Hard layer with a copy of Normal (enemies, spawners,
  gimmicks, player starts) and keeps Hard's enemy strength. Ctrl+Z undoes it.
- **On Hard / On Normal in an enemy's settings**: shows the enemy at the same place on the other difficulty. Type
  another enemy there to swap it on that difficulty only (as the game's own Hard does with a few Axe Knights,
  Skeletons and Frozen Shades), Remove takes it out of that difficulty, Add puts it there too.
- **Extended collision: half and quarter blocks** (Level settings → Extended collision, off by default). On, the
  Collision list gets six more blocks: the left or right half of a cell, and the four 8×8 quarters, drawn as
  their part of the cell. A level that uses them needs the new Extended collision game mod (turn it on in the Mod
  Loader's Game mods) and is saved as level format 8 (chapter format 8, share pack version 6), so older editors and
  Mod Loaders say it is newer. Turning the setting off makes the
  blocks solid (after asking); the level check flags blocks in a level with the setting off. Play runs them too.
  The HoD proxy's part of the game mod runs the blocks. Tried in the game on HarmonyRecomp v0.6.0: every block from every
  side, landings, slopes next to blocks, and patrolling enemies (two players online not tried).

### Mod Loader
- **Why an official DLC is "not installed": error codes.** Next to every official DLC the Mod Loader doesn't see
  (package list, chapter list, Other DLC) a short code now shows, DLC-0 to DLC-10, whose tooltip says why and what
  to do. It follows the way a package reaches the older PC build: the setup's DLC folder (each setup run builds
  dlc_packages.txt from that folder only, so a package put into the game's dlc folder by hand drops out again:
  DLC-3), the setup leaving a package out (DLC-8) or all of them without the title update (DLC-9), the list, the
  file (DLC-10), the game's start (DLC-4 not unpacked yet, DLC-5 install error in its log), names over 42
  characters (DLC-6), and a note when the game's own log shows its last start (not from the Mod Loader) used another
  content folder (DLC-7; a start from the Mod Loader always uses the Mod Loader's folder). Codes for normal states
  (DLC you don't have, DLC not unpacked yet, that note) show in grey; codes that need you to do something in amber.
  The check only reads files. The codes are listed in docs/research/DLC_ERROR_CODES.md; quote the code when asking
  for help.
- **Fixed: false "not in the game's chapter list" after a start from the Mod Loader.** The check read the list
  while the game was still at its title screen; it now waits for the main menu (or judges the list 3 minutes after
  the base chapters appear, if the game stays at its title).
- **Tidier Mod Loader page.** Other DLC rows have fixed columns (title, kind in small type, code) and don't wrap;
  the long DLC file name warning is one line with Fix names and a Details button; in narrow windows headings and
  buttons stay on one line, the top bar takes a second row, and the panes shrink with the window instead of running
  off it.
- **DLC package files named over 42 characters (the older PC build, HarmonyRecomp)**: that build installs a package under
  the first 42 characters of its file name, then takes the installed copy for one that isn't part of the build and
  deletes and unpacks it again at every start, so anything changed inside it is undone each time (official names
  are exactly 42 characters; only renamed files hit it). The Mod Loader now names such files in a warning above the
  panes, and **Fix names** (game closed, after asking) gives each its short name: first its line in
  dlc_packages.txt (package id kept; a copy of the old list kept next to it), then the file in the DLC folder.
  Trailing spaces and dots of the short name are dropped, as Windows does. A long copy next to the same file under
  the short name (left when the game's setup is run again) is deleted, and a fix that was cut off can be finished.
  It refuses when two names come out the same in 42 characters, a different file (or one in other letter case) has
  the short name, Windows already resolves the short name to something else (a device name or another file's 8.3
  name), the short name is listed with another package id, the file is missing (or the short-named file isn't a
  HoD DLC package), the name isn't plain ASCII or ends in a space or dot, or the list isn't UTF-8. Running the game's setup again brings the long name
  back: rename the file in the folder you give the setup too. The game itself is not changed. (Game mod files are
  unaffected: they change the game's own data, never an installed DLC copy, and are refused where a DLC package has
  the same file.)
- **Music packs (.hodmusic)**, in a list of their own under Other DLC: Add… (a .hodmusic, or an older pack, which is
  converted when it is added), Add folder… (an unpacked older pack), Install, Take out, Tracks and Remove. They are
  installed straight away (no chapter, so not part of the package plan) as HoDMusic_NN, and music names are checked
  against the game and every installed package first. Mod lists (.hodlist) leave music packs alone.
- **New game mod: Bigger sound memory (for longer music)**. All the game's sound (effects, voices and stage music)
  shares one 16 MiB block of memory, so imported music had to be short or low quality. This mod makes that block
  32, 48, 64, 96, 128, 160 or 192 MiB (set with the mod's gear; sizes above 32 MiB are experimental, because
  the game has 512 MiB in all, about 100 MiB of it is in use before this memory is made, and big stages need
  theirs). All the extra memory goes to music: room for an uncompressed track of about 22 MB at 32 MiB, up to
  about 190 MB at 192 MiB, instead of 5 MB. It changes two numbers in
  the game's program code in memory as the game starts (nothing on disk), so start the game from the Mod Loader.
  The loader then checks that it took effect: it says so if the mod came too late, or if the game could not get
  that much memory (then choose a smaller size). For the older PC build (v0.6.0 and v0.5.1). Tried in the game on v0.6.0:
  32 MiB plays a 10.6 MB track with Charlotte's voices (the heaviest of the game's and Konami's characters); 128
  and 192 MiB ran a large stage's opening in single player (boss fights and online play not tried); 256 MiB
  crashed that stage and was dropped. How it works: docs/research/SOUND_HEAP.md.
- **Sound memory estimate**: the Mod Loader's install summary shows how much of the game's sound memory the content
  in use may need, as the plan changes (chapters, official and custom DLC levels and characters, music packs, and
  the Bigger sound memory game mod and its size). It counts how far that content goes beyond the game's and the
  official DLC's own heaviest music track, character voices and boss voices, and says when it doesn't fit and which
  size of the Bigger sound memory mod would (tools/hodlib/soundbudget.py; docs/research/SOUND_HEAP.md). Every
  package is held against the heaviest pieces of Konami's DLC, so Konami's own add nothing and a fan pack put in by
  hand, or a modified one, is checked.
- A game mod that the running game took as it started (code it changes, or values for its modules), turned on, off
  or set differently while the game runs, now says that the change takes effect at the next start; a mod set
  differently shows "restart to change" on its row until then, and one turned on "from the next start". Closing HoD Tools no
  longer warns about a mod that only changes code at the start once it is in and checked (it needs nothing more
  from the loader).
- **Game mod settings behind a gear**: a game mod with settings shows a ⚙ button in the plan, which opens its
  settings (each choice spelled out) in a dialog; the row shows what is chosen.
- Built-in game mods that change code the game runs once at boot can name a value the game sets when it has run
  that code (`late_if_set`), so the loader can tell "too late" from "applied".
- **New game mod: Extended collision (half and quarter blocks)**, for levels made with the editor's Extended
  collision. It writes nothing into the game: the HoD proxy next to the game runs the blocks with its own floor,
  wall and ceiling checks, only in games started from here while the mod is on, or from the level editor's Play
  (HarmonyRecomp v0.6.0 with its title update; on other builds the mod can't be on). Play refuses a level with blocks on
  any other build, or when the HoD proxy can't be placed next to the game; installed chapters with blocks are only
  named in a warning there, and their blocks act as other codes in that game. A chapter that uses the blocks says it needs the mod, and Start refuses while it is off. Tried in the game on
  HarmonyRecomp v0.6.0.
- **The HoD proxy runs Extended collision** (games started with the game mod on, HarmonyRecomp v0.6.0 only): at the
  game's start it checks that the game's floor, ceiling, wall and cell checks are exactly the v0.6.0 ones, compares
  its own copies of them with the game's for every collision code and position, and only then switches to its
  copies, which add the six blocks; any difference, or another game build, leaves the game's collision as it is
  and says why in hodmods\hodproxy.log. Started without the game mod, the game runs exactly as before. Tried in the
  game on v0.6.0 (its self-check compares about 1.6 million cases at each start).
- **Fixed: Charlotte: triple jump after water**. After jumping out of water she could have no air jumps left. The
  game gives her air jump back with every swim stroke, and the mod (version 1) lost that: she kept the count she had
  when she went in. Now, as in the game, she leaves the water with both air jumps. The double jump's one-byte change is
  now a 57-byte rewrite of that part of her code (about 60 bytes changed in all, was 4). Tried in the game on v0.6.0.
- Built-in game mods' code changes found through their function may now change up to 64 bytes in a row (was 4),
  and must stay inside that function. Other code changes keep the 4-byte limit; mods you add yourself still can't
  change program code.

### Enemy Maker
- **Gravity on DLC enemies now works in the game** (checked on HarmonyRecomp v0.6.0: 0.5 and 2.0 on a clone made from a DLC
  zombie). Gravity was saved into the enemy but did
  nothing in the game: the engine looked for the game's own copy of the enemy in the wrong list, never found it, and
  so it changed nothing (it fell and jumped as at 1.0). It now finds it the way the game itself does. **Build your enemy modules again**: the AI
  engine changed, so every built enemy module (DLC clones, base-game clones, enemies made from scratch) is marked
  "built with another version of the AI engine". Old modules keep working, only without this gravity fix.

## 0.3.1-ALPHA (2026-11-16)

### Mod Loader
- **New game mod: Charlotte: triple jump**. Charlotte can jump twice in the air instead of once (a jump and two
  more); landing, a new jump and the jump kick's bounce give both back. Her code has only a yes/no flag for the
  double jump, so the mod changes four bytes of her program code in memory while the game runs (nothing on disk):
  her jump check becomes "fewer than 2 air jumps" and the double jump counts up. For the older PC build (v0.6.0
  and v0.5.1); not on Dojutsu's release. Tried in the game on v0.6.0. Everyone playing online together needs it.
- Built-in game mods can now change a few bytes of a game module's program code, which runs from its own library
  next to the game (harmonyrecomp_dllCharlotte.dll for Charlotte): the change is checked against the bytes it
  expects and written in memory when the game loads that library (at the first stage with that character), while
  the Mod Loader watches the game. Such mods can target every playable character's module (all twelve, Axe Armor and
  the DLC characters included), not only Charlotte's; so far only Charlotte has one. Mods you add yourself still can't change program code.

## 0.3.0-ALPHA (2026-11-16)

### Level editor
- **Hidden walls (eraseWall) and breakable walls (attackBreakWall) from a DLC picture pack are drawn** with that DLC's
  own pictures (word 0 is the pack: 0 the base game, N DLC package N; word 1 the picture), e.g. the three hidden walls
  of Lord of Flies and the two of The Legend of Fuma, which showed no picture before. Only installed official DLC
  is drawn; a pack that is not installed still shows the plain gimmick badge. The library redoes its gimmick pictures
  once by itself to get them.
- **Hidden and breakable walls stand out on the map**: their pictures are made to look like the stage around them, so
  each now has a dashed outline and a tag (blue "hidden wall", orange "breakable"). A hidden wall's picture is also
  drawn see-through, so the room it hides stays visible under it while you edit.
- **Your own pictures for hidden and breakable walls**: under a wall's settings, **Own picture** has **Paint new…**,
  **Edit…** and **Upload…**. Paint new opens a small canvas beside the map: paint it with the tile palette's brush
  (left click; right click erases a cell of the background or foreground layer), or **Copy from map…** an area of the
  level to start from; Save picture keeps it as the level's own and gives it to the wall. Upload takes a PNG or JPG of
  your own (at most 1024 × 1024 px). The wall's Picture pack becomes -1 ("this level's own"); Play and Install put
  the pictures into the level's package as the game's own wall pictures, and the Mod Loader moves them along when it
  installs the level under another package number. Share packs carry them. A level with a wall using one is level
  format 7 (share pack 5, chapter package format 7): an older Mod Loader says such a chapter needs newer tools and an
  older editor refuses such a share pack; an older editor opening the level file itself only warns that it comes from
  a newer editor, and Play or Install there would point those walls at a picture that isn't there: in the game such a
  wall then shows no picture at all (checked in the game; the same happens for a DLC picture pack that isn't installed). The level check says when a wall uses an own picture the level doesn't have. Own pictures are
  checked in the game on both recomps (Dojutsu's and HarmonyRecomp v0.6.0).
- **Wall pictures** (Layers, under Gimmicks): an eye that shows or hides the hidden and breakable walls' pictures, so
  you see the tiles behind them; their outlines and tags stay, and they can still be selected. Remembered in this
  browser.
- **Enemies drawn as the game draws them** (checked in the game on 2026-11-16, next to each other in a test level):
  - Ectoplasm: its orange blob with a blue edge (it showed the Man-eating Plant, which shares its sprite file);
  - Man-eating Plant: the whole plant from that file, roots, vine and head (it showed a Harpy);
  - Spittle Bone: the wall skeleton with its skull on top (it showed the Skelerang that shares its file);
  - Fleaman: on foot (it showed the file's only animation, riding a bird the game never shows);
  - Gurkha Master: green, its palette set in the game (it showed the orange set, which looks like the Blade Master);
  - Death: the Order of Ecclesia Death the game uses (it showed an unused older Death from another folder);
  - Fire Demon, Thunder Demon and Sea Demon: drawn from the texture the game draws their jointed bodies with, in all
    their colours (they showed a paler 16-colour drawing). The Fire Demon was already the right (red) demon.
  The library redoes its enemy sprites once by itself to get them (seconds, not a full rebuild).
- The gimmick settings' **Hit box** (breakable walls) has a row of its own, with left, top, right and bottom each
  labelled: its four numbers were too narrow to read.

### Enemy Maker
- **A level with an enemy made from scratch is saved as level format 7** (share pack 5), like a level with its own
  wall pictures. Before, it was saved as format 6, which the 0.2.0-ALPHA editor opens without a word and then drops
  the enemy; at format 7 that editor warns that the level comes from a newer editor instead.
- **An Ectoplasm copy's colours are the ones the game shows**: its class draws one palette row above the rows its
  sprite file names, so the colour list, the sprite and AI previews and the page pictures now use those rows (a colour
  set on the old rows changed nothing in the game). The same rule is recorded for the Gurkha Master (three rows up),
  which has no colours of its own yet. Its sprite note now also says that the blob alternates between rows 7 and 8 (set
  your colours on both; checked in the game).
- **A base-game copy with its own colours keeps them beside stock enemies of its type** (checked in the game on both recomps with zombie and Axe Knight copies, 2026-11-16):
  the game keeps one sprite set per file name in a stage, so a copy with the stock file names shared one look with the
  stock enemies, from whichever was placed first (seen in the game with a zombie copy, 2026-11-16). Install now gives
  each copy's sprite files names of their own (same length, a code per package and slot) and the HoD proxy loads them
  by that name. A chapter installed with an older Mod Loader keeps the old shared look for recoloured copies (it is
  never invisible). A level installed before this keeps the shared look until it is installed again; the Mod Loader says
  so. The Look panel note says this instead of the old one-look rule. The proxy is rebuilt for it.
- The Axe Knight's sprite note says its thrown axe stays in the stock colours: the game draws it from another sprite
  set, not the copy's (checked in the game with every palette row recoloured).
- **New enemies from scratch**: "From scratch" now comes first in the kind
  list, with clone and variant under "Start from an existing enemy…". Such an enemy has its own Art tab: add PNG
  frames (several at once) or one sheet cut by a grid (cell size, count, margin, spacing, columns, with a live
  overlay), and see what the game gets: sprite pages, palette rows, and each frame packed or as drawn. A part with
  more than 15 colours is reduced automatically, with a warning and a before / after view. The Frames tab sets each
  frame's pivot and boxes on a canvas (drag, resize, arrow keys to nudge by 1 px or 8 with Shift, zoom 1-8×, onion
  skin of the previous frame, copy boxes to the next frames): box 0 is the body, what players hit and what hurts on
  touch; boxes 1-3 are kept for later. Checks say what is missing, e.g. a frame without its body box. The
  Animations tab lists the animations (add, rename, reorder, delete), each with its frames, how long each shows and
  whether it loops, with a preview at game speed and a warning when the AI plays an animation that doesn't exist. An
  animation that doesn't loop plays once and stops on its last frame, so the AI's anim_done works. The Behaviour tab
  sets how it moves: stand still, the built-in patrol (speed, ledges, pauses, its standing and walking animations,
  with their limits checked) or your own AI in the usual AI editor ("Only my AI"; shooting is greyed out until such
  enemies have projectiles). It also sets gravity (always on for a patrol or an AI) and the collision box: from box 0
  with a half width you choose, or set by hand. The AI preview draws the enemy with its own frames, animations and
  box. Build modules makes its art, its own module and the host library for both recomps; if the compiler or the
  clone kit is missing, the clone-building dialog opens. Test in game, Preview in game and Export .hodenemy work
  for it, and the level editor's library picker adds it to a level (once a level, built first) and draws it on the
  map with its own animation. "Start from…" fills one part from any installed base-game or DLC enemy, after asking
  and replacing only that part: its art (the enemy then uses that enemy's pictures from your game and needs that base
  game or DLC installed, which the Art tab says), its frames' pivots and boxes, its animations, its AI (the official
  enemy's own AI in HoD Script, as "Only my AI") or its stats. Game pictures are never shared: chapter exports, share
  packs and installed levels carry only the need, and each player's install draws them from their own game files, or
  refuses with "needs … installed". Share packs now also carry an enemy made from scratch's build and modules, like a
  clone's. Not there yet: a separate attack box and projectiles.

### Guide
- The Enemy Maker part and chapter 5 now say an enemy can be made from scratch (they called it planned); the
  gimmick reference's hidden and breakable wall rows mention Own picture; the Mod Loader picture is taken again.

## 0.2.0-ALPHA (2026-11-16)

### Level editor
- Picking one of your own enemies in the catalog now says "Click on the map to place" with its name, not its
  internal id (such as @j4npxf).
- **My layout** (the tile palette's layout menu): arrange a tileset's tiles yourself, so the pieces you copy often sit
  together. It starts from the layout shown when you pick it (a game tileset opened with My layout already chosen, or
  after Reset: Pieces; an imported tileset: the picture as you imported it, or tileset order when it came in a share
  pack or is more than 512 tiles wide); tick
  **Move tiles**, select a block and drag it where you want it (the tiles it lands on swap into the place it left: none
  is lost or doubled, and the layout grows downwards when you drop past its end). **Columns** sets its width (narrower
  only with the right-hand columns empty), **Reset** starts again. It is kept for each tileset and saved as you go: an
  imported tileset keeps it in its tileset.json (share packs bring it along, unless you already have the same tileset),
  a game tileset in tilesets\_layouts.
  Saving tile physics and layouts now writes each file whole (never half-written) and one save at a time.
  Only the palette changes: levels and tile physics stay as they are. Imported tilesets now offer Packed and My layout
  (the stage layouts need a stage).
- **Collision codes no stage uses, tried in the game**: their folded group is now "Not used by the game's stages
  (tried in game)", and each type's tooltip says what it does in the game. The bottom half blocks (0x33, 0x3B) hold
  you 8 px below the cell's top and are walls. The top ones (0x23, 0x2B) hold you on top, but you walk straight
  through them from the side, they stop your head like a full block, and a player who stops inside a 3-tall stack of
  them is stuck. "Hazard, safe on top" (0x05) hurts only when you go into it, and "Solid 0x07 (never hurts)" is a
  plain solid block. The water platforms and ledge work like the dry ones, and inside 0x29, 0x09 and 0x2B you are in
  water. The 4-cell water floor slopes moved to "Slopes with water in the open part" (they and 0x8B/0xAB work like the
  plain slopes). The slope line now uses them for water floors too, so a water floor gets the same pieces and flat
  cells as a dry one; water ceilings keep pieces over 1 or 2 cells, as the 4-cell water ceilings are untried in game.
  The reach preview now lets players walk through top half blocks; they still stop the head in a jump or a step up.
  The level check warns about a player start inside a 3-tall stack of top half blocks, and counts top half blocks on
  the left and right edges as open where a player fits through (players walk through them; 3 cells that let them by).
- **The Axe Knight's first placement box is "No shield"** (it was "No body", a guess): the game code shows it
  takes the knight's shield away, and only without it does the knight also lunge and charge.
- **The last guessed enemy placement boxes, read in the game code**: the Spittle Bone's box is "Spit" (it sweeps back
  and forth, ±45°, and spits every 7 s, the first time 5-10 s after it appears; without it, it never spits); the
  Amalaric Sniper's is "Hidden" (it stays hidden until a player in its room is within 400 px, then appears; without
  it, it appears at once); Persephone's is "Vacuum" (she starts vacuuming, with her vacuum cleaner); the Succubus's
  (sakyu) is "No disguise" (she starts in her winged form, not disguised as a woman in a red dress). None of the boxes
  says "(guess)" any more. Fix: the level editor showed the names of sakyu and succ swapped: sakyu is the Succubus,
  succ is Yorick.
- **Level check: top half blocks stacked into a wall**: a column of 2 or more top half blocks (0x23/0x2B) with open
  space beside it, in a gap a player fits through, gets a warning, as players walk straight through them from the
  side. For a stack of 3 or more it adds that a player who stops inside them is stuck.
- **Reach preview: no walking up onto blocks**: a walk now goes one cell up only where the floor goes on, no higher
  than where yours ends: from one piece of a slope line to the next (also on top of pieces with nothing under them: a
  ramp that starts at the edge of the ground, a line drawn without fill over ground, which the preview only walked
  under, or a line drawn in two clicks with fill), or off the top of a slope onto a block level with it (a slope
  ending halfway goes on onto a bottom half block). A block one cell up, full or half, is a wall you jump onto, as in
  game, whatever is on top of it, and so is a solid or bottom half block beside you whose top is higher than your
  floor (a full block beside a bottom half block you stand on, 8 px higher), or a slope's high side, and any floor
  slope piece whose solid part is in your body's way, the same both ways (not tried in game); a platform, ledge or top
  half block up to 8 px higher you walk onto (or land on from a jump), one higher you pass under at your own height.
  Walking down a slope line goes the same way, and a ceiling at exactly your height stops neither way; before, the
  preview walked up onto any block 1 cell tall. Every move also needs room for the whole body where the floor crosses
  from one cell to the next, so a block at head height over a 2- or 4-cell slope (whose floor is partway down a cell)
  now stops a walk the preview used to let through. Nothing falls through a slope piece any more: walking off toward
  one with nothing under it stops at its foot where you can't get onto it, and a jump that drifts into one lands on
  it, but only where its line is at the jump's height (not by its high side, nor onto pieces stacked on it). Jumps are
  measured from your real floor too, from its highest point in the cell or from the edge you leave by (inside a slope
  piece up to a cell higher, on a bottom half block 8 px lower, so a jump from one reaches 8 px less high than
  before). With jump height 0 it makes no jump at all (a jump's sideways drift slid over those walls).

### Enemy Maker
- **Gravity**: an enemy can fall slower or faster than its base. Set a multiplier from 0.25 to 3 under Gravity (empty
  = as its base; 0.5 floats down at half the pull, 2 falls twice as hard). It goes through the game's own gravity scale,
  so the game's own collision code applies it: for an enemy made from a base-game enemy the HoD proxy sets it on that
  enemy only, never on the original, multiplied with the class's own (Persephone's 0.5, the Cave Troll's 0.7), again
  whenever the class's own code changes it; for a cloned DLC enemy the AI engine in its module sets it (build its
  modules again). Jumps in its AI still rise the height you ask (the preview too), and the AI check says when a jump
  is higher than its strongest jump reaches under a strong gravity. Not for variants (they run their base's shared
  code) nor for base-game enemies without collision of their own (the game's gravity never acts on them). Kept in
  the library, levels, share packs and chapter packs; an older proxy ignores it and the enemy keeps its class's
  gravity; a chapter pack whose only new thing is a cloned DLC enemy's gravity stays format 4, so the Mod Loader of
  0.1.1-ALPHA installs it without the gravity (the enemy falls as its base). Not checked in the game yet.
  - (review G1) An enemy's gravity no longer gets multiplied twice once in a while: when the HoD proxy reloads
    changed settings between stages, or forgets old enemies, it puts the class's own value back first, and the DLC
    engine does the same, so a living enemy never ends up with its gravity squared. A cloned DLC enemy whose exe
    stand-in isn't ready on its first frame is looked up again (every half second) instead of keeping its base's
    gravity for life. Persephone's 0.5 is set before her first think, as read in the game's code, and the proxy
    keeps her at 0.5 × your value whatever the order. The preview and AI check would use 1.0 for the Cave Troll
    with "only my AI" (its 0.7 comes from its own think), though it has no "only my AI" today.
  - The HoD proxy's log line for an enemy's gravity now names the value that really applies: it said "0.5 (its own
    1 x 0.50)" for a Cave Troll whose gravity was 0.35 (its own 0.7 x 0.5), as it was written before the troll's
    own code set its 0.7. The line now comes once the class's own value is known, reads "0.35 (x0.50 of its own
    0.7)", and comes again (up to 3 times a class) when the class's own value changes. Only the log changed: the
    gravity itself was right (checked in the game).
- **`attack own`: a base-game enemy's own attack** (the Skeleton's bone checked in the game). In the AI, `attack own` (or the
  action "its own attack") makes an enemy made from a base-game enemy use its class's own attack, so the real
  projectile comes out, made by the game's own code with its own timing: the Skeleton's bone and the Axe Knight's
  three axe throws (`attack own 1` to `3`; with "Only my AI" too: the enemy plays the throw and stands still meanwhile), and beside their own AI the Skeleton
  Gunman's bullet, the Merman's spit, Malachi's spell, the Nova Skeleton's beam, the Man-eating Plant's seed, the
  Frozen Shade's ice, the Harpy's feathers, the Amalaric Sniper's bullet, the Moldy Corpse's gas and the Imp's shot.
  Beside its own AI it starts only from the states its own AI starts that attack from, your moves and jumps wait while
  it runs, and your `anim` / `attack N` are ignored while its own attack waits on its animation. It counts toward the shot limits (8 a second). The AI check refuses it on enemies that have no attack of their
  own it can start (the touch-only ones say so) and on DLC enemies, and says what each enemy's own attack does. The
  preview plays the attack and marks where the projectile comes out (its real path only shows in the game). "Its own
  AI" of those twelve enemies now uses it. Such an AI needs the new HoD proxy (AI engine 2): Install, Play and the Mod
  Loader write it again; a proxy from older tools leaves those enemies as their bases.
- **Fixed in `attack own`** (after a review and a first game test):
  - The Axe Knight never threw its axe: "Only my AI" looped its charge wind-up instead of its throw, and beside its own
    AI it stood still for good. It now plays its real throw (animation 1) and its own code throws the axe 43 frames in;
    beside its own AI it starts the throw from its patrol or its approach, as its own AI does, then goes back to
    approaching.
  - An `attack own` right after a `jump` (in the same moment) started the throw in the air; it is refused now, as it is
    in the air.
  - With "Only my AI", an `anim` or `attack N` while the attack plays now ends it at once (it froze the enemy for 5 s and
    could throw on the wrong animation). Beside its own AI, `jump` waits while its own attack runs, and `anim` /
    `attack N` are ignored while it waits on its animation (the Merman froze when its wind-up animation was replaced).
  - Malachi, the Frozen Shade, the Amalaric Sniper, the Skeleton and the Axe Knight now stand still while their own
    attack runs (Malachi slid through walls on your AI's last move, the Sniper drifted for over 2 s). The Amalaric
    Sniper's own attack is no longer refused almost always (it hovers: it was taken for airborne). The Frozen Shade
    starts it only while it floats (not in its turn), and the Skeleton and the Axe Knight turn to face the player first,
    as their own attacks do. The timers their own attacks reset are reset too (the Sniper's, the Imp's, the Moldy
    Corpse's).
  - The Enemy Maker's texts say what each own attack really does and when (no hurt state where the enemy has none; the
    Harpy only once it has noticed a player; the Frozen Shade fires with no animation of its own). The preview starts
    one attack at a time (not 8 a second), refuses it in the air, holds the enemy while it runs and marks the projectile
    at its real time.
  - "Its own AI" of the Axe Knight (its throw is now its own attack, its charge only a wind-up), the Merman (no lunge:
    it spits and backs off; no animations while its own attack runs), Malachi and the Amalaric Sniper.
  - A refused `attack own` still counts toward the shot limits (the AI language's counter is shared with DLC enemies and
    stays as it is).
- **Fixed beside its own AI**: an Axe Knight hopping with `move forward` and `jump` went backwards in the air (its own
  code draws it facing left while airborne). It now keeps the way it took off and lands walking that way.
- **Fixed after a second game test and review** (beside its own AI unless said):
  - The hopping Axe Knight still turned round after about 6 s, in the middle of the floor: in the moment right after
    each jump the game still says it stands, and its own code, finding no floor under it, turned it there. That moment
    now counts as in the air, so it keeps going the way it took off through every hop; a second `jump` or an
    `attack own` in that moment is refused. A `face` that holds its side (in the same AI state) holds through the hops
    too, until its own movement turns it on the ground (its 5 s turn while walking), as before; after that its own
    walk keeps turning it every 5 s, as without your AI.
  - Turning back on landing happens only where its turns in the air are not its own (the Axe Knight's patrol, the
    Merman's wander and walk) and only when it lands in the state it jumped in: an Axe Knight approaching the player
    that turns toward them in mid-air now lands facing them.
  - The Merman's "Its own AI" copy froze in its wind-up after two attacks: its own AI had started the wind-up and the
    copy's `anim 0` replaced the animation it waits for. `anim` and `attack N` are now ignored while its own attack
    waits on its animation, whether your AI or its own started it, and the copy plays no animations of its own.
  - The Axe Knight's other two attacks are axe throws too: `attack own 2` (straight, at 150 px/s) and `attack own 3`
    (a lob), both with its animation 2 and the axe 20 frames in, in both AI modes. Its "Its own AI" uses all three
    where its own roll picks them. Starting a throw also resets its step count and speed, as its own approach does.
  - `attack own` is refused in the air also with walls off (while the enemy moves up or down), and when the game's
    answer can't be read.
  - The AI preview turns the Skeleton and the Axe Knight to the player before their own attack (the projectile's
    marker leaves from where it stood, the way it faced), keeps the Moldy Corpse standing during its own, and says that
    it does not run the enemy's own AI (in the game `attack own` starts only from the states its own AI starts it
    from).
  - Texts: the Skeleton stands while it throws (the engine stops it at once; its own throw stops only at frame 19); the
    Frozen Shade stops at once (its own code slows it to a stop), and its 5 s rest outlasts the engine's 5 s limit, so
    your moves come back just before it ends.
- **Fixed after a third game test and review** (beside its own AI unless said):
  - With walls off, a Skeleton falling through the floor threw its bone in mid-fall (in the game: its own throw started
    while falling at 530 px/s), and its `jump 48` never rose. With walls off the engine now asks the floor under the
    enemy's own feet, and only while it is not moving up or down: `jump` rises again, `attack own` is refused while it
    falls or rises, and with only your AI an Axe Knight with walls off standing on solid ground can use its own attack
    (it was always refused; beside its own AI it can't: see below). The `on_ground` sensor follows the same rule. Both
    AI modes; the preview does the same.
  - `on_ground` now reads 0 in the moment right after a `jump`, where a second `jump` and `attack own` are refused.
  - `anim` and `attack N` are ignored only where the enemy's own attack waits on its animation (the Merman's wind-up
    and recovery, the Skeleton's throw, the Axe Knight's three throws, Malachi's casting animations, the Amalaric
    Sniper's aim, the Moldy Corpse's breath), no longer during the Frozen Shade's shot and 5 s rest, the Imp's and the
    Harpy's attacks, the Axe Knight's pick of its attack (which lasts until a player comes near), or the Skeleton in
    the air.
  - The Axe Knight's 5 s walk turn and the Merman's 4 s wander turn, when they come due just as it jumps, are kept on
    landing (they were turned back as if they were the noise of its own checks in the air). The Merman's 1 s re-aim
    while it walks is still turned back then (it can't be told apart in the air).
  - The AI preview backs the Merman off after its spit (100 px/s for 0.8 s, slowing) instead of standing, and lets the
    Imp move on until its shot (it stood at once).
  - Texts: the Axe Knight's first throw is a straight throw from lower down, not an overhand one ("Its own AI"); the
    `attack own` texts say when `anim` and `attack N` are ignored, and "plus mine" says so for the enemies whose own
    attacks wait on an animation.
- **Fixed after a fourth game test and review** (beside its own AI unless said):
  - `anim` and `attack N` were not ignored during the Axe Knight's own lunge and charge, which wait on their
    animations as its throws do (another animation would cut them short). They now are. It lunges and charges from
    the start without its shield (the level editor's "No shield" box on the Axe Knight); with its shield, once the
    shield is broken.
  - Beside its own AI, `walls off` makes the Axe Knight, the Minotaur, Yorick, the Mimic and the Dead Warrior
    sink through the floor: their own AI pulls them down whenever it finds no floor, and with walls off it never finds
    one (in the game the Axe Knight fell through the floor and never attacked). Gravity off alone does not stop it;
    with gravity off, a `move stop`, `move hover`, `move home` or `move fly toward player` holds it while it lasts.
    The AI check now warns when such a script says `walls off`; with only your AI the Axe Knight's walls-off attack
    works as before.
  - `walls on` said in mid-air read as standing for that moment (the game's own "standing" flag is updated only while
    walls are on), so `jump` and `attack own` went through in the air and `ledge_ahead` was wrong. That moment now uses
    the walls-off rule. Both AI modes.
  - `jump` with walls off and gravity off is refused: nothing would bring the enemy down again, so it rose for ever.
    Both AI modes; the preview does the same.
  - The AI preview: `ledge_ahead` follows the engine's `on_ground` with walls off, and the Merman's own attack ignores
    your `anim` / `attack N` only in its wind-up and recovery, not its back-off, as in the game. The page says that
    for the other enemies the preview ignores them through the whole attack.
  - Texts: another animation during an attack that waits on one would cut the attack short; only the Merman's wind-up
    and the Moldy Corpse's breath would freeze (they said "freeze" for all).
- **Fixed after a fifth game test and review** (beside its own AI unless said):
  - A repeated `anim` could stop an enemy's own AI for good: the Axe Knight with `every 0.5: anim 0` never attacked
    (in the game it stayed in its approach for 54 s), because its approach waits for its walk to finish a few times and
    each `anim 0` started the walk again. `anim` of the animation the enemy is already playing now does nothing
    until that run ends (as the game's own code asks for it; a finished one-shot plays again; both AI modes), and beside its own AI `anim` / `attack N` are ignored in the
    states where its own AI moves on only at the end of one of its animations: the Axe Knight's approach, the Frozen
    Shade's float, the Harpy's flight about the player, the Amalaric Sniper's aim and moves, the Nova Skeleton (all
    its states but its 1 s rest after each beam), the Moldy Corpse's standing up. The AI check warns when a "plus mine" script plays animations on these
    enemies.
  - `anim` and `attack N` are now also ignored where the Frozen Shade's turn and dash, Malachi's melee attack and
    landing, the Amalaric Sniper's jump and the Nova Skeleton's beam wait on their animations (another animation could
    freeze the Frozen Shade's dash for good), whether or not your AI started them. The texts say so per enemy.
  - `jump` beside its own AI rose too little for the Dead Warrior and the Moldy Corpse (about 34 px for `jump 48`) and
    for the Axe Knight while it approaches (about 35 px): their own AI adds a pull of its own while they are in the
    air, which the jump now allows for.
  - Smaller: the AI preview follows the engine when `walls on` is said in mid-air, and does not start over the
    animation a base-game enemy is playing; the preview note no longer says the Moldy Corpse's attack has timer parts.
- **Fixed after a sixth review** (beside its own AI unless said):
  - The base-game names of sakyu and succ were swapped in the Enemy Maker and the AI check: sakyu is the Succubus,
    succ is Yorick (their sprites: the Succubus's animations are named fly, kiss, bite; Yorick is a skeleton). The
    "its own AI" entries are renamed too; the Succubus's, which read her leap at a player as a skull kick, is
    rewritten with her animations' names and her code: her disguise as a woman in a red dress, her wait for a player
    before she walks, her leap (a slowing lunge), a bite only when she touches a standing or walking player (she clings
    for 0.9 s, then springs back) and, on a miss, her walk again after 0.8 s. Yorick's throw is no longer called a
    cast.
  - With `walls off`, the Skeleton stays in its fall state on solid ground (its own AI finds no floor under it): its
    picture is hidden and its falling pose shown, its own walk and throw stop (it glides on in its falling pose
    unless your AI moves it), `attack own` is refused and your `anim` plays on the hidden picture. Glasya Labolas,
    the Fleaman, the Cave Troll, Malachi and the Merman wait for a floor in some of their own states (a landing, or
    the Merman's walk) that never comes with walls off. The AI check now warns for each (read in the game's code,
    still to check in the game).
  - The warning on enemies whose own AI moves on only at the end of an animation offered "only my AI" "for full
    control" on enemies that don't have that mode: it now offers it only where it exists (the Axe Knight), and gives
    the right reason (switching animations there, or `attack N` again and again, would hold it in that state).
  - Texts: "play animation" of the animation already playing does nothing until that run ends (it said it never
    starts again; a finished one-shot does play again), so right after `attack N`, `anim N` does not make it loop
    until said again; that note now shows in both modes with an AI of your own (not with "Its base's AI"). The waits named on the page are not only attacks (the
    Frozen Shade's turn, the Moldy Corpse's rising and turn, Malachi's landing, the Sniper's jump). The Nova
    Skeleton's animations do play in its 1 s rest after each beam (its start lasts a single frame). The preview note
    on ignored animations now also shows for "plus mine" scripts that play animations without `attack own`.
  - The "its own AI" summaries now name the level editor's boxes: the Spittle Bone spits only with "Spit" (its head
    shake is that sweep-and-spit; it has no quicker variant), Persephone's "Vacuum" is her vacuum mode, and the
    Amalaric Sniper appears at once unless "Hidden" is set, when it waits for a player within 400 px before it moves.
- **Fixed in the AI preview**: `jump` now works only when the enemy stands (it jumped again in mid-air), and the Dead
  Warrior and the Man-eating Plant are drawn facing the right way (their pictures face right).
- **Preview in game** rooms are now at least the size of the game's view (120 x 68 cells, as the level editor's
  minimum and Test in game's arena), the floor near the bottom, so the room no longer sits in a corner of the screen
  under the HUD with a jumping camera.
- **Preview in game's room has a background**: it was plain black in the game, because Chapter 1's commonest
  background tile, which the room laid on every open cell, is an all-black filler. The room now leaves the
  background tiles empty when that tile is such a filler, so Chapter 1's far picture shows behind it. Not seen in
  the game yet.
- **The AI preview looks like the game**: the enemy is drawn with its own sprite animations, playing the ones its AI
  plays, with their real lengths. They are mirrored by its facing and use your colours. The player is the character
  picked under the preview, drawn with its idle animation from your game files. The room is drawn in tiles, framed
  like the game's close view, with shots as glowing markers and `say` as speech bubbles. The preview uses the same
  **Layout**, **Distance** and **Facing** as Preview in game (platforms, slopes, a pit, a wall, a ledge). The
  enemy walks, falls, stands on slopes and finds walls and ledges there with the game's own collision rules.
  **Each character's real body** counts: its box from the game's player code (Maria's is 32 px tall against Soma's
  40, Simon's and Getsu Fuma's 30), and the enemy aims at its middle, as in the game. A sprite that isn't available
  (a character pack not installed, a base-game enemy without sprites) is drawn as an outline of the body, and the
  note says so.
- **Fixed in the AI preview**: `anim_done` was true on every frame until an animation played, so `if anim_done` rolls
  fired constantly. It now follows each animation's real length and loop setting, as the game does: a looped one
  ends once a cycle, a one-shot once.
- **Preview in game** (the AI page, under the preview): starts the game with fast Play straight into a small room with
  the enemy you are editing, so you see the real enemy and its AI in the game. Pick the **Character** (or the one the
  menus pick), the **Layout** (same level, the enemy on a platform above or a floor below, a 45° or 2-cell slope up or
  down between you, a pit, a wall, or the enemy on a ledge; the same rooms the preview above draws), the **Distance**
  and whether it starts **facing** you. It saves the enemy first, asks before starting, uses the Play slot (chapter
  32, replacing the level editor's Play copy) and asks before closing a game that is running; the line under it
  follows the start. A cloned enemy needs its module built first, as for Test in game. Not tried in the game yet.
- **Its own AI**: the AI section of an enemy made from a base-game or DLC enemy now shows what that enemy's own AI
  does: a short summary, its states, and how close the written copy is (close, partial or rough). **Show original
  AI** opens it in HoD Script (read-only) with a list of what the script can't express. **Copy to my AI** copies it
  into your own AI like "Start from…". Both ask before replacing any AI of your own (even rules with only start
  actions, a one-state machine, or a script kept from another level) and name what goes. From "Its base's AI" the copy
  runs as "Only my AI" and the status says so, and that the copy is an approximation of the real AI. In "Its base's AI
  plus mine" it first asks whether to switch to "Only my AI": beside the original, once the copy says `move` its
  movement replaces the enemy's own, but every attack happens twice, and the copy's `move` can stop the enemy's own
  attacks that come from its movement. Bases whose summary isn't written yet say so; a damaged file says it is damaged.
  The written copies were checked again: R. The Count no longer spins in place before a dash (he turns once and dashes
  away from the player to the room edge behind him), R. The Creature and R. Mummy Man no longer restart their standing
  animation every frame, Legion sheds all 9 pieces below half HP and sends no background bodies during an attack,
  R. Medusa's lane and reappearing are written out, R. Vampire Bat's swoop now drops to the player's height,
  R. Skele-Dragon's fireball flies straight (the shot ignores the aim), and R. Skeleton's ledge jump, R. Dragon Cannon,
  Slogra, R. Grim Reaper and R. Axe-Man follow their code more closely. Summaries say how to see R. Queen Medusa,
  R. Fish Man and R. Black Knight wake in the preview.
- Building a cloned enemy's modules no longer leaves about 140 MB of temporary files per game version behind in
  `work\enemy_modules`: they go once the module is built (a failed build keeps them, to see what went wrong), and
  with the build when it is removed. **Clean up builds** also offers to remove the ones earlier builds left; it
  never touches a build that is still running (a failed build's files are offered after 3 hours).
- The Enemy Maker's AI check now has the same size limit as Install: an AI just under 64 KB passed the check and
  then failed at Install with "the AI is too large" (the last 8 bytes hold the enemy's gravity).
- Enemies made from base-game enemies, with an AI and colours of their own (phase 1, not checked in the game yet):
  **Make from** lists the 43 base-game enemies ("Base game (HoD proxy, no build)"). Such an enemy needs no module and
  no build, on both recomps: the HoD proxy gives each of its objects a copy of its class's function table whose think
  and first update are the proxy's (the original enemies, their tables and their objects are never changed). Its AI
  runs beside the original's ("Its base's AI plus mine") for all 43, or alone ("Only my AI") for the Zombie, Skeleton,
  Axe Knight and Bat; its colours and repainted pages come from its own sprite folder in the level's package for 39 of
  them (not yet for the Treant, Final Guard, Buer and Gurkha Master; a few keep some parts in the stock colours, and
  the page says which). Install and Play write `hodmods\baseclones.txt` next to the game for the proxy, which checks
  every line. An AI that no longer compiles, a damaged recipe or a missing sprite file of such an enemy is said by
  Install, Play and the Mod Loader (that enemy then runs as its base, or in the stock colours); building a level
  checks that the copied sprite folder has the file the proxy loads (without it the enemy would be invisible). Chapter
  packages with such an enemy that has an AI or colours of its own are format 5: the Mod Loader of 0.1.1-ALPHA and
  older says they need newer tools instead of installing plain copies (those made from base-game enemies with neither
  stay format 3, with cloned enemies format 4). In the editor, such an enemy is drawn in its own colours, as cloned
  enemies are.
- **Levels with the new enemy settings are level format 6, and their share packs version 4**: a level with an
  enemy made from a base-game enemy that has an AI or colours of its own, or with an enemy that has a gravity of its
  own. The editor of 0.1.1-ALPHA (which keeps an AI and colours on cloned enemies only, and never keeps gravity) now
  says such a level comes from a newer editor instead of dropping them on its first save, and refuses such a share
  pack as made with newer tools. Other levels keep their format.
- Enemies made from base-game enemies, phase 2 (not checked in the game yet): their AI can **shoot** (the same
  projectiles as cloned enemies, made the way the game makes a DLC enemy's; the players need that DLC; at most 3 a
  frame and 8 a second, as before), **wall_ahead** and **ledge_ahead** work (the game's own collision queries at the
  enemy's position) and **move patrol** turns at walls and ledges. Walls, gravity and jump act only on the 28 that
  have collision of their own; on the 15 others (the Bat, the ghosts, the Witch, the Imp, the demons and other flyers,
  and the turrets) they do nothing, and the AI check says so. With "Only my AI" the Zombie now shows itself (its own
  code keeps it underground until it rises), and `anim` / `attack` play an animation from its start, looped as the
  enemy's own code plays it (`attack` once). An AI now starts only once the enemy is set up in the stage. Such an AI
  is compiled for the new proxy (engine 2): Install, Play and the Mod Loader write it again; a proxy from older tools
  leaves those enemies as their bases.
  In the same phase: `on_ground` reads the game's answer the right way round (it said "in the air" while standing,
  which also turned round `ledge_ahead`, `jump` and patrol's turns at ledges); `wall_ahead` and patrol look just past
  every one of the enemy's own collision points, so wide enemies turn at walls too and the Zombie sees a one-tile
  block on the floor, and they also use the game's own "hit a wall" mark; `ledge_ahead` looks below the enemy's own
  feet, so enemies that stand above their feet (the Skeleton, the Axe Knight and others) no longer turn round every
  frame on flat floor; on the 15 without collision of their own "gravity" now does nothing at all, as the AI check
  says, and the AI preview treats exactly those 15 as flyers on which walls, gravity and jump do nothing; a `jump`
  turns gravity on when the AI never set it with "Only my AI", and no longer overrides the enemy's own gravity beside
  its own AI (there it does not jump while the enemy has its gravity off), nor starts while the enemy has turned its
  own collision off; `anim_done` right after an `anim` or `attack` reads the new animation (it read the old one's
  end); a shot that finds no room is logged as such and tried again at the next `shoot`. The proxy runs at most 64 such enemies with an AI or
  colours of their own: Install, Play and the Mod Loader now name the ones past 64 (they run as their bases).
  Patrol on slopes: going up a 45-degree slope `wall_ahead` no longer sees the solid ground under the slope as a
  wall (it skips the same points the game's own collision skips on slopes), and going down one `ledge_ahead` no
  longer sees a ledge at its top (it looks deeper before it calls it a ledge; a real drop of 16 px or more still
  is one), so a patrolling enemy walks up and down slopes instead of turning at every one. `walls on` no longer
  makes an enemy fall through the floor when its own code has removed its collision points (the
  base classes syoku and fm68 do that); an enemy that stands on feet points of its own with gravity off no longer
  reads a ledge every frame.
- Enemy AIs move by the game's own rules (not checked in the game yet; for enemies made from DLC enemies, build
  their modules again: the Enemy Maker marks the ones built by older tools, and Install, Play, the Mod Loader and the
  chapter and share pack exports now say "built with different AI rules than these tools: rebuild it in the Enemy
  Maker" too, without stopping anything; also for a module built by newer tools). `jump H` now rises H px under the game's own gravity (it rose about half as high again: the
  AI assumed a stronger pull than the game's), also for the enemies whose gravity the game makes weaker (Persephone
  and the Cave Troll), also while running at full speed (the game's speed limit counts the jump and the run together), and
  at most 1700 px (the AI check warns about a higher one); an AI that turns walls off falls at the game's rate, and
  `jump H` with walls off rises H px too; `move` goes no faster than the game moves an enemy (8 px a frame; the AI
  check warns about a faster speed), except the base-game enemy frank, whose own movement has no such limit. Enemies made
  from DLC enemies: `wall_ahead` and patrol see a wall just past the enemy's own sides, so wide ones (the Warg,
  Slogra, the Panther, Higuruma, Kyokotsu) turn at walls instead of pushing against them, and low half blocks and,
  for flyers with walls on, low blocks count (also for short enemies such as the Panther and the Nomi when the
  game's slope query can't be used); with no stage loaded they see no wall and no ledge; `ledge_ahead` looks below the enemy's own feet, so Slogra no longer
  sees a ledge every frame on flat floor, and patrols walk down 45-degree and gentler slopes without turning at the
  top. Enemies made from base-game enemies: turning (patrol, `face`, `turn`, moving toward something) now turns the
  picture too, the way the game's own turns do (they walked backwards after a turn and shot from their back), and
  with "Only my AI" a Zombie placed facing right is drawn facing right from the start (it walked right drawn facing
  left). The AI now turns each of them with its own enemy's turning code from the game (the game's own turn
  function where the enemy has one, else the same picture flips and the same values its own turn sets with them), so
  parts that turn with the body follow as in the game: the Axe Knight's shield moves to its front side at every turn
  (also with "Only my AI"), halfh, cyupa, frank, frdm, thdm, sedm, nirus, syoku, wdrag, oferia and pros turn their
  other parts with the body as their own code does, maze's parts follow its body, and halfh, pros, evil, fm68 and
  the Axe Knight walk on the way they face after a turn instead of walking backwards. buer turns the way it bounces
  off a wall (it rolls the other way and its face, once shown, follows). boosk and ent never turn round in their own
  code (boosk's changes of direction are its crawl turning round corners), so the AI no longer turns them: as on
  the DLC enemies that never turn, `face` and `turn` only change which way they go, shoot and look for walls (an AI
  turn used to send boosk the wrong way at its next corner). dula00 no longer plays its turning animation after an
  AI turn (it cut its attacks), and an AI turn waits while dula00 is turning by itself and is made once it has
  finished (it was lost). halfh drawn without its own turn code no longer faces backwards. The side the AI
  reads is the way the enemy is drawn (some enemies' own AI turns them without the value the AI read before). With
  "Its base's AI plus mine", a patrol turns once at each wall even when the enemy's own AI keeps facing it the other
  way (seen on Yorick, which turned about 8 times at each wall; still to check in the game), and a `face` or
  `turn` holds for the rest of that AI state until the enemy turns itself (at a wall, to attack): the Axe Knight no
  longer flicks back toward the player a few frames after each AI turn, the Merman (fm68) with `face player` no
  longer shows its other side for a few frames, and halfh and evil no longer walk into walls or get stuck turning
  there; the Merman also walks the way it faces while it wanders (it walked backwards after a turn there), the Axe
  Knight no longer turns round by itself soon after an AI turn (its own turn timer now counts the AI's turns as its
  own do), pros's own turn toward its target ends a held `face`, and `face player` or moving toward the player no
  longer turns an enemy back toward a wall or ledge its own code has just turned it away from, nor pushes it that way
  (buer was pushed into the wall again and again, sparks and sound each time; the Axe Knight walked off ledges and
  the Merman (fm68) ground against walls: an earlier fix for those two never took effect, because both show their own
  turn a frame late and look further ahead than the AI did; the AI now asks the Merman's and the Axe Knight's own
  wall and ledge checks, from the game's code, where they turned, so the Merman also stays at a one-tile step down
  and the Axe Knight at a wall it turns at from 15 px away; checked in models of their own code, still to check in
  the game). It waits until the player is no longer past the point where the enemy turned or the AI changes state,
  so beside its own AI such an enemy does not follow a player down off a ledge it turned at. This applies to the
  enemies whose own code turns them at walls and ledges: the Merman, the Axe Knight, Malachi (at walls only; its
  bounce off a wall the AI now notices) and Buer; the Enemy Maker's AI note and check say so only for those, by the enemy's name, and
  the check also counts `move fly toward`. `wall_ahead` again means only a wall in front: an AI with "wall_ahead:
  turn" no longer turns the Axe Knight back and forth at a wall or holds the Merman stuck there. The Brute preset
  now faces the player as it chases and hops at a wall or when its enemy's own AI keeps it turned away, and waits
  while no player is alive. `move forward`, `shoot`, `turn` and the facing, wall and ledge checks go the way the
  enemy walks rather than the way its picture faced a frame ago (the Merman with `move forward` ground into a wall
  it had turned at). A `jump` beside the Axe Knight's own AI now rises as high as asked: its own code adds extra
  gravity while it is in the air, and the jump now counts it (`jump 48` rose about 30 px, so the Brute could not
  clear a two-tile wall; seen in the game, the fix still to check there). In the air the AI no longer reacts to the
  Axe Knight's and the Merman's own wall checks, which in their walk turn them round every airborne frame: the Brute's
  hop now goes at full speed instead of half, the Merman makes progress in the air, `move forward` moves in the air
  (it moved 0 px), and shots and the facing, wall and ledge checks no longer swap sides every frame; a `jump` also
  ends the wait at a wall the enemy's own AI turned at. Malachi, Lerajie, the Disc Armor and the Skeleton Gunman,
  which the game never stops at a wall sideways, no longer walk into walls under an AI: Malachi stops where its own
  wall check (from the game's code) finds the wall at the edge of its body, and its bounce off a wall is seen there;
  the Disc Armor where its own wall check (from the game's code) finds one while it stands, Lerajie and the Skeleton
  Gunman where a probe 10 px ahead finds one, and the AI check says so (for Lerajie also that its own turn at a wall,
  which needs it at the wall, is lost). After Malachi's bounce, `turn`
  turns its walk back (it did nothing) and a turn away no longer sends it back into the wall. The Merman's and
  Malachi's own wall checks are not asked on an animation frame without a hitbox (they would read a box that is not
  there). Malachi's walk in its bounce state is a hop and a float, all in the air: the AI now notices its bounce
  there too (it was ignored in the air), so a chase lets it float away from the wall instead of holding it there and
  `move forward` follows its bounce, and a turn toward the wall while the wait holds no longer sends it back. In the
  air the wait at a wall the enemy's own AI turned at now holds unchanged (chase and face turned the Axe Knight toward
  the wall in the air and it paced at a small step down), a side chosen with `face` or `turn` is kept through a hop
  (the Axe Knight's own check turned it round on the first airborne frame), and a turn of the enemy's own at a wall on
  an airborne frame is noticed when it lands. A `jump` beside the Minotaur's, Yorick's and the Mimic's own AI
  now rises as high as asked too (their code adds extra gravity in the air). Checked in models of the game's order,
  still to check in the game. With "Its base's AI plus mine" on the Spittle Bone or the Treant, the AI check now warns that `face` and `turn`
  only change the AI's direction, never the picture (the Treant can visibly walk backwards); the HoD proxy's log no
  longer runs two lines together (its "baseclones" lines too), and the proxy uses less stack while the game loads it;
  `anim_done` works for looping animations; `distance(home)` counts from where the enemy stands when its AI
  starts, so the "chaser" preset walks back home and stops there. Both: a step down of less than 16 px onto a thin
  platform is no ledge, a short hop no longer finds a ledge on its way up (a patrol turned mid-hop), and a shot starts
  at the front of the enemy's body at half its height rather than at a fixed spot. The AI preview follows the same
  rules: jump heights (with the enemy's own gravity where the game changes it), gravity (walls off too), the speed
  limit (none for frank), turning at walls a body's width away (1 px wider than before for enemies of an odd width), and the four "Only my AI" base-game enemies' looping animations.
- Enemies made from DLC enemies now move, turn, animate and shoot through the enemy's own game code instead of the
  AI engine's copies of it (not checked in the game yet; build their modules again: the Enemy Maker marks the ones
  built by older tools). Speeds, gravity, "walls off", animations and showing the enemy at the start of "Only my AI"
  use the game's own functions on the enemy. Turning uses the enemy's own turn code for the 16 that have it (the
  Zombie, the Mummy, the Panther, the Warg, Gaibon, Ryukotsu, Dracula and others), so what turns with them turns
  too, such as the Zombie's own walking side and the Fuma enemies' extra parts. Shots go out the way the enemy's
  own code sends them for the 22 that can shoot by themselves. Each of these is checked before it is used; where
  one can't be confirmed the AI does the same thing itself, as before. Jumps and falls with walls off still use
  the AI's own maths (the game has no jump function to call).
  The Bone Pillar, Death, the Ghost, the Medusa Head, the Fleaman and Hisyouka (whose pictures face right) no
  longer face and walk the wrong way under an AI (`face player`, patrol, `move forward` turned them backwards).
  Where the AI has to stand in for an enemy's own turn code, it now turns the same parts that code would, the same
  way (the Oxocutioner's, the Chimyriad's and The Count's extra parts), and the enemy keeps facing the right way
  afterwards; the enemy's turn code is only used when the enemy has all the parts it turns. The stand-in also sets
  what that code sets beside the turn (the floor check in front of the Zombie, the Panther, Kyokotsu and six others;
  the Warg's and Ryukotsu's part link; Ryukotsu's facing in some animations, its animation read through the
  enemy library's own function as Ryukotsu's code reads it), and where the enemy's turn code can't
  be confirmed it no longer writes any of its values, only the picture flips. The Count beside his
  own AI no longer turns back the frame after the AI turns him. The Phantom Bat, Queen Medusa, the Fire Pillar,
  Peepilliary, Beelzebub and Legion never turn their bodies in their own code: the AI no longer flips their
  pictures, patrol on them no longer shakes back and forth at a wall (Legion's did), and the AI check says that
  `face` and `turn` there only change where they go (on Legion `anim` shows nothing either). Calls into the
  enemy's own code keep their data out of the way of the stack those calls use; a shot that would need more room
  than the moment has is skipped instead of risked. When the AI has to stand in for the Chimyriad's turn code, its
  second set of parts is now turned through the enemy library's own function too.

### Guide
- **New chapter 5, "Giving an enemy a new look"**: an enemy that looks like nothing in the game, from your own pixel
  art to a level, step by step, with the Wickwalker (shown in the pictures; not shipped with the tools), a new look for
  R. Fish Man that keeps its frames, hitboxes and code: what you can change and what the base decides, drawing the
  art, making it in the Enemy Maker, its AI, and putting it in a level. The chapters after it are one number higher
  (6-13).
- **Screenshots taken again** from the current tools: the editor window, Copy from stage, Rooms from the game, the
  inspector (now on an Axe Knight with its placement boxes), the Objects list, Level settings and the level check. The
  text says what changed on those screens (the difficulty and help buttons in the top bar, Custom enemies in Level
  settings, the placement boxes).
- **Annex: Enemy AI script reference** (at the end): every statement, value, sensor, action, move, projectile, AI
  mode, limit, preset and warning of the Enemy Maker's AI language, how the Rules and State machine tabs map onto it,
  and example scripts. It is made from the AI code itself (tools/docs_ai_reference.py), and tools/make_guide.py puts
  the current version into the guide each time it builds the PDF.

## 0.1.1-ALPHA (2026-11-14)

### HoD Tools
- The **Enemy Maker** has a tab of its own in HoD Tools, next to the Mod Loader and the Level Editor. The editor's
  "Enemy Maker…" link and the Enemy Maker's "Level editor" link switch tabs instead of replacing the page you are on,
  so the level you are editing stays open. "HoD Tools.exe enemies" opens on it. Back in the editor, an open Custom
  enemies dialog shows the enemies made or changed meanwhile.
- Closing HoD Tools asks first while the Enemy Maker sets up clone building or builds a module (closing stops it), as
  it already did for unsaved changes; the question names each tool with unsaved changes.

### Enemy Maker
- **Clone building in an install of the older PC build** ("Set up clone building…" in the Enemy Maker): the tools next to an install
  made by HarmonyRecomp's setup can now build cloned enemies' modules, which needed a build of the recomp from source before.
  It fetches the build tools of the game's own release from HarmonyRecomp's GitHub (the release package and toolchain, about
  170 MB), asks before each download and checks each file against the size and SHA-256 built into the tools for that
  release (these tools know HarmonyRecomp v0.6.0; an older version is told to update the game with HarmonyRecomp's setup, a newer
  one to update the tools, in the status line and the dialog). Files already on this PC (the ones the setup kept in
  .setup\downloads, or earlier downloads) are used only when their SHA-256 is the release's: a damaged copy is skipped
  and the download is offered instead. Opening the dialog goes online for nothing. Microsoft's C++ headers and libraries
  come from Visual Studio 2022 or newer when it is installed with C++ tools 14.44 or newer and a Windows SDK; otherwise
  from the ones the setup kept in .setup\msvc (also after the install was moved); otherwise they are downloaded (a
  300-500 MB download, about 1.3 GB on disk once unpacked; the step shows both) only after you accept Microsoft's
  license in the page (its link is shown there; nothing contacts Microsoft before you say yes; after the yes, the
  license Microsoft's servers name for the download is checked first, and when it is another link the page asks again
  with that link before anything is downloaded). The free space is checked once, before the first question: about 5.3 GB
  while the kit is made with Microsoft's components to download, 3 GB without; a Repair of those components alone, 2.3
  GB and the release package when it is not on this PC. It then runs the release's own build script (the game code is
  translated, not compiled: about half a minute here) and keeps only what a module build needs, about 230 MB in HoD
  Editor Files\work\clonekit, with the release's two zips (about 170 MB) kept next to it for a Repair, named per release
  (harmonyrecomp-package.v0.6.0.zip), so one release's zips never overwrite another's (zips kept under the plain names
  by earlier builds are renamed when their SHA-256 is a release's, not downloaded again: when a setup starts or
  something is removed; opening the dialog changes no file). It shows each step with its size and source, can be
  cancelled and resumed (a download that finished before is checked and used without asking again, and asked about again
  if it changed meanwhile; when the old copy it replaces, or the download itself, is held by another program, it names
  the one held: close the program, then Resume; a server that sends more than the release's file is stopped at once and
  the partial download deleted; a partial download is never resumed for another release; a broken connection says to try
  again with the button the dialog shows; after a failed build step, the next Resume unpacks the kept zips again). It
  can't start while a module is being built, nor a build while it works. A No to a question drops the yeses given before
  it, and only the question on screen can be answered; while it works, only Cancel is offered; the Yes/No box goes when
  its question does, the list's Remove buttons wait while a question is open, and a Yes pressed just as a run ends is
  followed like any run (progress, Cancel). "Remove the kit" deletes it, its downloads and, when no other kit uses them,
  the Microsoft components it downloaded (the question says so); with only downloads left the button says "Clear
  downloads". Kits and downloads for other releases on this PC (also with another game in use) are listed in the dialog
  under "Clone kits on this PC", each with Remove, and so are downloads of no known release; a download without its
  release mark is counted for the release whose SHA-256 it has, and removing one release never deletes another's.
  Microsoft's components are offered on their own only when no kit uses them, also none set up partly and no setup
  running (their Remove says a later kit asks the license again). The kit is checked each time it is used: built for
  another version, or for a game runtime with other functions or a damaged one, it is refused with the reason (reinstall
  the game with HarmonyRecomp's setup, naming the file; this wins over Repair, which can't fix it, and a setup that ends with
  such a kit says so instead of "set up"); when Microsoft's components or some of the kit's own files are gone or
  damaged (its own runtime and the headers every module includes too; Visual Studio removed, .setup\msvc deleted,
  folders moved or deleted), the page offers **Repair**, which gets only what is missing again (asking first):
  Microsoft's components, or the kit's own steps from the release files kept on this PC (a file another program holds is
  named, to close it and try again). It reads the build files CMake writes on a drive without short (8.3) file names
  (tested with build files rewritten that way, not with CMake run on such a drive), and works when a kit made in a
  folder without spaces is moved into one with spaces. The status line says whether clones can be built for the game in
  use. Dojutsu's release has no build files to make a kit from: its clones still need its source checkout.

## 0.1.0-ALPHA (2026-11-14)

### Level editor
- **Slope line** (Collision layer, S): click the cell corner where a slope starts, then where it ends, and the editor
  puts the slope pieces that follow the line best: 45°, over 2 or over 4 cells, mixed where the line is between them
  (always unbroken, each piece one row on from the last), with flat solid cells only where the line is gentler than the
  4-cell slope (in water, the 2-cell one) or where no mix of pieces fits the width exactly, as few as it takes. Floor or
  ceiling, in water (water slopes come over 1 or 2 cells only), and an option to fill the cells
  under it solid down to its low end (over a ceiling, up to its high end). The map previews the pieces while you aim; each click goes on from the last end,
  a double-click or Esc stops. A line steeper than 45° is drawn at 45° (the game has no steeper slope) and the status says how much short.
- **Collision types from the game's code**: the platforms and ledges are named after what the game does with them:
  0x21 "Platform (jump through, top half)" and 0x31 "(bottom half)" are caught in that half of their cell only (players
  jump up through them), 0x25 and 0x35 are ledges to stand on like 0x01. The map and the list icons draw half-cell
  types as half a cell. A new folded group, "Not used by the game's stages (untested)", offers the codes the game's code
  handles but no stage uses: half blocks (0x23 top, 0x33 bottom; 0x2B/0x3B in water), jump-through platforms in water
  (0x29, 0x39), a ledge in water (0x09), a hazard you stand on (0x05), a solid hazard (0x07) and the slopes over
  4 cells in water. The level check, the reach preview and feet-on-the-floor count them as floors (half blocks and the
  solid hazard also as walls). Read in the game's code, not yet tried in the game.
- **Only this layer** (in the Select area bar): when ticked, copy, cut, move, delete and Save area take only the layer
  you are editing (Background or Foreground tiles, Collision, Rooms, Enemies with their spawner areas, or Gimmicks)
  instead of the kinds ticked beside it, and paste puts down only that layer's part of what was copied (a copy of one
  layer goes down as it is, whatever layer you are on; enemies or gimmicks alone, pasted on the Enemies or Gimmicks layer,
  stay there with the Brush). A locked layer, or an area with none of the layer's objects, is refused instead of cut or moved. The box shows
  the layer's name; the choice is remembered. Saved areas' pictures show only the tiles they carry.
- **Paint into this layer** (above the tile palette): when ticked, every brush paints all its tiles into the layer you
  are on, Foreground or Background, whichever layer they were taken from (picked tiles, Copy from stage, saved areas,
  prefabs, rooms; palette tiles already did). A brush with tiles on both layers puts its foreground tile where it has
  one, else its background tile; the stamp preview shows the result. Locked layers stay as they are; on the Collision
  or Rooms layer tiles go to their own layers as before. A tileset prefab painted onto the other layer becomes plain
  tiles. The choice is remembered.
- **Player HUD in the level check**: the HUD (portrait and bars) covers about 540×180 level pixels at the top left of
  the picture, so the level's top-left 34×12 cells are always under it where the camera rests in that corner. The check
  warns about player starts, enemies and gimmicks there (the game's own stages keep it empty), and the map shows the
  corner dashed. The error for a level smaller than the game's view (under 120×68 cells) now also says the game shows
  such a level in a corner of the screen, much of it under the HUD.
- **Slopes named by their shape**: every slope in the collision list has a name that says what it is (Floor or
  Ceiling, ◣ ◢ ◥ ◤, over 1, 2 or 4 cells, which cell of it, in water) and an icon of the whole slope with that cell's
  part solid; its tooltip gives the cells left to right (a floor going down to the right over 2 cells is 0x81 then
  0xA1). Slopes over 4 cells and slopes in water (as the game's stages use them) are in the list too, in groups that start
  folded (click a group's heading to show it; the editor remembers which are open). The map draws slopes
  as their shape instead of full squares, so a wrong piece shows as a step. The tile physics buttons use the same
  names (they had the two 45° floor slopes the wrong way round) and add the 2-cell ceiling slopes.
- Fix: the level check (player starts with no floor under them), the Reach preview and Test here's landing spot counted ceiling
  slopes as floor and missed the slopes over 4 cells and the platforms 0x31/0x35; now they count those platforms and the floor slopes
  only, all lengths.
- Fix: **spawner areas are shown where the game puts them.** Earlier versions drew every spawner area (zombies,
  ghosts, Medusa heads…) at half its x, too far left: a spawner's x is plain pixels in the stage files, not pixels × 2
  like an enemy's. A level copied whole from a game stage kept its spawners right in game; they now also look right. A
  spawner drawn, moved, duplicated or pasted with an earlier version (also Copy from stage to another place), or in a
  level later resized at its left edge (also with the middle anchor), was saved off, mostly at twice the x it was shown at, and the game spawned there; it
  now shows there too. A level saved with an earlier version gets a note in the level check to check its spawners,
  which stays until you press "Spawners checked" on it, and the check warns about spawner areas that reach past the
  level's edge. Saved areas from earlier versions put their spawners where those versions showed them, and say to check them. Levels with
  spawners are saved as level format 4, so earlier versions warn that the level is newer before changing them.
- Fix: **spawners set to Co-op or Solo spawned nothing.** The game's own spawners never have that choice, and in a solo
  test a spawner set to Solo spawned nothing (one set to Co-op neither). The inspector (also for a multi-selection) offers the choice for a
  spawner only to set one back to Always, and the level check gives an error for a spawner that has it.
- Collision 0x01 is now named "Ledge 0x01 (stand on top)": players stand on it (tested in game). The level check, Reach,
  Test here and the floor snap for placed objects count it as floor.
- **Rename collision types**: double-click a type in the collision list to give it your own name (Enter keeps it, Esc
  cancels, an empty name brings back the built-in one). Names are kept in this browser and show in the tile physics
  buttons and the cursor readout too.
- Fix: switching between the Foreground and Background layers no longer replaces a brush chosen from the recent
  brushes with the palette's selection; the brush moves to the new layer instead.
- **Enemy Maker** (http://localhost:8765/enemies, linked from the Custom enemies dialog): make enemies once and use
  them in any level. Each enemy is made from one of the 40 DLC enemies and kept in your enemy library
  (projects/enemies). You set its name, bestiary text and picture, HP, attack, defences, points, drops, soul and the
  11 resistances. The preview plays every frame, with hitboxes if you like. Colours work as for custom enemies, and
  you can repaint the sprite pages: download a page as an indexed PNG, paint it keeping it indexed, upload it. "Test
  in game" builds a small test room with the enemy and starts it like Play. Enemies are shared as .hodenemy files
  (Export / Import).
  - **Own module (clone)**, new: the enemy gets code of its own, a copy of its base's DLL moved to a guest address of
    its own and recompiled for each recomp ("Build modules", about 40 s, needs that recomp's build tree here). It has
    its own name, its own sprite files (its colours and repainted pages are its alone, and the original enemy can be in
    the same stage in its own colours), and no limit of 5 per base. Several of the four DLC bosses can each get their
    own copy. The game runs it through the **HoD proxy**, a dxgi.dll the editor and the Mod Loader put next to the game
    (and take away when no installed level needs it, unless Play's fast start uses it). It registers the installed levels' enemy modules with
    HarmonyRecomp when the game starts. No exe is rebuilt, and Dojutsu's build and the older PC build are both supported.
    Another dxgi.dll there (such as ReShade) is kept as dxgi.chain.dll and still used.
  - **Variant**: as the custom enemies so far (the base's code under another name, no module).
  - **Behaviour (AI)** for cloned enemies, without programming or with it. The mode is its base's own AI, the
    base's AI plus yours, or yours only. You write it in one of three ways:
    - **Rules**: "when the nearest player is within 250 px → walk toward them; every 3 s, 40 % chance → shoot an
      axe";
    - a **state machine**: states with entry actions, actions each frame, timed actions and arrows with
      conditions, with a diagram;
    - **HoD Script**, a small language with states, if/while, variables, `wait`, `every`, `goto`, chance and
      random. Errors name their line, and the page has a reference.

    What the AI can do:
    - walk toward or away from the nearest player, patrol, go home, fly, hover;
    - stay within a range of its start;
    - turn gravity and walls on or off, jump;
    - face a direction, play animations, attack with its sprite's attack boxes;
    - shoot the DLC's projectiles;
    - sense distances, HP, walls, ledges and the ground.

    Presets copy common behaviours (walker, chaser, flyer, floater, turret, summoner, brute, two-phase boss), and a
    simulation preview shows the AI in a simple room. The AI runs in the game through an engine in the clone's
    module and is written into the clone when the level is installed, so changing it needs no module rebuild.
    Checked in the game on both recomps (a zombie clone): shooting axes beside its own AI, and its own AI replaced
    to chase and hit the player, fly, patrol and jump. With "only my AI", enemies with something to stand on fall and
    walk unless the AI says "gravity off"; bats, ghosts, Medusa heads, Death, Dracula and the like fly, through walls,
    unless the AI says "walls on" (see "Walls for flying enemies"). Enemies
    can't call other enemies; minions are projectiles, as the bosses' are: "shoot" fires Beelzebub's flies ("fly
    swarm") or Legion's bodies ("legion body"), and the summoner preset does that (the players need that DLC). An
    enemy fires at most 3 shots a frame and 8 a second; more are dropped and the AI goes on (a "shoot" in a loop
    with no wait, or in a rule that runs every frame, would ask for hundreds, each one a heap object in the game).
    The page warns about such a shoot (the AI is still saved), and a rule whose action becomes "shoot" gets
    "every 1 s". Every preset fires as before. Facts: docs/research/ENEMY_AI.md.
- **Custom enemies dialog**: "From your enemy library" adds an enemy from the Enemy Maker (the level keeps a copy that
  remembers where it came from). When the library has a newer version, "Update from library" brings it in. A cloned
  enemy's look is changed in the Enemy Maker. The level check says when a placed clone's module is missing, or built
  for one recomp only.
- Share packs (.hodlevel) carry the modules and repainted pages of the level's cloned enemies. Importing one that
  brings modules (native code) asks first, and writes nothing until you agree.
- Levels with a cloned enemy, an enemy from your enemy library or one made from a base-game enemy are saved as
  level format 5, and their share packs are version 3: 0.0.4-ALPHA says such a level comes from a newer editor
  (instead of opening it without a word and, on save, turning its clones into plain variants without their AI and
  repainted pages and leaving out its base-game enemies) and refuses such a share pack as made with a newer version.
  Levels whose custom enemies are all plain variants are still format 3 (4 with spawners), with share pack version 2.
- **Walls for flying enemies** (Enemy Maker AI): bats, ghosts, Medusa heads, Death, Dracula and the other enemies that
  fly can now be stopped by walls. With "walls on" in their AI, walls, floors and ceilings stop them, "gravity on"
  makes them fall and land, and "jump" works for them; "walls off" lets them fly through again. Without "walls on"
  they fly through walls as before. Each enemy gets a body box from its sprite: its bottom is the sprite's lowest
  visible row + 2 (the bat: lowest visible row 7, bottom 9), so its feet are just below the sprite on the floor. Checked in the game on 2026-11-13 with the bat (it stands on the
  floor); the other enemies' boxes are not checked in the game yet. The game freezes an enemy whose box starts with a
  point 16 px or more inside a floor, a ceiling or a wall, so before it asks for the box the engine checks the head,
  the feet and the wall points, and holds the enemy still meanwhile. While a point is still in the way (its body
  inside a wall, a side of it in a wall) the box waits and the check comes again 8 frames later, while the enemy flies
  on. A "jump" said while it waits comes once the box is on, if that is within half a second; later, the AI has moved
  on and the jump is dropped. With "beside its own AI", an enemy that keeps its own speed from frame to frame goes on
  with it after being held (the bat's swoop, the Medusa Head's flight). Enemies that move themselves by placing their
  own position beside your AI (Death, Gaibon, the Medusa Head in part of its flight and others with "beside its own
  AI") are not held still, and can end up stuck when walls come on. Known limit: "walls on" inside a space tighter
  than the enemy's box (a corridor lower than the box, or beside a pillar thinner than the box) can still leave it
  stuck until the AI says "walls off", so turn walls on in the open. A short enemy (16 px tall or less, such as the
  bat) whose feet start 16 px or more inside a floor waits for the box there instead of being lifted out. Dracula with
  his own AI beside it gets the box at once, as before, since his own code uses the same probe, so a ceiling lower
  than his box, or a wall 16 px into the side of his box, can still freeze him. (Not checked in the game yet.) The
  Enemy Maker's Test room puts such an enemy with its box's feet on the floor. The preview shows all this too. A dying
  flyer now stops instead of drifting on. Cloned enemies built before need their modules built again for this. Nothing
  in the game is changed: it is all in the clone's own module.
- **AIs like the official enemies** (Enemy Maker AI): "Start from" now has ready-made AIs that act like the official
  enemies and bosses. You can change them like any other rules or states. They are grouped as "Basic", "Like
  official enemies" and "Like official bosses".
  - 18 enemies: Zombie, Skeleton, Axe Armor, Spear Guard, Bat, Medusa Head, Ghost, Fleaman, Panther, Raven, Eagle,
    Bone Pillar, Bone Dragon, Merman, Warg, Slogra, Gaibon and Ukoback.
  - 6 bosses: Giant Bat, Count Dracula, Grim Reaper, The Creature, Legion and Beelzebub. They get faster below half
    HP.
  - Each one names the enemy it fits best, e.g. "Medusa Head (best on R. Medusa)". It says so when your enemy has a
    different base.
  - Ones that shoot say which DLC the players need, e.g. Origins for axes, bones and fireballs.
  - They copy the behaviour in our own AI language and change nothing in the game's own enemies. They hurt by touch;
    add an attack with your enemy's attack animation if you want one.
  - The basic turret and two-phase boss now start with fireballs, so they work right away.
  - Not tried in the game yet.
- **Custom enemies from base-game enemies**: the custom enemies dialog now also offers 43 enemies of the base
  game (Zombie, Skeleton, Axe Knight, Bat and more; not the bosses, Medusa Head, Bone Pillar or Dracula). Such an
  enemy gets its own name, stats, resistances, drops, soul, points, bestiary entry and picture, and its own kill
  count, but it looks and moves exactly like the original. It needs the HoD proxy (dxgi.dll), which the editor and
  the Mod Loader put next to the game when you Play or install. Play refuses such a level
  when the proxy can't be put there (a game started without the proxy would simply leave those enemies out). The
  level check warns when the proxy can't be used, and the Mod Loader marks such levels. Online, both players need the
  proxy and the level. After a game update the proxy adds them only once the editor or the Mod Loader has been opened
  (it checks the new game version; Play refuses such a level until then). Like the AI engine, this relies on the
  game's internals staying as in the versions the tools were made with. Checked in the game on both recomps with a
  zombie copy (its own HP, placed and from a spawner); the other enemies, and a second stage in the same game session, are not checked in the game yet.
- **Clean up builds** (Enemy Maker): removes the built modules that no enemy in your library, no level and no
  installed package uses. Each build holds one of the 32 guest addresses for cloned enemies, so old builds could use
  them all up. Deleting a cloned enemy also offers to remove its modules when nothing else uses them.
- Importing a .hodenemy of a cloned enemy your library already has (a variant whose id is taken is imported with a new
  id): with the same content, your copy stays exactly as it is (nothing is written, its version number is not
  changed), only the modules the file brings that you don't have yet are added, and the import says it is already in
  your library. With other content, it asks before replacing your copy, whatever the version numbers say (they only
  count the saves of each copy, so yours may hold your own edits): Yes replaces it, with the file's version number or
  your copy's + 1, whichever is higher; Cancel keeps your copy and imports nothing. In the Enemy Maker, importing
  while the enemy open there has unsaved changes first asks to save them (the file may hold that enemy), instead of
  dropping them.
- Built enemy modules no longer carry paths of your computer (your Windows user folder and user name were in each
  module, so in every .hodenemy, .hodlevel and .hodchapter that carried one): source paths are written as "." and
  the debug entry names the PDB file alone. A build that still holds a path fails, and exporting a .hodenemy,
  .hodlevel or .hodchapter, or installing the level, refuses a module built before this fix and names it: build that
  enemy's modules again in the Enemy Maker (Build modules).
- The check for paths of your computer in enemy modules looks at paths only: your user name counts when it is a
  whole folder of a path (\April\ or /April/, or at the end of a path or before ; , ) >), never as a word in a
  program's text, so a Windows user called April, Watson or Engine can build and share enemies. Your user folder
  counts wherever it is (also on another drive, with mixed or doubled slashes). Names in any language count
  (Hélène, 田中), in UTF-8, UTF-16 and your Windows code page (such as cp1252, or cp932 on Japanese Windows), in
  upper and lower case. English-letter names shorter than 3 letters count only in your full user folder path. The
  tools' own paths in a module (its build folder, its guest paths, the base game's original build path) never count.

### Play
- Play starts the game faster: the HoD proxy (dxgi.dll) skips the logos, presses Start on the title, opens Single
  Player and picks Start the Game for you, so a cold start reaches the stage in about 11-13 s instead of 26 s
  (checked on Dojutsu's release and HarmonyRecomp v0.6.0). No keys are sent for those steps. Only Play's own launches do this; the
  proxy stays next to the game once Play has used it. To turn it off, create an empty file `fastplay.off` in the
  game's `hodmods` folder. A problem placing the proxy for this alone never stops Play: it just goes the slow way.
- Play's fast start is sturdier: when it can't finish a menu step, Play's own keys take over from where the menu
  really is (they no longer give up on the Single Player page); a press made just as Play takes over is given time to
  land; a message box on the title (such as "Create save data now?") is answered at once instead of after 20 s; and a
  game started by another Play never uses up this one's fast start. Turning the fast start off while the game runs no
  longer stops Play.
- Play and the Enemy Maker's Test refuse to start a level whose cloned enemies can't run in this game (a module built
  for another runtime version, or not let in), and say why, instead of starting a stage that would stop the game.
  Play's copy always gives way to installed chapters: where its cloned enemies need a guest address or a name an
  installed chapter's use, Play refuses and says which chapter, instead of taking that chapter's module away.
- Play and Install say what is wrong with the enemy modules next to the game (a module that can't run, another
  chapter's clash) instead of keeping quiet. When the modules can't be updated at all (the folder can't be written,
  another program of the tools is busy), Play still starts a level without cloned enemies, with a note.
- Levels and chapter packages made before enemies could no longer call other enemies ("spawn") install again: those
  actions are left out (a script's spawn lines become a log line), with a note saying so.

### Mod Loader
- Chapters with cloned enemies show "enemy modules … (native code)", and the loader asks before planning one in: the
  modules run as native code in the game, so install them only from people you trust. The loader keeps the HoD proxy
  and the installed chapters' modules next to the game, and says when two chapters' enemies need the same guest
  address or a module was built for another version of the game's runtime. It also says when an installed chapter's
  cloned enemy has no usable module (missing, damaged or from an older version of the tools): install it again.
  Installing (also from the level editor) refuses a chapter whose cloned enemy is installed elsewhere from a build
  for another guest address: only one module per enemy can load, so one of the two stages would stop the game.
  The chapters of one plan or mod list are checked against each other too, and a chapter whose cloned enemies have
  a module for the other recomp only is refused. When a new chapter's enemy module clashes with the level editor's
  Play copy, that copy is taken out (the next Play makes it again) instead of staying in the game's list broken.
- Chapter packages whose enemy module files sit anywhere but the one expected place are refused as damaged.
- Chapter packages with cloned enemies are format 4 (with enemies made from base-game enemies, format 3): a Mod Loader
  from 0.0.4-ALPHA refuses them as made with newer tools, instead of installing the clones as plain copies of their base.
- Enemy modules run only when their level was installed through the editor or the Mod Loader (which ask about
  native code): a module in a package folder that got there another way, such as a copied DLC folder, is reported
  and not used.
- When the game changes while you plan (a level installed or taken out from the editor, another build of the game),
  the plan's new chapters with enemy modules are checked again; one that can't run now is taken out of the plan,
  with the reason. Install's problems with a chapter's enemy modules are listed as warnings, not among what was done.
- The lock file next to the game (`hodmods/sync.lock`) is removed with the folder once nothing else is left there.
- Moving an installed chapter whose file was replaced since it was installed, when that file brings enemy modules
  (native code), is refused with a note: take it out and put it in again, so the Mod Loader asks about them first.
- Such a move is refused only when the new file brings an enemy module you have not agreed to: a file made again
  with the same modules moves as any other.
- Saving a mod list with its files refuses a chapter whose enemy modules hold your user folder or user name (built
  before the tools mapped paths away), before anything is written: export or install that level again with the
  current tools (for a level that isn't yours: install a newer version of it).

### Package
- The release package and the GitHub upload folder are checked for this PC's user folder in every file, programs
  included (the folder's path and the user name as a folder in a path, also as Windows keeps them in programs and in
  the PC's own code page), and refused if one is found.
- The build scripts find Visual Studio's C++ tools by themselves (any edition, any drive) instead of one fixed folder.
- So do the HoD proxy's build script, the enemy module builder (Enemy Maker: Build modules) and the AI interpreter
  test. To pick the folder yourself: the build scripts (tools\vsenv.cmd) use a VS variable that is already set and
  holds the C++ tools; the module builder and the AI interpreter test use HOD_VS_DIR instead.

### Guide
- New part "The Enemy Maker: enemies for every level" (section 4): clones and variants, the look and sprite pages,
  the AI, Test in game, the enemy library in levels, and a note on modules being native code.
- Play's fast start (section 7), and share packs carrying cloned enemies' modules (section 8).
- Custom enemies from base-game enemies (they need the HoD proxy; online, both players), walls for flyers and the
  official-like AIs, opening the Mod Loader after a game update; the README's custom-enemy and Play notes brought up to date.
- Removing the tools completely (the HoD proxy's dxgi.dll and hodmods folder next to the game, and putting back another
  mod's dxgi.dll kept as dxgi.chain.dll), in the guide and the package README.

## 0.0.4-ALPHA (2026-11-11)

### Level editor
- **Custom enemies** (Level settings, or "Custom enemies…" above the enemy list): enemy types of a level's own. Each
  one moves and attacks like a DLC enemy you pick (any of the 40 enemies and bosses of One Who is Many, Lord of Flies,
  Origins and Legend of Fuma) and has its own name and bestiary text, HP, attack, defences, points, common and rare
  drops, Soma's soul, the 11 resistances, colours (hue, saturation, light, or single colours by hand, with a live
  preview) and bestiary picture (the original's in your colours, or your own). They are placed like any enemy, and
  work in spawners, the object list and undo. Up to 10 per level, 5 made from the same enemy.
  - No game code is changed. The game finds a DLC enemy's code by its name in a case-blind way and its stats by the
    exact name, so a name like "DLL_FcZombi" runs R. Zombie's code with the level's own record. The level's package
    gets that record, a copy of the DLC's code and sprite files (taken from the player's own DLC when the level is
    installed; share packs and chapter packages never carry them), the recoloured palettes and the bestiary entry.
  - Players need the DLC a custom enemy comes from. A level with custom enemies installs only into package 9, 10 or
    17-20 (the save keeps kill counts for 256 enemy entries; the official DLC take the rest), so at most six such
    levels (Play's copy gives up its number when an install needs it) can be installed at once. Play uses a free one of those
    numbers instead of 31.
  - They get Monster Compendium entries of their own (checked in the game: name, picture, description, kills and drops
    of a custom skeleton), numbered from 93 after the official ones. Custom Dracula, Beelzebub and Warg keep their
    voices (their sound banks are copied from the player's DLC too).
  - Level check: a DLC enemy and a recoloured custom enemy made from it in one stage share sprite files, so the game
    draws both in the colours of whichever loads first (a warning; something the player brings, such as Soma's
    R. Skeleton soul, can load them first too); a custom DLC boss counts for the boss clash;
    custom enemies that are not placed, or whose DLC is missing, are listed.
- **Chest pools**: a chest's Pool 1 and Pool 2 are now pickers that list the game's pools with their items (55 pools
  in the base game and official DLC). The game keeps its pools in its item records, the same for every stage, so a
  level can't change them; **Level pools…** (in the chest panel) keeps named item lists in the level instead. A chest
  linked to one (Items from) gets its items as its own, each with an equal share of 1000, and follows every change to
  the list; the level check warns about chests on an empty pool. Only the chests' items reach the game, so nothing
  else changes for players or older tools. Research: docs/research/CHEST_POOLS.md.
- **Rooms from the game** now also lists the rooms of the official DLC stages you have installed (Pyramid, One Who is
  Many, Lord of Flies, Origins, Legend of Fuma: about 250 more), under their chapter with the DLC's name. A DLC room
  is placed with that DLC's tiles; the level's package carries its drawn layers, so players don't need that DLC
  (whoever edits a shared copy of the level does).
- The level check's DLC boss clash now includes Origins' Dracula (DLL_FcDracula): its code loads at the same
  address as Beelzebub, Legion and Ryukotsu, so only one of the four can be in a stage.

### Mod Loader
- Chapter packages with custom enemies show how many they have, are offered only package 9, 10 or 17-20, and get
  their enemies' files from the player's installed DLC when they are installed. Such packages are chapter package
  format 2: older loaders refuse them (0.0.3-ALPHA says "made with a newer version", 0.0.1 and 0.0.2 "format 2 is not
  supported") instead of installing them broken. Levels with custom enemies are saved as level format 3 and share
  packs of them as version 2, so older editors warn or refuse instead of dropping the custom enemies. A plan whose level needs a DLC that is not installed is refused before anything changes.

### HarmonyRecomp v0.6.0
- Checked in the game on v0.6.0 (released 2026-11-08), both as built from its source and as its setup builds it on a
  player's PC (with its release tag): the Mod Loader's Start the game, its chapter check and its list of packages
  the game must keep, the level editor's Play with custom enemies (three made from one enemy), and Charlotte's
  jump-kick mod.
- v0.6.0 writes its dlc_packages.txt as "file name, tab, DLC id" lines; the tools keep those lines as they are and
  still add their own packages by name, which v0.6.0 accepts.
- v0.6.0 saves its window state (fullscreen or not, F11) into the same harmonyrecomp.toml line the Mod Loader's game
  window setting writes, each time the game closes: change the setting while the game is closed (the Mod Loader warns
  when it is running).
- An older PC build made by its setup without title update 2 is told apart from the updated one (same release tag,
  other code), so game mods tested on the updated build show "may not work" there.
- The tools work with HarmonyRecomp's Windows build (also under Proton); its native Linux build (new in v0.6.0) is not
  supported by them.
- Charlotte's jump-kick mod is version 3: v0.6.0's two builds are added to the builds it was tested on, so the Mod
  Loader shows it as made for them instead of "may not work". Its game changes are the same; its hash in mod lists is
  new.

## 0.0.3-ALPHA (2026-11-10)

### Level editor
- The tile palette's new default layout, **Pieces**: each stage's pieces (walls, windows, ledges, statues) laid out
  as the stage first shows their tiles, packed close together as wide as the panel (it lays out again when the panel
  changes width; picking a hidden near-black tile from the map selects the one standing for it). The old "As in the stage" layout kept each tile at
  its first spot on the full-size stage, so it was mostly blank. Near-black stray tiles (dark fill) are shown once for each kind of collision.
- **Swap layers** (Select area): the painted tiles in the area move to the other tile layer (foreground and
  background change places, so every tile is kept; placed prefabs there become loose tiles; undo puts it all back).
- Gimmick settings checked against the game's own code. Every claim of the community "Object Findings" sheet was
  compared with each gimmick's set-up code and the shipped stages; the verified settings are now in the inspector.
  Report: `docs/research/GIMMICK_PARAMS.md` and `docs/research/Gimmick Settings - Sheet vs Game.pdf`.
  - New settings for gear0, gearobj, snow, viscera, diffusionFloor, opdObject, furiko, rotateNeedle, SearchLight,
    piano, candleDlc, candleRebirth and survivalItem, and more for attackBreakWall (hit box, layer, depth), candle
    (drop flags), ironMaiden (Boss uses it) and others.
  - Corrected: switch's first setting is the lever's handle (was "Look A/B"); ceiling traps drop on a trigger, a
    timer or a player zone (the zone is now a box); firePillar modes; light and warpFrame wording; cellController
    cells are clear or solid; searchSwitch's "Needs" 4 is a double jump (it was "not known"); Rock's direction counts only by its sign
    (a bigger number spins it faster, every rock rolls up to 400 px/s); viscera's colours are confirmed as red, green,
    blue, opacity; the meaning and
    defaults of many settings in their tips.
  - New field kinds: colour pickers, lists of boxes (picked with two clicks on the map), a list of up to four
    blades, flag checkboxes, and settings that show only in the mode that uses them. Zones and boxes are drawn on
    the map for the selected gimmick.
  - Words the editor has to add are filled with the game's defaults (a wall's depth 20000, not 0), and a
    searchSwitch prize fills in its spot so the game reads it.
  - New notes in the inspector: a ceiling trap waiting for a trigger it lacks, a fire pillar on a cycle (it ignores
    its switch), a warp frame not under a light (only a light makes it usable) or out of its light's reach, an
    eraseWall without a trigger sender, a moving floor whose route the game cannot follow (no points, one point or
    all points on one spot, with a speed: a crash or a freeze), an attackSwitch linked to nothing, a
    SearchLight without a switch, piano ignores where it is placed.
- Treasure chests: the panel shows both drop pools (it showed only the second, as "Chest id"), a Mirrored box and
  the chest styles (4 = the boss chest, which appears when the boss is defeated; 6 = a mimic); each item's chance is out of 1000, not a share of the total.
- The enemy-slot check counts style 6 chests as mimics (it counted style 4, the boss chest).
- Candle pictures follow the game's style table (mount and style together), so they show the right candle,
  chandelier or candelabra, mirrored where the game mirrors them. The switch picture shows the handle or the stub.
- Pendulum (furiko) pictures hang the right ball (small on looks 0-3, big on look 4); gear0 values of 11 or more
  show gear 1 as the game does; breakable walls sit on their 16 px grid; boss doors span x to x + 16; an empty
  rotateNeedle slot shows its stub; attackSwitch and searchSwitch (invisible in the game) and floors set to none
  are drawn faded.
- Ceiling traps: choosing the timer or zone mode adds the words the game reads for it (it reads them without
  checking, so a short block made it read the next gimmick's bytes); a new zone starts under the trap.
- Counts and lengths can't go negative: cellController columns and rows, fire pillar length, cloud count and snow
  flakes (the game counts a negative value down as a huge number and hangs while loading), and pendulum arm,
  guillotine chain and rock interval (misread). Check level reports such values (errors for the ones that hang),
  moving floors, chests and needles with too few setting words (the game would read garbage counts), and moving
  floor routes the game can't follow. Picking a timer, zone, box or turning-beam mode adds the words the game reads
  for it; changing a shutter's type, snow's area or a light's frames keeps the other settings (only a ceiling trap's
  mode starts its own words afresh).
- Check level also reports: gimmicks with fewer setting words than the game always reads (shutters, boss doors, fire
  pillars, guillotines, pendulums, rocks, gears, viscera, opdObject and others); a 0 the game divides by (a viscera
  texture repeat of 0 crashes the game; a gear or pendulum time of 0 breaks its angle); pendulum looks,
  gearobj pictures and cell types past the game's tables; linked gimmicks that load in solo or co-op play while
  their parent does not, or that find no parent. Links follow the game's own rule (the nearest earlier gimmick
  exactly one link level up; a top-level one ends the search), and a cellController's blocks count as gimmicks one
  link level up, as in the game (only when it has columns and rows; a block never sends a signal, and blocks under a
  light take the places of its frames). The map's link lines and the trigger notes follow the same rule.
- A gimmick on draw layer 0 does not scroll in the game (that layer never follows the camera), so it is now called
  "far (fixed to the screen)" and Check level notes it. An attackSwitch's negative hit box acts as the same size
  without the minus; a chest opens when it gets a trigger; snow flakes and clouds count toward the memory estimate.
- Saving a level made by an older editor brings it to the current format (its notes about older versions go away).
- hammer: only "on" drops it (a trigger from its attackSwitch only winds it back up); iron maiden kind 1 is a stand
  you see, not a platform (the map shows the stand only for it); the foreground tiles sit at depth about 15066;
  a light's children it never reaches are warned about; chest chances are kept up to 100000.
- Gimmick pictures have their own format number: when only they change, the first start redoes just that step
  (seconds) instead of rebuilding the whole library.
- The map shows what gimmick settings do: candle glows (the game's own light texture, spots and warm orange tint), a
  cellController's grid of blocks at its real size, mirrored chests and gearobj bars, rotateNeedle's spokes at their
  angles, every gear0 and gearobj picture, boss doors hanging from the ceiling, boss chests (faded: they appear when the boss is defeated)
  and mimics marked. Always on the map, faint (bright when selected): warp frame destinations, mirror pairs, prize
  spots, light beams, clutter boxes, trap zones, a wall's own hit box and a DLC candle's glow.
- Draw layers use the game's own meaning: a gimmick's Layer setting is far (fixed to the screen), background
  (with the background tiles, behind characters) or front (with the foreground tiles, in front of characters), as the
  game's renderer names them (SRN2D_STATICBG, SRN2D_BG, SRN2D_FRONT; characters draw between, on SRN2D_ORTHO2D).
  Depth tips say where the tiles sit (background 10000, foreground about 15066). The guide's glossary explains layers.
- Levels record their format and the editor version that created and last saved them. Opening a level saved by an
  older editor lists what changed (in the status line and under Check level): 0.0.1-ALPHA's own package and chapter
  numbers are not used, chest loot numbers are chances out of 1000, some gimmick settings have new names (values
  unchanged). A level from a newer editor opens with a warning to update first.

### Files and versions
- Every file the tools write says which tool and version made it: levels (created_with / saved_with and their
  format), share packs and .hodchapter packs (made_with, with the level format) and .hodmod mods (made_with). The Mod Loader shows it in its lists. Files from before have none
  and still work.
- A .hodchapter, share pack or .hodmod from a newer version of the tools is refused with "update the tools" and the
  version that made it, instead of "not supported".
- Repacking an installed chapter keeps the stamp of the tool that made it.
- A .hodmod's stamp is left out of its hash in mod lists, so restamping an unchanged mod keeps set codes the same.
- A library from before the build record existed is rebuilt once (it predates the true sprite colours).
- Charlotte's jump-kick mod was rebuilt with its stamp; its game changes and its hash in mod lists are unchanged.

### Guide
- The gimmick reference describes the new settings.

## 0.0.2-ALPHA

### Level editor
- New → Start from → "A copy of" any stage: the whole stage (size, tiles, collision, rooms, enemies, spawners and
  gimmicks on Normal and Hard, player starts, music and background) with nothing to set up.

### Mod Loader
- Export list / Import list: a .hodlist file with the active chapters and game mods (optionally the files too);
  every file is matched by its SHA-256 hash, and the top bar shows a set code that players with the same setup share.
- Game mods can ask for a backup of the saves before they first turn on, and show a warning; the loader keeps the
  copies.
- The code-injection capability was removed: game mods change data and files only.
- Charlotte's jump-kick mod tested on HarmonyRecomp v0.5.1 (both builds); untested builds are no longer listed.
- Packages take free numbers in a better order; package 31 is marked as kept for the editor's Play (chapter 32).
- The Packages list's Chapter column lines up with its numbers.
- Closing HoD Tools asks before closing while a level has unsaved changes or the game is running.

### Package
- The example level (Example Castle) is no longer included.
- Licenses of the bundled parts are in "HoD Editor Files\licenses".
