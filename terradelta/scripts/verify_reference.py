"""Reproduce the offline array-level experiment and optional single-backend timings."""

import argparse
from dataclasses import replace
from pathlib import Path
import platform
from statistics import median
from time import perf_counter

import numpy as np

from terradelta import reference as core
from terradelta.config import Parameters
from terradelta.demo_data import SEED, scene_arrays
from terradelta.engine import detect, indices
from terradelta.metrics import evaluate_mask
from terradelta.reports import COLORS, LEGEND, dump, rgb_pair


def buffers(side: int) -> tuple:
    (before, va), (after, vb), truth = scene_arrays(side)
    valid = np.isin(va, [2, 4, 5, 6]) & np.isin(vb, [2, 4, 5, 6])
    return before, after, valid, truth


def verify(out: Path, timings: bool) -> None:
    """Write measured synthetic metrics, a true pixel rendering and optional reference timings."""
    from PIL import Image, ImageColor, ImageDraw, ImageFont

    out.mkdir(parents=True, exist_ok=True)
    before, after, valid, truth = buffers(96)
    p = Parameters()
    idx = indices(core, before, after, valid, p.epsilon)
    result = {}
    for name, pair, params in (("ndwi_fixed", idx.ndwi, replace(p, delta_min=0)),
                               ("mndwi_fixed", idx.mndwi, p),
                               ("mndwi_otsu", idx.mndwi, replace(p, mode="otsu"))):
        for filtered in (False, True):
            codes, rows, decision = detect(core, pair, idx.valid, params, 400, filtered)
            pred = np.where(idx.valid, codes == 2, 255).astype("uint8")
            metrics, _ = evaluate_mask(pred, truth, 400)
            result[name+("_filtered" if filtered else "_raw")] = dict(
                metrics=metrics, threshold=decision, components=len(rows))
    codes, rows, _ = detect(core, idx.mndwi, idx.valid, p, 400)
    assert rows == [[1, 768, 24, 32, 71, 47]]
    np.testing.assert_array_equal(codes == 2, truth == 1)
    dump(out/"reference_evaluation.json", dict(scope="in-memory reference, synthetic geometry",
         python=platform.python_version(), numpy=np.__version__, seed=SEED,
         pixels=int(codes.size), valid=int(idx.valid.sum()), invalid=int((~idx.valid).sum()),
         class_counts={str(k): int((codes == k).sum()) for k in LEGEND}, methods=result))
    panels, _ = rgb_pair(before, after, idx.valid)
    palette = np.zeros((256, 3), dtype="uint8")
    for k, c in zip(LEGEND, COLORS, strict=True):
        palette[k] = ImageColor.getrgb(c)
    panels.append(palette[codes])
    canvas = Image.new("RGB", (926, 400), "#ffffff")
    draw = ImageDraw.Draw(canvas)
    title_font = ImageFont.load_default(size=20)
    font = ImageFont.load_default(size=14)
    for i, (title, array) in enumerate(zip(("Before · RGB", "After · RGB", "Detected change"),
                                           panels, strict=True)):
        x = 12+i*306
        draw.text((x, 10), title, font=title_font, fill="#222a32")
        canvas.paste(Image.fromarray(array).resize((288, 288), Image.Resampling.NEAREST), (x, 42))
    for i, (name, color) in enumerate(zip(LEGEND.values(), COLORS, strict=True)):
        x = 12+i*151
        draw.rectangle((x, 351, x+13, 364), fill=color)
        draw.text((x+18, 349), name, font=font, fill="#222a32")
    draw.text((12, 377), "Seed 4107  |  20 m synthetic grid  |  768 newly inundated pixels  |  0.3072 km²",
              font=font, fill="#3e4c57")
    canvas.save(out/"synthetic_reference.png")
    if timings:
        measurements = []
        for side in (512, 1024, 2048):
            a, b, domain, _ = buffers(side)

            def work():
                pair = indices(core, a, b, domain, p.epsilon)
                return detect(core, pair.mndwi, pair.valid, p, 400)
            work()
            seconds = []
            for _ in range(5):
                start = perf_counter()
                work()
                seconds.append(perf_counter()-start)
            mid = median(seconds)
            measurements.append(dict(width=side, height=side, samples_s=seconds, median_s=mid,
                                mad_s=median(abs(x-mid) for x in seconds), pixels_per_second=side**2/mid))
        dump(out/"reference_timing.json", dict(scope="Python numerical core only", seed=SEED,
             iterations=5, warmups=1, cpu=platform.processor(), os=platform.platform(),
             python=platform.python_version(), numpy=np.__version__, results=measurements))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("results/reference"))
    parser.add_argument("--timings", action="store_true")
    args = parser.parse_args()
    verify(args.out, args.timings)
