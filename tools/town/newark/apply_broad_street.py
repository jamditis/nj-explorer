"""Put the Broad Street surface exported from the Newark Blender model into the viewer model.

usage: python3 tools/town/newark/apply_broad_street.py IN.glb OUT.glb

Keeps the station, buildings and the rest of the city. Install tools/web-export dependencies first
(cd tools/web-export && npm ci). IN.glb may be the raw build or the packed viewer model.
"""

import json
import shutil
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


def remove_south_buildings(parts, patch):
    """Remove old distant buildings where the detailed southern buildings now stand."""
    records = patch.get("replaced_south_buildings", [])
    if not records:
        return []
    replaced = shape(records).buffer(1.0)
    shapely.prepare(replaced)
    pieces = []
    for part in parts:
        if not part["name"].startswith(("NW_wall__", "NW_roof__", "NW_trim__")):
            continue
        v = np.asarray(part["vertices"], dtype=float)
        f = np.asarray(part["faces"], dtype=int)
        if len(f):
            pieces.append((part, v[f]))
    if not pieces:
        return []
    tri = np.concatenate([t for _, t in pieces])
    flat = np.stack([tri[:, :, 0], -tri[:, :, 2]], axis=2)
    centers = flat.mean(axis=1)
    # Limit connected-component work to the southern replacement area.
    x0, y0, x1, y1 = replaced.bounds
    local = (
        (centers[:, 0] >= x0 - 30)
        & (centers[:, 0] <= x1 + 30)
        & (centers[:, 1] >= y0 - 30)
        & (centers[:, 1] <= y1 + 30)
    )
    parent = {}

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    keys = {}
    for i in np.flatnonzero(local):
        ks = []
        for point in tri[i, :, :3]:
            k = tuple(np.round(point, 1))
            parent.setdefault(k, k)
            ks.append(k)
        keys[int(i)] = ks[0]
        a = find(ks[0])
        for k in ks[1:]:
            b = find(k)
            if a != b:
                parent[b] = a
    components = {}
    for i, k in keys.items():
        components.setdefault(find(k), []).append(i)
    inside = shapely.contains_xy(replaced, centers[:, 0], centers[:, 1])
    remove = np.zeros(len(tri), dtype=bool)
    count = 0
    for ids in components.values():
        if inside[ids].mean() >= 0.75:
            remove[ids] = True
            count += 1
    # Adjacent old buildings can share vertices. Remove the individual faces that
    # lie entirely within a replacement, keeping the neighboring building.
    vertices_inside = shapely.contains_xy(replaced, flat[:, :, 0], flat[:, :, 1]).all(axis=1)
    remove |= vertices_inside & local

    changed = []
    offset = 0
    for part, t in pieces:
        mask = remove[offset : offset + len(t)]
        offset += len(t)
        if mask.any():
            changed.append({"id": part["id"], "faces": t[~mask].tolist()})
            print("Southern buildings:", part["name"], len(t), "->", int((~mask).sum()), flush=True)
    print("Removed old southern building pieces:", count, flush=True)
    return changed


