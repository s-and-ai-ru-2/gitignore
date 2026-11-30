#!/usr/bin/env python3
"""R46-T025 check: already-tracked files vs ignore rules in Rust.gitignore
(debug, target, **/*.rs.bk).
Run from the repo root:  python3 work/R46-T025/check.py
Everything happens in temporary repos; the template is only read.
"""
import platform
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
TEMPLATE = ROOT / "Rust.gitignore"
BASE = TEMPLATE.read_text()


class Report:
    def __init__(self):
        self.lines = []
        self.fails = 0

    def say(self, msg):
        print(msg)
        self.lines.append(msg)

    def check(self, name, cond, detail=""):
        msg = "%s  %s" % ("PASS" if cond else "FAIL", name)
        if detail:
            msg += "   [%s]" % detail
        self.say(msg)
        if not cond:
            self.fails += 1


def git(*args, cwd):
    return subprocess.run(["git"] + list(args), cwd=cwd,
                          capture_output=True, text=True)


def put(root, rel, text="x\n"):
    f = Path(root) / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text)


def new_repo(tmp):
    git("init", "-q", cwd=tmp)
    for k, v in (("core.ignorecase", "false"), ("user.name", "Check"),
                 ("user.email", "check@example.com"), ("commit.gpgsign", "false")):
        git("config", k, v, cwd=tmp)


def classify(tmp, rel):
    """Return (ignored, line_number, rule_text) using --no-index."""
    r = git("check-ignore", "-v", "--no-index", rel, cwd=tmp)
    if r.returncode == 1:
        return False, None, None
    if r.returncode != 0:
        raise RuntimeError("git check-ignore failed: " + r.stderr)
    head = r.stdout.split("\t")[0]
    _src, line_no, rule = head.split(":", 2)
    return (not rule.startswith("!")), int(line_no), rule


def visible_files(tmp):
    r = git("status", "--porcelain", "--untracked-files=all", cwd=tmp)
    seen = set()
    for line in r.stdout.splitlines():
        if line.startswith("?? "):
            seen.add(line[3:])
    seen.discard(".gitignore")
    return seen


# (path, should_be_ignored, expected rule text or None)
DIRS_AND_FILES = [
    ("target/new.txt",    True,  "target"),
    ("src/target/x.txt",  True,  "target"),
    ("debug/x.txt",       True,  "debug"),
    ("src/debug/mod.rs",  True,  "debug"),
    ("main.rs.bk",        True,  "**/*.rs.bk"),
    ("src/lib.rs.bk",     True,  "**/*.rs.bk"),
    ("a/b/c.rs.bk",       True,  "**/*.rs.bk"),
    ("main.rs",           False, None),
    ("main.rs.bk.txt",    False, None),
    ("targets/x.txt",     False, None),
    ("mytarget/x.txt",    False, None),
    ("debugger/x.txt",    False, None),
]

# Same rules, but the names are plain FILES (no slash, so files match too).
AS_FILES = [
    ("target",     True, "target"),
    ("debug",      True, "debug"),
    ("sub/target", True, "target"),
]


def run_suite(report, title, cases):
    report.say("== " + title + " ==")
    with tempfile.TemporaryDirectory() as tmp:
        new_repo(tmp)
        put(tmp, ".gitignore", BASE)
        for rel, _i, _r in cases:
            put(tmp, rel)
        for rel, want_ignored, want_rule in cases:
            ignored, line_no, rule = classify(tmp, rel)
            ok = (ignored, rule) == (want_ignored, want_rule)
            where = ("ignored by line %s: %s" % (line_no, rule)
                     if ignored else "not ignored")
            report.check("%-18s -> %s" % (rel, where), ok,
                         "expected ignored=%s rule=%s" % (want_ignored, want_rule))
        want_visible = set(rel for rel, ign, _ in cases if not ign)
        got_visible = visible_files(tmp)
        report.check("git status --porcelain lists exactly the non-ignored files",
                     want_visible == got_visible,
                     "missing=%s extra=%s" % (sorted(want_visible - got_visible),
                                              sorted(got_visible - want_visible)))


