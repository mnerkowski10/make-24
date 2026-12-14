// Make 24 push alerts: a Cloudflare Worker that sends Web Push messages.
// Binding: KV namespace SUBS. The worker makes its own VAPID signing key on first use and keeps it in SUBS,
// so no secret ever has to be pasted anywhere; the app reads the public half from GET /.
// Every call carries the caller's Firebase ID token; the worker checks it with Firebase and reads the
// challenge itself, so a phone can only trigger alerts for challenges it's in, with text the worker writes.

const PROJECT = 'make-24-fe0cf';
const API_KEY = 'AIzaSyCWum0p0bzFJNiALuo86h1YryqxzWCUxVk';
const SUBJECT = 'https://mnerkowski10.github.io/make-24/';
const APP = 'https://mnerkowski10.github.io/make-24/';
const ORIGINS = ['https://mnerkowski10.github.io', 'http://127.0.0.1', 'http://localhost'];

const enc = new TextEncoder();
const b64u = {
  enc: buf => btoa(String.fromCharCode(...new Uint8Array(buf))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, ''),
  dec: s => Uint8Array.from(atob(s.replace(/-/g, '+').replace(/_/g, '/') + '==='.slice((s.length + 3) % 4)), c => c.charCodeAt(0)),
};
const concat = (...a) => { const out = new Uint8Array(a.reduce((n, x) => n + x.length, 0)); let o = 0; for (const x of a) { out.set(x, o); o += x.length } return out };

// ---------- Web Push: VAPID (RFC 8292) + aes128gcm payload encryption (RFC 8291) ----------
let KEYS = null;
async function keys(env) {
  if (KEYS) return KEYS;
  let jwk = JSON.parse(await env.SUBS.get('vapid') || 'null');
  if (!jwk) {
    const k = await crypto.subtle.generateKey({ name: 'ECDSA', namedCurve: 'P-256' }, true, ['sign', 'verify']);
    jwk = await crypto.subtle.exportKey('jwk', k.privateKey);
    await env.SUBS.put('vapid', JSON.stringify(jwk));
    const again = JSON.parse(await env.SUBS.get('vapid'));       // if two calls raced, both use whichever was saved
    if (again) jwk = again;
  }
  const priv = await crypto.subtle.importKey('jwk', { kty: 'EC', crv: 'P-256', x: jwk.x, y: jwk.y, d: jwk.d, ext: true }, { name: 'ECDSA', namedCurve: 'P-256' }, false, ['sign']);
  const pub = b64u.enc(concat(new Uint8Array([4]), b64u.dec(jwk.x), b64u.dec(jwk.y)));
  return KEYS = { priv, pub };
}
async function vapidAuth(endpoint, env) {
  const aud = new URL(endpoint).origin;
  const head = b64u.enc(enc.encode(JSON.stringify({ typ: 'JWT', alg: 'ES256' })));
  const body = b64u.enc(enc.encode(JSON.stringify({ aud, exp: Math.floor(Date.now() / 1000) + 12 * 3600, sub: SUBJECT })));
  const k = await keys(env);
  const sig = await crypto.subtle.sign({ name: 'ECDSA', hash: 'SHA-256' }, k.priv, enc.encode(head + '.' + body));
  return `vapid t=${head}.${body}.${b64u.enc(sig)}, k=${k.pub}`;
}
async function hkdf(salt, ikm, info, len) {
  const key = await crypto.subtle.importKey('raw', ikm, 'HKDF', false, ['deriveBits']);
  return new Uint8Array(await crypto.subtle.deriveBits({ name: 'HKDF', hash: 'SHA-256', salt, info }, key, len * 8));
}
async function encrypt(sub, text) {
  const uaPub = b64u.dec(sub.keys.p256dh), auth = b64u.dec(sub.keys.auth);
  const local = await crypto.subtle.generateKey({ name: 'ECDH', namedCurve: 'P-256' }, true, ['deriveBits']);
  const asPub = new Uint8Array(await crypto.subtle.exportKey('raw', local.publicKey));
  const ua = await crypto.subtle.importKey('raw', uaPub, { name: 'ECDH', namedCurve: 'P-256' }, false, []);
  const shared = new Uint8Array(await crypto.subtle.deriveBits({ name: 'ECDH', public: ua }, local.privateKey, 256));
  const ikm = await hkdf(auth, shared, concat(enc.encode('WebPush: info\0'), uaPub, asPub), 32);
  const salt = crypto.getRandomValues(new Uint8Array(16));
  const cek = await hkdf(salt, ikm, enc.encode('Content-Encoding: aes128gcm\0'), 16);
  const nonce = await hkdf(salt, ikm, enc.encode('Content-Encoding: nonce\0'), 12);
  const key = await crypto.subtle.importKey('raw', cek, 'AES-GCM', false, ['encrypt']);
  const ct = new Uint8Array(await crypto.subtle.encrypt({ name: 'AES-GCM', iv: nonce }, key, concat(enc.encode(text), new Uint8Array([2]))));
  const rs = new Uint8Array([0, 0, 16, 0]);   // record size 4096
  return concat(salt, rs, new Uint8Array([asPub.length]), asPub, ct);
}
async function sendPush(sub, msg, env) {
  const r = await fetch(sub.endpoint, {
    method: 'POST',
    headers: { Authorization: await vapidAuth(sub.endpoint, env), 'Content-Encoding': 'aes128gcm', 'Content-Type': 'application/octet-stream', TTL: '86400', Urgency: 'high', Topic: (msg.tag || 'make24').replace(/[^A-Za-z0-9_-]/g, '').slice(0, 32) },
    body: await encrypt(sub, JSON.stringify(msg)),
  });
  if (r.status >= 300) console.log('push failed', r.status, new URL(sub.endpoint).host, (await r.text()).slice(0, 300));
  else console.log('push ok', r.status, new URL(sub.endpoint).host);
  return r.status;
}

