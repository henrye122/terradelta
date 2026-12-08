from dataclasses import replace

import numpy as np
import pytest
import rasterio
from affine import Affine
from rasterio.crs import CRS
from rasterio.transform import from_bounds, from_origin
from rasterio.warp import transform_bounds

from terradelta.config import Band, load_config
from terradelta.geospatial import common_grid, pixel_area, read_reference, read_scene


def put(path, a, crs, trans, nodata=None):
    with rasterio.open(path, "w", driver="GTiff", count=1, height=a.shape[0], width=a.shape[1],
                       dtype=a.dtype, crs=crs, transform=trans, nodata=nodata) as ds:
        ds.write(a, 1)
    return Band(path, 1)


def test_area_and_units():
    metre = CRS.from_epsg(32617)
    assert pixel_area(Affine(10, 0, 1, 0, -30, 8), metre) == 300
    assert pixel_area(Affine(10, 3, 1, 2, -30, 8), metre) == 306
    for epsg in (4326, 2263):
        with pytest.raises(ValueError, match="metre"):
            pixel_area(Affine.identity(), CRS.from_epsg(epsg))


def test_partial_geographic_coarse_observation(demo, tmp_path):
    original = common_grid(demo)
    bounds = transform_bounds(original.crs, "EPSG:4326", 500400, 3298400, 501600, 3299600)
    t = from_bounds(*bounds, 30, 30)
    coarse = put(tmp_path/"foreign.tif", np.full((30, 30), .22, "float32"), "EPSG:4326", t)
    after = replace(demo.after, bands={**demo.after.bands, "B11": coarse})
    cfg = replace(demo, after=after, aoi=(500600, 3298600, 501400, 3299400), aoi_crs=demo.crs)
    grid = common_grid(cfg)
    assert grid.shape == (40, 40)
    bands, valid = read_scene(after, grid, cfg.excluded_scl)
    assert valid.all()
    np.testing.assert_allclose(bands["B11"], .22, atol=1e-6)


def test_intersection_and_metadata_failures(demo):
    with pytest.raises(ValueError, match="no spatial intersection"):
        common_grid(replace(demo, aoi=(0, 0, 100, 100), aoi_crs=demo.crs))
    with pytest.raises(ValueError, match="band index"):
        common_grid(replace(demo, before=replace(demo.before, mask=replace(demo.before.mask, index=77))))
    with pytest.raises(ValueError, match="projected"):
        common_grid(replace(demo, crs="EPSG:4326"))


def test_mask_then_scale_and_conservative_resampling(demo, tmp_path):
    grid = common_grid(demo)
    a = np.full((96, 96), 1200, dtype="uint16")
    a[50, 50] = 0
    shifted = from_origin(499990, 3300010, 20, 20)
    f = put(tmp_path/"dn.tif", a, demo.crs, shifted, 0)
    f = replace(f, scale=.0001, offset=-.1)
    scene = replace(demo.before, bands={**demo.before.bands, "B11": f})
    bands, valid = read_scene(scene, grid, demo.excluded_scl)
    assert not valid[49, 49] and not valid[50, 50]
    assert np.isnan(bands["B11"][50, 50])
    assert abs(bands["B11"][60, 60]-.02) < 1e-6


def test_reference_coverage_and_class2(demo, tmp_path):
    grid = common_grid(demo)
    sub = np.array([[0, 1], [255, 1]], dtype="uint8")
    f = put(tmp_path/"tiny.tif", sub, demo.crs, grid.transform, 255)
    label = read_reference(f, grid)
    np.testing.assert_array_equal(label[:2, :2], sub)
    assert (label[2:] == 255).all()
    no_overlap = put(tmp_path/"away.tif", sub, demo.crs, from_origin(0, 100, 20, 20), 255)
    assert (read_reference(no_overlap, grid) == 255).all()
    cloudy = put(tmp_path/"class2.tif", np.full(grid.shape, 2, "uint8"), demo.crs, grid.transform)
    scene = replace(demo.before, mask=cloudy)
    assert read_scene(scene, grid, demo.excluded_scl)[1][20, 20]
    assert not read_scene(scene, grid, (*demo.excluded_scl, 2))[1].any()


def test_invalid_config_contract(demo):
    path = demo.path.parent/"bad.toml"
    original = demo.path.read_text()
    for token, replacement, message in [
        ("2020-01-11", "2019-01-11", "precede"),
        ('kind = "scl"', 'kind = "cloud_unknown"', "mask kind"),
        ("index = 1", "index = 0", "one-based"),
        ("min_pixels = 5", "min_pixels = -1", "min_pixels"),
    ]:
        path.write_text(original.replace(token, replacement))
        with pytest.raises(ValueError, match=message):
            load_config(path)
    with pytest.raises(ValueError, match="outside project"):
        load_config(demo.path, root=demo.path.parent)
