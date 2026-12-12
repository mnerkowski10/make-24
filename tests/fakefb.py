"""An in-memory stand-in for the bits of Firebase the game uses (anonymous sign-in + Firestore REST),
plugged into Playwright with context.route. Several browser contexts can share one FakeFB, so a test
can play a live race between two phones. It also enforces the important parts of firestore.rules."""
import json
import re
import threading
import urllib.parse

CORS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "authorization, content-type",
    "Access-Control-Allow-Methods": "GET, POST, PATCH, DELETE, OPTIONS",
}


def _err(status, code, msg=""):
    return status, {"error": {"code": status, "status": code, "message": msg or code}}


def _split_path(fp):
    parts, cur, tick = [], "", False
    for ch in fp:
        if ch == "`":
            tick = not tick
        elif ch == "." and not tick:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    parts.append(cur)
    return parts


def _get_in(fields, parts):
    cur = {"mapValue": {"fields": fields}}
    for p in parts:
        cur = (cur.get("mapValue") or {}).get("fields", {}).get(p)
        if cur is None:
            return None
    return cur


def _set_in(fields, parts, value):
    cur = fields
    for p in parts[:-1]:
        node = cur.get(p)
        if not node or "mapValue" not in node:
            node = cur[p] = {"mapValue": {"fields": {}}}
        node["mapValue"].setdefault("fields", {})
        cur = node["mapValue"]["fields"]
    if value is None:
        cur.pop(parts[-1], None)
    else:
        cur[parts[-1]] = value


def _plain(v):
    if v is None:
        return None
    if "integerValue" in v:
        return int(v["integerValue"])
    if "doubleValue" in v:
        return float(v["doubleValue"])
    if "stringValue" in v:
        return v["stringValue"]
    if "booleanValue" in v:
        return v["booleanValue"]
    if "arrayValue" in v:
        return [_plain(x) for x in v["arrayValue"].get("values", [])]
    if "mapValue" in v:
        return {k: _plain(x) for k, x in v["mapValue"].get("fields", {}).items()}
    return None


