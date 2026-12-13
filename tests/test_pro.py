"""Make 24+: 3 free challenges and 3 free in-person games, then the unlock sheet. Solo and Daily stay free."""
from conftest import setup_players
from test_e2e import start_flip


def test_three_free_in_person_games_then_unlock(open_game):
    pg = open_game(844, 390, pro=False)
    for i in range(3):
        start_flip(pg, ["Ann", "Ben"])
        assert pg.is_visible("#table"), i
        pg.evaluate("__m24.goHome ? __m24.goHome() : document.querySelector('#table [data-home]').click()")
        pg.wait_for_timeout(200)
        if pg.is_visible("#pauseo"): pg.click("#paQuit")
    assert pg.evaluate("JSON.parse(localStorage.getItem('make24pro')).used.ip") == 3
    pg.evaluate("document.querySelector('#start').click()")
    pg.wait_for_selector("#olo", state="visible")
    assert "Make 24+" in pg.inner_text("#olT") and pg.is_hidden("#table")


def test_solo_is_always_free(open_game):
    pg = open_game(pro=False)
    for _ in range(5):
        setup_players(pg, ["Mark"]); assert pg.is_visible("#solo"); pg.click("#solo [data-home]")


def test_unlock_sheet_asks_guests_for_an_account(open_game):
    pg = open_game(pro=False, storage={"make24pro": {"pro": False, "used": {"ch": 3, "ip": 3}}})
    pg.click("#chalBtn"); pg.click("#cNew")
    pg.wait_for_selector("#proAcct")
    assert "Create an account" in pg.inner_text("#proAcct")
