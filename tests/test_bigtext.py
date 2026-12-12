"""Phones set to bigger text (Android 'Font size' / iPhone 'Text size'): buttons and labels must not wrap or spill."""
import pytest
from conftest import setup_players, shot
from fakefb import FakeFB

# Make every bit of text 30% bigger, as a phone's large-text setting does.
GROW = """(f) => { const els = [...document.querySelectorAll('body *')].filter(el => !el.dataset.big);
  const sz = els.map(el => parseFloat(getComputedStyle(el).fontSize));      // read every size first, then grow
  els.forEach((el, i) => { if (sz[i]) { el.style.fontSize = (sz[i] * f) + 'px'; el.dataset.big = 1 } }) }"""

CHECK = """() => {
  const vis = e => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && !e.closest('[hidden]') };
  const issues = [];
  for (const b of document.querySelectorAll('.btn, .go, .seg button, .tb, .lbtabs button')) {
    if (!vis(b) || !b.textContent.trim()) continue;
    if (b.scrollWidth > b.clientWidth + 2) issues.push('text spills out of "' + b.textContent.trim().slice(0, 24) + '"');
    const r = document.createRange(); r.selectNodeContents(b);
    const tops = new Set([...r.getClientRects()].filter(x => x.width > 2).map(x => Math.round(x.top / 4)));
    if (tops.size > 1 && !b.querySelector('small')) issues.push('button text wraps: "' + b.textContent.trim().slice(0, 24) + '"');
  }
  for (const e of document.querySelectorAll('.pfpush b, .olhd h2, .mtx b')) {
    if (!vis(e)) continue;
    if (e.scrollWidth > e.clientWidth + 2) issues.push('label spills: "' + e.textContent.trim().slice(0, 24) + '"');
  }
  return [...new Set(issues)];
}"""


def grow_and_check(pg, label):
    pg.evaluate(GROW, 1.3)
    pg.wait_for_timeout(100)
    shot(pg, "big-" + label)
    issues = pg.evaluate(CHECK)
    assert not issues, label + ": " + "; ".join(issues)


@pytest.mark.parametrize("w,h", [(360, 740), (390, 844)])
def test_big_text_screens(open_game, w, h):
    fb = FakeFB()
    pg = open_game(w, h, fb=fb)
    grow_and_check(pg, f"home-{w}")
    pg.click("#meBtn"); grow_and_check(pg, f"profile-{w}")
    pg.click('#pfTabs [data-t="set"]'); grow_and_check(pg, f"settings-{w}")
    pg.click("#pfX")
    pg.click("#chalBtn"); pg.wait_for_timeout(300); grow_and_check(pg, f"challenges-{w}")
    pg.click("#cNew"); grow_and_check(pg, f"newchal-{w}")
    pg.click("#olo [data-olclose]")
    pg.click("#lbBtn"); grow_and_check(pg, f"board-{w}")
    pg.click('#lbTabs [data-t="me"]'); grow_and_check(pg, f"stats-{w}")
    pg.click("#lbClose")
    setup_players(pg, ["Mark"]); grow_and_check(pg, f"game-{w}")
    pg.click("#sPause"); grow_and_check(pg, f"pause-{w}")


@pytest.mark.parametrize("w,h", [(360, 640), (360, 690), (390, 844), (412, 780)])
def test_one_row_view_never_scrolls_even_with_big_text(open_game, w, h):
    pg = open_game(w, h, storage={"make24view": "row"})
    setup_players(pg, ["Mark"]); pg.wait_for_timeout(800)
    pg.evaluate(GROW, 1.3); pg.wait_for_timeout(150)
    assert pg.evaluate("document.documentElement.scrollHeight <= innerHeight + 1")
    for sel in ['#solo [data-op="+"]', "#solo .acts .btn:last-child"]:
        el = pg.query_selector(sel)
        assert pg.evaluate("e => e.getBoundingClientRect().bottom <= innerHeight", el), sel
