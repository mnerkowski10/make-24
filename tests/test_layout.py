"""Layout QA: every screen at many phone, tablet and desktop sizes.

Checks automatically for: sideways scrolling, numbers spilling out of cards, overlapping
controls in table mode, anything off screen, tap targets that are too small, cut-off names.
Saves a screenshot of every case to tests/screenshots/ for a human look.
"""
import pytest

from conftest import setup_players, hclick, hfill, goto_step, shot

SIZES = [
    (360, 640), (375, 667), (390, 844), (412, 915), (430, 932),          # phones, upright
    (640, 360), (667, 375), (740, 360), (844, 390), (915, 412), (932, 430),  # phones, sideways
    (768, 1024), (1024, 768), (1280, 800),                               # tablet, desktop
]
LONG = ["Maximiliana-Rose", "Bartholomew Jr", "Christopher", "Anastasia Lee"]

CHECK_JS = """
(mode) => {
  const issues = [], W = innerWidth, H = innerHeight;
  const vis = el => { if (!el) return false; const r = el.getBoundingClientRect(); const cs = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && cs.visibility !== 'hidden' && cs.display !== 'none' && !el.closest('[hidden]'); };
  const R = el => el.getBoundingClientRect();
  const inside = (a, b, t = 1.5) => a.left >= b.left - t && a.right <= b.right + t && a.top >= b.top - t && a.bottom <= b.bottom + t;
  const overlap = (a, b) => Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1;
  const name = el => el.id ? '#' + el.id : el.className ? '.' + String(el.className).split(' ').join('.') : el.tagName;
  if (document.documentElement.scrollWidth > W + 1) issues.push('page scrolls sideways (' + document.documentElement.scrollWidth + 'px)');
  for (const c of document.querySelectorAll('.card')) {
    if (!vis(c)) continue;
    const cr = R(c);
    for (const part of c.querySelectorAll('.n, .c')) {
      if (getComputedStyle(part).display === 'none') continue;
      const range = document.createRange(); range.selectNodeContents(part);
      const tr = range.getBoundingClientRect();
      if (!inside(tr, cr)) issues.push('card text "' + part.textContent + '" spills out of its card');
    }
    const n = c.querySelector('.n'), t = c.querySelector('.c.t'), b = c.querySelector('.c.b');
    const rn = document.createRange(); rn.selectNodeContents(n); const nr = rn.getBoundingClientRect();
    for (const pip of [t, b]) { const rp = document.createRange(); rp.selectNodeContents(pip); if (overlap(nr, rp.getBoundingClientRect())) issues.push('corner number overlaps big number on card ' + n.textContent); }
  }
  if (mode === 'table') {
    const pads = [...document.querySelectorAll('.pad')].filter(vis);
    const side = [...document.querySelectorAll('.tb')].filter(vis);
    const mid = ['#tCards', '#tMsg', '#tLv'].map(s => document.querySelector(s)).filter(vis);
    const things = [...pads, ...side, ...mid];
    for (const el of things) { let r = R(el); if (el.id === 'tMsg' || el.id === 'tLv') { const g = document.createRange(); g.selectNodeContents(el); r = g.getBoundingClientRect(); } if (!inside(r, {left: 0, top: 0, right: W, bottom: H}, 0.5)) issues.push(name(el) + ' is off screen'); }
    for (let i = 0; i < things.length; i++) for (let j = i + 1; j < things.length; j++) {
      const a = things[i], b = things[j];
      if (a.id === 'tMsg' && !a.textContent.trim()) continue;
      let ra = R(a), rb = R(b);
      if (a.id === 'tMsg' || a.id === 'tLv') { const r = document.createRange(); r.selectNodeContents(a); ra = r.getBoundingClientRect(); }
      if (b.id === 'tMsg' || b.id === 'tLv') { const r = document.createRange(); r.selectNodeContents(b); rb = r.getBoundingClientRect(); }
      if (overlap(ra, rb)) issues.push(name(a) + ' overlaps ' + name(b) + (a.textContent ? ' (' + a.textContent.trim().slice(0, 20) + ')' : ''));
    }
    for (const p of pads) { const nm = p.querySelector('b'); if (nm.scrollWidth > nm.clientWidth + 1 && getComputedStyle(nm).textOverflow !== 'ellipsis') issues.push('name cut off: ' + nm.textContent); }
  }
  if (mode === 'flip') {
    const pads = [...document.querySelectorAll('#fStrips .slab')].filter(vis), side = [...document.querySelectorAll('.tb')].filter(vis);
    const strips = [...document.querySelectorAll('#fStrips .strip')], cards = [...document.querySelectorAll('#fStrips .scard')], tap = document.querySelector('#fTap'), tr = R(tap);
    for (const el of [...cards, tap, ...pads, ...side]) if (!inside(R(el), {left: 0, top: 0, right: W, bottom: H}, 0.5)) issues.push(name(el) + ' off screen');
    for (const el of [...cards, tap]) for (const o of [...pads, ...side]) if (overlap(R(o), R(el))) issues.push(name(o) + ' overlaps ' + name(el));
    for (const p of pads) for (const o of side) if (overlap(R(p), R(o))) issues.push(name(p) + ' overlaps ' + name(o));
    for (const o of side) for (const st of strips) if (overlap(R(o), R(st))) issues.push(name(o) + ' overlaps a strip');
    for (let i = 0; i < strips.length; i++) { if (overlap(R(strips[i]), tr)) issues.push('a strip touches the tap circle'); for (let j = i + 1; j < strips.length; j++) if (overlap(R(strips[i]), R(strips[j]))) issues.push('strips overlap: ' + strips[i].className + ' / ' + strips[j].className); }
    const bn = document.querySelector('#fBanner'); if (vis(bn) && !inside(R(bn), {left: 0, top: 0, right: W, bottom: H}, 0.5)) issues.push('banner off screen');
    if (tr.width < 56) issues.push('tap circle too small: ' + Math.round(tr.width));
    for (const n of document.querySelectorAll('#fStrips .nbig')) { const fs = parseFloat(getComputedStyle(n).fontSize); if (fs < (Math.min(W, H) >= 360 ? 32 : 26)) issues.push('card numbers too small: ' + Math.round(fs) + 'px'); }
  }
  if (mode === 'overlay-who') { const b = document.querySelector('#who .obox'); if (!inside(R(b), {left: 0, top: 0, right: W, bottom: H}, 0.5)) issues.push('who-tapped box off screen'); }
  if (mode === 'solve' || mode === 'overlay') {
    const box = document.querySelector(mode === 'solve' ? '#solve .sin' : '.ovl:not([hidden]) .obox');
    const parts = mode === 'solve' ? ['#vWho', '#vClock', '#vCards', '#solve .ops', '#solve .sacts'] : ['.ovl:not([hidden]) h2', '.ovl:not([hidden]) .obtns', '.ovl:not([hidden]) .srow'];
    for (const s of parts) { const el = document.querySelector(s); if (!el) continue; const bx = mode === 'solve' ? null : document.querySelector('.ovl:not([hidden]) .obox'); if (bx && !inside(R(el), R(bx), 1)) issues.push(s + ' is scrolled out of view'); if (!inside(R(el), {left: 0, top: 0, right: W, bottom: H}, 0.5)) issues.push(s + ' is off screen'); }
    if (mode === 'solve' && box.scrollHeight > box.clientHeight + 2 && R(box).height > H) issues.push('solve screen taller than the phone');
  }
  // every card number the same size (4-digit results may shrink to fit)
  const sizes = new Set([...document.querySelectorAll('.card .n:not(.n4)')].filter(vis).map(n => Math.round(parseFloat(getComputedStyle(n).fontSize))));
  if (mode !== 'home' && sizes.size > 1) { const byGroup = {}; document.querySelectorAll('.card .n:not(.n4)').forEach(n => { if (!vis(n)) return; const g = n.closest('.cards,.tcards,.vcards'); const k = g ? g.id : 'x'; (byGroup[k] = byGroup[k] || new Set()).add(Math.round(parseFloat(getComputedStyle(n).fontSize))); }); for (const [g, ss] of Object.entries(byGroup)) if (ss.size > 1) issues.push('card numbers differ in size in ' + g + ': ' + [...ss].join(', ')); }
  // design checks: labels that wrap onto two lines, lonely last words, and screens that leave half the phone empty
  for (const b of document.querySelectorAll('button.btn, button.go, .seg button, .tb, .op')) {
    if (!vis(b)) continue;
    if (b.classList.contains('tb')) continue;
    const parts = b.querySelector('small') ? [...b.childNodes] : [b];   // titled tiles: each line on its own
    for (const part of parts) {
      if (part.nodeType === 3 && !part.textContent.trim()) continue;
      const r = document.createRange(); r.selectNodeContents(part);
      const lines = new Set([...r.getClientRects()].filter(x => x.width > 2).map(x => Math.round(x.top)));
      if (lines.size > 1) issues.push('button label wraps: "' + part.textContent.trim() + '"');
    }
  }
  if ((mode === 'solo' || mode === 'home') && H > W && W <= 500) {
    const main = document.querySelector(mode === 'solo' ? '#solo' : '#home');
    const kids = [...main.children].filter(vis);
    const bottom = Math.max(...kids.map(k => R(k).bottom));
    if (mode === 'home' && document.documentElement.scrollWidth > W + 1) issues.push('home scrolls sideways');
    if (mode === 'home') { const rb = document.querySelector('#ribbon'), nv = document.querySelector('.hnav'); if (vis(rb) && (overlap(R(rb), R(nv)) || R(rb).bottom > H)) issues.push('leader ribbon hidden behind the buttons'); }
    if (mode === 'solo' && document.documentElement.scrollHeight > H + 1) issues.push('solo screen scrolls: ' + document.documentElement.scrollHeight + 'px tall');
    if (mode === 'solo' && bottom < H * 0.8) issues.push('solo screen leaves ' + Math.round(100 - bottom / H * 100) + '% of the phone empty');
  }
  for (const m of document.querySelectorAll('.msg, .tmsg, .note')) {
    if (!vis(m) || !m.textContent.trim()) continue;
    const r = document.createRange(); r.selectNodeContents(m);
    const rects = [...r.getClientRects()].filter(x => x.width > 2);
    const rows = {}; rects.forEach(x => { const k = Math.round(x.top); rows[k] = (rows[k] || 0) + x.width; });
    const ws = Object.values(rows);
    if (ws.length > 1 && ws[ws.length - 1] < 0.25 * Math.max(...ws)) issues.push('lonely last word in "' + m.textContent.trim().slice(0, 30) + '"');
  }
  for (const b of document.querySelectorAll('button')) {
    if (!vis(b) || b.closest('.sw')) continue;
    const r = R(b); if (r.width < 40 || r.height < 40) issues.push('small tap target ' + name(b) + ' ' + Math.round(r.width) + 'x' + Math.round(r.height));
  }
  return [...new Set(issues)];
}
"""


