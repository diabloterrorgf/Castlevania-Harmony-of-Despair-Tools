#pragma once
// The few functions of Windows our own add-ons to the game's modules call (the fork's src/hod/platform/programexport.h).
#include <openhod_std.h>
extern "C" {
typedef struct HINSTANCE__* HMODULE;
typedef long long(__stdcall* FARPROC)();
__declspec(dllimport) HMODULE __stdcall GetModuleHandleW(const wchar_t* name);
__declspec(dllimport) FARPROC __stdcall GetProcAddress(HMODULE module, const char* name);
}
