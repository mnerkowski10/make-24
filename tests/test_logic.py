"""Unit tests for the game's maths: fractions, the solver, deals, the card engine and scoring."""
import itertools
import re
from fractions import Fraction

import pytest


@pytest.fixture(scope="module")
def page(browser, server):
    ctx = browser.new_context()
    ctx.route("**/fonts.googleapis.com/**", lambda r: r.abort())
    pg = ctx.new_page()
    pg.goto(server + "/index.html")
    pg.wait_for_function("window.__m24")
    yield pg
    ctx.close()


# ---------- independent reference solver (pure Python, exact fractions) ----------
def ref_solvable(nums):
    def rec(vals):
        if len(vals) == 1:
            return vals[0] == 24
        for i, j in itertools.permutations(range(len(vals)), 2):
            a, b = vals[i], vals[j]
            rest = [v for k, v in enumerate(vals) if k not in (i, j)]
            outs = [a + b, a - b, a * b] + ([a / b] if b != 0 else [])
            outs = [o for o in outs if o.denominator == 1 and o >= 0]   # whole numbers only
            if any(rec(rest + [o]) for o in outs):
                return True
        return False
    return rec([Fraction(n) for n in nums])


def eval_expr(expr):
    py = expr.replace("×", "*").replace("÷", "/").replace("−", "-")
    py = re.sub(r"(\d+)", r"Fraction(\1)", py)
    return eval(py, {"Fraction": Fraction})


# ---------- fractions ----------
def test_fraction_normalises(page):
    assert page.evaluate("__m24.F(6,-8)") == [-3, 4]
    assert page.evaluate("__m24.F(0,5)") == [0, 1]
    assert page.evaluate("__m24.F(-4,-2)") == [2, 1]


@pytest.mark.parametrize("a,b,op,want", [
    ([1, 2], [1, 3], "+", [5, 6]), ([1, 2], [1, 3], "-", [1, 6]),
    ([2, 3], [3, 4], "*", [1, 2]), ([2, 3], [4, 9], "/", [3, 2]),
    ([8, 1], [3, 1], "/", [8, 3]), ([3, 1], [8, 3], "-", [1, 3]),
])
def test_fraction_ops(page, a, b, op, want):
    assert page.evaluate(f"__m24.calc({a},{b},'{op}')") == want


def test_divide_by_zero_is_refused(page):
    assert page.evaluate("__m24.calc([5,1],[0,1],'/')") is None


def test_format(page):
    assert page.evaluate("__m24.fs([24,1])") == "24"
    assert page.evaluate("__m24.fs([-1,3])") == "-1/3"


# ---------- solver ----------
@pytest.mark.parametrize("nums,ok", [
    ([1, 2, 3, 4], True), ([4, 4, 10, 10], True), ([6, 6, 6, 6], True), ([12, 12, 12, 3], True),
    # these only work with fractions, so they are not dealt any more
    ([3, 3, 8, 8], False), ([1, 5, 5, 5], False), ([1, 3, 4, 6], False),
    ([1, 1, 1, 1], False), ([1, 1, 1, 2], False), ([13, 13, 13, 13], False),
])
def test_known_hands(page, nums, ok):
    sols = page.evaluate("n => __m24.solve(n.map(x => __m24.F(x)), 1)", nums)
    assert bool(sols) == ok
    if ok:
        assert eval_expr(sols[0]["expr"]) == 24


def test_solver_exhaustive(page):
    """All 1,820 hands from 1–13: our solver and an independent brute force must agree."""
    hands = [list(h) for h in itertools.combinations_with_replacement(range(1, 14), 4)]
    got = page.evaluate("hs => hs.map(h => { const s = __m24.solve(h.map(x => __m24.F(x)), 1); return s.length ? s[0].expr : null })", hands)
    mismatches = []
    for h, expr in zip(hands, got):
        if (expr is not None) != ref_solvable(h):
            mismatches.append(h)
        if expr is not None:
            assert eval_expr(expr) == 24, (h, expr)
            assert sorted(int(x) for x in re.findall(r"\d+", expr)) == sorted(h), (h, expr)
    assert not mismatches, mismatches[:10]
    assert len(hands) == 1820