// ---------- Firebase: who is calling, and what the challenge looks like ----------
async function whoIs(req) {
  const m = (req.headers.get('Authorization') || '').match(/^Bearer\s+(\S{20,})$/);
  if (!m) return null;
  const tok = m[1];
  const r = await fetch(`https://identitytoolkit.googleapis.com/v1/accounts:lookup?key=${API_KEY}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ idToken: tok }) });
  if (!r.ok) return null;
  const j = await r.json();
  return j.users && j.users[0] ? { uid: j.users[0].localId, tok } : null;
}
const val = v => v == null ? null : 'stringValue' in v ? v.stringValue : 'integerValue' in v ? +v.integerValue : 'doubleValue' in v ? v.doubleValue : 'booleanValue' in v ? v.booleanValue
  : 'nullValue' in v ? null : 'mapValue' in v ? Object.fromEntries(Object.entries(v.mapValue.fields || {}).map(([k, x]) => [k, val(x)])) : 'arrayValue' in v ? (v.arrayValue.values || []).map(val) : null;
async function fsGet(path, tok) {
  const r = await fetch(`https://firestore.googleapis.com/v1/projects/${PROJECT}/databases/(default)/documents/${path}`, { headers: { Authorization: 'Bearer ' + tok } });
  if (!r.ok) return null;
  const j = await r.json();
  if (j.documents) return j.documents.map(d => ({ id: d.name.split('/').pop(), data: val({ mapValue: { fields: d.fields || {} } }) }));
  return val({ mapValue: { fields: j.fields || {} } });
}
const players = d => Object.entries(d.players || {}).map(([uid, p]) => ({ uid, ...p }));

// Same scoring as the app: fastest solver on each hand gets a point
function turnsTable(d, res) {
  const ps = players(d).map(p => { const r = res[p.uid] || {}; return { ...p, times: r.times || [], done: !!r.done, pts: 0, solved: 0, total: 0 } });
  for (let i = 0; i < d.n; i++) {
    const best = Math.min(...ps.map(p => p.times[i] >= 0 ? p.times[i] : Infinity));
    ps.forEach(p => { if (p.times[i] >= 0) { p.solved++; p.total += p.times[i]; if (p.times[i] === best) p.pts++ } });
  }
  return ps.sort((a, b) => b.pts - a.pts || b.solved - a.solved || a.total - b.total);
}
async function outcome(cid, d, tok) {
  if (d.mode === 'turns') {
    const rs = await fsGet(`challenges/${cid}/results`, tok) || [];
    const t = turnsTable(d, Object.fromEntries(rs.map(x => [x.id, x.data])));
    const over = d.status === 'done' || (t.length > 1 && t.every(p => p.done));
    const tie = t[1] && t[1].pts === t[0].pts && t[1].solved === t[0].solved && t[1].total === t[0].total;
    return { over, rows: t, tie };
  }
  const sc = d.scores || {}, rows = players(d).map(p => ({ ...p, pts: sc[p.uid] || 0 })).sort((a, b) => b.pts - a.pts);
  return { over: d.status === 'done', rows, tie: rows[1] && rows[1].pts === rows[0].pts };
}

// ---------- what each event says, and to whom ----------
async function messages(ev, cid, d, me, tok) {
  const url = `${APP}?c=${encodeURIComponent(cid)}`, ps = players(d), name = (d.players[me] || {}).name || 'A friend';
  const others = ps.filter(p => p.uid !== me), race = d.mode === 'live';
  if (ev === 'join') return others.map(p => ({ uid: p.uid, msg: { title: `${name} joined your challenge`, body: race ? (p.uid === d.host ? 'Everyone in? Start the race.' : 'Waiting for the host to start the race.') : 'Same hands, your own pace. Fastest on each hand scores.', url, tag: 'join-' + cid } }));
  if (ev === 'invite') {
    if (d.host !== me) return [];
    const out = [];
    for (const to of (d.invited || []).slice(0, 3)) {
      if (to === me || (d.players || {})[to]) continue;
      const link = await fsGet('links/' + (me < to ? me + '_' + to : to + '_' + me), tok);
      const them = await fsGet('players/' + to, tok);
      if (!((link && link.status === 'friends') || (them && them.open === true))) continue;
      out.push({ uid: to, msg: { title: `${name} challenged you to Make 24`, body: `${race ? 'Live race' : 'Take turns'} · best of ${d.bestOf || d.n}. Tap to join.`, url, tag: 'invite-' + cid } });
    }
    return out;
  }
  if (ev === 'start') return others.map(p => ({ uid: p.uid, msg: { title: 'The race is on!', body: `${d.hostName || name} started the live race. Jump in now.`, url, tag: 'start-' + cid } }));
  if (ev === 'done' || ev === 'end') {
    const o = await outcome(cid, d, tok);
    if (!o.over) {
      if (d.mode !== 'turns') return [];
      const left = o.rows.filter(p => !p.done && p.uid !== me);
      return left.map(p => ({ uid: p.uid, msg: { title: `${name} finished their hands`, body: 'Your turn: play yours to see who wins.', url, tag: 'turn-' + cid } }));
    }
    const top = o.rows[0];
    return o.rows.filter(p => p.uid !== me).map(p => ({ uid: p.uid, msg: o.tie ? { title: 'It’s a tie!', body: 'Nobody could split you. Rematch?', url, tag: 'end-' + cid }
      : p.uid === top.uid ? { title: 'You won! 🏆', body: race ? `First to 24 on ${top.pts} hands. Tap to see the results.` : `Fastest on ${top.pts} of ${d.n} hands. Tap to see the results.`, url, tag: 'end-' + cid }
      : { title: `${top.name} won the challenge`, body: `${top.name} was faster this time. Tap for a rematch.`, url, tag: 'end-' + cid } }));
  }
  return [];
}

const epKey = async ep => 'e:' + [...new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(ep)))].slice(0, 16).map(b => b.toString(16).padStart(2, '0')).join('');
async function subsOf(env, uid) { return JSON.parse(await env.SUBS.get('s:' + uid) || '[]') }
function cors(req) {
  const o = req.headers.get('Origin') || '';
  const ok = ORIGINS.some(x => o === x || o.startsWith(x + ':'));
  return { 'Access-Control-Allow-Origin': ok ? o : ORIGINS[0], 'Access-Control-Allow-Methods': 'POST, OPTIONS', 'Access-Control-Allow-Headers': 'Authorization, Content-Type', 'Access-Control-Max-Age': '86400', Vary: 'Origin' };
}


