# Releasing

1. Review the diff and scan for credentials and personal data. Confirm the change set with `git status`.
2. Compare the source version, official tags and GitHub Releases. Synchronize version declarations and write the changelog. [Versioning](VERSIONING.md)
3. Run unit, integration and end-to-end tests, Ruff, TypeScript, Oxlint and package integrity checks. Document live hardware and provider checks in `PROGRESS.md`.
4. Commit the verified changes. Obtain authorization before pushing to the official repository or publishing a release. Push a versioned commit to main through the repository's normal protection rules. A VERSION-changing push to main starts distribution after verification. The workflow builds artifacts, publishes and checks the package, creates the matching tag and publishes the release. Existing tags can be retried without moving them.
5. Follow the tagged workflow through CI, build, headless-package download and GitHub Release verification. Check the `release` environment status and download the assets to verify `SHA256SUMS`.
6. Update a local installation when authorized. Check both launchers and start OpenTUI from the installed release. Record the previous and new versions, commit, branch, CI result, package, release, environment, verified assets, local versions and open issues.

The GitHub workflow publishes previews. An existing published version can be retried if the commit, wheel hash and release assets match. If an artifact changes, publish it under a new version. [GitHub Releases](https://github.com/daniloscimone/openpilot/releases) · [GitHub Actions](https://github.com/daniloscimone/openpilot/actions)