def trim_penn_station(parts, patch, changed):
    """Cut the old plain station block away from the rebuilt southern area."""
    cfg = patch.get("penn_station_trim")
    if not cfg:
        return changed
    from shapely.geometry import LineString

    station = shape(cfg["station"]).buffer(0.5)
    area = shape(cfg["area"])
    shapely.prepare(station)
    by_id = {c["id"]: c for c in changed}
    found = False
    wall_id = None
    for part in parts:
        name = part["name"]
        if not name.startswith(("NW_wall__", "NW_roof__")):
            continue
        v = np.asarray(part["vertices"], dtype=float)
        f = np.asarray(part["faces"], dtype=int)
        if not len(f):
            continue
        t = v[f]
        flat = np.stack([t[:, :, 0], -t[:, :, 2]], axis=2)
        inside = shapely.contains_xy(station, flat[:, :, 0], flat[:, :, 1]).all(axis=1)
        heights = (t[:, :, 1] >= cfg["bottom"] - 0.2) & (t[:, :, 1] <= cfg["top"] + 0.2)
        selected = inside & heights.all(axis=1)
        if name.startswith("NW_roof__"):
            selected &= np.abs(t[:, :, 1] - cfg["top"]).max(axis=1) < 0.2
        else:
            selected &= (t[:, :, 1].max(axis=1) - t[:, :, 1].min(axis=1)) > 10
        if not selected.any():
            continue
        current = by_id.get(part["id"], {}).get("faces")
        current = t.tolist() if current is None else current

        def key(face):
            return tuple(round(float(x), 5) for point in face for x in point[:3])

        remove = {key(face): int(i) for i, face in enumerate(t) if selected[i]}
        out = []
        for face in current:
            k = key(face)
            if k not in remove:
                out.append(face)
                continue
            found = True
            tr = np.asarray(face, dtype=float)
            if name.startswith("NW_roof__"):
                single = {"vertices": tr.tolist(), "faces": [[0, 1, 2]]}
                cut_result = cut(single, area)
                out.extend([face] if cut_result is None else cut_result)
            else:
                xy2 = np.stack([tr[:, 0], -tr[:, 2]], axis=1)
                distances = [
                    (np.linalg.norm(xy2[a] - xy2[b]), a, b)
                    for a, b in [(0, 1), (1, 2), (2, 0)]
                ]
                length, a, b = max(distances)
                if length < 1e-8:
                    continue
                origin = xy2[a]
                direction = (xy2[b] - origin) / length
                proj = (xy2 - origin) @ direction
                low, high = float(proj.min()), float(proj.max())
                segment = LineString([origin + low * direction, origin + high * direction])
                rest = segment.difference(area)
                pieces = list(getattr(rest, "geoms", [rest]))
                # Split the triangle at each surviving interval boundary using 2D coordinates.
                planar = np.stack([proj, tr[:, 1]], axis=1)
                triangle = Polygon(planar)
                if triangle.area < 1e-10:
                    continue
                for piece in pieces:
                    if piece.geom_type != "LineString" or piece.length < 1e-7:
                        continue
                    ss = [(np.asarray(q) - origin) @ direction for q in piece.coords]
                    from shapely.geometry import box

                    clipped = triangle.intersection(
                        box(min(ss), float(tr[:, 1].min()) - 1, max(ss), float(tr[:, 1].max()) + 1)
                    )
                    for pg in polygons(clipped):
                        for sub in shapely.constrained_delaunay_triangles(pg).geoms:
                            coords = list(sub.exterior.coords)[:3]
                            ring = shapely.LinearRing(coords)
                            if ring.is_ccw != shapely.LinearRing(planar).is_ccw:
                                coords.reverse()
                            result = []
                            for along, height in coords:
                                result.append(np.linalg.lstsq(
                                    np.vstack([planar.T, np.ones(3)]),
                                    np.array([along, height, 1.0]),
                                    rcond=None,
                                )[0] @ tr)
                            out.append([q.tolist() for q in result])
        if name.startswith("NW_wall__"):
            wall_id = part["id"]
        entry = {"id": part["id"], "faces": out}
        if part["id"] in by_id:
            by_id[part["id"]]["faces"] = out
        else:
            changed.append(entry)
            by_id[part["id"]] = entry

    if found and wall_id is not None:
        original = shape(cfg["station"])
        remaining = original.difference(area)
        cuts = remaining.boundary.intersection(area.boundary.buffer(0.02))
        wall = by_id[wall_id]["faces"]
        sample = next((f[0] for f in wall if len(f[0]) > 3), None)
        segments = [cuts] if cuts.geom_type == "LineString" else list(getattr(cuts, "geoms", []))
        for seg in segments:
            if seg.geom_type != "LineString":
                continue
            for a, b in zip(seg.coords, list(seg.coords)[1:], strict=False):
                def vert(q, h):
                    base = [float(q[0]), float(h), float(-q[1])]
                    return base + list(sample[3:]) if sample is not None else base

                quad = [
                    vert(a, cfg["bottom"]),
                    vert(b, cfg["bottom"]),
                    vert(b, cfg["top"]),
                    vert(a, cfg["top"]),
                ]
                wall.extend(
                    [
                        [quad[0], quad[1], quad[2]],
                        [quad[0], quad[2], quad[3]],
                        [quad[2], quad[1], quad[0]],
                        [quad[3], quad[2], quad[0]],
                    ]
                )
        print("Trimmed old Penn Station block", flush=True)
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
            if part["material"] not in GROUND_MATERIALS and part["material"] != "far_green":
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
            for group_name, g in patch["groups"].items():
                if group_name.startswith("South_building_"):
                    continue
                if not g["v"]:
                    continue
                gv = np.asarray(g["v"], dtype=float)
                near = shapely.dwithin(boundary, shapely.points(gv[:, 0], -gv[:, 2]), 3.0)
                for vi in np.flatnonzero(near):
                    v = g["v"][int(vi)]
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
        changed.extend(remove_south_buildings(data["parts"], patch))
        changed = trim_penn_station(data["parts"], patch, changed)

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


