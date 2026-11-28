# Local protocol

OpenTUI launches `python -m openpilot.ipc` as a child. The child opens no port. Each message is one UTF-8 JSON line, with `jsonrpc: "2.0"` and `version: 1`. Only trusted frontends may open the pipe. Replies use the request `id`, with either `result` or `error`. Streamed notifications omit the ID and carry `method` and `params`.

Start with `system.hello`. Read scope from `agent.status`, then set it with `scope.set`. `agent.start` returns the session ID before work completes. Subscribe to `agent.state`, `agent.context`, `agent.action`, `action.result` and `terminal.*`. Respond to `agent.confirmation` via `agent.approve` with exactly the supplied ID and a boolean. Close stdin to stop the worker and its processes.

After the user selects Full Access, send `scope.set` with `{"level":"full"}`. The worker enables automatic execution for the session and skips per-action approvals. Existing clients may continue to use the `scope.full` challenge and confirmation flow.

For guided local setup, read `local.status`. After the user accepts `local.install.plan`, pass its release `version` to `local.install`. Use `local.models` with the selected loopback `endpoint` and `local.select` to activate an installed `model`. For a download, present `model.install.plan` first and pass the confirmed tag as `model` and `confirm` to `local.pull`. Progress arrives through `local.progress` and `model.download`.

Use `preview.open` with `{"source":"screen"}` for an authorized capture or with an attachment `id`. The optional viewer opens in a separate process and displays a read-only snapshot.

The interactive client sends direct user text with `objective.submit` and an `objective` string. An explicit browser request returns `handled: "browser"` and the current scope, or starts an agent task when there is a permitted follow-up. `browser.state` broadcasts whether browser startup is in progress. `agent.stop` cancels startup as well as active agent work.
