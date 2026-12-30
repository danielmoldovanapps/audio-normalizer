import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
META = ROOT / "metainfo" / "org.lufsnormalizer.LufsNormalizer.metainfo.xml"

class AppStreamMetadataTests(unittest.TestCase):
    def test_metadata_has_display_name_and_developer(self):
        component = ET.parse(META).getroot()
        self.assertEqual(component.findtext("name"), "Audio Normalizer")
        self.assertEqual(component.findtext("developer/name"), "Daniel Moldovan aka [RO]Daniel")

    def test_metadata_has_license_and_launcher(self):
        component = ET.parse(META).getroot()
        self.assertEqual(component.findtext("project_license"), "GPL-3.0-only")
        self.assertEqual(component.findtext("launchable"), "audio-normalizer.desktop")

    def test_app_description_is_not_the_old_native_wording(self):
        component = ET.parse(META).getroot()
        description = " ".join((p.text or "") for p in component.findall("description/p"))
        self.assertNotIn("Native audio loudness", description)
        self.assertIn("target LUFS loudness", description)
        self.assertIn("album, single and artist artwork", description)

if __name__ == "__main__":
    unittest.main()
