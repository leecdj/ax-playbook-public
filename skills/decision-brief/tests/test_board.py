"""결정판 도구(scripts/board/) 시험. 가짜 고객 폴더와 가짜 결정판 HTML 로 돈다. 표준 라이브러리만.
node 가 없으면 결정판 시험을, 크롬이 없으면 그림 찍기 시험을 건너뛴다.

  python3 -m unittest skills/decision-brief/tests/test_board.py
"""
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
BOARD_DIR = os.path.join(SKILL, "scripts", "board")
BOARD = os.path.join(BOARD_DIR, "board.py")
NAV = os.path.join(BOARD_DIR, "nav.py")
SHOT = os.path.join(BOARD_DIR, "shot.mjs")
MOCK = os.path.join(BOARD_DIR, "mock.py")
EXAMPLE = os.path.join(SKILL, "templates", "spec.example.json")
VISUAL = os.path.join(SKILL, "templates", "spec.visual.example.json")
sys.path.insert(0, BOARD_DIR)
import board as B  # noqa: E402
import mock as M  # noqa: E402

NODE = shutil.which("node")
CHROME = next((p for p in [os.environ.get("CHROME"), "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]
               if p and os.path.exists(p)), None) or shutil.which("google-chrome") or shutil.which("chromium")

DECISIONS = """# 결정 기록 — 가짜정밀

## 정한 것

| 날짜 | 무엇 | 근거 |
|---|---|---|
| <월-일> | <무엇을 정했나> | <누구 말> |

## 고객에게 여쭐 것

- <질문>
"""
PNG_1PX = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")


def spec_with(ids_questions, path):
    """가짜 스펙: [(id, 질문)] → 선택지 A(추천) · B."""
    ds = [{"id": i, "question": q, "why": "가짜 이유", "options": [
        {"key": "A", "label": "예시 가", "summary": "가", "recommended": True, "reason": "가짜"},
        {"key": "B", "label": "예시 나", "summary": "나", "risk": "가짜 위험"}],
        "after": ["가짜 다음 일"], "ask_hint": "예시 질문"} for i, q in ids_questions]
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"title": "가짜", "decisions": ds}, f, ensure_ascii=False)
    return path


