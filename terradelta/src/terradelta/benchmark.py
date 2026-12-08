"""Release-only, parity-gated benchmarks with identical inputs and separate timing scopes."""

from pathlib import Path
import platform
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np

from . import reports
from .config import load_config
from .demo_data import SEED, write_demo
from .engine import backend, detect, indices


def _measure(seconds: list[float], pixels: int) -> dict:
    mid = median(seconds)
    return dict(samples_s=seconds, median_s=mid, min_s=min(seconds), max_s=max(seconds),
                mad_s=median(abs(x-mid) for x in seconds), pixels_per_second=pixels/mid)


def _verify(a: tuple, b: tuple) -> None:
    ia, (ca, ra, da) = a
    ib, (cb, rb, db) = b
    for x, y in zip((*ia.ndwi, *ia.mndwi), (*ib.ndwi, *ib.mndwi), strict=True):
        np.testing.assert_allclose(x, y, rtol=1e-5, atol=1e-6, equal_nan=True)
    np.testing.assert_array_equal(ia.valid, ib.valid)
    np.testing.assert_array_equal(ca, cb)
    if ra != rb or da != db:
        raise RuntimeError("benchmark stopped: component or threshold parity failed")


def _plot(rows: list[dict], path: Path) -> None:
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    fig = Figure(figsize=(10, 4), layout="constrained")
    FigureCanvasAgg(fig)
    ax, speed = fig.subplots(1, 2)
    for stage in ("core", "end_to_end"):
        data = [r for r in rows if r["scope"] == stage]
        side = [r["width"] for r in data]
        for name in ("python", "cpp"):
            ax.plot(side, [r[name]["median_s"] for r in data], "o-", label=f"{stage} {name}")
        speed.plot(side, [r["speedup"] for r in data], "o-", label=stage)
    ax.set(yscale="log", xlabel="Square side (pixels)", ylabel="Median seconds")
    speed.set(xlabel="Square side (pixels)", ylabel="Python median / C++ median")
    speed.axhline(1, color="0.5", linestyle=":")
    ax.legend(fontsize=8)
    speed.legend()
    fig.savefig(path, dpi=140)


def benchmark(out: Path, sizes: tuple = (512, 1024, 2048), repetitions: int = 5) -> Path:
    """Benchmark production entry points. Timed full runs include checksum, figures and TIFF writes."""
    import shutil

    if repetitions < 5:
        raise ValueError("benchmark requires at least five timed repetitions")
    engines = dict(backend(n) for n in ("python", "cpp"))
    native = engines["cpp"]
    if native.build_type != "Release":
        raise ValueError("benchmark requires a Release C++ extension")
    from .pipeline import load_pair, run
    template = Path("configs/demo.toml")
    if not template.is_file():
        raise ValueError("run benchmark from repository root")
    rows = []
    for side in sizes:
        with TemporaryDirectory(prefix="terradelta-bench-") as scratch:
            root = Path(scratch)
            config_dir = root/"configs"
            config_dir.mkdir()
            cfgpath = config_dir/"demo.toml"
            shutil.copyfile(template, cfgpath)
            write_demo(root/"data/demo", side, SEED)
            cfg = load_config(cfgpath)
            grid, before, after, valid = load_pair(cfg)

            def numerical(name):
                core = engines[name]
                idx = indices(core, before, after, valid, cfg.parameters.epsilon)
                return idx, detect(core, idx.mndwi, idx.valid, cfg.parameters, grid.area)

            def full(name):
                return run(cfg, name)

            _verify(numerical("python"), numerical("cpp"))
            for scope, work in (("core", numerical), ("end_to_end", full)):
                times = {name: [] for name in engines}
                warmed = {}
                for name in engines:
                    warmed[name] = work(name)
                if scope == "end_to_end":
                    import rasterio
                    for raster in ("change_classes", "new_water_mask", "valid_mask"):
                        with rasterio.open(warmed["python"]/f"{raster}.tif") as a, \
                             rasterio.open(warmed["cpp"]/f"{raster}.tif") as b:
                            np.testing.assert_array_equal(a.read(1), b.read(1))
                    for folder in warmed.values():
                        shutil.rmtree(folder)  # Generated benchmark products inside temporary directory.
                del warmed
                for j in range(repetitions):
                    order = ("python", "cpp") if j % 2 == 0 else ("cpp", "python")
                    for name in order:
                        start = perf_counter()
                        output = work(name)
                        elapsed = perf_counter()-start
                        times[name].append(elapsed)
                        if scope == "end_to_end":
                            shutil.rmtree(output)
                        del output
                row = dict(width=side, height=side, scope=scope)
                for name in engines:
                    row[name] = _measure(times[name], side*side)
                row["speedup"] = row["python"]["median_s"]/row["cpp"]["median_s"]
                rows.append(row)
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as tmp:
        tmp = Path(tmp)
        _plot(rows, tmp/"scaling.png")
        reports.dump(tmp/"benchmark.json", dict(schema_version="1.0", seed=SEED, results=rows,
                     clock="perf_counter", repetitions=repetitions, warmups_per_backend=1,
                     os=platform.platform(), cpu=platform.processor() or platform.machine(),
                     python=platform.python_version(), numpy=np.__version__, compiler=native.compiler,
                     build_type=native.build_type, spread="median absolute deviation and range"))
        (tmp/"scaling.png").replace(out.with_name(out.stem+"_scaling.png"))
        (tmp/"benchmark.json").replace(out)
    return out
