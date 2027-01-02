# Experiment log

What I tried, what happened, and what I decided. Newest entries at the bottom of each week.

**Data:** Sentinel-2 L2A (`COPERNICUS/S2_SR_HARMONIZED`), Dynamic World V1, JRC Global Surface Water v1.4, via Google Earth Engine.
**Code:** `week1_explore.py`
**Results:** `results/week1/<lake>/` (copied from `outputs/<lake>/`)

---

## Week 1 · Explore the data

### 2026-12-30 · Baseline thresholds on Bellandur (circle)

**Setup:** circle 2.2 km around Bellandur, dry season (Jan–Apr) 2019–2026.
Baseline rules: MNDWI > 0 = water, NDVI > 0.3 = vegetation, NDBI > 0 and NDVI < 0.2 = built/bare.
Results: [area_by_year.csv](results/week1/bellandur/area_by_year.csv), [chart](results/week1/bellandur/area_trend.png)

**Findings**
- Water (Dynamic World) fell from 1.4 km² (2019) to 0.1 km² (2021): lake drained for desilting, not encroachment.
- Study circle (~15 km²) includes the airport and city, so vegetation/built numbers are mostly not the lake.
- Disagreement map: baseline misses water at lake edges; drained lakebed shows as built/bare (false-alarm risk).
- Purple areas (baseline vegetation, DW built) are urban trees: a definition difference, not a real error.
- 2024 built/bare spike (~5 km²) is likely the active desilting stage. To check in Google Earth.

### 2026-12-30 · Water threshold test (Bellandur)

**Tried:** WATER_T = -0.1 instead of 0.0.
**Result:** lake-edge misses not fixed; more false water on city rooftops and shadows.
**Decision:** reverted to 0.0. A single threshold can't fix both problems → train a model in Week 3.

### 2026-12-30 · Lake outline from water history

**Change:** replaced the circle with an automatic outline: find the lake by name (OpenStreetMap search),
take JRC pixels that were water ≥ 25% of the time (1984–2021), join basins separated by gaps < ~300 m
(CLOSE_GAPS_M = 150), keep the shape at the lake's location, fill islands.
**First try:** Dal outline covered only one basin (~1 km). Basins are split by floating gardens and roads.
**Fix:** merge all nearby water pieces and close narrow gaps → whole lake captured.

### 2026-12-30 · Dal Lake (JRC outline, OCCURRENCE_MIN = 25, CLOSE_GAPS_M = 150)

**Setup:** autumn (Sep 15–Nov 30) 2019–2026; winter avoided because of snow and ice.
Results: [area_by_year.csv](results/week1/dal_lake_srinagar/area_by_year.csv), [chart](results/week1/dal_lake_srinagar/area_trend.png), [disagreement table](results/week1/dal_lake_srinagar/disagreement_table_2026.csv)

**Findings**
- Outline: ~13.7 km² (open-water basins; western floating gardens excluded). *Corrected, see note below.*
- 2026: baseline vs Dynamic World agree on 92% of the lake.
- Main disagreement: ~0.72 km² baseline water / DW vegetation, a large patch in the northern basin → likely weeds on the water. To check in Google Earth.
- Very little built/bare inside (~0.2 km²) → houseboats, jetties, hamlets.
- Water area trend 2019–2026: see the OSM-outline entry below.

### 2026-12-30 · Bellandur with a lake outline (Jan–Apr)

**JRC outline (OCCURRENCE_MIN = 25): 1.53 km²**, less than half the lake (~3.6 km²). Bellandur was
weed-covered for years, so JRC rarely saw open water there. Rejected.

**OSM outline: 3.15 km²** (study area with 300 m ring: 6.85 km²). Follows the real lake edge and
includes the south-western wetlands. ✅ Using this for Bellandur.
Results: [area_by_year.csv](results/week1/bellandur/area_by_year.csv), [chart](results/week1/bellandur/area_trend.png), [disagreement table](results/week1/bellandur/disagreement_table_2026.csv)

