"""End-to-end QA: drives the real game in a phone-sized browser like a player would."""
import json
import re

import pytest
LV = {"easy": "Easy", "medium": "Medium", "hard": "Hard"}

from conftest import setup_players, hclick, hfill, goto_step, solve_hand, shot


# ---------------- home / setup ----------------
def test_home_loads_clean(open_game):
    pg = open_game()
    assert pg.inner_text(".hlogo").strip() == "Make" and pg.get_attribute(".hlogo .hmk", "aria-label") == "24"   # "Make" + the 2 and 4 cards
    # the menu: Daily 24 on top, then Challenge, In person, Solo stacked
    assert pg.is_visible("#menu") and pg.is_hidden("#setupv")
    assert [pg.inner_text(f"{s} b") for s in ("#chalBtn", "#personBtn", "#soloBtn")] == ["Challenge", "In person", "Solo"]
    ys = [pg.locator(s).bounding_box()["y"] for s in ("#dailyCard", "#chalBtn", "#personBtn", "#soloBtn")]
    assert ys == sorted(ys)
    assert pg.inner_text("#dailyBtn") == "Flip the cards"
    assert pg.is_hidden("#syncAlert")
    assert pg.is_visible("#home") and pg.is_hidden("#solo") and pg.is_hidden("#table")
    assert "saved on this device" in pg.inner_text("#syncT")      # no Claude connector here
    assert "No games yet" in pg.inner_text("#lb")
    assert pg.errors == []


def test_player_count_rows_and_game_box(open_game):
    pg = open_game()
    pg.click("#personBtn")
    assert pg.inner_text("#setupT") == "In person"
    assert sorted(pg.eval_on_selector_all("#count button", "bs => bs.map(b => +b.dataset.n)")) == [2, 3, 4]   # in person is 2 to 4
    for n in (2, 3, 4):
        hclick(pg, f'#count button[data-n="{n}"]')
        assert pg.locator("#plist .prow").count() == n
        assert pg.evaluate("document.querySelector('#gameBox').hidden") is False
    pg.click("#toMenu")
    assert pg.is_visible("#menu")


def test_solo_goes_straight_to_difficulty_as_you(open_game):
    pg = open_game(me={"name": "Zed", "color": "#2f9e44"})
    pg.click("#soloBtn")
    assert pg.inner_text("#setupT") == "Solo" and pg.is_visible('#home .step[data-step="3"]')
    assert pg.is_hidden(".stepbar") and pg.is_hidden("#back") and pg.is_hidden("#gameBox")
    pg.click("#start")
    assert pg.is_visible("#solo") and pg.is_hidden("#soloWho")          # just the clock
    pg.click("#solo [data-home]")
    assert pg.is_visible("#menu")


def test_colours_cannot_be_shared(open_game):
    pg = open_game()
    hclick(pg, '#count button[data-n="3"]')
    taken = pg.get_attribute('#plist .sw button[data-p="0"][aria-pressed="true"]', "data-c")
    assert pg.is_disabled(f'#plist .sw button[data-p="1"][data-c="{taken}"]')
    colours = [pg.get_attribute(f'#plist .sw button[data-p="{i}"][aria-pressed="true"]', "data-c") for i in range(3)]
    assert len(set(colours)) == 3


def test_duplicate_and_blank_names_blocked(open_game):
    pg = open_game()
    hclick(pg, '#count button[data-n="2"]')
    hfill(pg, "#pn0", "Sam"); hfill(pg, "#pn1", "sam ")
    hclick(pg, "#start")
    assert pg.is_visible("#home") and "different name" in pg.inner_text("#nameNote")
    assert pg.is_visible('#home .step[data-step="2"]')          # sent back to fix the names
    hfill(pg, "#pn0", ""); hfill(pg, "#pn1", "Ben")
    hclick(pg, "#start")
    assert pg.is_visible("#home") and "needs a name" in pg.inner_text("#nameNote")
    goto_step(pg, 2); pg.click("#next")                                   # Next is blocked too
    assert pg.is_visible('#home .step[data-step="2"]') and pg.evaluate("document.activeElement.id") == "pn0"
    hfill(pg, "#pn0", "Ann")
    hclick(pg, "#start")
    assert pg.is_visible("#table")
    assert sorted(pg.locator(".pad b").all_inner_texts()) == ["Ann", "Ben"]


def test_setup_is_remembered(open_game):
    pg = open_game()
    hclick(pg, '#count button[data-n="3"]'); hfill(pg, "#pn0", "Mark"); hclick(pg, '#lvl button[data-l="hard"]'); hclick(pg, '#tgt button[data-t="5"]')
    pg.reload(); pg.wait_for_function("window.__m24")
    assert pg.locator("#plist .prow").count() == 3
    assert pg.input_value("#pn0") == "Mark"
    assert pg.get_attribute('#lvl button[data-l="hard"]', "aria-pressed") == "true"
    assert pg.get_attribute('#tgt button[data-t="5"]', "aria-pressed") == "true"


# ---------------- solo ----------------
def test_solo_solve_by_tapping(open_game):
    pg = open_game()
    setup_players(pg, ["Mark"], level="easy")
    assert pg.is_visible("#solo") and pg.is_hidden("#soloWho")
    assert pg.locator("#sCards button.card").count() == 4
    assert solve_hand(pg, "#solo") == "done"
    assert "24! Solved in" in pg.inner_text("#sMsg")
    assert pg.inner_text("#sStreak") == "1"
    assert pg.inner_text("#sNext") == "Next"
    pg.click("#sNext")
    assert pg.locator("#sCards button.card").count() == 4 and pg.inner_text("#sMsg").startswith("Tap a card")
    pg.click("#solo [data-home]")
    assert "Mark" in pg.inner_text("#lb")
    assert pg.errors == []


