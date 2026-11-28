# Permissions

A session starts in Hybrid mode with automatic execution for ordinary operations. Select a workspace, browser origin, window or monitor to give the agent context for its dedicated tools.

| Level | Behavior |
| --- | --- |
| Read-only | Observe authorized resources. Reject model actions that modify the environment. |
| Ask | Ask before each model action that modifies the environment. |
| Auto | Run ordinary actions in scope. Ask for workspace writes, workspace tests, opaque browser operations and physical input. |
| Full Access | Run supported actions without asking for approval. Terminal commands can run with the current OS user's permissions, including outside a selected workspace. |

Enter `/permissions full` in the TUI or pass `--permissions full` to `openpilot run`. The grant lasts for the session, including when you change modes or select a new target. The terminal starts in the workspace if you selected one and in the launch directory otherwise. `/auto off` returns to per-action approval, and `/new` drops Full Access.

Use `/permissions rule <tool> <allow|ask|deny|clear>` for session tool rules. Explicit denies apply at every permission level. In Full Access, `ask` rules are skipped. Tool rules apply to agent tools. Programs launched by the terminal run under the OS account. Grant cloud context separately with `/permissions cloud`.

A confirmation identifies the proposed action and its current context. Changed fingerprints or workspace contents invalidate it. `/permissions revoke` stops the active task, closes the manual PTY and browser, revokes target grants and resets the permission level to read-only.

The browser controller resolves element IDs against Playwright locators in the authorized origin. It blocks cross-origin requests, redirects, WebSockets and writes outside approved browser actions. Full Access supplies approval for supported browser actions within the selected origin.

Selecting a window binds physical input to its focus and identity. Full Access also supports input on a selected monitor. In Desktop mode it uses the first monitor if you leave the target unset and Screen Recording is available. Physical input still requires macOS Accessibility.
