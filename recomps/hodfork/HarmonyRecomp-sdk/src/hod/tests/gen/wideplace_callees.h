// The functions the wideplace ports call in the test build (defined as fakes by test_wideplace.cpp).
#pragma once
#define WP_CALLEES(X)                                                                                              \
  X(sub_82240348) X(sub_82242798) X(sub_8224C478) X(sub_8224C8B8) X(sub_8224ECC8) X(sub_82372CF8) X(sub_82377770)   \
  X(sub_823916C0) X(sub_8239C9A0) X(sub_8239CA60) X(sub_8239CB00) X(sub_823C3150) X(sub_823D31C8) X(sub_8243F6D0)   \
  X(sub_824457B8) X(sub_82454930) X(sub_8245CD58) X(sub_82592800) X(sub_82592868) X(sub_82594CA8) X(sub_825FC4B0)   \
  X(sub_82656530) X(sub_823C2D80) X(__imp__RtlEnterCriticalSection) X(__imp__RtlLeaveCriticalSection)
#define WP_DECLARE(n) extern "C" REX_FUNC(n);
WP_CALLEES(WP_DECLARE)
#define WP_REGS(n) extern "C" REX_FUNC(__savegprlr_##n); extern "C" REX_FUNC(__restgprlr_##n);
WP_REGS(25) WP_REGS(26) WP_REGS(27) WP_REGS(28)
extern "C" REX_FUNC(HodFloorProbe_Enemy);
