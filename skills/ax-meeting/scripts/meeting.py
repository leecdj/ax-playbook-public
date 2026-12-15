#!/usr/bin/env python3
"""회의 기록 — 받아쓰기 글(또는 이 맥 안에서 받아쓴 녹음)을 ICM 기록 한 장으로 만들고 확인한다.

회의 하나 = 폴더 하나(`<선반>/<YYYY-MM-DD>_<주제>/`). 선반은 고객 회의 `clients/<슬러그>/회의/`,
내부 회의 `운영/회의/`. 모양은 둘이 같다.

  python3 meeting.py new    <선반> --date 2026-11-13 --topic 디스커버리-1차 [--kind 고객|내부] [--purpose …]
  python3 meeting.py import <기록> <받아쓰기 파일> --tool macwhisper|whisper.cpp|사람|tiro|clova|기타 [--permit …]
  python3 meeting.py audio  <기록> <녹음 파일> [--model ggml-….bin] [--bin whisper-cli]
  python3 meeting.py check  <기록>
  python3 meeting.py link   <기록> [--to auto|log|board] [--dry-run]
  python3 meeting.py index  <선반>

끝 코드: 0 됨 · 1 검사 fail 또는 막음 · 2 잘못 부름 · 3 이 맥 안 받아쓰기 도구가 없음(안내만 함).
원문 · 인용 글은 터미널에 찍지 않는다(번호 · 시각 · 개수만). 터미널 글도 AI에 들어가기 때문이다.
녹음을 바깥으로 보내지 않고, 도구를 깔거나 모델을 내려받지 않는다. 표준 라이브러리만 쓴다.
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True          # 스킬 폴더(회사 저장소 본 폴더)에 __pycache__ 를 남기지 않는다
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import transcript as tr  # noqa: E402

SKILL = Path(__file__).resolve().parent.parent
TEMPLATE = SKILL / "templates" / "회의"
SHELF_TEMPLATE = SKILL / "templates" / "선반-CONTEXT.md"
GUIDE = SKILL / "받아쓰기-도구.md"
TERMS_TOOL = SKILL.parent / "ax-harvest" / "scripts" / "check_client_terms.py"

BLANK = "[빈칸]"
STATES = ("예정", "정리 중", "닫힘")
KINDS = ("고객", "내부")
TEXT_EXT = (".txt", ".srt", ".vtt", ".md")
AUDIO_EXT = (".m4a", ".mp3", ".wav", ".aac", ".flac", ".ogg", ".opus", ".mp4", ".mov", ".webm", ".caf", ".aif", ".aiff")
LOCAL_TOOLS = ("macwhisper", "whisper.cpp", "사람")
OTHER_TOOLS = ("tiro", "clova", "기타")
SECTIONS = ("정한 것", "할 일", "열린 질문", "근거 인용")
NEAR, FAR = 60, 300            # 인용 시각: 60초 안 맞음, 5분 안 경고, 그 밖 fail
NEAR_L, FAR_L = 3, 15          # 시각 없는 원문은 줄 번호로
RECORD_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})_(.+)$")
FIELD_RE = re.compile(r"^- ([^:=\n]{1,20}?):[ \t]*(.*)$", re.M)
QUOTE_RE = re.compile(r"^[“\"](?P<q>.+)[”\"]\s*\((?P<who>[^()]+?)\s+(?P<pos>%s|줄\s*\d+)\)\s*$" % tr.TS)
REF_RE = re.compile(r"\[(\d+)\]")
ITEM_RE = re.compile(r"^\s*(?:(\d+)\.|[-*])\s+(.*)$")
LONG_QUOTE_RE = re.compile(r"[“\"]([^“”\"\n]+)[”\"]")
MODEL_PREF = ("large-v3-turbo", "large-v3", "large-v2", "large", "medium", "small", "base", "tiny")
MODEL_DIRS = ("~/.cache/whisper.cpp", "~/whisper.cpp/models", "~/models", "~/Library/Application Support/whisper.cpp",
              "/opt/homebrew/share/whisper.cpp", "/opt/homebrew/share/whisper-cpp", "/usr/local/share/whisper.cpp")


class Stop(Exception):
    """사람에게 보일 까닭과 함께 멈춘다."""

    def __init__(self, msg, code=1):
        super().__init__(msg)
        self.code = code


# ── 파일 · 칸 ────────────────────────────────────────────────

def read(p):
    return Path(p).read_text(encoding="utf-8")


def write(p, text):
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    Path(p).write_text(text, encoding="utf-8")


def strip_comments(text):
    """<!-- … --> 를 지우되 줄 수는 그대로 둔다(줄 번호가 맞게)."""
    return re.sub(r"<!--.*?-->", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)


def fields(text):
    out = {}
    for k, v in FIELD_RE.findall(strip_comments(text)):
        out.setdefault(k.strip(), v.strip())
    return out


def set_field(path, key, value):
    text = read(path)
    new, n = re.subn(r"^(- %s:)[ \t]*.*$" % re.escape(key), lambda m: "%s %s" % (m.group(1), value), text, count=1, flags=re.M)
    if not n:
        raise Stop("%s 에 「- %s:」 줄이 없습니다" % (path, key))
    write(path, new)


def blank(v):
    return not v or v.strip() in (BLANK, "-", "")


def sections(text):
    """## 제목마다 (줄 번호, 줄) 목록. 첫 제목 앞은 "" 칸."""
    out, cur = {"": []}, ""
    for no, line in enumerate(strip_comments(text).splitlines(), 1):
        m = re.match(r"^##\s+(.+?)\s*$", line)
        if m:
            cur = m.group(1)
            out.setdefault(cur, [])
        elif cur is not None:
            out[cur].append((no, line))
    return out


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def safe_topic(topic):
    t = tr.nfc(topic).strip()
    t = re.sub(r"[()\[\]#?&/\\:*\"<>|—「」『』'`]", "", t)
    t = re.sub(r"\s+", "-", t)
    t = re.sub(r"-{2,}", "-", t).strip("-_.")
    if not t:
        raise Stop("주제가 비었습니다", 2)
    return t


