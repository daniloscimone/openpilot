# Local protocol

OpenTUI launches `python -m openpilot.ipc` with stdin and stdout connected to pipes. The worker opens no port. Each message is a UTF-8 JSON line with `jsonrpc: "2.0"` and `version: 1`. The frame version stays the same in openpilot. 0.3. Replies carry the request ID and a `result` or `error`. Notifications carry `method` and `params` with no ID.

## Computer control

- `system.hello` and `agent.status` return the app version, model and task state.
- `objective.submit` takes `objective` and optionally `surface`, which defaults to `"auto"` and also accepts `"browser"` or `"screen"`. It returns a task `id` and `surface`, or `handled: "browser"` for an open-only request.
- `agent.stop` cancels an active task or browser launch.
- `agent.state` reports task progress and the final report. `agent.action` reports the action kind, reason and route. `agent.context` reports the visible app or site. `browser.state` reports browser startup. `computer.pointer` reports normalized coordinates `x` and `y` on a `surface`.

The 0.3 worker accepts the methods above, model setup, `system.doctor` and `system.update`. Earlier 0.1 scope, workspace, terminal, database and approval methods return an error. Close stdin to shut down the worker and its processes.

`agent.activity` notifications contain the session and task IDs, agent, UTC timestamp, event, status, elapsed seconds and operation metadata. `model.request` reports provider, model and available stream timing and token counts. Context capture, dispatch, review, verified outcomes and recovery have separate events. `computer.trace` returns the recent operational events for the requested session. `computer.resume` resumes an incomplete browser session after validating its origin. `computer.recheck` checks recorded evidence on the current document.

## Model setup

`computer.model.set` takes `config` with a `provider`, `model` and optional `endpoint`, plus an optional `secret` for the OS keyring. Set `share_context: true` when the user selects a remote API model for computer control. This choice binds to that provider, model and endpoint. `provider.test` sends a connection probe and accepts `image: true` to test vision with a synthetic image.

Read `local.status` for server availability. Use `local.models` with the chosen loopback `endpoint` and `local.select` to select an installed `model`. `local.start` starts the managed server. Present `local.install.plan` before calling `local.install` with its approved `version`. To download model weights, present `model.install.plan` and call `local.pull` with the confirmed tag as both `model` and `confirm`. Progress arrives through `local.progress` and `model.download`. `local.catalog` lists tags for a model `family`.

## Native surfaces and lifecycle

- `native.applications`, `native.application`, `native.windows` and `native.window` enumerate or operate on a user-selected app or window. A quit request includes a confirmed PID. `browser.inventory`, `browser.preference`, `browser.tabs` and `browser.select_tab` report or change the browser selection.
- An open-only request can return `handled: "application"` with the native application ID and its process evidence. `agent.state` can report `WAITING_USER` while authentication is in the user's hands. `computer.handoff` records a stopped browser task whose original objective can be resumed.
- `computer.permissions` changes the active session permission level. It requires `confirm: "FULL ACCESS"` for `level: "full"`. `workspace.select`, `database.local` and `terminal.manual.open` require an explicit path confirmation. `engineering.submit` runs on the authorized workspace or SQLite database.
- `history.list`, `history.settings`, `history.remember` and `history.clear` manage opt-in local recall. `settings.updates` controls release checks. `system.update` checks the configured channel and can take `confirm` with the approved tag. Progress is sent through `update.progress`.
