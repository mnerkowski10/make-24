def test_answer_says_36(open_game):
    pg = open_game(390, 844, path="/index.html?unlock=36"); pg.click("#soloBtn"); pg.click('#goalSw [data-g="36"]')
    pg.click("#next") if pg.locator("#next:visible").count() else None
    pg.get_by_text("Deal the cards").last.click(); pg.wait_for_timeout(400)
    pg.click("#sShow"); pg.wait_for_timeout(300)
    t = pg.locator("body").inner_text()
    assert "= 36" in t and "= 24" not in t
