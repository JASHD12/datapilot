"""Check Markdown links offline: no unresolved placeholders, no relative links to missing files.

Scans the Markdown files git tracks. External links are checked only for
placeholders (no network calls). docs/archive/ is history and is skipped.

  python scripts/check_links.py
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
SKIP = ("docs/archive/",)
# Files that are shipped somewhere else: links resolve against that place, and some
# targets exist only after packaging. space/README.md becomes the Space's root README.
SHIPPED = {"space/README.md": ("", {"release-manifest.json"})}
# Inline links and images: [text](target "title"). Reference definitions: [id]: target.
INLINE = re.compile(r"!?\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
REFERENCE = re.compile(r"^\s*\[[^\]]+\]:\s*<?(\S+?)>?\s*$", re.MULTILINE)
PLACEHOLDER = re.compile(r"\{[^{}]*\}|%7B|%7D", re.IGNORECASE)
FENCE = re.compile(r"^(```|~~~).*?^\1", re.MULTILINE | re.DOTALL)


def markdown_files(root: Path) -> list[Path]:
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--", "*.md"], cwd=root, capture_output=True, check=True
    ).stdout.decode()
    return [root / name for name in listed.split("\0") if name and not name.startswith(SKIP)]


def targets(text: str) -> list[tuple[int, str]]:
    """Link targets with their line numbers, ignoring fenced code blocks."""
    text = FENCE.sub(lambda m: "\n" * m.group(0).count("\n"), text)
    found = []
    for pattern in (INLINE, REFERENCE):
        for match in pattern.finditer(text):
            found.append((text.count("\n", 0, match.start()) + 1, match.group(1)))
    return sorted(found)


def problems(path: Path, root: Path) -> list[str]:
    out = []
    rel = path.relative_to(root)
    base, generated = SHIPPED.get(rel.as_posix(), (None, set()))
    for line, target in targets(path.read_text(encoding="utf-8")):
        if PLACEHOLDER.search(target):
            out.append(f"{rel}:{line}: unresolved placeholder in link {target}")
            continue
        if re.match(r"^[a-z][a-z0-9+.-]*:", target, re.IGNORECASE) or target.startswith(("#", "//")):
            continue
        local = unquote(target.split("#", 1)[0].split("?", 1)[0])
        if not local:
            continue
        if local in generated:
            continue
        if local.startswith("/"):
            resolved = root / local.lstrip("/")
        else:
            resolved = (root / base / local) if base is not None else (path.parent / local)
        if not resolved.exists():
            out.append(f"{rel}:{line}: link to missing file {target}")
    return out


def main() -> int:
    found = [issue for path in markdown_files(ROOT) for issue in problems(path, ROOT)]
    for issue in found:
        print(issue)
    print(f"{len(found)} link problem(s)" if found else "Markdown links resolve.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
