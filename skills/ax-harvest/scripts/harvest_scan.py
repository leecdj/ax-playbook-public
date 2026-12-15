#!/usr/bin/env python3
"""거두기 훑기 — 지난번 거둔 뒤 고객 폴더에 새로 생긴 것을 한 장으로 모은다.

읽기만 한다(`--write-marker` 를 줄 때만 거둔 지점 파일 하나를 쓴다). 고객 폴더에서 돌린다.
보고서에는 고객 말이 그대로 들어 있으므로 고객 폴더 안에만 둔다. 회사 저장소로 옮기지 않는다.

  python3 harvest_scan.py                                  # 화면에 보고서
  python3 harvest_scan.py --out docs/회사자산/거두기-2026-03-09.md
  python3 harvest_scan.py --company ~/<회사 저장소>   # 스킬 원본과 사본 어긋남도 봄
  python3 harvest_scan.py --skip-empty --out …             # 예약 실행: 새 것이 없으면 쓰지 않는다
  python3 harvest_scan.py --write-marker                   # 다 거둔 뒤, 거둔 지점을 지금으로

모으는 것: 결정 기록의 새 줄(뒤집힌 것 표시) · 사용자가 고쳐 준 것(자동 메모리) · main 병합 ·
새 설계 문서와 규칙 파일 · 일꾼 끝 보고 · 스킬 어긋남.
표준 라이브러리만 쓴다.
"""
import argparse
import datetime
import filecmp
import json
import os
import re
import subprocess
import sys

MARKER = "docs/회사자산/거둔-지점.json"
DECISIONS = "docs/decisions.md"
REVERSED = ("바뀜", "바로잡음", "뒤집", "뺐다", "뺀다", "거둠", "철회", "~~")
WATCH = ("CLAUDE.md", ".claude", "docs/superpowers", "scripts", "tests")
SKIP_NAMES = {"_versions", ".DS_Store", "__pycache__"}
TABLE_HEAD = "| 새로 배운 것 | 갈래 | 보낼 곳 | 넣을 문장 | 확인 |"
DESTINATIONS = ("회사 스킬", "새 고객 틀", "플레이북", "세컨드 브레인 초안", "고객 폴더에 남김")   # 결정판 D127 A
SB_HEAD = "| 한 줄 명제 | 언제 필요한가 | 겹치는 노트 | 본 곳 |"


def git(repo, *args):
    """git 출력. 실패하면 빈 문자열(가지가 없거나 저장소가 아닐 때 보고서가 죽지 않게)."""
    r = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


