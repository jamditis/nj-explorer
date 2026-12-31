import json
import struct
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class BroadStreet(unittest.TestCase):
    def test_viewer_entry_matches_the_model(self):
        places = json.loads((ROOT / "viewer/places.json").read_text())
        place = next(p for p in places if p["id"] == "newark")
        path = ROOT / place["file"]
        self.assertEqual(place["bytes"], path.stat().st_size)
        self.assertLess(path.stat().st_size, 50 * 1024 * 1024)
        raw = path.read_bytes()
        doc = json.loads(raw[20 : 20 + struct.unpack("<I", raw[12:16])[0]])
        names = [n.get("name", "") for n in doc["nodes"]]
        street = [n for n in names if n.startswith("NW_BroadStreet_")]
        self.assertTrue(any("road" in n for n in street))
        self.assertTrue(all("UNVERIFIED" in n for n in street))
        self.assertTrue(any(n.startswith("CLOCK_") for n in names))
        self.assertFalse(doc.get("images"))


if __name__ == "__main__":
    unittest.main()
