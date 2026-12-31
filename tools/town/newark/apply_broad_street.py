"""Put the Broad Street surface exported from the Newark Blender model into the viewer model.

usage: python3 tools/town/newark/apply_broad_street.py IN.glb OUT.glb

Keeps the station, buildings and the rest of the city. Install tools/web-export dependencies first
(cd tools/web-export && npm ci). IN.glb may be the raw build or the packed viewer model.
"""

import json
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

import numpy as np
import shapely
import shapely.ops
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
HELPER = ROOT / "tools/web-export/street_patch.mjs"


GROUND_MATERIALS = {
    "SW_asphalt_painted_newark",
    "sidewalk",
    "kerb",
    "yard_worn",
    "far_road",
    "far_town",
    "city_lawn",
    "freeway_asphalt",
}


def shape(records):
    return unary_union([Polygon(r["outer"], r["holes"]).buffer(0) for r in records])


def polygons(g):
    if g.is_empty:
        return []
    if g.geom_type == "Polygon":
        return [g]
    return [p for part in getattr(g, "geoms", []) for p in polygons(part)]


def xy(p):
    return (p[0], -p[2])


def interpolate(tri, p):
    a, b, c = tri
    m = np.array([[b[0] - a[0], c[0] - a[0]], [b[1] - a[1], c[1] - a[1]]])
    if abs(np.linalg.det(m)) < 1e-12:
        return None
    s, t = np.linalg.solve(m, np.array(p) - a)
    return np.array([1 - s - t, s, t])


def cut(part, region):
    vertices = np.asarray(part["vertices"], dtype=float)
    faces = np.asarray(part["faces"], dtype=int)
    if not len(faces):
        return None
    tri = vertices[faces]
    flat = np.stack([tri[:, :, 0], -tri[:, :, 2]], axis=2)
    lo, hi = flat.min(axis=1), flat.max(axis=1)
    x0, y0, x1, y1 = region.bounds
    candidates = (hi[:, 0] >= x0) & (lo[:, 0] <= x1) & (hi[:, 1] >= y0) & (lo[:, 1] <= y1)
    ids = np.flatnonzero(candidates)
    if not len(ids):
        return None
    geoms = shapely.polygons(flat[ids])
    valid = shapely.area(geoms) > 1e-10
    hit = np.zeros(len(ids), dtype=bool)
    hit[valid] = shapely.intersects(region, geoms[valid])
    for j in np.flatnonzero(~valid):
        center = flat[ids[j]].mean(axis=0)
        hit[j] = region.covers(Point(center))
    affected = set(ids[hit].tolist())
    if not affected:
        return None

    out = []
    changed = False
    for i, face in enumerate(faces):
        t = vertices[face]
        if i not in affected:
            out.append(t.tolist())
            continue
        pg = Polygon(flat[i])
        if pg.area <= 1e-10:
            changed = True
            continue
        inside = pg.intersection(region)
        if inside.area <= 1e-10:
            out.append(t.tolist())
            continue
        changed = True
        rest = pg.difference(region)
        for p in polygons(rest):
            for piece in shapely.constrained_delaunay_triangles(p).geoms:
                if piece.area <= 1e-10:
                    continue
                points = list(piece.exterior.coords)[:3]
                result = []
                for q in points:
                    w = interpolate(flat[i], q)
                    result.append((w @ t).tolist())
                # Preserve the winding of the original triangle.
                det = shapely.LinearRing(flat[i])
                ring = shapely.LinearRing(points)
                if det.is_ccw != ring.is_ccw:
                    result.reverse()
                out.append(result)
    return out if changed else None


class Heights:
    def __init__(self, triangles):
        self.tri = []
        geoms = []
        for t in triangles:
            p = Polygon([xy(v) for v in t])
            if p.area > 1e-9:
                self.tri.append(np.asarray(t)[:, :3])
                geoms.append(p)
        self.index = shapely.STRtree(geoms)

    def at(self, x, y):
        best = None
        for i in self.index.query(Point(x, y), predicate="intersects"):
            t = self.tri[int(i)]
            w = interpolate(np.array([xy(v) for v in t]), (x, y))
            if w is not None:
                z = float(w @ t[:, 1])
                best = z if best is None else max(best, z)
        return best


