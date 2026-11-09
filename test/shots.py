#!/usr/bin/env python3
"""Clean screenshots for README: local bg video playing, timer running."""
import http.server, threading, functools, shutil, os, sys, glob
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = 8902

src_bg = "/home/hatch/workspace/.tmp-vids/rain-glass.mp4"
dst_bg = os.path.join(ROOT, "test-bg.mp4")
if os.path.exists(src_bg):
    shutil.copy(src_bg, dst_bg)
elif not os.path.exists(dst_bg):
    os.system(f"ffmpeg -hide_banner -loglevel error -f lavfi -i 'testsrc=duration=4:size=640x360:rate=30' "
              f"-c:v libx264 -pix_fmt yuv420p -movflags +faststart -y {dst_bg}")

Handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT)
srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()

def find_chrome():
    for p in ["/home/hatch/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome",
              "/home/hatch/.cache/ms-playwright/chromium-1243/chrome-linux64/chrome"]:
        if os.path.exists(p):
            return p
    matches = glob.glob(os.path.expanduser("~/.cache/ms-playwright/chromium-*/chrome-linux*/chrome"))
    if matches:
        return sorted(matches)[-1]
    for cmd in ["chromium", "chromium-browser", "google-chrome", "google-chrome-stable"]:
        w = shutil.which(cmd)
        if w:
            return w
    return None

CHROME = find_chrome()

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=CHROME,
                          args=["--autoplay-policy=no-user-gesture-required"])
    pg = b.new_page(viewport={"width": 1440, "height": 900})
    pg.goto(f"http://127.0.0.1:{PORT}/index.html")
    pg.wait_for_timeout(1200)
    # local bg (VM proxy blocks remote), start a session, type one-thing
    pg.evaluate(f"S.bgCustom = 'http://127.0.0.1:{PORT}/test-bg.mp4'; S.bgId='custom'; S.hening=false; save(); switchBackground();")
    pg.wait_for_timeout(3500)
    pg.evaluate("S.durations.focus = 25; T.remaining = 24*60+59; start();")
    pg.fill("#oneThingInput", "Selesaikan desain")
    pg.wait_for_timeout(1200)
    shot_dir = os.path.join(ROOT, "test", "shots")
    os.makedirs(shot_dir, exist_ok=True)
    pg.set_viewport_size({"width": 390, "height": 844})
    pg.wait_for_timeout(600)
    pg.screenshot(path=os.path.join(shot_dir, "screenshot-mobile.png"))
    pg.set_viewport_size({"width": 1440, "height": 900})
    pg.wait_for_timeout(600)
    pg.screenshot(path=os.path.join(shot_dir, "screenshot-desktop.png"))
    b.close()
srv.shutdown()
os.remove(os.path.join(ROOT, "test-bg.mp4"))
print("screenshots refreshed")
