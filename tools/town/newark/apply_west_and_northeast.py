"""Replace western Newark and add the northeastern extension across the Passaic River.

usage: python3 tools/town/newark/apply_west_and_northeast.py IN.glb OUT.glb
Run after apply_west_orange_street.py.
"""
import gzip
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

import numpy as np
from shapely.geometry import Point

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from apply_broad_street import shape  # noqa: E402
from apply_downtown_facades import removed  # noqa: E402
from apply_west_orange_street import clip, keep_change  # noqa: E402

HELPER = HERE.parents[2] / "tools/web-export/downtown_facades.mjs"
PATCH = HERE / "west_and_northeast.json.gz"
PREFIX = "NW_WestNortheast_"


def main(source, target):
    source, target = Path(source).resolve(), Path(target).resolve()
    with gzip.open(PATCH, "rt", encoding="utf-8") as f:
        patch = json.load(f)
    region = shape(patch["regions"])
    env = {**os.environ, "NEWARK_PATCH_PREFIX": PREFIX, "NEWARK_PATCH_READ_ALL": "1"}
    with tempfile.TemporaryDirectory() as tmpname:
        tmp = Path(tmpname)
        prefix = str(tmp / "read")
        subprocess.run(["node", str(HELPER), "read", str(source), prefix], check=True, env=env)
        data = json.loads(Path(prefix + ".json").read_text())
        alltri = np.fromfile(prefix + ".bin", dtype=np.float32).reshape(-1, 3, 3).astype(float)
        allcolors = np.fromfile(prefix + ".colors", dtype=np.float32).reshape(-1, 3, 3)
        changes = {}
        for p in data["parts"]:
            if not p["count"] or p["name"].startswith(PREFIX):
                continue
            tri = alltri[p["offset"]:p["offset"] + p["count"]]
            colors = allcolors[p["offset"]:p["offset"] + p["count"]].astype(float)
            if p["kind"] in ("building", "south"):
                mask = removed(tri, region)
                if mask.any():
                    changes[str(p["id"])] = keep_change(mask)
            elif p["kind"] == "ground":
                result = clip(tri, colors, region)
                if result is not None:
                    changes[str(p["id"])] = {"clip": result}

        trees = data["treeList"]
        rows = np.asarray(trees["rows"], dtype=float).reshape(-1, 15).tolist()
        kept = [r for r in rows if not region.covers(Point(r[2], -r[4]))]
        cells = {}
        for row in kept:
            key = (math.floor(row[2] / 1.5), math.floor(-row[4] / 1.5))
            cells.setdefault(key, []).append((row[2], -row[4]))
        for t in patch["trees"]:
            x, y, z, h, r = t["x"], t["y"], t["z"], t["h"], t["r"]
            cx, cy = math.floor(x / 1.5), math.floor(y / 1.5)
            if any(
                math.hypot(x - px, y - py) < 1.5
                for i in (-1, 0, 1)
                for j in (-1, 0, 1)
                for px, py in cells.get((cx + i, cy + j), [])
            ):
                continue
            clear = min(2.6, h * 0.24)
            kept.append([
                t["kind"], 0, x, round(z + clear + (h - clear) / 2, 3), -y,
                r, round((h - clear) / 2, 3), r, x, z, -y, h, r,
                round(clear, 3), round(zlib.crc32(f"{x}{y}".encode()) % 628 / 100, 2),
            ])
        trees["rows"] = [v for row in kept for v in row]
        out = tmp / "write.json"
        out.write_text(json.dumps({"changes": changes, "treeList": trees, "patch": str(PATCH)}))
        result = tmp / "result.glb"
        subprocess.run(
            ["node", str(HELPER), "write", str(source), str(out), str(result)],
            check=True,
            env=env,
        )
        shutil.copyfile(result, target)
        print(f"Changed {len(changes)} meshes; {target.name}: {target.stat().st_size} bytes")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(sys.argv[1], sys.argv[2])