def furniture_groups(parts):
    """Connected pieces of viewer lamps, signals and their supports."""
    pieces = []
    for part in parts:
        name = part["name"]
        if not name.startswith(("NW_trim_metal_UNVERIFIED", "NW_lamp", "NW_signal")):
            continue
        v = np.asarray(part["vertices"], dtype=float)
        if not len(v):
            continue
        parent = list(range(len(v)))

        def find(a, parent=parent):
            while parent[a] != a:
                parent[a] = parent[parent[a]]
                a = parent[a]
            return a

        def union(a, b, parent=parent):
            a, b = find(a), find(b)
            if a != b:
                parent[b] = a

        seen = {}
        for i, p in enumerate(v):
            key = tuple(np.round(p[:3], 2))
            if key in seen:
                union(i, seen[key])
            else:
                seen[key] = i
        for a, b, c in part["faces"]:
            union(a, b)
            union(a, c)
        groups = {}
        for fi, f in enumerate(part["faces"]):
            groups.setdefault(find(f[0]), []).append(fi)
        for fs in groups.values():
            ids = sorted({j for fi in fs for j in part["faces"][fi]})
            pts = v[ids]
            pieces.append(
                {
                    "part": part["id"],
                    "faces": fs,
                    "lo": pts[:, :3].min(axis=0),
                    "hi": pts[:, :3].max(axis=0),
                }
            )
    return pieces


def relocate_furniture(parts, road, region, new):
    """Move existing viewer poles out of the widened roadway and onto sidewalks or the median."""
    pieces = furniture_groups(parts)
    patch = json.loads((HERE / "broad_street.json").read_text())
    median = shape(patch["median"])
    sidewalk = region.difference(road)
    by_id = {p["id"]: p for p in parts}
    moves = {}
    used = set()

    for pi, piece in enumerate(pieces):
        size = piece["hi"] - piece["lo"]
        if not (size[1] > 5 and size[0] < 0.6 and size[2] < 0.6):
            continue
        center = (piece["hi"] + piece["lo"]) / 2
        base = Point(center[0], -center[2])
        if not road.covers(base):
            continue

        # Collect connected arms, lamps and signal heads by touching 3D bounds.
        assembly = {pi}
        queue = [pi]
        while queue:
            j = queue.pop()
            a = pieces[j]
            for k, b in enumerate(pieces):
                if k in assembly or k in used:
                    continue
                if np.all(a["lo"] <= b["hi"] + 0.16) and np.all(b["lo"] <= a["hi"] + 0.16):
                    c = (b["lo"] + b["hi"]) / 2
                    if np.hypot(c[0] - center[0], c[2] - center[2]) < 9:
                        assembly.add(k)
                        queue.append(k)
        used.update(assembly)

        choices = []
        for target in (sidewalk, median):
            inner = target.buffer(-0.65)
            if inner.is_empty:
                continue
            nearest = shapely.ops.nearest_points(inner, base)[0]
            choices.append(nearest)
        if not choices:
            continue
        target = min(choices, key=lambda p: p.distance(base))
        z = new.at(target.x, target.y)
        dz = 0 if z is None else z - float(piece["lo"][1])
        delta = np.array([target.x - base.x, dz, -(target.y - base.y)])
        for j in assembly:
            p = pieces[j]
            for fi in p["faces"]:
                moves[(p["part"], fi)] = delta
        print(
            "Moved viewer pole from",
            tuple(round(v, 2) for v in base.coords[0]),
            "to",
            tuple(round(v, 2) for v in target.coords[0]),
        )

    changed = []
    for pid in sorted({pid for pid, _ in moves}):
        part = by_id[pid]
        v = np.asarray(part["vertices"], dtype=float)
        faces = []
        for fi, f in enumerate(part["faces"]):
            t = v[f].copy()
            delta = moves.get((pid, fi))
            if delta is not None:
                t[:, :3] += delta
            faces.append(t.tolist())
        changed.append({"id": pid, "faces": faces})
    print(
        "Moved viewer poles:",
        sum(
            1
            for i, p in enumerate(pieces)
            if i in used and (p["hi"][1] - p["lo"][1]) > 5 and (p["hi"][0] - p["lo"][0]) < 0.6
        ),
    )
    return changed


