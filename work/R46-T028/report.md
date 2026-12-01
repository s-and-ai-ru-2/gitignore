# R46-T028 Verification Report (GWT.gitignore)

- **Git**: `git version 2.54.0 (Apple Git-157)`
- **Python**: `3.9.6`
- **Platform**: `macOS-27.0.1-arm64-arm-64bit`
- **Tracked-file behavior (`git status --porcelain`)**: `PASS`

| Pattern Group | Path | Expected Ignored | Actual Ignored | Rule (Line) | Note | Status |
|---|---|---:|---:|---|---|---|
| `*.class` | `Main.class` | `True` | `True` | `*.class` (L2) | Top-level compiled Java class | PASS |
| `*.class` | `build/classes/com/example/ClientApp.class` | `True` | `True` | `*.class` (L2) | Nested compiled class outside war/WEB-INF/classes/ | PASS |
| `*.class` | `src/com/example/ClientApp.java` | `False` | `False` | — (not ignored) | Java source file must stay visible | PASS |
| `*.class` | `src/class_manifest.txt` | `False` | `False` | — (not ignored) | Nonmatching file containing 'class' | PASS |
| `*.jar` | `app.jar` | `True` | `True` | `*.jar` (L5) | Top-level JAR archive | PASS |
| `*.jar` | `lib/gwt-user.jar` | `True` | `True` | `*.jar` (L5) | Nested JAR archive | PASS |
| `*.jar` | `src/com/example/JarBuilder.java` | `False` | `False` | — (not ignored) | Java source file with 'Jar' in name | PASS |
| `*.jar` | `jar-config.xml` | `False` | `False` | — (not ignored) | XML config starting with 'jar' | PASS |
| `*.war` | `myapp.war` | `True` | `True` | `*.war` (L6) | Top-level WAR package | PASS |
| `*.war` | `dist/myapp.war` | `True` | `True` | `*.war` (L6) | Nested WAR package | PASS |
| `*.war` | `war/WEB-INF/web.xml` | `False` | `False` | — (not ignored) | Deployment descriptor inside war/ must stay visible | PASS |
| `*.war` | `src/com/example/App.gwt.xml` | `False` | `False` | — (not ignored) | GWT module descriptor must stay visible | PASS |
| `*.war` | `pom.xml` | `False` | `False` | — (not ignored) | Maven build config must stay visible | PASS |
