// OpenHoD online (F7): who is in the game and how to reach them (docs/research/F7_ONLINE.md §3-5 in the HoD Tools
// repo). No game or SDK headers: unit-tested natively with a fake Link.
//
// * The host accepts joiners, checks the join key and the admission data, gives each peer id a fixed virtual
//   address (10.0.0.0/8, from a hash of the peer id, probed forward on a clash) and a roster index, and sends the
//   roster. A peer id keeps its index and address for the whole session, also after a relaunch.
// * Joiners link to each other directly when both are in IP mode and reachable (the newer member dials the older
//   one); otherwise their game datagrams go through the host, which forwards them.
// * Game lane datagrams carry a 4-byte header: sender and receiver roster index (u16 each).
// * Members are never dropped from the roster when their link goes: HoD decides when a player is gone. Their
//   entry is marked offline and their address stays.
// * A player whose game crashed can be back before the host's old link to it timed out: it is never offline then. The host
//   counts how often each member joined (Member::joins); a count that went up is a new game, which knows nothing of what
//   the one before was told, and whose direct links are new ones.
//
// Thread use: Pump() from one thread (the pump); SendGame()/SendApp()/queries from any thread. Callbacks run
// inside Pump() with no data lock held, so they may call Send* and the queries, but never Leave() (it waits for
// Pump() to end: a deadlock). A Link may be reused for a new session after Leave().

#pragma once

#include <cstdint>
#include <functional>
#include <map>
#include <memory>
#include <mutex>
#include <string>
#include <vector>

#include "../link/link.h"
#include "modmatch.h"

