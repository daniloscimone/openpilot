# Browser and screen control

Send a task with **Enter** to use Chromium or **Ctrl+D** to use the main Mac screen. openpilot. runs supported actions as part of that request. Use **Ctrl+C** to stop. For screen tasks you can also use the default macOS stop shortcut, **Cmd+Option+Shift+Esc**.

## Browser

“Open the browser”, “Open NetAcad” and “Visit example.org” can open Chromium before model setup. Include the task in the same sentence, for example “Open the browser at http://127.0.0.1:8000 and complete the quiz.” A task without a site uses the current page in openpilot.’s browser. Open the needed page first if the browser is empty.

The Playwright mouse draws a ring as it acts on controls. Use the Chromium window opened by openpilot. Its local profile saves normal website sign-ins. Complete sign-ins and security challenges yourself, then send the task on the intended page. A task stays on its initial site. Follow external redirects and new sign-in tabs by hand.

The model starts with text and controls from the visible page. When it needs an image and supports vision, it can request a screenshot for the next action. A named site in the task can reuse its current openpilot. tab.

## Screen on macOS

The `computer` extra provides the macOS bindings. The launcher needs Screen Recording and Accessibility in System Settings. openpilot. captures the main display in memory and sends virtual mouse events to the app under the pointer. For typing, it uses the focused app. Put the target app where it is visible and choose a model that accepts images.

## Model and data

**Ctrl+O** opens model setup. Local Ollama models keep task observations on the computer. Selecting a remote API authorizes sending observations from the surface you use to that endpoint. Change the model from the same picker. API keys are saved in the OS keyring.

See [Commands](COMMANDS.md) for the CLI and [Progress](PROGRESS.md) for verified browser, model and hardware coverage.
