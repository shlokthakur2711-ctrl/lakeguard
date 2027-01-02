"""
LakeGuard - Week 2: build the training dataset.

For every lake and year it downloads one GeoTIFF with 14 input bands + 1 label band,
applies any hand corrections, cuts 128 x 128 tiles, and saves quick-look images.

Classes:  0 water · 1 vegetation on water · 2 land vegetation · 3 built · 4 bare/drained · 255 ignore

Setup (once):
    pip install earthengine-api numpy rasterio matplotlib pandas

Run:
    python week2_dataset.py

Outputs:
    data/outlines/<lake>.geojson         lake outlines (cached, small: commit these)
    data/raw/<lake>_<year>.tif           downloaded scenes (large: not committed)
    data/tiles/<split>/<lake>_<year>_<n>.npz   training tiles (large: not committed)
    results/week2/labels/<lake>_<year>.png     quick looks to check the labels
    results/week2/tiles.csv, class_counts.csv  dataset summary
"""

import json
import os
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import ee
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio
from matplotlib.colors import ListedColormap
from rasterio.features import rasterize
from rasterio.warp import transform_geom

# ---------------- settings ----------------
PROJECT_ID = "lakeguard-519217"

DRY = ("01-01", "05-01")             # Jan 1 - Apr 30
AUTUMN = ("09-15", "12-01")          # Sep 15 - Nov 30
LAKES = [
    {"key": "bellandur",     "name": "Bellandur Lake, Karnataka", "season": DRY,    "split": "train"},
    {"key": "dal",           "name": "Dal Lake, Srinagar",        "season": AUTUMN, "split": "train"},
    {"key": "vihar",         "name": "Vihar Lake, Mumbai",        "season": DRY,    "split": "train"},
    {"key": "masunda",       "name": "Masunda Lake, Thane",       "season": DRY,    "split": "train"},
    {"key": "hussain_sagar", "name": "Hussain Sagar, Hyderabad",  "season": DRY,    "split": "val"},
    {"key": "powai",         "name": "Powai Lake, Mumbai",        "season": DRY,    "split": "test"},
]
YEARS = [2019, 2021, 2023, 2024, 2026]

BUFFER_M = 500                       # land ring around each lake (context for the model)
OSM_DETAIL = 0.00003                 # outline detail (~3 m)
OCCURRENCE_MIN, SEARCH_RADIUS_M, CLOSE_GAPS_M = 25, 6000, 150   # JRC fallback
MAX_CLOUD = 40
AGREE_MIN = 0.5                      # ignore pixels where Dynamic World's label is not stable in the season

TILE = 128
STRIDE = {"train": 64, "val": 128, "test": 128}   # overlap only for training tiles
MIN_VALID = 0.6                      # keep a tile only if >= 60% of its pixels have image + label

DATA_DIR = "data"
RESULTS_DIR = os.path.join("results", "week2")
# ------------------------------------------

S2 = "COPERNICUS/S2_SR_HARMONIZED"
DW = "GOOGLE/DYNAMICWORLD/V1"
JRC = "JRC/GSW1_4/GlobalSurfaceWater"
S2_BANDS = ["B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B11", "B12"]
INPUT_BANDS = S2_BANDS + ["MNDWI", "NDVI", "NDBI", "LAKE"]
ALL_BANDS = INPUT_BANDS + ["LABEL"]
NODATA = -32768
IGNORE = 255
CLASSES = ["water", "veg_on_water", "land_veg", "built", "bare"]
COLOURS = ["#2166ac", "#35978f", "#4d9221", "#d6604d", "#dfc27d"]


def init_ee():
    try:
        ee.Initialize(project=PROJECT_ID)
    except Exception:
        ee.Authenticate()
        ee.Initialize(project=PROJECT_ID)


# ---------- lake outlines ----------

def geocode(name):
    params = urlencode({"q": name, "format": "jsonv2", "limit": 1,
                        "polygon_geojson": 1, "polygon_threshold": OSM_DETAIL})
    req = Request("https://nominatim.openstreetmap.org/search?" + params,
                  headers={"User-Agent": "LakeGuard/0.2 (personal noncommercial project)"})
    with urlopen(req, timeout=30) as r:
        results = json.load(r)
    time.sleep(1.1)                  # Nominatim allows 1 request per second
    if not results:
        raise SystemExit(f"Place not found: {name!r}")
    best = results[0]
    return [float(best["lon"]), float(best["lat"])], best.get("geojson"), best.get("display_name")


