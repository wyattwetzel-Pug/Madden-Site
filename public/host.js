// Gives the tracker page its storage, sign-in and export feed when it runs on its own site.
{
  const api = async (path, body) => {
    let r;
    try {
      r = await fetch('/api/' + path, body === undefined ? {} : { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) });
    } catch { throw { code: 'unavailable' }; }
    const d = await r.json().catch(() => ({}));
    if (r.status === 401 && !/login/.test(path)) { location.reload(); throw { code: 'revoked' }; }
    if (!r.ok) throw { code: r.status >= 500 ? 'unavailable' : 'invalid', message: d.error || '' };
    return d;
  };
  const docs = new Map(), subs = [];
  let ver = 0, info = { waiting: 0, last: 0 }, onExport = null, busy = false, saving = 0, held = {};
  const emit = cols => subs.forEach(([c, f]) => cols.has(c) && f({
    docs: [...docs].filter(([p]) => p.startsWith(c + '/')).map(([p, d]) => ({ id: p.slice(c.length + 1), data: () => d })),
    metadata: { fromCache: false },
  }));
  const apply = (path, data) => { data === null ? docs.delete(path) : docs.set(path, data); };
  async function pull() {
    const d = await api('docs?since=' + ver);
    ver = d.ver; info = d.inbox;
    d.docs.forEach(([p, x]) => apply(p, x));
    emit(new Set(d.docs.map(([p]) => p.split('/')[0])));
  }
  const write = async (path, data) => {
    saving++;
    try { await api('doc', { path, data }); apply(path, data); emit(new Set([path.split('/')[0]])); } finally { saving--; }
  };
  const db = {
    doc: path => ({ set: d => write(path, d), delete: () => write(path, null) }),
    collection: c => ({ limit() { return this; }, onSnapshot(f) { subs.push([c, f]); setTimeout(() => emit(new Set([c])));} }),
  };
  async function tick() {
    if (busy || saving || document.hidden) return;
    busy = true;
    try {
      await pull();
      // An export the page could not place yet (no team picked, say) is tried again each minute.
      while (info.waiting && info.quiet && onExport && !(held.last === info.last && Date.now() - held.at < 60000)) {
        const c = await api('inbox/claim', {});
        if (!c.items.length) break;
        const ok = await onExport(c.items);
        if (!ok) held = { last: info.last, at: Date.now() };
        await api('inbox/done', { claim: c.claim, items: ok ? c.items.map(i => [i.path, i.at]) : [] });
        await pull();
      }
    } catch { /* offline or mid-change: the next tick tries again */ } finally { busy = false; }
  }
  function door(claimed) {
    return new Promise(done => {
      const d = document.createElement('dialog');
      d.innerHTML = `<form><h2>${claimed ? 'Sign in' : 'Create your password'}</h2><p style="margin:8px 0 14px">${claimed ? 'Enter the password you made for this site.' : 'This locks the site so only you can open it. Use at least 10 characters, and not a password you use anywhere else. Save it, because it can’t be emailed to you.'}</p>
        <input name="username" autocomplete="username" value="madden-tracker" hidden><label for="pw">Password<input id="pw" type="password" required minlength="${claimed ? 1 : 10}" maxlength="200" autocomplete="${claimed ? 'current' : 'new'}-password"></label>
        <div class="foot"><p class="err" role="alert"></p><button class="btn go">${claimed ? 'Sign in' : 'Create password'}</button></div></form>`;
      d.addEventListener('cancel', ev => ev.preventDefault());
      d.addEventListener('submit', async ev => {
        ev.preventDefault();
        const b = d.querySelector('button'), er = d.querySelector('.err');
        b.disabled = true; er.textContent = '';
        try { await api(claimed ? 'login' : 'setup', { password: d.querySelector('#pw').value }); d.close(); d.remove(); done(); }
        catch (x) { er.textContent = x.message || 'The site can’t be reached. Check your connection.'; b.disabled = false; }
      });
      document.body.append(d); d.showModal();
    });
  }
  const ready = (async () => {
    if (document.readyState === 'loading') await new Promise(r => addEventListener('DOMContentLoaded', r));
    let s;
    for (;;) { try { s = await api('status'); break; } catch { await new Promise(r => setTimeout(r, 3000)); } }
    if (!s.signedIn) await door(s.claimed);
    for (;;) { try { await pull(); break; } catch { await new Promise(r => setTimeout(r, 3000)); } }
    setInterval(tick, 10000); setTimeout(tick, 500);
    document.addEventListener('visibilitychange', tick);
    return db;
  })();
  window.claude = { use: async n => (n === 'db' ? ready : null) };
  window.maddenHost = {
    onExport: f => { onExport = f; },
    address: () => api('address'), newAddress: () => api('address', {}),
    ratings: name => api('ratings?name=' + encodeURIComponent(name)),
    again: () => api('inbox/again', {}),
    logout: async () => { await api('logout', {}); location.reload(); },
    info: () => info,
  };
}
