# Architecture

The CLI and OpenTUI use the same Python service. OpenTUI runs the worker over [JSON-RPC pipes](../packages/protocol/README.md). The worker resolves the request, selects a surface and initializes it before asking a model to operate controls. An explicit URL or an unambiguous open request can run directly. Login discovery follows eligible visible controls and hands authentication to the user.

The planner receives a trusted objective, visible content, a subset of controls and recent outcomes. Pydantic validates candidate actions. The permission manager binds the operation to the selected scope. For targeted browser actions, document identity, control identity and the control's relevant attributes must survive a fresh observation. Moving coordinates require an unchanged image. DOM text and other page content remain untrusted.

The default Balanced profile adds an independent review for form text, selection, navigation, dragging and risky controls. The reviewer can return a bounded issue to the planner. The executor still revalidates the surface and scope. Evidence such as an input value or checkbox state is verified directly. The final review compares fresh visible evidence to the whole objective.

The action journal is written before an operation that may change state. A pre-dispatch rejection permits replanning. If dispatch may have taken effect, the agent checks the outcome before permitting another mutation. Session resume refreshes the authorized browser context and uses the saved objective, action history and journal. Coordinate-only state and screenshots are held in memory.

The worker sends structured activity, attempt counts and model metrics as they occur. The trace records operation types, timing, outcomes and recovery codes. Model reasoning, screenshots and request bodies are absent from the trace. [Runtime measurements](PROGRESS.md)