def jrc_outline(center):
    point = ee.Geometry.Point(center)
    search = point.buffer(SEARCH_RADIUS_M)
    water = ee.Image(JRC).select("occurrence").gte(OCCURRENCE_MIN).selfMask().clip(search)
    shapes = water.reduceToVectors(geometry=search, scale=30, geometryType="polygon",
                                   eightConnected=True, maxPixels=1e9, bestEffort=True)
    if shapes.size().getInfo() == 0:
        return None
    merged = shapes.union(10).geometry().buffer(CLOSE_GAPS_M, 10).buffer(-CLOSE_GAPS_M, 10)
    parts = ee.FeatureCollection(merged.geometries().map(
        lambda g: ee.Feature(ee.Geometry(g), {"area_m2": ee.Geometry(g).area(10)})))
    hit = parts.filterBounds(point)
    feat = hit.first() if hit.size().getInfo() > 0 else parts.sort("area_m2", False).first()
    info = ee.Feature(feat).geometry().getInfo()
    if info["type"] == "Polygon":
        info = {"type": "Polygon", "coordinates": [info["coordinates"][0]]}
    return info


def lake_outline(lake):
    """Return the lake outline as GeoJSON geometry (cached in data/outlines/)."""
    path = os.path.join(DATA_DIR, "outlines", f"{lake['key']}.geojson")
    if os.path.exists(path):
        with open(path) as f:
            feat = json.load(f)
        return feat["geometry"], feat["properties"]["outline_source"]
    center, osm_shape, found = geocode(lake["name"])
    print(f"  found: {found}")
    if osm_shape and osm_shape.get("type") in ("Polygon", "MultiPolygon"):
        geom, source = osm_shape, "osm"
    else:
        geom, source = jrc_outline(center), "jrc"
        if geom is None:
            raise SystemExit(f"No outline found for {lake['name']}")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump({"type": "Feature", "geometry": geom,
                   "properties": {"name": lake["name"], "outline_source": source}}, f)
    return geom, source


