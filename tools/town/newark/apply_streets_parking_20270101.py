"""Replace continuous grass verges, add trains and parking details, and extend two neighborhoods.

usage: python3 tools/town/newark/apply_streets_parking_20270101.py IN.glb OUT.glb
Run after apply_platforms_streets.py.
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
import shapely
from shapely.geometry import Point, Polygon

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from apply_broad_street import interpolate, polygons, shape  # noqa: E402
from apply_west_orange_street import keep_change  # noqa: E402

HELPER = HERE.parents[2] / "tools/web-export/downtown_facades.mjs"
PATCH = HERE / "streets_parking_20270101.json.gz"
PREFIX = "NW_StreetsParking20270101_"


def clip_fast(tri, colors, region):
    """Cut away the replacement area, retaining original vertex colours."""
    if not len(tri):
        return []
    lo, hi = tri[:, :, :2].min(axis=1), tri[:, :, :2].max(axis=1)
    x0, y0, x1, y1 = region.bounds
    shapely.prepare(region)
    near = np.flatnonzero((hi[:, 0] >= x0) & (lo[:, 0] <= x1) & (hi[:, 1] >= y0) & (lo[:, 1] <= y1))
    positions = np.stack([tri[:, :, 0], tri[:, :, 2], -tri[:, :, 1]], axis=2)
    gltf = np.concatenate([positions, colors], axis=2)
    drop = np.zeros(len(tri), bool)
    extra = []
    if len(near):
        flat = tri[near, :, :2]
        geoms = shapely.polygons(flat)
        areas = shapely.area(geoms)
        valid = areas > 1e-8
        hit = np.zeros(len(near), bool)
        hit[valid] = shapely.intersects(region, geoms[valid])
        idx = np.flatnonzero(hit)
        if len(idx):
            inter = shapely.intersection(geoms[idx], region)
            ia = shapely.area(inter)
            for j, a in zip(idx, ia, strict=False):
                if a <= 1e-8:
                    continue
                i = int(near[j])
                drop[i] = True
                if areas[j] - a <= 1e-7:
                    continue
                t = gltf[i]
                for p in polygons(geoms[j].difference(region)):
                    for piece in shapely.constrained_delaunay_triangles(p).geoms:
                        if piece.area <= 1e-8:
                            continue
                        points = list(piece.exterior.coords)[:3]
                        result = []
                        for q in points:
                            weights = np.clip(interpolate(tri[i, :, :2], q), 0, 1)
                            result.append((weights @ t).tolist())
                        original_ccw = shapely.LinearRing(tri[i, :, :2]).is_ccw
                        if original_ccw != shapely.LinearRing(points).is_ccw:
                            result.reverse()
                        extra.append(result)
        deg = np.flatnonzero(~valid)
        if len(deg):
            c = flat[deg].mean(axis=1)
            drop[near[deg[shapely.contains_xy(region, c[:, 0], c[:, 1])]]] = True
    if not drop.any():
        return None
    return gltf[~drop].tolist() + extra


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
        buildings = shape(patch["buildings"])
        whole = region.union(buildings)
        for g in (region, buildings, whole):
            shapely.prepare(g)
        levels = patch["building_levels"]
        tree = shapely.STRtree([Polygon(r["outer"], r["holes"]).buffer(0) for r in levels])
        changes = {}
        for p in data["parts"]:
            if not p["count"] or p["name"].startswith(PREFIX):
                continue
            tri = alltri[p["offset"] : p["offset"] + p["count"]]
            colors = allcolors[p["offset"] : p["offset"] + p["count"]].astype(float)
            c = tri.mean(axis=1)
            mask = np.zeros(len(tri), dtype=bool)
            if p["kind"] in ("building", "south"):
                mask = shapely.contains_xy(whole, c[:, 0], c[:, 1])
            elif p["kind"] == "mixed":
                # Earlier patches combine buildings and ground. Keep the ground
                # around replacement buildings and remove the raised building faces.
                near = np.flatnonzero(shapely.contains_xy(buildings, c[:, 0], c[:, 1]))
                if len(near):
                    a, b = tree.query(shapely.points(c[near, :2]), predicate="intersects")
                    ids = near[a]
                    z = np.asarray([levels[j]["z"] for j in b])
                    raised = tri[ids, :, 2].max(axis=1) > z + 0.65
                    mask[ids[raised]] = True
            kept_tri, kept_col = tri[~mask], colors[~mask]
            result = clip_fast(kept_tri, kept_col, region) if len(kept_tri) else []
            if result is not None:
                changes[str(p["id"])] = {"clip": result}
            elif mask.any():
                changes[str(p["id"])] = keep_change(mask)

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
            kept.append(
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
