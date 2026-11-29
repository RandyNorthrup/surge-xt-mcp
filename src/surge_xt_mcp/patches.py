"""Filesystem discovery of Surge XT patch libraries.

Surge XT ships with roughly 3,000 factory patches. On Windows the factory
library lives under ``C:\\ProgramData\\Surge XT\\patches_factory`` with
third-party packs in ``patches_3rdparty`` and user patches in
``Documents\\Surge XT\\Patches``. macOS and Linux use the equivalent
application-support and documents locations. Extra roots can be added with
the ``SURGE_PATCH_DIRS`` environment variable (OS path-list separator).
"""

from __future__ import annotations

import io
import os
import re
import shutil
import sys
import xml.etree.ElementTree as ET
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path, PurePath, PurePosixPath, PureWindowsPath
from typing import TypeVar

_PathType = TypeVar("_PathType", bound=PurePath)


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
    pack: str = ""  # top-level folder of a nested library, usually the third-party author


def _linux_user_patches(home: Path) -> Path:
    config = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config") / "user-dirs.dirs"
    try:
        settings = config.read_text(encoding="utf8")
    except (OSError, UnicodeError):
        settings = ""
    match = re.search(r'^\s*XDG_DOCUMENTS_DIR\s*=\s*"([^"\n]+)"', settings, re.MULTILINE)
    if match:
        value = match[1]
        if value.startswith("$HOME/") or value == "$HOME":
            value = str(home) + value[5:]
        if Path(value).is_absolute():
            return Path(value) / "Surge XT" / "Patches"
    hidden = home / ".Surge XT"
    if hidden.is_dir() or not (home / "Documents").is_dir():
        return hidden / "Patches"
    return home / "Documents" / "Surge XT" / "Patches"


def default_patch_roots() -> list[PatchRoot]:
    roots: list[PatchRoot] = []
    home = Path.home()
    default_user = home / "Documents" / "Surge XT" / "Patches"
    if sys.platform == "win32":
        program_data = Path(os.environ.get("PROGRAMDATA", "C:\\ProgramData"))
        data = program_data / "Surge XT"
    elif sys.platform == "darwin":
        shared = Path("/Library/Application Support/Surge XT")
        local = home / "Library/Application Support/Surge XT"
        data = local if (local / "patches_factory").is_dir() else shared
    else:
        default_user = _linux_user_patches(home)
        xdg = Path(os.environ.get("XDG_DATA_HOME", home / ".local" / "share"))
        data_dirs = [
            xdg,
            *(
                Path(v)
                for v in os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":")
                if v
            ),
        ]
        candidates = [base / name for base in data_dirs for name in ("Surge XT", "surge-xt")]
        data = next(
            (candidate for candidate in candidates if (candidate / "patches_factory").is_dir()),
            xdg / "surge-xt",
        )
    data = Path(os.environ.get("SURGE_DATA_DIR") or data).expanduser().resolve()
    user_dir = Path(os.environ.get("SURGE_USER_PATCH_DIR") or default_user).expanduser().resolve()
    roots.extend(
        (
            PatchRoot(data / "patches_factory", "factory"),
            PatchRoot(data / "patches_3rdparty", "thirdparty"),
            PatchRoot(user_dir, "user"),
        )
    )
    extra = os.environ.get("SURGE_PATCH_DIRS", "").strip()
    if extra:
        for part in extra.split(os.pathsep):
            part = part.strip()
            if part:
                roots.append(PatchRoot(Path(part).expanduser().resolve(), "extra"))
    return roots


def user_patches_dir() -> Path | None:
    for root in default_patch_roots():
        if root.source == "user":
            return root.path
    return None


def fxp_path(path: _PathType) -> _PathType:
    """Normalize the optional FXP extension without removing dots in a patch name."""
    return path if path.suffix.lower() == ".fxp" else path.parent / (path.name + ".fxp")


def reported_patch(value: str, *, local: bool) -> PurePath:
    """Interpret OSC paths on the synth's platform, including local filesystem aliases."""
    if local:
        path = fxp_path(Path(value))
        if path.is_absolute():
            try:
                return path.resolve()
            except (OSError, RuntimeError):
                pass
        return path
    windows = PureWindowsPath(value)
    return fxp_path(windows if windows.drive or "\\" in value else PurePosixPath(value))


def matches_reported_patch(value: str, target: PurePath, *, local: bool) -> bool:
    """The synth can omit the final extension even when the filename ends in .fxp.fxp."""
    return reported_patch(value, local=local) == target or (
        target.stem.lower().endswith(".fxp")
        and reported_patch(value + ".fxp", local=local) == target
    )


