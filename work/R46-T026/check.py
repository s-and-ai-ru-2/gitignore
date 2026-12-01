#!/usr/bin/env python3
"""Regression & portability check for R46-T026 (Actionscript.gitignore)."""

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

TASK_ID = "R46-T026"
TEMPLATE_REL = Path("Actionscript.gitignore")
REPO_ROOT = Path(__file__).resolve().parents[2]
WORK_DIR = Path(__file__).resolve().parent


@dataclass
class CheckCase:
    pattern_group: str
    path: str
    is_dir_fixture: bool
    ignorecase: bool
    expected_ignored: bool
    expected_rule: Optional[str]
    expected_line: Optional[int]
    note: str


def run_git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        text=True,
        capture_output=True,
        check=False,
    )


def detect_fs_case_sensitive(temp_dir: Path) -> bool:
    probe_lower = temp_dir / "case_probe_tmp"
    probe_upper = temp_dir / "CASE_PROBE_TMP"
    probe_lower.write_text("probe\n", encoding="utf-8")
    case_sensitive = not probe_upper.exists()
    probe_lower.unlink()
    return case_sensitive


def parse_check_ignore(stdout: str) -> tuple[Optional[str], Optional[int], Optional[str]]:
    line = stdout.strip()
    if not line:
        return None, None, None
    # Format: <source>:<linenum>:<pattern>\t<pathname>
    meta, matched_path = line.split("\t", 1)
    source_part, linenum_str, pattern = meta.split(":", 2)
    return pattern, int(linenum_str), matched_path


def create_fixture(repo_dir: Path, rel_path: str, is_dir_fixture: bool) -> None:
    target = repo_dir / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        return
    if is_dir_fixture:
        target.write_text("fixture\n", encoding="utf-8")
    else:
        target.write_text("fixture\n", encoding="utf-8")


