"""Add Penn Station doors, track-side bays and Gateway Center planting to the Newark viewer.

usage: python3 tools/town/newark/apply_penn_doors_gateway.py IN.glb OUT.glb
Run after apply_penn_station_south.py. apply_broad_street.py calls this script automatically.
"""

import base64
import gzip
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zlib
from collections import defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
HELPER = HERE.parents[2] / "tools/web-export/downtown_facades.mjs"
PATCH = HERE / "penn_doors_gateway.json.gz"
PREFIX = "NW_PennDoorsGateway_"


def main(source, target):
    source, target = Path(source).resolve(), Path(target).resolve()
    with gzip.open(PATCH, "rt", encoding="utf-8") as f:
        patch = json.load(f)
    env = {**os.environ, "NEWARK_PATCH_PREFIX": PREFIX, "NEWARK_PATCH_READ_ALL": "1"}
    dx, dy = patch["origin"]
    with tempfile.TemporaryDirectory() as tmpname:
        tmp = Path(tmpname)
        prefix = str(tmp / "read")
        subprocess.run(["node", str(HELPER), "read", str(source), prefix], check=True, env=env)
        data = json.loads(Path(prefix + ".json").read_text())
        alltri = np.fromfile(prefix + ".bin", dtype=np.float32).reshape(-1, 3, 3).astype(float)
        wanted = np.asarray(patch["remove"], dtype=float).reshape(-1, 3)
        cell = 0.1
        lookup = defaultdict(list)
        for i, c in enumerate(wanted):
            lookup[tuple(int(v) for v in np.floor(c / cell))].append(i)
        changes = {}
        removed_count = 0
        used = set()
        for p in data["parts"]:
            if not p["name"].startswith("NW_PennSouth_") or not p["count"]:
                continue
            tri = alltri[p["offset"] : p["offset"] + p["count"]].copy()
            tri[:, :, 0] -= dx
            tri[:, :, 1] -= dy
            mask = np.zeros(len(tri), dtype=bool)
            idx = np.zeros(len(tri), dtype=int)
            centers = tri.mean(axis=1)
            near = np.flatnonzero(
                np.all(
                    (centers >= wanted.min(axis=0) - 0.04) & (centers <= wanted.max(axis=0) + 0.04),
                    axis=1,
                )
            )
            for j in near:
                c = centers[j]
                key = np.floor(c / cell).astype(int)
                best = 0.04
                for ox in (-1, 0, 1):
                    for oy in (-1, 0, 1):
                        for oz in (-1, 0, 1):
                            for i in lookup.get(
                                (int(key[0]) + ox, int(key[1]) + oy, int(key[2]) + oz), ()
                            ):
                                dist = float(np.linalg.norm(c - wanted[i]))
                                if dist < best:
                                    best = dist
                                    mask[j] = True
                                    idx[j] = i
            if mask.any():
                changes[str(p["id"])] = {
                    "keep": base64.b64encode(np.packbits(~mask, bitorder="little")).decode()
                }
                removed_count += int(mask.sum())
                used.update(int(i) for i in idx[mask])
        if len(used) < len(wanted) * 0.95:
            raise RuntimeError(
                f"Only matched {len(used)} of {len(wanted)} superseded station faces; "
                "start from the model before this patch"
            )

        trees = data["treeList"]
        rows = np.asarray(trees["rows"], dtype=float).reshape(-1, 15).tolist()
        for t in patch["trees"]:
            if any(np.hypot(t["x"] - r[2], t["y"] + r[4]) < 1.5 for r in rows):
                continue
            x, y, z, h, r = t["x"], t["y"], t["z"], t["h"], t["r"]
            clear = min(2.6, h * 0.24)
            rows.append(
                [
                    t["kind"],
                    0,
                    x,
                    round(z + clear + (h - clear) / 2, 3),
                    -y,
                    r,
                    round((h - clear) / 2, 3),
                    r,
                    x,
                    z,
                    -y,
                    h,
                    r,
                    round(clear, 3),
                    round(zlib.crc32(f"{x}{y}".encode()) % 628 / 100, 2),
                ]
            )
        trees["rows"] = [v for row in rows for v in row]
        out = tmp / "write.json"
        out.write_text(json.dumps({"changes": changes, "treeList": trees, "patch": str(PATCH)}))
        result = tmp / "result.glb"
        subprocess.run(
            ["node", str(HELPER), "write", str(source), str(out), str(result)],
            check=True,
            env=env,
        )
        shutil.copyfile(result, target)
        print(f"Removed {removed_count} superseded faces; changed {len(changes)} meshes")
        print(f"{source.name} -> {target}: {target.stat().st_size} bytes")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
