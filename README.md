# OpenHoD

OpenHoD lets you play *Castlevania: Harmony of Despair*, the Xbox 360 game, on Windows and on Android. The game's program is
translated for your device once, ahead of time. It comes with its own tools: a **Level Editor**, an **Enemy Maker**, a
**Mod Loader** and a music page.

**There are no game files here.** You need your own copy of the game.

OpenHoD is a fork of HarmonyRecomp, the PC version it grew from. It is built with the
[ReXGlue SDK](https://github.com/rexglue/rexglue-sdk), which is based on [Xenia](https://github.com/xenia-project/xenia). Everyone else is named under [Credits](#credits).

An unofficial fan project, not affiliated with or endorsed by Konami.

![The Level Editor with the game's Chapter 1 open: layers on the left, the tile palette below them, the chapter on the map](docs/images/readme/level-editor.png)

## What you need

* Your own files of the game and **title update 2**.
* Any DLC you own, if you have some. The game, the Level Editor and levels need none, unless a level uses that DLC's
  enemies, items or stages, or a new character uses something from it (what it is made on, its body, a move, a mechanic, a sound or an item).
* A PC with 64-bit Windows 10 or 11, or an Android device (Android 10 or later, 64-bit ARM, Vulkan 1.1).

## Quick start

### Windows

Your PC makes the game itself, once, from your own Xbox 360 files. The compiler it needs is inside the HoD Tools download; the only other
thing you may need is Microsoft's Visual C++ Runtime.

1. Put your Xbox 360 files into one folder: the game, title update 2 and your DLC.
2. Download **HoD Tools** from the [Releases page](https://github.com/diabloterrorgf/Castlevania-Harmony-of-Despair-Tools/releases), unzip it into a folder of its own and start **HoD Tools.exe**. If Windows shows "Windows protected your PC" (the program is new and not signed), press **More info**, then **Run anyway**. If Windows lacks Microsoft's Visual C++ Runtime, press **Get it from Microsoft**, start the downloaded file and
   follow it; HoD Tools goes on by itself.
3. Press **Install OpenHoD** and choose that folder and a new one for the game.
4. Press **Check**, then **Make OpenHoD**. That takes a few minutes on a fast PC and up to half an hour on a slow one.
5. Press **Start the game**.

Your saves, DLC and levels are then in the folder `user` beside the game. Copy it before you delete OpenHoD's folder.
If you chose Documents for the saves, they are in `Documents\OpenHoD Saves` and stay there when you delete the game.

**OpenHoD doesn't start, and Windows says that MSVCP140.dll or VCRUNTIME140.dll was not found?** That is Microsoft's Visual C++ Runtime (x64), which
a new Windows doesn't have. Open HoD Tools and press **Start the game**: it shows you the way. Or install it from
[Microsoft](https://aka.ms/vc14/vc_redist.x64.exe).

### Android

Download the app from the [Releases page](https://github.com/diabloterrorgf/Castlevania-Harmony-of-Despair-Tools/releases) and install it. Your device makes the game itself, too.

1. Make a folder on the device and put your Xbox 360 files in it: the game, title update 2 and your DLC. Their names don't
   matter. The Download folder itself doesn't work; a folder inside it does. You need about 2 GB free beside those files.
2. Open **OpenHoD Game** and tap **Choose your game folder**.
3. Tap **Build the game**. Your device makes the game itself, once. Plug it in and keep this page open: you can use
   other apps meanwhile, but in the background the building is slower. You can also stop and go on later.
4. Tap **Play**.

The app has two icons. **OpenHoD Game** starts the game from then on. **OpenHoD Settings** always opens the page with your game files, mods, settings,
saves and online play.

Measured on one phone so far, a Galaxy Z Fold4:

* **Speed:** chapter 1 ran at the full 60 pictures a second while the phone was cool. After six to eight minutes it was about 36,
  because the warm phone slows its graphics chip down.
* **Start:** 15 to 17 seconds to the main menu.
* **Making the game:** 79 minutes with an older version of the app. The newer one has about half as much to compute, but nobody has timed
  it on a phone yet.

## What OpenHoD adds to the game

A game without mods and levels of your own plays as it always did.

### New things for levels

All of this is part of the game: place it in the Level Editor, start the game with **Play** or from the Mod Loader, and it works.
Nothing has to be turned on, neither by you nor by the people who play your level.

![The new collision blocks as the Level Editor draws them: half and quarter blocks, one-way walls, ceiling and floor, water that hurts, player-only stairs](docs/images/readme/new-blocks.png)

| New | What it does | Where in the Level Editor |
| --- | --- | --- |
| **Half and quarter blocks** | Solid on half or a quarter of a cell: you stand on it, bump into it and hit your head on it exactly where it is drawn. So do enemies. | Collision → Shapes |
| **One-way walls** | Stop you in one direction and let you through in the other. | Collision → Shapes |
| **One-way ceiling** | Stops you from below only; from above you fall through. | Collision → Shapes |
| **One-way floor** | You jump up through it and land on it, and Down + jump doesn't drop you. | Collision → Shapes |
| **Water that hurts** | Water with spikes in it, in the whole cell or in its lower half. The game itself has no spikes in water. | Collision → Shapes |
| **Open stairs** | You walk up and down them, walk under them, jump up through them, and drop with Down + jump. One kind is for everybody; on the other, enemies walk straight through. | Slope line, with Extended collision on in Level settings |
| **Hidden warps** | A pair of warp mirrors that isn't drawn. It asks like a mirror (HIDE), shows "Enter" like a door (DOOR), or takes you as soon as you stand in it (AUTO). A fourth kind stays off until a switch turns it on (SWON). | Warp mirror → Behaviour |
| **Jump Boots, Speed Boots** | Pickups used at once: twice the jump height, or twice the walking speed, for 10 seconds. A second pair starts the 10 seconds again. | An item placed in the level or in a chest |
| **A level's own time limit** | 3 to 99 minutes instead of 30:00. | Level settings |
| **Music zones** | The music changes when you walk into an area. | Layer 9 |
| **Players can pick up things** | Your own barrels and tables are lifted and thrown with RT. | Level settings; make them in the Enemy Maker |
| **Next chapter** | A cleared level leads straight into another chapter, with the same character, alone and online. | Level settings |
| **Skeletons fight on** | The stage goes on when every player is a skeleton, instead of ending. | Level settings |

A level can also have several bosses, secret bosses and any enemy as its boss, switches that wait for a group of enemies,
enemies on paths (many DLC enemies too), rooms that shut their doors for a fight, and a script of its own. In Survival the script can
end the round and say who wins.

**In Survival you choose the chapter in the game:** the game's own stage, or any installed level with a Survival layout. The host
chooses it in Host Lobby, or later in Preparations, and everybody plays it.

**Online**, everyone needs the same level, as always. The time limit is the same for all; the boots work for whoever picks them up,
and each player hears the music zone they walked into.

### Memory grows by itself

The Xbox game keeps its things in two fixed boxes: 16 MiB for sound (music, voices, effects) and 24 MiB for objects (enemies,
shots, drops). Too long a track stayed silent, and too many enemies crashed the game.

OpenHoD makes a box bigger when a level or a mod needs more, and gives the extra back later. There is no size to choose. What is
left are the limits of the console's own memory: about 1.4 GB for objects, and 256 MiB for one music track (the longest
played so far was 27 MiB). A test level with 18,616
enemies loaded completely, at about 8 pictures a second.

### Characters, enemies and items

* Mods can bring any number of new characters, enemies and items. Each has an identity of its own instead of a slot number, so two mods
  don't take each other's place.
* What you own and how far a new character is stay in the save under that identity, also when you turn the mod off for a while.
* As many chapters as you like, also online.

### Your own colors

In Character Select the color list of every character ends in **Custom**. There you change any of the costume's 15 colors with sliders for
hue, saturation and brightness, or point at a color in the sprite with the right stick. Give your palette a name and save it: it stands
in the list from then on and stays in your save. Online the others see your colors too, without any mod.

<img src="docs/images/readme/custom-palette.jpg" width="800" alt="Making a custom palette for Soma: the color list with Custom at its end, the palette page before and after, the saved palette in the list, Soma in a level, and his old and new colors side by side">

*Screens from the game; the new example colors were put into the pictures afterwards.*

### Playing online

* After Co-op or Survival, **Host Lobby** opens a room and **Join Lobby** looks for one.
* Up to six players, without Xbox Live, in one of three ways:
  * with a short **room code** the host sends: no player sees another's IP address, and it works without Steam, between phones and PCs too. The game's data
    goes over Cloudflare. If room codes can't be used for a while, the game and the Online window say so, and the other two ways still work;
  * through **Steam** on PCs (friends only or public; the others don't see your IP address, unless you both turn on the direct route).
    A phone gets into a Steam room only by its direct code, when the host ticks **Direct** in the Online window. That code holds the host's IP address;
  * **directly**, with a code that holds the host's IP address (the game asks the host's router to let the others in). Phones and PCs can use it together, too.
* Everybody needs the same version of OpenHoD, the same level, and the same mods where they change the game for others.
* These may differ: characters, what enemies drop and chests hold, the shop, pictures, sounds and texts. If you don't have somebody's
  character, from a mod or from DLC, you see Axe Armor in its place.
* If something doesn't match, the game says what, and the Mod Loader can set your mods like the host's.
* Online the game always runs at 60 pictures a second.

### Picture, sound and controls

| | |
| --- | --- |
| **Graphics** (in the game's own settings) | Direct3D 12 or Vulkan on Windows, Vulkan on Android; 30, 60 or 120 pictures a second, or as many as your PC can (vertical sync off); higher resolution; smooth or crisp pictures; FSR 1 sharpening |
| **Screen shapes** | 16:9, 16:10, 4:3, 21:9, 32:9 or automatic: you see more of the level, nothing is stretched. Menus may keep bars |
| **Sound** | choose the output device in the game (Windows), and whether the characters' voices get quieter with the distance; voices in English or Japanese for each character (mod) |
| **Gamepads** | Xbox and most other pads; every button can be moved. Pads also answer message boxes like "Exit Game?": A is Yes, B is No |
| **Keyboard and mouse** (Windows) | off at first; turn it on in the Mod Loader, **Settings… → Game settings…** |
| **Buttons on the screen** (Android) | there when no controller is connected; you can move and resize them |
| **Shaders** | made at the first start, with a line at the top left, so fights don't stutter |

Keys on a PC: **F2** pictures a second, **F6** where the settings are, **F7** 30 pictures a second on and off, **F11** full screen.

## The tools

**HoD Tools** is one window with these tabs. The full guide is `docs/HoD Level Editor Guide.pdf`.

| Tab | What it does |
| --- | --- |
| **Mod Loader** | adds chapters, mods and music, starts the game, opens online rooms |
| **Level Editor** | paint tiles and collision, set rooms, place enemies and gimmicks, link switches to doors; **Play** starts the game right in your level |
| **Enemy Maker** | copies of the game's enemies with other stats, looks and behaviour, and enemies of your own |
| **Characters** | look at every move of a character, and build characters of your own |
| **Music** | your own tracks, and packs to share |
| **HoD Mods**, **Art & Sounds** | look inside a mod; take pictures and sounds from your own copies of other games |

Your levels become new chapters: no chapter of the game is replaced. A level is shared as one `.hodchapter` file, a mod as `.hodmod`,
music as `.hodmusic`.

**Enemies from other games:** the Enemy Maker imports enemies of Circle of the Moon and Order of Ecclesia with their behaviour from your own copy of the game (USA).
Whoever plays a level with such enemies needs their own copy, too: add the chapter in the Mod Loader, press **Choose your copy…** on its card once for each game, then
**Install**. The Enemy Maker isn't needed for that. If the game is linked under **Settings…**, **Your games**, Install uses that copy by itself.

**Example levels:** levels whose names end in "Example" are in the Level Editor's list from the start: levers, doors and a lift
worked by a script, blocks that change while you play, waves of enemies, a level 640 cells wide with a night sky of its own,
barrels to throw that explode, and Castle Brawl, a one-screen fight for five coins, alone or with up to six players. Play them, then open them to see how they are made.

On Android the app has a mod page of its own for these files. It can't make levels or import enemies. For a mod, level or soundtrack pack with something from another game it asks for your own copy once and makes the files on the device. That game has to be one file, such as a ROM or a disc image; mods and levels made from an installed PC game need a PC.

Writing mods: Lua or WebAssembly, no other program code. Start with [docs/HODMOD_REFERENCE_FOR_AI.md](docs/HODMOD_REFERENCE_FOR_AI.md).

## Mods that come with it

All are off until you turn them on in the Mod Loader.

| Mod | What it does |
| --- | --- |
| **Hitbox overlay** | Shows attack boxes, hurt boxes and collision over the stage. For testing. |
| **Practice mode** | Full HP and MP, invincibility and one-hit kills on a key, the last hit's damage. Off online. |
| **Voice language per character** | English or Japanese voices for each character and boss. |
| **Charlotte: dive kick**, **Yoko: dive kick** | After a double jump, hold Down and press Jump. Yoko is a DLC character. |
| **Charlotte: triple jump** | Two jumps in the air instead of one. Idea: Dana. |

**By Dana (DanaCrysalis), updated for OpenHoD.** Each needs your own copy of another game: link it in the Mod Loader's **Settings…**, **Your games**, then press
**Use your linked copy** in the mod's settings (the gear). HoD Tools makes the art and sound from it on your PC. They need DLC, too: each mod's text names it. On Android, press **Choose your copy of …** at the mod.

| Mod | What it adds | Your own copy of |
| --- | --- | --- |
| **Nathan Graves** | A new character. Needs the Simon Belmont DLC. | Circle of the Moon (USA), ROM |
| **Rusty** | A new character. Needs the Julius Belmont DLC. | Rusty (PC-98), hard-disk image |
| **Shanoa: New Glyphs** | Seven glyphs for Shanoa. | Order of Ecclesia (USA), ROM |
| **Alucard: Shield Rod and Familiars** | The rod's shield spells and five familiars. | Symphony of the Night (USA), disc image |
| **CotM enemies** | Three enemies for your own levels, with their souls. | Circle of the Moon (USA), ROM |

## What is tested and what isn't

* **Windows:** played in many test runs: the game's chapters, DLC, own levels, mods, both graphics APIs, two games online on one PC
  with a direct code, and through Steam with two accounts (the second game ran in a Windows Sandbox), and by room code over Cloudflare, both games on one PC.
  A game that HoD Tools made from Xbox 360 files ran chapters 1 and 8, a level of our own, both DLC chapters and six DLC characters.
  **Not yet:** the PC going to sleep while you play, an update of a game HoD Tools made, taking over
  a save from Documents, and OpenHoD in a folder it can't write in.
* **Online play:** Further online testing is required. Please report any issues on the [Issues page](https://github.com/diabloterrorgf/Castlevania-Harmony-of-Despair-Tools/issues).
* **Android:** on one real phone (a Galaxy Z Fold4, outer screen) the app made the game, chapter 1 played with sound, and two new
  characters from mods worked. Adding DLC later, adding levels (also a very large one with tiles and a far background from other games), music packs, Dana's mods, enemies from Circle of the Moon and Order of Ecclesia in a level, taking a save to the PC and back, and playing a stage with a PC, with either of them as the host,
  worked on an emulator only.
  **Not yet:** other phones, tablets and handhelds, and a whole build with the newest app. **Known
  problem:** the speed drops once the phone is warm (see [Android](#android)).
* **Dana's mods:** all five were played in the game.
* **New things for levels:** half and quarter blocks, player-only stairs, a time limit, two music zones, Jump Boots and Speed Boots
  worked together in one level with nothing turned on, and so did a level with 308 rooms. The other new things each ran one by one;
  one-way walls and ceilings hold players and walking enemies. Two players of whom only one has such a level can play the game's own
  chapters together. Many DLC enemies walk drawn paths, also online. Skeletons fight on, Survival
  rounds ended by a script and choosing Survival's chapter in the game worked with two players. **Not yet:** one-way walls and ceilings
  with flying enemies.

## Known limits

| What | Limit |
| --- | --- |
| Level size | at least 120 × 68 cells; at most 4,095 a side and 4,194,304 in all (2,048 × 2,048, say) |
| Rooms in a level | 65,535 in the editor. Rooms with a boss, a custom enemy, a spawner or an enemy switch: 255 at most |
| Enemies in your own level | as many as memory allows; the game's own chapters keep their limit of 201 |
| Kinds of custom enemies in a level | 99 |
| Chapters | no limit; tried with more than 99 at once |
| Players online | 6 |

* Enemies notice players only in their own room.
* What an enemy drops is the same everywhere in the game. Use chests or placed items for a level's own loot.
* An imported track can be in one installed level at a time.
* A level with a DLC's tiles or far background needs that DLC. HoD Tools says which.
* Players' cards in the lobby and the list of rooms show plain letters and digits only: "Jose" for "José", "Player 2" for a Japanese name.
* Some enemies fall through **Platform (jump through, top half)** when the stage starts: use the bottom half or **Ledge 0x01** for them.
* Online, a dog of Castle Brawl Example can for a few seconds lie on another floor for the other player.

All numbers and reasons: [docs/README_DETAILS.md](docs/README_DETAILS.md#known-limits).

## Pictures

![The Characters tab: Soma Cruz's moves, animation and sounds](docs/images/readme/tab-characters.png)

![The Art & Sounds tab: sprites and animation frames from a Castlevania ROM](docs/images/readme/tab-art-and-sounds.png)

More pictures of the tools are in the guide.

## Building from source

**The tools** (Windows, Python 3.15) work once a game is set up. Make the Python folder once:

```powershell
py -3.15 -m venv .venv
.venv\Scripts\python.exe -m pip install numpy pillow pefile
```

Then double-click `start-modloader.cmd` and choose your game under **Settings…**. `start-editor.cmd` opens the Level Editor; its first
start reads your game files, which takes a few minutes. The player's package is made by `tools/build_exe.py`, `tools/build_host.py` and `tools/make_package.py`, in this order; that needs more
than the line above (Nuitka, Visual Studio's compiler, the WebView2 SDK and others).

**The game** needs Visual Studio 2022 Build Tools, Clang 22, CMake, Ninja, Git and Python, your own game file, title update 2 and DLC, and two source trees:
OpenHoD's own and its changed ReXGlue SDK, both under `recomps/hodfork`. [OPENHOD_SOURCE.md](OPENHOD_SOURCE.md) has the steps and says how the
parts that follow the game's code come from your own copy; more in [docs/README_DETAILS.md](docs/README_DETAILS.md#building-the-game).

| Path | Contents |
| --- | --- |
| `tools/editor/` | Level Editor, Enemy Maker, Characters, Music (server and pages) |
| `tools/modloader/` | Mod Loader and the mods that come with it |
| `tools/hodlib/` | the game's file formats, and what the tools share |
| `tools/recompfork/` | builds the game for Windows and Android; the Android app |
| `tools/hodsense/` | plays the game by itself, for tests |
| `docs/` | the guide, the mod reference, research notes |
| `examples/` | Example Castle, example levels and mods |
| `projects/`, `library/`, `game/` | your levels, what the tools read from your game, your game files (the last two never leave your PC) |
| `recomps/hodfork/` | the game's two source trees: OpenHoD and its ReXGlue SDK |

## Credits

* **Wrexxial and contributors**, with our thanks: [HarmonyRecomp](https://github.com/Wrexxial/HarmonyRecomp), the recompilation OpenHoD is a fork of.
* **Tom Clay and contributors**: the [ReXGlue SDK](https://github.com/rexglue/rexglue-sdk). **Ben Vanik and the Xenia
  contributors**: [Xenia](https://github.com/xenia-project/xenia), which it is based on.
* **Marco Andronaco**: [NocturneRecomp](https://github.com/birabittoh/NocturneRecomp), HarmonyRecomp's model and the reader for Xbox packages.
  **Dojutsu** and **Full-Send-Comp**: fixes from [Harmony-of-Despair](https://github.com/Dojutsu/Harmony-of-Despair).
* **Dana**: the idea for Charlotte's triple jump, and [CVHDmods](https://github.com/DanaCrysalis/CVHDmods); five of its mods come with HoD Tools.
* **REDRUM**: the Catacombs stage and the idea for half and quarter blocks. **Jonblu**: the idea for music packs.
* **Rocher**, our first tester. **Ender Belmont**, bug reports and notes for mod makers.
* **Ecks**, whose idea started this project. **Kreis** and **Grady219**, who look after the Discord servers.

Libraries, fonts and other parts: [NOTICE.md](NOTICE.md). The Mod Loader's **Credits & License** button shows more.

## License

* **The tools** are under the GNU GPL, version 3 or later (`LICENSE`): use, change and share them, but a program that contains them or is
  built from them must be shared as open source under the GPLv3 too.
* **OpenHoD, the game:** HarmonyRecomp and the ReXGlue SDK, with our changes to the SDK, are under the BSD 3-Clause License. What we added to
  HarmonyRecomp is under the GPLv3 or later, like the tools, with an additional permission to combine it with the game and with Microsoft's runtime files ([NOTICE.md](NOTICE.md)). It uses FFmpeg and libmspack (LGPL), and the program that translates the game contains GNU code (GPL 2 or later).
* **The documentation and research notes** are under CC BY-SA 4.0 (`LICENSE-docs`).
* **What you make with the tools is yours**, under any terms.
* Versions up to 0.5.5 were 0BSD. Dana's five mods and the parts ported from them are under Dana's MIT License.

Every part with its license: [NOTICE.md](NOTICE.md). *Castlevania* and *Harmony of Despair* are trademarks of Konami Digital
Entertainment.

By using HoD Tools or OpenHoD you accept the [Terms of Service](TERMS.md). The [Privacy Policy](PRIVACY.md) says what they store and send.
