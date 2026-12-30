// OpenHoD: player modules by UUID (HoD Tools docs/research/OPENHOD_CHAR_MODULES.md; row
// T-recomp-fork-uuid-char-modules). One template image serves any number of template characters: what differs per
// character (the id, the body sprite, the voice banks and cues, Julius's whip art) is answered per player object by the
// fork (modules_game.cpp), from names built here from the character's tag. A character with its own module gets a
// player slot (slots.h) when its image loads.
//
// The tag is the first 8 hex digits of the character UUID, upper case (§4, E-4). Every name a template character's
// files carry is built from it, here only, so the module answers and the declaration checks agree:
//   body      data/opd/player/c/p_c<TAG>.opd   (vt 152; the opd table is keyed by the file name: unique per tag)
//   banks     \data\sound\VX_C<TAG>, \data\sound\VXJ_C<TAG>   (vt 274, r4 = 0 / != 0)
//   cues      VX_C<TAG>_<suffix>   (vt 276: the template's cue with its prefix replaced; 82453960 inserts one character
//             at the second '_', so the tag holds none)
//
// No SDK headers: unit-tested natively (src/hod/tests/test_char_modules.cpp).
#pragma once

#include <cstdint>
#include <map>
#include <mutex>
#include <set>
#include <string>
#include <string_view>
#include <vector>

#include "../ids/uuid.h"