// ---------- daily reminder: runs every hour (Cron Trigger "0 * * * *") ----------
const localDay = (now, tz) => { const d = new Date(now - tz * 60000); return [d.getUTCFullYear(), String(d.getUTCMonth() + 1).padStart(2, '0'), String(d.getUTCDate()).padStart(2, '0')].join('-') };
async function dailyReminders(env, now = Date.now()) {
  let cursor, sent = 0;
  do {
    const page = await env.SUBS.list({ prefix: 'd:', cursor });
    for (const k of page.keys) {
      const rec = JSON.parse(await env.SUBS.get(k.name) || 'null'); if (!rec || !rec.on) continue;
      const day = localDay(now, rec.tz), hour = new Date(now - rec.tz * 60000).getUTCHours();
      // send at the chosen hour; if no phone took it, try again each hour for 3 hours
      if (hour < rec.hour || hour >= rec.hour + 3 || rec.done === day || rec.sent === day) continue;
      const uid = k.name.slice(2), subs = await subsOf(env, uid), keep = [];
      const msg = { title: 'Today\u2019s hand is ready \u{1F0CF}', body: rec.streak > 1 ? `Keep your ${rec.streak}-day streak going. Can you make 24?` : 'Four new cards. Can you make 24?', url: APP, tag: 'daily-' + day };
      let got = 0;
      for (const s of subs) { try { const st = await sendPush(s, msg, env); if (st === 404 || st === 410) continue; if (st < 300) { sent++; got++ } } catch (e) { } keep.push(s) }
      if (keep.length !== subs.length) await env.SUBS.put('s:' + uid, JSON.stringify(keep));
      console.log('daily', uid.slice(0, 6), got ? 'delivered' : 'no phone took it', subs.length);
      if (got) { rec.sent = day; await env.SUBS.put(k.name, JSON.stringify(rec)) }
    }
    cursor = page.list_complete ? null : page.cursor;
  } while (cursor);
  return sent;
}


