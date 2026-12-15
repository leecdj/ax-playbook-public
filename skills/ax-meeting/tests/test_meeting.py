"""ax-meeting 시험 — 가짜 회사(예시정공) · 가짜 사람(홍길동)으로 처음부터 끝까지 돈다.

  python3 -m unittest skills/ax-meeting/tests/test_meeting.py

표준 라이브러리만 쓴다. ffmpeg 가 없으면 녹음 받아쓰기 시험 하나만 건너뛴다.
"""
import importlib.util
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path

sys.dont_write_bytecode = True

SKILL = Path(__file__).resolve().parent.parent
SCRIPTS = SKILL / "scripts"
SCRIPT = SCRIPTS / "meeting.py"
EX = SKILL / "examples" / "가짜-고객회의"
TERMS = "예시정공\n홍길동\n"


def load(name):
    sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / ("%s.py" % name))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


tr = load("transcript")
mt = load("meeting")


def git(cwd, *args):
    return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ax-meeting-test-"))
        self.ws = self.tmp / "clients" / "yesi"
        (self.ws / "docs" / "회사자산").mkdir(parents=True)
        (self.ws / "docs" / "decisions.md").write_text(
            "# 결정 기록 — 가짜 고객\n\n## 정한 것\n\n| 날짜 | 무엇 | 근거 |\n|---|---|---|\n| 11-01 | 첫 줄 | 사용자 |\n\n## 고객에게 여쭐 것\n",
            encoding="utf-8")
        (self.ws / "docs" / "회사자산" / "금지어.txt").write_text(TERMS, encoding="utf-8")
        git(self.ws, "init", "-q")
        self.shelf = self.ws / "회의"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_cli(self, *args, env=None):
        r = subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True, env=env)
        return r.returncode, r.stdout + r.stderr

    def record(self, finished=True, topic="디스커버리 1차"):
        code, out = self.run_cli("new", self.shelf, "--date", "2026-11-13", "--topic", topic)
        self.assertEqual(code, 0, out)
        rec = sorted(p for p in self.shelf.iterdir() if p.is_dir())[-1]
        code, out = self.run_cli("import", rec, EX / "받아쓰기.srt", "--tool", "macwhisper")
        self.assertEqual(code, 0, out)
        if finished:
            shutil.copyfile(EX / "CONTEXT.md", rec / "CONTEXT.md")
            shutil.copyfile(EX / "회의록.md", rec / "회의록.md")
        return rec

    def edit(self, path, old, new):
        t = path.read_text(encoding="utf-8")
        self.assertIn(old, t)
        path.write_text(t.replace(old, new), encoding="utf-8")

    def check(self, rec):
        code, out = self.run_cli("check", rec)
        return code, out, (rec / "check.md").read_text(encoding="utf-8")


