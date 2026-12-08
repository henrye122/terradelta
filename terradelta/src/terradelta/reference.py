"""Deterministic, handwritten reference kernels. Arrays use row-major order."""

from collections import deque
import math

import numpy as np

F32 = np.dtype("float32")
U8 = np.dtype("uint8")


def _array(a: np.ndarray, dtypes: tuple, shape: tuple | None = None) -> np.ndarray:
    if not isinstance(a, np.ndarray) or a.dtype not in dtypes:
        raise TypeError(f"expected ndarray with dtype in {dtypes}")
    if a.ndim != 2 or not a.size or not a.flags.c_contiguous:
        raise ValueError("expected nonempty contiguous 2-D array")
    if a.size > 2**31-1:
        raise ValueError("grid exceeds int32 label capacity")
    if shape is not None and a.shape != shape:
        raise ValueError("array shapes must match")
    return a


def _mask(a: np.ndarray, shape: tuple | None = None) -> np.ndarray:
    _array(a, (U8, np.dtype(bool)), shape)
    if a.dtype == U8 and a.max() > 1:
        raise ValueError("binary mask must contain only 0 and 1")
    return a.astype(bool, copy=False)


def normalized_difference(g: np.ndarray, other: np.ndarray, valid: np.ndarray,
                          epsilon: float = 1e-6) -> np.ndarray:
    """Return (G-X)/(G+X) in O(N); use double intermediates, NaN for invalid."""
    _array(g, (F32,))
    _array(other, (F32,), g.shape)
    keep = _mask(valid, g.shape)
    if not math.isfinite(epsilon) or epsilon <= 0:
        raise ValueError("epsilon must be finite and positive")
    a, b = g.astype("float64"), other.astype("float64")
    out = np.full(g.shape, np.nan, dtype=F32)
    with np.errstate(invalid="ignore", over="ignore"):
        den = a + b
        keep = keep & np.isfinite(a) & np.isfinite(b) & (np.abs(den) >= epsilon)
        np.divide(a - b, den, out=out, where=keep)
    out[~np.isfinite(out)] = np.nan
    return out


def histogram(index: np.ndarray, valid: np.ndarray, bins: int = 256) -> tuple:
    """Uniform [-1,1] bins, right endpoint inclusive; return counts and outliers."""
    _array(index, (F32,))
    keep = _mask(valid, index.shape) & np.isfinite(index)
    if type(bins) is not int or not 2 <= bins <= 65536:
        raise ValueError("bins must be an integer in [2,65536]")
    inside = (index >= -1) & (index <= 1)
    values = index[keep & inside].astype("float64")
    ids = np.minimum(((values + 1) * (bins / 2)).astype(np.intp), bins - 1)
    return np.bincount(ids, minlength=bins).astype("uint64"), int((keep & ~inside).sum())


def otsu_threshold(counts: np.ndarray, fallback: float = 0.0) -> tuple[float, bool]:
    """Maximize between-class variance using integer moments; first maximum wins."""
    if not isinstance(counts, np.ndarray) or counts.dtype != np.uint64:
        raise TypeError("counts must be uint64")
    if counts.ndim != 1 or not counts.flags.c_contiguous or not 2 <= len(counts) <= 65536:
        raise ValueError("expected a contiguous histogram of length 2..65536")
    if not math.isfinite(fallback):
        raise ValueError("fallback must be finite")
    h = counts.tolist()
    n, moment = sum(h), sum(i * v for i, v in enumerate(h))
    if n > 2**32:
        raise ValueError("pooled histogram exceeds 2^32 samples")
    left = partial = 0
    best_num, best_den, boundary = 0, 1, None
    for i, count in enumerate(h[:-1]):
        left += count
        partial += i * count
        if left and left < n and count:
            # Score proportional to w0*w1*(mu0-mu1)^2, using bin index units.
            numerator = (moment*left - partial*n)**2
            denominator = left*(n-left)
            if boundary is None or numerator*best_den > best_num*denominator:
                best_num, best_den, boundary = numerator, denominator, i + 1
    if boundary is None:
        return float(fallback), True
    return -1.0 + 2.0 * boundary / len(h), False


