# R46-T029 Verification Report (Global/NetBeans.gitignore)

- **Git**: `git version 2.54.0 (Apple Git-157)`
- **Python**: `3.9.6`
- **Platform**: `macOS-27.0.1-arm64-arm-64bit`
- **Tracked-file behavior (`git status --porcelain`)**: `PASS`

## Template Rule Checks

| Pattern Group | Path | Expected Ignored | Actual Ignored | Rule (Line) | Note | Status |
|---|---|---:|---:|---|---|---|
| `**/nbproject/private/` | `nbproject/private/private.properties` | `True` | `True` | `**/nbproject/private/` (L4) | Root NetBeans private folder | PASS |
| `**/nbproject/private/` | `modules/app/nbproject/private/config.xml` | `True` | `True` | `**/nbproject/private/` (L4) | Nested subproject NetBeans private folder | PASS |
| `**/nbproject/private/` | `nbproject/project.xml` | `False` | `False` | — (not ignored) | Shared NetBeans project config must stay tracked | PASS |
| `**/nbproject/private/` | `src/private/AuthConfig.java` | `False` | `False` | — (not ignored) | Unrelated 'private/' directory must stay tracked | PASS |
| `**/nbproject/Makefile-*.mk` | `nbproject/Makefile-Debug.mk` | `True` | `True` | `**/nbproject/Makefile-*.mk` (L5) | Root NetBeans generated Makefile | PASS |
| `**/nbproject/Makefile-*.mk` | `modules/app/nbproject/Makefile-Release.mk` | `True` | `True` | `**/nbproject/Makefile-*.mk` (L5) | Nested NetBeans generated Makefile | PASS |
| `**/nbproject/Makefile-*.mk` | `src/Makefile-helper.mk` | `False` | `False` | — (not ignored) | Non-nbproject Makefile-*.mk must stay tracked | PASS |
| `**/nbproject/Makefile-*.mk` | `nbproject/Makefile-notes.txt` | `False` | `False` | — (not ignored) | Non-.mk file inside nbproject/ must stay tracked | PASS |
| `**/nbproject/Package-*.bash` | `nbproject/Package-Debug.bash` | `True` | `True` | `**/nbproject/Package-*.bash` (L6) | Root NetBeans packaging script | PASS |
| `**/nbproject/Package-*.bash` | `modules/app/nbproject/Package-Release.bash` | `True` | `True` | `**/nbproject/Package-*.bash` (L6) | Nested NetBeans packaging script | PASS |
| `**/nbproject/Package-*.bash` | `scripts/Package-app.bash` | `False` | `False` | — (not ignored) | Project packaging script outside nbproject/ must stay tracked | PASS |
| `**/nbproject/Package-*.bash` | `nbproject/Package-notes.md` | `False` | `False` | — (not ignored) | Non-.bash file inside nbproject/ must stay tracked | PASS |
| `preserved` | `src/Main.java` | `False` | `False` | — (not ignored) | Application source file | PASS |

## Broader vs Narrower Rule Comparison

| Variant | Tested Rule | Path | Ignored | Classification | Note | Status |
|---|---|---|---:|---|---|---|
| `broader (private/)` | `private/` | `src/private/AuthConfig.java` | `True` | `false_positive` | Broader rule 'private/' wrongly hides non-NetBeans application source | PASS |
| `narrower (/nbproject/private/)` | `/nbproject/private/` | `modules/app/nbproject/private/config.xml` | `False` | `false_negative` | Narrower root-anchored rule '/nbproject/private/' misses nested module private folder | PASS |
| `existing (**/nbproject/private/)` | `**/nbproject/private/` | `src/private/AuthConfig.java` | `False` | `true_negative` | Existing rule preserves unrelated src/private/ source | PASS |
| `existing (**/nbproject/private/)` | `**/nbproject/private/` | `modules/app/nbproject/private/config.xml` | `True` | `true_positive` | Existing rule catches nested subproject nbproject/private/ | PASS |