class EndToEnd(Base):
    def test_client_meeting_from_transcript_to_links(self):
        code, out = self.run_cli("new", self.shelf, "--date", "2026-11-13", "--topic", "디스커버리 1차")
        self.assertEqual(code, 0, out)
        rec = self.shelf / "2026-11-13_디스커버리-1차"
        self.assertIn("상태: 예정", (rec / "CONTEXT.md").read_text(encoding="utf-8"))
        self.assertIn("종류: 고객", (self.shelf / "CONTEXT.md").read_text(encoding="utf-8"))

        code, out = self.run_cli("import", rec, EX / "받아쓰기.srt", "--tool", "macwhisper")
        self.assertEqual(code, 0, out)
        self.assertEqual((rec / "원본" / "받아쓰기.srt").read_bytes(), (EX / "받아쓰기.srt").read_bytes())
        self.assertIn("상태: 정리 중", (rec / "CONTEXT.md").read_text(encoding="utf-8"))
        self.assertNotIn("받아쓰기.srt", git(self.ws, "status", "--porcelain", "-uall").stdout)

        code, _, chk = self.check(rec)
        self.assertEqual(code, 1)
        self.assertTrue(chk.startswith("fail"))
        self.assertIn("틀 그대로", chk)
        self.assertIn("인용 1: 틀 그대로", chk)

        shutil.copyfile(EX / "CONTEXT.md", rec / "CONTEXT.md")
        shutil.copyfile(EX / "회의록.md", rec / "회의록.md")
        code, out, chk = self.check(rec)
        self.assertEqual(code, 0, out)
        self.assertEqual(chk.splitlines()[0], "pass")
        self.assertIn("인용 11: 맞음 11", chk)

        code, out = self.run_cli("link", rec)
        self.assertEqual(code, 0, out)
        self.assertIn("정한 것 → 결정 기록 (결정판 설정 없음", out.splitlines()[0])
        log = (self.ws / "docs" / "decisions.md").read_text(encoding="utf-8")
        link = "../회의/2026-11-13_디스커버리-1차/회의록.md#정한-것"
        self.assertEqual(log.count(link), 3)
        self.assertLess(log.index(link), log.index("## 고객에게 여쭐 것"))
        self.assertIn("| 11-13 | 1차 범위는 견적서 초안 만들기까지로 한다. |", log)
        backlog = (self.ws / "BACKLOG.md").read_text(encoding="utf-8")
        self.assertEqual(backlog.count("회의/2026-11-13_디스커버리-1차/회의록.md#할-일"), 3)
        self.assertIn("- [ ] 지난달 견적 엑셀 세 건 보내기 · 생산 관리 책임자 · 다음 주 수요일(2026-11-18)", backlog)
        self.assertIn("상태: 닫힘", (rec / "CONTEXT.md").read_text(encoding="utf-8"))
        index = (self.shelf / "_index.md").read_text(encoding="utf-8")
        self.assertIn("| 2026-11-13 | [디스커버리-1차](2026-11-13_디스커버리-1차/회의록.md) | 고객 | 닫힘 | pass | 3 · 3 · 2 |", index)

        code, out = self.run_cli("link", rec)
        self.assertEqual(code, 0, out)
        self.assertIn("새 줄 0 · 이미 있던 줄 3", out)
        self.assertEqual((self.ws / "docs" / "decisions.md").read_text(encoding="utf-8").count(link), 3)

    def test_internal_meeting_uses_names_and_any_tool(self):
        root = self.tmp / "shared"
        (root / "docs").mkdir(parents=True)
        (root / "BACKLOG.md").write_text("# AX 운영\n\n> 현황: 시험\n", encoding="utf-8")
        (root / "docs" / "decisions.md").write_text("# 결정\n\n| 날짜 | 결정 | 근거 |\n|---|---|---|\n", encoding="utf-8")
        git(root, "init", "-q")
        shelf = root / "운영" / "회의"
        code, out = self.run_cli("new", shelf, "--date", "2026-11-14", "--topic", "주간 회의")
        self.assertEqual(code, 0, out)
        rec = shelf / "2026-11-14_주간-회의"
        vtt = self.tmp / "주간.vtt"
        vtt.write_text("WEBVTT\n\n00:00:01.000 --> 00:00:05.000\n<v 이주은>이번 주에는 회의록 스킬을 먼저 끝내죠.\n\n"
                       "00:00:06.000 --> 00:00:09.000\n<v 로완>좋아요, 금요일까지 제가 시험을 돌려 볼게요.\n", encoding="utf-8")
        code, out = self.run_cli("import", rec, vtt, "--tool", "tiro")
        self.assertEqual(code, 0, out)
        self.assertFalse((rec / "원본" / ".gitignore").exists())
        self.assertIn("AI 읽기 허락: 해당 없음", (rec / "CONTEXT.md").read_text(encoding="utf-8"))
        self.edit(rec / "CONTEXT.md", "- [빈칸]\n", "- 이주은 (우리) = 이주은\n- 로완 (우리) = 로완\n")
        (rec / "회의록.md").write_text(
            "# 주간 회의록\n\n결론: 회의록 스킬을 먼저 끝낸다.\n\n## 정한 것\n\n1. 이번 주는 회의록 스킬을 먼저 끝낸다. [1]\n\n"
            "## 할 일\n\n| 할 일 | 누가 | 언제 | 근거 |\n|---|---|---|---|\n| 시험 돌리기 | 로완 | 금요일 | [2] |\n\n"
            "## 열린 질문\n\n- 없음\n\n## 근거 인용\n\n1. \"이번 주에는 회의록 스킬을 먼저 끝내죠\" (이주은 00:00:01)\n"
            "2. \"금요일까지 제가 시험을 돌려 볼게요\" (로완 00:00:06)\n", encoding="utf-8")
        code, out, chk = self.check(rec)
        self.assertEqual(code, 0, out)
        self.assertIn("금지어: 목록이 없음, 건너뜀", chk)
        code, out = self.run_cli("link", rec)
        self.assertEqual(code, 0, out)
        self.assertIn("운영/회의/2026-11-14_주간-회의/회의록.md#정한-것", (root / "docs" / "decisions.md").read_text(encoding="utf-8"))
        backlog = (root / "BACKLOG.md").read_text(encoding="utf-8")
        self.assertIn("## 회의에서 나온 할 일\n\n- [ ] 시험 돌리기 · 로완 · 금요일", backlog)


