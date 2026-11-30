#!/usr/bin/env python3
"""Verification script for R46-T032 (R.gitignore)."""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


REPO_ROOT = Path(__file__).resolve().parents[2]
TEMPLATE_PATH = REPO_ROOT / "R.gitignore"
RESULTS_PATH = Path(__file__).resolve().parent / "results.txt"


def run_git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        text=True,
        capture_output=True,
        check=False,
    )


def parse_check_ignore(stdout: str) -> tuple[str, str, str] | None:
    line = stdout.strip().splitlines()[0] if stdout.strip() else ""
    if not line:
        return None
    meta, path = line.split("\t", 1)
    parts = meta.split(":", 2)
    return parts[1], parts[2], path


def main() -> int:
    if not __debug__:
        # The checks rely on assert; python -O strips them and would hide failures.
        print("ERROR: run without -O so the assertions are enforced", file=sys.stderr)
        return 2
    git_version = run_git(REPO_ROOT, "--version").stdout.strip()
    python_version = sys.version.split()[0]

    with tempfile.TemporaryDirectory(prefix="r46-t032-") as tmp:
        repo = Path(tmp)
        init_res = run_git(repo, "init", "-q")
        if init_res.returncode != 0:
            raise RuntimeError(f"git init failed: {init_res.stderr}")

        shutil.copy2(TEMPLATE_PATH, repo / ".gitignore")

        fixtures = [
            # Unanchored focus patterns at root + two nested directories
            (".Rhistory", True, ".Rhistory", "root .Rhistory"),
            ("analysis/.Rhistory", True, ".Rhistory", "nested (depth 1) .Rhistory"),
            ("pkg/tests/.Rhistory", True, ".Rhistory", "nested (depth 2) .Rhistory"),
            (".Rapp.history", True, ".Rapp.history", "root .Rapp.history"),
            ("analysis/.Rapp.history", True, ".Rapp.history", "nested (depth 1) .Rapp.history"),
            ("pkg/tests/.Rapp.history", True, ".Rapp.history", "nested (depth 2) .Rapp.history"),
            (".RData", True, ".RData", "root .RData"),
            ("analysis/.RData", True, ".RData", "nested (depth 1) .RData"),
            ("pkg/tests/.RData", True, ".RData", "nested (depth 2) .RData"),
            # Deliberately nonmatching near-misses for focus patterns
            ("history.R", False, None, "nonmatching: history.R"),
            ("analysis/.Rhistory.bak", False, None, "nonmatching: .Rhistory.bak"),
            ("pkg/Rapp.history", False, None, "nonmatching: Rapp.history without the leading dot"),
            ("pkg/tests/.RData2", False, None, "nonmatching: .RData2"),
            # Contrast with root-anchored rule /*.tar.gz in the same template
            ("pkg_1.0.tar.gz", True, "/*.tar.gz", "root-anchored /*.tar.gz matches at root"),
            ("analysis/pkg_1.0.tar.gz", False, None, "root-anchored /*.tar.gz does NOT match nested path"),
        ]

        for rel_path, _, _, _ in fixtures:
            target = repo / rel_path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("fixture\n", encoding="utf-8")

        status_res = run_git(repo, "status", "--porcelain", "-uall")
        if status_res.returncode != 0:
            raise RuntimeError(f"git status failed: {status_res.stderr}")
        untracked = {
            line[3:] for line in status_res.stdout.splitlines() if line.startswith("?? ")
        }

        lines = [
            "Task: R46-T032 (R.gitignore)",
            f"Git version: {git_version}",
            f"Python version: {python_version}",
            f"Template: {TEMPLATE_PATH.relative_to(REPO_ROOT)}",
            "",
            "Checks:",
        ]

        for rel_path, expected_ignored, expected_rule, note in fixtures:
            res = run_git(repo, "check-ignore", "-v", "--no-index", rel_path)
            parsed = parse_check_ignore(res.stdout)

            if expected_ignored:
                assert res.returncode == 0, f"Expected exit 0 for {rel_path}, got {res.returncode}"
                assert parsed is not None, f"Expected check-ignore output for {rel_path}"
                rule_line, matched_pattern, _ = parsed
                assert matched_pattern == expected_rule, (
                    f"{rel_path}: expected pattern {expected_rule!r}, got {matched_pattern!r}"
                )
            else:
                assert res.returncode == 1, (
                    f"Expected exit 1 for {rel_path}, got {res.returncode} ({res.stdout.strip()})"
                )
                rule_line, matched_pattern = "-", "none"

            is_visible = rel_path in untracked
            assert is_visible == (not expected_ignored), (
                f"{rel_path}: git status visibility={is_visible}, expected_ignored={expected_ignored}"
            )

            expected_state = "ignored" if expected_ignored else "not-ignored"
            lines.append(
                f"  - {rel_path} | expected={expected_state} rule={expected_rule or 'none'} "
                f"| actual=exit:{res.returncode} line:{rule_line} pattern:{matched_pattern} | {note}"
            )

        lines.append("")
        lines.append("git status --porcelain -uall:")
        for status_line in status_res.stdout.splitlines():
            lines.append(f"  {status_line}")

    RESULTS_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"All R46-T032 checks passed. Results written to {RESULTS_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
