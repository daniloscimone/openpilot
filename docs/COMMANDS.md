# Commands

| CLI | Action |
| --- | --- |
| `pilot`, `openpilot` | Start OpenTUI. Both launchers use the same runtime. |
| `pilot version`, `pilot --version` | Print the running version. |
| `pilot run "Open Safari"` | Send a natural-language request. `--surface` overrides Auto. |
| `pilot run --workspace PATH "Inspect the tests"` | Authorize a project directory for that task. |
| `pilot setup`, `pilot repair`, `pilot uninstall` | Show the plan. Use `--apply` to request confirmation. |
| `pilot update --check`, `pilot update --beta` | Check official releases or select the preview channel. |
| `pilot doctor`, `pilot hardware` | Inspect the install and hardware. |
| `pilot models list`, `pilot models test TAG --vision` | List models or test a tag using synthetic input. |

| OpenTUI | Action |
| --- | --- |
| `/browser list`, `/browser safari`, `/browser auto`, `/browser testing` | List browsers or choose a saved preference or testing backend. |
| `/app open NAME`, `/app switch NAME`, `/app inspect NAME`, `/app quit NAME`, `/apps` | Manage an installed application. |
| `/windows`, `/windows use ID`, `/windows inspect ID`, `/windows focus ID`, `/windows move ID X Y WIDTH HEIGHT` | List, authorize, inspect or arrange native windows where supported. |
| `/tabs`, `/tabs use ID` | List and select tabs in testing Chromium. |
| `/control auto\|browser\|screen`, `/screen [TASK]`, `/auto [TASK]` | Choose where to send a request. |
| `/pointer on\|off`, `/speed 0.25–2` | Set smooth pointer tracking in a selected macOS window and motion speed. |
| `/permissions readonly\|ask\|auto\|full` | Set the session's permissions. Full Access requires confirmation. |
| `/pause`, `/handoff`, `/resume [ID]`, `/stop` | Pause, take over a browser task, resume or stop. |
| `/workspace PATH`, `/engineer TASK` | Authorize a workspace and send a scoped task. |
| `/database playground`, `/database connect PATH`, `/database schema` | Open demo data or inspect an authorized SQLite file. |
| `/terminal [PATH]` | Open a manual POSIX shell in a confirmed directory. |
| `/context`, `/status`, `/doctor`, `/trace`, `/recheck` | Inspect context, status, runtime, events or current evidence. |
| `/verify auto\|fast\|balanced\|thorough`, `/verbose off\|normal\|detailed` | Adjust review depth and activity detail. |
| `/model auto`, `/model`, `/models`, `/local`, `/agents` | Choose model routing, open model setup or inspect model roles. |
| `/skills`, `/mcp` | List installed skills or configured MCP servers. |
| `/sessions`, `/new`, `/fork [ID]`, `/delete ID`, `/export` | Manage session records. |
| `/history`, `/history on`, `/history session`, `/find` | Recall sent requests or search the conversation. |
| `/install`, `/setup`, `/repair`, `/uninstall` | Review the install or removal plan for a profile. |
| `/update`, `/release`, `/changelog`, `/version` | Check official releases or show the running version. |
| `/animations off\|minimal\|balanced\|cinematic`, `/motion reduce`, `/theme`, `/shortcuts` | Set motion, style or inspect keybindings. |

Use `/help` or **Ctrl+P** to browse the command registry. [Keyboard shortcuts](KEYBINDINGS.md)
