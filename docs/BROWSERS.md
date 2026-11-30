# Browsers

`/browser list` shows the installed browsers, known versions, application IDs and the system default when the platform reports it. `/browser safari` or `/browser chrome` saves a preference. `Apri Safari e visita GitHub` uses Safari even when another browser is preferred. If Safari is missing, openpilot. lists installed alternatives.

For an open-only request, Auto prefers the browser from the current session, an authorized browser window, your saved preference, the system default, then a discovered browser. `/browser default` selects the system default. `/browser testing` selects the separate Playwright Chromium profile. An existing testing session stays selected in Auto until you choose another browser.

| Browser | Launch and URL dispatch | Interaction |
| --- | --- | --- |
| Safari | macOS application bundle | Native macOS window selection and accessibility when permitted |
| Chrome, Firefox, Brave, Opera, Opera GX, Edge and Chromium | Known bundle, application or desktop IDs | Native macOS window selection where the app exposes usable controls |
| Other desktop browsers | System default or Linux desktop entry registered as a web browser | Depends on the OS adapter |
| Testing Chromium | Playwright, separate profile and origin checks | DOM, visible controls, screenshots and pointer actions |

A native launch checks the running app on macOS. URL dispatch hands the address to that app. Independent evidence of a loaded page depends on the available backend. Native apps keep their own profiles and tabs. On macOS, Full Access plus Screen Recording and Accessibility allows automatic selection of a uniquely identified native browser window for a follow-up without an explicit new destination. If selection is ambiguous, choose the window manually. `/windows use ID` explicitly authorizes one existing macOS window. `/tabs` and `/tabs use ID` list and select tabs in testing Chromium.

Native browser launch and loopback navigation were exercised with Safari and Chrome. Firefox, Brave and Opera were absent on the test Mac. Native accessibility and input require macOS permissions. Windows uses App Paths and Win32 window metadata. Linux uses XDG application entries and supports window listing, focus and placement under X11 with `wmctrl`. Windows and Linux desktop input and accessibility still need implementation and hardware tests. [Recorded checks](PROGRESS.md)
