import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app_paths import app_config_dir, app_cache_dir


class AppPathsMigrationTests(unittest.TestCase):
    def test_config_settings_are_migrated_from_legacy_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            legacy = base / "lufs-normalizer"
            legacy.mkdir()
            expected = {"artwork_source": "Manual only", "keep": True}
            (legacy / "settings.json").write_text(json.dumps(expected))
            with patch.dict(os.environ, {"XDG_CONFIG_HOME": tmp}, clear=False):
                current = app_config_dir()
            self.assertEqual(current.name, "audio-normalizer")
            self.assertEqual(json.loads((current / "settings.json").read_text()), expected)

    def test_new_config_file_is_not_overwritten_by_legacy_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            legacy = base / "lufs-normalizer"
            current = base / "audio-normalizer"
            legacy.mkdir()
            current.mkdir()
            (legacy / "settings.json").write_text('{"old": true}')
            (current / "settings.json").write_text('{"new": true}')
            with patch.dict(os.environ, {"XDG_CONFIG_HOME": tmp}, clear=False):
                app_config_dir()
            self.assertEqual(json.loads((current / "settings.json").read_text()), {"new": True})

    def test_artwork_cache_is_migrated(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            legacy_cache = base / "lufs-normalizer" / "artist-artwork"
            legacy_cache.mkdir(parents=True)
            (legacy_cache / "cover.jpg").write_bytes(b"cover")
            with patch.dict(os.environ, {"XDG_CACHE_HOME": tmp}, clear=False):
                current = app_cache_dir()
            self.assertEqual((current / "artist-artwork" / "cover.jpg").read_bytes(), b"cover")


if __name__ == "__main__":
    unittest.main()