def check(pg, mode, label):
    shot(pg, label)
    issues = pg.evaluate(CHECK_JS, mode)
    assert not issues, f"{label}: " + "; ".join(issues)


def _tag(w, h):
    return f"{w}x{h}"


@pytest.mark.parametrize("w,h", SIZES, ids=[_tag(*s) for s in SIZES])
def test_home(open_game, w, h):
    pg = open_game(w, h, storage={"make24players": {"ava": {"name": "Ava", "color": "#1c7ed6", "solved": 41, "missed": 2, "cur": 3, "best": 9, "fast": 7.5, "total": 400, "last": "", "matches": 2}}})
    check(pg, "home", f"home0-menu-{_tag(w, h)}")
    hclick(pg, '#count button[data-n="4"]')
    check(pg, "home", f"home1-{_tag(w, h)}")
    for i, n in enumerate(LONG):
        hfill(pg, f"#pn{i}", n)
    check(pg, "home", f"home2-{_tag(w, h)}")
    hclick(pg, '#sty button[data-s="flip"]')
    check(pg, "home", f"home3-{_tag(w, h)}")
    pg.click("#toMenu")
    pg.click("#lbBtn")
    check(pg, "overlay", f"home-leaderboard-{_tag(w, h)}")


@pytest.mark.parametrize("w,h", SIZES, ids=[_tag(*s) for s in SIZES])
def test_solo(open_game, w, h):
    pg = open_game(w, h)
    setup_players(pg, ["Mark"])
    pg.evaluate("""() => { const M = __m24; M.E.start([12, 13, 11, 10], M.E.els, M.E.onEnd); }""")
    pg.wait_for_timeout(450)
    check(pg, "solo", f"solo-{_tag(w, h)}")
    pg.evaluate("__m24.E.pick(0); __m24.E.setOp('/'); __m24.E.pick(1)")   # 12 ÷ 13: refused, message shown
    check(pg, "solo", f"solo-uneven-{_tag(w, h)}")
    pg.evaluate("__m24.E.start([13, 13, 13, 1], __m24.E.els, __m24.E.onEnd)")
    pg.evaluate("__m24.E.pick(0); __m24.E.setOp('*'); __m24.E.pick(1); __m24.E.setOp('*'); __m24.E.pick(1)")   # 2197
    check(pg, "solo", f"solo-bignumber-{_tag(w, h)}")


