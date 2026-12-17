"""Zero-dependency JSON-RPC 2.0 MCP server (stdio) for PhotonProof / photonqual-core.

Exposes deterministic photonic qualification, lineage auditing, and guardrailed
reliability tools to AI coding & engineering assistants (Claude Desktop, Cursor,
VS Code, Antigravity) so LLMs can inspect qualification bundles without
hallucinating physics, activation energies, or pass/fail verdicts.
"""

from __future__ import annotations

import json
import sys
from dataclasses import asdict
from typing import Any

from photonqual_core.audit import audit_change_case, render_markdown_packet
from photonqual_core.ingest import validate_csv_file
from photonqual_core.reliability import (
    arrhenius_acceleration,
    fit_weibull_censored,
    zero_failure_fit_bound,
)
from photonqual_core.schema import Case

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "photonproof-mcp", "version": "0.1.0"}

TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "validate_measurement_csv",
        "description": (
            "Atomically validate a photonic measurement CSV against a registered Case JSON "
            "manifest. Returns SHA-256 source provenance and exact row errors if rejected."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "case_path": {"type": "string", "description": "Path to Case JSON manifest."},
                "csv_path": {"type": "string", "description": "Path to measurement CSV file."},
            },
            "required": ["case_path", "csv_path"],
        },
    },
    {
        "name": "audit_change_case",
        "description": (
            "Run a deterministic JESD264-aligned qualification change-review audit comparing "
            "baseline vs. changed configurations. Surfaces paired deltas, independent lot "
            "counts, setup-switch confounders, missing calibrations, and explicit evidence gaps."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "case_path": {"type": "string", "description": "Path to Case JSON manifest."},
                "csv_path": {"type": "string", "description": "Path to measurement CSV file."},
            },
            "required": ["case_path", "csv_path"],
        },
    },
    {
        "name": "generate_change_review_packet",
        "description": (
            "Generate a reproducible Markdown engineering change-review packet with SHA-256 "
            "source and digest hashes. Never issues an automated qualification certificate."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "case_path": {"type": "string", "description": "Path to Case JSON manifest."},
                "csv_path": {"type": "string", "description": "Path to measurement CSV file."},
            },
            "required": ["case_path", "csv_path"],
        },
    },
    {
        "name": "evaluate_arrhenius_guardrail",
        "description": (
            "Compute Arrhenius thermal acceleration factor with explicit guardrails flagging "
            "unverified mechanisms, single-temperature extrapolation, or extreme AF (>200x)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "ea_ev": {"type": "number", "description": "Activation energy in eV (> 0)."},
                "t_use_c": {"type": "number", "description": "Use temperature in Celsius."},
                "t_stress_c": {"type": "number", "description": "Stress temperature in Celsius."},
                "ea_source": {"type": "string", "description": "Citation or source of Ea."},
                "mechanism_verified": {"type": "boolean", "description": "Whether FA verified mechanism invariance."},
                "n_stress_temperatures": {"type": "integer", "description": "Distinct stress temperature cells tested."},
            },
            "required": ["ea_ev", "t_use_c", "t_stress_c"],
        },
    },
    {
        "name": "evaluate_zero_failure_fit_guardrail",
        "description": (
            "Compute chi-squared upper FIT bound (failures per 1e9 device-hours) from a "
            "zero-failure test, blocking unsupported accelerated field-life transfer claims."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "n_devices": {"type": "integer", "description": "Distinct physical units tested."},
                "hours_per_device": {"type": "number", "description": "Stress hours per unit."},
                "confidence": {"type": "number", "description": "Confidence level in (0, 1), e.g. 0.6 or 0.9."},
                "acceleration_factor": {"type": "number", "description": "Applied acceleration factor (>= 1)."},
                "n_lots": {"type": "integer", "description": "Distinct independent manufacturing lots."},
                "mechanism_verified": {"type": "boolean", "description": "Whether mechanism transfer is FA-verified."},
            },
            "required": ["n_devices", "hours_per_device"],
        },
    },
    {
        "name": "fit_censored_weibull",
        "description": (
            "Fit a 2-parameter Weibull MLE with optional right-censored survival times, "
            "returning beta, eta, B10 life, and sample-size / regime warnings."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "failure_times": {
                    "type": "array",
                    "items": {"type": "number"},
                    "description": "Exact observed failure times (> 0).",
                },
                "censored_times": {
                    "type": "array",
                    "items": {"type": "number"},
                    "description": "Optional right-censored survivor times (> 0).",
                },
            },
            "required": ["failure_times"],
        },
    },
]


