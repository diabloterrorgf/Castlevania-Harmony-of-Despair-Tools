// openhod: the Online page's model (HoD Tools OPENHOD_ONLINE_PAGE.md): its rows and what they do, what the left page says
// about this start, and the letter picker. Shared by the game's page (src/hod/ports/online_page_game.cpp) and the tests
// (src/tests/test_online_page.cpp).
//
// The rows write the saved online.* settings (src/settings.h) and nothing else: what a start does with them is
// online/game/launch.h's. Most count from the next start (" *"); "Who can join" also changes a Steam room that is open.
// No SDK and no game here: everything outside comes through Backend.
#pragma once

#include <cstdint>
#include <string>
#include <string_view>
#include <vector>

#include "hod/texts.h"
#include "online/game/now.h"

namespace harmony::onlinepage {

using online::game::LobbyKind;
using online::game::Now;

class Backend {
 public:
  virtual ~Backend() = default;
  // The settings, as text (rex::SettingsRegistry); Set false with the reason in `why` when refused.
  virtual std::string Get(const std::string& key) = 0;
  virtual bool Set(const std::string& key, const std::string& value, std::string* why) = 0;
  // The value the setting had when this start read it.
  virtual std::string AtStart(const std::string& key) = 0;
  virtual Now Look() = 0;
  virtual bool SetWho(LobbyKind who) = 0;  // the open Steam room (online/game/now.h)
  virtual void Copy(const std::string& text) = 0;
  // What there is on this system and in this start.
  virtual bool HasSteam() = 0;
  virtual bool HasCodes() = 0;    // rooms with a room code: this build has the room server's address
  virtual bool HasRouter() = 0;   // the game can ask the router here (online/game/upnp.h)
  virtual bool Phone() = 0;       // the app's own page starts online there: no "Play online", no restart
  virtual bool HasDiscord() = 0;  // Discord on this system, and an application id
  virtual bool CanRestart() = 0;  // in the title's menus, and not a test
};

// What a friend needs to join: the room code, or the open Steam room's number and the direct code. "" when there is none.
struct Codes {
  std::string room, direct, code;
};
Codes CodesOf(const Now& now);

// The lobby's invite entries (hod/ports/invite.h): what they copy, and so what the window says.
enum class Invite : uint8_t {
  kRoomCode,     // the room code
  kRoom,         // the room's number
  kRoomAndCode,  // the room's number; there is a direct code, too (on the Online page)
  kCode,         // the direct code: it holds the internet address
  kHomeCode,     // the direct code with this PC's address at home: the router lets nobody in
  kNotYet,       // nothing: the room is not open yet
  kHostHasIt,    // nothing: a guest without a room number
  kOffline,      // nothing: this start isn't online, or no longer
};
// `text`: what goes to the clipboard, "" for the last three.
Invite InviteOf(const Now& now, std::string* text);
const char* NameOf(Invite what);  // for the log

enum class RowId : uint8_t {
  kNameFrom,
  kName,
  kPlay,
  kWho,
  kRoute,
  kDirectToo,
  kRouter,
  kPort,
  kCopyRoomCode,
  kCopyRoom,
  kCopyCode,
  kShowCodes,
  kDiscord,
  kDiscordCodes,
  kDiscordMods,
  kRestart,
  kCount
};

inline constexpr size_t kNameBytes = 15;  // the game's own room for a name (online/game/identity.h)
inline constexpr int kPortMin = 1024, kPortMax = 65535;

// A typed or pasted name as it is kept: the letters every language's font has (0x20-0x7E) without " and \, no spaces at
// its ends, at most kNameBytes. Another player's game may be in another language, whose font lacks the rest.
std::string CleanOwnName(std::string_view text);
// "47661"; "" when it is no port in kPortMin-kPortMax.
std::string CleanPort(std::string_view text);

// How wide the game's big font draws a text, in the font's own units (times the widget's scale: 1920-wide units); a
// letter it isn't sure of counts as a wide one. For texts that aren't ours: names, codes, reasons.
float WidthOf(std::string_view text);
// The scale at which `text` fits `room`, at most `scale`.
float Fit(std::string_view text, float scale, float room);
// In at most `lines` lines that fit `room` at `scale`, broken at spaces; what is left over is cut ("...").
std::vector<std::string> Wrap(std::string_view text, float scale, float room, size_t lines);

// ---- the letter picker
class Picker {
 public:
  enum class Kind : uint8_t { kName, kPort };
  enum class Key : uint8_t { kLetters, kSpace, kDelete, kDone };  // kLetters: the next page of letters
  enum class Said : uint8_t { kMoved, kChanged, kRefused, kDone };
  static constexpr int kCells = 36, kKeys = 4;  // the most there are

