// The fork's own state behind the ports under test, as the game has it without mods; put back before every run.
#include "port_fuzz.h"

#include "../../chars/current.h"
#include "../../chars/rowblocks.h"
#include "../../items/castas.h"
#include "../../items/items_inv.h"
#include "../../items/items_shots.h"

namespace pf {
void ResetHost() {
  hod::chars::ResetCurrent();
  hod::chars::ClearRowBlocks();
  hod::items::castas::ResetForTest();
  hod::items::shots::ResetForTest();
}
}  // namespace pf

// The stage kind's note (nothing to do in an official chapter); no icon pages.
#include "../../items/icons.h"
#include "../../levelrules/stagekind.h"
namespace hod::stagekind {
void Chosen(PPCContext&, uint8_t*) {}
}  // namespace hod::stagekind
// The gimmick make tells the stage orders of it (nothing a compared run reads).
#include "../../stageorder/stageorder_game.h"
namespace hod::stageorder {
void GimmickMade(uint8_t*, uint32_t, uint32_t, int32_t, int32_t) {}
}  // namespace hod::stageorder
#include "../../api/model/model.h"
#include "../../bus.h"
#include "../../chars/looks_game.h"
#include "../../chars/palette_game.h"
#include "../../net/ports_loadout.h"
namespace hod::bus {
Owner* RegisterOwner(const std::string&) { return nullptr; }
bool Subscribe(HookId, Owner*, int, Result (*)(HookCall&, void*), void*, bool (*)(const HookCall&, void*)) { return false; }
}  // namespace hod::bus
namespace hod::api::model {
// (only what a mod asks for reads the model: a port that comes here without one is wrong)
const Model& LiveFast() { std::abort(); }
const Model& Live() { std::abort(); }
std::optional<std::string> ReadStr(const Model*, Field, uint32_t) { std::abort(); }
std::optional<float> ReadF(const Model*, Field, uint32_t) { std::abort(); }
std::optional<uint32_t> ReadU(const Model*, Field, uint32_t) { std::abort(); }
std::optional<uint16_t> Model::Cell(uint32_t, uint32_t) const { std::abort(); }
std::optional<Model::CellGrid> Model::Grid() const { std::abort(); }
std::optional<uint16_t> Model::Cell(const CellGrid&, uint32_t, uint32_t) const { std::abort(); }
uint32_t Model::EntityOf(uint32_t) const { std::abort(); }
uint32_t GlobalObject(const Model&, Global) { std::abort(); }
std::vector<PlayerView> Model::Players() const { std::abort(); }
}  // namespace hod::api::model
namespace hod::net::loadout {
void SetExtraSeams(ReadExtra, ApplyExtra) {}
}  // namespace hod::net::loadout
namespace hod::chars::looks {
bool CharacterUuid(uint32_t, ids::Uuid*) { return false; }
std::shared_ptr<const Look> LocalLook(uint8_t*) { return nullptr; }
uint32_t GuestPath(uint8_t*, const Look&) { return 0; }
uint32_t GuestPath(uint8_t*, uint32_t, const std::string&) { return 0; }
}  // namespace hod::chars::looks
namespace hod::chars::palette {
// (asked only for a player who wears a custom palette or whose colors came late)
uint32_t WeaponPath(uint8_t*, const Uuid&, const std::string&) { std::abort(); }
uint32_t LatePath(uint8_t*, uint32_t, const Uuid&, uint8_t) { std::abort(); }
}  // namespace hod::chars::palette
namespace hod::items::icons {
bool ReadHead(const PageRef&, uint8_t[kDdsHeader], uint64_t*) { return false; }
bool SameFile(const PageRef&, const PageRef&) { return false; }
}  // namespace hod::items::icons

