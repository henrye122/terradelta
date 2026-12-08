import importlib.util
import json
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_bounds

from terradelta.config import load_config
from terradelta.demo_data import BANDS
from terradelta.geospatial import common_grid, read_scene


def test_prepared_manifest_and_crops(tmp_path):
    """Exercise case preparation using explicitly synthetic metadata and raw-DN TIFF fixtures."""
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("prep", root/"scripts/prepare_public_data.py")
    prep = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(prep)
    safes = []
    for name, day in (("before", "10"), ("after", "18")):
        safe = tmp_path/(name+".SAFE")
        safe.mkdir()
        safes.append(safe)
        (safe/"MTD_MSIL2A.xml").write_text(
            f"<Product><PRODUCT_START_TIME>2023-05-{day}T10:00:00Z</PRODUCT_START_TIME>"
            f"<PRODUCT_URI>fixture-{name}</PRODUCT_URI><PROCESSING_BASELINE>03.00</PROCESSING_BASELINE>"
            "<BOA_QUANTIFICATION_VALUE>10000</BOA_QUANTIFICATION_VALUE></Product>")
        for k in (*BANDS, "SCL"):
            resolution = "20m" if k in ("SCL", "B11") else "10m"
            folder = safe/"GRANULE/fixture/IMG_DATA"/("R"+resolution)
            folder.mkdir(parents=True, exist_ok=True)
            path = folder/f"fixture_{k}_{resolution}.jp2"
            # This test isolates product structure, calibration, windowing and provenance from the JP2 codec.
            with rasterio.open(path, "w", driver="GTiff", crs="EPSG:4326", count=1, dtype="uint16",
                               width=128, height=128, transform=from_bounds(11.99, 44.16, 12.14, 44.29,
                                                                           128, 128), nodata=0) as ds:
                ds.write(np.full((128, 128), 4 if k == "SCL" else 1200, "uint16"), 1)
    dest = tmp_path/"historical"
    path = prep.prepare(root/"configs/historical_example.toml", *safes, dest, None, None, None, None)
    cfg = load_config(path)
    assert cfg.before.id == "fixture-before" and cfg.reference is None
    manifest = json.loads((dest/"source_manifest.json").read_text())
    assert len(manifest["scenes"]["before"]["assets"]["B03"]["sha256"]) == 64
    bands, valid = read_scene(cfg.before, common_grid(cfg), cfg.excluded_scl)
    assert valid.any()
    np.testing.assert_allclose(bands["B03"][valid], .12, atol=1e-6)
