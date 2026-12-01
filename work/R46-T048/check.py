#!/usr/bin/env python3
"""Reusable regression checker for Global/KDevelop4.gitignore (*.kdev4, .kdev4/)."""

from __future__ import annotations

import json
import platform
import shutil
import subprocess
import sys
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TEMPLATE_PATH = REPO_ROOT / "Global" / "KDevelop4.gitignore"
WORK_DIR = Path(__file__).resolve().parent


@dataclass
class CheckCase:
    name: str
    rel_path: str
    expected_ignored: bool
    expected_pattern: str | None


@dataclass
class CheckResult:
    name: str
    rel_path: str
    expected_ignored: bool
    actual_ignored: bool
    expected_pattern: str | None
    actual_pattern: str | None
    actual_rule_line: str
    exit_code: int
    passed: bool


def run_git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        text=True,
        capture_output=True,
        check=check,
    )


def create_fixture_file(repo: Path, rel_path: str, content: str = "fixture\n") -> None:
    target = repo / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")


def parse_check_ignore(stdout: str) -> tuple[str | None, str]:
    line = stdout.strip()
    if not line:
        return None, ""
    left = line.split("\t", 1)[0]
    parts = left.split(":", 2)
    pattern = parts[2] if len(parts) == 3 else None
    return pattern, line


