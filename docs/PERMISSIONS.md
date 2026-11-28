# Permissions

A session starts in Hybrid mode with automatic execution for ordinary operations. You must select each window, browser origin or workspace separately.

| Level | Behavior |
| --- | --- |
| Read-only | Observe authorized resources. Reject model actions that modify the environment. |
| Ask | Ask before each model action that modifies the environment. |
| Auto | Run ordinary actions in scope. Ask for workspace writes, workspace tests, opaque browser operations and physical input. |
| Full Access | Allow ordinary file writes in the workspace. Keep confirmation for tests, opaque desktop actions and final or sensitive operations. |

Enter `/permissions full` and type `FULL ACCESS` to activate the setting. Changing target scope resets Full Access. A non-interactive CLI invocation cannot activate it. Use `/permissions rule <tool> <allow|ask|deny|clear>` for session tool rules. Deny overrides other rules. Scope and required confirmation still apply to an allow rule.

A confirmation identifies the proposed action and its current context. Changed fingerprints or workspace contents invalidate it. `/permissions revoke` stops the active task, closes the manual PTY and browser, revokes target grants and resets the permission level to read-only.

The browser controller resolves element IDs against Playwright locators in the authorized origin. It blocks redirects, WebSockets and unapproved writes intercepted by Playwright. The browser profile and Playwright interception limit ordinary browser traffic. They are not an OS network sandbox.

Select your own app or test environment. The worker stops physical actions on focus or window identity changes. The current implementation asks before clicks and keystrokes whose effects the Python policy cannot determine.
