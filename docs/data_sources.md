# Public historical case • Emilia-Romagna, May 2023

## Case and acquisition state

An original Sentinel-2 L2A pair was acquired and processed on 9 December 2026.
Read the [observed real-data case](real_data_case.md) for exact product IDs,
cloud checks, reproducibility steps, figures and the unvalidated result. The
generic candidate search procedure below remains useful for a different pair.

Copernicus EMS activated EMSR664 on 16 May. Its first Forlì AOI01 delineation was delivered on 19 May, using COSMO-SkyMed SAR observed on **17 May 2023 at 16:56 UTC**. These dates distinguish delivery from observation. The area had also experienced flooding earlier in May, so a nominal pre-event image can contain residual water. The acquired optical pair is not contemporaneous with the SAR observation; the exact product IDs and hashes are in the real-data case. No real-world accuracy score has been assigned. [Activation](https://mapping.emergency.copernicus.eu/activations/EMSR664/) · [Copernicus EMS event bulletin](https://mapping.emergency.copernicus.eu/news/information-bulletin-167-the-copernicus-emergency-management-service-activities-following-the-latest-floods-in-emilia-romagna/)

1. Open the Copernicus Browser. Search the WGS84 rectangle 12.00–12.12° E, 44.18–44.27° N around Forlì. Select **Sentinel-2 Level-2A**. Search 6–15 May 2023 for a before scene and 17–23 May for an after scene. These are candidate windows. Inspect both RGB and SCL over this AOI. Prefer the same tile/orbit, usable local coverage, a before image with an interpretable water baseline and an after acquisition nearest the SAR observation. Record the actual acquisition times, processing baselines and differences from the reference. If cloud or timing makes this impossible, record the failed match. [Copernicus Browser](https://browser.dataspace.copernicus.eu/) · [Mission and product documentation](https://documentation.dataspace.copernicus.eu/Data/SentinelMissions/Sentinel2.html)
2. Download the original L2A SAFE products using the provider's product download control. The provider can require a free account. Extract both locally. Keep the product XML, GRANULE layout and data notices intact. Use a single-granule product for each observation. `prepare_public_data.py` requires exactly one source per physical band/resolution in each SAFE. If more than one granule matches, select a separate single-granule product covering the AOI. [Sentinel-2 band and resolution guide](https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/UserGuides/Sentinel2BandsComposites.html)
3. The script reads PRODUCT_URI, PRODUCT_START_TIME, PROCESSING_BASELINE, BOA_QUANTIFICATION_VALUE and per-band BOA_ADD_OFFSET from MTD_MSIL2A.xml. It computes reflectance as (DN+offset_DN)/quantification, recognizes DN zero as SAFE nodata, and retains raw cropped DNs with explicit manifest factors. Missing offsets in baseline 04.00 or later stop preparation. Green, blue, red and near-IR come from R10m; SWIR1 and SCL come from R20m. The analysis grid is 20 m, EPSG:32632. [Sentinel-2 processing and product specifications](https://sentiwiki.copernicus.eu/web/s2-products)
4. Substitute the actual downloaded directories in the commands below. JPEG2000 reading requires GDAL's JP2OpenJPEG driver. `python -c "import rasterio; e=rasterio.Env(); e.__enter__(); print(e.drivers().get('JP2OpenJPEG'))"` checks the installed driver. The script crops to the AOI plus a resampling collar and writes a new local directory. Its source manifest records acquisition dates, product identifiers, extent, provider, original JP2 names, input XML/JP2 hashes, prepared-file hashes, scale, offset, resolution, processing level and attribution.

```text
python scripts/prepare_public_data.py --before-safe "D:/imagery/BEFORE.SAFE" --after-safe "D:/imagery/AFTER.SAFE" --out data/historical
python -m terradelta run --config configs/historical_example.toml --backend python
```

The historical recipe resolves to `data/historical/manifest.toml`. With a different preparation directory, pass its `manifest.toml` directly. No credentials are needed by TerraDelta. Separate GeoTIFFs or a stack can also be used directly by mapping every band in a new local TOML. For data already in physical reflectance units use scale=1 and offset=0. Explicit equivalent validity masks use 1=valid and 0=invalid; source nodata remains invalid.

## Independent reference preparation

1. On EMSR664 select **AOI01 Forlì, first delineation**, then download its vector package and map/metadata. Record the complete product ID, version, source sensor, observation time and original attribution. Select the delineation corresponding to the intended comparison. A monitoring update is a different observation. [EMS activation](https://mapping.emergency.copernicus.eu/activations/EMSR664/)
2. In QGIS inspect the product legend, observed-event features, reference hydrography, analyzed extent and unobserved areas. Identify what a negative pixel actually means. An observed flood polygon is eligible as `new_water` only when permanent water is excluded and the event baseline is compatible with the chosen before scene. If the product describes all water, use `post_water` with an independently supported dry/observed domain. If neither interpretation can be justified, keep the event descriptive and omit evaluation.
3. Reproject the relevant layers to EPSG:32632. In QGIS create an attribute with value 0 on the **actually assessed and observable** footprint, and a value of 1 on verified positives. Use GDAL Rasterize in QGIS on the same extent and 20 m lattice for both. Initialize the coverage raster to 255, set Byte type and nodata=255, and burn observed coverage as 0. Burn positives as 1 within that coverage; restore 255 for excluded and uncertain polygons. Use pixel-center rasterization. Check a dry sample, permanent water, a positive and an unknown sample against the map and metadata. Keep the source vector, map, rasterization settings, and checksums with your local evidence.
4. Save the binary reference as a one-band GeoTIFF. Outside assessed coverage must remain 255. To add it, prepare into a fresh destination with the following switches. Supply the actual product/version string. Use the observation time shown below only for the specified first delineation. The preparer records the reference checksum and attribution. Evaluation aligns it with nearest-neighbor sampling.

```text
python scripts/prepare_public_data.py --before-safe "D:/imagery/BEFORE.SAFE" --after-safe "D:/imagery/AFTER.SAFE" --out data/historical-labeled --reference "D:/imagery/reference.tif" --label-kind new_water --label-source "ACTUAL_EMS_PRODUCT_ID_AND_VERSION" --label-time 2023-05-17T16:56:00Z
python -m terradelta evaluate --config data/historical-labeled/manifest.toml --backend python
```

Record cloud cover, valid coverage, time difference, possible recession and map interpretation in the report alongside any scores. This case can support one event-specific comparison. A defensible evaluation across events needs geographically separate held-out events selected before tuning.

## Attribution and other datasets

Preserve the applicable Copernicus Sentinel data notice, attribution and modification disclosure. Credit the European Union/Copernicus EMS and the activation/product/version for delineations. Verify the notices bundled with each downloaded product, including third-party source restrictions. The repository MIT text applies only to newly created code. Rasterio, GDAL, NumPy, Matplotlib, Streamlit, CMake, scikit-build-core, pybind11 and their dependencies have their own licenses. [Copernicus Data Space terms](https://dataspace.copernicus.eu/terms-and-conditions) · [EMS Mapping](https://mapping.emergency.copernicus.eu/)

Sen1Floods11 is outside this paired L2A experiment. Its optical L1C and radar observations are paired sensors. Hand-labeled chips and the published splits could support a separate post-event experiment with suitable preprocessing. Weak index-derived labels cannot independently test the same optical heuristic. [Official dataset](https://github.com/cloudtostreet/Sen1Floods11)
