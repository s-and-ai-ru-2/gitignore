#!/usr/bin/env python3
"""R46-T024 check: directories vs files for *.d, *.o, *.ko in C.gitignore.
Run from the repo root:  python3 work/R46-T024/check.py
Experiment rule files are used ONLY in temporary repos, never in the template.
"""
import platform
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
TEMPLATE = ROOT / "C.gitignore"
BASE = TEMPLATE.read_text()

# (path, should_be_ignored, expected rule text or None)

# Names created as plain FILES. (No slash at the end of the rule = files match.)
REAL_FILES = [
    ("build.o", True, "*.o"),
    ("src/build.o", True, "*.o"),
    ("build.ko", True, "*.ko"),
    ("build.d", True, "*.d"),
    ("build.o.txt", False, None),
    ("build.ko.txt", False, None),
    ("build.d.txt", False, None),
    ("main.c", False, None),
    ("App.dSYM", False, None),
]

# The same kind of names created as DIRECTORIES holding one file each.
REAL_DIRS = [
    ("build.o/x.txt", True, "*.o"),
    ("build.ko/x.txt", True, "*.ko"),
    ("build.d/x.txt", True, "*.d"),
    ("conf.d/app.conf", True, "*.d"),
    ("etc/conf.d/app.conf", True, "*.d"),
    ("App.dSYM/Contents/info.txt", True, "*.dSYM/"),
    ("objects/x.txt", False, None),
    ("build.dx/x.txt", False, None),
]

# Experiment 1: rule WITHOUT trailing slash, file and directory both match.
MINI_NO_SLASH = [
    ("lib.o", True, "*.o"),
    ("build.o/x.txt", True, "*.o"),
    ("main.c", False, None),
]

# Experiment 2: rule WITH trailing slash, only the directory matches.
MINI_SLASH = [
    ("lib.o", False, None),
    ("build.o/x.txt", True, "*.o/"),
    ("main.c", False, None),
]

SUITES = [
    ("real template: names as FILES", BASE, REAL_FILES),
    ("real template: names as DIRECTORIES", BASE, REAL_DIRS),
    ("experiment: rule *.o (no trailing slash)", "*.o\n", MINI_NO_SLASH),
    ("experiment: rule *.o/ (trailing slash)", "*.o/\n", MINI_SLASH),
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
            where = ("ignored by line %s: %s" % (line_no, rule)
                     if ignored else "not ignored")
            msg = "%s  %-28s -> %s   [expected ignored=%s rule=%s]" % (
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
