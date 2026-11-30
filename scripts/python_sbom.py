#!/usr/bin/env python3
"""Write a CycloneDX inventory of the installed Python CLI and its runtime dependencies."""

import json
from importlib.metadata import distribution
from urllib.parse import quote

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name


def main() -> None:
    pending = ["openpilot"]
    components = {}
    dependencies = {}
    while pending:
        name = canonicalize_name(pending.pop())
        if name in components:
            continue
        package = distribution(name)
        ref = f"pkg:pypi/{name}@{quote(package.version, safe='.-_')}"
        components[name] = {"type": "application" if name == "openpilot" else "library",
                            "name": name, "version": package.version, "bom-ref": ref, "purl": ref}
        requires = [Requirement(item) for item in package.requires or ()]
        dependencies[name] = sorted({canonicalize_name(item.name) for item in requires
                                     if item.marker is None or item.marker.evaluate({"extra": ""})})
        pending.extend(dependencies[name])
    references = [{"ref": components[name]["bom-ref"],
                   "dependsOn": [components[item]["bom-ref"] for item in dependencies[name]]}
                  for name in sorted(components)]
    main_package = components.pop("openpilot")
    print(json.dumps({"bomFormat": "CycloneDX", "specVersion": "1.5", "version": 1,
                      "metadata": {"component": main_package},
                      "components": [components[name] for name in sorted(components)],
                      "dependencies": references}, indent=2))


if __name__ == "__main__":
    main()
