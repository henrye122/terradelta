# Architecture

```mermaid
flowchart TD
    M["TOML manifest"] --> G["Grid and masked warps"]
    S["Before and after GeoTIFFs"] --> G
    G --> E["Index and temporal kernels"]
    E --> F["Region filtering"]
    F --> R["Raster exports and report"]
    L["Independent reference"] --> A["Evaluation on valid overlap"]
    F --> A
    R --> D["Local dashboard"]
```

**Entry points.** The CLI selects a command and validates the manifest. The Streamlit form calls the same run function with a validated parameter override. The demo generator builds independent geometry and renders spectral observations with optional seeded noise. A rerun checks its recorded file hashes.

**Geospatial layer.** `common_grid` projects densified bounds from all required files, intersects them and snaps inward. The grid is north-up, anchored on integer multiples of the resolution in the selected CRS. An AOI in another CRS also limits eligible pixel centers to its transformed polygon. Source reads use windows with a collar. Before each continuous warp, the native quality mask is nearest-sampled to that band's grid. A separate bilinear warp of 0/1 support rejects neighborhoods with valid weight below 1−10⁻⁶. A nearest-neighbor categorical warp preserves explicit reference ignore codes. The pipeline uses one Python raster layer for both numerical backends.

**Numerical boundary.** Reflectance and indices are contiguous 2-D float32 arrays. Binary masks accept bool or uint8 containing only 0/1. The core validates nonempty dimensions, strides, dtypes, mask values and shape equality. The pybind11 adapter copies buffers into owned vectors while holding the GIL, releases the GIL for pure C++ computation, and copies outputs into owned NumPy arrays. This isolates numerical work from concurrent Python writes. Copies contribute to measured core time. Histograms are contiguous uint64, component labels int32 and temporal codes uint8. No file path, Python object or borrowed Python buffer passes into a released-GIL kernel.

**Publication.** A run writes to a private staging directory under the output root. After every product exists, one same-filesystem rename publishes it under a timestamp and random suffix. Concurrent runs use separate names. An interrupted process can leave an explicitly named incomplete directory. Both front ends use the returned result path. Scene-level files in the source manifest carry SHA-256 digests and effective calibration. Git commit and software versions are recorded when available. New-water and post-water evaluation paths select predictions according to the supplied label meaning.

**Memory and failure modes.** Cropping reduces source reads, while target arrays and traversal state still scale with the full AOI. Select a compact AOI on an 8 GB machine. The full-scene target is deliberately single-process and deterministic. Invalid grid units, missing bands, invalid masks, empty joint coverage and unsupported configuration fail before a result is published. Auto selection warns before falling back. Explicit C++ mode and benchmarking require the native extension. The dashboard restricts resolved config, input and output paths to this repository and opens local GeoTIFFs. It is intended for trusted local data.