def tracked_scenario(report):
    report.say("== already-tracked file: committed BEFORE the ignore rule exists ==")
    with tempfile.TemporaryDirectory() as tmp:
        new_repo(tmp)
        put(tmp, "target/tracked.txt", "v1\n")
        put(tmp, "src/main.rs", "fn main() {}\n")
        git("add", "-A", cwd=tmp)
        r = git("commit", "-q", "-m", "before gitignore", cwd=tmp)
        report.check("setup: tracked files committed before any .gitignore",
                     r.returncode == 0, r.stderr.strip())

        put(tmp, ".gitignore", BASE)          # rules appear AFTER the commit
        put(tmp, "target/new.txt", "new\n")   # brand-new file under target/

        ign, line_no, rule = classify(tmp, "target/tracked.txt")
        report.check("rule matches the tracked file (check-ignore --no-index)",
                     ign and rule == "target", "line %s: %s" % (line_no, rule))
        ign, line_no, rule = classify(tmp, "target/new.txt")
        report.check("rule matches the new file (check-ignore --no-index)",
                     ign and rule == "target", "line %s: %s" % (line_no, rule))

        r = git("check-ignore", "-v", "target/tracked.txt", cwd=tmp)
        report.check("without --no-index Git reports the tracked file as NOT ignored (exit 1)",
                     r.returncode == 1 and r.stdout.strip() == "",
                     "exit=%s" % r.returncode)

        ls = git("ls-files", "target", cwd=tmp).stdout.split()
        report.check("git ls-files: tracked file is still tracked, new file is not",
                     "target/tracked.txt" in ls and "target/new.txt" not in ls,
                     "ls-files=%s" % ls)

        with open(Path(tmp) / "target/tracked.txt", "a") as f:
            f.write("v2\n")
        st = git("status", "--porcelain", cwd=tmp).stdout.splitlines()
        report.check("edit to tracked file shows as modified despite the rule",
                     " M target/tracked.txt" in st, "status=%s" % st)
        report.check("new ignored file never appears in status",
                     not any("target/new.txt" in line for line in st))

        r = git("rm", "--cached", "-q", "target/tracked.txt", cwd=tmp)
        report.check("fix: git rm --cached succeeds", r.returncode == 0, r.stderr.strip())
        st = git("status", "--porcelain", cwd=tmp).stdout.splitlines()
        report.check("fix: status shows a staged deletion", "D  target/tracked.txt" in st,
                     "status=%s" % st)
        report.check("fix: the file still exists on disk",
                     (Path(tmp) / "target/tracked.txt").exists())
        r = git("commit", "-q", "-m", "stop tracking target", cwd=tmp)
        report.check("fix: commit the untracking", r.returncode == 0, r.stderr.strip())
        st = git("status", "--porcelain", cwd=tmp).stdout.splitlines()
        report.check("after untracking, nothing under target/ shows in status",
                     not any("target" in line for line in st), "status=%s" % st)
        ls = git("ls-files", "target", cwd=tmp).stdout.split()
        report.check("after untracking, git ls-files no longer lists target/ files",
                     ls == [], "ls-files=%s" % ls)
        r = git("check-ignore", "-v", "target/tracked.txt", cwd=tmp)
        report.check("after untracking, the rule applies even without --no-index (exit 0)",
                     r.returncode == 0 and "target" in r.stdout,
                     "exit=%s %s" % (r.returncode, r.stdout.strip()))


def main():
    report = Report()
    run_suite(report, "real template: names as directories and rustfmt backups", DIRS_AND_FILES)
    run_suite(report, "real template: debug/target as plain FILES", AS_FILES)
    tracked_scenario(report)
    report.say(git("--version", cwd=".").stdout.strip())
    report.say("python " + platform.python_version())
    report.say("RESULT: " + ("ALL PASSED" if report.fails == 0
                             else "%d FAILED" % report.fails))
    (HERE / "results.txt").write_text("\n".join(report.lines) + "\n")
    sys.exit(1 if report.fails else 0)


main()
