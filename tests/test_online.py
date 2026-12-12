"""Online play against a fake Firebase: the daily puzzle and challenges (take turns, live race)."""
import re

import pytest

from conftest import solve_hand, shot
from fakefb import FakeFB
from test_layout import check, _tag


def today(pg):
    return pg.evaluate("__m24.dayKey()")


def wait_panel(pg, text, timeout=8000):
    pg.wait_for_function("t => !document.querySelector('#olo').hidden && document.querySelector('#olo').innerText.includes(t)", arg=text, timeout=timeout)


def name_me(pg, prefix, name, color=None):
    """With a profile there's no name box, just 'Playing as …'; without one, type it in."""
    if pg.query_selector(f"#{prefix}N") is None:
        assert name in pg.inner_text(".asme")
        return
    pg.fill(f"#{prefix}N", name)
    if color:
        pg.click(f'#{prefix}C button[data-c="{color}"]')


# ---------- daily puzzle ----------

def test_daily_hand_same_for_everyone_and_always_solvable(open_game):
    pg = open_game()
    res = pg.evaluate("""() => {
      const M = __m24, out = [];
      for (let i = 0; i < 120; i++) {
        const d = new Date(2026, 11, 10 + i), k = M.dayKey(d), a = M.dailyHand(k), b = M.dailyHand(k);
        out.push({k, a: a.join(','), same: a.join() === b.join(), sols: M.solve(a.map(x => M.F(x)), 3).length});
      }
      return out;
    }""")
    assert all(r["same"] for r in res)
    assert all(r["sols"] >= 2 for r in res), [r for r in res if r["sols"] < 2]      # medium: at least two whole-number ways
    assert len({r["a"] for r in res}) > 100                                     # a different hand most days
    assert res[0]["k"] == "2026-12-10"


def test_daily_play_posts_time_and_ranks_everyone(open_game):
    fb = FakeFB()
    pg = open_game(fb=fb)
    k = today(pg)
    fb.put(f"daily/{k}/times/zAnn", {"name": "Ann", "color": "#2f9e44", "ms": 61000, "solved": True, "at": 1})
    fb.put(f"daily/{k}/times/zBen", {"name": "Ben", "color": "#1c7ed6", "ms": 30000, "solved": False, "at": 2})
    assert pg.inner_text("#dailySub") == "Same four cards for everyone" and pg.inner_text("#dailyBtn") == "Flip the cards"
    pg.click("#dailyBtn")
    wait_panel(pg, "one try")
    assert "Playing as" in pg.inner_text("#olB")              # profile: no name to type
    pg.click("#dGo")
    assert pg.is_hidden("#olo") and pg.is_visible("#solo .omode, #solo.omode")
    assert pg.inner_text("#soloWho").startswith("Daily 24 #")
    assert pg.is_hidden("#sHint") and pg.is_hidden("#sNext") and pg.is_visible("#oGive")
    assert solve_hand(pg, "#solo") == "done"
    wait_panel(pg, "Mark")
    pg.wait_for_function("document.querySelectorAll('#dRank li').length === 3")
    rows = pg.eval_on_selector_all("#dRank li", "ls => ls.map(l => l.innerText.replace(/\\s+/g, ' ').trim())")
    assert rows[0].startswith("1") and "Mark" in rows[0] and "you" in rows[0]
    assert "Ann" in rows[1] and "1:01.0" in rows[1]
    assert "Ben" in rows[2] and "gave up" in rows[2]
    assert "1st of 3" in pg.inner_text("#olN")
    uid = pg.evaluate("__m24.FB.uid()")
    doc = fb.data(f"daily/{k}/times/{uid}")
    assert doc["name"] == "Mark" and doc["solved"] is True and doc["ms"] >= 2000 and doc["color"] == "#7048e8"
    pg.click("#olo [data-olclose]")
    # the Daily card now shows your result (option B)
    assert pg.inner_text("#dailyT") == "You solved it!" and pg.inner_text("#dailyBtn") == "See the full board"
    assert pg.is_hidden(".dbacks") and pg.is_visible("#dailyRes")
    assert re.match(r"Next hand in \d+:\d\d:\d\d", pg.inner_text("#dailySub"))
    pg.wait_for_function("document.querySelector('#drRankL').innerText === 'OF 3 TODAY'")
    assert pg.inner_text("#drRank").replace("\n", "") == "1st" and pg.inner_text("#drTime") == pg.inner_text("#dailyRes .drtiles b")
    top = pg.eval_on_selector_all("#drTop li", "ls => ls.map(l => [l.className, l.innerText.replace(/\\s+/g, ' ')])")
    assert len(top) == 3 and top[0][0] == "me" and "Mark (you)" in top[0][1] and "Ann" in top[1][1] and "gave up" in top[2][1]
    assert pg.inner_text("#dailyStreak") == "1"
    pg.click("#dailyBtn")                     # one try: second tap shows the board, not the cards
    wait_panel(pg, "Daily 24")
    assert pg.is_visible("#dRank") and pg.is_hidden("#dGo")
    assert pg.errors == []