def test_solution_steps_replay_to_24(page):
    ok = page.evaluate("""() => {
      const M = __m24;
      for (const h of [[1,2,3,4],[6,6,6,6],[12,12,12,3],[4,4,10,10]]) {
        let cards = h.map(x => M.F(x));
        while (cards.length > 1) {
          const st = M.solve(cards, 1)[0].steps[0];
          const ia = cards.findIndex(f => f[0]===st.a.f[0] && f[1]===st.a.f[1]);
          const ib = cards.findIndex((f,k) => k!==ia && f[0]===st.b.f[0] && f[1]===st.b.f[1]);
          const r = M.calc(cards[ia], cards[ib], st.op);
          if (r[1] !== 1 || r[0] < 0) return 'not whole: ' + h;
          cards = cards.filter((_,k) => k!==ia && k!==ib).concat([r]);
        }
        if (!M.is24(cards[0])) return h;
      }
      return true;
    }""")
    assert ok is True


# ---------- deals ----------
@pytest.mark.parametrize("level,maxn", [("easy", 9), ("medium", 13), ("hard", 13)])
def test_deals_follow_level_rules(page, level, maxn):
    res = page.evaluate("""lv => {
      const out = [];
      for (let i = 0; i < 150; i++) {
        const n = __m24.deal(lv);
        out.push({n, sols: __m24.solve(n.map(x => __m24.F(x)), 50).length});
      }
      return out;
    }""", level)
    for r in res:
        assert len(r["n"]) == 4 and all(1 <= x <= maxn for x in r["n"]), r
        assert r["sols"] >= 1, r
        if level == "easy":
            assert r["sols"] >= 8, r
        if level == "medium":
            assert r["sols"] >= 2, r
        if level == "hard":
            assert r["sols"] <= 3, r


def test_every_shown_answer_uses_whole_numbers(page):
    bad = page.evaluate("""() => {
      const M = __m24, out = [];
      for (const lv of ['easy', 'medium', 'hard']) for (let i = 0; i < 60; i++) {
        const n = M.deal(lv);
        for (const sol of M.solve(n.map(x => M.F(x)), 20))
          for (const st of sol.steps) { const r = M.calc(st.a.f, st.b.f, st.op); if (r[1] !== 1 || r[0] < 0) out.push([n, sol.expr]); }
      }
      return out;
    }""")
    assert bad == []


def test_deals_are_varied(page):
    hands = page.evaluate("() => Array.from({length: 60}, () => __m24.deal('medium').slice().sort((a,b)=>a-b).join(','))")
    assert len(set(hands)) > 30


# ---------- card engine ----------
def _engine(page, nums):
    page.evaluate("""n => {
      const box = document.createElement('div'); box.id = 'tbox';
      box.innerHTML = '<div id="tc"></div><p id="tm"></p><div id="tt"></div><button data-undo></button>' +
        ['+','-','*','/'].map(o => `<button data-op="${o}"></button>`).join('');
      document.getElementById('tbox')?.remove(); document.body.append(box);
      window.__ended = 0;
      __m24.E.start(n, {root: box, cards: box.querySelector('#tc'), msg: box.querySelector('#tm'), trail: box.querySelector('#tt')}, () => window.__ended++);
    }""", nums)


def test_engine_full_solve_and_undo(page):
    _engine(page, [1, 2, 3, 4])
    E = "__m24.E"
    page.evaluate(f"{E}.pick(0); {E}.setOp('+'); {E}.pick(1)")          # 1 + 2
    assert page.evaluate(f"{E}.cards.map(__m24.fs)") == ["3", "3", "4"]
    page.evaluate(f"{E}.undo()")
    assert page.evaluate(f"{E}.cards.map(__m24.fs)") == ["1", "2", "3", "4"]
    page.evaluate(f"{E}.pick(0); {E}.setOp('+'); {E}.pick(1)")          # 3,3,4
    page.evaluate(f"{E}.setOp('+'); {E}.pick(1)")                        # 6,4
    page.evaluate(f"{E}.setOp('*'); {E}.pick(1)")                        # 24
    assert page.evaluate(f"{E}.done") is True
    assert page.evaluate("window.__ended") == 1
    assert "win" in page.inner_html("#tc")


def test_engine_blocks_fractions_and_negatives(page):
    _engine(page, [8, 3, 2, 1])
    E = "__m24.E"
    page.evaluate(f"{E}.pick(0); {E}.setOp('/'); {E}.pick(1)")          # 8 / 3
    assert "doesn’t come out even" in page.inner_text("#tm")
    assert len(page.evaluate(f"{E}.cards")) == 4
    page.evaluate(f"{E}.pick(1); {E}.setOp('-'); {E}.pick(0)")          # 3 - 8
    assert "below zero" in page.inner_text("#tm")
    assert len(page.evaluate(f"{E}.cards")) == 4
    page.evaluate(f"{E}.setOp('/'); {E}.pick(3)")                        # 3 / 1 is fine
    assert page.evaluate(f"{E}.cards.map(__m24.fs)") == ["8", "3", "2"]


