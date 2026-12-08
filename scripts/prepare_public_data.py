"""Prepare offline Sentinel-2 SAFE products for the documented EMSR664 case study."""

import argparse
from datetime import date
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import tomllib
import xml.etree.ElementTree as ET

from terradelta.demo_data import BANDS
from terradelta.reports import digest, dump

# ESA physical band IDs in the Level-2A product XML, including B8A.
BAND_IDS = {"B02": 1, "B03": 2, "B04": 3, "B08": 7, "B11": 11}


def metadata(safe: Path) -> tuple[str, str, dict]:
    """Use product-specific quantification and offsets, preserving the SAFE product ID."""
    root = ET.parse(safe/"MTD_MSIL2A.xml").getroot()
    for node in root.iter():
        node.tag = node.tag.rsplit("}", 1)[-1]

    def required(tag):
        value = root.findtext(".//"+tag)
        if not value:
            raise ValueError(f"{safe.name}: missing {tag}")
        return value.strip()

    date_string = date.fromisoformat(required("PRODUCT_START_TIME")[:10]).isoformat()
    quant = float(required("BOA_QUANTIFICATION_VALUE"))
    baseline = float(required("PROCESSING_BASELINE"))
    if not math.isfinite(quant) or quant <= 0 or not math.isfinite(baseline):
        raise ValueError("invalid quantification value or processing baseline")
    offsets = {int(n.attrib["band_id"]): float(n.text) for n in root.iter("BOA_ADD_OFFSET")}
    if baseline >= 4 or offsets:
        missing = [k for k, i in BAND_IDS.items() if i not in offsets]
        if missing:
            raise ValueError(f"missing BOA_ADD_OFFSET for {missing}")
    scales = {k: (1/quant, offsets.get(i, 0)/quant) for k, i in BAND_IDS.items()}
    if not all(math.isfinite(pair[1]) for pair in scales.values()):
        raise ValueError("nonfinite BOA offset")
    return required("PRODUCT_URI"), date_string, scales


def copy_crop(source: Path, dest: Path, extent: list, extent_crs: str) -> None:
    """Window raw DNs, retaining a collar for interpolation and encoding original DN zero as nodata."""
    import rasterio
    from rasterio.warp import transform_bounds
    from rasterio.windows import Window, from_bounds

    with rasterio.open(source) as ds:
        bounds = transform_bounds(extent_crs, ds.crs, *extent, densify_pts=41)
        window = from_bounds(*bounds, transform=ds.transform)
        x, y = math.floor(window.col_off)-4, math.floor(window.row_off)-4
        right = math.ceil(window.col_off+window.width)+4
        bottom = math.ceil(window.row_off+window.height)+4
        try:
            window = Window(x, y, right-x, bottom-y).intersection(Window(0, 0, ds.width, ds.height))
        except rasterio.errors.WindowError as exc:
            raise ValueError(f"{source.name} does not cover the case AOI") from exc
        a = ds.read(1, window=window, masked=True).filled(0)
        with rasterio.open(dest, "w", driver="GTiff", width=a.shape[1], height=a.shape[0],
                           count=1, dtype=a.dtype, crs=ds.crs, transform=ds.window_transform(window),
                           compress="deflate", nodata=0) as output:
            output.write(a, 1)


