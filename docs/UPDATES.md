# Updates

`pilot update --check` queries official GitHub Releases. `pilot update` prints the release notes and asks you to confirm the exact tag when a compatible update exists. `--stable` selects stable releases. `--beta` includes previews and `--nightly` also includes alpha builds.

The updater needs a managed POSIX installation with a `current` link, a `releases` directory and an ownership manifest. It verifies the tag commit with GitHub and checks the SHA-256 sums of the wheel, source archive and release metadata. It stages the release, checks the Python launchers and imports OpenTUI before changing `current`. If either active launcher fails verification, openpilot. switches back. Dependency changes require setup from the release source. [Installation](INSTALLATION.md)

The updater leaves preferences, sessions, keyring entries and models in their existing locations. The managed installation lock prevents an activation during an active task. A download can be cancelled with **Ctrl+C**. Once activation starts, the worker waits for the switch or rollback to finish.

Use `/update on` to allow a background check at startup. `/update offline` disables release network requests. Checks are off by default. `/update auto-on` asks you to authorize automatic installation for the current channel. Changing channels clears the automatic installation grant. From OpenTUI, `/update` shows the notes and asks for the tag before installing. After activation, close the running TUI and start `pilot` again to load the new version.


### Source checkout

For an installation made with `./install` (Windows: `install.cmd`), update the checkout with `git pull --ff-only` and run the same installer again. The registered `pilot` command continues to use that checkout. `pilot update` activates managed POSIX release installations, not source checkouts.
