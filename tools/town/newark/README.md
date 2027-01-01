# Downtown Newark

Newark Broad Street Station, Broad Street down to Military Park, the blocks round both, and the city to 1.8 km as plain bodies. Everything comes from public data and is made by these scripts, so nobody edits `models/newark/newark.glb` by hand.

## What is measured and what is not

| Part | From |
|---|---|
| Ground, tracks, platforms, stair, roofs, outlines and heights of buildings, steps in their roofs, trees (place, height, width) | USGS 3DEP point cloud, NJ NE 6-County 2023, about 13 points per m² |
| Streets, walks, lawns, parking lots, crossings, signals, names of buildings | OpenStreetMap, ODbL |
| The far ground | USGS 3DEP elevation model |
| Material, floors and form of windows of 72 known buildings, and of the station | `looks.json`, with the page each was read on: mostly the National Register of Historic Places. Descriptions and photographs were read as reference; none is copied |

UNVERIFIED, and marked so in the scripts and in `looks.json`: the look of every building that is not in `looks.json` (a usual one for its height and use), the windows of all of them, colours, lane lines, the width of streets without mapped walks, what yards are paved with, the species of trees, the form and places of street lamps, what stands on the platforms, and the heights of far buildings without a tag. In the model such parts are nodes of their own with `_UNVERIFIED` in their names (`Mesh.inferred`).

## Files

| File | What it does |
|---|---|
| `place.json` | Its name, origin and box |
| `plan.json`, `far.json` | The survey and the map as one plan; the city round it, to 1.8 km |
| `looks.json` | What each known building looks like, with its source |
| `own.py`, `station.py`, `platforms.py`, `stationkit.py` | Broad Street Station: what the kit asks of it; the building with its clock tower; platforms, stair, wires; frame, levels and shared parts |

The kit that builds it, and the steps, are in [`tools/town/`](../README.md).

## Checks

`python3 -m unittest tests/py/test_newark.py` holds the pure parts.

## Broad Street from the Blender model

`broad_street.json` holds the rebuilt Broad Street roadway, sidewalks, curb ramps, crosswalks,
lane markings and planted median from the south end of the downtown tile north past Central Avenue toward Broad Street Station, including Market Street from west of Halsey Street to east of Broad Street.
It contains modeled geometry only. Colours, sidewalk joints and some lane markings are UNVERIFIED.
Existing viewer lamps and signals moved out of the widened roadway have UNVERIFIED
new positions.

After building and packing Newark from the town kit, apply this street replacement to restore it:

```sh
python3 tools/town/newark/apply_broad_street.py models/newark/newark.glb /tmp/newark-broad.glb
cp /tmp/newark-broad.glb models/newark/newark.glb
```

Then set `bytes` for Newark in `viewer/places.json` to the size of the new file.
The script keeps Broad Street Station and the buildings and surrounding city from the town kit.

The same command adds the Prudential Plaza side windows from prudential_windows.json.
Their exact arrangement is UNVERIFIED.

## North Broad Street and Market Street at Mulberry Street

The same exported street data continues north past Central Avenue toward Broad Street Station,
and east along Market Street across Mulberry Street. It adds roads, curbs, sidewalks, crosswalks,
parking lots, park paths and lawns from the Blender model.
The viewer keeps its existing Broad Street Station, the station crossings, buildings, railway and freeway.
UNVERIFIED: colours, sidewalk widths without mapped data, some lane markings and crosswalks,
tree species, and the positions of existing poles moved onto the rebuilt sidewalks.

## Remaining downtown blocks and Gateway Center

The same command also rebuilds the remaining downtown ground outside earlier street patches
and extends the streets south to Gateway Center and Newark Penn Station.
It replaces five plain southern buildings with detailed buildings covering their full mapped outlines,
and cuts the old plain Penn Station block away from the new station concourse and platforms.
The viewer keeps its existing downtown buildings and earlier street patches.
UNVERIFIED: facade finishes, window arrangements, Penn Station concourse shape, platform canopies,
colours, some lane markings and crosswalks, tree positions and tree species.

## Downtown facades and the complete Gateway buildings

The same command finishes by applying downtown_facades.json.gz with
apply_downtown_facades.py. This replaces 84 downtown buildings, chiefly along Washington Street,
Broad Street and Market Street, with the facades from the Blender model. It adds Two Gateway Center
and the Gateway Three Parking Garage on their full mapped outlines, skyways, planted beds outside
those buildings, and eight buildings near Market Street and Mulberry Street.
The Golden Dome Athletic Center on Washington Street has its gold dome.
UNVERIFIED: facade finishes, window arrangements, storefronts, signs, awnings, skyways,
colours, planted beds, tree positions and tree species.
The Blender model's landscaped slopes at its southern edge are not included in the viewer.

## Newark Penn Station, Edison Place and office lobbies

After the downtown facades, the same command applies penn_station_south.json.gz with
apply_penn_station_south.py. It replaces the Penn Station concourse and railway area with a limestone
Art Deco concourse, level tracks and platforms. It adds streets and five buildings south of Market Street,
including Indigo Residence, First Presbyterian Church and part of Prudential Center, lighter office
lobbies at Gateway Center, and facades on further downtown buildings.
The station's general appearance follows the Wikimedia Commons photograph
"West facade of Newark Penn Station, December 2024.jpg"; the photograph is not included.
UNVERIFIED: exact architectural details, facade finishes, colours, some platform and track arrangements,
model-edge boundaries, tree positions and tree species.

## Newark Penn Station doors and Gateway Center planting