// ---------- Make 24+ payments: Stripe sends checkout.session.completed with client_reference_id = the player's uid ----------
async function stripeHook(req, env, json) {
  const secret = env.STRIPE_WEBHOOK_SECRET; if (!secret) return json({ error: 'not set up' }, 503);
  const raw = await req.text(), sig = req.headers.get('Stripe-Signature') || '';
  const parts = Object.fromEntries(sig.split(',').map(p => p.split('=')));
  const t = parts.t, v1 = sig.split(',').filter(p => p.startsWith('v1=')).map(p => p.slice(3));
  if (!t || !v1.length || Math.abs(Date.now() / 1000 - +t) > 600) return json({ error: 'sig' }, 400);
  const key = await crypto.subtle.importKey('raw', enc.encode(secret), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
  const mac = [...new Uint8Array(await crypto.subtle.sign('HMAC', key, enc.encode(t + '.' + raw)))].map(b => b.toString(16).padStart(2, '0')).join('');
  if (!v1.includes(mac)) return json({ error: 'sig' }, 400);
  const ev = JSON.parse(raw), o = ev.data && ev.data.object;
  if (ev.type === 'checkout.session.completed' && o && o.client_reference_id && o.payment_status === 'paid') {
    await env.SUBS.put('pro:' + o.client_reference_id, JSON.stringify({ at: Date.now(), session: o.id, email: (o.customer_details || {}).email || '' }));
  }
  return json({ received: true });
}

export default {
  async fetch(req, env) {
    const h = cors(req), json = (o, s = 200) => new Response(JSON.stringify(o), { status: s, headers: { ...h, 'Content-Type': 'application/json' } });
    if (req.method === 'OPTIONS') return new Response(null, { status: 204, headers: h });
    const path = new URL(req.url).pathname;
    if (req.method === 'GET' && path === '/') return json({ ok: true, key: (await keys(env)).pub });
    if (req.method !== 'POST') return json({ error: 'method' }, 405);
    if (path === '/stripe') return stripeHook(req, env, json);   // Stripe calls this after a payment; no player token
    let body; try { body = await req.json() } catch { return json({ error: 'json' }, 400) }
    // Chrome swapped a phone's alert sign-up in the background: the service worker sends the old address and the new sign-up.
    // Knowing the old address proves it's the same phone, so no player token here.
    if (path === '/resub') {
      const s = body.sub, old = String(body.old || '');
      if (!/^https:\/\//.test(old) || !s || typeof s.endpoint !== 'string' || !/^https:\/\//.test(s.endpoint) || !s.keys || !s.keys.p256dh || !s.keys.auth) return json({ error: 'sub' }, 400);
      const uid = await env.SUBS.get(await epKey(old)); if (!uid) return json({ error: 'unknown' }, 404);
      const list = [{ endpoint: s.endpoint, keys: { p256dh: s.keys.p256dh, auth: s.keys.auth }, at: Date.now() }, ...(await subsOf(env, uid)).filter(x => x.endpoint !== old && x.endpoint !== s.endpoint)].slice(0, 5);
      await env.SUBS.put('s:' + uid, JSON.stringify(list)); await env.SUBS.put(await epKey(s.endpoint), uid); await env.SUBS.delete(await epKey(old));
      console.log('resub', uid.slice(0, 6));
      return json({ ok: true });
    }
    const who = await whoIs(req);
    if (!who) return json({ error: 'auth' }, 401);

    if (path === '/subscribe' || path === '/unsubscribe') {
      const s = body.sub;
      if (!s || typeof s.endpoint !== 'string' || !/^https:\/\//.test(s.endpoint) || !s.keys || !s.keys.p256dh || !s.keys.auth) return json({ error: 'sub' }, 400);
      let list = (await subsOf(env, who.uid)).filter(x => x.endpoint !== s.endpoint);
      if (path === '/subscribe') list = [{ endpoint: s.endpoint, keys: { p256dh: s.keys.p256dh, auth: s.keys.auth }, at: Date.now() }, ...list].slice(0, 5);
      await env.SUBS.put('s:' + who.uid, JSON.stringify(list));
      if (path === '/subscribe') await env.SUBS.put(await epKey(s.endpoint), who.uid); else await env.SUBS.delete(await epKey(s.endpoint));
      return json({ ok: true, devices: list.length });
    }

    if (path === '/test') {                                     // sample of every alert, to the caller's own phones only
      const once = 't:' + who.uid;
      if (await env.SUBS.get(once)) return json({ error: 'wait a minute' }, 429);
      await env.SUBS.put(once, '1', { expirationTtl: 60 });
      const url = APP, samples = [
        { title: 'Ben joined your challenge', body: 'Everyone in? Start the race.', url, tag: 'test-join' },
        { title: 'The race is on!', body: 'Ben started the live race. Jump in now.', url, tag: 'test-start' },
        { title: 'Ben finished their hands', body: 'Your turn: play yours to see who wins.', url, tag: 'test-turn' },
        { title: 'You won! \u{1F3C6}', body: 'Fastest on 3 of 5 hands. Tap to see the results.', url, tag: 'test-won' },
        { title: 'Ben won the challenge', body: 'Ben was faster this time. Tap for a rematch.', url, tag: 'test-lost' },
      ];
      const subs = await subsOf(env, who.uid);
      let sent = 0;
      for (const msg of samples) for (const s of subs) { try { if (await sendPush(s, msg, env) < 300) sent++ } catch (e) { } await new Promise(r => setTimeout(r, 1200)) }
      return json({ ok: true, sent, devices: subs.length });
    }


    if (path === '/pro') return json({ pro: !!(await env.SUBS.get('pro:' + who.uid)) });   // has this account paid for Make 24+?

    if (path === '/daily') {                                     // daily reminder settings for the caller
      const hour = Math.max(0, Math.min(23, parseInt(body.hour, 10) || 17)), tz = Math.max(-840, Math.min(840, parseInt(body.tz, 10) || 0));
      const old = JSON.parse(await env.SUBS.get('d:' + who.uid) || '{}');
      if (!body.on) { await env.SUBS.delete('d:' + who.uid); return json({ ok: true, on: false }) }
      const rec = { on: true, hour, tz, done: /^\d{4}-\d\d-\d\d$/.test(body.done || '') ? body.done : (old.done || ''), streak: Math.max(0, Math.min(9999, parseInt(body.streak, 10) || 0)), sent: old.sent || '' };
      await env.SUBS.put('d:' + who.uid, JSON.stringify(rec));
      return json({ ok: true, on: true });
    }
    if (path === '/notify' && (body.ev === 'request' || body.ev === 'accepted')) {
      const to = String(body.to || ''), ev = body.ev;
      if (!/^[A-Za-z0-9]{6,64}$/.test(to) || to === who.uid) return json({ error: 'bad' }, 400);
      const id = who.uid < to ? who.uid + '_' + to : to + '_' + who.uid;
      const link = await fsGet('links/' + id, who.tok);
      if (!link) return json({ error: 'no link' }, 403);
      const ok = ev === 'request' ? (link.status === 'pending' && link.from === who.uid) : (link.status === 'friends' && link.from === to);
      if (!ok) return json({ error: 'not allowed' }, 403);
      const once = `f:${id}:${ev}`;
      if (await env.SUBS.get(once)) return json({ ok: true, sent: 0, dup: true });
      await env.SUBS.put(once, '1', { expirationTtl: 30 * 86400 });
      const nm = ((link.names || {})[who.uid] || {}).name || 'A friend';
      const msg = ev === 'request'
        ? { title: `${nm} wants to be friends`, body: 'Open Make 24 to accept, then challenge each other.', url: APP, tag: 'friend-' + id }
        : { title: `${nm} accepted your friend request`, body: 'You can challenge each other now.', url: APP, tag: 'friend-' + id };
      let sent = 0; const subs = await subsOf(env, to), keep = [];
      for (const s of subs) { try { const st = await sendPush(s, msg, env); if (st === 404 || st === 410) continue; if (st < 300) sent++ } catch (e) { } keep.push(s) }
      if (keep.length !== subs.length) await env.SUBS.put('s:' + to, JSON.stringify(keep));
      return json({ ok: true, sent });
    }

    if (path === '/notify') {
      const cid = String(body.cid || ''), ev = String(body.ev || '');
      if (!/^[A-Za-z0-9_-]{4,40}$/.test(cid) || !['join', 'start', 'done', 'end', 'invite'].includes(ev)) return json({ error: 'bad' }, 400);
      const d = await fsGet('challenges/' + cid, who.tok);
      if (!d || !d.players || !d.players[who.uid]) return json({ error: 'not in it' }, 403);
      const once = `n:${cid}:${ev}:${who.uid}`;              // each phone triggers each event once per challenge
      if (await env.SUBS.get(once)) return json({ ok: true, sent: 0, dup: true });
      await env.SUBS.put(once, '1', { expirationTtl: 7 * 86400 });
      let sent = 0;
      for (const { uid, msg } of await messages(ev, cid, d, who.uid, who.tok)) {
        if (msg.tag.startsWith('end-')) {     // only one "who won" alert per person per challenge
          const k = `w:${cid}:${uid}`; if (await env.SUBS.get(k)) continue; await env.SUBS.put(k, '1', { expirationTtl: 7 * 86400 });
        }
        const subs = await subsOf(env, uid), keep = [];
        for (const s of subs) {
          try { const st = await sendPush(s, msg, env); if (st === 404 || st === 410) continue; if (st < 300) sent++ } catch (e) { }
          keep.push(s);
        }
        if (keep.length !== subs.length) await env.SUBS.put('s:' + uid, JSON.stringify(keep));
      }
      return json({ ok: true, sent });
    }
    return json({ error: 'path' }, 404);
  },
  async scheduled(event, env, ctx) { ctx.waitUntil(dailyReminders(env)) },
};
