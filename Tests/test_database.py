from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from Tests import REPO_ROOT
from database.config import load_config


class LoadConfigTests(unittest.TestCase):
    def test_load_config_normalizes_database_to_dbname(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "database.ini"
            config_path.write_text(
                "[postgresql]\n"
                "host=localhost\n"
                "database=geosint\n"
                "user=tester\n"
                "password=secret\n"
                "port=5432\n",
                encoding="utf-8",
            )

            config = load_config(str(config_path))

        self.assertEqual(config["dbname"], "geosint")
        self.assertNotIn("database", config)
        self.assertEqual(config["host"], "localhost")
        self.assertEqual(config["user"], "tester")

    def test_load_config_raises_for_missing_file(self) -> None:
        missing_path = REPO_ROOT / "Tests" / "missing-database.ini"

        with self.assertRaises(FileNotFoundError):
            load_config(str(missing_path))

    def test_load_config_raises_for_missing_section(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "database.ini"
            config_path.write_text("[other]\nhost=localhost\n", encoding="utf-8")

            with self.assertRaises(KeyError):
                load_config(str(config_path))


class DatabaseConnectionTests(unittest.TestCase):
    def test_repo_database_config_connects(self) -> None:
        try:
            import psycopg2
        except ImportError as error:  # pragma: no cover - dependency-driven skip
            self.skipTest(f"psycopg2 is not available: {error}")

        config_path = REPO_ROOT / "database.ini"
        if not config_path.exists():
            self.skipTest("database.ini is not present in the repository root")

        config = load_config(str(config_path))
        config.setdefault("connect_timeout", "3")

        with psycopg2.connect(**config) as conn:
            with conn.cursor() as cursor:
                cursor.execute("SELECT 1")
                self.assertEqual(cursor.fetchone(), (1,))