@pytest.mark.parametrize("n", [2, 3, 4])
@pytest.mark.parametrize("w,h", SIZES, ids=[_tag(*s) for s in SIZES])
def test_table(open_game, w, h, n):
    pg = open_game(w, h)
    setup_players(pg, LONG[:n])
    pg.evaluate("() => { const T = __m24.table(); T.nums = [12, 12, 12, 3]; document.querySelector('#tCards').innerHTML = ''; }")
    pg.evaluate("document.querySelector('#tSolve').click()")              # longest message line
    pg.evaluate("() => { const T = __m24.table(); T.revealed = false; }")
    pg.wait_for_timeout(450)
    check(pg, "table", f"table{n}-{_tag(w, h)}")


@pytest.mark.parametrize("n", [2, 3, 4])
@pytest.mark.parametrize("w,h", SIZES, ids=[_tag(*s) for s in SIZES])
def test_flip_table(open_game, w, h, n):
    pg = open_game(w, h)
    pg.clock.install()
    hclick(pg, f'#count button[data-n="{n}"]'); hclick(pg, '#sty button[data-s="flip"]')
    setup_players(pg, LONG[:n])
    if h > w and n > 2:                       # upright phone, 3-4 players: asks to turn sideways
        assert pg.is_visible("#fRotate")
        check(pg, "plain", f"flip-rotate{n}-{_tag(w, h)}")
        return
    assert pg.is_hidden("#fRotate")
    pg.clock.run_for(1100)
    check(pg, "flip", f"flip-countdown{n}-{_tag(w, h)}")
    pg.evaluate("() => { const T = __m24.table(); T.nums = [12, 9, 6, 13]; }")
    pg.clock.run_for(2200)
    pg.evaluate("() => document.querySelector('#tScores') && null")
    pg.evaluate("() => { const t = __m24.table(); }")
    pg.wait_for_timeout(800)
    check(pg, "flip", f"flip-face{n}-{_tag(w, h)}")
    pg.click("#fTap")
    if n > 1:
        check(pg, "overlay-who", f"flip-who{n}-{_tag(w, h)}")
        pg.locator("#whoList button").nth(n - 1).click()           # the last seat: top, or a side
        pg.wait_for_timeout(450)
        check(pg, "solve", f"flip-solve{n}-{_tag(w, h)}")


