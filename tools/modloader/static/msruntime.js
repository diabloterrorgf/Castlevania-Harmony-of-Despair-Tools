// Microsoft's Visual C++ Runtime, which OpenHoD needs and the player installs (hodlib/msruntime.py). One step for every page: the sentence, a
// button that opens Microsoft's download in the browser, and Check again. It looks by itself while it is shown. In the first window
// (openhodplace.js) it comes before the two choices; Start, Play and Make OpenHoD show it as a window of its own when they were refused for it.
const msRuntime = (() => {
  const call = async (path, post) => {
    const r = await fetch(path, post ? { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-HoD-Loader': '1' }, body: '{}' } : { headers: { 'X-HoD-Loader': '1' } });
    const j = await r.json();
    if (!r.ok || j.error) throw new Error(j.error || 'HTTP ' + r.status);
    return j;
  };
  const make = (tag, props, ...inside) => { const e = Object.assign(document.createElement(tag), props); e.append(...inside); return e; };
  const row = (...inside) => { const e = make('div', { className: 'oh-choice' }, ...inside); e.style.cssText = 'display:flex;gap:12px;align-items:center;margin:10px 0'; return e; };
  // The step, put into `box`; ready() once Windows has it.
  function show(box, need, ready) {
    const text = make('p', { className: 'ms-need', textContent: need }), said = make('span', { className: 'muted small', role: 'status' });
    const get = make('button', { type: 'button', className: 'primary ms-get', textContent: 'Get it from Microsoft' });
    const again = make('button', { type: 'button', className: 'ghost ms-again', textContent: 'Check again' });
    [get, again].forEach((b) => { b.style.cssText = 'flex:none;min-width:170px'; });
    box.replaceChildren(text, row(get, make('span', { className: 'muted small', textContent: 'Opens Microsoft\'s download in your browser. Start the downloaded file and follow it.' })), row(again, said));
    said.textContent = 'HoD Tools goes on by itself once it is installed.';
    const mine = box.msTurn = {};   // (shown anew: the look before this one ends)
    const look = async (asked) => {
      if (box.msTurn !== mine) return;
      try {
        const r = await call('/api/runtime');
        if (box.msTurn !== mine) return;
        if (!r.need) { box.msTurn = null; ready(); return; }
        text.textContent = r.need;
        if (asked) said.textContent = 'Windows doesn\'t have it yet.';
      } catch (e) { if (asked) said.textContent = e.message; }
    };
    const wait = () => setTimeout(async () => { if (box.msTurn !== mine) return; if (box.offsetParent) await look(false); wait(); }, 2000);
    get.onclick = async () => { try { await call('/api/runtime/open', true); } catch (e) { said.textContent = e.message; } };
    again.onclick = () => look(true);
    wait();
  }
  function open(need) {
    let dlg = document.getElementById('dlg-msruntime');
    if (!dlg) {
      const close = make('button', { type: 'button', className: 'ghost', textContent: 'Close' });
      close.onclick = () => dlg.close();
      dlg = make('dialog', { id: 'dlg-msruntime' }, make('h3', { textContent: 'OpenHoD needs a part from Microsoft' }), make('div', {}), make('menu', {}, close));
      dlg.addEventListener('close', () => { dlg.children[1].msTurn = null; });
      document.body.append(dlg);
    }
    if (dlg.open) return;
    dlg.children[2].classList.remove('hidden');
    show(dlg.children[1], need, () => { dlg.children[1].replaceChildren(make('p', { className: 'ms-done', textContent: 'Windows has it now. Close this and try again.' })); });
    dlg.showModal();
  }
  // Every page's api() gives its errors here: a refusal for this reason opens the window.
  function saw(message) { if (/Microsoft's Visual C\+\+ Runtime\.$/.test(String(message || ''))) open(String(message).slice(String(message).indexOf('Windows needs'))); }
  return { show, open, saw };
})();
