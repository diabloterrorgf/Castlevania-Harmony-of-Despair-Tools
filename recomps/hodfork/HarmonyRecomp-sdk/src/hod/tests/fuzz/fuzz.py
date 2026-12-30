"""OpenHoD: builds and runs the reader fuzzers (fuzz_readers, fuzz_session, fuzz_engine). No game, no game files.

  python fuzz.py build [PROGRAM..]           compile and link (at most 6 compilers at once)
  python fuzz.py run [-s SECONDS] [TARGET..] every target (or the named ones), 6 at a time; exit 1 when one crashed
  python fuzz.py again FILE..                run kept inputs again (the target is the name before the first '-')

Needs a clang with the sanitizers and libFuzzer: LLVM_FUZZ (default C:/Program Files/LLVM/bin). The corpus, the seeds
(seeds/TARGET/*) and the crashing inputs stay in out/fuzz.
"""
import argparse, os, re, shutil, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
SRC = REPO / 'src'
OUT = REPO / 'out' / 'fuzz'
LLVM = Path(os.environ.get('LLVM_FUZZ', 'C:/Program Files/LLVM/bin'))
SDK = Path(os.environ.get('HOD_SDK', REPO.parent / 'sdk-sprw' / 'win-amd64'))
JOBS = min(6, int(os.environ.get('HOD_FUZZ_JOBS', '6')))

ENGINE = SRC / 'hod/behaviour/proxy/hodproxy/behaviour'

# A program's sources; its own is hod/tests/fuzz/NAME.cpp
PROGRAMS = {'fuzz_readers': [f'hod/{n}.cpp' for n in '''
api/json bestiary bossroom/bossroom chars/groups chars/looks chars/looks_net chars/looks_picker chars/palette
chars/palette_files chars/rows chars/select chars/sets clones controls dlcvar enemyrec enemyruns ids/json_min
ids/registry ids/uuid items/glyphw items/icons items/items items/items_decl items/itemtable items/shotcopies items/wcat
musiczones play/play play/replay_ids play/scratch ports/chapter_unlocks ports/chapters ports/save_meta ports/savefile
quitstage/quitstage shader_arc shader_list spawn/spawn stagetime survivalarena textkeys tilemap wallturn grab/grab grab/grab_switch chars/palette_rows levelrules/stagekind
files modules launcher items/items_save items/items_inv items/items_mastery chars/rows_save levelrules/levelrules
api/api_pipe platform/localstream chars/chars slots'''.split()] + [f'online/{n}.cpp' for n in '''
discord/discord_rpc game/chsync game/countsync game/ctl game/desync game/est game/faults game/grabsync game/guard game/idsync
game/launch game/modsync game/owners game/palsync game/pipe game/reltypes mesh/mesh'''.split()],
    'fuzz_session': ['hod/grab/grab.cpp'] + [f'online/{n}.cpp' for n in '''
game/desync game/faults game/grabsync game/lobby game/netframe game/owners game/reltypes game/side game/vnet mesh/mesh'''.split()],
    'fuzz_engine': ['hod/items/items.cpp', 'hod/ids/uuid.cpp']
    + [p.relative_to(SRC).as_posix() for d in ('lua', 'wasm3') for p in sorted((ENGINE / d).glob('*.c'))]}
# (lua.c and luac.c are programs of their own)
ENGINE_FLAGS = [*(ENGINE / 'vendor' / 'flags.txt').read_text().split(), '/D_CRT_SECURE_NO_WARNINGS',
                '/I', str(ENGINE / 'wasm3'), '/I', str(ENGINE / 'lua')]

FLAGS = ['/nologo', '/EHsc', '/O1', '/Z7', '/MT', '/w', '-fsanitize=fuzzer,address,undefined',
         '-fno-sanitize-recover=undefined', '-fno-sanitize=alignment,vptr,function', '-fno-omit-frame-pointer',
         '/D_DISABLE_STRING_ANNOTATION', '/D_DISABLE_VECTOR_ANNOTATION', '/DNOMINMAX', '/DWIN32_LEAN_AND_MEAN',
         '/DHOD_PORT_TEST', '/DREX_PHYSICAL_OFFSET_IN_CODE=0', '/I', str(SDK / 'include'), '/I', str(SRC / 'hod')]


def vcvars():
    vs = r'C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat'
    text = subprocess.run(f'"{vs}" >nul && set', shell=True, capture_output=True, text=True, check=True).stdout
    return dict(line.split('=', 1) for line in text.splitlines() if '=' in line)