def utm_epsg(lon, lat):
    zone = int((lon + 180) // 6) + 1
    return f"EPSG:{32600 + zone if lat >= 0 else 32700 + zone}"


# ---------- images and labels ----------

def mask_clouds(img):
    scl = img.select("SCL")
    bad = scl.eq(1).Or(scl.eq(3)).Or(scl.eq(8)).Or(scl.eq(9)).Or(scl.eq(10))
    return img.updateMask(bad.Not())


def s2_composite(aoi, start, end):
    col = (ee.ImageCollection(S2).filterBounds(aoi).filterDate(start, end)
           .filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", MAX_CLOUD)).map(mask_clouds))
    n = col.size().getInfo()
    if n == 0:
        return None, 0
    med = col.select(S2_BANDS).median()
    idx = ee.Image.cat([
        med.normalizedDifference(["B3", "B11"]).rename("MNDWI"),
        med.normalizedDifference(["B8", "B4"]).rename("NDVI"),
        med.normalizedDifference(["B11", "B8"]).rename("NDBI"),
    ]).multiply(10000)
    return med.addBands(idx).round(), n


def dw_labels(aoi, lake_geom, start, end):
    col = ee.ImageCollection(DW).filterBounds(aoi).filterDate(start, end).select("label")
    n = col.size().getInfo()
    if n == 0:
        return None, 0
    mode = col.mode()
    agree = col.map(lambda i: i.eq(mode)).mean()
    inside = ee.Image(0).paint(ee.FeatureCollection([ee.Feature(lake_geom)]), 1)
    veg = mode.gte(1).And(mode.lte(5))          # trees, grass, flooded veg, crops, shrub
    label = (ee.Image(IGNORE)
             .where(mode.eq(0), 0)
             .where(veg.And(inside), 1)
             .where(veg.And(inside.Not()), 2)
             .where(mode.eq(6), 3)
             .where(mode.eq(7), 4)
             .where(agree.lt(AGREE_MIN), IGNORE))
    return label.rename("LABEL"), inside.rename("LAKE")


def download_scene(lake, year, geom, path):
    if os.path.exists(path):
        return "cached"
    lake_geom = ee.Geometry(geom)
    aoi = lake_geom.buffer(BUFFER_M)
    start, end = f"{year}-{lake['season'][0]}", f"{year}-{lake['season'][1]}"
    x, n_s2 = s2_composite(aoi, start, end)
    label, inside = dw_labels(aoi, lake_geom, start, end)
    if x is None or label is None:
        return "no images"
    img = (x.unmask(NODATA)
           .addBands(inside)
           .addBands(label.unmask(IGNORE))
           .clip(aoi).unmask(NODATA).toInt16()
           .select(ALL_BANDS))
    center = lake_geom.centroid(10).coordinates().getInfo()
    url = img.getDownloadURL({"bands": ALL_BANDS, "region": aoi, "scale": 10,
                              "crs": utm_epsg(*center), "format": "GEO_TIFF"})
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with urlopen(url, timeout=600) as r, open(path, "wb") as f:
        f.write(r.read())
    return f"downloaded ({n_s2} images)"


# ---------- local processing ----------

def apply_corrections(y, lake_key, year, crs, transform):
    """Burn hand-drawn fixes from data/corrections/<lake>.geojson into the labels."""
    path = os.path.join(DATA_DIR, "corrections", f"{lake_key}.geojson")
    if not os.path.exists(path):
        return 0
    with open(path) as f:
        fc = json.load(f)
    changed = 0
    for feat in fc.get("features", []):
        props = feat.get("properties") or {}
        years = props.get("years")
        if years and year not in years:
            continue
        geom = transform_geom("EPSG:4326", crs, feat["geometry"])
        mask = rasterize([(geom, 1)], out_shape=y.shape, transform=transform, fill=0).astype(bool)
        y[mask] = int(props["class"])
        changed += int(mask.sum())
    return changed


def cut_tiles(x, y, split, name):
    valid = (x[0] != NODATA) & (y != IGNORE)
    y = np.where(x[0] == NODATA, IGNORE, y).astype(np.uint8)
    h, w = y.shape
    min_keep = MIN_VALID * min(1.0, h * w / (TILE * TILE))   # lower bar for scenes smaller than a tile
    if h < TILE or w < TILE:                     # small lakes: pad up to one tile
        ph, pw = max(0, TILE - h), max(0, TILE - w)
        x = np.pad(x, ((0, 0), (0, ph), (0, pw)), constant_values=NODATA)
        y = np.pad(y, ((0, ph), (0, pw)), constant_values=IGNORE)
        valid = np.pad(valid, ((0, ph), (0, pw)), constant_values=False)
        h, w = y.shape
    out_dir = os.path.join(DATA_DIR, "tiles", split)
    os.makedirs(out_dir, exist_ok=True)
    step = STRIDE[split]
    rows = list(range(0, h - TILE + 1, step)) or [0]
    cols = list(range(0, w - TILE + 1, step)) or [0]
    if rows[-1] != h - TILE:
        rows.append(h - TILE)                    # cover the bottom edge
    if cols[-1] != w - TILE:
        cols.append(w - TILE)                    # cover the right edge
    saved, counts = 0, np.zeros(len(CLASSES), dtype=np.int64)
    for r in rows:
        for c in cols:
            v = valid[r:r + TILE, c:c + TILE]
            if v.mean() < min_keep:
                continue
            yt = y[r:r + TILE, c:c + TILE]
            np.savez_compressed(os.path.join(out_dir, f"{name}_{saved:03d}.npz"),
                                x=x[:, r:r + TILE, c:c + TILE], y=yt, row=r, col=c)
            counts += np.bincount(yt[yt != IGNORE], minlength=len(CLASSES))[:len(CLASSES)]
            saved += 1
    return saved, counts


def quicklook(x, y, lake_mask, title, path):
    rgb = np.stack([x[INPUT_BANDS.index(b)] for b in ("B4", "B3", "B2")], axis=-1).astype(float)
    rgb[rgb == NODATA] = np.nan
    rgb = np.clip(rgb / 3000.0, 0, 1)
    lab = np.ma.masked_where(y == IGNORE, y)
    fig, axes = plt.subplots(1, 2, figsize=(11, 5.5))
    axes[0].imshow(np.nan_to_num(rgb, nan=0.85))
    axes[0].set_title("Sentinel-2 true colour")
    axes[1].imshow(np.full(y.shape, 0.85), cmap="gray", vmin=0, vmax=1)
    axes[1].imshow(lab, cmap=ListedColormap(COLOURS), vmin=-0.5, vmax=len(CLASSES) - 0.5,
                   interpolation="nearest")
    axes[1].set_title("Labels (grey = ignored)")
    for ax in axes:
        ax.contour(lake_mask.astype(float), levels=[0.5], colors="yellow", linewidths=0.8)
        ax.axis("off")
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for c in COLOURS]
    fig.legend(handles, CLASSES, loc="lower center", ncol=len(CLASSES), frameon=False)
    fig.suptitle(title)
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fig.savefig(path, dpi=110)
    plt.close(fig)


# ---------- main ----------

def main():
    init_ee()
    tile_rows, count_rows = [], []
    for lake in LAKES:
        print(f"\n{lake['name']}  [{lake['split']}]")
        geom, source = lake_outline(lake)
        print(f"  outline: {source}")
        for year in YEARS:
            name = f"{lake['key']}_{year}"
            tif = os.path.join(DATA_DIR, "raw", f"{name}.tif")
            status = download_scene(lake, year, geom, tif)
            print(f"  {year}: {status}")
            if not os.path.exists(tif):
                continue
            with rasterio.open(tif) as src:
                arr = src.read()
                crs, transform = src.crs.to_string(), src.transform
            x = arr[:len(INPUT_BANDS)].astype(np.int16)
            y = arr[len(INPUT_BANDS)].astype(np.int16)
            y = np.where((y < 0) | (y > len(CLASSES) - 1), IGNORE, y).astype(np.uint8)
            fixed = apply_corrections(y, lake["key"], year, crs, transform)
            lake_mask = x[INPUT_BANDS.index("LAKE")] == 1
            quicklook(x, y, lake_mask, f"{lake['name']} · {year}",
                      os.path.join(RESULTS_DIR, "labels", f"{name}.png"))
            n_tiles, counts = cut_tiles(x, y, lake["split"], name)
            has_img = x[0] != NODATA             # pixels inside the study area (not the box corners)
            ignored = float(((y == IGNORE) & has_img).sum() / max(1, has_img.sum()))
            print(f"        {n_tiles} tiles · {ignored:.0%} of the study area ignored" + (f" · {fixed} px corrected" if fixed else ""))
            tile_rows.append({"lake": lake["key"], "year": year, "split": lake["split"],
                              "tiles": n_tiles, "ignored_pct": round(100 * ignored, 1),
                              "corrected_px": fixed})
            count_rows.append({"split": lake["split"], **dict(zip(CLASSES, counts.tolist()))})

    os.makedirs(RESULTS_DIR, exist_ok=True)
    tiles = pd.DataFrame(tile_rows)
    tiles.to_csv(os.path.join(RESULTS_DIR, "tiles.csv"), index=False)
    counts = pd.DataFrame(count_rows).groupby("split").sum()
    counts.to_csv(os.path.join(RESULTS_DIR, "class_counts.csv"))
    print("\nTiles per split:")
    print(tiles.groupby("split")["tiles"].sum().to_string())
    print("\nLabelled pixels per class (share of each split):")
    print((counts.div(counts.sum(axis=1), axis=0) * 100).round(1).to_string())
    os.makedirs(os.path.join(DATA_DIR, "tiles"), exist_ok=True)
    with open(os.path.join(DATA_DIR, "tiles", "bands.json"), "w") as f:
        json.dump({"input_bands": INPUT_BANDS, "classes": CLASSES, "ignore": IGNORE,
                   "nodata": NODATA, "tile": TILE}, f, indent=1)


if __name__ == "__main__":
    main()