def main(source, target):
    source, target = Path(source).resolve(), Path(target).resolve()
    patch = json.loads((HERE / "broad_street.json").read_text())
    region = shape(patch["region"])
    road = shape(patch["road"])
    shapely.prepare(region)
    windows = json.loads((HERE / "prudential_windows.json").read_text())
    for kind, faces in windows["groups"].items():
        vertices = []
        lookup = {}
        triangles = []
        for face in faces:
            tri = []
            for point in face:
                key = tuple(point)
                if key not in lookup:
                    lookup[key] = len(vertices)
                    vertices.append(list(point))
                tri.append(lookup[key])
            triangles.append(tri)
        name = "prudential_window_" + kind + "_UNVERIFIED"
        patch["materials"][name] = {"material": name}
        patch["window_groups"] = patch.get("window_groups", {})
        patch["window_groups"][name] = {"v": vertices, "f": triangles}

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        data_path = tmp / "data.json"
        subprocess.run(["node", str(HELPER), "read", str(source), str(data_path)], check=True)
        data = json.loads(data_path.read_text())

        old_triangles = []
        x0, y0, x1, y1 = region.bounds
        for part in data["parts"]:
            if part["material"] not in GROUND_MATERIALS:
                continue
            v = part["vertices"]
            for f in part["faces"]:
                t = [v[i] for i in f]
                xs = [p[0] for p in t]
                ys = [-p[2] for p in t]
                if max(xs) >= x0 and min(xs) <= x1 and max(ys) >= y0 and min(ys) <= y1:
                    old_triangles.append(t)
        old = Heights(old_triangles)

        new_triangles = []
        for g in patch["groups"].values():
            for f in g["f"]:
                t = [g["v"][i] for i in f]
                a, b, c = np.asarray(t)
                if np.cross(b - a, c - a)[1] > 1e-9:
                    new_triangles.append(t)
        new = Heights(new_triangles)

        changed = []
        for part in data["parts"]:
            if part["material"] not in GROUND_MATERIALS:
                continue
            result = cut(part, region)
            if result is not None:
                changed.append({"id": part["id"], "faces": result})
                print(part["name"], len(part["faces"]), "->", len(result))

        # Match the outer edge of the replacement to the surrounding viewer ground.
        # Spread that correction 3 metres into the patch, keeping adjacent faces together.
        boundary = region.boundary
        corrections = {}
        samples = []
        for distance in np.arange(0, boundary.length, 1.0):
            p = boundary.interpolate(float(distance))
            a, b = old.at(p.x, p.y), new.at(p.x, p.y)
            if a is not None and b is not None and abs(a - b) < 1.0:
                samples.append((p.x, p.y, a - b))
        if samples:
            from scipy.spatial import cKDTree

            arr = np.array(samples)
            tree = cKDTree(arr[:, :2])
            for g in patch["groups"].values():
                for v in g["v"]:
                    p = Point(xy(v))
                    d = boundary.distance(p)
                    if d >= 3:
                        continue
                    key = (round(p.x, 3), round(p.y, 3))
                    if key not in corrections:
                        ds, ids = tree.query([p.x, p.y], k=4)
                        weights = 1 / np.maximum(ds, 0.05) ** 2
                        delta = float(np.sum(weights * arr[ids, 2]) / np.sum(weights))
                        f = 1 - d / 3
                        f = f * f * (3 - 2 * f)
                        corrections[key] = delta * f
                    v[1] = round(v[1] + corrections[key], 4)

        changed.extend(relocate_furniture(data["parts"], road, region, new))

        trees = data["treeList"]
        rows = np.asarray(trees["rows"], dtype=float).reshape(-1, 15).tolist()
        kept = []
        for row in rows:
            p = Point(row[9], -row[11])
            if region.covers(p):
                if road.covers(p):
                    continue
                before, after = old.at(p.x, p.y), new.at(p.x, p.y)
                if before is not None and after is not None:
                    delta = after - row[10]
                    if abs(delta) < 1.5:
                        row[3] += delta
                        row[10] += delta
            kept.append(row)

        existing = [(r[9], -r[11]) for r in kept]
        for t in patch["trees"]:
            if any(np.hypot(t["x"] - x, t["y"] - y) < 1.5 for x, y in existing):
                continue
            x, y, z, h, r = t["x"], t["y"], t["z"], t["h"], t["r"]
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
        trees["rows"] = [value for row in kept for value in row]

        write_path = tmp / "write.json"
        patch["groups"].update(patch.pop("window_groups", {}))
        write_path.write_text(json.dumps({"changed": changed, "patch": patch, "treeList": trees}))
        subprocess.run(
            ["node", str(HELPER), "write", str(source), str(write_path), str(target)], check=True
        )
        print(f"{target}: {target.stat().st_size} bytes")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