# ── 기록 · 선반 ───────────────────────────────────────────────

class Record:
    def __init__(self, path):
        self.dir = Path(path).resolve()
        m = RECORD_RE.match(self.dir.name)
        if not m or not (self.dir / "CONTEXT.md").exists():
            raise Stop("회의 기록 폴더가 아닙니다(이름 <YYYY-MM-DD>_<주제>, 안에 CONTEXT.md): %s" % self.dir, 2)
        self.date, self.topic = m.group(1), m.group(2)
        self.shelf = self.dir.parent
        self.ctx_path = self.dir / "CONTEXT.md"
        self.minutes_path = self.dir / "회의록.md"
        self.raw_dir = self.dir / "원본"
        self.source_path = self.raw_dir / "출처.md"
        self.check_path = self.dir / "check.md"

    @property
    def ctx(self):
        return fields(read(self.ctx_path))

    @property
    def kind(self):
        k = self.ctx.get("종류", "")
        return k if k in KINDS else shelf_places(self.shelf).get("종류", "")

    def raw(self):
        found = sorted(p for p in self.raw_dir.glob("받아쓰기.*") if p.suffix.lower() in TEXT_EXT)
        return found[0] if found else None

    def people(self):
        """CONTEXT.md 「누가」: [(이름, 받아쓰기 화자 이름들)]."""
        out = []
        for _, line in sections(read(self.ctx_path)).get("누가", []):
            m = re.match(r"^\s*-\s+(.+?)\s*$", line)
            if not m or m.group(1) == BLANK:
                continue
            body = m.group(1)
            name, _, labels = body.partition("=")
            name = re.sub(r"\s*\([^)]*\)\s*$", "", name).strip()
            out.append((name, [x.strip() for x in labels.split(",") if x.strip()]))
        return out


def shelf_places(shelf):
    p = Path(shelf) / "CONTEXT.md"
    return fields(read(p)) if p.exists() else {}


def place_path(shelf, value):
    if blank(value) or value.strip() == "없음":
        return None
    return (Path(shelf) / value.strip().strip("`")).resolve()


