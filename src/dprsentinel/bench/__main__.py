"""CLI entrypoint for `python -m dprsentinel.bench` (`make bench`)."""

from __future__ import annotations

import argparse
import json
import sys

from dprsentinel.bench.benchmark import DEFAULT_SEED, run_benchmark


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run DPR-Sentinel M8 fault-injection benchmark")
    parser.add_argument("--db", default="out/dprsentinel.db")
    parser.add_argument("--out-dir", default="out")
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--docs-accuracy", default="docs/accuracy.md")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--n-per-type", type=int, default=5)
    args = parser.parse_args(argv)

    res = run_benchmark(
        args.db,
        out_dir=args.out_dir,
        docs_accuracy_path=args.docs_accuracy,
        seed=args.seed,
        n_per_type=args.n_per_type,
        data_dir=args.data_dir,
    )
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
