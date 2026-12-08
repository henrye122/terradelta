# Run products

Generate the example from the repository root, then run `python -m terradelta run --config configs/demo.toml`. The command prints its completed directory. Each run under `results/demo/` has a unique backend, UTC timestamp and suffix. An evaluation run writes a separate directory with confusion counts, metrics, georeferenced error rasters and colored overlays.

In evaluation overlays 0=TN, 1=TP, 2=FP, 3=FN and 255=excluded. `area_error_m2` is signed predicted area minus reference area and is defined only on matching coverage of the declared target. Metric values with zero denominators are null with an accompanying reason.

For new-water scoring, a valid ambiguous pixel counts as a negative prediction. It remains in the evaluation domain and becomes a false negative when the independent reference marks it flooded. Only unobserved predictions or ignored reference cells are excluded.

`python -m terradelta benchmark --out results/benchmark.json` writes the raw timing samples and `benchmark_scaling.png` after verifying both implementations. The archived [verification evidence](../docs/verification/README.md) records which parts were executed at delivery.
