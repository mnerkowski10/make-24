"""Friends tab on today's board, head-to-head records, the streak saver, and the one-time alerts offer."""
import datetime
from fakefb import FakeFB
from test_friends import open_friends, add_code, close
from test_online import wait_push

def days(end, n):
    return {(end - datetime.timedelta(days=i)).isoformat(): {"done": True, "solved": True, "ms": 20000, "start": 1} for i in range(n)}

def befriend(fb, open_game):
    a = open_game(fb=fb); b = open_game(fb=fb, me={"name": "Ben", "color": "#1c7ed6"})
    code_a = open_friends(a); open_friends(b); add_code(b, code_a)
    a.evaluate("__m24.socialRefresh()"); a.wait_for_selector("#frBadge:not([hidden])")
    open_friends(a); a.click("[data-fryes]"); a.wait_for_function("() => document.querySelector('#frB').innerText.includes('now friends')")
    return a, b

def test_todays_board_has_everybody_and_friends(open_game):
    fb = FakeFB(); a, b = befriend(fb, open_game)
    ub = b.evaluate("__m24.FB.uid()"); k = a.evaluate("__m24.dayKey()")
    fb.put(f"daily/{k}/times/zAnn", {"name": "Ann", "color": "#2f9e44", "ms": 9000, "solved": True, "at": 1})
    fb.put(f"daily/{k}/times/{ub}", {"name": "Ben", "color": "#1c7ed6", "ms": 30000, "solved": True, "at": 2})
    close(a); a.click("#lbBtn"); a.wait_for_selector("#lbD .lbd")
    t = a.inner_text("#lbD"); assert "Everybody" in t and "Friends" in t and "Ann" in t and "Ben" in t
    a.click(".lbw [data-w=fr]"); a.wait_for_function("() => (document.querySelector('.lbw [data-w=fr]')||{getAttribute:()=>''}).getAttribute('aria-pressed')==='true' && !!document.querySelector('#lbD .lbd')")
    t = a.inner_text("#lbD"); assert "Ben" in t and "Ann" not in t
    fb.delete(f"daily/{k}/times/{ub}") if hasattr(fb, "delete") else None

def test_friends_list_shows_your_record(open_game):
    fb = FakeFB(); a, b = befriend(fb, open_game)
    ua, ub = a.evaluate("__m24.FB.uid()"), b.evaluate("__m24.FB.uid()")
    ps = [{"uid": ua, "name": "Mark"}, {"uid": ub, "name": "Ben"}]
    chd = {f"c{i}": {"id": f"c{i}", "players": ps, "active": False, "win": w, "tag": "x", "at": i} for i, w in enumerate([ua, ua, ub, ua])}
    a.evaluate("c=>{localStorage.setItem('make24chd',JSON.stringify(c))}", chd)
    assert a.evaluate(f"__m24.h2h('{ub}')") == ""   # CHD in memory is still empty until reload
    a.reload(); a.wait_for_timeout(600); close(a); open_friends(a)
    a.wait_for_selector("#frB .h2h")
    assert a.inner_text("#frB .h2h") == "You lead 3–1"

def test_streak_saver_keeps_a_missed_day(open_game):
    today = datetime.date.today()
    d = days(today - datetime.timedelta(days=2), 9)          # 9 days in a row, then missed yesterday
    pg = open_game(390, 844, storage={"make24daily": d, "make24saver": {"have": True, "used": [], "earned": 7, "note": ""}})
    pg.wait_for_timeout(400)
    assert pg.inner_text("#dailyStreak") == "9"
    assert pg.is_visible("#saverNote") and "kept your 9-day streak" in pg.inner_text("#saverNote")
    sav = pg.evaluate("JSON.parse(localStorage.getItem('make24saver'))"); assert sav["have"] is False and len(sav["used"]) == 1
    pg.screenshot(path="/tmp/saver.png")

def test_seven_days_earns_a_saver_and_no_saver_means_reset(open_game):
    today = datetime.date.today()
    pg = open_game(390, 844, storage={"make24daily": days(today, 7)}); pg.wait_for_timeout(400)
    assert pg.evaluate("JSON.parse(localStorage.getItem('make24saver')).have") is True
    q = open_game(390, 844, storage={"make24daily": days(today - datetime.timedelta(days=2), 5)}); q.wait_for_timeout(400)
    assert q.is_hidden("#dailyStreakBox") and q.is_hidden("#saverNote")

def test_alerts_offered_once_after_the_first_daily(open_game):
    today = datetime.date.today()
    pg = open_game(390, 844, storage={"make24daily": days(today, 1)})
    pg.evaluate("()=>{Object.defineProperty(Notification,'permission',{get:()=>'default'})}")
    pg.evaluate("__m24.alertAsk()"); pg.wait_for_timeout(300)
    assert pg.is_visible("#aaYes") and "Daily reminder" in pg.inner_text("#olo")
    pg.screenshot(path="/tmp/alertask.png")
    pg.click("#aaNo"); pg.evaluate("__m24.alertAsk()"); pg.wait_for_timeout(200)
    assert pg.is_hidden("#olo")

def test_saver_note_fits_small_phones(open_game):
    d = days(datetime.date.today() - datetime.timedelta(days=2), 9)
    for W, H in ((360, 640), (375, 667), (390, 844)):
        pg = open_game(W, H, storage={"make24daily": d, "make24saver": {"have": True, "used": [], "earned": 7, "note": ""}})
        pg.wait_for_timeout(300)
        assert pg.is_visible("#saverNote")
        assert not pg.evaluate("[...document.querySelectorAll('#home *')].some(e=>{const r=e.getBoundingClientRect();return e.offsetParent&&r.height>0&&r.bottom>innerHeight+1})"), (W, H)
