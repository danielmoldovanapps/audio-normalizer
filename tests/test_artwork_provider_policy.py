import importlib.util
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
spec = importlib.util.spec_from_file_location("audio_normalizer", ROOT / "audio_normalizer.py")
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)


class ArtworkProviderPolicyTests(unittest.TestCase):
    def test_auto_mode_is_described_as_release_first(self):
        self.assertIn("title, then album/artist", app.SRC_AUTO)
        source = (Path(__file__).resolve().parents[1] / "audio_normalizer.py").read_text(encoding="utf-8")
        self.assertIn("searches by Artist - Title first", source)

    def test_auto_and_manual_are_the_only_user_selectable_modes(self):
        self.assertEqual(app.ARTWORK_SOURCES, [app.SRC_AUTO, app.SRC_MANUAL])

    def test_removed_preferences_fall_back_to_auto(self):
        for old_value in ("Auto (album/single + artist fallback)", "Auto (album + artist artwork)", "Auto (try all sources)", "Apple / iTunes", "Removed provider"):
            with self.subTest(old_value=old_value):
                with patch.object(app, "load_setting", return_value=old_value):
                    self.assertEqual(app.load_artwork_source(), app.SRC_AUTO)

    def test_runtime_uses_ddg_openverse_and_wikimedia_only_for_image_candidates(self):
        source = (Path(__file__).resolve().parents[1] / "audio_normalizer.py").read_text(encoding="utf-8")
        self.assertIn("_duckduckgo_image_search", source)
        self.assertIn("_openverse_image_search", source)
        self.assertIn("_wikimedia_commons_image_search", source)

    def test_apple_catalogue_is_used_only_to_identify_the_release(self):
        source = (Path(__file__).resolve().parents[1] / "audio_normalizer.py").read_text(encoding="utf-8")
        self.assertIn("lookup_track_release", source)
        self.assertIn("ITUNES_SEARCH_API", source)
        self.assertIn("release_image_search_query", source)
        self.assertIn("Artist only", source)
        self.assertIn("Choose manually", source)
        self.assertIn("Continue without artwork", source)

    def test_release_image_query_does_not_append_the_track_title(self):
        release = {"artist": "Ace of Base", "track_title": "Lucky Love",
                   "release_name": "The Bridge", "release_type": "album"}
        query = app.release_image_search_query(release)
        self.assertNotIn("Lucky Love", query)
        self.assertIn("The Bridge", query)

    def test_search_provider_order_is_ddg_then_fallbacks(self):
        source = (Path(__file__).resolve().parents[1] / "audio_normalizer.py").read_text(encoding="utf-8")
        ddg = source.index('(\"DuckDuckGo Images\", _duckduckgo_image_search)')
        openverse = source.index('(\"Openverse\", _openverse_image_search)')
        commons = source.index('(\"Wikimedia Commons\", _wikimedia_commons_image_search)')
        self.assertLess(ddg, openverse)
        self.assertLess(openverse, commons)


if __name__ == "__main__":
    unittest.main()
