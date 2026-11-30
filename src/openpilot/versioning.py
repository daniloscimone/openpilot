"""The public version uses SemVer. Wheel metadata uses its PEP 440 spelling."""

import re
from dataclasses import dataclass

PATTERN = re.compile(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-(alpha|beta|rc)\.(0|[1-9]\d*))?", re.ASCII)
STAGES = {"alpha": "a", "beta": "b", "rc": "rc"}


@dataclass(frozen=True, order=True)
class Version:
    major: int
    minor: int
    patch: int
    stage: int = len(STAGES)
    revision: int = 0

    @classmethod
    def parse(cls, text: str):
        match = PATTERN.fullmatch(text)
        if not match:
            raise ValueError(f"Invalid public version {text!r}.")
        major, minor, patch, stage, revision = match.groups()
        return cls(int(major), int(minor), int(patch), list(STAGES).index(stage) if stage else len(STAGES),
                   int(revision or 0))

    @property
    def prerelease(self) -> bool:
        return self.stage < len(STAGES)

    def __str__(self) -> str:
        core = f"{self.major}.{self.minor}.{self.patch}"
        return f"{core}-{list(STAGES)[self.stage]}.{self.revision}" if self.prerelease else core

    def wheel_version(self) -> str:
        core = f"{self.major}.{self.minor}.{self.patch}"
        return f"{core}{list(STAGES.values())[self.stage]}{self.revision}" if self.prerelease else core

    def bump(self, part: str, stage: str) -> "Version":
        if part == "major":
            return Version(self.major + 1, 0, 0)
        if part == "minor":
            return Version(self.major, self.minor + 1, 0)
        if part == "patch":
            return Version(self.major, self.minor, self.patch + int(not self.prerelease))
        rank = list(STAGES).index(stage)
        if self.prerelease and rank >= self.stage:
            return Version(self.major, self.minor, self.patch, rank, self.revision + 1 if rank == self.stage else 1)
        return Version(self.major, self.minor, self.patch + 1, rank, 1)
