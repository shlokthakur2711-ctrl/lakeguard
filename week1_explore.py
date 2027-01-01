"""
LakeGuard - Week 1: explore Sentinel-2 data for one lake.

Setup (once):
    pip install earthengine-api folium pandas matplotlib

Run:
    python week1_explore.py

Outputs go to ./outputs/<lake name>/
"""

import json
import os
import re
import webbrowser
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import ee
import folium
import matplotlib.pyplot as plt
import pandas as pd

# ---------------- settings ----------------
PROJECT_ID = "lakeguard-519217"

LAKE_NAME = "Hussain Sagar, Hyderabad"     # searched by name (OpenStreetMap)
CENTER = None                        # optional override: [longitude, latitude]
OSM_DETAIL = 0.00003                 # osm: outline simplification in degrees (~3 m); bigger = rougher shape
OUTLINE = "osm"                      # "osm" (falls back to jrc) | "jrc" | "file" | "circle"
OCCURRENCE_MIN = 25                  # jrc: % of time a pixel was water (1984-2021) to count as lake
SEARCH_RADIUS_M = 6000               # jrc: how far from the centre to look for the lake
FILL_HOLES = True                    # jrc: count islands / floating gardens inside the lake as lake
CLOSE_GAPS_M = 150                   # jrc: join lake basins separated by gaps narrower than ~2x this
BOUNDARY_FILE = None                 # file: path to a GeoJSON outline
RADIUS_M = 2200                      # circle: radius around the centre
BUFFER_M = 300                       # ring around the lake included in the images

YEARS = list(range(2019, 2027))
SEASON = ("01-01", "05-01")          # Bellandur: ("01-01", "04-30") · Dal: ("09-15", "11-30")
MAX_CLOUD = 40

WATER_T, VEG_T, BUILT_T = 0.0, 0.3, 0.0
COMPARE_YEAR = None                  # None = latest year

OPEN_MAPS = True
# ------------------------------------------

S2 = "COPERNICUS/S2_SR_HARMONIZED"
DW = "GOOGLE/DYNAMICWORLD/V1"
JRC = "JRC/GSW1_4/GlobalSurfaceWater"
RGB_VIS = {"bands": ["B4", "B3", "B2"], "min": 0.0, "max": 0.3}
MNDWI_VIS = {"bands": ["MNDWI"], "min": -0.5, "max": 0.5,
             "palette": ["8c510a", "f6e8c3", "5ab4ac", "01665e"]}

OUT_DIR = os.path.join("outputs", re.sub(r"[^a-z0-9]+", "_", LAKE_NAME.lower()).strip("_"))


def init_ee():
    try:
        ee.Initialize(project=PROJECT_ID)
    except Exception:
        ee.Authenticate()
        ee.Initialize(project=PROJECT_ID)


def geocode(name):
    params = urlencode({"q": name, "format": "jsonv2", "limit": 1,
                        "polygon_geojson": 1, "polygon_threshold": OSM_DETAIL})
    req = Request("https://nominatim.openstreetmap.org/search?" + params,
                  headers={"User-Agent": "LakeGuard/0.1 (personal noncommercial project)"})
    with urlopen(req, timeout=30) as r:
        results = json.load(r)
    if not results:
        raise SystemExit(f"Place not found: {name!r}. Try adding the city, or set CENTER.")
    best = results[0]
    print("Found:", best.get("display_name"))
    return [float(best["lon"]), float(best["lat"])], best.get("geojson")


def jrc_outline(center):
    point = ee.Geometry.Point(center)
    search = point.buffer(SEARCH_RADIUS_M)
    water = (ee.Image(JRC).select("occurrence").gte(OCCURRENCE_MIN)
             .selfMask().clip(search))
    shapes = water.reduceToVectors(geometry=search, scale=30, geometryType="polygon",
                                   eightConnected=True, maxPixels=1e9, bestEffort=True)
    if shapes.size().getInfo() == 0:
        return None
    merged = shapes.union(10).geometry()
    if CLOSE_GAPS_M:
        merged = merged.buffer(CLOSE_GAPS_M, 10).buffer(-CLOSE_GAPS_M, 10)
    parts = ee.FeatureCollection(merged.geometries().map(
        lambda g: ee.Feature(ee.Geometry(g), {"area_m2": ee.Geometry(g).area(10)})))
    hit = parts.filterBounds(point)
    if hit.size().getInfo() > 0:
        geom = ee.Feature(hit.first()).geometry()
    else:
        geom = ee.Feature(parts.sort("area_m2", False).first()).geometry()
    if FILL_HOLES:
        info = geom.getInfo()
        if info["type"] == "Polygon":
            geom = ee.Geometry.Polygon([info["coordinates"][0]])
    return geom