namespace online::mesh {

// The fork-to-fork protocol; a peer with another one is refused at admission (F7_ONLINE.md §5).
// 2: positions on the wire are s32 tenths (src/hod/net/netpos.h, OPENHOD_NETPOS_DESIGN.md): the game's packets
//    of types 0/1 and 10-16 changed layout.
// 3: the loadout message (type 2) carries u32 item ids, the layout's extra slots and the active skill set
//    (src/hod/net/loadout_wire.h, T-recomp-fork-moveslots-net).
// 4: type 5 sub-ops 0/1/4 carry the chapters 1-99 unlock tail (src/hod/ports/chapter_unlocks.h, OPENHOD_LIMITS.md §4).
// 5: the official DLC bosses' own messages carry a wide position tail (src/hod/net/dlc, OPENHOD_NETPOS_DESIGN.md
//    section 5, T-recomp-fork-f5-late-hooks).
// 6: type 5 sub-ops 0/1/4 carry the sender's character as a u32 after the unlock tail (src/hod/net/char_tail.h,
//    OPENHOD_UUID_CONTENT.md §4c.2 Online, T-recomp-fork-chars-unlimited-online).
// 7: the PCs settle a mod chapter's enemy count at the stage's start (src/online/game/countsync.h): a peer without it would
//    never answer, and makes another number of enemies.
//    A level's tables have no counts either, with no new layout (host.h "level-tables", T-recomp-fork-nolimit-level-tables):
//    a build before it leaves a big level's boss doors, boss rules, paths or shapes out, so the two PCs would play different
//    levels without a word. It is refused at the join instead.
// 8: a stage boss with his camera intro off (host.h "boss-intro-off", src/hod/levelrules/intropan.h): a build before it still
//    makes the pan, so its player starts seconds after the others. No new layout; refused at the join instead.
// (9: never used)
// 10: copies of base-game enemies past their package's 10th record (host.h "base-copies-any", src/hod/clones.h): a build before
//    it has no class for them and makes no object, so every enemy placed after one has another net id there. No new layout;
//    refused at the join instead.
// 11: the PCs tell each other which script mod each of their message tags is, and a tag nobody explained is left out
//    (src/online/game/modsync.h, T-recomp-fork-mod-script-values step 6): a build before it would hear and send none.
// 12: scripted enemies' position records carry the whole 16-bit net id, in another layout (src/hod/behaviour/proxy/hodproxy/
//    enemysync.h: r10 0x0E10-0x0E1F), and a timed stone's record too (enemystone.h): a build before it would not read the
//    new position records nor send them, so scripted enemies would drift apart (T-recomp-fork-net-id-wide).
// 13: the host's roster and the hellos between guests carry how often a player joined (Member::joins), and a PC that misses
//    another's tables asks for them (side.h AskAll). A build before it sends a player whose game crashed and who is back at
//    once none of its tables, nor answers the question with them: that player's game would wait for them and leave
//    (B-fork-quick-relaunch-no-tables).
// 14: the player record carries the guardian soul's whole index (a u32 at the end of PAMA), and the damage record the rest of
//    its two points in bits the game leaves 0 (src/hod/net/records_wide.h, T-recomp-fork-records-soul-wide,
//    T-recomp-fork-padm-wide-spot): a build before it reads what follows the soul at the wrong place.
// 15: a loadout is as many messages as a character's layout needs, with the slots' numbers as u32 (src/hod/net/loadout_wire.h,
//    T-recomp-fork-nolimit-char-layout): a build before it leaves every such message out, and the stock equipment with it.
// 16: the UUID of the look a player wears (src/hod/chars/looks.h): 16 more bytes after the character u32 of type 5 sub-ops
//    0/1/4 and after a pick's 10 bytes (sub-op 2; src/hod/net/char_tail.h, T-recomp-fork-looks-online). The length checks
//    are exact: a build before it would lose the character and the chapters above 32 of every message.
// (17: never used: kept for the custom palettes, which came after 18)
// 18: the chapter table (side channel kind 5, src/online/game/chsync.h) is version 2: each entry carries the stage's
//    fingerprint beside the UUID (T-recomp-fork-stage-version-check); a build before it refuses the table.
// 19: custom palettes (T-recomp-fork-palette-online): a look UUID of version 8 is a palette made in the game, whose colors
//    go on side channel kind 11 (src/online/game/palsync.h), and the host's "taken" check skips it (chars/looks_net.h).
//    A build before it would send none of its player's colors and draw the others' in their base colors.
// 20: a scripted character's held record carries the rule's whole number (src/hod/behaviour/proxy/hodproxy/behaviour/
//    bh_character.h held_pack, T-recomp-fork-nolimit-held-rules): a build before it would read another rule or none.
// 21: what script mods send is a value of any kind and size (src/online/game/modmsg.h, side channel kind 12; the engine's
//    bh_netval.h), a script character's records may name such a value by a number, and the mod table is version 2, with a hash
//    of each character's states (modsync.h): a build before it would hear no messages, read the records' numbers as values and
//    refuse the table (T-recomp-fork-nolimit-net-values).
// (22: never landed)
// 23: each packet of what script mods send names its mod, whose messages have a queue of their own (src/online/game/modmsg.h): a build
//    before it would take every one for damaged.
// 24: the tables of levels, characters and items say what each is called, for a player who hasn't got it (chsync.h, idsync.h): a
//    build before it would refuse the tables.
//    And a message of a script mod names the stage it was sent in, and "no more of them" has no end of its own (src/online/game/modmsg.h): a
//    build before it would take every one for damaged.
//    And script enemies follow their owner's states (src/online/game/enemywords.h, R1 payload kind 6): a build before it would let
//    each PC decide for itself (T-em-script-enemies step 8).
//    The hello carries the game mods every player must have, and the host refuses a joiner whose are others (modmatch.h).
// 25: the chapter table (side channel kind 5, src/online/game/chsync.h) is version 4: numbers of any size, what the sender has
//    open, and a version that the member messages (type 5 sub-ops 0/1/4) name in place of the unlock tail; those and the stage
//    start (type 4) carry the chapter's whole number (src/hod/net/char_tail.h), and the desync fingerprint too
//    (T-recomp-fork-nolimit-chapters): a build before it refuses the table and reads what follows the messages wrong.
// 26: the hello names the official DLC by their numbers, no longer by their folders' names, which a player may have changed
//    (hod/ids/officialdlc.h, B-online-renamed-dlc-refused): to a build before it every player would have another set.
// 26: the character table (side channel kind 6, src/online/game/idsync.h, version 3) says which game character each new one is made
//    from and which mod it is of, so a PC without it shows a stand-in (src/hod/chars/notinstalled.h): a build before it refuses
//    the table, refuses such a player as the host, and leaves when the stage starts (T-recomp-fork-online-standin).
//    The player record (src/hod/net/ports_player.cpp) has HP, MP, STR, INT and attack as f32 and the most HP and MP, and the
//    damage and healing records their amounts as s32: a build before it reads all that follows wrong (B-fork-online-hp-over-655).
// 27: the loadout message (src/hod/net/loadout_wire.h, format 3) has the ability values whole: a build before it refuses it, so the
//    others' equipment never arrives (B-fork-online-ability-over-127).
// 28: two players' character DLC may differ (hod/ids/officialdlc.h kCharacterDlc), and the character table also names the DLC
//    characters its sender has: a build before it refuses such a player as the host, and as a guest makes Axe Armor of a character it
//    lacks (T-recomp-fork-online-dlc-standin).
// 29: the game's boss orders (message types 10-13) name their boss: 12 bytes behind the payload (src/online/game/bossorders.h,
//    B-fork-boss-orders-mixed-up).
// 30: what a level's script changes in its stage (src/hod/stageorder/stageorder.h, side channel kind 13): a build before it would keep
//    the doors, lifts and blocks as they were (T-editor-idea-script-switches, T-editor-idea-script-tiles).
// 31: rooms by code: a member's kind can be link::Kind::kCode, whose endpoint is "code:<member number>" (T-recomp-fork-relay). An
//    older build would take such a member for one it can dial by its internet address.
// 32: the host's word that a stage ends (side channel kind 8, src/hod/quitstage/quitstage.h) carries a Survival round's points: a build
//    before it would drop it and play on (T-recomp-fork-survival-end).
// 33: a Steam player's word that they allow the direct route is in the hello and the roster, and
//    the roster says whether guests may show the room; Config::allows_direct, Mesh::SetOpen. Before it Steam's lobby carried both,
//    which guests leave now. A build before it reads the roster wrong (T-recomp-fork-steam-guests-leave-lobby).
//    And: a Survival room is on a level of its host's choice (src/hod/survivalarena.h): a build before it would play the game's own stage
//    while the others play the level (T-recomp-fork-survival-chapters).
// 34: candles and the game's other breakable things held and thrown by a player (side channel kind 7, src/online/game/grabsync.h): a build
//    before it would leave them standing (T-recomp-fork-grab-objects).
// 35: an enemy lets go another one (side channel kind 7: LET, NO, and an SPN that names the child's parent, src/hod/spawn/letgo.h): a
//    build before it would refuse the host's spawns or miss them (T-em-lets-go). And: when the host leaves in the middle of a stage the
//    next one owns his enemies (src/online/game/owners.h): a build before it would leave them to nobody (B-fork-no-owner-after-host-left).
// 36: enemies with parts, more bodies of their own (src/hod/scriptenemy/brain.h Parts): blows on them are a message of their own (R1 payload
//    kind 8, src/online/game/enemyblows.h), and the word of such an enemy's state has its parts in it (src/hod/behaviour/bh_enemybrain.h). A
//    build before it would drop both (T-em-enemy-parts).
constexpr uint16_t kProtocolVersion = 36;
// The refusal when the two online protocols differ: it says which player needs a newer OpenHoD.
std::string ProtocolRefusal(uint16_t host, uint16_t joiner, bool for_host);
// The refusal when the two players' official DLC differ in more than characters and songs: the titles that each one's game lacks. Empty: they
// may play together.
std::string DlcRefusal(const std::string& host, const std::string& joiner, bool for_host);
// Joiner: a host's refusal as this player reads it. A host up to protocol 6 told the joiner to update even when the host
// was the older one.
std::string ReadRefusal(const std::string& why);
constexpr uint16_t kNoIndex = 0xFFFF;
constexpr uint16_t kHostIndex = 0;

using PeerId = uint64_t;

// Checked at join (F7_ONLINE.md §5). Strings so every part reads plainly in a refusal message.
struct Admission {
  std::string build;   // game version, e.g. "2.04"
  std::string dlc;     // official DLC set, hod::ids::DlcSetText (no mod package: `mods` below is for those)
  std::string fork;    // OpenHoD version
  std::string modset;  // mod-set hash from the Mod Loader: shown only, never compared
  std::string mods{};  // the game mods every player must have, as the Mod Loader wrote them (modmatch.h); "" = none
};

struct Config {
  PeerId self_id = 0;
  std::string name;
  Admission admission;
  link::Kind kind = link::Kind::kIp;  // how this player joined (Steam and code players never listen on or dial IP)
  uint16_t listen_port = 0;           // IP mode: 0 = don't listen (joiner), host: must listen
  bool reachable = false;             // joiner: its listener can be reached by other joiners (forwarded, or opened by the router)
  std::string advertised_host;        // joiner: the IP other joiners should dial (empty = not reachable)
  uint16_t advertised_port = 0;       // ... and the port there (0 = the one it listens on)
  int direct_timeout_ms = 3000;
  // Steam host: true when this SteamID may join (it is in our Steam lobby). Empty: any Steam-authenticated player.
  std::function<bool(PeerId steam_id)> steam_admit;
  // Steam host: false for a player in the lobby who may not play with us (the room is for our Steam friends). Asked after steam_admit.
  std::function<bool(PeerId steam_id)> steam_welcome;
  // Steam host: how many Steam players the room takes, the host among them (0: any number). Steam's lobby doesn't count them: guests
  // are in it only until they are let in.
  int steam_seats = 0;
  // Steam: this player allows the direct route. The host tells it to the Steam players in the room.
  bool allows_direct = false;
};

struct Member {
  uint16_t index = kNoIndex;
  PeerId peer_id = 0;
  uint32_t vaddr = 0;  // host byte order
  std::string name;
  link::Kind kind = link::Kind::kIp;
  std::string endpoint;  // "ip:port" for IP members that listen; shared only with other IP members. "code:<number>" in a code room
  bool online = false;
  // How often this player joined, by the host's count (0: the host itself). Whoever tells each
  // member something once keeps this with it: another number is a new game on that PC, also when `online` never changed.
  uint32_t joins = 0;
  bool allows_direct = false;  // a Steam player's own word (Config::allows_direct); told only to other Steam players
  // Local view (not sent):
  bool direct = false;  // we have our own link to this member (always true for the host's members)
  int ping_ms = -1;
  float jitter_ms = -1.f;  // smoothed change between ping samples (RFC 3550 style, 1/8 gain); -1 until two samples
  bool no_ping = false;    // the last sample had no ping (ping_ms is the one before)
  float loss = -1.f;       // 1 - the link's delivery quality (0-1); -1 unknown (R1 H4)
};

enum class State : uint8_t { kIdle, kJoining, kInSession, kRefused, kLost };

struct Callbacks {
  std::function<void(uint32_t from_vaddr, const uint8_t* data, size_t size)> on_game;
  std::function<void(uint32_t from_vaddr, const uint8_t* data, size_t size)> on_app;
  std::function<void()> on_roster;                         // members changed
  std::function<void(const std::string& message)> on_notice;  // for the player / the Mod Loader
  // Host: a joiner was refused ("<name>: <reason>", or the reason alone before its hello was read); the pipe's
  // {"refused"} (F7_ONLINE.md §9 item 3).
  std::function<void(const std::string& refusal)> on_refused;
  // The refusal for other game mods, in the player's language (for_host: as the host's player reads it, after the joiner's
  // name). An empty Diff: which ones didn't come through. Unset: modmatch::English. Only makes a text: a lock is held.
  std::function<std::string(const modmatch::Diff& diff, bool for_host)> mods_text;
  // Joiner: refused for its game mods; the host's list as it came, for the Mod Loader ("Match the host").
  std::function<void(const std::string& list)> on_host_mods;
  // Host of a code room: whoever has this endpoint ("code:<number>") isn't let in or no longer counts, so the room server has to
  // put them out, too. `why`: "refused" or "replaced" (room/code.h).
  std::function<void(const std::string& endpoint, const char* why)> on_put_out;
};

// Join string "host:port#KEY" (KEY = base32 of 16 random bytes).
std::string MakeJoinKey();
bool ParseJoinString(const std::string& s, std::string* address, std::string* key);

// Virtual address from a peer id before probing: 10.x.y.z, low byte never 0 or 255.
uint32_t HashAddress(PeerId id);

class Mesh {
 public:
  explicit Mesh(Callbacks callbacks);
  ~Mesh();

