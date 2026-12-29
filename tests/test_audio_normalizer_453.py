import importlib.util
import tempfile
import unittest
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

APP_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP_DIR))
APP_PATH = APP_DIR / "audio_normalizer.py"
spec = importlib.util.spec_from_file_location("audio_normalizer", APP_PATH)
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)


class AudioNormalizer453Tests(unittest.TestCase):
    def test_manual_only_is_last_artwork_option(self):
        self.assertEqual(app.ARTWORK_SOURCES[-1], app.SRC_MANUAL)

    def test_auto_is_first_and_default_artwork_source(self):
        self.assertEqual(app.ARTWORK_SOURCES[0], app.SRC_AUTO)
        self.assertEqual(app.DEFAULT_ARTWORK_SOURCE, app.SRC_AUTO)
        with patch.object(app, "load_setting", return_value=app.DEFAULT_ARTWORK_SOURCE):
            self.assertEqual(app.load_artwork_source(), app.SRC_AUTO)

    def test_invalid_artwork_source_falls_back_to_auto(self):
        with patch.object(app, "load_setting", return_value="Removed provider"):
            self.assertEqual(app.load_artwork_source(), app.SRC_AUTO)

    def test_manual_only_skips_all_online_artwork_sources(self):
        messages = []
        with patch.object(app, "search_artwork_source", side_effect=AssertionError("online search called")):
            result = app.find_artwork("Artist", "Track", messages.append, source=app.SRC_MANUAL)
        self.assertIsNone(result)
        self.assertTrue(any("online artwork lookup skipped" in m for m in messages))

    def test_manual_only_has_no_next_online_source(self):
        tried = app.sources_covered_by(app.SRC_MANUAL)
        self.assertEqual(app.remaining_artwork_sources(tried), [])

    def test_folder_default_output_is_normalized_child(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "Music"
            folder.mkdir()
            fake = SimpleNamespace(
                selected_input_files=[],
                in_dir_var=SimpleNamespace(set=lambda value: setattr(fake.in_dir_var, "value", value)),
                out_dir_var=SimpleNamespace(set=lambda value: setattr(fake.out_dir_var, "value", value)),
            )
            fake.in_dir_var.get = lambda: getattr(fake.in_dir_var, "value", "")
            fake.out_dir_var.get = lambda: getattr(fake.out_dir_var, "value", "")
            with patch.object(app.filedialog, "askdirectory", return_value=str(folder)):
                app.App.pick_in_dir(fake)
            self.assertEqual(fake.out_dir_var.get(), str(folder / "Normalized"))

    def test_file_picker_sets_selected_files_and_normalized_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = Path(tmp) / "one.flac"
            second = Path(tmp) / "two.mp3"
            first.write_bytes(b"a")
            second.write_bytes(b"b")
            fake = SimpleNamespace(
                selected_input_files=[],
                in_dir_var=SimpleNamespace(set=lambda value: setattr(fake.in_dir_var, "value", value)),
                out_dir_var=SimpleNamespace(set=lambda value: setattr(fake.out_dir_var, "value", value)),
            )
            with patch.object(app.filedialog, "askopenfilenames", return_value=(str(first), str(second))):
                app.App.pick_input_files(fake)
            self.assertEqual(fake.selected_input_files, [str(first), str(second)])
            self.assertEqual(fake.out_dir_var.value, str(Path(tmp) / "Normalized"))
            self.assertIn("2 audio files selected", fake.in_dir_var.value)

    def test_collect_input_files_accepts_a_single_file_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            audio = Path(tmp) / "Artist - Track.flac"
            audio.write_bytes(b"audio")
            fake = SimpleNamespace(
                selected_input_files=[],
                in_dir_var=SimpleNamespace(get=lambda: str(audio)),
            )
            self.assertEqual(app.App.collect_input_files(fake), [str(audio)])

    def test_collect_input_files_accepts_selected_multiple_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = Path(tmp) / "one.flac"
            second = Path(tmp) / "two.mp3"
            first.write_bytes(b"a")
            second.write_bytes(b"b")
            fake = SimpleNamespace(
                selected_input_files=[str(first), str(second)],
                in_dir_var=SimpleNamespace(get=lambda: "2 audio files selected"),
            )
            self.assertEqual(app.App.collect_input_files(fake), [str(first), str(second)])


if __name__ == "__main__":
    unittest.main()