class Quotes(Base):
    def setUp(self):
        super().setUp()
        self.rec = self.record()
        self.minutes = self.rec / "회의록.md"

    def test_changed_word_fails_and_output_has_no_quote_text(self):
        self.edit(self.minutes, "같이 해 보죠", "함께 해 보죠")
        code, out, chk = self.check(self.rec)
        self.assertEqual(code, 1)
        self.assertIn("인용 1: 원문에 없음", chk)
        self.assertNotIn("함께 해 보죠", out)
        self.assertNotIn("함께 해 보죠", chk)

    def test_wrong_time_fails_and_points_to_real_time(self):
        self.edit(self.minutes, "(대표 00:09:00)", "(대표 00:02:00)")
        code, _, chk = self.check(self.rec)
        self.assertEqual(code, 1)
        self.assertIn("인용 3: 적은 자리와 멂. 원문 00:09:00 근처에 있음", chk)

    def test_time_a_little_off_only_warns(self):
        self.edit(self.minutes, "(대표 00:09:00)", "(대표 00:11:00)")
        code, out, chk = self.check(self.rec)
        self.assertEqual(code, 0, out)
        self.assertIn("인용 3: 적은 자리와 120초 어긋남", chk)

    def test_cut_that_drops_negation_fails(self):
        self.edit(self.minutes, '"도면은 회사 밖으로 못 내보내요"', '"도면은 회사 밖으로 … 내보내요"')
        code, _, chk = self.check(self.rec)
        self.assertEqual(code, 1)
        self.assertIn("인용 4: 줄이거나 자른 곳이 부정", chk)

    def test_truncation_right_before_negation_fails(self):
        self.edit(self.minutes, '"단가표는 아직 정리가 안 돼 있어서 바로 드리긴 어려워요"', '"단가표는 아직 정리가"')
        code, _, chk = self.check(self.rec)
        self.assertEqual(code, 1)
        self.assertIn("인용 9: 줄이거나 자른 곳이 부정", chk)

    def test_tiny_piece_cannot_be_checked(self):
        self.edit(self.minutes, '"예전 견적 엑셀을 … 하나씩 열어 봐요"', '"예전 견적 엑셀을 … 봐요"')
        code, _, chk = self.check(self.rec)
        self.assertEqual(code, 1)
        self.assertIn("인용 11: 조각이 너무 짧아", chk)

    def test_spacing_and_punctuation_do_not_matter(self):
        self.edit(self.minutes, '"도면은 회사 밖으로 못 내보내요"', '"도면은 회사밖으로 못내보내요."')
        code, out, _ = self.check(self.rec)
        self.assertEqual(code, 0, out)

    def test_name_not_in_people_fails(self):
        self.edit(self.minutes, "(대표 00:09:00)", "(사장 00:09:00)")
        code, _, chk = self.check(self.rec)
        self.assertEqual(code, 1)
        self.assertIn("인용 3: 「누가」에 없는 이름", chk)

    def test_wrong_speaker_only_warns(self):
        self.edit(self.minutes, "(대표 00:09:00)", "(진행 00:09:00)")
        code, out, chk = self.check(self.rec)
        self.assertEqual(code, 0, out)
        self.assertIn("인용 3: 그 자리 화자는", chk)

    def test_decision_needs_a_quote_number(self):
        self.edit(self.minutes, "2. 다음 미팅은 11월 20일 오후 두 시. [3]", "2. 다음 미팅은 11월 20일 오후 두 시.")
        code, _, chk = self.check(self.rec)
        self.assertEqual(code, 1)
        self.assertIn("근거 번호 [n]이 없음", chk)

    def test_dangling_quote_number_fails(self):
        self.edit(self.minutes, "오후 두 시. [3]", "오후 두 시. [30]")
        code, _, chk = self.check(self.rec)
        self.assertEqual(code, 1)
        self.assertIn("근거 [30]이 근거 인용에 없음", chk)

    def test_empty_todo_cell_fails_but_blank_marker_passes(self):
        self.edit(self.minutes, "| 대표 | 다음 주 | [8] |", "| 대표 |  | [8] |")
        code, _, chk = self.check(self.rec)
        self.assertEqual(code, 1)
        self.assertIn("「언제」 칸이 비었음", chk)
        self.edit(self.minutes, "| 대표 |  | [8] |", "| 대표 | [빈칸] | [8] |")
        code, out, _ = self.check(self.rec)
        self.assertEqual(code, 0, out)

    def test_blank_conclusion_only_warns(self):
        self.edit(self.minutes, "결론: 1차는", "결론: [빈칸]\n\n옛 결론: 1차는")
        code, out, chk = self.check(self.rec)
        self.assertEqual(code, 0, out)
        self.assertIn("결론 한 줄이 빈칸", chk)

    def test_long_unquoted_speech_outside_quotes_warns(self):
        self.edit(self.minutes, "결론: ", '결론: "그럼 1차는 견적서 만드는 것만 같이 해 보죠 라고 대표가 말함" ')
        code, out, chk = self.check(self.rec)
        self.assertEqual(code, 0, out)
        self.assertIn("따옴표 안 긴 글에 출처가 없음", chk)