def test_daily_clock_keeps_running_if_you_leave(open_game):
    fb = FakeFB()
    pg = open_game(fb=fb)
    pg.click("#dailyBtn")
    name_me(pg, "dm", "Mark")
    pg.click("#dGo")
    start = pg.evaluate("JSON.parse(localStorage.make24daily)")[today(pg)]["start"]
    pg.wait_for_timeout(300)
    pg.click("#solo [data-home]")
    assert "clock is running" in pg.inner_text("#dailySub") and pg.inner_text("#dailyBtn") == "Keep going"
    pg.click("#dailyBtn")
    assert pg.inner_text("#dGo") == "Keep going"
    pg.click("#dGo")
    assert pg.evaluate("JSON.parse(localStorage.make24daily)")[today(pg)]["start"] == start
    pg.click("#oGive")
    assert "= 24" in pg.inner_text("#sMsg")
    wait_panel(pg, "gave up", timeout=6000)
    uid = pg.evaluate("__m24.FB.uid()")
    assert fb.data(f"daily/{today(pg)}/times/{uid}")["solved"] is False


def test_daily_offline_keeps_time_and_posts_later(open_game, browser):
    fb = FakeFB()
    pg = open_game(fb=fb)
    fb.down = True
    pg.click("#dailyBtn")
    name_me(pg, "dm", "Mark")
    pg.click("#dGo")
    solve_hand(pg, "#solo")
    wait_panel(pg, "Can’t reach")
    assert "You solved it" in pg.inner_text("#olB")
    assert not [k for k in fb.docs if k.startswith("daily/")]
    fb.down = False
    pg.reload()
    pg.wait_for_function("window.__m24")
    pg.wait_for_function("JSON.parse(localStorage.make24daily)[__m24.dayKey()].sent === true", timeout=8000)
    assert len([k for k in fb.docs if k.startswith("daily/")]) == 1


def test_daily_cannot_post_twice_or_fake_a_time(open_game):
    fb = FakeFB()
    pg = open_game(fb=fb)
    out = pg.evaluate("""async () => {
      const FB = __m24.FB, k = __m24.dayKey(); await FB.token(); const u = FB.uid(), st = [];
      const put = async (ms) => { try { await FB.req('PATCH', `/daily/${k}/times/${u}`, {fields: {name: {stringValue: 'X'}, ms: {integerValue: String(ms)}}}, '?currentDocument.exists=false'); return 'ok' } catch (e) { return e.status } };
      st.push(await put(500)); st.push(await put(5000)); st.push(await put(4000));
      return st;
    }""")
    assert out == [403, "ok", 409]


# ---------- challenges ----------

def make_chal(pg, mode, hands=5, name="Mark"):
    if not pg.is_hidden("#olo"):
        pg.click("#olo [data-olclose]")
    pg.click("#chalBtn")
    wait_panel(pg, "Challenges")
    pg.click("#cNew")
    name_me(pg, "nc", name)
    pg.click(f'#ncMode button[data-m="{mode}"]')
    pg.click(f'#ncBo button[data-v="{hands}"]')
    old = pg.evaluate("(__m24.chal() || {}).id || null")
    pg.click("#ncGo")
    pg.wait_for_function("old => window.__m24.chal() && window.__m24.chal().d && window.__m24.chal().id !== old", arg=old)
    return pg.evaluate("__m24.chal().id")


def join(pg2, name, color=None):
    wait_panel(pg2, "invited you")
    name_me(pg2, "jc", name, color)
    pg2.click("#cJoin")


