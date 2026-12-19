"""Default personal-data location shared by local apps and report commands."""

import os
from pathlib import Path


def profiles_dir() -> Path:
    if override := os.environ.get("NESTEGG_PROFILES_DIR"):
        return Path(override).expanduser().resolve()
    checkout = Path(__file__).resolve().parents[2]
    root = checkout if (checkout / "pyproject.toml").is_file() else Path.home() / ".nestegg"
    return root / "profiles"
