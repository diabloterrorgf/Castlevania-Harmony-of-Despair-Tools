# Privacy Policy

**In force from the release this file comes with.** Last changed: 28 December 2026.

This covers **HoD Tools** and **OpenHoD** (the game program, the phone app, the editors, the Mod Loader and the online functions).
"We" means the people who make and share them.

## In short
- **We don't collect anything about you.** No accounts with us, no ads, no tracking, no usage statistics.
  The one exception is our room server for room codes (section 3).
- **Nothing is sent to us by itself**, no logs and no crash reports either. Only the pages for online
  play ask our room server whether room codes work, and a room by room code uses it (section 3).
- Your saves, settings, levels, mods and logs stay on your own device.
- **When you play online, other players and the service that connects you learn some things about you.** Below it says what.
- **Discord, if you use it, is told what you play.** You can turn that off.

## 1. What stays on your device
- **Saves, settings, mods, levels, music** and the game files you supply. Your settings hold your online name, if you chose one.
- **Logs and crash reports**, to find faults. OpenHoD's logs hold **no internet address and no direct code** (nor a room code). They can hold: your name and other
  players' names online, shortened Steam numbers (somebody who tries can work out the whole number), addresses inside your home network, the mods in use, folder names (which can contain your
  Windows user name) and technical facts about your device. Logs from versions before this one can still hold internet addresses.
- **Your games** (Mod Loader, Settings): the list of the other games you linked, that is where each file is and which game it is, and the folders you had searched. HoD Tools
  looks through a folder only when you choose it, and only reads the files. What it makes from them stays on your PC. Nothing of it is sent.
- **On the phone**, a game you choose for a mod, a level or a soundtrack pack is copied into the app once, so that you needn't choose it again. The app only reads it, and nothing of it leaves
  the device. **Remove your copy of …** in the app deletes the copy, and the finished enemy pictures and sounds kept with it. What a mod, level or soundtrack pack took from the game, and what was made of it, stays until you remove that; for mods
  that come with the app, until you remove the app.
- **Your answer to the Terms of Service:** which version you accepted. Nobody is told.
- The build report on the phone holds technical facts about the phone (such as model, memory and Android version), how the build went, and
  sometimes a file's name. It only leaves the phone if you share it yourself. When making the game fails on a PC, HoD Tools keeps the
  error, folder names included, in a file on that PC.
- **Share the game's logs** on the phone shows you the whole text first. It only leaves the app if you press **Share** and choose where it goes. It holds the
  newest two logs, the last crash, when and why Android ended the app, and facts about the device (such as model, memory, Android version and heat).
  Players' names, your own too, internet and home network addresses, players' numbers and folders of the shared storage are replaced first. A name can
  be missed, so read the text before you send it. The logs in the app stay as they are.

**Look through a log before you give it to anyone or post it in public**, and take out what others shouldn't see. You can delete logs at any
time.

**Removing everything:** removing the program's folder removes what is in it. On a PC that is also your
saves, add-ons and installed mods, which are in the folder `user` beside the game. Two things can stay:
- **Saves in Documents.** If you chose Documents for them, or OpenHoD can't write in its own folder (`Program Files`, for example), saves,
  add-ons and mods are in `Documents\OpenHoD Saves`. Every OpenHoD on the PC that uses Documents shares that folder, so removing one copy
  leaves it there. Delete it when you want no OpenHoD any more.
- **Settings and logs in AppData.** If OpenHoD can't write in its own folder, they are in `%APPDATA%\OpenHoD`
  (before version 1.0.0: `%APPDATA%\harmonyrecomp`).

**Leave `Documents\harmonyrecomp` alone if you still play HarmonyRecomp, the older PC build:** its own saves are there. OpenHoD
takes them over only as a copy; with saves beside the game, HoD Tools asks you first. Check that your progress is in OpenHoD before you delete
that folder. Only if the copy can't be made while you keep saves in Documents does OpenHoD go on using the old folder. Versions of OpenHoD before 1.0.0 kept their saves there, too.

On the phone, removing the app removes everything except what you exported.

On Windows, turn the Discord status off first and start the game once: that takes OpenHoD's entry for Discord out of Windows (section 3).

## 2. When the programs use the internet
The editors and the Mod Loader run as pages on your own PC. Only your PC can open them.
The window of HoD Tools uses Microsoft's WebView2, which follows Microsoft's own privacy rules.

They connect to the internet only for something you start:

| What | With whom |
|---|---|
| Looking for updates of a mod, and downloading them | GitHub |
| Extra tools and parts, such as FFmpeg, Steamless or Microsoft's XACT | GitHub, Microsoft |
| Sound fonts for the music maker | GitHub, Debian |
| Playing online | see section 3 |
| Opening the Online window of HoD Tools or the phone app's page "Play online": they ask whether rooms by room code can be opened right now | our room server at Cloudflare, see section 3 |

