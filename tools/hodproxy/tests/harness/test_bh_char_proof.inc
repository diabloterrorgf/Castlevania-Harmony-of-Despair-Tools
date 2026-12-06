// The in-game WASM host proof mod (tools/hodproxy/behaviour/proof/proof-wasm-parity/wasm-host, parity stages 2 and 4)
// loads and logs its spawn line on the mocks, before the runner tries it in the game. Included by test_bh_char.cpp.
static void test_wasm_host_proof() {
  std::string w = read_bin("..\\..\\..\\..\\tools\\hodproxy\\behaviour\\proof\\proof-wasm-parity\\wasm-host\\main.wasm");
  CHECK(!w.empty(), "proof wasm-host: main.wasm built (proof-wasm-parity\\build.cmd)");
  if (w.empty()) return;
  std::string d = mod_dir("wasm-host");
  write_text(d + "\\behaviour.txt", "api 1\nwasm main\ncharacter whost 13 simon\n");
  write_text(d + "\\main.wasm", w);
  players_reset();
  g_log.clear();
  CHECK(run("wasm-host") == 1 && has("wasm-host: loaded, handlers registered=1"), "proof wasm-host: loads, 5 handlers");
  LoadedMod* m = find("wasm-host");
  if (!m || m->mod.off.load()) {
    printf("%s", g_log.c_str());
    return;
  }
  spawn(0);
  frame();
  CHECK(has("wasm-host: spawn character=whost"), "proof wasm-host: character_spawn with character(p)");
  {
    GameScope s(&g_ctx_tag, g_fake_base);
    char_state_change(g_p[0].guest, 0, g_p[0].seat, 1, char_template(m->mod.chars[0])->landing[0], false);
  }
  CHECK(!m->mod.off.load(), "proof wasm-host: still on after a state change");
  if (getenv("PAR_DBG")) printf("%s", g_log.c_str());
}