def git_root(path):
    r = subprocess.run(["git", "-C", str(path), "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    return Path(r.stdout.strip()).resolve() if r.returncode == 0 else None


def search_up(start, names, stop=None):
    """start 에서 위로 올라가며 names 가운데 처음 있는 파일. stop(git 맨 위)을 넘지 않는다."""
    cur = Path(start).resolve()
    for _ in range(6):
        for n in names:
            if (cur / n).exists():
                return cur / n
        if stop and cur == stop or cur.parent == cur:
            break
        cur = cur.parent
    return None


def guess_kind(shelf):
    parts = Path(shelf).resolve().parts
    if "clients" in parts:
        return "고객"
    if "운영" in parts:
        return "내부"
    return None


def make_shelf(shelf, kind):
    shelf = Path(shelf).resolve()
    root, top = shelf.parent, git_root(shelf.parent) if shelf.parent.exists() else None
    log = search_up(root, ["결정/기록.md", "docs/decisions.md"], top) or root / "docs" / "decisions.md"
    todo = search_up(root, ["BACKLOG.md"], top) or root / "BACKLOG.md"
    terms = search_up(root, ["docs/회사자산/금지어.txt", "금지어.txt", "_meta/keep-out.txt"], top)
    if terms is None and kind == "고객":
        terms = root / "docs" / "회사자산" / "금지어.txt"
    rel = lambda p: os.path.relpath(p, shelf).replace(os.sep, "/") if p else "없음"
    text = read(SHELF_TEMPLATE)
    for k, v in (("<종류>", kind), ("<결정 기록>", rel(log)), ("<할 일>", rel(todo)), ("<금지어>", rel(terms))):
        text = text.replace(k, v)
    write(shelf / "CONTEXT.md", text)


# ── 회의록 읽기 ───────────────────────────────────────────────

class Quote:
    def __init__(self, n, line, text, who, pos):
        self.n, self.line, self.text, self.who, self.pos = n, line, text, who, pos


def parse_minutes(path):
    """회의록.md → 정한 것 · 할 일 · 열린 질문 · 근거 인용과 꼴 문제."""
    text = read(path)
    sec = sections(text)
    out = {"decisions": [], "todos": [], "questions": [], "quotes": [], "bad": [], "sec": sec}
    for name in SECTIONS:
        if name not in sec:
            out["bad"].append("회의록에 「## %s」 칸이 없음" % name)

    for no, line in sec.get("정한 것", []):
        m = ITEM_RE.match(line)
        if m:
            out["decisions"].append({"line": no, "text": m.group(2).strip(), "refs": [int(x) for x in REF_RE.findall(m.group(2))]})
    for no, line in sec.get("열린 질문", []):
        m = ITEM_RE.match(line)
        if m:
            out["questions"].append({"line": no, "text": m.group(2).strip(), "refs": [int(x) for x in REF_RE.findall(m.group(2))]})

    rows = [(no, l) for no, l in sec.get("할 일", []) if l.strip().startswith("|")]
    for no, line in rows[2:] if len(rows) >= 2 and re.match(r"^\|[\s:|-]+\|?\s*$", rows[1][1]) else rows:
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        out["todos"].append({"line": no, "cells": cells, "refs": [int(x) for x in REF_RE.findall(line)]})

    for no, line in sec.get("근거 인용", []):
        m = ITEM_RE.match(line)
        if not m:
            continue
        n = int(m.group(1)) if m.group(1) else None
        q = QUOTE_RE.match(m.group(2).strip())
        if n is None or not q:
            out["bad"].append("근거 인용 %s줄: 꼴이 아님. 1. \"원문 그대로\" (이름 00:12:34)" % no)
            continue
        out["quotes"].append(Quote(n, no, q.group("q"), q.group("who").strip(), q.group("pos")))
    return out


def body(item_text):
    return REF_RE.sub("", item_text).strip()


def real(items, key="text"):
    """틀 줄과 「없음」을 뺀 것."""
    out = []
    for it in items:
        t = body(it[key]) if key == "text" else body(it["cells"][0] if it["cells"] else "")
        if t and t not in (BLANK, "없음"):
            out.append(it)
    return out


# ── 검사 ─────────────────────────────────────────────────────

class Result:
    def __init__(self):
        self.fails, self.warns, self.notes = [], [], []

    @property
    def ok(self):
        return not self.fails


def check_quotes(rec, m, segs, res):
    idx = tr.Index(segs)
    timed = tr.has_times(segs)
    people = rec.people()
    names = {n for n, _ in people}
    label_of = {lab: n for n, labs in people for lab in labs}
    tally = {"ok": 0, "far": 0, "bad": 0}
    seen = set()
    for q in m["quotes"]:
        tag = "인용 %d" % q.n
        if q.n in seen:
            res.fails.append("%s: 번호가 두 번 쓰임" % tag)
        seen.add(q.n)
        if q.text.strip() == BLANK:
            tally["bad"] += 1              # 꼴 검사(check_minutes_shape)가 이미 알림
            continue
        if names and q.who not in names:
            res.fails.append("%s: 「누가」에 없는 이름(CONTEXT.md 「누가」와 같게)" % tag)
        hits, problems = tr.find_quote(idx, q.text)
        if problems:
            res.fails.extend("%s: %s" % (tag, p) for p in problems)
            tally["bad"] += 1
            continue
        if not hits:
            res.fails.append("%s: 원문에 없음(고친 말이거나 지은 말)" % tag)
            tally["bad"] += 1
            continue
        line_pos = q.pos.startswith("줄")
        if not line_pos and not timed:
            res.fails.append("%s: 원문에 시각이 없음. (이름 줄 12)처럼 줄 번호로" % tag)
            tally["bad"] += 1
            continue
        if line_pos:
            want = int(re.sub(r"\D", "", q.pos))
            best = min(hits, key=lambda h: abs(h["seg"].line - want))
            gap, near, far = abs(best["seg"].line - want), NEAR_L, FAR_L
            where, unit = "줄 %d" % best["seg"].line, "줄"
        else:
            want = tr.seconds(q.pos)
            best = min(hits, key=lambda h: abs(h["seg"].start - want) if h["seg"].start is not None else 1e9)
            if best["seg"].start is None:
                res.fails.append("%s: 찾은 자리에 시각이 없음" % tag)
                tally["bad"] += 1
                continue
            gap, near, far = abs(best["seg"].start - want), NEAR, FAR
            where, unit = tr.clock(best["seg"].start), "초"
        if gap <= near:
            tally["ok"] += 1
        elif gap <= far:
            tally["far"] += 1
            res.warns.append("%s: 적은 자리와 %d%s 어긋남(원문 %s)" % (tag, gap, unit, where))
        else:
            tally["bad"] += 1
            res.fails.append("%s: 적은 자리와 멂. 원문 %s 근처에 있음" % (tag, where))
            continue
        spk = best["seg"].speaker
        if spk and spk in label_of and label_of[spk] != q.who:
            res.warns.append("%s: 그 자리 화자는 「누가」에서 다른 사람으로 이어져 있음" % tag)
    return tally


def check_minutes_shape(m, res):
    nums = {q.n for q in m["quotes"]}
    res.fails.extend(m["bad"])
    for q in m["quotes"]:
        if q.text.strip() == BLANK:
            res.fails.append("인용 %d: 틀 그대로(원문을 옮겨 적지 않음)" % q.n)
    head = [l for _, l in m["sec"].get("", []) if l.startswith("결론:")]
    if not head or blank(head[0].split(":", 1)[1]):
        res.warns.append("결론 한 줄이 빈칸")
    for d in m["decisions"]:
        t = body(d["text"])
        if t == "없음":
            continue
        if not t or t == BLANK:
            res.fails.append("정한 것 %d줄: 틀 그대로" % d["line"])
        elif not d["refs"]:
            res.fails.append("정한 것 %d줄: 근거 번호 [n]이 없음" % d["line"])
        for r in d["refs"]:
            if r not in nums:
                res.fails.append("정한 것 %d줄: 근거 [%d]이 근거 인용에 없음" % (d["line"], r))
    for t in m["todos"]:
        cells = t["cells"]
        if body(cells[0] if cells else "") == "없음":
            continue
        if len(cells) < 3:
            res.fails.append("할 일 %d줄: 칸이 모자람(할 일 · 누가 · 언제 · 근거)" % t["line"])
            continue
        if blank(body(cells[0])):
            res.fails.append("할 일 %d줄: 틀 그대로" % t["line"])
        for i, name in ((1, "누가"), (2, "언제")):
            if not cells[i].strip():
                res.fails.append("할 일 %d줄: 「%s」 칸이 비었음. 모르면 [빈칸]" % (t["line"], name))
        if not t["refs"]:
            res.warns.append("할 일 %d줄: 근거 번호가 없음" % t["line"])
        for r in t["refs"]:
            if r not in nums:
                res.fails.append("할 일 %d줄: 근거 [%d]이 근거 인용에 없음" % (t["line"], r))
    for q in m["questions"]:
        if body(q["text"]) in ("", BLANK):
            res.fails.append("열린 질문 %d줄: 틀 그대로" % q["line"])
        for r in q["refs"]:
            if r not in nums:
                res.fails.append("열린 질문 %d줄: 근거 [%d]이 근거 인용에 없음" % (q["line"], r))
    for name, lines in m["sec"].items():
        if name == "근거 인용":
            continue
        for no, line in lines:
            for s in LONG_QUOTE_RE.findall(line):
                if len(s.split()) >= 8:
                    res.warns.append("회의록 %d줄: 따옴표 안 긴 글에 출처가 없음. 근거 인용으로 옮기기" % no)


def keep_out(rec, res):
    places = shelf_places(rec.shelf)
    terms = place_path(rec.shelf, places.get("금지어", ""))
    client = rec.kind == "고객"
    if terms is None or not terms.exists():
        (res.fails if client else res.notes).append(
            "금지어: 목록이 없음" + (". 고객 회의는 고객 이름 · 사람 이름부터 적은 목록이 있어야 함" if client else ", 건너뜀"))
        return
    if not TERMS_TOOL.exists():
        (res.fails if client else res.notes).append("금지어: 검사 도구(ax-harvest check_client_terms.py)를 못 찾음")
        return
    files = []
    for p in sorted(rec.dir.rglob("*")):
        if not p.is_file() or p == rec.check_path or p.name == ".DS_Store":
            continue
        if p.parent == rec.raw_dir and p.name.startswith("받아쓰기."):
            continue
        files.append(p)
    files += [p for p in (rec.shelf / "CONTEXT.md", rec.shelf / "_index.md") if p.exists()]
    rels = [os.path.relpath(p, rec.shelf) for p in files]
    r = subprocess.run([sys.executable, "-I", str(TERMS_TOOL), "--terms", str(terms), "--repo", str(rec.shelf), *rels],
                       capture_output=True, text=True)
    if r.returncode == 2:
        (res.fails if client else res.notes).append("금지어: 목록이 비어 검사할 수 없음")
        return
    spots = sorted({line.split(": ", 1)[0] for line in r.stdout.splitlines() if re.match(r"^[^\s].*:\d+: ", line)})
    if r.returncode == 1:
        res.fails.append("금지어 %d곳(원문 밖): %s" % (len(spots), ", ".join(spots)))
    else:
        res.notes.append("금지어: 원문 밖 0곳")


def tracked_raw(rec):
    r = subprocess.run(["git", "-C", str(rec.dir), "-c", "core.quotepath=false", "ls-files", "--", "원본"],
                       capture_output=True, text=True)
    return [l for l in r.stdout.splitlines() if "받아쓰기." in l] if r.returncode == 0 else []


def run_check(rec):
    res = Result()
    ctx = rec.ctx
    kind = rec.kind
    if ctx.get("상태") not in STATES:
        res.fails.append("CONTEXT.md 「상태」가 예정 · 정리 중 · 닫힘 가운데 하나가 아님")
    if kind not in KINDS:
        res.fails.append("CONTEXT.md 「종류」가 고객 · 내부 가운데 하나가 아님")
    if not rec.people():
        res.fails.append("CONTEXT.md 「누가」가 비었음")
    if blank(ctx.get("목적")):
        res.warns.append("CONTEXT.md 「목적」이 빈칸")
    if kind == "고객" and blank(ctx.get("AI 읽기 허락")):
        res.fails.append("고객 회의: 「AI 읽기 허락」이 빈칸. 허락이 적힌 자리, 없으면 「없음, 사람이 씀」")
    for p in rec.dir.rglob("*"):
        if p.is_file() and p.suffix.lower() in AUDIO_EXT:
            res.fails.append("녹음 파일이 기록 안에 있음(%s). 저장소에 넣지 않고 Drive 자리만 적음" % p.name)

    src = fields(read(rec.source_path)) if rec.source_path.exists() else {}
    raw = rec.raw()
    stats = {}
    if raw is None:
        res.fails.append("받아쓰기 원문이 없음(import 전)")
    else:
        want = src.get("sha256", "")
        got = sha256(raw)
        stats["sha"] = got[:12]
        if blank(want):
            res.fails.append("원본/출처.md 에 sha256 이 없음(import 로 넣지 않음)")
        elif want != got:
            res.fails.append("원문이 가져온 뒤 바뀜(sha256 다름). 원문은 고치지 않는다")
        if kind == "고객" and tracked_raw(rec):
            res.fails.append("고객 회의 원문이 git 에 들어가 있음. git rm --cached 로 빼고 원본/.gitignore 확인")
        if kind == "고객" and not blank(src.get("녹음")) and blank(ctx.get("녹음 자리(Drive)")):
            res.warns.append("녹음 자리(Drive)가 빈칸")

    m = None
    if not rec.minutes_path.exists():
        res.fails.append("회의록.md 가 없음")
    else:
        m = parse_minutes(rec.minutes_path)
        check_minutes_shape(m, res)
        if raw is not None:
            segs = tr.parse(str(raw))
            stats.update(segs=len(segs), timed=tr.has_times(segs))
            if not segs:
                res.fails.append("원문에서 글을 못 읽음")
            else:
                stats["quotes"] = check_quotes(rec, m, segs, res)
        if not m["quotes"]:
            res.fails.append("근거 인용이 하나도 없음")
    keep_out(rec, res)
    return res, m, stats, raw


def write_check(rec, res, m, stats, raw):
    lines = ["pass" if res.ok else "fail", "", "# 검사 — %s (%s)" % (rec.topic, rec.date), ""]
    if raw is not None:
        lines.append("- 원문: %s · sha256 %s · 조각 %s · %s" % (
            raw.name, stats.get("sha", "?"), stats.get("segs", "?"), "시각 있음" if stats.get("timed") else "시각 없음(줄 번호)"))
    q = stats.get("quotes")
    if q:
        lines.append("- 인용 %d: 맞음 %d · 자리 어긋남 %d · 못 씀 %d" % (sum(q.values()), q["ok"], q["far"], q["bad"]))
    if m:
        lines.append("- 정한 것 %d · 할 일 %d · 열린 질문 %d" % (
            len(real(m["decisions"])), len(real(m["todos"], "cells")), len(real(m["questions"]))))
    lines += ["- " + n for n in res.notes]
    if res.fails:
        lines += ["", "## 고칠 것", ""] + ["- " + f for f in res.fails]
    if res.warns:
        lines += ["", "## 볼 것", ""] + ["- " + w for w in res.warns]
    write(rec.check_path, "\n".join(lines) + "\n")


def check_and_write(rec, quiet=False):
    """검사하고 check.md 를 쓴다. 원문이 이 맥에 없고 지난 검사가 같은 원문으로 pass 면 그대로 둔다."""
    src = fields(read(rec.source_path)) if rec.source_path.exists() else {}
    if rec.raw() is None and not blank(src.get("sha256")) and rec.check_path.exists():
        old = read(rec.check_path)
        if old.startswith("pass") and src["sha256"][:12] in old:
            if not quiet:
                print("원문이 이 맥에 없어 지난 검사(pass, 같은 원문)를 그대로 둡니다.")
            return True
    res, m, stats, raw = run_check(rec)
    write_check(rec, res, m, stats, raw)
    write_index(rec.shelf)
    if not quiet:
        print(read(rec.check_path).rstrip())
    return res.ok


# ── 목록 ─────────────────────────────────────────────────────

def records(shelf):
    out = []
    for d in sorted(Path(shelf).iterdir(), reverse=True):
        if d.is_dir() and RECORD_RE.match(d.name) and (d / "CONTEXT.md").exists():
            out.append(Record(d))
    return out


def write_index(shelf):
    rows = ["<!-- 저절로 만든 목록(ax-meeting meeting.py index). 손으로 고치지 않는다. -->", "# 회의 목록", "",
            "| 날짜 | 주제 | 종류 | 상태 | 검사 | 정한 것 · 할 일 · 열린 질문 |", "|---|---|---|---|---|---|"]
    for rec in records(shelf):
        ctx = rec.ctx
        check = read(rec.check_path).splitlines()[0].strip() if rec.check_path.exists() else "-"
        counts = "-"
        if rec.minutes_path.exists():
            m = parse_minutes(rec.minutes_path)
            counts = "%d · %d · %d" % (len(real(m["decisions"])), len(real(m["todos"], "cells")), len(real(m["questions"])))
        rows.append("| %s | [%s](%s/회의록.md) | %s | %s | %s | %s |" % (
            rec.date, rec.topic, rec.dir.name, rec.kind or "?", ctx.get("상태", "?"), check, counts))
    write(Path(shelf) / "_index.md", "\n".join(rows) + "\n")


# ── 명령 ─────────────────────────────────────────────────────

def cmd_new(a):
    shelf = Path(a.shelf).resolve()
    places = shelf_places(shelf)
    kind = places.get("종류") if places.get("종류") in KINDS else None
    if a.kind and kind and a.kind != kind:
        raise Stop("이 선반은 %s 회의 선반입니다(--kind %s 와 다름)" % (kind, a.kind), 2)
    kind = kind or a.kind or guess_kind(shelf)
    if kind not in KINDS:
        raise Stop("고객 회의인지 내부 회의인지 모릅니다. --kind 고객 또는 --kind 내부", 2)
    try:
        datetime.date.fromisoformat(a.date)
    except ValueError:
        raise Stop("날짜는 YYYY-MM-DD: %s" % a.date, 2)
    shelf.mkdir(parents=True, exist_ok=True)
    if not (shelf / "CONTEXT.md").exists():
        make_shelf(shelf, kind)
    topic = safe_topic(a.topic)
    name = "%s_%s" % (a.date, topic)
    dest, n = shelf / name, 2
    while dest.exists():
        dest, n = shelf / ("%s_%d" % (name, n)), n + 1
    shutil.copytree(a.template or TEMPLATE, dest)
    for p in dest.rglob("*.md"):
        t = read(p).replace("<주제>", dest.name.split("_", 1)[1]).replace("<YYYY-MM-DD>", a.date).replace("<종류>", kind)
        write(p, t)
    rec = Record(dest)
    if a.purpose:
        set_field(rec.ctx_path, "목적", a.purpose)
    if kind == "내부":
        set_field(rec.ctx_path, "AI 읽기 허락", "해당 없음")
    else:
        write(rec.raw_dir / ".gitignore", "# 고객 회의 원문은 git 에 넣지 않는다(이 맥과 Drive 에만).\n받아쓰기.*\n")
    write_index(shelf)
    print("기록을 만들었습니다: %s (%s 회의, 상태 예정)" % (dest, kind))
    return 0


def do_import(rec, src, tool, permit=None, replace=False, audio_note=None):
    src = Path(src)
    if src.suffix.lower() not in TEXT_EXT:
        raise Stop("받아쓰기 글은 %s 가운데 하나여야 합니다. 녹음은 audio 명령으로" % " · ".join(TEXT_EXT), 2)
    if not src.is_file():
        raise Stop("파일이 없습니다: %s" % src, 2)
    tool = tool.lower()
    if tool not in LOCAL_TOOLS + OTHER_TOOLS:
        raise Stop("--tool 은 %s 가운데 하나" % ", ".join(LOCAL_TOOLS + OTHER_TOOLS), 2)
    kind = rec.kind
    if kind == "고객" and tool not in LOCAL_TOOLS and not permit:
        raise Stop("고객 회의 녹음은 바깥 서비스에 보내지 않습니다(D73). %s 는 녹음을 바깥 서버에서 받아씁니다. "
                   "이 맥 안 도구(MacWhisper · whisper.cpp)로 다시 받아쓰거나, 고객 허락이 적혀 있으면 "
                   "--permit \"<허락이 적힌 자리>\" 를 붙이세요." % tool)
    try:
        segs = tr.parse(str(src))
    except ValueError as e:
        raise Stop(str(e))
    if not segs:
        raise Stop("받아쓰기 글에서 읽을 줄이 없습니다")
    digest = sha256(src)
    old = rec.raw()
    history = None
    if old is not None:
        if sha256(old) == digest and old.suffix.lower() == src.suffix.lower():
            print("이미 같은 원문이 들어 있습니다. 바꾸지 않습니다.")
            return 0
        if not replace:
            raise Stop("원문은 고치지 않습니다. 다른 받아쓰기로 바꾸려면 --replace(출처.md 에 바꾼 기록이 남음)")
        history = sha256(old)[:12]
        old.unlink()
    rec.raw_dir.mkdir(exist_ok=True)
    dest = rec.raw_dir / ("받아쓰기" + src.suffix.lower())
    shutil.copyfile(src, dest)
    if kind == "고객":
        write(rec.raw_dir / ".gitignore", "# 고객 회의 원문은 git 에 넣지 않는다(이 맥과 Drive 에만).\n받아쓰기.*\n")
    speakers = len({s.speaker for s in segs if s.speaker})
    timed = tr.has_times(segs)
    if not rec.source_path.exists():
        shutil.copyfile(TEMPLATE / "원본" / "출처.md", rec.source_path)
    set_field(rec.source_path, "받아쓰기", "%s · 조각 %d · %s · 화자 표지 %d" % (
        dest.name, len(segs), "시각 있음" if timed else "시각 없음", speakers))
    set_field(rec.source_path, "받아쓰기 도구", tool + (" (허락: %s)" % permit if permit else ""))
    set_field(rec.source_path, "sha256", digest)
    set_field(rec.source_path, "가져온 날", datetime.date.today().isoformat() +
              (" · 원래 이름 %s" % src.name if kind == "내부" else ""))
    if audio_note:
        set_field(rec.source_path, "녹음", audio_note)
    if history:
        with open(rec.source_path, "a", encoding="utf-8") as f:
            f.write("- 바꿈: %s 원문 sha256 %s… → 새 원문 (%s)\n" % (datetime.date.today().isoformat(), history, tool))
    if rec.ctx.get("상태") == "예정":
        set_field(rec.ctx_path, "상태", "정리 중")
    write_index(rec.shelf)
    print("원문을 넣었습니다: 원본/%s · 조각 %d · %s · 화자 표지 %d개 · 상태 %s" % (
        dest.name, len(segs), "시각 있음" if timed else "시각 없음", speakers, rec.ctx.get("상태")))
    if not timed:
        print("시각이 없는 원문입니다. 근거 인용은 (이름 줄 12)처럼 줄 번호로 적습니다.")
    return 0


def cmd_import(a):
    return do_import(Record(a.record), a.file, a.tool, a.permit, a.replace)


def find_bin(explicit=None):
    if explicit:
        p = shutil.which(explicit) or (explicit if Path(explicit).is_file() else None)
        return p
    for n in ("whisper-cli", "whisper-cpp"):
        p = shutil.which(n)
        if p:
            return p
    return None


def find_model(explicit=None):
    if explicit:
        return str(Path(explicit).expanduser()) if Path(explicit).expanduser().is_file() else None
    env = os.environ.get("WHISPER_CPP_MODEL")
    if env and Path(env).expanduser().is_file():
        return str(Path(env).expanduser())
    found = []
    for d in MODEL_DIRS:
        dd = Path(os.path.expanduser(d))
        if dd.is_dir():
            for p in dd.glob("**/ggml-*.bin"):
                n = p.name.lower()
                if ".en" in n or "for-tests" in n or "silero" in n or "vad" in n:
                    continue          # 영어 전용 · 시험용 · 말소리 찾기 모델은 한국어 받아쓰기에 못 씀
                rank = next((i for i, k in enumerate(MODEL_PREF) if k in n), len(MODEL_PREF))
                found.append((rank, str(p)))
    return sorted(found)[0][1] if found else None


def probe(path):
    if not shutil.which("ffprobe"):
        return None
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "format=duration,format_name:stream=codec_name,sample_rate,channels",
                        "-of", "json", str(path)], capture_output=True, text=True)
    if r.returncode != 0:
        return None
    j = json.loads(r.stdout or "{}")
    st = (j.get("streams") or [{}])[0]
    dur = float(j.get("format", {}).get("duration") or 0)
    return {"dur": dur, "codec": st.get("codec_name"), "rate": st.get("sample_rate"), "ch": st.get("channels")}


