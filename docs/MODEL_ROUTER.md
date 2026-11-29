# Model routing

| Policy | Selection |
| --- | --- |
| Manual | Use the model selected by the user. |
| Automatic | Reuse a selected local model or look for a fitting installed model. If configured, an authorized API model can remain available. |
| Local First | Prefer an installed local model. An already selected and authorized API model may be used when no candidate fits. |
| Local Only | Keep inference on loopback. Refuse Ollama tags whose weights are remote. |
| Cloud Only | Require the API endpoint and model the user selected for computer use. |

Set the policy with `/router`. An explicit address and other deterministic operations do not require inference. Set `/model vision TAG` or `/model verifier TAG` to use a second installed local model. Inference for these roles runs sequentially. The configured planner remains the default reviewer. [Compatibility tests](MODEL_COMPATIBILITY.md)
