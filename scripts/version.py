#!/usr/bin/env python3
"""Synchronize release metadata from the repository VERSION file."""

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from openpilot.versioning import STAGES, Version  # noqa: E402


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=ROOT, encoding="utf-8").strip()


def files(version: Version) -> dict[Path, str]:
    changes = {}
    for file, pattern, value in (
        ("pyproject.toml", r'^version = "[^"]+"$', version.wheel_version()),
        ("src/openpilot/__init__.py", r'^__version__ = "[^"]+"$', str(version)),
        ("apps/tui/package.json", r'^  "version": "[^"]+",
    ):
        path = ROOT / file
        content, count = re.subn(pattern, lambda m: re.sub(r'"[^"\n]+"(?=,?$)', f'"{value}"', m[0]),
                                 path.read_text(encoding="utf-8"), flags=re.M)
        if count != 1:
            raise ValueError(f"Expected one version declaration in {file}.")
        changes[path] = content
    return changes


def changelog(version: Version) -> str:
    content = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    parts = re.split(r"^## (\S+)[^\n]*\n", content, flags=re.M)
    entries = list(zip(parts[1::2], parts[2::2], strict=True))
    matches = [body.strip() for tag, body in entries if tag == str(version)]
    if len(matches) != 1 or not matches[0]:
        raise ValueError(f"Write one non-empty changelog section for {version}.")
    return matches[0]


def verify_base(base: str, version: Version) -> None:
    if not base or set(base) == {"0"}:
        return
    paths = git("diff", "--name-only", "--end-of-options", base, "HEAD").splitlines()
    if not any(path.startswith(("src/", "apps/", "packages/", "scripts/", ".github/")) or path == "pyproject.toml"
               for path in paths):
        return
    try:
        previous = git("show", f"{base}:VERSION")
    except subprocess.CalledProcessError:
        previous = re.search(r'^version = "([^"]+)"', git("show", f"{base}:pyproject.toml"), re.M)[1]
    if Version.parse(previous) >= version:
        raise ValueError(f"Software changes require a version greater than {previous}.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest="operation", required=True)
    cmd.add_parser("current")
    cmd.add_parser("wheel")
    cmd.add_parser("sync")
    cmd.add_parser("notes")
    check = cmd.add_parser("check")
    check.add_argument("--tag")
    check.add_argument("--base")
    bump = cmd.add_parser("bump")
    bump.add_argument("part", choices=("patch", "minor", "major", "prerelease"))
    bump.add_argument("--stage", choices=STAGES, default="alpha")
    bump.add_argument("--remote", help="Check existing tags on this remote before changing the version.")
    args = parser.parse_args()
    path = ROOT / "VERSION"
    version = Version.parse(path.read_text(encoding="utf-8").strip())
    if args.operation == "wheel":
        print(version.wheel_version())
        return 0
    if args.operation == "bump":
        updated = version.bump(args.part, args.stage)
        tag = f"v{updated}"
        if tag in git("tag", "--list", tag).splitlines() or (
            args.remote and git("ls-remote", "--tags", args.remote, f"refs/tags/{tag}")
        ):
            raise ValueError(f"Tag {tag} already exists.")
        changes = files(updated)
        path.write_text(f"{updated}\n", encoding="utf-8")
        for file, content in changes.items():
            file.write_text(content, encoding="utf-8")
        print(updated)
        return 0
    if args.operation == "notes":
        print(changelog(version))
        return 0
    if args.operation in {"sync", "check"}:
        for file, content in files(version).items():
            if args.operation == "sync":
                file.write_text(content, encoding="utf-8")
            elif file.read_text(encoding="utf-8") != content:
                raise ValueError(f"Version differs in {file.relative_to(ROOT)}.")
        if args.operation == "check":
            changelog(version)
            if args.tag and args.tag != f"v{version}":
                raise ValueError(f"Expected the tag v{version}.")
            if args.base:
                verify_base(args.base, version)
    print(version)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, subprocess.CalledProcessError) as error:
        print(error, file=sys.stderr)
        raise SystemExit(1) from None
, str(version)),
        ("packages/npm/package.json", r'^  "version": "[^"]+",
    ):
        path = ROOT / file
        content, count = re.subn(pattern, lambda m: re.sub(r'"[^"\n]+"(?=,?$)', f'"{value}"', m[0]),
                                 path.read_text(encoding="utf-8"), flags=re.M)
        if count != 1:
            raise ValueError(f"Expected one version declaration in {file}.")
        changes[path] = content
    return changes


def changelog(version: Version) -> str:
    content = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    parts = re.split(r"^## (\S+)[^\n]*\n", content, flags=re.M)
    entries = list(zip(parts[1::2], parts[2::2], strict=True))
    matches = [body.strip() for tag, body in entries if tag == str(version)]
    if len(matches) != 1 or not matches[0]:
        raise ValueError(f"Write one non-empty changelog section for {version}.")
    return matches[0]