def wait_push(pg, item, timeout=5000):
    for _ in range(timeout // 100):
        if item in pg.push_calls:
            return
        pg.wait_for_timeout(100)
    assert item in pg.push_calls, pg.push_calls


def test_take_turns_challenge_two_players(open_game):
    fb = FakeFB()
    a = open_game(fb=fb)
    cid = make_chal(a, "turns", 5)
    d = fb.data(f"challenges/{cid}")
    assert d["mode"] == "turns" and d["n"] == 5 and d["bestOf"] == 5 and len(d["hands"]) == 5 and len(d["players"]) == 1
    wait_panel(a, "not started")
    assert a.is_visible("#cInvite") and a.is_visible("#cPlay")

    b = open_game(fb=fb, path=f"/index.html?c={cid}", me={"name": "Ben", "color": "#1c7ed6"})
    join(b, "Ben", "#1c7ed6")
    wait_panel(b, "Ben")
    assert b.url.endswith("/index.html")                       # link cleaned from the address bar
    assert len(fb.data(f"challenges/{cid}")["players"]) == 2
    wait_push(b, ("notify", {"cid": cid, "ev": "join"}))             # Mark gets "Ben joined"
    assert a.locator("#olB .pushrow").count() == 1                    # alerts offer (or how to unblock them)
    b.click("#cPlay")
    for i in range(5):
        b.wait_for_function("i => document.querySelector('#soloWho').innerText === `Hand ${i + 1} of 5` && !__m24.E.done", arg=i, timeout=6000)
        if i == 2:
            b.click("#oGive")                                   # Ben skips hand 3
        else:
            assert solve_hand(b, "#solo") == "done"
    wait_panel(b, "Mark", timeout=8000)
    rb = fb.data(f"challenges/{cid}/results/{b.evaluate('__m24.FB.uid()')}")
    assert rb["done"] is True and len(rb["times"]) == 5 and rb["times"][2] == -1

    a.click("#cPlay")
    for i in range(5):
        a.wait_for_function("i => document.querySelector('#soloWho').innerText === `Hand ${i + 1} of 5` && !__m24.E.done", arg=i, timeout=6000)
        assert solve_hand(a, "#solo") == "done"
    wait_panel(a, "wins with", timeout=8000)
    rows = a.eval_on_selector_all("#olB .rank li", "ls => ls.map(l => l.innerText.replace(/\\s+/g, ' '))")
    assert len(rows) == 2
    # both players get the result screen: a celebration for the winner, "X won" for the other
    a.wait_for_selector("#cres:not([hidden])", timeout=8000)
    wait_push(a, ("notify", {"cid": cid, "ev": "done"})); wait_push(b, ("notify", {"cid": cid, "ev": "done"}))
    b.wait_for_selector("#cres:not([hidden])", timeout=12000)
    ta, tb = a.inner_text("#crT"), b.inner_text("#crT")
    assert sorted([ta, tb]) in (["Ben won", "You won!"], ["Mark won", "You won!"]) or ta == tb == "It’s a tie!", (ta, tb)
    loser = b if tb.endswith(" won") and tb != "You won!" else a
    winner = a if loser is b else b
    assert winner.eval_on_selector("#cres", "e => e.classList.contains('win')") and winner.locator("#crFx i").count() > 20
    assert loser.eval_on_selector("#cres", "e => e.classList.contains('lose')") and loser.is_visible("#crSolo")
    assert "faster on" in loser.inner_text("#crS") and "You came 2nd" in loser.inner_text("#crS")
    assert loser.is_visible("#crRe") and loser.is_visible("#crNew")
    loser.click("#crClose")
    assert loser.is_hidden("#cres")
    loser.wait_for_timeout(5600)                                # the panel refreshes; seen once, it doesn't pop up again
    assert loser.is_hidden("#cres")
    assert a.errors == [] and b.errors == []


def test_live_race_two_phones(open_game):
    fb = FakeFB()
    a = open_game(fb=fb)
    cid = make_chal(a, "live", 5)
    wait_panel(a, "Waiting for at least one friend")
    assert a.is_disabled("#cStart")
    b = open_game(fb=fb, path=f"/index.html?c={cid}", me={"name": "Ben", "color": "#1c7ed6"})
    join(b, "Ben")
    wait_panel(b, "Waiting for Mark to start")
    a.wait_for_function("!document.querySelector('#cStart').disabled", timeout=8000)
    a.click("#cStart")

    def ready(pg, r):
        pg.wait_for_function("r => __m24.race() && __m24.race().round === r && __m24.E.els && !__m24.E.done && document.querySelector('#soloWho').innerText === `Hand ${r + 1} · best of 5`", arg=r, timeout=10000)

    def score(uid_pg):
        return fb.data(f"challenges/{cid}")["scores"].get(uid_pg.evaluate("__m24.FB.uid()"), 0)

    # round 1: Ben solves first
    ready(a, 0); ready(b, 0)
    wait_push(a, ("notify", {"cid": cid, "ev": "start"}))              # everyone else is told the race started
    a.wait_for_timeout(500)
    shot(a, "race-play-390x844")
    solve_hand(b, "#solo")
    a.wait_for_function("document.querySelector('#sMsg').innerText.includes('Ben got it first')", timeout=6000)
    shot(a, "race-lost-390x844")
    a.wait_for_function("document.querySelector('.cdown')", timeout=6000)
    shot(a, "race-countdown-390x844")
    assert score(b) == 1
    # round 2: both solve at once; only one point is given
    ready(a, 1); ready(b, 1)
    solve_hand(a, "#solo"); solve_hand(b, "#solo")
    a.wait_for_function("__m24.race() && __m24.race().round === 2", timeout=8000)
    assert score(a) + score(b) == 2
    assert fb.data(f"challenges/{cid}")["wins"]["r1"] in (a.evaluate("__m24.FB.uid()"), b.evaluate("__m24.FB.uid()"))
    # round 3: everyone passes, nobody scores
    ready(a, 2); ready(b, 2)
    a.click("#oGive"); b.click("#oGive")
    a.wait_for_function("document.querySelector('#sMsg').innerText.includes('Nobody got it')", timeout=8000)
    assert fb.data(f"challenges/{cid}")["wins"]["r2"] == "none"
    # then Mark solves until someone has 3 (best of 5)
    r = 3
    while fb.data(f"challenges/{cid}")["status"] != "done":
        ready(a, r)
        solve_hand(a, "#solo")
        a.wait_for_function("r => __m24.race() === null || __m24.race().round > r", arg=r, timeout=8000)
        r += 1
    d = fb.data(f"challenges/{cid}")
    assert max(d["scores"].values()) == 3 and d["n"] == 10 and d["bestOf"] == 5
    for pg in (a, b):
        wait_panel(pg, "wins the race", timeout=10000)
    shot(b, "race-done-390x844")
    assert fb.data(f"challenges/{cid}")["status"] == "done"
    assert a.errors == [] and b.errors == []


def test_full_or_started_challenge_cannot_be_joined(open_game):
    fb = FakeFB()
    players = {f"p{i}": {"name": f"P{i}", "color": "#e0313f", "at": i} for i in range(4)}
    base = {"host": "p0", "hostName": "P0", "n": 5, "hands": ["1,2,3,4"] * 5, "lvs": ["easy"] * 5, "round": 0, "wins": {}, "scores": {}, "pass": {}, "created": 1}
    fb.put("challenges/fullone", {**base, "mode": "turns", "status": "open", "players": players})
    fb.put("challenges/started", {**base, "mode": "live", "status": "live", "players": {"p0": players["p0"]}})
    pg = open_game(fb=fb, path="/index.html?c=fullone")
    wait_panel(pg, "full")
    assert pg.query_selector("#cJoin") is None
    pg2 = open_game(fb=fb, path="/index.html?c=started")
    wait_panel(pg2, "already started")
    pg3 = open_game(fb=fb, path="/index.html?c=nosuchthing")
    wait_panel(pg3, "doesn’t exist")


def test_offline_message_when_firebase_unreachable(open_game):
    pg = open_game()          # no fake: Firebase calls fail like they would offline
    pg.click("#chalBtn")
    pg.click("#cNew")
    name_me(pg, "nc", "Mark")
    pg.click("#ncGo")
    pg.wait_for_function("document.querySelector('#olN').innerText.includes('Can’t reach')", timeout=6000)
    assert not pg.is_disabled("#ncGo")


# ---------- how it looks ----------

PHONES = [(360, 640), (390, 844), (430, 932), (844, 390), (1024, 768)]


@pytest.mark.parametrize("w,h", PHONES)
def test_online_screens_layout(open_game, w, h):
    fb = FakeFB()
    pg = open_game(w, h, fb=fb)
    k = today(pg)
    for i, (n, ms) in enumerate([("Ann", 41200), ("Bartholomew Jr", 63000), ("Christopher", 95000), ("Dee", 0)]):
        fb.put(f"daily/{k}/times/z{i}", {"name": n, "color": "#2f9e44", "ms": ms or 9000, "solved": bool(ms), "at": i})
    check(pg, "home", f"online-home-{_tag(w, h)}")
    pg.click("#dailyBtn")
    check(pg, "overlay", f"online-daily-intro-{_tag(w, h)}")
    name_me(pg, "dm", "Mark")
    pg.click("#dGo")
    check(pg, "solo", f"online-daily-play-{_tag(w, h)}")
    solve_hand(pg, "#solo")
    wait_panel(pg, "Ann")
    pg.wait_for_function("document.querySelectorAll('#dRank li').length === 5")
    check(pg, "overlay", f"online-daily-board-{_tag(w, h)}")
    pg.click("#olo [data-olclose]")
    pg.click("#chalBtn")
    pg.click("#cNew")
    check(pg, "overlay", f"online-new-chal-{_tag(w, h)}")
    pg.click("#ncGo")
    wait_panel(pg, "Waiting for at least one friend")
    check(pg, "overlay", f"online-lobby-{_tag(w, h)}")
    assert pg.errors == []


@pytest.mark.parametrize("w,h", [(360, 740), (360, 780), (390, 844), (430, 932)])
def test_online_panels_fit_without_scrolling(open_game, w, h):
    fb = FakeFB()
    pg = open_game(w, h, fb=fb)
    k = today(pg)
    for i in range(6):
        fb.put(f"daily/{k}/times/z{i}", {"name": f"Player {i}", "color": "#2f9e44", "ms": 30000 + i * 1000, "solved": True, "at": i})
    fits = "(() => { const b = document.querySelector('#olo .obox'); return b.scrollHeight - b.clientHeight; })()"
    out = {}
    pg.click("#dailyBtn"); out["daily intro"] = pg.evaluate(fits)
    name_me(pg, "dm", "Mark"); pg.click("#dGo"); solve_hand(pg, "#solo")
    wait_panel(pg, "Player 5"); out["daily board (7 players)"] = pg.evaluate(fits)
    pg.click("#olo [data-olclose]"); pg.click("#chalBtn"); out["challenge list"] = pg.evaluate(fits)
    pg.click("#cNew"); out["new challenge"] = pg.evaluate(fits)
    pg.click("#ncGo"); wait_panel(pg, "Waiting for at least one friend"); out["lobby"] = pg.evaluate(fits)
    assert all(v <= 1 for v in out.values()), out


def test_join_link_without_a_profile_asks_for_one_first(open_game):
    fb = FakeFB()
    a = open_game(fb=fb)
    cid = make_chal(a, "turns", 3)
    b = open_game(fb=fb, path=f"/index.html?c={cid}", me=None)
    b.wait_for_selector("#profo", state="visible")
    b.fill("#pfN", "Cat"); b.click("#pfGo")
    wait_panel(b, "Playing as")
    b.click("#cJoin")
    wait_panel(b, "Cat")
    assert any(p["name"] == "Cat" for p in fb.data(f"challenges/{cid}")["players"].values())


def test_end_challenge_then_rematch(open_game):
    fb = FakeFB()
    a = open_game(fb=fb)
    cid = make_chal(a, "turns", 3)
    b = open_game(fb=fb, path=f"/index.html?c={cid}", me={"name": "Ben", "color": "#1c7ed6"})
    join(b, "Ben")
    wait_panel(b, "Ben")
    # Ben plays one hand, then Mark ends it
    b.click("#cPlay")
    b.wait_for_function("document.querySelector('#soloWho').innerText === 'Hand 1 of 3' && !__m24.E.done")
    solve_hand(b, "#solo")
    b.wait_for_function("document.querySelector('#soloWho').innerText === 'Hand 2 of 3'", timeout=6000)
    b.click("#solo [data-home]")
    a.wait_for_function("() => (document.querySelector('#cEnd')||{}).innerText === 'End'", timeout=8000)   # Ben is in, so it's End, not Cancel
    a.click("#cEnd")
    assert "for everyone" in a.inner_text("#cConf")
    a.click("#cNo"); assert a.query_selector("#cConf") is None and a.is_visible("#cEnd")   # changed your mind
    a.click("#cEnd"); a.click("#cYes")
    wait_panel(a, "Challenge ended.")                               # back on the challenges list
    assert fb.data(f"challenges/{cid}")["status"] == "done"
    a.wait_for_function("cid => ((document.querySelector(`#chL [data-ch='${cid}']`)||{}).innerText||'').toUpperCase().includes('LOST')", arg=cid, timeout=8000)
    a.click(f'#chL [data-ch="{cid}"]')
    wait_panel(a, "You ended this challenge")
    wait_panel(a, "Ben wins")
    assert a.query_selector("#cEnd") is None and a.query_selector("#cPlay") is None
    assert a.is_hidden("#cres")                                     # the one who ended it isn't shown a fanfare
    a.click("#cRe")
    a.wait_for_function("cid => __m24.chal() && __m24.chal().id !== cid && __m24.chal().d", arg=cid)
    new = a.evaluate("__m24.chal().id")
    old, nd = fb.data(f"challenges/{cid}"), fb.data(f"challenges/{new}")
    assert old["rematch"] == new and nd["mode"] == "turns" and nd["bestOf"] == 3 and nd["status"] == "open"
    # Ben is told he won without opening anything, and can join the rematch from there
    b.evaluate("__m24.checkResults()")
    b.wait_for_selector("#cres:not([hidden])")
    assert b.inner_text("#crT") == "You won!"
    b.wait_for_function("document.querySelector('#crRe').innerText === 'Join the rematch'", timeout=8000)
    b.click("#crRe")
    wait_panel(b, "invited you")
    b.click("#cJoin")
    b.wait_for_function("n => __m24.chal().id === n && Object.keys(__m24.chal().d.players).length === 2", arg=new, timeout=6000)


@pytest.mark.parametrize("w,h", [(360, 640), (375, 667), (360, 780), (390, 844), (430, 932)])
def test_daily_result_card_fits_and_shows_you_when_not_top3(open_game, w, h):
    from test_layout import FIT_JS
    fb = FakeFB()
    pg = open_game(w, h, fb=fb)
    k, uid = today(pg), None
    for i, n in enumerate(["Ava", "Ben", "Cat", "Dee"]):
        fb.put(f"daily/{k}/times/z{i}", {"name": n, "color": "#2f9e44", "ms": 1000 + i * 100, "solved": True, "at": i})   # all faster than you
    pg.click("#dailyBtn"); pg.click("#dGo"); solve_hand(pg, "#solo")
    wait_panel(pg, "Ava"); pg.click("#olo [data-olclose]")
    pg.evaluate("() => { const D = JSON.parse(localStorage.make24daily); }")
    pg.wait_for_function("document.querySelector('#drRankL').innerText.startsWith('OF 5')")
    assert pg.inner_text("#drRank").replace("\n", "") == "5th"
    top = pg.eval_on_selector_all("#drTop li", "ls => ls.map(l => l.className)")
    assert top == ["", "", "me"]                          # top 2, then you (hidden on short phones)
    shot(pg, f"daily-done-{_tag(w, h)}")
    assert pg.evaluate(FIT_JS) == []


def test_host_can_cancel_a_challenge_nobody_joined(open_game):
    fb = FakeFB()
    a = open_game(fb=fb)
    cid = make_chal(a, "live", 3)
    a.wait_for_selector("#cEnd")
    assert a.inner_text("#cEnd") == "Cancel"
    a.click("#cEnd")
    assert "Nobody has joined" in a.inner_text("#cConf")
    a.click("#cYes")
    wait_panel(a, "Challenge cancelled.")
    assert fb.data(f"challenges/{cid}") is None
    assert a.query_selector(f'#chL [data-ch="{cid}"]') is None
    assert a.evaluate("cid => !JSON.parse(localStorage.getItem('make24chals')).some(c => c.id === cid)", cid)


def test_old_live_race_opens_on_its_card_and_can_be_ended(open_game):
    fb = FakeFB()
    a = open_game(fb=fb)
    cid = make_chal(a, "live", 3)
    b = open_game(fb=fb, path=f"/index.html?c={cid}", me={"name": "Ben", "color": "#1c7ed6"})
    join(b, "Ben"); wait_panel(b, "Ben")
    d = fb.data(f"challenges/{cid}"); d["status"] = "live"; fb.put(f"challenges/{cid}", d)   # a race left running from yesterday
    a.click("#olo [data-olclose]")
    a.click("#chalBtn"); a.click(f'#chL [data-ch="{cid}"]')
    a.wait_for_selector("#cRace")
    a.wait_for_timeout(1500)
    assert a.is_visible("#olo") and a.is_hidden("#solo")           # not dropped into the race
    a.click("#cEnd"); a.click("#cYes")
    wait_panel(a, "Challenge ended.")
    assert fb.data(f"challenges/{cid}")["status"] == "done"