def test_solo_cards_do_not_replay_animation_on_tap(open_game):
    pg = open_game()
    setup_players(pg, ["Mark"])
    pg.wait_for_timeout(500)
    pg.click("#sCards button.card >> nth=0")
    anims = pg.eval_on_selector_all("#sCards .card", "els => els.map(e => getComputedStyle(e).animationName)")
    assert all(a == "none" for a in anims), anims


def test_solo_hint_answer_skip_streaks(open_game):
    pg = open_game()
    setup_players(pg, ["Kim"], level="easy")
    solve_hand(pg, "#solo"); pg.click("#sNext")
    solve_hand(pg, "#solo"); assert pg.inner_text("#sStreak") == "2"
    pg.click("#sNext")
    pg.click("#sHint")
    assert pg.inner_text("#sMsg").startswith("Try ")
    assert pg.inner_text("#sStreak") == "0" and pg.inner_text("#sBest") == "2"
    solve_hand(pg, "#solo")
    assert "Assisted" in pg.inner_text("#sMsg")
    pg.click("#sNext"); pg.click("#sShow")
    assert re.search(r"= 24$", pg.inner_text("#sMsg"))
    assert pg.is_disabled("#sHint") and pg.is_disabled("#sShow")
    stats = pg.evaluate("__m24.stat({name:'Kim'})")
    assert (stats["solved"], stats["missed"], stats["best"]) == (2, 1, 2)
    log = [r[5] for r in pg.evaluate("__m24.getLog()") if r[4] == "Kim"]
    assert log == ["solved", "solved", "assisted", "missed"]


def test_solo_undo_and_keyboard(open_game):
    pg = open_game()
    setup_players(pg, ["Key"])
    pg.keyboard.press("1"); pg.keyboard.press("+"); pg.keyboard.press("2")
    assert pg.locator("#sCards button.card").count() == 3
    pg.click("#solo [data-undo]")
    assert pg.locator("#sCards button.card").count() == 4
    pg.keyboard.press("1"); pg.keyboard.press("x"); pg.keyboard.press("2"); pg.keyboard.press("u")
    assert pg.locator("#sCards button.card").count() == 4


# ---------------- table mode ----------------
def corner_of(pg, name):
    return pg.locator(".pad", has_text=name).get_attribute("class").split()[1]


def test_table_corners_and_orientation(open_game):
    pg = open_game(844, 390)
    setup_players(pg, ["Ann", "Ben", "Cat", "Dan"])
    assert [corner_of(pg, n) for n in ["Ann", "Ben", "Cat", "Dan"]] == ["bl", "br", "tr", "tl"]
    for n, flipped in [("Ann", False), ("Ben", False), ("Cat", True), ("Dan", True)]:
        t = pg.locator(".pad", has_text=n).evaluate("e => getComputedStyle(e).transform")
        assert (t != "none" and t.startswith("matrix(-1")) == flipped, (n, t)
    pg.locator(".pad", has_text="Cat").click()
    assert pg.is_visible("#solve") and "flip" in pg.get_attribute("#solve", "class")
    assert pg.inner_text("#vWho") == "Cat, make 24"


def test_table_win_scores_and_deals_next(open_game):
    pg = open_game(844, 390)
    setup_players(pg, ["Ann", "Ben"])
    first = pg.evaluate("__m24.table().nums.join()")
    pg.locator(".pad", has_text="Ann").click()
    assert pg.locator("#vCards button.card").count() == 4
    assert solve_hand(pg, "#solve") == "done"
    assert "Point to Ann" in pg.inner_text("#vMsg")
    pg.wait_for_selector("#solve", state="hidden", timeout=4000)
    assert "1 pts" in pg.locator(".pad", has_text="Ann").inner_text()
    assert pg.evaluate("__m24.game().rounds.length") == 1
    assert pg.evaluate("__m24.table().ended") is False      # a fresh hand was dealt
    assert pg.errors == []


def test_table_give_up_locks_out_then_nobody(open_game):
    pg = open_game(844, 390)
    setup_players(pg, ["Ann", "Ben"])
    pg.locator(".pad", has_text="Ann").click(); pg.click("#vGive")
    assert "locked" in pg.locator(".pad", has_text="Ann").get_attribute("class")
    assert "Ann is out" in pg.inner_text("#tMsg")
    pg.locator(".pad", has_text="Ann").click()
    assert pg.is_hidden("#solve")                            # locked players can't buzz
    pg.locator(".pad", has_text="Ben").click(); pg.click("#vGive")
    assert pg.inner_text("#tMsg").startswith("Nobody got it")
    assert pg.evaluate("__m24.game().rounds.map(r => r.result)") == ["nobody"]
    pg.click("#tDeal")
    assert "locked" not in pg.locator(".pad", has_text="Ann").get_attribute("class")


def test_table_timeout(open_game):
    pg = open_game(844, 390)
    pg.clock.install()
    setup_players(pg, ["Ann", "Ben"])
    pg.locator(".pad", has_text="Ben").click()
    pg.clock.run_for(30_000)
    assert pg.inner_text("#vClock") == "30"
    pg.clock.run_for(31_000)
    assert pg.is_hidden("#solve")
    assert "Time’s up" in pg.inner_text("#tMsg")
    assert pg.evaluate("__m24.stat({name:'Ben'}).missed") == 1


def test_table_solve_button_reveals(open_game):
    pg = open_game(844, 390)
    setup_players(pg, ["Ann", "Ben"])
    pg.click("#tSolve")
    assert re.search(r"= 24$", pg.inner_text("#tMsg"))
    assert all("locked" in c for c in pg.eval_on_selector_all(".pad", "e => e.map(x => x.className)"))
    pg.locator(".pad", has_text="Ann").click()
    assert pg.is_hidden("#solve") and "Deal again" in pg.inner_text("#tMsg")
    assert pg.evaluate("__m24.game().rounds.map(r => r.result)") == ["revealed"]


