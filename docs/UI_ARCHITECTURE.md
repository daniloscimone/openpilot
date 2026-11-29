# Interface architecture

OpenTUI sends the objective and selected surface to the Python worker over [local JSON-RPC](../packages/protocol/README.md). It displays state, the last browser action and the final report. Its only settings panel selects a local or API model. The operating-system adapters draw the virtual pointer on the surface they control.

The worker owns action validation, capture, browser and screen input, verification and cancellation. OpenTUI can stop a task during browser launch or model inference.
