#!/usr/bin/env python3
"""Verification and rule-width comparison script for SSDT-sqlproj.gitignore."""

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
TEMPLATE_PATH = REPO_ROOT / "SSDT-sqlproj.gitignore"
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


def check_single(repo: Path, case: CheckCase) -> CheckResult:
    proc = run_git(repo, "check-ignore", "-v", "--no-index", case.rel_path, check=False)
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

    return CheckResult(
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


def run_checks() -> int:
    if not TEMPLATE_PATH.is_file():
        print(f"ERROR: Missing template at {TEMPLATE_PATH}", file=sys.stderr)
        return 1

    git_version = subprocess.run(
        ["git", "--version"], text=True, capture_output=True, check=True
    ).stdout.strip()
    python_version = sys.version.split()[0]

    cases = [
        # bin/ matching and non-matching fixtures
        CheckCase("bin_root_dir", "bin/Debug/MyDatabase.dll", True, "bin/"),
        CheckCase("bin_nested_dir", "MyDatabase/bin/Release/MyDatabase.dll", True, "bin/"),
        CheckCase("bin_nonmatch_regular_file", "src/bin", False, None),
        CheckCase("bin_nonmatch_similar_dir", "bin_scripts/deploy.sql", False, None),
        # obj/ matching and non-matching fixtures
        CheckCase("obj_root_dir", "obj/Debug/MyDatabase.csproj.FileListAbsolute.txt", True, "obj/"),
        CheckCase("obj_nested_dir", "MyDatabase/obj/Debug/Model.xml", True, "obj/"),
        CheckCase("obj_nonmatch_regular_file", "src/obj", False, None),
        CheckCase("obj_nonmatch_similar_dir", "obj_templates/table.sql", False, None),
        # *.dacpac matching and non-matching fixtures
        CheckCase("dacpac_root", "MyDatabase.dacpac", True, "*.dacpac"),
        CheckCase("dacpac_nested", "artifacts/MyDatabase.dacpac", True, "*.dacpac"),
        CheckCase("dacpac_nonmatch_suffix", "MyDatabase.dacpac.manifest", False, None),
        CheckCase("dacpac_nonmatch_similar", "dacpac_notes.txt", False, None),
        # Legitimate SSDT source and project files
        CheckCase("legit_sqlproj", "MyDatabase/MyDatabase.sqlproj", False, None),
        CheckCase("legit_sql_table", "MyDatabase/dbo/Tables/Users.sql", False, None),
        CheckCase("legit_sql_script", "MyDatabase/Scripts/PostDeployment.sql", False, None),
        CheckCase("legit_readme", "README.md", False, None),
    ]

    results: list[CheckResult] = []
    comparisons: list[dict[str, object]] = []
    tracked_check: dict[str, object] = {}

    with tempfile.TemporaryDirectory(prefix="r46-t049-") as tmp:
        repo = Path(tmp) / "repo"
        repo.mkdir()

        run_git(repo, "init")
        run_git(repo, "config", "user.name", "Check Runner")
        run_git(repo, "config", "user.email", "check@example.com")

        shutil.copy2(TEMPLATE_PATH, repo / ".gitignore")
        run_git(repo, "add", ".gitignore")
        run_git(repo, "commit", "-m", "Add .gitignore from SSDT-sqlproj.gitignore")

        for case in cases:
            create_fixture_file(repo, case.rel_path)

        for case in cases:
            results.append(check_single(repo, case))

        # Verify tracked-file behavior with git status --porcelain
        tracked_rel = "tracked/MyDatabase.dacpac"
        untracked_dacpac = "untracked/MyDatabase.dacpac"
        untracked_bin = "untracked/bin/Debug/out.dll"
        create_fixture_file(repo, tracked_rel)
        create_fixture_file(repo, untracked_dacpac)
        create_fixture_file(repo, untracked_bin)
        run_git(repo, "add", "-f", tracked_rel)
        run_git(repo, "commit", "-m", "Force-track MyDatabase.dacpac fixture")
        (repo / tracked_rel).write_text("modified tracked dacpac\n", encoding="utf-8")

        status_porcelain = run_git(repo, "status", "--porcelain").stdout
        status_lines = [line for line in status_porcelain.splitlines() if line.strip()]
        tracked_reported = any(
            tracked_rel in line and (line.startswith(" M ") or line.startswith("M "))
            for line in status_lines
        )
        untracked_hidden = not any(
            untracked_dacpac in line or "untracked/" in line for line in status_lines
        )
        tracked_check = {
            "tracked_file": tracked_rel,
            "untracked_ignored_files": [untracked_dacpac, untracked_bin],
            "git_status_porcelain_lines": status_lines,
            "tracked_modification_reported": tracked_reported,
            "untracked_ignored_files_hidden": untracked_hidden,
            "passed": tracked_reported and untracked_hidden,
        }

        # Compare existing 'bin/' against deliberately broader ('bin') and narrower ('/bin/') alternatives
        broader_repo = Path(tmp) / "broader"
        broader_repo.mkdir()
        run_git(broader_repo, "init")
        (broader_repo / ".gitignore").write_text("bin\n", encoding="utf-8")
        create_fixture_file(broader_repo, "src/bin")
        broader_res = check_single(
            broader_repo,
            CheckCase("broader_false_positive_file", "src/bin", True, "bin"),
        )
        comparisons.append(
            {
                "variant": "broader (bin without trailing slash)",
                "demonstrates": "False positive: regular file 'src/bin' is ignored by 'bin', whereas 'bin/' only matches directories.",
                "result": asdict(broader_res),
            }
        )

        narrower_repo = Path(tmp) / "narrower"
        narrower_repo.mkdir()
        run_git(narrower_repo, "init")
        (narrower_repo / ".gitignore").write_text("/bin/\n", encoding="utf-8")
        create_fixture_file(narrower_repo, "MyDatabase/bin/Release/MyDatabase.dll")
        narrower_res = check_single(
            narrower_repo,
            CheckCase(
                "narrower_false_negative_nested",
                "MyDatabase/bin/Release/MyDatabase.dll",
                False,
                None,
            ),
        )
        comparisons.append(
            {
                "variant": "narrower (/bin/ root-anchored)",
                "demonstrates": "False negative: nested project output 'MyDatabase/bin/Release/MyDatabase.dll' is NOT ignored by '/bin/', whereas 'bin/' ignores it.",
                "result": asdict(narrower_res),
            }
        )

    comparisons_passed = all(bool(c["result"]["passed"]) for c in comparisons)
    all_passed = (
        all(r.passed for r in results)
        and bool(tracked_check.get("passed"))
        and comparisons_passed
    )
    summary = {
        "task": "R46-T049",
        "template": "SSDT-sqlproj.gitignore",
        "tool_versions": {
            "git": git_version,
            "python": python_version,
            "platform": platform.platform(),
        },
        "total_cases": len(results),
        "passed_cases": sum(1 for r in results if r.passed),
        "failed_cases": sum(1 for r in results if not r.passed),
        "tracked_file_behavior": tracked_check,
        "width_comparisons": comparisons,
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
        "Template case results:",
    ]
    for r in results:
        status_str = "PASS" if r.passed else "FAIL"
        lines.append(
            f"  [{status_str}] {r.name} path={r.rel_path!r} "
            f"expected_ignored={r.expected_ignored} actual_ignored={r.actual_ignored} "
            f"exit={r.exit_code} expected_pattern={r.expected_pattern!r} "
            f"actual_pattern={r.actual_pattern!r} rule={r.actual_rule_line!r}"
        )

    lines.extend(["", "Rule-width comparisons (broader vs narrower temporary alternatives):"])
    for c in comparisons:
        r = c["result"]
        status_str = "PASS" if r["passed"] else "FAIL"
        lines.append(
            f"  [{status_str}] {c['variant']}: {c['demonstrates']} "
            f"(path={r['rel_path']!r}, ignored={r['actual_ignored']}, exit={r['exit_code']}, rule={r['actual_rule_line']!r})"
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
            f"({summary['passed_cases']}/{summary['total_cases']} template cases + "
            f"{len(comparisons)} width comparisons + tracked check)",
        ]
    )
    report_text = "\n".join(lines) + "\n"
    (WORK_DIR / "results.txt").write_text(report_text, encoding="utf-8")
    print(report_text, end="")

    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(run_checks())