def verify_base(base: str, version: Version) -> None:
    if not base or set(base) == {"0"}:
        return
    paths = git("diff", "--name-only", "--end-of-options", base, "HEAD").splitlines()
    if not any(path.startswith(("src/", "apps/", "packages/", "scripts/", ".github/")) or path == "pyproject.toml"
               for path in paths):
        return
    try:
        previous = git("show", f"{base}:VERSION")
    except subprocess.CalledProcessError:
        previous = re.search(r'^version = "([^"]+)"', git("show", f"{base}:pyproject.toml"), re.M)[1]
    if Version.parse(previous) >= version:
        raise ValueError(f"Software changes require a version greater than {previous}.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest="operation", required=True)
    cmd.add_parser("current")
    cmd.add_parser("wheel")
    cmd.add_parser("sync")
    cmd.add_parser("notes")
    check = cmd.add_parser("check")
    check.add_argument("--tag")
    check.add_argument("--base")
    bump = cmd.add_parser("bump")
    bump.add_argument("part", choices=("patch", "minor", "major", "prerelease"))
    bump.add_argument("--stage", choices=STAGES, default="alpha")
    bump.add_argument("--remote", help="Check existing tags on this remote before changing the version.")
    args = parser.parse_args()
    path = ROOT / "VERSION"
    version = Version.parse(path.read_text(encoding="utf-8").strip())
    if args.operation == "wheel":
        print(version.wheel_version())
        return 0
    if args.operation == "bump":
        updated = version.bump(args.part, args.stage)
        tag = f"v{updated}"
        if tag in git("tag", "--list", tag).splitlines() or (
            args.remote and git("ls-remote", "--tags", args.remote, f"refs/tags/{tag}")
        ):
            raise ValueError(f"Tag {tag} already exists.")
        changes = files(updated)
        path.write_text(f"{updated}\n", encoding="utf-8")
        for file, content in changes.items():
            file.write_text(content, encoding="utf-8")
        print(updated)
        return 0
    if args.operation == "notes":
        print(changelog(version))
        return 0
    if args.operation in {"sync", "check"}:
        for file, content in files(version).items():
            if args.operation == "sync":
                file.write_text(content, encoding="utf-8")
            elif file.read_text(encoding="utf-8") != content:
                raise ValueError(f"Version differs in {file.relative_to(ROOT)}.")
        if args.operation == "check":
            changelog(version)
            if args.tag and args.tag != f"v{version}":
                raise ValueError(f"Expected the tag v{version}.")
            if args.base:
                verify_base(args.base, version)
    print(version)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, subprocess.CalledProcessError) as error:
        print(error, file=sys.stderr)
        raise SystemExit(1) from None
, str(version)),
    ):
        path = ROOT / file
        content, count = re.subn(pattern, lambda m: re.sub(r'"[^"\n]+"(?=,?$)', f'"{value}"', m[0]),
                                 path.read_text(encoding="utf-8"), flags=re.M)
        if count != 1:
            raise ValueError(f"Expected one version declaration in {file}.")
        changes[path] = content
    return changes


def changelog(version: Version) -> str:
    content = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    parts = re.split(r"^## (\S+)[^\n]*\n", content, flags=re.M)
    entries = list(zip(parts[1::2], parts[2::2], strict=True))
    matches = [body.strip() for tag, body in entries if tag == str(version)]
    if len(matches) != 1 or not matches[0]:
        raise ValueError(f"Write one non-empty changelog section for {version}.")
    return matches[0]


def verify_base(base: str, version: Version) -> None:
    if not base or set(base) == {"0"}:
        return
    paths = git("diff", "--name-only", "--end-of-options", base, "HEAD").splitlines()
    if not any(path.startswith(("src/", "apps/", "packages/", "scripts/", ".github/")) or path == "pyproject.toml"
               for path in paths):
        return
    try:
        previous = git("show", f"{base}:VERSION")
    except subprocess.CalledProcessError:
        previous = re.search(r'^version = "([^"]+)"', git("show", f"{base}:pyproject.toml"), re.M)[1]
    if Version.parse(previous) >= version:
        raise ValueError(f"Software changes require a version greater than {previous}.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest="operation", required=True)
    cmd.add_parser("current")
    cmd.add_parser("wheel")
    cmd.add_parser("sync")
    cmd.add_parser("notes")
    check = cmd.add_parser("check")
    check.add_argument("--tag")
    check.add_argument("--base")
    bump = cmd.add_parser("bump")
    bump.add_argument("part", choices=("patch", "minor", "major", "prerelease"))
    bump.add_argument("--stage", choices=STAGES, default="alpha")
    bump.add_argument("--remote", help="Check existing tags on this remote before changing the version.")
    args = parser.parse_args()
    path = ROOT / "VERSION"
    version = Version.parse(path.read_text(encoding="utf-8").strip())
    if args.operation == "wheel":
        print(version.wheel_version())
        return 0
    if args.operation == "bump":
        updated = version.bump(args.part, args.stage)
        tag = f"v{updated}"
        if tag in git("tag", "--list", tag).splitlines() or (
            args.remote and git("ls-remote", "--tags", args.remote, f"refs/tags/{tag}")
        ):
            raise ValueError(f"Tag {tag} already exists.")
        changes = files(updated)
        path.write_text(f"{updated}\n", encoding="utf-8")
        for file, content in changes.items():
            file.write_text(content, encoding="utf-8")
        print(updated)
        return 0
    if args.operation == "notes":
        print(changelog(version))
        return 0
    if args.operation in {"sync", "check"}:
        for file, content in files(version).items():
            if args.operation == "sync":
                file.write_text(content, encoding="utf-8")
            elif file.read_text(encoding="utf-8") != content:
                raise ValueError(f"Version differs in {file.relative_to(ROOT)}.")
        if args.operation == "check":
            changelog(version)
            if args.tag and args.tag != f"v{version}":
                raise ValueError(f"Expected the tag v{version}.")
            if args.base:
                verify_base(args.base, version)
    print(version)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, subprocess.CalledProcessError) as error:
        print(error, file=sys.stderr)
        raise SystemExit(1) from None
