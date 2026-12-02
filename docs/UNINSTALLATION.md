# Uninstall

In a source checkout, run `./uninstall` on macOS or Linux, or `.\uninstall.cmd` on Windows. The default profile is `full`. Use the same `--profile` as installation, `--plan` to preview, or `--yes` to approve removal non-interactively. The script removes only the owned virtual environment (including its private Bun) and the matching registered `pilot` command. It retains the user PATH directory because other programs may use it, as well as the checkout, shared Python, dependencies, credentials, settings, sessions and models. It does not remove a separate global installation.

Run `pilot uninstall` to see the removal plan. `pilot uninstall --apply` asks for the version-specific confirmation in a managed POSIX installation. Application mode removes owned release directories, the active release link and recognized openpilot. launchers. It keeps data under `OPENPILOT_HOME`, which defaults to `~/.config/openpilot`.

```sh
pilot uninstall --mode data --data sessions --data browser
pilot uninstall --mode data --data sessions --data browser --apply
pilot uninstall --mode complete --data config --data cache --apply
```

Add a `--data` flag for each category you select. `credentials` removes slots for configured providers from the OS keyring. `models` refers to openpilot.’s managed weights. Complete mode also removes the Ollama runtime whose installation manifest identifies it as openpilot.-owned. System Ollama, shared model weights, Python, Bun and the system Playwright cache stay in place.

A source checkout uses `pilot uninstall --profile PROFILE --apply` and asks you to confirm the environment name. It removes the owned virtual environment for that profile. The checkout, TUI dependencies and user data remain available.