def test_engine_wrong_final_and_guards(page):
    _engine(page, [1, 2, 3, 4])
    E = "__m24.E"
    page.evaluate(f"{E}.setOp('+')")
    assert "Pick a card first" in page.inner_text("#tm")
    page.evaluate(f"{E}.pick(0); {E}.pick(0)")                           # select then deselect
    assert page.evaluate(f"{E}.sel") is None
    page.evaluate(f"{E}.pick(0); {E}.setOp('+'); {E}.pick(1)")          # 1+2 -> 3,3,4 (new 3 stays selected)
    assert page.evaluate(f"{E}.sel") == 0
    page.evaluate(f"{E}.setOp('+'); {E}.pick(1)")                        # 3+3 -> 6,4
    page.evaluate(f"{E}.setOp('+'); {E}.pick(1)")                        # 6+4 -> 10
    assert page.evaluate(f"{E}.done") is False
    assert "isn’t 24" in page.inner_text("#tm")
    page.evaluate(f"{E}.undo()")
    assert len(page.evaluate(f"{E}.cards")) == 2


def test_engine_divide_by_zero(page):
    _engine(page, [2, 2, 5, 7])
    E = "__m24.E"
    page.evaluate(f"{E}.pick(0); {E}.setOp('-'); {E}.pick(1)")          # 0,5,7
    page.evaluate(f"{E}.pick(1); {E}.setOp('/'); {E}.pick(0)")          # 5 / 0
    assert "divide by zero" in page.inner_text("#tm")
    assert len(page.evaluate(f"{E}.cards")) == 3


def test_engine_hint_is_a_working_step(page):
    _engine(page, [4, 4, 10, 10])
    h = page.evaluate("__m24.E.hint()")
    assert h and re.match(r"^\d+ [+−×÷] \d+$", h)


# ---------- scoring ----------
def test_record_streaks_and_log(page):
    page.evaluate("localStorage.clear()")
    rows = page.evaluate("""() => {
      const p = {name: 'Unit Tester', color: '#1c7ed6'}, M = __m24;
      M.record(p, 'solved', 12300, [1,2,3,4], 'Solo', 'easy');
      M.record(p, 'solved', 8000, [1,2,3,4], 'Solo', 'easy');
      const a = {...M.stat(p)};
      M.record(p, 'missed', 60000, [1,5,5,5], 'Table', 'hard');
      const b = {...M.stat(p)};
      M.record(p, 'solved', 5000, [4,4,10,10], 'Solo', 'medium');
      M.record(p, 'skipped', 2000, [2,3,4,5], 'Solo', 'medium');
      const c = {...M.stat(p)};
      return {a, b, c, log: M.getLog().filter(r => r[4] === 'Unit Tester')};
    }""")
    a, b, c, log = rows["a"], rows["b"], rows["c"], rows["log"]
    assert (a["solved"], a["cur"], a["best"], a["fast"], a["total"]) == (2, 2, 2, 8, 20.3)
    assert (b["missed"], b["cur"], b["best"]) == (1, 0, 2)
    assert (c["solved"], c["cur"], c["best"], c["fast"]) == (3, 0, 2, 5)
    assert [r[5] for r in log] == ["solved", "solved", "missed", "solved", "skipped"]
    assert all(len(r) == 8 for r in log)
    assert log[0][1:5] == ["Solo", "Easy", "1 2 3 4", "Unit Tester"] and log[0][6] == 12.3
    assert log[2][6] == "" and log[4][6] == ""
    assert eval_expr(log[0][7]) == 24


def test_names_are_case_insensitive(page):
    same = page.evaluate("""() => { const M = __m24;
      M.stat({name: 'Ava', color: '#e0313f'}).solved = 7;
      return M.stat({name: '  ava ', color: '#e0313f'}).solved; }""")
    assert same == 7


# ---------- 6 / 9 marking ----------
@pytest.mark.parametrize("text,marked", [
    ("6", True), ("9", True), ("16", True), ("19", True), ("18", True), ("1/6", True), ("66", True), ("96", False),
    ("8", False), ("1", False), ("11", False), ("69", False), ("88", False), ("10", False), ("61", True), ("100", False),
    ("2", False), ("7", False), ("12", False), ("24", False), ("13", False),
])
def test_upside_down_numbers_are_marked(page, text, marked):
    """Numbers that read as a different number upside down get the playing-card underline."""
    assert page.evaluate("t => __m24.confusable(t)", text) is marked
