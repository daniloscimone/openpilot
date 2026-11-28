# Upstream review

| Project | Use in OpenPilot | License to review before redistributing |
| --- | --- | --- |
| [OpenTUI](https://github.com/anomalyco/opentui) | Native renderer, input, graphics and embedded terminal. The package is pinned in the Bun lockfile. | MIT |
| [OpenCode](https://github.com/anomalyco/opencode) | Reference for command discovery and Agent Skills. It verifies the development skill. | MIT |
| [Playwright](https://github.com/microsoft/playwright) | Dedicated browser, semantic locators, frames and controller tests. | Apache-2.0 and browser notices |
| [PyAutoGUI](https://github.com/asweigart/pyautogui) | Mouse and keyboard operations on macOS. The package uses native OS events. | BSD-3-Clause per the package metadata |
| [Ollama](https://github.com/ollama/ollama) | Local HTTP adapter. End users run it separately. | MIT, with model-specific terms |
| [UI-TARS Desktop](https://github.com/bytedance/UI-TARS-desktop) | Reference for combining visual grounding and desktop automation. | Apache-2.0 |
| [UI-TARS](https://github.com/bytedance/UI-TARS) | Reference for screenshot-grounded action formats. | Apache-2.0 and model-specific terms |
| [Browser Use](https://github.com/browser-use/browser-use) | Reference for browser-native context and agent loops. | MIT |

The project imports OpenTUI, Playwright and PyAutoGUI as pinned packages. Its runtime depends on neither OpenCode nor the reference implementations. PyAutoGUI is pinned to the older 0.9.54 line until native pointer actions replace it. Validate the target upstream release and its notices before copying code or distributing binaries.
