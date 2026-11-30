#!/usr/bin/env python3
"""Verification script for R46-T033 (Global/BricxCC.gitignore)."""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


REPO_ROOT = Path(__file__).resolve().parents[2]
TEMPLATE_PATH = REPO_ROOT / "Global" / "BricxCC.gitignore"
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


def run_case(
    title: str,
    gitignore_content: str | None,
    fixtures: list[tuple[str, bool, str | None, str]],
) -> list[str]:
    out = [f"Scenario: {title}"]
    with tempfile.TemporaryDirectory(prefix="r46-t033-") as tmp:
        repo = Path(tmp)
        init_res = run_git(repo, "init", "-q")
        if init_res.returncode != 0:
            raise RuntimeError(f"git init failed: {init_res.stderr}")

        if gitignore_content is None:
            shutil.copy2(TEMPLATE_PATH, repo / ".gitignore")
        else:
            (repo / ".gitignore").write_text(gitignore_content, encoding="utf-8")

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

        for rel_path, expected_ignored, expected_rule, note in fixtures:
            res = run_git(repo, "check-ignore", "-v", "--no-index", rel_path)
            parsed = parse_check_ignore(res.stdout)

            if expected_rule is not None:
                assert res.returncode == 0, f"Expected exit 0 for {rel_path}, got {res.returncode}"
                assert parsed is not None, f"Expected output for {rel_path}"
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
            out.append(
                f"  - {rel_path} | expected={expected_state} rule={expected_rule or 'none'} "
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
        "Task: R46-T033 (Global/BricxCC.gitignore)",
        f"Git version: {git_version}",
        f"Python version: {python_version}",
        f"Template: {TEMPLATE_PATH.relative_to(REPO_ROOT)}",
        "",
    ]

    # 1. Real template fixtures
    lines.extend(
        run_case(
            "Real Global/BricxCC.gitignore template",
            None,
            [
                ("backup.bak", True, "*.bak", "matches *.bak at root"),
                ("src/old.bak", True, "*.bak", "matches *.bak in subdirectory"),
                ("symbols.sym", True, "*.sym", "matches *.sym at root"),
                ("src/debug.sym", True, "*.sym", "matches *.sym in subdirectory"),
                ("main.nxc", False, None, "nonmatching source file"),
                ("backup.bak1", False, None, "near-miss: .bak1"),
                ("symbols.sym2", False, None, "near-miss: .sym2"),
            ],
        )
    )

    # 2. Negation AFTER *.bak -> last match (!important.bak) wins
    lines.extend(
        run_case(
            "Negation after *.bak (last match wins -> important.bak un-ignored)",
            "*.bak\n*.sym\n!important.bak\n",
            [
                ("other.bak", True, "*.bak", "ignored by *.bak"),
                ("important.bak", False, "!important.bak", "re-included because !important.bak is last match"),
                ("symbols.sym", True, "*.sym", "ignored by *.sym"),
                ("main.nxc", False, None, "nonmatching source file"),
            ],
        )
    )

    # 3. Negation BEFORE *.bak -> last match (*.bak) wins
    lines.extend(
        run_case(
            "Negation before *.bak (last match wins -> important.bak still ignored)",
            "!important.bak\n*.bak\n*.sym\n",
            [
                ("other.bak", True, "*.bak", "ignored by *.bak"),
                ("important.bak", True, "*.bak", "still ignored because *.bak comes after !important.bak"),
                ("symbols.sym", True, "*.sym", "ignored by *.sym"),
                ("main.nxc", False, None, "nonmatching source file"),
            ],
        )
    )

    lines.extend(
        [
            "Notes:",
            "  - For a path re-included by a '!' rule, `git check-ignore -v` still exits 0 and prints",
            "    the negation pattern (it reports the deciding rule). The check therefore treats",
            "    exit 0 + pattern starting with '!' as NOT ignored, and confirms it with git status.",
            "  - Scenario 3 shows order matters: a '!' line placed before *.bak has no effect.",
        ]
    )

    RESULTS_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"All R46-T033 checks passed. Results written to {RESULTS_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
