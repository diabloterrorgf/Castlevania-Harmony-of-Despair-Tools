"""Differential fuzzer for the copy-ports: a port against the game's generated original on random inputs.

For every function of the port files below (or the named ones) it takes the port's body from the source and the
original's from a generated tree, and builds one program (port_fuzz.cpp) that runs both on two equal guest memories:
  - memory is made up page by page when touched: small numbers, item and character ids, the constants the original compares
    with, pointers, floats; the game's program (work/re/default_image.bin) where there is one, its zero data made up too;
  - every function they call is a fake that keeps its arguments and answers from the call's number, except small ones
    that call nothing (LEAF), which run as they are;
  - compared: every call (target, stack, the arguments the callee reads), how the run ends, every byte of memory, the answer
    and the kept registers. A difference only in what nobody should read is told as "soft"; a run that met a mod's or a
    package's data (port_notes.h) is counted as "ext".
The helpers the ports call (character rows, item ids, loot, icons, ...) are the real sources, in their state without mods:
there a port must do what the original does. What a mod changes is the feature's own test.

usage: port_fuzz.py GENTREE OUTDIR [--image FILE] [--runs N] [--seed N] [--ms N] [--jobs N] [--build-only | --no-build] [--upto ADDR]
                    [--from ADDR] [--mutate sub_X:OLD:NEW] [-v] [sub_X ...]
  GENTREE: a checkout with a current generated/ (gen_tree_state.py); exit 1 when a port differs and is not in KNOWN.
"""
import argparse
import concurrent.futures
import os
import pickle
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
HOD = os.path.normpath(os.path.join(HERE, '..', '..'))
REPO = os.path.normpath(os.path.join(HOD, '..', '..'))
PORT_FILES = ['items/items_walks.cpp', 'ports/chars_wide_gen.cpp', 'ports/chapters_gen.cpp', 'levelrules/levelrules_ports.cpp',
              'wideplace/wideplace_ports.cpp', 'ports/standin_first.cpp', 'bossroom/bossroom_game.cpp', 'ports/controls_page.cpp',
              'ports/enemyrec_loader.cpp', 'ports/compendium_page.cpp', 'ports/bestiary_ports.cpp', 'ports/book_cards.cpp',
              'grab/grab_ports.cpp', 'skeletons/skeletons_ports.cpp']
HELPERS = ['items/items.cpp', 'items/items_inv.cpp', 'items/items_decl.cpp', 'items/items_mastery.cpp', 'items/items_shots.cpp',
           'items/packrows.cpp', 'items/itemtable.cpp', 'items/icons.cpp', 'items/icons_game.cpp', 'items/loot.cpp',
           'items/loot_game.cpp', 'items/castas.cpp', 'items/wcat.cpp', 'items/wcat_game.cpp', 'items/shotcopies.cpp',
           'chars/equip.cpp', 'chars/rows.cpp', 'texts.cpp', 'chars/chars.cpp', 'textkeys.cpp', 'chars/groups.cpp', 'chars/groups_game.cpp', 'chars/sets.cpp', 'chars/sets_game.cpp',
           'chars/looks.cpp', 'chars/looks_net.cpp', 'chars/looks_stage.cpp', 'chars/notinstalled.cpp',
           'levelrules/levelrules.cpp', 'levelrules/needed.cpp', 'levelrules/admit.cpp', 'bossroom/bossroom.cpp', 'grab/grab.cpp',
           'levelrules/paths.cpp', 'spawn/spawn.cpp', 'bestiary.cpp', 'bestiary_seen.cpp', 'controls.cpp', 'enemyrec.cpp',
           'dlcvar.cpp', 'clones.cpp',
           'ports/chapters.cpp', 'ports/savefile.cpp', 'ports/save_meta.cpp', 'ports/loading_page.cpp',
           'ports/chapter_unlocks.cpp', 'ports/filetable.cpp', 'ports/guestroom.cpp', 'ports/stagelist.cpp', 'survivalarena.cpp',
           'ids/uuid.cpp', 'ids/json_min.cpp', 'ids/registry.cpp']
LEAF_LINES = 160
# Ports that make other calls than the original on purpose: their callees leave the memory alone (-quiet).
OTHER_CALLS = {'sub_82403560', 'sub_82403AF8', 'sub_8240CFD0', 'sub_823E75A8', 'sub_823FF438', 'sub_823FFBF0', 'sub_823FFFE0', 'sub_82400140', 'sub_82401228', 'sub_8247D6C8', 'sub_82598780',
               'sub_825B5568', 'sub_825B57D0', 'sub_8259CC08', 'sub_823F7178', 'sub_82593438', 'sub_823E6AF8', 'sub_8224D090'}
