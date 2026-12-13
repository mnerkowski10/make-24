"""Make 36: locked until 50 solves (or the test unlock), deals hands that make 36, keeps its own records."""
from conftest import setup_players

FIFTY = {"mark": {"name": "Mark", "color": "#7048e8", "solved": 50, "missed": 0, "cur": 0, "best": 9, "fast": 3, "total": 200, "last": "", "matches": 0}}


def test_locked_until_fifty_solves(open_game):
    pg = open_game()
    pg.click("#soloBtn")
    assert "0 / 50" in pg.inner_text('#lvl [data-l="m36"]')
    pg.click('#lvl [data-l="m36"]')
    assert pg.get_attribute('#lvl [data-l="m36"]', "aria-pressed") == "false"


def test_unlocks_at_fifty(open_game):
    pg = open_game(storage={"make24players": FIFTY})
    pg.click("#soloBtn")
    assert "solves" not in pg.inner_text('#lvl [data-l="m36"]')
    pg.click('#lvl [data-l="m36"]')
    assert pg.get_attribute('#lvl [data-l="m36"]', "aria-pressed") == "true"


def test_test_link_unlocks_and_hands_make_36(open_game):
    pg = open_game(path="/index.html?unlock=36")
    pg.click("#soloBtn"); pg.click('#lvl [data-l="m36"]')
    pg.click("#start")
    pg.wait_for_function("__m24.E.cards.length === 4")
    for _ in range(3):
        nums = pg.evaluate("__m24.E.cards.map(f => f[0])")
        assert pg.evaluate("n => __m24.solve(n.map(x => __m24.F(x)), 1, 36).length", nums) > 0
        assert pg.evaluate("n => __m24.answer(n)", nums) != "no solution"
        pg.click("#sNext") if pg.query_selector("#sNext") else None
    assert "Make 36" in pg.inner_text("#soloWho")
    # a 36 result goes to its own record, not the 24 one
    pg.evaluate("__m24.record({name: 'Mark', color: '#7048e8'}, 'solved', 3000, [1, 2, 3, 4], 'Solo', 'm36')")
    st = pg.evaluate("JSON.parse(localStorage.getItem('make24stats'))")
    assert st["mark"]["m36"]["s"] == 1


def test_daily_stays_24_after_playing_36(open_game):
    pg = open_game(path="/index.html?unlock=36")
    pg.click("#soloBtn"); pg.click('#lvl [data-l="m36"]'); pg.click("#start")
    pg.wait_for_function("__m24.E.cards.length === 4")
    pg.click("#solo [data-home]")
    nums = pg.evaluate("__m24.dailyHand(__m24.dayKey())")
    assert pg.evaluate("n => __m24.solve(n.map(x => __m24.F(x)), 1, 24).length", nums) > 0


def test_in_person_has_36(open_game):
    pg = open_game(path="/index.html?unlock=36")
    pg.click("#personBtn")
    assert pg.query_selector('#lvl [data-l="m36"]')
