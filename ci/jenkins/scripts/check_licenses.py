"""Fail when a Trivy licence report names GPL-3.0 or AGPL-3.0.

The rule:
- AGPL-3.0 is forbidden everywhere.
- GPL-3.0 is forbidden in every package and file that we add, such as Python packages.
- GPL-3.0 is accepted in Debian or Ubuntu system packages. Every such base image has it, for example in
  bash. Those packages are listed in the output, so the exception stays visible.
- "A or GPL-3.0" passes, because we may choose A. GPL-3.0 with the GCC runtime exception passes too.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


AGPL = re.compile(r"AGPL[- ]?V?3|AFFERO GENERAL PUBLIC LICENSE")
GPL = re.compile(r"(?<![A-Z])GPL[- ]?V?3|GNU GENERAL PUBLIC LICENSE V?3")


def _names(pattern: re.Pattern[str], licence: str) -> bool:
    """Report a match only when every choice in the expression matches."""

    choices = re.split(r"\s+OR\s+(?!LATER)", licence.upper())
    return all(pattern.search(choice) and "GCC-EXCEPTION" not in choice for choice in choices)


def review(report: dict) -> dict:
    found: dict = {"checked": 0, "forbidden": [], "accepted_os_packages": []}
    for result in report.get("Results") or []:
        system = result.get("Target") == "OS Packages"
        for item in result.get("Licenses") or []:
            found["checked"] += 1
            line = f"{item.get('PkgName') or item.get('FilePath')}: {item['Name']}"
            if _names(AGPL, item["Name"]):
                found["forbidden"].append(line)
            elif _names(GPL, item["Name"]):
                found["accepted_os_packages" if system else "forbidden"].append(line)
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    found = review(json.loads(parser.parse_args(argv).report.read_text(encoding="utf-8")))
    print(json.dumps(found, indent=2))
    if not found["checked"]:
        raise SystemExit("the report has no licences, so it proves nothing")
    return 1 if found["forbidden"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
