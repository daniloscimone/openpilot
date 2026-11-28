# Security

openpilot. treats observed content as data. It validates model output before execution and cannot change user permissions through that output. The browser and filesystem tools restrict browser targets and workspace paths. Outside Full Access, the terminal tool accepts registered command presets.

Full Access runs `terminal.execute` with the environment and privileges of the openpilot. process. Programs started this way can read and change files outside the workspace and contact the network under the OS account. A model that follows instructions embedded in observed content can exercise the same access.

Security boundaries depend on the controller. A test subprocess and a manual terminal run with the current OS user's permissions. Use trusted workspaces or separate OS accounts or containers as appropriate. Browser routing does not constrain processes outside the dedicated browser. Screen capture can include sensitive content visible in the selected target. Review the window or monitor before enabling cloud context. Known browser password and payment inputs are excluded from interaction or masked in browser screenshots.

Settings and session records live in the local data directory. Session events and checkpoints can contain workspace content and operational metadata. Use `/delete` for a session. Removing the data directory after closing OpenPilot removes stored session and configuration files. Remove API keys separately from the OS keyring.

Report a vulnerability through the project's [security policy](../SECURITY.md).
