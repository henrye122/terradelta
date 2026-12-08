"""Inspect, align and export local georeferenced data with Rasterio/GDAL."""

from contextlib import ExitStack
from dataclasses import dataclass
import math
from pathlib import Path

import numpy as np
import rasterio
from affine import Affine
from rasterio.crs import CRS
from rasterio.enums import Resampling
from rasterio.warp import reproject, transform_bounds
from rasterio.windows import Window

from .config import Band, Config, Scene


@dataclass(frozen=True)
class Grid:
    crs: CRS
    transform: Affine
    width: int
    height: int

    @property
    def shape(self) -> tuple[int, int]:
        return self.height, self.width

    @property
    def area(self) -> float:
        return pixel_area(self.transform, self.crs)


def pixel_area(t: Affine, crs: CRS) -> float:
    """Area of a pixel parallelogram in projected square metres."""
    if not crs.is_projected or not math.isclose(crs.linear_units_factor[1], 1.0):
        raise ValueError("analysis CRS must be projected with metre units")
    area = abs(t.a*t.e - t.b*t.d)
    if not math.isfinite(area) or not area:
        raise ValueError("degenerate affine transform")
    return area


def _inspect(ds, band: Band) -> None:
    if ds.crs is None or not 1 <= band.index <= ds.count:
        raise ValueError(f"missing CRS or invalid band index: {band.path.name}")
    if not all(map(math.isfinite, ds.transform[:6])) or not ds.transform.determinant:
        raise ValueError(f"invalid affine transform: {band.path.name}")


def common_grid(cfg: Config) -> Grid:
    """Intersect projected bounds of every required asset and snap inward at resolution."""
    dst = CRS.from_user_input(cfg.crs)
    pixel_area(Affine.identity(), dst)
    bounds = []
    for scene in (cfg.before, cfg.after):
        for band in (*scene.bands.values(), scene.mask):
            with rasterio.open(band.path, driver="GTiff") as ds:
                _inspect(ds, band)
                bounds.append(transform_bounds(ds.crs, dst, *ds.bounds, densify_pts=41))
    if cfg.aoi is not None:
        bounds.append(transform_bounds(cfg.aoi_crs, dst, *cfg.aoi, densify_pts=41))
    s = cfg.resolution
    left = math.ceil(max(b[0] for b in bounds)/s)
    bottom = math.ceil(max(b[1] for b in bounds)/s)
    right = math.floor(min(b[2] for b in bounds)/s)
    top = math.floor(min(b[3] for b in bounds)/s)
    if left >= right or bottom >= top:
        raise ValueError("no spatial intersection containing a complete analysis pixel")
    if (right-left)*(top-bottom) > 2**31-1:
        raise ValueError("grid too large for int32 labels; crop the AOI")
    return Grid(dst, Affine(s, 0, left*s, 0, -s, top*s), right-left, top-bottom)


def _crop(ds, grid: Grid, pad: int = 3) -> Window:
    # Bound source reads by the AOI; exterior background gets a one-cell collar.
    west, south, east, north = rasterio.transform.array_bounds(*grid.shape, grid.transform)
    bounds = transform_bounds(grid.crs, ds.crs, west, south, east, north, densify_pts=41)
    left, low, right, high = bounds
    inverse = ~ds.transform
    corners = [inverse*(x, y) for x in (left, right) for y in (low, high)]
    xx, yy = zip(*corners, strict=True)
    x0, y0 = max(-1, math.floor(min(xx))-pad), max(-1, math.floor(min(yy))-pad)
    x1 = min(ds.width+1, math.ceil(max(xx))+pad)
    y1 = min(ds.height+1, math.ceil(max(yy))+pad)
    if x1 <= x0 or y1 <= y0:
        raise ValueError("source footprint misses analysis grid")
    return Window(x0, y0, x1-x0, y1-y0)


def aoi_mask(cfg: Config, grid: Grid) -> np.ndarray:
    """Limit projected bounding boxes to pixel centers inside the transformed AOI."""
    if cfg.aoi is None or CRS.from_user_input(cfg.aoi_crs) == grid.crs:
        return np.ones(grid.shape, dtype=bool)
    from rasterio.features import geometry_mask
    from rasterio.warp import transform

    lft, bot, right, top = cfg.aoi
    vertices = [(lft, bot), (right, bot), (right, top), (lft, top), (lft, bot)]
    ring = np.concatenate([np.linspace(a, b, 42, endpoint=False)
                           for a, b in zip(vertices[:-1], vertices[1:], strict=True)])
    xs, ys = transform(cfg.aoi_crs, grid.crs, ring[:, 0], ring[:, 1])
    coords = list(zip(xs, ys, strict=True))
    polygon = {"type": "Polygon", "coordinates": [coords+[coords[0]]]}
    return geometry_mask([polygon], out_shape=grid.shape, transform=grid.transform, invert=True)


