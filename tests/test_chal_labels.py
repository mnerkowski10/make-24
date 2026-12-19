# the challenge list says Won / Lost / Tie whenever someone finished ahead, and "Ended" only when nobody scored
def tag(pg, d, res=None):
    return pg.evaluate("([d,r])=>__m24.chSummary('x',d,r).tag", [d, res or {}])
def base(mode, uid):
    return {"mode": mode, "n": 3, "bestOf": 3, "host": uid, "hostName": "Mark", "status": "done", "created": 1,
            "players": {uid: {"name": "Mark", "color": "#1c7ed6", "at": 1}, "other1": {"name": "Ben", "color": "#e8590c", "at": 2}}}
def test_labels(open_game):
    pg = open_game(390, 844); pg.wait_for_timeout(500)
    uid = pg.evaluate("__m24.FB.uid()") or "me"
    if not pg.evaluate("__m24.FB.uid()"): pg.evaluate("()=>{__m24.FB.uid=()=>'me'}")
    live = base("live", uid); live["scores"] = {uid: 2, "other1": 1}
    assert tag(pg, live) == "Won"
    live["scores"] = {uid: 0, "other1": 2}; assert tag(pg, live) == "Lost"
    live["scores"] = {}; assert tag(pg, live) == "Ended"           # ended before anyone scored
    t = base("turns", uid)
    assert tag(pg, t, {uid: {"times": [4000, 5000, 6000], "done": True}, "other1": {"times": [5000, 9000, 7000], "done": True}}) == "Won"
    assert tag(pg, t, {uid: {"times": [4000, 5000, 6000], "done": True}}) == "Won"   # friend joined but never played