def prepare(recipe: Path, before: Path, after: Path, dest: Path, reference: Path | None,
            kind: str | None, source: str | None, observation: str | None) -> Path:
    """Crop one granule per observation, record data origins and produce a runnable config."""
    if dest.exists():
        raise ValueError("preparation destination already exists; choose a new --out")
    with recipe.open("rb") as f:
        case = tomllib.load(f)
    grid = case["grid"]
    q = json.dumps
    lines = ['output = "runs"', "[grid]", f"crs = {q(grid['crs'])}",
             f"resolution = {grid['resolution']}", f"aoi = {grid['aoi']}",
             f"aoi_crs = {q(grid['aoi_crs'])}"]
    provenance = dict(case=case, processing_level="Sentinel-2 L2A BOA", scenes={},
                      attribution="Contains modified Copernicus Sentinel data (2023).",
                      license="Copernicus Sentinel Data Legal Notice; retain original provider terms.")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dates = []
    with TemporaryDirectory(dir=dest.parent) as temp:
        stage = Path(temp)/"products"
        stage.mkdir()
        for side, safe in (("before", before), ("after", after)):
            ident, when, scales = metadata(safe)
            dates.append(when)
            lo, hi = case[side+"_window"]
            if not lo <= when <= hi:
                raise ValueError(f"{side} date {when} outside case search window {lo}..{hi}")
            scene = dict(id=ident, acquisition_date=when, provider=case["provider"],
                         metadata_sha256=digest(safe/"MTD_MSIL2A.xml"), assets={})
            lines.extend([f"[{side}]", f"id = {q(ident)}", f"date = {q(when)}",
                          f"[{side}.mask]", 'kind = "scl"', f'path = "{side}_SCL.tif"',
                          "index = 1", f"[{side}.bands]"])
            for band in (*BANDS, "SCL"):
                res = "20m" if band in ("B11", "SCL") else "10m"
                matches = sorted(safe.glob(f"GRANULE/*/IMG_DATA/R{res}/*_{band}_{res}.jp2"))
                if len(matches) != 1:
                    raise ValueError(f"expected one {band} {res} granule for {ident}, found {len(matches)}")
                original = matches[0]
                fname = f"{side}_{band}.tif"
                copy_crop(original, stage/fname, grid["aoi"], grid["aoi_crs"])
                scene["assets"][band] = dict(source=original.relative_to(safe).as_posix(),
                    sha256=digest(original), prepared_sha256=digest(stage/fname), resolution=res, index=1)
                if band != "SCL":
                    scale, offset = scales[band]
                    lines.append(f'{band} = {{path = "{fname}", index = 1, scale = {scale}, offset = {offset}}}')
                    scene["assets"][band].update(scale=scale, offset=offset)
            provenance["scenes"][side] = scene
        if dates[0] >= dates[1]:
            raise ValueError("before must precede after")
        if reference is not None:
            import shutil
            from datetime import datetime

            if kind not in ("new_water", "post_water") or not source or not observation:
                raise ValueError("include --label-kind, --label-source and --label-time for a reference")
            if datetime.fromisoformat(observation.replace("Z", "+00:00")).utcoffset() is None:
                raise ValueError("label time must include UTC offset")
            shutil.copyfile(reference, stage/"reference.tif")
            lines.extend(["[reference]", f"kind = {q(kind)}", 'path = "reference.tif"', "index = 1"])
            provenance["reference"] = dict(source_id=source, acquisition=observation, kind=kind,
                                           sha256=digest(reference), attribution="European Union, Copernicus EMS",
                                           provider=case["activation"])
        (stage/"manifest.toml").write_text("\n".join(lines)+"\n", encoding="utf-8")
        dump(stage/"source_manifest.json", provenance)
        stage.rename(dest)
    return dest/"manifest.toml"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--recipe", type=Path, default=Path("configs/historical_example.toml"))
    p.add_argument("--before-safe", required=True, type=Path)
    p.add_argument("--after-safe", required=True, type=Path)
    p.add_argument("--out", type=Path, default=Path("data/historical"))
    p.add_argument("--reference", type=Path, help="independent 0/1/255 GeoTIFF")
    p.add_argument("--label-kind", choices=["new_water", "post_water"])
    p.add_argument("--label-source", help="EMS AOI, product ID and version")
    p.add_argument("--label-time", help="UTC observation time, for example 2023-05-17T16:56:00Z")
    args = p.parse_args()
    try:
        print(prepare(args.recipe, args.before_safe, args.after_safe, args.out, args.reference,
                      args.label_kind, args.label_source, args.label_time))
    except (KeyError, OSError, ValueError, ET.ParseError) as exc:
        p.exit(1, f"prepare_public_data: {exc}\n")


if __name__ == "__main__":
    main()
