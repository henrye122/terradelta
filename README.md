# TerraDelta

## Online case-study viewer

The lightweight `streamlit_app.py` displays the archived Forli Sentinel-2 result, source images, class map, area calculation, region inventory and limitations. It reads the small files in `docs/verification/real_data/`, so it works from a fresh clone without downloading the large original satellite products. It is a read-only review of one completed run; it does **not** rerun the detector.

To run the viewer locally after installing Streamlit, use `python -m streamlit run streamlit_app.py`. To host it on Streamlit Community Cloud, select the GitHub repository, `main` branch and `streamlit_app.py` as the entrypoint. Cloud uses the root `requirements.txt`, which installs only Streamlit. Choose Python 3.12 in Advanced settings. The full interactive local analysis remains in `app.py` and requires prepared rasters in `data/` plus the dependencies declared in `pyproject.toml`.



TerraDelta measures newly inundated surface water between two historical optical observations. It aligns calibrated bands to a shared projected grid, compares NDWI and MNDWI, and exports a change map, component inventory and area estimate. Python handles raster processing and reporting. A serial C++17 extension implements the same numerical kernels as the NumPy reference.

![Actual synthetic reference output, showing a channel expanding to the right and an isolated ambiguous pixel](docs/verification/synthetic_reference.png)

The figure comes from the in-memory Python experiment. It recovered 768 new-water pixels on a 20 m grid, or 0.3072 km². The flood geometry was specified before the spectra were generated. Real-event accuracy is pending.

## Install on Windows 11

Install 64-bit CPython 3.12 (3.11 also supported). For native builds, install **Visual Studio 2022 Build Tools** with **Desktop development with C++**, MSVC v143, a Windows SDK and C++ CMake tools. In the Start menu, open **x64 Native Tools Command Prompt for VS 2022**, then run the following commands.

```bat
cd /d "C:\Users\henry\Downloads\CIA Intern App Project\terradelta"
where cl
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -e ".[dev]"
.venv\Scripts\python.exe -c "from terradelta import _native; print(_native.compiler, _native.build_type)"
```

`where cl` should show a path containing `Hostx64\x64`. A path containing `Hostx64\x86` selects the 32-bit compiler, which cannot link against 64-bit Python. If you already created `.venv`, skip that creation line. A native install needs network access or a populated local wheelhouse. pip's build isolation installs the declared build requirements.

## Install on Linux

On Ubuntu 24.04, install the system toolchain, then create the environment in the repository root.