class KeepOutAndRaw(Base):
    def test_name_outside_raw_fails_without_printing_it(self):
        rec = self.record()
        self.edit(rec / "회의록.md", "| 생산 관리 책임자 | 다음 주 수요일", "| 홍길동 | 다음 주 수요일")
        code, out, chk = self.check(rec)
        self.assertEqual(code, 1)
        self.assertIn("금지어 1곳(원문 밖)", chk)
        self.assertNotIn("홍길동", chk)
        self.assertNotIn("홍길동", out)

    def test_client_name_in_topic_fails(self):
        rec = self.record(topic="예시정공 1차")
        code, _, chk = self.check(rec)
        self.assertEqual(code, 1)
        self.assertIn("금지어", chk)

    def test_client_meeting_needs_keep_out_list(self):
        rec = self.record()
        (self.ws / "docs" / "회사자산" / "금지어.txt").unlink()
        code, _, chk = self.check(rec)
        self.assertEqual(code, 1)
        self.assertIn("금지어: 목록이 없음", chk)
        (self.ws / "docs" / "회사자산" / "금지어.txt").write_text("# 비었음\n", encoding="utf-8")
        code, _, chk = self.check(rec)
        self.assertEqual(code, 1)
        self.assertIn("목록이 비어", chk)

    def test_client_meeting_needs_ai_permission_line(self):
        rec = self.record()
        self.edit(rec / "CONTEXT.md", "- AI 읽기 허락: docs/decisions.md", "- AI 읽기 허락: [빈칸]\n- 옛 허락: docs/decisions.md")
        code, _, chk = self.check(rec)
        self.assertEqual(code, 1)
        self.assertIn("AI 읽기 허락", chk)

    def test_edited_raw_fails(self):
        rec = self.record()
        with open(rec / "원본" / "받아쓰기.srt", "a", encoding="utf-8") as f:
            f.write("\n26\n00:12:00,000 --> 00:12:05,000\n화자 2: 덧붙인 말\n")
        code, _, chk = self.check(rec)
        self.assertEqual(code, 1)
        self.assertIn("원문이 가져온 뒤 바뀜", chk)

    def test_second_raw_needs_replace_and_leaves_a_trace(self):
        rec = self.record()
        other = self.tmp / "다시.srt"
        other.write_text("1\n00:00:01,000 --> 00:00:02,000\n화자 1: 다시 받아쓴 글입니다\n", encoding="utf-8")
        code, out = self.run_cli("import", rec, other, "--tool", "whisper.cpp")
        self.assertEqual(code, 1)
        self.assertIn("원문은 고치지 않습니다", out)
        code, out = self.run_cli("import", rec, other, "--tool", "whisper.cpp", "--replace")
        self.assertEqual(code, 0, out)
        self.assertIn("- 바꿈:", (rec / "원본" / "출처.md").read_text(encoding="utf-8"))

    def test_cloud_tool_refused_for_client_unless_permitted(self):
        self.run_cli("new", self.shelf, "--date", "2026-11-13", "--topic", "t")
        rec = self.shelf / "2026-11-13_t"
        code, out = self.run_cli("import", rec, EX / "받아쓰기.srt", "--tool", "clova")
        self.assertEqual(code, 1)
        self.assertIn("D73", out)
        self.assertFalse((rec / "원본" / "받아쓰기.srt").exists())
        code, _, chk = self.check(rec)              # 원문이 없어도 틀 그대로인 인용을 잡는다
        self.assertEqual(code, 1)
        self.assertIn("인용 1: 틀 그대로", chk)
        code, out = self.run_cli("import", rec, EX / "받아쓰기.srt", "--tool", "clova", "--permit", "decisions.md 11-20 줄")
        self.assertEqual(code, 0, out)
        self.assertIn("허락: decisions.md 11-20 줄", (rec / "원본" / "출처.md").read_text(encoding="utf-8"))

    def test_client_raw_committed_to_git_fails(self):
        rec = self.record()
        git(self.ws, "add", "-f", str(rec / "원본" / "받아쓰기.srt"))
        code, _, chk = self.check(rec)
        self.assertEqual(code, 1)
        self.assertIn("원문이 git 에 들어가 있음", chk)

    def test_audio_file_inside_record_fails(self):
        rec = self.record()
        (rec / "원본" / "녹음.m4a").write_bytes(b"\0" * 10)
        code, _, chk = self.check(rec)
        self.assertEqual(code, 1)
        self.assertIn("녹음 파일이 기록 안에 있음", chk)

    def test_missing_raw_keeps_earlier_pass(self):
        rec = self.record()
        self.assertEqual(self.check(rec)[0], 0)
        (rec / "원본" / "받아쓰기.srt").unlink()
        code, out, chk = self.check(rec)
        self.assertEqual(code, 0, out)
        self.assertIn("지난 검사", out)
        self.assertTrue(chk.startswith("pass"))