# ── 거둔 지점 ──────────────────────────────────────────────────────────────
def load_marker(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def write_marker(path, commit, when, note=""):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    old = load_marker(path) or {}
    history = old.get("history", [])
    if old.get("commit"):
        history.append({"commit": old["commit"], "date": old.get("date", "")})
    data = {"commit": commit, "date": when, "note": note, "history": history[-20:]}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def marker_ts(marker):
    if not marker or not marker.get("date"):
        return 0.0
    try:
        return datetime.datetime.fromisoformat(marker["date"]).timestamp()
    except ValueError:
        return 0.0


# ── 결정 기록 ──────────────────────────────────────────────────────────────
def _row(line):
    """결정 줄이면 글, 아니면 None. 표의 머리 · 구분 줄과 빈 줄은 뺀다."""
    s = line.strip()
    if s.startswith("|"):
        cells = [c.strip() for c in s.strip("|").split("|")]
        if not cells or all(set(c) <= set("-: ") for c in cells):
            return None
        if cells[0] in ("날짜", "무엇", "") and len(cells) > 1 and cells[1] in ("무엇", "근거", "결정"):
            return None
        return s
    if s.startswith("- ") and len(s) > 4:
        return s
    return None


def _kind(text):
    return "뒤집힌 것" if any(w in text for w in REVERSED) else "새 결정"


def new_decision_rows(repo, since, path=DECISIONS):
    """거둔 지점 뒤에 더해지거나 고쳐진 결정 줄(커밋 전 줄 포함). since 가 없으면 지금 있는 줄 전부."""
    lines = []
    if since:
        diff = git(repo, "diff", "-U0", since, "--", path)      # 작업 폴더와 견준다: 커밋 전 줄도 본다
        lines = [l[1:] for l in diff.splitlines() if l.startswith("+") and not l.startswith("+++")]
    else:
        try:
            with open(os.path.join(repo, path), encoding="utf-8") as f:
                lines = f.read().splitlines()
        except OSError:
            return []
    rows = []
    for l in lines:
        text = _row(l)
        if text:
            rows.append({"text": text, "kind": _kind(text)})
    return rows


def uncommitted(repo, path=DECISIONS):
    """결정 기록에 커밋 전 고침이 있는가."""
    return bool(git(repo, "status", "--porcelain", "--", path))


# ── 자동 메모리 ────────────────────────────────────────────────────────────
def memory_dir_for(main_checkout):
    slug = re.sub(r"[^A-Za-z0-9]", "-", os.path.abspath(main_checkout))
    return os.path.join(os.path.expanduser("~"), ".claude", "projects", slug, "memory")


def main_checkout(repo):
    """워크트리에서 돌려도 본 폴더를 찾는다(메모리는 본 폴더 이름으로 쌓인다)."""
    common = git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir")
    return os.path.dirname(common) if common else os.path.abspath(repo)


def _description(path):
    try:
        with open(path, encoding="utf-8") as f:
            head = f.read(2000)
    except OSError:
        return ""
    m = re.search(r"^description:\s*(.+)$", head, re.M)
    return m.group(1).strip() if m else ""


def changed_memory(memory_dir, since_ts):
    """거둔 지점 뒤에 생기거나 고쳐진 메모리. 폴더가 없으면 None(0개와 구분한다)."""
    if not memory_dir or not os.path.isdir(memory_dir):
        return None
    out = []
    for name in sorted(os.listdir(memory_dir)):
        p = os.path.join(memory_dir, name)
        if not name.endswith(".md") or name == "MEMORY.md" or not os.path.isfile(p):
            continue
        mt = os.path.getmtime(p)
        if mt > since_ts:
            out.append({"name": name[:-3], "mtime": mt, "description": _description(p)})
    return out


# ── 병합 · 문서 · 노트 ─────────────────────────────────────────────────────
def merges(repo, since, branch="main"):
    if not git(repo, "rev-parse", "--verify", "--quiet", branch):
        branch = "HEAD"
    rng = f"{since}..{branch}" if since else branch
    out = git(repo, "log", "--merges", "--first-parent", "--date=short", "--format=%h %ad %s", rng)
    return [l for l in out.splitlines() if l.strip()]


def changed_docs(repo, since):
    """규칙 파일 · 훅 · 설계 문서는 바뀐 것 전부, 코드와 시험은 새 파일만."""
    if not since:
        return []
    out = git(repo, "-c", "core.quotepath=false", "diff", "--name-status", since, "--", *WATCH)
    rows = []
    for l in out.splitlines():
        parts = l.split("\t")
        if len(parts) < 2:
            continue
        status, path = parts[0][0], parts[-1]
        if path.startswith(("scripts/", "tests/")) and status != "A":
            continue
        rows.append({"status": {"A": "새 파일", "M": "고침", "D": "지움", "R": "옮김"}.get(status, status),
                     "path": path})
    return rows


def new_notes(notes_dir, since_ts):
    if not notes_dir or not os.path.isdir(notes_dir):
        return None
    out = []
    for name in sorted(os.listdir(notes_dir)):
        p = os.path.join(notes_dir, name)
        if name.endswith(".md") and os.path.isfile(p) and os.path.getmtime(p) > since_ts:
            out.append(name)
    return out


# ── 스킬 원본과 사본 ───────────────────────────────────────────────────────
def _files(root):
    got = {}
    for base, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_NAMES]
        for f in files:
            if f not in SKIP_NAMES:
                full = os.path.join(base, f)
                got[os.path.relpath(full, root)] = full
    return got


