"""Shared path checks for publication planning and rendering."""

from pathlib import Path
from unicodedata import normalize


def relative_path(value: str) -> Path:
    """Only allow nonempty relative paths, including configured trailing slashes."""
    if not isinstance(value, str) or not value.strip() or "\\" in value or "\0" in value:
        raise ValueError("Invalid relative output path")
    path = Path(value)
    if path.is_absolute() or not path.parts or any(
        part.startswith(".") or not part.strip() for part in path.parts
    ):
        raise ValueError("Unsafe relative output path")
    return path


def under(root: Path, relative: Path) -> Path:
    """Never follow a symlink in a managed directory or output path."""
    current = root
    for part in relative_path(str(relative)).parts:
        current /= part
        if current.is_symlink():
            raise ValueError("Symlink in managed path")
    return current


def route_key(path: Path) -> str:
    # The downstream publisher flattens *all* files, even assets and _index.md.
    path = Path(normalize("NFC", path.as_posix()).casefold())
    if path.is_relative_to("cs/problems"):
        path = Path("cs/problems") / path.name
    if path.name == "_index.md":
        path = path.parent
    elif path.suffix == ".md":
        path = path.with_suffix("")
    return path.as_posix()


def claim(owners: dict[str, str], path: Path, owner: str) -> None:
    route = route_key(path)
    if route in owners:
        raise ValueError(f"Conflicting {owners[route]} and {owner} owners at /{route}")
    owners[route] = owner
