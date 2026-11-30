#!/usr/bin/env python3
"""Verification script for R46-T031 (Gradle.gitignore)."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


REPO_ROOT = Path(__file__).resolve().parents[2]
TEMPLATE_PATH = REPO_ROOT / "Gradle.gitignore"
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
    # meta format: <source>:<linenum>:<pattern>
    parts = meta.split(":", 2)
    return parts[1], parts[2], path


def main() -> int:
    if not __debug__:
        # The checks rely on assert; python -O strips them and would hide failures.
        print("ERROR: run without -O so the assertions are enforced", file=sys.stderr)
        return 2
    git_version = run_git(REPO_ROOT, "--version").stdout.strip()
    python_version = sys.version.split()[0]

    with tempfile.TemporaryDirectory(prefix="r46-t031-") as tmp:
        repo = Path(tmp)
        init_res = run_git(repo, "init", "-q")
        if init_res.returncode != 0:
            raise RuntimeError(f"git init failed: {init_res.stderr}")

        shutil.copy2(TEMPLATE_PATH, repo / ".gitignore")

        # Create matching and nonmatching fixtures
        fixtures = [
            # (relative_path, is_dir, expected_ignored, expected_rule_or_none, note)
            (".gradle/caches/modules.bin", False, True, ".gradle", "root .gradle directory"),
            ("subproject/.gradle/task.bin", False, True, ".gradle", "nested .gradle directory"),
            ("gradle.properties", False, False, None, "near-miss: gradle.properties"),
            (".gradle-wrapper/info.txt", False, False, None, "near-miss: .gradle-wrapper"),
            ("build/libs/app.jar", False, True, "**/build/", "root build/ directory"),
            ("app/build/classes/Main.class", False, True, "**/build/", "nested app/build/ directory"),
            ("docs/build", False, False, None, "near-miss: regular file named build (trailing slash requires directory)"),
            ("build-logic/conventions.gradle", False, False, None, "near-miss: build-logic/ directory"),
            ("src/main/java/build", True, False, None, "negated build/ dir under src/ (!**/src/**/build/ overrides **/build/)"),
            ("src/main/java/build/Helper.java", False, False, None, "source file inside negated src/**/build/"),
            ("module/src/test/java/build/TestHelper.java", False, False, None, "nested module source file under src/**/build/"),
            ("src/build/Generated.java", False, False, None, "build/ directly under src/ (/**/ also matches zero directories)"),
            ("lib/src-gen/build/out.bin", False, True, "**/build/", "near-miss for the negation: src-gen is not src, so build/ stays ignored"),
        ]

        for rel_path, is_dir, _, _, _ in fixtures:
            target = repo / rel_path
            if is_dir:
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("fixture\n", encoding="utf-8")

        status_res = run_git(repo, "status", "--porcelain", "-uall")
        if status_res.returncode != 0:
            raise RuntimeError(f"git status failed: {status_res.stderr}")
        untracked = {
            line[3:] for line in status_res.stdout.splitlines() if line.startswith("?? ")
        }

        lines = [
            f"Task: R46-T031 (Gradle.gitignore)",
            f"Git version: {git_version}",
            f"Python version: {python_version}",
            f"Template: {TEMPLATE_PATH.relative_to(REPO_ROOT)}",
            "",
            "Checks:",
        ]

        for rel_path, is_dir, expected_ignored, expected_rule, note in fixtures:
            check_arg = f"{rel_path}/" if is_dir else rel_path
            res = run_git(repo, "check-ignore", "-v", "--no-index", check_arg)
            parsed = parse_check_ignore(res.stdout)

            if expected_rule is not None:
                assert res.returncode == 0, f"Expected exit 0 for {check_arg}, got {res.returncode}"
                assert parsed is not None, f"Expected output for {check_arg}"
                rule_line, matched_pattern, _ = parsed
                assert matched_pattern == expected_rule, (
                    f"{check_arg}: expected pattern {expected_rule!r}, got {matched_pattern!r}"
                )
            else:
                assert res.returncode == 1, (
                    f"Expected exit 1 (not ignored) for {check_arg}, got {res.returncode} ({res.stdout.strip()})"
                )
                rule_line, matched_pattern = "-", "none"

            if not is_dir:
                is_visible = rel_path in untracked
                assert is_visible == (not expected_ignored), (
                    f"{rel_path}: git status visibility={is_visible}, expected_ignored={expected_ignored}"
                )

            expected_state = "ignored" if expected_ignored else "not-ignored"
            lines.append(
                f"  - {check_arg} | expected={expected_state} rule={expected_rule or 'none'} "
                f"| actual=exit:{res.returncode} line:{rule_line} pattern:{matched_pattern} | {note}"
            )

        lines.append("")
        lines.append("git status --porcelain -uall:")
        for status_line in status_res.stdout.splitlines():
            lines.append(f"  {status_line}")

    RESULTS_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"All R46-T031 checks passed. Results written to {RESULTS_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