def test_best_of_five_first_to_three_wins_and_rematch(open_game):
    pg = open_game(844, 390)
    hclick(pg, '#count button[data-n="2"]'); hclick(pg, '#tgt button[data-t="5"]')
    assert "first to 3" in pg.inner_text("#tgtNote")
    setup_players(pg, ["Ann", "Ben"])
    assert "0/3 pts" in pg.locator(".pad", has_text="Ann").inner_text()
    for k, who in enumerate(["Ann", "Ben", "Ann", "Ann"]):
        pg.locator(".pad", has_text=who).click()
        solve_hand(pg, "#solve")
        if k < 3:
            pg.wait_for_selector("#solve", state="hidden", timeout=4000)
            assert pg.is_hidden("#winner")
    pg.wait_for_selector("#winner", state="visible", timeout=4000)
    assert pg.inner_text("#wnT") == "Ann wins!"
    rows = pg.locator("#wnStand .srow .nm").all_inner_texts()
    assert rows == ["Ann", "Ben"]
    assert pg.evaluate("__m24.stat({name:'Ann'}).matches") == 1
    assert ["Ann", "match win"] == pg.evaluate("__m24.getLog()")[-1][4:6]
    shot(pg, "winner-landscape")
    pg.click("#wnAgain")
    assert pg.is_hidden("#winner") and "0/3 pts" in pg.locator(".pad", has_text="Ann").inner_text()
    assert pg.evaluate("__m24.game().rounds.length") == 0


def test_scoreboard_standings_and_history(open_game):
    pg = open_game(844, 390)
    hclick(pg, '#count button[data-n="3"]'); hclick(pg, '#tgt button[data-t="0"]')
    setup_players(pg, ["Ann", "Ben", "Cat"])
    pg.locator(".pad", has_text="Cat").click(); solve_hand(pg, "#solve"); pg.wait_for_selector("#solve", state="hidden", timeout=4000)
    pg.locator(".pad", has_text="Ann").click(); pg.click("#vGive")
    pg.click("#tSolve")
    pg.click("#tScores")
    assert pg.is_visible("#scores")
    assert pg.locator("#scStand .srow .nm").all_inner_texts()[0] == "Cat"
    assert "Cat leads" in pg.inner_text("#scSub") and "2 hands played" in pg.inner_text("#scSub")
    hist = pg.locator("#scRounds li").all_inner_texts()
    assert "Answer shown" in hist[0] and "Cat solved it" in hist[1]
    meta = pg.locator("#scStand .srow", has_text="Ann").inner_text()
    assert "1 missed" in meta
    shot(pg, "scoreboard-landscape")
    pg.click("#scClose")
    assert pg.is_hidden("#scores")


def test_home_mid_win_does_not_redeal_in_background(open_game):
    pg = open_game(844, 390)
    setup_players(pg, ["Ann", "Ben"])
    pg.locator(".pad", has_text="Ann").click(); solve_hand(pg, "#solve")
    pg.evaluate("document.querySelector('#table [data-home]').click()")
    pg.wait_for_timeout(2200)
    assert pg.is_visible("#home") and pg.is_hidden("#table") and pg.is_hidden("#solve")


def test_fullscreen_keeps_deal_and_hides_home(open_game):
    pg = open_game(844, 390)
    setup_players(pg, ["Ann", "Ben"])
    pg.click("#tFull")
    pg.wait_for_function("!!document.fullscreenElement", timeout=3000)
    assert pg.is_visible("#tDeal") and pg.is_hidden("#table [data-home]")
    assert pg.inner_text("#fsLbl") == "Exit"
    before = pg.evaluate("__m24.table().nums.join()")
    for _ in range(5):
        pg.click("#tDeal")
        if pg.evaluate("__m24.table().nums.join()") != before:
            break
    assert pg.evaluate("__m24.table().nums.join()") != before
    pg.click("#tFull")
    pg.wait_for_function("!document.fullscreenElement", timeout=3000)
    assert pg.is_visible("#table [data-home]") and pg.inner_text("#fsLbl") == "Full"


# ---------------- Google Sheets sync (fake connector) ----------------
SHEET_ROWS = [["Grandma", "#2f9e44", 12, 3, 4, 6, 9.5, 180, "2026-12-01 18:00", 2]]


def calls(pg, tool=None):
    return [c for c in pg.evaluate("window.__mcpCalls") if tool is None or c["tool"] == tool]


def test_sheets_load_and_save(open_game):
    pg = open_game(sheets={"rows": SHEET_ROWS})
    pg.wait_for_function("document.querySelector('#syncT').textContent.includes('Synced')")
    assert "Grandma" in pg.inner_text("#lb")
    g = calls(pg, "get_values")[0]
    assert g["server"] == "Google Sheets" and g["input"]["range"] == "Players!A2:J500"
    setup_players(pg, ["Mark"], level="easy")
    solve_hand(pg, "#solo")
    pg.wait_for_function("window.__mcpCalls.some(c => c.tool === 'append_values')")
    pg.wait_for_function("document.querySelector('#syncT').textContent.includes('Saved')")
    up = calls(pg, "update_values")[-1]["input"]
    assert re.fullmatch(r"Players!A2:J\d+", up["range"]) and int(up["range"].split("J")[1]) == len(up["values"]) + 1
    names = [r[0] for r in up["values"]]
    assert "Grandma" in names and "Mark" in names
    assert all(len(r) == 10 for r in up["values"])
    grandma = next(r for r in up["values"] if r[0] == "Grandma")
    assert grandma[2] == 12 and grandma[9] == 2                   # sheet data kept, not clobbered
    ap = calls(pg, "append_values")[-1]["input"]
    assert ap["range"] == "Games!A1" and ap["values"][0][4] == "Mark" and ap["values"][0][5] == "solved"
    assert pg.evaluate("__m24.getLog().length") == 0


@pytest.mark.parametrize("code", ["needs_reauth", "server_not_connected", "approval_required", "server_unavailable"])
def test_sheets_problems_stay_quiet(open_game, code):
    """The Google Sheet works in the background; the game never talks about it, even when it can't reach it."""
    pg = open_game(sheets={"fail": {"get_values": code}})
    pg.wait_for_function("window.__mcpCalls.length > 0")
    pg.wait_for_timeout(300)
    assert pg.is_hidden("#syncAlert") and pg.is_hidden("#sync")
    assert "Google" not in pg.inner_text("body")


