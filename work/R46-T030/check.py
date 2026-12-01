#!/usr/bin/env python3
"""Usage example & regression check for R46-T030 (CFWheels.gitignore)."""

from __future__ import annotations

import json
import platform
import shutil
import subprocess
import sys
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional

TASK_ID = "R46-T030"
TEMPLATE_REL = Path("CFWheels.gitignore")
REPO_ROOT = Path(__file__).resolve().parents[2]
WORK_DIR = Path(__file__).resolve().parent


@dataclass
class CheckCase:
    pattern_group: str
    path: str
    expected_ignored: bool
    expected_rule: Optional[str]
    expected_line: Optional[int]
    role: str


def run_git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        text=True,
        capture_output=True,
        check=False,
    )


def parse_check_ignore(stdout: str) -> tuple[Optional[str], Optional[int]]:
    line = stdout.strip()
    if not line:
        return None, None
    meta, _ = line.split("\t", 1)
    _, linenum_str, pattern = meta.split(":", 2)
    return pattern, int(linenum_str)


def main() -> int:
    template_path = REPO_ROOT / TEMPLATE_REL
    if not template_path.is_file():
        print(f"ERROR: Missing template {template_path}", file=sys.stderr)
        return 1

    git_version = run_git(REPO_ROOT, "--version").stdout.strip()
    python_version = sys.version.split()[0]

    # Line numbers in CFWheels.gitignore:
    # L2: plugins/**/*
    # L5: files
    # L8: db/sql
    cases = [
        # plugins/**/*
        CheckCase("plugins/**/*", "plugins/dbmigrate/index.cfm", True, "plugins/**/*", 2, "Ignored unpacked plugin file"),
        CheckCase("plugins/**/*", "plugins/assetbundler/lib/Bundler.cfc", True, "plugins/**/*", 2, "Ignored nested unpacked plugin component"),
        CheckCase("plugins/**/*", "app/plugins/custom/helper.cfc", False, None, None, "Tracked application directory (plugins/**/* is root-anchored)"),
        CheckCase("plugins/**/*", "plugins_config.cfm", False, None, None, "Tracked root config file starting with 'plugins'"),
        # files
        CheckCase("files", "files/uploads/avatar.png", True, "files", 5, "Ignored uploaded file under files/"),
        CheckCase("files", "public/files/report.pdf", True, "files", 5, "Ignored nested 'files' upload directory"),
        CheckCase("files", "controllers/Files.cfc", False, None, None, "Tracked controller (case-sensitive/extension nonmatch)"),
        CheckCase("files", "myfiles/README.md", False, None, None, "Tracked nonmatching directory 'myfiles'"),
        # db/sql
        CheckCase("db/sql", "db/sql/20260101_schema.sql", True, "db/sql", 8, "Ignored DBMigrate generated SQL output"),
        CheckCase("db/sql", "db/migrate/001_create_users.cfc", False, None, None, "Tracked DBMigrate migration source script"),
        CheckCase("db/sql", "app/db/sql/seed.sql", False, None, None, "Tracked nested sql fixture (db/sql is root-anchored)"),
        # Core CFWheels source/config
        CheckCase("preserved", "config/settings.cfm", False, None, None, "Tracked CFWheels config"),
        CheckCase("preserved", "controllers/Main.cfc", False, None, None, "Tracked CFWheels controller"),
    ]

    results = []
    failures = []

    with tempfile.TemporaryDirectory(prefix=f"{TASK_ID}_") as tmp:
        repo_dir = Path(tmp) / "repo"
        repo_dir.mkdir()
        assert run_git(repo_dir, "init").returncode == 0
        shutil.copyfile(template_path, repo_dir / ".gitignore")

        for case in cases:
            target = repo_dir / case.path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("fixture\n", encoding="utf-8")

        for case in cases:
            res = run_git(repo_dir, "check-ignore", "-v", "--no-index", case.path)
            if res.returncode not in (0, 1):
                raise RuntimeError(f"Unexpected git check-ignore exit {res.returncode}: {res.stderr}")
            actual_ignored = res.returncode == 0
            actual_rule, actual_line = parse_check_ignore(res.stdout)

            status_res = run_git(repo_dir, "status", "--porcelain", "--", case.path)
            status_out = status_res.stdout.rstrip("\n")
            expected_visible = not case.expected_ignored
            actual_visible = bool(status_out)

            passed = (
                actual_ignored == case.expected_ignored
                and actual_rule == case.expected_rule
                and actual_line == case.expected_line
                and actual_visible == expected_visible
            )
            record = {
                **asdict(case),
                "actual_exit_code": res.returncode,
                "actual_ignored": actual_ignored,
                "actual_rule": actual_rule,
                "actual_line": actual_line,
                "git_status_porcelain": status_out,
                "passed": passed,
            }
            results.append(record)
            if not passed:
                failures.append(record)

        # Verify tracked-file behavior
        tracked_repo = Path(tmp) / "tracked_repo"
        tracked_repo.mkdir()
        assert run_git(tracked_repo, "init").returncode == 0
        run_git(tracked_repo, "config", "user.name", "Tester")
        run_git(tracked_repo, "config", "user.email", "tester@example.com")
        shutil.copyfile(template_path, tracked_repo / ".gitignore")
        (tracked_repo / "db" / "migrate").mkdir(parents=True)
        (tracked_repo / "db" / "sql").mkdir(parents=True)
        (tracked_repo / "db" / "migrate" / "001_init.cfc").write_text("component {}\n", encoding="utf-8")
        (tracked_repo / "db" / "sql" / "generated.sql").write_text("CREATE TABLE t(id INT);\n", encoding="utf-8")
        assert run_git(tracked_repo, "add", ".gitignore", "db/migrate/001_init.cfc").returncode == 0
        assert run_git(tracked_repo, "commit", "-m", "initial migrations").returncode == 0
        (tracked_repo / "db" / "migrate" / "001_init.cfc").write_text("component { /* v2 */ }\n", encoding="utf-8")
        tracked_status = run_git(tracked_repo, "status", "--porcelain").stdout.rstrip("\n").splitlines()
        tracked_ok = tracked_status == [" M db/migrate/001_init.cfc"]
        if not tracked_ok:
            failures.append({"check": "tracked_file_behavior", "status": tracked_status, "passed": False})

    payload = {
        "task_id": TASK_ID,
        "template": str(TEMPLATE_REL),
        "tool_versions": {
            "git": git_version,
            "python": python_version,
            "platform": platform.platform(),
        },
        "summary": {
            "total_cases": len(results),
            "passed_cases": sum(1 for r in results if r["passed"]),
            "failed_cases": len(failures),
            "tracked_file_behavior_passed": tracked_ok,
        },
        "results": results,
    }

    WORK_DIR.mkdir(parents=True, exist_ok=True)
    (WORK_DIR / "results.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    lines = [
        f"# {TASK_ID} Verification Report ({TEMPLATE_REL})",
        "",
        f"- **Git**: `{git_version}`",
        f"- **Python**: `{python_version}`",
        f"- **Platform**: `{platform.platform()}`",
        f"- **Tracked-file behavior (`git status --porcelain`)**: `{'PASS' if tracked_ok else 'FAIL'}`",
        "",
        "## Annotated CFWheels Project Tree",
        "",
        "```text",
        "cfwheels-app/",
        "├── .gitignore                              # TRACKED",
    ]
    for r in results:
        tag = f"IGNORED -> {r['actual_rule']} (L{r['actual_line']})" if r["actual_ignored"] else "TRACKED (not ignored)"
        lines.append(f"├── {r['path']:<40} # {tag} | {r['role']}")
    lines.extend([
        "```",
        "",
        "## Assertions",
        "",
        "| Pattern Group | Path | Expected Ignored | Actual Ignored | Rule (Line) | Role | Status |",
        "|---|---|---:|---:|---|---|---|",
    ])
    for r in results:
        rule_desc = f"`{r['actual_rule']}` (L{r['actual_line']})" if r["actual_rule"] else "— (not ignored)"
        lines.append(
            f"| `{r['pattern_group']}` | `{r['path']}` | `{r['expected_ignored']}` | "
            f"`{r['actual_ignored']}` | {rule_desc} | {r['role']} | "
            f"{'PASS' if r['passed'] else 'FAIL'} |"
        )
    (WORK_DIR / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    if failures:
        print(f"FAIL: {len(failures)} assertion(s) failed.", file=sys.stderr)
        return 1

    print(f"PASS: {len(results)}/{len(results)} cases passed for {TASK_ID}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
