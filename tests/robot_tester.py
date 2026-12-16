"""Robot tester ("Tess"): opens Owl Hours in a real headless browser and checks it works.

Checks, in customer mode and engineering (Lab) mode:
  - no JavaScript errors on load
  - the clock wheel draws and the needle readout fills in
  - every bottom tab opens its pane
  - page weight and load time (reported, with a size ceiling)
Usage: python tests/robot_tester.py [folder]   (default: repo root). Exit code 1 = failed.
"""
import json as _json
import sys, os, json, time, threading, functools, http.server, socketserver
from playwright.sync_api import sync_playwright

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), ".."))
MAX_HTML_KB = 425  # 4.9.2: raised from 400 for the prices board + Profile; HQ office code is the next candidate to lazy-load
IGNORE = ("Failed to load resource", "net::ERR", "favicon", "ServiceWorker", "service worker")


try:
    CLIENT_VER = str(_json.load(open(__import__('os').path.join(__import__('os').path.dirname(__import__('os').path.abspath(__file__)), '..', 'access.json'))).get('client_ver', 1))
except Exception:
    CLIENT_VER = '1'


def serve():
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    h = functools.partial(Quiet, directory=ROOT)
    s = socketserver.ThreadingTCPServer(("127.0.0.1", 0), h)
    s.daemon_threads = True
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


def run(page, url, mode, fails, notes):
    errs, reqs = [], {}
    page.on("request", lambda r: r.url.split("?")[0].endswith(".json") and reqs.__setitem__(r.url.split("?")[0].rsplit("/", 1)[-1], reqs.get(r.url.split("?")[0].rsplit("/", 1)[-1], 0) + 1))
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: m.type == "error" and not any(i in m.text for i in IGNORE) and errs.append(m.text))
    page.add_init_script(
        "try{localStorage.setItem('oh_mode','%s');localStorage.setItem('oh_tour2','1');localStorage.setItem('oh_tour','1');"
        "localStorage.setItem('oh_client','%s')}catch(e){}" % (mode, CLIENT_VER))
    t0 = time.time()
    page.goto(url, wait_until="load")
    page.wait_for_timeout(2500)
    notes.append(f"{mode}: loaded in {time.time()-t0:.1f}s")
    if page.locator("svg").count() < 1:
        fails.append(f"{mode}: no clock drawing found")
    if mode == "customer":
        if not page.locator("#simpleCard").is_visible():
            fails.append("customer: simple opening screen not showing")
        elif "Reading" in (page.locator("#sNow").text_content() or ""):
            fails.append("customer: 'Right now' sentence never filled in")
        if "updating" in (page.locator("#sWatch").text_content() or ""):
            fails.append("customer: 'What to watch' failed to load the calendar")
    tabs = page.locator("#tabbar button[data-tab]")
    n = tabs.count()
    if n < 5:
        fails.append(f"{mode}: only {n} tabs")
    for i in range(n):
        b = tabs.nth(i)
        if not b.is_visible():
            continue
        name = b.get_attribute("data-tab")
        b.click()
        page.wait_for_timeout(500)
        if page.evaluate("document.body.dataset.tab") != name:
            fails.append(f"{mode}: tab '{name}' did not open")
    dup = {k: v for k, v in reqs.items() if v > 1}
    notes.append(f"{mode}: {sum(reqs.values())} data downloads" + (f", repeats {dup}" if dup else ", no repeats"))
    for e in errs:
        fails.append(f"{mode}: JS error: {e[:200]}")


def main():
    fails, notes = [], []
    kb = os.path.getsize(os.path.join(ROOT, "index.html")) / 1024
    notes.append(f"index.html {kb:.0f} KB")
    if kb > MAX_HTML_KB:
        fails.append(f"index.html is {kb:.0f} KB (limit {MAX_HTML_KB} KB)")
    srv = serve()
    url = f"http://127.0.0.1:{srv.server_address[1]}/index.html"
    with sync_playwright() as p:
        br = p.chromium.launch()
        for mode in ("customer", "eng"):
            ctx = br.new_context(viewport={"width": 390, "height": 844}, service_workers="block")
            run(ctx.new_page(), url, mode, fails, notes)
            ctx.close()
        for pg_name in ("index", "hub", "desk", "forecast"):
            ctx = br.new_context(viewport={"width": 390, "height": 844})
            page = ctx.new_page(); errs = []
            page.on("pageerror", lambda e: errs.append(str(e)))
            page.goto(url.replace("index.html", f"prime/{pg_name}.html"), wait_until="load")
            page.wait_for_timeout(1500)
            if not any(w in page.inner_text("body").upper() for w in ("PRIME", "ARCOS")):
                fails.append(f"prime/{pg_name}: page did not render")
            for e in errs:
                fails.append(f"prime/{pg_name}: JS error: {e[:200]}")
            ctx.close()
        notes.append("prime suite: 4 pages checked")
        br.close()
    srv.shutdown()
    print("\n".join(notes))
    if fails:
        print("FAILED:\n- " + "\n- ".join(fails))
        sys.exit(1)
    print("PASSED: all checks")


if __name__ == "__main__":
    main()
