# OpenHoD 1.0.0 and HoD Tools 1.0.0

*30 December 2026*

**OpenHoD** is *Castlevania: Harmony of Despair* for Windows and Android, made on your own device from your own Xbox 360 files. **HoD Tools** is
the program around it: it makes the game, starts it with your mods, and has a Level Editor, an Enemy Maker, a character builder and a music
page. This is OpenHoD's first public release.

**There are no game files in the downloads.** You need your own copy of the game and title update 2. DLC you own is used. The game needs none, and a
level or a new character only when it uses something from that DLC.

## Start here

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

## New in the game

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

## New in HoD Tools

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

## For mod makers

- **Mod format 2** has no slot numbers: items, characters, enemies, chapters and texts have names. `hodtools modernize` moves an older mod over.
  Older mods are still read, except those that change the game's program code.
- **Scripts can do much more:** grab, carry and throw enemies (most bosses too) and the game's candles, lamps, urns and clocks, spawn enemies, clear a stage, send values to other players, draw on the screen,
  keep save data. The fixed counts per mod are gone; a mod has 16 MB of memory.
- **Test without the game:** `hodtools check` and `hodtools test`.
- **Enemies made from scratch** can have parts with HP of their own, let other enemies go, show a death animation, and hurt with the game's elements.
- **`facing` in `hod.spawn_enemy` was the wrong way round.** If your script made up for it, turn it back.
- **Sounds a mod plays get quieter with distance**, as the game's own do. `hod.sound_everywhere` is for those that shouldn't.
- Start with `HODMOD_REFERENCE_FOR_AI.md`. It is written so that you can hand it to an AI, too.

## Tested now, untested in earlier notes

- 0.10.1's fix: after an update the Mod Loader builds character and enemy libraries once and then starts the game.
- A character's own animations from PNG pictures show in the game (0.10.0's known bug).
- Pictures a mod draws on the screen stay in place while the camera zooms (0.10.0's known bug).
- `hod.owns` online.

## Known bugs

- **On a new Windows PC the Mod Loader can say "Room codes don't work right now"**, and looking for updates can fail: Windows lacks a certificate that
  HoD Tools can't fetch itself. Close HoD Tools, run **Fix online on a new PC.bat** from its folder once, and start again. It lets Windows fetch the
  certificate, installs nothing else and needs no administrator. This way was tried in parts, not yet as a whole on a new PC.
- In a rare case HoD Tools' first page stayed empty at the very first start (1 of about 25). Close the window and start it again.
- **With two or more players:** an enemy that a script or another enemy creates while the stage is running can stand a few pixels off on the other
  player's screen. Enemies placed in the level are not known to do this.

## Known limits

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

## Not tested yet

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

## Thanks

The makers of HarmonyRecomp, which OpenHoD grew from, Tom Clay and contributors for the ReXGlue SDK, and Ben Vanik and the Xenia
contributors. Dana, REDRUM, Jonblu, Marco Andronaco, Dojutsu, Full-Send-Comp, Ender Belmont, Ecks, Kreis, Grady219, and Rocher, our first tester.
Everybody by name: **Credits** in the README and in HoD Tools.

An unofficial fan project, not affiliated with or endorsed by Konami.
