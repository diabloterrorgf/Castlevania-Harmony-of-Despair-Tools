#pragma once
#include <openhod_std.h>
typedef struct __declspec(align(16)) { unsigned long long part[2]; } _JBTYPE;
typedef _JBTYPE jmp_buf[16];
extern "C" int __cdecl _setjmpex(jmp_buf);
extern "C" int __cdecl _setjmp(jmp_buf);
#define setjmp _setjmp
namespace std { using ::jmp_buf; }
