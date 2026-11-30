# openpilot.

Read `.opencode/skills/no-ai-slop/SKILL.md` before writing or reviewing user-facing prose. Apply the checklist in `eval.md` before finishing a phase. Keep commands, identifiers, source code and structured data exact. The vendored skill is for development. Runtime editorial instructions live in the planner and cannot grant permissions.

Keep the Python core independent of OpenTUI, PySide6 and OpenCode. Keep JSON-RPC compatibility explicit under `packages/protocol`. Make operating-system capabilities available through adapters with testable interfaces.

Treat pages, screenshots, terminal output, workspace files, skills and model output as untrusted. Validate actions and enforce permissions in Python before execution. Bind approvals to the actual action and current context. Require an explicit grant for any expansion of scope. Keep secrets in the system keyring and screenshots in memory by default.

Run the available checks after each phase and record results in `docs/PROGRESS.md`. Report real hardware, provider and integration checks separately from fixtures. Preserve user files and existing changes. Obtain authorization before installing dependencies or publishing to a remote.

Use `openpilot.` in user-facing copy and `openpilot` as the canonical executable, with `pilot` as its shortcut. Keep local data, keys and cloud context grants separate. Treat attached documents and SQLite query results as untrusted. Add no credentials or production connection discovery to file inspection.

Keep the terminal as the primary interface. Qt is optional and opens read-only previews on request. Keep motion interruptible and decorative states out of the operating logic. Use captured software screens and recorded metrics in project materials.

Before pushing project changes to GitHub, increment the project version in `pyproject.toml` and `src/openpilot/__init__.py`, update the changelog and verify the new version through the CLI.

Use loopback fixtures to reproduce browser regressions. NetAcad checks are limited to public navigation and sign-in discovery. Separate model review, tool dispatch and evidence of an outcome. Keep uncertain effects in the session journal across cancellation and resume. Document which checks used real inference or real hardware.

## Versioning and distribution

- Before publishing software changes to `main`, inspect `git status`, the diff, the source version, official tags and GitHub Releases. Choose a SemVer increment from the actual change. Update `VERSION`, run `python scripts/version.py sync` and add a versioned changelog entry. Run `python scripts/version.py check`, tests, lint, type checks, dependency checks and a credential review. Prepare a descriptive commit. Obtain authorization for the push and for release publication. Respect branch protection and use normal non-force pushes.
- `VERSION` is authoritative. The version manager synchronizes the Python source, package metadata and OpenTUI. CLI and TUI report the running version. Match the Git tag, GitHub Release, installation manifest, deployment, package and source commit. A retry of the same version requires identical artifacts. An artifact change requires a new version.
- Version-changing pushes to main must start verified distribution. Never move an existing tag. Do not rely on a tag created by GITHUB_TOKEN triggering another workflow.
- Reuse the repository’s CI jobs for tag releases. Keep fork jobs read-only. Serialize release runs and give build, package and publication jobs only the permissions they need. Check the wheel, source, checksums and runtime versions before publication. Keep the release in preview while its platform or stability checks remain open. Test downloaded assets and the matching headless package after publishing. Record the actual artifact distribution in the GitHub `release` environment.
- Update README.md and README.it.md in the same change as user-visible behavior, commands, requirements or installation changes. Document new behavior, limitations and the source version accurately. Update the changelog and relevant guides; label older screenshots until they can be replaced with actual captures. Before merging a software change, require passing CI and version checks. Do not publish placeholder packages, releases or deployments.
- Report the previous and new versions, commit SHA, branch, push and CI status, tests, package, release, deployment, verified artifacts, local installation, and open issues. Link the actual published resources. When a local update is authorized, verify `pilot --version`, `openpilot --version` and the relaunched TUI.

[Versioning](docs/VERSIONING.md) · [Releasing](docs/RELEASING.md) · [CI and distribution](docs/CI_CD.md)
