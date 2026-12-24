import { DurableObject } from 'cloudflare:workers';

const enc = new TextEncoder();
const hex = b => [...new Uint8Array(b)].map(x => x.toString(16).padStart(2, '0')).join('');
const token = () => hex(crypto.getRandomValues(new Uint8Array(32)));
const sha = async s => hex(await crypto.subtle.digest('SHA-256', enc.encode(s)));
const same = (a, b) => a.length === b.length && crypto.subtle.timingSafeEqual(enc.encode(a), enc.encode(b));
async function hash(password, salt) {
  const k = await crypto.subtle.importKey('raw', enc.encode(password), 'PBKDF2', false, ['deriveBits']);
  return hex(await crypto.subtle.deriveBits({ name: 'PBKDF2', hash: 'SHA-256', salt: enc.encode(salt), iterations: 100000 }, k, 256));
}
const json = (data, status = 200, headers = {}) =>
  new Response(JSON.stringify(data), { status, headers: { 'content-type': 'application/json', 'cache-control': 'no-store', ...headers } });
const fail = (error, status) => json({ error }, status);

const DOC = /^(seasons|games|players|awards|totals|meta|league|rosters|career)\/[\w.~:@+-]{1,180}$/;
const PAGE = 4_000_000, MAX_DOC = 1_000_000, MAX_EXPORT = 6_000_000, QUIET = 12_000, DAY = 86_400_000, YEAR = 365 * DAY;
// What the Companion App sends after the private part of the address.
const EXPORT = /^\/([\w-]{1,30}\/\d{1,20})\/(leagueteams|standings|freeagents\/roster|team\/\d{1,20}\/roster|week\/(?:pre|reg)\/\d{1,2}\/(?:schedules|team\w*|passing|rushing|receiving|defense|kicking|punting))\/?$/i;

// EA's public Madden ratings page, searched for one name. Its data sits in the page as JSON.
const RATINGS = 'https://www.ea.com/games/madden-nfl/ratings';
async function askEA(name) {
  const r = await fetch(`${RATINGS}?search=${encodeURIComponent(name)}`, { headers: { accept: 'text/html', 'accept-language': 'en-US' }, signal: AbortSignal.timeout(12_000) });
  if (!r.ok) throw new Error('EA answered ' + r.status);
  const t = await r.text(), at = t.indexOf('id="__NEXT_DATA__"'), from = t.indexOf('>', at) + 1;
  if (at < 0) throw new Error('EA page changed');
  const items = JSON.parse(t.slice(from, t.indexOf('</script>', from))).props?.pageProps?.ratingDetails?.items;
  if (!Array.isArray(items)) throw new Error('EA page changed');
  return items.slice(0, 12).map(x => ({
    name: `${x.firstName} ${x.lastName}`, por: /\/(\d+)\.png/.exec(x.avatarUrl || '')?.[1] || '', team: x.team?.label || '', pos: x.position?.id || '', num: x.jerseyNum,
    age: x.age, ht: x.height, wt: x.weight, col: x.college || '', exp: x.yearsPro, arch: x.archetype?.label || '', week: x.iteration?.label || '',
    ab: (x.playerAbilities || []).map(a => [a.label, a.type?.id === 'xFactor' ? 1 : 0]),
    r: Object.fromEntries(Object.entries(x.stats || {}).filter(([, v]) => typeof v?.value === 'number').map(([k, v]) => [k, v.value])),
  }));
}

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    if (url.pathname.startsWith('/api/') && req.method !== 'GET' && req.headers.get('origin') !== url.origin) return fail('Not allowed.', 403);
    return env.STORE.get(env.STORE.idFromName('main')).fetch(req);
  },
};

