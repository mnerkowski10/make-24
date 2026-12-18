from test_online import make_chal, wait_panel
from fakefb import FakeFB
# someone who has never played joins by link: the waiting room explains the rules, and fits without scrolling
def test_first_timer_sees_how_to_play_in_waiting_room(open_game):
    fb = FakeFB(); a = open_game(fb=fb); cid = make_chal(a, "live", 3)
    b = open_game(360, 740, fb=fb, path=f"/index.html?c={cid}", me=None)
    b.wait_for_selector("#profo", state="visible"); b.fill("#pfN", "Cat"); b.click("#pfGo")
    wait_panel(b, "Playing as"); b.click("#cJoin"); wait_panel(b, "to start")
    assert b.locator(".howl").is_visible()
    b.screenshot(path="/tmp/howc.png")
    over = b.evaluate("(()=>{const s=document.querySelector('#olo .olsheet')||document.querySelector('#olo');return [...document.querySelectorAll('#olo *')].some(e=>{const r=e.getBoundingClientRect();return r.bottom>innerHeight+1&&r.height>0})})()")
    assert not over

def test_players_who_know_the_game_dont_see_it(open_game):
    fb = FakeFB(); a = open_game(fb=fb); cid = make_chal(a, "live", 3)
    b = open_game(fb=fb, path=f"/index.html?c={cid}", me={"name": "Ben", "color": "#1c7ed6"}, storage={"make24toured": 1})
    wait_panel(b, "invited you"); b.click("#cJoin"); wait_panel(b, "to start")
    assert "New to" not in b.locator("#olo").inner_text() and b.locator(".howl").inner_text() == "How to play"

def test_practice_walkthrough_returns_to_the_challenge(open_game):
    fb = FakeFB(); a = open_game(fb=fb); cid = make_chal(a, "live", 3)
    b = open_game(360, 740, fb=fb, path=f"/index.html?c={cid}", me=None)
    b.wait_for_selector("#profo", state="visible"); b.fill("#pfN", "Cat"); b.click("#pfGo")
    wait_panel(b, "Playing as"); b.click("#cJoin"); wait_panel(b, "to start")
    b.click(".howl")
    b.wait_for_selector("#tour", state="visible"); assert b.is_hidden("#olo")
    b.wait_for_timeout(300); b.screenshot(path="/tmp/howtour.png")
    b.click("#tSkip"); wait_panel(b, "to start")
    assert "New to" not in b.locator("#olo").inner_text() and b.locator(".howl").inner_text() == "How to play"

def test_invite_offers_practice_to_first_timers_and_fits(open_game):
    fb = FakeFB(); a = open_game(fb=fb); cid = make_chal(a, "turns", 5)
    b = open_game(360, 740, fb=fb, path=f"/index.html?c={cid}", me=None)
    b.wait_for_selector("#profo", state="visible"); b.fill("#pfN", "Cat"); b.click("#pfGo")
    wait_panel(b, "Playing as"); b.wait_for_timeout(200); b.screenshot(path="/tmp/invite1.png")
    assert b.locator(".howl").is_visible()
    over = b.evaluate("[...document.querySelectorAll('#olo *')].some(e=>{const r=e.getBoundingClientRect();return r.height>0&&r.bottom>innerHeight+1})")
    assert not over
    b.click(".howl"); b.wait_for_selector("#tour", state="visible"); b.click("#tSkip")
    wait_panel(b, "Playing as"); assert "New to" not in b.locator("#olo").inner_text() and b.locator(".howl").inner_text() == "How to play"
    b.click("#cJoin"); wait_panel(b, "Play my hands")
