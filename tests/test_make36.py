"""Make 36: a 24/36 switch beside the levels; locked until 50 solves (or the test unlock); same four levels."""
FIFTY = {"mark": {"name": "Mark", "color": "#7048e8", "solved": 50, "missed": 0, "cur": 0, "best": 9, "fast": 3, "total": 200, "last": "", "matches": 0}}


def test_locked_until_fifty_solves(open_game):
    pg = open_game()
    pg.click("#soloBtn")
    pg.click('#goalSw [data-g="36"]')
    assert pg.get_attribute('#goalSw [data-g="24"]', "aria-pressed") == "true"
    assert "0." in pg.inner_text("#toast") or "50" in pg.inner_text("#toast")


def test_unlocks_at_fifty(open_game):
    pg = open_game(storage={"make24players": FIFTY})
    pg.click("#soloBtn"); pg.click('#goalSw [data-g="36"]')
    assert pg.get_attribute('#goalSw [data-g="36"]', "aria-pressed") == "true"


def test_test_link_unlocks_and_hands_make_36(open_game):
    pg = open_game(path="/index.html?unlock=36")
    pg.click("#soloBtn"); pg.click('#goalSw [data-g="36"]')
    assert pg.locator("#lvl.lrows button").count() == 4                 # same four levels
    assert "ways to 36" in pg.inner_text('#lvl [data-l="easy"]')
    pg.click('#lvl [data-l="hard"]'); pg.click("#start")
    pg.wait_for_function("__m24.E.cards.length === 4")
    nums = pg.evaluate("__m24.E.cards.map(f => f[0])")
    assert pg.evaluate("n => __m24.solve(n.map(x => __m24.F(x)), 1, 36).length", nums) > 0
    assert "Make 36" in pg.inner_text("#soloWho")
    pg.evaluate("__m24.record({name: 'Mark', color: '#7048e8'}, 'solved', 3000, [1, 2, 3, 4], 'Solo', 'hard')")
    st = pg.evaluate("JSON.parse(localStorage.getItem('make24stats'))")
    assert st["mark"]["hard@36"]["s"] == 1 and "hard" not in st["mark"]


def test_daily_stays_24_after_playing_36(open_game):
    pg = open_game(path="/index.html?unlock=36")
    pg.click("#soloBtn"); pg.click('#goalSw [data-g="36"]'); pg.click("#start")
    pg.wait_for_function("__m24.E.cards.length === 4")
    pg.click("#solo [data-home]")
    nums = pg.evaluate("__m24.dailyHand(__m24.dayKey())")
    assert pg.evaluate("n => __m24.solve(n.map(x => __m24.F(x)), 1, 24).length", nums) > 0


def test_in_person_has_the_switch(open_game):
    pg = open_game(path="/index.html?unlock=36")
    pg.click("#personBtn")
    assert pg.query_selector('#goalSw [data-g="36"]')
