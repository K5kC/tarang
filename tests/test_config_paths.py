from pathlib import Path

import pytest
import yaml

from obsidian_se_hugo.config import load_config


def test_publishing_layout(tmp_path, monkeypatch):
    config = tmp_path / "k5kc/tarang/conf/hconfig.yaml"
    config.parent.mkdir(parents=True)
    config.write_bytes((Path(__file__).resolve().parents[1] / "conf/hconfig.yaml").read_bytes())
    link = tmp_path / "legacy"
    link.symlink_to(config.parent.parent, target_is_directory=True)
    monkeypatch.chdir(tmp_path)
    paths = load_config("legacy/conf/hconfig.yaml")
    assert Path(paths.obsidian.root_path) == tmp_path / "k2/apnotes2-ob/r"
    assert Path(paths.hugo.root_path) == tmp_path / "k5kc/koshika"

    data = yaml.safe_load(config.read_text())
    data["hugo"]["root_path"] = str(tmp_path / "custom")
    config.write_text(yaml.safe_dump(data))
    assert load_config(str(config)).hugo.root_path == str(tmp_path / "custom")
    data["hugo"]["root_path"] = ""
    config.write_text(yaml.safe_dump(data))
    with pytest.raises(ValueError, match="hugo.root_path"):
        load_config(str(config))
