# Keyboard shortcuts

| Shortcut | Action |
| --- | --- |
| Up / Down | Move through input lines, then recall older or newer requests at the boundary. Down past the newest request restores the unsent draft. |
| Left / Right, Home / End | Move in the composer using OpenTUI's editor. |
| Enter, Shift+Enter | Send or insert a newline. **Alt+Enter** also inserts a newline when the terminal reports it. |
| Ctrl+P, Ctrl+O | Command list and model picker. **Alt+P** also opens the command list. |
| Ctrl+N, Ctrl+R | Start a new session or search submitted requests. |
| Ctrl+T, Ctrl+B | Open a manual POSIX shell or inspect task context. |
| Ctrl+L, Ctrl+D | Clear visible chat or send a screen task. |
| Ctrl+K, Ctrl+F | Run the configured quick command or search visible chat. |
| Ctrl+S | Export a selected session to a new JSON file. **Alt+S** also exports. |
| Ctrl+C, Ctrl+Q | Stop the active task or quit. |
| Escape | Close a dialog. |
| Tab, Shift+Tab | Cycle forward or backward through matching slash commands. |
| Page Up / Page Down | Scroll chat or the current dialog. |

`/shortcuts` lists effective shortcuts. Set `OPENPILOT_KEYBINDS='{"ctrl+j":"model"}'` before starting `pilot` to add or change a binding. `Ctrl+C`, `Escape` and unmodified Enter are reserved. If tmux or a terminal intercepts a chord, use an alternate binding or the slash command. Set `OPENPILOT_QUICK_COMMAND` to change **Ctrl+K**.

`/history on` enables local persistent input history. The current TUI also keeps eligible recent requests in memory. Use `/history session`, `/history limit N` or `/history clear`. Credential dialogs and requests that match secret patterns stay out of input history. Enter authentication data in the browser or key dialog. [Session commands](COMMANDS.md)