def build(programs):
    env = vcvars()
    (OUT / 'obj').mkdir(parents=True, exist_ok=True)
    newest_header = max(p.stat().st_mtime for d in ('hod', 'online') for p in (SRC / d).rglob('*.h')
                        if 'tests' not in p.parts)
    newest_test = max(newest_header, *(p.stat().st_mtime for p in HERE.glob('*.h')))

    def one(job):
        name, extra = job
        src, obj = SRC / name, OUT / 'obj' / (name.replace('/', '_').rsplit('.', 1)[0] + '.obj')
        if obj.exists() and obj.stat().st_mtime > max(src.stat().st_mtime, newest_test if '/tests/' in name else newest_header):
            return obj, None
        std = ['/std:clatest'] if name.endswith('.c') else ['/std:c++latest']
        r = subprocess.run([str(LLVM / 'clang-cl.exe'), *FLAGS, *std, *extra, '/c', str(src), f'/Fo{obj}'], env=env,
                           capture_output=True, text=True)
        return obj, (r.stdout + r.stderr) if r.returncode else None

    if unknown := [p for p in programs if p not in PROGRAMS]:
        sys.exit(f'no such program: {", ".join(unknown)}')
    bad = 0
    for program in programs or PROGRAMS:
        exe = OUT / f'{program}.exe'
        extra = ENGINE_FLAGS if program == 'fuzz_engine' else []
        with ThreadPoolExecutor(JOBS) as pool:
            done = list(pool.map(one, [(n, extra) for n in [f'hod/tests/fuzz/{program}.cpp', *PROGRAMS[program]]]))
        errors = [e for _, e in done if e]
        if errors:
            print('\n'.join(e[:3000] for e in errors))
            exe.unlink(missing_ok=True)  # (a later run must not take the old one)
            bad = 1
            continue
        if exe.exists() and exe.stat().st_mtime > max(o.stat().st_mtime for o, _ in done):
            continue
        exe.unlink(missing_ok=True)
        # (/force:unresolved: game-side functions in the same files that no reader calls)
        r = subprocess.run([str(LLVM / 'clang-cl.exe'), *FLAGS, *(str(o) for o, _ in done), f'/Fe{exe}', '/link',
                            '/incremental:no', '/force:unresolved', 'ws2_32.lib', 'advapi32.lib', 'bcrypt.lib',
                            'shell32.lib', 'user32.lib'], env=env, capture_output=True, text=True)
        text = r.stdout + r.stderr
        for n in sorted(set(re.findall(r'undefined symbol: (.*)', text))):
            print(f'{program}: not linked (a reader that calls it would crash here, not in the game): {n[:110]}')
        if not exe.exists():
            print(text[:4000])
            bad = 1
    return bad


