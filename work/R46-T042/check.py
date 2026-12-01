#!/usr/bin/env python3
"""Nested-path and anchoring checks for Processing.gitignore (R46-T042)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import subprocess
import sys
import tempfile

REPO_ROOT = Path(__file__).resolve().parents[2]
TEMPLATE_PATH = REPO_ROOT / "Processing.gitignore"
RESULTS_PATH = Path(__file__).resolve().parent / "results.txt"


@dataclass(frozen=True)
class Case:
    path: str
    expected_ignored: bool
    expected_pattern: str | None
    note: str


DEPTH_CASES: tuple[Case, ...] = (
    # Root (depth 0)
    Case(".DS_Store", True, ".DS_Store", "root .DS_Store"),
    Case("applet/sketch.class", True, "applet", "root applet directory"),
    Case("application.linux-arm64/run.sh", True, "application.linux-arm64", "root application.linux-arm64 directory"),
    # Depth 1
    Case("sketches/.DS_Store", True, ".DS_Store", "depth-1 .DS_Store"),
    Case("sketches/applet/sketch.class", True, "applet", "depth-1 applet directory"),
    Case("sketches/application.linux-arm64/run.sh", True, "application.linux-arm64", "depth-1 application.linux-arm64"),
    # Depth 2
    Case("sketches/demo/.DS_Store", True, ".DS_Store", "depth-2 .DS_Store"),
    Case("sketches/demo/applet/sketch.class", True, "applet", "depth-2 applet directory"),
    Case("sketches/demo/application.linux-arm64/run.sh", True, "application.linux-arm64", "depth-2 application.linux-arm64"),
    # Deliberately nonmatching near-misses
    Case("DS_Store", False, None, "missing leading dot does not match .DS_Store"),
    Case("sketches/applets/sketch.class", False, None, "plural applets/ does not match applet"),
    Case("sketches/demo/application.linux-arm64.tar.gz", False, None, "archive suffix does not match application.linux-arm64"),
)

ANCHORED_CONTRAST_CASES: tuple[Case, ...] = (
    Case(".DS_Store", True, "/.DS_Store", "root matches anchored rule"),
    Case("sketches/.DS_Store", False, None, "depth-1 stays visible when anchored with leading /"),
    Case("sketches/demo/.DS_Store", False, None, "depth-2 stays visible when anchored with leading /"),
    Case("applet/sketch.class", True, "/applet", "root matches anchored rule"),
    Case("sketches/applet/sketch.class", False, None, "depth-1 stays visible when anchored with leading /"),
    Case("sketches/demo/applet/sketch.class", False, None, "depth-2 stays visible when anchored with leading /"),
    Case("application.linux-arm64/run.sh", True, "/application.linux-arm64", "root matches anchored rule"),
    Case("sketches/application.linux-arm64/run.sh", False, None, "depth-1 stays visible when anchored with leading /"),
    Case("sketches/demo/application.linux-arm64/run.sh", False, None, "depth-2 stays visible when anchored with leading /"),
)


def run_git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", "-C", str(cwd), *args], text=True, capture_output=True, check=False)


def fail(message: str) -> None:
    raise AssertionError(message)


def parse_rule_lines(content: str) -> dict[str, int]:
    return {
        line: idx
        for idx, line in enumerate(content.splitlines(), start=1)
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


def verify_repo(label: str, gitignore_text: str, cases: tuple[Case, ...]) -> list[str]:
    rule_lines = parse_rule_lines(gitignore_text)
    lines = [f"Scenario [{label}]:"]

    with tempfile.TemporaryDirectory(prefix=f"r46-t042-{label}-") as tmpdir:
        repo = Path(tmpdir)
        if run_git(repo, "init", "-q").returncode != 0:
            fail(f"git init failed in {label}")
        (repo / ".gitignore").write_text(gitignore_text, encoding="utf-8")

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
                        f"Rule mismatch for {item.path!r} in {label}: "
                        f"expected {item.expected_pattern!r} (line {expected_line}), "
                        f"got {pattern!r} (line {line_no})"
                    )
                actual = f"ignored by line {line_no} ({pattern})"
            else:
                if res.returncode != 1 or parsed is not None:
                    fail(f"Expected {item.path!r} visible in {label}, got exit {res.returncode}")
                actual = "not ignored (exit 1, visible in git status)"

            expected = f"ignored by {item.expected_pattern}" if item.expected_ignored else "not ignored"
            lines.append(f"  PASS | {item.path:<46} | expected: {expected:<33} | actual: {actual} | {item.note}")

    return lines


def main() -> int:
    template_text = TEMPLATE_PATH.read_text(encoding="utf-8")
    anchored_rules = [line for line in template_text.splitlines() if line and not line.startswith("#") and "/" in line]
    if anchored_rules:
        fail(f"Expected no anchored rules in Processing.gitignore, found: {anchored_rules}")

    anchored_contrast_text = "/.DS_Store\n/applet\n/application.linux-arm64\n"

    report = [
        "Task: R46-T042 — Processing.gitignore (nested path matching and anchoring)",
        f"Git: {run_git(REPO_ROOT, '--version').stdout.strip()}",
        f"Python: {sys.version.split()[0]}",
        "Anchored rules in Processing.gitignore: none (0 of 10 rules contain '/')",
        "",
        *verify_repo("real_template_unanchored", template_text, DEPTH_CASES),
        "",
        *verify_repo("anchored_contrast_temp", anchored_contrast_text, ANCHORED_CONTRAST_CASES),
        "",
        f"Summary: {len(DEPTH_CASES) + len(ANCHORED_CONTRAST_CASES)} checks passed across root, depth-1, and depth-2 fixtures.",
    ]
    RESULTS_PATH.write_text("\n".join(report) + "\n", encoding="utf-8")
    print(f"R46-T042: {len(DEPTH_CASES) + len(ANCHORED_CONTRAST_CASES)} checks passed -> {RESULTS_PATH.name}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except AssertionError as exc:
        print(f"FAILED: {exc}", file=sys.stderr)
        raise SystemExit(1)