class Linking(Base):
    def test_link_refuses_failing_record(self):
        rec = self.record(finished=False)
        code, out = self.run_cli("link", rec)
        self.assertEqual(code, 1)
        self.assertIn("pass 여야", out)
        self.assertNotIn("회의/", (self.ws / "docs" / "decisions.md").read_text(encoding="utf-8"))

    def test_board_mode_writes_card_candidates_not_log(self):
        (self.ws / ".claude").mkdir()
        (self.ws / ".claude" / "decision-board.json").write_text("{}", encoding="utf-8")
        rec = self.record()
        before = (self.ws / "docs" / "decisions.md").read_text(encoding="utf-8")
        code, out = self.run_cli("link", rec)
        self.assertEqual(code, 0, out)
        self.assertEqual((self.ws / "docs" / "decisions.md").read_text(encoding="utf-8"), before)
        self.assertIn("카드 후보", out.splitlines()[0])
        cards = json.loads((rec / "카드후보.json").read_text(encoding="utf-8"))
        self.assertEqual(len(cards["decisions"]), 3)
        self.assertTrue(cards["decisions"][0]["options"][0]["recommended"])
        self.assertEqual(self.check(rec)[0], 0)      # 카드 후보도 금지어 검사를 지난다

    def test_missing_log_and_backlog_are_created(self):
        (self.ws / "docs" / "decisions.md").unlink()
        rec = self.record()
        code, out = self.run_cli("link", rec)
        self.assertEqual(code, 0, out)
        self.assertIn("| 11-13 | 다음 미팅은 11월 20일 오후 두 시. |", (self.ws / "docs" / "decisions.md").read_text(encoding="utf-8"))
        self.assertTrue((self.ws / "BACKLOG.md").exists())

    def test_dry_run_changes_nothing(self):
        rec = self.record()
        before = (self.ws / "docs" / "decisions.md").read_text(encoding="utf-8")
        code, out = self.run_cli("link", rec, "--dry-run")
        self.assertEqual(code, 0, out)
        self.assertEqual((self.ws / "docs" / "decisions.md").read_text(encoding="utf-8"), before)
        self.assertFalse((self.ws / "BACKLOG.md").exists())
        self.assertIn("상태: 정리 중", (rec / "CONTEXT.md").read_text(encoding="utf-8"))