def _patch_order(path: Path) -> tuple[list[tuple[int, int, bytes]], bytes]:
    """Surge's case-insensitive natural order, with a stable tie-break for equal names."""
    name = path.stem.encode("utf8", errors="surrogatepass")
    folded = re.sub(rb"\s(?=\s)", b"", name.lstrip().upper())
    parts = []
    for token in re.findall(rb"[0-9]+|.", folded, re.DOTALL):
        if token.isdigit():
            # Leading-zero runs sort lexically. Other digit runs sort by magnitude.
            parts.append((ord("0"), 0 if token.startswith(b"0") else len(token), token))
        else:
            parts.append((token[0], 0, b""))
    return parts, name


def category_step(current: Path, *, previous: bool) -> Path | None:
    """Find the adjacent installed patch in the sounding patch's directory."""
    if not current.is_absolute():
        return None
    try:
        current = fxp_path(current).resolve()
        if not any(
            current.is_relative_to(root.path)
            for root in default_patch_roots()
            if root.source != "extra"
        ):
            return None
        if not current.is_file():
            return None
        members = sorted(
            (p for p in current.parent.iterdir() if p.suffix.lower() == ".fxp" and p.is_file()),
            key=_patch_order,
        )
        index = members.index(current) + (-1 if previous else 1)
        return members[index % len(members)]
    except (OSError, ValueError):
        return None


def iter_patches(root: PatchRoot) -> Iterator[PatchInfo]:
    if not root.path.is_dir():
        return
    for folder, directories, files in os.walk(root.path):
        directories.sort()
        parent = Path(folder)
        category = "(root)" if parent == root.path else parent.name
        nested = parent.relative_to(root.path).parts
        pack = nested[0] if len(nested) > 1 else ""
        for filename in sorted(files):
            fxp = parent / filename
            if fxp.suffix.lower() == ".fxp":
                yield PatchInfo(
                    name=fxp.stem,
                    category=category,
                    source=root.source,
                    path=str(fxp),
                    load_path=str(fxp.with_suffix("")),
                    pack=pack,
                )


def scan_patches(
    category: str = "",
    search: str = "",
    source: str = "",
    limit: int = 100,
    offset: int = 0,
) -> list[PatchInfo]:
    """List patches with optional category/search/source filters.

    Search matches the patch name, its category and the pack (author) folder.
    """
    wanted_category = category.strip().lower()
    needle = search.strip().lower()
    wanted_source = source.strip().lower()
    results: list[PatchInfo] = []
    for root in default_patch_roots():
        if wanted_source and root.source != wanted_source:
            continue
        for info in iter_patches(root):
            if wanted_category and info.category.lower() != wanted_category:
                continue
            if needle and needle not in f"{info.name} {info.category} {info.pack}".lower():
                continue
            if offset > 0:
                offset -= 1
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
        for info in iter_patches(root):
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
        for info in iter_patches(root):
            if info.name.lower() == needle:
                return info
            if substring is None and needle in info.name.lower():
                substring = info
    return substring


def patch_path(name: str, user: bool) -> Path:
    """Resolve a patch name, retaining dotted names and containing user-relative paths."""
    clean = name.strip()
    if clean.lower().endswith(".fxp"):
        clean = clean[:-4]
    if not clean or Path(clean).name in {"", "..", "."} or "\x00" in clean:
        raise ValueError("Supply a patch file name.")
    path = Path(clean + ".fxp").expanduser()
    if user:
        root = user_patches_dir()
        if root is None:
            raise ValueError("Could not locate the Surge XT user patch directory.")
        root = root.resolve()
        path = (root / path).resolve()
        if not path.is_relative_to(root):
            raise ValueError("User patch paths must stay inside the user patch directory.")
    return path.resolve()


def saved_file_state(path: Path) -> tuple[int, int, int] | None:
    """Identify a complete Surge FXP (the payload length is big endian at byte 56)."""
    try:
        with path.open("rb") as stream:
            header = stream.read(60)
            stat = os.fstat(stream.fileno())
    except FileNotFoundError:
        return None
    if (
        len(header) != 60
        or header[:4] != b"CcnK"
        or header[8:12] != b"FPCh"
        or header[16:20] != b"cjs3"
        or stat.st_size <= 60
        or int.from_bytes(header[56:60], "big") != stat.st_size - 60
    ):
        return None
    return stat.st_mtime_ns, stat.st_size, stat.st_ino


