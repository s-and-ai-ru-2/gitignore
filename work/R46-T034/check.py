#!/usr/bin/env python3
"""Verification script for R46-T034 (Global/Lazarus.gitignore)."""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


REPO_ROOT = Path(__file__).resolve().parents[2]
TEMPLATE_PATH = REPO_ROOT / "Global" / "Lazarus.gitignore"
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


def run_repo_case(
    title: str,
    fixtures: list[tuple[str, bool, bool, str | None, str]],
) -> list[str]:
    out = [f"Scenario: {title}"]
    with tempfile.TemporaryDirectory(prefix="r46-t034-") as tmp:
        repo = Path(tmp)
        init_res = run_git(repo, "init", "-q")
        if init_res.returncode != 0:
            raise RuntimeError(f"git init failed: {init_res.stderr}")

        shutil.copy2(TEMPLATE_PATH, repo / ".gitignore")

        for rel_path, is_dir, _, _, _ in fixtures:
            target = repo / rel_path
            if is_dir:
                target.mkdir(parents=True, exist_ok=True)
                (target / "inside.txt").write_text("fixture\n", encoding="utf-8")
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("fixture\n", encoding="utf-8")

        status_res = run_git(repo, "status", "--porcelain", "-uall")
        if status_res.returncode != 0:
            raise RuntimeError(f"git status failed: {status_res.stderr}")
        untracked = {
            line[3:] for line in status_res.stdout.splitlines() if line.startswith("?? ")
        }

        for rel_path, is_dir, expected_ignored, expected_rule, note in fixtures:
            check_arg = f"{rel_path}/" if is_dir else rel_path
            res = run_git(repo, "check-ignore", "-v", "--no-index", check_arg)
            parsed = parse_check_ignore(res.stdout)

            if expected_ignored:
                assert res.returncode == 0, f"Expected exit 0 for {check_arg}, got {res.returncode}"
                assert parsed is not None, f"Expected output for {check_arg}"
                rule_line, matched_pattern, _ = parsed
                assert matched_pattern == expected_rule, (
                    f"{check_arg}: expected pattern {expected_rule!r}, got {matched_pattern!r}"
                )
            else:
                assert res.returncode == 1, (
                    f"Expected exit 1 for {check_arg}, got {res.returncode} ({res.stdout.strip()})"
                )
                rule_line, matched_pattern = "-", "none"

            check_status_path = f"{rel_path}/inside.txt" if is_dir else rel_path
            is_visible = check_status_path in untracked
            assert is_visible == (not expected_ignored), (
                f"{check_status_path}: git status visibility={is_visible}, expected_ignored={expected_ignored}"
            )

            expected_state = "ignored" if expected_ignored else "not-ignored"
            out.append(
                f"  - {check_arg} | expected={expected_state} rule={expected_rule or 'none'} "
                f"| actual=exit:{res.returncode} line:{rule_line} pattern:{matched_pattern} | {note}"
            )

        out.append("  git status --porcelain -uall:")
        for status_line in status_res.stdout.splitlines():
            out.append(f"    {status_line}")
    out.append("")
    return out


def main() -> int:
    if not __debug__:
        # The checks rely on assert; python -O strips them and would hide failures.
        print("ERROR: run without -O so the assertions are enforced", file=sys.stderr)
        return 2
    git_version = run_git(REPO_ROOT, "--version").stdout.strip()
    python_version = sys.version.split()[0]

    lines = [
        "Task: R46-T034 (Global/Lazarus.gitignore)",
        f"Git version: {git_version}",
        f"Python version: {python_version}",
        f"Template: {TEMPLATE_PATH.relative_to(REPO_ROOT)}",
        "",
    ]

    # Repository 1: File fixtures
    lines.extend(
        run_repo_case(
            "File fixtures (same basenames as directory repo)",
            [
                ("app.exe", False, True, "*.exe", "file matches *.exe (no trailing slash)"),
                ("plugin.dll", False, True, "*.dll", "file matches *.dll (no trailing slash)"),
                ("libfoo.so", False, True, "*.so", "file matches *.so (no trailing slash)"),
                ("backup", False, False, None, "file named backup is NOT ignored by backup/ (trailing slash)"),
                ("main.pas", False, False, None, "nonmatching Pascal source file"),
                ("app.exe.bak", False, True, "*.bak", "near-miss: ignored by *.bak, not *.exe"),
                ("app.exe.manifest", False, False, None, "near-miss for *.exe: extension is .manifest"),
                ("plugin.dll.config", False, False, None, "near-miss for *.dll: extension is .config"),
                ("libfoo.so.1", False, False, None, "near-miss for *.so: versioned shared library is NOT ignored"),
            ],
        )
    )

    # Repository 2: Directory fixtures with same basenames
    lines.extend(
        run_repo_case(
            "Directory fixtures (same basenames as file repo)",
            [
                ("app.exe", True, True, "*.exe", "directory matches *.exe (no trailing slash)"),
                ("plugin.dll", True, True, "*.dll", "directory matches *.dll (no trailing slash)"),
                ("libfoo.so", True, True, "*.so", "directory matches *.so (no trailing slash)"),
                ("backup", True, True, "backup/", "directory matches backup/ (trailing slash)"),
                ("src", True, False, None, "nonmatching source directory"),
            ],
        )
    )

    RESULTS_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"All R46-T034 checks passed. Results written to {RESULTS_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