class NewRecord(Base):
    def test_same_day_same_topic_gets_number(self):
        for _ in range(2):
            self.assertEqual(self.run_cli("new", self.shelf, "--date", "2026-11-13", "--topic", "회의")[0], 0)
        self.assertTrue((self.shelf / "2026-11-13_회의_2").is_dir())

    def test_topic_is_made_safe_for_paths(self):
        self.run_cli("new", self.shelf, "--date", "2026-11-13", "--topic", "견적 (1차) / 정리 — 끝")
        self.assertTrue((self.shelf / "2026-11-13_견적-1차-정리-끝").is_dir())

    def test_bad_date_and_unknown_kind_are_refused(self):
        self.assertEqual(self.run_cli("new", self.shelf, "--date", "11-13", "--topic", "x")[0], 2)
        self.assertEqual(self.run_cli("new", self.tmp / "어딘가" / "회의", "--date", "2026-11-13", "--topic", "x")[0], 2)
        code, out = self.run_cli("new", self.tmp / "어딘가" / "회의", "--date", "2026-11-13", "--topic", "x", "--kind", "내부")
        self.assertEqual(code, 0, out)


class TranscriptFormats(unittest.TestCase):
    def parse(self, text, ext=".txt"):
        d = Path(tempfile.mkdtemp())
        p = d / ("t" + ext)
        p.write_text(text, encoding="utf-8")
        try:
            return tr.parse(str(p))
        finally:
            shutil.rmtree(d)

    def test_clova_like_heads(self):
        segs = self.parse("2026.11.13 금 오후 2:00 ・ 45분 3초\n가짜 미팅\n\n참석자 1 00:05\n안녕하세요 반갑습니다\n\n"
                          "참석자 2 01:15\n네 견적은 엑셀로 합니다\n둘째 줄입니다\n")
        self.assertEqual([(s.start, s.speaker) for s in segs[2:]], [(5, "참석자 1"), (75, "참석자 2"), (75, "참석자 2")])
        self.assertIsNone(segs[0].start)       # 머리의 「오후 2:00」 은 시각으로 잡지 않는다

    def test_whisper_cpp_brackets(self):
        segs = self.parse("[00:00:07.000 --> 00:00:14.000]   네, 도면 받으면 엑셀에 적어요.\n"
                          "[00:01:02.500 --> 00:01:05.000]   두 번째\n")
        self.assertEqual([s.start for s in segs], [7, 62.5])
        self.assertEqual(segs[0].text, "네, 도면 받으면 엑셀에 적어요.")

    def test_speaker_then_time_and_plain_speaker(self):
        segs = self.parse("화자 1 (00:12): 첫 말입니다\n화자 2: 시각 없이 이어진 말\n")
        self.assertEqual([(s.start, s.speaker) for s in segs], [(12, "화자 1"), (12, "화자 2")])

    def test_vtt_voice_tags(self):
        segs = self.parse("WEBVTT\n\n00:00:01.000 --> 00:00:03.000\n<v 화자 2>말 <b>강조</b> 끝\n", ".vtt")
        self.assertEqual((segs[0].speaker, segs[0].text), ("화자 2", "말 강조 끝"))

    def test_plain_text_cites_by_line(self):
        d = Base("run")
        d.setUp()
        try:
            rec = d.record(finished=False)
            plain = d.tmp / "plain.txt"
            plain.write_text("대표: 견적은 엑셀로 하나씩 만들어요\n진행: 감사합니다\n대표: 도면은 밖으로 못 내보내요\n", encoding="utf-8")
            self.assertEqual(d.run_cli("import", rec, plain, "--tool", "사람", "--replace")[0], 0)
            shutil.copyfile(EX / "CONTEXT.md", rec / "CONTEXT.md")
            (rec / "회의록.md").write_text(
                "# t\n\n## 정한 것\n\n1. 도면은 밖으로 내보내지 않는다. [1]\n\n## 할 일\n\n| 할 일 | 누가 | 언제 | 근거 |\n|---|---|---|---|\n"
                "| 없음 | | | |\n\n## 열린 질문\n\n- 없음\n\n## 근거 인용\n\n1. \"도면은 밖으로 못 내보내요\" (대표 줄 3)\n",
                encoding="utf-8")
            code, out, _ = d.check(rec)
            self.assertEqual(code, 0, out)
            d.edit(rec / "회의록.md", "(대표 줄 3)", "(대표 00:00:03)")
            code, _, chk = d.check(rec)
            self.assertEqual(code, 1)
            self.assertIn("원문에 시각이 없음", chk)
        finally:
            d.tearDown()