**Findings (inside the OSM outline)**
- 2019: vegetation 2.49 km², DW water 1.33 km² → lake largely weed-covered.
- DW water 1.33 (2019) → 0.06 (2021) → 0.63 (2023) → 0.57 km² (2026): drained for desilting, partly refilled.
- Bare peaks in 2024 (baseline built/bare 0.93, DW bare 0.56 km²) and again in 2026 (0.49 / 0.29) → desilting phases.
- 2025: vegetation back to 2.50 km², bare ≈ 0 → regrowth on the drained bed.
- DW built stays 0.016–0.068 km² every year → no sign of new buildings inside the lake.
- 2026 agreement with DW: 71% (Dal: 92%). Main disagreements: ~0.34 km² baseline "other" vs DW vegetation
  (dry grass between thresholds) and ~0.22 km² baseline built/bare vs DW vegetation (patchy dry ground).

**Lesson:** water-history outlines fail for weed-covered lakes → use OSM when available, JRC as fallback,
and let users draw or correct outlines in the app.

### 2026-12-30 · Dal Lake with OSM outline (Sep 15–Nov 30)

**OSM outline: 14.46 km²** (study area 23.84 km²), vs ~13.7 km² with the JRC outline. Similar basins, slightly
different edges. ✅ Using OSM for both lakes, so the method is the same everywhere.
Clear images every year: 18–30.

**Water trend 2019–2026 (inside the OSM outline, km²)**

| Year | Baseline water | Baseline vegetation | DW water | DW built |
|---|---|---|---|---|
| 2019 | 8.41 | 5.64 | 6.99 | 0.51 |
| 2021 | 10.45 | 3.61 | 9.64 | 0.40 |
| 2023 | 12.81 | 1.26 | 11.31 | 0.46 |
| 2025 | 11.95 | 2.09 | 11.46 | 0.43 |
| 2026 | 10.77 | 3.28 | 10.26 | 0.48 |

**Findings**
- Open water grew from ~7 km² (2019) to ~11.5 km² (2023–2025) as vegetation on the lake fell from 5.6 to 1.3 km².
  Water and vegetation swap with each other, so this looks like weed growth and removal, not the lake getting bigger
  or smaller. To check in Google Earth for 2019 vs 2023.
- 2026: vegetation back up to 3.3 km² → weeds returning.
- DW built stays 0.40–0.51 km² every year → houseboats, hamlets and jetties are stable; no sign of new building.
- DW bare is 0 every year → no drained or dug lakebed, unlike Bellandur.
- 2026 agreement with DW: 90%. Main disagreement still ~0.75 km² baseline water / DW vegetation (weed patch, northern basin).

### 2026-12-31 · Hussain Sagar, Hyderabad (control lake)

**Setup:** OSM-first outline, ~4.53 km² _(confirm from the "Lake outline" line)_; season Jan 1 – Apr 30, 2019–2026
(same season as Bellandur; first run used a Jan–Feb season and gave slightly different numbers).
Results: [area_by_year.csv](results/week1/hussain_sagar/area_by_year.csv), [chart](results/week1/hussain_sagar/area_trend.png), [disagreement table](results/week1/hussain_sagar/disagreement_table_2026.csv)

**Findings**
- Water steady every year: baseline _(min–max)_ km², DW _(min–max)_ km² (2026: 4.21 / 4.37 km²).
- DW built ~0.01 km² (island and edges), DW bare 0 → no drained bed, no sign of building.
- Vegetation: _(2019 value)_ → 0.25 km² (2026), plants along the edges.
- 2026 agreement with DW: 96%, the highest of the three lakes (mostly open water).
- **Role:** stable control lake. LakeGuard should raise almost no alerts here.

### 2026-12-31 · Correction: disagreement-table areas

The disagreement tables counted pixels × 100 m². In Earth Engine's default lat/long grid, a "10 m" pixel is
narrower east–west away from the equator (width × cos(latitude)), so those km² were too large:
~3% for Bellandur (13°N), ~5% for Hussain Sagar (17°N), ~20% for Dal (34°N).
Found because Hussain Sagar's table showed 4.40 km² water vs 4.18 km² in area_by_year.csv.
**Fix:** the table now sums real pixel areas (`ee.Image.pixelArea()` grouped by class pair).
Agreement percentages, area_by_year.csv and outline sizes were not affected. Dal's JRC outline size
(estimated from its table) is corrected from 16.6 to ~13.7 km², and the disagreement km² above are corrected.
Rerun all three lakes after the fix (2027-01-01): each table's rows now add up to the area table and the outline size. ✅

