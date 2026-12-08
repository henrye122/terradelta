"""Backend selection and shared orchestration of the pure numerical kernels."""

from dataclasses import dataclass
import math
from types import ModuleType
import warnings

import numpy as np

from . import reference
from .config import Parameters


def backend(name: str) -> tuple[str, ModuleType]:
    """Select native code explicitly or warn when auto uses the reference."""
    if name == "python":
        return name, reference
    if name not in ("auto", "cpp"):
        raise ValueError("unknown backend")
    try:
        from . import _native
    except ImportError as exc:
        if name == "cpp":
            raise RuntimeError("C++ extension unavailable; build the native package") from exc
        warnings.warn("native extension unavailable; using Python reference", stacklevel=2)
        return "python", reference
    return "cpp", _native


@dataclass
class Indices:
    ndwi: tuple[np.ndarray, np.ndarray]
    mndwi: tuple[np.ndarray, np.ndarray]
    valid: np.ndarray


def indices(core: ModuleType, before: dict, after: dict, valid: np.ndarray,
            epsilon: float) -> Indices:
    """Compute both indices for both dates; comparisons share the finite intersection."""
    pairs = []
    domain = valid.astype(bool, copy=True)
    for other in ("B08", "B11"):
        pair = tuple(core.normalized_difference(x["B03"], x[other], valid, epsilon)
                     for x in (before, after))
        domain &= np.isfinite(pair[0]) & np.isfinite(pair[1])
        pairs.append(pair)
    # Delta is exported as float32. Unrepresentable differences have no usable measurement.
    with np.errstate(over="ignore", invalid="ignore"):
        domain &= np.isfinite(pairs[1][1] - pairs[1][0])
    if not domain.any():
        raise ValueError("no jointly valid pixels after masks and denominator checks")
    for a, b in pairs:
        a[~domain] = np.nan
        b[~domain] = np.nan
    return Indices(*pairs, domain)


def detect(core: ModuleType, pair: tuple, domain: np.ndarray, p: Parameters,
           pixel_area: float, spatial: bool = True) -> tuple[np.ndarray, list, dict]:
    """Pool histogram evidence across dates, classify, then filter eligible candidates."""
    a, b = pair
    ha, oa = core.histogram(a, domain, p.bins)
    hb, ob = core.histogram(b, domain, p.bins)
    threshold, fallback = p.threshold, False
    if p.mode == "otsu":
        threshold, fallback = core.otsu_threshold(ha + hb, p.threshold)
    classes = core.temporal_classify(a, b, domain, threshold, p.delta_min)
    eligible = classes == 2
    candidate = eligible
    if spatial and p.opening:
        candidate = core.dilate(core.erode(candidate, domain), domain)
    if spatial and p.closing:
        candidate = core.erode(core.dilate(candidate, domain), domain)
    minimum = math.ceil(p.min_area_m2/pixel_area) if p.min_area_m2 else p.min_pixels
    labels, rows = core.filter_components(np.asarray(candidate & eligible, dtype="uint8"),
                                          minimum if spatial else 1, p.connectivity)
    classes[eligible & (labels == 0)] = 4
    return classes, rows, dict(threshold=threshold, mode=p.mode, fallback=fallback,
                               outside_histogram_before=oa, outside_histogram_after=ob,
                               min_pixels=minimum if spatial else 1)
