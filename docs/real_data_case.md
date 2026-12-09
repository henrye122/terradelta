# Real Sentinel-2 case: Forlì, April 23 to May 23, 2023

This is a reproducible **surface-water change experiment**, not a measured flood
extent or a validated accuracy result. It compares two original Copernicus Data
Space Sentinel-2 Level-2A SAFE products in tile `T32TQQ`, relative orbit `R022`.
The area of interest is longitude 12.00–12.12° E and latitude 44.18–44.27° N.
The May 2023 [Copernicus EMS activation EMSR664](https://mapping.emergency.copernicus.eu/activations/EMSR664/)
provides event context, not labels for this run.

| Role | Product ID | Acquisition UTC |
|---|---|---|
| Before | `S2A_MSIL2A_20230423T100551_N0510_R022_T32TQQ_20240904T214656.SAFE` | 2023-04-23 10:05:51 |
| After | `S2A_MSIL2A_20230523T100601_N0510_R022_T32TQQ_20240903T225103.SAFE` | 2023-05-23 10:06:01 |

## Observed result

The fixed-threshold C++ run on a 20 m EPSG:32632 grid produced:

| Quantity | Measured value |
|---|---:|
| Analysis cells | 256,452 (497 × 516) |
| Jointly valid cells | 141,392 (55.13%) |
| Invalid cells | 115,060 (44.87%) |
| New-water cells after component filtering | 559 |
| Classified new-water area **inside valid coverage** | **0.2236 km²** |
| New-water share of valid coverage | 0.395% |
| Retained new-water components | 10 |

![Change classes, with gray for invalid coverage](verification/real_data/change_overview.png)

[Before RGB](verification/real_data/before_rgb.png) ·
[After RGB](verification/real_data/after_rgb.png) ·
[GeoTIFF classes](verification/real_data/change_classes.tif) ·
[Full report](verification/real_data/report.json) ·
[Source hashes and processing metadata](verification/real_data/source_manifest.json)

The method first aligns calibrated blue, green, red, near-infrared and SWIR1
bands to the same 20 m grid. It excludes SCL-marked cloud, shadow, cirrus,
snow and uncertain classes, computes NDWI and MNDWI, and classifies pixels
using a fixed MNDWI threshold of 0 and minimum increase of 0.1. New-water
regions need at least five 8-connected pixels. The original SAFE metadata
specifies a `0.0001` scale and `-0.1` reflectance offset. Parameters, SCL
validity, class counts and warnings are in the archived report.

The April 23 cropped SCL had 61.48% accepted pixels; the after scene had
99.8%. Joint validity after alignment and band checks was 55.13%. The pipeline
warned that this is below 70%, and that 418 finite after-scene NDWI values
fell outside [-1, 1] on the common baseline domain. The latter can arise for
negative calibrated reflectance values. It did not silently clamp them.

## What the result can and cannot say

The 0.2236 km² figure is the area selected by **this optical classifier** on
the visible overlap. It is neither the total inundated area nor the area
affected at the flood peak. The images are 30 days apart; the after image is
about six days after the EMS first delineation's 17 May 16:56 UTC radar
observation. Earlier May flooding, changing fields, remaining water and
recession can all influence the net difference. Clouds leave almost 45% of
the grid unmeasured. No independently interpreted coverage/positive labels
were ingested, so precision, recall and IoU are **not available**. Do not
present the SAR delineation as pixelwise truth for this later optical pair.

Selection was documented rather than tuned to maximize the measured area.
The initially proposed May 13 scene had zero locally usable SCL pixels. An
April 28 scene had 32.68% accepted SCL pixels and only 29.90% joint coverage;
its separate exploratory run is retained locally at
`data/historical_apr28_may23/runs/`. The April 23 pair was selected for its
higher local coverage before interpreting the final change map. An inspected
May 8 catalog thumbnail was visibly cloudy; it was not used or assigned a
local validity statistic.

## Reproduce locally on Windows

Run these from the repository root in PowerShell or the x64 Developer Command
Prompt after installing the project as described in the [README](../README.md).
Download both named **original L2A SAFE ZIP products** from
[Copernicus Browser](https://browser.dataspace.copernicus.eu/), extract them
under `data/raw/`, and keep their product XML and `GRANULE` directories intact.
Raw imagery and prepared raster data are intentionally ignored by Git.

```text
.venv\Scripts\python.exe scripts\prepare_public_data.py --recipe configs\forli_apr23_may23.toml --before-safe data\raw\S2A_MSIL2A_20230423T100551_N0510_R022_T32TQQ_20240904T214656.SAFE --after-safe data\raw\S2A_MSIL2A_20230523T100601_N0510_R022_T32TQQ_20240903T225103.SAFE --out data\historical_apr23_may23
.venv\Scripts\python.exe -m terradelta run --config configs\forli_apr23_may23.toml --backend cpp
.venv\Scripts\python.exe -m terradelta run --config configs\forli_apr23_may23.toml --backend python
```

The preparation command requires a fresh destination; if it already exists,
use the prepared `manifest.toml` and run only the last two commands. Each run
creates a timestamped directory under `data/historical_apr23_may23/runs/`.
The archived [prepared manifest](verification/real_data/prepared_manifest.toml)
and [run manifest](verification/real_data/run_manifest.json) record the
configuration and output provenance; the source manifest records SHA-256
hashes of original JP2 files and the cropped inputs. The evidence folder
contains the small reviewable outputs and masks, not the full raw SAFE files.

The Python and Release MSVC C++ runs both reported 0.2236 km². Their
`change_classes.tif` rasters were compared cell by cell: **0 mismatches out
of 256,452**. This verifies backend parity on this pair, not geographic
accuracy. Run `python -m pytest -q` and `python -m ruff check .` after edits.

## Submission and further validation

Commit the source code, config and `docs/verification/real_data/` evidence.
Do not commit `.venv`, ZIPs or extracted SAFE products. In the application,
describe the project as a reproducible, cloud-aware satellite change detector
with a Python reference and C++ engine. Link to this case and explain the
coverage and timing caveat. If a scored flood comparison is required, obtain
an independent EMS vector delineation with its assessed-area metadata, verify
the label meaning and acquisition time, rasterize 0/1/255 coverage on this
grid, and run `terradelta evaluate` as described in [data sources](data_sources.md).

Attribution: **Contains modified Copernicus Sentinel data (2023).** Event
context: European Union, Copernicus Emergency Management Service, EMSR664.
Original provider terms and source metadata remain with the downloaded SAFE
products.
