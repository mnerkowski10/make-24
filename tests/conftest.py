"""Shared fixtures: a local web server for the game, a browser, and helpers.

Run:  pip install pytest playwright && playwright install chromium
      npm i --prefix tests @fontsource/rubik @fontsource/inter   (optional: real fonts)
      pytest tests -q
"""
import functools
import http.server
import json
import os
import pathlib
import threading

import pytest
from fakefb import FakeFB  # noqa: F401  (re-exported for tests)
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
SHOTS = ROOT / "tests" / "screenshots"
FONT_DIRS = [ROOT / "tests" / "node_modules" / "@fontsource", pathlib.Path("/tmp/fonts/node_modules/@fontsource")]
FONT_FILES = {
    ("Fraunces", 600): "fraunces/files/fraunces-latin-600-normal.woff2",
    ("Fraunces", 700): "fraunces/files/fraunces-latin-700-normal.woff2",
    ("Manrope", 500): "manrope/files/manrope-latin-500-normal.woff2",
    ("Manrope", 400): "manrope/files/manrope-latin-400-normal.woff2",
    ("Manrope", 600): "manrope/files/manrope-latin-600-normal.woff2",
    ("Manrope", 700): "manrope/files/manrope-latin-700-normal.woff2",
    ("Manrope", 800): "manrope/files/manrope-latin-800-normal.woff2",
    ("Rubik", 600): "rubik/files/rubik-latin-600-normal.woff2",
    ("Rubik", 700): "rubik/files/rubik-latin-700-normal.woff2",
    ("Rubik", 800): "rubik/files/rubik-latin-800-normal.woff2",
}


def _font_dir():
    for d in FONT_DIRS:
        if (d / "fraunces").exists() and (d / "manrope").exists():
            return d
    return None


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


@pytest.fixture(scope="session")
def server():
    handler = functools.partial(_Quiet, directory=str(ROOT))
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def _route_fonts(ctx):
    fd = _font_dir()
    if not fd:
        ctx.route("**/fonts.googleapis.com/**", lambda r: r.abort())
        return
    css = "".join(
        f"@font-face{{font-family:'{fam}';font-weight:{w};font-style:normal;font-display:block;"
        f"src:url(https://fonts.gstatic.com/{rel}) format('woff2')}}"
        for (fam, w), rel in FONT_FILES.items()
    )
    ctx.route("**/fonts.googleapis.com/**", lambda r: r.fulfill(status=200, content_type="text/css", body=css))
    ctx.route("**/fonts.gstatic.com/**", lambda r: r.fulfill(
        status=200, content_type="font/woff2",
        body=(fd / r.request.url.split("fonts.gstatic.com/")[1]).read_bytes()))


FAKE_MCP = """
(() => {
  const cfg = window.__fakeCfg || {};
  const calls = window.__mcpCalls = [];
  const err = (code) => Object.assign(new Error(code), {code, message: code});
  const mcp = {
    callTool(server, tool, input, opts) {
      calls.push({server, tool, input: JSON.parse(JSON.stringify(input))});
      const f = (cfg.fail || {})[tool];
      if (f) return Promise.reject(err(f));
      if (tool === 'get_values') return Promise.resolve({payload: {range: input.range, values: cfg.rows || []}});
      return Promise.resolve({payload: {content: {status: 'success'}}});
    }
  };
  window.claude = {use: (name) => Promise.resolve(name === 'mcp' ? (cfg.noMcp ? null : mcp) : null)};
})();
"""


DEFAULT_ME = {"name": "Mark", "color": "#7048e8"}   # a profile already set up, like a returning player


