# Interface architecture

OpenTUI owns task input, settings, approvals, session history and dashboards. It reads actual worker events through local JSON-RPC.

On request, the worker opens a separate Qt process for an attachment preview or an authorized screen capture. The worker sends normalized PNG bytes or extracted text through an anonymous pipe. The window displays a snapshot and closes when the terminal session ends. Install the `preview` extra to enable it.
