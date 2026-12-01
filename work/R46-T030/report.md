# R46-T030 Verification Report (CFWheels.gitignore)

- **Git**: `git version 2.54.0 (Apple Git-157)`
- **Python**: `3.9.6`
- **Platform**: `macOS-27.0.1-arm64-arm-64bit`
- **Tracked-file behavior (`git status --porcelain`)**: `PASS`

## Annotated CFWheels Project Tree

```text
cfwheels-app/
├── .gitignore                              # TRACKED
├── plugins/dbmigrate/index.cfm              # IGNORED -> plugins/**/* (L2) | Ignored unpacked plugin file
├── plugins/assetbundler/lib/Bundler.cfc     # IGNORED -> plugins/**/* (L2) | Ignored nested unpacked plugin component
├── app/plugins/custom/helper.cfc            # TRACKED (not ignored) | Tracked application directory (plugins/**/* is root-anchored)
├── plugins_config.cfm                       # TRACKED (not ignored) | Tracked root config file starting with 'plugins'
├── files/uploads/avatar.png                 # IGNORED -> files (L5) | Ignored uploaded file under files/
├── public/files/report.pdf                  # IGNORED -> files (L5) | Ignored nested 'files' upload directory
├── controllers/Files.cfc                    # TRACKED (not ignored) | Tracked controller (case-sensitive/extension nonmatch)
├── myfiles/README.md                        # TRACKED (not ignored) | Tracked nonmatching directory 'myfiles'
├── db/sql/20260101_schema.sql               # IGNORED -> db/sql (L8) | Ignored DBMigrate generated SQL output
├── db/migrate/001_create_users.cfc          # TRACKED (not ignored) | Tracked DBMigrate migration source script
├── app/db/sql/seed.sql                      # TRACKED (not ignored) | Tracked nested sql fixture (db/sql is root-anchored)
├── config/settings.cfm                      # TRACKED (not ignored) | Tracked CFWheels config
├── controllers/Main.cfc                     # TRACKED (not ignored) | Tracked CFWheels controller
```

## Assertions

| Pattern Group | Path | Expected Ignored | Actual Ignored | Rule (Line) | Role | Status |
|---|---|---:|---:|---|---|---|
| `plugins/**/*` | `plugins/dbmigrate/index.cfm` | `True` | `True` | `plugins/**/*` (L2) | Ignored unpacked plugin file | PASS |
| `plugins/**/*` | `plugins/assetbundler/lib/Bundler.cfc` | `True` | `True` | `plugins/**/*` (L2) | Ignored nested unpacked plugin component | PASS |
| `plugins/**/*` | `app/plugins/custom/helper.cfc` | `False` | `False` | — (not ignored) | Tracked application directory (plugins/**/* is root-anchored) | PASS |
| `plugins/**/*` | `plugins_config.cfm` | `False` | `False` | — (not ignored) | Tracked root config file starting with 'plugins' | PASS |
| `files` | `files/uploads/avatar.png` | `True` | `True` | `files` (L5) | Ignored uploaded file under files/ | PASS |
| `files` | `public/files/report.pdf` | `True` | `True` | `files` (L5) | Ignored nested 'files' upload directory | PASS |
| `files` | `controllers/Files.cfc` | `False` | `False` | — (not ignored) | Tracked controller (case-sensitive/extension nonmatch) | PASS |
| `files` | `myfiles/README.md` | `False` | `False` | — (not ignored) | Tracked nonmatching directory 'myfiles' | PASS |
| `db/sql` | `db/sql/20260101_schema.sql` | `True` | `True` | `db/sql` (L8) | Ignored DBMigrate generated SQL output | PASS |
| `db/sql` | `db/migrate/001_create_users.cfc` | `False` | `False` | — (not ignored) | Tracked DBMigrate migration source script | PASS |
| `db/sql` | `app/db/sql/seed.sql` | `False` | `False` | — (not ignored) | Tracked nested sql fixture (db/sql is root-anchored) | PASS |
| `preserved` | `config/settings.cfm` | `False` | `False` | — (not ignored) | Tracked CFWheels config | PASS |
| `preserved` | `controllers/Main.cfc` | `False` | `False` | — (not ignored) | Tracked CFWheels controller | PASS |
