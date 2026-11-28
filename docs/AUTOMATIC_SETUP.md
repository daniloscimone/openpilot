# Automatic setup

Use `openpilot doctor` to check the installed tooling and `openpilot hardware` for CPU, available memory, disk and detected commands. Neither command downloads models.

The source installer prepares a private virtual environment and installs the selected extras after displaying the plan. Install or start Ollama separately, then select a model with `openpilot config --provider ollama --model MODEL --test`. The model manager previews registry size and license information before an authorized pull. If an installation fails, rerun the selected profile to repair it. [Installation](INSTALLATION.md) · [Local models](LOCAL_MODELS.md)
