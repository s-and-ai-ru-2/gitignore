#!/usr/bin/env python3
import json, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = ROOT / "Global/CVS.gitignore"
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
        ("CVS/Entries", True, "**/CVS/*", 4),
        ("nested/CVS/Entries", True, "**/CVS/*", 4),
        (".cvsignore", True, ".cvsignore", 5),
        ("nested/.cvsignore", True, "*/.cvsignore", 6),
        ("src/Entries", False, None, None),
        ("nested/CVS.txt", False, None, None),
    ]
    records = []
    alternatives = {}
    with tempfile.TemporaryDirectory(prefix="cvs-gitignore-") as tmp:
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
            records.append({"fixture": fixture, "expected_ignored": expected, "actual_ignored": ignored,
                            "responsible_rule": pattern, "actual_rule": raw,
                            "git_status": status_result.stdout.strip()})

        probe = "nested/CVS/Entries"
        (repo / probe).parent.mkdir(parents=True, exist_ok=True)
        (repo / probe).write_text("fixture\n")
        for name, rule in [
            ("existing", "**/CVS/*"),
            ("narrower", "/CVS/*"),
            ("broader", "**/*"),
        ]:
            (repo / ".gitignore").write_text(rule + "\n")
            ignored, actual_pattern, actual_line, raw = check(repo, probe)
            alternatives[name] = {"rule": rule, "fixture": probe, "ignored": ignored, "rule_match": raw}
        assert alternatives["existing"]["ignored"] is True
        assert alternatives["narrower"]["ignored"] is False
        assert alternatives["broader"]["ignored"] is True
        (repo / ".gitignore").write_text("**/*\n")
        fp_ignored, _, _, fp_raw = check(repo, "src/Entries")
        alternatives["broader_false_positive"] = {
            "rule": "**/*",
            "fixture": "src/Entries",
            "ignored": fp_ignored,
            "rule_match": fp_raw,
        }
        assert fp_ignored is True

    evidence = {"task": "R46-T039", "template": "Global/CVS.gitignore",
                "git_version": subprocess.run(["git", "--version"], text=True, capture_output=True, check=True).stdout.strip(),
                "python_version": subprocess.run([sys.executable, "--version"], text=True, capture_output=True, check=True).stdout.strip(),
                "expected_vs_actual": records, "alternative_comparison": alternatives,
                "recommendation": "Keep **/CVS/* for nested metadata; /CVS/* alone is a false negative."}
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    (EVIDENCE / "evidence.json").write_text(json.dumps(evidence, indent=2) + "\n")
    print(json.dumps(evidence, indent=2))

if __name__ == "__main__":
    main()
