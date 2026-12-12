"""Stats, names, hiding players, stale challenges, daily reminder, sound switch."""
import time
from conftest import setup_players, solve_hand
from fakefb import FakeFB


def test_rude_names_are_refused_and_masked(open_game):
    pg = open_game(me=None)
    pg.wait_for_selector("#profo", state="visible")
    pg.fill("#pfN", "Sh1t head"); pg.click("#pfGo")
    assert "different name" in pg.inner_text("#pfNote") and pg.is_visible("#profo")
    for ok in ["Cassie", "Hancock", "Essex", "Mark"]:
        assert not pg.evaluate("n => __m24.badName(n)", ok), ok
    assert pg.evaluate("__m24.nm('fuuck')") in ("fuuck", "Player")
    assert pg.evaluate("__m24.nm('FUCK')") == "Player"


def test_my_stats_tab(open_game):
    pg = open_game()
    setup_players(pg, ["Mark"], level="easy")
    solve_hand(pg, "#solo")
    pg.click("#solo [data-home]")
    pg.click("#lbBtn"); pg.click('#lbTabs [data-t="me"]')
    txt = pg.inner_text("#lbMe")
    assert "PLAYED" in txt.upper() and "100%" in txt and "Easy" in txt


def test_hide_a_player_from_the_daily_board(open_game):
    fb = FakeFB()
    pg = open_game(fb=fb)
    k = pg.evaluate("__m24.dayKey()")
    fb.put(f"daily/{k}/times/zzOther1", {"name": "Ben", "color": "#1c7ed6", "ms": 9000, "solved": True})
    pg.click("#lbBtn")
    pg.wait_for_selector('[data-lbhide="zzOther1"]')
    pg.click('[data-lbhide="zzOther1"]'); pg.click("#hideGo")
    pg.click("#lbBtn")
    pg.wait_for_function("() => !/Loading/.test(document.querySelector('#lbD').textContent)")
    assert pg.query_selector('[data-lbhide="zzOther1"]') is None
    assert "zzOther1" in pg.evaluate("Object.keys(JSON.parse(localStorage.getItem('make24hide')))")


def test_old_unjoined_challenge_is_removed(open_game):
    fb = FakeFB()
    pg = open_game(fb=fb)
    from test_online import make_chal
    cid = make_chal(pg, "live", 3)
    d = fb.data(f"challenges/{cid}"); d["created"] = int(time.time() * 1000) - 2 * 86400000; fb.put(f"challenges/{cid}", d)
    pg.click("#olo [data-olclose]"); pg.click("#chalBtn")
    pg.wait_for_function(f"() => !(__m24.chs ? __m24.chs() : []).some(c => c.id === '{cid}')", timeout=8000) if pg.evaluate("!!__m24.chs") else pg.wait_for_timeout(2000)
    assert fb.data(f"challenges/{cid}") is None


def test_sound_switch_and_daily_reminder(open_game):
    pg = open_game(fb=FakeFB())
    pg.click("#meBtn"); pg.click('#pfTabs [data-t="set"]')
    assert pg.get_attribute("#pfSnd", "aria-pressed") == "true" and pg.get_attribute("#pfVib", "aria-pressed") == "true"
    pg.click("#pfSnd"); assert pg.get_attribute("#pfSnd", "aria-pressed") == "false"
    assert pg.evaluate("localStorage.getItem('make24snd')") == "off" and pg.evaluate("localStorage.getItem('make24vib')") == "on"


def test_in_game_sound_button_cycles_like_a_phone(open_game):
    pg = open_game()
    setup_players(pg, ["Mark"])
    b = "#solo .sndb"
    pg.click("#sMore")
    seen = []
    for _ in range(4):
        seen.append(pg.get_attribute(b, "data-m")); pg.click(b)
    assert seen == ["both", "sound", "vib", "off"]
    assert pg.get_attribute(b, "data-m") == "both"
    pg.click(b); pg.click(b); pg.click(b)                       # -> off
    assert pg.evaluate("[localStorage.getItem('make24snd'), localStorage.getItem('make24vib')]") == ["off", "off"]
    pg.click(b); pg.wait_for_timeout(300); pg.click("#solo [data-home]"); pg.click("#meBtn"); pg.click('#pfTabs [data-t="set"]')
    assert pg.get_attribute("#pfSnd", "aria-pressed") == "true" and pg.get_attribute("#pfVib", "aria-pressed") == "true"


def test_menu_and_one_row_layout(open_game):
    pg = open_game()
    setup_players(pg, ["Mark"])
    assert pg.is_hidden("#sMenu")
    pg.click("#sMore"); assert pg.is_visible("#sMenu") and "Sound" in pg.inner_text("#sMenu")
    pg.click("#solo .felt", position={"x": 5, "y": 5}); assert pg.is_hidden("#sMenu")
    pg.click('.vseg [data-view="row"]'); pg.wait_for_timeout(700)
    tops = pg.evaluate("[...document.querySelectorAll('#sCards .card')].map(c => Math.round(c.getBoundingClientRect().top))")
    assert len(set(tops)) == 1 and len(tops) == 4
    assert pg.evaluate("localStorage.getItem('make24view')") == "row"
    pg.click('.vseg [data-view="grid"]'); pg.wait_for_timeout(700)
    tops = pg.evaluate("[...document.querySelectorAll('#sCards .card')].map(c => Math.round(c.getBoundingClientRect().top))")
    assert len(set(tops)) == 2


def test_solo_difficulty_rows_show_your_record(open_game):
    pg = open_game(390, 844)
    setup_players(pg, ["Mark"], level="easy")
    solve_hand(pg, "#solo")
    pg.click("#solo [data-home]"); pg.click("#soloBtn")
    assert pg.is_visible("#soloSt") and pg.locator("#lvl.lrows button").count() == 4
    easy = pg.inner_text('#lvl button[data-l="easy"]')
    assert "100%" in easy and "avg" in easy
    assert "Not played" in pg.inner_text('#lvl button[data-l="hard"]')
    assert "1" in pg.inner_text('#lvl button[data-l="mixed"]')
    pg.click('#lvl button[data-l="hard"]')
    assert pg.get_attribute('#lvl button[data-l="hard"]', "aria-pressed") == "true"
    pg.screenshot(path="/tmp/ss_real.png")