@pytest.mark.parametrize("w,h", SIZES, ids=[_tag(*s) for s in SIZES])
def test_solve_screen(open_game, w, h):
    pg = open_game(w, h)
    setup_players(pg, LONG[:4])
    pg.evaluate("() => { __m24.table().nums = [12, 12, 12, 3]; }")
    pg.locator(".pad", has_text=LONG[0]).click()
    pg.wait_for_timeout(450)
    check(pg, "solve", f"solve-{_tag(w, h)}")
    pg.click("#vGive")
    pg.locator(".pad", has_text=LONG[2]).click()                            # a top-corner player: flipped
    pg.wait_for_timeout(450)
    check(pg, "solve", f"solve-flipped-{_tag(w, h)}")


@pytest.mark.parametrize("w,h", SIZES, ids=[_tag(*s) for s in SIZES])
def test_scoreboard_and_winner(open_game, w, h):
    pg = open_game(w, h)
    hclick(pg, '#count button[data-n="4"]'); hclick(pg, '#tgt button[data-t="9"]')
    setup_players(pg, LONG[:4])
    pg.evaluate("""() => { const G = __m24.game(), ps = __m24.players();
      ps.forEach((p, i) => { p.score = [8, 5, 3, 0][i]; p.won = p.score; p.lost = i; });
      for (let k = 1; k <= 16; k++) G.rounds.push({n: k, cards: '12 12 12 3', result: k % 4 ? 'solved' : 'nobody', who: ps[k % 3].name, color: ps[k % 3].color}); }""")
    pg.click("#tScores")
    check(pg, "overlay", f"scoreboard-{_tag(w, h)}")
    pg.click("#scClose")
    pg.evaluate("() => { const ps = __m24.players(); ps[0].score = 9; }")
    pg.evaluate("__m24.win(__m24.players()[0])")
    check(pg, "overlay", f"winner-{_tag(w, h)}")


