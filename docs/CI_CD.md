# CI and distribution

`Verify source` runs on branch pushes, pull requests and manual dispatch. The tag release workflow calls those same jobs before it builds. Verification includes the version and changelog, Python and OpenTUI tests, Ruff, TypeScript, Oxlint, dependency audits, a macOS Qt preview test and secret scanning. The portable jobs check selected Python and Bun functionality on Windows x64 and Linux ARM64. The tag must point to a commit on main.

`Distribute a tagged version` serializes release runs. It builds the Python wheel, sdist and tagged source archive, records the commit and checks both console entry points. It also generates a Python CycloneDX inventory and attests the build artifacts. The package job verifies the headless image before pushing to GHCR and again after pulling it. Version tags are immutable in the workflow. When a retry finds one, it must match the source commit and wheel hash.

The release job runs in GitHub's `release` environment. It creates a draft, uploads missing assets and downloads them to compare their bytes and SHA-256 checksums before publishing. Previously uploaded assets must match. This environment records artifact distribution, and the application continues to run locally without a hosted backend. Fork pull requests receive read-only repository access. [Release procedure](RELEASING.md)
