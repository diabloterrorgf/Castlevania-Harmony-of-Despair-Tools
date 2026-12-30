'use strict';
// The Script tab of the Enemy Maker's AI page: the enemy's behaviour in Lua (after enemies_ai.js and enemies_timeline.js; the
// editor itself: luaedit.js; server: enemymaker.py ai_script, ai_convert, ai_read, script_words). ai = {mode, level: "lua", lua,
// anims, converted_from}. An AI from before (level "script", the old language) is shown in Lua and stays as it was until the
// text is changed; its old text is then kept in converted_from. The three pages without code show their Lua too, and a script
// opens in one of them when that page can show all of it: else the page says which line it can't, and nothing is changed.
const LUA = { ed: null, view: null, own: null, words: null, conv: {}, last: null, cant: null, tok: 0, names: {}, map: false, old: false, busy: '' };
const luaWho = () => (S.cur ? S.cur.id : null);
const luaLevel = (ai) => !!ai && (ai.level === 'lua' || ai.level === 'script');
const PAGE_NAMES = { rules: 'Rules', graph: 'State machine', timeline: 'Timeline' };

function luaSlug() { const t = String((S.cur && S.cur.name) || '').toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, ''); return /^[a-z]/.test(t) ? t.slice(0, 24) : 'enemy'; }
// the animations' names as a script gives them (hodlib/enemylua.py anim_names: keep both the same)
function luaAnims(list) {
  const out = [];
  (list || []).forEach((a, i) => {
    let n = String((a && a.name) || '').toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '');
    n = !n ? `animation_${i}` : /^[a-z]/.test(n) ? n : 'a_' + n;
    let k = n;
    for (let m = 2; out.includes(k); m++) k = `${n}_${m}`;
    out.push(k);
  });
  return out;
}
function luaReq(more) {
  const e = S.cur, own = e.kind === 'own';
  return Object.assign({ base: own ? 'own' : e.base || '', mode: aiOf().mode, sounds: e.sounds || [], gravity: typeof e.gravity === 'number' ? e.gravity : null },
    own ? { own: { name: e.name, own: e.own } } : {}, more);
}
function luaNames() {
  const e = S.cur || {}, n = LUA.names[e.kind === 'own' ? 'own' : e.base] || {};
  const anims = e.kind === 'own' ? luaAnims((e.own || {}).anims) : n.anims || [];
  return { anims, shots: e.kind === 'own' ? aiOwnShots() : [], sounds: (e.sounds || []).map((s) => s.name), settings: n.settings || [] };
}
async function luaWords() {
  if (LUA.words) return LUA.words;
  try { LUA.words = await post('/api/enemylib/script_words', { kind: 'enemy' }); } catch (err) { return null; }
  for (const ed of [LUA.ed, LUA.view, LUA.own]) if (ed) ed.words(LUA.words);
  $('lua-example').innerHTML = '<option value="">Start from an example…</option>' + LUA.words.examples.map((x) => `<option value="${esc(x.id)}" title="${esc(x.what)}">${esc(x.name)}</option>`).join('');
  luaRef();
  return LUA.words;
}