def say_minutes(sec):
    sec = int(round(sec))
    return "%d시간 %d분 %d초" % (sec // 3600, sec % 3600 // 60, sec % 60) if sec >= 3600 else "%d분 %d초" % (sec // 60, sec % 60)


def cmd_audio(a):
    rec = Record(a.record)
    src = Path(a.file)
    if not src.is_file():
        raise Stop("녹음 파일이 없습니다: %s" % src, 2)
    if src.suffix.lower() not in AUDIO_EXT:
        raise Stop("녹음 파일 꼴이 아닙니다(%s)" % " · ".join(AUDIO_EXT), 2)
    info = probe(src)
    note = src.suffix.lower().lstrip(".")
    if info:
        note += " · %s" % say_minutes(info["dur"])
        print("소리: %s · %s · %sHz · %s채널" % (note, info["codec"], info["rate"], info["ch"]))
    else:
        print("소리: %s (ffprobe 가 없거나 읽지 못해 길이를 모름)" % note)
    note += " · 저장소에 넣지 않음"
    binp, model = find_bin(a.bin), find_model(a.model)
    if not binp or not model or not shutil.which("ffmpeg"):
        missing = [x for x, ok in (("whisper-cli(whisper.cpp)", binp), ("한국어를 받아쓰는 ggml 모델 파일", model),
                                   ("ffmpeg", shutil.which("ffmpeg"))) if not ok]
        print("\n이 맥 안에서 받아쓸 도구가 없습니다: %s. 받아쓰기 글을 넣어 주세요.\n" % ", ".join(missing))
        if any(Path(p).exists() for p in ("/Applications/MacWhisper.app", os.path.expanduser("~/Applications/MacWhisper.app"))):
            print("MacWhisper 가 깔려 있습니다. 앱에서 이 녹음을 한국어로 받아쓰고 SRT 로 내보낸 뒤 "
                  "`meeting.py import <기록> <파일>.srt --tool macwhisper`.\n")
        print(read(GUIDE))
        return 3
    with tempfile.TemporaryDirectory(prefix="ax-meeting-") as td:
        wav, out = Path(td) / "a.wav", Path(td) / "받아쓰기"
        r = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", str(src),
                            "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(wav)], capture_output=True, text=True)
        if r.returncode != 0:
            raise Stop("ffmpeg 가 소리를 바꾸지 못했습니다: %s" % r.stderr.strip()[-300:])
        print("받아쓰는 중(이 맥 안, %s · 모델 %s)…" % (Path(binp).name, Path(model).name))
        r = subprocess.run([binp, "-m", model, "-l", "ko", "-f", str(wav), "-osrt", "-of", str(out)],
                           capture_output=True, text=True)
        srt = out.with_suffix(".srt")
        if r.returncode != 0 or not srt.exists():
            tail = "\n".join(r.stderr.strip().splitlines()[-5:])
            raise Stop("받아쓰기가 실패했습니다(끝 코드 %d):\n%s" % (r.returncode, tail))
        return do_import(rec, srt, "whisper.cpp", replace=a.replace, audio_note=note)


def append_decisions(path, items, rec, link):
    path = Path(path)
    if not path.exists():
        write(path, "# 결정 기록\n\n## 정한 것\n\n| 날짜 | 무엇 | 근거 |\n|---|---|---|\n")
    lines = read(path).splitlines()
    start = next((i for i, l in enumerate(lines) if re.match(r"^##\s+정한 것\s*$", l)), 0)
    t0 = next((i for i in range(start, len(lines)) if lines[i].startswith("|")
               and i + 1 < len(lines) and re.match(r"^\|[\s:|-]+\|?\s*$", lines[i + 1])), None)
    added = skipped = 0
    new_lines = []
    target = link.split("#")[0]
    for it in items:
        text = body(it["text"]).replace("|", "\\|")
        if any(target in l and text in l for l in lines):
            skipped += 1
            continue
        new_lines.append((text, it))
    if t0 is None:
        out = lines + ["- %s %s ([회의 %s %s](%s))" % (rec.date, t, rec.date, rec.topic, link) for t, _ in new_lines]
    else:
        end = t0
        while end + 1 < len(lines) and lines[end + 1].startswith("|"):
            end += 1
        ncol = max(3, lines[t0].strip().strip("|").count("|") + 1)
        full = any(re.match(r"^\|\s*\d{4}-\d{2}-\d{2}\s*\|", l) for l in lines[t0:end + 1])
        day = rec.date if full else rec.date[5:]
        rows = []
        for t, _ in new_lines:
            cells = [day, t] + [""] * (ncol - 3) + ["[회의 %s %s](%s)" % (rec.date, rec.topic, link)]
            rows.append("| " + " | ".join(cells) + " |")
        out = lines[:end + 1] + rows + lines[end + 1:]
    added = len(new_lines)
    write(path, "\n".join(out) + "\n")
    return added, skipped


def append_backlog(path, todos, rec, link):
    path = Path(path)
    head = "## 회의에서 나온 할 일"
    if not path.exists():
        write(path, "# 할 일\n\n%s\n\n" % head)
    lines = read(path).splitlines()
    if head not in lines:
        lines += ["", head, ""]
    h = lines.index(head)
    end = next((i for i in range(h + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    while end > h + 1 and not lines[end - 1].strip():
        end -= 1
    target = link.split("#")[0]
    rows, skipped = [], 0
    for t in todos:
        c = t["cells"] + [""] * 3
        what = body(c[0])
        if any(target in l and what in l for l in lines):
            skipped += 1
            continue
        rows.append("- [ ] %s · %s · %s · [회의 %s %s](%s)" % (what, body(c[1]) or BLANK, body(c[2]) or BLANK, rec.date, rec.topic, link))
    if rows and end == h + 1:
        rows = [""] + rows                      # 제목 아래 빈 줄 하나
    out = lines[:end] + rows + lines[end:]
    write(path, "\n".join(out) + "\n")
    return len([r for r in rows if r]), skipped


def board_config(rec):
    top = git_root(rec.shelf)
    return search_up(rec.shelf.parent, [".claude/decision-board.json"], top)


def card_candidates(rec, items):
    decisions = []
    for it in items:
        t = body(it["text"])
        refs = " ".join("[%d]" % r for r in it["refs"])
        decisions.append({
            "id": "",
            "question": "%s, 이대로 둘까" % t,
            "context": "회의 %s %s에서 정함. 근거 인용 %s 은 회의록에." % (rec.date, rec.topic, refs),
            "options": [
                {"key": "A", "label": "회의에서 정한 대로", "summary": t, "recommended": True,
                 "reason": "회의에서 정함(근거 인용 %s)" % refs},
                {"key": "B", "label": "다시 논의", "summary": "다음 회의에서 다시 정한다"},
            ],
            "after": ["board.py close 로 결정 기록에 한 줄"],
        })
    return {"title": "회의 %s %s 카드 후보" % (rec.date, rec.topic), "from": "회의록.md#정한-것",
            "_채울것": "번호(id) · 그림(picture) · 선택지 example · risk · disproof · ask_hint 를 채우고 board.py lint 로 본 뒤 add",
            "decisions": decisions}


def cmd_link(a):
    rec = Record(a.record)
    if not check_and_write(rec, quiet=True):
        print(read(rec.check_path).rstrip())
        raise Stop("\n검사가 pass 여야 잇습니다. check.md 의 고칠 것부터.")
    m = parse_minutes(rec.minutes_path)
    decisions, todos = real(m["decisions"]), real(m["todos"], "cells")
    places = shelf_places(rec.shelf)
    log = Path(a.decisions).resolve() if a.decisions else place_path(rec.shelf, places.get("결정 기록", ""))
    todo = Path(a.backlog).resolve() if a.backlog else place_path(rec.shelf, places.get("할 일", ""))
    mode, why = a.to, "--to %s" % a.to
    if mode == "auto":
        cfg = board_config(rec)
        mode = "board" if cfg else "log"
        why = "결정판 설정 %s" % ("있음: " + str(cfg) if cfg else "없음(.claude/decision-board.json)")
    report = ["정한 것 → %s (%s)" % ("카드 후보" if mode == "board" else "결정 기록", why)]
    if decisions:
        if mode == "board":
            out = rec.dir / "카드후보.json"
            if not a.dry_run:
                write(out, json.dumps(card_candidates(rec, decisions), ensure_ascii=False, indent=2) + "\n")
            report.append("정한 것 %d개 → 카드 후보 %s (decision-brief 결정판으로)" % (len(decisions), out.name))
        elif log is None:
            raise Stop("선반 CONTEXT.md 에 「결정 기록」 자리가 없습니다", 2)
        else:
            link = os.path.relpath(rec.minutes_path, log.parent).replace(os.sep, "/") + "#정한-것"
            if a.dry_run:
                report.append("정한 것 %d개 → %s (해 보기만)" % (len(decisions), log))
            else:
                n, s = append_decisions(log, decisions, rec, link)
                report.append("정한 것 → %s: 새 줄 %d · 이미 있던 줄 %d" % (log, n, s))
    if todos:
        if todo is None:
            raise Stop("선반 CONTEXT.md 에 「할 일」 자리가 없습니다", 2)
        link = os.path.relpath(rec.minutes_path, todo.parent).replace(os.sep, "/") + "#할-일"
        if a.dry_run:
            report.append("할 일 %d개 → %s (해 보기만)" % (len(todos), todo))
        else:
            n, s = append_backlog(todo, todos, rec, link)
            report.append("할 일 → %s: 새 줄 %d · 이미 있던 줄 %d" % (todo, n, s))
    if not a.dry_run:
        set_field(rec.ctx_path, "상태", "닫힘")
        check_and_write(rec, quiet=True)
    if len(report) == 1:
        report.append("이을 정한 것 · 할 일이 없습니다.")
    print("\n".join(report))
    print("상태: %s" % ("그대로(해 보기만)" if a.dry_run else "닫힘"))
    return 0


def cmd_check(a):
    return 0 if check_and_write(Record(a.record)) else 1


def cmd_index(a):
    write_index(a.shelf)
    print("목록을 다시 만들었습니다: %s" % (Path(a.shelf) / "_index.md"))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="회의를 ICM 기록 한 장으로: 원문 그대로 · 회의록 · 검사 · 잇기.")
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("new", help="틀을 복사해 회의 기록을 만든다(상태 예정)")
    p.add_argument("shelf", help="회의 선반: clients/<슬러그>/회의 또는 운영/회의")
    p.add_argument("--date", required=True, help="YYYY-MM-DD")
    p.add_argument("--topic", required=True, help="짧은 주제(고객 이름 · 사람 이름 없이)")
    p.add_argument("--kind", choices=KINDS, help="선반이 처음일 때만. 경로에 clients · 운영 이 있으면 저절로")
    p.add_argument("--purpose", help="목적 한 줄")
    p.add_argument("--template", help="다른 틀 폴더(기본: 스킬 templates/회의)")
    p = sp.add_parser("import", help="받아쓰기 글을 원본/에 그대로 넣는다(상태 정리 중)")
    p.add_argument("record")
    p.add_argument("file", help="txt · srt · vtt · md")
    p.add_argument("--tool", required=True, help="받아쓴 도구: " + ", ".join(LOCAL_TOOLS + OTHER_TOOLS))
    p.add_argument("--permit", help="고객 회의를 바깥 서비스로 받아썼을 때, 고객 허락이 적힌 자리")
    p.add_argument("--replace", action="store_true", help="이미 있는 원문을 다른 받아쓰기로 바꿈(기록이 남음)")
    p = sp.add_parser("audio", help="녹음을 이 맥 안 whisper.cpp 로 받아써 넣는다. 도구가 없으면 안내만")
    p.add_argument("record")
    p.add_argument("file", help="m4a · mp3 · wav …")
    p.add_argument("--model", help="ggml 모델 파일(기본: WHISPER_CPP_MODEL 또는 흔한 자리에서 찾음)")
    p.add_argument("--bin", help="whisper-cli 경로")
    p.add_argument("--replace", action="store_true")
    p = sp.add_parser("check", help="인용 · 금지어 · 원문 · 꼴을 보고 check.md 를 쓴다")
    p.add_argument("record")
    p = sp.add_parser("link", help="정한 것은 결정 기록(또는 카드 후보), 할 일은 할 일 목록에 한 줄씩 링크로. 상태 닫힘")
    p.add_argument("record")
    p.add_argument("--to", choices=("auto", "log", "board"), default="auto",
                   help="auto: 결정판 설정(.claude/decision-board.json)이 있으면 board, 없으면 log")
    p.add_argument("--decisions", help="결정 기록 파일(기본: 선반 CONTEXT.md)")
    p.add_argument("--backlog", help="할 일 파일(기본: 선반 CONTEXT.md)")
    p.add_argument("--dry-run", action="store_true")
    p = sp.add_parser("index", help="선반 _index.md 를 다시 만든다")
    p.add_argument("shelf")
    a = ap.parse_args(argv)
    try:
        return {"new": cmd_new, "import": cmd_import, "audio": cmd_audio, "check": cmd_check,
                "link": cmd_link, "index": cmd_index}[a.cmd](a)
    except Stop as e:
        print(str(e), file=sys.stderr)
        return e.code


if __name__ == "__main__":
    sys.exit(main())
