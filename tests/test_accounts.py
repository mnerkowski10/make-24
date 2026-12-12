"""Accounts: new players choose Create account / Play as guest / Sign in; a saved account comes back on another phone."""
from fakefb import FakeFB


def welcome_name(pg, name):
    pg.wait_for_selector("#profo", state="visible")
    pg.fill("#pfN", name)


def test_sign_in_page_comes_first_for_new_players(open_game):
    pg = open_game(me=None, gate=True)
    pg.wait_for_selector("#gate", state="visible")
    assert pg.is_visible("#gtIn") and pg.is_visible("#gtMake") and pg.is_visible("#gtGuest")
    assert pg.is_hidden("#profo")
    pg.click("#gtGuest")                                   # guest: just a name
    pg.wait_for_selector("#profo", state="visible")
    assert pg.inner_text("#pfGo").upper() == "LET’S PLAY"


def test_guests_see_sign_in_page_every_launch(open_game):
    pg = open_game(gate=True)
    pg.wait_for_selector("#gate", state="visible")
    assert "Welcome back" in pg.inner_text("#gtT")
    pg.click("#gtGuest"); assert pg.is_hidden("#gate") and pg.is_visible("#menu")
    pg.wait_for_timeout(600)
    pg.reload(); pg.wait_for_selector("#gate", state="visible")   # still a guest: asked again


def test_account_holders_skip_sign_in_page(open_game):
    fb = FakeFB()
    pg = open_game(fb=fb, gate=True)
    pg.wait_for_selector("#gate", state="visible")
    pg.click("#gtMake"); pg.fill("#acE", "kid2@example.com"); pg.fill("#acP", "abcdef"); pg.click("#acGo")
    pg.wait_for_function("() => (JSON.parse(localStorage.getItem('make24auth')) || {}).acct")
    pg.wait_for_timeout(600)
    pg.reload(); pg.wait_for_function("window.__m24"); pg.wait_for_timeout(500)
    assert pg.is_hidden("#gate")


def test_create_account_then_sign_in_on_another_phone(open_game):
    fb = FakeFB()
    a = open_game(fb=fb, me=None, gate=True)
    a.wait_for_selector("#gate", state="visible")
    a.click("#gtMake")
    welcome_name(a, "Mark")
    assert a.inner_text("#pfGo").upper() == "NEXT"
    a.click("#pfGo")
    a.wait_for_selector("#acE")
    a.fill("#acE", "mark@example.com"); a.fill("#acP", "secret1")
    a.click("#acGo")
    a.wait_for_function("() => (JSON.parse(localStorage.getItem('make24auth')) || {}).acct")
    uid = a.evaluate("__m24.FB.uid()")
    a.wait_for_function(f"() => true", timeout=1000)
    a.wait_for_timeout(800)
    doc = fb.data(f"players/{uid}")
    assert doc and doc["name"] == "Mark" and "chals" in doc
    code = doc["code"]
    # profile → settings shows the account (after the new-player walkthrough)
    a.wait_for_selector("#tour", state="visible"); a.click("#tSkip")
    a.click("#meBtn"); a.click('#pfTabs [data-t="set"]')
    assert "mark@example.com" in a.inner_text("#pfAcct")

    # a brand-new phone
    b = open_game(fb=fb, me=None, gate=True)
    b.wait_for_selector("#gate", state="visible")
    b.click("#gtIn")
    b.fill("#acE", "mark@example.com"); b.fill("#acP", "wrong-pw")
    b.click("#acGo")
    b.wait_for_function("() => /don’t match/.test(document.querySelector('#olN').textContent)")
    b.fill("#acP", "secret1")
    with b.expect_navigation():
        b.click("#acGo")
    b.wait_for_function("window.__m24")
    assert b.evaluate("__m24.FB.uid()") == uid
    me = b.evaluate("JSON.parse(localStorage.getItem('make24me'))")
    assert me["name"] == "Mark" and me["code"] == code
    assert b.is_hidden("#profo") and b.is_hidden("#gate")


def test_sign_in_box_closed_goes_back_to_sign_in_page(open_game):
    pg = open_game(me=None, gate=True)
    pg.wait_for_selector("#gate", state="visible")
    pg.click("#gtIn"); pg.wait_for_selector("#acE")
    pg.click("#olo [data-olclose]")
    pg.wait_for_selector("#gate", state="visible")


def test_guest_can_save_later_and_sign_out(open_game):
    fb = FakeFB()
    pg = open_game(fb=fb)
    old = pg.evaluate("__m24.FB.token().then(() => __m24.FB.uid())")
    pg.click("#meBtn"); pg.click('#pfTabs [data-t="set"]')
    assert "guest" in pg.inner_text("#pfAcct").lower()
    pg.click("#acSave")
    pg.fill("#acE", "kid@example.com"); pg.fill("#acP", "abc")
    pg.click("#acGo")
    assert "6 characters" in pg.inner_text("#olN")
    pg.fill("#acP", "abcdef"); pg.click("#acGo")
    pg.wait_for_function("() => (JSON.parse(localStorage.getItem('make24auth')) || {}).acct")
    pg.click("#meBtn"); pg.click('#pfTabs [data-t="set"]')
    pg.click("#acOut")
    with pg.expect_navigation():
        pg.click("#acOutGo")
    pg.wait_for_function("window.__m24")
    pg.wait_for_timeout(500)
    a = pg.evaluate("JSON.parse(localStorage.getItem('make24auth') || 'null')")
    assert a is None or (a["uid"] != old and not a.get("acct"))   # a fresh guest



def test_forgot_password_sends_reset(open_game):
    fb = FakeFB()
    pg = open_game(fb=fb, me=None)
    pg.wait_for_selector("#profo", state="visible")
    pg.click("#pfHave"); pg.fill("#acE", "mark@example.com")
    pg.click("#acForgot")
    pg.wait_for_function("() => /reset link/.test(document.querySelector('#olN').textContent)")
    assert fb.resets == ["mark@example.com"]
