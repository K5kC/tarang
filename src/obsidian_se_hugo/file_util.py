from unicodedata import normalize
import os
import shutil
import sys
import logging
import subprocess
from pathlib import Path
from obsidian_se_hugo.hugo_util import slugify_filename
from obsidian_se_hugo.markdown_util import read_json_from_markdown

EXCALIDRAW_SUBDIR = "excalidraw"
REGULAR_IMAGES_SUBDIR = "regular"


def get_dir_path(directory_path: str):
    return Path(directory_path)


def get_dir_path_or_exit(
    pathStr: str, logger: logging.Logger = logging.getLogger(__name__)
):
    path = Path(pathStr)

    if not os.path.isdir(path):
        logger.info("Folder {pathStr} does not exist. Aborting!")
        sys.exit(1)

    return path


def delete_and_recreate_directory(
    directory: str, logger: logging.Logger = logging.getLogger(__name__)
):
    logger.info(f"Cleaning the folder: {directory}")
    post_destination = Path(directory)
    delete_target(post_destination, logger)
    create_directory_if_not_exists(post_destination, logger=logger)


def delete_target(
    destination_dir: str, logger: logging.Logger = logging.getLogger(__name__)
):
    logger.debug(f"Deleting folder: {destination_dir}")
    destination = Path(destination_dir)
    if os.path.isdir(destination):
        shutil.rmtree(destination)
    else:
        logger.warning("DESTINATION folder %s does not exist.", str(destination_dir))


def delete_file(file_path):
    os.remove(file_path)


def read_text_file(file_path: str) -> str:
    with open(file_path, "r") as f:
        markdown_text = f.read()
    return markdown_text


class FileIndex(dict[str, str]):
    """Ignore unused private duplicates, but never guess which file to publish."""

    def __init__(self):
        super().__init__()
        self.ambiguous = set()

    def __getitem__(self, key):
        if key in self.ambiguous:
            raise ValueError(f"Ambiguous vault basename: {key}")
        path = super().__getitem__(key)
        if Path(path).is_symlink():
            raise ValueError("Symlink in vault source")
        return path

    def get(self, key, default=None):
        return self[key] if key in self else default


def raise_walk_error(error):
    raise error


def create_file_name_to_path_dictionary(directory: str) -> FileIndex:
    files_by_name = FileIndex()
    seen = {}
    for root, _, files in os.walk(directory, onerror=raise_walk_error):
        for file in files:
            key = normalize("NFC", file).casefold()
            if key in seen:
                files_by_name.ambiguous.update((seen[key], file))
            seen[key] = file
            files_by_name[file] = os.path.join(root, file)
    return files_by_name


KNOWN_ASSET_EXTENSIONS = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".excalidraw")


def has_extension(file_name):
    """Checks if a string ends with a known asset file extension.

    Only matches a fixed set of asset extensions (images, excalidraw) rather
    than treating any dot as an extension separator via os.path.splitext,
    since wiki-link targets that start with a digit-dot prefix (e.g.
    "6.Some Note Title") would otherwise be misdetected as having an
    extension and get treated as an image asset instead of a page link.

    Args:
        file_name: The string to check for an extension.

    Returns:
        True if the string ends with a known asset extension, False otherwise.
    """
    return file_name.lower().endswith(KNOWN_ASSET_EXTENSIONS)


def create_directory_if_not_exists(dir_path: str, logger: logging.Logger = logging.getLogger(__name__)):
    logger.debug(f"Checking if directory exists: {dir_path}")
    if not os.path.exists(dir_path):
        os.makedirs(dir_path)
        logger.info(f"Created directory: {dir_path}")


def copy_assets(
    asset_file_names: list[str],
    images_destination_dir: str,
    content_images_destination_dir: str,
    file_name_to_path_dict: dict[str, str],
):
    # Create subdirectories for different asset types
    excalidraw_dir = os.path.join(images_destination_dir, EXCALIDRAW_SUBDIR)
    regular_images_dir = os.path.join(images_destination_dir, REGULAR_IMAGES_SUBDIR)

    # Ensure that the destination directory exists
    os.makedirs(excalidraw_dir, exist_ok=True)
    os.makedirs(regular_images_dir, exist_ok=True)
    os.makedirs(content_images_destination_dir, exist_ok=True)

    targets = {}
    for asset_filename in sorted(asset_file_names):
        drawing = asset_filename.lower().endswith(".excalidraw")
        name = asset_filename + ".md" if drawing else asset_filename
        source = file_name_to_path_dict.get(name)
        if not source:
            raise ValueError(f"Missing asset: {name}")
        folder = excalidraw_dir if drawing else regular_images_dir
        target = Path(folder) / slugify_filename(os.path.basename(name))
        if target in targets or target.exists() or target.is_symlink():
            raise ValueError(f"Conflicting asset output: {target.name}")
        targets[target] = source
    for target, source in targets.items():
        shutil.copy(source, target)


def save_to_excalidraw_file(json_content, excalidraw_path):
    with open(excalidraw_path, "w", encoding="utf8") as file:
        file.write(json_content)


def convert_excalidraw_to_svg(excalidraw_path):
    # Placeholder for your actual conversion command
    command = ["excalidraw_export", excalidraw_path]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        logging.error(f"Error: {result.stderr}")
        return False
    return True


def process_excalidraw_file_using_external_process(
    asset_filename: str,
    base_filename: str,
    images_destination_dir: str,
    file_name_to_path_dict: dict[str, str],
) -> bool:
    actual_asset_filename = asset_filename + ".md"
    source_path = file_name_to_path_dict[actual_asset_filename]
    svg_filename = os.path.splitext(base_filename)[0] + ".svg"
    slugified_svg_filename = slugify_filename(svg_filename)
    destination_path = os.path.join(images_destination_dir, slugified_svg_filename)
    result = extract_json_and_export_excalidraw_to_svg(source_path, destination_path)
    if not result:

        return False
    return True


def extract_json_and_export_excalidraw_to_svg(markdown_path, svg_path) -> bool:
    json_content = read_json_from_markdown(markdown_path)
    if json_content is not None:
        # create temp excalidraw file at same location where svg will be generated
        excalidraw_path = os.path.splitext(svg_path)[0] + ".excalidraw"
        save_to_excalidraw_file(json_content, excalidraw_path)
        if convert_excalidraw_to_svg(excalidraw_path):
            delete_file(excalidraw_path)
            return True
        else:
            return False
    else:
        logging.warning("No valid JSON content found in markdown file.")
        return False


def merge_folders(source_dir, dest_dir):
    """
    Merges files from source directory to destination directory,
    preserving folder structure and skipping existing files.

    Args:
      source_dir: Path to the source directory (manual-content).
      dest_dir: Path to the destination directory (content).
    """
    for root, dirs, files in os.walk(source_dir, onerror=raise_walk_error):
        # Construct relative path within destination directory
        relative_path = os.path.relpath(root, source_dir)
        dest_path = os.path.join(dest_dir, relative_path)

        # Create destination directory if it doesn't exist
        if not os.path.exists(dest_path):
            os.makedirs(dest_path)

        for filename in files:
            if filename == ".DS_Store":
                continue
            source_file = os.path.join(root, filename)
            dest_file = os.path.join(dest_path, filename)

            # Skip existing files in destination
            if os.path.exists(dest_file):
                raise FileExistsError(
                    f"Destination File '{source_file}' already exists"
                )

            # Copy the file
            shutil.copy2(source_file, dest_file)
            logging.info(f"Copied: {source_file} to {dest_file}")
