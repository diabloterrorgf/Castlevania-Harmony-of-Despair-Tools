// openhod: held and thrown enemies, the core (grab.h).
#include "grab.h"

#include <algorithm>
#include <cmath>
#include <initializer_list>
#include <iterator>
#include <mutex>
#include <string_view>
#include <utility>

namespace hod::grab {

std::atomic<int> g_count{0};
std::atomic<int> g_put_down{0};

// ---- which enemies
namespace {

constexpr uint32_t kDlcStandIn = 0x821E1960;   // every DLC enemy's object in the exe
// Dracula's three forms: classes of their own, made by the controller x1dr00 (0x821E1AE8), not in the class list
constexpr uint32_t kFighter = 0x821E21A0, kDemon = 0x821E22E0, kDra3 = 0x821E2478;

constexpr uint64_t States(std::initializer_list<int> n) {
  uint64_t m = 0;
  for (int i : n) m |= uint64_t{1} << i;
  return m;
}

// (clonesai_gen.inc: every class with a record that is one enemy, with its vtable and whether it is a boss. What neither
// it nor this table lists stays refused, "parts". That is the Bone Pillar (honeb): a maker without a body or a think and
// up to 15 segments, each an enemy of its own (HP, net id, hits), stacked on the floor. Every frame a segment is put
// back to its place in the stack and the maker sorts the stack anew, so one segment taken out would jump back, and the
// whole is 16 enemies and a platform to hold, own, hit and throw as one.)
const std::vector<ClassRule>& Rules() {
  static const std::vector<ClassRule> rules = [] {
    std::vector<ClassRule> r;
#define HOD_CAI_CLASS(name, factory, vtable, think, first, boss) r.push_back({vtable, name, boss ? Why::kBoss : Why::kOk});
#include "../behaviour/clonesai_gen.inc"
#undef HOD_CAI_CLASS
    r.push_back({kDlcStandIn, "dlc", Why::kOk});
    // Three classes without a record of their own (so not in the list), each one object with the base update and think:
    // the mummy (busy while its bandage is out, +62396: an object of its own its state waits for), the Medusa flyer (each
    // step from where it is; its name has it taken for the DLC's Queen Medusa: boss_open) and Menace's bomb (it steers by
    // its speed and times only; a waiting one has no body: hidden)
    r.push_back({0x821E4910, "mum", Why::kOk}), r.back().busy_at = 62396;
    r.push_back({0x821E3288, "medusa", Why::kOk}), r.back().boss_open = true;
    r.push_back({0x821E31D8, "LastBomb", Why::kOk});
    for (ClassRule& c : r) {
      const std::string_view n = c.name;
      // (its think 8230AA28 ends with its place taken from its model, its draw 8230DA48 moves the model to it)
      if (n == "ent") c.why = Why::kFixed, c.model_at = 0x13454, c.near_at = 0x13450, c.stand = 57, c.half = 24, c.own_points = true;
      if (n == "syoku") c.near_at = 0xF3D0;
      // (their own vt+0x1C puts sprites at these places after the base's: 82342A20, 822D23D8)
      if (n == "oferia") c.points_at = 62376, c.points_stride = 28, c.points_list = 260, c.points_skip = 1;
      if (n == "fu_he") c.points_at = 62660, c.points_stride = 36, c.points_list = 244;
      // Dullahan: a jointed model, moved by his think 823023F8 only. His head is a sprite of its own (its place +0xF45C) that
      // floats beside him and flies on a curve of three points (+0xF438) in one attack: all put by his think (82305A40).
      // His own vt+0x1C 82302190 asks his boxes for hits, in a hold too, and clears the body record before a grab can see
      // it: he is there once +0xF3A9 is set. His command +0xF3AC: 0 loading, 1 asleep and 2 his entrance; busy: 8 his leap (his
      // gravity is off, its wave starts where he took off), 10 his head's attack, which he waits for, 11 his death. A
      // host's choice (+0xF4F8 it came, +0xF4E4 it is read) holds a place (+0xF4E8), 82305700 puts his model there. On a PC
      // that doesn't decide for him he sleeps in 13, his wait: +0xF4BE is set at the end of his entrance on every PC
      if (n == "dula00")
        c.model_at = 0xF4C0, c.spot_at = 0xF45C, c.parts_at = 0xF438, c.parts_stride = 24, c.parts = 1, c.shown_at = 0xF3A9,
        c.intro_at = 0xF4BC, c.intro_mask = 0x0000FF00, c.state_at = 0xF3AC, c.states_intro = States({0, 1, 2}),
        c.states_busy = States({8, 10, 11}), c.choice_at = 0xF4F8,
        c.choice_to = 0xF4E8, c.choice_read = 0xF4E4, c.again = ClassRule::Again::kDullahan, c.stand = 80, c.half = 40,
        c.own_points = true;   // (his feet are 47 to 81 px under his place, 71 where most of his moves have them)
      // The Final Guard: a jointed model, moved by its think 8230EE50 only, which also asks for its hits (823106A0). Its
      // boxes never set the body record: it is there once +0xF444 is set. Its state is a function (+0xF448): its set-up,
      // its wait for a player in its room and its first step; busy: the four attacks whose trail, an object of its own, only
      // they move (82313A50), and its guard, in which nothing hurts it (82312BC8). A host's choice (+0xF3B4 it came, +0xF430 it is read) holds a place
      // (+0xF434), 82310E58 puts its model there
      if (n == "final")
        c.model_at = 0xF3E8, c.shown_at = 0xF444, c.hits_call = 0x823106A0, c.fn_at = 0xF448,
        c.fns_intro = {0x82310AE0, 0x82310BF8, 0x82310D48}, c.fns_busy = {0x82311708, 0x82311E40, 0x82312348, 0x82312740, 0x82312BC8},
        c.choice_at = 0xF3B4, c.choice_to = 0xF434, c.choice_read = 0xF430, c.again = ClassRule::Again::kFinal,
        c.room_at = 0xF3F8, c.stand = 85, c.half = 48, c.own_points = true;   // (its feet: 56 to 85 px under its place)
      // Glasya Labolas: its boxes 82322F80 go into a list its own vt+0x1C 82320930 asks for hits and clears. Busy: its beam
      // (state 6), an object of its own that burns until its extras put it out
      if (n == "grasha") c.bodied = true, c.state_at = 0xF3A4, c.states_intro = States({0}), c.states_busy = States({6});
      // The Gurkha Master: a jointed model, moved by its think 823643D8 only. Busy while its blade is out of its hand in one
      // of its two attacks (+0xF404, a byte: 823651A8, 82365880), a part with a way of its own in the world
      if (n == "troop") c.model_at = 0xF3A4, c.busy_at = 0xF404, c.busy_mask = 0xFF000000, c.near_at = 0xF3C1;
      // The three demons: a jointed model that bobs over their place, put there by their think only (8231CCE0, 8235F9F0,
      // 8234E1B0)
      if (n == "frdm" || n == "thdm" || n == "sedm") c.model_at = 0xF3A8, c.model_apart = true, c.near_at = 0xF3E9;
      // (the ice demon's shot is made half a second before it flies, where it stood then: +0xF458, 8231C830)
      if (n == "frdm") c.busy_at = 0xF458;
      if (n == "sakyu") c.busy_at = 62488;
      // (after each of the host's choices its think puts it to the host's place then: 823179E8, +0xF454, its own place)
      if (n == "frank") c.busy_at = 62480, c.choice_at = 0xF3B4, c.choice_to = 0xF454, c.choice_own = true;
      if (n == "succ") c.choice_at = 0xF3DC;   // (a place of the host's not read yet: 82359910)
      // Step 7, the bosses one kind at a time (OPENHOD_ENEMY_GRAB.md §6.1). Astarte: one object, the base update and
      // think, no fixed world places. Her extras 82260368 hold her net decode 82260908 (a host's choice and place) and
      // her charm's hold timer 82263140: they go on while she is held, so a charmed player is let go on time and a
      // choice the host made before the grab is not applied late at her old place
      if (n == "asyu") c.why = Why::kOk, c.boss_open = true, c.extras_held = true;
      // Death: one object, the base update and think, no fixed world places. His extras 822BA608 only spawn the shots
      // his states asked for (flags +0xFA60 to +0xFAA1 and six at +0xFD3D, each with its own place): they go on while he
      // is held, so a shot asked for before the grab comes at once, not after the throw. His type-10 receive 822C5AC8
      // writes a point record (+0xFC34: +16 / +24) that his think 822BA9A0 eases him to on the guests while a move
      // runs (+0xF3A8, timer +0xF3B0) and snaps him to at its end; it runs whenever a message comes, also while held.
      // His constructor 822B9DC8 points +0xFC54 at that record only with a session ([0x8291D95C]): offline that word is
      // whatever the heap held, so the record is taken by its place in him, never through the pointer
      if (n == "death") c.why = Why::kOk, c.boss_open = true, c.extras_held = true, c.net_to = 0xFC4C,
                        c.net_from = 0xFC44;
      // Brauner: one object, the base update and think. His paintings are drawn by his own draw at his arena's fixed
      // place (vt+0x24 82269628) and his falling children (class 821EA800) are objects of their own, spawned by his
      // extras 82269CC0 at places his states worked out (x within his arena's centre +- 224): none follows him. His
      // moves fly him from where he is toward a perch of his arena (8226AD30 into +0xF52C; a copy's: its home room,
      // bosscopy.cpp), so after a release or a throw out of his room he flies back to his arena by his own next move.
      // His intro (think state +0xF3A4 == 0, 8226B0B0) waits for a player in his room: refused as not active. His extras
      // hold his net decode 82270958 (guests: the host's next move, its delay, his AI point +0xF52C and the host's place
      // of him +0xF560) and go on while held, as Astarte's; in state 1 (8226B218 -> 82270530) a guest snaps him to
      // +0xF560 (then "no point", the start offset +0xF3B8 the zero point): both set so at the hold's start and end
      if (n == "brau")
        c.why = Why::kOk, c.boss_open = true, c.extras_held = true, c.net_to = 0xF560, c.net_from = 0xF3B8,
        c.intro_at = 0xF3A4, c.falls = true;
      // Puppet Master: one object; his dolls are parts of him (places kept as offsets from him). Refused until his fight
      // has started (+0xF664, set in his before pass 822AD018 once a player is in his room), in his close-up (state 4),
      // while a doll of his is in an iron maiden (7), in his defeat and his win (8, 9). His extras 822AD480 hold his net
      // decode 822AD6D8 (its record in him at +0xFBF8: +12 / +20) and the objects he asked for. He never falls (vt+0x74
      // does nothing), 84 px over his floor in Chapter 2. A flight to a maiden (5) starts again where he is let go
      if (n == "puppet")
        c.why = Why::kOk, c.boss_open = true, c.extras_held = true, c.intro_at = 0xF664, c.intro_mask = 0xFF000000,
        c.state_at = 0xF3A8, c.states_intro = States({4}), c.states_busy = States({7, 8, 9}), c.net_to = 0xFC0C,
        c.net_from = 0xFC04, c.stand = 84, c.half = 16, c.flies_back = true;
      // Gergoth: a model whose place follows his (823CEF60, in his extras and his draw). Refused until his fall is done
      // (+0xF3C1; a copy that breaks no floor starts with it): before, his HP stop at half and he stomps for his tower's
      // floors, so out of it he could not be beaten. Busy: the attacks with an orb, a beam or drawn-in sparks (6, 7, 8,
      // 10), his death, stomp and fall (11 to 13). His extras 8228F3B8 also decide his next move: off while held
      if (n == "fafni")
        c.why = Why::kOk, c.boss_open = true, c.intro_at = 0xF3C0, c.intro_mask = 0x00FF0000, c.state_at = 0xF3A4,
        c.states_busy = States({6, 7, 8, 10, 11, 12, 13}), c.shown_at = 0xF41C, c.net_to = 65892, c.net_from = 65884,
        c.net_to2 = 65936, c.net_from2 = 65928, c.stand = 70, c.half = 48, c.own_points = true, c.keep = true,
        c.model_at = 0xF418;
      // Menace: a model as Gergoth's (translated in his think 8229F598). His own think asks for the players' hits (the
      // lists +0xF448, then +0xF438), so our step does. Busy: his leaps (10, 11, 18, 19: his gravity is off and they end
      // at the height they began) and his death (22); 12 and 13 are his intro. His extras 8229EBA8 pick his target and
      // throw dust: off while held, but for his net decode 822AAA68. His feet points are his model's (822A6688, each
      // think: 386 to 498 px under his place as he moves; 409 where most of his moves begin)
      if (n == "last")
        c.why = Why::kOk, c.boss_open = true, c.state_at = 0xF3A4, c.states_intro = States({12, 13}),
        c.states_busy = States({10, 11, 18, 19, 22}), c.ground_at = 285, c.shown_at = 0xF424, c.hits_at = 62536,
        c.hits_then_at = 62520, c.held_call = 0x822AAA68, c.net_to = 62492, c.net_from = 62512, c.stand = 409,
        c.half = 48, c.own_points = true, c.keep = true, c.model_at = 0xF3F8;
      // Dracula: the placed object only makes his forms and takes their place each frame (8225DAE8)
      if (n == "x1dr00") c.why = Why::kParts, c.boss_open = true, c.shell = true;
    }
    // His first form warps between five points 73 px over his floor (states 1 to 3; his body shows at alpha 255, as
    // his boxes 82273288 have it), so he is back at one by himself. His extras 82272A10 only make the shots he asked for
    ClassRule f;
    f.vtable = kFighter, f.name = "x1dr00 1", f.why = Why::kOk, f.boss_open = true, f.extras_held = true;
    f.state_at = 0xF3A4, f.states_intro = States({8}), f.states_busy = States({7});
    f.shown_at = 0xF3F0, f.shown_min = 255, f.shown_half = true, f.stand = 73, f.half = 16, f.keep = true;
    r.push_back(f);
    // The second walks and leaps with the game's gravity. Busy: his vacuum and beam (5, an object of its own that burns
    // on) and his change (7). His extras 8227AB30 decide his next move: off while held
    f = ClassRule{};
    f.vtable = kDemon, f.name = "x1dr01", f.why = Why::kOk, f.boss_open = true, f.state_at = 0xF3A4;
    f.states_busy = States({5, 7}), f.shown_at = 0xF3C4, f.stand = 70, f.half = 48, f.own_points = true, f.keep = true;
    f.net_to = 62560, f.net_from = 62552, f.net_to2 = 62588, f.net_from2 = 62580, f.net_here = true;
    r.push_back(f);
    // The third hovers; his three hands have places of their own in the world (+0xF3BC, 40 bytes each: home, now, target), and
    // an aura follows him (8228D320). Busy: all that ends in an object of its own or walks to his room's middle first
    // (3, 6 to 10) and his death (12); 0 is his intro
    f = ClassRule{};
    f.vtable = kDra3, f.name = "DRA3", f.why = Why::kOk, f.boss_open = true, f.state_at = 0xF3A4;
    f.states_intro = States({0}), f.states_busy = States({3, 6, 7, 8, 9, 10, 12}), f.shown_at = 0xF664;
    f.held_call = 0x8228D320, f.parts_at = 0xF3BC, f.parts_stride = 40, f.parts = 3, f.stand = 70, f.half = 24;
    f.net_to = 63364, f.net_from = 63356, f.net_to2 = 63392, f.net_from2 = 63384, f.net_here = true;
    r.push_back(f);
    return r;
  }();
  return rules;
}

}  // namespace

const ClassRule* RuleOf(uint32_t vtable) {
  for (const ClassRule& c : Rules())
    if (c.vtable == vtable) return &c;
  return nullptr;
}
size_t RuleCount() { return Rules().size(); }

// The DLC bosses (step 7; read in their modules 2026-12-24). While one is held its stand-in runs neither the module's
// think (vt+28) nor its extras (vt+24), so its state, timers and speed stand still; vt+20 (what other PCs sent) goes on.
// Every other DLC enemy: the stand-in's row, as it is
const ClassRule* DlcRuleOf(uint32_t vt20, uint32_t vt24, uint32_t vt332) {
  struct Dlc {
    uint16_t vt20, vt24, vt332;
    ClassRule rule;
  };
  static const std::vector<Dlc> rules = [] {
    std::vector<Dlc> r;
    const auto add = [&](uint16_t a, uint16_t b, uint16_t c, const char* name, Why why) -> ClassRule& {
      r.push_back({a, b, c, {}});
      ClassRule& n = r.back().rule;
      n.vtable = kDlcStandIn, n.name = name, n.why = why, n.boss_open = true, n.dlc = true, n.keep = true;
      return n;
    };
    // Ryukotsuki: state +17600. 0 waits for a player in his room; 3 and 7 are his bursts (his body in pieces, he comes
    // back at his start point), 11 and 12 his death. His start point (+17704 / +17708) is also the height his hops end
    // at, and his vanishing takes him to one of eight fixed x of his room at the height he is: kHome
    ClassRule& ryu = add(0x1ED0, 0x1FA0, 0x1678, "DLL_Ryukotsu", Why::kOk);
    ryu.state_at = 17600, ryu.states_intro = States({0}), ryu.states_busy = States({3, 7, 11, 12});
    ryu.after = ClassRule::After::kHome;
    // Legion: floats where it is; its pieces are places from its own. Not before its fight has begun (+17625). Busy: its
    // lasers (attacks 1 to 3 while +18008 is set), objects of their own whose end the attack waits for
    ClassRule& leg = add(0x00D0, 0x22C0, 0x18C0, "DLL_Region", Why::kOk);
    leg.intro_at = 17624, leg.intro_mask = 0x00FF0000, leg.state_at = 17760, leg.states_busy = States({1, 2, 3});
    leg.on_at = 18008, leg.stand = 80, leg.half = 48;
    // Beelzebub hangs where he is placed: nothing in his module moves him, and his flies keep to the room he measured
    // there. Fixed, so only when the author allows it. +17616: his fight has begun; 3 is his death
    ClassRule& beel = add(0x1F78, 0x2530, 0x1898, "DLL_PsBeel", Why::kFixed);
    beel.intro_at = 17616, beel.intro_mask = 0xFF000000, beel.state_at = 17604, beel.states_busy = States({3});
    beel.stand = 64, beel.half = 48;
    // R. The Count: +17624 is 0 until he has risen, then 1, 2 in his true form; state +17604, 11 his death. All his
    // moves go by the room he measured when his fight began (its floor +17736, sides +17740 / +17744, columns +17748):
    // each hop, leap and charge ends at that floor's height. Measured anew where he is put down: kRoom. Busy while a
    // charge has his gravity off
    ClassRule& count = add(0x1E40, 0x2268, 0x1830, "DLL_FcDracula", Why::kOk);
    count.intro_at = 17624, count.state_at = 17604, count.states_busy = States({11}), count.ground_at = 285;
    count.after = ClassRule::After::kRoom;
    // His pet: an object without a body or a think that starts the boss music when a player is in the room
    ClassRule& pet = add(0x1540, 0x1558, 0x1540, "DLL_FcDraPet", Why::kParts);
    pet.shell = true;
    // Queen Medusa: 0 waits for a player near her, 3 is her death. Her pause (4) ends at a point she kept when it began
    ClassRule& med = add(0x1700, 0x1700, 0x1EA8, "DLL_FCmedusa", Why::kOk);
    med.state_at = 17600, med.states_intro = States({0}), med.states_busy = States({3});
    med.places_at = 17704, med.places = 2, med.ease_at = 17728, med.queue_at = 17684;
    return r;
  }();
  for (const Dlc& d : rules)
    if (d.vt20 == (vt20 & 0xFFFF) && d.vt24 == (vt24 & 0xFFFF) && d.vt332 == (vt332 & 0xFFFF)) return &d.rule;
  return nullptr;
}

Why Check(const EnemyFacts& f, bool allow_fixed) {
  const ClassRule* c = f.rule ? f.rule : RuleOf(f.vtable);
  if (f.boss && !(c && c->boss_open)) return Why::kBoss;
  if (!c) return Why::kParts;
  if (c->why != Why::kOk && c->why != Why::kFixed) return c->why;   // (not yet: no switch opens it, step 7)
  if (f.allow == Allow::kNo) return Why::kNotAllowed;
  if (c->why == Why::kFixed && !allow_fixed && f.allow != Allow::kYes) return Why::kFixed;
  if (f.dying) return Why::kDying;
  if (!f.started || f.intro) return Why::kInactive;
  if (f.stoned) return Why::kStoned;
  if (!f.body) return Why::kHidden;
  if (f.busy) return Why::kBusy;
  return Why::kOk;
}

const char* WhyText(Why w) {
  switch (w) {
    case Why::kOk: return "ok";
    case Why::kNoStage: return "no stage";
    case Why::kOnline: return "not all players can";
    case Why::kNoPlayer: return "no player";
    case Why::kNotEnemy: return "not an enemy";
    case Why::kBoss: return "boss";
    case Why::kParts: return "parts";
    case Why::kFixed: return "fixed";
    case Why::kDying: return "dying";
    case Why::kHidden: return "hidden";
    case Why::kStoned: return "stoned";
    case Why::kInactive: return "not active";
    case Why::kHeld: return "held";
    case Why::kBusy: return "busy";
    case Why::kHandsFull: return "hands full";
    case Why::kNotHeld: return "nothing held";
    case Why::kBadArgs: return "bad arguments";
    case Why::kNotAllowed: return "not allowed";
  }
  return "?";
}
const char* AllowText(Allow a) { return a == Allow::kYes ? "yes" : a == Allow::kNo ? "no" : "default"; }
const char* EndText(End e) {
  static const char* const kText[] = {"released", "landed",     "wall",  "hit",       "time",    "hurt", "player_died",
                                      "enemy_died", "taken", "stage_end", "mod_off", "left"};
  const size_t i = static_cast<size_t>(e);
  return i < std::size(kText) ? kText[i] : "?";
}

const char* SurfaceText(Surface s) { return s == Surface::kFloor ? "floor" : s == Surface::kWall ? "wall" : "ceiling"; }

// ---- the mover
void Flight::Touch(Surface s) {
  for (int i = 0; i < ntouched; i++)
    if (touched[i] == s) return;
  touched[ntouched++] = s;   // (three kinds, each once)
}

namespace {

int Px(float v) { return static_cast<int>(std::floor(v)); }

// How far up the feet must go to stand on what they are in: the deepest of the feet points at most `most` px deep. A
// deeper one is not a floor met from above (the side of a block, a one-way floor flown through from below).
int FloorLift(const Body& b, float x, float y, float most, Probe& p) {
  int lift = 0;
  for (int i = 0; i < b.nfeet; i++) {
    const int d = -p.Floor(Px(x + b.feet[i].x), Px(y + b.feet[i].y) + 1);
    if (d > 0 && static_cast<float>(d) <= most) lift = std::max(lift, d);
  }
  return lift;
}
int CeilingPush(const Body& b, float x, float y, Probe& p) {
  int push = 0;
  for (int i = 0; i < b.nhead; i++) push = std::max(push, p.Ceiling(Px(x + b.head[i].x), Px(y + b.head[i].y) - 1));
  return push;
}
// The furthest push-out of the wall points on one side (right: <= 0)
int WallPush(const Body& b, float x, float y, bool right, Probe& p) {
  int push = 0;
  for (int i = 0; i < b.nwall; i++) {
    const int py = Px(y + b.wall[i].y);
    if (right) push = std::min(push, p.WallRight(Px(x + b.wall[i].x), py));
    else push = std::max(push, p.WallLeft(Px(x - b.wall[i].x), py));
  }
  return push;
}

}  // namespace

float Body::HalfWidth() const {
  float w = 0;
  for (int i = 0; i < nwall; i++) w = std::max(w, wall[i].x);
  return w;
}
float Body::Top() const { return nhead ? head[0].y : 0; }
float Body::Feet() const {
  float y = nfeet ? feet[0].y : 0;
  for (int i = 1; i < nfeet; i++) y = std::max(y, feet[i].y);
  return y;
}

Body BodyOfRect(int l, int t, int r, int b) {
  Body o;
  const float feet = static_cast<float>(b - 1), half = static_cast<float>(std::max(-l, r));
  o.nfeet = 3, o.feet = {{{0, feet}, {static_cast<float>(l), feet}, {static_cast<float>(r), feet}}};
  o.nhead = 1, o.head[0] = {0, static_cast<float>(t + 1)};
  // (4 px off both ends, at most 16 px apart: no tile fits between two; a very tall one gets the widest gap that fills)
  const float top = static_cast<float>(t + 4), low = std::max(top, static_cast<float>(b - 4));
  o.nwall = std::clamp(static_cast<int>(std::ceil((low - top) / 16)) + 1, 1, static_cast<int>(o.wall.size()));
  for (int i = 0; i < o.nwall; i++)
    o.wall[i] = {half, o.nwall == 1 ? top : low - (low - top) * static_cast<float>(i) / static_cast<float>(o.nwall - 1)};
  return o;
}

bool AboveFloor(const Body& b, float x, float y, float h, Probe& p) {
  if (h <= 0) return true;
  // (below the stage's last row everything is solid: no floor. 8 px: less than any floor is thick)
  for (float at = y + b.Feet(); at < h - 3; at += 8)
    if (p.Floor(Px(x), Px(at)) < 0) return true;
  return false;
}
bool StandRow(float x, float y, float h, Probe& p, int* row) {
  for (float at = y; at < h - 3; at += 8)
    if (const int up = p.Floor(Px(x), Px(at)); up < 0) return *row = Px(at) + up, true;
  return false;
}
bool RoomAt(float x, float y, float w, float h, Probe& p, Room* out) {
  constexpr int kCell = 16;
  Room r;
  if (!StandRow(x, y, h, p, &r.floor)) return false;
  for (int at = r.floor - kCell; at > 0 && !r.top; at -= kCell)
    if (const int down = p.Ceiling(Px(x), at); down > 0) r.top = at + down;
  // (free at his feet and his middle, and ground under them: never a pit or another height)
  const auto open = [&](int cx) {
    if (cx < 0 || static_cast<float>(cx) >= w || p.Floor(cx, r.floor + kCell / 2) >= 0) return false;
    for (int at : {r.floor - 7, r.floor - 24})
      if (p.WallLeft(cx, at) != 0 || p.WallRight(cx, at) != 0) return false;
    return true;
  };
  const int cell = Px(x) & ~(kCell - 1), mid = kCell / 2;
  r.left = r.right = cell;
  while (open(r.left - kCell + mid)) r.left -= kCell;   // (open: false at the level's ends)
  while (open(r.right + kCell + mid)) r.right += kCell;
  r.right += kCell - 1;
  *out = r;
  return true;
}

bool BodyFree(const Body& b, float x, float y, Probe& p) {
  for (int i = 0; i < b.nfeet; i++) {   // (2 px: where a standing enemy's feet points are)
    const int fx = Px(x + b.feet[i].x), fy = Px(y + b.feet[i].y) + 1;
    // (solid only, as the ceiling question has it: a one-way floor or a slope holds nobody inside it)
    if (p.Floor(fx, fy) < -2 && p.Ceiling(fx, fy) > 0) return false;
  }
  if (CeilingPush(b, x, y, p) > 2) return false;
  return !WallPush(b, x, y, false, p) && !WallPush(b, x, y, true, p);
}

Fly Move(Flight& f, const Body& b, float w, float h, float dt, Probe& p) {
  dt = std::isfinite(dt) ? std::clamp(dt, 0.0f, kMaxFrame) : 0.0f;
  f.time_left -= dt;
  f.ntouched = 0;
  f.vy = std::clamp(f.vy + kGravity * f.gravity * dt, -kMaxSpeed, kMaxSpeed);
  const float far_px = std::max(std::fabs(f.vx), std::fabs(f.vy)) * dt;
  const int n = std::max(1, static_cast<int>(std::ceil(far_px / kMaxStep)));
  const float half = b.HalfWidth();
  for (int i = 0; i < n; i++) {
    const float sx = f.vx * dt / n, sy = f.vy * dt / n;
    float x = f.x + sx, y = f.y + sy;
    bool wall = false;
    if (w > 0 && sx < 0 && x - half < 0) x = std::min(f.x, half), wall = true;
    if (w > 0 && sx > 0 && x + half > w - 1) x = std::max(f.x, w - 1 - half), wall = true;
    if (h > 0 && sy < 0 && y + b.Top() < 0) y = f.y, f.vy = 0, f.Touch(Surface::kCeiling);   // (the stage's top: along it)
    // the floor before the walls: going up a slope, the points near the feet are lifted out of it first
    const int lift = FloorLift(b, x, y, std::fabs(sx) + sy + 2, p);
    y -= static_cast<float>(lift);
    if (f.vy < 0) {
      if (const int c = CeilingPush(b, x, y, p)) {
        y = c <= kMaxStep + 1 ? y + static_cast<float>(c) : f.y;
        f.vy = 0;
        f.Touch(Surface::kCeiling);
      }
    }
    if (sx != 0) {
      const int push = WallPush(b, x, y, sx > 0, p);
      if (push) {   // flush with the wall when it was met now, else back
        x = std::fabs(static_cast<float>(push)) <= std::fabs(sx) + 1 ? x + static_cast<float>(push) : f.x;
        wall = true;
      }
    }
    if (BodyFree(b, x, y, p)) f.x = x, f.y = y;
    else if (!wall) wall = sx != 0;   // (a corner no point asked about: it stays where it was)
    if (lift && f.vy > 0) {
      f.vy = 0;
      // (below the stage's last row everything is solid: no floor to live on)
      float feet = 0;
      for (int k = 0; k < b.nfeet; k++) feet = std::max(feet, b.feet[k].y);
      if (h > 0 && f.y + feet >= h - 3) return Fly::kPit;
      f.Touch(Surface::kFloor);
      return Fly::kLanded;
    }
    if (wall) {
      f.Touch(Surface::kWall);
      if (f.bounce > 0 && !f.bounced) {
        f.bounced = true;
        f.vx = -f.vx * f.bounce;
        continue;
      }
      return Fly::kWall;
    }
  }
  if (h > 0 && f.y + b.Top() > h) return Fly::kPit;
  return f.time_left <= 0 ? Fly::kTime : Fly::kFlying;
}

bool StopOnHit(Flight& f) {
  if (f.bounce <= 0 || f.bounced) return true;
  f.bounced = true;
  f.vx = -f.vx * f.bounce;
  return false;
}

// ---- the table
namespace {

struct StrikeRow {
  uint32_t source = 0, serial = 0, enemy = 0, player = 0;
  bool thing = false;      // `enemy` is no enemy (Entry::thing)
  bool own = false;        // a moment's: hurts its own enemy, once
  bool done = false;       // (own) it has: HitTaken
  bool hurts = true;       // (flight) target_damage is not 0
  bool stops = false;      // (flight) !through
  float hit_damage = 0;    // (flight) to the thrown enemy, for each one hit
};
struct HitRow {
  uint32_t serial = 0, target = 0;   // (with the serial of the throw: gone with its last strike and entry)
};
struct Table {
  std::mutex mu;
  std::vector<Entry> entries;
  std::vector<StrikeRow> strikes;
  std::vector<HitRow> hits;
  std::vector<Event> events;
  bool net = false;
  std::vector<NetEvent> news;
  struct Put {
    uint32_t enemy = 0, obj = 0;
    bool fresh = true;   // (TakePutDown)
    bool has_home = false;
    Point home;
  };
  std::vector<Put> put_down;
  uint32_t next = 1;
};
Table& T() {
  static Table* t = new Table();   // never destroyed: a game worker may still call in at exit
  return *t;
}
std::atomic<int> g_strikes{0};

std::atomic<bool> g_said{false};

void Say(Table& t, Event e) {
  if (t.events.size() >= kMaxEvents) t.events.erase(t.events.begin());
  t.events.push_back(e);
  g_said.store(true, std::memory_order_release);
}
Event Of(Event::Kind kind, const Entry& e) {
  Event g;
  g.kind = kind, g.player = e.player, g.enemy = e.enemy, g.serial = e.serial, g.remote = e.remote, g.thing = e.thing;
  return g;
}
void Tell(Table& t, NetEvent::Kind kind, const Entry& e, Surface s = Surface::kFloor, End why = End::kReleased) {
  if (!t.net || e.remote) return;
  NetEvent n;
  n.kind = kind, n.entry = e, n.surface = s, n.why = why;
  n.x = e.free ? e.flight.x : e.free_x, n.y = e.free ? e.flight.y : e.free_y;
  t.news.push_back(n);
}
void SayGrabbed(Table& t, const Entry& e) {
  Event g = Of(Event::Kind::kGrabbed, e);
  g.damage = e.remote ? 0 : e.hold.grab_damage;
  Say(t, g);
}
Entry* Find(Table& t, uint32_t serial) {
  for (Entry& e : t.entries)
    if (e.serial == serial) return &e;
  return nullptr;
}
void Counted(Table& t) {
  g_count.store(static_cast<int>(t.entries.size()), std::memory_order_release);
  g_strikes.store(static_cast<int>(t.strikes.size()), std::memory_order_release);
  std::erase_if(t.hits, [&](const HitRow& h) {
    return std::none_of(t.entries.begin(), t.entries.end(), [&](const Entry& e) { return e.serial == h.serial; }) &&
           std::none_of(t.strikes.begin(), t.strikes.end(), [&](const StrikeRow& s) { return s.serial == h.serial; });
  });
}
Entry* HeldBy(Table& t, uint32_t player) {
  for (Entry& e : t.entries)
    if (e.player == player && e.state == State::kHeld) return &e;
  return nullptr;
}
bool In(float v, float lo, float hi) { return std::isfinite(v) && v >= lo && v <= hi; }
bool Damage(float v) { return In(v, 0, 1e6f); }

}  // namespace

bool Valid(const HoldArgs& a) {
  return In(a.x, -512, 512) && In(a.y, -512, 512) && In(a.time, 0.01f, kMaxHoldTime) && Damage(a.grab_damage);
}
bool Valid(const ThrowArgs& a) {
  return In(a.vx, -kMaxSpeed, kMaxSpeed) && In(a.vy, -kMaxSpeed, kMaxSpeed) && In(a.gravity, 0, 4) &&
         In(a.time, 0.01f, kMaxThrowTime) && In(a.bounce, 0, 1) && Damage(a.throw_damage) && Damage(a.hit_damage) && Damage(a.target_damage) &&
         std::all_of(a.land_damage.begin(), a.land_damage.end(), Damage);
}

Why Hold(Entry e, uint32_t* serial) {
  if (!Valid(e.hold) || !e.enemy || !e.obj || !e.player) return Why::kBadArgs;
  Table& t = T();
  std::lock_guard<std::mutex> lock(t.mu);
  for (const Entry& o : t.entries)
    if (o.enemy == e.enemy || o.obj == e.obj) return Why::kHeld;
  if (!e.remote && HeldBy(t, e.player)) return Why::kHandsFull;   // (a copy: its own PC knows)
  if (e.thing) {   // (a thing can't be ridden, and has no HP)
    if (e.hold.mode != Mode::kCarry) return Why::kBadArgs;
    e.hold.grab_damage = 0;
  }
  e.serial = t.next++;
  if (!t.next) t.next = 1;
  e.state = State::kHeld;
  e.landed = e.stop = e.queued = false;
  e.time_left = e.hold.time;
  e.free = true;   // (where it stands by itself)
  e.free_x = e.flight.x, e.free_y = e.flight.y;
  t.entries.push_back(e);
  if (serial) *serial = e.serial;
  if (!e.pending) SayGrabbed(t, e);
  Counted(t);
  return Why::kOk;
}

Why Offset(uint32_t player, float x, float y) {
  Table& t = T();
  std::lock_guard<std::mutex> lock(t.mu);
  Entry* e = HeldBy(t, player);
  if (!e) return Why::kNotHeld;
  HoldArgs a = e->hold;
  a.mode = Mode::kCarry, a.x = x, a.y = y;
  if (!Valid(a)) return Why::kBadArgs;
  e->hold = a;
  return Why::kOk;
}

namespace {
void Start(Table& t, Entry& e) {
  e.state = State::kThrown;
  const ThrowArgs& a = e.thrown;
  Flight f;
  f.x = e.free ? e.flight.x : e.free_x;
  f.y = e.free ? e.flight.y : e.free_y;
  f.vx = a.vx, f.vy = a.vy, f.gravity = a.gravity, f.time_left = a.time, f.bounce = a.bounce;
  e.flight = f;
  e.free = true;
  Event g = Of(Event::Kind::kThrown, e);
  g.damage = a.throw_damage;
  Say(t, g);
  Tell(t, NetEvent::Kind::kFlight, e);
}
}  // namespace

Why Throw(uint32_t player, const ThrowArgs& a) {
  if (!Valid(a)) return Why::kBadArgs;
  Table& t = T();
  std::lock_guard<std::mutex> lock(t.mu);
  Entry* e = HeldBy(t, player);
  if (!e) return Why::kNotHeld;
  e->thrown = a;
  if (e->thing) {   // (the first thing it hits breaks it)
    ThrowArgs& f = e->thrown;
    f.through = false, f.bounce = 0, f.throw_damage = f.hit_damage = 0, f.land_damage = {};
  }
  if (e->pending) e->queued = true;   // (Confirm starts it)
  else Start(t, *e);
  return Why::kOk;
}

bool OfPlayer(uint32_t player, Entry* out) {
  Table& t = T();
  std::lock_guard<std::mutex> lock(t.mu);
  const Entry* e = HeldBy(t, player);
  if (!e)
    for (const Entry& o : t.entries)
      if (o.player == player) e = &o;   // (in the order they were grabbed)
  if (e && out) *out = *e;
  return e != nullptr;
}

std::vector<Entry> All() {
  Table& t = T();
  std::lock_guard<std::mutex> lock(t.mu);
  return t.entries;
}

bool Copy(uint32_t enemy, uint32_t obj, Entry* out) {
  Table& t = T();
  std::lock_guard<std::mutex> lock(t.mu);
  for (const Entry& e : t.entries)
    if (e.enemy == enemy && e.obj == obj) {
      if (out) *out = e;
      return true;
    }
  return false;
}

bool Has(uint32_t enemy) {
  Table& t = T();
  std::lock_guard<std::mutex> lock(t.mu);
  return std::any_of(t.entries.begin(), t.entries.end(), [&](const Entry& e) { return e.enemy == enemy; });
}

bool Commit(const Entry& n) {
  Table& t = T();
  std::lock_guard<std::mutex> lock(t.mu);
  Entry* e = Find(t, n.serial);
  if (!e) return false;
  const bool landed = e->landed, stop = e->stop;   // (another worker may have set them since the Copy)
  *e = n;
  e->landed = landed, e->stop = stop;
  return true;
}

void Land(uint32_t serial, const Flight& f) {
  if (!f.ntouched) return;
  Table& t = T();
  std::lock_guard<std::mutex> lock(t.mu);
  Entry* e = Find(t, serial);
  if (!e || e->landed || e->remote || e->state != State::kThrown) return;   // (a copy: LandCopy)
  const std::array<float, 3>& amount = e->thrown.land_damage;
  const bool any = std::any_of(amount.begin(), amount.end(), [](float v) { return v > 0; });
  for (int i = 0; i < f.ntouched; i++) {
    const float v = amount[static_cast<size_t>(f.touched[i])];
    if (any && v <= 0) continue;
    e->landed = true;
    Event g = Of(Event::Kind::kLand, *e);
    g.surface = f.touched[i], g.damage = v;
    Say(t, g);
    Tell(t, NetEvent::Kind::kLand, *e, g.surface);
    return;
  }
}

bool TakeStop(uint32_t serial) {
  Table& t = T();
  std::lock_guard<std::mutex> lock(t.mu);
  Entry* e = Find(t, serial);
  return e && std::exchange(e->stop, false);
}

bool Remove(uint32_t serial, End why) {
  Table& t = T();
  std::lock_guard<std::mutex> lock(t.mu);
  const auto it = std::find_if(t.entries.begin(), t.entries.end(), [&](const Entry& e) { return e.serial == serial; });
  if (it == t.entries.end()) return false;
  Event g = Of(Event::Kind::kEnd, *it);
  g.why = why;
  Say(t, g);   // (a grab that never counted too: its script holds it)
  Tell(t, NetEvent::Kind::kEnd, *it, Surface::kFloor, why);
  t.entries.erase(it);
  Counted(t);
  return true;
}

void Clear() {
  Table& t = T();
  std::lock_guard<std::mutex> lock(t.mu);
  t.entries.clear(), t.strikes.clear(), t.hits.clear(), t.events.clear(), t.news.clear();
  t.put_down.clear(), g_put_down.store(0, std::memory_order_release);
  g_said.store(false, std::memory_order_release);
  Counted(t);
}

void PutDown(uint32_t enemy, uint32_t obj) {
  Table& t = T();
  std::lock_guard<std::mutex> lock(t.mu);
  Table::Put put{enemy, obj};
  for (const Table::Put& p : t.put_down)
    if (p.enemy == enemy && p.obj == obj) put.has_home = p.has_home, put.home = p.home;
  std::erase_if(t.put_down, [&](const Table::Put& p) { return p.enemy == enemy && p.obj == obj; });
  t.put_down.push_back(put);
  g_put_down.store(static_cast<int>(t.put_down.size()), std::memory_order_release);
}
bool WasPutDown(uint32_t enemy, uint32_t obj) {
  Table& t = T();
  std::lock_guard<std::mutex> lock(t.mu);
  return std::any_of(t.put_down.begin(), t.put_down.end(),
                     [&](const Table::Put& p) { return p.enemy == enemy && p.obj == obj; });
}
bool TakePutDown(uint32_t enemy, uint32_t obj) {
  Table& t = T();
  std::lock_guard<std::mutex> lock(t.mu);
  for (Table::Put& p : t.put_down)
    if (p.enemy == enemy && p.obj == obj) return std::exchange(p.fresh, false);
  return false;
}
void DropPutDown(uint32_t enemy, uint32_t obj) {
  Table& t = T();
  std::lock_guard<std::mutex> lock(t.mu);
  std::erase_if(t.put_down, [&](const Table::Put& p) { return p.enemy == enemy && p.obj == obj; });
  g_put_down.store(static_cast<int>(t.put_down.size()), std::memory_order_release);
}
bool HomeOf(uint32_t enemy, uint32_t obj, Point* out) {
  Table& t = T();
  std::lock_guard<std::mutex> lock(t.mu);
  for (const Table::Put& p : t.put_down)
    if (p.enemy == enemy && p.obj == obj && p.has_home) return *out = p.home, true;
  return false;
}
void SetHome(uint32_t enemy, uint32_t obj, Point home) {
  Table& t = T();
  std::lock_guard<std::mutex> lock(t.mu);
  for (Table::Put& p : t.put_down)
    if (p.enemy == enemy && p.obj == obj) p.has_home = true, p.home = home;
}
void KeepPutDown(bool (*lives)(uint32_t enemy, uint32_t obj)) {
  Table& t = T();
  std::lock_guard<std::mutex> lock(t.mu);
  std::erase_if(t.put_down, [&](const Table::Put& p) { return !lives(p.enemy, p.obj); });
  g_put_down.store(static_cast<int>(t.put_down.size()), std::memory_order_release);
}

bool Breaks(const Entry& e, End why) { return why == End::kEnemyDied || (!e.pending && why != End::kTaken); }

Body ThingBody(float w, float h) {
  const int half = std::clamp(static_cast<int>(w / 2), 4, 12), high = std::clamp(static_cast<int>(h), 8, 32);
  return BodyOfRect(-half, -high, half, 1);
}

Point CarryPoint(const HoldArgs& a, float feet_x, float feet_y, bool left) {
  return {feet_x + (left ? -a.x : a.x), feet_y + a.y};
}

bool PlayerHit(Entry* e, bool lock_now) {
  const bool rose = lock_now && !e->hit_lock;
  e->hit_lock = lock_now;
  return rose && !e->hold.keep_on_hurt && e->state == State::kHeld;
}

bool Said() { return g_said.load(std::memory_order_acquire); }
std::vector<Event> TakeEvents() {
  Table& t = T();
  std::lock_guard<std::mutex> lock(t.mu);
  std::vector<Event> out;
  out.swap(t.events);
  g_said.store(false, std::memory_order_release);
  return out;
}

// ---- online
bool Confirm(uint32_t serial) {
  Table& t = T();
  std::lock_guard<std::mutex> lock(t.mu);
  Entry* e = Find(t, serial);
  if (!e || !std::exchange(e->pending, false)) return false;
  SayGrabbed(t, *e);
  if (std::exchange(e->queued, false)) Start(t, *e);
  return true;
}
void NetNews(bool on) {
  Table& t = T();
  std::lock_guard<std::mutex> lock(t.mu);
  t.net = on, t.news.clear();
}
std::vector<NetEvent> TakeNetEvents() {
  Table& t = T();
  std::lock_guard<std::mutex> lock(t.mu);
  return std::exchange(t.news, {});
}
void Turned(const Entry& e) {
  Table& t = T();
  std::lock_guard<std::mutex> lock(t.mu);
  Tell(t, NetEvent::Kind::kFlight, e);
}
bool OfSerial(uint32_t serial, Entry* out) {
  Table& t = T();
  std::lock_guard<std::mutex> lock(t.mu);
  const Entry* e = Find(t, serial);
  if (e && out) *out = *e;
  return e != nullptr;
}
namespace {
template <class F>
bool WithCopy(uint32_t serial, F&& f) {
  Table& t = T();
  std::lock_guard<std::mutex> lock(t.mu);
  Entry* e = Find(t, serial);
  if (!e || !e->remote) return false;
  f(t, *e);
  return true;
}
}  // namespace
bool MoveCopy(uint32_t serial, const HoldArgs& a) {
  return Valid(a) && WithCopy(serial, [&](Table&, Entry& e) { e.hold = a, e.hold.grab_damage = 0, e.time_left = a.time; });
}
bool ThrowCopy(uint32_t serial, const Flight& f, bool through) {
  return WithCopy(serial, [&](Table& t, Entry& e) {
    const bool first = e.state != State::kThrown;
    e.state = State::kThrown, e.flight = f, e.free = true, e.queued = false;
    e.thrown = ThrowArgs{}, e.thrown.through = through;
    e.time_left = f.time_left;
    if (first) Say(t, Of(Event::Kind::kThrown, e));
  });
}
bool LandCopy(uint32_t serial, Surface s) {
  return WithCopy(serial, [&](Table& t, Entry& e) {
    if (std::exchange(e.landed, true)) return;
    Event g = Of(Event::Kind::kLand, e);
    g.surface = s;
    Say(t, g);
  });
}
bool PutCopy(uint32_t serial, float x, float y) {
  return WithCopy(serial, [&](Table&, Entry& e) { e.flight.x = x, e.flight.y = y, e.free = true; });
}

// ---- the hits of a grab
namespace {
bool Note(const StrikeRow& n) {
  if (!n.source || !n.serial) return false;
  Table& t = T();
  std::lock_guard<std::mutex> lock(t.mu);
  std::erase_if(t.strikes, [&](const StrikeRow& s) { return s.source == n.source; });
  t.strikes.push_back(n);
  Counted(t);
  return true;
}
// The throw of s met target: counted, told, and the end of a flight that stops at an enemy
void Contact(Table& t, const StrikeRow& s, uint32_t target) {
  t.hits.push_back({s.serial, target});
  Event g;
  g.kind = Event::Kind::kThrowHit, g.player = s.player, g.enemy = s.enemy, g.serial = s.serial;
  g.target = target, g.damage = s.hit_damage, g.thing = s.thing;
  Say(t, g);
  if (Entry* e = s.stops ? Find(t, s.serial) : nullptr) e->stop = true;
}
}  // namespace

bool NoteFlight(uint32_t source, const Entry& e) {
  if (e.state != State::kThrown || e.remote) return false;   // (a copy hurts nobody)
  StrikeRow s;
  s.source = source, s.serial = e.serial, s.enemy = e.enemy, s.player = e.player, s.thing = e.thing;
  s.hurts = e.thrown.target_damage > 0, s.stops = !e.thrown.through, s.hit_damage = e.thrown.hit_damage;
  return Note(s);
}
bool NoteOwn(uint32_t source, const Event& m) {
  if (m.remote) return false;
  StrikeRow s;
  s.source = source, s.serial = m.serial, s.enemy = m.enemy, s.player = m.player, s.own = true;
  return Note(s);
}

void ForgetStrike(uint32_t source) {
  Table& t = T();
  std::lock_guard<std::mutex> lock(t.mu);
  std::erase_if(t.strikes, [&](const StrikeRow& s) { return s.source == source; });
  Counted(t);
}

bool Strikes() { return g_strikes.load(std::memory_order_acquire) != 0; }

bool RefuseHit(uint32_t source, uint32_t target) {
  if (!Strikes()) return false;
  Table& t = T();
  std::lock_guard<std::mutex> lock(t.mu);
  for (StrikeRow& s : t.strikes) {
    if (s.source != source) continue;
    if (s.own) return target != s.enemy || s.done;
    if (target == s.enemy) return true;
    for (const Entry& e : t.entries)
      if (e.enemy == target) return true;
    for (const HitRow& h : t.hits)
      if (h.serial == s.serial && h.target == target) return true;
    if (s.hurts) return false;   // (HitTaken counts it once the game took it)
    Contact(t, s, target);
    return true;
  }
  return false;
}

void HitTaken(uint32_t source, uint32_t target) {
  if (!Strikes()) return;
  Table& t = T();
  std::lock_guard<std::mutex> lock(t.mu);
  for (StrikeRow& s : t.strikes) {
    if (s.source != source) continue;
    if (s.own) s.done = s.done || target == s.enemy;
    else Contact(t, s, target);
    return;
  }
}

bool OwnDone(uint32_t source) {
  Table& t = T();
  std::lock_guard<std::mutex> lock(t.mu);
  return std::any_of(t.strikes.begin(), t.strikes.end(), [&](const StrikeRow& s) { return s.source == source && s.done; });
}

}  // namespace hod::grab
