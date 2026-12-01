#!/usr/bin/env python3
"""Verification script for SCons.gitignore path, space, case, and tracked-file behavior."""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TEMPLATE_PATH = REPO_ROOT / "SCons.gitignore"
WORK_DIR = Path(__file__).resolve().parent


@dataclass
class CheckCase:
    name: str
    rel_path: str
    ignorecase: bool
    expected_ignored: bool
    expected_pattern: str | None
    is_dir_child: bool = False


@dataclass
class CheckResult:
    name: str
    rel_path: str
    ignorecase: bool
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


def probe_filesystem_case_sensitivity(base_dir: Path) -> dict[str, object]:
    probe_lower = base_dir / "fs_case_probe.txt"
    probe_upper = base_dir / "FS_CASE_PROBE.TXT"
    probe_lower.write_text("lower", encoding="utf-8")
    case_insensitive = probe_upper.exists()
    probe_lower.unlink(missing_ok=True)
    return {
        "case_insensitive_filesystem": case_insensitive,
        "behavior": (
            "Case-insensitive (e.g. APFS/HFS+/NTFS): creating 'fs_case_probe.txt' "
            "makes 'FS_CASE_PROBE.TXT' resolve to the same entry."
            if case_insensitive
            else "Case-sensitive: 'fs_case_probe.txt' and 'FS_CASE_PROBE.TXT' are distinct."
        ),
    }


def create_fixture_file(repo: Path, rel_path: str) -> None:
    target = repo / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("fixture\n", encoding="utf-8")