def main() -> int:
    template_path = REPO_ROOT / TEMPLATE_REL
    if not template_path.is_file():
        print(f"ERROR: Missing template {template_path}", file=sys.stderr)
        return 1

    git_version = run_git(REPO_ROOT, "--version").stdout.strip()
    python_version = sys.version.split()[0]

    cases = [
        # bin-debug/ (line 6) - use non-.swf assets so *.swf does not mask case behavior
        CheckCase("bin-debug/", "bin-debug/index.html", True, False, True, "bin-debug/", 6, "Standard lowercase directory"),
        CheckCase("bin-debug/", "my app/bin-debug/space file.html", True, False, True, "bin-debug/", 6, "Space-containing path"),
        CheckCase("bin-debug/", "BIN-DEBUG/index.html", True, False, False, None, None, "Uppercase dir on core.ignorecase=false"),
        CheckCase("bin-debug/", "BIN-DEBUG/index.html", True, True, True, "bin-debug/", 6, "Uppercase dir on core.ignorecase=true"),
        CheckCase("bin-debug/", "bin-debug", False, False, False, None, None, "Regular file with same name (trailing /)"),
        CheckCase("bin-debug/", "src/bin-debug-notes.as", False, False, False, None, None, "Nonmatching source filename"),
        # bin-release/ (line 7)
        CheckCase("bin-release/", "bin-release/index.html", True, False, True, "bin-release/", 7, "Standard lowercase directory"),
        CheckCase("bin-release/", "release dir/bin-release/my build.html", True, False, True, "bin-release/", 7, "Space-containing path"),
        CheckCase("bin-release/", "Bin-Release/index.html", True, False, False, None, None, "Mixed-case dir on core.ignorecase=false"),
        CheckCase("bin-release/", "Bin-Release/index.html", True, True, True, "bin-release/", 7, "Mixed-case dir on core.ignorecase=true"),
        CheckCase("bin-release/", "bin-release", False, False, False, None, None, "Regular file with same name (trailing /)"),
        CheckCase("bin-release/", "bin-release-guide.md", False, False, False, None, None, "Nonmatching documentation file"),
        # [Oo]bj/ (line 8)
        CheckCase("[Oo]bj/", "obj/Main.abc", True, False, True, "[Oo]bj/", 8, "Lowercase obj directory"),
        CheckCase("[Oo]bj/", "Obj/Main.abc", True, False, True, "[Oo]bj/", 8, "Capitalized Obj directory on case-sensitive git"),
        CheckCase("[Oo]bj/", "sub dir/Obj/space artifact.o", True, False, True, "[Oo]bj/", 8, "Space-containing path under Obj/"),
        CheckCase("[Oo]bj/", "OBJ/Main.abc", True, False, False, None, None, "All-caps OBJ/ on core.ignorecase=false"),
        CheckCase("[Oo]bj/", "OBJ/Main.abc", True, True, True, "[Oo]bj/", 8, "All-caps OBJ/ on core.ignorecase=true"),
        CheckCase("[Oo]bj/", "obj", False, False, False, None, None, "Regular file named obj (trailing /)"),
        CheckCase("[Oo]bj/", "object/Main.as", True, False, False, None, None, "Nonmatching directory prefix"),
        # Legitimate source & config files preserved
        CheckCase("preserved", "src/Main.as", False, False, False, None, None, "ActionScript source file"),
        CheckCase("preserved", ".project", False, False, False, None, None, "Eclipse project file"),
        CheckCase("preserved", ".actionScriptProperties", False, False, False, None, None, "ActionScript properties"),
        CheckCase("preserved", ".flexProperties", False, False, False, None, None, "Flex properties"),
    ]

    results = []
    failures = []

    with tempfile.TemporaryDirectory(prefix=f"{TASK_ID}_") as tmp:
        tmp_path = Path(tmp)
        fs_case_sensitive = detect_fs_case_sensitive(tmp_path)

        # Probe default git init core.ignorecase
        probe_repo = tmp_path / "probe_repo"
        probe_repo.mkdir()
        run_git(probe_repo, "init")
        default_ignorecase = run_git(probe_repo, "config", "--get", "core.ignorecase").stdout.strip()

        # Run case-by-case in clean sub-repos partitioned by ignorecase setting
        # (and separate file vs dir conflict cases like 'bin-debug' file vs 'bin-debug/' dir)
        for idx, case in enumerate(cases):
            repo_dir = tmp_path / f"repo_{idx}"
            repo_dir.mkdir()
            init_res = run_git(repo_dir, "init")
            assert init_res.returncode == 0, init_res.stderr
            shutil.copyfile(template_path, repo_dir / ".gitignore")
            run_git(repo_dir, "config", "core.ignorecase", "true" if case.ignorecase else "false")

            create_fixture(repo_dir, case.path, case.is_dir_fixture)
            res = run_git(repo_dir, "check-ignore", "-v", "--no-index", case.path)
            actual_ignored = res.returncode == 0
            if res.returncode not in (0, 1):
                raise RuntimeError(f"Unexpected git check-ignore exit {res.returncode}: {res.stderr}")

            actual_rule, actual_line, _ = parse_check_ignore(res.stdout)

            # Verify git status --porcelain visibility for untracked fixtures
            status_res = run_git(repo_dir, "status", "--porcelain", "--", case.path)
            status_out = status_res.stdout.strip()
            if not case.expected_ignored:
                expected_status_visible = True
                actual_status_visible = f"?? {case.path}" in status_out or status_out.startswith("?? ")
            else:
                expected_status_visible = False
                actual_status_visible = bool(status_out)

            passed = (
                actual_ignored == case.expected_ignored
                and actual_rule == case.expected_rule
                and actual_line == case.expected_line
                and actual_status_visible == expected_status_visible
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

        # Verify tracked-file behavior with git status --porcelain
        tracked_repo = tmp_path / "tracked_repo"
        tracked_repo.mkdir()
        run_git(tracked_repo, "init")
        run_git(tracked_repo, "config", "user.name", "Tester")
        run_git(tracked_repo, "config", "user.email", "tester@example.com")
        shutil.copyfile(template_path, tracked_repo / ".gitignore")
        (tracked_repo / "src").mkdir()
        (tracked_repo / "src" / "Main.as").write_text("package {}\n", encoding="utf-8")
        (tracked_repo / "bin-debug").mkdir()
        (tracked_repo / "bin-debug" / "forced.swf").write_text("v1\n", encoding="utf-8")
        run_git(tracked_repo, "add", ".gitignore", "src/Main.as")
        run_git(tracked_repo, "add", "-f", "bin-debug/forced.swf")
        run_git(tracked_repo, "commit", "-m", "initial")

        # Modify tracked file inside ignored directory and add an untracked ignored file
        (tracked_repo / "bin-debug" / "forced.swf").write_text("v2\n", encoding="utf-8")
        (tracked_repo / "bin-debug" / "untracked.swf").write_text("ignored\n", encoding="utf-8")
        tracked_status = run_git(tracked_repo, "status", "--porcelain").stdout.rstrip("\n").splitlines()
        tracked_ok = (
            " M bin-debug/forced.swf" in tracked_status
            and all("untracked.swf" not in line for line in tracked_status)
        )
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
        "environment": {
            "filesystem_case_sensitive": fs_case_sensitive,
            "default_git_core_ignorecase": default_ignorecase,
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
        f"- **Filesystem case-sensitive**: `{fs_case_sensitive}`",
        f"- **Default `git init` `core.ignorecase`**: `{default_ignorecase}`",
        f"- **Tracked-file behavior (`git status --porcelain`)**: `{'PASS' if tracked_ok else 'FAIL'}`",
        "",
        "| Pattern Group | Path | `core.ignorecase` | Expected Ignored | Actual Ignored | Rule (Line) | Status |",
        "|---|---|---:|---:|---:|---|---|",
    ]
    for r in results:
        rule_desc = f"`{r['actual_rule']}` (L{r['actual_line']})" if r["actual_rule"] else "— (not ignored)"
        lines.append(
            f"| `{r['pattern_group']}` | `{r['path']}` | `{r['ignorecase']}` | "
            f"`{r['expected_ignored']}` | `{r['actual_ignored']}` | {rule_desc} | "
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
