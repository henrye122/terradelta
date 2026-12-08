# Verification record • 8 December 2026

## Later Windows verification

After installing the 64-bit MSVC toolchain and project dependencies, the local
Python 3.12 virtual environment loaded the native extension (`MSVC 1944 Release`).
`python -m pytest -q` reported **34 passed in 11.34 s**, and
`python -m ruff check .` reported **All checks passed**. The commands
`python -m terradelta demo --out data/demo`,
`python -m terradelta run --config configs/demo.toml --backend python`,
`python -m terradelta run --config configs/demo.toml --backend cpp`, and
`python -m terradelta evaluate --config configs/demo.toml` exited successfully.
The C++ demo report identified 768 new-water pixels, or 0.3072 square kilometres,
among 9,119 valid pixels. The generated data and run directories are excluded
from Git. The dashboard has automated test coverage, but no manual visual review
is documented. Real imagery and a full two-backend benchmark remain pending.

The entries below describe an earlier environment-limited run, before the
working 64-bit installation. They are retained as historical build evidence.

## Earlier environment-limited run

Windows 11, CPython 3.12.14, NumPy 2.3.5. The execution environment included Pillow 13.0.0 for the standalone image rendering. The following checks ran against repository source.

| Check | Outcome |
|---|---|
| Portable numerical, metric, config, SAFE XML and CLI tests | 17 passed using the standard-library unittest runner |
| Native-binding cases in that run | 3 skipped because the extension was unavailable |
| Otsu oracle | All 1,024 five-bin histograms matched a direct rational between-class-variance oracle |
| Python syntax | compileall completed for app.py, src, scripts and tests |
| Synthetic reference evaluation | Three detectors and two region-filter settings, 9,119 evaluated pixels; raw false positives 1, filtered false positives 0 |
| Python-only timings | One warm-up and five repetitions on each of 512², 1024² and 2048² |
| Native, geospatial and dashboard integration | Pending |

Reproduction from the source tree on PowerShell follows. A normal installed environment also supports `python -m pytest -q`.

```powershell
$env:PYTHONPATH = "src;tests"
python -m unittest -v test_reference test_metrics test_contracts test_cli test_native_parity
python -m compileall -q src scripts tests app.py
python scripts/verify_reference.py --out results/reference --timings
```

[Test runner output](unittest.txt) · [Measured evaluation and confusion counts](reference_evaluation.json) · [Raw timing samples and machine information](reference_timing.json) · [Rendered synthetic result](synthetic_reference.png)

## Earlier installation blockers

A local virtual environment was created. Attempted dependency installation reached the package resolver, which reported `[Errno 11001] getaddrinfo failed` for the Rasterio index followed by `No matching distribution found for rasterio`. The pinned releases are published on PyPI. A locally resolved installation including their transitive dependencies is pending.

The exact editable install, `python -m pip install -e ".[dev]"`, was also attempted. Build isolation stopped at `No matching distribution found for scikit-build-core==0.11.6` while the package index was inaccessible. The final benchmark invocation returned `C++ extension unavailable; build the native package`.

| Reproduction command | Status in the earlier run |
|---|---|
| `python -m pytest -q` | Interpreter reported `No module named pytest` |
| `python -m terradelta demo --out data/demo` | Reported `No module named 'rasterio'` |
| `python -m terradelta run --config configs/demo.toml --backend cpp` | Requires generated files, Rasterio and the compiled extension |
| `ctest --test-dir build -C Release --output-on-failure` | CMake, CTest and a C++ compiler were unavailable |
| `streamlit run app.py` | Streamlit was unavailable |
| `python -m terradelta benchmark --out results/benchmark.json` | Requires the Release extension and geospatial/plotting stack |
| `python -m ruff check .` | Ruff was unavailable |

The suite includes georeferencing, raster export and independent-label integration tests. The GitHub Actions matrix independently installs native builds on Windows and Linux under Python 3.11/3.12, and exercises a Linux Python-only build. No hosted CI result was observed. The actual dashboard and on-disk GeoTIFF outputs await execution. The image above was generated directly from the reference arrays.

## Historical data

The Copernicus event and SAR reference observation are documented in [data sources](../data_sources.md). No optical pair or independent delineation was downloaded here. No historical test score, native speedup or full-pipeline timing is reported.
