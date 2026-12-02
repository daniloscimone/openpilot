# Progress

## 0.4.5 · Automatic runtime setup and user command

The 0.4.4 source release is published. A macOS ARM64 user reported that the root installer halted because Bun was absent and `pilot` was not on PATH. The new implementation downloads only the missing verified runtime, and registers a real user command without replacing an unrelated installation. The root installer also has a Python bootstrap for supported platforms. CI includes a forced private Bun download, global version checks outside the checkout, and removal. Full native desktop control and actual user-machine validation remain separate.

## 0.4.4 · Source launchers

The 0.4.3 distribution workflow succeeded (run 46513765159). Add three POSIX scripts and Windows CMD counterparts, backed by the same Python source installer. The CI plan includes dispatch tests and a lightweight source installation, version check and uninstall on Linux, macOS and Windows. Full-profile clean-system installation and native Windows/Linux input remain unverified.

## 0.4.3 · Distribution and installation (proposed)

The 0.4.2 main-branch checks passed (run 46512147632). This change prepares automatic versioned distribution and a fresh-install bootstrap. External registry publication and clean-system setup checks remain pending.

## 0.4.2 · Native window continuity and motion (proposed)

The development branch adds automatic selection of an unambiguous native browser window with Full Access and macOS permissions, and a compact activity indicator. The initial animation test failed because two sampled frames belonged to the same loop phase; the assertion now compares distinct phases. New fixtures cover window identity and the permission gate. CI and real Mac input checks are pending. Existing captures show an earlier preview.

## 0.4.1 · CI portability fixes

