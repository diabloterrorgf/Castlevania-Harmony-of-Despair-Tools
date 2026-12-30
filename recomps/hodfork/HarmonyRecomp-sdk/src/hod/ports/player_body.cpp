// openhod: the body file of a player in a stage (HoD Tools docs/research/OPENHOD_LOOKS.md section 6): copy-ports of
// - sub_82448330 (player_body_make): a player's body sprite is made, from the path its character answers (vtable entry
//   152, with the drive of the character's package in front when entry 147 says so);
// - sub_824481B0 (player_body_path): the same path as an allocated string, for the game's copies of the body (r4 = 0)
//   and for the whip's parts (r4 = 1). The callers free it;
// - sub_825723E8 (player_body_punch) and sub_82556198 (player_body_sword): two weapon techniques (Kaiser Knuckle's
//   punch, Alucard Sword) that name Alucard's body by a fixed path. The shot's owner (shot +164) wearing a look gets the
//   look's body when that path is its own character's body file (looks_stage.h ShotBody); anyone else keeps the game's.
// For a player who wears a look (chars/looks_stage.h) both take the look's body, whose path already has its drive. The
// character is still asked, as the game does. The whip (r4 = 1) is the character's own with any look, and
// hod.body_override still changes whatever body is drawn. With no look they do exactly what the game does
// (src/hod/tests/test_player_body.cpp).
//
// HOD_PORT_TEST builds the file for that test: plain C functions instead of the hooks.
#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
extern "C" REX_FUNC(__savegprlr_27);
extern "C" REX_FUNC(__restgprlr_27);
extern "C" REX_FUNC(sub_823D2280);
extern "C" REX_FUNC(sub_825FC4B0);
extern "C" REX_FUNC(sub_825FC588);
extern "C" REX_FUNC(sub_82483720);
#else
#include "harmonyrecomp_funcs.h"
#endif

#include "../chars/looks_stage.h"
#include "port_common.h"

namespace hod::playerbody {
namespace {

namespace looks = chars::looks;

// The look's body for the player whose body is being made; `stock` is the path its character answered, noted for the
// slot (looks.h PlayerFile: the techniques below find the player's own body by it). The log line shows that the stage
// task had filled the slots before this ran.
uint32_t Made(uint8_t* base, uint32_t player, uint32_t stock) {
  const int slot = looks::SlotOf(base, player);
  if (slot >= 0 && stock) looks::SetPlayerFile(uint32_t(slot), looks::FileKey(reinterpret_cast<const char*>(base + stock)));
  const uint32_t path = looks::PlayerBody(base, player);
  if (!path) return 0;
  const auto l = looks::PlayerLook(uint32_t(slot));
  PORT_LOG("openhod: looks: the player in slot %d wears %s (%s)", slot, l ? l->name.c_str() : "?",
           reinterpret_cast<const char*>(base + path));
  return path;
}

}  // namespace
}  // namespace hod::playerbody

PORT_FUNC(sub_82448330) {
#include "player_body_make.inc"
}

PORT_FUNC(sub_824481B0) {
#include "player_body_path.inc"
}

PORT_FUNC(sub_825723E8) {
#include "player_body_punch.inc"
}

PORT_FUNC(sub_82556198) {
#include "player_body_sword.inc"
}
