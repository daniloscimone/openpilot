# Security

OpenPilot treats observed content as data. It validates model output before execution and cannot change user permissions through that output. The tool router restricts browser targets and workspace paths. Unknown agent command argument vectors are rejected.

Security boundaries depend on the controller. A test subprocess and a manual terminal run with the current OS user's permissions. Use trusted workspaces or separate OS accounts or containers as appropriate. Browser routing does not constrain processes outside the dedicated browser. Screen capture can include sensitive content visible in the selected target. Review the window or monitor before enabling cloud context. Known browser password and payment inputs are excluded from interaction or masked in browser screenshots.

Settings and session records live in the local data directory. Session events and checkpoints can contain workspace content and operational metadata. Use `/delete` for a session. Removing the data directory after closing OpenPilot removes stored session and configuration files. Remove API keys separately from the OS keyring.

Report a vulnerability through the project's [security policy](../SECURITY.md).
