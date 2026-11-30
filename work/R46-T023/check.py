#!/usr/bin/env python3
"""R46-T023 check: negation order for *.log, Debug/, Release/
in Global/STM32CubeIDE.gitignore.
Run from the repo root:  python3 work/R46-T023/check.py
Negation lines are added ONLY in temporary test repos, never in the template.
"""
import platform
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
TEMPLATE = ROOT / "Global" / "STM32CubeIDE.gitignore"
BASE = TEMPLATE.read_text().rstrip("\n") + "\n"

# Each case: (path, should_be_ignored, expected rule text or None)
# A rule starting with "!" means Git re-included the file.

REAL_TEMPLATE = [
    ("app.log",             True,  "*.log"),
    ("a/b/app.log",         True,  "*.log"),
    ("app.log.txt",         False, None),
    ("log.txt",             False, None),
    ("Debug/notes.txt",     True,  "Debug/"),
    ("Debug/sub/notes.txt", True,  "Debug/"),
    ("src/Debug/notes.txt", True,  "Debug/"),
    ("Release/notes.txt",   True,  "Release/"),
    ("Debugger/notes.txt",  False, None),
    ("Releases/notes.txt",  False, None),
]

# Trailing slash means directories only: here Debug and Release are FILES.
AS_FILES = [
    ("Debug",   False, None),
    ("Release", False, None),
]

# 1) "!keep.log" AFTER *.log: last match wins, so keep.log is re-included.
NEGATION_AFTER = [
    ("keep.log",     False, "!keep.log"),
    ("sub/keep.log", False, "!keep.log"),
    ("other.log",    True,  "*.log"),
]

# 2) "!keep.log" BEFORE *.log: *.log is later, so it wins and the "!" does nothing.
NEGATION_BEFORE = [
    ("keep.log",  True, "*.log"),
    ("other.log", True, "*.log"),
]

# 3) Trap: Debug/ ignores the whole folder, Git never looks inside it,
#    so "!Debug/keep.txt" cannot rescue anything.
TRAP = [
    ("Debug/keep.txt",  True, "Debug/"),
    ("Debug/other.txt", True, "Debug/"),
]

# 4) Workaround: re-include the folder, ignore its contents, then rescue one file.
WORKAROUND = [
    ("Debug/keep.txt",  False, "!Debug/keep.txt"),
    ("Debug/other.txt", True,  "Debug/*"),
]

SUITES = [
    ("real template: *.log, Debug/, Release/", BASE, REAL_TEMPLATE),
    ("Debug and Release as FILES (trailing slash = directories only)", BASE, AS_FILES),
    ("negation AFTER *.log (adds: !keep.log)", BASE + "!keep.log\n", NEGATION_AFTER),
    ("negation BEFORE *.log (!keep.log put first)", "!keep.log\n" + BASE, NEGATION_BEFORE),
    ("trap: !Debug/keep.txt inside ignored folder", BASE + "!Debug/keep.txt\n", TRAP),
    ("workaround: !Debug/ then Debug/* then !Debug/keep.txt",
     BASE + "!Debug/\nDebug/*\n!Debug/keep.txt\n", WORKAROUND),
]


def git(*args, cwd):
    return subprocess.run(["git"] + list(args), cwd=cwd,
                          capture_output=True, text=True)


def classify(tmp, rel):
    """Return (ignored, line_number, rule_text) as reported by Git."""
    r = git("check-ignore", "-v", "--no-index", rel, cwd=tmp)
    if r.returncode == 1:
        return False, None, None
    if r.returncode != 0:
        raise RuntimeError("git check-ignore failed: " + r.stderr)
    head = r.stdout.split("\t")[0]
    _src, line_no, rule = head.split(":", 2)
    return (not rule.startswith("!")), int(line_no), rule


def visible_files(tmp):
    """Files Git would show as untracked (i.e. NOT ignored)."""
    r = git("status", "--porcelain", "--untracked-files=all", cwd=tmp)
    seen = set()
    for line in r.stdout.splitlines():
        if line.startswith("?? "):
            seen.add(line[3:])
    seen.discard(".gitignore")
    return seen


def run_suite(title, gitignore_text, cases, log):
    fails = 0
    header = "== " + title + " =="
    print(header)
    log.append(header)
    with tempfile.TemporaryDirectory() as tmp:
        git("init", "-q", cwd=tmp)
        git("config", "core.ignorecase", "false", cwd=tmp)
        (Path(tmp) / ".gitignore").write_text(gitignore_text)
        for rel, _ign, _rule in cases:
            f = Path(tmp) / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.touch()
        for rel, want_ignored, want_rule in cases:
            ignored, line_no, rule = classify(tmp, rel)
            ok = (ignored, rule) == (want_ignored, want_rule)
            if rule is None:
                where = "not ignored (no rule matched)"
            elif ignored:
                where = "ignored by line %s: %s" % (line_no, rule)
            else:
                where = "re-included by line %s: %s" % (line_no, rule)
            msg = "%s  %-22s -> %s   [expected ignored=%s rule=%s]" % (
                "PASS" if ok else "FAIL", rel, where, want_ignored, want_rule)
            print(msg)
            log.append(msg)
            fails += 0 if ok else 1
        want_visible = set(rel for rel, ign, _ in cases if not ign)
        got_visible = visible_files(tmp)
        ok = want_visible == got_visible
        msg = "%s  git status --porcelain lists exactly the non-ignored files" % (
            "PASS" if ok else "FAIL")
        if not ok:
            msg += "  (missing=%s extra=%s)" % (
                sorted(want_visible - got_visible), sorted(got_visible - want_visible))
        print(msg)
        log.append(msg)
        fails += 0 if ok else 1
    return fails


def main():
    log = []
    fails = 0
    for title, text, cases in SUITES:
        fails += run_suite(title, text, cases, log)
    log.append(git("--version", cwd=".").stdout.strip())
    log.append("python " + platform.python_version())
    log.append("RESULT: " + ("ALL PASSED" if fails == 0 else "%d FAILED" % fails))
    (HERE / "results.txt").write_text("\n".join(log) + "\n")
    print(log[-1])
    sys.exit(1 if fails else 0)


main()