export class Store extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.sql = ctx.storage.sql;
    this.sql.exec(`
      CREATE TABLE IF NOT EXISTS docs (path TEXT PRIMARY KEY, data TEXT, ver INTEGER NOT NULL);
      CREATE INDEX IF NOT EXISTS docs_ver ON docs (ver);
      CREATE TABLE IF NOT EXISTS conf (k TEXT PRIMARY KEY, v TEXT);
      CREATE TABLE IF NOT EXISTS sessions (h TEXT PRIMARY KEY, expires INTEGER);
      CREATE TABLE IF NOT EXISTS inbox (path TEXT PRIMARY KEY, grp TEXT, body TEXT, at INTEGER, pending INTEGER);
      CREATE INDEX IF NOT EXISTS inbox_grp ON inbox (grp);
      CREATE TABLE IF NOT EXISTS refused (path TEXT PRIMARY KEY, why TEXT, at INTEGER);
      CREATE TABLE IF NOT EXISTS ratings (name TEXT PRIMARY KEY, body TEXT, at INTEGER);`);
    this.fails = [];
  }
  conf(k, v) {
    if (v === undefined) return this.sql.exec('SELECT v FROM conf WHERE k = ?', k).toArray()[0]?.v;
    this.sql.exec('INSERT OR REPLACE INTO conf VALUES (?, ?)', k, String(v));
  }
  put(path, data) {
    const ver = Number(this.conf('ver') || 0) + 1;
    this.conf('ver', ver);
    this.sql.exec('INSERT OR REPLACE INTO docs VALUES (?, ?, ?)', path, data, ver);
    return ver;
  }
  // Names this set of saved data, so a browser never adds changes to a copy of a different one.
  storeId() {
    if (!this.conf('store')) this.conf('store', token().slice(0, 16));
    return this.conf('store');
  }
  async signedIn(req) {
    const t = /(?:^|;\s*)s=([0-9a-f]{64})/.exec(req.headers.get('cookie') || '')?.[1];
    if (!t) return null;
    const h = await sha(t);
    return this.sql.exec('SELECT h FROM sessions WHERE h = ? AND expires > ?', h, Date.now()).toArray().length ? h : null;
  }
  async startSession(req) {
    const t = token(), https = new URL(req.url).protocol === 'https:';
    this.sql.exec('DELETE FROM sessions WHERE expires < ?', Date.now());
    this.sql.exec('INSERT INTO sessions VALUES (?, ?)', await sha(t), Date.now() + YEAR);
    return json({ ok: true }, 200, { 'set-cookie': `s=${t}; Path=/; HttpOnly; SameSite=Strict; Max-Age=${YEAR / 1000}${https ? '; Secure' : ''}` });
  }
  async fetch(req) {
    const url = new URL(req.url), p = url.pathname;
    if (p.startsWith('/in/')) return this.receive(req, p.slice(4));
    const route = req.method + ' ' + p;
    if (route === 'GET /api/status') return json({ claimed: !!this.conf('pw'), signedIn: !!(await this.signedIn(req)) });
    if (route === 'POST /api/setup' || route === 'POST /api/login') return this.enter(req, route.endsWith('setup'));
    const me = await this.signedIn(req);
    if (!me) return fail('Sign in first.', 401);
    switch (route) {
      case 'GET /api/docs': {
        const since = Number(url.searchParams.get('since')) || 0;
        // A long franchise is tens of megabytes, so it goes out a few at a time. The page asks again from the last one it got.
        const rows = []; let size = 0, more = false, last = 0;
        for (const r of this.sql.exec('SELECT path, data, ver FROM docs WHERE ver > ? ORDER BY ver', since)) {
          if (size > PAGE) { more = true; break; }
          if (since || r.data !== null) rows.push(r);
          size += 200 + (r.data?.length || 0); last = r.ver;
        }
        // The bodies are already JSON, so join them instead of parsing and writing them again.
        return new Response(`{"ver":${more ? last : Number(this.conf('ver') || 0)},"more":${more},"id":"${this.storeId()}","docs":[${rows.map(r => `[${JSON.stringify(r.path)},${r.data ?? 'null'}]`).join(',')}],"inbox":${JSON.stringify(this.inboxInfo())}}`,
          { headers: { 'content-type': 'application/json', 'cache-control': 'no-store' } });
      }
      case 'POST /api/doc': {
        const text = await req.text();
        if (text.length > MAX_DOC) return fail('That is too big to save.', 413);
        let b; try { b = JSON.parse(text); } catch { return fail('Bad request.', 400); }
        if (!DOC.test(b?.path || '') || (b.data !== null && (typeof b.data !== 'object' || Array.isArray(b.data)))) return fail('Bad request.', 400);
        return json({ ver: this.put(b.path, b.data === null ? null : JSON.stringify(b.data)) });
      }
      case 'POST /api/inbox/claim': return this.claim();
      case 'POST /api/inbox/done': {
        const { items, claim } = await req.json();
        if (claim !== this.conf('lease')) return fail('Another tab is loading this export.', 409);
        for (const [path, at] of items) this.sql.exec('UPDATE inbox SET pending = 0 WHERE path = ? AND at = ?', path, at);
        this.conf('leaseEnds', 0);
        return json({ ok: true });
      }
      // What arrived and what was turned away, so a bad export can be looked into.
      case 'GET /api/inbox': return json({
        files: this.sql.exec('SELECT path, at, length(body) AS size, pending FROM inbox ORDER BY at DESC').toArray(),
        refused: this.sql.exec('SELECT path, why, at FROM refused ORDER BY at DESC').toArray(),
      });
      case 'GET /api/inbox/file': {
        const row = this.sql.exec('SELECT body FROM inbox WHERE path = ?', url.searchParams.get('path') || '').toArray()[0];
        return row ? new Response(row.body, { headers: { 'content-type': 'application/json', 'cache-control': 'no-store' } }) : fail('Not found.', 404);
      }
      case 'POST /api/inbox/again':
        this.sql.exec('UPDATE inbox SET pending = 1');
        this.conf('leaseEnds', 0);
        return json({ ok: true });
      case 'GET /api/ratings': return this.ratings(url.searchParams.get('name') || '');
      case 'GET /api/address': return json({ address: `${url.origin}/in/${this.conf('key')}` });
      case 'POST /api/address': this.conf('key', token()); return json({ address: `${url.origin}/in/${this.conf('key')}` });
      case 'POST /api/logout': this.sql.exec('DELETE FROM sessions WHERE h = ?', me); return json({ ok: true }, 200, { 'set-cookie': 's=; Path=/; Max-Age=0' });
    }
    return fail('Not found.', 404);
  }
  // EA updates ratings weekly, so a day-old copy is fine, and an older one beats nothing when EA can't be reached.
  async ratings(name) {
    name = name.trim().toLowerCase();
    if (!/^[\p{L}\p{M}.'’ -]{2,60}$/u.test(name)) return fail('Bad request.', 400);
    const old = this.sql.exec('SELECT body, at FROM ratings WHERE name = ?', name).toArray()[0];
    const send = body => new Response(body, { headers: { 'content-type': 'application/json', 'cache-control': 'no-store' } });
    if (old && old.at > Date.now() - DAY) return send(old.body);
    try {
      const body = JSON.stringify({ players: await askEA(name) });
      this.sql.exec('INSERT OR REPLACE INTO ratings VALUES (?, ?, ?)', name, body, Date.now());
      this.sql.exec('DELETE FROM ratings WHERE name NOT IN (SELECT name FROM ratings ORDER BY at DESC LIMIT 3000)');
      return send(body);
    } catch (x) { return old ? send(old.body) : fail('EA’s ratings can’t be reached right now. ' + String(x?.message || '').slice(0, 60), 502); }
  }
  async enter(req, setup) {
    const now = Date.now();
    this.fails = this.fails.filter(t => t > now - 15 * 60_000);
    if (this.fails.length >= 10) return fail('Too many tries. Wait 15 minutes, then try again.', 429);
    const password = String((await req.json().catch(() => ({}))).password || '');
    if (setup) {
      if (password.length < 10 || password.length > 200) return fail('Use at least 10 characters.', 400);
      const salt = token(), pw = await hash(password, salt);
      // Checked after the hash, so two people setting up at once cannot both win.
      if (this.conf('pw')) return fail('This site already has a password. Sign in instead.', 409);
      this.conf('salt', salt); this.conf('pw', pw); this.conf('key', token());
      return this.startSession(req);
    }
    if (!this.conf('pw')) return fail('Create a password first.', 409);
    this.fails.push(now); // counted before the slow part, so parallel guesses are counted too
    if (password.length > 200 || !same(await hash(password, this.conf('salt')), this.conf('pw'))) return fail('That password is not right.', 401);
    this.fails = this.fails.filter(t => t !== now);
    return this.startSession(req);
  }
  async receive(req, rest) {
    const i = rest.indexOf('/'), key = i < 0 ? rest : rest.slice(0, i), m = EXPORT.exec(i < 0 ? '' : rest.slice(i).replace(/\/{2,}/g, '/'));
    if (!this.conf('key') || !same(key, this.conf('key'))) return fail('Not found.', 404);
    if (req.method !== 'POST') return new Response('This address is working. Paste it into the Export screen of the Madden Companion App.');
    const refuse = (why, status) => {
      this.sql.exec('INSERT OR REPLACE INTO refused VALUES (?, ?, ?)', rest.slice(key.length).slice(0, 200), why, Date.now());
      this.sql.exec('DELETE FROM refused WHERE path NOT IN (SELECT path FROM refused ORDER BY at DESC LIMIT 100)');
      return fail(why, status);
    };
    if (!m) return refuse('Not a Madden export.', 404);
    if (Number(req.headers.get('content-length')) > MAX_EXPORT) return refuse('Too big.', 413);
    const body = req.headers.get('content-encoding') === 'gzip' ? await new Response(req.body.pipeThrough(new DecompressionStream('gzip'))).text() : await req.text();
    if (body.length > MAX_EXPORT) return refuse('Too big.', 413);
    if (!/^\s*\{/.test(body)) return refuse('Not a Madden export.', 400);
    const path = (m[1] + '/' + m[2]).toLowerCase(), grp = path.replace(/\/[^/]+$/, '');
    const known = this.sql.exec('SELECT 1 FROM inbox WHERE path = ?', path).toArray().length;
    if (!known && this.sql.exec('SELECT COUNT(*) AS n FROM inbox').one().n >= 600) return refuse('Full.', 507);
    this.sql.exec('INSERT OR REPLACE INTO inbox VALUES (?, ?, ?, ?, 1)', path, grp, body, Date.now());
    return json({ success: true });
  }
  inboxInfo() {
    const r = this.sql.exec('SELECT SUM(pending) AS waiting, MAX(at) AS last FROM inbox').one();
    return { waiting: r.waiting || 0, last: r.last || 0, quiet: Date.now() - (r.last || 0) > QUIET };
  }
  // Hands the waiting files to one open page at a time, with the rest of the same week so nothing is read alone.
  claim() {
    const now = Date.now(), info = this.inboxInfo();
    if (!info.waiting || !info.quiet || Number(this.conf('leaseEnds') || 0) > now) return json({ items: [] });
    const rows = this.sql.exec(`WITH g AS (SELECT grp FROM inbox WHERE pending = 1 GROUP BY grp ORDER BY MIN(at), grp LIMIT 8)
      SELECT path, at, body FROM inbox WHERE (grp IN (SELECT grp FROM g) AND (pending = 1 OR at > ?))
      OR (path LIKE '%/leagueteams' AND at > ?)`, now - DAY, now - DAY).toArray();
    const claim = token();
    this.conf('lease', claim); this.conf('leaseEnds', now + 120_000);
    return new Response(`{"claim":"${claim}","items":[${rows.map(r => `{"path":${JSON.stringify(r.path)},"at":${r.at},"body":${JSON.stringify(r.body)}}`).join(',')}]}`,
      { headers: { 'content-type': 'application/json', 'cache-control': 'no-store' } });
  }
}
