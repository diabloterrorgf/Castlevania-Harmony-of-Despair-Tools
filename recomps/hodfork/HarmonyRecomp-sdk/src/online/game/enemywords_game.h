// OpenHoD online: script enemies on the game (enemywords.h has the rules; the blows on their parts: enemyblows.h). The brain of script enemies asks and tells through
// Wire() on the threads the game runs its enemies on; the rest runs on the game thread, in the stage task's update
// (desync_game.cpp). One lock, and nothing else is taken while it is held but the side channel's own.
#pragma once

#include <cstddef>
#include <cstdint>
#include <vector>

#include "../../hod/scriptenemy/wire.h"
#include "enemyblows.h"
#include "enemywords.h"

namespace online::game::enemywords {

// startup.cpp, beside modmsg. Before it the wire answers: nobody to follow
void Arm(bool title_update);
void Disarm();
// chsync's roster hook: a member gone, or its game started again
void Forget(uint32_t vaddr);

// desync_game.cpp:
void StageEnter();
void OnMessage(uint32_t from, const uint8_t* data, size_t size);   // from the drain, in any stage state
void Struck(uint16_t net_id);   // another PC's damage to this enemy goes to the game now (any enemy, not only a script's)
void Update(const std::vector<Row>& rows);   // each stage frame, after the owners and the places

::hod::scriptenemy::Wire* Wire();

}  // namespace online::game::enemywords