def _dispatch_tool(name: str, arguments: dict[str, Any]) -> tuple[str, bool]:
    try:
        if name == "validate_measurement_csv":
            case = Case.from_json_file(arguments["case_path"])
            preview = validate_csv_file(arguments["csv_path"], case)
            return (
                json.dumps(
                    {
                        "accepted": preview.accepted,
                        "source_file_sha256": preview.source_file_id,
                        "measurement_count": len(preview.measurements),
                        "errors": [asdict(e) for e in preview.errors],
                    },
                    indent=2,
                ),
                False,
            )

        if name == "audit_change_case":
            case = Case.from_json_file(arguments["case_path"])
            preview = validate_csv_file(arguments["csv_path"], case)
            if not preview.accepted:
                return (
                    json.dumps(
                        {
                            "accepted": False,
                            "source_file_sha256": preview.source_file_id,
                            "errors": [asdict(e) for e in preview.errors],
                        },
                        indent=2,
                    ),
                    True,
                )
            report = audit_change_case(case, preview.validated_batch(), preview.source_file_id)
            return json.dumps(asdict(report), indent=2), False

        if name == "generate_change_review_packet":
            case = Case.from_json_file(arguments["case_path"])
            preview = validate_csv_file(arguments["csv_path"], case)
            if not preview.accepted:
                return (
                    "Batch rejected before packet generation:\n"
                    + json.dumps([asdict(e) for e in preview.errors], indent=2),
                    True,
                )
            report = audit_change_case(case, preview.validated_batch(), preview.source_file_id)
            return render_markdown_packet(case, report), False

        if name == "evaluate_arrhenius_guardrail":
            res = arrhenius_acceleration(
                ea_ev=float(arguments["ea_ev"]),
                t_use_c=float(arguments["t_use_c"]),
                t_stress_c=float(arguments["t_stress_c"]),
                ea_source=str(arguments.get("ea_source", "unverified_assumption")),
                mechanism_verified=bool(arguments.get("mechanism_verified", False)),
                n_stress_temperatures=int(arguments.get("n_stress_temperatures", 1)),
            )
            return json.dumps(asdict(res), indent=2), False

        if name == "evaluate_zero_failure_fit_guardrail":
            res = zero_failure_fit_bound(
                n_devices=int(arguments["n_devices"]),
                hours_per_device=float(arguments["hours_per_device"]),
                confidence=float(arguments.get("confidence", 0.60)),
                acceleration_factor=float(arguments.get("acceleration_factor", 1.0)),
                n_lots=int(arguments.get("n_lots", 1)),
                mechanism_verified=bool(arguments.get("mechanism_verified", False)),
            )
            return json.dumps(asdict(res), indent=2), False

        if name == "fit_censored_weibull":
            res = fit_weibull_censored(
                failure_times=arguments["failure_times"],
                censored_times=arguments.get("censored_times", []),
            )
            return json.dumps(asdict(res), indent=2), False

        return f"Unknown tool: {name}", True
    except Exception as exc:  # noqa: BLE001
        return f"Tool execution error ({type(exc).__name__}): {exc}", True


def handle_request(message: dict[str, Any]) -> dict[str, Any] | None:
    """Process a single JSON-RPC 2.0 MCP message and return a response or None."""
    method = message.get("method")
    msg_id = message.get("id")
    params = message.get("params") or {}

    # Notifications have no id and require no reply
    if msg_id is None:
        return None

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            },
        }

    if method == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": TOOL_DEFINITIONS}}

    if method == "tools/call":
        tool_name = params.get("name", "")
        arguments = params.get("arguments") or {}
        text, is_error = _dispatch_tool(tool_name, arguments)
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "content": [{"type": "text", "text": text}],
                "isError": is_error,
            },
        }

    return {
        "jsonrpc": "2.0",
        "id": msg_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def main() -> int:
    """Run the newline-delimited JSON-RPC 2.0 MCP stdio loop."""
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError as exc:
            err = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {exc}"},
            }
            sys.stdout.write(json.dumps(err) + "\n")
            sys.stdout.flush()
            continue

        response = handle_request(message)
        if response is not None:
            sys.stdout.write(json.dumps(response) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
