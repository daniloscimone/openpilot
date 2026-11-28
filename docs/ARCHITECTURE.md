# Architecture

The Service owns the task, granted scope and persistent session. OpenTUI and PySide6 launch the worker as a child process using versioned JSON-RPC over anonymous pipes. The CLI calls the same service directly. See the [protocol reference](../packages/protocol/README.md).

The Python modules separate context capture, planning, permission decisions, routing, execution, verification and storage. Provider requests receive the user objective separately from observations and recent tool results. Model replies are parsed as Pydantic actions, with a fixed vocabulary and bounded inputs.

The browser snapshot uses visible rendered text and named controls. The macOS path adds an authorized window or monitor capture, OCR, window geometry and pointer state. Workspace tools resolve paths via scoped file descriptors. Terminal commands run in a separate subprocess. A screenshot hash and structured observations help detect relevant changes.

The agent observes before an action, observes again for approval binding and checks the expected result after execution. After repeated failures it pauses. A finish action requires a fresh observable claim and a semantic verification call. Verification of a selected answer differs from confirmation of correctness by a grading system.