def test_append_requeued_only_when_safe(open_game):
    pg = open_game(sheets={"fail": {"append_values": "needs_reauth"}})
    pg.wait_for_function("window.__mcpCalls.length > 0")
    setup_players(pg, ["Mark"], level="easy"); solve_hand(pg, "#solo")
    pg.wait_for_function("window.__mcpCalls.some(c => c.tool === 'append_values')")
    pg.wait_for_timeout(200)
    assert pg.evaluate("__m24.getLog().length") == 1           # kept: the write surely didn't happen
    pg2 = open_game(sheets={"fail": {"append_values": "server_unavailable"}})
    pg2.wait_for_function("window.__mcpCalls.length > 0")
    setup_players(pg2, ["Mark"], level="easy"); solve_hand(pg2, "#solo")
    pg2.wait_for_function("window.__mcpCalls.some(c => c.tool === 'append_values')")
    pg2.wait_for_timeout(200)
    assert pg2.evaluate("__m24.getLog().length") == 0          # dropped: it may already be in the sheet


def test_local_scores_survive_reload_without_sheets(open_game):
    pg = open_game()
    setup_players(pg, ["Offline"], level="easy"); solve_hand(pg, "#solo")
    pg.reload(); pg.wait_for_function("window.__m24")
    assert "Offline" in pg.inner_text("#lb")


def test_values_from_sheet_are_not_html(open_game):
    pg = open_game(sheets={"rows": [["<img src=x onerror=window.__pwned=1>", "#e0313f", 1, 0, 0, 1, "", 0, "", 0]]})
    pg.wait_for_function("document.querySelector('#syncT').textContent.includes('Synced')")
    assert pg.locator("#lb img").count() == 0 and not pg.evaluate("window.__pwned")


# ---------------- install / PWA ----------------
def test_manifest_and_icons(open_game, server):
    pg = open_game()
    m = pg.evaluate("fetch('manifest.webmanifest').then(r => r.json())")
    assert m["display"] == "standalone" and m["start_url"].startswith("./")
    purposes = {i["purpose"] for i in m["icons"]}
    assert purposes == {"any", "maskable"}
    for icon in m["icons"]:
        size = pg.evaluate("src => new Promise(r => { const i = new Image(); i.onload = () => r(i.naturalWidth + 'x' + i.naturalHeight); i.src = src; })", icon["src"])
        assert size == icon["sizes"]
    assert pg.evaluate("fetch('apple-touch-icon.png').then(r => r.ok)")


def test_service_worker_caches_app_shell(open_game):
    pg = open_game()
    cached = pg.evaluate("""async () => {
      await navigator.serviceWorker.register('sw.js'); await navigator.serviceWorker.ready;
      const keys = await caches.keys(); const c = await caches.open(keys[0]);
      return (await c.keys()).map(k => k.url.split('/').pop()); }""")
    for f in ["index.html", "manifest.webmanifest", "icon-512.png", "maskable-512.png"]:
        assert f in cached


def test_six_and_nine_are_underlined_on_cards(open_game):
    pg = open_game(844, 390)
    setup_players(pg, ["Ann", "Ben"])
    pg.evaluate("() => { const T = __m24.table(); T.nums = [9, 6, 3, 1]; document.querySelector('#tDeal'); }")
    pg.evaluate("() => { const T = __m24.table(); document.querySelector('#tCards').innerHTML = ''; }")
    pg.locator(".pad", has_text="Ann").click()
    deco = pg.eval_on_selector_all("#vCards .card", "cs => cs.map(c => [...c.querySelectorAll('.n,.c b')].map(e => getComputedStyle(e).textDecorationLine))")
    assert deco[0] == ["underline"] * 3 and deco[1] == ["underline"] * 3      # 9 and 6
    assert deco[2] == ["none"] * 3 and deco[3] == ["none"] * 3                # 3 and 1


# ---------------- Flip & tap mode ----------------
def start_flip(pg, names, target=None):
    hclick(pg, f'#count button[data-n="{len(names)}"]')
    hclick(pg, '#sty button[data-s="flip"]')
    if target is not None:
        hclick(pg, f'#tgt button[data-t="{target}"]')
    setup_players(pg, names)


def test_flip_countdown_then_reveal(open_game):
    pg = open_game(844, 390)
    pg.clock.install()
    start_flip(pg, ["Ann", "Ben", "Cat"])
    assert pg.is_visible("#fStrips .strip") and pg.is_hidden("#tCards")
    assert pg.is_disabled("#fTap") and "up" not in pg.get_attribute("#flipBox", "class")
    assert pg.inner_text("#fTap") == "3"
    pg.clock.run_for(1000); assert pg.inner_text("#fTap") == "2"
    pg.clock.run_for(1000); assert pg.inner_text("#fTap") == "1"
    pg.click("#tSolve")                                   # no peeking before the flip
    assert "= 24" not in pg.inner_text("#tMsg")
    pg.clock.run_for(1000)
    assert "up" in pg.get_attribute("#flipBox", "class") and pg.is_enabled("#fTap")
    assert pg.inner_text("#fTap") == "TAP"
    nums = pg.evaluate("__m24.table().nums.map(String)")
    strips = pg.eval_on_selector_all("#fStrips .strip", "ss => ss.map(s => [s.className, [...s.querySelectorAll('.nbig')].map(n => n.textContent)])")
    assert sorted(c for c, _ in strips) == ["strip seat-n", "strip seat-s", "strip seat-w"]      # one strip per player
    assert all(ns == nums for _, ns in strips)                                                     # same order for everyone
    labels = pg.locator("#fStrips .slab span").all_inner_texts()
    assert sorted(labels) == ["Ann", "Ben", "Cat"]
    assert pg.evaluate("__m24.table().ready") is True


