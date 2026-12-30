// OpenHoD: Discord Rich Presence and Join, the protocol part (T-recomp-fork-discord-presence; HoD Tools
// docs/research/OPENHOD_DISCORD.md).
//
// Discord's desktop app takes RPC clients on a local named pipe (\\.\pipe\discord-ipc-0 .. -9). Each message is a
// frame: u32 opcode, u32 length (both little-endian), then that many bytes of UTF-8 JSON. Opcodes: 0 handshake,
// 1 frame, 2 close, 3 ping, 4 pong. No Discord DLL or SDK is used: this file builds and reads those frames.
//
// Join: while this player is in a Steam lobby that others may enter (friends or public, not full), the activity
// carries a join secret "hodsteam:<lobby id>". Discord gives that secret to a friend who presses Join (ACTIVITY_JOIN in
// their game). Never an IP address or a join key (F7_ONLINE.md §8): the secret holds only the Steam lobby id, which
// Steam's own rich presence ("+connect_lobby <id>") already shows to Steam friends.
//
// Needed mods: while others may join, the activity also names the mods they must have on (Presence::needs), because the host
// refuses a joiner without them. Discord takes texts of 2 to 128 characters and no buttons of our own beside a join secret
// (error 5005), so the names stand in `details`, the line above "Hosting online co-op (1 of 6)", and those that don't fit
// there in the text shown over the picture.
//
// No SDK and no Windows headers: unit-tested natively (src/online/tests/test_discord.cpp).
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace online::discord {

enum Op : uint32_t { kOpHandshake = 0, kOpFrame = 1, kOpClose = 2, kOpPing = 3, kOpPong = 4 };

constexpr size_t kHeaderBytes = 8;
constexpr uint32_t kMaxFrameBytes = 64 * 1024;  // Discord's own messages are small; anything bigger is a bad stream
constexpr int kMaxMembers = 6;                  // the game's sessions (steam_session.cpp kMaxMembers)

// A frame's bytes: header + payload.
std::string EncodeFrame(uint32_t op, const std::string& json);
// Reads a header. False when fewer than 8 bytes or the length is over kMaxFrameBytes.
bool DecodeHeader(const uint8_t* bytes, size_t n, uint32_t* op, uint32_t* length);

// A JSON string literal (quotes included). Control characters are dropped; invalid UTF-8 bytes become '?'.
std::string JsonQuote(const std::string& text);
// Cuts text to at most max_bytes without splitting a UTF-8 character.
std::string CutUtf8(const std::string& text, size_t max_bytes);

// Discord application ids are snowflakes: 17 to 20 decimal digits.
bool ValidAppId(const std::string& id);
// OpenHoD's own application (public, as every game's is: Discord shows its name and picture). harmony.discord_app_id empty: this.
inline constexpr char kOwnAppId[] = "1584877783664959623";
inline std::string AppIdOf(const std::string& setting) { return setting.empty() ? std::string(kOwnAppId) : setting; }

// What the presence shows. Built by the game glue (src/online/game/discord_game.cpp).
struct Presence {
  bool in_stage = false;       // a stage is running (the stage task's enter .. leave)
  bool online = false;         // this start is online and up (any mode)
  bool host = false;           // this player hosts
  uint64_t lobby = 0;          // the Steam lobby we are in (0: none, or an IP game)
  std::string code;            // the room by code we host, 12 signs ("": none; src/online/room/code.h)
  uint64_t party = 0;          // our room's name for Discord, never the lobby's number: everybody who sees the status gets it
  int members = 0;             // players in the game, us included (online only)
  bool joinable = false;       // others may enter the lobby by id, or the room by its code (friends or public, not full)
  int64_t start_unix = 0;      // when this game start began (seconds since 1970), 0: no timer
  std::vector<std::string> needs;  // titles of the mods a joiner must have on (shown only while joinable)
  bool operator==(const Presence&) const = default;
};

std::string JoinSecret(uint64_t lobby);                      // "hodsteam:<decimal lobby id>"
bool ParseJoinSecret(const std::string& s, uint64_t* lobby);  // strict: that prefix, 1-20 digits, non-zero, no overflow
// A room by code: "hodcode:<12 signs>". Discord sees the code then, and whoever may join gets it; our room server never sees this.
std::string CodeSecret(const std::string& code);
bool ParseCodeSecret(const std::string& s, std::string* code);  // strict: that prefix and a code in its plain form
std::string PartyId(uint64_t party);                          // "hodparty:<16 hex>", never equal to the secret

// Discord's longest text, and how much of `details` a player's card shows in one line, more or less. Both in UTF-16 units, as
// Discord counts (it is a JavaScript program): an emoji is two.
constexpr size_t kTextUnits = 128, kDetailsUnits = 48;
size_t Utf16Units(const std::string& text);
// A mod's title, which is somebody else's text, so that nothing in it works as a link or a mention.
std::string PlainTitle(const std::string& title);
// The names of `titles` in Discord's two places; both "" when there are none.
struct NeedTexts {
  std::string details;  // "Needs mods: A, B and 3 more"
  std::string hover;    // "Also needed: C, D, E": those `details` doesn't name in full; "" when it does
};
NeedTexts NeededMods(const std::vector<std::string>& titles, size_t details_units, size_t hover_units);

std::string HandshakeJson(const std::string& app_id);
std::string SubscribeJson(const std::string& evt, const std::string& nonce);
// SET_ACTIVITY with the presence (pid = this process). The join secret and party id are only there while joinable.
std::string SetActivityJson(const Presence& p, uint32_t pid, const std::string& nonce);
// SET_ACTIVITY with no activity (clears it).
std::string ClearActivityJson(uint32_t pid, const std::string& nonce);

// What a message from Discord says (only the fields this client reads).
struct Incoming {
  std::string cmd;      // "DISPATCH", "SET_ACTIVITY", "SUBSCRIBE", ...
  std::string evt;      // "READY", "ERROR", "ACTIVITY_JOIN", ... ("" when null or absent)
  std::string secret;   // data.secret (ACTIVITY_JOIN)
  int64_t code = 0;     // data.code (ERROR) or the top-level code (a close frame)
  std::string message;  // data.message or message
};
// False when the text is not one JSON object (nesting deeper than 32 is refused).
bool ParseIncoming(const std::string& json, Incoming* out);

// The command line that restarts this game into a Steam lobby: argv[0] and every argument kept, except the one-start
// online and direct-play settings (--hod.* and --play.*, either "--x=v" or "--x v"), then (lobby != 0)
// --hod.online=steam-join --hod.join=<lobby>, or (code not empty) --hod.online=code-join --hod.join=<code>. Quoted as CommandLineToArgvW reads it. With neither: the command Discord
// is given to start this game (nothing appended).
std::wstring RelaunchCommandLine(const std::vector<std::wstring>& argv, uint64_t lobby, const std::string& code = {});
// argv with these settings ({"title.game_root", folder}; an empty folder: left as it is) in place of its own.
std::vector<std::wstring> WithSettings(std::vector<std::wstring> argv, const std::vector<std::pair<std::wstring, std::wstring>>& settings);
// One argument quoted for CommandLineToArgvW (no quotes when it needs none).
std::wstring QuoteArg(const std::wstring& arg);

}  // namespace online::discord
