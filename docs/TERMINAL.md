# Terminal

The agent launches registered commands with a structured argument vector and a selected working directory. The current presets are Git status, Git diff and Python unittest discovery. The test action requires approval. The dialog shows the actual executable, all arguments, the directory and the effect. Approvals apply once.

The process panel shows executable, arguments, authorization, stdout, stderr, exit code, duration and timeout. The worker bounds output, strips terminal control sequences from agent logs and cancels POSIX process groups. The OS account applies its own permissions. Running project tests executes project code, which can reach resources available to that account.

Use `/workspace <path>`, then `/terminal open bash` and type `OPEN` for a user-controlled PTY. `default`, `bash`, `zsh` and an available `fish` are supported on POSIX. Use Ctrl+T to switch focus, Ctrl+C to interrupt the foreground manual process and Ctrl+Shift+C to close the PTY. The agent has no access to the manual PTY. Windows and user-configurable command presets remain pending.