```bash
sudo apt-get install python3.12 python3.12-venv python3.12-dev build-essential cmake ninja-build
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

**Python-only installation.** Use a fresh venv and replace the editable install command with the line below. This disables the C++ language in CMake. Subsequent runs can request `--backend python`. The benchmark command requires the Release extension.

```text
python -m pip install -e ".[dev]" -Ccmake.define.TD_NATIVE=OFF
```

The runtime, build and dev dependencies are pinned in `pyproject.toml`. Transitive packages can vary by platform. After a successful installation, `python -m pip freeze --exclude-editable > environment-resolved.txt` captures that environment. No network service is used during analysis.

## Run from the repository root

```text
python -m terradelta demo --out data/demo
python -m terradelta run --config configs/demo.toml --backend python
python -m terradelta run --config configs/demo.toml --backend cpp
python -m terradelta run --config configs/demo.toml --mode otsu --backend cpp
python -m terradelta evaluate --config configs/demo.toml
streamlit run app.py
```

The local dashboard binds to loopback. Choose a config, change the threshold or minimum region size, and select **Run detection**. An unqualified `run` uses `auto` and warns on fallback. Manifest paths resolve relative to the TOML file. Each run prints a new directory under the configured output root. Generating the same demo again verifies its files. A different fixture needs its own directory.

For the downloaded historical pair, run `.venv\Scripts\python.exe -m terradelta run --config configs\forli_apr23_may23.toml --backend cpp` from this folder. The prepared inputs must already exist in `data/historical_apr23_may23/`. See the [real-data case](docs/real_data_case.md) for exact product IDs, acquisition/preparation commands, results, evidence and limits.

| Product | Interpretation |
|---|---|
| `before_rgb.png`, `after_rgb.png` | Same per-channel reflectance stretch, black outside joint coverage |
| `change_overview.png` | Discrete classes and legend |
| `mndwi_before.tif`, `mndwi_after.tif`, `delta_mndwi.tif` | Float32 indices and signed difference with NaN nodata |
| `change_classes.tif` | 0 stable dry, 1 persistent water, 2 new water, 3 receded, 4 ambiguous, 255 invalid |
| `new_water_mask.tif`, `valid_mask.tif` | New water uses 0/1/255. Validity uses 0/1 with no nodata value |
| `components.csv` | Surviving scan-order IDs, pixel counts, area and inclusive row/column bounds |
| `report.json`, `run_manifest.json` | Scientific results, stage times, grid, config, versions and input hashes |

`evaluate` writes a separate directory with `evaluation.json` and a PNG and GeoTIFF error overlay per method. It compares three methods on common label coverage and includes a component-filter ablation for new-water labels.

## Test and benchmark

```text
python -m pytest -q
python -m ruff check .
cmake -S . -B build -DTD_BINDINGS=OFF -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
python -m terradelta benchmark --out results/benchmark.json
```

CTest compiles the standalone C++ engine without Python headers or pybind11. On GCC/Clang, add `-DTD_SANITIZERS=ON` in a separate debug build for sanitizers. Benchmarking uses a release build, identical seeded inputs, one warm-up per backend and five timed runs per scope and size. Allow several minutes and temporary disk space for full GeoTIFF and PNG exports. The output includes raw seconds and the scaling/speedup plot.

**Observed on this Windows machine.** A 64-bit Python 3.12 virtual environment loaded the Release MSVC extension. All 34 pytest cases and Ruff checks passed. The demo generator, Python and C++ raster pipelines, and synthetic evaluation completed. The real [Forlì case](docs/real_data_case.md) ran on original Sentinel-2 L2A products. It classified 0.2236 km² of new water within 55.13% valid coverage; Python and C++ class rasters matched cell for cell. This is an unvalidated optical change estimate with a 30-day acquisition gap. The dashboard was exercised by automated tests but has not been visually reviewed in this record. A full two-backend benchmark remains pending. Earlier environment-limited checks and the later successful checks are recorded in [verification](docs/verification/README.md).

To reproduce the small experiment directly from source with Python 3.12, NumPy and Pillow already installed, use these PowerShell commands. The equivalent Linux prefix is `PYTHONPATH=src python scripts/verify_reference.py --out results/reference --timings`.

```powershell
$env:PYTHONPATH = "src"
python scripts/verify_reference.py --out results/reference --timings
```

## Navigate the repository

| Location | Responsibility |
|---|---|
| `src/terradelta/` | Config, geospatial alignment, numerical reference, detection, evaluation, CLI and benchmarking |
| `cpp/include/`, `cpp/src/`, `cpp/tests/` | C++ API, serial implementation, bindings and standalone tests |
| `configs/`, `scripts/` | Reproducible demo, EMSR664 acquisition recipe, local SAFE preparation and verification |
| `app.py`, `tests/` | Local dashboard and automated tests |
| `docs/`, `data/`, `results/` | Methods, learning material, data instructions and output contracts |

Start with the [real data case](docs/real_data_case.md), [algorithms](docs/algorithms.md), [architecture](docs/architecture.md), [historical data recipe](docs/data_sources.md) or [technical report](docs/technical_report.md). The [limitations](docs/limitations.md) explain why optical coverage and label timing constrain interpretation.

**Build troubleshooting.** If the compiler is missing, use Developer PowerShell and check `where.exe cl`, or use the Python-only route. If CMake cannot locate pybind11 in a manually configured bindings build, pass `-Dpybind11_DIR=<directory printed by python -m pybind11 --cmakedir>`. If DLL loading fails, match 64-bit Python to the 64-bit compiler and reinstall in a fresh environment. The extension belongs to the same interpreter used by `python -m pip`. For missing wheels verify the Python version and index access. For a missing demo raster run the generator from this folder.

**Authorship and licensing.** This is an AI-generated implementation. Student contributions and independent verification can be documented using the [learning guide](docs/learning_guide.md) and [contribution record](docs/ai_assistance.md). The included MIT text is proposed for newly created code, subject to owner approval before publication. Third-party software and data retain their original terms.
