"""CLI entry point for DPR-Sentinel (`python -m dprsentinel`)."""

from __future__ import annotations

import argparse
import json
import pathlib
import sys

from dprsentinel.extract import run_extraction
from dprsentinel.ingest.pipeline import ingest_directory
from dprsentinel.match import run_matching
from dprsentinel.store.db import CanonicalStore


def _cmd_ingest(args: argparse.Namespace) -> int:
    out_dir = pathlib.Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    db_path = out_dir / "dprsentinel.db"
    with CanonicalStore(db_path) as store:
        report = ingest_directory(
            args.data_dir,
            store,
            out_dir=out_dir,
            profile_name=args.profile,
        )
        extracted = run_extraction(store, profile_name=args.profile)
        matched = run_matching(store)
    print(
        json.dumps(
            {
                "documents_ingested": report["documents_ingested"],
                "total_pages_or_sheets": report["total_pages_or_sheets"],
                "total_elements": report["total_elements"],
                "extracted": extracted,
                "matched": matched,
                "issues_count": report["issues_count"],
                "elapsed_seconds": report["elapsed_seconds"],
                "throughput_pages_per_min": report["throughput_pages_per_min"],
                "db_path": str(db_path),
            },
            indent=2,
        )
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dprsentinel",
        description="DPR-Sentinel: Evidence-linked National Highway DPR review assistant",
    )
    sub = parser.add_subparsers(dest="command", required=False)

    p_ingest = sub.add_parser("ingest", help="Ingest DPR package into canonical store")
    p_ingest.add_argument("--data-dir", default="data", help="Input DPR directory")
    p_ingest.add_argument("--out-dir", default="out", help="Output directory")
    p_ingest.add_argument("--profile", default="default", help="Config profile name")
    p_ingest.set_defaults(func=_cmd_ingest)

    p_demo = sub.add_parser("demo", help="Run DPR-Sentinel end-to-end demo pipeline")
    p_demo.add_argument("--data-dir", default="data", help="Input DPR directory")
    p_demo.add_argument("--out-dir", default="out", help="Output directory")
    p_demo.add_argument("--profile", default="default", help="Config profile name")
    p_demo.add_argument("--no-ui", action="store_true", help="Run pipeline without launching UI")
    p_demo.set_defaults(func=_cmd_ingest)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not hasattr(args, "func"):
        parser.print_help()
        return 0
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
