// sehmem.h: guest memory that may not be there, read or written under a guard.
//   HOD_MEM_TRY(p, n) { the accesses to the n bytes at host address p } HOD_MEM_FAULT { when they are not there }
// On Windows this is __try / __except: the access itself is tried, and a fault lands in the second block. (clang's SEH
// without -fasync-exceptions catches a fault only across a call, so the access must be in a noinline function.)
// Off Windows (OpenHoD only) a fault can't be caught this way, so the pages are asked for first: one system call per
// 4 KB page, so each access costs more there. Memory taken away between the question and the access would still fault,
// and so would a write to a page that can only be read (Windows lands in the second block): hubcore.h wr_image is for those.
#pragma once
#if defined(_WIN32)
#include <windows.h>
#define HOD_MEM_TRY(p, n) __try
#define HOD_MEM_TRY2(d, s, n) __try   // (two places, n bytes each)
#define HOD_MEM_FAULT __except (EXCEPTION_EXECUTE_HANDLER)
#else
#include "hod/platform/guarded.h"
#define HOD_MEM_TRY(p, n) if (hod::platform::detail::PagesReadable((const void*)(p), n))
#define HOD_MEM_TRY2(d, s, n) \
  if (hod::platform::detail::PagesReadable((const void*)(d), n) && hod::platform::detail::PagesReadable((const void*)(s), n))
#define HOD_MEM_FAULT else
#endif
