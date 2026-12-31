"""Apply the Penn Station, southern streets, lobby and facade replacement to the Newark viewer.

usage: python3 tools/town/newark/apply_penn_station_south.py IN.glb OUT.glb
Run after apply_downtown_facades.py. apply_broad_street.py calls this script automatically.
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
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import Point, Polygon

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from apply_broad_street import interpolate, polygons, shape  # noqa: E402
from apply_downtown_facades import expanded_region, removed  # noqa: E402

HELPER = HERE.parents[2] / "tools/web-export/downtown_facades.mjs"
PATCH = HERE / "penn_station_south.json.gz"
PREFIX = "NW_PennSouth_"


def clip(tri, colors, region):
    """Cut away the replacement area, retaining and interpolating the original vertex colours."""
    lo, hi = tri[:, :, :2].min(axis=1), tri[:, :, :2].max(axis=1)
    x0, y0, x1, y1 = region.bounds
    near = np.flatnonzero(
        (hi[:, 0] >= x0) & (lo[:, 0] <= x1) & (hi[:, 1] >= y0) & (lo[:, 1] <= y1)
    )
    if not len(near):
        return None
    affected = set()
    flat = tri[:, :, :2]
    geoms = shapely.polygons(flat[near])
    areas = shapely.area(geoms)
    valid = areas > 1e-8
    for i in near[valid][shapely.intersects(region, geoms[valid])]:
        affected.add(int(i))
    for i in near[~valid]:
        c = flat[i].mean(axis=0)
        if region.covers(Point(c)):
            affected.add(int(i))
    if not affected:
        return None

    gltf = np.concatenate(
        [np.stack([tri[:, :, 0], tri[:, :, 2], -tri[:, :, 1]], axis=2), colors], axis=2
    )
    changed = False
    out = []
    for i in range(len(tri)):
        if i not in affected:
            out.append(gltf[i].tolist())
            continue
        t = gltf[i]
        pg = Polygon(flat[i])
        if pg.area <= 1e-8:
            changed = True
            continue
        if pg.intersection(region).area <= 1e-8:
            out.append(t.tolist())
            continue
        changed = True
        for p in polygons(pg.difference(region)):
            for piece in shapely.constrained_delaunay_triangles(p).geoms:
                if piece.area <= 1e-8:
                    continue
                points = list(piece.exterior.coords)[:3]
                result = []
                for q in points:
                    w = interpolate(flat[i], q)
                    result.append((np.clip(w, 0, 1) @ t).tolist())
                if shapely.LinearRing(flat[i]).is_ccw != shapely.LinearRing(points).is_ccw:
                    result.reverse()
                out.append(result)
    return out if changed else None


def main(source, target):
    source, target = Path(source).resolve(), Path(target).resolve()
    with gzip.open(PATCH, "rt", encoding="utf-8") as f:
        patch = json.load(f)
    buildings = shape(patch["buildings"])
    region = buildings.buffer(0.45, join_style=2)
    penn = shape(patch["penn"])
    south = shape(patch["south"])
    rail = shape(patch["penn_rail"])
    env = {**os.environ, "NEWARK_PATCH_PREFIX": PREFIX}
    # Read every primitive so the ground and the earlier facade patch can both be updated.
    env["NEWARK_PATCH_READ_ALL"] = "1"

    with tempfile.TemporaryDirectory() as tmpname:
        tmp = Path(tmpname)
        prefix = str(tmp / "read")
        subprocess.run(["node", str(HELPER), "read", str(source), prefix], check=True, env=env)
        data = json.loads(Path(prefix + ".json").read_text())
        alltri = np.fromfile(prefix + ".bin", dtype=np.float32).reshape(-1, 3, 3).astype(float)
        allcolors = np.fromfile(prefix + ".colors", dtype=np.float32).reshape(-1, 3, 3)
        sections = []
        for p in data["parts"]:
            p["kind"] = p["kind"] or ""
            sections.append((p, alltri[p["offset"] : p["offset"] + p["count"]]))
        region = expanded_region(sections, buildings, region)
        for g in (region, penn, south, rail):
            shapely.prepare(g)
        changes = {}
        removed_count = 0
        both = shapely.union_all([penn, south])
        shapely.prepare(both)

        for p, tri in sections:
            if not len(tri):
                continue
            kind = p["kind"]
            name = p["name"]
            if name.startswith(PREFIX):
                continue
            if kind in ("building", "south"):
                mask = removed(tri, region)
                if name.startswith("NW_BroadStreet_surface_UNVERIFIED_south_building_"):
                    c = tri.mean(axis=1)
                    mask |= shapely.contains_xy(penn, c[:, 0], c[:, 1])
                if mask.any():
                    changes[str(p["id"])] = {
                        "keep": base64.b64encode(np.packbits(~mask, bitorder="little")).decode()
                    }
                    removed_count += int(mask.sum())
            elif kind == "ground":
                # Preserve the surrounding city outside the rebuilt areas.
                colors = allcolors[p["offset"] : p["offset"] + p["count"]].astype(float)
                result = clip(tri, colors, both)
                if result is not None:
                    changes[str(p["id"])] = {"clip": result}
            elif kind == "station_detail":
                c = tri.mean(axis=1)
                mask = shapely.contains_xy(penn, c[:, 0], c[:, 1])
                if mask.any():
                    changes[str(p["id"])] = {
                        "keep": base64.b64encode(np.packbits(~mask, bitorder="little")).decode()
                    }
                    removed_count += int(mask.sum())

        trees = data["treeList"]
        inside_buildings = buildings.buffer(-0.1)
        shapely.prepare(inside_buildings)
        rows = np.asarray(trees["rows"], dtype=float).reshape(-1, 15).tolist()
        kept = []
        for row in rows:
            pt = Point(row[2], -row[4])
            if rail.covers(pt) or inside_buildings.covers(pt):
                continue
            # Trees elsewhere in the replacement areas follow the new ground.
            if penn.covers(pt):
                z = 5.35
                row[3] += z - row[9]
                row[9] = z
            elif south.covers(pt):
                z = 8.98
                row[3] += z - row[9]
                row[9] = z
            kept.append(row)
        for t in patch["trees"]:
            if any(np.hypot(t["x"] - r[2], t["y"] + r[4]) < 1.5 for r in kept):
                continue
            x, y, z, h, r = t["x"], t["y"], t["z"], t["h"], t["r"]
            clear = min(2.6, h * 0.24)
            kept.append(
                [
                    t["kind"], 0, x, round(z + clear + (h - clear) / 2, 3), -y,
                    r, round((h - clear) / 2, 3), r, x, z, -y, h, r,
                    round(clear, 3), round(zlib.crc32(f"{x}{y}".encode()) % 628 / 100, 2),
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
        print(f"Removed {removed_count} superseded faces; changed {len(changes)} meshes")
        print(f"{source.name} -> {target}: {target.stat().st_size} bytes")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