def load_area():
    center, osm_shape = (CENTER, None) if CENTER else geocode(LAKE_NAME)
    lake = None
    source = "circle"

    if OUTLINE == "file" and BOUNDARY_FILE:
        with open(BOUNDARY_FILE) as f:
            gj = json.load(f)
        geom = gj["features"][0]["geometry"] if gj.get("type") == "FeatureCollection" else gj.get("geometry", gj)
        lake = ee.Geometry(geom)
        source = "file"
    elif OUTLINE == "osm":
        if osm_shape and osm_shape.get("type") in ("Polygon", "MultiPolygon"):
            lake = ee.Geometry(osm_shape)
            source = "osm"
        else:
            print("OpenStreetMap has no outline for this place, using JRC water history instead.")
            lake = jrc_outline(center)
            source = "jrc"
    elif OUTLINE == "jrc":
        lake = jrc_outline(center)
        source = "jrc"
        if lake is None:
            print("No historical water found here, using a circle instead.")

    if lake is None:
        aoi = ee.Geometry.Point(center).buffer(RADIUS_M)
    else:
        aoi = lake.buffer(BUFFER_M)
        center = lake.centroid(1).coordinates().getInfo()
    return lake, aoi, center, (source if lake is not None else "circle")


def mask_clouds(img):
    scl = img.select("SCL")
    bad = scl.eq(1).Or(scl.eq(3)).Or(scl.eq(8)).Or(scl.eq(9)).Or(scl.eq(10))
    return img.updateMask(bad.Not()).divide(10000).copyProperties(img, ["system:time_start"])


def add_indices(img):
    return img.addBands([
        img.normalizedDifference(["B3", "B11"]).rename("MNDWI"),
        img.normalizedDifference(["B8", "B4"]).rename("NDVI"),
        img.normalizedDifference(["B11", "B8"]).rename("NDBI"),
    ])


def yearly_composite(year, aoi):
    col = (ee.ImageCollection(S2)
           .filterBounds(aoi)
           .filterDate(f"{year}-{SEASON[0]}", f"{year}-{SEASON[1]}")
           .filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", MAX_CLOUD))
           .map(mask_clouds))
    n = col.size().getInfo()
    if n == 0:
        return None, 0
    return add_indices(col.median()).clip(aoi), n


def baseline_masks(img):
    water = img.select("MNDWI").gt(WATER_T)
    veg = img.select("NDVI").gt(VEG_T).And(water.Not())
    built = img.select("NDBI").gt(BUILT_T).And(img.select("NDVI").lt(0.2)).And(water.Not())
    return water, veg, built


def area_km2(masks, names, region):
    stack = ee.Image.pixelArea().divide(1e6).multiply(ee.Image.cat(masks).rename(names))
    res = stack.reduceRegion(ee.Reducer.sum(), region, scale=10, maxPixels=1e9).getInfo()
    return {k: round(v or 0, 3) for k, v in res.items()}


def dw_label(year, aoi):
    return (ee.ImageCollection(DW).filterBounds(aoi)
            .filterDate(f"{year}-{SEASON[0]}", f"{year}-{SEASON[1]}")
            .select("label").mode())


def tile_layer(image, vis, name, show=True):
    url = image.getMapId(vis)["tile_fetcher"].url_format
    return folium.TileLayer(tiles=url, attr="Google Earth Engine / Copernicus", name=name,
                            overlay=True, control=True, show=show)


def add_outline(m, lake):
    if lake is not None:
        folium.GeoJson(lake.getInfo(), name="Lake outline",
                       style_function=lambda _: {"color": "yellow", "weight": 2, "fill": False}).add_to(m)


def fit_to(m, aoi):
    ring = aoi.bounds(10).coordinates().getInfo()[0]
    lons = [p[0] for p in ring]
    lats = [p[1] for p in ring]
    m.fit_bounds([[min(lats), min(lons)], [max(lats), max(lons)]])


def save_map(m, filename):
    path = os.path.join(OUT_DIR, filename)
    folium.LayerControl(collapsed=False).add_to(m)
    m.save(path)
    print("Saved", path)
    if OPEN_MAPS:
        webbrowser.open("file://" + os.path.abspath(path))


def compare_map(composites, aoi, lake, center):
    first, last = min(composites), max(composites)
    m = folium.Map(location=[center[1], center[0]], zoom_start=14, tiles=None)
    # extra layers go underneath; untick the true-colour layers to see them
    tile_layer(composites[last], MNDWI_VIS, f"{last} MNDWI (water)").add_to(m)
    jrc = ee.Image(JRC).select("occurrence").clip(aoi)
    tile_layer(jrc, {"min": 0, "max": 100, "palette": ["ffffff", "0000ff"]},
               "JRC water occurrence 1984-2021").add_to(m)
    left = tile_layer(composites[first], RGB_VIS, f"{first} true colour")
    right = tile_layer(composites[last], RGB_VIS, f"{last} true colour")
    left.add_to(m)
    right.add_to(m)
    try:
        from folium.plugins import SideBySideLayers
        SideBySideLayers(layer_left=left, layer_right=right).add_to(m)
    except ImportError:
        pass
    add_outline(m, lake)
    fit_to(m, aoi)
    save_map(m, "map_first_vs_last.html")