def skill_drift(skills_dir, company):
    """회사 저장소 skills/ 의 스킬마다: 같음 · 다름 · 안 깔림 · 바로가기."""
    src = os.path.join(company, "skills")
    if not skills_dir or not os.path.isdir(src):
        return None
    out = []
    for name in sorted(os.listdir(src)):
        a = os.path.join(src, name)
        b = os.path.join(skills_dir, name)
        if not os.path.isdir(a) or name in SKIP_NAMES:
            continue
        if os.path.islink(b) and os.path.realpath(b) == os.path.realpath(a):
            out.append({"name": name, "state": "바로가기", "files": []})
            continue
        if not os.path.isdir(b):
            out.append({"name": name, "state": "안 깔림", "files": []})
            continue
        fa, fb = _files(a), _files(b)
        diff = sorted(k for k in set(fa) | set(fb)
                      if k not in fa or k not in fb or not filecmp.cmp(fa[k], fb[k], shallow=False))
        newer = ""
        if diff:
            ta = max((os.path.getmtime(fa[k]) for k in diff if k in fa), default=0)
            tb = max((os.path.getmtime(fb[k]) for k in diff if k in fb), default=0)
            newer = "회사 저장소 쪽이 나중" if ta > tb else "깔린 쪽이 나중"
        out.append({"name": name, "state": "다름" if diff else "같음", "files": diff, "newer": newer})
    return out


# ── 보고서 ─────────────────────────────────────────────────────────────────
def build_report(repo, marker, memory_dir, notes_dir, company, skills_dir):
    since = (marker or {}).get("commit")
    ts = marker_ts(marker)
    return {
        "repo": os.path.basename(os.path.abspath(repo)),
        "head": git(repo, "rev-parse", "--short", "HEAD"),
        "marker": marker,
        "rows": new_decision_rows(repo, since),
        "uncommitted": uncommitted(repo),
        "memory": changed_memory(memory_dir, ts),
        "memory_dir": memory_dir,
        "merges": merges(repo, since),
        "docs": changed_docs(repo, since),
        "notes": new_notes(notes_dir, ts),
        "drift": skill_drift(skills_dir, company) if company else None,
    }


def nothing_new(r):
    """거둔 지점 뒤로 새 것이 하나도 없는가(끝 보고와 스킬 어긋남은 세지 않는다)."""
    return not (r["rows"] or r["memory"] or r["merges"] or r["docs"])


def _count(v):
    return "모름" if v is None else str(len(v))