  // `link` must outlive the mesh. Host: `key` = MakeJoinKey(). Joiner: from the join string.
  bool Host(link::Link* link, const Config& config, const std::string& key, std::string* error);
  bool Join(link::Link* link, const Config& config, const std::string& host_address, const std::string& key,
            std::string* error);
  void Leave();

  // Call often (the pump thread, every 1 ms or less). `now_ms` is a steady clock; 0 = read it.
  void Pump(uint64_t now_ms = 0);

  // Never blocks. False if the address is not a member or no route exists right now (the datagram is dropped).
  bool SendGame(uint32_t to_vaddr, const void* data, size_t size);
  bool SendApp(uint32_t to_vaddr, const void* data, size_t size);

  // Host: whether guests may show the room's number to their friends, now and for who comes later; Open() is that word (a guest's:
  // the host's last one, false before the first list of members).
  void SetOpen(bool open);
  bool Open() const;

  State state() const;
  std::string refusal() const;  // why we were refused or lost
  bool IsHost() const;
  // The game mods this PC goes by (Admission::mods), by title: a host refuses joiners who haven't got exactly these, and a
  // member was let in with the same ones. In the order of modmatch::Compare.
  std::vector<std::string> ModTitles() const;
  uint32_t SelfAddress() const;  // 0 until the host's welcome
  uint16_t SelfIndex() const;
  std::vector<Member> Members() const;  // includes self
  bool FindByAddress(uint32_t vaddr, Member* out) const;
  // Our link to the member: the direct one, or the host link for a relayed member (for ping and checks).
  link::ConnId RouteConn(uint32_t vaddr) const;

  // Debug fault (F7_ONLINE.md §10 H9; tests and kits): close our direct link to a joiner as if it dropped. Its
  // traffic then goes through the host until the direct retry. False if we have no direct link to it.
  bool DropDirect(uint32_t vaddr);

 private:
  struct Impl;
  std::unique_ptr<Impl> impl_;
};

}  // namespace online::mesh
