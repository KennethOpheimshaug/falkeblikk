"""PostgreSQL connection settings loaded from ``database.ini`` at the repo root.

Kept free of first-party imports so it stays importable both as ``database.config``
and from scripts that only put ``database/`` on ``sys.path``.
"""

from __future__ import annotations

import os
from configparser import ConfigParser
from pathlib import Path


DEFAULT_SECTION = "postgresql"
DEFAULT_FILENAME = "database.ini"

# Mirrors Utils.paths.BASE_DIR without importing it.
REPO_ROOT = Path(os.getenv("FALKEBLIKK_BASE_DIR", Path(__file__).resolve().parent.parent)).resolve()


def load_config(filename: str | None = None, section: str = DEFAULT_SECTION) -> dict[str, str]:
    """Return the connection keywords for ``psycopg2.connect(**config)``.

    ``database`` is normalised to ``dbname`` so either spelling works in the ini file.
    """
    config_path = Path(filename) if filename else REPO_ROOT / DEFAULT_FILENAME
    if not config_path.is_absolute():
        config_path = (REPO_ROOT / config_path).resolve()

    parser = ConfigParser()
    if not parser.read(config_path, encoding="utf-8"):
        raise FileNotFoundError(f"Database config file not found: {config_path}")

    if not parser.has_section(section):
        raise KeyError(f"Section '{section}' not found in {config_path}")

    config = {key: value.strip() for key, value in parser.items(section)}
    if "database" in config and "dbname" not in config:
        config["dbname"] = config.pop("database")

    return config
