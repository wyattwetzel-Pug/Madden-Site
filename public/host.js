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
  let ver = 0, info = { waiting: 0, last: 0 }, onExport = null, onInfo = null, opened = false, busy = false, saving = 0, held = {};
  const emit = cols => subs.forEach(([c, f]) => cols.has(c) && f({
    docs: [...docs].filter(([p]) => p.startsWith(c + '/')).map(([p, d]) => ({ id: p.slice(c.length + 1), data: () => d })),
    metadata: { fromCache: false },
  }));
  const apply = (path, data) => { data === null ? docs.delete(path) : docs.set(path, data); };
  // This browser keeps a copy of the saved data, so opening the site only fetches what changed. Signing out deletes it.
  const box = new Promise(done => {
    try {
      const r = indexedDB.open('madden', 1);
      r.onupgradeneeded = () => r.result.createObjectStore('docs');
      r.onsuccess = () => done(r.result); r.onerror = r.onblocked = () => done(null);
    } catch { done(null); }
  });
  const kept = async (mode, f) => {
    const b = await box;
    if (!b) return null;
    return new Promise(done => {
      try { const t = b.transaction('docs', mode), out = f(t.objectStore('docs')); t.oncomplete = () => done(out); t.onerror = t.onabort = () => done(null); } catch { done(null); }
    });
  };
  let store = '';
  async function recall() {
    const got = await kept('readonly', o => [o.getAllKeys(), o.getAll()]);
    if (!got) return;
    const keys = got[0].result, vals = got[1].result, at = keys.indexOf(' state');
    if (at < 0) return;
    ({ ver, store } = vals[at]);
    keys.forEach((k, i) => { if (i !== at) docs.set(k, vals[i]); });
  }
  const forget = () => { docs.clear(); ver = 0; store = ''; return kept('readwrite', o => { o.clear(); }); };
  async function pull() {
    const seen = new Set();
    for (;;) {
      const since = ver, d = await api('docs?since=' + since);
      if (store && (d.id !== store || d.ver < ver)) {
        // Another tab or device switched franchises, so everything on screen is from the wrong one.
        if (opened && d.id !== store) { await forget(); location.reload(); return new Promise(() => {}); }
        [...docs.keys()].forEach(p => seen.add(p.split('/')[0])); await forget(); continue; }
      const moved = d.ver !== ver || !store;
      store = d.id; ver = d.ver;
      const was = JSON.stringify(info.other); info = d.inbox; if (JSON.stringify(info.other) !== was) onInfo?.();
      d.docs.forEach(([p, x]) => { apply(p, x); seen.add(p.split('/')[0]); });
      if (moved) await kept('readwrite', o => {
        // Two open tabs share the copy. Only add to it when it already has everything this answer builds on, and never put older data over newer.
        const now = { ver, store }, was = o.get(' state');
        was.onsuccess = () => {
          const w = was.result, same = w && w.store === now.store;
          if (same ? w.ver < since || w.ver > now.ver : since) return;
          d.docs.forEach(([p, x]) => (x === null ? o.delete(p) : o.put(x, p))); o.put(now, ' state');
        };
      });
      if (!d.more) break;
    }
    if (seen.size) emit(seen);
  }
  const write = async (path, data) => {
    saving++;
    try { await api('doc', { path, data, store }); apply(path, data); emit(new Set([path.split('/')[0]])); } finally { saving--; }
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
    if (s.signedIn) await recall(); else { await forget(); await door(s.claimed); }
    for (;;) { try { await pull(); break; } catch { await new Promise(r => setTimeout(r, 3000)); } }
    opened = true; setInterval(tick, 10000); setTimeout(tick, 500);
    document.addEventListener('visibilitychange', tick);
    return db;
  })();
  window.claude = { use: async n => (n === 'db' ? ready : null) };
  window.maddenHost = {
    onExport: f => { onExport = f; },
    address: () => api('address'), newAddress: () => api('address', {}),
    ratings: name => api('ratings?name=' + encodeURIComponent(name)),
    franchises: () => api('franchises').then(d => d.franchises),
    // Opens another franchise by its id, or starts a new one. The one on screen is saved first.
    change: async b => { saving++; try { await api('franchises', { ...b, store }); await forget(); } finally { saving--; } },
    onInfo: f => { onInfo = f; },
    again: () => api('inbox/again', {}),
    logout: async () => { await api('logout', {}); await forget(); location.reload(); },
    info: () => info,
  };
}
