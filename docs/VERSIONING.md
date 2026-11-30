# Versioning

`VERSION` holds the public SemVer. Run `python scripts/version.py sync` to update the Python package, `pyproject.toml` and the OpenTUI package. Python wheel metadata uses the equivalent PEP 440 spelling for prereleases, such as `0.5.0b1` for `0.5.0-beta.1`. The CLI, TUI, manifest, Git tag and release use the public SemVer. Bun's lockfile records the workspace name and dependency pins.

```sh
python scripts/version.py current
python scripts/version.py bump patch --remote origin
python scripts/version.py bump minor --remote origin
python scripts/version.py bump major --remote origin
python scripts/version.py bump prerelease --stage beta --remote origin
python scripts/version.py check
```

Use patch for a compatible fix, minor for a compatible feature and major for an incompatible change in the versioning policy. Inspect the worktree, remote main, tags and Releases before choosing the increment. Add a changelog section for the new version. CI checks the synchronized files and rejects software changes targeting main with a version at or below their base. A tag must match `v` plus the current version.