class FakeFB:
    def __init__(self):
        self.docs = {}       # "challenges/abc" -> {"fields": {...}, "ut": "..."}
        self.tokens = {}     # token -> uid
        self.n = 0
        self.lock = threading.Lock()
        self.calls = []
        self.down = False    # simulate no network

    # ---- helpers for tests ----
    def data(self, path):
        d = self.docs.get(path)
        return None if d is None else {k: _plain(v) for k, v in d["fields"].items()}

    def put(self, path, data):
        """Seed a document from plain Python data."""
        def enc(v):
            if isinstance(v, bool):
                return {"booleanValue": v}
            if isinstance(v, int):
                return {"integerValue": str(v)}
            if isinstance(v, float):
                return {"doubleValue": v}
            if isinstance(v, str):
                return {"stringValue": v}
            if isinstance(v, list):
                return {"arrayValue": {"values": [enc(x) for x in v]}}
            if isinstance(v, dict):
                return {"mapValue": {"fields": {k: enc(x) for k, x in v.items()}}}
            return {"nullValue": None}
        with self.lock:
            self.docs[path] = {"fields": {k: enc(v) for k, v in data.items()}, "ut": self._tick()}

    def _tick(self):
        self.n += 1
        return f"2026-12-10T12:00:00.{self.n:09d}Z"

    def _doc(self, path):
        d = self.docs[path]
        return {"name": "projects/make-24-fe0cf/databases/(default)/documents/" + path, "fields": d["fields"], "updateTime": d["ut"]}

    # ---- rules (the parts that matter for the game) ----
    def _allowed(self, uid, path, new, old):
        if uid is None:
            return False
        seg = path.split("/")
        if seg[0] == "daily" and len(seg) == 4:
            if old is not None or seg[3] != uid or not re.match(r"^\d{4}-\d{2}-\d{2}$", seg[1]):
                return False
            ms = _plain(new.get("ms"))
            name = _plain(new.get("name")) or ""
            return isinstance(ms, int) and 2000 <= ms <= 3600000 and 0 < len(name) <= 24 and set(new) <= {"name", "color", "ms", "solved", "at"}
        if seg[0] == "challenges" and len(seg) == 2:
            players = _plain(new.get("players")) or {}
            if len(players) > 4:
                return False
            if old is None:
                return _plain(new.get("host")) == uid and _plain(new.get("mode")) in ("live", "turns")
            oldp = _plain(old.get("players")) or {}
            return (_plain(new.get("host")) == _plain(old.get("host")) and _plain(new.get("mode")) == _plain(old.get("mode"))
                    and (uid in oldp or uid in players))
        if seg[0] == "challenges" and len(seg) == 4 and seg[2] == "results":
            return seg[3] == uid
        if seg[0] == "ab" and len(seg) == 2:
            return seg[1] == uid and _plain(new.get("variant")) in ("fraunces", "rubik")
        if seg[0] == "players" and len(seg) == 2:
            return seg[1] == uid and set(new) <= {"name", "color", "pushToken", "updatedAt", "code", "lb", "open", "seen", "chals"}
        if seg[0] == "codes" and len(seg) == 2:
            ok = re.match(r"^[A-Z]{3,4}-[A-Z0-9]{3}$", seg[1]) and _plain(new.get("uid")) == uid
            return bool(ok) and (old is None or _plain(old.get("uid")) == uid)
        if seg[0] == "links" and len(seg) == 2:
            a, b = _plain(new.get("a")), _plain(new.get("b"))
            if seg[1] != f"{a}_{b}" or not (a < b) or uid not in (a, b):
                return False
            if old is None:
                return _plain(new.get("from")) == uid and _plain(new.get("status")) == "pending"
            # only the person who was asked can accept; nothing else changes
            return (_plain(old.get("from")) != uid and _plain(new.get("status")) == "friends"
                    and all(_plain(new.get(k)) == _plain(old.get(k)) for k in ("a", "b", "from")))
        return False

    def _can_read(self, uid, path):
        seg = path.split("/")
        if seg[0] == "links":
            d = self.data(path) or {}
            return uid in (d.get("a"), d.get("b"))
        return True

    # ---- request handling ----
    def handle(self, route):
        req = route.request
        if req.method == "OPTIONS":
            return route.fulfill(status=204, headers=CORS, body="")
        if self.down:
            return route.abort()
        with self.lock:
            status, body = self._handle(req)
        self.calls.append((req.method, req.url.split("?")[0].split("/documents")[-1], status))
        route.fulfill(status=status, headers={**CORS, "Content-Type": "application/json"}, body=json.dumps(body))

    def _handle(self, req):
        u = urllib.parse.urlparse(req.url)
        q = urllib.parse.parse_qs(u.query)
        if "identitytoolkit" in u.netloc:
            body = json.loads(req.post_data or "{}")
            emails = self.__dict__.setdefault("emails", {})      # email -> (password, uid)
            op = u.path.rsplit("/", 1)[-1]
            if op == "accounts:update" and "email" in body:      # what Firebase really says now
                return 400, {"error": {"message": "OPERATION_NOT_ALLOWED : Please verify the new email before changing email."}}
            if op == "accounts:signUp" and body.get("idToken") and body.get("email"):   # save a guest: add email + password to the same uid
                uid = self.tokens.get(body.get("idToken"))
                if uid is None: return _err(400, "INVALID_ID_TOKEN")
                if body["email"] in emails: return 400, {"error": {"message": "EMAIL_EXISTS"}}
                if len(body.get("password", "")) < 6: return 400, {"error": {"message": "WEAK_PASSWORD : Password should be at least 6 characters"}}
                emails[body["email"]] = (body["password"], uid)
                tok = "tok-" + uid + "-e"; self.tokens[tok] = uid
                return 200, {"localId": uid, "email": body["email"], "idToken": tok, "refreshToken": "ref-" + uid, "expiresIn": "3600"}
            if op == "accounts:signInWithPassword":
                e = emails.get(body.get("email"))
                if not e or e[0] != body.get("password"): return 400, {"error": {"message": "INVALID_LOGIN_CREDENTIALS"}}
                uid = e[1]; tok = "tok-" + uid + "-s"; self.tokens[tok] = uid
                return 200, {"localId": uid, "email": body["email"], "idToken": tok, "refreshToken": "ref-" + uid, "expiresIn": "3600"}
            if op == "accounts:sendOobCode":
                self.__dict__.setdefault("resets", []).append(body.get("email"))
                return 200, {"email": body.get("email")}
            uid = f"{len(self.tokens) + 1}uid{self.n}"     # starts with a digit on purpose: field paths need backticks
            tok = "tok-" + uid
            self.tokens[tok] = uid
            return 200, {"localId": uid, "idToken": tok, "refreshToken": "ref-" + uid, "expiresIn": "3600"}
        if "securetoken" in u.netloc:
            form = urllib.parse.parse_qs(req.post_data or "")
            uid = form.get("refresh_token", [""])[0].replace("ref-", "", 1)
            tok = "tok-" + uid
            self.tokens[tok] = uid
            return 200, {"user_id": uid, "id_token": tok, "refresh_token": "ref-" + uid, "expires_in": "3600"}
        auth = (req.headers.get("authorization") or "").replace("Bearer ", "")
        uid = self.tokens.get(auth)
        if uid is None:
            return _err(401, "UNAUTHENTICATED")
        path = urllib.parse.unquote(u.path.split("/documents", 1)[1]).strip("/")
        if path in (":batchGet", ":runQuery"):
            body = json.loads(req.post_data or "{}")
            if path == ":batchGet":
                out = []
                for name in body.get("documents", []):
                    pth = name.split("/documents/", 1)[1]
                    if pth in self.docs and self._can_read(uid, pth):
                        out.append({"found": self._doc(pth)})
                    else:
                        out.append({"missing": name})
                return 200, out
            q2 = body["structuredQuery"]
            coll = q2["from"][0]["collectionId"]
            f = q2["where"]["fieldFilter"]
            fld, op, val = f["field"]["fieldPath"], f["op"], _plain(f["value"])
            if coll == "links" and not (op == "EQUAL" and fld in ("a", "b") and val == uid):
                return _err(403, "PERMISSION_DENIED")      # the rules only allow asking for your own links
            res = []
            for k in sorted(self.docs):
                ks = k.split("/")
                if len(ks) != 2 or ks[0] != coll:
                    continue
                v = (self.data(k) or {}).get(fld)
                if (op == "EQUAL" and v == val) or (op == "ARRAY_CONTAINS" and isinstance(v, list) and val in v):
                    res.append({"document": self._doc(k)})
            return 200, res or [{"readTime": "x"}]
        seg = path.split("/")
        if req.method == "DELETE":
            d = self.data(path)
            if d is None:
                return 200, {}
            if not (seg[0] == "links" and uid in (d.get("a"), d.get("b"))) and not (seg[0] == "challenges" and len(seg) == 2 and d.get("host") == uid):
                return _err(403, "PERMISSION_DENIED")
            del self.docs[path]
            return 200, {}
        if req.method == "POST" and path in (":batchGet", ""):
            pass
        if req.method == "GET":
            if len(seg) % 2 == 1:   # collection
                pre = path + "/"
                docs = [self._doc(k) for k in sorted(self.docs) if k.startswith(pre) and "/" not in k[len(pre):]]
                return 200, ({"documents": docs} if docs else {})
            if path not in self.docs:
                return _err(404, "NOT_FOUND")
            if not self._can_read(uid, path):
                return _err(403, "PERMISSION_DENIED")
            return 200, self._doc(path)
        body = json.loads(req.post_data or "{}")
        fields = body.get("fields", {})
        if req.method == "POST":
            path = path + "/" + q["documentId"][0]
            if path in self.docs:
                return _err(409, "ALREADY_EXISTS")
            if not self._allowed(uid, path, fields, None):
                return _err(403, "PERMISSION_DENIED")
            self.docs[path] = {"fields": fields, "ut": self._tick()}
            return 200, self._doc(path)
        if req.method == "PATCH":
            old = self.docs.get(path)
            if q.get("currentDocument.exists") == ["false"] and old is not None:
                return _err(409, "ALREADY_EXISTS")
            want = q.get("currentDocument.updateTime")
            if want and (old is None or old["ut"] != want[0]):
                return _err(400, "FAILED_PRECONDITION")
            mask = q.get("updateMask.fieldPaths")
            if mask:
                new = json.loads(json.dumps(old["fields"])) if old else {}
                for m in mask:
                    parts = _split_path(m)
                    _set_in(new, parts, _get_in(fields, parts))
            else:
                new = fields
            if not self._allowed(uid, path, new, old["fields"] if old else None):
                return _err(403, "PERMISSION_DENIED")
            self.docs[path] = {"fields": new, "ut": self._tick()}
            return 200, self._doc(path)
        return _err(400, "INVALID_ARGUMENT")

    def attach(self, ctx):
        for host in ("firestore.googleapis.com", "identitytoolkit.googleapis.com", "securetoken.googleapis.com"):
            ctx.route(f"**/{host}/**", self.handle)
