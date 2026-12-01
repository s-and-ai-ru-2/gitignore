#!/usr/bin/env python3
"""Fixture checks for Global/Calabash.gitignore (R46-T041)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

REPO_ROOT = Path(__file__).resolve().parents[2]
TEMPLATE_PATH = REPO_ROOT / "Global" / "Calabash.gitignore"
RESULTS_PATH = Path(__file__).resolve().parent / "results.txt"


@dataclass(frozen=True)
class Fixture:
    scenario: str
    path: str
    expected_ignored: bool
    expected_pattern: str | None
    note: str


FIXTURES: tuple[Fixture, ...] = (
    # Scenario 1: directories and near-miss names in one repo
    Fixture("dirs_and_nearmiss", "rerun/failed_scenarios.txt", True, "rerun/", "root rerun/ directory"),
    Fixture("dirs_and_nearmiss", "features/rerun/retry.log", True, "rerun/", "nested rerun/ directory (unanchored rule)"),
    Fixture("dirs_and_nearmiss", "reruns/out.txt", False, None, "near-miss dir reruns/ does not match rerun/"),
    Fixture("dirs_and_nearmiss", "rerun.txt", False, None, "near-miss filename rerun.txt does not match rerun/"),
    Fixture("dirs_and_nearmiss", "reports/cucumber.html", True, "reports/", "root reports/ directory"),
    Fixture("dirs_and_nearmiss", "mobile/reports/junit.xml", True, "reports/", "nested reports/ directory (unanchored rule)"),
    Fixture("dirs_and_nearmiss", "report/summary.html", False, None, "singular report/ does not match reports/"),
    Fixture("dirs_and_nearmiss", "reports.json", False, None, "near-miss filename reports.json does not match reports/"),
    Fixture("dirs_and_nearmiss", "screenshots/login_screen.png", True, "screenshots/", "root screenshots/ directory"),
    Fixture("dirs_and_nearmiss", "ios/screenshots/checkout.png", True, "screenshots/", "nested screenshots/ directory"),
    Fixture("dirs_and_nearmiss", "screenshot/capture.txt", False, None, "singular screenshot/ does not match screenshots/"),
    Fixture("dirs_and_nearmiss", "screenshots_backup/old.png", False, None, "near-miss dir screenshots_backup/ stays visible"),
    # Scenario 2: regular files with the exact same basenames at root and nested paths
    Fixture("files_same_name", "rerun", False, None, "regular file named rerun (trailing / requires a directory)"),
    Fixture("files_same_name", "reports", False, None, "regular file named reports (trailing / requires a directory)"),
    Fixture("files_same_name", "screenshots", False, None, "regular file named screenshots (trailing / requires a directory)"),
    Fixture("files_same_name", "docs/reports", False, None, "nested regular file named reports stays visible"),
)


def run_git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(cwd), *args],
        text=True,
        capture_output=True,
        check=False,
    )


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


def check_scenario(
    scenario_name: str,
    items: list[Fixture],
    rule_lines: dict[str, int],
) -> list[str]:
    lines: list[str] = [f"Scenario [{scenario_name}]:"]
    with tempfile.TemporaryDirectory(prefix=f"r46-t041-{scenario_name}-") as tmpdir:
        repo = Path(tmpdir)
        init = run_git(repo, "init", "-q")
        if init.returncode != 0:
            fail(f"git init failed: {init.stderr.strip()}")

        shutil.copy2(TEMPLATE_PATH, repo / ".gitignore")

        for item in items:
            target = repo / item.path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("fixture\n", encoding="utf-8")

        status = run_git(repo, "status", "--porcelain", "-uall")
        if status.returncode != 0:
            fail(f"git status failed: {status.stderr.strip()}")

        visible = {line[3:] for line in status.stdout.splitlines() if line.startswith("?? ")}
        expected_visible = {item.path for item in items if not item.expected_ignored} | {".gitignore"}
        if visible != expected_visible:
            fail(
                f"git status mismatch in {scenario_name}:\n"
                f"  expected: {sorted(expected_visible)}\n"
                f"  actual:   {sorted(visible)}"
            )

        for item in items:
            res = run_git(repo, "check-ignore", "-v", "--no-index", item.path)
            parsed = parse_check_ignore(res.stdout)

            if item.expected_ignored:
                if res.returncode != 0 or parsed is None:
                    fail(f"Expected {item.path!r} to be ignored (exit 0), got exit {res.returncode}")
                line_no, matched_pattern = parsed
                expected_line = rule_lines.get(item.expected_pattern or "")
                if matched_pattern != item.expected_pattern or line_no != expected_line:
                    fail(
                        f"Rule mismatch for {item.path!r}: "
                        f"expected {item.expected_pattern!r} (line {expected_line}), "
                        f"got {matched_pattern!r} (line {line_no})"
                    )
                actual_desc = f"ignored by line {line_no} ({matched_pattern})"
            else:
                if res.returncode != 1 or parsed is not None:
                    fail(
                        f"Expected {item.path!r} to stay visible (exit 1), "
                        f"got exit {res.returncode} ({res.stdout.strip()})"
                    )
                actual_desc = "not ignored (exit 1, visible in git status)"

            expected_desc = (
                f"ignored by {item.expected_pattern}" if item.expected_ignored else "not ignored"
            )
            lines.append(
                f"  PASS | {item.path:<30} | expected: {expected_desc:<26} | actual: {actual_desc} | {item.note}"
            )

    return lines


def main() -> int:
    git_version = run_git(REPO_ROOT, "--version").stdout.strip()
    python_version = sys.version.split()[0]
    rule_lines = template_rule_lines(TEMPLATE_PATH)

    grouped: dict[str, list[Fixture]] = {}
    for item in FIXTURES:
        grouped.setdefault(item.scenario, []).append(item)

    report_lines = [
        "Task: R46-T041 — Global/Calabash.gitignore (positive and negative fixtures)",
        f"Git: {git_version}",
        f"Python: {python_version}",
        "",
    ]
    for scenario_name, items in grouped.items():
        report_lines.extend(check_scenario(scenario_name, items, rule_lines))
        report_lines.append("")

    report_lines.append(
        f"Summary: {len(FIXTURES)}/{len(FIXTURES)} fixtures passed; git status matched in every scenario."
    )
    RESULTS_PATH.write_text("\n".join(report_lines) + "\n", encoding="utf-8")
    print(f"R46-T041: {len(FIXTURES)}/{len(FIXTURES)} checks passed -> {RESULTS_PATH.name}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except AssertionError as exc:
        print(f"FAILED: {exc}", file=sys.stderr)
        raise SystemExit(1)
