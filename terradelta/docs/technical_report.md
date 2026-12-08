# TerraDelta • Technical report

## Abstract

TerraDelta uses paired optical observations to estimate the visible extent of newly inundated surface water. A common projected grid, common observation domain and shared threshold make pixel counts and before/after decisions interpretable. The Python reference recovered all 768 newly inundated pixels in a 96×96 seeded fixture after five-pixel component filtering. All three tested detector variants produced one isolated false positive before filtering. Python numerical processing took a median 1.166 seconds at 2048×2048 on the recorded Windows machine. The synthetic experiment establishes arithmetic and decision behavior for this fixture. File-level integration, optimized native timings and historical event accuracy await execution with the required dependencies and data.

## Question and measurement target

A post-flood image includes permanent rivers, flooded land, dry terrain and places hidden by cloud. A count of all post-event water would include the river. The target here is an observable conversion from non-water in the earlier acquisition to water in the later one. The timestamps bracket an interval; the detector cannot identify when within that interval a change happened. Its projected area estimate applies only to the common valid domain. Parts of a real flood can be invisible at both times.

The operational output is a six-class raster. Persistent and receded water provide context for interpretation, while ambiguous candidates identify marginal threshold crossings and segments removed by spatial filtering. This makes it possible to inspect where the region rule altered the scientific result. Invalid pixels carry a distinct code through raster export and evaluation.

## Methods

