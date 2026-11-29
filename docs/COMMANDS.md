# Commands

Run `pilot` or `openpilot` to start the terminal interface. Use the keyboard to choose where to send each task.

| Key | Action |
| --- | --- |
| Enter | Send to Chromium |
| Ctrl+D | Send to the main macOS screen |
| Shift+Enter | Insert a newline |
| Ctrl+O | Choose the model |
| Ctrl+C | Stop the current task |
| Ctrl+Q | Quit |
| Esc | Close the model picker |

`/model` and `/exit` are also available in the task field. `openpilot local` opens directly to the Ollama picker.

## CLI

```sh
openpilot run "Open the browser at http://127.0.0.1:8000 and complete the practice quiz"
openpilot run --screen "Scroll down in the visible document"
openpilot config --provider ollama --model gemma3:4b
openpilot config --provider openai --model MODEL_ID --key --share-context
openpilot config --test
openpilot config --test --image
openpilot doctor
```

`--share-context` applies to the API model selected in that command. The terminal model picker includes the same choice when you save an API model.