def parse_check_ignore(stdout: str) -> tuple[str | None, str]:
    line = stdout.strip()
    if not line:
        return None, ""
    # git check-ignore -v output format: <source>:<linenum>:<pattern>\t<pathname>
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
        # .sconsign.dblite (core.ignorecase = false)
        CheckCase("sconsign_root", ".sconsign.dblite", False, True, ".sconsign.dblite"),
        CheckCase(
            "sconsign_space_dir",
            "my build dir/.sconsign.dblite",
            False,
            True,
            ".sconsign.dblite",
        ),
        CheckCase(
            "sconsign_nonmatch_no_dot",
            "my build dir/sconsign.dblite",
            False,
            False,
            None,
        ),
        CheckCase(
            "sconsign_nonmatch_suffix",
            ".sconsign.dblite.bak",
            False,
            False,
            None,
        ),
        CheckCase(
            "sconsign_upper_ignorecase_false",
            "case_false/.SCONSIGN.DBLITE",
            False,
            False,
            None,
        ),
        # config.log (core.ignorecase = false)
        CheckCase("config_log_root", "config.log", False, True, "config.log"),
        CheckCase(
            "config_log_space_dir",
            "sub dir with spaces/config.log",
            False,
            True,
            "config.log",
        ),
        CheckCase(
            "config_log_nonmatch_suffix",
            "sub dir with spaces/config.log.bak",
            False,
            False,
            None,
        ),
        CheckCase(
            "config_log_nonmatch_config_py",
            "sub dir with spaces/config.py",
            False,
            False,
            None,
        ),
        CheckCase(
            "config_log_upper_ignorecase_false",
            "case_false/Config.log",
            False,
            False,
            None,
        ),
        # .sconf_temp (core.ignorecase = false)
        CheckCase(
            "sconf_temp_dir_child",
            ".sconf_temp/conftest_0.c",
            False,
            True,
            ".sconf_temp",
            is_dir_child=True,
        ),
        CheckCase(
            "sconf_temp_space_dir_child",
            "build with spaces/.sconf_temp/test file.c",
            False,
            True,
            ".sconf_temp",
            is_dir_child=True,
        ),
        CheckCase(
            "sconf_temp_nonmatch_similar_name",
            "build with spaces/.sconf_temp_notes.txt",
            False,
            False,
            None,
        ),
        CheckCase(
            "sconf_temp_upper_ignorecase_false",
            "case_false/.SCONF_TEMP/conftest_0.c",
            False,
            False,
            None,
            is_dir_child=True,
        ),
        # Legitimate SCons project files
        CheckCase("legit_sconstruct", "SConstruct", False, False, None),
        CheckCase("legit_sconscript", "sub dir with spaces/SConscript", False, False, None),
        CheckCase("legit_c_source", "src/main.c", False, False, None),
        # Case variants under core.ignorecase = true
        CheckCase(
            "sconsign_upper_ignorecase_true",
            "case_true/.SCONSIGN.DBLITE",
            True,
            True,
            ".sconsign.dblite",
        ),
        CheckCase(
            "config_log_upper_ignorecase_true",
            "case_true/Config.log",
            True,
            True,
            "config.log",
        ),
        CheckCase(
            "sconf_temp_upper_ignorecase_true",
            "case_true/.SCONF_TEMP/conftest_0.c",
            True,
            True,
            ".sconf_temp",
            is_dir_child=True,
        ),
        CheckCase(
            "legit_sconstruct_ignorecase_true",
            "case_true/SConstruct",
            True,
            False,
            None,
        ),
    ]

    results: list[CheckResult] = []
    tracked_check: dict[str, object] = {}
    fs_probe: dict[str, object] = {}
    default_ignorecase: str = ""

    with tempfile.TemporaryDirectory(prefix="r46-t046-") as tmp:
        repo = Path(tmp) / "repo"
        repo.mkdir()
        fs_probe = probe_filesystem_case_sensitivity(Path(tmp))

        run_git(repo, "init")
        run_git(repo, "config", "user.name", "Check Runner")
        run_git(repo, "config", "user.email", "check@example.com")
        default_ignorecase = run_git(
            repo, "config", "--get", "core.ignorecase", check=False
        ).stdout.strip()

        shutil.copy2(TEMPLATE_PATH, repo / ".gitignore")
        run_git(repo, "add", ".gitignore")
        run_git(repo, "commit", "-m", "Add .gitignore from SCons.gitignore")

        # Create all fixtures in the temporary repo
        for case in cases:
            create_fixture_file(repo, case.rel_path)

        # Evaluate git check-ignore -v --no-index for each case
        for case in cases:
            run_git(repo, "config", "core.ignorecase", "true" if case.ignorecase else "false")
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
                passed = proc.returncode == 1 and actual_ignored is False and actual_pattern is None

            results.append(
                CheckResult(
                    name=case.name,
                    rel_path=case.rel_path,
                    ignorecase=case.ignorecase,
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
        run_git(repo, "config", "core.ignorecase", "false")
        tracked_rel = "tracked dir/config.log"
        untracked_rel = "untracked dir/config.log"
        create_fixture_file(repo, tracked_rel)
        create_fixture_file(repo, untracked_rel)
        run_git(repo, "add", "-f", tracked_rel)
        run_git(repo, "commit", "-m", "Force-track config.log fixture")
        (repo / tracked_rel).write_text("modified tracked fixture\n", encoding="utf-8")

        status_porcelain = run_git(repo, "status", "--porcelain").stdout
        status_lines = [line for line in status_porcelain.splitlines() if line.strip()]
        tracked_reported = any(
            tracked_rel in line and line.startswith(" M ") or line.startswith("M ")
            for line in status_lines
        )
        untracked_hidden = not any(untracked_rel in line for line in status_lines)
        tracked_passed = tracked_reported and untracked_hidden
        tracked_check = {
            "tracked_file": tracked_rel,
            "untracked_ignored_file": untracked_rel,
            "git_status_porcelain_lines": status_lines,
            "tracked_modification_reported": tracked_reported,
            "untracked_ignored_file_hidden": untracked_hidden,
            "passed": tracked_passed,
        }

    all_passed = all(r.passed for r in results) and bool(tracked_check.get("passed"))
    summary = {
        "task": "R46-T046",
        "template": "SCons.gitignore",
        "tool_versions": {
            "git": git_version,
            "python": python_version,
            "platform": platform.platform(),
        },
        "filesystem_case_behavior": fs_probe,
        "git_init_default_core_ignorecase": default_ignorecase or "<unset>",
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
        f"Filesystem: {fs_probe['behavior']}",
        f"git init default core.ignorecase: {summary['git_init_default_core_ignorecase']}",
        "",
        "Case results:",
    ]
    for r in results:
        status_str = "PASS" if r.passed else "FAIL"
        lines.append(
            f"  [{status_str}] {r.name} (ignorecase={r.ignorecase}) "
            f"path={r.rel_path!r} expected_ignored={r.expected_ignored} "
            f"actual_ignored={r.actual_ignored} exit={r.exit_code} "
            f"expected_pattern={r.expected_pattern!r} actual_pattern={r.actual_pattern!r} "
            f"rule={r.actual_rule_line!r}"
        )
    lines.extend(
        [
            "",
            "Tracked-file behavior (git status --porcelain):",
            f"  tracked_file: {tracked_check['tracked_file']}",
            f"  untracked_ignored_file: {tracked_check['untracked_ignored_file']}",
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
