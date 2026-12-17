"""Unit and live stdio subprocess tests for photonproof-mcp JSON-RPC 2.0 server."""

import json
import os
import subprocess
import sys
from pathlib import Path

from photonproof_mcp.server import handle_request

REPO_ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = REPO_ROOT / "examples"


def test_mcp_initialize_and_tools_list():
    init_resp = handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert init_resp is not None
    assert init_resp["result"]["serverInfo"]["name"] == "photonproof-mcp"

    # Notification returns None
    assert handle_request({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None

    list_resp = handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert list_resp is not None
    names = {t["name"] for t in list_resp["result"]["tools"]}
    assert {
        "validate_measurement_csv",
        "audit_change_case",
        "generate_change_review_packet",
        "evaluate_arrhenius_guardrail",
        "evaluate_zero_failure_fit_guardrail",
        "fit_censored_weibull",
    }.issubset(names)


def test_mcp_live_stdio_subprocess_roundtrip():
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO_ROOT / "src")

    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {
                "name": "audit_change_case",
                "arguments": {
                    "case_path": str(EXAMPLES / "cure_change_case.json"),
                    "csv_path": str(EXAMPLES / "cure_change_valid.csv"),
                },
            },
        },
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "evaluate_arrhenius_guardrail",
                "arguments": {"ea_ev": 0.7, "t_use_c": 40.0, "t_stress_c": 85.0},
            },
        },
    ]
    stdin_payload = "\n".join(json.dumps(r) for r in requests) + "\n"

    proc = subprocess.run(
        [sys.executable, "-m", "photonproof_mcp.server"],
        input=stdin_payload,
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    lines = [json.loads(line) for line in proc.stdout.strip().splitlines()]
    assert len(lines) == 3  # notification produces no response

    audit_body = json.loads(lines[1]["result"]["content"][0]["text"])
    assert lines[1]["result"]["isError"] is False
    assert audit_body["status"] == "INSUFFICIENT_EVIDENCE"

    arr_body = json.loads(lines[2]["result"]["content"][0]["text"])
    assert arr_body["acceleration_factor"] > 20.0
    assert any("UNVERIFIED_MECHANISM" in w for w in arr_body["warnings"])
