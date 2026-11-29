# Security

The Python worker treats page content, screenshots and model output as untrusted. Browser and screen tasks can access only their registered actions. The JSON-RPC worker exposes task submission, Stop and model setup.

Browser control binds each task to the origin of the selected page. Playwright resolves observed controls and checks the target before acting. The browser adapter restricts cross-origin requests, redirects, WebSockets and form mutations. Known credential and payment inputs are masked in captures or excluded from interaction.

Screen control uses macOS permissions for the launcher. The worker captures the main display in memory and sends events to the app under the pointer or the focused app. Anything visible on the display can appear in a capture. Selecting a remote API model sends task observations to the selected endpoint. Use an installed Ollama model to keep those observations on the computer.

Settings, the Chromium profile and session records are local files. API keys are stored in the OS keyring. Report vulnerabilities through the project's [security policy](../SECURITY.md).
