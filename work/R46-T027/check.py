#!/usr/bin/env python3
"""Pattern provenance & regression check for R46-T027 (Global/LibreOffice.gitignore)."""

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

TASK_ID = "R46-T027"
TEMPLATE_REL = Path("Global/LibreOffice.gitignore")
REPO_ROOT = Path(__file__).resolve().parents[2]
WORK_DIR = Path(__file__).resolve().parent


@dataclass
class CheckCase:
    category: str
    path: str
    expected_ignored: bool
    expected_rule: Optional[str]
    expected_line: Optional[int]
    provenance_note: str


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

    # Pattern `.~lock.*#` is on line 4 of Global/LibreOffice.gitignore
    cases = [
        CheckCase(
            "lock-output",
            ".~lock.report.odt#",
            True,
            ".~lock.*#",
            4,
            "LibreOffice Writer runtime lock file created when report.odt is open",
        ),
        CheckCase(
            "lock-output",
            "docs/.~lock.budget 2026.ods#",
            True,
            ".~lock.*#",
            4,
            "LibreOffice Calc lock file in subdirectory with spaces in filename",
        ),
        CheckCase(
            "lock-output",
            "slides/.~lock.presentation.odp#",
            True,
            ".~lock.*#",
            4,
            "LibreOffice Impress lock file created during editing session",
        ),
        CheckCase(
            "source-document",
            "report.odt",
            False,
            None,
            None,
            "Source Writer document must remain tracked/visible",
        ),
        CheckCase(
            "source-document",
            "docs/budget 2026.ods",
            False,
            None,
            None,
            "Source Calc spreadsheet must remain tracked/visible",
        ),
        CheckCase(
            "source-document",
            "slides/presentation.odp",
            False,
            None,
            None,
            "Source Impress presentation must remain tracked/visible",
        ),
        CheckCase(
            "nonmatching-similar",
            ".~lock.report.odt",
            False,
            None,
            None,
            "Missing trailing '#' does not match LibreOffice lock format",
        ),
        CheckCase(
            "nonmatching-similar",
            "lock.report.odt#",
            False,
            None,
            None,
            "Missing '.~' prefix does not match LibreOffice lock format",
        ),
    ]

    results = []
    failures = []

    with tempfile.TemporaryDirectory(prefix=f"{TASK_ID}_") as tmp:
        repo_dir = Path(tmp) / "repo"
        repo_dir.mkdir()
        assert run_git(repo_dir, "init").returncode == 0
        run_git(repo_dir, "config", "user.name", "Tester")
        run_git(repo_dir, "config", "user.email", "tester@example.com")
        shutil.copyfile(template_path, repo_dir / ".gitignore")

        # Create realistic LibreOffice lock payload & source documents in temp repo
        for case in cases:
            target = repo_dir / case.path
            target.parent.mkdir(parents=True, exist_ok=True)
            if case.expected_ignored:
                target.write_text(",Pratham,localhost,01.12.2026 17:50,file:///tmp/lo;", encoding="utf-8")
            else:
                target.write_text("source document content\n", encoding="utf-8")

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

        # Verify tracked source document remains tracked even when its lock file is ignored
        tracked_repo = Path(tmp) / "tracked_repo"
        tracked_repo.mkdir()
        assert run_git(tracked_repo, "init").returncode == 0
        run_git(tracked_repo, "config", "user.name", "Tester")
        run_git(tracked_repo, "config", "user.email", "tester@example.com")
        shutil.copyfile(template_path, tracked_repo / ".gitignore")
        (tracked_repo / "report.odt").write_text("source v1\n", encoding="utf-8")
        assert run_git(tracked_repo, "add", ".gitignore", "report.odt").returncode == 0
        assert run_git(tracked_repo, "commit", "-m", "track source document").returncode == 0
        (tracked_repo / "report.odt").write_text("source v2\n", encoding="utf-8")
        (tracked_repo / ".~lock.report.odt#").write_text(",Tester,host,01.12.2026,file:///tmp;", encoding="utf-8")
        tracked_status = run_git(tracked_repo, "status", "--porcelain").stdout.rstrip("\n").splitlines()
        tracked_ok = (
            " M report.odt" in tracked_status
            and all(".~lock.report.odt#" not in line for line in tracked_status)
        )
        if not tracked_ok:
            failures.append({"check": "tracked_source_vs_lock", "status": tracked_status, "passed": False})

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
            "tracked_source_vs_lock_passed": tracked_ok,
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
        f"- **Tracked source document vs ignored lock (`git status --porcelain`)**: `{'PASS' if tracked_ok else 'FAIL'}`",
        "",
        "| Category | Path | Expected Ignored | Actual Ignored | Rule (Line) | Provenance | Status |",
        "|---|---|---:|---:|---|---|---|",
    ]
    for r in results:
        rule_desc = f"`{r['actual_rule']}` (L{r['actual_line']})" if r["actual_rule"] else "— (not ignored)"
        lines.append(
            f"| `{r['category']}` | `{r['path']}` | `{r['expected_ignored']}` | "
            f"`{r['actual_ignored']}` | {rule_desc} | {r['provenance_note']} | "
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