LEFT_OUT = {'sub_823E77C0'}  # not run: it calls through the widgets it was given, which made-up data has none of (controls_page.cpp)
MIN_RUNS = 20    # compared, for a function
MIN_PORTS = 247  # in PORT_FILES: fewer means DEF no longer finds them (a port taken out on purpose: lower it)
# Where a port meets what only a mod or a package brings (an extension item id, a package's rows, a
# chapter past 32), the run is counted as
# "ext", not compared: port_notes.h's functions do the port's work and note it.
NOTES = [('return hod::items::BuildId(t, base_word, index);', 'return pf::NoteBuild(t, base_word, index, hod::items::BuildId(t, base_word, index));'),
         ('return ::hod::items::BuildId(t, base_word, index);', 'return pf::NoteBuild(t, base_word, index, ::hod::items::BuildId(t, base_word, index));'),
         ('return hod::items::NextInKind(t, id);', 'return pf::NoteExt(hod::items::NextInKind(t, id));'),
         ('return hod::items::IndexIn(t, id, kbase);', 'return hod::items::IndexIn(t, pf::NoteExt(id), kbase);'),
         ('hod::items::IsExt(', 'pf::IsExt('), ('hod::enemyrec::Begin(', 'pf::BeginRecords('),
         ('hod::enemyrec::Assign(', 'pf::AssignRecord('), ('hod::net::wide::Soul(', 'pf::Soul('), ('hod::net::wide::Spot(', 'pf::Spot('), ('hod::stagelist::OpenDifficulty(', 'pf::OpenDifficulty('), ('hod::items::shots::TaughtSpell(', 'pf::TaughtSpell('), ('hod::items::inv::Bounded(', 'pf::Bounded('),
         ('hod::items::packrows::Count(', 'pf::PackCount('), ('hod::bestiary::CountKill(', 'pf::CountKill('),
         ('hod::bestiary::KillsOf(', 'pf::KillsOf('), ('hod::bestiary_ports::EntryIndex(', 'pf::EntryIndex('), ('hod::textbank::WordOfPackage(', 'pf::WordOfPackage('),
         ('hod::compendium_drops::Opened(', 'pf::Opened('),
         ('hod::invite::StateForBar(', 'pf::InviteStateForBar('), ('hod::invite::Window(', 'pf::InviteWindow('),
         ('hod::invite::OnlyRow(', 'pf::InviteOnlyRow('), ('hod::invite::Press(', 'pf::InvitePress('),
         ('hod::chapters::online::Pair(', 'pf::Pair('), ('hod::chaptermusic::StageKey(', 'pf::StageKey(')] + [('hod::chapters::%s(' % x, 'pf::Ch%s(' % x) for x in (
             'Load32', 'Store32', 'Load8', 'Store8')] + [('hod::chars::%s(' % x, 'pf::%s(' % x) for x in (
             'SetCurrentId', 'SetCurrentPosition', 'PutWideByte')]
