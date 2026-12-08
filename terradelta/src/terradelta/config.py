"""TOML manifest validation. Relative local paths resolve against the manifest folder."""

from dataclasses import asdict, dataclass, replace
from datetime import date
import math
from pathlib import Path
import tomllib

from .demo_data import BANDS


@dataclass(frozen=True)
class Band:
    path: Path
    index: int
    scale: float = 1.0
    offset: float = 0.0


@dataclass(frozen=True)
class Scene:
    id: str
    date: str
    bands: dict[str, Band]
    mask: Band
    mask_kind: str


@dataclass(frozen=True)
class Parameters:
    mode: str = "fixed"
    threshold: float = 0.0
    delta_min: float = 0.10
    epsilon: float = 1e-6
    bins: int = 256
    min_pixels: int = 5
    min_area_m2: float | None = None
    connectivity: int = 8
    opening: bool = False
    closing: bool = False

    def __post_init__(self) -> None:
        if self.mode not in ("fixed", "otsu"):
            raise ValueError("mode must be fixed or otsu")
        if not all(math.isfinite(x) for x in (self.threshold, self.delta_min, self.epsilon)):
            raise ValueError("threshold, delta_min and epsilon must be finite")
        if self.delta_min < 0 or self.epsilon <= 0:
            raise ValueError("epsilon must be positive and delta_min nonnegative")
        if type(self.min_pixels) is not int or not 1 <= self.min_pixels <= 2**31-1:
            raise ValueError("min_pixels must be a positive int32")
        if self.min_area_m2 is not None and (not math.isfinite(self.min_area_m2)
                                             or self.min_area_m2 <= 0):
            raise ValueError("min_area_m2 must be positive and finite")
        if type(self.bins) is not int or not 2 <= self.bins <= 65536:
            raise ValueError("bins must be an integer in [2,65536]")
        if self.connectivity not in (4, 8) or type(self.connectivity) is not int:
            raise ValueError("connectivity must be 4 or 8")
        if type(self.opening) is not bool or type(self.closing) is not bool:
            raise ValueError("opening and closing must be boolean")


@dataclass(frozen=True)
class Config:
    path: Path
    before: Scene
    after: Scene
    crs: str
    resolution: float
    output: Path
    parameters: Parameters
    excluded_scl: tuple[int, ...]
    aoi: tuple[float, ...] | None
    aoi_crs: str | None
    reference: Band | None
    reference_kind: str | None
    seed: int | None

    def path_labels(self) -> dict[Path, str]:
        """Preserve project-relative paths and give external assets portable, disambiguated names."""
        import os

        paths = [self.path, self.output]
        for scene in (self.before, self.after):
            paths.extend(b.path for b in (*scene.bands.values(), scene.mask))
        if self.reference:
            paths.append(self.reference.path)
        anchor = self.path.parent
        if anchor.name == "configs":
            anchor = anchor.parent
        labels = {}
        for i, path in enumerate(dict.fromkeys(paths)):
            if path.is_relative_to(anchor):
                labels[path] = Path(os.path.relpath(path, self.path.parent)).as_posix()
            else:
                labels[path] = f"external/{i:02d}/{path.name}"
        return labels

    def snapshot(self) -> dict:
        """Portable effective configuration; strip personal absolute path prefixes."""
        labels = self.path_labels()

        def scrub(value):
            if isinstance(value, Path):
                return labels[value]
            if isinstance(value, dict):
                return {k: scrub(v) for k, v in value.items()}
            return value

        return scrub(asdict(self))


def load_config(path: Path, *, root: Path | None = None) -> Config:
    """Read a local manifest. Dashboard passes root to confine every path."""
    path = Path(path).resolve()
    root = root.resolve() if root else None

    def local(raw: str, must_exist: bool = True) -> Path:
        if not isinstance(raw, str) or not raw or "://" in raw or raw.startswith(("//", "\\\\", "/vsi")):
            raise ValueError("only local filesystem paths are supported")
        dest = (path.parent/raw).resolve()
        if root and not dest.is_relative_to(root):
            raise ValueError(f"path outside project: {dest.name}")
        if must_exist and not dest.is_file():
            raise ValueError(f"missing input {dest.name}; generate demo or prepare historical files")
        return dest

    if root and not path.is_relative_to(root):
        raise ValueError("config outside project")
    with path.open("rb") as stream:
        raw = tomllib.load(stream)
    if "prepared_manifest" in raw:
        path = local(raw["prepared_manifest"])
        with path.open("rb") as stream:
            raw = tomllib.load(stream)
        if "prepared_manifest" in raw:
            raise ValueError("prepared_manifest must point to an observation manifest")

    def band(entry: dict, optical: bool = False) -> Band:
        i = entry["index"]
        if type(i) is not int or i < 1:
            raise ValueError("band index must be a positive one-based integer")
        scale = float(entry["scale"] if optical else 1)
        offset = float(entry["offset"] if optical else 0)
        if not math.isfinite(scale) or scale <= 0 or not math.isfinite(offset):
            raise ValueError("invalid reflectance scale or offset")
        return Band(local(entry["path"]), i, scale, offset)

    def scene(entry: dict) -> Scene:
        when = date.fromisoformat(str(entry["date"])).isoformat()
        kind = entry["mask"]["kind"]
        if kind not in ("scl", "valid01"):
            raise ValueError("mask kind must be scl or valid01")
        ident = entry["id"]
        if not isinstance(ident, str) or not ident.strip():
            raise ValueError("scene ID is required")
        return Scene(ident, when, {k: band(entry["bands"][k], True) for k in BANDS},
                     band(entry["mask"]), kind)

    before, after = scene(raw["before"]), scene(raw["after"])
    if before.date >= after.date:
        raise ValueError("before date must precede after date")
    grid = raw["grid"]
    resolution = float(grid["resolution"])
    if not math.isfinite(resolution) or resolution <= 0:
        raise ValueError("resolution must be finite and positive")
    aoi = grid.get("aoi")
    if aoi is not None and (len(aoi) != 4 or not all(map(math.isfinite, aoi))
                            or aoi[0] >= aoi[2] or aoi[1] >= aoi[3] or not grid.get("aoi_crs")):
        raise ValueError("AOI needs ordered [left,bottom,right,top] and explicit aoi_crs")
    excluded = tuple(raw.get("exclude_scl", [0, 1, 3, 7, 8, 9, 10, 11]))
    if any(type(v) is not int or v not in range(12) for v in excluded) or 0 not in excluded:
        raise ValueError("exclude_scl must include 0 and only valid SCL codes")
    ref = raw.get("reference")
    if ref is not None and ref.get("kind") not in ("new_water", "post_water"):
        raise ValueError("reference kind must describe new_water or post_water")
    p = raw.get("parameters", {})
    if "min_area_m2" in p and "min_pixels" in p:
        raise ValueError("set only one minimum region size")
    return Config(path, before, after, grid["crs"], resolution, local(raw["output"], False),
                  Parameters(**p), excluded, tuple(aoi) if aoi else None, grid.get("aoi_crs"),
                  band(ref) if ref is not None else None, ref["kind"] if ref else None,
                  raw.get("seed"))


def overrides(config: Config, **changes) -> Config:
    """Return a revised, validated configuration for CLI or dashboard."""
    return replace(config, parameters=replace(config.parameters, **changes))