def user_patch_argument(target: Path) -> str:
    """1.3.4 appends this string to its user root, so supply the separating slash."""
    root = user_patches_dir()
    if root is None:
        raise ValueError("Configure the shared Surge XT user patch directory.")
    relative = target.resolve().relative_to(root.resolve())
    return "/" + relative.with_suffix("").as_posix()


METADATA_FIELDS = ("name", "category", "author", "comment", "license")
_METADATA_XML_BYTES = 65536
_FXP_HEADER_BYTES = 60
_PATCH_HEADER_BYTES = 32


def read_metadata(patch: Path) -> dict[str, str]:
    """Read the name, category, author, comment and license embedded in an FXP file."""
    with patch.open("rb") as stream:
        stream.seek(_FXP_HEADER_BYTES)  # VST FXP chunk header
        header = stream.read(_PATCH_HEADER_BYTES)  # tag, XML length, six wavetable sizes
        if header[:4] != b"sub3" or len(header) != _PATCH_HEADER_BYTES:
            raise ValueError("Unrecognized patch metadata.")
        declared = int.from_bytes(header[4:8], "little")
        # A truncated download or an interrupted save still starts with a readable <meta>.
        present = os.fstat(stream.fileno()).st_size - _FXP_HEADER_BYTES - _PATCH_HEADER_BYTES
        if not 0 < declared <= present:
            raise ValueError("Incomplete patch file.")
        xml_prefix = stream.read(min(declared, _METADATA_XML_BYTES))
    # Surge XT writes plain XML. A declaration here could only serve to expand entities.
    if b"<!DOCTYPE" in xml_prefix or b"<!ENTITY" in xml_prefix:
        raise ValueError("Unrecognized patch metadata.")
    # Some older patches carry Latin-1 bytes such as "µ" in a document declared as UTF-8.
    # Surge XT reads them, so a strict failure is retried with those bytes transcoded.
    failure: ET.ParseError | None = None
    for candidate in (xml_prefix, xml_prefix.decode("latin-1").encode("utf8")):
        try:
            for _, entry in ET.iterparse(io.BytesIO(candidate), events=("start",)):
                if entry.tag == "meta":
                    return {key: (entry.get(key) or "").strip() for key in METADATA_FIELDS}
        except ET.ParseError as exc:
            failure = exc
            continue
        break
    if failure is not None:
        raise ValueError("Invalid patch metadata.") from failure
    raise ValueError("No readable patch metadata.")


def metadata_destination(snapshot: Path) -> tuple[Path, bool]:
    """Derive the user-library destination from a complete synth-produced FXP."""
    try:
        meta = read_metadata(snapshot)
    except ValueError as exc:
        raise ValueError(f"{exc} Supply an explicit save name.") from exc
    name = meta["name"]
    # Some VST3 hosts store the absolute imported FXP path as its display name.
    # Never pass path-like metadata to the native unnamed overwrite operation.
    leaf = PureWindowsPath(name)
    category = PureWindowsPath(meta["category"] or "Default")
    if (
        not name
        or name in (".", "..")
        or category.anchor
        or ".." in category.parts
        or ".." in leaf.parts
    ):
        raise ValueError("Patch metadata needs a safe, explicit save name.")
    native_name_safe = leaf.name == name and not name.lower().endswith(".fxp")
    if not native_name_safe:
        if leaf.suffix.lower() != ".fxp" or (
            leaf.name != name and not (leaf.is_absolute() or PurePosixPath(name).is_absolute())
        ):
            raise ValueError("Patch metadata needs a safe, explicit save name.")
        name = leaf.stem
    relative = Path(*category.parts) / (name + ".fxp")
    return patch_path(str(relative), True), native_name_safe


def publish_patch(staged: Path, target: Path, overwrite: bool) -> None:
    """Publish an already verified FXP, preserving an existing file on exclusive saves."""
    if overwrite:
        staged.replace(target)
        return
    try:
        target.hardlink_to(staged)
    except FileExistsError:
        raise
    except OSError:
        # Some removable and network filesystems do not support hard links.
        with staged.open("rb") as src, target.open("xb") as dest:
            owned = os.fstat(dest.fileno())
            try:
                shutil.copyfileobj(src, dest)
                dest.flush()
            except OSError:
                dest.close()
                if target.exists() and os.path.samestat(owned, target.stat()):
                    target.unlink()
                raise
