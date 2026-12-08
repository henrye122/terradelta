"""End-to-end run and independent evaluation on a shared, projected grid."""

import csv
from dataclasses import asdict, replace
import json
from pathlib import Path
from time import perf_counter

import numpy as np

from . import reports
from .config import Config
from .engine import backend, detect, indices
from .geospatial import aoi_mask, common_grid, read_reference, read_scene, write_raster
from .metrics import evaluate_mask


def load_pair(cfg: Config) -> tuple:
    """Read and warp both observations once, preserving shared validity."""
    grid = common_grid(cfg)
    before, va = read_scene(cfg.before, grid, cfg.excluded_scl)
    after, vb = read_scene(cfg.after, grid, cfg.excluded_scl)
    return grid, before, after, va & vb & aoi_mask(cfg, grid)


def binary(positive: np.ndarray, valid: np.ndarray) -> np.ndarray:
    """Encode predictions as 0/1 with a distinct 255 invalid value."""
    return np.where(valid, positive, 255).astype("uint8")


def run(cfg: Config, requested: str = "auto") -> Path:
    """Compute both indices, classify MNDWI change, then commit all products together."""
    from matplotlib import image as mpimage

    actual, core = backend(requested)
    start = perf_counter()
    grid, before, after, valid = load_pair(cfg)
    t_load = perf_counter()
    idx = indices(core, before, after, valid, cfg.parameters.epsilon)
    t_indices = perf_counter()
    classes, rows, decision = detect(core, idx.mndwi, idx.valid, cfg.parameters, grid.area)
    t_detect = perf_counter()
    domain = idx.valid
    n, total = int(domain.sum()), domain.size
    counts = {str(k): int((classes == k).sum()) for k in reports.LEGEND}
    area = counts["2"]*grid.area
    notes = []
    if n/total < .7:
        notes.append("Joint valid coverage below 70%.")
    if decision["fallback"]:
        notes.append("Pooled Otsu had fewer than two occupied bins; used configured threshold.")
    if decision["outside_histogram_before"] + decision["outside_histogram_after"]:
        notes.append("Finite MNDWI outside [-1,1] classified but excluded from histogram.")
    ndwi_outliers = [int(((x < -1) | (x > 1)).sum()) for x in idx.ndwi]
    if sum(ndwi_outliers):
        notes.append("Finite NDWI outside [-1,1] retained on the shared baseline domain.")
    if requested == "auto" and actual == "python":
        notes.append("Native extension unavailable; auto selected Python.")
    with reports.transaction(cfg.output, actual) as (out, dest):
        for name, values in zip(("mndwi_before", "mndwi_after", "delta_mndwi"),
                                (*idx.mndwi, idx.mndwi[1]-idx.mndwi[0]), strict=True):
            write_raster(out/f"{name}.tif", values, grid, np.nan)
        write_raster(out/"change_classes.tif", classes, grid, 255, legend=json.dumps(reports.LEGEND))
        write_raster(out/"valid_mask.tif", domain.astype("uint8"), grid, None,
                     legend="0=invalid,1=valid")
        write_raster(out/"new_water_mask.tif", binary(classes == 2, domain), grid, 255)
        images, stretch = reports.rgb_pair(before, after, domain)
        for name, rgb in zip(("before", "after"), images, strict=True):
            mpimage.imsave(out/f"{name}_rgb.png", rgb)
        reports.plot_classes(out/"change_overview.png", classes, reports.LEGEND,
                             reports.COLORS, "Surface-water change")
        with (out/"components.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["id", "pixel_count", "area_m2", "min_row", "min_col", "max_row", "max_col"])
            for ident, count, *bounds in rows:
                writer.writerow([ident, count, count*grid.area, *bounds])
        manifest = reports.provenance(cfg, actual)
        reports.dump(out/"run_manifest.json", manifest)
        report = dict(schema_version="1.0", backend=actual, scenes=[
            {"id": s.id, "date": s.date} for s in (cfg.before, cfg.after)],
            grid=dict(crs=grid.crs.to_string(), transform=list(grid.transform[:6]),
                      resolution_m=cfg.resolution, width=grid.width, height=grid.height,
                      pixel_area_m2=grid.area), total_pixels=total, valid_pixels=n,
            invalid_pixels=total-n, valid_fraction=n/total, parameters=asdict(cfg.parameters),
            threshold_decision=decision, ndwi_outliers=dict(before=ndwi_outliers[0], after=ndwi_outliers[1]),
            legend=reports.LEGEND, class_counts=counts,
            new_water_m2=area, new_water_km2=area/1e6, new_water_percent_valid=100*counts["2"]/n,
            invalid_area_m2=(total-n)*grid.area, valid_area_m2=n*grid.area, component_count=len(rows),
            rgb_stretch_p02_p98=stretch, warnings=notes)
        end = perf_counter()
        report["duration_seconds"] = dict(alignment=t_load-start, indices=t_indices-t_load,
                                          detection=t_detect-t_indices, exports=end-t_detect,
                                          total_before_report_write=end-start)
        reports.dump(out/"report.json", report)
    return dest


def evaluate(cfg: Config, requested: str = "auto") -> Path:
    """Compare three predeclared methods on identical valid reference support."""
    if cfg.reference is None:
        raise ValueError("evaluate needs [reference] with an explicit label meaning")
    actual, core = backend(requested)
    grid, a, b, valid = load_pair(cfg)
    idx = indices(core, a, b, valid, cfg.parameters.epsilon)
    truth = read_reference(cfg.reference, grid)
    p = cfg.parameters
    methods = [("ndwi_fixed", idx.ndwi, replace(p, mode="fixed", threshold=0, delta_min=0)),
               ("mndwi_fixed", idx.mndwi, replace(p, mode="fixed")),
               ("mndwi_otsu", idx.mndwi, replace(p, mode="otsu"))]
    results = {}
    with reports.transaction(cfg.output, "evaluation-"+actual) as (out, dest):
        for name, pair, settings in methods:
            # Morphology filters temporal candidates and has no post-water interpretation.
            variants = (False, True) if cfg.reference_kind == "new_water" else (False,)
            for spatial in variants:
                classes, _, decision = detect(core, pair, idx.valid, settings, grid.area, spatial)
                key = name+("_filtered" if spatial else "_raw")
                if cfg.reference_kind == "post_water":
                    positive = pair[1].astype("float64") > decision["threshold"]
                else:
                    positive = classes == 2
                pred = binary(positive, idx.valid)
                metrics, errors = evaluate_mask(pred, truth, grid.area)
                results[key] = dict(metrics=metrics, decision=decision, parameters=asdict(settings),
                                    spatial_filter_applied=spatial)
                write_raster(out/f"{key}_errors.tif", errors, grid, 255,
                             legend=json.dumps(reports.ERROR_LEGEND))
                reports.plot_classes(out/f"{key}_errors.png", errors, reports.ERROR_LEGEND,
                                     reports.ERROR_COLORS, key.replace("_", " "))
        reports.dump(out/"evaluation.json", dict(schema_version="1.0", backend=actual,
                     label_kind=cfg.reference_kind, methods=results, error_legend=reports.ERROR_LEGEND))
        reports.dump(out/"run_manifest.json", reports.provenance(cfg, actual))
    return dest
