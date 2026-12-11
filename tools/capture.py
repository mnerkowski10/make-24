"""Film the real app: one screenshot per narration line, plus the box of whatever the narrator points at."""
import sys, json, functools, threading, http.server
sys.path.insert(0, '/home/claude/make-24/tests')
from conftest import _route_fonts
from playwright.sync_api import sync_playwright
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(http.server.SimpleHTTPRequestHandler, directory='/home/claude/make-24'))
srv.RequestHandlerClass.log_message = lambda *a: None
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{srv.server_address[1]}/index.html"
W, H, DSF = 390, 693, 1080 / 390 * 0.8      # phone screen drawn at 864 x 1536
shots = []
with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={'width': W, 'height': H}, device_scale_factor=DSF)
    _route_fonts(ctx)
    for h in ("firestore.googleapis.com", "identitytoolkit.googleapis.com", "securetoken.googleapis.com"):
        ctx.route(f"**/{h}/**", lambda r: r.abort())
    ctx.add_init_script("window.__noBoot=1;localStorage.setItem('make24font','fraunces');localStorage.setItem('make24me',JSON.stringify({name:'Mia',color:'#7048e8'}))")
    pg = ctx.new_page(); pg.goto(URL); pg.evaluate("document.fonts.ready"); pg.wait_for_timeout(300)
    def box(sel):
        if not sel: return None
        bb = pg.locator(sel).first.bounding_box()
        return [bb['x'], bb['y'], bb['width'], bb['height']]
    def snap(name, ring=None, rings=None):
        pg.wait_for_timeout(120)
        pg.screenshot(path=f'/tmp/vid/{name}.jpg', type='jpeg', quality=92)
        rs = [box(r) for r in (rings or ([ring] if ring else []))]
        shots.append({'name': name, 'rings': rs})
    card = lambda n: f'#sCards button[aria-label="Card {n}"]'
    op = lambda o: f'#solo .ops button[data-op="{o}"]'
    snap('menu')
    pg.click('#soloBtn'); pg.click('#lvl button[data-l="easy"]'); pg.click('#start'); pg.wait_for_timeout(300)
    pg.evaluate("__m24.E.start([6,4,2,1], __m24.E.els, __m24.E.onEnd)"); pg.wait_for_timeout(700)
    snap('hand', rings=['#sCards'])
    snap('ops', rings=['#solo .ops'])
    snap('hand2', rings=[card(6), card(4), card(2), card(1)])
    pg.click(card(2)); snap('t2', ring=card(2))
    pg.click(op('-')); snap('tminus', ring=op('-'))
    pg.click(card(1)); pg.wait_for_timeout(400); snap('r1', ring='#sCards button[aria-label="Card 1"]')
    pg.click(card(6)); snap('t6', ring=card(6))
    pg.click(op('*')); snap('ttimes', ring=op('*'))
    pg.click(card(4)); pg.wait_for_timeout(400); snap('r24', ring=card(24))
    snap('t24', ring=card(24))              # the new 24 is already picked
    pg.click(op('*')); snap('ttimes2', ring=op('*'))
    pg.click(card(1)); pg.wait_for_timeout(700); snap('win', ring=card(24))
    pg.evaluate("__m24.E.start([8,3,8,3], __m24.E.els, __m24.E.onEnd)"); pg.wait_for_timeout(700)
    snap('help', rings=['#solo [data-undo]', '#sHint'])
    snap('whole', rings=['#sCards'])
    pg.click('#solo [data-home]'); pg.wait_for_timeout(300)
    snap('m_daily', ring='#dailyCard'); snap('m_chal', ring='#chalBtn'); snap('m_person', ring='#personBtn'); snap('m_solo', ring='#soloBtn')
    b.close()
json.dump(shots, open('/tmp/vid/shots.json', 'w'), indent=1)
print(len(shots), 'shots')
