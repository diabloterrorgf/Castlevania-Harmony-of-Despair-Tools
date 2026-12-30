// openhod: a port inside a module that can run at another image base (harmonyrecomp_manifest.toml `movable = true`; the SDK's
// rex::ppc::PPCMovableImage). The four big DLC bosses' modules are all built for 0x8BF00000: the second one in a stage lies elsewhere.
//
// HOD_HERE(a): an address in the module, where the module is now. HOD_HERE_HIGH(n): the same of a `lis` (the generated code's signed
// number). In a build where the module isn't movable both leave the number as it is; the port tests have a rex_moved_by of their own.
#pragma once

#if defined(REX_IMAGE_BASE_BUILT) || defined(HOD_PORT_TEST)
#define HOD_HERE(a) ((a) + rex_moved_by)
#define HOD_HERE_HIGH(n) static_cast<i32>(static_cast<u32>(n) + rex_moved_by)
#else
#define HOD_HERE(a) (a)
#define HOD_HERE_HIGH(n) (n)
#endif
