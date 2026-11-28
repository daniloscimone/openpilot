# Cross-platform status

| Platform | Verification |
| --- | --- |
| macOS arm64 | Python, OpenTUI, Qt preview, Chromium, SQLite, POSIX terminal and managed Ollama tested. Physical screen and input require a permissioned check. |
| macOS Intel | Shares macOS adapters. Installer and input verification are pending. |
| Linux | Browser and POSIX paths are in CI configuration. Wayland and X11 desktop control are pending. |
| Windows | Python and provider abstractions can be ported. ConPTY, native input, scoped filesystem and installer verification are pending. |

Use `openpilot doctor` and `openpilot hardware` to inspect actual capabilities on your machine.
