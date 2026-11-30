#!/usr/bin/env python3
"""R46-T022 check: nested path matching in Global/CodeKit.gitignore.
Run from the repo root:  python3 work/R46-T022/check.py
"""
import platform
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
TEMPLATE = ROOT / "Global" / "CodeKit.gitignore"

# (path, should_be_ignored, expected rule text or None)
# Suite 1: "min" is a DIRECTORY.
DIR_CASES = [
    # rules without a slash match at any depth
    ("config.codekit",       True,  "config.codekit"),
    ("a/config.codekit",     True,  "config.codekit"),
    ("a/b/config.codekit",   True,  "config.codekit"),
    ("config.codekit3",      True,  "config.codekit3"),
    ("a/b/config.codekit3",  True,  "config.codekit3"),
    # near misses that must stay visible
    ("config.codekit.bak",   False, None),
    ("config.codekit33",     False, None),
    ("myconfig.codekit",     False, None),
    # /min is anchored to the repo root
    ("min/app.js",           True,  "/min"),
    ("min/sub/app.js",       True,  "/min"),
    ("src/min/app.js",       False, None),
    ("a/b/min/app.js",       False, None),
    ("min.js",               False, None),
    ("minify/app.js",        False, None),
]

# Suite 2: "min" is a FILE (no trailing slash, so files match too).
FILE_CASES = [
    ("min",                  True,  "/min"),
    ("docs/min",             False, None),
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


def run_suite(title, cases, log):
    fails = 0
    log.append("== " + title + " ==")
    print("== " + title + " ==")
    with tempfile.TemporaryDirectory() as tmp:
        git("init", "-q", cwd=tmp)
        git("config", "core.ignorecase", "false", cwd=tmp)
        (Path(tmp) / ".gitignore").write_text(TEMPLATE.read_text())
        for rel, want_ignored, want_rule in cases:
            f = Path(tmp) / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.touch()
        for rel, want_ignored, want_rule in cases:
            ignored, line_no, rule = classify(tmp, rel)
            ok = ignored == want_ignored and (not want_ignored or rule == want_rule)
            where = "line %s: %s" % (line_no, rule) if ignored else "not ignored"
            msg = "%s  %-24s -> %s   [expected ignored=%s rule=%s]" % (
                "PASS" if ok else "FAIL", rel, where, want_ignored, want_rule)
            print(msg)
            log.append(msg)
            fails += 0 if ok else 1
        # second opinion: git status must list exactly the non-ignored files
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
    fails = run_suite("min as a directory", DIR_CASES, log)
    fails += run_suite("min as a file", FILE_CASES, log)
    log.append(git("--version", cwd=".").stdout.strip())
    log.append("python " + platform.python_version())
    log.append("RESULT: " + ("ALL PASSED" if fails == 0 else "%d FAILED" % fails))
    (HERE / "results.txt").write_text("\n".join(log) + "\n")
    print(log[-1])
    sys.exit(1 if fails else 0)


main()
