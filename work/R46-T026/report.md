# R46-T026 Verification Report (Actionscript.gitignore)

- **Git**: `git version 2.54.0 (Apple Git-157)`
- **Python**: `3.9.6`
- **Platform**: `macOS-27.0.1-arm64-arm-64bit`
- **Filesystem case-sensitive**: `False`
- **Default `git init` `core.ignorecase`**: `true`
- **Tracked-file behavior (`git status --porcelain`)**: `PASS`

| Pattern Group | Path | `core.ignorecase` | Expected Ignored | Actual Ignored | Rule (Line) | Status |
|---|---|---:|---:|---:|---|---|
| `bin-debug/` | `bin-debug/index.html` | `False` | `True` | `True` | `bin-debug/` (L6) | PASS |
| `bin-debug/` | `my app/bin-debug/space file.html` | `False` | `True` | `True` | `bin-debug/` (L6) | PASS |
| `bin-debug/` | `BIN-DEBUG/index.html` | `False` | `False` | `False` | — (not ignored) | PASS |
| `bin-debug/` | `BIN-DEBUG/index.html` | `True` | `True` | `True` | `bin-debug/` (L6) | PASS |
| `bin-debug/` | `bin-debug` | `False` | `False` | `False` | — (not ignored) | PASS |
| `bin-debug/` | `src/bin-debug-notes.as` | `False` | `False` | `False` | — (not ignored) | PASS |
| `bin-release/` | `bin-release/index.html` | `False` | `True` | `True` | `bin-release/` (L7) | PASS |
| `bin-release/` | `release dir/bin-release/my build.html` | `False` | `True` | `True` | `bin-release/` (L7) | PASS |
| `bin-release/` | `Bin-Release/index.html` | `False` | `False` | `False` | — (not ignored) | PASS |
| `bin-release/` | `Bin-Release/index.html` | `True` | `True` | `True` | `bin-release/` (L7) | PASS |
| `bin-release/` | `bin-release` | `False` | `False` | `False` | — (not ignored) | PASS |
| `bin-release/` | `bin-release-guide.md` | `False` | `False` | `False` | — (not ignored) | PASS |
| `[Oo]bj/` | `obj/Main.abc` | `False` | `True` | `True` | `[Oo]bj/` (L8) | PASS |
| `[Oo]bj/` | `Obj/Main.abc` | `False` | `True` | `True` | `[Oo]bj/` (L8) | PASS |
| `[Oo]bj/` | `sub dir/Obj/space artifact.o` | `False` | `True` | `True` | `[Oo]bj/` (L8) | PASS |
| `[Oo]bj/` | `OBJ/Main.abc` | `False` | `False` | `False` | — (not ignored) | PASS |
| `[Oo]bj/` | `OBJ/Main.abc` | `True` | `True` | `True` | `[Oo]bj/` (L8) | PASS |
| `[Oo]bj/` | `obj` | `False` | `False` | `False` | — (not ignored) | PASS |
| `[Oo]bj/` | `object/Main.as` | `False` | `False` | `False` | — (not ignored) | PASS |
| `preserved` | `src/Main.as` | `False` | `False` | `False` | — (not ignored) | PASS |
| `preserved` | `.project` | `False` | `False` | `False` | — (not ignored) | PASS |
| `preserved` | `.actionScriptProperties` | `False` | `False` | `False` | — (not ignored) | PASS |
| `preserved` | `.flexProperties` | `False` | `False` | `False` | — (not ignored) | PASS |