# Differences that are meant: function -> (why, the kinds of difference that are: port_fuzz.cpp's KIND lines). Any other
# difference of the function, a crash or a hang fails the check. SOFT: in what nobody should read (Compare). '.': the
# port does other work, so this step says only that it runs; it is counted apart in the last line.
KNOWN = {
    'sub_82240970': ('the floor probe gets the whole position, not its low 16 bits (places past 32767, wideplace.h)',
                     r'^SOFT |call 82592868 \(lr 822409E8\)$|call \w+ \(lr 82240(9E8|A90)\): r[34]$|^HARD f1 at the end$'),
    'sub_82242F18': ('a chance past 16 bits stays instead of wrapping (loot_game.h HoldChance): its last word on the stack',
                     r'^SOFT stack'),
    'sub_82247990': ('written by hand: leftovers',
                     r'^SOFT '),
    'sub_822498E8': ('a pool whose members were not all made: its two counts follow the list (standin.h TrimPool)',
                     r'^HARD word r3\+(D4|DC)$'),
    'sub_8224D090': ('room for a longer portrait path (enemyrec.h) and a longer package number (packages.h)',
                     r'825FC4B0 \(lr 8224D(358|4D0)\): (r4|r11)$'),
    'sub_82285218': ('written by hand: leftovers',
                     r'^SOFT '),
    'sub_822C69F0': ('a pool whose members were not all made: its two counts follow the list (standin.h TrimPool)',
                     r'^HARD word r3\+(D4|DC)$'),
    'sub_8238F070': ('written by hand: no red-zone spill',
                     r'^SOFT '),
    'sub_823ADF68': ('written by hand: leftovers at the end',
                     r'^SOFT '),
    'sub_823E6AF8': ('the Controls page has a row more (controls_page.cpp): three words more in its block',
                     r'825FC4B0 \(lr 823E6B44\): r4$|^HARD word new 0\+A[48C]$'),
    'sub_823E6EB0': ('the Controls page has a row more',
                     r'823E7B28 \(lr 823E7330\): r4$|\(lr 823E7000\)$|^HARD word r3\+80$'),
    'sub_823E75A8': ('the Controls page has a row more: other draw calls',
                     r'.'),
    'sub_823F7178': ('the Compendium list has 12 bytes an entry, not 8 (bestiary_ports.h)',
                     r'^SOFT |825FC4B0 \(lr 823F7210\): r4$|^HARD end$|^HARD word (new \d+\+8|elsewhere)$'),
    'sub_823F82A0': ('the number of kills goes to the text call; r10 there is a left-over',
                     r'^SOFT |827551C0 \(lr 823F(842C|8968)\): r10$'),
    'sub_823FF438': ("a menu book card draws its own body (its calls and their arguments; the bodies are test_book_cards.cpp's)",
                     r'.'),
    'sub_823FFBF0': ("a menu book card draws its own body (its calls and their arguments; the bodies are test_book_cards.cpp's)",
                     r'.'),
    'sub_823FFFE0': ("a menu book card draws its own body (its calls and their arguments; the bodies are test_book_cards.cpp's)",
                     r'.'),
    'sub_82400140': ("a menu book card draws its own body (its calls and their arguments; the bodies are test_book_cards.cpp's)",
                     r'.'),
    'sub_82401228': ("a menu book card draws its own body (its calls and their arguments; the bodies are test_book_cards.cpp's)",
                     r'.'),
    'sub_824033C8': ("Host Lobby's form: no private places and any country, whatever the last team had (host_form.h); test_host_form.cpp",
                     r'^HARD word (r3\+(8[89A-F]|9[0-3])|elsewhere)$'),
    'sub_82403560': ("Host Lobby's form: the cursor steps over Private Slots and Country (host_form.h): its word, its move and its sound",
                     r'^SOFT .* at the end$|^HARD (a call more|call) (82403FE0 \(lr 824039D0\)|823DC270 \(lr 824039D8\))|^HARD ([rf]\d at the end|word (r3\+80|elsewhere))$'),
    'sub_82403AF8': ("Host Lobby's form: the two rows' widgets and arrows are left out (host_form.h): what a widget's draw and an arrow's get",
                     r'^SOFT |^HARD (missing )?call \w+ \(lr 82403(BB4|BEC|CC8|CE0|CE4|D0C)\)|^HARD ([rf]\d at the end|word (\w{8}|r3\+\w+|elsewhere))$'),
    'sub_8240CFD0': ('the page after Co-op has two rows, no Custom Match (match_page.h): the cursor\'s word, its move and its sound',
                     r'^SOFT .* at the end$|^HARD (a call more|call) (8240D620 \(lr 8240D1B8\)|823DC270 \(lr 8240D1C0\))|^HARD ([rf]\d at the end|word (r3\+3C|elsewhere))$'),
    'sub_824077B8': ('the stage start goes out with the whole chapter number behind it (char_tail.h, chapter_unlocks.h)',
                     r'^SOFT |82441518 \(lr 82407A5C\): (r1|r4|r5)$'),
    'sub_824073A0': ('the member loop is a host function: r6-r11 keep what they had',
                     r'^SOFT '),
    'sub_824095F0': ('the Multiplayer page has two rows, not three (no_live_party.cpp): where up and down wrap',
                     r'82409CC0 \(lr 824097F0\): r(4|11)$|^HARD word (r3\+38|elsewhere)$'),
    'sub_8240CB68': ('the member loop is a host function: r6-r11 keep what they had',
                     r'^SOFT '),
    'sub_8240FDA8': ('the record goes out with the chapter and the table version (char_tail.h, chapter_unlocks.h Send)',
                     r'^SOFT |82441518 \(lr 824100D4\): (r1|r4|r5|what r4)$'),
    'sub_82410AF8': ('the record goes out with the chapter and the table version (char_tail.h, chapter_unlocks.h Send)',
                     r'^SOFT |82441518 \(lr 82410C70\): (r1|r4|r5|what r4)$'),
    'sub_82479998': ('the loadout message is a host function: leftovers at the end',
                     r'^SOFT '),
    'sub_8247CA48': ('the whole chapter number waits in a free word of its stack (+88)',
                     r'^SOFT (stack$|call F0E0F5A5 \(lr 8247CAB0\): what r[79]$)'),
    'sub_8247CB18': ('the record goes out with the chapter and the table version (char_tail.h, chapter_unlocks.h Send)',
                     r'^SOFT |82441518 \(lr 8247D13C\): (r1|r4|r5|what r4)$|82401F10 \(lr 8247D234\): r9$'),
    'sub_8247D6C8': ('the record goes out with the chapter and the table version (char_tail.h, chapter_unlocks.h Send)',
                     r'^SOFT |82441518 \(lr 8247D844\): (r1|r4|r5|what r4)$|(f1|r3) at the end$'),
    'sub_8240F870': ('a new Survival room starts without the last room\'s stage row (survivalarena.cpp NewRoom)',
                     r'^HARD word elsewhere$'),
    'sub_82593438': ('the stage list is in package order: a higher chapter before this one does not end the search',
                     r'^SOFT |82599E00 \(lr 825935B8\): r[3-7]$|\(lr 825935B8\)$|\(lr 8259\w+\)'),
    'sub_82598780': ('asks the stage size again after the game (a stage smaller than the view is centred)',
                     r'^HARD a call more 82592(800|868) \(lr 82001234\)$|^HARD word r3\+[04]$'),
    'sub_8259CC08': ('the save is written in two parts (savefile.h)',
                     r'.'),
    'sub_825B5568': ('a full file table refuses the file (filetable.h)',
                     r'^SOFT |\(lr 825B5(6A8|6E8|740|754)\)|^HARD (word (elsewhere|FFFFFF\w\w)|f1 at the end)$'),
    'sub_825B57D0': ('a full file table refuses the file',
                     r'^SOFT |\(lr 825B5(8D8|900|944|95C|9C0|9D4)\)|^HARD (word (elsewhere|FFFFFF\w\w)|f1 at the end)$'),
}