def apply_all(source, target):
    """Apply the street replacement, then the detailed downtown buildings."""
    downtown = HERE / "downtown_facades.json.gz"
    if not downtown.exists():
        main(source, target)
        return
    target = Path(target).resolve()
    with tempfile.TemporaryDirectory() as tmp:
        middle = Path(tmp) / "streets.glb"
        main(source, middle)
        subprocess.run(
            [
                sys.executable,
                str(HERE / "apply_downtown_facades.py"),
                str(middle),
                str(target),
            ],
            check=True,
        )
        penn = HERE / "penn_station_south.json.gz"
        if penn.exists():
            downtown_result = Path(tmp) / "downtown.glb"
            shutil.copyfile(target, downtown_result)
            subprocess.run(
                [
                    sys.executable,
                    str(HERE / "apply_penn_station_south.py"),
                    str(downtown_result),
                    str(target),
                ],
                check=True,
            )

        doors = HERE / "penn_doors_gateway.json.gz"
        if doors.exists():
            penn_result = Path(tmp) / "penn.glb"
            shutil.copyfile(target, penn_result)
            subprocess.run(
                [
                    sys.executable,
                    str(HERE / "apply_penn_doors_gateway.py"),
                    str(penn_result),
                    str(target),
                ],
                check=True,
            )

        west = HERE / "west_orange_street.json.gz"
        if west.exists():
            west_source = Path(tmp) / "west.glb"
            shutil.copyfile(target, west_source)
            subprocess.run(
                [
                    sys.executable,
                    str(HERE / "apply_west_orange_street.py"),
                    str(west_source),
                    str(target),
                ],
                check=True,
            )
        later = HERE / "west_and_northeast.json.gz"
        if later.exists():
            later_source = Path(tmp) / "west_and_northeast.glb"
            shutil.copyfile(target, later_source)
            subprocess.run(
                [
                    sys.executable,
                    str(HERE / "apply_west_and_northeast.py"),
                    str(later_source),
                    str(target),
                ],
                check=True,
            )
        later = HERE / "ironbound_broad_north.json.gz"
        if later.exists():
            later_source = Path(tmp) / "ironbound_broad_north.glb"
            shutil.copyfile(target, later_source)
            subprocess.run(
                [
                    sys.executable,
                    str(HERE / "apply_ironbound_broad_north.py"),
                    str(later_source),
                    str(target),
                ],
                check=True,
            )
        railway = HERE / "railway_northward.json.gz"
        if railway.exists():
            railway_source = Path(tmp) / "railway_northward.glb"
            shutil.copyfile(target, railway_source)
            subprocess.run(
                [
                    sys.executable,
                    str(HERE / "apply_railway_northward.py"),
                    str(railway_source),
                    str(target),
                ],
                check=True,
            )

        platforms = HERE / "platforms_streets.json.gz"
        if platforms.exists():
            platforms_source = Path(tmp) / "platforms_streets.glb"
            shutil.copyfile(target, platforms_source)
            subprocess.run(
                [
                    sys.executable,
                    str(HERE / "apply_platforms_streets.py"),
                    str(platforms_source),
                    str(target),
                ],
                check=True,
            )

        streets = HERE / "streets_parking_20270101.json.gz"
        if streets.exists():
            streets_source = Path(tmp) / "streets_parking_20270101.glb"
            shutil.copyfile(target, streets_source)
            subprocess.run(
                [
                    sys.executable,
                    str(HERE / "apply_streets_parking_20270101.py"),
                    str(streets_source),
                    str(target),
                ],
                check=True,
            )


        roofs = HERE / "roofs_yards_20270101.json.gz"
        if roofs.exists():
            roofs_source = Path(tmp) / "roofs_yards_20270101.glb"
            shutil.copyfile(target, roofs_source)
            subprocess.run(
                [
                    sys.executable,
                    str(HERE / "apply_roofs_yards_20270101.py"),
                    str(roofs_source),
                    str(target),
                ],
                check=True,
            )


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    apply_all(sys.argv[1], sys.argv[2])