@pytest.fixture
def open_game(browser, server):
    """open_game(w, h, sheets=None|dict) -> page. sheets dict switches on the fake Google Sheets connector."""
    ctxs = []

    def _open(w=390, h=844, sheets=None, storage=None, fb=None, path="/index.html", me=DEFAULT_ME, boot=False, font="fraunces", gate=False, pro=True):
        ctx = browser.new_context(viewport={"width": w, "height": h}, has_touch=True, device_scale_factor=2)
        _route_fonts(ctx)
        if not boot:
            ctx.add_init_script("window.__noBoot = 1;")
        if not gate:
            ctx.add_init_script("window.__noGate = 1;")
        if pro:
            ctx.add_init_script("window.__pro = 1;")
        else:
            ctx.add_init_script("window.__paywall = 1;")
        if font:
            ctx.add_init_script(f"localStorage.setItem('make24font', '{font}'); localStorage.setItem('make24fontAuto', '1');")
        if me:
            ctx.add_init_script(f"if (!localStorage.getItem('make24me')) localStorage.setItem('make24me', {json.dumps(json.dumps(me))});")
        push_calls = []
        def _push(route):
            req = route.request
            if req.method == "GET":
                return route.fulfill(status=200, content_type="application/json", body='{"ok":true,"key":"BE9f4j8CtImYcAUbOkgpQLhqG6tI1lsTdg_bN36UCKGHazByfm_lZvcnGO6TznnvTvE7mCLjJdS9vSfywN18K3k"}')
            if req.method == "OPTIONS":
                return route.fulfill(status=204, headers={"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "*", "Access-Control-Allow-Methods": "POST"})
            push_calls.append((req.url.rsplit("/", 1)[-1], json.loads(req.post_data or "{}")))
            route.fulfill(status=200, content_type="application/json", headers={"Access-Control-Allow-Origin": "*"}, body='{"ok":true}')
        ctx.route("**/make24-push.mark-nerkowski.workers.dev/**", _push)
        if fb is not None:
            fb.attach(ctx)
        else:   # never reach the real Firebase from tests
            for host in ("firestore.googleapis.com", "identitytoolkit.googleapis.com", "securetoken.googleapis.com"):
                ctx.route(f"**/{host}/**", lambda r: r.abort())
        if sheets is not None:
            ctx.add_init_script(f"window.__fakeCfg={json.dumps(sheets)};")
            ctx.add_init_script(FAKE_MCP)
        if storage:
            ctx.add_init_script("".join(f"localStorage.setItem({json.dumps(k)},{json.dumps(json.dumps(v))});" for k, v in storage.items()))
        page = ctx.new_page()
        page.set_default_timeout(10000)
        page.errors = []
        page.push_calls = push_calls
        page.on("pageerror", lambda e: page.errors.append(str(e)))
        page.on("console", lambda m: m.type == "error" and "fonts" not in m.text and "Failed to load resource" not in m.text and page.errors.append(m.text))
        page.goto(server + path)
        page.wait_for_function("window.__m24")
        page.evaluate("document.fonts.ready")
        ctxs.append(ctx)
        return page

    yield _open
    for c in ctxs:
        c.close()


def _step_for(sel):
    if sel.startswith("#count"):
        return 1
    if sel.startswith(("#plist", "#pn")):
        return 2
    if sel.startswith(("#lvl", "#sty", "#tgt", "#start")):
        return 3
    return None


def open_setup(page, solo=False):
    """From the home menu into In person (or Solo) setup."""
    if page.is_visible("#menu"):
        page.click("#soloBtn" if solo else "#personBtn")


def goto_step(page, n):
    open_setup(page)
    if not page.is_visible(f'#home .step[data-step="{n}"]'):
        page.click(f'#steps button[data-step="{n}"]')


def hclick(page, sel):
    """Click a home-screen control, moving to its setup step first, as a person would."""
    n = _step_for(sel)
    if n:
        goto_step(page, n)
    page.click(sel)


def hfill(page, sel, value):
    goto_step(page, 2)
    page.fill(sel, value)


def setup_players(page, names, level="mixed", colors=None):
    if len(names) == 1:                      # solo plays as your profile
        page.evaluate("([n, c]) => __m24.setMe(n, c)", [names[0], colors[0] if colors else None])
        if not page.is_visible("#menu"):
            page.click("#toMenu")
        page.click("#soloBtn")
        page.click(f'#lvl button[data-l="{level}"]')
        page.click("#start")
        return
    hclick(page, f'#count button[data-n="{len(names)}"]')
    for i, n in enumerate(names):
        hfill(page, f"#pn{i}", n)
    if colors:
        for i, c in enumerate(colors):
            hclick(page, f'#plist .sw button[data-p="{i}"][data-c="{c}"]')
    hclick(page, f'#lvl button[data-l="{level}"]')
    hclick(page, "#start")


SOLVE_JS = """
async (root) => {
  // Plays the current hand to 24 by tapping cards and operators like a person would.
  const M = window.__m24, E = M.E, wait = ms => new Promise(r => setTimeout(r, ms));
  for (let guard = 0; guard < 6 && !E.done; guard++) {
    const sol = M.solve(E.cards, 1)[0];
    if (!sol) return 'unsolvable';
    const st = sol.steps[0];
    const ia = E.cards.findIndex(f => f[0] === st.a.f[0] && f[1] === st.a.f[1]);
    const ib = E.cards.findIndex((f, k) => k !== ia && f[0] === st.b.f[0] && f[1] === st.b.f[1]);
    const cards = document.querySelectorAll(root + ' button.card');
    cards[ia].click(); await wait(20);
    document.querySelector(root + ' [data-op="' + st.op + '"]').click(); await wait(20);
    document.querySelectorAll(root + ' button.card')[ib].click(); await wait(20);
  }
  return E.done ? 'done' : 'stuck';
}
"""


def solve_hand(page, root):
    return page.evaluate(SOLVE_JS, root)


def shot(page, name):
    SHOTS.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(SHOTS / f"{name}.png"))
