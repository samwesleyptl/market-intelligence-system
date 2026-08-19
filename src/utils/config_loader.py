"""Configuration loader."""

from pathlib import Path
from typing import Any, Dict

import yaml


def load_config(path: str = "config/settings.yaml") -> Dict[str, Any]:
    config_path = Path(path)
    if not config_path.exists():
        raise FileNotFoundError(f"Config not found: {config_path}")
    with open(config_path, encoding="utf-8") as f:
        return yaml.safe_load(f)
