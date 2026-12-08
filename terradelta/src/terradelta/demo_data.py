"""Seeded scene generator with truth defined from geometry before assigning spectra."""

from pathlib import Path

import numpy as np

SEED = 4107
BANDS = ("B02", "B03", "B04", "B08", "B11")
SIZE = 96


def scene_arrays(size: int = SIZE, seed: int = SEED, noisy: bool = True) -> tuple:
    """Build an expanding water body, shoreline retreat, shadow speck and obscured land."""
    if size < 32:
        raise ValueError("demo size must be at least 32")
    rng = np.random.default_rng(seed)
    r, c = np.ogrid[:size, :size]
    permanent = (c >= size//4) & (c < size//3) & (r >= 0)
    extension = (c >= size//3) & (c < size//2) & (r >= size//4) & (r < 3*size//4)
    retreat = (r >= 3*size//4) & (r < 7*size//8) & (c < size//8)
    before, after = permanent | retreat, permanent | extension
    truth = extension.astype("uint8")
    scenes = []
    for t, water in enumerate((before, after)):
        apparent = water.copy()
        if t:
            apparent[size//2, 3*size//4] = True  # Dark roof; truth stays dry here.
        scl = np.where(water, 6, 4).astype("uint8")
        scl[:size//12, :size//8] = 9 if t else 3
        scl[-1, -1] = 0
        values = {}
        for band, dry, wet in zip(BANDS, (.09, .14, .16, .31, .26),
                                  (.085, .105, .052, .036, .018), strict=True):
            x = np.where(apparent, wet, dry).astype("float32")
            if noisy:
                x += rng.normal(0, .0025, x.shape).astype("float32")
            x[-1, -1] = np.nan
            values[band] = x
        scenes.append((values, scl))
    truth[(scenes[0][1] < 4) | (scenes[1][1] == 9)] = 255
    return scenes[0], scenes[1], truth


def write_demo(out: Path, size: int = SIZE, seed: int = SEED) -> Path:
    """Publish a complete deterministic fixture; verify prior runs before reusing them."""
    import json
    from tempfile import TemporaryDirectory

    from .reports import digest, dump

    out = Path(out)
    identity = dict(generator_version=1, seed=seed, size=size)

    def verify_existing():
        marker = out/"demo_manifest.json"
        if marker.is_file():
            record = json.loads(marker.read_text(encoding="utf-8"))
            files = ["before.tif", "after.tif", "before_scl.tif", "after_scl.tif", "truth.tif"]
            if (record.get("fixture") == identity and
                    all((out/n).is_file() and digest(out/n) == record.get("sha256", {}).get(n)
                        for n in files)):
                return out
        raise ValueError("demo destination exists with different contents; choose a new --out")

    if out.exists():
        return verify_existing()
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as tmp:
        stage = Path(tmp)/"demo"
        _write_assets(stage, size, seed)
        dump(stage/"demo_manifest.json", dict(fixture=identity,
             sha256={p.name: digest(p) for p in sorted(stage.glob("*.tif"))}))
        try:
            stage.rename(out)
        except OSError:
            if out.exists():
                return verify_existing()
            raise
    return out


def _write_assets(out: Path, size: int, seed: int) -> None:
    import rasterio
    from rasterio.transform import from_origin

    before, after, truth = scene_arrays(size, seed)
    out.mkdir(parents=True, exist_ok=True)
    profile = dict(driver="GTiff", width=size, height=size, crs="EPSG:32617",
                   transform=from_origin(500000, 3300000, 20, 20), compress="deflate")
    for name, (values, scl) in zip(("before", "after"), (before, after), strict=True):
        with rasterio.open(out/f"{name}.tif", "w", count=5, dtype="float32",
                           nodata=np.nan, **profile) as ds:
            for i, band in enumerate(BANDS, 1):
                ds.write(values[band], i)
                ds.set_band_description(i, band)
        with rasterio.open(out/f"{name}_scl.tif", "w", count=1, dtype="uint8",
                           nodata=0, **profile) as ds:
            ds.write(scl, 1)
    with rasterio.open(out/"truth.tif", "w", count=1, dtype="uint8", nodata=255, **profile) as ds:
        ds.write(truth, 1)
