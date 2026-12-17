"""Command-line interface for photonqual-core."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from .adapters import normalize_cmis_telemetry_csv
from .audit import audit_change_case, render_markdown_packet
from .ingest import validate_csv_file
from .schema import Case


def _cmd_validate(args: argparse.Namespace) -> int:
    case = Case.from_json_file(args.case)
    preview = validate_csv_file(args.csv, case)
    payload = {
        "accepted": preview.accepted,
        "source_file_sha256": preview.source_file_id,
        "measurement_count": len(preview.measurements),
        "errors": [asdict(e) for e in preview.errors],
    }
    print(json.dumps(payload, indent=2))
    return 0 if preview.accepted else 2


def _cmd_audit(args: argparse.Namespace) -> int:
    case = Case.from_json_file(args.case)
    preview = validate_csv_file(args.csv, case)
    if not preview.accepted:
        print(
            json.dumps(
                {
                    "accepted": False,
                    "source_file_sha256": preview.source_file_id,
                    "errors": [asdict(e) for e in preview.errors],
                },
                indent=2,
            ),
            file=sys.stderr,
        )
        return 2
    report = audit_change_case(case, preview.validated_batch(), preview.source_file_id)
    if args.format == "markdown":
        out = render_markdown_packet(case, report)
    else:
        out = json.dumps(asdict(report), indent=2)
    if args.output:
        Path(args.output).write_text(out, encoding="utf-8")
    else:
        print(out)
    return 0


def _cmd_normalize_cmis(args: argparse.Namespace) -> int:
    raw = Path(args.input).read_text(encoding="utf-8")
    res = normalize_cmis_telemetry_csv(
        raw,
        lot_id=args.lot_id,
        config_id=args.config_id,
        stress_run_id=args.stress_run_id,
        setup_id=args.setup_id,
        calibration_id=args.calibration_id or "",
        stage=args.stage,
    )
    if args.output:
        Path(args.output).write_text(res.csv_text, encoding="utf-8")
    else:
        print(res.csv_text)
    if res.warnings:
        for w in res.warnings:
            print(f"WARNING: {w}", file=sys.stderr)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="photonqual",
        description="JESD264-aligned photonic qualification lineage & change-review CLI.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_val = sub.add_parser("validate", help="Atomically validate a measurement CSV against a Case JSON.")
    p_val.add_argument("--case", required=True, help="Path to case manifest JSON.")
    p_val.add_argument("--csv", required=True, help="Path to measurement CSV.")
    p_val.set_defaults(func=_cmd_validate)

    p_aud = sub.add_parser("audit", help="Run full change-evidence audit and output JSON or Markdown packet.")
    p_aud.add_argument("--case", required=True, help="Path to case manifest JSON.")
    p_aud.add_argument("--csv", required=True, help="Path to measurement CSV.")
    p_aud.add_argument("--format", choices=("json", "markdown"), default="markdown")
    p_aud.add_argument("--output", help="Optional output file path.")
    p_aud.set_defaults(func=_cmd_audit)

    p_cmis = sub.add_parser("normalize-cmis", help="Normalize OCP/CMIS telemetry CSV into photonqual format.")
    p_cmis.add_argument("--input", required=True, help="Input CMIS telemetry CSV.")
    p_cmis.add_argument("--lot-id", required=True)
    p_cmis.add_argument("--config-id", required=True)
    p_cmis.add_argument("--stress-run-id", required=True)
    p_cmis.add_argument("--setup-id", required=True)
    p_cmis.add_argument("--calibration-id", default="")
    p_cmis.add_argument("--stage", default="interim")
    p_cmis.add_argument("--output", help="Optional output CSV path.")
    p_cmis.set_defaults(func=_cmd_normalize_cmis)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