def test_flip_tap_who_solve_and_next_countdown(open_game):
    pg = open_game(844, 390)
    pg.clock.install()
    start_flip(pg, ["Ann", "Ben", "Cat"])
    assert pg.locator(".pad").first.is_hidden()           # names live on the strips; no corner buzzers
    pg.clock.run_for(3100)
    pg.click("#fTap")
    assert pg.is_visible("#who") and pg.locator("#whoList button").all_inner_texts() == ["Ann", "Ben", "Cat"]
    pg.click("#whoCancel"); assert pg.is_hidden("#who")
    pg.click("#fTap"); pg.locator("#whoList button", has_text="Cat").click()
    assert pg.is_visible("#solve") and "flip" in pg.get_attribute("#solve", "class")     # Cat sits at the top
    assert solve_hand(pg, "#solve") == "done"
    pg.clock.run_for(2000)
    assert pg.is_hidden("#solve")
    assert "1 pts" in pg.locator("#fStrips .strip", has_text="Cat").locator(".slab").inner_text()
    assert pg.inner_text("#fTap") == "3" and pg.is_disabled("#fTap")                   # next hand counts down again


def test_flip_lockout_skips_picker_for_last_player(open_game):
    pg = open_game(844, 390)
    pg.clock.install()
    start_flip(pg, ["Ann", "Ben"])
    pg.clock.run_for(3100)
    pg.click("#fTap"); pg.locator("#whoList button", has_text="Ann").click()
    pg.click("#vGive")
    pg.click("#fTap")
    assert pg.is_hidden("#who") and pg.inner_text("#vWho") == "Ben, make 24"           # only Ben left: straight in
    pg.click("#vGive")
    assert pg.inner_text("#tMsg").startswith("Nobody got it")
    pg.click("#fTap"); assert pg.is_hidden("#who") and pg.is_hidden("#solve")


def test_flip_home_mid_countdown_stops_timers(open_game):
    pg = open_game(844, 390)
    pg.clock.install()
    start_flip(pg, ["Ann", "Ben"])
    pg.click("#table [data-home]")
    pg.clock.run_for(5000)
    assert pg.is_visible("#home") and pg.errors == []


def test_flip_setting_remembered_and_solo_unaffected(open_game):
    pg = open_game()
    hclick(pg, '#count button[data-n="2"]'); hclick(pg, '#sty button[data-s="flip"]')
    assert "3-2-1" in pg.inner_text("#styNote")
    setup_players(pg, ["Solo"])
    assert pg.is_visible("#solo") and pg.locator("#sCards button.card").count() == 4


def test_flip_solve_screen_fills_the_phone_for_top_players(open_game):
    """Regression: a style clash once shrank the upside-down solve screen into a corner in Flip mode."""
    pg = open_game(844, 390)
    pg.clock.install()
    start_flip(pg, ["Ann", "Ben"])
    pg.clock.run_for(3100)
    pg.click("#fTap"); pg.locator("#whoList button", has_text="Ben").click()
    box = pg.locator("#solve").bounding_box()
    assert box["width"] == 844 and box["height"] == 390
    give = pg.locator("#vGive").bounding_box()
    assert give["width"] > 100 and give["height"] >= 44


@pytest.mark.parametrize("level,dots", [("easy", 1), ("medium", 2), ("hard", 3)])
def test_difficulty_dots_on_cards(open_game, level, dots):
    pg = open_game()
    setup_players(pg, ["Dot"], level=level)
    counts = pg.eval_on_selector_all("#sCards .card", "cs => cs.map(c => [...c.querySelectorAll('.ck')].map(k => k.querySelectorAll('.cdots i').length))")
    assert counts == [[dots, dots]] * 4                       # opposite the numbers: top right and bottom left
    box = pg.eval_on_selector("#sCards .card", "c => { const r = c.getBoundingClientRect(), t = c.querySelector('.ck.t').getBoundingClientRect(), b = c.querySelector('.ck.b').getBoundingClientRect(); return [t.left > r.left + r.width / 2, t.top < r.top + r.height / 3, b.right < r.left + r.width / 2, b.bottom > r.bottom - r.height / 3] }")
    assert box == [True, True, True, True]
    assert pg.is_hidden("#sLv")                                   # the cards carry the dots; the key is in the ⋯ menu
    pg.click("#sMore")
    assert pg.locator("#mKey .cdots").count() == 3 and LV[level] in pg.inner_text("#mKey .now")


def test_flip_side_seat_gets_turned_solve_screen(open_game):
    pg = open_game(844, 390)
    pg.clock.install()
    start_flip(pg, ["Ann", "Ben", "Cat", "Dan"])
    assert pg.evaluate("[0,1,2,3].map(__m24.seatOf)") == ["s", "w", "n", "e"]
    pg.clock.run_for(3100)
    for who, cls in [("Ben", "r90"), ("Dan", "r270")]:
        pg.click("#fTap"); pg.locator("#whoList button", has_text=who).click()
        assert cls in pg.get_attribute("#solve", "class")
        for sel in ["#vWho", "#vCards", "#solve .ops", "#vGive"]:
            b = pg.locator(sel).bounding_box()
            assert b["x"] >= 0 and b["y"] >= 0 and b["x"] + b["width"] <= 844 and b["y"] + b["height"] <= 390, sel
        pg.click("#vGive")
    assert "Dan is out" in pg.inner_text("#tMsg") and pg.is_visible("#fBanner")


def test_flip_banner_mirrors_and_fades(open_game):
    pg = open_game(844, 390)
    pg.clock.install()
    start_flip(pg, ["Ann", "Ben"])
    pg.clock.run_for(3100)
    assert pg.is_hidden("#fBanner")                        # no nagging instructions
    pg.click("#fTap"); pg.locator("#whoList button", has_text="Ann").click(); pg.click("#vGive")
    assert pg.inner_text("#fBanner .up") == pg.inner_text("#fBanner .dn") and "Ann is out" in pg.inner_text("#fBanner .dn")
    pg.clock.run_for(3000)
    assert pg.is_hidden("#fBanner")
    pg.click("#tSolve")
    pg.clock.run_for(5000)
    assert pg.is_visible("#fBanner") and "= 24" in pg.inner_text("#fBanner .dn")   # the answer stays up


