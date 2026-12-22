"""Give every browser asset link one `?v=` stamp: the version plus a digest of the scripts and styles.

Links with `?v=` are cached for a year, so a stale stamp serves old code and two different stamps load
one module twice. Run this after any change in frontend/*.js or *.css. `--check` only compares.

Two modules are frozen: the recorded generation study pins their digests. They keep their bytes, and
links to them carry no stamp, so every page loads the same copy and the browser revalidates it.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

FRONTEND = Path(__file__).resolve().parents[1] / "frontend"
FROZEN = ("generation-core.js", "semantic-search.js")
STAMP = re.compile(r"(\.(?:js|css|json))\?v=[\w.-]+")
LINK = re.compile(r"""["'`]\./([\w-]+\.(?:js|css))(\?v=[\w.-]+)?["'`]""")


def sources(folder: Path) -> list[Path]:
    return sorted([*folder.glob("*.js"), *folder.glob("*.css")])


def problems_in(name: str, text: str) -> list[str]:
    found = []
    for target, link_stamp in LINK.findall(text):
        if target in FROZEN and link_stamp:
            found.append(f"{name}: {target} is frozen, link it without a stamp")
        elif target not in FROZEN and not link_stamp:
            found.append(f"{name}: no stamp on {target}")
    return found


def stamp(folder: Path) -> str:
    """The digest ignores existing stamps, so writing the stamp does not change it."""
    digest = hashlib.sha256()
    for path in sources(folder):
        digest.update(path.name.encode() + b"\0" + STAMP.sub(r"\1", path.read_text(encoding="utf-8")).encode() + b"\0")
    version = json.loads((folder / "site-config.json").read_text(encoding="utf-8"))["version"]
    return f"{version}-{digest.hexdigest()[:8]}"


def update(folder: Path, check: bool = False) -> list[str]:
    """Return the problems found. Without `check`, write the stamps and report wrong links only."""
    current = f"?v={stamp(folder)}"
    problems = []
    for path in [folder / "index.html", *sources(folder)]:
        if path.name in FROZEN:
            continue
        text = path.read_text(encoding="utf-8")
        problems += problems_in(path.name, text)
        stamped = STAMP.sub(rf"\1{current}", text)
        if stamped != text:
            if check:
                problems.append(f"{path.name}: outdated stamp, run python scripts/stamp_assets.py")
            else:
                path.write_text(stamped, encoding="utf-8")
    return problems


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    problems = update(FRONTEND, parser.parse_args().check)
    if problems:
        sys.exit("\n".join(problems))
    print(f"Asset stamp {stamp(FRONTEND)}")


if __name__ == "__main__":
    main()
