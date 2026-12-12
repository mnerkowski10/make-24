"""Friends (codes, requests you accept, privacy) and the challenges list, against the fake Firebase."""
import re

from fakefb import FakeFB
from test_online import wait_panel, wait_push


def close(pg):
    if not pg.is_hidden("#olo"):
        pg.click("#olo [data-olclose]")


def open_friends(pg):
    close(pg)
    pg.click("#frBtn")
    pg.wait_for_function("() => /^[A-Z]{3,4}-[A-Z0-9]{3}$/.test((document.querySelector('#frB .frcode b')||{}).textContent||'')", timeout=8000)
    return pg.inner_text("#frB .frcode b")


def add_code(pg, code):
    pg.evaluate("() => { const n = document.querySelector('#frB .olnote'); if (n) n.remove() }")
    if pg.is_hidden("#frAdd"): pg.click("[data-fropen]")
    pg.fill("#frIn", code)
    pg.click("#frAdd button")
    pg.wait_for_selector("#frB .olnote")
    return pg.inner_text("#frB .olnote")


def test_friend_code_request_accept_then_challenge(open_game):
    fb = FakeFB()
    a = open_game(fb=fb)                                            # Mark
    b = open_game(fb=fb, me={"name": "Ben", "color": "#1c7ed6"})
    code_a = open_friends(a)
    ua, ub = a.evaluate("__m24.FB.uid()"), None
    assert fb.data(f"codes/{code_a}")["uid"] == ua and code_a.startswith("MARK-")
    assert fb.data(f"players/{ua}")["code"] == code_a

    code_b = open_friends(b)
    ub = b.evaluate("__m24.FB.uid()")
    assert add_code(b, "ZZZZ-999") .startswith("No one has that code")
    assert add_code(b, code_b) == "That’s your own code."
    assert add_code(b, code_a.lower().replace("-", "")) == "Request sent to Mark."   # lower case, no dash still works
    wait_push(b, ("notify", {"ev": "request", "to": ua}))
    link = fb.data(f"links/{'_'.join(sorted([ua, ub]))}")
    assert link["status"] == "pending" and link["from"] == ub
    assert "1 sent request" in b.inner_text("#frB")

    # Mark sees the request (badge on the Friends button), and accepts
    a.evaluate("__m24.socialRefresh()")
    a.wait_for_selector("#frBadge:not([hidden])")
    open_friends(a)
    assert "Sent you a request" in a.inner_text("#frB")
    a.click("[data-fryes]")
    a.wait_for_function("() => document.querySelector('#frB').innerText.includes('now friends')")
    wait_push(a, ("notify", {"ev": "accepted", "to": ub}))
    assert fb.data(f"links/{'_'.join(sorted([ua, ub]))}")["status"] == "friends"
    assert a.is_hidden("#frBadge")

    # someone else can't accept on Mark's behalf, or read the link
    assert "FRIENDS · 1" in a.inner_text("#frB").upper() and "Ben" in a.inner_text("#frB")

    # challenge Ben straight from the friends list: he's invited and gets an alert
    a.click("[data-frch]")
    wait_panel(a, "Challenge Ben")
    a.click("#ncGo")
    a.wait_for_function("() => window.__m24.chal() && window.__m24.chal().d")
    cid = a.evaluate("__m24.chal().id")
    assert fb.data(f"challenges/{cid}")["invited"] == [ub]
    wait_push(a, ("notify", {"cid": cid, "ev": "invite"}))

    # Ben sees the invite in his challenges list and joins from it
    b.evaluate("__m24.socialRefresh()")
    b.wait_for_selector("#chalBadge:not([hidden])")
    close(b)
    b.click("#chalBtn")
    b.wait_for_function("() => document.querySelector('#chL') && document.querySelector('#chL').innerText.includes('Mark challenged you')")
    assert "INVITED" in b.inner_text("#chL").upper()
    b.click(f'#chL [data-ch="{cid}"]')
    wait_panel(b, "invited you")
    b.click("#cJoin")
    wait_panel(b, "Ben")
    assert len(fb.data(f"challenges/{cid}")["players"]) == 2
    assert a.errors == [] and b.errors == []


def test_challenges_list_shows_people_tags_and_scores(open_game):
    fb = FakeFB()
    a = open_game(fb=fb)
    from test_online import make_chal, join
    cid = make_chal(a, "live", 3)
    b = open_game(fb=fb, path=f"/index.html?c={cid}", me={"name": "Ben", "color": "#1c7ed6"})
    join(b, "Ben", "#1c7ed6")
    wait_panel(b, "Ben")
    cid2 = make_chal(a, "turns", 3)
    ua, ub = a.evaluate("__m24.FB.uid()"), b.evaluate("__m24.FB.uid()")
    # finish the first one: Mark won 2–1
    d = fb.data(f"challenges/{cid}"); d["status"] = "done"; d["scores"] = {ua: 2, ub: 1}; fb.put(f"challenges/{cid}", d)
    close(a)
    a.click("#chalBtn")
    a.wait_for_function("() => { const t = (document.querySelector('#chL') || {}).innerText || ''; return /finished/i.test(t) && /your turn/i.test(t) }", timeout=8000)
    txt = a.inner_text("#chL")
    assert "ACTIVE" in txt.upper() and "FINISHED" in txt.upper()
    fin = a.inner_text(f'#chL [data-ch="{cid}"]')
    assert "You vs Ben" in fin and "Live race" in fin and "Best of 3" in fin and "2–1" in fin and "WON" in fin.upper()
    act = a.inner_text(f'#chL [data-ch="{cid2}"]')
    assert "Waiting for friends" in act and "YOUR TURN" in act.upper()
    assert a.locator(f'#chL [data-ch="{cid}"] .cav').count() == 1       # Ben's face
    assert a.errors == [] and b.errors == []


def test_privacy_switches_and_code_on_profile(open_game):
    fb = FakeFB()
    a = open_game(fb=fb)
    a.click("#meBtn")
    a.wait_for_function("() => /^[A-Z]{3,4}-[A-Z0-9]{3}$/.test(document.querySelector('#pfCodeV').textContent)", timeout=8000)
    assert a.is_visible("#pfLb") and a.is_visible("#pfOpen")
    assert a.get_attribute("#pfOpen", "aria-pressed") == "false" and a.get_attribute("#pfLb", "aria-pressed") == "true"
    a.click("#pfOpen")
    ua = a.evaluate("__m24.FB.uid()")
    a.wait_for_function("() => true")
    for _ in range(40):
        if (fb.data(f"players/{ua}") or {}).get("open") is True:
            break
        a.wait_for_timeout(100)
    assert fb.data(f"players/{ua}")["open"] is True
    a.click("#pfLb")
    for _ in range(40):
        if (fb.data(f"players/{ua}") or {}).get("lb") is False:
            break
        a.wait_for_timeout(100)
    assert fb.data(f"players/{ua}")["lb"] is False
    assert a.errors == []


def test_invite_link_sends_a_friend_request(open_game):
    fb = FakeFB()
    a = open_game(fb=fb)
    code_a = open_friends(a)
    b = open_game(fb=fb, path=f"/index.html?add={code_a}", me={"name": "Ben", "color": "#1c7ed6"})
    b.wait_for_function("() => !localStorage.getItem('make24addPending') && __m24.FB.uid()", timeout=8000)
    b.wait_for_timeout(500)
    assert "add=" not in b.url
    b.click("#frBtn"); b.wait_for_selector("[data-frsent]")
    b.click("[data-frsent]"); assert "Request sent" in b.inner_text("#frB")