The 0.4.0 source reached `main`. The Windows job failed to decode the changelog with its default encoding. The Linux x64 job failed two model setup tests because the runner had no Ollama server. The 0.4.1 changes read project metadata as UTF-8 and give those fixtures their own health probe. The targeted Ollama tests and version check under a non-UTF-8 locale passed locally. [0.4.0 workflow](https://github.com/daniloscimone/openpilot/actions/runs/46493604148)

The managed Mac installation switched from 0.3.0 to 0.4.0 using the checked artifacts. The previous release directory remains available for rollback. Both system launchers reported 0.4.0 after activation.

Before pushing 0.4.1, the Mac passed 104 Python tests, seven Bun tests, Ruff, TypeScript, Oxlint and `pip check`. The Python and Bun dependency audits reported no known vulnerabilities.

## 0.4.0 · Native launch, TUI and release preparation

### Action validation and local inference

The regression reproduces `Invalid action (target, extra_forbidden)` when a planning reply enters the flat `ComputerAction` decoder. The runtime `Action` uses a nested `target`. The verifier receives that runtime action and returns `decision` and `issue`. The original 0.3.0 incident did not include a raw reply or recovery phase, so the exact provider response from that run remains unknown.

The Chromium regression rejects two proposals with extra fields inside `target`, reports the required flat keys, and requests prompt-only JSON on the third attempt. A single `target.element` alias reaches the runtime action. Review approves that action, one click runs, and the page evidence confirms the goal. The browser handoff fixture pauses before capturing a password form or calling a model. It resumes the same goal after manual interaction with the loopback page.

On macOS arm64, Ollama 0.40.19 recovered a stopped managed endpoint. Two concurrent recovery calls reused one started process. Qwen 2.5 0.5B produced an action and approved it in an independent review using 673 reported tokens. The run reused cached weights. A separate run reused the Ollama process already listening on the system endpoint.

### Native macOS and OpenTUI

Safari 27.2 and Google Chrome 158.0.8127.37 opened the requested loopback pages in the real installed apps. The server observed a request from each browser. The process inventory also confirmed TextEdit running and reported Safari as the system default. Firefox, Brave and Opera were absent on this Mac. The launcher reported Screen Recording and Accessibility unavailable, so real selected-window input, resize, native authentication and native drag remain unverified. Windows and Linux window adapters need live tests.

The PNG and GIF in `docs/images` come from an OpenTUI PTY session with Chromium and Qwen 3.5 4B. The task opened a loopback page and reported its exact title. An earlier live summary attempt reached the retry limit without verified evidence. The fixture suite exercises form submission, drag and drop, manual handoff and recovery independently of model output.

### Installation and distribution

The native setup plan detected macOS arm64 and used the available Python, Bun and Ollama paths. A temporary managed installation moved from 0.3.0 to 0.4.0 with a built wheel and a local source archive. A broken launcher forced rollback. Both temporary launchers later returned `openpilot. 0.4.0`. Application-only uninstall preserved configuration and a personal-file sentinel. This run reused installed dependencies. Fresh installers and system-level package managers still need verification.

The local checks passed 104 Python tests and seven Bun tests, plus Ruff, TypeScript, Oxlint and `pip check`. The Python and Bun registry audits reported no known vulnerabilities in the tested dependencies. Workflow YAML parsed and the release shell blocks passed `bash -n`.

GitHub lists 0.3.0 as its latest published preview and has prior deployments in the `release` environment. The anonymous GHCR request for the previous `v0.3.0` manifest returned HTTP 404. The 0.4.0 release workflow still needs a GitHub run. The user's installed `pilot` and `openpilot` still report 0.3.0.

## 0.3.0 · Runtime and model compatibility

### Reproductions

The installed 0.2.1 worker rejected a bare domain from an empty Chromium and could not bootstrap a named login from that state. A visible-window request selected the browser. The old action loop compared the entire snapshot before clicking and charged the duplicate-action budget before knowing the outcome. The Chromium regression replaces a control, shifts its observation reference and adds another control with the same label. A separate run feeds malformed JSON and an incorrect form value, then simulates a timeout after a visible effect. It checks that only the corrected value reaches the browser and that the pending effect remains in the journal on resume.

Qwen also returned an unusable native tool result for the browser form in the first 0.3.0 run. The fallback now rejects that format for the action category and requests validated JSON. Another run reached the form confirmation, but the semantic review discounted it because the click record had no independent check. The review now receives the observed confirmation separately from the dispatch record.

### Real macOS, Chromium and Ollama

Apple M4, Ollama 0.40.19 and the installed Qwen 3.5 4B and MiMo weights. No model was downloaded. Both models passed synthetic tool calling and image probes. Ollama returned structured-output-unavailable for native JSON schema and JSON mode for both tags. The browser benchmark runs a fresh managed Chromium profile for each case with a loopback fixture.

| Build and model | Bare address | Read a page | Fill and submit a form |
| --- | --- | --- | --- |
| 0.2.1 · Qwen | Failed | 7.42 s | 11.72 s |
| 0.3.0 · Qwen | 0.28 s | 10.91 s | 24.94 s |
| 0.3.0 · MiMo | 0.32 s | 16.60 s | 29.79 s |

These are single runs, including browser startup. The 0.3.0 form adds preflight review and records the resulting field value. Qwen's successful model requests for the form used 595–982 input tokens, compared with 335–625 on 0.2.1. The mean time to first token was 2.92 s with Qwen and 3.18 s with MiMo in the 0.3.0 form run. The 0.2.1 client did not report time to first token. No screenshots were sent during those workflows. Reproduce with `python scripts/benchmark_computer.py TAG`.

Qwen opened the public NetAcad site, reached the login on `auth.netacad.com` and left authentication to the user. A delayed click could leave the page unchanged even in Chromium directly. The worker now tries again once after reloading the verified public page when the first click produces no navigation. A separate Chromium regression checks handoff to a local form without entering credentials. Qwen and MiMo opened and summarized example.org.

A loopback proxy delayed the first response before passing the request to Qwen. The stream completed after the old 45-second limit and reported real token counts. Another Qwen probe was cancelled while waiting, and the next request completed. These tests did not depend on a naturally slow inference run.

Auto selected the desktop for the visible-window request. The terminal's macOS permissions prevented live capture and input. Live cloud providers and native input on Windows and Linux remain unverified.

### Checks

97 Python tests and five Bun tests passed locally. Ruff, TypeScript, Oxlint, package builds and `pip check` passed. The registry audits reported no known vulnerabilities in the dependencies they could identify.

## 0.2.1 · Ollama browser tasks

- Passed 81 Python tests and five Bun tests on macOS arm64. Ruff, TypeScript, Oxlint and `pip check` passed. Built the wheel from a clean source snapshot and verified `openpilot. 0.2.1` through the CLI.
- Chromium fixtures exercised a quiz beside 150 sidebar controls, the existing-tab flow and a screenshot requested by the planner before moving the virtual pointer. Ollama fixtures checked that the worker remembers a structured-output rejection and uses a compact fallback prompt.
- A live run on local Ollama with the existing `mimo-v2.6:latest` model completed a one-question loopback quiz next to 160 sidebar controls. It opened the quiz, chose the correct answer, submitted it and verified the visible score of 1/1. The five successful model calls used 1,003–1,279 prompt tokens and took 10.79–15.11 seconds each. All five calls used the text observation. The test used no live NetAcad account.

## 0.2.0 · Browser and screen control

- Passed 78 Python tests on macOS arm64, including a real OpenTUI PTY and two Chromium runs of the one-request quiz flow. One run opened the site from the task. The other reused the open page. Both drew the pointer, selected the answer and submitted the form with scripted model replies.
- The JSON-RPC test rejected old scope, agent start and shell methods. Screen fixtures checked that a virtual click goes to the observed process and is dropped when the window changes.
- Passed five Bun tests, Ruff, TypeScript, Oxlint and `pip check`. Built the wheel with both console entry points and verified `openpilot. 0.2.0` through the CLI.
- A live Ollama run with cached `qwen2.5:0.5b` selected the correct radio answer in Chromium. It repeated the selection and stopped before submitting. No live cloud provider or NetAcad account was used.
- macOS reported Screen Recording and Accessibility unavailable to the launcher. Physical screen capture and input remain unverified.
- Checked the English and Italian README links and command blocks before publishing to `main`. The source passed 78 Python tests and five Bun tests again. Ruff, TypeScript and Oxlint passed. The installed Ollama model `mimo-v2.6:latest` passed the structured connection probe on loopback.
- Before tagging, checked the release workflow’s shell scripts, the changelog extraction and the wheel CLI. The wheel returned `openpilot. 0.2.0` and `doctor` reported a healthy SQLite database. The release workflow builds and verifies the Linux image on GitHub Actions.

## 0.1.4 · Full Access

- Passed 69 Python tests on macOS arm64, including a real OpenTUI PTY, an agent subprocess writing outside its launch directory and a Chromium form submission to a loopback fixture. The terminal test used a scripted planner.
- Passed five Bun tests, Ruff, TypeScript, Oxlint and `pip check`. Built the `0.1.4` wheel and verified `openpilot. 0.1.4` through the CLI.
- Fixtures checked monitor bounds and display identity. macOS reported Screen Recording and Accessibility unavailable to the launcher, so physical desktop input was unverified. This run used no live model provider.

## 0.1.3 · Private repository verification

- The 0.1.2 release and deployment succeeded. The pull request secret scan received HTTP 403 because its job lacked read access to the pull request. The secret-scanning job now requests that access.

## 0.1.2 · Browser requests and cloud providers

- Ran 62 Python tests and five Bun tests on macOS arm64. Ruff, TypeScript and Oxlint checks passed.
- Real Chromium opened an empty browser and then a loopback page from plain-text requests without a configured model. The 20-question quiz and browser profile tests also passed.
- Fixtures covered Groq and xAI request URLs, authentication headers, JSON replies, cancelling a pending browser launch, and replying to terminal requests after a renderer error. The cloud tests used mocked HTTP responses.

## 0.1.1 · Browser handoff

- Chromium keeps a separate local profile. A real browser test exercised manual navigation between two sites, explicit tab selection, origin enforcement during agent control, cookies after reopening and recovery from a failed page load.
- The OpenTUI PTY test verified that idle `Ctrl+C` keeps the app open and `/exit` quits. The browser shutdown tests and the 20-question local quiz still pass.
- The macOS arm64 run passed 46 Python tests and three Bun tests. Ruff, Oxlint, TypeScript and the Python wheel build passed.

## Terminal recovery

- Added Chromium regression tests that close the app or browser during an intercepted request. A closed browser reports how to reopen it. The request handler keeps the origin filter in place until shutdown.
- When local Ollama returns HTTP 501 because structured output is unavailable, the adapter can request JSON in the prompt and validate it in Python. The retry keeps the selected local model and rejects remote-model metadata.
- On macOS arm64, 45 Python tests and Ruff passed. The installed browser fix also passed the shutdown checks and the 20-question Chromium fixture. `pilot config --test` received a real response from the local model, and the same model returned a valid plan for a read-only workspace fixture.

## 2026-11-28 · Terminal setup and preview windows

OpenTUI is the primary interface. The standalone GUI and macOS bundle build were removed. The optional Qt process opens read-only previews for authorized captures and attachments.

- Passed 38 Python tests and three Bun tests on macOS arm64. The Python suite exercised Chromium, a real OpenTUI PTY and both image and text previews with Qt offscreen. Ruff, Oxlint, TypeScript, `pip check` and the Python wheel build passed.
- Queried the live Ollama library and registry for Qwen 3.5 variants and model size. In a temporary data directory, installed from the cached official Ollama 0.40.19 archive, checked the pinned digest and started the real server on loopback.
- Selected `qwen2.5:0.5b` using the OpenTUI menu with cached weights. The worker saved Local Only routing, a direct inference probe confirmed working structured output and exiting the TUI stopped the managed server.
- Automated tests cover rejecting an altered archive, missing download approval, a failed model download and selecting a remote or embedding-only model. The integration run reused the archive and weights. A fresh model download and Intel macOS still need live verification.

## 2026-11-28 · Development preview

The results below describe the earlier preview, before the standalone GUI was removed.

The working directory started with an untracked brief and an empty local Git history. The public repository contained one README commit on `main`. The local branch preserves that history. The private brief is ignored.

### Implemented and exercised

| Area | Verification |
| --- | --- |
| Runtime | Versioned JSON-RPC, session records, action validation, retry limits, scoped filesystem, checkpoints, terminal streaming and cancellation. Tests use real subprocesses, including a manual POSIX PTY. |
| Browser | Actual Chromium completed the twenty-question local fixture, including control verification, drag and drop, ordering and submission. Test code supplied the answers. Approval policy and injection resistance were checked separately. |
| Desktop and OpenTUI | Actual PTY render, command palette and IPC. PySide6 was started offscreen. Qt WebEngine loaded the Vite Home, the supplied logo, local dashboard data and its Qt bridge. The desktop Database tab displayed a real SQLite result. |
| Files | Actual decoders passed PNG signature, HEIC, SVG and ICO tests. Tested compare, JPEG conversion, Office XML text, invalid image and blocked SVG and archive inputs. |
| SQLite | Tested the temporary database, schema access, query results, plans and row limits. The engine denied writes, attachment of another database and extension loading. |
| Models | Named profiles, scope-aware routing, local-only policy, role-based verification and a separate vision probe. Unit tests cover routing without and with explicit cloud permission. |
| Source setup | CLI installation plan and dependency versions verified. The source installer asks before writing its own environment. A standalone signed installer has yet to be verified on a clean machine. |
| Editorial workflow | OpenCode 1.19.6 discovered the project copy of No AI Slop. The skill and evaluation checklist come from commit `000650b156983f5159695b441477f4e63b25dc85`. |

The full verification run passed 33 Python tests with Chromium and both Qt paths enabled, plus three Bun tests. Ruff, Oxlint, TypeScript checks and the Vite build passed. The Python wheel built and `pip check` found no broken requirements. The local PyInstaller macOS bundle started its IPC worker, answered a SQLite query and decoded SVG through the bundled file worker. The bundle contains the desktop web assets and design tokens.

### Live model and hardware

Tested macOS arm64, Python 3.12.16, 16 GiB RAM, Bun 1.4.5 and Ollama 0.40.19. The Ollama process listened on loopback with its cloud features disabled. `qwen2.5:0.5b` Q4_K_M passed three structured connection probes, each reporting 37 tokens. Observed round-trip times were 0.102, 0.051 and 0.048 seconds in this local run. These measurements are for the probe only.

The same model proposed a file-existence completion claim, but the independent semantic verification step rejected the result. The agent paused and the non-interactive CLI stopped. This run did not verify autonomous task completion. Live cloud and multimodal-model checks remain open.

The macOS launcher reported both Screen Recording and Accessibility unavailable. Physical capture, mouse, keyboard and the global stop shortcut require a test on a permissioned GUI session.

### Errors found during verification

- The initial Chromium test found ambiguous text locators for drag targets. Using the observed draggable or drop-zone category fixed the test.
- The first desktop smoke test found a method name that overrode Qt's event handler. Renaming the IPC notification handler fixed startup.
- Offscreen Qt WebEngine could lose the GPU context. The offscreen verification uses software rendering while retaining normal sandbox settings.
- SQLite emitted a table-level read authorization callback with no database name. The read policy now accepts that engine case and still denies external attachment and mutation.
- The first bundle smoke test found missing design tokens. The macOS recipe now packages them explicitly and the smoke test passes.
- The dependency audit flagged Pillow 12.3.0. The project uses Pillow 13.0.0. The subsequent pinned-package audit reported no known vulnerabilities.

### Open work

Remote and writable database adapters, LSP, plugin loading, parallel multi-agent orchestration, local embeddings, broad engineering formats, native Linux and Windows desktop control, and signed distribution. The [roadmap](ROADMAP.md) lists the order of work.
