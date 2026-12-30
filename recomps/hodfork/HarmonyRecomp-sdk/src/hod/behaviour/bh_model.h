// OpenHoD: the behaviour engine's game facts through the game API model (bh_model.cpp; T-recomp-fork-api-behaviour).
// The engine calls gc::fork_fact_* (declared in behaviour/proxy/hodproxy/gamecore.h under HOD_FORK_HOST); this header
// only has the offline tests' hook.
#pragma once

#include <cstdint>

namespace hod::api::model {
class Model;
}

namespace hod::behaviour {

// Offline tests: answer from m (a model over a fake guest image; null: the live one again) instead of the live model.
void UseModelForTest(const hod::api::model::Model* m);

}  // namespace hod::behaviour
