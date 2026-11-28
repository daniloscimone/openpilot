# Automatic setup

Use `openpilot doctor` to check tooling and `openpilot hardware` for CPU, available memory, disk space and detected commands.

The source installer creates a private Python environment and installs the selected extras after displaying the plan. Use `openpilot repair --profile full --apply` to repeat that setup for the full profile.

Run `openpilot local` for Ollama. The setup menu detects running local servers and installed executables. On macOS 14 and later it can download, verify and start Ollama after confirmation. The same menu lets you choose an installed model or approve downloading one from the public library. [Source installation](INSTALLATION.md) · [Local models](LOCAL_MODELS.md)
