"""Replace downtown Newark buildings in the viewer with the detailed Blender buildings.

usage: python3 tools/town/newark/apply_downtown_facades.py IN.glb OUT.glb

Run after the Broad Street replacement. apply_broad_street.py calls this script automatically.
"""

import base64
import gzip
import json
import shutil
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import Point

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from apply_broad_street import cut, shape  # noqa: E402

HELPER = HERE.parents[2] / "tools/web-export/downtown_facades.mjs"
PATCH = HERE / "downtown_facades.json.gz"


def load():
    with gzip.open(PATCH, "rt", encoding="utf-8") as f:
        return json.load(f)


def removed(tri, region, margin=0.55):
    """Faces whose three corners lie in or just beside a replaced building."""
    flat = tri[:, :, :2]
    outer = region
    x0, y0, x1, y1 = outer.bounds
    near = (
        (flat[:, :, 0].max(axis=1) >= x0)
        & (flat[:, :, 0].min(axis=1) <= x1)
        & (flat[:, :, 1].max(axis=1) >= y0)
        & (flat[:, :, 1].min(axis=1) <= y1)
    )
    result = np.zeros(len(tri), dtype=bool)
    ids = np.flatnonzero(near)
    if not len(ids):
        return result
    inside = shapely.contains_xy(outer, flat[ids, :, 0], flat[ids, :, 1])
    result[ids] = inside.all(axis=1)
    # Windows and cornices can project a little farther out than the wall itself.
    # Remove those faces when their centre is well within the replacement area.
    rest = ids[~result[ids]]
    if len(rest):
        center = flat[rest].mean(axis=1)
        ix = np.flatnonzero(shapely.contains_xy(outer, center[:, 0], center[:, 1]))
        candidates = rest[ix]
        if len(candidates):
            span = np.linalg.norm(
                flat[candidates].max(axis=1) - flat[candidates].min(axis=1), axis=1
            )
            small = candidates[span < margin * 4]
            for i in small:
                result[i] = True
    return result


def expanded_region(sections, buildings, base):
    """Include old viewer buildings whose outlines differ from the matching new buildings."""
    near = buildings.buffer(12)
    shapely.prepare(near)
    roofs = []
    x0, y0, x1, y1 = near.bounds
    for part, tri in sections:
        if part["kind"] not in ("building", "south") or not len(tri):
            continue
        nn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        length = np.linalg.norm(nn, axis=1)
        q = tri[(nn[:, 2] > 0.5 * length) & (length > 0.002)]
        c = q.mean(axis=1)
        q = q[(c[:, 0] >= x0) & (c[:, 0] <= x1) & (c[:, 1] >= y0) & (c[:, 1] <= y1)]
        if len(q):
            roofs.append(q)
    if not roofs:
        return base
    roof = np.concatenate(roofs)
    pg = shapely.polygons(roof[:, :, :2])
    area = shapely.area(pg)
    cand = np.flatnonzero(shapely.intersects(near, pg) & (area > 0.001))
    parent = list(range(len(roof)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    edges = {}
    for i in cand.tolist():
        pts = [tuple(v) for v in np.round(roof[i], 1)]
        for a, b in ((0, 1), (1, 2), (2, 0)):
            key = tuple(sorted((pts[a], pts[b])))
            if key in edges:
                parent[find(i)] = find(edges[key])
            else:
                edges[key] = i
    components = {}
    for i in cand.tolist():
        components.setdefault(find(i), []).append(i)
    intersections = shapely.area(shapely.intersection(pg[cand], base))
    inside = dict(zip(cand.tolist(), intersections.tolist(), strict=True))
    extra = []
    for ids in components.values():
        total = float(area[ids].sum())
        overlap = sum(inside[i] for i in ids)
        if total <= 0 or overlap <= 0:
            continue
        if overlap / total >= 0.60:
            extra.append(shapely.union_all(pg[ids]).buffer(0.45, join_style=2))
        else:
            for i in ids:
                if inside[i] / area[i] >= 0.65:
                    extra.append(pg[i].buffer(0.25, join_style=2))
    return shapely.union_all([base, *extra]) if extra else base


def main(source, target):
    source, target = Path(source).resolve(), Path(target).resolve()
    patch = load()
    buildings = shape(patch["replaced"])
    region = buildings.buffer(0.45, join_style=2)
    old_gateway = shape(patch["old_gateway"]).buffer(1.1, join_style=2)
    beds = shape(patch["old_beds"]).buffer(0.15)
    gateway = shape(patch["gateway"])
    for g in (region, old_gateway, beds, gateway):
        shapely.prepare(g)

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        prefix = str(tmp / "read")
        subprocess.run(["node", str(HELPER), "read", str(source), prefix], check=True)
        data = json.loads(Path(prefix + ".json").read_text())
        alltri = np.fromfile(prefix + ".bin", dtype=np.float32).reshape(-1, 3, 3).astype(float)
        sections = [
            (part, alltri[part["offset"] : part["offset"] + part["count"]])
            for part in data["parts"]
        ]
        region = expanded_region(sections, buildings, region)
        shapely.prepare(region)
        changes = {}
        count = 0
        for part in data["parts"]:
            tri = alltri[part["offset"] : part["offset"] + part["count"]]
            if not len(tri):
                continue
            if part["kind"] == "beds":
                gltf = np.stack([tri[:, :, 0], tri[:, :, 2], -tri[:, :, 1]], axis=2)
                vertices = gltf.reshape(-1, 3).tolist()
                faces = np.arange(len(vertices)).reshape(-1, 3).tolist()
                clipped = cut({"vertices": vertices, "faces": faces}, beds)
                if clipped is not None:
                    changes[str(part["id"])] = {"clip": clipped}
                continue
            mask = removed(tri, region)
            if part["kind"] == "south":
                mask |= removed(tri, old_gateway)
            if mask.any():
                keep = np.packbits(~mask, bitorder="little")
                changes[str(part["id"])] = {"keep": base64.b64encode(keep.tobytes()).decode()}
                count += int(mask.sum())
        print(f"Removed {count} faces of superseded downtown buildings")

        trees = data["treeList"]
        rows = np.asarray(trees["rows"], dtype=float).reshape(-1, 15).tolist()
        kept = []
        south = buildings.buffer(-0.1)
        shapely.prepare(south)
        dropped = 0
        for row in rows:
            p = Point(row[9], -row[11])
            if gateway.buffer(0.3).covers(p) or beds.covers(p) or south.covers(p):
                dropped += 1
                continue
            kept.append(row)
        for t in patch["trees"]:
            if any(np.hypot(t["x"] - r[9], t["y"] + r[11]) < 1.5 for r in kept):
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
        print(f"Removed {dropped} trees inside replaced buildings and old Gateway beds")
        out = tmp / "write.json"
        out.write_text(json.dumps({"changes": changes, "treeList": trees, "patch": str(PATCH)}))
        result = tmp / "result.glb"
        subprocess.run(
            ["node", str(HELPER), "write", str(source), str(out), str(result)], check=True
        )
        shutil.copyfile(result, target)
        print(f"{target}: {target.stat().st_size} bytes")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