# Where a target's words come from: its reader's string literals are the dictionary, its test's texts the first inputs.
FILES = {
    'api_json': 'hod/api/json test_api_core', 'api_tokens': 'hod/api/api_pipe test_api_pipe',
    'api_hello': 'hod/api/api_pipe test_api_pipe', 'looks': 'hod/chars/looks test_looks',
    'layouts_groups': 'hod/chars/groups test_slot_groups', 'layouts_sets': 'hod/chars/sets test_skill_sets',
    'select_order': 'hod/chars/select test_char_select', 'clones': 'hod/clones test_f4', 'dlcvar': 'hod/dlcvar test_dlcvar',
    'enemyruns': 'hod/enemyruns test_enemyruns', 'wallturn': 'hod/wallturn test_wallturn',
    'bossroom': 'hod/bossroom/bossroom test_bossroom', 'package': 'hod/ids/registry test_ids',
    'identity': 'hod/ids/registry test_ids', 'items': 'hod/items/itemtable test_itemtable',
    'items_decl': 'hod/items/items_decl test_items_shots', 'glyphw': 'hod/items/glyphw test_glyphw',
    'wcat': 'hod/items/wcat test_wcat', 'shotcopies': 'hod/items/shotcopies test_shotcopies',
    'musiczones': 'hod/musiczones test_musiczones', 'stagetime': 'hod/stagetime test_stagetime',
    'survivalarena': 'hod/survivalarena test_stagekind', 'textkeys': 'hod/textkeys test_textkeys',
    'shader_list': 'hod/shader_list test_shader_arc', 'play_args': 'hod/play/scratch test_play_scratch',
    'faults': 'online/game/faults online/test_faults', 'launch': 'online/game/launch online/test_launch',
    'join_string': 'online/mesh/mesh online/test_mesh', 'pipe_lines': 'online/game/pipe online/test_pipe',
    'discord': 'online/discord/discord_rpc online/test_discord', 'fingerprints': 'online/game/chsync online/test_chsync',
    'gimmick_tags': 'hod/levelrules/levelrules test_levelrules', 'boss_rules': 'hod/levelrules/levelrules test_levelrules',
    'enemy_grab': 'hod/grab/grab_switch test_grab_switch',
    'enemy_paths': 'ENGINE/../../../../levelrules/paths_core.h test_paths',
    'menu_icons': 'ENGINE/../cardicon.h test_cardicon', 'menu_labels': 'ENGINE/../cardicon.h test_cardicon',
    'tools_stamp': 'hod/launcher test_launcher',
    'redirects': 'hod/files test_f3', 'modules': 'hod/modules test_f3',
    'manifest': 'ENGINE/bh_loader.h -', 'mod_data': 'ENGINE/bh_data.h -', 'mod_items': 'ENGINE/bh_game_api.h -',
    'mod_textures': 'ENGINE/bh_texture.h -', 'mod_characters': 'ENGINE/bh_character_api.h -',
    'stores_txt': 'ENGINE/bh_store.h -', 'store': 'ENGINE/bh_store.h -', 'feed': 'ENGINE/bh_feed.h -',
    'kinds': 'ENGINE/../collshapes.h test_collision',
}
# First inputs written by hand, for the readers whose tests build their text in code
TEXTS = {
    'menu_icons': ['kinds 1\nicon enchanted 12 5 6 mod-a\nicon enchanted 0123abcd-abcd-4000-8000-0123456789ab 7 8 mod-b\n'],
    'menu_labels': ['kinds 1\nlabel rb 12 mod-a Jump kick\nlabel enchanted 13 mod-b Spell\n'],
    'manifest': ['api 2\nlua main\ndata d\nuuid 0123456789abcdef0123456789abcdef\nchapter 5\nspawn zombi\n',
                 'api 1\nlua main\ncharacter ann 12 soma\nmotion soma 3 7\nrow 1 900\nitem 5 40\ndebug 1\n'
                 'enemy bat 83005C00 instead\noption bat hp 40\npreload bat 1 2\npure f main damage 1.0 fn\n'],
    'mod_items': ['{"key": {"type": 5, "index": 40, "id": 300}, "gem": {"type": 0, "index": 1, "id": 2}}'],
    'mod_textures': ['{"textures": {"glow": {"path": "data/opd/fuzz/glow.opd", "frame": 3}}}'],
    'mod_characters': ['\0{"ann": {"states": ["dash", "kick"], "native_off": ["jump"], "move": {"walk": 2.5}, "air_jumps": 2,'
                       ' "select_voice": ["a", "b"], "menu_palettes": [1], "commands": "characters", "motions": "characters",'
                       ' "held": {}, "hurt": {}, "mechanics": {}, "borrow": {}}}'],
    'stores_txt': ['format 1\nroot C:\\stores\ntools 0.6.0\n'],
    'store': ['\0\1{"gold": 5, "name": "x", "on": true, "f": 1.5}'],
    'feed': ['rect 1 2 30 40 ff0000 door\npoint 5 6 - here\nline 1 2 3 4 00ff00\n'],
    'kinds': ['kinds 5\nshape 1 fuzz-mod ramp solid 0 ' + '0' * 32 + 'f' * 32 + '\nshape 2 fuzz-mod pure-one solid 0 pure:top\n'
              'shape 3 fuzz-mod post player-only 0 alias:01\nshape 4 fuzz-mod lava hazard 0 ' + 'f' * 64 + '\n'
              'stage stage00_00\nrow 1 10=1 11=2 12=3\nroom 3 1\ndefault_row 0\ngrid 8 4\ncells 1 2 1 0 4 2\nend\n'],
}
CHARS = {'n': '\n', 't': '\t', 'r': '\r', '0': '\0', '"': '"', '\\': '\\'}


def literals(path):
    """The string literals of a C++ file, neighbours joined."""
    text = path.read_text(encoding='utf-8', errors='replace') if path.exists() else ''
    raw = re.findall(r'R"(\w*)\((.*?)\)\1"', text, re.S)
    plain = re.findall(r'"(?:[^"\\\n]|\\.)*"(?:\s*"(?:[^"\\\n]|\\.)*")*', re.sub(r'R"(\w*)\((.*?)\)\1"', '0', text, flags=re.S))
    return [r[1] for r in raw] + [
        re.sub(r'\\(.)', lambda m: CHARS.get(m[1], m[1]), ''.join(re.findall(r'"((?:[^"\\\n]|\\.)*)"', p))) for p in plain]


def words(target, seeds):
    """Writes the target's first inputs and its dictionary; the dictionary's path, or None."""
    if target not in FILES:
        return None
    source, test = FILES[target].split()
    folder = SRC / ('online/tests' if test.startswith('online/') else 'hod/tests')
    for i, t in enumerate(x for x in literals(folder / (test.split('/')[-1] + '.cpp')) if len(x) > 12):
        (seeds / f'test{i}').write_bytes(t.encode('utf-8', 'replace'))
    for i, t in enumerate(TEXTS.get(target, [])):
        (seeds / f'text{i}').write_bytes(t.encode('utf-8'))
    path = Path(source.replace('ENGINE', str(ENGINE))) if source.endswith('.h') else SRC / (source + '.cpp')
    keys = {w for w in literals(path) if 1 < len(w) < 24 and '%' not in w}
    path = OUT / f'{target}.dict'
    path.write_text(''.join('"' + ''.join(f'\\x{b:02X}' for b in w.encode()) + '"\n' for w in sorted(keys)))
    return path