// ---------------------------------------------------------------- an AI from before, as Lua
const convKey = (ai) => JSON.stringify([S.cur.base || '', ai.level === 'script' ? ai.script : ai[ai.level], S.cur.kind === 'own' ? [luaAnims((S.cur.own || {}).anims), aiOwnShots()] : 0, (S.cur.sounds || []).map((s) => s.name), luaSlug()]);
async function luaOf(ai) {   // -> { lua, notes } or { error_text, line }
  const k = convKey(ai);
  if (!LUA.conv[k]) {
    const p = post('/api/enemylib/ai_convert', luaReq({ id: luaSlug(), ai: { mode: 'replace', level: ai.level, [ai.level]: ai[ai.level] } })).catch((err) => ({ error_text: err.message, line: 0, failed: true }));
    if (Object.keys(LUA.conv).length > 40) LUA.conv = {};
    LUA.conv[k] = p;
    p.then((r) => { if (r.failed) delete LUA.conv[k]; });
  }
  return LUA.conv[k];
}
async function luaRender(own) {
  luaCantRender(own);   // (first: it drops a note that belongs to another enemy or an older text)
  const ai = aiOf(), who = luaWho(), show = own && luaLevel(ai) && !LUA.cant;
  $('ai-as-lua').classList.toggle('hidden', !own || luaLevel(ai) || !!LUA.cant);
  if (own) luaWords();
  if (!show) { if (own && !luaLevel(ai) && $('ai-as-lua').open) luaView(); return; }
  let text = ai.lua || '', old = false, banner = '';
  if (ai.level === 'script') {
    const had = ai.script || '';
    if (had.trim()) {
      if (LUA.shown !== who) { LUA.old = false; $('ai-text').value = ''; $('ai-text').readOnly = true; LUA.ed.refresh(); }   // (never another enemy's text to type into)
      const r = await luaOf(ai);
      if (luaWho() !== who || aiOf() !== ai || ai.level !== 'script' || ai.script !== had) return;
      if (r.lua) {
        text = r.lua;
        banner = r.notes && r.notes.length ? 'Read from the old language. Worth knowing: ' + r.notes.map((n) => `line ${n.line} of the old text: ${esc(n.text)}`).join('; ') + '.' : '';
      } else {   // (a draft the old language could not read: shown as it is, to mend or to start anew)
        old = true; text = had;
        banner = `This is the old language, and it has a mistake, so it can't be turned into Lua yet: ${esc(r.error_text || '')}. Mend it here, or ` +
          '<button type="button" class="small" id="lua-anew">start anew in Lua</button> (this text stays in it as a comment).';
      }
    } else text = '';
  }
  LUA.old = old; LUA.shown = who;
  $('ai-text').readOnly = false;
  $('lua-banner').innerHTML = banner; $('lua-banner').classList.toggle('hidden', !banner);
  if ($('lua-anew')) $('lua-anew').onclick = luaAnew;
  LUA.ed.words(old ? {} : LUA.words || {});
  if ($('ai-text').value !== text) { $('ai-text').value = text; LUA.ed.refresh(); }
  $('lua-empty').classList.toggle('hidden', !!text.trim());
}
function luaAnew() {
  const ai = aiOf(), was = ai.script || '';
  luaSet(`-- What it was in the old language:\n${was.split('\n').map((l) => '--   ' + l).join('\n')}\n\nlocal enemy = hod.enemy("${luaSlug()}")\n\nenemy.states.start = function(me)\n  me:stop()\nend\n`);
}
// the person's text: from now on the AI is Lua (its text from before is kept until the old way is gone)
function luaSet(text) {
  const ai = aiOf();
  if (ai.level === 'script' && (ai.script || '').trim()) ai.converted_from = ai.script;
  if (ai.level !== 'lua') delete ai.script;
  ai.level = 'lua'; ai.lua = text;
  if (S.cur.kind === 'own') ai.anims = luaAnims((S.cur.own || {}).anims); else delete ai.anims;
  changed(true);
}
$('ai-text').addEventListener('input', () => {
  const ai = aiOf();
  if (LUA.old) { ai.script = $('ai-text').value; changed(false); return; }
  if (ai.level !== 'lua') { const t = $('ai-text'), a = t.selectionStart, b = t.selectionEnd; luaSet(t.value); t.setSelectionRange(a, b); return; }
  ai.lua = $('ai-text').value;
  if (S.cur.kind === 'own') ai.anims = luaAnims((S.cur.own || {}).anims);
  $('lua-empty').classList.toggle('hidden', !!ai.lua.trim());
  changed(false);
});

