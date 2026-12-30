// The tests' <process.h> off Windows (tools/recompfork/run_tests_linux.py puts this folder last on the include path).
#pragma once
#include <unistd.h>
#define _getpid getpid