After the Penn Station replacement, the same command applies penn_doors_gateway.json.gz with
apply_penn_doors_gateway.py. It replaces the Penn Station entrance panels with dark bronze and glass doors
with transoms, organizes the track-side wall into different bays, and adds a commuter train and railway
parapets. It also adds trees, planters, benches, lamps and bollards around Gateway Center.
The station's general appearance follows the Wikimedia Commons photograph
"West facade of Newark Penn Station, December 2024.jpg"; the photograph is not included.
UNVERIFIED: exact door and window arrangements, finishes, the train, railway parapets,
and the designs and positions of street furniture and trees.

## Orange Street west of Broad Street Station and downtown paving

After the Penn Station doors and Gateway Center planting, the same command applies
west_orange_street.json.gz with apply_west_orange_street.py. It extends Newark westward
along Orange Street, Boyden Street and James Street, with streets, curbs, sidewalks,
buildings, the railway, the Essex Freeway and trees. It also updates the Penn Station
entrance plaza and Gateway Center paving and makes the Gateway Center tree grates flush.
Placement follows OpenStreetMap, with heights and tree positions guided by USGS 3DEP LiDAR
and the New Jersey 2020 orthophotos; the aerial images are not included.
UNVERIFIED: building uses other than those recorded in OpenStreetMap, facade designs,
finishes, roof details, road widths, equipment, and the exact positions of trees.

## Western Newark yards and the northeastern riverfront

After the Orange Street replacement, the same command applies west_and_northeast.json.gz
with apply_west_and_northeast.py. It extends the viewer farther west along Newark Street,
Orange Street and Sussex Avenue, and replaces the western ground with narrower sidewalks,
planting strips, yards and street trees. It also includes the railway, the Essex Freeway,
and an extension across the Passaic River from northeastern Newark to Harrison.
Placement follows OpenStreetMap, with terrain guided by USGS 3DEP and New Jersey 2020
orthophotos; the aerial images are not included.
UNVERIFIED: residential setbacks, building uses other than those recorded in OpenStreetMap,
estimated building heights, facade designs, finishes, roof details, road and sidewalk widths,
yards, riverbank details, construction-site equipment, and the exact positions of trees.

## Ironbound, northern Broad Street and Colonnade Place

After the western and northeastern replacement, the same command applies
ironbound_broad_north.json.gz with apply_ironbound_broad_north.py. It adds Colonnade Place,
the Ironbound south and east of Penn Station, and northern Broad Street. It also updates
parking-lot landscaping, the Essex parking-lot frontage, the fenced site beside the railway,
and varied facades on selected existing buildings. No new area is added in Harrison.
Placement follows OpenStreetMap, with terrain guided by USGS 3DEP and New Jersey 2020
orthophotos; the aerial images are not included.
UNVERIFIED: estimated building heights, facade designs, finishes, roof details, railway
structure, road and sidewalk widths, yards, and the exact positions of trees and shrubs.

## Penn Station railway, Ironbound and North Ward

After the Ironbound, northern Broad Street and Colonnade Place replacement, the same command
applies railway_northward.json.gz with apply_railway_northward.py. It adds separate rails,
ties, ballast and raised platforms to the railway south of Penn Station, extends the Ironbound
and North Ward, and corrects markings and curb gaps on northern Broad Street. No new area is
added in Harrison. Placement follows OpenStreetMap, with terrain guided by USGS 3DEP and
New Jersey 2020 orthophotos; the aerial images are not included.
UNVERIFIED: estimated building heights, facade designs, finishes, roof details, railway
details, platform dimensions, road and sidewalk widths, yards, and the exact positions of
trees and shrubs.

## Platform details, narrower streets and further Ironbound and North Ward extensions

After the Penn Station railway replacement, the same command applies platforms_streets.json.gz
with apply_platforms_streets.py. It adds platform canopies, shelters, edge stripes, lights and
benches, varies the ground between tracks, narrows residential streets and darkens the asphalt,
and varies buildings and yards. It also extends the Ironbound and North Ward. No new area is
added in Harrison. Placement follows OpenStreetMap, with terrain guided by USGS 3DEP and
New Jersey 2020 orthophotos; the aerial images are not included.
UNVERIFIED: estimated building heights, facade designs, finishes, roof details, platform
furniture, railway details, road and sidewalk widths, yards, and the exact positions of
trees and shrubs.

## Continuous verges, parking details and January 1 neighborhood extensions

After the platform and street changes, the same command applies streets_parking_20270101.json.gz
with apply_streets_parking_20270101.py. It adds continuous grass verges, removes white edge lines
from residential streets, adds trains and railway details south of Penn Station, landscapes parking
lots, varies building facades, and extends the Ironbound southward and the North Ward northward.
No new area is added in Harrison. Placement follows OpenStreetMap, with terrain guided by USGS 3DEP
and New Jersey 2020 orthophotos; the aerial images are not included.
UNVERIFIED: estimated building heights, facade designs, finishes, roof details, trains, railway
details, parking layouts, road and sidewalk widths, yards, and the exact positions of trees and shrubs.

## Roofs, yards and further January 1 neighborhood extensions

After the continuous verges and parking changes, the same command applies roofs_yards_20270101.json.gz
with apply_roofs_yards_20270101.py. It varies roofs, adds yards, shrubs and curbside parked cars,
adds trains and railway details to the northern and western railway, and extends the Ironbound and
the North Ward. No new area is added in Harrison. Placement follows OpenStreetMap, with terrain
guided by USGS 3DEP and New Jersey 2020 orthophotos; the aerial images are not included.
UNVERIFIED: estimated building heights, facade designs, finishes, roof details, trains, railway
details, parked cars, road and sidewalk widths, yards, and the exact positions of trees and shrubs.
