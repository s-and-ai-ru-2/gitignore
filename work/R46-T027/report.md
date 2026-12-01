# R46-T027 Verification Report (Global/LibreOffice.gitignore)

- **Git**: `git version 2.54.0 (Apple Git-157)`
- **Python**: `3.9.6`
- **Platform**: `macOS-27.0.1-arm64-arm-64bit`
- **Tracked source document vs ignored lock (`git status --porcelain`)**: `PASS`

| Category | Path | Expected Ignored | Actual Ignored | Rule (Line) | Provenance | Status |
|---|---|---:|---:|---|---|---|
| `lock-output` | `.~lock.report.odt#` | `True` | `True` | `.~lock.*#` (L4) | LibreOffice Writer runtime lock file created when report.odt is open | PASS |
| `lock-output` | `docs/.~lock.budget 2026.ods#` | `True` | `True` | `.~lock.*#` (L4) | LibreOffice Calc lock file in subdirectory with spaces in filename | PASS |
| `lock-output` | `slides/.~lock.presentation.odp#` | `True` | `True` | `.~lock.*#` (L4) | LibreOffice Impress lock file created during editing session | PASS |
| `source-document` | `report.odt` | `False` | `False` | — (not ignored) | Source Writer document must remain tracked/visible | PASS |
| `source-document` | `docs/budget 2026.ods` | `False` | `False` | — (not ignored) | Source Calc spreadsheet must remain tracked/visible | PASS |
| `source-document` | `slides/presentation.odp` | `False` | `False` | — (not ignored) | Source Impress presentation must remain tracked/visible | PASS |
| `nonmatching-similar` | `.~lock.report.odt` | `False` | `False` | — (not ignored) | Missing trailing '#' does not match LibreOffice lock format | PASS |
| `nonmatching-similar` | `lock.report.odt#` | `False` | `False` | — (not ignored) | Missing '.~' prefix does not match LibreOffice lock format | PASS |
