#!/usr/bin/env python3
"""Negation-precedence and fixture checks for Global/Tags.gitignore (R46-T043)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import subprocess
import sys
import tempfile

REPO_ROOT = Path(__file__).resolve().parents[2]
TEMPLATE_PATH = REPO_ROOT / "Global" / "Tags.gitignore"
RESULTS_PATH = Path(__file__).resolve().parent / "results.txt"


@dataclass(frozen=True)
class Case:
    check_path: str
    expected_status_visible: bool
    expected_deciding_rule: str | None
    note: str


FIXTURE_FILES: tuple[str, ...] = (
    "src/TAGS",
    ".TAGS",
    "TAGS/keep.txt",
    "docs/TAGS",
    "TAGS_local",
    ".TAGS.bak",
)

REAL_TEMPLATE_CASES: tuple[Case, ...] = (
    Case("src/TAGS", False, "TAGS", "regular file ignored by TAGS (not re-included by !TAGS/)"),
    Case(".TAGS", False, ".TAGS", "regular file ignored by .TAGS"),
    Case("TAGS", True, "!TAGS/", "directory re-included by !TAGS/ after TAGS"),
    Case("TAGS/keep.txt", True, None, "file inside TAGS/ stays visible in git status"),
    Case("TAGS_local", True, None, "near-miss filename does not match TAGS"),
    Case(".TAGS.bak", True, None, "near-miss filename does not match .TAGS"),
)

LOCAL_NEGATION_AFTER_CASES: tuple[Case, ...] = (
    Case("src/TAGS", False, "TAGS", "regular file still ignored by TAGS"),
    Case(".TAGS", False, ".TAGS", "regular file ignored by .TAGS"),
    Case("TAGS", True, "!TAGS/", "directory re-included by !TAGS/ (last match)"),
    Case("TAGS/keep.txt", True, None, "file inside TAGS/ stays visible"),
    Case("docs/TAGS", True, "!docs/TAGS", "local negation after TAGS re-includes docs/TAGS"),
    Case("TAGS_local", True, None, "near-miss stays visible"),
    Case(".TAGS.bak", True, None, "near-miss stays visible"),
)

LOCAL_NEGATION_BEFORE_CASES: tuple[Case, ...] = (
    Case("src/TAGS", False, "TAGS", "regular file ignored by TAGS"),
    Case(".TAGS", False, ".TAGS", "regular file ignored by .TAGS"),
    Case("TAGS", False, "TAGS", "TAGS comes after !TAGS/, so TAGS wins (last match)"),
    Case("TAGS/keep.txt", False, "TAGS", "file inside TAGS/ is ignored when TAGS wins"),
    Case("docs/TAGS", False, "TAGS", "TAGS comes after !docs/TAGS, so docs/TAGS is ignored"),
    Case("TAGS_local", True, None, "near-miss stays visible"),
    Case(".TAGS.bak", True, None, "near-miss stays visible"),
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


def check_scenario(label: str, gitignore_text: str, cases: tuple[Case, ...]) -> list[str]:
    rule_lines = parse_rule_lines(gitignore_text)
    lines = [f"Scenario [{label}]:"]

    with tempfile.TemporaryDirectory(prefix=f"r46-t043-{label}-") as tmpdir:
        repo = Path(tmpdir)
        if run_git(repo, "init", "-q").returncode != 0:
            fail(f"git init failed in {label}")
        if run_git(repo, "config", "core.ignorecase", "false").returncode != 0:
            fail(f"git config core.ignorecase failed in {label}")
        (repo / ".gitignore").write_text(gitignore_text, encoding="utf-8")

        for rel_path in FIXTURE_FILES:
            target = repo / rel_path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("fixture\n", encoding="utf-8")

        status = run_git(repo, "status", "--porcelain", "-uall")
        if status.returncode != 0:
            fail(f"git status failed in {label}: {status.stderr.strip()}")
        visible = {line[3:] for line in status.stdout.splitlines() if line.startswith("?? ")}

        for item in cases:
            res = run_git(repo, "check-ignore", "-v", "--no-index", item.check_path)
            parsed = parse_check_ignore(res.stdout)

            if item.expected_deciding_rule is None:
                if res.returncode != 1 or parsed is not None:
                    fail(
                        f"Expected no rule match (exit 1) for {item.check_path!r} in {label}, "
                        f"got exit {res.returncode} ({res.stdout.strip()})"
                    )
                rule_desc = "no rule match (exit 1)"
            else:
                if res.returncode != 0 or parsed is None:
                    fail(
                        f"Expected rule {item.expected_deciding_rule!r} for {item.check_path!r} in {label}, "
                        f"got exit {res.returncode}"
                    )
                line_no, pattern = parsed
                expected_line = rule_lines.get(item.expected_deciding_rule)
                if pattern != item.expected_deciding_rule or line_no != expected_line:
                    fail(
                        f"Rule mismatch for {item.check_path!r} in {label}: "
                        f"expected {item.expected_deciding_rule!r} (line {expected_line}), "
                        f"got {pattern!r} (line {line_no})"
                    )
                rule_desc = f"line {line_no} ({pattern})"

            if item.check_path in FIXTURE_FILES:
                is_visible = item.check_path in visible
                if is_visible != item.expected_status_visible:
                    fail(
                        f"Visibility mismatch for {item.check_path!r} in {label}: "
                        f"expected visible={item.expected_status_visible}, got {is_visible}"
                    )

            vis_label = "visible" if item.expected_status_visible else "ignored"
            lines.append(
                f"  PASS | {item.check_path:<14} | status: {vis_label:<7} | deciding rule: {rule_desc:<24} | {item.note}"
            )

    return lines


def main() -> int:
    real_template = TEMPLATE_PATH.read_text(encoding="utf-8")
    temp_after = "TAGS\n.TAGS\n!TAGS/\n!docs/TAGS\n"
    temp_before = "!TAGS/\n!docs/TAGS\nTAGS\n.TAGS\n"

    report = [
        "Task: R46-T043 — Global/Tags.gitignore (negation precedence and last-match order)",
        f"Git: {run_git(REPO_ROOT, '--version').stdout.strip()} (core.ignorecase=false in temp repos for deterministic case matching)",
        f"Python: {sys.version.split()[0]}",
        "",
        *check_scenario("real_template", real_template, REAL_TEMPLATE_CASES),
        "",
        *check_scenario("temp_local_negation_after", temp_after, LOCAL_NEGATION_AFTER_CASES),
        "",
        *check_scenario("temp_local_negation_before", temp_before, LOCAL_NEGATION_BEFORE_CASES),
        "",
        "Summary: 20 assertions passed across the real template and both local-negation orderings.",
    ]
    RESULTS_PATH.write_text("\n".join(report) + "\n", encoding="utf-8")
    print(f"R46-T043: 20 checks passed -> {RESULTS_PATH.name}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except AssertionError as exc:
        print(f"FAILED: {exc}", file=sys.stderr)
        raise SystemExit(1)
