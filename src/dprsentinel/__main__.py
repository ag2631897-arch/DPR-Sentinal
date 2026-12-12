"""CLI entry point for DPR-Sentinel (`python -m dprsentinel`)."""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import subprocess
import sys

from dprsentinel.demo_data import ensure_synthetic_demo_package
from dprsentinel.extract import run_extraction
from dprsentinel.ingest.pipeline import ingest_directory
from dprsentinel.match import run_matching
from dprsentinel.observe import (
    export_findings_json,
    export_findings_xlsx,
    validate_and_generate_findings,
)
from dprsentinel.store.db import CanonicalStore


def run_full_pipeline(
    data_dir: pathlib.Path | str,
    out_dir: pathlib.Path | str,
    *,
    profile: str = "default",
    skip_ingest: bool = False,
) -> dict:
    out_path = pathlib.Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    db_path = out_path / "dprsentinel.db"

    with CanonicalStore(db_path) as store:
        ingest_report = None
        if not skip_ingest:
            ingest_report = ingest_directory(
                data_dir,
                store,
                out_dir=out_path,
                profile_name=profile,
            )
        extracted = run_extraction(store, profile_name=profile)
        matched = run_matching(store)
        findings, val_stats = validate_and_generate_findings(store)
        json_out = export_findings_json(
            findings,
            out_path / "findings.json",
            llm_mode=val_stats["llm_mode"],
            rule_pack_version=val_stats["rule_pack_version"],
        )
        xlsx_out = export_findings_xlsx(
            findings,
            out_path / "findings.xlsx",
            llm_mode=val_stats["llm_mode"],
            rule_pack_version=val_stats["rule_pack_version"],
        )

    return {
        "db_path": str(db_path),
        "ingest": (
            {
                "documents_ingested": ingest_report["documents_ingested"],
                "total_pages_or_sheets": ingest_report["total_pages_or_sheets"],
                "total_elements": ingest_report["total_elements"],
                "issues_count": ingest_report["issues_count"],
                "elapsed_seconds": ingest_report["elapsed_seconds"],
                "throughput_pages_per_min": ingest_report["throughput_pages_per_min"],
            }
            if ingest_report
            else "skipped"
        ),
        "extracted": extracted,
        "matched": matched,
        "validation": val_stats,
        "exports": {"json": str(json_out), "xlsx": str(xlsx_out)},
    }


def _cmd_pipeline(args: argparse.Namespace) -> int:
    summary = run_full_pipeline(
        args.data_dir,
        args.out_dir,
        profile=args.profile,
        skip_ingest=getattr(args, "skip_ingest", False),
    )
    print(json.dumps(summary, indent=2))
    return 0


def _has_dpr_files(data_dir: pathlib.Path) -> bool:
    if not data_dir.is_dir():
        return False
    return any(p.is_file() and p.suffix.lower() in {".pdf", ".xlsx"} for p in data_dir.rglob("*"))


def _cmd_demo(args: argparse.Namespace) -> int:
    data_path = pathlib.Path(args.data_dir)
    out_path = pathlib.Path(args.out_dir)
    db_path = out_path / "dprsentinel.db"

    if getattr(args, "synthetic_if_empty", False) and not _has_dpr_files(data_path):
        data_path = ensure_synthetic_demo_package(out_path / "synthetic_demo")
        print(f"No files in '{args.data_dir}'; generated synthetic showcase DPR in '{data_path}'.")

    skip_ingest = bool(args.skip_ingest and db_path.is_file())
    summary = run_full_pipeline(
        data_path,
        args.out_dir,
        profile=args.profile,
        skip_ingest=skip_ingest,
    )
    print(json.dumps(summary, indent=2))

    if not args.no_ui:
        ui_app = pathlib.Path(__file__).resolve().parent / "ui" / "app.py"
        if ui_app.is_file():
            port = str(getattr(args, "port", None) or os.environ.get("PORT", "8501"))
            address = str(getattr(args, "address", None) or "0.0.0.0")
            cmd = [
                sys.executable,
                "-m",
                "streamlit",
                "run",
                str(ui_app),
                "--server.port",
                port,
                "--server.address",
                address,
            ]
            if getattr(args, "headless", False):
                cmd.extend(["--server.headless", "true"])
            cmd.extend(
                [
                    "--",
                    "--db",
                    str(db_path),
                    "--out-dir",
                    str(out_path),
                    "--data-dir",
                    str(data_path),
                ]
            )
            return subprocess.call(cmd)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dprsentinel",
        description="DPR-Sentinel: Evidence-linked National Highway DPR review assistant",
    )
    sub = parser.add_subparsers(dest="command", required=False)

    p_run = sub.add_parser("run", help="Run full ingest -> extract -> match -> validate -> export pipeline")
    p_run.add_argument("--data-dir", default="data", help="Input DPR directory")
    p_run.add_argument("--out-dir", default="out", help="Output directory")
    p_run.add_argument("--profile", default="default", help="Config profile name")
    p_run.add_argument("--skip-ingest", action="store_true", help="Reuse existing ingested DB elements")
    p_run.set_defaults(func=_cmd_pipeline)

    p_demo = sub.add_parser("demo", help="Run DPR-Sentinel pipeline and launch Review UI")
    p_demo.add_argument("--data-dir", default="data", help="Input DPR directory")
    p_demo.add_argument("--out-dir", default="out", help="Output directory")
    p_demo.add_argument("--profile", default="default", help="Config profile name")
    p_demo.add_argument("--skip-ingest", action="store_true", help="Reuse existing DB if present")
    p_demo.add_argument(
        "--synthetic-if-empty",
        action="store_true",
        help="Generate a non-confidential synthetic DPR showcase if --data-dir has no PDF/XLSX files",
    )
    p_demo.add_argument("--port", default=None, help="Streamlit server port (defaults to $PORT or 8501)")
    p_demo.add_argument("--address", default="0.0.0.0", help="Streamlit bind address")
    p_demo.add_argument("--headless", action="store_true", help="Run Streamlit in headless mode")
    p_demo.add_argument("--no-ui", action="store_true", help="Run pipeline without launching Streamlit UI")
    p_demo.set_defaults(func=_cmd_demo)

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