def render(r):
    today = datetime.date.today().isoformat()
    rows = r["rows"]
    rev = [x for x in rows if x["kind"] == "뒤집힌 것"]
    new = [x for x in rows if x["kind"] == "새 결정"]
    L = [f"# 거두기 보고 — {today}", ""]
    if r["marker"]:
        L.append(f"지난번 거둔 지점: `{r['marker'].get('commit', '')[:8]}` · {r['marker'].get('date', '')}")
    else:
        L.append("**첫 거두기입니다.** 거둔 지점이 없어 결정 기록의 지금 줄 전부와 메모리 전부를 봅니다.")
    L += [f"지금: `{r['head']}`" + (" + 결정 기록의 커밋 전 줄(같이 보았습니다)" if r.get("uncommitted") else ""), "",
          "이 보고서에는 고객 말이 그대로 들어 있습니다. 고객 폴더 안에만 둡니다.", "",
          "## 한눈에", "",
          f"- 새 결정 {len(new)} · 뒤집힌 것 {len(rev)}",
          f"- 사용자가 고쳐 준 것(메모리) {_count(r['memory'])}",
          f"- main 병합 {len(r['merges'])} · 바뀐 규칙 · 설계 · 새 도구 {len(r['docs'])}",
          f"- 일꾼 끝 보고 {_count(r['notes'])}", ""]
    if r["memory"] is None:
        L += [f"메모리 폴더를 찾지 못했습니다(`{r['memory_dir']}`). `--memory-dir` 로 알려 주세요.", ""]

    L += ["## 뒤집힌 것(먼저 봅니다)", ""]
    L += [f"- {x['text']}" for x in rev] or ["없음"]
    L += ["", "## 새 결정", ""]
    L += [f"- {x['text']}" for x in new] or ["없음"]
    L += ["", "## 사용자가 고쳐 준 것", ""]
    if r["memory"]:
        L += [f"- `{m['name']}` — {m['description'] or '(설명 없음)'}" for m in r["memory"]]
    else:
        L.append("없음" if r["memory"] is not None else "모름")
    L += ["", "## main 병합", ""]
    L += [f"- {m}" for m in r["merges"]] or ["없음"]
    L += ["", "## 바뀐 규칙 · 설계 · 새 도구", ""]
    L += [f"- {d['status']}: `{d['path']}`" for d in r["docs"]] or ["없음"]
    if r["notes"] is not None:
        L += ["", "## 일꾼 끝 보고", ""]
        L += [f"- {n}" for n in r["notes"]] or ["없음"]
    if r["drift"] is not None:
        bad = [d for d in r["drift"] if d["state"] in ("다름", "안 깔림")]
        L += ["", "## 스킬 원본과 사본", ""]
        if bad:
            for d in bad:
                tail = f" — {', '.join(d['files'])} ({d.get('newer', '')})" if d["files"] else ""
                L.append(f"- `{d['name']}`: {d['state']}{tail}")
        else:
            L.append("어긋난 것 없음")
    L += ["", "## 제안(거두는 사람이 채웁니다)", "",
          "위 줄을 하나씩 보고 채웁니다. 갈래와 보낼 곳은 `ax-harvest` 스킬의 표를 따릅니다.",
          "보낼 곳은 다섯 가운데 고릅니다: " + " · ".join(DESTINATIONS) + ".",
          "넣을 문장에는 고객 이름 · 사람 · 업체 · 건 번호 · 금액 · 경로를 쓰지 않습니다.", "",
          TABLE_HEAD, "|---|---|---|---|---|", "| | | | | |", "",
          "## 세컨드 브레인 초안 후보", "",
          "어느 프로젝트에서나 참인 개발 교훈만 적습니다. 여기 적는 것은 후보이고, 실제로 넣는 것은 사용자가 결정판에서 고른 뒤입니다.",
          "먼저 세컨드 브레인의 정식 노트와 받은편지함 제목을 보고, 겹치면 새로 쓰지 않고 그 노트 이름을 적습니다.", "",
          SB_HEAD, "|---|---|---|---|", "| | | | |", "",
          "## 옮기지 않는 것과 까닭", "", "- ", ""]
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="거두기 훑기: 지난번 거둔 뒤 새로 생긴 것을 모은다.")
    ap.add_argument("--repo", default=".", help="고객 저장소(기본: 지금 폴더)")
    ap.add_argument("--marker", help=f"거둔 지점 파일(기본: <repo>/{MARKER})")
    ap.add_argument("--memory-dir", help="자동 메모리 폴더(기본: 본 폴더 이름에서 찾음)")
    ap.add_argument("--notes-dir", help="일꾼 끝 보고가 쌓이는 폴더")
    ap.add_argument("--company", help="회사 저장소. 주면 스킬 원본과 사본을 견준다")
    ap.add_argument("--skills-dir", default=os.path.expanduser("~/.claude/skills"))
    ap.add_argument("--out", help="보고서를 쓸 파일(고객 폴더 안)")
    ap.add_argument("--skip-empty", action="store_true", help="새 것이 없으면 보고서를 쓰지 않는다(예약 실행용)")
    ap.add_argument("--write-marker", action="store_true", help="거둔 지점을 지금 HEAD 로 적는다")
    ap.add_argument("--note", default="", help="거둔 지점에 남길 한 줄")
    a = ap.parse_args(argv)

    repo = os.path.abspath(a.repo)
    if not git(repo, "rev-parse", "--git-dir"):
        print(f"git 저장소가 아닙니다: {repo}", file=sys.stderr)
        return 2
    marker_path = a.marker or os.path.join(repo, MARKER)

    if a.write_marker:
        head = git(repo, "rev-parse", "HEAD")
        write_marker(marker_path, head, datetime.datetime.now().isoformat(timespec="seconds"), a.note)
        print(f"거둔 지점을 적었습니다: {marker_path} ({head[:8]})")
        return 0

    memory_dir = a.memory_dir or memory_dir_for(main_checkout(repo))
    company = os.path.expanduser(a.company) if a.company else None
    report = build_report(repo, load_marker(marker_path), memory_dir, a.notes_dir, company, a.skills_dir)
    if a.skip_empty and nothing_new(report):
        print("새 것 없음: 지난번 거둔 뒤로 결정 · 메모리 · 병합 · 규칙이 바뀌지 않았습니다. 보고서를 쓰지 않습니다.")
        return 0
    text = render(report)
    if a.out:
        out = os.path.abspath(a.out)
        if not out.startswith(repo + os.sep):
            print("보고서는 고객 폴더 안에만 씁니다(고객 말이 들어 있습니다).", file=sys.stderr)
            return 2
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"보고서: {out}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