  Picker(Kind kind, std::string text);

  Said Move(int dx, int dy);
  Said Press();  // A: the letter or key under the cursor

  Kind kind() const { return kind_; }
  const std::string& Text() const { return text_; }
  size_t Most() const { return kind_ == Kind::kName ? kNameBytes : 5; }
  const std::string& Cells() const;       // the letters shown, row by row
  const std::vector<Key>& Keys() const;   // the row under them
  int Page() const { return page_; }  // 0 capitals, 1 small letters, 2 signs
  int NextPage() const { return (page_ + 1) % 3; }
  // (few columns: the hand stands left of the chosen letter and needs the room; every page fills its lines)
  int Columns() const { return kind_ == Kind::kPort ? 5 : 6; }
  bool OnKeys() const { return row_ == Rows(); }
  int Row() const { return row_; }
  int Column() const { return column_; }

 private:
  int Rows() const { return (static_cast<int>(Cells().size()) + Columns() - 1) / Columns(); }
  int InRow(int row) const;

  Kind kind_;
  std::string text_;
  int page_ = 1;
  int row_ = 0, column_ = 0;
};

// Where the picker's letters are (1920x1080 units, as the page's texts; x a letter's middle), its keys in a line under them,
// and the hand, which points at the chosen one: it takes kHandWide left of where it is put, its movement included.
struct Spot {
  float x = 0, y = 0;
};
inline constexpr float kCellScale = 0.85f, kKeyScale = 0.7f, kHandWide = 72;
Spot CellSpot(const Picker& p, int cell);
struct KeyLine {
  std::vector<float> x;  // each key's left end
  float y = 0, scale = kKeyScale;
};
// The keys with these texts (the widest each can have), room for the hand between them; smaller when they are long.
KeyLine LayKeys(const std::vector<std::string>& texts);
Spot HandSpot(const Picker& p, const KeyLine& keys);

// ---- the left page: what this start does, and who is in the room
enum class Quality : uint8_t { kUnknown, kGood, kFair, kPoor };
Quality QualityOf(int ping_ms, float loss);

struct MemberRow {
  std::string name, way, ping, word;
  Quality quality = Quality::kUnknown;
};

inline constexpr size_t kStatusLines = 3, kMemberRows = 6, kNotes = 2, kCodes = 2;
// Scales and room of what isn't a text of ours (1920x1080 units; the page's places: ports/online_page_game.cpp).
inline constexpr float kLineScale = 0.7f, kLineRoom = 650;
inline constexpr float kNameScale = 0.7f, kNameRoom = 215;
inline constexpr float kCodeScale = 0.7f, kCodeRoom = 600;
inline constexpr float kRowScale = 0.76f, kValueRoom = 235;

struct Status {
  std::string lines[kStatusLines];  // the first is the headline
  std::string room;                 // "In the room: 3 of 6"
  std::vector<MemberRow> members;
  std::string notes[kNotes];
  std::string codes[kCodes];        // under the rows: the room number and the direct code, hidden or shown
  bool operator==(const Status& o) const;
};

class Model {
 public:
  explicit Model(Backend& backend) : b_(backend) {}

  std::vector<RowId> Visible() const;
  std::string Label(RowId id) const;
  std::string ValueText(RowId id) const;
  std::string HelpText(RowId id) const;

  enum class Did : uint8_t { kNothing, kChanged, kPick, kRestart };
  // Left (-1) / right (+1).
  Did Step(RowId id, int dir);
  // A: kPick opens the picker for the row (kName, kPort), kRestart is the answered question.
  Did Press(RowId id);
  // B: true when it answered the question ("no"); else the page closes.
  bool Back();
  void Moved() { asking_ = false, message_.clear(); }  // the cursor went to another row

  // A name or a port, from the picker or the text box. False: it is none, HelpText says so.
  bool Typed(RowId id, const std::string& text);

  Status Left() const;

 private:
  struct Choices;
  std::string Read(const char* key) const { return b_.Get(key); }
  bool Write(const char* key, const std::string& value);
  bool TakesDirect() const;  // the saved choice listens for direct joiners
  bool Pending() const;      // a restart would change something

  Backend& b_;
  bool shown_ = false;   // the codes; never saved
  bool asking_ = false;  // "Start again now?"
  std::string message_;
};

}  // namespace harmony::onlinepage
