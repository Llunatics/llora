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

## Audit round — v1.1.1 (2026-12-22)

Independent audit of the v1.1.0 offline worker. Three findings, all in
`sw.js`, all fixed:

1. **Shell cache poisoning.** The navigation handler cached *any*
   same-scope `200` response as `./index.html`. Visiting another page
   on the same host (verified with `README.md`) overwrote the cached
   shell, so the next offline open would have served that page instead
   of Llora. Only navigations to the shell itself now refresh the
   cached index.
2. **Unbounded same-origin caching.** Every same-origin GET was
   stale-while-revalidate into the shell cache, including pages and
   fixtures that are not part of the app. Only the precached shell
   paths are intercepted now; everything else goes straight to the
   network.
3. **Synthetic 504s.** An uncached poster or clock font fetched
   offline returned a synthetic `504`, producing console errors and a
   broken-image icon. Missing posters now degrade to a transparent
   pixel and missing font CSS to empty CSS, so the UI falls back
   cleanly. Cache writes are also awaited via `event.waitUntil`.

Verification: `test/run-tests.py` 185/185 (was 184/185 — the one
failure was the synthetic 504), `test/offline-sw.py` 13/13 including
two new regression checks (README navigation cannot poison the shell;
uncached poster/font offline return no 504), `test/logic-date.py` 7/7.
Adversarial state probe: a playlist title and one-thing text carrying
`<img onerror>` / `<svg onload>` payloads render as inert text
(`textContent`), no script execution. Phone viewport 390x844 checked:
no horizontal overflow.

Verdict: v1.1.1 solid. Known limits from v1.1.0 still apply (video and
playlist media stay streaming; a clock style never opened online falls
back to a system font offline).
