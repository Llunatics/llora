#!/usr/bin/env python3
"""Offline PWA checks for Llora's service worker (Playwright + Chromium).

Loads Llora over a local HTTP server, waits for sw.js to activate,
verifies the app shell landed in Cache Storage, then cuts the network
and reloads: the clock must render from cache and the timer must run.
Background videos are expected to stay uncached (streaming only).
"""
import glob
import http.server
import os
import sys
import threading
import functools

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = 8907

Handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT)
srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()

passed, failed = 0, 0


def check(name, cond, extra=""):
    global passed, failed
    if cond:
        passed += 1
        print(f"  PASS {name}")
    else:
        failed += 1
        print(f"  FAIL {name} {extra}")


def chromium_path():
    hits = sorted(glob.glob(os.path.expanduser(
        "~/.cache/ms-playwright/chromium-*/chrome-linux64/chrome")))
    return hits[-1] if hits else None


with sync_playwright() as p:
    kwargs = {"args": ["--autoplay-policy=no-user-gesture-required"]}
    exe = chromium_path()
    if exe:
        kwargs["executable_path"] = exe
    b = p.chromium.launch(**kwargs)
    ctx = b.new_context(viewport={"width": 390, "height": 844})
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))

    pg.goto(f"http://127.0.0.1:{PORT}/index.html")
    pg.wait_for_timeout(1000)
    check("page loads online, clock visible", pg.is_visible("#clockCard"))

    # service worker registers and activates
    state = pg.evaluate("""async () => {
      const reg = await navigator.serviceWorker.ready;
      return reg.active ? reg.active.state : 'none';
    }""")
    check("service worker active", state == "activated", f"state={state}")

    # app shell precached; no media files in any cache
    cached = pg.evaluate("""async () => {
      const out = [];
      for (const name of await caches.keys()) {
        const cache = await caches.open(name);
        for (const req of await cache.keys()) out.push(req.url);
      }
      return out;
    }""")
    joined = "\n".join(cached)
    for asset in ("index.html", "styles.css", "app.js", "manifest.json"):
        check(f"shell cached: {asset}", asset in joined)
    check("no video/audio cached (streaming only)",
          not any(u.split("?")[0].endswith((".mp4", ".webm", ".mp3")) for u in cached),
          joined)

    # go offline and reload: shell must answer from cache
    ctx.set_offline(True)
    pg.reload()
    pg.wait_for_timeout(1200)
    check("offline reload renders clock", pg.is_visible("#clockCard"))
    check("offline time display present",
          ":" in pg.inner_text("[data-time]"))

    # timer actually runs offline (6s focus, watch it count down)
    pg.evaluate("S.durations.focus = 0.1; T.remaining = durSec('focus'); render();")
    pg.click("#btnStartPause")
    pg.wait_for_timeout(1600)
    rem = pg.evaluate("T.remaining")
    check("timer counts down offline", 3 <= rem < 6, f"remaining={rem}")
    pg.click("#btnStartPause")

    # audit regression: visiting another same-scope page must not
    # poison the cached shell index
    ctx.set_offline(False)
    pg.goto(f"http://127.0.0.1:{PORT}/README.md")
    pg.wait_for_timeout(800)
    head = pg.evaluate("""async () => {
      for (const name of await caches.keys()) {
        if (!name.startsWith('llora-shell-')) continue;
        const cache = await caches.open(name);
        const r = await cache.match('./index.html');
        if (r) return (await r.text()).slice(0, 60);
      }
      return 'none';
    }""")
    check("README navigation does not poison shell cache",
          head.startswith("<!DOCTYPE html>"), head)

    # audit regression: uncached poster/font offline degrade quietly,
    # no synthetic 504
    ctx.set_offline(True)
    statuses = pg.evaluate("""async () => {
      const img = await fetch('https://cdn.jsdelivr.net/gh/Llunatics/llora@assets/posters/never-cached.jpg')
        .then(r => r.status).catch(() => 0);
      const css = await fetch('https://fonts.googleapis.com/css2?family=NeverCached')
        .then(r => r.status).catch(() => 0);
      return [img, css];
    }""")
    check("uncached poster/font offline: no 504", statuses == [200, 200],
          str(statuses))

    check("no page errors", not errors, "; ".join(errors))
    b.close()

print(f"\n{passed} passed, {failed} failed")
sys.exit(1 if failed else 0)