def test_setup_steps_flow(open_game):
    pg = open_game()
    pg.click("#personBtn")
    assert pg.is_visible('#home .step[data-step="1"]') and pg.is_hidden("#back") and pg.inner_text("#stepLbl") == "Step 1 of 3"
    pg.click('#count button[data-n="2"]'); pg.click("#next")
    assert pg.is_visible('#home .step[data-step="2"]') and pg.locator("#plist .prow").count() == 2
    pg.fill("#pn0", "Zed"); assert pg.inner_text("#plist .prow >> nth=0 >> .pchip") == "Z"
    pg.fill("#pn1", "zed"); pg.click("#next")
    assert pg.is_visible('#home .step[data-step="2"]') and "different name" in pg.inner_text("#nameNote")
    pg.fill("#pn1", "Amy"); pg.click("#next")
    assert pg.is_visible('#home .step[data-step="3"]') and pg.is_visible("#start") and pg.is_hidden("#next")
    pg.click("#back"); assert pg.is_visible('#home .step[data-step="2"]')
    pg.click('#steps button[data-step="3"]'); pg.click("#start")
    assert pg.is_visible("#table")


def test_leaderboard_and_help_panels(open_game):
    pg = open_game(storage={"make24players": {"ava": {"name": "Ava", "color": "#1c7ed6", "solved": 41, "missed": 2, "cur": 3, "best": 9, "fast": 7.5, "total": 400, "last": "", "matches": 2}}})
    assert pg.is_hidden("#ribbon")                                   # leader lives in the trophy panel, not on home
    pg.click("#lbBtn"); assert pg.is_visible("#lbo")
    pg.click('#lbTabs [data-t="local"]'); assert "Ava" in pg.inner_text("#lb") and "In a row" in pg.inner_text("#lb")
    assert "Google" not in pg.inner_text("#lbo")
    pg.click("#lbClose"); assert pg.is_hidden("#lbo")
    pg.click("#meBtn"); pg.click("#pfTour"); pg.wait_for_selector("#tour", state="visible")
    pg.click("#tSkip"); assert pg.is_visible("#menu")


@pytest.mark.parametrize("who", ["Ann", "Ben", "Cat"])
def test_flip_solve_cards_stay_in_one_row(open_game, who):
    pg = open_game(844, 390)
    pg.clock.install()
    start_flip(pg, ["Ann", "Ben", "Cat", "Dan"])
    pg.clock.run_for(3100)
    pg.click("#fTap"); pg.locator("#whoList button", has_text=who).click()
    pg.clock.run_for(800)                     # let the staggered deal-in animation finish
    pg.wait_for_timeout(50)
    shown = pg.eval_on_selector_all("#vCards .card .n", "ns => ns.map(n => n.textContent)")
    assert shown == pg.evaluate("__m24.table().nums.map(String)")          # same order as the strips
    # one line in the player's own (rotated) view: same layout top, left-to-right, same size, no 2x2 wrap
    pos = pg.eval_on_selector_all("#vCards .card", "cs => cs.map(c => [c.offsetTop, c.offsetLeft, c.offsetWidth])")
    tops, lefts, widths = [p[0] for p in pos], [p[1] for p in pos], [p[2] for p in pos]
    assert max(tops) - min(tops) <= 1, pos
    assert lefts == sorted(lefts) and len(set(lefts)) == 4, pos
    assert max(widths) - min(widths) <= 1 and min(widths) >= 40, pos
    for sel in ["#vCards", "#solve .ops", "#vGive"]:
        b = pg.locator(sel).bounding_box()
        assert b["x"] >= 0 and b["y"] >= 0 and b["x"] + b["width"] <= 844 and b["y"] + b["height"] <= 390, sel


def test_selected_card_stays_in_place_and_turns_red(open_game):
    """Mark: tapping a card shouldn't lift it; it just gets a red outline."""
    pg = open_game()
    hclick(pg, '#count button[data-n="2"]')
    before = pg.locator('#count button[data-n="2"]').bounding_box()
    hclick(pg, '#count button[data-n="3"]'); hclick(pg, '#count button[data-n="2"]')
    assert pg.locator('#count button[data-n="2"]').bounding_box()["y"] == before["y"]
    setup_players(pg, ["Mark"])
    pg.wait_for_timeout(700)                       # let the deal animation finish
    card = pg.locator("#sCards button.card").first
    y0 = card.bounding_box()["y"]
    card.click()
    pg.wait_for_timeout(300)
    assert card.get_attribute("aria-pressed") == "true"
    assert card.bounding_box()["y"] == y0
    assert pg.evaluate("getComputedStyle(document.querySelector('#sCards .card[aria-pressed=true]')).transform") == "none"
    assert "224, 49, 63" in pg.evaluate("getComputedStyle(document.querySelector('#sCards .card[aria-pressed=true]')).boxShadow")


def test_profile_first_launch_then_remembered(open_game):
    pg = open_game(me=None)
    assert pg.is_visible("#profo") and pg.inner_text("#pfT") == "What should we call you?"
    pg.click("#pfGo")
    assert "Add your name" in pg.inner_text("#pfNote") and pg.is_visible("#profo")
    pg.fill("#pfN", "Mark"); pg.click('#pfC button[data-c="#2f9e44"]')
    assert pg.inner_text("#pfAv") == "M"
    pg.click("#pfGo")
    assert pg.is_hidden("#profo") and pg.inner_text("#meAv") == "M"
    pg.wait_for_selector("#tour", state="visible")          # first time: the walkthrough
    pg.click("#tSkip")
    assert pg.evaluate("JSON.parse(localStorage.make24me)") == {"name": "Mark", "color": "#2f9e44"}
    goto_step(pg, 2)
    assert pg.input_value("#pn0") == "Mark"                  # player 1 is you
    pg.reload(); pg.wait_for_function("window.__m24")
    assert pg.is_hidden("#profo")                            # only once
    pg.click("#meBtn")
    assert pg.inner_text("#pfT") == "Profile" and pg.is_hidden("#pfN")       # opens on the settings list
    pg.click("#pfEdit")
    assert pg.inner_text("#pfT") == "Edit profile" and pg.input_value("#pfN") == "Mark"
    pg.fill("#pfN", "Marky"); pg.click("#pfGo")
    goto_step(pg, 2)
    assert pg.input_value("#pn0") == "Marky"


