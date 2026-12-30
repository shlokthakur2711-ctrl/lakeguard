# LakeGuard

**Tracking lake water area and flagging possible encroachment from space**, using free Sentinel-2 satellite imagery, Google Earth Engine and machine learning.

> Status: **Week 1 of 8 complete** (data exploration and baseline). ML model and web app in progress. See the [roadmap](#roadmap).

---

## The problem

Many Indian city lakes are shrinking as land around and inside them is filled and built on. One study of Bengaluru's lakes cites earlier research estimating that [98% of the city's lakes are encroached](https://ruralindiaonline.org/as/library/resource/urbanization-and-seasonal-effects-on-the-lake-ecosystem-dynamics-from-2002-to-2022-in-bengaluru-south-india/), and a Karnataka legislature committee reported [1,14,988 properties in lake buffer zones](https://www.deccanherald.com/amp/story/india%2Fkarnataka%2Fbengaluru%2Fwater-bodies-rajakaluve-lands-worth-2093879) within Bengaluru city limits.

Most monitoring is manual. Free satellite images cover every lake every few days, but a raw image cannot tell **encroachment** apart from things that only look like it: a lake drained for desilting, weeds covering the water, or seasonal drying.

**LakeGuard's goal:** find each lake's real outline automatically, measure what is inside it year by year, and raise an alert only when lake area turns into built or filled land.

---

## What works so far (Week 1)

- **Find any lake by name** (OpenStreetMap search) and get its **outline automatically**: OpenStreetMap's outline first, or one built from 38 years of water history (JRC Global Surface Water) when OSM has none.
- **Yearly cloud-free composites** from Sentinel-2 (10 m pixels) for a chosen season, 2019–2026.
- **Baseline classification** with spectral indices: water (MNDWI), vegetation (NDVI), built/bare (NDBI).
- **Comparison with Google's Dynamic World** land-cover labels, including a pixel-by-pixel disagreement map.
- **Outputs per lake:** area-by-year table, trend chart, before/after slider map, disagreement map, lake outline (GeoJSON).

---

## Results

Two very different lakes, both analysed inside their OpenStreetMap outlines.

### Bellandur Lake, Bengaluru (3.15 km², dry season Jan–Apr)

![Bellandur area by class, 2019–2026](results/week1/bellandur/area_trend.png)

- **2019:** the lake was largely covered in weeds (2.49 km² vegetation).
- **2020–2021:** open water fell from 1.33 to 0.06 km² as the lake was **drained for desilting**.
- **2024 and 2026:** bare lakebed peaks (Dynamic World 0.56 and 0.29 km²) during desilting work; vegetation regrew in 2025.
- **Built area stayed at 0.02–0.07 km² every year**, so there is no sign of new buildings inside the lake.
- **Lesson:** a naive system would flag the drained lakebed as encroachment. LakeGuard needs a separate *bare/drained* class and rules over time.

### Dal Lake, Srinagar (14.46 km², autumn Sep–Nov)

![Dal area by class, 2019–2026](results/week1/dal_lake_srinagar/area_trend.png)

- **Open water rose from ~7 km² (2019) to ~11.5 km² (2023–2025)** while vegetation on the lake fell from 5.6 to 1.3 km²: weeds and floating vegetation trading places with water, not the lake growing.
- **Built area stayed at 0.40–0.51 km² every year** (houseboats, hamlets, jetties): stable, no sign of new building.
- **Lesson:** vegetation *on* the lake must be kept separate from land vegetation, or weeds look like land.

### Baseline vs Dynamic World (2026)

| Lake | Agreement | Main disagreement |
|---|---|---|
| Bellandur | 71% | Dry grass and patchy ground on the drained lakebed |
| Dal | 90% | A large weed patch in the northern basin |

Simple thresholds cannot handle both lakes, which is why the next step is a trained segmentation model. Full notes, failed attempts and decisions are in [EXPERIMENTS.md](EXPERIMENTS.md).

---

## How it works

```
Lake name ─► OpenStreetMap search ─► lake outline (OSM, or JRC water history as fallback)
                                         │
Sentinel-2 images (season, per year) ────┤──► cloud mask ─► median composite ─► MNDWI / NDVI / NDBI
                                         │
                                         └──► area of water, vegetation, built/bare inside the outline
                                                       │
                              Dynamic World labels ────┴──► agreement table + disagreement map
```

---

## Run it yourself

**1. Earth Engine access (free for noncommercial use)**
Create a Google Cloud project, register it for noncommercial Earth Engine use (Community tier) and enable the Earth Engine API.

**2. Install**
```bash
pip install -r requirements.txt
```

**3. Configure** the settings at the top of `week1_explore.py`:
```python
PROJECT_ID = "your-cloud-project-id"
LAKE_NAME  = "Bellandur Lake, Karnataka"
OUTLINE    = "osm"                  # "osm" (falls back to jrc) | "jrc" | "file" | "circle"
SEASON     = ("01-01", "04-30")     # pick a clear, snow-free season for the region
```

**4. Run**
```bash
python week1_explore.py
```
The first run opens a browser to sign in to Earth Engine. Results are saved in `outputs/<lake name>/`, and both maps open in your browser.

---

## Repository structure

```
lakeguard/
├── week1_explore.py      # Week 1: outlines, composites, baseline, Dynamic World comparison
├── EXPERIMENTS.md        # experiment log: what was tried, results, decisions
├── requirements.txt
└── results/
    └── week1/
        ├── bellandur/            # area table, chart, maps, outline
        └── dal_lake_srinagar/
```

---

## Roadmap

- [x] **Week 1:** explore data, automatic lake outlines, baseline thresholds, Bellandur + Dal
- [ ] **Week 2:** training dataset with 5 classes (water · vegetation on water · land vegetation · built · bare/drained), split by lake
- [ ] **Week 3:** models: thresholds vs Random Forest vs U-Net
- [ ] **Week 4:** encroachment detection: buffer zones, persistence over time, false-alarm rules
- [ ] **Week 5:** FastAPI backend
- [ ] **Week 6:** Next.js web app (map, before/after slider, timeline, alerts)
- [ ] **Week 7:** signed evidence reports, Docker, deployment
- [ ] **Week 8:** evaluation on unseen lakes, demo

---

## Limitations

- **10 m pixels:** small structures near the shoreline can be missed; changes of a few hundred m² or more are reliable.
- **Outlines are only as good as their source:** water-history outlines miss lakes that were weed-covered for years (Bellandur's JRC outline covered less than half the lake).
- **Seasons matter:** weeds, drying and snow change what the lake looks like, so each lake needs a consistent season.
- **Not legal evidence:** alerts are leads for checking on the ground, not proof of encroachment.

---

## Data sources

- **Sentinel-2 Level-2A**: Copernicus / European Space Agency, via Google Earth Engine
- **Dynamic World V1**: Google and World Resources Institute
- **JRC Global Surface Water v1.4**: European Commission Joint Research Centre / Google
- **Lake search and outlines**: © OpenStreetMap contributors (Nominatim), ODbL

Earth Engine is used under its free noncommercial terms. This is a personal, noncommercial project.

---

## Author

**Shlok Thakur** · [GitHub](https://github.com/shlokthakur2711-ctrl)