DEF = re.compile(r'^(?:REX_HOOK_RAW|(?:HUB_)?PORT_FUNC|extern "C" REX_FUNC|CHARS_\w+|WIDE_\w+)\((?:openhod_(?:items|wide|port)_)?'
                 r'(sub_[0-9A-F]{8})\) \{\n(.*?)^\}\n', re.S | re.M)
CALL = re.compile(r'\b(\w+)\(ctx, base\)')


def index_tree(gen, cache):
    import glob
    files = sorted(glob.glob(os.path.join(gen, '*_recomp.*.cpp')))
    key = [(f, os.path.getmtime(f)) for f in files]
    if os.path.exists(cache):
        k, d = pickle.load(open(cache, 'rb'))
        if k == key:
            return d
    d = {}
    for f in files:
        t = open(f, encoding='utf8').read()
        for m in re.finditer(r'^DEFINE_REX_FUNC\((\w+)\) \{\n(.*?)^\}\n', t, re.S | re.M):
            d[m.group(1)] = m.group(2)
    pickle.dump((key, d), open(cache, 'wb'))
    return d


def instrument(body, cover):
    """Every goto counts a step (an endless loop ends the run); every label of the original counts as reached."""
    body = re.sub(r'\bgoto (\w+);', r'{ PF_STEP(); goto \1; }', body)
    n = [0]

    def label(m):
        n[0] += 1
        return '%s PF_COV(%d);' % (m.group(0), n[0] - 1)
    if cover:
        body = re.sub(r'^(\w+):$', label, body, flags=re.M)
    return body, n[0]


def source(f):
    """A port file with its copied bodies (ports/*.inc, included inside the functions) in place."""
    d = os.path.dirname(os.path.join(HOD, f))
    return re.sub(r'^#include "([\w./]+\.inc)"[^\n]*\n', lambda m: open(os.path.join(d, m.group(1)), encoding='utf8').read()
                  if os.path.exists(os.path.join(d, m.group(1))) else m.group(0), open(os.path.join(HOD, f), encoding='utf8').read(),
                  flags=re.M).replace('\nKILL_PORT_FUNC {', '\nPORT_FUNC(sub_82247990) {')  # (bestiary_ports.cpp's own name for it)


VOLATILE = 0x7F8 | 0x3FFE << 16  # r3-r10, f1-f13