def temporal_classify(before: np.ndarray, after: np.ndarray, valid: np.ndarray,
                      threshold: float, delta_min: float) -> np.ndarray:
    """Assign 0 dry, 1 persistent, 2 new, 3 receded, 4 ambiguous, 255 invalid."""
    _array(before, (F32,))
    _array(after, (F32,), before.shape)
    keep = _mask(valid, before.shape) & np.isfinite(before) & np.isfinite(after)
    if not math.isfinite(threshold) or not math.isfinite(delta_min) or delta_min < 0:
        raise ValueError("threshold must be finite and minimum delta finite and nonnegative")
    a, b = before.astype("float64"), after.astype("float64")
    wet_a, wet_b = a > threshold, b > threshold
    codes = np.zeros(a.shape, dtype=U8)
    codes[wet_a & wet_b] = 1
    codes[wet_a & ~wet_b] = 3
    crossing = ~wet_a & wet_b
    codes[crossing] = 4
    with np.errstate(invalid="ignore"):
        codes[crossing & ((b - a) >= delta_min)] = 2
    codes[~keep] = 255
    return codes


def _morph(mask: np.ndarray, valid: np.ndarray, erosion: bool) -> np.ndarray:
    domain = _mask(valid)
    active = _mask(mask, domain.shape) & domain
    h, w = active.shape
    padded = np.pad(active, 1)
    out = np.full(active.shape, erosion)
    op = np.logical_and if erosion else np.logical_or
    for r in range(3):
        for c in range(3):
            op(out, padded[r:r+h, c:c+w], out=out)
    return (out & domain).astype(U8)


def erode(mask: np.ndarray, valid: np.ndarray) -> np.ndarray:
    """3x3 square erosion in O(9N); invalid and exterior cells are background."""
    return _morph(mask, valid, True)


def dilate(mask: np.ndarray, valid: np.ndarray) -> np.ndarray:
    """3x3 square dilation in O(9N), restricted to the valid domain."""
    return _morph(mask, valid, False)


def label_components(mask: np.ndarray, connectivity: int = 8) -> tuple[np.ndarray, list]:
    """Row-major BFS in O(N). Rows: [id,count,min_row,min_col,max_row,max_col], inclusive."""
    active = _mask(mask)
    if connectivity not in (4, 8):
        raise ValueError("connectivity must be 4 or 8")
    h, w = active.shape
    if active.size > np.iinfo(np.int32).max:
        raise ValueError("grid exceeds int32 label capacity")
    offsets = [(-1, 0), (0, -1), (0, 1), (1, 0)]
    if connectivity == 8:
        offsets += [(-1, -1), (-1, 1), (1, -1), (1, 1)]
    labels = np.zeros(active.shape, dtype="int32")
    rows = []
    for flat in np.flatnonzero(active):
        r, c = divmod(int(flat), w)
        if labels[r, c]:
            continue
        ident = len(rows) + 1
        labels[r, c] = ident
        queue = deque([(r, c)])
        count, top, left, bottom, right = 0, r, c, r, c
        while queue:
            y, x = queue.popleft()
            count += 1
            top, left = min(top, y), min(left, x)
            bottom, right = max(bottom, y), max(right, x)
            for dy, dx in offsets:
                yy, xx = y + dy, x + dx
                if 0 <= yy < h and 0 <= xx < w and active[yy, xx] and labels[yy, xx] == 0:
                    labels[yy, xx] = ident
                    queue.append((yy, xx))
        rows.append([ident, count, top, left, bottom, right])
    return labels, rows


def filter_components(mask: np.ndarray, min_pixels: int = 5,
                      connectivity: int = 8) -> tuple[np.ndarray, list]:
    """Remove undersized regions and compact surviving IDs in scan order, O(N)."""
    if type(min_pixels) is not int or not 1 <= min_pixels <= 2**31 - 1:
        raise ValueError("min_pixels must be a positive int32")
    labels, rows = label_components(mask, connectivity)
    lookup = np.zeros(len(rows) + 1, dtype="int32")
    kept = []
    for ident, count, *bounds in rows:
        if count >= min_pixels:
            lookup[ident] = len(kept) + 1
            kept.append([len(kept) + 1, count, *bounds])
    return lookup[labels], kept