The geospatial layer projects and intersects all required band footprints and any user AOI. Inward snapping selects whole cells at the configured resolution. The default 20 m grid matches the nominal SWIR1 resolution. Each input declares its calibration in the manifest. The source mask and native nodata are applied before bilinear interpolation. A support image estimates how much of the interpolation kernel is valid, and partially supported locations are rejected. Reference classes use nearest-neighbor alignment. This matters near cloud edges, where even one bright sample can change the spectral ratio. [Sentinel-2 bands](https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/UserGuides/Sentinel2BandsComposites.html) · [Rasterio](https://rasterio.readthedocs.io/)

The normalized differences compare green reflectance to near-IR or SWIR1. Subtraction measures spectral contrast and division by their sum scales it. The fixed detector uses MNDWI>0 for water and requires an increase of at least 0.10 on a crossing. The baseline substitutes NDWI>0 and uses no minimum increase. A second MNDWI variant selects a shared threshold using the pooled histogram. It maximizes between-class variance over the available bin boundaries. Exact integer comparisons resolve equal maxima reproducibly. Finite out-of-range values are counted and classified with the resulting threshold. [NASA MNDWI overview](https://science.data.nasa.gov/disasters/data-gallery/sentinel-2-mndwi)

A breadth-first scan groups candidates with eight-connectivity. Keeping at least five pixels corresponds to 2,000 m² on this grid. Optional morphology defaults off. If it is enabled, the last intersection with temporal eligibility prevents a filled gap from manufacturing a newly inundated observation. Bounding boxes and region counts are exported for manual inspection. Projected pixel area comes from the determinant of the affine linear part. A full area estimate multiplies the cell count by that area and reports unobserved area separately.

The serial C++17 implementation shares the Python input and output contract. Bindings copy checked arrays before releasing the GIL. Python supplies a readable executable specification and a fallback for systems without a compiler. The benchmarking protocol includes binding and copy overhead in numerical timings and measures the complete production pipeline separately. [pybind11](https://pybind11.readthedocs.io/)

## Data and experiment design

The verified dataset is synthetic. Independent geometric rules first define a permanent vertical water body, a rectangular extension, a patch that recedes and stable land. The extension covers rows 24 through 71 and columns 32 through 47, inclusive. Its area is known before generating any spectral values. A separate observation model assigns wet or dry spectra and adds reproducible noise using seed 4107. One post-event dry pixel is deliberately given the spectrum of water. A cloud block and one missing pixel exercise the common mask. Geographic coordinates in the demo are illustrative.

Exact, noise-free fixtures check decision boundaries independently of the noisy example. Tests exercise zero denominators, finite outliers, missing values, histogram ties, diagonal contact and invalid morphology neighbors. A separate exact-arithmetic oracle enumerates 1,024 small five-bin histograms. Manifests and SAFE calibration parsing were also tested without external data. File-level tests are included for reprojection, mixed resolutions, partial footprints, categorical references, GeoTIFF metadata, strict JSON and end-to-end predictions.

The three methods use identical valid pixels. Baseline thresholds, minimum delta and component size were declared without fitting the synthetic labels. Each method has an unfiltered variant and a filtered variant. Predictions are compared with the independently specified new-water geometry. The post-water evaluation branch selects a different target when the reference explicitly describes all water. Unknown observations have no contribution to any of the four confusion counts.

## Results

The common numerical domain contained 9,119 of 9,216 pixels (98.95%). Of those, 768 were reference positives, a prevalence of 8.42%. The fixed MNDWI output recorded 7,438 stable non-water, 768 persistent, 768 new, 144 receded and one ambiguous pixel. Ninety-seven additional pixels were invalid. The retained flood region accounts for 307,200 m². Its bounding box matches the geometric construction exactly. All masks and metrics below were obtained from actual in-memory reference execution.

| Method | T | Spatial filter | TP | TN | FP | FN | F1 | IoU |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| NDWI fixed | 0 | Off | 768 | 8,350 | 1 | 0 | 0.99935 | 0.99870 |
| MNDWI fixed | 0 | Off | 768 | 8,350 | 1 | 0 | 0.99935 | 0.99870 |
| MNDWI pooled Otsu | −0.265625 | Off | 768 | 8,350 | 1 | 0 | 0.99935 | 0.99870 |
| NDWI fixed | 0 | Five pixels | 768 | 8,351 | 0 | 0 | 1.00000 | 1.00000 |
| MNDWI fixed | 0 | Five pixels | 768 | 8,351 | 0 | 0 | 1.00000 | 1.00000 |
| MNDWI pooled Otsu | −0.265625 | Five pixels | 768 | 8,351 | 0 | 0 | 1.00000 | 1.00000 |

All methods separate the deliberately distinct wet and dry spectra. The unfiltered error is the single spectral impostor. Removing it changes signed area error from +400 m² to zero. A true isolated flooded pixel would be removed by the same rule. The ablation therefore demonstrates the rule's behavior without establishing five pixels as a universally appropriate cutoff. Accuracy alone would also be misleading: predicting dry everywhere would already classify over 91% of the evaluated pixels correctly.

![Observed before, after and classified arrays](verification/synthetic_reference.png)

## Performance

The partial performance experiment generated the same seeded geometry at larger sizes, prepared the arrays once, warmed the Python reference once at each size and timed five repetitions. Each repetition included four index maps, common validity, pooled histogram counting, temporal classification, BFS and region filtering. Input preparation, file I/O and plotting were outside the clock. Median absolute deviation (MAD) summarizes within-run spread.

| Square grid | Python core median | MAD | Million pixels/s |
|---|---:|---:|---:|
| 512×512 | 0.0649 s | 0.0007 s | 4.04 |
| 1024×1024 | 0.2825 s | 0.0033 s | 3.71 |
| 2048×2048 | 1.1657 s | 0.0108 s | 3.60 |

The largest grid contained sixteen times as many pixels as the smallest and took about eighteen times as long. The component traversal and memory traffic are plausible contributors; profiling is needed to attribute time. C++/Python speedup and end-to-end timing remain unmeasured. The full benchmark refuses to run if the release extension is unavailable. It checks masks and components before timing, alternates backend order and writes the raw samples and scaling plot.

## Historical validation and interpretation

The documented candidate is the May 2023 Emilia-Romagna flood near Forlì. The EMS first delineation used a radar observation on 17 May at 16:56 UTC. A compatible Sentinel-2 pair, optical valid coverage, label definition and event baseline still need verification. No real imagery or delineation was downloaded in this build. A future case result must report the actual acquisition lag and cloud mask, particularly where water can recede between radar and optical observations. [Copernicus EMS bulletin](https://mapping.emergency.copernicus.eu/news/information-bulletin-167-the-copernicus-emergency-management-service-activities-following-the-latest-floods-in-emilia-romagna/) · [Preparation procedure](data_sources.md)

Terrain shadows, urban surfaces and cloud-edge interpolation can resemble water. Canopy and mixed shoreline pixels can conceal it. The map projection introduces local area distortion and alignment error can create paired gain/loss features. The case study should examine those locations using the error overlays. Independent interpretation also contains uncertainty. Event-level splits and a frozen threshold protocol are prerequisites for claims about other floods. Future work should first execute the native and geospatial acceptance suite, then validate a time-matched real pair, and finally repeat the fixed protocol on geographically separate events.

## Reproduction

Run `python scripts/verify_reference.py --out results/reference --timings` for the measured tables and synthetic figure after installation. Compare `reference_evaluation.json` and `reference_timing.json` with the archived [evidence](verification/README.md). Timings will vary by machine. Regenerate the production rasters, aligned accuracy overlays and release comparison with the demo, run, evaluate and benchmark commands in the repository README.
