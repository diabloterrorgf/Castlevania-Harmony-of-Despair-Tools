// openhod: <windows.h> for the systems without one. This folder is on the include path off Windows only (CMakeLists.txt),
// so the behaviour engine's headers, which the HoD proxy shares, compile as they are. ../wincompat.h has the code and
// says what differs. For the engine's headers only: our own files use platform.h (check_windows_calls.py).
#pragma once
#if defined(_WIN32)
#error "this windows.h is for the other systems: src/hod/platform/compat must not be on a Windows include path"
#endif

#include "../wincompat.h"

using namespace hod::wincompat;

// (clang knows __declspec off Windows only with a flag; the two the engine uses)
#ifndef __declspec
#define __declspec(x) HOD_DECLSPEC_##x
#define HOD_DECLSPEC_noinline __attribute__((noinline))
#define HOD_DECLSPEC_dllexport __attribute__((visibility("default"), used))
#endif
#define WINAPI
#define CALLBACK
#define APIENTRY
#ifndef TRUE
#define TRUE 1
#define FALSE 0
#endif
#define MAX_PATH 260
#define SUCCEEDED(hr) ((hr) >= 0)
#define YieldProcessor() hod::wincompat::detail::CpuPause()
#define MemoryBarrier() __atomic_thread_fence(__ATOMIC_SEQ_CST)
#define _countof(a) (sizeof(a) / sizeof((a)[0]))
#define _TRUNCATE hod::wincompat::kTruncate

#define SRWLOCK_INIT {0}
#define INIT_ONCE_STATIC_INIT {0}
#define INVALID_HANDLE_VALUE (hod::wincompat::detail::NoHandle())

#define TLS_OUT_OF_INDEXES hod::wincompat::kNoSlot
#define HEAP_ZERO_MEMORY hod::wincompat::kHeapZero

#define CP_UTF8 65001
#define MB_ERR_INVALID_CHARS hod::wincompat::kStrictText
#define CSTR_LESS_THAN hod::wincompat::kCompareLess
#define CSTR_EQUAL hod::wincompat::kCompareEqual
#define CSTR_GREATER_THAN hod::wincompat::kCompareGreater

#define GENERIC_READ hod::wincompat::kGenericRead
#define GENERIC_WRITE hod::wincompat::kGenericWrite
#define FILE_SHARE_READ hod::wincompat::kShareRead
#define FILE_SHARE_WRITE hod::wincompat::kShareWrite
#define FILE_SHARE_DELETE hod::wincompat::kShareDelete
#define CREATE_NEW hod::wincompat::kCreateNew
#define CREATE_ALWAYS hod::wincompat::kCreateAlways
#define OPEN_EXISTING hod::wincompat::kOpenExisting
#define OPEN_ALWAYS hod::wincompat::kOpenAlways
#define FILE_ATTRIBUTE_READONLY hod::wincompat::kAttrReadOnly
#define FILE_ATTRIBUTE_DIRECTORY hod::wincompat::kAttrDirectory
#define FILE_ATTRIBUTE_NORMAL hod::wincompat::kAttrNormal
#define FILE_ATTRIBUTE_REPARSE_POINT hod::wincompat::kAttrReparse
#define INVALID_FILE_ATTRIBUTES hod::wincompat::kNoAttributes
#define MOVEFILE_REPLACE_EXISTING hod::wincompat::kMoveReplace
#define MOVEFILE_WRITE_THROUGH hod::wincompat::kMoveWriteThrough
#define REPLACEFILE_IGNORE_MERGE_ERRORS 2u

#define WAIT_OBJECT_0 hod::wincompat::kWaitObject
#define WAIT_TIMEOUT hod::wincompat::kWaitTimeout
#define WAIT_FAILED hod::wincompat::kWaitFailed
#define INFINITE hod::wincompat::kForever

#define PAGE_NOACCESS hod::wincompat::kPageNoAccess
#define PAGE_READONLY hod::wincompat::kPageReadOnly
#define PAGE_READWRITE hod::wincompat::kPageReadWrite
#define PAGE_WRITECOPY hod::wincompat::kPageWriteCopy
#define PAGE_EXECUTE hod::wincompat::kPageExecute
#define PAGE_EXECUTE_READ hod::wincompat::kPageExecuteRead
#define PAGE_EXECUTE_READWRITE hod::wincompat::kPageExecuteReadWrite
#define PAGE_EXECUTE_WRITECOPY hod::wincompat::kPageExecuteWriteCopy
#define PAGE_GUARD hod::wincompat::kPageGuard
#define MEM_COMMIT hod::wincompat::kMemCommit
#define MEM_RESERVE hod::wincompat::kMemReserve
#define MEM_RELEASE hod::wincompat::kMemRelease
#define MEM_FREE hod::wincompat::kMemFree

#define ERROR_SUCCESS hod::wincompat::kErrSuccess
#define ERROR_FILE_NOT_FOUND hod::wincompat::kErrFileNotFound
#define ERROR_PATH_NOT_FOUND hod::wincompat::kErrPathNotFound
#define ERROR_ACCESS_DENIED hod::wincompat::kErrAccessDenied
#define ERROR_SHARING_VIOLATION hod::wincompat::kErrSharingViolation
#define ERROR_LOCK_VIOLATION 33u
#define ERROR_FILE_EXISTS hod::wincompat::kErrFileExists
#define ERROR_ALREADY_EXISTS hod::wincompat::kErrAlreadyExists
#define ERROR_DEVICE_NOT_CONNECTED 1167u
#define ERROR_UNABLE_TO_REMOVE_REPLACED 1175u
#define ERROR_UNABLE_TO_MOVE_REPLACEMENT 1176u
#define ERROR_UNABLE_TO_MOVE_REPLACEMENT_2 1177u
#define ERROR_EMPTY 4306u
