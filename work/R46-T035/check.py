#!/usr/bin/env python3
"""Verification script for R46-T035 (Python.gitignore)."""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


REPO_ROOT = Path(__file__).resolve().parents[2]
TEMPLATE_PATH = REPO_ROOT / "Python.gitignore"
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

    with tempfile.TemporaryDirectory(prefix="r46-t035-") as tmp:
        repo = Path(tmp)
        init_res = run_git(repo, "init", "-q")
        if init_res.returncode != 0:
            raise RuntimeError(f"git init failed: {init_res.stderr}")

        # Configure local git user for the temporary commit
        run_git(repo, "config", "user.name", "Test User")
        run_git(repo, "config", "user.email", "test@example.com")

        # 1. Commit a matching fixture BEFORE applying Python.gitignore
        tracked_pyc = repo / "tracked.pyc"
        tracked_pyc.write_bytes(b"v1")
        add_res = run_git(repo, "add", "tracked.pyc")
        assert add_res.returncode == 0, add_res.stderr
        commit_res = run_git(repo, "commit", "-q", "-m", "Add tracked.pyc before gitignore")
        assert commit_res.returncode == 0, commit_res.stderr

        # 2. Apply Python.gitignore and modify the already-tracked file
        shutil.copy2(TEMPLATE_PATH, repo / ".gitignore")
        tracked_pyc.write_bytes(b"v2-modified")

        # 3. Create untracked matching and nonmatching fixtures
        fixtures = [
            ("__pycache__/mod.cpython-312.pyc", True, "__pycache__/", "untracked file inside __pycache__/"),
            ("untracked.pyc", True, "*.py[codz]", "untracked .pyc file"),
            ("untracked.pyo", True, "*.py[codz]", "untracked .pyo file"),
            ("untracked.pyd", True, "*.py[codz]", "untracked .pyd file"),
            ("untracked.pyz", True, "*.py[codz]", "untracked .pyz file"),
            ("Foo$py.class", True, "*$py.class", "untracked Jython *$py.class file"),
            ("app.py", False, None, "nonmatching Python source file"),
            # A regular *file* named __pycache__ (in pkg/, because the root already has the directory)
            ("pkg/__pycache__", False, None, "nonmatching: regular file named __pycache__ (needs trailing /)"),
            ("test.pya", False, None, "nonmatching: .pya outside [codz]"),
            ("Foo.class", False, None, "nonmatching: plain .class without $py"),
        ]

        for rel_path, _, _, _ in fixtures:
            target = repo / rel_path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("fixture\n", encoding="utf-8")

        status_res = run_git(repo, "status", "--porcelain", "-uall")
        if status_res.returncode != 0:
            raise RuntimeError(f"git status failed: {status_res.stderr}")
        status_lines = status_res.stdout.splitlines()

        # Verify tracked.pyc is STILL tracked & reported as modified despite matching *.py[codz]
        assert " M tracked.pyc" in status_lines, (
            f"Expected ' M tracked.pyc' in git status, got: {status_lines}"
        )
        # Also verify git check-ignore without --no-index does NOT match tracked.pyc,
        # whereas --no-index DOES show *.py[codz]
        tracked_indexed = run_git(repo, "check-ignore", "-v", "tracked.pyc")
        assert tracked_indexed.returncode == 1, (
            f"Expected tracked.pyc to not be ignored by index check, got {tracked_indexed.returncode}"
        )
        tracked_no_index = run_git(repo, "check-ignore", "-v", "--no-index", "tracked.pyc")
        assert tracked_no_index.returncode == 0
        t_line, t_pat, _ = parse_check_ignore(tracked_no_index.stdout)  # type: ignore[misc]
        assert t_pat == "*.py[codz]"

        untracked = {line[3:] for line in status_lines if line.startswith("?? ")}

        lines = [
            "Task: R46-T035 (Python.gitignore)",
            f"Git version: {git_version}",
            f"Python version: {python_version}",
            f"Template: {TEMPLATE_PATH.relative_to(REPO_ROOT)}",
            "",
            "Tracked vs Untracked comparison:",
            f"  - tracked.pyc (committed before .gitignore, then modified):",
            f"    git status: ' M tracked.pyc' (still tracked; ignore rules do not untrack committed files)",
            f"    git check-ignore -v tracked.pyc -> exit:{tracked_indexed.returncode} (skipped because tracked)",
            f"    git check-ignore -v --no-index tracked.pyc -> exit:{tracked_no_index.returncode} line:{t_line} pattern:{t_pat}",
            "",
            "Untracked fixture checks:",
        ]

        for rel_path, expected_ignored, expected_rule, note in fixtures:
            res = run_git(repo, "check-ignore", "-v", "--no-index", rel_path)
            parsed = parse_check_ignore(res.stdout)

            if expected_ignored:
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
            lines.append(
                f"  - {rel_path} | expected={expected_state} rule={expected_rule or 'none'} "
                f"| actual=exit:{res.returncode} line:{rule_line} pattern:{matched_pattern} | {note}"
            )

        lines.append("")
        lines.append("git status --porcelain -uall:")
        for status_line in status_lines:
            lines.append(f"  {status_line}")

        # 4. The fix: remove tracked.pyc from the index (the file stays on disk).
        rm_res = run_git(repo, "rm", "--cached", "-q", "tracked.pyc")
        assert rm_res.returncode == 0, rm_res.stderr
        after_indexed = run_git(repo, "check-ignore", "-v", "tracked.pyc")
        assert after_indexed.returncode == 0, (
            f"Expected tracked.pyc to be ignored after git rm --cached, got {after_indexed.returncode}"
        )
        a_parsed = parse_check_ignore(after_indexed.stdout)
        assert a_parsed is not None and a_parsed[1] == "*.py[codz]", after_indexed.stdout
        after_status = run_git(repo, "status", "--porcelain", "-uall").stdout.splitlines()
        assert "D  tracked.pyc" in after_status, after_status
        assert "?? tracked.pyc" not in after_status, after_status
        assert (repo / "tracked.pyc").exists(), "git rm --cached must keep the file on disk"

        lines.extend(
            [
                "",
                "After `git rm --cached tracked.pyc` (file kept on disk):",
                f"  git check-ignore -v tracked.pyc -> exit:{after_indexed.returncode} "
                f"line:{a_parsed[0]} pattern:{a_parsed[1]} (now ignored)",
                "  git status shows 'D  tracked.pyc' (staged removal) and no '?? tracked.pyc',",
                "  so once that removal is committed, *.py[codz] keeps the file out of the repository.",
            ]
        )

    RESULTS_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"All R46-T035 checks passed. Results written to {RESULTS_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