### Google Earth checks (historical imagery)

- **Bellandur, 29 Feb 2024:** central basin full of water with a weed fringe; no dug ground here →
  the 2024 bare land is in other sections. To find with a `COMPARE_YEAR = 2024` map.
- **Bellandur, 30 May 2026:** drained lakebed with dense machine/truck tracks, weed cover left in the
  north-east, no buildings → confirms desilting, not encroachment. ✅
- **Bellandur, new finding:** large construction site on the east shore, next to the lake. To measure the
  distance from the shoreline and find when it started → test case for buffer-zone alerts (Week 4).
- **Dal, near Nishat Garden, 15 Feb 2026:** straight-edged green plots on the water (floating gardens or managed
  reed beds) next to open water; settlements and gardens on the western side. Vegetation on water here
  is man-made plots, not weeds.
- **Dal, northern basin:** Google Earth has high-resolution history only from 2022 (no 2019 image).
  Compared _(2023 Feb)_ vs _(2026 Feb)_: **less** green on the water in 2026.
  This does **not** match my data (vegetation 1.26 km² in 2023 → 3.28 km² in 2026). Likely reason:
  the Google Earth images are from winter, when weeds die back, while my data uses Sep–Nov.
  To recheck with images closer to autumn, if available.

### Comparison so far

| | Bellandur | Dal | Hussain Sagar |
|---|---|---|---|
| Main confusion | Drained lakebed looks built/bare | Weeds on water: water vs vegetation | Little: mostly open water |
| Lake outline | OSM, 3.15 km² | OSM, 14.46 km² (JRC ~13.7) | ~4.53 km² |
| Agreement with DW (2026) | 71% | 90% | 96% |
| False-alarm risk | High | Lower | Lowest (control lake) |
| What it needs | "Bare/drained" class + time rules | "Vegetation on water" class | Should produce no alerts |

### Decisions for Week 2

- Use 5 classes: water · vegetation on water · land vegetation · built · bare/drained.
- Vegetation inside the lake outline = "vegetation on water"; outside = "land vegetation". Weeds ≠ encroachment.
- Only built or filled land inside the lake or buffer counts as possible encroachment.
- Split training data by lake, not by tile, so the test lake is never seen in training.
- Outlines: OSM first, JRC as fallback; record which one each lake uses.

### 2027-01-01 · More detailed OSM outlines

OSM outlines were requested simplified to ~20 m (`polygon_threshold` 0.0002), which gave spiky edges on Powai.
Now ~3 m (`OSM_DETAIL = 0.00003`). Powai's area barely changed (1.79 → 1.78 km²; spikes in and out cancelled),
but edges now follow the shore. To do: rerun Bellandur, Dal and Hussain Sagar for consistency.

### 2027-01-01 · Powai Lake, Mumbai (test lake)

**Setup:** OSM outline ~1.78 km² (detailed); season Jan 1 – Apr 30, 2019–2026.
Results: [area_by_year.csv](results/week1/powai/area_by_year.csv), [chart](results/week1/powai/area_trend.png), [disagreement table](results/week1/powai/disagreement_table_2026.csv)

**Findings**
- Water and vegetation swap year to year (vegetation 0.41–0.79 km², baseline water 0.98–1.38 km²,
  DW water 1.24–1.52 km²) → floating weeds covering/uncovering water, no long-term trend.
- DW built 0.02–0.03 km², DW bare 0 every year → no filling or building inside the lake.
- 2026 agreement with DW: 88%. Main disagreement 0.18 km² baseline vegetation / DW water (weedy margins).
- **Role:** test lake (never used in training). Weed swings make it a good false-alarm test.

### 2027-01-01 · Vihar Lake, Mumbai (control lake)

**Setup:** OSM outline 4.78 km² (islands excluded as land); season Jan 1 – Apr 30, 2019–2026; 22–28 images/year.
Results: [area_by_year.csv](results/week1/vihar/area_by_year.csv), [chart](results/week1/vihar/area_trend.png), [disagreement table](results/week1/vihar/disagreement_table_2026.csv)