def run_checks() -> int:
    if not TEMPLATE_PATH.is_file():
        print(f"ERROR: Missing template at {TEMPLATE_PATH}", file=sys.stderr)
        return 1

    git_version = subprocess.run(
        ["git", "--version"], text=True, capture_output=True, check=True
    ).stdout.strip()
    python_version = sys.version.split()[0]

    cases = [
        # *.kdev4 matching fixtures
        CheckCase("kdev4_file_root", "project.kdev4", True, "*.kdev4"),
        CheckCase("kdev4_file_nested", "subproject/app.kdev4", True, "*.kdev4"),
        CheckCase("kdev4_file_space_dir", "my workspace/app.kdev4", True, "*.kdev4"),
        # *.kdev4 non-matching fixtures
        CheckCase("kdev4_nonmatch_backup_suffix", "project.kdev4.bak", False, None),
        CheckCase("kdev4_nonmatch_prefix", "kdev4_notes.txt", False, None),
        CheckCase("kdev4_nonmatch_plain_dir", "kdev4/README.md", False, None),
        # .kdev4/ directory matching fixtures
        CheckCase("kdev4_dir_child_root", ".kdev4/include_paths", True, ".kdev4/"),
        CheckCase("kdev4_dir_child_nested", "subproject/.kdev4/session.lock", True, ".kdev4/"),
        CheckCase(
            "kdev4_dir_child_space_dir",
            "my workspace/.kdev4/defines.txt",
            True,
            ".kdev4/",
        ),
        # .kdev4/ non-matching fixtures (similar dir names; note that a file named '.kdev4' matches '*.kdev4')
        CheckCase("kdev4_dotfile_matches_glob", "plain_file_case/.kdev4", True, "*.kdev4"),
        CheckCase("kdev4_dir_nonmatch_similar_dir", ".kdev4_backup/notes.txt", False, None),
        CheckCase("kdev4_dir_nonmatch_no_dot_dir", "kdev4_dir/README.md", False, None),
        # Legitimate C/C++ / CMake source and config files that must remain visible
        CheckCase("legit_cmakelists", "CMakeLists.txt", False, None),
        CheckCase("legit_cpp_source", "src/main.cpp", False, None),
        CheckCase("legit_header", "include/app.h", False, None),
        CheckCase("legit_readme", "README.md", False, None),
    ]

    results: list[CheckResult] = []
    tracked_check: dict[str, object] = {}

    with tempfile.TemporaryDirectory(prefix="r46-t048-") as tmp:
        repo = Path(tmp) / "repo"
        repo.mkdir()

        run_git(repo, "init")
        run_git(repo, "config", "user.name", "Check Runner")
        run_git(repo, "config", "user.email", "check@example.com")

        shutil.copy2(TEMPLATE_PATH, repo / ".gitignore")
        run_git(repo, "add", ".gitignore")
        run_git(repo, "commit", "-m", "Add .gitignore from Global/KDevelop4.gitignore")

        for case in cases:
            create_fixture_file(repo, case.rel_path)

        for case in cases:
            proc = run_git(
                repo, "check-ignore", "-v", "--no-index", case.rel_path, check=False
            )
            actual_ignored = proc.returncode == 0
            actual_pattern, actual_rule_line = parse_check_ignore(proc.stdout)

            if case.expected_ignored:
                passed = (
                    proc.returncode == 0
                    and actual_ignored is True
                    and actual_pattern == case.expected_pattern
                )
            else:
                passed = (
                    proc.returncode == 1
                    and actual_ignored is False
                    and actual_pattern is None
                )

            results.append(
                CheckResult(
                    name=case.name,
                    rel_path=case.rel_path,
                    expected_ignored=case.expected_ignored,
                    actual_ignored=actual_ignored,
                    expected_pattern=case.expected_pattern,
                    actual_pattern=actual_pattern,
                    actual_rule_line=actual_rule_line,
                    exit_code=proc.returncode,
                    passed=passed,
                )
            )

        # Verify tracked-file behavior with git status --porcelain
        tracked_rel = "tracked/project.kdev4"
        untracked_kdev4 = "untracked/project.kdev4"
        untracked_dir_child = "untracked/.kdev4/include_paths"
        create_fixture_file(repo, tracked_rel)
        create_fixture_file(repo, untracked_kdev4)
        create_fixture_file(repo, untracked_dir_child)
        run_git(repo, "add", "-f", tracked_rel)
        run_git(repo, "commit", "-m", "Force-track project.kdev4 fixture")
        (repo / tracked_rel).write_text("modified tracked kdev4\n", encoding="utf-8")

        status_porcelain = run_git(repo, "status", "--porcelain").stdout
        status_lines = [line for line in status_porcelain.splitlines() if line.strip()]
        tracked_reported = any(
            tracked_rel in line and (line.startswith(" M ") or line.startswith("M "))
            for line in status_lines
        )
        untracked_hidden = not any(
            untracked_kdev4 in line or ".kdev4/" in line for line in status_lines
        )
        tracked_passed = tracked_reported and untracked_hidden
        tracked_check = {
            "tracked_file": tracked_rel,
            "untracked_ignored_files": [untracked_kdev4, untracked_dir_child],
            "git_status_porcelain_lines": status_lines,
            "tracked_modification_reported": tracked_reported,
            "untracked_ignored_files_hidden": untracked_hidden,
            "passed": tracked_passed,
        }

    all_passed = all(r.passed for r in results) and bool(tracked_check.get("passed"))
    summary = {
        "task": "R46-T048",
        "template": "Global/KDevelop4.gitignore",
        "tool_versions": {
            "git": git_version,
            "python": python_version,
            "platform": platform.platform(),
        },
        "total_cases": len(results),
        "passed_cases": sum(1 for r in results if r.passed),
        "failed_cases": sum(1 for r in results if not r.passed),
        "tracked_file_behavior": tracked_check,
        "results": [asdict(r) for r in results],
    }

    WORK_DIR.mkdir(parents=True, exist_ok=True)
    (WORK_DIR / "results.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )

    lines = [
        f"Task: {summary['task']} ({summary['template']})",
        f"Git: {git_version}",
        f"Python: {python_version}",
        f"Platform: {platform.platform()}",
        "",
        "Case results:",
    ]
    for r in results:
        status_str = "PASS" if r.passed else "FAIL"
        lines.append(
            f"  [{status_str}] {r.name} path={r.rel_path!r} "
            f"expected_ignored={r.expected_ignored} actual_ignored={r.actual_ignored} "
            f"exit={r.exit_code} expected_pattern={r.expected_pattern!r} "
            f"actual_pattern={r.actual_pattern!r} rule={r.actual_rule_line!r}"
        )
    lines.extend(
        [
            "",
            "Tracked-file behavior (git status --porcelain):",
            f"  tracked_file: {tracked_check['tracked_file']}",
            f"  untracked_ignored_files: {tracked_check['untracked_ignored_files']}",
            f"  status_lines: {tracked_check['git_status_porcelain_lines']}",
            f"  passed: {tracked_check['passed']}",
            "",
            f"Overall: {'PASS' if all_passed else 'FAIL'} "
            f"({summary['passed_cases']}/{summary['total_cases']} check-ignore cases + tracked check)",
        ]
    )
    report_text = "\n".join(lines) + "\n"
    (WORK_DIR / "results.txt").write_text(report_text, encoding="utf-8")
    print(report_text, end="")

    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(run_checks())