def disagreement(composites, aoi, region, lake, center):
    year = COMPARE_YEAR or max(composites)
    img = composites[year]
    water, veg, built = baseline_masks(img)
    base = ee.Image(3).where(built, 2).where(veg, 1).where(water, 0).clip(aoi)
    dwg = dw_label(year, aoi).remap([0, 1, 2, 3, 4, 5, 6, 7, 8], [0, 1, 1, 1, 1, 1, 2, 2, 3]).clip(aoi)

    pair = base.multiply(10).add(dwg).int().rename("pair")
    groups = (ee.Image.pixelArea().divide(1e6).addBands(pair)
              .reduceRegion(ee.Reducer.sum().group(groupField=1, groupName="pair"),
                            region, scale=10, maxPixels=1e9).getInfo()["groups"])
    names = ["water", "vegetation", "built/bare", "other"]
    table = pd.DataFrame(0.0, index=[f"baseline: {n}" for n in names],
                         columns=[f"DW: {n}" for n in names])
    for g in groups:                      # real pixel areas, so km² match area_by_year.csv
        b, d = divmod(int(g["pair"]), 10)
        table.iloc[b, d] += g["sum"]
    table = table.round(3)
    agree = sum(table.iloc[i, i] for i in range(4)) / table.values.sum()
    print(f"\n{year}: baseline and Dynamic World agree on {agree:.0%} of the area (km²):")
    print(table.to_string())
    table.to_csv(os.path.join(OUT_DIR, f"disagreement_table_{year}.csv"))

    layers = {
        "DW says water, baseline does not": (dwg.eq(0).And(base.neq(0)), "2166ac"),
        "Baseline says water, DW does not": (base.eq(0).And(dwg.neq(0)), "d7301f"),
        "Baseline built/bare, DW vegetation": (base.eq(2).And(dwg.eq(1)), "fdae61"),
        "Baseline vegetation, DW built/bare": (base.eq(1).And(dwg.eq(2)), "7b3294"),
    }
    m = folium.Map(location=[center[1], center[0]], zoom_start=15, tiles=None)
    tile_layer(img, RGB_VIS, f"{year} true colour").add_to(m)
    for name, (mask, colour) in layers.items():
        tile_layer(mask.selfMask(), {"palette": [colour]}, name).add_to(m)
    add_outline(m, lake)
    fit_to(m, aoi)
    legend = "".join(
        f'<div><span style="display:inline-block;width:12px;height:12px;background:#{c};'
        f'margin-right:6px"></span>{n}</div>' for n, (_, c) in layers.items())
    m.get_root().html.add_child(folium.Element(
        f'<div style="position:fixed;bottom:20px;left:20px;z-index:9999;background:white;'
        f'padding:10px;border-radius:6px;font:13px sans-serif">'
        f'<b>Disagreement {year}</b>{legend}</div>'))
    save_map(m, f"map_disagreement_{year}.html")


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    init_ee()
    lake, aoi, center, source = load_area()
    region = lake if lake is not None else aoi

    if lake is not None:
        print(f"Lake outline ({source}): {lake.area(1).getInfo() / 1e6:.2f} km²")
        with open(os.path.join(OUT_DIR, "lake_outline.geojson"), "w") as f:
            json.dump({"type": "Feature", "properties": {"name": LAKE_NAME, "outline_source": source},
                       "geometry": lake.getInfo()}, f)
    print(f"Study area: {aoi.area(1).getInfo() / 1e6:.2f} km²")

    composites = {}
    for y in YEARS:
        img, n = yearly_composite(y, aoi)
        print(f"{y}: {n} images" + ("" if img else " (skipped)"))
        if img is not None:
            composites[y] = img
    if not composites:
        print("No images found. Check the place, dates and cloud limit.")
        return

    rows = []
    for y, img in composites.items():
        base = area_km2(list(baseline_masks(img)), ["water", "vegetation", "built_bare"], region)
        dw = dw_label(y, aoi)
        dwa = area_km2([dw.eq(0), dw.eq(6), dw.eq(7)], ["dw_water", "dw_built", "dw_bare"], region)
        rows.append({"year": y, **base, **dwa})
    df = pd.DataFrame(rows).set_index("year")
    print("\nArea by year (km²):")
    print(df.to_string())
    df.to_csv(os.path.join(OUT_DIR, "area_by_year.csv"))

    ax = df[["water", "vegetation", "built_bare"]].plot(marker="o", figsize=(9, 4.5))
    df[["dw_water", "dw_built", "dw_bare"]].plot(ax=ax, linestyle="--", marker="x")
    ax.set_title(f"{LAKE_NAME}: area by class inside the lake (solid = baseline, dashed = Dynamic World)")
    ax.set_ylabel("Area (km²)")
    ax.set_xlabel("Year")
    ax.grid(alpha=0.3)
    plt.tight_layout()
    plt.savefig(os.path.join(OUT_DIR, "area_trend.png"), dpi=150)
    print("Saved", os.path.join(OUT_DIR, "area_trend.png"))

    compare_map(composites, aoi, lake, center)
    disagreement(composites, aoi, region, lake, center)
    plt.show()


if __name__ == "__main__":
    main()