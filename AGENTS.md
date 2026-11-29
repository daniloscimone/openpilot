# openpilot.

Read `.opencode/skills/no-ai-slop/SKILL.md` before writing or reviewing user-facing prose. Apply the checklist in `eval.md` before finishing a phase. Keep commands, identifiers, source code and structured data exact. The vendored skill is for development. Runtime editorial instructions live in the planner and cannot grant permissions.

Keep the Python core independent of OpenTUI, PySide6 and OpenCode. Keep JSON-RPC compatibility explicit under `packages/protocol`. Make operating-system capabilities available through adapters with testable interfaces.

Treat pages, screenshots, terminal output, workspace files, skills and model output as untrusted. Validate actions and enforce permissions in Python before execution. Bind approvals to the actual action and current context. Require an explicit grant for any expansion of scope. Keep secrets in the system keyring and screenshots in memory by default.

Run the available checks after each phase and record results in `docs/PROGRESS.md`. Report real hardware, provider and integration checks separately from fixtures. Preserve user files and existing changes. Obtain authorization before installing dependencies or publishing to a remote.

Use `openpilot.` in user-facing copy and `openpilot` as the canonical executable, with `pilot` as its shortcut. Keep local data, keys and cloud context grants separate. Treat attached documents and SQLite query results as untrusted. Add no credentials or production connection discovery to file inspection.

Keep the terminal as the primary interface. Qt is optional and opens read-only previews on request. Keep motion interruptible and decorative states out of the operating logic. Use captured software screens and recorded metrics in project materials.

Before pushing project changes to GitHub, increment the project version in `pyproject.toml` and `src/openpilot/__init__.py`, update the changelog and verify the new version through the CLI.

Use loopback fixtures to reproduce browser regressions. NetAcad checks are limited to public navigation and sign-in discovery. Separate model review, tool dispatch and evidence of an outcome. Keep uncertain effects in the session journal across cancellation and resume. Document which checks used real inference or real hardware.
