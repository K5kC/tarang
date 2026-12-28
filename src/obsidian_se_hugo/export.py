"""Stage a complete hierarchical export before touching managed Koshika directories."""

import hashlib
import os
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

import frontmatter

from .private_sections import strip_private_sections
from .config import Config
from .file_util import copy_assets, create_file_name_to_path_dictionary, merge_folders, raise_walk_error
from .graph_util import grow_publish_list
from .hugo_util import copy_markdown_files_using_hugo_section
from .routes import relative_path, under


@dataclass(frozen=True)
class Layout:
    vault: Path
    site: Path
    manual: Path
    content: Path
    trees: tuple[Path, ...]


def checked_files(root: Path):
    """Reject symlinks rather than exporting or replacing their targets."""
    if not root.is_dir() or root.is_symlink():
        raise ValueError("Expected an ordinary source or managed directory")
    for base, dirs, files in os.walk(root, onerror=raise_walk_error):
        for name in dirs + files:
            if (Path(base) / name).is_symlink():
                raise ValueError("Symlink inside source or managed directory")
        for name in sorted(files):
            path = Path(base) / name
            if not path.is_file():
                raise ValueError("Unexpected special file in managed tree")
            yield path


def overlaps(a: Path, b: Path) -> bool:
    return a.is_relative_to(b) or b.is_relative_to(a)


def inspect_layout(config: Config) -> Layout:
    h = config.hugo
    vault = Path(config.obsidian.root_path).resolve(strict=True)
    site = Path(h.root_path).resolve(strict=True)
    if not vault.is_dir() or not site.is_dir() or overlaps(site, vault):
        raise ValueError("Vault and site must be separate directories")
    manual = under(site, relative_path(h.manual_content_dir))
    content = relative_path(h.content_dir)
    if overlaps(manual, under(site, content)) or not manual.is_dir():
        raise ValueError("Missing or overlapping manual content")
    if not h.posts_dir_list or not isinstance(h.posts_dir_list, list):
        raise ValueError("Expected managed posts directories")
    posts = {content / relative_path(name) for name in h.posts_dir_list}
    images = {relative_path(h.images_dir), relative_path(h.content_images_dir)}
    if any(overlaps(image, content) or overlaps(site / image, manual) for image in images):
        raise ValueError("Image and content trees must be separate")
    # A parent owns all its children. Image paths may be identical.
    trees = []
    for tree in sorted(posts | images):
        target = under(site, tree)
        if any(tree.is_relative_to(parent) for parent in trees):
            continue
        if target.exists():
            for _ in checked_files(target):
                pass
        trees.append(tree)
    return Layout(vault, site, manual, content, tuple(trees))


def build(config: Config, layout: Layout, stage: Path) -> tuple[int, int]:
    """Only the disposable tree is writable during discovery and rendering."""
    h = config.hugo
    files = create_file_name_to_path_dictionary(layout.vault)
    seeds = []
    fallbacks = {}
    for path in checked_files(layout.vault):
        if path.suffix != ".md":
            continue
        post = frontmatter.load(path)
        if post.get("published") is True:
            seeds.append(files[path.name])  # rejects ambiguous seed basenames
        else:
            alternate = post.get("alternate_link")
            if isinstance(alternate, str) and alternate.strip():
                fallbacks[path.stem] = alternate.strip()
    if not seeds:
        raise ValueError("Refusing an empty publication")
    notes, assets = grow_publish_list(sorted(seeds), files)
    if not notes:
        raise ValueError("Refusing an empty publication")

    for tree in layout.trees:
        (stage / tree).mkdir(parents=True)
    content = stage / layout.content
    for _ in checked_files(layout.manual):
        pass
    merge_folders(layout.manual, content)
    copy_markdown_files_using_hugo_section(
        notes, str(content), files, h.allowed_frontmatter_keys, fallbacks,
        slug_strip_prefixes=h.slug_strip_prefixes,
    )
    copy_assets(assets, stage / h.images_dir, stage / h.content_images_dir, files)
    for path in checked_files(stage):
        if path.suffix.lower() == ".md":
            strip_private_sections(path.read_text(encoding="utf-8"), path, staged=True)
        if not any(path.relative_to(stage).is_relative_to(tree) for tree in layout.trees):
            raise ValueError("Output outside configured managed directories")
    return len(notes), len(assets)


def install(layout: Layout, stage: Path) -> None:
    """Rename whole trees on one filesystem. Keep backups if rollback itself fails."""
    backup = Path(tempfile.mkdtemp(prefix=".tarang-backup-", dir=layout.site))
    saved, installed = [], []
    try:
        for tree in layout.trees:
            target = under(layout.site, tree)
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                (backup / tree).parent.mkdir(parents=True, exist_ok=True)
                target.rename(backup / tree)
                saved.append(tree)
            (stage / tree).rename(target)
            installed.append(tree)
    except BaseException:
        for tree in reversed(installed):
            (layout.site / tree).rename(stage / tree)
        for tree in reversed(saved):
            (backup / tree).rename(layout.site / tree)
        shutil.rmtree(backup)
        raise
    shutil.rmtree(backup)


def manifest(root: Path, layout: Layout) -> dict[Path, bytes]:
    result = {}
    for tree in layout.trees:
        if not (root / tree).exists():
            continue
        for file in checked_files(root / tree):
            digest = hashlib.sha256()
            with file.open("rb") as source:
                for chunk in iter(lambda: source.read(128 * 1024), b""):
                    digest.update(chunk)
            result[file.relative_to(root)] = digest.digest()
    return result


def show_diff(layout: Layout, stage: Path) -> None:
    print("Raw Tarang files before downstream problem flattening and PNG restoration:")
    before = manifest(layout.site, layout)
    after = manifest(stage, layout)
    for path in sorted(before.keys() | after.keys()):
        if before.get(path) != after.get(path):
            status = "A" if path not in before else "D" if path not in after else "M"
            print(status, path.as_posix())


def run(config: Config, command: str) -> None:
    layout = inspect_layout(config)
    if command == "doctor":
        print(f"Configuration OK. {len(layout.trees)} managed directories.")
        return
    if command not in ("validate", "diff", "export"):
        raise ValueError("Unknown command")
    write = command == "export"
    with tempfile.TemporaryDirectory(prefix=".tarang-", dir=layout.site if write else None) as tmp:
        stage = Path(tmp)
        notes, assets = build(config, layout, stage)
        if command == "diff":
            show_diff(layout, stage)
        if write:
            install(layout, stage)
        print(f"{command} OK. {notes} notes, {assets} assets.")