// The rest of the fork the port files name: as it answers while no mod, script or menu asked for anything.
#include "../../clonesai.h"
#include "../../grab/grab_game.h"
#include "../../levelevents/levelevents.h"
#include "../../musiczones.h"
#include "../../ports/entitytable.h"
#include "../../ports/objheap.h"
#include "../../ports/port_common.h"
#include "../../quitstage/quitstage.h"
#include "../../skeletons/skeletons.h"
namespace hod::grab {
bool HeldThinkStep(PPCContext&, uint8_t*, uint32_t, double) { std::abort(); }
bool ThingThinkStep(PPCContext&, uint8_t*, uint32_t, double) { std::abort(); }
bool HeldUpdateStep(PPCContext&, uint8_t*, uint32_t, double) { std::abort(); }
void PutDownStep(PPCContext&, uint8_t*, uint32_t) { std::abort(); }
void Spawned(uint8_t*, uint32_t, int32_t, int32_t, uint32_t) {}
}  // namespace hod::grab
namespace hod::levelevents {
bool RequestClear() { return false; }
uint32_t Clear(uint8_t*, uint32_t, uint32_t rules) { return rules; }
void BossRoom(int, bool) {}
void StageTick(uint8_t*) {}
}  // namespace hod::levelevents
namespace hod::objheap {
bool HasRoom(PPCContext&, uint8_t*, uint32_t, uint32_t, uint64_t) { std::abort(); }
}  // namespace hod::objheap
namespace hod::entitytable {
uint32_t FreeRows() { std::abort(); }
uint32_t LiveRows() { std::abort(); }
}  // namespace hod::entitytable
namespace hod::clonesai {
int CopyMode(const char*) { return 0; }
}  // namespace hod::clonesai
namespace hod::formtitle {   // (the chapter's title on Host Lobby's form: drawn after the page; test_form_title.cpp)
void Draw(PPCContext&, uint8_t*, uint32_t) {}
}  // namespace hod::formtitle
namespace hod::quitstage {
uint32_t AllDead(uint32_t all_dead) { return all_dead; }
void TimeUp(uint8_t*, uint32_t) {}
}  // namespace hod::quitstage
namespace hod::skeletons {  // (the rule off)
uint32_t AllDown(uint32_t stock) { return stock; }
uint32_t ComesBack(uint32_t online) { return online; }
bool Popup(uint32_t) { return true; }
bool ChestWaits(uint8_t*) { return false; }
uint32_t NewSkeletonDeaths(uint8_t* base, uint32_t manager) { return ::hod::port::L32(base, manager + 84); }
}  // namespace hod::skeletons
namespace hod::musiczones {
void StageTick(PPCContext&, uint8_t*) {}
}  // namespace hod::musiczones
void HodHook_enemy_ease(PPCRegister&) {}
void HodHook_enemy_think_enter(PPCRegister&) {}
void HodHook_enemy_think_leave(PPCRegister&) {}
void HodHook_spawn_factory_done(PPCRegister&, PPCRegister&, PPCRegister&) {}
void HodHook_standin_spawned(PPCRegister&, PPCRegister&, PPCRegister&) {}

// The kept equipment of characters that are not installed: none.
#include "../../items/items_save.h"
namespace hod::items::save {
ids::Uuid TakeKeptEquip(const ids::Uuid&, uint32_t) { return {}; }
bool KeepEquip(const ids::Uuid&, uint32_t, const ids::Uuid&) { return false; }
}  // namespace hod::items::save

// A script enemy's own shot in the DLC shot's constructor (scriptenemy/shot.h): no wrapper here is one, so both answer 0, as
// for every other shot of the game; the constructor has to do what the original does then.
#include "../../enemyruns.h"
#include "../../scriptenemy/shot.h"
#include "../../scriptenemy/standins.h"
namespace hod::enemyruns {
std::string ModuleOf(const std::string&) { return {}; }
}  // namespace hod::enemyruns
namespace hod::scriptenemy {
// (a patrol path's asks: no enemy here is a copy of a DLC one)
bool DlcCopy(uint32_t, uint32_t, const char**, uint32_t*, int*) { return false; }
bool DlcCopyMoves(uint32_t) { return false; }
bool DlcCopyFalls(uint32_t) { return false; }
uint32_t MakeShot(PPCContext&, uint8_t*, uint32_t) { return 0; }
uint32_t ShotEntry(uint8_t*, uint32_t) { return 0; }
}  // namespace hod::scriptenemy
