from pathlib import Path

import pytest

from terradelta.config import load_config
from terradelta.demo_data import write_demo


@pytest.fixture
def demo(tmp_path):
    """Make a real portable tree under tmp_path with config-relative input paths."""
    root = Path(__file__).resolve().parents[1]
    path = tmp_path/"configs/demo.toml"
    path.parent.mkdir()
    path.write_bytes((root/"configs/demo.toml").read_bytes())
    write_demo(tmp_path/"data/demo")
    return load_config(path)
