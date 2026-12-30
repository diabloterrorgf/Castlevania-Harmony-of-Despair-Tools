// openhod: when a stage's rules for a mod chapter start (stagekind.h).
#include "stagekind.h"

#include "../ports/objheap.h"
#include "../ports/port_common.h"
#include "admit.h"
#include "levelrules.h"

namespace hod::stagekind {

namespace {
// (only the stage task's thread comes here)
bool g_chosen = false;
bool (*g_in_group)() = nullptr;
void (*g_after)() = nullptr;
}  // namespace

void SetOnline(bool (*in_group)()) { g_in_group = in_group; }
void SetAfterChosen(void (*fn)()) { g_after = fn; }

void Leave(PPCContext* ctx, uint8_t* base) {
  if (!g_chosen) return;
  g_chosen = false;
  admit::StageEnd();
  if (ctx && base) objheap::EndStage(*ctx, base);
}

void NewLaunch() {
  g_chosen = false;
  admit::StageStart(false, false);
}

void Enter(PPCContext* ctx, uint8_t* base) { Leave(ctx, base); }

void Chosen(PPCContext& ctx, uint8_t* base) {
  const bool mod = levelrules::ModChapter(base), online = g_in_group && g_in_group();
  Leave(&ctx, base);  // (a stage whose leave was missed, the same kind or not: the counts start again)
  g_chosen = true;
  objheap::BeginStage(mod);
  admit::StageStart(mod, online);
  if (mod)
    PORT_LOG("openhod: enemies: a mod chapter's stage: %s",
             online ? "as many as every PC can hold" : "made while there is room for them");
  if (g_after) g_after();
}

}  // namespace hod::stagekind
