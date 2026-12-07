"""Command-line interface for qnx-mcp-copilot."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from qnx_mcp_copilot import __version__
from qnx_mcp_copilot.analyzers import QnxCopilotEngine
from qnx_mcp_copilot.fixtures import SCENARIOS
from qnx_mcp_copilot.mcp_server import serve_stdio
from qnx_mcp_copilot.transports import (
    QconnTransport,
    QnxTransport,
    ReplaySimulatorTransport,
    SshQnxTransport,
)
from qnx_mcp_copilot.web_ui import DEFAULT_SCENARIO, run_dashboard


def _parse_ssh_spec(spec: str) -> tuple[str, str, int]:
    """Parse '[user@]host[:port]' into (user, host, port)."""
    user = "qnxuser"
    rest = spec.strip()
    if "@" in rest:
        user, rest = rest.split("@", 1)
    port = 22
    if ":" in rest:
        host, port_str = rest.rsplit(":", 1)
        port = int(port_str)
    else:
        host = rest
    return user, host, port


def _parse_qconn_spec(spec: str) -> tuple[str, int]:
    """Parse 'host[:port]' into (host, port)."""
    rest = spec.strip()
    if ":" in rest:
        host, port_str = rest.rsplit(":", 1)
        return host, int(port_str)
    return rest, 8000


def _build_transport(args: argparse.Namespace) -> QnxTransport:
    ssh_spec = getattr(args, "ssh", None)
    qconn_spec = getattr(args, "qconn", None)
    scenario = getattr(args, "scenario", DEFAULT_SCENARIO) or DEFAULT_SCENARIO

    if ssh_spec:
        user, host, port = _parse_ssh_spec(ssh_spec)
        return SshQnxTransport(host=host, user=user, port=port)
    if qconn_spec:
        host, port = _parse_qconn_spec(qconn_spec)
        return QconnTransport(host=host, port=port)
    if scenario not in SCENARIOS:
        raise SystemExit(
            f"Unknown scenario '{scenario}'. Available: {', '.join(SCENARIOS)}"
        )
    return ReplaySimulatorTransport(scenario=scenario)


def _cmd_demo(args: argparse.Namespace) -> int:
    url = f"http://{args.host}:{args.port}"
    mcp_snippet = {
        "mcpServers": {
            "qnx-mcp-copilot": {
                "command": sys.executable,
                "args": ["-m", "qnx_mcp_copilot", "mcp", "--scenario", args.scenario],
            }
        }
    }
    print(f"QNX MCP Copilot v{__version__} Web Dashboard")
    print(f"Dashboard URL : {url}")
    print(f"Scenario      : {args.scenario}")
    print("Press Ctrl+C to stop.\n")
    print("Drop-in .mcp.json snippet for Claude Code / Cursor:")
    print(json.dumps(mcp_snippet, indent=2))
    sys.stdout.flush()

    run_dashboard(
        host=args.host,
        port=args.port,
        scenario=args.scenario,
    )
    return 0


def _cmd_mcp(args: argparse.Namespace) -> int:
    transport = _build_transport(args)
    engine = QnxCopilotEngine(transport)
    serve_stdio(engine)
    return 0


def _cmd_audit(args: argparse.Namespace) -> int:
    transport = _build_transport(args)
    engine = QnxCopilotEngine(transport)
    report = engine.generate_incident_report()

    if args.format == "md":
        output = report.get("markdown") or report.get("markdown_report") or (
            f"# QNX Incident Report\n\nHealth Score: {report.get('health_score')}\n"
        )
    else:
        output = json.dumps(report, indent=2, default=str)

    if args.out:
        Path(args.out).write_text(str(output), encoding="utf-8")
        print(f"Wrote {args.format} report to {args.out}")
    else:
        print(output)
    return 0


def _cmd_check_build(args: argparse.Namespace) -> int:
    engine = QnxCopilotEngine(ReplaySimulatorTransport(scenario=DEFAULT_SCENARIO))
    result = engine.check_build_matrix(project_dir=args.project_dir)
    print(json.dumps(result, indent=2, default=str))
    return 0


def _cmd_policy_check(args: argparse.Namespace) -> int:
    engine = QnxCopilotEngine(ReplaySimulatorTransport(scenario=DEFAULT_SCENARIO))
    decision = engine.evaluate_policy(args.command)
    print(json.dumps(decision, indent=2, default=str))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="qnx-mcp-copilot",
        description=(
            "QNX Neutrino 8.0 Real-Time MCP Copilot, Web Dashboard, and "
            "Safety-Critical Target Diagnostics CLI."
        ),
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )

    sub = parser.add_subparsers(dest="subcommand", required=True)

    p_demo = sub.add_parser(
        "demo", help="Start the interactive dark-mode Web Dashboard"
    )
    p_demo.add_argument("--host", default="127.0.0.1", help="Bind host (default 127.0.0.1)")
    p_demo.add_argument("--port", type=int, default=8765, help="Bind port (default 8765)")
    p_demo.add_argument(
        "--scenario",
        default=DEFAULT_SCENARIO,
        choices=list(SCENARIOS.keys()),
        help="Initial replay scenario",
    )
    p_demo.set_defaults(func=_cmd_demo)

    p_mcp = sub.add_parser(
        "mcp", help="Run the MCP JSON-RPC 2.0 server over stdio"
    )
    p_mcp.add_argument(
        "--scenario",
        default=DEFAULT_SCENARIO,
        choices=list(SCENARIOS.keys()),
        help="Replay scenario when no live target is set",
    )
    p_mcp.add_argument("--ssh", help="Live QNX target via SSH: [user@]host[:port]")
    p_mcp.add_argument("--qconn", help="Live QNX target via qconn: host[:port]")
    p_mcp.set_defaults(func=_cmd_mcp)

    p_audit = sub.add_parser(
        "audit", help="Run a full QNX incident report from the CLI"
    )
    p_audit.add_argument(
        "--scenario",
        default=DEFAULT_SCENARIO,
        choices=list(SCENARIOS.keys()),
        help="Replay scenario when no live target is set",
    )
    p_audit.add_argument("--ssh", help="Live QNX target via SSH: [user@]host[:port]")
    p_audit.add_argument("--qconn", help="Live QNX target via qconn: host[:port]")
    p_audit.add_argument(
        "--format",
        choices=["json", "md"],
        default="json",
        help="Output format (default json)",
    )
    p_audit.add_argument("--out", help="Optional output file path")
    p_audit.set_defaults(func=_cmd_audit)

    p_build = sub.add_parser(
        "check-build",
        help="Audit a C/C++ project directory for QNX SDP 8.0 portability issues",
    )
    p_build.add_argument("project_dir", help="Path to C/C++ project directory")
    p_build.set_defaults(func=_cmd_check_build)

    p_pol = sub.add_parser(
        "policy-check",
        help="Evaluate a target shell command against the safety policy guard",
    )
    p_pol.add_argument("command", help="Command string to evaluate")
    p_pol.set_defaults(func=_cmd_policy_check)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    return int(args.func(args))
