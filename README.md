# NJ explorer

Explore open 3D models of New Jersey cities and towns. We build them from free public data. Newark is the first.

**See it:** https://jamditis.github.io/nj-explorer/

## What is here

| Folder | What it holds |
|---|---|
| `models/newark/newark.glb` | Downtown Newark as one file for a browser: Broad Street Station, Broad Street down to Military Park, the blocks round both, and the city to 1.8 km as plain bodies |
| `tools/town/newark/` | What Newark is built from: plan, known buildings with their sources, the station |
| `index.html`, `app.js`, `viewer/places.json` | The site: a list of towns and their views |
| `tools/town/`, `tools/kit/` | The kit that builds a town from public data. A new town is a new folder beside `newark/` |

The Blender file of the city (`newark.blend`) is not in git. Each version goes up as an asset of a release, named `newark-YYYYMMDD`.

## Build

```sh
python tools/town/build.py tools/town/newark newark-raw.glb
```

It needs Python 3.12 or newer with `numpy` and `shapely`.

## Rules

- Anything not measured or seen is marked UNVERIFIED.
- Free public data only. Aerial pictures, scans and reference photographs are never committed.
- Changes go through a pull request into `main`.
- [Campus explorer](https://github.com/jamditis/campus-explorer) (Montclair and Bloomfield) is a separate project. The kit came from there on December 30, 2026 (commit 7655021d).

## Sources

| Source | Used for | Licence |
|---|---|---|
| USGS 3DEP point cloud (NJ NE 6-County 2023) and elevation model | Ground, buildings, trees | Public domain |
| OpenStreetMap | Streets, walks, outlines and names of buildings | ODbL, © OpenStreetMap contributors |
| National Register of Historic Places and the pages named in `tools/town/newark/looks.json` | What known buildings look like | Read as reference, nothing copied |

## Licence

Code: [MIT](LICENSE). Models and text: [CC BY 4.0](LICENSE-CONTENT).
