/* hod_wamr_glue.c: what the proxy's dev AOT tier (bh_wasm_aot.h) needs from WAMR's internals (WAMR 2.4.6; built by
   build_wamr.cmd with WAMR's own flags, dev only).
   - hod_aot_func: a function instance by its index in the module's function index space (imports first);
   - hod_aot_mem_cap: memory.grow's ceiling in pages, as the engine moves it with the mod's 16 MB (bh_wasm.h
     wm_sync_memory); never above the module's own maximum (cap0, read at instantiation). */
#include "aot_runtime.h"
#include "wasm_runtime_common.h"

void* hod_aot_func(wasm_module_inst_t inst, uint32_t idx) {
  AOTModuleInstance* mi = (AOTModuleInstance*)inst;
  AOTModule* m = (AOTModule*)mi->module;
  if (idx < m->import_func_count || idx >= m->import_func_count + m->func_count) return NULL;
  return aot_get_function_instance(mi, idx);
}

void hod_aot_mem_cap(wasm_module_inst_t inst, uint32_t pages, uint32_t cap0) {
  WASMMemoryInstance* mem = (WASMMemoryInstance*)wasm_runtime_get_default_memory(inst);
  if (!mem) return;
  if (pages > cap0) pages = cap0;
  if (pages < mem->cur_page_count) pages = mem->cur_page_count;
  mem->max_page_count = pages;
}
