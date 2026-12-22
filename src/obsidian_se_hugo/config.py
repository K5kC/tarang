from dataclasses import dataclass, field
import logging
from pathlib import Path

@dataclass
class ObsidianConfig:
    root_path: str


@dataclass
class HugoConfig:
    root_path: str
    posts_dir: str
    posts_dir_list: list[str]
    images_dir: str
    allowed_frontmatter_keys: set[str]
    manual_content_dir: str
    content_dir: str
    content_images_dir: str
    # Map of hugo_section_path -> prefix to strip from slugs, e.g. {"cs/pl/java": "java-"}
    slug_strip_prefixes: dict = field(default_factory=dict)

    def __post_init__(self):
        # Convert list to set if it's not already a set
        if isinstance(self.allowed_frontmatter_keys, list):
            self.allowed_frontmatter_keys = set(self.allowed_frontmatter_keys)


@dataclass
class Config:
    """Configuration object for the application."""

    obsidian: ObsidianConfig
    hugo: HugoConfig


def load_config(config_file_path: str, logger: logging.Logger = logging.getLogger(__name__)) -> Config:
    """Loads configuration from a YAML file.

    Args:
        config_file_path (str): Path to the YAML configuration file.

    Returns:
        Config: A Config object containing the loaded configuration.
    """

    import yaml

    with open(config_file_path, "r") as config_file:
        config_data = yaml.safe_load(config_file)
    # Resolve relative roots against the config, even when launched via a symlink.
    base = Path(config_file_path).resolve().parent
    for key in ("obsidian", "hugo"):
        root = config_data[key]["root_path"]
        if not isinstance(root, str) or not root.strip():
            raise ValueError(f"Missing {key}.root_path")
        config_data[key]["root_path"] = str((base / Path(root).expanduser()).resolve())

    obsidian_config = ObsidianConfig(**config_data["obsidian"])
    hugo_config = HugoConfig(**config_data["hugo"])
    logger.debug(f"Loaded configuration successfully: {config_data}")
    return Config(obsidian=obsidian_config, hugo=hugo_config)
