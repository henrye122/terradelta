"""Command-line entry point. Geospatial dependencies are loaded only by commands that use them."""

import argparse
import json
from pathlib import Path
import sys


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="terradelta", description="Historical flood change detection")
    sub = parser.add_subparsers(dest="command", required=True)
    demo = sub.add_parser("demo", help="generate seeded synthetic GeoTIFFs")
    demo.add_argument("--out", type=Path, default=Path("data/demo"))
    for name, desc in (("run", "align, classify and export"), ("evaluate", "score independent labels")):
        cmd = sub.add_parser(name, help=desc)
        cmd.add_argument("--config", type=Path, required=True, help="local TOML manifest")
        cmd.add_argument("--backend", choices=("auto", "cpp", "python"), default="auto")
        cmd.add_argument("--mode", choices=("fixed", "otsu"), help="override MNDWI threshold mode")
        cmd.add_argument("--threshold", type=float, help="fixed threshold or Otsu fallback")
    bench = sub.add_parser("benchmark", help="measure parity-checked release C++ and Python")
    bench.add_argument("--out", type=Path, default=Path("results/benchmark.json"))
    args = parser.parse_args(argv)
    try:
        if args.command == "demo":
            from .demo_data import write_demo
            path = write_demo(args.out)
        elif args.command == "benchmark":
            from .benchmark import benchmark
            path = benchmark(args.out)
        else:
            from .config import load_config, overrides
            cfg = overrides(load_config(args.config), **{k: v for k, v in
                            (("mode", args.mode), ("threshold", args.threshold)) if v is not None})
            from .pipeline import evaluate, run
            path = (run if args.command == "run" else evaluate)(cfg, args.backend)
            if args.command == "run":
                for message in json.loads((path/"report.json").read_text())["warnings"]:
                    print("warning:", message, file=sys.stderr)
        print(path)
        return 0
    except (OSError, ValueError, KeyError, RuntimeError, ImportError, TypeError) as exc:
        print(f"terradelta {args.command}: {exc}", file=sys.stderr)
        return 1
