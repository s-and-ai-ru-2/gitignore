#!/usr/bin/env python3
import json, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = ROOT / "Global/Archives.gitignore"
EVIDENCE = Path(__file__).resolve().parent

def run(cwd, *args):
    return subprocess.run(args, cwd=cwd, text=True, capture_output=True)

def check(cwd, path):
    r = run(cwd, "git", "check-ignore", "-v", "--no-index", path)
    if r.returncode == 0:
        source, line, rest = r.stdout.strip().split(":", 2)
        pattern = rest.split("\t", 1)[0]
        return True, pattern, int(line), r.stdout.strip()
    if r.returncode == 1:
        return False, None, None, ""
    raise AssertionError(r.stderr)

def main():
    fixtures = [
        ("dist/app.7z", True, "*.7z", 5),
        ("build/app.jar", True, "*.jar", 6),
        ("releases/app.rar", True, "*.rar", 7),
        ("src/app.cs", False, None, None),
        ("config/archive.toml", False, None, None),
        ("docs/readme.7z.txt", False, None, None),
        ("src/library.jar.manifest", False, None, None),
        ("docs/example.rar.md", False, None, None),
    ]
    records = []
    with tempfile.TemporaryDirectory(prefix="archives-gitignore-") as tmp:
        repo = Path(tmp)
        shutil.copy2(TEMPLATE, repo / ".gitignore")
        assert run(repo, "git", "init", "-q").returncode == 0
        for fixture, expected, pattern, line in fixtures:
            target = repo / fixture
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("fixture\n")
            ignored, actual_pattern, actual_line, raw = check(repo, fixture)
            status_result = run(repo, "git", "status", "--porcelain", "--", fixture)
            assert ignored == expected, (fixture, ignored, raw)
            if pattern:
                assert actual_pattern == pattern and actual_line == line, (fixture, actual_pattern, actual_line)
            records.append({"fixture": fixture, "classification": "ignored output" if expected else "tracked input",
                            "expected_ignored": expected, "actual_ignored": ignored,
                            "responsible_rule": pattern, "actual_rule": raw,
                            "git_status": status_result.stdout.strip()})
    evidence = {"task": "R46-T040", "template": "Global/Archives.gitignore",
                "git_version": subprocess.run(["git", "--version"], text=True, capture_output=True, check=True).stdout.strip(),
                "python_version": subprocess.run([sys.executable, "--version"], text=True, capture_output=True, check=True).stdout.strip(),
                "project_tree": {"dist/app.7z": "ignored via *.7z", "build/app.jar": "ignored via *.jar",
                                 "releases/app.rar": "ignored via *.rar", "src/app.cs": "tracked",
                                 "config/archive.toml": "tracked"},
                "expected_vs_actual": records}
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    (EVIDENCE / "evidence.json").write_text(json.dumps(evidence, indent=2) + "\n")
    print(json.dumps(evidence, indent=2))

if __name__ == "__main__":
    main()