@unittest.skipUnless(NODE, "node 가 없어 결정판 시험은 건너뜀")
class BoardFlow(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.mkdtemp(prefix="board-test-")
        os.makedirs(os.path.join(self.t, "docs"))
        with open(os.path.join(self.t, "docs", "decisions.md"), "w", encoding="utf-8") as f:
            f.write(DECISIONS)
        self.run_ok("init", "--title", "가짜정밀 결정판")

    def tearDown(self):
        shutil.rmtree(self.t, ignore_errors=True)

    def run_b(self, *args):
        return subprocess.run([sys.executable, BOARD, args[0], "--root", self.t, *args[1:]], capture_output=True, text=True)

    def run_ok(self, *args):
        r = self.run_b(*args)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        return r

    @property
    def h(self):
        return B.read(os.path.join(self.t, "artifact", "decision-board.html"))

    @property
    def log(self):
        return B.read(os.path.join(self.t, "docs", "decisions.md"))

    def spec(self, pairs, name="s.json"):
        return spec_with(pairs, os.path.join(self.t, name))

    def assert_clean(self):
        bad, _ = B.check_board(self.h)
        self.assertEqual(bad, [])

    # ── 만들기 ──
    def test_init_makes_board_and_config(self):
        self.assertTrue(os.path.isfile(os.path.join(self.t, ".claude", "decision-board.json")))
        h = self.h
        for p in B.PANELS:
            self.assertIn('id="p-%s"' % p, h)
        self.assertIn("var NOW = []", h)
        self.assertIn('<style data-brief="v2">', h)
        self.assertIn('<script data-board="v1">', h)
        self.assert_clean()
        r = self.run_b("init")
        self.assertEqual(r.returncode, 1, "이미 있으면 --force 없이는 멈춘다")

    def test_no_outside_resources(self):
        self.run_ok("add", EXAMPLE, "--group", "예시")
        self.assertIsNone(re.search(r"(src|href)=\"https?://", self.h))
        self.assertNotRegex(self.h, r"<script[^>]+src=")

    def test_inline_scripts_parse(self):
        self.run_ok("add", EXAMPLE, "--group", "예시")
        for k, js in enumerate(re.findall(r"<script[^>]*>(.*?)</script>", self.h, re.S)):
            p = os.path.join(self.t, "s%d.js" % k)
            with open(p, "w", encoding="utf-8") as f:
                f.write(js)
            r = subprocess.run([NODE, "--check", p], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)

    # ── 붙이기 ──
    def test_add_group_now_and_later(self):
        self.run_ok("add", self.spec([("D1", "가짜 질문 하나"), ("D2", "가짜 질문 둘")]), "--group", "첫 화면", "--note", "목적에서 나옴")
        self.run_ok("add", self.spec([("D3", "가짜 질문 셋")], "l.json"), "--group", "계약서를 본 뒤", "--later")
        h = self.h
        self.assertEqual(B.card_ids(h, "now"), ["D1", "D2"])
        self.assertEqual(B.card_ids(h, "later"), ["D3"])
        self.assertIn('var NOW = ["D1", "D2"]', h)
        self.assertIn('id="b-now">2<', h)
        self.assertIn('id="b-later">1<', h)
        self.assertIn('data-ids="D1,D2"', h, "지금 묶음 둘 이상이면 전부 추천대로 단추")
        self.assertEqual([d["id"] for d in B.get_ds(h)], ["D1", "D2", "D3"])
        self.assert_clean()

    def test_add_same_group_appends_and_redraw_does_not_duplicate(self):
        s = self.spec([("D1", "가짜 질문 하나"), ("D2", "가짜 질문 둘")])
        self.run_ok("add", s, "--group", "첫 화면", "--ids", "D1")
        self.run_ok("add", s, "--group", "첫 화면", "--ids", "D2")
        h = self.h
        self.assertEqual(h.count('<h2 class="gh">첫 화면</h2>'), 1)
        self.assertIn('data-ids="D1,D2"', h)
        self.run_ok("add", self.spec([("D1", "고친 질문 하나")], "fix.json"))
        h = self.h
        self.assertEqual(B.card_ids(h), ["D1", "D2"], "이미 있는 카드는 그 자리에서 다시 그린다")
        self.assertIn("고친 질문 하나", h)
        self.assertNotIn("가짜 질문 하나", h)
        self.assert_clean()

    def test_add_unknown_id_stops(self):
        r = self.run_b("add", self.spec([("D1", "가")]), "--ids", "D9")
        self.assertEqual(r.returncode, 1)

    def test_multi_groups_json(self):
        s = self.spec([("D1", "가"), ("D2", "나"), ("D3", "다")])
        self.run_ok("add", s, "--groups", json.dumps([["묶음 하나", ["D1", "D2"], "설명", "now"], ["나중 묶음", ["D3"], "풀리면", "later"]], ensure_ascii=False))
        self.assertEqual(B.card_ids(self.h, "later"), ["D3"])

    # ── 닫기 ──
    def test_close_moves_card_and_logs(self):
        self.run_ok("add", self.spec([("D1", "가"), ("D2", "나")]), "--group", "첫 화면")
        self.run_ok("close", "D1", "--pick", "B", "--note", "가짜 덧말", "--date", "11-13")
        h = self.h
        self.assertEqual(B.card_ids(h, "now"), ["D2"])
        self.assertIn("<summary>끝난 결정 1개 펼치기</summary>", h)
        past = h[slice(*B.past_span(h))]
        self.assertIn('<section class="d" id="D1">', past)
        self.assertNotIn('class="ask" data-d="D1"', past, "끝난 결정에는 질문 칸이 없다")
        self.assertNotIn('data-ids="D1', h, "단추에서도 빠진다")
        self.assertIn("| 11-13 | 결정판 D1 → B: 예시 나. 가짜 덧말 | 결정판(사용자가 고름) |", self.log)
        self.assertNotIn("<월-일>", self.log, "틀의 꺾쇠 줄은 첫 기록으로 바뀐다")
        self.run_ok("close", "D2", "--pick", "A", "--date", "11-14")
        log = self.log
        self.assertLess(log.index("결정판 D1"), log.index("결정판 D2"), "표 끝에 이어 붙는다")
        self.assertLess(log.index("결정판 D2"), log.index("## 고객에게 여쭐 것"))
        h = self.h
        self.assertNotIn('<h2 class="gh">첫 화면</h2>', h, "빈 묶음 머리는 지운다")
        self.assertIn("<summary>끝난 결정 2개 펼치기</summary>", h)
        self.assert_clean()

    def test_close_bad_pick_leaves_board(self):
        self.run_ok("add", self.spec([("D1", "가")]), "--group", "첫 화면")
        before = self.h
        r = self.run_b("close", "D1", "--pick", "Z")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(self.h, before)

    def test_close_needs_record_or_no_log(self):
        self.run_ok("add", self.spec([("D1", "가"), ("D2", "나")]), "--group", "g")
        self.assertEqual(self.run_b("close", "D1").returncode, 1)
        self.run_ok("close", "D1", "--no-log")
        self.assertIn("<월-일>", self.log)
        self.run_ok("close", "D2", "--line", "| 11-13 | 결정판 D2 → A: 손으로 쓴 줄 | 회의 |")
        self.assertIn("손으로 쓴 줄", self.log)

    def test_close_later_card(self):
        self.run_ok("add", self.spec([("D1", "가")]), "--group", "기다림", "--later")
        self.run_ok("close", "D1", "--pick", "A")
        self.assertIn('id="b-later">0<', self.h)
        self.assert_clean()

    def test_log_before_and_missing_heading(self):
        with open(os.path.join(self.t, ".claude", "decision-board.json"), "w", encoding="utf-8") as f:
            json.dump({"log_before": r"^## 고객에게 여쭐 것"}, f)
        self.run_ok("add", self.spec([("D1", "가"), ("D2", "나")]), "--group", "g")
        self.run_ok("close", "D1", "--pick", "A", "--date", "01-02")
        self.assertIn("| 01-02 | 결정판 D1 → A: 예시 가 | 결정판(사용자가 고름) |\n## 고객에게 여쭐 것", self.log)
        other = os.path.join(self.t, "docs", "빈기록.md")
        self.run_ok("close", "D2", "--pick", "B", "--log", other)
        self.assertIn("## 정한 것", B.read(other))

    # ── 옮기기 · 다시 놓기 · 용어 ──
    def test_move_now_later(self):
        self.run_ok("add", self.spec([("D1", "가"), ("D2", "나")]), "--group", "g")
        self.run_ok("move", "D2", "--to", "later", "--group", "확인 뒤", "--note", "무엇이 풀리면")
        self.assertEqual((B.card_ids(self.h, "now"), B.card_ids(self.h, "later")), (["D1"], ["D2"]))
        self.run_ok("move", "D2", "--to", "now", "--group", "g")
        self.assertEqual(B.card_ids(self.h, "now"), ["D1", "D2"])
        self.assertNotIn("확인 뒤", self.h)
        self.assert_clean()

    def test_regroup_with_picture(self):
        self.run_ok("add", self.spec([("D1", "가"), ("D2", "나"), ("D3", "다")]), "--group", "섞임")
        with open(os.path.join(self.t, "목적.png"), "wb") as f:
            f.write(PNG_1PX)
        g = [["목적: 흩어진 일을 한눈에", ["D3"], "원칙에서 나옴", "목적.png", "목적 그림"], ["화면", ["D1", "D2"], "", None, ""]]
        self.run_ok("regroup", json.dumps(g, ensure_ascii=False))
        h = self.h
        self.assertEqual(B.card_ids(h, "now"), ["D3", "D1", "D2"], "위에서 아래로: 목적 묶음이 먼저")
        self.assertIn('<figure class="pic pic-main"><img src="data:image/png;base64,', h)
        self.assertNotIn("섞임", h)
        r = self.run_b("regroup", json.dumps([["빠짐", ["D1"], ""]]))
        self.assertEqual(r.returncode, 1, "지금 판의 카드가 다 들어가야 한다")
        self.assert_clean()

    def test_term_add_and_replace(self):
        self.run_ok("term", "단계", "공사가 어디까지 왔나", "표의 셋째 칸")
        self.run_ok("term", "단계", "고친 뜻")
        self.run_ok("term", "API", "프로그램끼리 말하는 길", "--section", "AI · 기술")
        h = self.h
        self.assertEqual(h.count("<dt>단계</dt>"), 1)
        self.assertIn("고친 뜻", h)
        self.assertIn("<h3>AI · 기술</h3>", h)

    # ── 점검 ──
    def test_check_catches_broken_board(self):
        self.run_ok("add", self.spec([("D1", "가")]), "--group", "g")
        p = os.path.join(self.t, "artifact", "decision-board.html")
        h = self.h
        B.write(p, h.replace('var NOW = ["D1"]', 'var NOW = ["D9"]'))
        self.assertEqual(self.run_b("check").returncode, 1)
        s, e = B.card_span(h, "D1")
        B.write(p, h[:e] + h[s:e] + h[e:])
        r = self.run_b("check")
        self.assertEqual(r.returncode, 1)
        self.assertIn("두 번", r.stdout)

    def test_list_prints_ids_only(self):
        self.run_ok("add", self.spec([("D1", "비밀스러운 질문")]), "--group", "g")
        r = self.run_ok("list")
        self.assertIn("지금: D1", r.stdout)
        self.assertNotIn("비밀스러운", r.stdout + self.run_ok("check").stdout, "결정 글은 찍지 않는다")


@unittest.skipUnless(NODE, "node 가 없어 건너뜀")
class Nav(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.mkdtemp(prefix="nav-test-")
        os.makedirs(os.path.join(self.t, "artifact"))
        os.makedirs(os.path.join(self.t, ".claude"))
        self.page = os.path.join(self.t, "artifact", "학습.html")
        self.src = "<title>예시</title>\n<p>본문</p>\n"
        B.write(self.page, self.src)
        B.write(os.path.join(self.t, "artifact", "화면.html"), "<p>손대지 않음</p>")
        B.write(os.path.join(self.t, "artifact", "pages.json"), json.dumps({
            "folder": "가짜정밀 폴더", "never": ["화면.html"], "pages": [
                {"key": "decision", "title": "결정판", "url": "https://claude.ai/artifact/AAAA1111", "group": "고를 것", "file": "", "strip": False},
                {"key": "learn", "title": "학습", "url": "https://claude.ai/artifact/BBBB2222", "group": "배울 것", "file": "artifact/학습.html", "strip": True},
                {"key": "screen", "title": "화면", "url": "https://claude.ai/artifact/CCCC3333", "group": "배울 것", "file": "artifact/화면.html", "strip": True}]},
            ensure_ascii=False))

    def tearDown(self):
        shutil.rmtree(self.t, ignore_errors=True)

    def nav(self, *a):
        return subprocess.run([sys.executable, NAV, "--root", self.t, *a], capture_output=True, text=True)

    def test_apply_idempotent_check_remove(self):
        r = self.nav(self.page, "--key", "learn")
        self.assertIn("끼움", r.stdout)
        t = B.read(self.page)
        self.assertEqual(t.count("<!-- ax-folder:start -->"), 1)
        self.assertIn("← 결정판", t)
        self.assertIn("https://claude.ai/artifact/AAAA1111", t)
        self.assertIn("그대로", self.nav(self.page, "--key", "learn").stdout)
        self.assertEqual(self.nav(self.page, "--key", "learn", "--check").returncode, 0)
        self.assertIn("뺌", self.nav(self.page, "--remove").stdout)
        self.assertEqual(B.read(self.page), self.src, "빼면 끼우기 전 글자로")

    def test_all_respects_never_and_protected(self):
        r = self.nav("--all")
        self.assertIn("손대지 않는 파일", r.stdout)
        self.assertEqual(r.returncode, 1)
        self.assertEqual(B.read(os.path.join(self.t, "artifact", "화면.html")), "<p>손대지 않음</p>")
        self.assertIn("<!-- ax-folder:start -->", B.read(self.page), "목록의 다른 페이지에는 끼운다")
        B.write(self.page, self.src)
        B.write(os.path.join(self.t, ".claude", "protected-paths.txt"), os.path.join(self.t, "artifact") + "\n")
        r = self.nav(self.page, "--key", "learn")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(B.read(self.page), self.src)


class Mock(unittest.TestCase):
    def test_example_and_check(self):
        with tempfile.TemporaryDirectory() as t:
            r = subprocess.run([sys.executable, MOCK, t], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            names = sorted(os.listdir(t))
            self.assertEqual(names, ["d001_a.html", "d001_b.html", "d001_now.html"])
            for n in names:
                text = B.read(os.path.join(t, n))
                self.assertIn('class="mock"', text)
                self.assertNotRegex(text, r"https?://")
                self.assertRegex(text, r"90(1[1-9])", "가짜 공사 번호 9011~9019")
            terms = os.path.join(t, "금지어.txt")
            B.write(terms, "# 머리\n가상발전\n")
            self.assertEqual(M.check(t, terms) and 1, 1, "금지어가 있으면 잡는다")
            B.write(terms, "# 머리\n없는말\n")
            self.assertEqual(M.check(t, terms), [])


class SpecShape(unittest.TestCase):
    def test_visual_example_has_every_field(self):
        with open(VISUAL, encoding="utf-8") as f:
            self.assertEqual(B.lint_spec(json.load(f)), [])

    def test_lint_names_missing_fields_only(self):
        with open(EXAMPLE, encoding="utf-8") as f:
            miss = B.lint_spec(json.load(f))
        joined = "\n".join(miss)
        for field in ("picture", "disproof", "ask_hint"):
            self.assertIn(field, joined)
        self.assertNotIn("점심", joined, "글은 담지 않고 칸 이름만")
        r = subprocess.run([sys.executable, BOARD, "lint", EXAMPLE, "--root", tempfile.gettempdir()], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)

    @unittest.skipUnless(NODE, "node 가 없어 건너뜀")
    def test_visual_example_renders_with_inline_pictures(self):
        with open(VISUAL, encoding="utf-8") as f:
            spec = json.load(f)
        svg = '<svg xmlns="http://www.w3.org/2000/svg" width="40" height="20"><rect width="40" height="20" fill="#ccc"/></svg>'
        def swap(p):
            if isinstance(p, dict) and "src" in p:
                p.pop("src")
                p["svg"] = svg
        for d in spec["decisions"]:
            swap(d.get("picture"))
            for o in d["options"]:
                swap(o.get("picture"))
        h = B.run_brief(spec, tempfile.gettempdir())
        self.assertIn('<p class="recbar"><b>추천 A. 표에 칸 하나 더</b>', h)
        self.assertIn("틀렸으면 보일 신호", h)
        self.assertIn('<div class="opts vopts">', h)


def node_eval(js):
    r = subprocess.run([NODE, "--input-type=module", "-e", js], capture_output=True, text=True)
    return r


@unittest.skipUnless(NODE, "node 가 없어 건너뜀")
class ShotRules(unittest.TestCase):
    def test_refuse_ports_and_protected(self):
        with tempfile.TemporaryDirectory() as t:
            os.makedirs(os.path.join(t, ".claude"))
            B.write(os.path.join(t, ".claude", "decision-board.json"), json.dumps({"shot_deny_ports": [8901]}))
            B.write(os.path.join(t, ".claude", "protected-paths.txt"), "# 원본\n%s/원본\n~/client-data/<고객>\n" % t)
            js = ("import {refuse, parseArgs} from %s;"
                  "const root=%s;"
                  "const o=parseArgs(['a','b','--deny-ports','9999','--mark','.x@1','--mark','.y','--ls','k=v','--mobile']).opt;"
                  "console.log(JSON.stringify({"
                  "cfg: refuse('http://127.0.0.1:8901/', {}, root, {}),"
                  "flag: refuse('http://127.0.0.1:9999/', o, root, {}),"
                  "env: refuse('http://127.0.0.1:7000/', {}, root, {SHOT_DENY_PORTS:'7000'}),"
                  "ok: refuse('http://127.0.0.1:8903/', {}, root, {}),"
                  "prot: refuse('file://'+root+'/원본/a.html', {}, root, {}),"
                  "mock: refuse('file://'+root+'/시안/a.html', {}, root, {}),"
                  "marks: o.mark, ls: o.ls, mobile: o.mobile}))") % (json.dumps("file://" + SHOT), json.dumps(t))
            r = node_eval(js)
            self.assertEqual(r.returncode, 0, r.stderr)
            v = json.loads(r.stdout)
            self.assertIsNotNone(v["cfg"])
            self.assertIsNotNone(v["flag"])
            self.assertIsNotNone(v["env"])
            self.assertIsNone(v["ok"])
            self.assertIsNotNone(v["prot"])
            self.assertIsNone(v["mock"])
            self.assertEqual(v["marks"], [".x@1", ".y"])
            self.assertEqual((v["ls"], v["mobile"]), (["k=v"], True))

    def test_denied_port_exits_2_without_chrome(self):
        r = subprocess.run([NODE, SHOT, "http://127.0.0.1:8901/", "/tmp/x.png", "--deny-ports", "8901"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)


@unittest.skipUnless(NODE and CHROME, "크롬이 없어 그림 찍기 시험은 건너뜀")
class ShotReal(unittest.TestCase):
    """시안 → 그림 → 카드 붙이기 → 결정판에서 그림이 먼저 보이는지까지 한 번에."""

    def test_mock_shoot_add_check(self):
        t = tempfile.mkdtemp(prefix="shot-test-")
        try:
            os.makedirs(os.path.join(t, "docs", "결정판"))
            B.write(os.path.join(t, "docs", "decisions.md"), DECISIONS)
            shutil.copy(VISUAL, os.path.join(t, "docs", "결정판", "d001.json"))
            subprocess.run([sys.executable, MOCK, os.path.join(t, "docs", "결정판", "시안")], check=True, capture_output=True)
            r = subprocess.run([NODE, SHOT, "docs/결정판/시안", "docs/결정판/그림", "--sel", ".mock", "--wait", "200", "--max-kb", "150"],
                               cwd=t, capture_output=True, text=True, timeout=180)
            self.assertEqual(r.returncode, 0, r.stderr)
            for n in ("d001_now", "d001_a", "d001_b"):
                p = os.path.join(t, "docs", "결정판", "그림", n + ".png")
                with open(p, "rb") as f:
                    self.assertEqual(f.read(8), b"\x89PNG\r\n\x1a\n")
                self.assertLessEqual(os.path.getsize(p), 150 * 1024)
            # 표시 달기: 없는 요소면 멈춤, 있으면 그림이 달라짐
            page = os.path.join(t, "docs", "결정판", "시안", "d001_now.html")
            r = subprocess.run([NODE, SHOT, page, os.path.join(t, "x.png"), "--sel", ".mock", "--wait", "100", "--mark", ".없는칸@1"],
                               capture_output=True, text=True, timeout=120)
            self.assertEqual(r.returncode, 1)
            r = subprocess.run([NODE, SHOT, page, os.path.join(t, "m.png"), "--sel", ".mock", "--wait", "100", "--mark", ".tb@1"],
                               capture_output=True, text=True, timeout=120)
            self.assertEqual(r.returncode, 0, r.stderr)
            with open(os.path.join(t, "m.png"), "rb") as a, open(os.path.join(t, "docs", "결정판", "그림", "d001_now.png"), "rb") as b:
                self.assertNotEqual(a.read(), b.read())
            subprocess.run([sys.executable, BOARD, "init", "--root", t], check=True, capture_output=True)
            r = subprocess.run([sys.executable, BOARD, "add", os.path.join(t, "docs", "결정판", "d001.json"), "--root", t, "--group", "첫 화면"],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            h = B.read(os.path.join(t, "artifact", "decision-board.html"))
            self.assertEqual(B.check_board(h)[0], [])
            self.assertIn('<figure class="pic pic-main">', h)
            self.assertIn('<p class="recbar"><b>추천 A. 표에 칸 하나 더</b>', h)
            self.assertIn('placeholder="다음 할 일은 누가 적나요?', h)
            # 결정판을 크롬으로 열어 탭 · 숫자 · 오류를 본다(가짜 window.claude 없이 미리보기 모드)
            js = ('(()=>{document.querySelector("[data-tab=later]").click();'
                  'return {later: !document.getElementById("p-later").hidden, now: document.getElementById("p-now").hidden,'
                  ' bnow: document.getElementById("b-now").textContent, errs: window.__errs}})()')
            dump = os.path.join(t, "state.json")
            r = subprocess.run([NODE, SHOT, os.path.join(t, "artifact", "decision-board.html"), os.path.join(t, "b.png"),
                                "--w", "900", "--scale", "1", "--wait", "300", "--eval", js, "--dump", dump],
                               capture_output=True, text=True, timeout=120)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertNotIn("페이지 오류", r.stdout)
            st = json.loads(B.read(dump))
            self.assertEqual((st["later"], st["now"], st["bnow"], st["errs"]), (True, True, "1", []))
        finally:
            shutil.rmtree(t, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