If Windows lacks Microsoft's Visual C++ Runtime, a button opens Microsoft's download in your browser; HoD Tools itself doesn't connect for it.

As with any download, the other side sees your internet address and the name of the program that asks. We get none of it; what our room server sees is in section 3. When you look for newer versions of your
mods, GitHub can also tell which of them are asked for, on a PC and on a phone; nothing else about you or your mods is sent. GitHub shows us
how often a file was downloaded, not by whom.

## 3. When you play online
**Other players in the room can see:** your name (your Steam name or the one you chose; a name of your own doesn't hide your Steam account in a Steam room), your character, its look and colors, which chapters you
have opened, the versions of your game and OpenHoD, your mods and add-ons, and what you do in the game. When a host turns on
sharing for a room, the others can download the host's chapters and mods (not in a room by room code). The names of your chapters and mods, and the mods' settings, are
always sent to the room.

**What else is seen depends on the way you connect:**

| Way | Who sees your internet address | What else |
|---|---|---|
| **Steam** | Valve. Other players only if both sides turn on the direct route. If the host ticks **Direct** for the room, the row Direct counts too, for the host and for those who join by the direct code | Players in the room see your Steam account. Room data is stored by Steam while the room is open. Steam shows your friends that you play "Spacewar" and lets them join the room if it is open to them. Anyone who has your Steam room's number can enter Steam's own room and see the host's Steam account, and those of players who join while they look, even if the game then refuses them. They don't get your internet address that way, unless you have turned on the direct route and the room isn't for friends only. A new room has a new number |
| **Direct** | **The other players**, and whoever has your direct code | The code contains your address. The others also get a random number that stays the same for your copy of the game, so they can recognize it again. A host's game asks your own router to open a port, unless you turn that off, and closes it again when it ends. After a crash the port can stay open until you next play online by direct code on that PC, or until you remove it in the router. The router tells the game your internet address, which goes into the direct code |
| **Room code** | Cloudflare, and our room server, which runs there. The game gives the other players no address | The others get the random number of your copy of the game, as with Direct. See "Room codes" below. Whoever has the room code can join |

**Room codes (Cloudflare):** the game's data goes over Cloudflare, so the other players don't get your address from the game. Cloudflare sees your
address, times and amounts of data, not the encrypted contents. Our room server there keeps what a room needs while it is open and deletes it
afterwards. It gets no names. Against abuse it keeps your address in scrambled form for a few days at most, and totals without addresses for about a
month. Cloudflare may keep backups of this for up to 30 days. Chapters and mods are never sent this way.

**Discord (Windows):** OpenHoD's Discord status is **on by default**. While Discord runs on your PC, the game tells it that you are playing, whether
you are in the menus or in a stage, for how long, alone or online, whether you host, and how many players are in the room. While others can join your Steam room, it also
tells **the names of the mods they need for that**, and the room's number for the Join button. In a room with a room code there is a Join button only if you turn that on; Discord then gets the room code and the names of the needed mods. Discord shows this to others by your Discord
settings. The game also makes an entry in Windows so that Discord can start it. You can turn the status off on the game's Online page or in
HoD Tools; from the next start of the game nothing is told any more, and the entry in Windows is taken out.

## 4. The phone app
It asks for: internet, network and Wi-Fi state (online play), notifications and running in the background (long builds, staying in a room), keeping the
phone awake, and vibration. It **doesn't** ask for your location, contacts, camera or microphone. It opens only the files and folders you
pick. Android's own cloud backup is turned off for the app.

## 5. Other companies
Steam (Valve), Discord, Cloudflare, GitHub, Microsoft, Debian and others have their own privacy rules, and we have no influence on them. Mods and their
scripts are made by other people; only use ones you trust.

## 6. If you write to us
If you open an issue or send us a file on GitHub, we see what you wrote or attached and your GitHub name, and **issues are public**. We use it only
to answer and to fix the fault. You can edit or delete your own posts there.

We don't sell or rent personal data.

## 7. Children
We don't knowingly collect personal data from anyone, children under 13 included. Online play shows names and content made by other
players, so parents should decide whether a child plays online.

## 8. Your rights
Depending on where you live, you may have the right to see, correct or delete data about you. We hold none, apart from what you send us
yourself and what our room server keeps for a short time (section 3). For data at Steam, Discord, Cloudflare, GitHub and others, ask them.

## 9. Changes and contact
If the programs change what they store or send, we change this text. The version that comes with your release counts.

Questions: open an issue at <https://github.com/diabloterrorgf/Castlevania-Harmony-of-Despair-Tools/issues>. Don't put private things into it.
