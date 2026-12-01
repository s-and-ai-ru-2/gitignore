#!/usr/bin/env python3
"""Directory-vs-file fixture checks for Angular.gitignore (R46-T044)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

REPO_ROOT = Path(__file__).resolve().parents[2]
TEMPLATE_PATH = REPO_ROOT / "Angular.gitignore"
RESULTS_PATH = Path(__file__).resolve().parent / "results.txt"


@dataclass(frozen=True)
class Case:
    path: str
    expected_ignored: bool
    expected_pattern: str | None
    note: str


DIR_REPO_CASES: tuple[Case, ...] = (
    Case("dist/main.js", True, "/dist/", "root dist/ directory ignored"),
    Case("out-tsc/app.js", True, "/out-tsc/", "root out-tsc/ directory ignored"),
    Case("tmp/cache.txt", True, "/tmp/", "root tmp/ directory ignored"),
    Case("packages/app/dist/main.js", False, None, "nested dist/ stays visible (leading / anchors /dist/)"),
    Case("packages/app/out-tsc/app.js", False, None, "nested out-tsc/ stays visible (leading / anchors /out-tsc/)"),
    Case("packages/app/tmp/cache.txt", False, None, "nested tmp/ stays visible (leading / anchors /tmp/)"),
    Case("dist-backup/main.js", False, None, "near-miss dir dist-backup/ stays visible"),
)

FILE_REPO_CASES: tuple[Case, ...] = (
    Case("dist", False, None, "regular file named dist stays visible (trailing / requires a directory)"),
    Case("out-tsc", False, None, "regular file named out-tsc stays visible (trailing / requires a directory)"),
    Case("tmp", False, None, "regular file named tmp stays visible (trailing / requires a directory)"),
)


def run_git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", "-C", str(cwd), *args], text=True, capture_output=True, check=False)


def fail(message: str) -> None:
    raise AssertionError(message)


def template_rule_lines(template: Path) -> dict[str, int]:
    return {
        line: idx
        for idx, line in enumerate(template.read_text(encoding="utf-8").splitlines(), start=1)
        if line and not line.startswith("#")
    }


def parse_check_ignore(stdout: str) -> tuple[int, str] | None:
    raw = stdout.strip()
    if not raw:
        return None
    meta = raw.splitlines()[0].split("\t", 1)[0]
    parts = meta.split(":", 2)
    if len(parts) != 3:
        fail(f"Unexpected check-ignore output: {raw!r}")
    return int(parts[1]), parts[2]


def run_repo_cases(label: str, cases: tuple[Case, ...], rule_lines: dict[str, int]) -> list[str]:
    lines = [f"Repo [{label}]:"]
    with tempfile.TemporaryDirectory(prefix=f"r46-t044-{label}-") as tmpdir:
        repo = Path(tmpdir)
        if run_git(repo, "init", "-q").returncode != 0:
            fail(f"git init failed in {label}")
        shutil.copy2(TEMPLATE_PATH, repo / ".gitignore")

        for item in cases:
            target = repo / item.path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("fixture\n", encoding="utf-8")

        status = run_git(repo, "status", "--porcelain", "-uall")
        if status.returncode != 0:
            fail(f"git status failed in {label}: {status.stderr.strip()}")
        visible = {line[3:] for line in status.stdout.splitlines() if line.startswith("?? ")}
        expected_visible = {item.path for item in cases if not item.expected_ignored} | {".gitignore"}
        if visible != expected_visible:
            fail(f"git status mismatch in {label}: expected {sorted(expected_visible)}, got {sorted(visible)}")

        for item in cases:
            res = run_git(repo, "check-ignore", "-v", "--no-index", item.path)
            parsed = parse_check_ignore(res.stdout)
            if item.expected_ignored:
                if res.returncode != 0 or parsed is None:
                    fail(f"Expected {item.path!r} ignored in {label}, got exit {res.returncode}")
                line_no, pattern = parsed
                expected_line = rule_lines.get(item.expected_pattern or "")
                if pattern != item.expected_pattern or line_no != expected_line:
                    fail(
                        f"Rule mismatch for {item.path!r}: expected {item.expected_pattern!r} (line {expected_line}), "
                        f"got {pattern!r} (line {line_no})"
                    )
                actual = f"ignored by line {line_no} ({pattern})"
            else:
                if res.returncode != 1 or parsed is not None:
                    fail(f"Expected {item.path!r} visible in {label}, got exit {res.returncode}")
                actual = "not ignored (exit 1, visible in git status)"

            expected = f"ignored by {item.expected_pattern}" if item.expected_ignored else "not ignored"
            lines.append(f"  PASS | {item.path:<28} | expected: {expected:<22} | actual: {actual} | {item.note}")

    return lines


def main() -> int:
    rule_lines = template_rule_lines(TEMPLATE_PATH)
    report = [
        "Task: R46-T044 — Angular.gitignore (directory vs file matching in separate repos)",
        f"Git: {run_git(REPO_ROOT, '--version').stdout.strip()}",
        f"Python: {sys.version.split()[0]}",
        "",
        *run_repo_cases("directories_and_nested", DIR_REPO_CASES, rule_lines),
        "",
        *run_repo_cases("files_same_basename", FILE_REPO_CASES, rule_lines),
        "",
        f"Summary: {len(DIR_REPO_CASES) + len(FILE_REPO_CASES)} checks passed across separate directory and file repos.",
    ]
    RESULTS_PATH.write_text("\n".join(report) + "\n", encoding="utf-8")
    print(f"R46-T044: {len(DIR_REPO_CASES) + len(FILE_REPO_CASES)} checks passed -> {RESULTS_PATH.name}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except AssertionError as exc:
        print(f"FAILED: {exc}", file=sys.stderr)
        raise SystemExit(1)