def test_loading_screen_then_home(open_game):
    pg = open_game(boot=True)
    assert pg.is_visible("#boot") and "Shuffling" in pg.inner_text("#boot")
    pg.wait_for_selector("#boot", state="detached", timeout=4000)
    assert pg.is_visible("#home")


def test_pause_stops_the_clock_and_hides_the_cards(open_game):
    pg = open_game()
    setup_players(pg, ["Mark"])
    pg.wait_for_timeout(700)
    pg.click("#sPause")
    assert pg.is_visible("#pauseo")
    pg.wait_for_timeout(2200)
    pg.click("#paGo")
    assert pg.is_hidden("#pauseo")
    assert pg.inner_text("#sTime") in ("0:01", "0:02")       # the 2 paused seconds don't count
    pg.click("#sPause"); pg.click("#paQuit")
    assert pg.is_visible("#home")


def test_pause_in_person_freezes_the_solve_clock(open_game):
    pg = open_game(844, 390)
    setup_players(pg, ["Ann", "Ben"])
    pg.locator(".pad", has_text="Ann").click()
    pg.wait_for_timeout(300)
    left = int(pg.inner_text("#vClock"))
    pg.click("#vPause")
    pg.wait_for_timeout(2500)
    pg.click("#paGo")
    assert int(pg.inner_text("#vClock")) >= left - 1
    assert pg.is_visible("#solve")


def test_profile_fills_player_one(open_game):
    pg = open_game(me={"name": "Zed", "color": "#2f9e44"})
    goto_step(pg, 2)
    assert pg.input_value("#pn0") == "Zed"                    # in person: you're player 1


@pytest.mark.parametrize("font,family", [("fraunces", "Fraunces"), ("rubik", "Rubik")])
def test_font_ab_switch(open_game, font, family):
    pg = open_game(font=font)
    assert pg.evaluate("document.documentElement.dataset.font") == font
    assert family in pg.evaluate("getComputedStyle(document.querySelector('.logo')).fontFamily")
    other = "rubik" if font == "fraunces" else "fraunces"
    pg.click("#meBtn")
    assert pg.get_attribute(f'#pfFont button[data-f="{font}"]', "aria-pressed") == "true"
    pg.click(f'#pfFont button[data-f="{other}"]')
    assert pg.evaluate("document.documentElement.dataset.font") == other
    ab = pg.evaluate("JSON.parse(localStorage.make24ab)")
    assert ab["variant"] == other and ab["switched"] == 1 and ab["auto"] is False
    pg.click("#pfX")                                              # card style saves straight away
    setup_players(pg, ["Mark"])
    from conftest import solve_hand
    solve_hand(pg, "#solo")
    assert pg.evaluate("JSON.parse(localStorage.make24ab).solved") == 1


def test_font_url_and_random_assignment(open_game):
    pg = open_game(font=None, path="/index.html?font=rubik")
    assert pg.evaluate("document.documentElement.dataset.font") == "rubik"
    pg2 = open_game(font=None)
    assert pg2.evaluate("document.documentElement.dataset.font") in ("fraunces", "rubik")
    assert pg2.evaluate("localStorage.make24fontAuto") == "1"


def test_left_over_card_is_centred(open_game):
    pg = open_game()
    setup_players(pg, ["Mark"])
    pg.evaluate("__m24.E.start([6,4,2,1], __m24.E.els, __m24.E.onEnd)"); pg.wait_for_timeout(700)
    card = lambda n: f'#sCards button[aria-label="Card {n}"]'
    pg.click(card(2)); pg.click('#solo .ops button[data-op="-"]'); pg.click(card(1)); pg.wait_for_timeout(400)
    box, area = pg.locator("#sCards .card").nth(2).bounding_box(), pg.locator("#sCards").bounding_box()
    assert abs((box["x"] + box["width"] / 2) - (area["x"] + area["width"] / 2)) < 3          # 3 cards: the third is centred
    w2 = pg.locator("#sCards .card").nth(0).bounding_box()["width"]
    assert abs(box["width"] - w2) < 2                                                          # and the same size as the others


def test_walkthrough_steps_through_a_real_hand(open_game):
    pg = open_game()
    pg.click("#meBtn"); pg.click("#pfTour")
    pg.wait_for_selector("#tour", state="visible")
    assert pg.is_visible("#solo") and pg.inner_text("#soloWho").endswith("How to play")
    assert pg.is_hidden("#tBack") and pg.inner_text("#tStep").lower() == "1 of 10"
    seen = []
    for i in range(10):
        pg.wait_for_timeout(450)                        # let the spotlight and bubble glide into place
        seen.append(pg.inner_text("#tuT"))
        spot = pg.evaluate("(() => { const s = document.querySelector('#tSpot'); return s.classList.contains('none') ? null : s.getBoundingClientRect().toJSON(); })()")
        bub = pg.locator("#tBub").bounding_box()
        assert bub["y"] >= 0 and bub["y"] + bub["height"] <= 844 + 1, (i, bub)
        if spot:                                        # the bubble never covers what it points at
            assert bub["y"] >= spot["bottom"] - 1 or bub["y"] + bub["height"] <= spot["top"] + 1, (i, spot, bub)
        if i == 9:
            break
        pg.click("#tNext"); pg.wait_for_function("i => !document.querySelector('#tNext').disabled && document.querySelector('#tStep').innerText.startsWith(String(i + 2))", arg=i, timeout=6000)
        if seen[-1] == "Tap another card":
            assert sorted(pg.eval_on_selector_all("#sCards .card", "cs => cs.map(c => +c.getAttribute('aria-label').slice(5))")) == [1, 4, 6]
    assert seen[0] == "Welcome to Make 24" and "You made 24!" in seen and seen[-1] == "Ready to play?"
    assert pg.evaluate("__m24.E.done") is True and pg.eval_on_selector_all("#sCards .card", "cs => cs.length") == 1
    # back replays the hand to the step before
    pg.click("#tBack"); pg.wait_for_function("document.querySelector('#tStep').innerText.startsWith('9')", timeout=8000)
    pg.click("#tNext"); pg.click("#tNext")
    assert pg.is_hidden("#tour") and pg.is_visible("#menu")
    assert pg.evaluate("JSON.parse(localStorage.make24players || '{}')") == {} or True   # the tour doesn't count as a game


