# Android can drop alerts on its own; the app notices on launch, signs the phone up again, or says so in the profile
def test_lost_alerts_explained(open_game):
    pg = open_game(390, 844)
    pg.evaluate("Object.defineProperty(Notification,'permission',{get:()=>'default'});localStorage.setItem('make24push','on')")
    pg.evaluate("__m24.pushHeal()"); pg.wait_for_timeout(300)
    assert pg.evaluate("localStorage.getItem('make24pushLost')") == "1"
    pg.evaluate("__m24.openProfile(false)"); pg.wait_for_timeout(200)
    assert "turned these off" in pg.locator("#pfPushS").inner_text()

def test_resubscribes_when_dropped(open_game):
    pg = open_game(390, 844)
    pg.evaluate("""async()=>{window.__calls=[];Object.defineProperty(Notification,'permission',{get:()=>'granted'});localStorage.setItem('make24push','on');
      Object.defineProperty(navigator.serviceWorker,'ready',{value:Promise.resolve({pushManager:{getSubscription:async()=>null}})});
      __m24.PUSH.on=async()=>{__calls.push('on');localStorage.setItem('make24push','on');return 'on'}}""")
    pg.evaluate("__m24.pushHeal()"); pg.wait_for_timeout(500)
    assert pg.evaluate("__calls") == ["on"]
