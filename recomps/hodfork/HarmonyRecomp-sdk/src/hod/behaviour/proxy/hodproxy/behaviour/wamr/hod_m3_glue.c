/* hod_m3_glue.c: what the proxy's dev AOT tier (bh_wasm_aot.h) needs from wasm3's internals, compiled with
   vendor/flags.txt by build_wamr.cmd (dev only). A wasm3 function's index in the module's function index space
   (imports first, as WebAssembly numbers them, and as WAMR's aot_get_function_instance takes it). */
#include "m3_env.h"

uint32_t hod_m3_func_index(IM3Function f) {
  return (f && f->module && f >= f->module->functions) ? (uint32_t)(f - f->module->functions) : UINT32_MAX;
}
uint32_t hod_m3_func_count(IM3Module m) { return m ? m->numFunctions : 0; }
