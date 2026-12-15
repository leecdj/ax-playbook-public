"""거두기 도구 시험 — 가짜 저장소와 가짜 고객(가짜정밀)으로만 돈다.

돌리기: python3 skills/ax-harvest/tests/test_harvest.py
"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, "..", "scripts")


def load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(SCRIPTS, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


scan = load("harvest_scan")
terms = load("check_client_terms")

HEAD_ROWS = "# 결정 기록\n\n| 날짜 | 무엇 | 근거 |\n|---|---|---|\n"


def git(repo, *args):
    return subprocess.run(["git", "-C", repo, *args], check=True, capture_output=True, text=True).stdout.strip()


def make_repo(tmp, name="client"):
    repo = os.path.join(tmp, name)
    os.makedirs(os.path.join(repo, "docs"))
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "user.email", "t@example.com")
    git(repo, "config", "user.name", "t")
    return repo


def commit(repo, path, text, msg):
    full = os.path.join(repo, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as f:
        f.write(text)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", msg)
    return git(repo, "rev-parse", "HEAD")


class DecisionRows(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = make_repo(self.tmp.name)
        self.first = commit(self.repo, "docs/decisions.md",
                            HEAD_ROWS + "| 03-01 | 지난 주문 찾기 화면을 만든다 | 1차 미팅 |\n", "첫 결정")

    def tearDown(self):
        self.tmp.cleanup()

    def test_only_rows_added_after_marker(self):
        commit(self.repo, "docs/decisions.md",
               HEAD_ROWS + "| 03-01 | 지난 주문 찾기 화면을 만든다 | 1차 미팅 |\n"
               "| 03-08 | 납기는 계산하지 않고 적힌 날짜만 쓴다 | 사용자 |\n", "둘째")
        rows = scan.new_decision_rows(self.repo, self.first)
        self.assertEqual(len(rows), 1)
        self.assertIn("납기는 계산하지", rows[0]["text"])
        self.assertEqual(rows[0]["kind"], "새 결정")

    def test_reversal_rows_are_flagged(self):
        commit(self.repo, "docs/decisions.md",
               HEAD_ROWS + "| 03-01 | 지난 주문 찾기 화면을 만든다 | 1차 미팅 |\n"
               "| 03-09 | **바뀜:** 납기 자동 계산을 뺐다 | 사용자 |\n"
               "| 03-10 | **바로잡음:** 규격서는 공고에 붙어 온다 | 파일 이름 |\n", "뒤집힘")
        kinds = [r["kind"] for r in scan.new_decision_rows(self.repo, self.first)]
        self.assertEqual(kinds, ["뒤집힌 것", "뒤집힌 것"])

    def test_rows_not_yet_committed_are_seen_too(self):
        # 관리자는 결정 줄을 먼저 적고 커밋은 나중에 한다. 커밋 전 줄을 놓치면 거두기가 빈 보고를 낸다.
        with open(os.path.join(self.repo, "docs", "decisions.md"), "a", encoding="utf-8") as f:
            f.write("| 03-11 | 커밋 전에 적어 둔 결정 | 사용자 |\n")
        rows = scan.new_decision_rows(self.repo, self.first)
        self.assertEqual([r["text"] for r in rows if "커밋 전에" in r["text"]].__len__(), 1)
        report = scan.build_report(self.repo, {"commit": self.first, "date": "2026-03-02T09:00:00"}, None, None, None, None)
        self.assertIn("커밋 전", scan.render(report))

    def test_no_marker_takes_every_row(self):
        rows = scan.new_decision_rows(self.repo, None)
        self.assertEqual(len(rows), 1)

    def test_header_and_separator_are_not_rows(self):
        rows = scan.new_decision_rows(self.repo, None)
        self.assertFalse(any("---" in r["text"] or "날짜" in r["text"] for r in rows))

    def test_missing_file_gives_empty_list(self):
        repo2 = make_repo(self.tmp.name, "empty")
        commit(repo2, "README.md", "x", "첫")
        self.assertEqual(scan.new_decision_rows(repo2, None), [])


class Memory(unittest.TestCase):
    def test_only_files_newer_than_marker_and_not_index(self):
        with tempfile.TemporaryDirectory() as d:
            old = os.path.join(d, "old-note.md")
            new = os.path.join(d, "new-note.md")
            idx = os.path.join(d, "MEMORY.md")
            for p, body in ((old, "옛것"), (new, "---\nname: new-note\ndescription: 표 칸은 다섯 안팎\n---\n본문"),
                            (idx, "색인")):
                with open(p, "w", encoding="utf-8") as f:
                    f.write(body)
            cut = time.time() - 100
            os.utime(old, (cut - 1000, cut - 1000))
            got = scan.changed_memory(d, cut)
            self.assertEqual([g["name"] for g in got], ["new-note"])
            self.assertEqual(got[0]["description"], "표 칸은 다섯 안팎")

    def test_missing_dir_is_reported_not_crashed(self):
        self.assertIsNone(scan.changed_memory("/없는/폴더", 0))

    def test_memory_dir_is_derived_from_main_checkout_path(self):
        self.assertTrue(scan.memory_dir_for("/Users/someone/My project #1").endswith(
            "/.claude/projects/-Users-someone-My-project--1/memory"))


class Merges(unittest.TestCase):
    def test_merges_after_marker_listed(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_repo(tmp)
            first = commit(repo, "a.txt", "1", "첫")
            git(repo, "checkout", "-q", "-b", "feat/x")
            commit(repo, "b.txt", "2", "가지 일")
            git(repo, "checkout", "-q", "main")
            git(repo, "merge", "-q", "--no-ff", "feat/x", "-m", "Merge 가지 일")
            got = scan.merges(repo, first)
            self.assertEqual(len(got), 1)
            self.assertIn("Merge 가지 일", got[0])


class SkillDrift(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = self.tmp.name
        self.company = os.path.join(t, "company")
        self.installed = os.path.join(t, "installed")
        for base in (self.company + "/skills", self.installed):
            for name, body in (("same", "가"), ("differs", "가")):
                os.makedirs(os.path.join(base, name))
                with open(os.path.join(base, name, "SKILL.md"), "w", encoding="utf-8") as f:
                    f.write(body)
        with open(os.path.join(self.installed, "differs", "SKILL.md"), "w", encoding="utf-8") as f:
            f.write("나")
        os.makedirs(os.path.join(self.company, "skills", "only-company"))
        os.makedirs(os.path.join(self.installed, "same", "_versions"))  # 백업 폴더는 견주지 않는다
        os.makedirs(os.path.join(self.company, "skills", "linked"))
        os.symlink(os.path.join(self.company, "skills", "linked"), os.path.join(self.installed, "linked"))

    def tearDown(self):
        self.tmp.cleanup()

    def test_states(self):
        got = {d["name"]: d["state"] for d in scan.skill_drift(self.installed, self.company)}
        self.assertEqual(got, {"same": "같음", "differs": "다름", "only-company": "안 깔림", "linked": "바로가기"})

    def test_differing_files_named(self):
        d = [x for x in scan.skill_drift(self.installed, self.company) if x["name"] == "differs"][0]
        self.assertEqual(d["files"], ["SKILL.md"])


class MarkerAndReport(unittest.TestCase):
    def test_marker_roundtrip_and_report_has_proposal_table(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_repo(tmp)
            first = commit(repo, "docs/decisions.md", HEAD_ROWS + "| 03-01 | 화면을 만든다 | 미팅 |\n", "첫")
            marker = os.path.join(repo, "docs", "회사자산", "거둔-지점.json")
            self.assertIsNone(scan.load_marker(marker))
            scan.write_marker(marker, first, "2026-03-02T09:00:00")
            m = scan.load_marker(marker)
            self.assertEqual(m["commit"], first)
            commit(repo, "docs/decisions.md", HEAD_ROWS + "| 03-01 | 화면을 만든다 | 미팅 |\n"
                   "| 03-08 | **바뀜:** 자동 계산을 뺐다 | 사용자 |\n", "둘째")
            report = scan.build_report(repo, m, memory_dir=None, notes_dir=None, company=None, skills_dir=None)
            text = scan.render(report)
            self.assertIn("뒤집힌 것 1", text)
            self.assertIn("| 새로 배운 것 | 갈래 | 보낼 곳 | 넣을 문장 | 확인 |", text)
            self.assertIn("자동 계산을 뺐다", text)

    def test_report_names_the_five_destinations_and_second_brain_section(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_repo(tmp)
            commit(repo, "docs/decisions.md", HEAD_ROWS + "| 03-01 | 화면을 만든다 | 미팅 |\n", "첫")
            text = scan.render(scan.build_report(repo, None, None, None, None, None))
            for dest in ("회사 스킬", "새 고객 틀", "플레이북", "세컨드 브레인 초안", "고객 폴더에 남김"):
                self.assertIn(dest, text)
            self.assertIn("## 세컨드 브레인 초안 후보", text)
            self.assertIn("| 한 줄 명제 | 언제 필요한가 | 겹치는 노트 | 본 곳 |", text)
            self.assertLess(text.index("## 제안"), text.index("## 세컨드 브레인 초안 후보"))
            self.assertLess(text.index("## 세컨드 브레인 초안 후보"), text.index("## 옮기지 않는 것"))

    def test_first_harvest_says_so(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_repo(tmp)
            commit(repo, "docs/decisions.md", HEAD_ROWS + "| 03-01 | 화면을 만든다 | 미팅 |\n", "첫")
            text = scan.render(scan.build_report(repo, None, None, None, None, None))
            self.assertIn("첫 거두기", text)


class SkipEmpty(unittest.TestCase):
    """예약 실행: 새 것이 없으면 보고서를 쓰지 않는다."""

    def run_cli(self, repo, *args):
        script = os.path.join(SCRIPTS, "harvest_scan.py")
        return subprocess.run([sys.executable, script, "--repo", repo, "--memory-dir", os.path.join(repo, "없는-메모리"), *args],
                              capture_output=True, text=True)

    def test_nothing_new_writes_no_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_repo(tmp)
            first = commit(repo, "docs/decisions.md", HEAD_ROWS + "| 03-01 | 화면을 만든다 | 미팅 |\n", "첫")
            scan.write_marker(os.path.join(repo, "docs", "회사자산", "거둔-지점.json"), first, "2026-03-02T09:00:00")
            out = os.path.join(repo, "docs", "회사자산", "거두기-시험.md")
            r = self.run_cli(repo, "--skip-empty", "--out", out)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("새 것 없음", r.stdout)
            self.assertFalse(os.path.exists(out))

    def test_something_new_still_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_repo(tmp)
            first = commit(repo, "docs/decisions.md", HEAD_ROWS + "| 03-01 | 화면을 만든다 | 미팅 |\n", "첫")
            scan.write_marker(os.path.join(repo, "docs", "회사자산", "거둔-지점.json"), first, "2026-03-02T09:00:00")
            with open(os.path.join(repo, "docs", "decisions.md"), "a", encoding="utf-8") as f:
                f.write("| 03-08 | 새 결정 | 사용자 |\n")
            out = os.path.join(repo, "docs", "회사자산", "거두기-시험.md")
            r = self.run_cli(repo, "--skip-empty", "--out", out)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertTrue(os.path.exists(out))


class ClientTerms(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = make_repo(self.tmp.name, "company")
        self.base = commit(self.repo, "docs/a.md", "가짜정밀은 옛 줄에 있었다\n", "첫")
        self.terms = os.path.join(self.tmp.name, "금지어.txt")
        with open(self.terms, "w", encoding="utf-8") as f:
            f.write("# 주석\n가짜정밀\nre:[0-9]{4}번\n")

    def tearDown(self):
        self.tmp.cleanup()

    def test_added_line_with_term_is_hit(self):
        commit(self.repo, "docs/a.md", "가짜정밀은 옛 줄에 있었다\n새 줄: 가짜정밀 김 부장\n", "둘째")
        hits = terms.scan_diff(self.repo, self.base, "HEAD", terms.load_terms(self.terms))
        self.assertEqual([(h["file"], h["line"], h["term"]) for h in hits], [("docs/a.md", 2, "가짜정밀")])

    def test_regex_term(self):
        commit(self.repo, "docs/b.md", "2417번 주문부터\n", "둘째")
        hits = terms.scan_diff(self.repo, self.base, "HEAD", terms.load_terms(self.terms))
        self.assertEqual(hits[0]["term"], "re:[0-9]{4}번")

    def test_clean_diff_has_no_hits(self):
        commit(self.repo, "docs/b.md", "고객 이름 없는 줄\n", "둘째")
        self.assertEqual(terms.scan_diff(self.repo, self.base, "HEAD", terms.load_terms(self.terms)), [])

    def test_decomposed_hangul_is_still_found(self):
        import unicodedata
        commit(self.repo, "docs/b.md", unicodedata.normalize("NFD", "가짜정밀") + "\n", "둘째")
        self.assertEqual(len(terms.scan_diff(self.repo, self.base, "HEAD", terms.load_terms(self.terms))), 1)

    def test_whole_files_mode_sees_old_lines_too(self):
        hits = terms.scan_files(self.repo, ["docs/a.md"], terms.load_terms(self.terms))
        self.assertEqual(len(hits), 1)

    def test_protected_paths_become_terms(self):
        pp = os.path.join(self.tmp.name, "protected-paths.txt")
        with open(pp, "w", encoding="utf-8") as f:
            f.write("# 주석\n~/고객 사본\n/Volumes/EXTDISK\n")
        got = terms.load_terms(self.terms, protected=pp)
        self.assertIn("/Volumes/EXTDISK", [t["raw"] for t in got])
        self.assertIn("~/고객 사본", [t["raw"] for t in got])

    def test_amounts_are_warnings_not_hits(self):
        commit(self.repo, "docs/b.md", "첫 계약은 1,234만 원\n", "둘째")
        t = terms.load_terms(self.terms)
        self.assertEqual(terms.scan_diff(self.repo, self.base, "HEAD", t), [])
        self.assertEqual(len(terms.amount_warnings(self.repo, self.base, "HEAD")), 1)

    def test_worktree_mode_sees_uncommitted_and_untracked(self):
        with open(os.path.join(self.repo, "docs", "a.md"), "a", encoding="utf-8") as f:
            f.write("아직 커밋 안 한 줄: 가짜정밀\n")
        with open(os.path.join(self.repo, "docs", "새파일.md"), "w", encoding="utf-8") as f:
            f.write("깨끗한 줄\n2417번 주문\n")
        hits = terms.scan_worktree(self.repo, "HEAD", terms.load_terms(self.terms))
        self.assertEqual(sorted((h["file"], h["line"]) for h in hits), [("docs/a.md", 2), ("docs/새파일.md", 2)])

    def test_worktree_mode_against_base_sees_branch_commits_too(self):
        commit(self.repo, "docs/b.md", "가짜정밀 김 부장\n", "가지에서 커밋")
        hits = terms.scan_worktree(self.repo, self.base, terms.load_terms(self.terms))
        self.assertEqual([(h["file"], h["line"]) for h in hits], [("docs/b.md", 1)])

    def test_commit_messages_and_branch_name_are_checked(self):
        git(self.repo, "checkout", "-q", "-b", "harvest/가짜정밀-정리")
        commit(self.repo, "docs/b.md", "깨끗한 줄\n", "가짜정밀에서 배운 것 넣음")
        hits = terms.scan_log(self.repo, self.base, terms.load_terms(self.terms))
        self.assertEqual(sorted(h["file"] for h in hits), ["(브랜치 이름)", "(커밋 글)"])
        # --worktree 모드에도 들어 있다
        all_hits = terms.scan_worktree(self.repo, self.base, terms.load_terms(self.terms))
        self.assertEqual(len([h for h in all_hits if h["file"].startswith("(")]), 2)

    def test_cli_exit_codes(self):
        script = os.path.join(SCRIPTS, "check_client_terms.py")
        run = lambda *a: subprocess.run([sys.executable, script, *a], capture_output=True, text=True)
        commit(self.repo, "docs/b.md", "가짜정밀 김 부장\n", "둘째")
        bad = run("--terms", self.terms, "--repo", self.repo, "--diff", self.base + "..HEAD")
        self.assertEqual(bad.returncode, 1)
        self.assertIn("docs/b.md:1", bad.stdout)
        empty = os.path.join(self.tmp.name, "빈.txt")
        with open(empty, "w", encoding="utf-8") as f:
            f.write("# 낱말 없음\n")
        self.assertEqual(run("--terms", empty, "--repo", self.repo, "--diff", self.base + "..HEAD").returncode, 2)
        ok = run("--terms", self.terms, "--repo", self.repo, "docs/a.md")
        self.assertEqual(ok.returncode, 1)  # 옛 줄에 고객 이름이 있다


if __name__ == "__main__":
    unittest.main()
