import importlib.util
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
spec = importlib.util.spec_from_file_location("audio_normalizer", ROOT / "audio_normalizer.py")
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)


class ArtistImageSearchTests(unittest.TestCase):
    def test_artist_query_contains_only_artist_name(self):
        query = app.artist_image_search_query("Adi de la Vâlcea")
        self.assertEqual(query, '"Adi de la Vâlcea"')
        self.assertNotIn("album", query.casefold())
        self.assertNotIn("song", query.casefold())

    def test_duckduckgo_is_first_then_openverse_and_commons_fill_to_six(self):
        ddg = [{"image_url": f"https://img.example/{i}.jpg", "source": "DuckDuckGo Images"} for i in range(1, 3)]
        openverse = [{"image_url": f"https://img.example/{i}.jpg", "source": "Openverse"} for i in range(2, 6)]
        commons = [{"image_url": "https://img.example/6.jpg", "source": "Wikimedia Commons"}]
        with patch.object(app, "_duckduckgo_image_search", return_value=ddg) as ddg_mock, \
             patch.object(app, "_openverse_image_search", return_value=openverse) as openverse_mock, \
             patch.object(app, "_wikimedia_commons_image_search", return_value=commons) as commons_mock:
            results = app.search_online_image_candidates(app.artist_image_search_query("Queen"))
        self.assertEqual(len(results), 6)
        self.assertEqual(results[0]["source"], "DuckDuckGo Images")
        self.assertEqual(ddg_mock.call_count, 1)
        self.assertEqual(openverse_mock.call_count, 1)
        self.assertEqual(commons_mock.call_count, 1)

    def test_duckduckgo_alone_can_fill_six_and_other_providers_are_skipped(self):
        ddg = [{"image_url": f"https://img.example/{i}.jpg"} for i in range(6)]
        with patch.object(app, "_duckduckgo_image_search", return_value=ddg), \
             patch.object(app, "_openverse_image_search") as openverse, \
             patch.object(app, "_wikimedia_commons_image_search") as commons:
            results = app.search_online_image_candidates(app.artist_image_search_query("Queen"))
        self.assertEqual(len(results), 6)
        openverse.assert_not_called()
        commons.assert_not_called()

    def test_search_deduplicates_between_providers(self):
        ddg = [{"image_url": "https://img.example/1.jpg"}]
        openverse = [{"image_url": "https://img.example/1.jpg"},
                     {"image_url": "https://img.example/2.jpg"}]
        commons = [{"image_url": f"https://img.example/{i}.jpg"} for i in range(3, 8)]
        with patch.object(app, "_duckduckgo_image_search", return_value=ddg), \
             patch.object(app, "_openverse_image_search", return_value=openverse), \
             patch.object(app, "_wikimedia_commons_image_search", return_value=commons):
            results = app.search_online_image_candidates("Queen")
        self.assertEqual(len(results), 6)
        self.assertEqual(len({item["image_url"] for item in results}), 6)

    def test_release_image_query_uses_album_name_not_track_title(self):
        release = {
            "artist": "Ace of Base",
            "track_title": "Lucky Love",
            "release_name": "The Bridge",
            "release_type": "album",
        }
        query = app.release_image_search_query(release)
        self.assertIn('"Ace of Base"', query)
        self.assertIn('"The Bridge"', query)
        self.assertIn("album cover art", query)
        self.assertNotIn("Lucky Love", query)

    def test_single_release_query_uses_single_name_and_type(self):
        release = {
            "artist": "Ace of Base",
            "track_title": "Lucky Love",
            "release_name": "Lucky Love",
            "release_type": "single",
        }
        query = app.release_image_search_query(release)
        self.assertIn('"Ace of Base"', query)
        self.assertIn('"Lucky Love"', query)
        self.assertIn("single cover art", query)

    def test_lookup_identifies_exact_track_album(self):
        result = {
            "resultCount": 1,
            "results": [{
                "wrapperType": "track", "kind": "song",
                "artistName": "Ace of Base", "trackName": "Lucky Love",
                "collectionName": "The Bridge", "collectionType": "Album",
                "collectionId": 123, "trackId": 456, "trackCount": 12,
            }],
        }
        with patch.object(app, "TRACK_LOOKUP_COUNTRIES", ("US",)), \
             patch.object(app, "http_get_json_retry", return_value=result):
            app._track_release_cache.clear()
            release = app.lookup_track_release("Ace of Base", "Lucky Love")
        self.assertEqual(release["release_name"], "The Bridge")
        self.assertEqual(release["release_type"], "album")

    def test_lookup_prefers_matching_single_when_track_is_on_album_and_single(self):
        result = {
            "results": [
                {
                    "wrapperType": "track", "kind": "song",
                    "artistName": "Ace of Base", "trackName": "Lucky Love",
                    "collectionName": "The Bridge", "collectionType": "Album",
                    "collectionId": 123, "trackId": 456, "trackCount": 12,
                },
                {
                    "wrapperType": "track", "kind": "song",
                    "artistName": "Ace of Base", "trackName": "Lucky Love",
                    "collectionName": "Lucky Love - Single", "collectionType": "Single",
                    "collectionId": 789, "trackId": 456, "trackCount": 1,
                },
            ],
        }
        with patch.object(app, "TRACK_LOOKUP_COUNTRIES", ("US",)), \
             patch.object(app, "http_get_json_retry", return_value=result):
            app._track_release_cache.clear()
            release = app.lookup_track_release("Ace of Base", "Lucky Love")
        self.assertEqual(release["release_name"], "Lucky Love")
        self.assertEqual(release["release_type"], "single")

    def test_single_is_detected_from_collection_name_when_type_is_missing(self):
        item = {
            "collectionName": "Lucky Love - Single",
            "trackCount": 1,
        }
        self.assertEqual(app._catalog_release_type(item, "Lucky Love"), "single")

    def test_lookup_rejects_wrong_artist_or_wrong_track(self):
        result = {
            "results": [
                {"wrapperType": "track", "kind": "song", "artistName": "Ace of Bass",
                 "trackName": "Lucky Love", "collectionName": "Wrong artist album"},
                {"wrapperType": "track", "kind": "song", "artistName": "Ace of Base",
                 "trackName": "Lucky Day", "collectionName": "Wrong track album"},
            ],
        }
        with patch.object(app, "TRACK_LOOKUP_COUNTRIES", ("US",)), \
             patch.object(app, "http_get_json_retry", return_value=result):
            app._track_release_cache.clear()
            release = app.lookup_track_release("Ace of Base", "Lucky Love")
        self.assertIsNone(release)

    def test_first_query_is_the_full_artist_and_title(self):
        self.assertEqual(app.title_image_search_query("Queen", "Radio Ga Ga"), "Queen - Radio Ga Ga")

    def test_album_search_prefers_the_own_album_over_single_and_compilation(self):
        base = {"wrapperType": "track", "kind": "song", "artistName": "Ace of Base",
                "trackName": "Lucky Love"}
        result = {"results": [
            {**base, "collectionName": "Lucky Love - Single", "collectionType": "Single",
             "collectionId": 1, "trackCount": 1},
            {**base, "collectionName": "Big Hits", "collectionArtistName": "Various Artists",
             "collectionId": 2, "trackCount": 40},
            {**base, "collectionName": "The Bridge", "collectionId": 3, "trackCount": 12},
        ]}
        with patch.object(app, "TRACK_LOOKUP_COUNTRIES", ("US",)), \
             patch.object(app, "http_get_json_retry", return_value=result):
            app._track_release_cache.clear()
            single = app.lookup_track_release("Ace of Base", "Lucky Love")
            album = app.lookup_track_release("Ace of Base", "Lucky Love", prefer="album")
        self.assertEqual(single["release_type"], "single")
        self.assertEqual(album["release_name"], "The Bridge")

    def test_musicbrainz_finds_the_album_when_apple_does_not(self):
        def release(title, date, **group):
            return {"title": title, "date": date, "status": "Official",
                    "release-group": {"primary-type": "Album", **group}}
        data = {"recordings": [{
            "title": "Lucky Love", "artist-credit": [{"name": "Ace of Base"}],
            "releases": [release("Big Hits", "1990", **{"secondary-types": ["Compilation"]}),
                         release("The Bridge (reissue)", "2001"),
                         release("The Bridge", "1995-11-01")],
        }]}
        with patch.object(app, "lookup_track_release", return_value=None), \
             patch.object(app, "http_get_json_retry", return_value=data):
            found = app.lookup_track_album("Ace of Base", "Lucky Love (Official Video)")
        self.assertEqual(found["release_name"], "The Bridge")

    def test_only_https_public_urls_are_accepted(self):
        self.assertEqual(app._safe_image_url("http://example.com/image.jpg"), "")
        self.assertEqual(app._safe_image_url("https://example.com/image.jpg"), "https://example.com/image.jpg")
        self.assertEqual(app._safe_image_url("https://localhost/image.jpg"), "")

    def test_candidate_download_falls_back_to_thumbnail(self):
        candidate = {
            "image_url": "https://blocked.example/full.jpg",
            "thumbnail_url": "https://cdn.example/thumb.jpg",
        }
        with patch.object(app, "download_search_image", side_effect=[None, b"\xff\xd8\xff" + b"x" * 1200]) as download:
            data, source_field = app.download_candidate_image(candidate, "ffmpeg")
        self.assertTrue(data)
        self.assertEqual(source_field, "thumbnail_url")
        self.assertEqual(download.call_count, 2)

    def test_artist_cache_key_ignores_romanian_diacritics(self):
        self.assertEqual(
            app._artist_artwork_key("Adi de la Vâlcea"),
            app._artist_artwork_key("Adi de la Valcea"),
        )

    def test_artist_cache_migrates_old_accent_sensitive_entry(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            from pathlib import Path
            artist = "Adi de la Vâlcea"
            old_key = app._legacy_artist_artwork_key(artist)
            old_image = Path(tmp) / (old_key + ".jpg")
            old_image.write_bytes(b"\xff\xd8\xff" + b"x" * 2000)
            (Path(tmp) / (old_key + ".json")).write_text(
                json.dumps({"artist_confirmed_by_user": True, "artist": artist}),
                encoding="utf-8",
            )
            with patch.object(app, "artist_artwork_cache_dir", return_value=tmp):
                cached = app.artist_artwork_cache_path("Adi de la Valcea")
            self.assertTrue(cached)
            self.assertTrue(Path(cached).exists())
            self.assertEqual(Path(cached).name, app._artist_artwork_key("Adi de la Valcea") + ".jpg")

    def test_artist_cache_saves_confirmed_image(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            from pathlib import Path
            image = Path(tmp) / "artist.jpg"
            image.write_bytes(b"\xff\xd8\xff" + b"x" * 2000)
            with patch.object(app, "artist_artwork_cache_dir", return_value=tmp):
                saved = app.cache_manual_artist_artwork(
                    "Queen", str(image), metadata={"artist_confirmed_by_user": True}
                )
                self.assertTrue(saved)
                self.assertTrue(Path(saved).exists())


if __name__ == "__main__":
    unittest.main()
