// openhod: the compiler's intrinsics header of Windows, for the systems without it (see windows.h here). _byteswap_*
// and _BitScan* come with windows.h (../wincompat.h).
#pragma once
#if defined(__x86_64__) || defined(__i386__)
#include <immintrin.h>
#else
#include "../wincompat.h"
#define _mm_pause() hod::wincompat::detail::CpuPause()
#endif
