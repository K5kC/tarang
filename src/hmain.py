"""Hierarchical export. No-argument invocation is retained for the Prabha publisher."""

import argparse
import sys
from pathlib import Path

from obsidian_se_hugo.config import load_config
from obsidian_se_hugo.export import run


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", nargs="?", default="export",
                        choices=("doctor", "validate", "diff", "export"))
    parser.add_argument("--config", default=Path(__file__).resolve().parents[1] / "conf/hconfig.yaml")
    args = parser.parse_args(argv)
    try:
        run(load_config(args.config), args.command)
    except (ValueError, OSError) as exc:
        print(f"Tarang stopped: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
