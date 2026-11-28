"""Filesystem discovery of Surge XT patch libraries.

Surge XT ships with roughly 3,000 factory patches. On Windows the factory
library lives under ``C:\\ProgramData\\Surge XT\\patches_factory`` with
third-party packs in ``patches_3rdparty`` and user patches in
``Documents\\Surge XT\\Patches``. macOS and Linux use the equivalent
application-support and documents locations. Extra roots can be added with
the ``SURGE_PATCH_DIRS`` environment variable (OS path-list separator).
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class PatchRoot:
    path: Path
    source: str  # "factory", "thirdparty", "user", or "extra"


@dataclass(frozen=True)
class PatchInfo:
    name: str
    category: str
    source: str
    path: str  # full path including .fxp
    load_path: str  # path without .fxp, as Surge XT OSC expects


def default_patch_roots() -> list[PatchRoot]:
    roots: list[PatchRoot] = []
    home = Path.home()
    if sys.platform == "win32":
        program_data = Path(os.environ.get("PROGRAMDATA", "C:\\ProgramData"))
        data = program_data / "Surge XT"
        roots.append(PatchRoot(data / "patches_factory", "factory"))
        roots.append(PatchRoot(data / "patches_3rdparty", "thirdparty"))
        roots.append(PatchRoot(home / "Documents" / "Surge XT" / "Patches", "user"))
    elif sys.platform == "darwin":
        roots.append(
            PatchRoot(Path("/Library/Application Support/Surge XT/patches_factory"), "factory")
        )
        roots.append(
            PatchRoot(Path("/Library/Application Support/Surge XT/patches_3rdparty"), "thirdparty")
        )
        roots.append(PatchRoot(home / "Documents" / "Surge XT" / "Patches", "user"))
    else:
        xdg = Path(os.environ.get("XDG_DATA_HOME", home / ".local" / "share"))
        roots.append(PatchRoot(xdg / "surge-xt" / "patches_factory", "factory"))
        roots.append(PatchRoot(xdg / "surge-xt" / "patches_3rdparty", "thirdparty"))
        roots.append(PatchRoot(home / "Documents" / "Surge XT" / "Patches", "user"))
    extra = os.environ.get("SURGE_PATCH_DIRS", "").strip()
    if extra:
        for part in extra.split(os.pathsep):
            part = part.strip()
            if part:
                roots.append(PatchRoot(Path(part), "extra"))
    return roots


def user_patches_dir() -> Path | None:
    for root in default_patch_roots():
        if root.source == "user":
            return root.path
    return None


def _scan_root(root: PatchRoot) -> list[PatchInfo]:
    if not root.path.is_dir():
        return []
    found: list[PatchInfo] = []
    for fxp in sorted(root.path.rglob("*.fxp")):
        try:
            relative = fxp.relative_to(root.path)
        except ValueError:
            continue
        category = relative.parent.name if len(relative.parts) > 1 else "(root)"
        found.append(
            PatchInfo(
                name=fxp.stem,
                category=category,
                source=root.source,
                path=str(fxp),
                load_path=str(fxp.with_suffix("")),
            )
        )
    return found


def scan_patches(
    category: str = "",
    search: str = "",
    source: str = "",
    limit: int = 100,
) -> list[PatchInfo]:
    """List patches with optional category/search/source filters."""
    wanted_category = category.strip().lower()
    needle = search.strip().lower()
    wanted_source = source.strip().lower()
    results: list[PatchInfo] = []
    for root in default_patch_roots():
        if wanted_source and root.source != wanted_source:
            continue
        for info in _scan_root(root):
            if wanted_category and info.category.lower() != wanted_category:
                continue
            if needle and needle not in f"{info.name} {info.category}".lower():
                continue
            results.append(info)
            if len(results) >= max(1, limit):
                return results
    return results


def list_categories(source: str = "") -> list[dict[str, object]]:
    wanted_source = source.strip().lower()
    counts: dict[tuple[str, str], int] = {}
    for root in default_patch_roots():
        if wanted_source and root.source != wanted_source:
            continue
        for info in _scan_root(root):
            key = (info.category, info.source)
            counts[key] = counts.get(key, 0) + 1
    return [
        {"category": category, "source": src, "count": count}
        for (category, src), count in sorted(counts.items())
    ]


def find_patch(name: str) -> PatchInfo | None:
    """Find a patch by exact name, then substring match (case-insensitive)."""
    needle = name.strip().lower()
    if not needle:
        return None
    substring: PatchInfo | None = None
    for root in default_patch_roots():
        for info in _scan_root(root):
            if info.name.lower() == needle:
                return info
            if substring is None and needle in info.name.lower():
                substring = info
    return substring
