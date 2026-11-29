#!/usr/bin/env python3
"""R46-T021 check: proves what MetaProgrammingSystem.gitignore ignores.
Run from the repo root:  python3 work/R46-T021/check.py
"""
import platform
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
TEMPLATE = ROOT / "MetaProgrammingSystem.gitignore"

# (path, should_be_ignored, expected rule text or None)
FULL_TEMPLATE_CASES = [
    # workspace.xml
    ("workspace.xml",               True,  "workspace.xml"),
    ("a/b/workspace.xml",           True,  "workspace.xml"),
    ("workspace.xml.bak",           False, None),
    ("my-workspace.xml",            False, None),
    # junitvmwatcher*.properties (decided by the later, broader junit*.properties)
    ("junitvmwatcher.properties",   True,  "junit*.properties"),
    ("junitvmwatcher42.properties", True,  "junit*.properties"),
    ("sub/junitvmwatcher7.properties", True, "junit*.properties"),
    ("junitvmwatcher42.txt",        False, None),
    ("myjunitvmwatcher.properties", False, None),
    # build.properties
    ("build.properties",            True,  "build.properties"),
    ("app/build.properties",        True,  "build.properties"),
    ("build.properties.bak",        False, None),
    ("mybuild.properties",          False, None),
]

# Line 2 on its own, to prove the rule itself matches.
LINE2_ONLY_TEXT = "junitvmwatcher*.properties\n"
LINE2_ONLY_CASES = [
    ("junitvmwatcher42.properties", True,  "junitvmwatcher*.properties"),
    ("junit_other.properties",      False, None),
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
    head = r.stdout.split("\t")[0]          # ".gitignore:16:junit*.properties"
    _src, line_no, rule = head.split(":", 2)
    return (not rule.startswith("!")), int(line_no), rule


def run_suite(title, gitignore_text, cases, log):
    fails = 0
    log.append("== " + title + " ==")
    with tempfile.TemporaryDirectory() as tmp:
        git("init", "-q", cwd=tmp)
        git("config", "core.ignorecase", "false", cwd=tmp)
        (Path(tmp) / ".gitignore").write_text(gitignore_text)
        for rel, want_ignored, want_rule in cases:
            f = Path(tmp) / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.touch()
            ignored, line_no, rule = classify(tmp, rel)
            ok = ignored == want_ignored and (not want_ignored or rule == want_rule)
            where = "line %s: %s" % (line_no, rule) if ignored else "not ignored"
            msg = "%s  %-34s -> %s" % ("PASS" if ok else "FAIL", rel, where)
            msg += "   [expected ignored=%s rule=%s]" % (want_ignored, want_rule)
            print(msg)
            log.append(msg)
            fails += 0 if ok else 1
    return fails


def main():
    log = []
    fails = run_suite("full template", TEMPLATE.read_text(), FULL_TEMPLATE_CASES, log)
    fails += run_suite("line 2 alone", LINE2_ONLY_TEXT, LINE2_ONLY_CASES, log)
    log.append(git("--version", cwd=".").stdout.strip())
    log.append("python " + platform.python_version())
    log.append("RESULT: " + ("ALL PASSED" if fails == 0 else "%d FAILED" % fails))
    (HERE / "results.txt").write_text("\n".join(log) + "\n")
    print(log[-1])
    sys.exit(1 if fails else 0)


main()
