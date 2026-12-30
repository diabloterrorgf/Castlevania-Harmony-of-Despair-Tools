// bh_castroute.h: which character's cast runs for a skill button (T-charmods-mix-mechanics option 2;
// docs/research/charhost/CAST_ROUTER_PLAN.md 3). Plain C++ on a guest memory reader, so the fork's test_castroute.cpp
// runs it under the game's own recompiled state code. charhost_cast.h is its game half.
//
// A player module casts in two state objects: slot 23 (ground, and crouching, whose state calls 23's enter) and slot 25
// (air: states 11-16 call its object's enter, update and exit themselves; the state is never 25). A host with cast
// groups has a pair of such objects per donor, outside its slots. The host's own functions of 23 / 25 ask begin():
//   - an enter decides, by the request (ctrl+608: kinds 2-5 are the four skill directions, 0 / 1 weapon swings) and the
//     item's class (ctrl+316): the donor that casts this class, or the host itself;
//   - an update or exit stays with whoever the last enter chose.
// The object's words +20..+43 travel with it in both directions, because the host's code reads and writes its own object
// around the cast: the air states read +32 after the update, the landing hand-over copies +20 and +28 from 25's object to
// 23's, the reset clears +20.
#pragma once
#include <cstdint>

namespace castroute {

enum Word : int { kEnter = 0, kUpdate = 1, kExit = 2 };   // (a state vtable's words)
enum Place : int { kGround = 0, kAir = 1 };               // (the state objects: slots 23 and 25)
static const int kPlaces = 2;
static const int kStateOf[kPlaces] = {23, 25};
static const uint32_t kStates = 92;                  // ctrl: the state objects, by state
static const uint32_t kBody = 88;                    // ctrl: the entity its state objects keep at +8
static const uint32_t kClass = 316, kRequest = 608;  // ctrl: the request's item class; its kind (6: none)
static const uint32_t kObjCtrl = 4, kObjBody = 8;
static const uint32_t kFieldsFrom = 20, kFieldsTo = 44;   // the object's fields every module has (44 bytes is the
                                                          // smallest object; what lies past it is its module's own)
static const uint32_t kPhase = 20, kMotion = 28;          // the two the landing hand-over copies
static const uint32_t kObjBytes = 64;                     // room per donor object (the largest is 52)

static const uint32_t kImageBytes = 0x90000;   // a player module's image (the 12 lie this far apart: charhost_borrow.h)
static const int kMaxRemaps = 8;                // (two states, at most 4 each: charhost_groups.h GroupState)
struct Remap { uint8_t from, to; };             // the donor's code asks setState for `from`: the host state `to`

struct Donor {
  uint8_t cls;               // the item class it casts (0: no donor here, or it could not be built)
  uint32_t obj[kPlaces];     // its state objects
  uint32_t vt[kPlaces];      // and their vtables, in the donor's module
  uint32_t base;             // its module's image: return addresses base .. base + kImageBytes are its code's
  uint32_t hurt_ret;         // the return address of its TryHurt's setState call (0: not known)
  uint8_t nremap;
  Remap remap[kMaxRemaps];   // the states its cast code asks for outside its group (Shanoa's 37: the slot Magnes got)
};
template <int N>
struct Casts {
  Donor d[N] = {};
  int8_t on = -1;            // the donor of the cast that runs (-1: the host's own)
  int8_t last = -1;          // the place of the last call since the enter
  uint8_t enters = 0;        // enters so far (an enter nested in a cast's call: that call's end leaves the object alone)
  bool any() const {
    for (const Donor& x : d)
      if (x.cls) return true;
    return false;
  }
};

// The donor for a request of this kind and class (-1: the host's own function)
template <int N>
int pick(const Casts<N>& s, uint32_t kind, uint32_t cls) {
  if (kind < 2 || kind > 5 || !cls) return -1;
  for (int i = 0; i < N; i++)
    if (s.d[i].cls == cls) return i;
  return -1;
}

// What the ctrl's entry 112 (a skill button asks it before the MP is paid) has to say about a class that a cast group of
// the character has: kOwn: no word from here, the module's own rules; kRefuse: no cast, nothing paid; kForeign: the donor
// casts it, so the host's own list of refused indexes (entry 283) doesn't count.
enum Ask : int { kOwn = -1, kRefuse = 0, kForeign = 1 };
inline bool asks(uint32_t kind, uint32_t cls) { return kind >= 2 && kind <= 5 && cls; }
// The donor of the group (built or not), and its rule for the air: only these indexes (1), or all but these (0). A copy of
// a skill comes with its original's index (items/castas.h)
inline Ask ask(const Donor& d, int air_only, const uint8_t* air, int nair, uint32_t index, bool in_air) {
  if (!d.cls) return kRefuse;   // (it could not be built: its button would play the host's pose and shoot nothing right)
  bool listed = false;
  for (int i = 0; i < nair; i++) listed = listed || air[i] == index;
  return in_air && listed != (air_only == 1) ? kRefuse : kForeign;
}

// Which place of ctrl holds the state object obj (-1: none)
template <class Mem>
int place_of(const Mem& m, uint32_t ctrl, uint32_t obj) {
  for (int i = 0; i < kPlaces; i++)
    if (obj && m.rd(ctrl + kStates + 4u * (uint32_t)kStateOf[i]) == obj) return i;
  return -1;
}
template <class Mem>
void copy_fields(const Mem& m, uint32_t from, uint32_t to) {
  for (uint32_t o = kFieldsFrom; o < kFieldsTo; o += 4) m.wr(to + o, m.rd(from + o));
}

// The call of word w on ctrl's own state object obj (in place p): the donor whose function runs instead, with its object
// made ready (-1: the host's own function runs). The caller keeps s and runs d[].vt[p] + 4 * w on d[].obj[p], then end().
template <int N, class Mem>
int begin(const Mem& m, Casts<N>& s, uint32_t ctrl, uint32_t obj, int p, int w) {
  if (w == kEnter) s.on = (int8_t)pick(s, m.rd(ctrl + kRequest), m.rd(ctrl + kClass)), s.last = -1, s.enters++;
  if (s.on < 0 || s.on >= N) return -1;
  const Donor& d = s.d[s.on];
  if (!d.cls || m.rd(d.obj[p] + kObjCtrl) != ctrl || m.rd(d.obj[p] + kObjBody) != m.rd(ctrl + kBody)) {
    s.on = -1;   // (not this player's object: the host's cast, to its end)
    return -1;
  }
  // The landing hand-over: an air cast that goes on in 23 with no enter. The game took +20 and +28 along, the rest of
  // 23's object is left from an older use (+36 / +40 move the attack box): the donor's goes on from its air object
  if (p == kGround && s.last == kAir) {
    copy_fields(m, d.obj[kAir], d.obj[kGround]);
    m.wr(d.obj[kGround] + kPhase, m.rd(obj + kPhase)), m.wr(d.obj[kGround] + kMotion, m.rd(obj + kMotion));
  } else {
    copy_fields(m, obj, d.obj[p]);
  }
  s.last = (int8_t)p;
  return s.on;
}
// After the donor's function: the host's object as the donor's left it. Not when an enter ran inside the donor's
// function (s.enters is no longer what it was right after begin()): that one's end gave the object its own fields
template <class Mem>
void end(const Mem& m, const Donor& d, uint32_t obj, int p) { copy_fields(m, d.obj[p], obj); }
template <int N>
bool nested(const Casts<N>& s, uint8_t enters) { return s.enters != enters; }

// ---- setState from a donor's code (plan 3.5) and its TryHurt (3.4) ----
// The donor whose module's code holds return address lr (-1: none: the host's own code, or the game's)
template <int N>
int donor_at(const Casts<N>& s, uint32_t lr) {
  for (int i = 0; i < N; i++)
    if (s.d[i].cls && s.d[i].base && lr - s.d[i].base < kImageBytes) return i;
  return -1;
}
// setState(st) asked from return address lr while the state is cur: the state to ask for instead (st itself: a call
// that isn't a donor's, or a state it has no remap for), or 0: drop the request, the remapped state is the current one
// (a held glyph's own check compares with 37, not the host's slot: it would restart the pull each frame)
template <int N>
int request(const Casts<N>& s, uint32_t lr, int st, int cur) {
  const int k = donor_at(s, lr);
  if (k < 0) return st;
  const Donor& d = s.d[k];
  for (int i = 0; i < d.nremap && i < kMaxRemaps; i++)
    if (d.remap[i].from == st) return d.remap[i].to == cur ? 0 : d.remap[i].to;
  return st;
}
// Is lr the return of a donor's TryHurt's setState call (hurt in the donor's update: its own TryHurt, not the host's)
template <int N>
bool hurt_call(const Casts<N>& s, uint32_t lr) {
  for (int i = 0; i < N; i++)
    if (s.d[i].cls && s.d[i].hurt_ret && lr == s.d[i].hurt_ret) return true;
  return false;
}
// A cast runs (the request's kind is still a skill direction): a state forced now gets the running state's reset first
inline bool running(uint32_t kind) { return kind >= 2 && kind <= 5; }

}  // namespace castroute
