#!/usr/bin/env python3
"""Tracked-vs-untracked and fixture checks for JBoss.gitignore (R46-T045)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

REPO_ROOT = Path(__file__).resolve().parents[2]
TEMPLATE_PATH = REPO_ROOT / "JBoss.gitignore"
RESULTS_PATH = Path(__file__).resolve().parent / "results.txt"


@dataclass(frozen=True)
class Fixture:
    path: str
    expected_ignored: bool
    expected_pattern: str | None
    note: str


MATCHING_PATHS: tuple[str, ...] = (
    "jboss/server/all/deploy/project.ext",
    "jboss/server/default/deploy/project.ext",
    "jboss/server/minimal/deploy/project.ext",
)

UNTRACKED_FIXTURES: tuple[Fixture, ...] = (
    Fixture(
        "jboss/server/all/deploy/project.ext",
        True,
        "jboss/server/all/deploy/project.ext",
        "untracked matching file under all/deploy/",
    ),
    Fixture(
        "jboss/server/default/deploy/project.ext",
        True,
        "jboss/server/default/deploy/project.ext",
        "untracked matching file under default/deploy/",
    ),
    Fixture(
        "jboss/server/minimal/deploy/project.ext",
        True,
        "jboss/server/minimal/deploy/project.ext",
        "untracked matching file under minimal/deploy/",
    ),
    Fixture(
        "jboss/server/all/deploy/app.war",
        False,
        None,
        "near-miss: different filename (app.war != project.ext)",
    ),
    Fixture(
        "jboss/server/custom/deploy/project.ext",
        False,
        None,
        "near-miss: profile 'custom' does not match all/default/minimal",
    ),
    Fixture(
        "jboss/server/minimal/deploy/project.ext.bak",
        False,
        None,
        "near-miss: extra .bak extension does not match project.ext",
    ),
)


def run_git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", "-C", str(cwd), *args], text=True, capture_output=True, check=False)


def fail(message: str) -> None:
    raise AssertionError(message)


def template_rule_lines(template: Path) -> dict[str, int]:
    return {
        line: idx
        for idx, line in enumerate(template.read_text(encoding="utf-8").splitlines(), start=1)
        if line and not line.startswith("#")
    }


def parse_check_ignore(stdout: str) -> tuple[int, str] | None:
    raw = stdout.strip()
    if not raw:
        return None
    meta = raw.splitlines()[0].split("\t", 1)[0]
    parts = meta.split(":", 2)
    if len(parts) != 3:
        fail(f"Unexpected check-ignore output: {raw!r}")
    return int(parts[1]), parts[2]


def init_repo_with_identity(repo: Path) -> None:
    if run_git(repo, "init", "-q").returncode != 0:
        fail("git init failed")
    for key, val in (("user.name", "Fixture Runner"), ("user.email", "runner@example.com")):
        if run_git(repo, "config", key, val).returncode != 0:
            fail(f"git config {key} failed")


def verify_tracked_before_template(rule_lines: dict[str, int]) -> list[str]:
    lines = ["Scenario [tracked_before_template]:"]
    with tempfile.TemporaryDirectory(prefix="r46-t045-tracked-") as tmpdir:
        repo = Path(tmpdir)
        init_repo_with_identity(repo)

        for rel in MATCHING_PATHS:
            target = repo / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("initial\n", encoding="utf-8")

        if run_git(repo, "add", ".").returncode != 0:
            fail("git add failed")
        if run_git(repo, "commit", "-qm", "commit matching fixtures before .gitignore").returncode != 0:
            fail("initial commit failed")

        shutil.copy2(TEMPLATE_PATH, repo / ".gitignore")
        if run_git(repo, "add", ".gitignore").returncode != 0:
            fail("git add .gitignore failed")
        if run_git(repo, "commit", "-qm", "add JBoss.gitignore").returncode != 0:
            fail("commit .gitignore failed")

        for rel in MATCHING_PATHS:
            (repo / rel).write_text("modified after .gitignore\n", encoding="utf-8")

        status = run_git(repo, "status", "--porcelain", "-uall")
        if status.returncode != 0:
            fail(f"git status failed: {status.stderr.strip()}")
        modified = {line[3:] for line in status.stdout.splitlines() if line.startswith(" M ")}
        if modified != set(MATCHING_PATHS):
            fail(f"Expected committed files to remain tracked as modified: got {status.stdout!r}")

        for rel in MATCHING_PATHS:
            without_no_index = run_git(repo, "check-ignore", "-v", rel)
            with_no_index = run_git(repo, "check-ignore", "-v", "--no-index", rel)
            parsed = parse_check_ignore(with_no_index.stdout)

            if without_no_index.returncode != 1:
                fail(f"Tracked {rel!r} should not be ignored without --no-index, got exit {without_no_index.returncode}")
            if with_no_index.returncode != 0 or parsed is None:
                fail(f"Expected --no-index to match pattern for {rel!r}, got exit {with_no_index.returncode}")

            line_no, pattern = parsed
            expected_line = rule_lines.get(rel)
            if pattern != rel or line_no != expected_line:
                fail(f"Rule mismatch for {rel!r}: expected line {expected_line}, got line {line_no} ({pattern})")

            lines.append(
                f"  PASS | {rel:<42} | status: M (tracked) | without --no-index: exit 1 | --no-index: line {line_no} ({pattern})"
            )

    return lines


def verify_untracked_and_nearmiss(rule_lines: dict[str, int]) -> list[str]:
    lines = ["Scenario [untracked_and_nearmiss]:"]
    with tempfile.TemporaryDirectory(prefix="r46-t045-untracked-") as tmpdir:
        repo = Path(tmpdir)
        init_repo_with_identity(repo)
        shutil.copy2(TEMPLATE_PATH, repo / ".gitignore")

        for item in UNTRACKED_FIXTURES:
            target = repo / item.path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("untracked fixture\n", encoding="utf-8")

        status = run_git(repo, "status", "--porcelain", "-uall")
        if status.returncode != 0:
            fail(f"git status failed: {status.stderr.strip()}")
        visible = {line[3:] for line in status.stdout.splitlines() if line.startswith("?? ")}
        expected_visible = {item.path for item in UNTRACKED_FIXTURES if not item.expected_ignored} | {".gitignore"}
        if visible != expected_visible:
            fail(f"git status mismatch: expected {sorted(expected_visible)}, got {sorted(visible)}")

        for item in UNTRACKED_FIXTURES:
            res = run_git(repo, "check-ignore", "-v", "--no-index", item.path)
            parsed = parse_check_ignore(res.stdout)
            if item.expected_ignored:
                if res.returncode != 0 or parsed is None:
                    fail(f"Expected untracked {item.path!r} ignored, got exit {res.returncode}")
                line_no, pattern = parsed
                expected_line = rule_lines.get(item.expected_pattern or "")
                if pattern != item.expected_pattern or line_no != expected_line:
                    fail(f"Rule mismatch for {item.path!r}: expected line {expected_line}, got line {line_no} ({pattern})")
                actual = f"ignored by line {line_no} ({pattern})"
            else:
                if res.returncode != 1 or parsed is not None:
                    fail(f"Expected {item.path!r} visible (exit 1), got exit {res.returncode}")
                actual = "not ignored (exit 1, visible in git status)"

            expected = f"ignored by {item.expected_pattern}" if item.expected_ignored else "not ignored"
            lines.append(f"  PASS | {item.path:<42} | expected: {expected:<40} | actual: {actual} | {item.note}")

    return lines


def main() -> int:
    rule_lines = template_rule_lines(TEMPLATE_PATH)
    report = [
        "Task: R46-T045 — JBoss.gitignore (tracked-before-.gitignore vs untracked behavior)",
        f"Git: {run_git(REPO_ROOT, '--version').stdout.strip()}",
        f"Python: {sys.version.split()[0]}",
        "",
        *verify_tracked_before_template(rule_lines),
        "",
        *verify_untracked_and_nearmiss(rule_lines),
        "",
        f"Summary: {len(MATCHING_PATHS) + len(UNTRACKED_FIXTURES)} checks passed; committed files stay tracked even after applying JBoss.gitignore.",
    ]
    RESULTS_PATH.write_text("\n".join(report) + "\n", encoding="utf-8")
    print(f"R46-T045: {len(MATCHING_PATHS) + len(UNTRACKED_FIXTURES)} checks passed -> {RESULTS_PATH.name}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except AssertionError as exc:
        print(f"FAILED: {exc}", file=sys.stderr)
        raise SystemExit(1)
