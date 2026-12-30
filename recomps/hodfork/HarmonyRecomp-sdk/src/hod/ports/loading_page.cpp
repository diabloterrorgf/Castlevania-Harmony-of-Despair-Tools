// openhod: sub_82422CD8, the loading page's "may I close by myself" (r3 the page, +144 its age; 1 from 30 s on): no
// while the stage loads (loading_page.h). The game's own answer is its generated code.
#include "loading_page.h"

#include "port_common.h"

REX_EXTERN(__imp__sub_82422CD8);

PORT_FUNC(sub_82422CD8) {
  const bool loading = hod::loadingpage::g_watch.Loading();
  __imp__sub_82422CD8(ctx, base);
  if (loading) ctx.r3.u64 = 0;
}
