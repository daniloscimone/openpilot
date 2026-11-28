# Commands

Use `Ctrl+P` to find commands or enter a slash command in the input field. The TUI sends on Enter or Ctrl+Enter. Shift+Enter inserts a newline on terminals that report the modifier.

| Area | Commands |
| --- | --- |
| Interface | `/help`, `/clear`, `/theme`, `/language`, `/keybinds`, `/settings`, `/logs`, `/doctor`, `/version`, `/exit` |
| Agent | `/mode`, `/auto`, `/permissions`, `/plan <goal>`, `/execute`, `/pause`, `/resume`, `/stop`, `/status`, `/tools`, `/cost` |
| Computer | `/app <application>`, `/windows [id]`, `/monitor [id]`, `/screen`, `/context`, `/browser <url>\|tabs\|use <id>\|close`, `/workspace <path>`, `/files [path]`, `/terminal [open [shell]\|close]` |
| Models | `/local`, `/provider <provider> <model> [endpoint]`, `/models`, `/model [name\|test\|test vision]`, `/connect` |
| Sessions | `/new`, `/sessions [query]`, `/resume [id]`, `/fork [id]`, `/delete [id]`, `/rename <title>`, `/recap`, `/compact`, `/export`, `/undo`, `/redo` |
| Skills | `/skills [list\|search\|info\|install]`, `/skill <name>` |

`/export` shows the local session JSON in the TUI. To save it, pipe `openpilot --json sessions recap <id>` to a file. `/execute` starts dynamic execution for the reviewed goal, within the same scope and with normal approvals.

The CLI opens the TUI when called without arguments. Use `openpilot --help` for supported flags and `openpilot <command> --help` for each command. It supports `doctor`, `models`, `config`, `sessions`, `skills`, `tui`, `local`, `run` and `resume`. Pass `--json` before the subcommand for machine-readable output. `run` returns 0 when completion is verified, 1 for failure or an incomplete run, and 130 for keyboard interruption.

Custom commands use Markdown files in `~/.config/openpilot/commands` or `.openpilot/commands` in the selected workspace. Add a one-line `description` in YAML front matter and write the instructions below it. The filename is the command name. Use `${ARGUMENTS}` to insert the argument text. The TUI adds recognized commands to the palette unless the name already belongs to a built-in command. Review the rendered instructions before running them.

Use `/mcp` for user-confirmed stdio calls. See [MCP](MCP.md) for configuration and transport details.

| Area | Additional commands |
| --- | --- |
| Motion | `/dashboard`, `/stats`, `/animations`, `/motion` |
| Files | `/attach`, `/detach`, `/preview <id\|screen>`, `/images`, `/formats`, `/compare`, `/convert`, `/ocr`, `/vision` |
| Database | `/db`, `/db-playground`, `/schema`, `/query`, `/explain`, `/cancel-query`, `/disconnect-db` |
| Models and setup | `/providers`, `/routing`, `/offline`, `/hardware`, `/update` |

`openpilot local` opens the terminal setup menu. `/preview screen` opens a window for the selected capture source. `/preview <id>` opens a file by attachment ID.

The CLI also exposes `setup`, `repair`, `uninstall`, `update`, `hardware`, `formats` and `db`. See [Installation](INSTALLATION.md), [Model Router](MODEL_ROUTER.md), [Multimodal](MULTIMODAL.md) and [Databases](DATABASES.md).