def live_in(name, tree, memo):
    """The argument registers (bit n: rn, bit 16 + n: fn) a function may read before it writes them, on any path, its
    callees' included: what a caller has to have right."""
    if name in memo:
        return memo[name]
    memo[name] = 0  # (a recursion adds nothing of its own)
    steps, label = [], {}  # (reads, writes, successors by label, falls through)
    for line in tree.get(name, '').split('\n'):
        s = line.strip()
        if not s or s.startswith('//'):
            continue
        m = re.match(r'(\w+):$', s)
        if m:
            label[m.group(1)] = len(steps)
            continue
        goes = re.findall(r'goto (\w+);', s)
        m = re.search(r'(\w+)\(ctx, base\);', s)
        if m and not m.group(1).startswith('REX_'):
            n = m.group(1)
            steps.append((live_in(n, tree, memo), 0 if n.startswith('__') else VOLATILE, [], 'return' not in s))
            continue
        if 'INDIRECT_FUNC' in s:
            steps.append((0x38, VOLATILE, [], True))
            continue
        w = re.match(r'ctx\.([rf])(\d+)\.\w+ = (.*)$', s)
        reads = 0
        for k, n in re.findall(r'ctx\.([rf])(\d+)\b', w.group(3) if w else s):
            reads |= 1 << int(n) + (16 if k == 'f' else 0)
        steps.append((reads & VOLATILE, 1 << int(w.group(2)) + (16 if w.group(1) == 'f' else 0) if w else 0, goes,
                      not re.match(r'(goto \w+|return\b.*);', s)))
    live = [0] * (len(steps) + 1)
    changed = True
    while changed:
        changed = False
        for i in range(len(steps) - 1, -1, -1):
            reads, writes, goes, falls = steps[i]
            out = live[i + 1] if falls else 0
            for g in goes:
                out |= live[label[g]] if g in label else 0
            v = reads | out & ~writes
            if v != live[i]:
                live[i], changed = v, True
    memo[name] = live[0] & VOLATILE
    return memo[name]


def write(path, text):
    if os.path.exists(path) and open(path, encoding='utf8').read() == text:
        return
    open(path, 'w', encoding='utf8', newline='\n').write(text)


def tool_env():
    vs = r'C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat'
    out = subprocess.run('"%s" >nul && set' % vs, shell=True, capture_output=True, text=True).stdout
    env = dict(l.split('=', 1) for l in out.splitlines() if '=' in l)
    return env


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('gentree')
    ap.add_argument('out')
    ap.add_argument('names', nargs='*')
    ap.add_argument('--image', default=os.path.join(REPO, '..', '..', '..', 'work', 're', 'default_image.bin'))
    ap.add_argument('--sdk', default=os.path.join(REPO, '..', 'sdk-gfx', 'win-amd64'))
    ap.add_argument('--llvm', default=os.environ.get('LLVM_BIN') or os.path.join(
        REPO, '..', '..', '..', 'toolchain', 'clang+llvm-22.1.8-x86_64-pc-windows-msvc', 'bin'))
    ap.add_argument('--runs', type=int, default=3000)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--ms', type=int, default=5000, help='the longest a function runs')
    ap.add_argument('--jobs', type=int, default=4)
    ap.add_argument('--build-only', action='store_true')
    ap.add_argument('--no-build', action='store_true')
    ap.add_argument('--from', dest='first', default='0')
    ap.add_argument('--upto', default='F')
    ap.add_argument('--mutate', metavar='sub_X:OLD:NEW', help='put NEW for the first OLD in that port: it must be found (a check of the check)')
    ap.add_argument('--write-reached', action='store_true', help='write reached.txt from this run')
    ap.add_argument('-v', action='store_true')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    exe = os.path.join(a.out, 'port_fuzz.exe')
    tree = index_tree(os.path.join(a.gentree, 'generated', 'default'), os.path.join(a.out, 'tree.pickle'))
    ports = {}
    for f in PORT_FILES:
        for m in DEF.finditer(source(f)):
            ports.setdefault(m.group(1), f)
    names = [n for n in sorted(ports) if n in tree and n not in LEFT_OUT and a.first <= n[4:] <= a.upto and (not a.names or n in a.names)]
    if not os.path.exists(a.image):
        print('port_fuzz: no %s: made-up words stand for the game\'s program too' % a.image)
    if not a.no_build:
        build(a, exe, tree, ports)
    if a.build_only:
        return 0

    env = dict(os.environ, PATH=os.path.abspath(os.path.join(a.sdk, 'bin')) + os.pathsep + os.environ['PATH'])
    env.pop('HOD_FEATURE_DATA', None)  # (a folder of mod data the helpers would read)

    def run(n, again=False, ms=None):
        ms = ms or a.ms
        runs = min(a.runs, 1000) if n in KNOWN else a.runs  # (KNOWN's kinds are those of the first 1000)
        cmd = [exe, a.image if os.path.exists(a.image) else '-', str(runs), str(a.seed), n, '-ms', str(ms)] + (['-v'] if a.v else []) + (['-quiet'] if n in OTHER_CALLS else [])
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=60 + ms // 1000, env=env)
        except subprocess.TimeoutExpired:
            return n, 1, '%s TIMEOUT' % n
        text = ''.join(l for l in re.sub(r'\d{4}-\d\d-\d\d [\d:.]+ \w \w+ .*\n', '\n', r.stdout).splitlines(True) if l.strip() and not l.startswith('log: ')).strip()  # (without the log)
        if r.returncode not in (0, 1, 3):
            text += ' CRASH %08X' % (r.returncode & 0xFFFFFFFF)
        if 'HANGS' in text and not again:  # (a stall of the PC looks the same: once more)
            return run(n, True, ms)
        if ms == a.ms and fewer(n, text):
            return run(n, again, 20 * a.ms)  # (a busy PC does few runs in the time: the full number before it counts)
        return n, r.returncode, text
    # how many places of the original a function's runs reached when the list was written (--write-reached): far fewer now
    # means the made-up data no longer gets past its first tests
    path = os.path.join(HERE, 'reached.txt')
    reached = {l.split()[0]: int(l.split()[1]) for l in open(path, encoding='utf8')} if os.path.exists(path) else {}

    def fewer(n, text):
        cov = re.search(r'labels (\d+)/(\d+)', text)
        return bool(cov) and not a.names and int(cov.group(1)) < reached.get(n, 0) * 7 // 10
    bad = 0
    with concurrent.futures.ThreadPoolExecutor(a.jobs) as ex:
        for n, rc, text in ex.map(run, names):
            kinds = re.findall(r'^  KIND (.*)$', text, re.M)
            why, meant = KNOWN.get(n, ('', '$^'))
            new = [k for k in kinds if not re.search(meant, k)]
            m = re.search(r'runs (\d+) .* ext (\d+)', text)
            text = '\n'.join(l for l in text.splitlines() if not l.startswith('  KIND ') or a.v)
            if rc == 1 and kinds and not new:
                text += '  (meant: %s)' % why
            elif rc:
                bad += 1
                text += ''.join('\n  NEW: %s' % k for k in (new if a.v else new[:12]))
            cov = re.search(r'labels (\d+)/(\d+)', text)
            if fewer(n, text):
                bad += 1
                text += '  REACHES LESS THAN BEFORE (%d, reached.txt)' % reached[n]
            if cov and a.write_reached:
                reached[n] = int(cov.group(1))
            if m and int(m.group(1)) - int(m.group(2)) < MIN_RUNS:
                bad += 1
                text += '  TOO FEW RUNS COMPARED'
            print(text, flush=True)
    if a.write_reached:
        write(path, ''.join('%s %d\n' % kv for kv in sorted(reached.items())))
    loose = [n for n in names if KNOWN.get(n, ('', ''))[1] == '.']
    print('port_fuzz: %d functions, %d differ (%d do other work on purpose and are not compared; %d meant differences)' % (
        len(names), bad, len(loose), len([n for n in names if n in KNOWN]) - len(loose)))
    gone = [n for n in ports if n not in tree]
    if gone:
        print('port_fuzz: not in the generated tree: %s' % ' '.join(gone))
        return 1
    if len(ports) < MIN_PORTS:
        print('port_fuzz: only %d ports found in the sources, at least %d expected (MIN_PORTS)' % (len(ports), MIN_PORTS))
        return 1
    print('port_fuzz: %d failed' % bad if bad else 'port_fuzz: ok')   # (end_line.py: the last line is the result)
    return 1 if bad else 0


