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

    def test_station_clocks_keep_their_own_precision(self):
        path = ROOT / "models/newark/newark.glb"
        raw = path.read_bytes()
        doc = json.loads(raw[20 : 20 + struct.unpack("<I", raw[12:16])[0]])
        checked = 0
        for node in doc["nodes"]:
            name = node.get("name", "")
            if name.startswith("CLOCK_") or (
                "walk_joint" in name and name.startswith("NW_BroadStreet_")
            ):
                # Each small or detailed mesh has a local grid finer than one centimetre.
                self.assertLess(max(node.get("scale", [1, 1, 1])) / 32767, 0.01, name)
                checked += 1
                if name.startswith("CLOCK_"):
                    prim = doc["meshes"][node["mesh"]]["primitives"][0]
                    self.assertEqual(doc["accessors"][prim["indices"]]["count"], 6, name)
        self.assertGreater(checked, 8)


    def test_every_street_section_has_a_material(self):
        raw = (ROOT / "models/newark/newark.glb").read_bytes()
        doc = json.loads(raw[20 : 20 + struct.unpack("<I", raw[12:16])[0]])
        for node in doc["nodes"]:
            if node.get("name", "").startswith("NW_BroadStreet_"):
                for prim in doc["meshes"][node["mesh"]]["primitives"]:
                    self.assertIn("material", prim, node["name"])

if __name__ == "__main__":
    unittest.main()