FIT_JS = """
() => {
  const out = [], H = innerHeight;
  if (document.documentElement.scrollHeight > H + 1) out.push('page scrolls: ' + document.documentElement.scrollHeight + 'px tall');
  for (const s of document.querySelectorAll('#home .step:not([hidden])')) if (s.scrollHeight > s.clientHeight + 1) out.push('step ' + s.dataset.step + ' needs scrolling (' + (s.scrollHeight - s.clientHeight) + 'px)');
  for (const el of document.querySelectorAll('.otile b, .otile small')) if (el.offsetParent && el.scrollWidth > el.clientWidth + 1) out.push('tile text cut off: ' + el.textContent);
  const nav = document.querySelector('.hnav').getBoundingClientRect(); if (nav.bottom > H + 1) out.push('buttons below the screen');
  return out;
}
"""
UPRIGHT = [(360, 640), (375, 667), (360, 740), (360, 780), (390, 844), (412, 915), (430, 932), (768, 1024)]


@pytest.mark.parametrize("font", ["fraunces", "rubik"])
@pytest.mark.parametrize("w,h", UPRIGHT)
def test_home_fits_on_one_screen(open_game, w, h, font):
    """Mark: 'The user should never have to scroll down.' Every setup step, 1 to 4 players."""
    pg = open_game(w, h, font=font, storage={"make24players": {"a": {"name": "Test1", "color": "#e0313f", "solved": 33, "missed": 1, "cur": 2, "best": 5, "fast": "", "total": 0, "last": ""}}})
    assert pg.is_hidden("#ribbon")
    shot(pg, f"fit-menu-{font}-{_tag(w, h)}")
    problems = [f"menu: {p}" for p in pg.evaluate(FIT_JS)]
    pg.click("#soloBtn")
    problems += [f"solo: {p}" for p in pg.evaluate(FIT_JS)]
    pg.click("#toMenu")
    for n in (2, 3, 4):
        hclick(pg, f'#count button[data-n="{n}"]')
        for step in (1, 2, 3):
            goto_step(pg, step)
            problems += [f"{n} players, step {step}: {p}" for p in pg.evaluate(FIT_JS)]
    shot(pg, f"fit-step3-4p-{_tag(w, h)}")
    goto_step(pg, 2); shot(pg, f"fit-step2-4p-{_tag(w, h)}")
    goto_step(pg, 1); shot(pg, f"fit-step1-{_tag(w, h)}")
    assert not problems, problems
