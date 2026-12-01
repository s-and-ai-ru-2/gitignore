#!/usr/bin/env python3
"""Minimal-rule & broader/narrower comparison check for R46-T029 (Global/NetBeans.gitignore)."""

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

TASK_ID = "R46-T029"
TEMPLATE_REL = Path("Global/NetBeans.gitignore")
REPO_ROOT = Path(__file__).resolve().parents[2]
WORK_DIR = Path(__file__).resolve().parent


@dataclass
class CheckCase:
    pattern_group: str
    path: str
    expected_ignored: bool
    expected_rule: Optional[str]
    expected_line: Optional[int]
    note: str


@dataclass
class ComparisonCase:
    variant_name: str
    rule_tested: str
    path: str
    expected_ignored: bool
    classification: str
    note: str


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

    # Line numbers in Global/NetBeans.gitignore:
    # L4: **/nbproject/private/
    # L5: **/nbproject/Makefile-*.mk
    # L6: **/nbproject/Package-*.bash
    cases = [
        CheckCase("**/nbproject/private/", "nbproject/private/private.properties", True, "**/nbproject/private/", 4, "Root NetBeans private folder"),
        CheckCase("**/nbproject/private/", "modules/app/nbproject/private/config.xml", True, "**/nbproject/private/", 4, "Nested subproject NetBeans private folder"),
        CheckCase("**/nbproject/private/", "nbproject/project.xml", False, None, None, "Shared NetBeans project config must stay tracked"),
        CheckCase("**/nbproject/private/", "src/private/AuthConfig.java", False, None, None, "Unrelated 'private/' directory must stay tracked"),
        CheckCase("**/nbproject/Makefile-*.mk", "nbproject/Makefile-Debug.mk", True, "**/nbproject/Makefile-*.mk", 5, "Root NetBeans generated Makefile"),
        CheckCase("**/nbproject/Makefile-*.mk", "modules/app/nbproject/Makefile-Release.mk", True, "**/nbproject/Makefile-*.mk", 5, "Nested NetBeans generated Makefile"),
        CheckCase("**/nbproject/Makefile-*.mk", "src/Makefile-helper.mk", False, None, None, "Non-nbproject Makefile-*.mk must stay tracked"),
        CheckCase("**/nbproject/Makefile-*.mk", "nbproject/Makefile-notes.txt", False, None, None, "Non-.mk file inside nbproject/ must stay tracked"),
        CheckCase("**/nbproject/Package-*.bash", "nbproject/Package-Debug.bash", True, "**/nbproject/Package-*.bash", 6, "Root NetBeans packaging script"),
        CheckCase("**/nbproject/Package-*.bash", "modules/app/nbproject/Package-Release.bash", True, "**/nbproject/Package-*.bash", 6, "Nested NetBeans packaging script"),
        CheckCase("**/nbproject/Package-*.bash", "scripts/Package-app.bash", False, None, None, "Project packaging script outside nbproject/ must stay tracked"),
        CheckCase("**/nbproject/Package-*.bash", "nbproject/Package-notes.md", False, None, None, "Non-.bash file inside nbproject/ must stay tracked"),
        CheckCase("preserved", "src/Main.java", False, None, None, "Application source file"),
    ]

    comparison_cases = [
        ComparisonCase(
            "broader (private/)",
            "private/",
            "src/private/AuthConfig.java",
            True,
            "false_positive",
            "Broader rule 'private/' wrongly hides non-NetBeans application source",
        ),
        ComparisonCase(
            "narrower (/nbproject/private/)",
            "/nbproject/private/",
            "modules/app/nbproject/private/config.xml",
            False,
            "false_negative",
            "Narrower root-anchored rule '/nbproject/private/' misses nested module private folder",
        ),
        ComparisonCase(
            "existing (**/nbproject/private/)",
            "**/nbproject/private/",
            "src/private/AuthConfig.java",
            False,
            "true_negative",
            "Existing rule preserves unrelated src/private/ source",
        ),
        ComparisonCase(
            "existing (**/nbproject/private/)",
            "**/nbproject/private/",
            "modules/app/nbproject/private/config.xml",
            True,
            "true_positive",
            "Existing rule catches nested subproject nbproject/private/",
        ),
    ]

    results = []
    comparison_results = []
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

        # Evaluate temporary broader vs narrower alternatives in isolated temp repos
        for idx, comp in enumerate(comparison_cases):
            comp_repo = Path(tmp) / f"comp_{idx}"
            comp_repo.mkdir()
            assert run_git(comp_repo, "init").returncode == 0
            (comp_repo / ".gitignore").write_text(comp.rule_tested + "\n", encoding="utf-8")
            target = comp_repo / comp.path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("fixture\n", encoding="utf-8")

            res = run_git(comp_repo, "check-ignore", "-v", "--no-index", comp.path)
            if res.returncode not in (0, 1):
                raise RuntimeError(f"Unexpected git check-ignore exit {res.returncode}: {res.stderr}")
            actual_ignored = res.returncode == 0
            actual_rule, actual_line = parse_check_ignore(res.stdout)
            passed = actual_ignored == comp.expected_ignored
            rec = {
                **asdict(comp),
                "actual_ignored": actual_ignored,
                "actual_rule": actual_rule,
                "actual_line": actual_line,
                "passed": passed,
            }
            comparison_results.append(rec)
            if not passed:
                failures.append(rec)

        # Verify tracked-file behavior
        tracked_repo = Path(tmp) / "tracked_repo"
        tracked_repo.mkdir()
        assert run_git(tracked_repo, "init").returncode == 0
        run_git(tracked_repo, "config", "user.name", "Tester")
        run_git(tracked_repo, "config", "user.email", "tester@example.com")
        shutil.copyfile(template_path, tracked_repo / ".gitignore")
        (tracked_repo / "nbproject" / "private").mkdir(parents=True)
        (tracked_repo / "nbproject" / "project.xml").write_text("<project/>\n", encoding="utf-8")
        (tracked_repo / "nbproject" / "private" / "private.properties").write_text("secret=1\n", encoding="utf-8")
        assert run_git(tracked_repo, "add", ".gitignore", "nbproject/project.xml").returncode == 0
        assert run_git(tracked_repo, "commit", "-m", "track shared nbproject config").returncode == 0
        (tracked_repo / "nbproject" / "project.xml").write_text("<project updated='true'/>\n", encoding="utf-8")
        tracked_status = run_git(tracked_repo, "status", "--porcelain").stdout.rstrip("\n").splitlines()
        tracked_ok = tracked_status == [" M nbproject/project.xml"]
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
            "total_comparison_cases": len(comparison_results),
            "passed_comparison_cases": sum(1 for r in comparison_results if r["passed"]),
            "failed_cases": len(failures),
            "tracked_file_behavior_passed": tracked_ok,
        },
        "results": results,
        "comparison_results": comparison_results,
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
        "## Template Rule Checks",
        "",
        "| Pattern Group | Path | Expected Ignored | Actual Ignored | Rule (Line) | Note | Status |",
        "|---|---|---:|---:|---|---|---|",
    ]
    for r in results:
        rule_desc = f"`{r['actual_rule']}` (L{r['actual_line']})" if r["actual_rule"] else "— (not ignored)"
        lines.append(
            f"| `{r['pattern_group']}` | `{r['path']}` | `{r['expected_ignored']}` | "
            f"`{r['actual_ignored']}` | {rule_desc} | {r['note']} | "
            f"{'PASS' if r['passed'] else 'FAIL'} |"
        )
    lines.extend([
        "",
        "## Broader vs Narrower Rule Comparison",
        "",
        "| Variant | Tested Rule | Path | Ignored | Classification | Note | Status |",
        "|---|---|---|---:|---|---|---|",
    ])
    for c in comparison_results:
        lines.append(
            f"| `{c['variant_name']}` | `{c['rule_tested']}` | `{c['path']}` | "
            f"`{c['actual_ignored']}` | `{c['classification']}` | {c['note']} | "
            f"{'PASS' if c['passed'] else 'FAIL'} |"
        )
    (WORK_DIR / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    if failures:
        print(f"FAIL: {len(failures)} assertion(s) failed.", file=sys.stderr)
        return 1

    print(
        f"PASS: {len(results)}/{len(results)} template cases and "
        f"{len(comparison_results)}/{len(comparison_results)} comparison cases passed for {TASK_ID}."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
