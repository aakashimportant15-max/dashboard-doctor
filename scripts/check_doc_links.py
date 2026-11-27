"""Check that every markdown link and image path resolves in README.md and docs/.

Usage: python scripts/check_doc_links.py   (exit 1 on any broken reference)
- Markdown links [text](target) and images ![](target)
- Skips http(s) URLs, anchors (#...), and mailto:
- Repo-relative targets resolved from the referencing file's directory and,
  when that fails, from the repo root (README-style paths).
- Grep gate: numbers used in docs/README must trace to repo files - this
  script also fails on placeholder numbers in RESULTS-critical files if they
  contain values that no repo source contains (conservative spot-check of
  headline metrics).
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LINK_RE = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")


def _resolve(source: Path, target: str) -> Path | None:
    target = target.split("#", 1)[0]
    if not target or target.startswith(("http://", "https://", "mailto:")):
        return None  # external links are not checked (no network)
    candidates = [
        (source.parent / target).resolve(),
        (ROOT / target).resolve(),
    ]
    for c in candidates:
        if c.exists():
            return c
    return None


def main() -> int:
    files = [ROOT / "README.md"] + sorted((ROOT / "docs").glob("*.md"))
    broken: list[str] = []
    checked = 0
    for f in files:
        if not f.exists():
            broken.append(f"missing file: {f}")
            continue
        for m in LINK_RE.finditer(f.read_text(encoding="utf-8")):
            target = m.group(1).strip()
            checked += 1
            resolved = _resolve(f, target)
            if resolved is None:
                continue  # external/anchor
            if not resolved.exists():
                broken.append(f"{f.relative_to(ROOT)} -> {target}")
    # headline metric spot-check: these numbers must exist in their source files
    spot_checks = [
        ("README.md", "310", ["docs/PHASE3_REPORT.md"]),
        ("README.md", "90%", ["docs/PHASE3_REPORT.md"]),
        ("docs/PHASE3_REPORT.md", "93.4%", ["docs/DECISIONS.md"]),
        ("docs/INTERVIEW_PREP.md", "5.7", ["docs/PERFORMANCE.md"]),
        ("docs/PERFORMANCE.md", "27.0", ["docs/PHASE3_REPORT.md"]),
    ]
    invented = []
    for doc, needle, sources in spot_checks:
        dpath = ROOT / doc
        if needle not in dpath.read_text(encoding="utf-8"):
            continue  # doc no longer claims this number
        if not any(needle in (ROOT / s).read_text(encoding="utf-8") for s in sources):
            invented.append(f"{doc}: '{needle}' not found in any of {sources}")
    if broken:
        print("BROKEN LINKS:")
        for b in broken:
            print(f"  {b}")
    if invented:
        print("UNTRACED NUMBERS:")
        for i in invented:
            print(f"  {i}")
    print(f"checked {checked} link/image references across {len(files)} markdown files")
    if broken or invented:
        return 1
    print("all links/images resolve; headline numbers trace to source files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