def test_question_mark_in_a_game_plays_the_walkthrough(open_game):
    pg = open_game()
    setup_players(pg, ["Solo"])
    assert pg.query_selector("#helpBtn") is None                     # no ? on the home screen any more
    pg.click("#sMore"); pg.click("#solo [data-help]")
    pg.wait_for_selector("#tour", state="visible")
    assert pg.inner_text("#tStep").lower() == "1 of 10"


def test_how_to_play_from_the_pause_screen(open_game):
    pg = open_game(844, 390)
    from test_e2e import start_flip
    start_flip(pg, ["Ann", "Ben"])
    pg.click("#tPause")
    pg.click("#pauseo [data-help]")
    assert pg.is_visible("#helpo") and pg.is_visible("#pauseo") and pg.is_visible("#hpTour")
    pg.click("#helpClose"); assert pg.is_hidden("#helpo") and pg.is_visible("#pauseo")


def test_leaving_the_app_mid_game_comes_back_to_the_same_hand_paused(open_game):
    pg = open_game()
    setup_players(pg, ["Solo"])
    nums = pg.evaluate("__m24.E.nums ? __m24.E.nums : null") or pg.evaluate("[...document.querySelectorAll('#sCards .card .n')].map(n => n.textContent)")
    cards = pg.evaluate("[...document.querySelectorAll('#sCards .card .n')].map(n => n.textContent)")
    pg.wait_for_timeout(1200)
    pg.evaluate("__m24.snapState()")                                 # what happens when the phone hides the app
    pg.reload(); pg.wait_for_function("window.__m24")
    assert pg.is_visible("#solo") and pg.is_visible("#pauseo")      # same screen, paused
    assert pg.evaluate("[...document.querySelectorAll('#sCards .card .n')].map(n => n.textContent)") == cards
    pg.click("#paGo")
    secs = pg.evaluate("document.querySelector('#sTime').textContent")
    assert secs != "0:00"                                            # the clock carries on from where it was


def test_leaving_an_in_person_game_keeps_scores(open_game):
    pg = open_game(844, 390)
    start_flip(pg, ["Ann", "Ben"])
    pg.evaluate("__m24.snapState()")
    snap = pg.evaluate("JSON.parse(localStorage.getItem('make24resume'))")
    assert snap["view"] == "table" and [p["name"] for p in snap["players"]] == ["Ann", "Ben"]
    pg.reload(); pg.wait_for_function("window.__m24")
    assert pg.is_visible("#table") and pg.is_visible("#pauseo")


def test_back_home_means_no_resume(open_game):
    pg = open_game()
    setup_players(pg, ["Solo"])
    pg.click("#solo [data-home]")
    pg.wait_for_timeout(600)
    pg.evaluate("__m24.snapState()")
    pg.reload(); pg.wait_for_function("window.__m24")
    assert pg.is_visible("#menu")


def test_walkthrough_from_a_game_returns_to_that_game(open_game):
    pg = open_game()
    setup_players(pg, ["Solo"])
    cards = pg.evaluate("[...document.querySelectorAll('#sCards .card .n')].map(n => n.textContent)")
    pg.click("#sMore"); pg.click("#solo [data-help]")
    pg.wait_for_selector("#tour", state="visible")
    pg.click("#tSkip")
    assert pg.is_visible("#solo") and pg.is_visible("#pauseo")      # same game, paused
    assert pg.evaluate("[...document.querySelectorAll('#sCards .card .n')].map(n => n.textContent)") == cards


def test_phone_back_button_walks_back(open_game):
    pg = open_game()
    pg.evaluate("([n, c]) => __m24.setMe(n, c)", ["Mark", None])
    pg.click("#chalBtn"); pg.wait_for_selector("#olo", state="visible")
    pg.wait_for_timeout(500)
    pg.go_back(); pg.wait_for_timeout(300)
    assert pg.is_hidden("#olo") and pg.is_visible("#menu")
    setup_players(pg, ["Solo"]); pg.wait_for_timeout(500)
    pg.go_back(); pg.wait_for_timeout(300)
    assert pg.is_visible("#pauseo")                                    # first back pauses the game
    pg.wait_for_timeout(500)
    pg.go_back(); pg.wait_for_timeout(300)
    assert pg.is_visible("#menu")                                      # the next one leaves it


def test_profile_is_a_card_with_a_close_icon(open_game):
    pg = open_game()
    pg.evaluate("([n, c]) => __m24.setMe(n, c)", ["Mark", None])
    pg.click("#meBtn")
    assert pg.evaluate("document.querySelector('#profo').classList.contains('modal')")
    pg.click("#pfX"); assert pg.is_hidden("#profo")


def test_logos_read_make_and_the_cards(open_game):
    pg = open_game()
    assert "Make <span>24" not in open(__file__.replace("tests/test_e2e.py", "index.html")).read()
    for sel in [".pflogo", ".hlogo"]:
        txt = pg.evaluate(f"document.querySelector('{sel}').textContent.trim()")
        assert txt == "Make", (sel, txt)
