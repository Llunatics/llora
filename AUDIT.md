# Audit notes

## v1.1.0 — true offline PWA (2026-12-21)

Llora already shipped a manifest, so it installed like an app — but with no
service worker it still died without a connection, even though the timer and
the procedural soundscape are entirely local. This release adds `sw.js`.

### Design

- **Precached on install:** the app shell (`index.html`, `styles.css`,
  `app.js`, `manifest.json`, icons) in a versioned cache
  (`llora-shell-1.1.0`), plus the five background posters in a runtime cache
  that survives shell updates. Entries are added one by one with
  `Promise.allSettled` — `cache.addAll()` is atomic, so one missing icon
  would have sunk the whole offline install.
- **Runtime-cached:** clock fonts (`fonts.googleapis.com` /
  `fonts.gstatic.com`) and poster images, stale-while-revalidate, so a clock
  style you have used once keeps its typeface offline.
- **Never cached:** background videos and playlist media. Range requests and
  `video`/`audio` destinations bypass the worker entirely; caching a `206`
  partial response would corrupt later playback, and five 1080p videos would
  eat the cache quota for little gain. Offline, the poster photo stands in.
- **Cross-origin allowlist:** only the poster path on jsDelivr and the two
  Google Fonts hosts are intercepted. YouTube embeds and custom
  background/playlist URLs go straight to the network, untouched.
- **Updates cannot get stuck:** navigations are network-first (fresh
  `index.html` online, cached shell offline), shell assets are
  stale-while-revalidate, and the page checks for a new worker on load,
  hourly, and when the tab regains focus. A new worker activates immediately
  (`skipWaiting` + `clients.claim`) and deletes the old shell cache; the
  running session is not force-reloaded, so a focus timer is never
  interrupted by an update.
- **First visit while offline** (nothing cached yet) gets a plain Llora
  offline page instead of the browser's generic error.
- Going offline/online mid-session shows a toast; the timer and soundscape
  keep working either way.

### Verification

- `test/offline-sw.py` (new, 11 checks, phone viewport 390×844): loads
  Llora, waits for the worker to activate, asserts the shell is in Cache
  Storage and no media file is, then cuts the network, reloads, and confirms
  the clock renders and the timer counts down offline. All passing.
- `test/logic-date.py` re-run green (7/7) after the change.
- Poster URLs verified live on jsDelivr (`200 image/jpeg`,
  `access-control-allow-origin: *`), so precaching them works in a real
  browser; in the sandbox VM the egress proxy blocks them, which is why
  poster precaching is best-effort rather than install-blocking.
- Test scripts no longer hardcode a Playwright Chromium build path
  (`chromium-1248` no longer existed, so the suite could not start); they
  discover the newest installed build.

### Known limits

- A background video, YouTube background, or playlist track still needs a
  connection — offline you get the poster, the timer, the clock, and the
  soundscape.
- A clock style never opened online falls back to a system font offline
  until its subset font has been fetched once.
- `file://` opens run without the worker (service workers need http(s) or
  localhost); everything else works as before.