// ---------------------------------------------------------------- checked, and run in the preview's room at once
async function luaCheck() {   // (enemies_ai.js aiCheck calls it for the Script tab; false: it is still the old language there)
  const ai = aiOf(), tok = ++AI.tok, who = luaWho();
  let lua = ai.lua || '';
  if (ai.level === 'script') {
    if (!(ai.script || '').trim()) lua = '';
    else { const r = await luaOf(ai); if (!r.lua) { if (tok === AI.tok) luaList([]); return false; } lua = r.lua; }
  }
  if (tok !== AI.tok) return true;
  if (!lua.trim()) { LUA.last = null; LUA.ed.problems([]); luaList([]); AI.trace = null; $('ai-status').textContent = 'Nothing here yet: pick an example, or write its first state.'; $('ai-status').className = 'small muted'; $('ai-status').style.color = ''; return true; }
  let r;
  try { r = await post('/api/enemylib/ai_script', luaReq(Object.assign({ lua, seconds: 10 }, simWorld()))); } catch (err) {
    if (tok === AI.tok) { $('ai-status').textContent = err.message; $('ai-status').className = 'small err'; }
    return true;
  }
  if (tok !== AI.tok || luaWho() !== who) return true;
  simSheets();
  LUA.last = r;
  if (LUA.cant) luaCantRender(true);   // (its picture of the states)
  if (r.names) LUA.names[S.cur.kind === 'own' ? 'own' : S.cur.base] = r.names;
  const list = r.problems.slice(), errors = list.filter((p) => p.level === 'error').length;
  if (r.stopped != null) {   // (a mistake only the run finds)
    const why = (r.log || []).find((l) => /: state "/.test(l)) || (r.log || [])[0] || '', m = /[^\s:]+:(\d+): (.*)$/.exec(why);
    list.push({ line: m ? +m[1] : 0, level: 'error', text: `after ${r.stopped} s it stopped: ${m ? m[2] : why}` });
  }
  if (!errors && r.game && !r.game.ok) list.push({ line: r.game.line || 0, level: 'game', text: r.game.text });
  if (r.steps > 100000) list.push({ line: 0, level: 'warning', text: `it does a lot of work in one frame (${r.steps} steps; at 200000 it is stopped): look for a loop that could be shorter` });
  LUA.ed.problems(list); luaList(list, r);
  const st = $('ai-status'), n = (r.outline || []).length;
  st.style.color = '';
  st.className = 'small ' + (errors || r.stopped != null ? 'err' : 'ok');
  st.textContent = errors ? `Problem: ${errors} mistake${errors > 1 ? 's' : ''}, listed under the script. The preview waits until ${errors > 1 ? 'they are' : 'it is'} mended.`
    : r.stopped != null ? 'Problem: it stops while it runs, see the list under the script.' : `OK: ${n} state${n === 1 ? '' : 's'}.` + (r.no_preview ? ' No preview: ' + r.no_preview : '');
  if (errors) AI.trace = null;
  else if (r.trace && r.trace.length) {
    AI.trace = r.trace; AI.t0 = performance.now();
    AI.sim = { room: r.room, character: r.character, box: r.box, playerPos: r.player_pos, states: [], bg: null };
    simNote();
  } else AI.trace = null;
  if (LUA.map) luaMapDraw();
  if (typeof gpRender === 'function') gpRender();
  return true;
}
function luaList(list, r) {
  const li = (p) => `<li class="${p.level}"${p.line > 0 ? ` data-line="${p.line}"` : ''}><b>${p.level === 'game' ? 'Preview only' : p.level === 'error' ? 'Mistake' : 'Look at this'}${p.line > 0 ? `, line ${p.line}` : ''}</b>${esc(p.text)}` +
    (p.level === 'game' ? '. The preview runs it, but the game can\'t yet: enemies are still built the old way there. It is saved, and can be played once this line says it in a simpler way (or a later OpenHoD can take it).' : '') + '</li>';
  let h = list.map(li).join('');
  if (r && !list.length) h = '<li class="good"><b>All right</b>Nothing wrong, and the game can run it.</li>';
  $('lua-list').innerHTML = h;
}
$('lua-list').addEventListener('click', (ev) => { const l = ev.target.closest('li[data-line]'); if (l) LUA.ed.go(+l.dataset.line); });
// (Preview in game, Test, Build: not while the game can't run it)
function luaBlocked() {
  const ai = S.cur && S.cur.ai, r = LUA.last;
  if (!ai || ai.level !== 'lua' || !ai.mode || ai.mode === 'original' || !r) return '';
  if (r.problems.some((p) => p.level === 'error')) return 'Its script has a mistake: mend it first';
  return r.game && !r.game.ok ? `The game can't run line ${r.game.line || '?'} of its script yet (the list under the script says why)` : '';
}

// ---------------------------------------------------------------- the pages without code, in Lua (read only)
async function luaView() {
  const ai = aiOf(), who = luaWho();
  if (!LUA.view) { LUA.view = LuaEdit($('ai-lua-text'), { kind: 'enemy' }); LUA.view.box.classList.add('ro'); if (LUA.words) LUA.view.words(LUA.words); }
  const r = await luaOf(ai);
  if (luaWho() !== who || aiOf() !== ai || luaLevel(ai)) return;
  $('ai-lua-text').value = r.lua || `-- ${r.error_text || 'nothing yet'}`;
  $('ai-lua-text').style.height = Math.min(420, 14 + 20 * Math.max(4, $('ai-lua-text').value.split('\n').length)) + 'px';
  LUA.view.refresh();
}
$('ai-as-lua').addEventListener('toggle', () => { if ($('ai-as-lua').open) luaView(); });
async function toLua() {   // "Change it in Lua"
  const ai = aiOf(), was = ai.level, r = await luaOf(ai);
  if (aiOf() !== ai || ai.level !== was) return;
  if (!r.lua) return status('Mend this first: ' + (r.error_text || 'nothing to turn into a script'), true);
  const had = ai.lua || (ai.script || '').trim();
  if (had && ai.lua !== r.lua && !confirm(`Replace the script you have with this one, made from your ${PAGE_NAMES[was].toLowerCase()}?`)) return;
  delete ai.script;
  luaSet(r.lua);
}
// a script in one of those pages: its own data again when nothing was changed, else read back; or it can't be shown there
async function luaOpen(to) {
  const ai = aiOf(), who = luaWho();
  const text = ai[ai.level], stay = () => luaWho() !== who || aiOf() !== ai || !luaLevel(ai) || ai[ai.level] !== text;   // (written on meanwhile: not that text's page)
  let lua = ai.lua || '';
  if (ai.level === 'script') { const r = (ai.script || '').trim() ? await luaOf(ai) : { lua: '' }; if (stay()) return; lua = r.lua || ''; }
  const go = (data) => {
    if (data) ai[to] = data;
    ai.level = to; LUA.cant = null;
    if (to === 'rules') ai.rules = ai.rules || { setup: [], rules: [] };
    if (to === 'graph') ai.graph = ai.graph || { states: [{ name: 'start' }] };
    if (to === 'timeline') { TL.ro = null; TL.sel = null; TL.phase = 0; TL.owner = who; tlOf(); }
    changed(true);
  };
  if (!lua.trim() && !(ai.script || '').trim()) return go();
  const has = ai[to] && ownFilled(ai[to]);
  if (has) {
    const same = await luaOf({ level: to, [to]: ai[to] });
    if (stay()) return;
    if (same.lua && same.lua === lua) return go();
  }
  let r;
  try { r = await post('/api/enemylib/ai_read', luaReq({ lua, to })); } catch (err) { r = { note: 'The script could not be read: ' + err.message, line: 0 }; }
  if (stay()) return;
  if (r[to]) return go(r[to]);
  LUA.cant = { to, note: r.note || r.error || 'This page can\'t show this script.', line: r.line || 0, lua, who, has };
  aiRender();
}
function luaCantRender(own) {
  const c = LUA.cant, ai = aiOf(), box = $('ai-cant');
  if (c && (c.who !== luaWho() || !own || !luaLevel(ai) || (ai.level === 'lua' && ai.lua !== c.lua))) LUA.cant = null;
  const on = LUA.cant;
  box.classList.toggle('hidden', !on);
  if (!on) { box.innerHTML = ''; return; }
  $('ai-script').classList.add('hidden');
  for (const b of $('ai-tabs').querySelectorAll('button')) b.classList.toggle('on', b.dataset.level === on.to);
  const o = (LUA.last && LUA.last.outline) || [];
  box.innerHTML = `<p>${esc(on.note)}</p>` + (on.to === 'graph' && o.length ? '<p class="muted small">Its states and where they lead, to look at:</p>' + luaMapSVG(o) : '') +
    `<div class="em-row"><button type="button" class="small primary" data-act="back">Back to the script${on.line ? `, line ${on.line}` : ''}</button>` +
    (on.has ? `<button type="button" class="ghost small" data-act="old" title="What you had on this page before">Show the ${PAGE_NAMES[on.to].toLowerCase()} you had instead</button>` : '') + '</div>';
}
$('ai-cant').addEventListener('click', (ev) => {
  const b = ev.target.closest('button[data-act]'), box = ev.target.closest('[data-line]'), c = LUA.cant;
  if (!c || (!b && !box)) return;
  if (b && b.dataset.act === 'old') {
    if (!confirm(`Go back to the ${PAGE_NAMES[c.to].toLowerCase()} you had? The enemy then does that again, and the script you see now is no longer used.`)) return;
    const ai = aiOf();
    if (ai.level === 'script' && (ai.script || '').trim()) ai.converted_from = ai.script;   // (written by hand before: kept)
    delete ai.script; LUA.cant = null; ai.level = c.to;   // (ai.lua stays beside it, as with every other page)
    return changed(true);
  }
  LUA.cant = null;
  aiRender();
  const line = box ? +box.dataset.line : c.line;
  setTimeout(() => line && LUA.ed.go(line), 60);
});

// ---------------------------------------------------------------- a picture of its states
function luaMapSVG(o) {
  const at = {}, col = [], by = Object.fromEntries(o.map((s) => [s.name, s]));
  const walk = [[o[0].name, 0]];
  while (walk.length) { const [n, d] = walk.shift(); if (at[n] || !by[n]) continue; (col[d] = col[d] || []).push(n); at[n] = [d, col[d].length - 1]; for (const t of by[n].to) walk.push([t, d + 1]); }
  const lost = o.filter((s) => !at[s.name]);
  if (lost.length) { col.push(lost.map((s) => s.name)); lost.forEach((s, i) => { at[s.name] = [col.length - 1, i]; }); }
  const bw = 128, bh = 28, gx = 52, gy = 18, H = Math.max(...col.map((c) => c.length)) * (bh + gy) + 16, W = col.length * (bw + gx) + 8;
  const pos = (n) => { const [c, r] = at[n], h = col[c].length * (bh + gy) - gy; return [10 + c * (bw + gx), (H - h) / 2 + r * (bh + gy)]; };
  let a = '';
  for (const s of o) for (const t of s.to) {
    const [x1, y1] = pos(s.name), [x2, y2] = pos(t);
    if (s.name === t) { a += `<path class="arr" d="M${x1 + bw - 26},${y1} c0,-14 18,-14 18,-1"/>`; continue; }
    const f = x2 > x1, sx = f ? x1 + bw : x1 + bw / 2, sy = f ? y1 + bh / 2 : y1 + (y2 >= y1 ? bh : 0), ex = f ? x2 : x2 + bw / 2, ey = f ? y2 + bh / 2 : y2 + (y2 >= y1 && x2 !== x1 ? bh : y2 > y1 ? 0 : bh);
    a += f ? `<path class="arr" d="M${sx},${sy} C${sx + gx / 2},${sy} ${ex - gx / 2},${ey} ${ex - 2},${ey}"/>` : `<path class="arr back" d="M${sx},${sy} C${sx},${sy + 22} ${ex},${ey + 22} ${ex},${ey + 2}"/>`;
  }
  return `<div class="lua-mapbox"><svg class="lua-map" width="${W}" height="${H + 14}" viewBox="0 0 ${W} ${H + 14}"><defs><marker id="lah" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0,0 L8,4 L0,8z" fill="currentColor"/></marker></defs>${a}` +
    o.map((s, i) => { const [x, y] = pos(s.name); return `<g data-line="${s.line}" tabindex="0"><title>Line ${s.line}${i ? '' : ': it begins here'}</title><rect class="bx${i ? '' : ' first'}" x="${x}" y="${y}" width="${bw}" height="${bh}" rx="6"/><text class="tx" x="${x + bw / 2}" y="${y + 18}" text-anchor="middle">${esc(s.name.length > 18 ? s.name.slice(0, 17) + '…' : s.name)}</text></g>`; }).join('') + '</svg></div>';
}
function luaMapDraw() {
  const o = (LUA.last && LUA.last.outline) || [];
  $('lua-map').classList.toggle('hidden', !LUA.map);
  $('lua-map').innerHTML = !LUA.map ? '' : o.length ? luaMapSVG(o) : '<p class="muted small">No states yet.</p>';
  $('lua-pic').textContent = LUA.map ? 'Hide its states' : 'Show its states';
}
$('lua-pic').onclick = () => { LUA.map = !LUA.map; luaMapDraw(); };
$('lua-map').addEventListener('click', (ev) => { const g = ev.target.closest('[data-line]'); if (g) LUA.ed.go(+g.dataset.line); });

// ---------------------------------------------------------------- examples, and "What can I write?"
$('lua-example').onchange = () => {
  const x = ((LUA.words && LUA.words.examples) || []).find((e) => e.id === $('lua-example').value), ai = aiOf();
  $('lua-example').value = '';
  if (!x || (($('ai-text').value || '').trim() && !confirm(`Start from "${x.name}"? This replaces the script you have.`))) return;
  luaSet(x.lua.replace('hod.enemy("enemy")', `hod.enemy("${luaSlug()}")`));
  if (ai === aiOf()) status(`${x.name}: ${x.what}`);
};
function luaRef() {
  const w = LUA.words, q = ($('lua-find').value || '').trim().toLowerCase();
  if (!w) return;
  const groups = {};
  for (const [n, d] of Object.entries(w.calls)) if (!q || (n + ' ' + d.text).toLowerCase().includes(q)) (groups[d.group] = groups[d.group] || []).push([n, d]);
  $('lua-ref-list').innerHTML = Object.entries(groups).map(([g, l]) => `<h5>${esc(g)}</h5>` + l.map(([n, d]) =>
    `<div class="lua-call"><button type="button" class="tiny" data-call="${n}" title="Put it into the script, under the cursor">+</button><div><code>${esc(LUA.ed.sig(n, d))}</code><br>${esc(d.text)}</div></div>`).join('')).join('') ||
    '<p class="muted">Nothing of that name.</p>';
}
$('lua-what').onclick = () => { const on = $('lua-ref').classList.toggle('hidden'); $('lua-what').classList.toggle('on', !on); if (!on) { luaWords().then(luaRef); $('lua-find').focus(); } };
$('lua-find').addEventListener('input', luaRef);
$('lua-ref-list').addEventListener('click', (ev) => {
  const b = ev.target.closest('button[data-call]');
  if (!b) return;
  const n = b.dataset.call, d = LUA.words.calls[n];
  if (n === 'wait' || d.returns === 'none' || d.group === 'Fighting') return LUA.ed.insertLine('me:' + LUA.ed.filled(n).text);
  LUA.ed.insertLine(d.returns === 'yesno' ? `if me:${LUA.ed.filled(n).text} then\n  \nend` : d.returns === 'number' ? `if me:${LUA.ed.filled(n).text} < 100 then\n  \nend` : `local ${n} = me:${LUA.ed.filled(n).text}`);
});

LUA.ed = LuaEdit($('ai-text'), { kind: 'enemy', names: luaNames });