class Audio(Base):
    def wav(self):
        p = self.tmp / "녹음.wav"
        with wave.open(str(p), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes(b"\0\0" * 16000)
        return p

    def bin_dir(self, *names):
        b = self.tmp / "bin"
        b.mkdir(exist_ok=True)
        for n in names:
            src = shutil.which(n)
            if src:
                os.symlink(src, b / n)
        return b

    def env(self, path):
        e = dict(os.environ, PATH=str(path), HOME=str(self.tmp / "home"))
        e.pop("WHISPER_CPP_MODEL", None)
        return e

    def test_without_local_tool_only_guides(self):
        self.run_cli("new", self.shelf, "--date", "2026-11-13", "--topic", "t")
        rec = self.shelf / "2026-11-13_t"
        code, out = self.run_cli("audio", rec, self.wav(), env=self.env(self.bin_dir("ffmpeg", "ffprobe", "git")))
        self.assertEqual(code, 3, out)
        self.assertIn("받아쓰기 글을 넣어 주세요", out)
        self.assertIn("brew install whisper.cpp", out)
        self.assertFalse((rec / "원본" / "받아쓰기.srt").exists())

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg 없음")
    def test_fake_local_whisper_is_called_in_korean_and_imported(self):
        self.run_cli("new", self.shelf, "--date", "2026-11-13", "--topic", "t")
        rec = self.shelf / "2026-11-13_t"
        b = self.bin_dir("ffmpeg", "ffprobe", "git")
        fake = b / "whisper-cli"
        fake.write_text("#!%s\nimport sys\na = sys.argv[1:]\nassert a[a.index('-l') + 1] == 'ko', a\n"
                        "out = a[a.index('-of') + 1] + '.srt'\nopen(out, 'w', encoding='utf-8').write("
                        "'1\\n00:00:00,000 --> 00:00:01,000\\n화자 1: 가짜 받아쓰기 한 줄입니다\\n')\n" % sys.executable,
                        encoding="utf-8")
        fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
        model = self.tmp / "ggml-large-v3-turbo.bin"
        model.write_bytes(b"x")
        code, out = self.run_cli("audio", rec, self.wav(), "--model", model, env=self.env(b))
        self.assertEqual(code, 0, out)
        self.assertIn("가짜 받아쓰기", (rec / "원본" / "받아쓰기.srt").read_text(encoding="utf-8"))
        src = (rec / "원본" / "출처.md").read_text(encoding="utf-8")
        self.assertIn("- 받아쓰기 도구: whisper.cpp", src)
        self.assertIn("- 녹음: wav · 0분 1초 · 저장소에 넣지 않음", src)
        self.assertEqual([p for p in rec.rglob("*.wav")], [])

    def test_model_search_skips_english_and_test_models(self):
        d = self.tmp / "models"
        d.mkdir()
        for n in ("ggml-base.en.bin", "for-tests-ggml-tiny.bin", "ggml-medium.bin", "ggml-small.bin"):
            (d / n).write_bytes(b"x")
        old = mt.MODEL_DIRS
        mt.MODEL_DIRS = (str(d),)
        saved = os.environ.pop("WHISPER_CPP_MODEL", None)
        try:
            self.assertEqual(Path(mt.find_model()).name, "ggml-medium.bin")
        finally:
            mt.MODEL_DIRS = old
            if saved:
                os.environ["WHISPER_CPP_MODEL"] = saved


if __name__ == "__main__":
    unittest.main()
