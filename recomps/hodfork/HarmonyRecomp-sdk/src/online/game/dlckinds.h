// OpenHoD online: the DLC enemies every PC runs on its own (B-fork-dlc-enemies-not-eased-online). Their modules never ask whether
// this PC hosts (+17416, read by the other 13 below) and send nothing: after a stutter on one PC its copies stay behind. est.h
// Settle eases them. Read from the modules' code (HoD Tools docs/research/ai_copies, R1_OWNER_NOT_HOST_DLC_RE.md section 3).
//
// Not here: the 13 whose decisions are the owner's and go out as commands (Big Bat, Death, Dracula, The Creature, Medusa, Cave Troll,
// Mummy, Dokugan, Kyokotsuki, Ryukibi, Beelzebub, Legion, Ryukotsuki), as the game's own bosses; and what is fixed in its place (White
// Dragon, Hibasiri, the drapes, the guillotine).
#pragma once

#include <cstdint>
#include <string_view>

namespace online::game::dlckinds {

// A flier that goes to and fro between the ends of its room without a rest (est.h SettleIn, turns).
enum class Turns : uint8_t { kNo, kYes, kOnHard };
struct Kind {
  const char* name;
  uint32_t think;    // its module's own (table slot 7): the four modules that lie at one address are none of these
  uint32_t hidden;   // the states (+17600, a bit each) in which it is hidden at another place: neither sent nor eased
  uint32_t still;    // in which it hangs, perches or lies where it belongs, leaps by its own pull (moved, it would land
                     // somewhere else), or (Lance) turns by a timer: sent, not eased
  bool one_way;      // crosses the room and starts over at an edge
  Turns turns = Turns::kNo;
};
inline constexpr uint32_t kStateAt = 17600, kThinkSlot = 28, kHardAt = 560, kLeftAt = 17508, kRightAt = 17516;  // (its patrol box's x, f32; Hard, u8)
inline constexpr Kind kKinds[] = {
    {"DLL_FCaltair", 0x889917A8, 0, 0, false, Turns::kOnHard},  // (else it rests after each second: pulled either way then)
    {"DLL_FCaxe", 0x88091A10, 0, 0, false},
    {"DLL_FCbat", 0x883117E8, 1u << 3, 1u << 0, false},
    {"DLL_FCbonep", 0x881119C8, 0, 0, false},
    {"DLL_FCcrow", 0x884917C0, 0, 1u << 0, false},
    {"DLL_FCfishman", 0x88911828, 1u << 0 | 1u << 6, 1u << 1, false},
    {"DLL_FCghost", 0x88191798, 1u << 0, 0, false},
    {"DLL_FClance", 0x88211930, 0, 1u << 0, false},
    {"DLL_FCmeduhead", 0x88811848, 1u << 0 | 1u << 3, 0, true},
    {"DLL_FCpanther", 0x88291960, 0, 0, false},
    {"DLL_FCredskl", 0x885917B0, 0, 1u << 0 | 1u << 1 | 1u << 3 | 1u << 4, false},  // (its bones rise where they fell)
    {"DLL_FCskl", 0x88511A70, 0, 0, false},
    {"DLL_FCzombi", 0x88411A00, 1u << 0, 1u << 1, false},
    {"DLL_FuFugubara", 0x88E91880, 0, 0, false},
    {"DLL_FuHannya", 0x890116E0, 0, 0, false, Turns::kYes},
    {"DLL_FuHiguruma", 0x891118B8, 0, 0, false},
    {"DLL_FuHisyouka", 0x88F91920, 0, 1u << 2, false},
    {"DLL_FuKetsugan", 0x89091750, 0, 1u << 0 | 1u << 1, false},
    {"DLL_FuSimon", 0x88F11828, 0, 0, false},
    {"DLL_PSanfauglir", 0x88E11790, 0, 0, false},
    {"DLL_PSberrigan", 0x88D119F0, 0, 0, false},
    {"DLL_PSfishh", 0x88691A30, 0, 0, false},
    {"DLL_PSgaibon", 0x88D91850, 0, 0, false},
    {"DLL_PSkillerf", 0x88711848, 0, 0, false},
    {"DLL_PSukobach", 0x88791A28, 0, 0, false},
};
// The Panther's wall probes (its object's +584 left, +592 right: 8 px beside it) don't reach past its body of 11 px: at 60 FPS
// it doesn't see the wall it runs against and turns only in a frame of 20 ms or more. kProbeFar for a frame shows it the wall.
inline constexpr uint32_t kPanther = 0x88291960, kPantherRun = 1, kProbeLeftAt = 584, kProbeRightAt = 592;
inline constexpr float kProbeNear = 8.f, kProbeFar = 12.f;
// Copies with the script alone, whatever it says:
// - the bosses that fill a stage: their own attacks go to places of the room;
inline constexpr const char* kBig[] = {"DLL_FcDracula", "DLL_PsBeel", "DLL_Region", "DLL_Ryukotsu"};
// - those fixed in their place: a nudge would take them off their mount.
inline constexpr const char* kFixed[] = {"DLL_FCwhitedra", "DLL_FuHbsr"};

constexpr Turns TurnsOf(std::string_view base) {
  for (const Kind& k : kKinds)
    if (base == k.name) return k.turns;
  return Turns::kNo;
}
constexpr const Kind* ByThink(uint32_t think) {
  for (const Kind& k : kKinds)
    if (k.think == think) return &k;
  return nullptr;
}

}  // namespace online::game::dlckinds