def environment(target):
    env = dict(os.environ, HOD_FUZZ_TARGET=target)
    env['PATH'] = str(LLVM) + os.pathsep + env['PATH']
    lib = sorted(LLVM.parent.glob('lib/clang/*/lib/windows'))
    if lib:
        env['PATH'] = str(lib[-1]) + os.pathsep + env['PATH']
    # (an allocation no machine has ends the run: a length taken from the input without a check)
    env['ASAN_OPTIONS'] = 'allocator_may_return_null=0:detect_leaks=0'
    env['HOD_FUZZ_TMP'] = str(OUT / f'tmp{os.getpid()}')
    env['UBSAN_OPTIONS'] = 'print_stacktrace=1'
    env['ASAN_SYMBOLIZER_PATH'] = str(LLVM / 'llvm-symbolizer.exe')
    return env


def targets():
    """Target -> its program's exe."""
    found = {}
    for exe in (OUT / f'{p}.exe' for p in PROGRAMS):
        if not exe.exists():
            sys.exit(f'{exe.name} is not there: run "fuzz.py build" first')
        r = subprocess.run([str(exe)], env=environment('list'), capture_output=True, text=True)
        if r.returncode or not r.stdout.split():
            sys.exit(f'{exe.name} does not start (exit code {r.returncode}): {r.stderr[:500]}')
        found |= dict.fromkeys(r.stdout.split(), exe)
    return found


def run(names, seconds):
    exes = targets()
    # (a program's name stands for all its targets)
    if unknown := [n for n in names if n not in exes and n not in PROGRAMS]:
        sys.exit(f'no such target: {", ".join(unknown)}')
    names = [t for n in names for t in ([n] if n in exes else [k for k, e in exes.items() if e.stem == n])] or list(exes)

    def one(t):
        corpus, seeds, crashes = OUT / 'corpus' / t, OUT / 'seeds' / t, OUT / 'crashes'
        for d in (corpus, seeds, crashes):
            d.mkdir(parents=True, exist_ok=True)
        dictionary = words(t, seeds)
        r = subprocess.run([str(exes[t]), str(corpus), str(seeds), f'-max_total_time={seconds}', '-timeout=10',
                            '-rss_limit_mb=3000', '-malloc_limit_mb=1500', '-max_len=20000', '-print_final_stats=1',
                            # (a name lookup for each new function takes most of a short run)
                            '-print_funcs=0', '-print_pcs=0',
                            f'-artifact_prefix={crashes / t}-', *([f'-dict={dictionary}'] if dictionary else [])],
                           env=environment(t), capture_output=True, text=True, errors='replace')
        (OUT / f'{t}.log').write_text(r.stderr, encoding='utf-8')
        runs = re.search(r'number_of_executed_units: (\d+)', r.stderr)
        cov = re.findall(r'cov: (\d+)', r.stderr)
        why = re.search(r'(SUMMARY: .*|FUZZ CHECK FAILED.*|.*runtime error: .*)', r.stderr)
        return t, r.returncode, runs and runs[1], cov and cov[-1], why and why[1]

    tmp = OUT / f'tmp{os.getpid()}'
    tmp.mkdir(exist_ok=True)
    failed = 0
    with ThreadPoolExecutor(JOBS) as pool:
        for t, code, runs, cov, why in pool.map(one, names):
            failed += bool(code)
            print(f'{"CRASH" if code else "ok   "} {t:18} runs {runs} cov {cov}' + (f'  {why}' if code else ''), flush=True)
    shutil.rmtree(tmp, ignore_errors=True)
    print(f'{len(names)} targets, {failed} crashed')
    return int(failed > 0)


def again(files):
    bad, exes = 0, targets()
    for f in files:
        t = Path(f).name.split('-')[0]
        r = subprocess.run([str(exes[t]), f], env=environment(t), capture_output=True, text=True, errors='replace')
        bad += bool(r.returncode)
        print('CRASH' if r.returncode else 'ok   ', f)
    return int(bad > 0)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('what', choices=['build', 'run', 'again'])
    ap.add_argument('-s', type=int, default=5)
    ap.add_argument('names', nargs='*')
    a = ap.parse_args()
    sys.exit(build(a.names) if a.what == 'build' else run(a.names, a.s) if a.what == 'run' else again(a.names))
