/* ============================================================
   Llora — offline service worker (v1.1.1)

   The timer and the procedural soundscape are fully local, so an
   installed Llora should open with no signal at all. This worker
   precaches the app shell plus the five background posters, and
   runtime-caches clock fonts as they are used.

   Deliberately NOT cached: background videos and playlist media.
   They stay streaming (Range requests are never intercepted), so
   offline you get the poster photo and a working timer instead of
   a half-downloaded video eating the cache quota.

   Update strategy (so a stale version never gets stuck):
   - Navigations are network-first: online, you always get the
     freshest index.html; offline, the cached shell answers.
   - Shell assets are stale-while-revalidate: instant from cache,
     refreshed in the background for the next load.
   - Bump SHELL_VERSION on release: the new worker installs,
     activates immediately, and deletes the old shell cache.
     The runtime cache (posters, fonts) survives the bump.
   ============================================================ */
'use strict';

const SHELL_VERSION = '1.1.1';
const SHELL_CACHE = `llora-shell-${SHELL_VERSION}`;
const RUNTIME_CACHE = 'llora-runtime-v1';

const APP_SHELL = [
  './',
  './index.html',
  './styles.css',
  './app.js',
  './manifest.json',
  './assets/icons/favicon.png',
  './assets/icons/apple-touch-icon.png',
  './assets/icons/icon-512.png',
];

/* Only these same-origin paths are shell assets. Anything else on the
   origin (a README, a test fixture, another page sharing the host)
   must not be cached as shell or served stale. */
const SHELL_PATHS = new Set(APP_SHELL.map(u => new URL(u, self.location.href).pathname));
function isShellPath(url) {
  return SHELL_PATHS.has(url.pathname);
}

/* Same posters app.js shows while a background video loads
   (POSTER_BASE + preset id in app.js). Best-effort: a poster that
   fails to precache is runtime-cached on first online view. */
const POSTER_BASE = 'https://cdn.jsdelivr.net/gh/Llunatics/llora@assets/posters/';
const POSTERS = ['hujan-kaca', 'hutan-hujan', 'kota-malam', 'ruang-hangat', 'senja-laut']
  .map(id => `${POSTER_BASE}${id}.jpg`);

/* Cross-origin hosts worth runtime-caching: background posters and
   the digit-subset clock fonts. Everything else (YouTube embeds,
   custom background/playlist URLs) goes straight to the network. */
function isCacheableCrossOrigin(url) {
  if (url.hostname === 'cdn.jsdelivr.net') {
    return url.pathname.startsWith('/gh/Llunatics/llora@assets/posters/');
  }
  return url.hostname === 'fonts.googleapis.com' || url.hostname === 'fonts.gstatic.com';
}

const MEDIA_EXT = /\.(?:mp4|webm|mov|mp3|m4a|ogg|wav|flac)$/i;

self.addEventListener('install', event => {
  event.waitUntil((async () => {
    const shell = await caches.open(SHELL_CACHE);
    /* Add entries one by one: cache.addAll() is atomic, so a single
       missing icon would sink the whole offline install. The shell
       is only useful complete, but a partial shell that still boots
       beats no worker at all. */
    await Promise.allSettled(APP_SHELL.map(url => shell.add(url)));
    const runtime = await caches.open(RUNTIME_CACHE);
    await Promise.allSettled(POSTERS.map(url => runtime.add(url)));
    await self.skipWaiting();
  })());
});

self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    const names = await caches.keys();
    await Promise.all(names
      .filter(name => name.startsWith('llora-shell-') && name !== SHELL_CACHE)
      .map(name => caches.delete(name)));
    await self.clients.claim();
  })());
});

function cacheable(response) {
  /* 200s, plus opaque responses from the allowlisted font/poster
     hosts (no-cors font files). Never cache errors or redirects
     that landed somewhere unexpected. */
  return response && (response.ok || response.type === 'opaque');
}

async function staleWhileRevalidate(request, cacheName, event) {
  const cache = await caches.open(cacheName);
  const cached = await cache.match(request);
  const network = fetch(request).then(async response => {
    if (cacheable(response)) await cache.put(request, response.clone());
    return response;
  }).catch(() => null);
  if (event) event.waitUntil(network);
  if (cached) return cached;
  const response = await network;
  if (response) return response;
  /* Offline and never cached: degrade quietly instead of a synthetic
     504 (console error + broken-image icon). A missing poster becomes
     a transparent pixel, a missing font stylesheet empty CSS, so the
     timer UI falls back cleanly. Shell assets keep the honest 504. */
  const url = new URL(request.url);
  if (request.destination === 'image' || /\.(?:jpe?g|png|webp|gif|svg)$/i.test(url.pathname)) {
    return new Response(
      '<svg xmlns="http://www.w3.org/2000/svg" width="1" height="1"/>',
      { headers: { 'Content-Type': 'image/svg+xml' } });
  }
  if (request.destination === 'style' || request.destination === 'font' ||
      url.hostname === 'fonts.googleapis.com' || url.hostname === 'fonts.gstatic.com') {
    return new Response('', { headers: { 'Content-Type': 'text/css' } });
  }
  return new Response('', { status: 504, statusText: 'Offline and not cached' });
}

async function navigation(request) {
  const cache = await caches.open(SHELL_CACHE);
  try {
    const response = await fetch(request);
    /* Only a navigation to the shell itself may refresh the cached
       index. Caching any same-scope 200 here would let a visit to
       e.g. README.md poison the offline shell. */
    if (response.ok && isShellPath(new URL(request.url))) {
      await cache.put('./index.html', response.clone());
    }
    return response;
  } catch {
    const cached = await cache.match('./index.html') || await cache.match('./');
    if (cached) return cached;
    /* First visit ever, already offline: say so plainly instead of
       the browser's generic error page. */
    return new Response(
      '<!DOCTYPE html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">' +
      '<title>Llora — offline</title>' +
      '<body style="margin:0;min-height:100vh;display:grid;place-items:center;background:#0b0e14;color:#e8ecf4;' +
      'font-family:system-ui,sans-serif;text-align:center;padding:24px">' +
      '<div><h1 style="font-weight:200">Llora is offline</h1>' +
      '<p style="opacity:.7">Open Llora once while online and it will work offline from then on.</p></div>',
      { headers: { 'Content-Type': 'text/html; charset=utf-8' } },
    );
  }
}

self.addEventListener('fetch', event => {
  const { request } = event;
  if (request.method !== 'GET') return;
  /* Streaming media: never intercept Range requests or media files.
     Caching a 206 partial response would corrupt later playback. */
  if (request.headers.has('range')) return;
  if (request.destination === 'video' || request.destination === 'audio') return;

  const url = new URL(request.url);
  if (MEDIA_EXT.test(url.pathname)) return;

  if (request.mode === 'navigate') {
    event.respondWith(navigation(request));
    return;
  }
  if (url.origin === self.location.origin) {
    if (isShellPath(url)) {
      event.respondWith(staleWhileRevalidate(request, SHELL_CACHE, event));
    }
    return;
  }
  if (isCacheableCrossOrigin(url)) {
    event.respondWith(staleWhileRevalidate(request, RUNTIME_CACHE, event));
  }
  /* Anything else: default network handling, untouched. */
});
