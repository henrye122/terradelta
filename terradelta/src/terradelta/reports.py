"""Portable provenance, strict JSON, shared display stretches and map legends."""

from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
from importlib import metadata
import json
from pathlib import Path
import platform
import subprocess
from tempfile import TemporaryDirectory
from uuid import uuid4

import numpy as np

LEGEND = {0: "Stable non-water", 1: "Persistent water", 2: "New water",
          3: "Receded water", 4: "Ambiguous", 255: "Invalid"}
COLORS = ["#e5dfcb", "#21558b", "#27b6c3", "#bd7545", "#c76b98", "#545861"]
ERROR_LEGEND = {0: "True negative", 1: "True positive", 2: "False positive",
                3: "False negative", 255: "Excluded"}
ERROR_COLORS = ["#e4e2d5", "#198d83", "#b94c57", "#e5a634", "#555862"]


def dump(path: Path, obj: dict) -> None:
    """Write standards-compliant JSON and reject accidental infinities or NaNs."""
    path.write_text(json.dumps(obj, indent=2, allow_nan=False)+"\n", encoding="utf-8")


def digest(path: Path) -> str:
    """Stream SHA-256 without loading a scene-sized file into memory."""
    h = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024*1024), b""):
            h.update(chunk)
    return h.hexdigest()


@contextmanager
def transaction(base: Path, name: str):
    """Expose only complete runs. Independent sessions get distinct final directories."""
    base.mkdir(parents=True, exist_ok=True)
    suffix = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")+"-"+uuid4().hex[:8]
    dest = base/f"{name}-{suffix}"
    with TemporaryDirectory(prefix=".incomplete-", dir=base) as tmp:
        stage = Path(tmp)/"products"
        stage.mkdir()
        yield stage, dest
        stage.rename(dest)


def provenance(cfg, backend_name: str) -> dict:
    """Hash configured local files; record installed versions and repository commit."""
    snapshot = cfg.snapshot()
    assets = {}
    for scene in (cfg.before, cfg.after):
        for b in (*scene.bands.values(), scene.mask):
            assets[b.path] = None
    if cfg.reference:
        assets[cfg.reference.path] = None
    labels = cfg.path_labels()
    versions = {"python": platform.python_version()}
    for name in ("terradelta", "numpy", "rasterio", "affine", "matplotlib", "streamlit"):
        try:
            versions[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            versions[name] = None
    import rasterio
    versions.update(GDAL=rasterio.__gdal_version__, PROJ=rasterio.__proj_version__)
    if backend_name == "cpp":
        from . import _native
        versions.update(compiler=_native.compiler, native_build_type=_native.build_type)
    rasters = {}
    for p in assets:
        with rasterio.open(p, driver="GTiff") as ds:
            rasters[labels[p]] = dict(crs=ds.crs.to_string() if ds.crs else None,
                width=ds.width, height=ds.height, transform=list(ds.transform[:6]),
                bounds=list(ds.bounds), resolution=list(ds.res), dtypes=list(ds.dtypes),
                nodata=[str(v) if v is not None and not np.isfinite(v) else v for v in ds.nodatavals],
                descriptions=list(ds.descriptions), band_count=ds.count)
    commit = None
    try:
        res = subprocess.run(["git", "rev-parse", "HEAD"], cwd=cfg.path.parent, timeout=3,
                             capture_output=True, text=True, check=False)
        if res.returncode == 0:
            commit = res.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        pass
    return dict(schema_version="1.0", utc=datetime.now(timezone.utc).isoformat(),
                config=snapshot, sha256={labels[k]: digest(k) for k in assets},
                rasters=rasters, software=versions, seed=cfg.seed, git_commit=commit, backend=backend_name)


def rgb_pair(before: dict, after: dict, valid: np.ndarray) -> tuple[list, list]:
    """Common per-channel pooled 2nd/98th percentiles; black outside shared validity."""
    images = [np.zeros((*valid.shape, 3), dtype="uint8") for _ in range(2)]
    stretch = []
    for i, band in enumerate(("B04", "B03", "B02")):
        lo, hi = np.percentile(np.concatenate([s[band][valid] for s in (before, after)]), [2, 98])
        stretch.append([float(lo), float(hi)])
        for scene, out in zip((before, after), images, strict=True):
            v = scene[band][valid]
            if hi > lo:
                out[:, :, i][valid] = np.rint(255*np.clip((v-lo)/(hi-lo), 0, 1)).astype("uint8")
    return images, stretch


def plot_classes(path: Path, codes: np.ndarray, legend: dict, colors: list, title: str) -> None:
    """Render discrete colors with a fixed legend, preserving image aspect ratio."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.colors import ListedColormap
    from matplotlib.figure import Figure
    from matplotlib.patches import Patch

    fig = Figure(figsize=(7.5, 5), layout="constrained")
    FigureCanvasAgg(fig)
    ax = fig.subplots()
    encoded = np.zeros_like(codes)
    for i, code in enumerate(legend):
        encoded[codes == code] = i
    ax.imshow(encoded, cmap=ListedColormap(colors), vmin=-.5, vmax=len(colors)-.5,
              interpolation="nearest")
    ax.set(title=title, xlabel="Analysis column", ylabel="Analysis row")
    ax.legend(handles=[Patch(color=c, label=v) for c, v in zip(colors, legend.values(), strict=True)],
              loc="center left", bbox_to_anchor=(1.01, .5), frameon=False)
    fig.savefig(path, dpi=130)
