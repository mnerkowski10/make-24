// Make 24 service worker: lets the game install as an app and open offline.
const V = 'make24-v61';
const SHELL = ['./', 'index.html', 'manifest.webmanifest', 'icon-192.png', 'icon-512.png', 'maskable-512.png', 'apple-touch-icon.png', 'favicon-32.png', 'badge-96.png'];
self.addEventListener('install', e => { e.waitUntil(caches.open(V).then(c => c.addAll(SHELL)).then(() => self.skipWaiting())); });
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== V).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener('fetch', e => {
  const r = e.request;
  if (r.method !== 'GET') return;
  // never cache the game's online data (Firebase sign-in and database)
  const url = new URL(r.url);
  if (r.mode === 'navigate' || (url.origin === location.origin && url.pathname.endsWith('.html'))) {
    // Page: network first so updates show up straight away, cached copy when offline.
    e.respondWith(fetch(r).then(res => { const c = res.clone(); caches.open(V).then(x => x.put('index.html', c)); return res; })
      .catch(() => caches.match('index.html')));
    return;
  }
  if (url.origin === location.origin || url.hostname === 'fonts.gstatic.com' || url.hostname === 'fonts.googleapis.com') {
    e.respondWith(caches.match(r).then(hit => hit || fetch(r).then(res => {
      if (res && (res.ok || res.type === 'opaque')) { const c = res.clone(); caches.open(V).then(x => x.put(r, c)); }
      return res;
    })));
  }
});

// Challenge alerts sent by the make24-push worker
self.addEventListener('push', e => {
  let m = {};
  try { m = e.data ? e.data.json() : {}; } catch (err) { m = { body: e.data && e.data.text() }; }
  e.waitUntil(self.registration.showNotification(m.title || 'Make 24', {
    body: m.body || '', tag: m.tag || 'make24', renotify: true, data: { url: m.url || './' },
    icon: 'icon-192.png', badge: 'badge-96.png',
  }));
});
self.addEventListener('notificationclick', e => {
  e.notification.close();
  const url = new URL((e.notification.data && e.notification.data.url) || './', self.registration.scope).href;
  e.waitUntil(self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(list => {
    for (const c of list) if (c.url.startsWith(self.registration.scope)) return c.navigate(url).then(x => (x || c).focus());
    return self.clients.openWindow(url);
  }));
});

// Chrome can replace this phone's alert sign-up in the background; pass the new one to the alert worker
self.addEventListener('pushsubscriptionchange', e => {
  e.waitUntil((async () => {
    const old = e.oldSubscription;
    let sub = e.newSubscription;
    if (!sub && old && old.options) sub = await self.registration.pushManager.subscribe(old.options);
    if (!old || !sub) return;
    await fetch('https://make24-push.mark-nerkowski.workers.dev/resub', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ old: old.endpoint, sub: sub.toJSON() }) });
  })().catch(() => {}));
});