def _read(ds, index: int, win: Window) -> np.ndarray:
    """Read native masks before calibration and explicitly pad exterior cells as NaN."""
    out = np.full((int(win.height), int(win.width)), np.nan, dtype="float32")
    try:
        inner = win.intersection(Window(0, 0, ds.width, ds.height))
    except rasterio.errors.WindowError:
        return out
    data = ds.read(index, window=inner, masked=True, out_dtype="float32").filled(np.nan)
    row, col = int(inner.row_off-win.row_off), int(inner.col_off-win.col_off)
    out[row:row+data.shape[0], col:col+data.shape[1]] = data
    return out


def _warp(a: np.ndarray, src: Grid, target: Grid, sampling: Resampling,
          fill: float, src_nodata: float | None) -> np.ndarray:
    dst = np.full(target.shape, fill, dtype="float32")
    reproject(a, dst, src_crs=src.crs, src_transform=src.transform, src_nodata=src_nodata,
              dst_crs=target.crs, dst_transform=target.transform, dst_nodata=fill,
              resampling=sampling, num_threads=1)
    return dst


def _window_grid(ds, win: Window) -> Grid:
    return Grid(ds.crs, ds.window_transform(win), int(win.width), int(win.height))


def read_scene(scene: Scene, grid: Grid, excluded: tuple) -> tuple[dict, np.ndarray]:
    """Mask at native support before interpolation; reject partially invalid interpolation kernels."""
    with ExitStack() as stack:
        datasets = {p: stack.enter_context(rasterio.open(p, driver="GTiff")) for p in
                    {b.path for b in (*scene.bands.values(), scene.mask)}}
        md = datasets[scene.mask.path]
        mw = _crop(md, grid, pad=8)
        mask_grid = _window_grid(md, mw)
        mask = _read(md, scene.mask.index, mw)
        observed = np.isfinite(mask)
        permitted = range(12) if scene.mask_kind == "scl" else (0, 1)
        if not np.isin(mask[observed], permitted).all():
            raise ValueError(f"unexpected {scene.mask_kind} category in {scene.mask.path.name}")
        if scene.mask_kind == "scl":
            observed &= ~np.isin(mask, excluded)
        else:
            observed &= mask == 1
        support = observed.astype("float32")

        def mask_on(target):
            return _warp(support, mask_grid, target, Resampling.nearest, 0, None) == 1

        domain = mask_on(grid)
        bands = {}
        for name, band in scene.bands.items():
            ds = datasets[band.path]
            win = _crop(ds, grid)
            src = _window_grid(ds, win)
            raw = _read(ds, band.index, win)
            keep = np.isfinite(raw) & mask_on(src)
            with np.errstate(over="ignore", invalid="ignore"):
                physical = (raw.astype("float64")*band.scale + band.offset).astype("float32")
            keep &= np.isfinite(physical)
            physical[~keep] = np.nan
            warped = _warp(physical, src, grid, Resampling.bilinear, np.nan, np.nan)
            # Zero is data here: interpolation measures valid weight, including gaps/clouds.
            weight = _warp(keep.astype("float32"), src, grid, Resampling.bilinear, -1, None)
            warped[weight < 1-1e-6] = np.nan
            domain &= np.isfinite(warped)
            bands[name] = warped
    return bands, domain


def read_reference(band: Band, grid: Grid) -> np.ndarray:
    """Nearest-neighbor alignment; preserve nodata and ignore (255) on partial coverage."""
    with rasterio.open(band.path, driver="GTiff") as ds:
        _inspect(ds, band)
        try:
            win = _crop(ds, grid)
        except ValueError:
            return np.full(grid.shape, 255, dtype="uint8")
        raw = _read(ds, band.index, win)
        if not np.isin(raw[np.isfinite(raw)], (0, 1, 255)).all():
            raise ValueError("reference must encode 0=negative, 1=positive, 255=ignore")
        src = _window_grid(ds, win)
        raw[raw == 255] = np.nan
        warped = _warp(raw, src, grid, Resampling.nearest, np.nan, np.nan)
        return np.where(np.isfinite(warped), warped, 255).astype("uint8")


def write_raster(path: Path, a: np.ndarray, grid: Grid, nodata: int | float | None,
                 **tags: str) -> None:
    """Write one compressed georeferenced band without changing its dtype."""
    with rasterio.open(path, "w", driver="GTiff", count=1, dtype=a.dtype.name,
                       width=grid.width, height=grid.height, crs=grid.crs,
                       transform=grid.transform, nodata=nodata, compress="deflate") as ds:
        ds.write(a, 1)
        ds.update_tags(**tags)
