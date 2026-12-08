import csv
from dataclasses import replace
import json

import numpy as np
import pytest
import rasterio

from terradelta.cli import main
from terradelta.config import overrides
from terradelta.geospatial import common_grid
from terradelta.pipeline import evaluate, run


def strict(path):
    def reject(token):
        raise AssertionError("non-standard JSON number: "+token)
    return json.loads(path.read_text(), parse_constant=reject)


def test_complete_run(demo):
    out = run(demo, "python")
    expected = {"before_rgb.png", "after_rgb.png", "change_overview.png", "mndwi_before.tif",
                "mndwi_after.tif", "delta_mndwi.tif", "change_classes.tif", "valid_mask.tif",
                "new_water_mask.tif", "components.csv", "report.json", "run_manifest.json"}
    assert {p.name for p in out.iterdir()} == expected
    report = strict(out/"report.json")
    manifest = strict(out/"run_manifest.json")
    assert report["class_counts"]["2"] == 768 and report["invalid_pixels"] == 97
    assert report["new_water_m2"] == 307200 and report["valid_pixels"] == 9119
    assert report["threshold_decision"]["threshold"] == 0
    assert sum(report["class_counts"].values()) == 96**2
    assert manifest["seed"] == 4107 and all(len(v) == 64 for v in manifest["sha256"].values())
    assert str(demo.path.parent) not in json.dumps(manifest)
    grid = common_grid(demo)
    for p in out.glob("*.tif"):
        with rasterio.open(p) as ds:
            assert ds.shape == grid.shape and ds.transform == grid.transform and ds.crs == grid.crs
            if "mndwi" in p.name:
                assert ds.dtypes == ("float32",) and np.isnan(ds.nodata)
            else:
                assert ds.dtypes == ("uint8",)
                assert ds.nodata == (None if p.stem == "valid_mask" else 255)
    with (out/"components.csv").open() as f:
        row, = csv.DictReader(f)
    assert [int(row[k]) for k in ("id", "pixel_count", "min_row", "min_col", "max_row", "max_col")] == [
        1, 768, 24, 32, 71, 47]
    for png in out.glob("*.png"):
        assert png.read_bytes().startswith(b"\x89PNG")
    assert main(["run", "--config", str(demo.path), "--backend", "python", "--mode", "otsu"]) == 0
    assert len(list(demo.output.iterdir())) == 2


def test_evaluation(demo):
    folder = evaluate(demo, "python")
    result = strict(folder/"evaluation.json")["methods"]
    assert len(result) == 6
    assert {r["metrics"]["evaluated_pixels"] for r in result.values()} == {9119}
    assert result["mndwi_fixed_raw"]["metrics"]["FP"] == 1
    assert result["mndwi_fixed_filtered"]["metrics"]["iou"] == 1
    assert (folder/"mndwi_otsu_raw_errors.tif").exists()


def test_production_native_parity(demo):
    pytest.importorskip("terradelta._native")
    cfg = overrides(demo, mode="otsu", closing=True)
    left, right = run(cfg, "python"), run(cfg, "cpp")
    for path in left.glob("*.tif"):
        with rasterio.open(path) as a, rasterio.open(right/path.name) as b:
            assert a.crs == b.crs and a.transform == b.transform
            if a.dtypes[0] == "float32":
                np.testing.assert_allclose(a.read(1), b.read(1), rtol=1e-5, atol=1e-6, equal_nan=True)
            else:
                np.testing.assert_array_equal(a.read(1), b.read(1))
    assert (left/"components.csv").read_bytes() == (right/"components.csv").read_bytes()
    assert strict(left/"report.json")["threshold_decision"] == strict(right/"report.json")["threshold_decision"]


def test_all_water_label_semantics(demo, tmp_path):
    grid = common_grid(demo)
    from terradelta.geospatial import write_raster
    with rasterio.open(demo.after.mask.path) as ds:
        s = ds.read(1)
    truth = np.where(np.isin(s, [0, 9]), 255, s == 6).astype("uint8")
    path = tmp_path/"post.tif"
    write_raster(path, truth, grid, 255)
    cfg = replace(demo, reference_kind="post_water", reference=replace(demo.reference, path=path))
    m = strict(evaluate(cfg, "python")/"evaluation.json")["methods"]["mndwi_fixed_raw"]["metrics"]
    assert m["TP"] == 768+8*96 and m["FP"] == 1


def test_no_valid_pixels_no_finished_run(demo):
    with pytest.raises(ValueError, match="no jointly valid"):
        run(replace(demo, excluded_scl=tuple(range(12))), "python")
    assert not demo.output.exists()


def test_low_coverage_and_otsu_fallback(demo):
    cfg = replace(demo, excluded_scl=(*demo.excluded_scl, 4))
    out = run(overrides(cfg, mode="otsu", bins=2), "python")
    r = strict(out/"report.json")
    assert r["threshold_decision"]["fallback"]
    assert r["valid_fraction"] < .7
    assert any("70%" in w for w in r["warnings"])