namespace hod::chars::modules {

using ids::Uuid;

// "1A2B3C4D": the first 4 bytes of the UUID, upper-case hex.
std::string Tag(const Uuid& u);

struct Names {
  std::string tag;
  std::string body;          // data/opd/player/c/p_c<TAG>.opd
  std::string bank_en, bank_ja;  // \data\sound\VX_C<TAG>, \data\sound\VXJ_C<TAG>
  std::string cue_prefix;    // VX_C<TAG>
};
Names NamesOf(const Uuid& u);

// A template cue name (e.g. "VX_CIM_DAM") as the character's: its prefix up to the second '_' replaced by
// cue_prefix ("VX_C1A2B3C4D_DAM"). A name with fewer than two '_' is returned as the prefix alone + "_" + it.
std::string CueOf(const Names& n, const std::string& template_cue);

// Characters whose tag another, earlier one in `in` already has (§4: the second is refused, so it can't overwrite the
// first one's banks). `in` in the order they are decided (the table build's order).
std::set<Uuid> TagClashes(const std::vector<Uuid>& in);

// ---- the playerhost glue's state (F4; modules_game.cpp drives it from the game's hooks) ----

// The ctrl vtable entries a template image answers per character: the id (143, 144), the body sprite (152), the
// voice bank (274) and the voice cue (276), the capability bits (264 the whole word ctrl+528, 265 "any of r4's"),
// whether one of them is at work now (266: mech/active.h), whether the character may dive kick (150: can_kick,
// IsKickCall below), and whether a cast may start (112, and the module's own rule for it 283: CastAsk below).
enum class Entry : uint8_t {
  kId143, kId144, kBody152, kBank274, kCue276, kCaps264, kCaps265, kActive266, kKick150, kAttack112, kRule283, kCount
};
inline constexpr int kEntryIndex[] = {143, 144, 152, 274, 276, 264, 265, 266, 150, 112, 283};

// ---- capability bits (HoD Tools docs/research/charhost/CHARACTER_MIX_MECHANICS_DESIGN.md 4.2 item 2) ----
// ctrl+528 says which of the exe's mechanics a player has (guardians 0x80, Magnes 0x4, ...). The exe asks entry 265 only,
// from the player's creation on, so a character's own bits are answered here and ctrl+528 is never written: the bits its
// behaviour mod's native_off takes away, then the bits its mechanic groups need (a group the character takes wins).
struct Caps {
  uint32_t set = 0, clear = 0;
};
inline uint32_t CapsWord(uint32_t word, const Caps& c) { return (word & ~c.clear) | c.set; }

// ---- casts of other templates (HoD Tools docs/research/charhost/CAST_ROUTER_PLAN.md 3.6) ----
// The exe asks entry 112 (r4 the kind, 2-5 a skill button; r5 the item's index, r6 its class, r7 its weapon type) before it
// takes the MP; the module refuses, or keeps the request. Inside it entry 283 asks the module's own list: which indexes (Jonathan:
// which weapon types) it doesn't cast in the air. A class that another template casts for this character has that
// template's list instead, so a refusal of the donor's is said before the MP is paid, and 283 says yes meanwhile.
inline constexpr uint32_t kGroundAt = 308;   // ctrl: 0 and 1 on the ground (entry 283's own test)
struct CastAsk {
  bool refuse = false;    // entry 112 answers no, the module isn't asked
  bool foreign = false;   // entry 112 runs, and entry 283 answers yes inside it
};
constexpr CastAsk CastAskOf(int answer) { return {answer == 0, answer > 0}; }
// Entry 112: false when it is refused, else `run` (the module's own function) has run, with `mark` the ctrl whose entry 283
// says yes meanwhile (0: none).
template <class Run>
bool AnswerAttack(const CastAsk& ask, uint32_t ctrl, uint32_t& mark, Run run) {
  if (ask.refuse) return false;
  const uint32_t before = mark;
  mark = ask.foreign ? ctrl : 0;
  run();
  mark = before;
  return true;
}
// Entry 283: whether the module's own rule is left out for this ctrl
constexpr bool RuleLeftOut(uint32_t ctrl, uint32_t mark) { return ctrl && ctrl == mark; }

// Whether a template image's function for `e` gets our answer, from its first two words. Axe Armor's bank and cue and
// Getsu's (fuma) bank are the module's shared "li r3,0; blr" (the template has no voice), which some twenty other ctrl
// entries hold too: answered, all of those would return a string's address to the exe (a weapon's offset, a damage
// factor). A body, bank or cue function that returns a constant is therefore left alone: a real one builds an address.
// Entry 283 is "li r3,1; blr" on eight templates (Soma's is his id function): they refuse nothing, and stay as they are.
// The other entries are always answered: the id is a constant, and entry 266, which is that shared function on six
// templates, is answered only at the exe's calls of 266 (mech/active.h IsActiveSite).
bool Answerable(Entry e, uint32_t word0, uint32_t word1);

// Entry 152 with r5 != 0 (the whip art of the exe's two whip components): whether the module's own path is read from the
// game's files instead of the character's package. Jonathan's module stores entry 147's answer in *flag, as for the body
// sprite, and his template answers 1 there (its body is in the package); the whip it names is the base game's p_wp75.opd,
// which a package has only when its author put it there. Asked in the package, the missing file was also what the
// weapon's own art then got (the opd table is keyed by the file name): no whip, no attack box
// (B-fork-jonathan-whip-art). `path`: as the module answers it, without a drive; `may_have(path)`: the player's
// package has the file, or it is not known which package that is.
template <typename MayHave>
bool WhipFromGame(uint8_t flag, const std::string& path, MayHave&& may_have) {
  return flag != 0 && !path.empty() && path.find(':') == std::string::npos && !may_have(path);
}

// Entry 287 names the jump kick's voice: an index into the module's cue table. Julius's and Jonathan's id function sits
// on it too, so their jump-kick state needs the template's own id there, not the run id (past the table: no voice;
// B-fork-jumpkick-voice-id). Every module asks it as `lwz r11,1148(r11); mtctr r11; bctrl`: whether `word`, the one
// three before the return address, is that load.
inline constexpr uint32_t kVoiceIndexEntry = 287;
constexpr bool AsksVoiceIndex(uint32_t word) { return word == (0x816B0000u | kVoiceIndexEntry * 4); }

// ---- can_kick on a template image (B-fork-template-dive-kick) ----
// Entry 150 says whether the character may dive kick; the behaviour engine's can_kick modifier changes it per player
// (vendored features.h behaviour_kick_live, bh_host.cpp openhod_can_kick_answer). The official modules ask it through
// their TryJumpKick ports (cankick/), compiled into their own targets only; a template image is its own library, so
// its TryJumpKick (the same code: gen_cankick_ports.py SHAPE, its only call of entry 150) is answered here, at the
// call: `lwz r11,600(r11); mtctr r11; bctrl`, the word three before the return address, in the ctrl's own image.
// The function is a `li r3,N; blr` stub that other entries and state objects may hold too (on Yoko's template the
// same function as entry 266), and Install puts one answer on one address: so every answer first asks IsKickCall and
// answers the kick there, whatever entry it was installed for; elsewhere each answers as its own entry.
inline constexpr uint32_t kCanKickEntry = 150;
constexpr bool AsksCanKick(uint32_t word) { return word == (0x816B0000u | kCanKickEntry * 4); }
// Whether a call is a template image's TryJumpKick asking entry 150: the ctrl's image (player slot, -1: none), the
// slots of the return address and of the word three before it, and that word (read only when both slots are the ctrl's).
constexpr bool IsKickCall(int ctrl_slot, int lr_slot, int lr12_slot, uint32_t word_at_lr12) {
  return ctrl_slot >= 0 && lr_slot == ctrl_slot && lr12_slot == ctrl_slot && AsksCanKick(word_at_lr12);
}
// r3 after the stub ran: the engine's answer (0 / 1) when it has one for the ctrl this update, else the stub's.
constexpr uint64_t KickAnswer(int live, uint64_t stub_r3) { return live < 0 ? stub_r3 : (live ? 1u : 0u); }

// ---- E-3: Shanoa's / Fuma's per-character weapon index (copy-ports: gen_charmod_ports.py) ----
//
// Shanoa's states 23-25 enter and Fuma's ctrl vt 261 and states 23-25 update compare the attack's weapon index with
// an immediate in the image's code (stock 15 / 144; a template character's own weapon row has its own index). One
// template image serves every character on it, so those functions are ported as source (charmod_ports.inc, from the
// codegen's bodies, checked against the plain module's code) and registered over the image's at each load
// (modules_game.cpp); each compare takes the bound character's declared host_values "weapon_index" (Host::HostValue),
// else the image's own immediate.

// A word of a ported function in the plain image that may differ in a template's (charmod_ports_words.inc). The game's other words
// are not in our source: PortDef::sum stands for them.
struct PortWord {
  uint32_t index;  // which word of the function
  uint32_t word;
  uint8_t kind;  // kPortImm, kPortWord, kPortLis
  uint32_t alt;  // kPortWord: the template's patched word
};
inline constexpr uint8_t kPortImm = 1;   // the weapon compare: the opcode and register; the immediate is the image's
inline constexpr uint8_t kPortWord = 2;  // a template word patch: the stock word or `alt` (Fuma's li r4,144)
inline constexpr uint8_t kPortLis = 3;   // lis of an image address: moved with the image
struct PortDef {
  const char* tmpl;  // "fuma" / "shanoa"
  const char* name;
  uint32_t rva;         // the function's rva in the image
  uint32_t plain_base;  // the image base the plain module's code was built for
  uint32_t count;         // the function's words
  uint64_t sum;           // PortSum over the words that are not in `words`, in order
  const PortWord* words;  // by index
  uint32_t word_count;
  const uint32_t* callees;  // rvas of the image's functions the port calls
  uint32_t callee_count;
  uint32_t stock;  // the compare's stock immediate
};
// FNV-1a 64 over words, each as four bytes with the highest first (gen_charmod_ports.py word_sum).
inline constexpr uint64_t kPortSumStart = 0xCBF29CE484222325ull;
constexpr uint64_t PortSum(uint64_t sum, uint32_t word) {
  for (int shift = 24; shift >= 0; shift -= 8) sum = (sum ^ ((word >> shift) & 0xFF)) * 0x100000001B3ull;
  return sum;
}
// The ports, in charmod_ports.inc's order.
const PortDef* PortDefs(size_t* n);
inline constexpr int kPort_fuma = 0, kPort_shanoa = 1, kPortTemplates = 2;
int PortTemplateIndex(const std::string& tmpl);  // -1: no ports

// A loaded template image as its ports see it.
struct PortImage {
  uint32_t img = 0;      // its base (0: no ports installed)
  bool has_imm = false;  // (the ports' compares seen)
  uint32_t imm = 0;      // the compares' immediate in the image (stock, or the value every character on it shares)
  bool has_word = false;
  bool wave_li = false;  // Fuma's wave request is the template's li r4,<wave> (else the stock load)
  int32_t wave = 0;
};
// Checks one port against a loaded image at `img` (read32: the guest word at an address); merges what it holds into
// `facts` (every port of one image must agree on the immediate and the word patch). False (and *why): the image's code
// is not the one the port was made from, so none of the template's ports may be installed.
bool CheckPort(const PortDef& d, uint32_t img, uint32_t (*read32)(uint32_t addr, void* user), void* user,
               PortImage* facts, std::string* why);

// What a port uses at a call.
struct PortParams {
  uint32_t img = 0;    // the image's base
  uint32_t value = 0;  // the weapon index the compares take
  bool wave_li = false;
  int32_t wave = 0;
};

// A player module image registered from modules.txt (a dllh / dllc line with its player slot).
struct Image {
  std::string file;   // the guest path's file name, lower case ("dllhsimon.dll")
  uint32_t base = 0;  // its player slot base; 0: it runs at any address, the SDK picks one at each load. In a copy
                      // Loaded / Unloaded give: where it is loaded
  std::string owner;  // "tmpl:<name>" / "own:<TAG>" (slots.h ClaimPlayer)
  std::string tmpl;   // the template's name ("" for an own module)
};

class Host {
 public:
  // ---- images (launch: host.cpp registers the modules.txt player lines) ----
  void Reset();
  void AddImage(const Image& im);
  // The registered image a load path names (its file name, any folder or drive, any case), else nullptr.
  const Image* ImageOfPath(const std::string& path) const;
  // A load of `im` handed out `handle`, the image at guest address `base`, `size` bytes: true when it is the image's
  // first live reference (install its answers then). Until its last reference goes, At finds it.
  bool Loaded(uint32_t handle, const Image& im, uint32_t base, uint32_t size);
  // An unload of `handle`: the number (At) of the image whose last live reference it was, else -1; *out: that image,
  // `base` where it was loaded, and *size its bytes there. A handle no player image load gave is not counted. Call it
  // before the memory is given back: another load may get the same address right after.
  int Unloaded(uint32_t handle, Image* out, uint32_t* size = nullptr);
  // The loaded image that holds guest address `addr`, as its number in this launch's list (0..), else -1.
  int At(uint32_t addr) const;
  // The template of image `number` ("": none, or an own module).
  std::string TemplateOf(int number) const;
  int Refs(const std::string& file) const;

