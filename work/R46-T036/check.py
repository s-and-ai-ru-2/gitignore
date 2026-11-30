#!/usr/bin/env python3
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = ROOT / "IGORPro.gitignore"
EVIDENCE = Path(__file__).resolve().parent


def run(*args, cwd):
    return subprocess.run(args, cwd=cwd, text=True, capture_output=True)


def git_output(cwd, *args):
    result = run("git", *args, cwd=cwd)
    return result.returncode, result.stdout.strip(), result.stderr.strip()


def classification(cwd, path):
    code, out, err = git_output(cwd, "check-ignore", "-v", "--no-index", path)
    if code == 0:
        source, line, remainder = out.split(":", 2)
        pattern = remainder.split("\t", 1)[0]
        return True, pattern, int(line), out
    if code == 1:
        return False, None, None, ""
    raise AssertionError(f"git check-ignore failed for {path}: {err}")


def main():
    fixtures = [
        ("folder with spaces/export.pxp", True, "*.pxp"),
        ("folder with spaces/export.pxt", True, "*.pxt"),
        ("folder with spaces/export.uxp", True, "*.uxp"),
        ("folder with spaces/export.pxp.txt", False, None),
        ("folder with spaces/export.pxt.txt", False, None),
        ("folder with spaces/export.uxp.txt", False, None),
        ("case-variant/Export.PXP", False, None),
    ]
    records = []

    with tempfile.TemporaryDirectory(prefix="igor-gitignore-") as tmp:
        repo = Path(tmp)
        shutil.copy2(TEMPLATE, repo / ".gitignore")
        code, _, err = git_output(repo, "init", "-q")
        assert code == 0, err
        git_output(repo, "config", "user.email", "assignment@example.invalid")
        git_output(repo, "config", "user.name", "Assignment Check")
        git_output(repo, "config", "core.ignorecase", "false")

        ignorecase_code, ignorecase, _ = git_output(repo, "config", "--get", "core.ignorecase")
        core_ignorecase = ignorecase if ignorecase_code == 0 else "(unset)"
        records.append({"fixture": "(core.ignorecase)", "value": core_ignorecase})

        for fixture, expected, responsible in fixtures:
            target = repo / fixture
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("fixture\n", encoding="utf-8")
            ignored, pattern, line, raw = classification(repo, fixture)
            status_code, status, status_err = git_output(repo, "status", "--porcelain", "--", fixture)
            assert status_code == 0, status_err
            assert ignored == expected, (fixture, expected, ignored, raw)
            if responsible is not None:
                assert pattern == responsible, (fixture, pattern, responsible)
                assert line == {"*.pxp": 4, "*.pxt": 5, "*.uxp": 6}[responsible], (fixture, line)
            records.append({
                "fixture": fixture,
                "expected_ignored": expected,
                "actual_ignored": ignored,
                "responsible_rule": responsible,
                "actual_rule": raw,
                "git_status": status,
            })

            if ignored:
                git_output(repo, "add", "-f", fixture)
            else:
                git_output(repo, "add", "-N", fixture)

            status_code, tracked_status, status_err = git_output(
                repo, "status", "--porcelain", "--", fixture
            )
            assert status_code == 0, status_err
            assert "A" in tracked_status, (fixture, tracked_status)

        git_version = subprocess.run(
            ["git", "--version"], text=True, capture_output=True, check=True
        ).stdout.strip()
        python_version = subprocess.run(
            [sys.executable, "--version"], text=True, capture_output=True, check=True
        ).stdout.strip()

    evidence = {
        "task": "R46-T036",
        "template": "IGORPro.gitignore",
        "git_version": git_version,
        "python_version": python_version,
        "core_ignorecase": core_ignorecase,
        "expected_vs_actual": records,
    }
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    (EVIDENCE / "evidence.json").write_text(
        json.dumps(evidence, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(evidence, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