**Findings**
- DW water steady: 4.33–4.58 km² (2020–2026 ≈ 4.5 km²). DW built and bare ≈ 0 every year.
- 2019: lower water (baseline 3.82, DW 4.33 km²) and baseline built/bare 0.24 km² while DW built = 0
  → likely lower water level exposing the shore; baseline mislabels exposed shoreline as built/bare.
- 2026 agreement with DW: 96%.
- **Role:** second control lake (protected reservoir in a national park). Should produce no alerts.
- Note: OSM leaves islands out of the outline, so a structure on an island would count as outside the lake.

### 2027-01-02 · Masunda Lake (Talao Pali), Thane (small lake)

**Setup:** searched as "Talao Pali, Thane"; OSM outline 0.07 km² (~740 pixels); season Jan 1 – Apr 30, 2019–2026.
Results: [area_by_year.csv](results/week1/masunda/area_by_year.csv), [chart](results/week1/masunda/area_trend.png), [disagreement table](results/week1/masunda/disagreement_table_2026.csv)

**Findings**
- DW water steady: 0.069–0.073 km². DW built 0.001–0.004 km² (10–40 edge pixels), DW bare 0.
- 2019: slightly less water (baseline 0.059 km²) and more built/bare (0.006 km²) → likely lower water level; ~60 pixels.
- 2026 agreement with DW: 88%; all disagreement is at the edges (~0.009 km², <100 pixels).
- ~100 of ~740 pixels sit on the shoreline, so mixed pixels strongly affect small lakes.
- **Decision for Week 4:** alerts need a minimum area, so a few edge pixels can't trigger one.
- **Role:** small-lake case in training.

### 2027-01-02 · Dataset split for Week 2

| Set | Lakes | Why |
|---|---|---|
| Train | Bellandur, Dal, Vihar, Masunda | Drained lakebed, weeds, clean reservoir, small lake |
| Validation | Hussain Sagar | Tune the model during training |
| Test | Powai | Never seen in training; weeds and urban edges |

## Week 2 · Training dataset

### 2027-01-02 · First dataset build (week2_dataset.py)

**Setup:** 6 lakes × 5 years (2019, 2021, 2023, 2024, 2026); 500 m ring around each lake;
14 input bands (10 Sentinel-2 bands, MNDWI, NDVI, NDBI, inside-lake mask); labels from Dynamic World
(season mode), 5 classes; pixels ignored where DW gave the same label < 50% of the season.
128 × 128 tiles, overlapping (stride 64) for training only.
Results: [tiles.csv](results/week2/tiles.csv), [class_counts.csv](results/week2/class_counts.csv), quick looks in `results/week2/labels/`

**Tiles:** train 571 · validation 31 · test 34.

**Ignored share of the study area:** 0–5% (Masunda, Hussain Sagar, Vihar), 4–7% (Powai),
6–13% (Bellandur, changing lakebed), 4–22% (Dal; 2021 highest, weeds and water swapping in the season).
First report counted the empty corners of the download box too (20–50%); fixed.

**Class balance (share of labelled pixels)**

| Split | Water | Veg on water | Land veg | Built | Bare |
|---|---|---|---|---|---|
| Train | 41.2 | 12.5 | 23.4 | 22.1 | 0.8 |
| Validation | 54.1 | 0.6 | 4.5 | 40.7 | 0.1 |
| Test | 25.6 | 6.3 | 12.4 | 55.7 | 0.0 |

**Findings and decisions for Week 3**
- Bare/drained is very rare (0.8% of training, almost all from Bellandur) → use class weights and report accuracy per class.
- Test and validation are dominated by the city around the lakes (built 41–56%) → also report results inside the lake + buffer only.
- Validation has very little vegetation on water (0.6%) → that class will be judged mainly on the test lake.
- Label check (quick looks): Dal 2019 weed mats → veg on water ✅; Powai 2026 weedy margins ✅;
  Bellandur 2024 dug centre → bare ✅, but dry grass on the drained bed → "veg on water" (DW sees grass).
  Harmless for alerts (still lake, not land) → class 1 really means "vegetation inside the lake".
  No hand corrections for now.