  // ---- E-3: per ported template, its loaded image as the ports see it (img 0: no ports installed). Reset forgets them
  // with the images: a Restart in a stage unloads nothing, and its new image may lie where the old one was. ----
  PortImage Port(int tmpl) const;
  // One image per ported template: false (nothing set) while another base than f.img is there.
  bool SetPort(int tmpl, const PortImage& f);
  void DropPort(int tmpl, uint32_t img);  // when `img` is the one there

  // ---- ctrl -> run id (the player constructor binds, the destructor unbinds) ----
  // The run id of the player being constructed: the answers use it for a ctrl not bound yet (vt 144 runs inside the
  // constructor). 0: none.
  void SetPending(uint32_t run);
  void Bind(uint32_t ctrl, uint32_t run);
  void Unbind(uint32_t ctrl);
  // The run id a ctrl answers for: bound, else the pending one; false: neither (the original answer stands).
  bool RunOf(uint32_t ctrl, uint32_t* run) const;
  // The run id a ctrl is bound to (never the pending one); false: not bound. The behaviour engine's character id (F5).
  bool BoundOf(uint32_t ctrl, uint32_t* run) const;
  size_t BoundCount() const;

  // ---- per-character values a template image needs (E-3; the declarations' "host_values") ----
  using HostValues = std::map<Uuid, std::map<std::string, uint32_t, std::less<>>>;
  void SetHostValues(HostValues v);
  // The run id -> non-official character's UUID (chars.h Global().UuidOfRun); false: official or unknown.
  using UuidOfRun = bool (*)(uint32_t run, Uuid* out);
  // The value `name` of the character a ctrl answers for (bound, else the pending one: RunOf), from its declaration's
  // host_values; `fallback` when the ctrl answers for none, the run is no non-official character, or its declaration
  // has no such value.
  uint32_t HostValue(uint32_t ctrl, std::string_view name, uint32_t fallback, UuidOfRun uuid_of) const;

  // ---- guest strings the answers return (allocated once per text until Reset: the SDK's "Restart" makes new guest
  // memory, where the old addresses hold something else) ----
  using Alloc = uint32_t (*)(uint32_t bytes, void* user);
  // The guest address of `text` (NUL-terminated), allocated through `alloc` the first time; 0 when it fails.
  // `write` copies the bytes into guest memory.
  uint32_t GuestText(const std::string& text, Alloc alloc, void* user,
                     void (*write)(uint32_t guest, const std::string& text, void* user));

 private:
  mutable std::mutex mu_;
  std::vector<Image> images_;
  std::map<uint32_t, std::pair<std::string, int>> handles_;  // handle -> (image file, refs through this handle)
  std::map<std::string, int> refs_;                          // image file -> live references
  struct Live {
    int number;  // (its place in images_)
    uint32_t base, size;
  };
  std::vector<Live> live_;  // the loaded images
  std::map<uint32_t, uint32_t> bound_;                    // ctrl -> run id
  uint32_t pending_ = 0;
  std::map<std::string, uint32_t> texts_;
  HostValues values_;
  PortImage ports_[kPortTemplates];
};

Host& GlobalHost();

}  // namespace hod::chars::modules
