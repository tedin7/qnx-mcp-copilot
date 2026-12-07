"""MCP (Model Context Protocol) JSON-RPC 2.0 stdio server for qnx-mcp-copilot."""

from __future__ import annotations

import json
import sys
from typing import Any, Callable, TextIO

from qnx_mcp_copilot import __version__
from qnx_mcp_copilot.analyzers import QnxCopilotEngine

PROTOCOL_VERSION = "2024-11-05"

TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "qnx_target_health",
        "description": (
            "Summarize QNX Neutrino target OS info, CPU/memory footprint, "
            "overall health score, and transport mode."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "qnx_process_tree",
        "description": (
            "Inspect active QNX processes and threads, including scheduling "
            "policies (FIFO/RR/OTHER/SPORADIC), priorities, and block states."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "qnx_priority_inversion_detect",
        "description": (
            "Detect real-time priority inversions where high-priority threads "
            "block on mutexes/condvars held by lower-priority preempted threads."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "qnx_ipc_channel_audit",
        "description": (
            "Audit QNX MsgSend/MsgReceive/MsgReply IPC channels for queue "
            "depth spikes, reply-blocked threads, and resource manager stalls."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "qnx_slog2_correlate",
        "description": (
            "Parse and correlate slog2info system log entries by severity, "
            "buffer, and error code to surface critical subsystem failures."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "qnx_memory_leak_diff",
        "description": (
            "Diff two pidin mem snapshots to identify growing heap, mmap, "
            "and /dev/shmem allocations across QNX processes."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "qnx_trace_anomaly_scan",
        "description": (
            "Scan kernel traceprinter events for deadline misses, interrupt "
            "bursts, excessive thread preemptions, and scheduling jitter."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "qnx_build_matrix_check",
        "description": (
            "Audit a C/C++ project directory (or target build files) for QNX "
            "SDP 8.0 portability issues such as epoll usage, missing -lsocket, "
            "or missing _QNX_SOURCE / qcc target flags."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_dir": {
                    "type": "string",
                    "description": (
                        "Optional local filesystem path to a C/C++ project "
                        "directory to audit for QNX SDP 8.0 compatibility."
                    ),
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "qnx_policy_guard",
        "description": (
            "Evaluate a proposed target shell command against the safety-critical "
            "QNX read-only allowlist and metacharacter guard before execution."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "command": {
                    "type": "string",
                    "description": "The QNX shell command to validate.",
                },
            },
            "required": ["command"],
            "additionalProperties": False,
        },
    },
    {
        "name": "qnx_incident_report",
        "description": (
            "Run all QNX analyzers and return a unified incident report with "
            "health score (0-100), ranked findings, root-cause narrative, "
            "remediation commands, and Markdown summary."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "qnx_verify_determinism",
        "description": (
            "Run a closed-loop before/after determinism verification comparing a "
            "baseline fault snapshot against a post-fix or live QNX 8.0 target."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline_scenario": {
                    "type": "string",
                    "description": (
                        "Baseline Replay Simulator scenario name (default: "
                        "automotive_adas_inversion)."
                    ),
                },
                "verified_scenario": {
                    "type": "string",
                    "description": (
                        "Optional post-fix scenario name (defaults to "
                        "automotive_adas_verified or active live target)."
                    ),
                },
            },
            "additionalProperties": False,
        },
    },
]


def _jsonrpc_result(req_id: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _jsonrpc_error(
    req_id: Any, code: int, message: str, data: Any = None
) -> dict[str, Any]:
    err: dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    return {"jsonrpc": "2.0", "id": req_id, "error": err}


def _dispatch_tool(
    name: str, arguments: dict[str, Any], engine: QnxCopilotEngine
) -> dict[str, Any]:
    handlers: dict[str, Callable[[], Any]] = {
        "qnx_target_health": engine.target_health,
        "qnx_process_tree": engine.process_tree,
        "qnx_priority_inversion_detect": engine.detect_priority_inversions,
        "qnx_ipc_channel_audit": engine.audit_ipc_channels,
        "qnx_slog2_correlate": engine.correlate_slog2,
        "qnx_memory_leak_diff": engine.diff_memory_leaks,
        "qnx_trace_anomaly_scan": engine.scan_trace_anomalies,
        "qnx_build_matrix_check": lambda: engine.check_build_matrix(
            project_dir=arguments.get("project_dir")
        ),
        "qnx_policy_guard": lambda: engine.evaluate_policy(
            str(arguments["command"])
        ),
        "qnx_incident_report": engine.generate_incident_report,
        "qnx_verify_determinism": lambda: engine.verify_determinism(
            baseline_scenario=arguments.get("baseline_scenario")
            or "automotive_adas_inversion",
            verified_scenario=arguments.get("verified_scenario"),
        ),
    }
    if name not in handlers:
        raise KeyError(f"Unknown tool: {name}")
    if name == "qnx_policy_guard" and "command" not in arguments:
        raise ValueError("Missing required argument: command")
    return handlers[name]()


def handle_request(
    req: dict[str, Any], engine: QnxCopilotEngine
) -> dict[str, Any] | None:
    """Handle a single MCP JSON-RPC 2.0 request dict.

    Returns a JSON-RPC response dict, or None for notifications.
    """
    if not isinstance(req, dict):
        return _jsonrpc_error(None, -32600, "Invalid Request: expected JSON object")

    req_id = req.get("id")
    method = req.get("method")
    params = req.get("params") or {}

    if not isinstance(method, str) or not method:
        return _jsonrpc_error(req_id, -32600, "Invalid Request: missing method")

    if method == "notifications/initialized" or (
        method.startswith("notifications/") and req_id is None
    ):
        return None

    if req_id is None and method != "initialize":
        # JSON-RPC 2.0 notification without id expects no response.
        return None

    if method == "initialize":
        client_version = (
            params.get("protocolVersion")
            if isinstance(params, dict)
            else None
        )
        return _jsonrpc_result(
            req_id,
            {
                "protocolVersion": client_version or PROTOCOL_VERSION,
                "capabilities": {
                    "tools": {"listChanged": False},
                },
                "serverInfo": {
                    "name": "qnx-mcp-copilot",
                    "version": __version__,
                },
            },
        )

    if method == "ping":
        return _jsonrpc_result(req_id, {})

    if method == "tools/list":
        return _jsonrpc_result(req_id, {"tools": TOOL_DEFINITIONS})

    if method == "tools/call":
        if not isinstance(params, dict):
            return _jsonrpc_error(
                req_id, -32602, "Invalid params: expected object"
            )
        tool_name = params.get("name")
        arguments = params.get("arguments") or {}
        if not isinstance(tool_name, str) or not tool_name:
            return _jsonrpc_error(
                req_id, -32602, "Invalid params: missing tool name"
            )
        if not isinstance(arguments, dict):
            return _jsonrpc_error(
                req_id, -32602, "Invalid params: arguments must be an object"
            )
        try:
            payload = _dispatch_tool(tool_name, arguments, engine)
            return _jsonrpc_result(
                req_id,
                {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(payload, indent=2, default=str),
                        }
                    ],
                    "isError": False,
                },
            )
        except KeyError as exc:
            return _jsonrpc_error(req_id, -32602, str(exc))
        except Exception as exc:  # noqa: BLE001
            return _jsonrpc_result(
                req_id,
                {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps({"error": str(exc)}),
                        }
                    ],
                    "isError": True,
                },
            )

    return _jsonrpc_error(req_id, -32601, f"Method not found: {method}")


def serve_stdio(
    engine: QnxCopilotEngine,
    stdin: TextIO | None = None,
    stdout: TextIO | None = None,
) -> None:
    """Run the MCP JSON-RPC 2.0 server loop over stdio."""
    in_stream = stdin if stdin is not None else sys.stdin
    out_stream = stdout if stdout is not None else sys.stdout

    for raw_line in in_stream:
        line = raw_line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError as exc:
            resp = _jsonrpc_error(None, -32700, f"Parse error: {exc}")
            out_stream.write(json.dumps(resp) + "\n")
            out_stream.flush()
            continue

        resp = handle_request(req, engine)
        if resp is not None:
            out_stream.write(json.dumps(resp, default=str) + "\n")
            out_stream.flush()