def build(a, exe, tree, ports):
    allp = sorted(n for n in ports if n in tree)
    called = set()
    tus = []
    port_text = []
    # the ports, file by file
    for i, f in enumerate(PORT_FILES):
        text = instrument(source(f), False)[0]

        def port(m):
            body = m.group(2)
            if a.mutate and a.mutate.startswith(m.group(1) + ':'):
                old, new = a.mutate.split(':')[1:]
                assert old in body, a.mutate
                body = body.replace(old, new, 1)
            return 'extern "C" REX_FUNC(port_%s) {\n%s}\n' % (m.group(1), body)
        text = DEF.sub(port, text)
        for x, y in NOTES:
            text = text.replace(x, y)
        text = re.sub(r'Compare<u32>\((ctx\.r\d+\.u32), hod::chapters::kMax,', r'Compare<u32>(\1, pf::ChapterBound(\1),', text)
        text = re.sub(r'^#include "(?:(?:\.\./)*generated/default/[^"]*|harmonyrecomp_funcs\.h|[^"]*gen_harness\.h|[^"]*_callees\.h)"[^\n]*\n', '', text, flags=re.M)
        text = re.sub(r'^#include "((?:\.\./)[^"]*|[\w/]+\.(?:h|inc))"', lambda m: '#include "%s"' % os.path.normpath(
            os.path.join(HOD, os.path.dirname(f), m.group(1))).replace('\\', '/')
            if os.path.exists(os.path.join(HOD, os.path.dirname(f), m.group(1))) else m.group(0), text, flags=re.M)
        text = re.sub(r'^#define PORT_FUNC\(name\)[^\n]*\n', '', text, flags=re.M)
        called.update(n for n in CALL.findall(text) if re.match(r'sub_|__save|__rest|Hod', n))
        port_text.append(text)
        called.update(re.findall(r'\bsub_[0-9A-F]{8}\b', re.sub(r'//[^\n]*', '', text)))
        tus.append(('ports_%d.cpp' % i, '#include "%s/port_notes.h"\n#include "decls.inc"\n' % HERE.replace('\\', '/') + text))
    # the originals and the table of cases
    cases, orig = [], []
    for n in allp:
        body = tree[n]
        dic = sorted({int(x, 0) for x in re.findall(r'^\t// cmpl?[wdhb]+i? +cr\d,r\d+,(-?\w+)$', body, re.M) if re.match(r'-?\d', x)})
        body, labels = instrument(body, True)
        called.update(CALL.findall(body))
        orig.append('GEN_FUNC(%s) {\n%s}\n' % (n, body))
        if dic:
            orig.append('extern const i32 dict_%s[] = {%s};\n' % (n, ', '.join(map(str, dic))))
        cases.append((n, labels, len(dic)))
    real = {n for n in called if n in tree and (n.startswith('__') or not CALL.search(tree[n]) and 'INDIRECT' not in tree[n]
                                               and tree[n].count('\n') <= LEAF_LINES and 'reserved' not in tree[n])}
    head = '#include "%s/port_fuzz.h"\n' % HERE.replace('\\', '/')
    helper_text = ''.join(open(os.path.join(HOD, h), encoding='utf8').read() for h in HELPERS)
    port_text = ''.join(port_text)
    called |= set(re.findall(r'\b(sub_[0-9A-F]{8})\b', helper_text))
    defined = set(re.findall(r'^(?:REX_HOOK_RAW|PORT_FUNC|extern "C" REX_FUNC)\((\w+)\) \{', helper_text, re.M))
    decl = ''.join('extern "C" REX_FUNC(%s);\n' % n for n in sorted(called))
    hooks = sorted(set(re.findall(r'\b(HodHook_\w+)\(', ''.join(tree[n] for n in allp))))
    hook_args = {h: max(m.count(',') + 1 for m in re.findall(h + r'\(([^)]*)\)', ''.join(tree[n] for n in allp))) for h in hooks}
    noop = ''.join('static void %s(%s) {}\n' % (h, ', '.join(['PPCRegister&'] * hook_args[h])) for h in hooks)
    decl += ''.join('extern "C" REX_FUNC(__imp__%s);\n' % n for n in sorted(set(re.findall(r'\b__imp__(sub_\w+)\b', port_text))))
    write(os.path.join(a.out, 'decls.inc'), decl)
    k = max(1, len(orig) // 6)
    for i in range(0, len(orig), k):
        part = ''.join(orig[i:i + k])
        tus.append(('orig_%d.cpp' % (i // k), head + decl + noop + part))
    fakes = [head, decl]
    for n in sorted(called):
        weak = '__attribute__((weak)) ' if n in defined else ''
        if n in real:
            fakes.append('extern "C" %sREX_FUNC(%s) {\n%s}\n' % (weak, n, instrument(tree[n], False)[0]))
        elif re.match(r'sub_', n):
            fakes.append('extern "C" %sREX_FUNC(%s) { pf::Fake(0x%s, ctx, base); }\n' % (weak, n, n[4:]))
        else:
            import zlib
            fakes.append('extern "C" REX_FUNC(%s) { pf::Fake(0x%08X, ctx, base); }  // (the fork\'s: %s)\n' % (
                n, zlib.crc32(n.encode()) | 0xF0000000, n))
    for n in sorted(set(re.findall(r'\b__imp__(\w+)\b', helper_text + port_text)) | {'XGetLanguage'}):
        if '__imp__' + n in called:
            continue
        if n in allp:  # a port that ends in the game's function
            fakes.append('GEN_FUNC(%s);\nextern "C" REX_FUNC(__imp__%s) { gen_%s(ctx, base); }\n' % (n, n, n))
            continue
        fakes.append('extern "C" REX_FUNC(__imp__%s) { pf::Fake(0x%s, ctx, base); }\n' % (n, n[4:] if n[:4] == 'sub_' else 'FFFF0001'))
    for n in sorted(set(re.findall(r'\bopenhod_wide_(sub_[0-9A-F]{8})\b', helper_text))):
        fakes.append('extern "C" REX_FUNC(port_%s);\nextern "C" REX_FUNC(openhod_wide_%s) { port_%s(ctx, base); }\n' % (n, n, n))
    tus.append(('fakes.cpp', ''.join(fakes)))
    entry = {n: 'port_' + n for n in allp}
    for kind, n in re.findall(r'^(REX_HOOK_RAW\(|extern "C" REX_FUNC\(openhod_port_)(sub_[0-9A-F]{8})\) \{', helper_text, re.M):
        if n in entry:  # a hook around the port (skill sets, slot groups): the two together are what the game runs
            entry[n] = ('helper_hook_' if kind[0] == 'R' else 'openhod_port_') + n
    t = [head]
    for n, _, d in cases:
        t.append('GEN_FUNC(%s);\nextern "C" REX_FUNC(%s);\n' % (n, entry[n]) + ('extern const i32 dict_%s[];\n' % n if d else ''))
    t.append('namespace pf {\nconst Case kCases[] = {\n')
    for n, labels, d in cases:
        t.append('    {"%s", gen_%s, %s, %d, %s, %d},\n' % (n, n, entry[n], labels, 'dict_' + n if d else 'nullptr', d))
    memo = {}
    args = [(n, live_in(n, tree, memo)) for n in sorted(called) if n in tree and n.startswith('sub_')]
    t.append('};\nconst Args kArgs[] = {%s};\nconst unsigned kArgsCount = %d;\n' % (
        ', '.join('{0x%s, 0x%Xu}' % (n[4:], m) for n, m in args), len(args)))
    t.append('const unsigned kCaseCount = %d;\n}  // namespace pf\n' % len(cases))
    tus.append(('cases.cpp', ''.join(t)))
    print('port_fuzz: %d ports, %d callees (%d run as they are)' % (len(allp), len(called), len(real)))
    for fn, text in tus:
        write(os.path.join(a.out, fn), text)
    env = tool_env()
    cxx = [os.path.join(a.llvm, 'clang-cl.exe'), '/nologo', '/std:c++latest', '/EHsc', '/O1', '/MD', '/W0', '/c',
           '/DNOMINMAX', '/DWIN32_LEAN_AND_MEAN', '/DREX_PHYSICAL_OFFSET_IN_CODE=0', '/DHOD_PORT_TEST', '/DHOD_PORT_FUZZ',
           '/I', os.path.join(a.sdk, 'include'), '/I', HOD, '/FI', os.path.join(HERE, 'port_fuzz.h')]
    srcs = [os.path.join(a.out, fn) for fn, _ in tus] + [os.path.join(HERE, 'port_fuzz.cpp'), os.path.join(HERE, 'fuzz_host.cpp')]
    srcs += [os.path.join(HOD, h) for h in HELPERS]
    # an object is made again when its source, any header of the fork, the SDK or the command line changed
    newest_h = max(os.path.getmtime(os.path.join(d, f)) for d, _, fs in os.walk(HOD) for f in fs
                   if f.endswith(('.h', '.inc')) and f != 'port_notes.h')
    stamp = os.path.join(a.out, 'command.txt')
    write(stamp, '\n'.join(cxx + [str(os.path.getmtime(os.path.join(a.sdk, 'lib', 'rexkernel.lib')))]))
    newest_h = max(newest_h, os.path.getmtime(stamp))

    def compile_one(s):
        o = os.path.join(a.out, os.path.relpath(s, HOD).replace('\\', '_').replace('..', '').replace(':', '') + '.obj') \
            if s.startswith(HOD) else s + '.obj'
        mine = os.path.getmtime(os.path.join(HERE, 'port_notes.h')) if os.path.basename(s).startswith('ports_') else 0
        if os.path.exists(o) and os.path.getmtime(o) > max(os.path.getmtime(s), newest_h, mine):
            return o, 0, ''
        r = subprocess.run(cxx + [s, '/Fo' + o], env=env, capture_output=True, text=True)
        return o, r.returncode, r.stdout + r.stderr
    with concurrent.futures.ThreadPoolExecutor(a.jobs) as ex:
        res = list(ex.map(compile_one, srcs))
    for o, rc, text in res:
        if rc:
            print('\n'.join([l for l in text.splitlines() if 'error' in l][:12]))
    if any(rc for _, rc, _ in res):
        sys.exit('port_fuzz: compile failed')
    r = subprocess.run([os.path.join(a.llvm, 'clang-cl.exe'), '/nologo', '/MD'] + [o for o, _, _ in res] + ['/Fe' + exe, os.path.join(a.sdk, 'lib', 'rexkernel.lib'), os.path.join(a.sdk, 'lib', 'rexbase.lib'), os.path.join(a.sdk, 'lib', 'rexppc.lib'), 'shell32.lib', 'ole32.lib', 'bcrypt.lib',
                       '/link', '/errorlimit:0'],
                       env=env, capture_output=True, text=True)
    if r.returncode:
        lines = sorted(set(re.sub(r'^.*?(undefined symbol|duplicate symbol)', r'\1', l) for l in (r.stdout + r.stderr).splitlines() if 'symbol' in l))
        print('\n'.join(lines[:90]))
        sys.exit('port_fuzz: link failed')


if __name__ == '__main__':
    sys.exit(main())
